"""Deep Git operations for Git Workbench: Block Conflict Resolver, Interactive Rebase, and Pre-Commit Hooks."""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from http import HTTPStatus
from pathlib import Path
from typing import Any

from tools import tool_runtime

_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_HOOK_MARKER = "# AZU_MANAGED_PRE_COMMIT"
_ALLOWED_HOOK_CHECKS = ("repo_guard", "text_inspector", "unittest")
_ALLOWED_CONFLICT_CHOICES = {"ours", "theirs", "both_ours_first", "both_theirs_first"}
_ALLOWED_REBASE_ACTIONS = {"pick", "squash", "reword", "drop"}


def _resolve_repo(target_dir: str | Path) -> tuple[Path | None, str]:
    return tool_runtime.resolve_git_repo(target_dir)


def _safe_rel_path(root: Path, rel_path: str) -> tuple[Path | None, str]:
    from tools import git_workbench as _gw
    _, full, err = _gw._safe_rel_path(root, rel_path)
    return full, err


def _resolve_git_dir(root: Path) -> Path:
    return tool_runtime._resolve_git_dir(root) or (root / ".git")


# ── 1. Block-Level Conflict Resolver ─────────────────────────────────────────

def parse_conflict_segments(text: str) -> tuple[list[dict[str, Any]], int]:
    """Parse standard Git conflict markers into ordered text and conflict block segments."""
    lines = text.splitlines(keepends=True)
    segments: list[dict[str, Any]] = []
    buf: list[str] = []
    i = 0
    conflict_idx = 0
    n = len(lines)

    def flush_text() -> None:
        if buf:
            segments.append({"type": "text", "content": "".join(buf)})
            buf.clear()

    while i < n:
        ln = lines[i]
        if ln.startswith("<<<<<<<"):
            ours_label = ln[7:].strip() or "HEAD"
            ours_lines: list[str] = []
            theirs_lines: list[str] = []
            theirs_label = ""
            j = i + 1
            in_theirs = False
            closed = False
            while j < n:
                cur = lines[j]
                if not in_theirs and cur.startswith("======="):
                    in_theirs = True
                elif in_theirs and cur.startswith(">>>>>>>"):
                    theirs_label = cur[7:].strip() or "INCOMING"
                    closed = True
                    break
                elif in_theirs:
                    theirs_lines.append(cur)
                else:
                    ours_lines.append(cur)
                j += 1
            if closed:
                flush_text()
                segments.append({
                    "type": "conflict",
                    "index": conflict_idx,
                    "ours_label": ours_label,
                    "theirs_label": theirs_label,
                    "ours": "".join(ours_lines),
                    "theirs": "".join(theirs_lines),
                })
                conflict_idx += 1
                i = j + 1
                continue
        buf.append(ln)
        i += 1
    flush_text()
    return segments, conflict_idx


def git_conflict_blocks_get(target_dir: str | Path, rel_path: str) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    fp, perr = _safe_rel_path(root, rel_path)
    if fp is None or not fp.is_file():
        return {"ok": False, "error": perr or f"File not found: {rel_path}"}
    raw = fp.read_text(encoding="utf-8", errors="replace")
    segments, count = parse_conflict_segments(raw)
    return {
        "ok": True,
        "path": str(fp.relative_to(root)).replace("\\", "/"),
        "conflict_count": count,
        "segments": segments,
    }


