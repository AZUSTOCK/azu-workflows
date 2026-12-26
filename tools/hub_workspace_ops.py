"""Hub workspace operations: quick-open (Explorer/VS Code), cross-repo search, .env editor & Port monitor."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from tools import site_preview, tool_runtime

_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".azu-backups", "dist", "build"}
_TEXT_EXTS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json", ".yml", ".yaml",
    ".md", ".txt", ".toml", ".ini", ".cfg", ".sh", ".bat", ".ps1", ".env", ".example",
}
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        key = k.strip()
        if key.startswith("export "):
            key = key[7:].strip()
        if _ENV_KEY_RE.match(key):
            out[key] = v.strip()
    return out


def env_inspect(target_dir: Path) -> dict[str, Any]:
    """Compare .env against .env.example/.env.sample and verify .gitignore protection."""
    env_p = target_dir / ".env"
    ex_p = target_dir / ".env.example"
    if not ex_p.is_file() and (target_dir / ".env.sample").is_file():
        ex_p = target_dir / ".env.sample"
    env_map = _parse_env_file(env_p)
    ex_map = _parse_env_file(ex_p)
    all_keys = list(dict.fromkeys([*ex_map.keys(), *env_map.keys()]))
    items: list[dict[str, Any]] = []
    for k in all_keys:
        in_ex = k in ex_map
        in_env = k in env_map
        val = env_map.get(k, "")
        if in_ex and not in_env:
            status = "missing"
        elif in_env and not in_ex:
            status = "extra"
        elif not val:
            status = "empty"
        else:
            status = "ok"
        items.append({
            "key": k,
            "value": val,
            "example": ex_map.get(k, ""),
            "status": status,
        })
    ignored = False
    rc, _, _ = tool_runtime.run_git(target_dir, ["check-ignore", "-q", ".env"], timeout=4)
    if rc == 0:
        ignored = True
    return {
        "ok": True,
        "target_dir": str(target_dir),
        "has_env": env_p.is_file(),
        "has_example": ex_p.is_file(),
        "example_name": ex_p.name if ex_p.is_file() else ".env.example",
        "git_ignored": ignored,
        "items": items,
    }


def env_save(target_dir: Path, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Write validated key/value pairs to repository .env file."""
    if not isinstance(entries, list):
        return {"ok": False, "error": "Invalid entries list"}
    lines: list[str] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        k = str(item.get("key") or "").strip()
        v = str(item.get("value") if item.get("value") is not None else "")
        if not k:
            continue
        if not _ENV_KEY_RE.match(k):
            return {"ok": False, "error": f"Invalid env key: {k}"}
        if "\n" in v or "\r" in v:
            return {"ok": False, "error": f"Env value for {k} cannot contain newlines"}
        lines.append(f"{k}={v}")
    env_p = target_dir / ".env"
    env_p.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8", newline="\n")
    res = env_inspect(target_dir)
    res["saved_count"] = len(lines)
    return res


def cross_repo_search(
    repos: list[dict[str, Any]],
    query: str,
    *,
    is_regex: bool = False,
    case_sensitive: bool = False,
    max_matches: int = 120,
) -> dict[str, Any]:
    """Search for a keyword or regex pattern across tracked repositories."""
    q = str(query or "").strip()
    if not q:
        return {"ok": False, "error": "Search query is required"}
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        pat = re.compile(q if is_regex else re.escape(q), flags)
    except re.error as exc:
        return {"ok": False, "error": f"Invalid regex: {exc}"}
    cap = max(1, min(int(max_matches or 120), 300))
    valid_repos: list[tuple[Path, str]] = []
    for rp in repos:
        root = Path(str(rp.get("path") or "")).resolve()
        if root.is_dir():
            valid_repos.append((root, str(rp.get("name") or root.name)))

    def _search_one_repo(item: tuple[Path, str]) -> tuple[list[dict[str, Any]], bool]:
        root, rname = item
        local_matches: list[dict[str, Any]] = []
        local_trunc = False
        # Fast path: use `git grep` for Git repos (C-level speed, respects .gitignore, O(1) Python RAM)
        if (root / ".git").exists():
            g_args = ["-c", "core.quotepath=false", "grep", "-n", "-I", "--untracked", "-E" if is_regex else "-F"]
            if not case_sensitive:
                g_args.append("-i")
            g_args.extend(["-e", q])
            rc_g, out_g, _ = tool_runtime.run_git(root, g_args, timeout=12)
            if rc_g in (0, 1):
                for raw_ln in out_g.splitlines():
                    p1 = raw_ln.find(":")
                    p2 = raw_ln.find(":", p1 + 1) if p1 > 0 else -1
                    if p1 > 0 and p2 > p1 and raw_ln[p1 + 1:p2].isdigit():
                        local_matches.append({
                            "repo": rname,
                            "repo_path": str(root),
                            "rel_path": raw_ln[:p1],
                            "line": int(raw_ln[p1 + 1:p2]),
                            "snippet": raw_ln[p2 + 1:].strip()[:180],
                        })
                        if len(local_matches) >= cap:
                            local_trunc = True
                            break
                return local_matches, local_trunc
        # Streaming line-by-line fallback for non-Git directories (avoids loading entire files into RAM)
        for cur_dir, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".git")]
            for fn in files:
                fp = Path(cur_dir) / fn
                if fp.suffix.lower() not in _TEXT_EXTS and fp.name not in (".env", ".gitignore", "Dockerfile", "Makefile"):
                    continue
                try:
                    if fp.stat().st_size > 512 * 1024:
                        continue
                    rel = str(fp.relative_to(root)).replace("\\", "/")
                    with fp.open("r", encoding="utf-8", errors="ignore") as fh:
                        for lineno, line in enumerate(fh, 1):
                            if pat.search(line):
                                local_matches.append({
                                    "repo": rname,
                                    "repo_path": str(root),
                                    "rel_path": rel,
                                    "line": lineno,
                                    "snippet": line.strip()[:180],
                                })
                                if len(local_matches) >= cap:
                                    local_trunc = True
                                    break
                except OSError:
                    continue
                if local_trunc:
                    break
            if local_trunc:
                break
        return local_matches, local_trunc

    matches: list[dict[str, Any]] = []
    scanned_repos = len(valid_repos)
    truncated = False
    if len(valid_repos) > 1:
        with ThreadPoolExecutor(max_workers=min(6, len(valid_repos))) as pool:
            per_repo_results = list(pool.map(_search_one_repo, valid_repos))
    else:
        per_repo_results = [_search_one_repo(vr) for vr in valid_repos]
    for repo_matches, repo_trunc in per_repo_results:
        if repo_trunc:
            truncated = True
        remaining = cap - len(matches)
        if remaining <= 0:
            if repo_matches:
                truncated = True
            break
        if len(repo_matches) > remaining:
            matches.extend(repo_matches[:remaining])
            truncated = True
            break
        matches.extend(repo_matches)
    return {
        "ok": True,
        "query": q,
        "scanned_repos": scanned_repos,
        "count": len(matches),
        "truncated": truncated,
        "matches": matches,
    }


