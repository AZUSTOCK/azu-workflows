r"""Universal Project Hub launcher powered by azu-workflows hub.html (stdlib only).

Usage:
    python -m tools.project_hub --root "C:\Projects\azustock.github.io"
"""
from __future__ import annotations

import argparse
import atexit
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


def _stop_workflows_hub() -> None:
    """Terminate the spawned azu-workflows Hub child process if still running."""
    proc = _WF_HUB_PROC.get("proc")
    _WF_HUB_PROC["proc"] = None
    _WF_HUB_PROC["url"] = ""
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass


atexit.register(_stop_workflows_hub)




_detect_repo_full_name = tool_runtime.detect_github_slug


_BUILTIN_UTILITY_TOOLS: tuple[dict, ...] = (
    {
        "id": "azu_repo_guard",
        "aliases": ("repo-guard", "repo_guard"),
        "name": "Repository Guard",
        "tag": "Guard",
        "category": "guard",
        "url": "/repo-guard",
        "desc": "Scan tracked backups, .env/keys, suspected secrets, and large files with custom forbidden patterns and .repo_guard.json.",
        "html": "repo_guard.html",
        "wf_paths": ["tools/repo_guard.py", "tools/repo_guard.html"],
    },
    {
        "id": "azu_text_inspector",
        "aliases": ("text-inspector", "text_inspector"),
        "name": "Text & Encoding Inspector",
        "tag": "Lint",
        "category": "guard",
        "url": "/text-inspector",
        "desc": "Scan text, Markdown, and JSON for NUL bytes, mixed UTF-16, U+FFFD mojibake, BOM, and unclosed code fences.",
        "html": "text_inspector.html",
        "wf_paths": ["tools/text_inspector.py", "tools/text_inspector.html"],
    },
    {
        "id": "azu_exif_inspector",
        "aliases": ("exif-inspector", "exif_inspector"),
        "name": "EXIF & Copyright Inspector",
        "tag": "Media",
        "category": "media",
        "url": "/exif-inspector",
        "desc": "Inspect JPEG/PNG/WebP/SVG EXIF, GPS, XMP, and copyright tags with backup-protected stripping.",
        "html": "exif_inspector.html",
        "wf_paths": ["tools/exif_inspector.py", "tools/exif_inspector.html"],
    },
    {
        "id": "azu_webp_converter",
        "aliases": ("webp-converter", "webp_converter"),
        "name": "WebP Batch Converter",
        "tag": "Media",
        "category": "media",
        "url": "/webp-converter",
        "desc": "Multi-core batch PNG/JPG/JPEG to WebP converter with _ori protection and pre-overwrite backups.",
        "html": "webp_converter.html",
        "wf_paths": ["tools/webp_converter.py", "tools/webp_converter.html"],
    },
    {
        "id": "azu_shared_library",
        "aliases": ("shared-library", "shared_library", "shared-lib"),
        "name": "Shared Library",
        "tag": "Library",
        "category": "dev",
        "url": "/shared-library",
        "desc": "Browse shared Python/JS utility modules with single-file/ZIP download, dynamic bridge, and diff-gated sync.",
        "html": "shared_lib.html",
        "wf_paths": ["tools/shared_lib.py", "tools/shared_lib.html"],
    },
    {
        "id": "azu_image_tool",
        "aliases": ("image-tool", "image_tool"),
        "name": "Image Crop & Resize Tool",
        "tag": "Media",
        "category": "media",
        "url": "/image-tool",
        "desc": "Offline in-browser image cropping, proportional resizing, safe margins, and multi-format export.",
        "html": "image_tool.html",
        "wf_paths": ["tools/image_tool.py", "tools/image_tool.html"],
    },
)
_BUILTIN_UTILITY_WF_PATHS: dict[str, list[str]] = {
    spec["id"]: list(spec["wf_paths"]) for spec in _BUILTIN_UTILITY_TOOLS
}


def _detect_repo_builtin_tools(proj: Path, existing_tools: list[dict]) -> list[dict]:
    """Auto-append single-repo Version Log / Discord Studio plus shared utility tools available in azu-workflows."""
    existing_ids = {str(t.get("id") or "").strip().lower() for t in existing_tools}
    existing_urls = {str(t.get("url") or "").strip().rstrip("/").lower() for t in existing_tools if t.get("url")}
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
            "category": "release",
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
            "category": "release",
            "mode": "route",
            "url": "/embed-studio",
            "desc": "Customize Discord release embed style and preview for this repository only.",
            "paths": [".github/workflows"],
        })
        next_num += 1
    for spec in _BUILTIN_UTILITY_TOOLS:
        if not (TOOLS_DIR / spec["html"]).is_file():
            continue
        names = {spec["id"].lower(), *(a.lower() for a in spec["aliases"])}
        if (names & existing_ids) or (spec["url"].lower() in existing_urls):
            continue
        added.append({
            "id": spec["id"],
            "num": str(next_num),
            "name": spec["name"],
            "tag": spec["tag"],
            "category": spec["category"],
            "mode": "route",
            "url": spec["url"],
            "desc": spec["desc"],
            "paths": list(spec["wf_paths"]),
        })
        next_num += 1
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


