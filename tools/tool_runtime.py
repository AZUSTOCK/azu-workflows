"""Shared runtime helpers for azu-workflows local web tools (heartbeat, HTTP, gitignore, version status)."""
from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    from log_utils import find_latest_log_entry  # type: ignore
except Exception:  # pragma: no cover
    find_latest_log_entry = None


# ---------------------------------------------------------------------------
# Smart auto-close (tab-switch safe, multi-tab aware, auto-shutdown on close)
# ---------------------------------------------------------------------------

def make_auto_close_state() -> dict:
    now = time.monotonic()
    return {
        "started_at": now,
        "last_seen": now,
        "client_connected": False,
        "visible": True,
        "bye_at": 0.0,
        "clients": {},
    }


def record_heartbeat(state: dict, payload: dict | None = None) -> None:
    now = time.monotonic()
    state["last_seen"] = now
    state["client_connected"] = True
    visible = state.get("visible", True)
    cid = ""
    if isinstance(payload, dict):
        if "visible" in payload:
            visible = bool(payload["visible"])
            state["visible"] = visible
        cid = str(payload.get("client_id") or "").strip()
    if cid:
        clients = state.setdefault("clients", {})
        prev = clients.get(cid)
        if prev and prev.get("bye_at", 0.0) > 0.0 and not visible and (now - prev["bye_at"]) < 3.0:
            return
        clients[cid] = {"last_seen": now, "visible": visible, "bye_at": 0.0}


def record_client_bye(state: dict, payload: dict | None = None) -> None:
    now = time.monotonic()
    state["bye_at"] = now
    cid = str(payload.get("client_id") or "").strip() if isinstance(payload, dict) else ""
    if cid:
        clients = state.setdefault("clients", {})
        entry = clients.get(cid)
        if entry is not None:
            entry["bye_at"] = now
        else:
            clients[cid] = {"last_seen": 0.0, "visible": True, "bye_at": now}


def _is_client_alive(entry: dict, cur: float) -> bool:
    last_seen = float(entry.get("last_seen", 0.0))
    bye_at = float(entry.get("bye_at", 0.0))
    if bye_at > last_seen and (cur - bye_at) > 2.2:
        return False
    idle_limit = 60.0 if entry.get("visible", True) else 86400.0
    return (cur - last_seen) <= idle_limit


def should_auto_shutdown(state: dict, now: float | None = None) -> bool:
    cur = time.monotonic() if now is None else now
    if not state.get("client_connected"):
        return (cur - state["started_at"]) > 30.0
    clients = state.get("clients")
    if isinstance(clients, dict) and clients:
        return not any(_is_client_alive(entry, cur) for entry in clients.values())
    idle = cur - state["last_seen"]
    bye_at = state.get("bye_at", 0.0)
    if bye_at > state["last_seen"] and (cur - bye_at) > 2.2:
        return True
    idle_limit = 60.0 if state.get("visible", True) else 86400.0
    return idle > idle_limit


def start_auto_close_watchdog(server, state: dict, label: str = "local tool") -> threading.Thread:
    def _watchdog():
        while True:
            time.sleep(0.6)
            if should_auto_shutdown(state):
                print(f"\nBrowser closed — shutting down {label}...")
                server.shutdown()
                return

    t = threading.Thread(target=_watchdog, daemon=True)
    t.start()
    return t


# ---------------------------------------------------------------------------
# Shared local HTTP server utilities
# ---------------------------------------------------------------------------

def find_open_port(host: str, preferred: int) -> int:
    for port in range(preferred, preferred + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"No available port found near {preferred}")


def send_bytes(handler, data: bytes, content_type: str, status: int = HTTPStatus.OK, *, nosniff: bool = False) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    if nosniff:
        handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    try:
        handler.wfile.write(data)
    except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
        pass


def resolve_localized_guide(guide_path: Path | None, lang: str = "") -> Path | None:
    """Resolve localized sibling guide file (e.g. GUIDE.zh-Hant.md) with fallback to English default."""
    if not guide_path:
        return None
    norm = str(lang or "").strip().lower()
    if norm.startswith("zh"):
        zh_cand = guide_path.with_name(f"{guide_path.stem}.zh-Hant{guide_path.suffix}")
        if zh_cand.is_file():
            return zh_cand
    return guide_path


def send_json(handler, payload, status: int = HTTPStatus.OK, *, nosniff: bool = False) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    send_bytes(handler, body, "application/json; charset=utf-8", status=status, nosniff=nosniff)