def quick_open_repo(target_dir: Path, action: str) -> dict[str, Any]:
    """Open repository in OS file explorer or VS Code (or delegate preview to site_preview)."""
    act = str(action or "").strip().lower()
    key = str(target_dir.resolve())
    if act == "explorer":
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(target_dir))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target_dir)])
            else:
                subprocess.Popen(["xdg-open", str(target_dir)])
            return {"ok": True, "action": "explorer", "path": key}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
    if act == "vscode":
        code_bin = shutil.which("code") or shutil.which("code.cmd")
        if not code_bin:
            return {"ok": False, "error": "VS Code CLI ('code') was not found in PATH."}
        try:
            subprocess.Popen([code_bin, str(target_dir)])
            return {"ok": True, "action": "vscode", "path": key}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
    if act == "preview_start":
        return site_preview.start_background_preview(target_dir)
    if act == "preview_stop":
        return site_preview.stop_background_preview()
    return {"ok": False, "error": f"Unsupported quick-open action: {action}"}


def list_runtime_ports(subprocs_dict: dict[str, dict[str, Any]], hub_lock: threading.Lock) -> dict[str, Any]:
    """Return active Hub subprocess tools and site_preview background server with PID & Port."""
    items: list[dict[str, Any]] = []
    with hub_lock:
        for tid, rec in list(subprocs_dict.items()):
            proc = rec.get("proc")
            alive = proc is not None and proc.poll() is None
            url = str(rec.get("url") or "")
            m_port = re.search(r":(\d+)", url)
            items.append({
                "id": tid,
                "kind": "tool",
                "pid": proc.pid if proc is not None else 0,
                "port": int(m_port.group(1)) if m_port else 0,
                "url": url,
                "alive": alive,
            })
    prev = site_preview.get_background_preview_status()
    if prev:
        items.append({
            "id": "site-preview",
            "label": f"preview:{Path(prev['root']).name}" if prev.get("root") else "site-preview",
            "kind": "preview",
            "pid": os.getpid(),
            "port": int(prev.get("port") or 0),
            "url": str(prev.get("url") or ""),
            "alive": True,
        })
    return {"ok": True, "items": items}


def handle_hub_workspace_ops_post(
    handler: Any,
    req_path: str,
    body: dict[str, Any],
    *,
    root_dir: Path,
    hub_module: Any,
) -> bool:
    """Dispatch Phase-3 Hub workspace ops /api/hub/* POST endpoints."""
    if req_path == "/api/hub/quick-open":
        eff = hub_module._resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or ""))
        res = quick_open_repo(eff, str(body.get("action") or ""))
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/cross-search":
        repos = hub_module.list_backup_target_repos(root_dir, allow_tracked=True)
        res = cross_repo_search(
            repos,
            str(body.get("query") or ""),
            is_regex=bool(body.get("is_regex", False)),
            case_sensitive=bool(body.get("case_sensitive", False)),
            max_matches=int(body.get("max_matches") or 120),
        )
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/env-inspect":
        eff = hub_module._resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or ""))
        tool_runtime.send_json(handler, env_inspect(eff))
        return True
    if req_path == "/api/hub/env-save":
        eff = hub_module._resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or ""))
        res = env_save(eff, body.get("entries") if isinstance(body.get("entries"), list) else [])
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/runtime-ports":
        tool_runtime.send_json(handler, list_runtime_ports(hub_module._HUB_SUBPROCS, hub_module._HUB_LOCK))
        return True
    if req_path == "/api/hub/runtime-stop":
        kind = str(body.get("kind") or "tool").strip().lower()
        item_id = str(body.get("id") or "").strip()
        if kind == "preview":
            res = site_preview.stop_background_preview()
        else:
            res = hub_module.stop_hub_subproc_tool(item_id)
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    return False
