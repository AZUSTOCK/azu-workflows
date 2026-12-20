"""Extended Git Workbench operations: Compare Refs, Blame, Restore-at-Commit,
Reset/Reflog, Rebase/Continue, Remotes, Local Config, Patch Export/Apply,
and Submodule/Worktree management.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from http import HTTPStatus
from pathlib import Path
from typing import Any

from tools import tool_runtime

_VALID_RESET_MODES = frozenset({"soft", "mixed", "hard"})
_ALLOWED_LOCAL_CONFIG_KEYS = (
    "user.name",
    "user.email",
    "core.autocrlf",
    "commit.gpgsign",
    "gpg.format",
    "pull.rebase",
    "fetch.prune",
)
_REMOTE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_SAFE_SHA_RE = re.compile(r"^[0-9a-fA-F]{4,64}$")


def _run_git(
    root: Path,
    args: list[str],
    *,
    timeout: int = 30,
    env_extra: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    env = dict(os.environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env_extra:
        env.update(env_extra)
    try:
        cp = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
        return cp.returncode, cp.stdout or "", cp.stderr or ""
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


def _resolve_repo(target_dir: str | Path) -> tuple[Path | None, str]:
    p = Path(str(target_dir or "")).expanduser()
    if not str(target_dir or "").strip() or not p.is_dir():
        return None, "Target directory does not exist"
    rc, out, err = _run_git(p, ["rev-parse", "--show-toplevel"])
    if rc != 0 or not out.strip():
        return None, (err or out or "Not a Git repository").strip()
    return Path(out.strip()).resolve(), ""


def _safe_rel_path(root: Path, rel_path: str) -> tuple[str | None, str]:
    raw = str(rel_path or "").strip().replace("\\", "/").lstrip("/")
    if not raw or ".." in Path(raw).parts or raw.startswith("-"):
        return None, "Invalid file path"
    cand = (root / raw).resolve()
    try:
        cand.relative_to(root)
    except ValueError:
        return None, "File path escapes repository root"
    return raw, ""


def _valid_ref(ref: str) -> bool:
    s = str(ref or "").strip()
    if not s or len(s) > 250 or s.startswith("-"):
        return False
    return not any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in s)


# ── 1. Two-Point Compare (Branches / Tags / Commits) ─────────────────────────

def git_compare_refs(
    target_dir: str | Path,
    base_ref: str,
    head_ref: str,
    *,
    file_path: str = "",
    max_commits: int = 120,
) -> dict[str, Any]:
    """Compare two Git refs (base..head): commits, changed files, and optional file diff."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    base = str(base_ref or "").strip()
    head = str(head_ref or "").strip() or "HEAD"
    if not _valid_ref(base) or not _valid_ref(head):
        return {"ok": False, "error": "Invalid base or head ref"}

    if file_path:
        rel, perr = _safe_rel_path(root, file_path)
        if rel is None:
            return {"ok": False, "error": perr}
        rc, diff_out, derr = _run_git(root, ["-c", "core.quotepath=false", "diff", f"{base}..{head}", "--", rel])
        if rc != 0:
            return {"ok": False, "error": (derr or "Diff failed").strip()}
        return {"ok": True, "base": base, "head": head, "file_path": rel, "diff": diff_out}

    limit = max(1, min(int(max_commits or 120), 400))
    rc_c, out_c, err_c = _run_git(
        root,
        ["log", f"{base}..{head}", f"-n{limit}", "--pretty=format:%H%x1f%h%x1f%an%x1f%ar%x1f%s"],
    )
    if rc_c != 0:
        return {"ok": False, "error": (err_c or f"Invalid ref range '{base}..{head}'").strip()}
    commits: list[dict[str, str]] = []
    if rc_c == 0 and out_c.strip():
        for line in out_c.splitlines():
            parts = line.split("\x1f")
            if len(parts) >= 5:
                commits.append({
                    "sha": parts[0],
                    "short_sha": parts[1],
                    "author": parts[2],
                    "rel_time": parts[3],
                    "subject": parts[4],
                })

    rc_s, out_s, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", "--name-status", f"{base}..{head}"])
    rc_n, out_n, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", "--numstat", f"{base}..{head}"])
    num_map: dict[str, tuple[int, int]] = {}
    if rc_n == 0:
        for line in out_n.splitlines():
            parts = line.split("\t")
            if len(parts) >= 3:
                ins = int(parts[0]) if parts[0].isdigit() else 0
                dels = int(parts[1]) if parts[1].isdigit() else 0
                num_map[parts[-1]] = (ins, dels)
    files: list[dict[str, Any]] = []
    total_ins = 0
    total_del = 0
    if rc_s == 0:
        for line in out_s.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                status = parts[0]
                fpath = parts[-1]
                ins, dels = num_map.get(fpath, (0, 0))
                total_ins += ins
                total_del += dels
                files.append({"status": status, "path": fpath, "insertions": ins, "deletions": dels})

    return {
        "ok": True,
        "base": base,
        "head": head,
        "commit_count": len(commits),
        "commits": commits,
        "file_count": len(files),
        "files": files,
        "total_insertions": total_ins,
        "total_deletions": total_del,
    }