def read_json(handler, *, max_bytes: int = 2 * 1024 * 1024, require_non_empty: bool = False):
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length > max_bytes or (require_non_empty and length <= 0):
        raise ValueError("Request body size invalid.")
    raw = handler.rfile.read(length) if length > 0 else b"{}"
    return json.loads(raw.decode("utf-8"))


def handle_auto_close_post(handler, path: str, state: dict | None, *, shutdown_server=None) -> bool:
    """Handle /api/heartbeat, /api/client-bye, and /api/shutdown uniformly. Returns True if handled."""
    if path == "/api/heartbeat":
        try:
            data = read_json(handler)
        except ValueError:
            data = {}
        if state is not None:
            record_heartbeat(state, data)
        send_json(handler, {"ok": True})
        return True
    if path == "/api/client-bye":
        try:
            data = read_json(handler)
        except ValueError:
            data = {}
        if state is not None:
            record_client_bye(state, data)
        send_json(handler, {"ok": True})
        return True
    if path == "/api/shutdown":
        send_json(handler, {"ok": True})
        srv = shutdown_server or getattr(handler, "server", None)
        if srv is not None:
            threading.Thread(target=srv.shutdown, daemon=True).start()
        return True
    return False


# ---------------------------------------------------------------------------
# Shared .gitignore helper
# ---------------------------------------------------------------------------

def prune_old_backups(backup_root: Path | str, name_pattern: str, *, keep: int = 5) -> list[str]:
    """Keep only the newest `keep` backup files/directories matching `name_pattern` in `backup_root`."""
    root = Path(backup_root)
    if not root.is_dir() or keep < 0:
        return []
    pat = re.compile(name_pattern)
    matches = sorted((p for p in root.iterdir() if pat.match(p.name)), key=lambda p: p.name, reverse=True)
    removed: list[str] = []
    for stale in matches[keep:]:
        try:
            if stale.is_dir():
                shutil.rmtree(stale)
            else:
                stale.unlink(missing_ok=True)
            removed.append(stale.name)
        except OSError:
            pass
    return removed


def ensure_gitignore_entries(
    target_dir: str | Path,
    entries: list[str],
    *,
    comment: str = "# AZUSTOCK local files",
) -> list[str]:
    if not entries:
        return []
    root = Path(target_dir).expanduser().resolve()
    gi_path = root / ".gitignore"
    existing_text = gi_path.read_text(encoding="utf-8") if gi_path.is_file() else ""
    existing_lines = {line.strip() for line in existing_text.splitlines()}
    to_add = [entry.strip() for entry in entries if entry.strip() and entry.strip() not in existing_lines]
    if not to_add:
        return []
    block = "\n" if existing_text and not existing_text.endswith("\n") else ""
    if existing_text:
        block += "\n"
    block += f"{comment}\n" + "\n".join(to_add) + "\n"
    gi_path.write_text(existing_text + block, encoding="utf-8", newline="\n")
    return to_add


# ---------------------------------------------------------------------------
# Universal repo version resolver
# ---------------------------------------------------------------------------