def git_conflict_blocks_apply(
    target_dir: str | Path,
    rel_path: str,
    choices: list[str],
    *,
    stage: bool = True,
) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    fp, perr = _safe_rel_path(root, rel_path)
    if fp is None or not fp.is_file():
        return {"ok": False, "error": perr or f"File not found: {rel_path}"}
    raw = fp.read_text(encoding="utf-8", errors="replace")
    segments, count = parse_conflict_segments(raw)
    if count == 0:
        return {"ok": False, "error": "No conflict markers found in file"}
    if not isinstance(choices, list) or len(choices) != count:
        return {"ok": False, "error": f"Expected {count} conflict choices, got {len(choices) if isinstance(choices, list) else 0}"}
    out_parts: list[str] = []
    for seg in segments:
        if seg["type"] == "text":
            out_parts.append(seg["content"])
            continue
        ch = str(choices[seg["index"]] or "").strip().lower()
        if ch not in _ALLOWED_CONFLICT_CHOICES:
            return {"ok": False, "error": f"Invalid conflict choice: {ch}"}
        if ch == "ours":
            out_parts.append(seg["ours"])
        elif ch == "theirs":
            out_parts.append(seg["theirs"])
        elif ch == "both_ours_first":
            out_parts.append(seg["ours"] + seg["theirs"])
        else:
            out_parts.append(seg["theirs"] + seg["ours"])
    fp.write_text("".join(out_parts), encoding="utf-8", newline="")
    rel_norm = str(fp.relative_to(root)).replace("\\", "/")
    if stage:
        rc, _, aerr = tool_runtime.run_git(root, ["add", "--", rel_norm], timeout=10)
        if rc != 0:
            return {"ok": False, "error": (aerr or "git add failed").strip()}
    return {"ok": True, "path": rel_norm, "resolved_blocks": count, "staged": bool(stage)}


# ── 2. Unpushed Commits & Safe Interactive Rebase ────────────────────────────

def git_unpushed_commits_list(target_dir: str | Path, *, limit: int = 15) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    cap = max(1, min(int(limit or 15), 40))
    rc_u, up_out, _ = tool_runtime.run_git(root, ["rev-parse", "--abbrev-ref", "@{u}"], timeout=5)
    has_upstream = rc_u == 0 and bool(up_out.strip())
    rev_range = "@{u}..HEAD" if has_upstream else f"HEAD~{cap}..HEAD"
    fmt = "%H\x1f%h\x1f%s\x1f%an\x1f%cr"
    rc_l, out_l, _ = tool_runtime.run_git(root, ["log", "--reverse", f"-n{cap}", f"--pretty=format:{fmt}", rev_range], timeout=10)
    if rc_l != 0 and not has_upstream:
        rc_l, out_l, _ = tool_runtime.run_git(root, ["log", "--reverse", f"-n{cap}", f"--pretty=format:{fmt}"], timeout=10)
    commits: list[dict[str, str]] = []
    if rc_l == 0:
        for ln in out_l.splitlines():
            parts = ln.split("\x1f")
            if len(parts) >= 5:
                commits.append({
                    "sha": parts[0].strip(),
                    "short_sha": parts[1].strip(),
                    "subject": parts[2].strip(),
                    "author": parts[3].strip(),
                    "rel_time": parts[4].strip(),
                })
    base_sha = ""
    if commits:
        rc_p, p_out, _ = tool_runtime.run_git(root, ["rev-parse", f"{commits[0]['sha']}~1"], timeout=5)
        if rc_p == 0:
            base_sha = p_out.strip()
    return {
        "ok": True,
        "has_upstream": has_upstream,
        "upstream": up_out.strip() if has_upstream else "",
        "base_sha": base_sha,
        "commits": commits,
    }


def _validate_rebase_plan(plan: list[dict[str, Any]]) -> tuple[list[dict[str, str]], str]:
    if not isinstance(plan, list) or not plan:
        return [], "Rebase plan must contain at least one commit"
    cleaned: list[dict[str, str]] = []
    first_kept_seen = False
    for item in plan:
        if not isinstance(item, dict):
            return [], "Invalid rebase plan item"
        sha = str(item.get("sha") or "").strip()
        act = str(item.get("action") or "pick").strip().lower()
        msg = str(item.get("message") or "").strip()
        if not _SHA_RE.match(sha):
            return [], f"Invalid commit SHA: {sha}"
        if act not in _ALLOWED_REBASE_ACTIONS:
            return [], f"Invalid rebase action: {act}"
        if act != "drop":
            if not first_kept_seen and act == "squash":
                return [], "The first non-dropped commit cannot be squashed"
            first_kept_seen = True
        cleaned.append({"sha": sha, "action": act, "message": msg})
    if not first_kept_seen:
        return [], "At least one commit must be kept"
    return cleaned, ""


