r"""Universal Project Hub launcher powered by azu-workflows hub.html (stdlib only).

Usage:
    python -m tools.project_hub --root "C:\Projects\azustock.github.io"
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hub_server  # noqa: E402
import tool_runtime  # noqa: E402

HUB_HTML_PATH = TOOLS_DIR / "hub.html"


def _load_target_hub_config(project_root: Path) -> dict:
    cfg_path = project_root / "tools" / "hub_config.json"
    cfg = hub_server.load_hub_config(cfg_path)
    if not cfg_path.is_file():
        cfg["brand"] = f"{project_root.name.upper()} HUB"
        cfg["title"] = f"{project_root.name} Local Tools Hub"
        cfg["subtitle"] = "Managed by azu-workflows Universal Project Hub."
        guide_dir = project_root / "guide"
        if guide_dir.is_dir():
            cfg["guides"] = [
                {"file": f"guide/{p.name}", "title": p.stem.replace("_", " ").title(), "summary": f"guide/{p.name}"}
                for p in sorted(guide_dir.glob("*.md"), key=lambda x: x.name.lower())
            ]
    return cfg



_WF_HUB_PROC: dict = {"proc": None, "url": ""}




_detect_repo_full_name = tool_runtime.detect_github_slug


def _detect_repo_builtin_tools(proj: Path, existing_tools: list[dict]) -> list[dict]:
    """Auto-append single-repo Version Log Studio & Discord Embed Studio tabs when enabled in target repo."""
    existing_ids = {str(t.get("id") or "") for t in existing_tools}
    wf_dir = proj / ".github" / "workflows"
    wf_text = ""
    if wf_dir.is_dir():
        for yf in wf_dir.glob("*.yml"):
            try:
                wf_text += "\n" + yf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                pass
    has_logs = (proj / "logs").is_dir() or (proj / "log").is_dir() or ("reusable-log-release" in wf_text)
    has_discord = ("reusable-discord-release" in wf_text) or ("DISCORD_WEBHOOK" in wf_text)

    added: list[dict] = []
    next_num = len(existing_tools) + 1
    if has_logs and "azu_version_log" not in existing_ids and "version-log" not in existing_ids:
        added.append({
            "id": "azu_version_log",
            "num": str(next_num),
            "name": "Version & Release Log",
            "tag": "Logs",
            "mode": "route",
            "url": "/version-log",
            "desc": "Manage release logs, version tracking, and Discord Embed styles for this repository.",
            "paths": ["logs"],
        })
        next_num += 1
    if has_discord and not has_logs and "azu_embed_studio" not in existing_ids and "embed-studio" not in existing_ids:
        added.append({
            "id": "azu_embed_studio",
            "num": str(next_num),
            "name": "Discord Embed Studio",
            "tag": "Discord",
            "mode": "route",
            "url": "/embed-studio",
            "desc": "Customize Discord release embed style and preview for this repository only.",
            "paths": [".github/workflows"],
        })
    return added


def _start_workflows_hub() -> dict:
    """Start (or reuse) azu-workflows' own Hub server on a free local port."""
    import socket
    import subprocess
    import time

    proc = _WF_HUB_PROC.get("proc")
    if proc is not None and proc.poll() is None and _WF_HUB_PROC.get("url"):
        return {"ok": True, "url": _WF_HUB_PROC["url"], "reused": True}

    port = tool_runtime.find_open_port("127.0.0.1", 8788)
    cmd = [sys.executable, "-m", "tools.init_workflow", "--port", str(port), "--no-open"]
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen(
        cmd,
        cwd=str(WF_ROOT),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 8.0
    ready = False
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"azu-workflows Hub exited early (code {proc.returncode})")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                ready = True
                break
        except OSError:
            time.sleep(0.05)
    if not ready:
        raise RuntimeError("Timed out starting azu-workflows Hub")
    url = f"http://127.0.0.1:{port}/"
    _WF_HUB_PROC["proc"] = proc
    _WF_HUB_PROC["url"] = url
    return {"ok": True, "url": url, "reused": False}