def _git_output(repo_root: Path, args: list[str]) -> tuple[int, str]:
    if not shutil.which("git") or not (repo_root / ".git").exists():
        return 1, ""
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
        )
        return proc.returncode, (proc.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def detect_base_version(repo_root: Path) -> tuple[str, str | None]:
    """Resolve version cleanly across version.json, logs/, pyproject.toml, package.json, or git tags."""
    ver_json = repo_root / "version.json"
    if ver_json.is_file():
        try:
            v = str(json.loads(ver_json.read_text(encoding="utf-8")).get("version", "")).strip()
            if v:
                return v, None
        except ValueError:
            pass

    if find_latest_log_entry is not None and (repo_root / "logs").is_dir():
        try:
            entry = find_latest_log_entry(repo_root / "logs")
            prefix = entry["detail_path"].parent.name[:1]
            tag_prefix = prefix if prefix in ("v", "V", "U", "u") else "v"
            return f"{tag_prefix}{entry['version']}", str(entry["detail_path"].relative_to(repo_root).as_posix())
        except Exception:
            pass

    pyproject = repo_root / "pyproject.toml"
    if pyproject.is_file():
        m = re.search(r'^version\s*=\s*["\']([^"\']+)["\']', pyproject.read_text(encoding="utf-8", errors="ignore"), re.M)
        if m:
            return m.group(1).strip(), None

    pkg_json = repo_root / "package.json"
    if pkg_json.is_file():
        try:
            v = str(json.loads(pkg_json.read_text(encoding="utf-8")).get("version", "")).strip()
            if v:
                return v, None
        except ValueError:
            pass

    rc, tag_out = _git_output(repo_root, ["describe", "--tags", "--abbrev=0"])
    if rc == 0 and tag_out:
        return tag_out.splitlines()[0].strip(), None
    return "0.0.0", None


def resolve_target_version(
    repo_root: Path,
    paths: list[str],
    base_ver: str,
    log_ref: str | None,
    dirty_paths: set[str],
    in_git: bool,
    latest_tag: str,
) -> dict:
    if not in_git:
        return {"version": base_ver, "status": "local", "label": f"{base_ver} · local"}

    norm_targets = {p.replace("\\", "/").lstrip("./") for p in paths}
    is_dirty = any(
        dp in norm_targets or any(dp.startswith(t.rstrip("/") + "/") for t in norm_targets)
        for dp in dirty_paths
    )
    if is_dirty:
        return {"version": f"{base_ver}-dev", "status": "dev", "label": f"{base_ver}-dev"}

    rc, log_out = _git_output(repo_root, ["log", "-1", "--format=%H|%h|%cs", "--", *paths])
    if rc != 0 or "|" not in log_out:
        return {"version": base_ver, "status": "local", "label": f"{base_ver} · local"}
    full_hash, short_hash, commit_date = log_out.split("|", 2)

    if log_ref:
        rc_log, log_hash = _git_output(repo_root, ["log", "-1", "--format=%H", "--", log_ref])
        if rc_log == 0 and log_hash:
            rc_ahead, ahead = _git_output(repo_root, ["rev-list", "--count", f"{log_hash}..HEAD", "--", *paths])
            if rc_ahead == 0 and ahead.isdigit() and int(ahead) > 0:
                return {"version": f"{base_ver}-dev", "status": "dev", "label": f"{base_ver}-dev ({short_hash})", "commit": short_hash, "date": commit_date}
            return {"version": base_ver, "status": "released", "label": f"{base_ver} ({short_hash})", "commit": short_hash, "date": commit_date}

    if latest_tag:
        rc_ahead, ahead = _git_output(repo_root, ["rev-list", "--count", f"{latest_tag}..HEAD", "--", *paths])
        if rc_ahead == 0 and ahead.isdigit() and int(ahead) > 0:
            return {"version": f"{base_ver}-dev", "status": "dev", "label": f"{base_ver}-dev ({short_hash})", "commit": short_hash, "date": commit_date}
        return {"version": latest_tag, "status": "released", "label": f"{latest_tag} ({short_hash})", "commit": short_hash, "date": commit_date}

    return {"version": base_ver, "status": "released", "label": f"{base_ver} ({short_hash})", "commit": short_hash, "date": commit_date}


def resolve_repo_versions(repo_root: Path, targets: dict[str, list[str]]) -> dict:
    base_ver, log_ref = detect_base_version(repo_root)
    rc_top, _ = _git_output(repo_root, ["rev-parse", "--is-inside-work-tree"])
    in_git = rc_top == 0
    dirty_paths: set[str] = set()
    latest_tag = ""
    if in_git:
        rc_st, st_out = _git_output(repo_root, ["status", "--porcelain"])
        if rc_st == 0 and st_out:
            for line in st_out.splitlines():
                if len(line) > 3:
                    p = line[3:].strip().strip('"')
                    if " -> " in p:
                        p = p.split(" -> ", 1)[1].strip().strip('"')
                    dirty_paths.add(p.replace("\\", "/"))
        rc_tag, tag_out = _git_output(repo_root, ["describe", "--tags", "--abbrev=0"])
        if rc_tag == 0 and tag_out:
            latest_tag = tag_out.splitlines()[0].strip()

    resolved = {
        key: resolve_target_version(repo_root, paths, base_ver, log_ref, dirty_paths, in_git, latest_tag)
        for key, paths in targets.items()
    }
    return {"base_version": base_ver, "targets": resolved}


def _resolve_asset_dir(root_dir: Path | None = None) -> Path:
    here = Path(__file__).resolve().parent
    if (here / 'shared_ui.js').is_file():
        return here
    if root_dir is not None:
        r = Path(root_dir)
        for cand in (r / 'tools' / '_azu_base', r / 'tools'):
            if (cand / 'shared_ui.js').is_file():
                return cand
    return Path(__file__).resolve().parents[1] / 'tools'


def inject_shared_ui(html_bytes: bytes, root_dir: Path | None = None, *, include_base_css: bool = False) -> bytes:
    """Inject global SVG icon registry, shared UI scripts, and optional base_ui.css into tool HTML."""
    if b'data-azu-wf-shared="ui"' in html_bytes:
        return html_bytes
    base = _resolve_asset_dir(root_dir)
    svgs_path = base / 'svgs.json'
    ui_js_path = base / 'shared_ui.js'
    svgs_json = '{}'
    if svgs_path.is_file():
        try:
            svgs_json = json.dumps(json.loads(svgs_path.read_text(encoding='utf-8')), ensure_ascii=False).replace('</', r'<\/')
        except (OSError, ValueError):
            svgs_json = '{}'
    ui_js = ui_js_path.read_text(encoding='utf-8').replace('</script>', r'<\/script>') if ui_js_path.is_file() else ''
    diff_js_path = base / 'diff_ui.js'
    diff_js = diff_js_path.read_text(encoding='utf-8').replace('</script>', r'<\/script>') if diff_js_path.is_file() else ''

    want_css = include_base_css or (b'name="azu-base-ui"' in html_bytes)
    css_tag = ''
    if want_css and (base / 'base_ui.css').is_file():
        css_raw = (base / 'base_ui.css').read_text(encoding='utf-8').replace('</style>', r'<\/style>')
        css_tag = f'<style data-azu-wf-shared="css">{css_raw}</style>'

    i18n_path = base / 'i18n_packs.json'
    i18n_json = '{}'
    if i18n_path.is_file():
        try:
            i18n_json = json.dumps(json.loads(i18n_path.read_text(encoding='utf-8')), ensure_ascii=False).replace('</', r'<\/')
        except (OSError, ValueError):
            i18n_json = '{}'
    snippet = f'{css_tag}<script data-azu-wf-shared="ui">window.AZU_WF_SVGS={svgs_json};window.AZU_I18N_PACKS={i18n_json};{ui_js}\n{diff_js}</script>'.encode('utf-8')
    if b'</head>' in html_bytes:
        return html_bytes.replace(b'</head>', snippet + b'</head>', 1)
    return snippet + html_bytes


def make_tool_handler(
    html_path: Path,
    *,
    root_dir: Path,
    on_get=None,
    on_post=None,
    guide_path: Path | None = None,
    version_targets: dict[str, list[str]] | None = None,
):
    """Create a minimal BaseHTTPRequestHandler with built-in base_ui.css, shared_ui.js, auto-close, versions, and guide."""
    from http.server import BaseHTTPRequestHandler
    from urllib.parse import parse_qs, urlsplit

    html_p = Path(html_path)
    root_p = Path(root_dir).resolve()
    guide_p = Path(guide_path) if guide_path else None
    v_targets = version_targets or {}

    class UniversalToolHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            state = getattr(self.server, "_auto_close_state", None)
            if state is not None:
                record_heartbeat(state)
            if path in ("/", "/index.html"):
                body = inject_shared_ui(html_p.read_bytes(), root_p, include_base_css=True)
                send_bytes(self, body, "text/html; charset=utf-8", nosniff=True)
                return
            if path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
                return
            if path == "/api/versions":
                send_json(self, resolve_repo_versions(root_p, v_targets), nosniff=True)
                return
            if path == "/api/guide":
                req_lang = (qs.get("lang") or [""])[0]
                eff_gp = resolve_localized_guide(guide_p, req_lang)
                content = eff_gp.read_text(encoding="utf-8") if (eff_gp and eff_gp.is_file()) else "# Guide not found"
                send_json(self, {"ok": True, "content": content}, nosniff=True)
                return
            if callable(on_get):
                try:
                    res = on_get(path, qs)
                    if res is not None:
                        code, payload = res
                        send_json(self, payload, status=code, nosniff=True)
                        return
                except Exception as exc:
                    send_json(self, {"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST, nosniff=True)
                    return
            send_json(self, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND, nosniff=True)

        def do_POST(self):
            from urllib.parse import urlsplit
            path = urlsplit(self.path).path
            state = getattr(self.server, "_auto_close_state", None)
            if handle_auto_close_post(self, path, state):
                return
            if state is not None:
                record_heartbeat(state)
            try:
                data = read_json(self)
            except ValueError as exc:
                send_json(self, {"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST, nosniff=True)
                return
            if callable(on_post):
                try:
                    res = on_post(path, data)
                    if res is not None:
                        code, payload = res
                        send_json(self, payload, status=code, nosniff=True)
                        return
                except Exception as exc:
                    send_json(self, {"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST, nosniff=True)
                    return
            if path == "/api/browse-folder":
                init_dir = str((data or {}).get("initial_dir") or root_dir)
                send_json(self, pick_folder_dialog(init_dir, title=f"{title} - Select folder"), nosniff=True)
                return
            send_json(self, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND, nosniff=True)

    return UniversalToolHandler


def pick_folder_dialog(initial_dir: str | Path = "", title: str = "Select folder") -> dict:
    """Open a native tkinter folder picker dialog and return {ok, path}."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root_tk = tk.Tk()
        root_tk.withdraw()
        try:
            root_tk.attributes("-topmost", True)
        except Exception:
            pass
        start = str(initial_dir).strip() if initial_dir else ""
        if not start or not Path(start).is_dir():
            start = str(Path.cwd())
        chosen = filedialog.askdirectory(initialdir=start, title=title)
        root_tk.destroy()
        return {"ok": True, "path": chosen or ""}
    except Exception as exc:
        return {"ok": False, "error": f"Folder picker unavailable: {exc}"}


def serve_tool(
    html_path: Path,
    *,
    root_dir: Path,
    title: str = "Local Tool",
    default_port: int = 8780,
    on_get=None,
    on_post=None,
    guide_path: Path | None = None,
    version_targets: dict[str, list[str]] | None = None,
    argv=None,
) -> int:
    """One-call local web tool server with --port, --no-open, auto-close watchdog, and shared UI injection."""
    import argparse
    import os
    import webbrowser
    from http.server import ThreadingHTTPServer

    ap = argparse.ArgumentParser(description=f"Launch {title}")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=default_port)
    ap.add_argument("--no-open", "--no-browser", dest="no_open", action="store_true")
    args = ap.parse_args(argv)

    port = find_open_port(args.host, args.port)
    url = f"http://{args.host}:{port}/"
    handler_cls = make_tool_handler(
        html_path,
        root_dir=root_dir,
        on_get=on_get,
        on_post=on_post,
        guide_path=guide_path,
        version_targets=version_targets,
    )
    server = ThreadingHTTPServer((args.host, port), handler_cls)
    print(f"{title} running at {url}", flush=True)
    print("Close the browser tab or press Ctrl+C to stop.", flush=True)
    if not args.no_open and os.environ.get("AZUSTOCK_NO_BROWSER") != "1":
        state = make_auto_close_state()
        server._auto_close_state = state
        start_auto_close_watchdog(server, state, title)
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\nStopping {title}...")
    finally:
        server.server_close()
    return 0

def open_folder_in_os(path: Path | str) -> bool:
    """Open a local directory in the OS file explorer (Windows / macOS / Linux)."""
    target = Path(path).expanduser().resolve()
    if not target.is_dir():
        return False
    try:
        if sys.platform.startswith("win"):
            import os as _os
            _os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
        return True
    except OSError:
        return False


def record_workflows_root(wf_root: Path | str) -> Path | None:
    """Persist the current azu-workflows directory to ~/.azu_workflows_path for move/rename resilience."""
    try:
        resolved = str(Path(wf_root).expanduser().resolve())
        marker = Path.home() / ".azu_workflows_path"
        if marker.is_file() and marker.read_text(encoding="utf-8", errors="ignore").strip() == resolved:
            return marker
        marker.write_text(resolved + "\n", encoding="utf-8")
        return marker
    except OSError:
        return None
def detect_github_slug(target_dir: str | Path, fallback_name: str = "") -> str:
    """Return 'owner/repo' parsed from git remote origin URL, or fallback_name / folder name."""
    root = Path(target_dir)
    fb = fallback_name or root.name
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "remote", "get-url", "origin"],
            capture_output=True, text=True, timeout=4,
        )
        if r.returncode == 0:
            url = r.stdout.strip()
            m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", url, re.I)
            if m:
                return m.group(1)
    except Exception:
        pass
    return fb


def detect_git_actor(target_dir: str | Path) -> str:
    """Return local git user.name (or latest commit author) for local Discord embed preview."""
    root = Path(target_dir)
    for cmd in (
        ["git", "-C", str(root), "config", "user.name"],
        ["git", "-C", str(root), "log", "-1", "--format=%an"],
    ):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
    return ""