def git_interactive_rebase_plan(
    target_dir: str | Path,
    base_sha: str,
    plan: list[dict[str, Any]],
) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    base = str(base_sha or "").strip()
    if not _SHA_RE.match(base):
        return {"ok": False, "error": "Valid base_sha is required (root-commit rebase is not supported here)"}
    cleaned, perr = _validate_rebase_plan(plan)
    if perr:
        return {"ok": False, "error": perr}
    rc_st, st_out, _ = tool_runtime.run_git(root, ["status", "--porcelain"], timeout=5)
    if rc_st == 0 and st_out.strip():
        return {"ok": False, "error": "Working tree has uncommitted changes. Commit or stash before rebasing."}

    todo_lines = [f"{it['action']} {it['sha']}" for it in cleaned]
    editor_queue: list[str | None] = []
    for idx, it in enumerate(cleaned):
        act = it["action"]
        if act == "reword":
            editor_queue.append(it["message"] or None)
        elif act == "squash":
            next_act = cleaned[idx + 1]["action"] if idx + 1 < len(cleaned) else ""
            if next_act != "squash":
                editor_queue.append(None)
    with tempfile.TemporaryDirectory(prefix="azu_rebase_") as td:
        td_p = Path(td)
        todo_src = td_p / "todo.txt"
        todo_src.write_text("\n".join(todo_lines) + "\n", encoding="utf-8")
        seq_py = td_p / "seq_ed.py"
        seq_py.write_text(
            "import sys, shutil\nshutil.copyfile(sys.argv[1], sys.argv[2])\n",
            encoding="utf-8",
        )
        msg_queue = td_p / "msgs.json"
        msg_queue.write_text(json.dumps(editor_queue, ensure_ascii=False), encoding="utf-8")
        msg_py = td_p / "msg_ed.py"
        msg_py.write_text(
            "import json, sys\nfrom pathlib import Path\n"
            "q = Path(sys.argv[1]); target = Path(sys.argv[2])\n"
            "msgs = json.loads(q.read_text(encoding='utf-8'))\n"
            "if msgs:\n"
            "    m = msgs.pop(0)\n"
            "    q.write_text(json.dumps(msgs, ensure_ascii=False), encoding='utf-8')\n"
            "    if isinstance(m, str) and m:\n"
            "        target.write_text(m + '\\n', encoding='utf-8')\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        py = sys.executable.replace("\\", "/")
        env["GIT_SEQUENCE_EDITOR"] = f'"{py}" "{str(seq_py).replace(chr(92), "/")}" "{str(todo_src).replace(chr(92), "/")}"'
        env["GIT_EDITOR"] = f'"{py}" "{str(msg_py).replace(chr(92), "/")}" "{str(msg_queue).replace(chr(92), "/")}"'
        proc = subprocess.run(
            ["git", "rebase", "-i", base],
            cwd=str(root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
            check=False,
        )
        if proc.returncode != 0:
            tool_runtime.run_git(root, ["rebase", "--abort"], timeout=10)
            return {"ok": False, "error": (proc.stderr or proc.stdout or "Interactive rebase failed (auto-aborted)").strip()}
    return {"ok": True, "message": "Interactive rebase completed cleanly", "steps": len(cleaned)}


# ── 3. Managed Pre-Commit Git Hooks ──────────────────────────────────────────

def git_hooks_status(target_dir: str | Path) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    hook_p = _resolve_git_dir(root) / "hooks" / "pre-commit"
    available = {
        "repo_guard": (root / "tools" / "repo_guard.py").is_file(),
        "text_inspector": (root / "tools" / "text_inspector.py").is_file(),
        "unittest": (root / "tests").is_dir(),
    }
    if not hook_p.is_file():
        return {"ok": True, "exists": False, "managed": False, "custom_conflict": False, "checks": [], "available": available}
    raw = hook_p.read_text(encoding="utf-8", errors="replace")
    managed = _HOOK_MARKER in raw
    checks = [c for c in _ALLOWED_HOOK_CHECKS if f"# AZU_CHECK:{c}" in raw] if managed else []
    return {
        "ok": True,
        "exists": True,
        "managed": managed,
        "custom_conflict": not managed,
        "checks": checks,
        "available": available,
    }


def git_hooks_set(
    target_dir: str | Path,
    *,
    enabled: bool = True,
    checks: list[str] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    hooks_dir = _resolve_git_dir(root) / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_p = hooks_dir / "pre-commit"
    if hook_p.is_file():
        existing = hook_p.read_text(encoding="utf-8", errors="replace")
        if _HOOK_MARKER not in existing and not force:
            return {"ok": False, "error": "Existing custom pre-commit hook detected. Enable force overwrite to replace it."}
    if not enabled:
        if hook_p.is_file():
            hook_p.unlink()
        res = git_hooks_status(root)
        res["message"] = "Pre-commit hook disabled"
        return res
    sel = [str(c).strip() for c in (checks or []) if str(c).strip() in _ALLOWED_HOOK_CHECKS]
    if not sel:
        return {"ok": False, "error": "Select at least one check to enable pre-commit hook"}
    cmd_map = {
        "repo_guard": '$PY tools/repo_guard.py --check . || exit 1',
        "text_inspector": '$PY tools/text_inspector.py --check . || exit 1',
        "unittest": '$PY -m unittest discover -s tests -p "test_*.py" || exit 1',
    }
    lines = [
        "#!/usr/bin/env sh",
        _HOOK_MARKER,
        'PY=$(command -v python3 || command -v python || echo python)',
    ]
    for c in sel:
        lines.append(f"# AZU_CHECK:{c}")
        lines.append(cmd_map[c])
    hook_p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    try:
        st_mode = hook_p.stat().st_mode
        hook_p.chmod(st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        pass
    res = git_hooks_status(root)
    res["message"] = f"Pre-commit hook enabled ({', '.join(sel)})"
    return res


def handle_deep_git_post(handler: Any, req_path: str, data: dict[str, Any], *, default_root: Path) -> bool:
    """Dispatch Phase-2 deep Git /api/git-wb/* POST endpoints."""
    tgt = str(data.get("target_dir") or default_root).strip() or str(default_root)
    routes = {
        "/api/git-wb/conflict-blocks": lambda: git_conflict_blocks_get(tgt, str(data.get("path") or "")),
        "/api/git-wb/conflict-blocks-apply": lambda: git_conflict_blocks_apply(
            tgt,
            str(data.get("path") or ""),
            data.get("choices") if isinstance(data.get("choices"), list) else [],
            stage=bool(data.get("stage", True)),
        ),
        "/api/git-wb/unpushed-commits": lambda: git_unpushed_commits_list(tgt, limit=int(data.get("limit") or 15)),
        "/api/git-wb/interactive-rebase": lambda: git_interactive_rebase_plan(
            tgt,
            str(data.get("base_sha") or ""),
            data.get("plan") if isinstance(data.get("plan"), list) else [],
        ),
        "/api/git-wb/hooks-status": lambda: git_hooks_status(tgt),
        "/api/git-wb/hooks-set": lambda: git_hooks_set(
            tgt,
            enabled=bool(data.get("enabled", True)),
            checks=data.get("checks") if isinstance(data.get("checks"), list) else [],
            force=bool(data.get("force", False)),
        ),
    }
    fn = routes.get(req_path)
    if fn is None:
        return False
    res = fn()
    tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
    return True