_PROJECT_HUB_STATIC_PAGES: dict[str, tuple[Path, bool | None]] = {
    "/": (HUB_HTML_PATH, None),
    "/index.html": (HUB_HTML_PATH, None),
    "/hub": (HUB_HTML_PATH, None),
    "/embed-studio": (TOOLS_DIR / "embed_studio.html", None),
    "/azu-embed-studio": (TOOLS_DIR / "embed_studio.html", None),
    "/wizard": (TOOLS_DIR / "init_workflow.html", None),
    "/azu-wizard": (TOOLS_DIR / "init_workflow.html", None),
    "/exif-inspector": (TOOLS_DIR / "exif_inspector.html", True),
    "/text-inspector": (TOOLS_DIR / "text_inspector.html", True),
    "/repo-guard": (TOOLS_DIR / "repo_guard.html", True),
    "/image-tool": (TOOLS_DIR / "image_tool.html", False),
    "/webp-converter": (TOOLS_DIR / "webp_converter.html", True),
    "/shared-library": (TOOLS_DIR / "shared_lib.html", True),
    "/azu-shared-library": (TOOLS_DIR / "shared_lib.html", True),
}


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
                    from scripts.version_log_studio.studio_server import handle_vls_get, send_vls_media
                    from scripts.version_log_studio.version_engine import VersionLogEngine
                    eng = VersionLogEngine(proj, config_store_dir=WF_ROOT / "config" / "projects")
                    sub = req_path[len("/api/vls"):]
                    if sub == "/managed-projects":
                        self._send_json({"ok": True, "projects": [{"name": proj.name, "path": str(proj), "locked": True}], "current": str(proj)})
                        return
                    if sub == "/media":
                        send_vls_media(self, eng, qs)
                        return
                    code, payload = handle_vls_get(eng, sub, qs)
                    self._send_json(payload, HTTPStatus(code))
                    return
                static_entry = _PROJECT_HUB_STATIC_PAGES.get("/" if req_path == "/" else req_path.rstrip("/"))
                if static_entry is not None:
                    static_html, inc_css = static_entry
                    if not static_html.is_file():
                        self._send_json({"ok": False, "error": f"Tool page not found: {static_html.name}"}, HTTPStatus.NOT_FOUND)
                        return
                    raw_html = static_html.read_bytes()
                    body = tool_runtime.inject_shared_ui(raw_html, WF_ROOT) if inc_css is None else tool_runtime.inject_shared_ui(raw_html, WF_ROOT, include_base_css=inc_css, include_diff_ui=None)
                    self._send_html(body)
                    return
                if req_path.startswith("/api/lib/"):
                    import shared_lib as _sl
                    if _sl.handle_shared_lib_get(self, req_path, qs, wf_root=WF_ROOT, default_root=proj, locked=True):
                        return
                if req_path.endswith("/default-root"):
                    import init_workflow as _iw
                    if _iw._serve_default_root(self, req_path, default_root=proj):
                        return
                if req_path == "/api/exif/preview":
                    import exif_inspector as _ei
                    _ei.send_exif_preview(self, qs)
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
                if req_path == "/api/hub/status":
                    cfg = _load_target_hub_config(proj)
                    self._send_json({
                        "ok": True,
                        "brand": cfg.get("brand") or f"{proj.name.upper()} HUB",
                        "title": cfg.get("title") or proj.name,
                        "subtitle": cfg.get("subtitle") or "",
                        "project_root": str(proj),
                        "is_project_hub": True,
                        "has_scaffolder": (TOOLS_DIR / "tool_scaffolder.py").is_file(),
                        "has_shared_lib": (TOOLS_DIR / "shared_lib.py").is_file(),
                        "tools": [*(cfg.get("tools") or []), *_detect_repo_builtin_tools(proj, cfg.get("tools") or [])],
                        "tasks": [hub_server.hub_task_snapshot(t) for t in (cfg.get("tasks") or [])],
                        "guides": cfg.get("guides") or [],
                    })
                    return
                if hub_server.dispatch_common_hub_get(
                    self,
                    req_path,
                    qs,
                    root_dir=proj,
                    load_cfg_fn=lambda: _load_target_hub_config(proj),
                    update_root=WF_ROOT,
                ):
                    return
                if req_path == "/api/hub/versions":
                    cfg = _load_target_hub_config(proj)
                    targets = hub_server.build_hub_version_targets(
                        cfg,
                        ["tools/hub_config.json", "tools/.azu_versions.json", "azu_project_hub.bat"],
                    )
                    res = tool_runtime.resolve_repo_versions(proj, targets)
                    builtins = _detect_repo_builtin_tools(proj, cfg.get("tools") or [])
                    wf_targets = {}
                    for bt in builtins:
                        bid = bt.get("id")
                        if bid == "azu_version_log":
                            wf_targets["tool:azu_version_log"] = ["scripts/version_log_studio"]
                        elif bid == "azu_embed_studio":
                            wf_targets["tool:azu_embed_studio"] = ["tools/embed_studio.py", "tools/embed_studio.html"]
                        elif bid in _BUILTIN_UTILITY_WF_PATHS:
                            wf_targets[f"tool:{bid}"] = _BUILTIN_UTILITY_WF_PATHS[bid]
                    if wf_targets:
                        wf_res = tool_runtime.resolve_repo_versions(WF_ROOT, wf_targets)
                        wf_tmap = wf_res.get("targets") or {}
                        if isinstance(res.get("targets"), dict):
                            res["targets"].update(wf_tmap)
                        else:
                            res["targets"] = dict(wf_tmap)
                    self._send_json(res)
                    return
                if req_path == "/api/hub/base-update":
                    try:
                        from tools import tool_scaffolder
                        self._send_json(tool_scaffolder.preview_sync_azu_base(proj, wf_root=WF_ROOT))
                    except ImportError:
                        try:
                            from tools import shared_lib as _sl
                            self._send_json(_sl.preview_project_apply(proj, wf_root=WF_ROOT))
                        except ImportError:
                            self._send_json({"ok": False, "available": False, "error": "Neither tool_scaffolder nor shared_lib is included in this package."}, HTTPStatus.NOT_FOUND)
                    return
                if req_path == "/api/hub/guide":
                    rel = (qs.get("file") or [""])[0].strip().lstrip("/")
                    target = (proj / rel).resolve()
                    if not rel or proj not in target.parents or not target.is_file():
                        self._send_json({"ok": False, "error": "Guide not found"}, HTTPStatus.NOT_FOUND)
                        return
                    self._send_json({"ok": True, "file": rel, "content": target.read_text(encoding="utf-8", errors="replace")})
                    return
                if tool_runtime.dispatch_common_tool_get(
                    self,
                    req_path,
                    qs,
                    guide_path=TOOLS_DIR / "GUIDE.md",
                    registry_root=proj,
                ):
                    return
                if req_path == "/api/versions":
                    self._send_json(tool_runtime.resolve_repo_versions(WF_ROOT, {"tool": ["tools/embed_studio.py", "tools/embed_studio.html"]}))
                    return
                self._send_json({"ok": False, "error": "Not Found"}, HTTPStatus.NOT_FOUND)
            except FileNotFoundError as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self):
            parsed = urlsplit(self.path)
            req_path = parsed.path
            state = getattr(self.server, "_auto_close_state", None)
            if req_path == "/api/shutdown":
                self._send_json({"ok": True})
                hub_server.stop_all_hub_subprocs()
                _stop_workflows_hub()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if tool_runtime.handle_auto_close_post(self, req_path, state):
                return
            try:
                body = tool_runtime.read_json(self, max_bytes=2 * 1024 * 1024, require_non_empty=False)
                if not isinstance(body, dict):
                    body = {}
                if state is not None:
                    tool_runtime.record_heartbeat(state)
                if hub_server.dispatch_common_hub_post(self, req_path, body, root_dir=proj, config_path=cfg_path):
                    return
                if req_path.startswith("/api/lib/"):
                    import shared_lib as _sl
                    lib_res = _sl.handle_shared_lib_post(
                        req_path,
                        body,
                        wf_root=WF_ROOT,
                        default_target_dir=proj,
                        load_registry_fn=lambda: [{"repo_name": proj.name, "target_dir": str(proj)}],
                    )
                    if lib_res is not None:
                        self._send_json(lib_res[1], status=lib_res[0])
                        return
                if req_path == "/api/hub/base-sync":
                    sel = body.get("selected_files") if isinstance(body.get("selected_files"), list) else None
                    packs = body.get("packs") if isinstance(body.get("packs"), list) else None
                    try:
                        from tools import tool_scaffolder
                        self._send_json(tool_scaffolder.sync_azu_base_to_project(proj, wf_root=WF_ROOT, packs=packs, selected_files=sel))
                    except ImportError:
                        try:
                            from tools import shared_lib as _sl
                            self._send_json(_sl.apply_project_sync(proj, wf_root=WF_ROOT, packs=packs, selected_files=sel))
                        except ImportError:
                            self._send_json({"ok": False, "available": False, "error": "Neither tool_scaffolder nor shared_lib is included in this package."}, HTTPStatus.NOT_FOUND)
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
                if req_path == "/api/browse-folder":
                    lang = str(body.get("lang") or "zh-TW")
                    chosen = _iw.open_folder_dialog(str(body.get("initial_dir") or proj), lang=lang)
                    self._send_json({"ok": True, "path": chosen})
                    return
                if _iw.dispatch_utility_tool_post(self, req_path, body, default_root=proj):
                    return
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
        _stop_workflows_hub()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