# ── 2. File Blame & Restore File at Commit ───────────────────────────────────

def git_file_blame(
    target_dir: str | Path,
    rel_path: str,
    *,
    rev: str = "HEAD",
    max_lines: int = 600,
) -> dict[str, Any]:
    """Return structured line-by-line git blame for a repository file."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel, perr = _safe_rel_path(root, rel_path)
    if rel is None:
        return {"ok": False, "error": perr}
    rev_clean = str(rev or "HEAD").strip() or "HEAD"
    if not _valid_ref(rev_clean):
        return {"ok": False, "error": "Invalid revision"}

    cap = max(20, min(int(max_lines or 600), 2000))
    rc, out, berr = _run_git(
        root,
        ["-c", "core.quotepath=false", "blame", "--line-porcelain", rev_clean, "--", rel],
    )
    if rc != 0:
        return {"ok": False, "error": (berr or out or "git blame failed").strip()}

    lines_out: list[dict[str, Any]] = []
    cur: dict[str, Any] = {}
    truncated = False
    for raw in out.splitlines():
        if raw.startswith("\t"):
            cur["text"] = raw[1:]
            lines_out.append(cur)
            cur = {}
            if len(lines_out) >= cap:
                truncated = True
                break
        elif not cur:
            parts = raw.split()
            if parts and _SAFE_SHA_RE.match(parts[0]):
                cur = {
                    "sha": parts[0],
                    "short_sha": parts[0][:8],
                    "line": int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else (len(lines_out) + 1),
                    "author": "",
                    "author_time": "",
                    "summary": "",
                }
        elif raw.startswith("author "):
            cur["author"] = raw[7:].strip()
        elif raw.startswith("author-time "):
            cur["author_time"] = raw[12:].strip()
        elif raw.startswith("summary "):
            cur["summary"] = raw[8:].strip()

    return {
        "ok": True,
        "path": rel,
        "rev": rev_clean,
        "line_count": len(lines_out),
        "truncated": truncated,
        "lines": lines_out,
    }


def git_restore_file_at_commit(
    target_dir: str | Path,
    sha: str,
    rel_path: str,
) -> dict[str, Any]:
    """Restore a single file in the working tree from a specific historical commit."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel, perr = _safe_rel_path(root, rel_path)
    if rel is None:
        return {"ok": False, "error": perr}
    ref = str(sha or "").strip()
    if not _valid_ref(ref):
        return {"ok": False, "error": "Invalid commit SHA/ref"}
    rc, _, e = _run_git(root, ["checkout", ref, "--", rel])
    if rc != 0:
        return {"ok": False, "error": (e or "Failed to restore file").strip()}
    return {"ok": True, "sha": ref, "path": rel, "message": f"Restored {rel} from {ref[:10]}"}