def create_project_hub_handler(project_root: Path):
    proj = project_root.resolve()
    cfg_path = proj / "tools" / "hub_config.json"

    class ProjectHubHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send_json(self, obj, status=HTTPStatus.OK):
            tool_runtime.send_json(self, obj, status=int(status))

        def _send_html(self, raw: bytes):
            tool_runtime.send_bytes(self, raw, "text/html; charset=utf-8")

        def do_GET(self):
            parsed = urlsplit(self.path)
            req_path = parsed.path
            qs = parse_qs(parsed.query)
            state = getattr(self.server, "_auto_close_state", None)
            if state is not None:
                tool_runtime.record_heartbeat(state)
            try:
                if req_path in ("/version-log", "/version-log/", "/azu-version-log", "/azu-version-log/"):
                    vls_html = (WF_ROOT / "scripts" / "version_log_studio" / "studio.html").read_text(encoding="utf-8")
                    body = tool_runtime.inject_shared_ui(
                        vls_html.replace("__VLS_API_PREFIX__", "/api/vls").replace("__STUDIO_TOKEN__", "").encode("utf-8"),
                        WF_ROOT,
                    )
                    self._send_html(body)
                    return
                if req_path.startswith("/api/vls/"):
                    from scripts.version_log_studio.studio_server import handle_vls_get
                    from scripts.version_log_studio.version_engine import VersionLogEngine
                    eng = VersionLogEngine(proj, config_store_dir=WF_ROOT / "config" / "projects")
                    sub = req_path[len("/api/vls"):]
                    if sub == "/managed-projects":
                        self._send_json({"ok": True, "projects": [{"name": proj.name, "path": str(proj), "locked": True}], "current": str(proj)})
                        return
                    code, payload = handle_vls_get(eng, sub, qs)
                    self._send_json(payload, HTTPStatus(code))
                    return
                if req_path in ("/embed-studio", "/embed-studio/", "/azu-embed-studio", "/azu-embed-studio/"):
                    emb_bytes = (WF_ROOT / "tools" / "embed_studio.html").read_bytes()
                    body = tool_runtime.inject_shared_ui(emb_bytes, WF_ROOT)
                    self._send_html(body)
                    return
                if req_path in ("/wizard", "/wizard/", "/azu-wizard", "/azu-wizard/"):
                    wiz_bytes = (WF_ROOT / "tools" / "init_workflow.html").read_bytes()
                    body = tool_runtime.inject_shared_ui(wiz_bytes, WF_ROOT)
                    self._send_html(body)
                    return
                if req_path == "/api/wizard-context":
                    self._send_json({
                        "ok": True,
                        "locked_target_dir": str(proj),
                        "repo_name": proj.name,
                        "full_name": _detect_repo_full_name(proj),
                    })
                    return
                if req_path == "/api/config":
                    import discord_release
                    import embed_studio as _es
                    full_name = _detect_repo_full_name(proj)
                    self._send_json({
                        "config": discord_release.load_config(_es.CONFIG_PATH),
                        "config_path": str(_es.CONFIG_PATH.relative_to(WF_ROOT).as_posix()),
                        "backups": _es.list_backups(),
                        "locked_repo": full_name,
                        "tracked_repos": [{
                            "repo_name": proj.name,
                            "full_name": full_name,
                            "target_dir": str(proj),
                            "locked": True,
                        }],
                    })
                    return
                if req_path == "/api/backups":
                    import embed_studio as _es
                    self._send_json({"backups": _es.list_backups()})
                    return
                if req_path in ("/", "/index.html", "/hub", "/hub/"):
                    raw = HUB_HTML_PATH.read_bytes()
                    self._send_html(tool_runtime.inject_shared_ui(raw, WF_ROOT))
                    return
                if req_path in ("/api/hub/status", "/api/hub/state"):
                    cfg = _load_target_hub_config(proj)
                    self._send_json({
                        "ok": True,
                        "brand": cfg.get("brand") or f"{proj.name.upper()} HUB",
                        "title": cfg.get("title") or proj.name,
                        "subtitle": cfg.get("subtitle") or "",
                        "project_root": str(proj),
                        "is_project_hub": True,
                        "tools": [*(cfg.get("tools") or []), *_detect_repo_builtin_tools(proj, cfg.get("tools") or [])],
                        "tasks": [hub_server.hub_task_snapshot(t) for t in (cfg.get("tasks") or [])],
                        "guides": cfg.get("guides") or [],
                    })
                    return
                if req_path == "/api/hub/versions":
                    cfg = _load_target_hub_config(proj)
                    targets = {"hub": ["tools/hub_config.json", "tools/.azu_versions.json", "azu_project_hub.bat"]}
                    for t in (cfg.get("tools") or []):
                        if t.get("id") and t.get("paths"):
                            targets["tool:" + t["id"]] = t["paths"]
                    for g in (cfg.get("guides") or []):
                        if g.get("file"):
                            targets["guide:" + g["file"]] = [g["file"]]
                    res = tool_runtime.resolve_repo_versions(proj, targets)
                    builtins = _detect_repo_builtin_tools(proj, cfg.get("tools") or [])
                    wf_targets = {}
                    for bt in builtins:
                        bid = bt.get("id")
                        if bid == "azu_version_log":
                            wf_targets["tool:azu_version_log"] = ["scripts/version_log_studio"]
                        elif bid == "azu_embed_studio":
                            wf_targets["tool:azu_embed_studio"] = ["tools/embed_studio.py", "tools/embed_studio.html"]
                    if wf_targets:
                        wf_res = tool_runtime.resolve_repo_versions(WF_ROOT, wf_targets)
                        wf_tmap = wf_res.get("targets") or {}
                        if isinstance(res.get("targets"), dict):
                            res["targets"].update(wf_tmap)
                        else:
                            res["targets"] = dict(wf_tmap)
                    self._send_json(res)
                    return
                if req_path == "/api/hub/task-status":
                    tid = (qs.get("id") or [""])[0]
                    cfg = _load_target_hub_config(proj)
                    tdef = next((t for t in (cfg.get("tasks") or []) if t.get("id") == tid), None)
                    if not tdef:
                        self._send_json({"ok": False, "error": f"Unknown task: {tid}"}, HTTPStatus.NOT_FOUND)
                        return
                    self._send_json(hub_server.hub_task_snapshot(tdef))
                    return
                if req_path == "/api/hub/install-status":
                    iid = (qs.get("id") or [""])[0]
                    self._send_json(hub_server.get_pip_install_status(iid))
                    return
                if req_path == "/api/hub/python-envs":
                    raw_p = (qs.get("packages") or [""])[0]
                    pkgs = [x.strip() for x in raw_p.split(",") if x.strip()]
                    self._send_json({"ok": True, "envs": hub_server.discover_python_envs(proj, pkgs)})
                    return
                if req_path == "/api/hub/base-update":
                    from tools import tool_scaffolder
                    self._send_json(tool_scaffolder.preview_sync_azu_base(proj, wf_root=WF_ROOT))
                    return
                if req_path == "/api/hub/guide":
                    rel = (qs.get("file") or [""])[0].strip().lstrip("/")
                    target = (proj / rel).resolve()
                    if not rel or proj not in target.parents or not target.is_file():
                        self._send_json({"ok": False, "error": "Guide not found"}, HTTPStatus.NOT_FOUND)
                        return
                    self._send_json({"ok": True, "file": rel, "content": target.read_text(encoding="utf-8", errors="replace")})
                    return
                if req_path == "/api/registry":
                    full_name = _detect_repo_full_name(proj)
                    self._send_json({"ok": True, "repos": [{"repo_name": proj.name, "full_name": full_name, "target_dir": str(proj)}]})
                    return
                if req_path == "/api/versions":
                    self._send_json(tool_runtime.resolve_repo_versions(WF_ROOT, {"tool": ["tools/embed_studio.py", "tools/embed_studio.html"]}))
                    return
                self._send_json({"ok": False, "error": "Not Found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self):
            parsed = urlsplit(self.path)
            req_path = parsed.path
            state = getattr(self.server, "_auto_close_state", None)
            if req_path == "/api/shutdown":
                self._send_json({"ok": True})
                hub_server.stop_all_hub_subprocs()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if tool_runtime.handle_auto_close_post(self, req_path, state):
                return
            try:
                body = tool_runtime.read_json(self, max_bytes=2 * 1024 * 1024, require_non_empty=False)
                if not isinstance(body, dict):
                    body = {}
                if req_path == "/api/ping":
                    if state is not None:
                        tool_runtime.record_heartbeat(state, body)
                    self._send_json({"ok": True})
                    return
                if state is not None:
                    tool_runtime.record_heartbeat(state)
                if req_path in ("/api/hub/start-tool", "/api/hub/tool-start"):
                    tid = str(body.get("id") or "")
                    self._send_json(hub_server.start_hub_subproc_tool(tid, root_dir=proj, config_path=cfg_path))
                    return
                if req_path in ("/api/hub/stop-tool", "/api/hub/tool-stop"):
                    tid = str(body.get("id") or "")
                    self._send_json(hub_server.stop_hub_subproc_tool(tid))
                    return
                if req_path in ("/api/hub/run-task", "/api/hub/task-start"):
                    tid = str(body.get("id") or "")
                    extra_env = hub_server.extract_safe_task_env(body)
                    self._send_json(hub_server.start_hub_task(tid, root_dir=proj, extra_env=extra_env, config_path=cfg_path))
                    return
                if req_path in ("/api/hub/stop-task", "/api/hub/task-stop"):
                    tid = str(body.get("id") or "")
                    self._send_json(hub_server.stop_hub_task(tid, config_path=cfg_path))
                    return
                if req_path in ("/api/hub/clear-task", "/api/hub/task-clear"):
                    tid = str(body.get("id") or "")
                    self._send_json(hub_server.clear_hub_task(tid, config_path=cfg_path))
                    return
                if req_path == "/api/hub/install-packages":
                    pkgs = body.get("packages") if isinstance(body.get("packages"), list) else []
                    if body.get("stream", True):
                        self._send_json(hub_server.start_pip_install(pkgs, root_dir=proj, python_exe=body.get("python_executable")))
                    else:
                        self._send_json(hub_server.install_python_packages(pkgs))
                    return
                if req_path == "/api/hub/set-python":
                    exe = str(body.get("python_executable") or "")
                    self._send_json(hub_server.set_project_python_override(proj, exe))
                    return
                if req_path == "/api/hub/base-sync":
                    from tools import tool_scaffolder
                    sel = body.get("selected_files") if isinstance(body.get("selected_files"), list) else None
                    packs = body.get("packs") if isinstance(body.get("packs"), list) else None
                    self._send_json(tool_scaffolder.sync_azu_base_to_project(proj, wf_root=WF_ROOT, packs=packs, selected_files=sel))
                    return
                if req_path == "/api/hub/open-workflows-hub":
                    self._send_json(_start_workflows_hub())
                    return
                if req_path.startswith("/api/vls/"):
                    from scripts.version_log_studio.studio_server import handle_vls_post
                    from scripts.version_log_studio.version_engine import VersionLogEngine
                    sub = req_path[len("/api/vls"):]
                    if sub == "/switch-project":
                        self._send_json({"ok": False, "error": "Locked to current repository."}, HTTPStatus.FORBIDDEN)
                        return
                    eng = VersionLogEngine(proj, config_store_dir=WF_ROOT / "config" / "projects")
                    code, payload = handle_vls_post(eng, sub, body, wf_root=WF_ROOT)
                    self._send_json(payload, HTTPStatus(code))
                    return
                if req_path in ("/api/repo-context", "/api/load-local-log") and not body.get("target_dir"):
                    body = {**body, "target_dir": str(proj)}
                import embed_studio as _es
                if _es.handle_embed_post(self, req_path, body):
                    return
                import init_workflow as _iw
                if _iw.handle_wizard_post(self, req_path, body, locked_target_dir=proj):
                    return
                self._send_json({"ok": False, "error": "Not Found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return ProjectHubHandler


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="AZUSTOCK Universal Project Hub")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Target repository root directory")
    parser.add_argument("--port", type=int, default=0, help="Port to bind (0 for automatic)")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)
    tool_runtime.record_workflows_root(WF_ROOT)
    proj = args.root.expanduser().resolve()
    if not proj.is_dir():
        print(f"[ERROR] Project directory not found: {proj}", file=sys.stderr)
        return 1

    port = args.port or tool_runtime.find_open_port("127.0.0.1", 8790)
    server = ThreadingHTTPServer(("127.0.0.1", port), create_project_hub_handler(proj))
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"AZUSTOCK Universal Project Hub ({proj.name}) running at {url}", flush=True)
    print("Close the browser tab or press Ctrl+C to stop.", flush=True)

    if not args.no_open and os.environ.get("AZUSTOCK_NO_BROWSER") != "1":
        state = tool_runtime.make_auto_close_state()
        server._auto_close_state = state
        tool_runtime.start_auto_close_watchdog(server, state, f"{proj.name} Hub")
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped Project Hub.")
    finally:
        hub_server.stop_all_hub_subprocs()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