# ── 3. Reset to Commit & Reflog Time-Machine ─────────────────────────────────

def git_reset_commit(
    target_dir: str | Path,
    sha: str,
    *,
    mode: str = "mixed",
) -> dict[str, Any]:
    """Reset current HEAD to a target commit using soft, mixed, or hard mode."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    m = str(mode or "mixed").strip().lower()
    if m not in _VALID_RESET_MODES:
        return {"ok": False, "error": f"Invalid reset mode: {mode}"}
    ref = str(sha or "").strip()
    if not _valid_ref(ref):
        return {"ok": False, "error": "Invalid target commit/ref"}
    rc_v, full_sha, verr = _run_git(root, ["rev-parse", "--verify", f"{ref}^{{commit}}"])
    if rc_v != 0:
        return {"ok": False, "error": (verr or "Commit not found").strip()}
    rc, out, rerr = _run_git(root, ["reset", f"--{m}", full_sha.strip()])
    if rc != 0:
        return {"ok": False, "error": (rerr or out or "git reset failed").strip()}
    return {"ok": True, "mode": m, "sha": full_sha.strip(), "message": (out or f"Reset ({m}) to {full_sha.strip()[:8]}").strip()}


def git_reflog(target_dir: str | Path, *, limit: int = 60) -> dict[str, Any]:
    """List recent git reflog entries for safe recovery of lost commits or branches."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    cap = max(5, min(int(limit or 60), 200))
    rc, out, rerr = _run_git(
        root,
        ["reflog", f"-n{cap}", "--pretty=format:%gd%x1f%H%x1f%h%x1f%gs%x1f%ar%x1f%s"],
    )
    if rc != 0:
        return {"ok": False, "error": (rerr or "git reflog failed").strip()}
    entries: list[dict[str, str]] = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) >= 6:
            entries.append({
                "selector": parts[0],
                "sha": parts[1],
                "short_sha": parts[2],
                "action": parts[3],
                "rel_time": parts[4],
                "subject": parts[5],
            })
    return {"ok": True, "count": len(entries), "entries": entries}


# ── 4. Branch Rebase & Continue Active Operation ─────────────────────────────

def git_branch_rebase(target_dir: str | Path, onto_branch: str) -> dict[str, Any]:
    """Rebase the current branch onto a target branch/ref."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    onto = str(onto_branch or "").strip()
    if not _valid_ref(onto):
        return {"ok": False, "error": "Invalid target branch"}
    rc, out, rerr = _run_git(root, ["rebase", onto])
    if rc != 0:
        msg = (rerr or out or "git rebase failed").strip()
        is_conflict = "conflict" in msg.lower() or "could not apply" in msg.lower()
        return {"ok": False, "conflict": is_conflict, "error": msg}
    return {"ok": True, "onto": onto, "message": (out or f"Rebased onto {onto}").strip()}


def git_continue_op(target_dir: str | Path) -> dict[str, Any]:
    """Continue an in-progress merge, rebase, or cherry-pick once conflicts are resolved."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    git_dir = root / ".git"
    if git_dir.is_file():
        first = git_dir.read_text(encoding="utf-8", errors="ignore").strip()
        if first.lower().startswith("gitdir:"):
            cand = Path(first.split(":", 1)[1].strip())
            git_dir = cand if cand.is_absolute() else (root / cand).resolve()
    op = ""
    if (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists():
        op = "rebase"
    elif (git_dir / "MERGE_HEAD").exists():
        op = "merge"
    elif (git_dir / "CHERRY_PICK_HEAD").exists():
        op = "cherry-pick"
    if not op:
        return {"ok": False, "error": "No in-progress merge, rebase, or cherry-pick to continue"}
    rc, out, cerr = _run_git(root, [op, "--continue"], env_extra={"GIT_EDITOR": "true"})
    if rc != 0:
        return {"ok": False, "operation": op, "error": (cerr or out or f"git {op} --continue failed").strip()}
    return {"ok": True, "operation": op, "message": (out or f"Continued {op}").strip()}


# ── 5. Remote Management ─────────────────────────────────────────────────────

def _toggle_remote_protocol(url: str) -> str:
    s = str(url or "").strip()
    m_https = re.match(r"^https://([^/]+)/([^/]+/[^/]+?)(?:\.git)?/?$", s)
    if m_https:
        return f"git@{m_https.group(1)}:{m_https.group(2)}.git"
    m_ssh = re.match(r"^git@([^:]+):([^/]+/[^/]+?)(?:\.git)?$", s)
    if m_ssh:
        return f"https://{m_ssh.group(1)}/{m_ssh.group(2)}.git"
    return s


def _mask_remote_url(url: str) -> tuple[str, bool]:
    """Mask embedded userinfo/PAT credentials in scheme://userinfo@host URLs."""
    return tool_runtime.mask_url_credentials(str(url or "").strip())


def git_remote_list(target_dir: str | Path) -> dict[str, Any]:
    """List configured Git remotes with masked fetch/push URLs."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rc, out, rerr = _run_git(root, ["remote", "-v"])
    if rc != 0:
        return {"ok": False, "error": (rerr or "git remote -v failed").strip()}
    remotes: dict[str, dict[str, Any]] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            name, url, kind = parts[0], parts[1], parts[2].strip("()")
            masked, has_cred = _mask_remote_url(url)
            entry = remotes.setdefault(name, {"name": name, "fetch": "", "push": "", "has_credentials": False})
            if kind in ("fetch", "push"):
                entry[kind] = masked
                if has_cred:
                    entry["has_credentials"] = True
    return {"ok": True, "remotes": list(remotes.values())}


def git_remote_action(
    target_dir: str | Path,
    action: str,
    name: str,
    url: str = "",
) -> dict[str, Any]:
    """Add, update (set-url / toggle-protocol), or remove a Git remote."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    act = str(action or "").strip().lower()
    nm = str(name or "").strip()
    if not _REMOTE_NAME_RE.match(nm):
        return {"ok": False, "error": "Invalid remote name"}
    u = str(url or "").strip()
    if act == "add":
        if not u or u.startswith("-"):
            return {"ok": False, "error": "Invalid remote URL"}
        rc, _, e = _run_git(root, ["remote", "add", nm, u])
    elif act == "set-url":
        if not u or u.startswith("-"):
            return {"ok": False, "error": "Invalid remote URL"}
        rc, _, e = _run_git(root, ["remote", "set-url", nm, u])
    elif act == "toggle-protocol":
        rc_g, cur_u, ge = _run_git(root, ["remote", "get-url", nm])
        if rc_g != 0:
            return {"ok": False, "error": (ge or "Remote not found").strip()}
        toggled = _toggle_remote_protocol(cur_u.strip())
        if toggled == cur_u.strip():
            return {"ok": False, "error": "Remote URL is neither standard HTTPS nor SSH git@host:owner/repo format"}
        rc, _, e = _run_git(root, ["remote", "set-url", nm, toggled])
        u = toggled
    elif act == "remove":
        rc, _, e = _run_git(root, ["remote", "remove", nm])
    else:
        return {"ok": False, "error": f"Unsupported remote action: {action}"}
    if rc != 0:
        return {"ok": False, "error": (e or "git remote command failed").strip()}
    res = git_remote_list(root)
    res["updated_url"] = _mask_remote_url(u)[0]
    return res


# ── 6. Local Git Config Panel ────────────────────────────────────────────────

def _parse_git_config_null(raw: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for entry in raw.split("\x00"):
        if not entry:
            continue
        if "\n" in entry:
            k, v = entry.split("\n", 1)
        elif "=" in entry:
            k, v = entry.split("=", 1)
        else:
            continue
        out[k.strip().lower()] = v.strip()
    return out


def git_local_config_get(target_dir: str | Path) -> dict[str, Any]:
    """Read allowlisted local & effective Git config values, plus global author & credential helper."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rc_l, out_l, _ = _run_git(root, ["config", "--local", "--list", "--null"])
    rc_e, out_e, _ = _run_git(root, ["config", "--list", "--null"])
    rc_g, out_g, _ = _run_git(root, ["config", "--global", "--list", "--null"])
    loc_map = _parse_git_config_null(out_l) if rc_l == 0 else {}
    eff_map = _parse_git_config_null(out_e) if rc_e == 0 else {}
    glb_map = _parse_git_config_null(out_g) if rc_g == 0 else {}
    local_vals = {k: loc_map.get(k.lower(), "") for k in _ALLOWED_LOCAL_CONFIG_KEYS}
    effective_vals = {k: eff_map.get(k.lower(), "") for k in _ALLOWED_LOCAL_CONFIG_KEYS}
    cred_helper = eff_map.get("credential.https://github.com.helper", "") or eff_map.get("credential.helper", "")
    return {
        "ok": True,
        "local": local_vals,
        "effective": effective_vals,
        "global_author": {
            "name": glb_map.get("user.name", ""),
            "email": glb_map.get("user.email", ""),
        },
        "credential_helper": cred_helper,
        "keys": list(_ALLOWED_LOCAL_CONFIG_KEYS),
    }


def git_ls_files(target_dir: str | Path, *, limit: int = 800) -> dict[str, Any]:
    """Return tracked repository file paths for Blame path autocomplete."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rc, out, ferr = _run_git(root, ["ls-files"])
    if rc != 0:
        return {"ok": False, "error": (ferr or "git ls-files failed").strip()}
    cap = max(1, min(int(limit or 800), 2000))
    files = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return {"ok": True, "files": files[:cap], "total": len(files), "truncated": len(files) > cap}


def git_local_config_set(target_dir: str | Path, entries: dict[str, Any]) -> dict[str, Any]:
    """Update allowlisted repository-local git config keys (empty value unsets local override)."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    if not isinstance(entries, dict):
        return {"ok": False, "error": "Invalid config entries"}
    updated: list[str] = []
    for k, v in entries.items():
        if k not in _ALLOWED_LOCAL_CONFIG_KEYS:
            return {"ok": False, "error": f"Config key not allowed: {k}"}
        val = str(v if v is not None else "").strip()
        if not val:
            _run_git(root, ["config", "--local", "--unset-all", k])
        else:
            rc, _, e = _run_git(root, ["config", "--local", k, val])
            if rc != 0:
                return {"ok": False, "error": (e or f"Failed to set {k}").strip()}
        updated.append(k)
    res = git_local_config_get(root)
    res["updated"] = updated
    return res


# ── 7. Patch Export & Apply ──────────────────────────────────────────────────

def git_patch_export(
    target_dir: str | Path,
    *,
    sha: str = "",
    staged: bool = False,
) -> dict[str, Any]:
    """Export a unified .patch from a specific commit, staged index, or working tree."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    ref = str(sha or "").strip()
    if ref:
        if not _valid_ref(ref):
            return {"ok": False, "error": "Invalid commit SHA"}
        rc, out, perr = _run_git(root, ["format-patch", "-1", "--stdout", ref])
        filename = f"{ref[:10]}.patch"
    elif staged:
        rc, out, perr = _run_git(root, ["-c", "core.quotepath=false", "diff", "--cached"])
        filename = "staged.patch"
    else:
        rc, out, perr = _run_git(root, ["-c", "core.quotepath=false", "diff"])
        filename = "working-tree.patch"
    if rc != 0:
        return {"ok": False, "error": (perr or "Patch export failed").strip()}
    return {"ok": True, "filename": filename, "patch": out, "bytes": len(out.encode("utf-8"))}


def git_patch_apply(
    target_dir: str | Path,
    patch_text: str,
    *,
    check_only: bool = False,
) -> dict[str, Any]:
    """Check (`--check`) or apply a unified patch text safely via temporary file."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    text = str(patch_text or "")
    if not text.strip():
        return {"ok": False, "error": "Patch content is empty"}
    if not text.endswith("\n"):
        text += "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".patch", encoding="utf-8", delete=False) as tf:
        tf.write(text)
        tmp_path = Path(tf.name)
    try:
        args = ["apply", "--stat", "--check", str(tmp_path)] if check_only else ["apply", str(tmp_path)]
        rc, out, perr = _run_git(root, args)
        if rc != 0:
            return {"ok": False, "check_only": check_only, "error": (perr or out or "git apply failed").strip()}
        return {
            "ok": True,
            "check_only": check_only,
            "message": (out or ("Patch applies cleanly" if check_only else "Patch applied successfully")).strip(),
        }
    finally:
        tmp_path.unlink(missing_ok=True)


# ── 8. Submodule & Worktree Management ───────────────────────────────────────

def git_submodule_worktree(
    target_dir: str | Path,
    *,
    action: str = "list",
    path: str = "",
    branch: str = "",
) -> dict[str, Any]:
    """Inspect or manage Git submodules and worktrees."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    act = str(action or "list").strip().lower()

    if act == "submodule_update":
        rc, out, serr = _run_git(root, ["submodule", "update", "--init", "--recursive"], timeout=120)
        if rc != 0:
            return {"ok": False, "error": (serr or out or "submodule update failed").strip()}
    elif act == "worktree_add":
        wt_raw = str(path or "").strip()
        br = str(branch or "").strip()
        if not wt_raw or wt_raw.startswith("-"):
            return {"ok": False, "error": "Invalid worktree path"}
        wt_path = Path(wt_raw).expanduser()
        if not wt_path.is_absolute():
            wt_path = (root.parent / wt_path).resolve()
        else:
            wt_path = wt_path.resolve()
        if wt_path.exists() and (wt_path.is_file() or any(wt_path.iterdir())):
            return {"ok": False, "error": "Target worktree path already exists and is not empty"}
        args = ["worktree", "add", str(wt_path)]
        if br:
            if not _valid_ref(br):
                return {"ok": False, "error": "Invalid branch name"}
            args.append(br)
        rc, out, werr = _run_git(root, args)
        if rc != 0:
            return {"ok": False, "error": (werr or out or "git worktree add failed").strip()}
    elif act == "worktree_remove":
        wt_raw = str(path or "").strip()
        if not wt_raw or wt_raw.startswith("-"):
            return {"ok": False, "error": "Invalid worktree path"}
        req_p = Path(wt_raw).expanduser()
        req_resolved = req_p.resolve() if req_p.is_absolute() else (root.parent / req_p).resolve()
        rc_chk, out_chk, _ = _run_git(root, ["worktree", "list", "--porcelain"])
        registered: set[Path] = set()
        if rc_chk == 0:
            for ln in out_chk.splitlines():
                if ln.startswith("worktree "):
                    wp = Path(ln[9:].strip()).resolve()
                    if wp != root:
                        registered.add(wp)
        if req_resolved not in registered:
            return {"ok": False, "error": "Worktree path is not a registered linked worktree"}
        rc, out, werr = _run_git(root, ["worktree", "remove", str(req_resolved)])
        if rc != 0:
            return {"ok": False, "error": (werr or out or "git worktree remove failed").strip()}
    elif act != "list":
        return {"ok": False, "error": f"Unsupported action: {action}"}

    # Collect current submodules
    submodules: list[dict[str, str]] = []
    if (root / ".gitmodules").is_file():
        rc_s, out_s, _ = _run_git(root, ["submodule", "status"])
        if rc_s == 0:
            for line in out_s.splitlines():
                if not line.strip():
                    continue
                prefix = line[0] if line[0] in ("-", "+", "U", " ") else " "
                rest = line[1:].strip().split()
                if len(rest) >= 2:
                    submodules.append({
                        "state": prefix.strip() or "clean",
                        "sha": rest[0][:10],
                        "path": rest[1],
                        "describe": " ".join(rest[2:]).strip("()"),
                    })

    # Collect current worktrees
    worktrees: list[dict[str, Any]] = []
    rc_w, out_w, _ = _run_git(root, ["worktree", "list", "--porcelain"])
    if rc_w == 0:
        cur: dict[str, Any] = {}
        for line in out_w.splitlines():
            if not line.strip():
                if cur:
                    worktrees.append(cur)
                    cur = {}
                continue
            if line.startswith("worktree "):
                cur["path"] = line[9:].strip()
                cur["is_main"] = Path(cur["path"]).resolve() == root
            elif line.startswith("HEAD "):
                cur["head"] = line[5:].strip()[:10]
            elif line.startswith("branch "):
                cur["branch"] = line[7:].strip().replace("refs/heads/", "")
            elif line == "detached":
                cur["branch"] = "(detached)"
            elif line == "bare":
                cur["bare"] = True
        if cur:
            worktrees.append(cur)

    return {"ok": True, "submodules": submodules, "worktrees": worktrees}




# ── 9. Hunk-Level Partial Staging (Stage / Unstage Hunk) ─────────────────────

def git_apply_hunk(
    target_dir: str | Path,
    patch_text: str,
    *,
    reverse: bool = False,
) -> dict[str, Any]:
    """Stage (or unstage with reverse=True) a single unified diff hunk via git apply --cached."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    text = str(patch_text or "")
    if not text.strip():
        return {"ok": False, "error": "Hunk patch is empty"}
    if not text.endswith("\n"):
        text += "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".patch", encoding="utf-8", delete=False) as tf:
        tf.write(text)
        tmp_path = Path(tf.name)
    try:
        args = ["apply", "--cached", "--unidiff-zero"]
        if reverse:
            args.append("--reverse")
        args.append(str(tmp_path))
        rc, out, perr = _run_git(root, args)
        if rc != 0:
            return {"ok": False, "error": (perr or out or "git apply --cached failed").strip()}
        return {"ok": True, "reverse": bool(reverse), "message": "Unstaged hunk" if reverse else "Staged hunk"}
    finally:
        tmp_path.unlink(missing_ok=True)


# ── 10. Git Bisect Binary Search ─────────────────────────────────────────────

def git_bisect_action(
    target_dir: str | Path,
    action: str = "status",
    *,
    bad_ref: str = "HEAD",
    good_ref: str = "",
) -> dict[str, Any]:
    """Manage a git bisect session: status, start, good, bad, skip, or reset."""
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    git_dir = root / ".git"
    if git_dir.is_file():
        first = git_dir.read_text(encoding="utf-8", errors="ignore").strip()
        if first.lower().startswith("gitdir:"):
            cand = Path(first.split(":", 1)[1].strip())
            git_dir = cand if cand.is_absolute() else (root / cand).resolve()

    act = str(action or "status").strip().lower()
    msg = ""
    if act == "start":
        bad = str(bad_ref or "HEAD").strip() or "HEAD"
        good = str(good_ref or "").strip()
        if not _valid_ref(bad) or not _valid_ref(good):
            return {"ok": False, "error": "Both bad_ref and good_ref are required"}
        rc, out, berr = _run_git(root, ["bisect", "start", bad, good])
        if rc != 0:
            return {"ok": False, "error": (berr or out or "git bisect start failed").strip()}
        msg = (out or berr).strip()
    elif act in ("good", "bad", "skip", "reset"):
        rc, out, berr = _run_git(root, ["bisect", act])
        if rc != 0:
            return {"ok": False, "error": (berr or out or f"git bisect {act} failed").strip()}
        msg = (out or berr).strip()
    elif act != "status":
        return {"ok": False, "error": f"Unsupported bisect action: {action}"}

    active = (git_dir / "BISECT_LOG").exists()
    log_text = ""
    if active:
        rc_l, out_l, _ = _run_git(root, ["bisect", "log"])
        if rc_l == 0:
            log_text = out_l.strip()
    rc_h, cur_sha, _ = _run_git(root, ["rev-parse", "--short", "HEAD"])
    rc_s, cur_subj, _ = _run_git(root, ["log", "-1", "--pretty=format:%s"])
    return {
        "ok": True,
        "active": active,
        "action": act,
        "message": msg,
        "current_sha": cur_sha.strip() if rc_h == 0 else "",
        "current_subject": cur_subj.strip() if rc_s == 0 else "",
        "log": log_text,
    }


# ── Unified POST Dispatcher for Extended Routes ──────────────────────────────

def handle_git_workbench_ext_post(
    handler: Any,
    path: str,
    data: dict[str, Any],
    *,
    default_root: Path,
) -> bool:
    """Handle extended /api/git-wb/* POST routes. Returns True if handled."""
    target = str(data.get("target_dir") or default_root).strip() or str(default_root)

    if path == "/api/git-wb/compare-refs":
        res = git_compare_refs(
            target,
            str(data.get("base_ref") or ""),
            str(data.get("head_ref") or "HEAD"),
            file_path=str(data.get("file_path") or ""),
            max_commits=int(data.get("max_commits") or 120),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/file-blame":
        res = git_file_blame(
            target,
            str(data.get("path") or ""),
            rev=str(data.get("rev") or "HEAD"),
            max_lines=int(data.get("max_lines") or 600),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/restore-file-at-commit":
        res = git_restore_file_at_commit(target, str(data.get("sha") or ""), str(data.get("path") or ""))
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/reset-commit":
        res = git_reset_commit(target, str(data.get("sha") or ""), mode=str(data.get("mode") or "mixed"))
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/reflog":
        res = git_reflog(target, limit=int(data.get("limit") or 60))
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/branch-rebase":
        res = git_branch_rebase(target, str(data.get("onto") or data.get("name") or ""))
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/continue-op":
        res = git_continue_op(target)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/remote-list":
        res = git_remote_list(target)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/remote-action":
        res = git_remote_action(
            target,
            str(data.get("action") or ""),
            str(data.get("name") or ""),
            str(data.get("url") or ""),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/config-get":
        res = git_local_config_get(target)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/config-set":
        res = git_local_config_set(target, data.get("entries") if isinstance(data.get("entries"), dict) else {})
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/patch-export":
        res = git_patch_export(target, sha=str(data.get("sha") or ""), staged=bool(data.get("staged")))
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/patch-apply":
        res = git_patch_apply(target, str(data.get("patch") or ""), check_only=bool(data.get("check_only")))
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/submodule-worktree":
        res = git_submodule_worktree(
            target,
            action=str(data.get("action") or "list"),
            path=str(data.get("path") or ""),
            branch=str(data.get("branch") or ""),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/apply-hunk":
        res = git_apply_hunk(target, str(data.get("patch") or ""), reverse=bool(data.get("reverse")))
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/git-wb/ls-files":
        res = git_ls_files(target, limit=int(data.get("limit") or 800))
        _send_ext_json(handler, res)
        return True

    if path == "/api/git-wb/bisect":
        res = git_bisect_action(
            target,
            str(data.get("action") or "status"),
            bad_ref=str(data.get("bad_ref") or "HEAD"),
            good_ref=str(data.get("good_ref") or ""),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True

    return False
