"""Shared runtime helpers for azu-workflows local web tools (heartbeat, HTTP, gitignore, version status)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import gzip
import json
from urllib.parse import parse_qs, urlsplit
import os
import mimetypes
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
    visible = state.get("visible", True)
    cid = ""
    if isinstance(payload, dict):
        if "visible" in payload:
            visible = bool(payload["visible"])
        cid = str(payload.get("client_id") or "").strip()
    if cid:
        state["last_seen"] = now
        state["client_connected"] = True
        state["visible"] = visible
        clients = state.setdefault("clients", {})
        prev = clients.get(cid)
        if prev and prev.get("bye_at", 0.0) > 0.0 and not visible and (now - prev["bye_at"]) < 3.0:
            return
        clients[cid] = {"last_seen": now, "visible": visible, "bye_at": 0.0}
        return
    prev_bye = float(state.get("bye_at", 0.0))
    if prev_bye > 0.0 and not visible and (now - prev_bye) < 3.0:
        return
    state["last_seen"] = now
    state["client_connected"] = True
    state["visible"] = visible
    state["bye_at"] = 0.0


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
    if bye_at > 0.0 and bye_at >= last_seen and (cur - bye_at) > 2.2:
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
    bye_at = float(state.get("bye_at", 0.0))
    if bye_at > 0.0 and bye_at >= state["last_seen"] and (cur - bye_at) > 2.2:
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

def start_managed_http_subproc(
    registry: dict,
    key: str | None = None,
    *,
    cmd_prefix: list[str],
    cwd: Path,
    preferred_port: int,
    label: str = "Server",
    timeout: float = 8.0,
    lock: threading.Lock | None = None,
) -> dict:
    """Start (or reuse) a local HTTP server subprocess and wait until its port accepts connections."""
    def _run() -> dict:
        slot = registry if key is None else registry.get(key)
        if isinstance(slot, dict):
            cur_proc = slot.get("proc")
            if cur_proc is not None and cur_proc.poll() is None and slot.get("url"):
                return {"ok": True, "url": slot["url"], "reused": True}

        port = find_open_port("127.0.0.1", preferred_port)
        cmd = [*cmd_prefix, "--port", str(port), "--no-open"]
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + timeout
        ready = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"{label} exited early (code {proc.returncode})")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    ready = True
                    break
            except OSError:
                time.sleep(0.05)
        if not ready:
            try:
                proc.terminate()
            except OSError:
                pass
            raise RuntimeError(f"Timed out starting {label}")
        url = f"http://127.0.0.1:{port}/"
        if key is None:
            registry["proc"] = proc
            registry["url"] = url
        else:
            registry[key] = {"proc": proc, "url": url}
        return {"ok": True, "url": url, "reused": False}

    if lock is not None:
        with lock:
            return _run()
    return _run()


_COMPRESSIBLE_MIME_PREFIXES = (
    "text/",
    "application/javascript",
    "application/json",
    "image/svg+xml",
)


def _etag_matches(if_none_match: str, etag: str) -> bool:
    if not if_none_match or not etag:
        return False
    norm_target = etag.strip()
    if norm_target.startswith("W/"):
        norm_target = norm_target[2:].strip()
    for part in if_none_match.split(","):
        tok = part.strip()
        if tok == "*":
            return True
        if tok.startswith("W/"):
            tok = tok[2:].strip()
        if tok == norm_target:
            return True
    return False


def send_bytes(
    handler,
    data: bytes,
    content_type: str,
    status: int = HTTPStatus.OK,
    *,
    nosniff: bool = False,
    extra_headers: dict[str, str] | None = None,
    etag: str | None = None,
    cache_control: str = "no-store",
    compress: bool = True,
) -> None:
    req_headers = getattr(handler, "headers", None)
    if etag and status == HTTPStatus.OK and req_headers is not None:
        inm = req_headers.get("If-None-Match", "")
        if _etag_matches(inm, etag):
            handler.send_response(HTTPStatus.NOT_MODIFIED)
            handler.send_header("ETag", etag)
            handler.send_header("Cache-Control", cache_control)
            if extra_headers:
                for h_key, h_val in extra_headers.items():
                    handler.send_header(h_key, h_val)
            handler.end_headers()
            return

    payload = data
    use_gzip = False
    if (
        compress
        and status == HTTPStatus.OK
        and len(data) >= 1024
        and req_headers is not None
        and any(content_type.startswith(p) for p in _COMPRESSIBLE_MIME_PREFIXES)
        and "gzip" in (req_headers.get("Accept-Encoding") or "").lower()
    ):
        payload = gzip.compress(data, compresslevel=6)
        use_gzip = True

    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(payload)))
    handler.send_header("Cache-Control", cache_control)
    if etag:
        handler.send_header("ETag", etag)
    if use_gzip:
        handler.send_header("Content-Encoding", "gzip")
        handler.send_header("Vary", "Accept-Encoding")
    if nosniff:
        handler.send_header("X-Content-Type-Options", "nosniff")
    if extra_headers:
        for h_key, h_val in extra_headers.items():
            handler.send_header(h_key, h_val)
    handler.end_headers()
    try:
        handler.wfile.write(payload)
    except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
        pass


def read_safe_image(
    target: Path,
    root: Path,
    *,
    allowed_exts: set[str] | frozenset[str],
    max_bytes: int = 15 * 1024 * 1024,
) -> tuple[bytes, str, bool]:
    """Read an allowlisted image confined to root. Returns (data, content_type, is_svg)."""
    root_res = root.resolve()
    res = target.resolve()
    if not res.is_relative_to(root_res):
        raise ValueError("Image path escapes root directory")
    if not res.is_file():
        raise FileNotFoundError("Image file not found")
    ext = res.suffix.lower()
    if ext not in allowed_exts:
        raise ValueError(f"Unsupported image extension: {ext}")
    if res.stat().st_size > max_bytes:
        raise ValueError(f"Image exceeds {max_bytes // (1024 * 1024)} MiB preview limit")
    ctype = "image/svg+xml" if ext == ".svg" else (mimetypes.guess_type(res.name)[0] or "application/octet-stream")
    return res.read_bytes(), ctype, (ext == ".svg")


def send_safe_image(handler, data: bytes, content_type: str, *, is_svg: bool = False) -> None:
    """Send image bytes with nosniff and sandbox CSP for SVG."""
    extra = {"Content-Security-Policy": "default-src 'none'; sandbox"} if is_svg else None
    send_bytes(handler, data, content_type, nosniff=True, extra_headers=extra)


def resolve_tool_guide_path(
    wf_root: Path,
    ref: str = "",
    tool_hint: str = "",
    default_path: Path | None = None,
) -> Path:
    """Resolve per-tool guide Markdown path from explicit tool query or Referer URL."""
    hint = f"{tool_hint} {ref}".lower()
    tools_dir = wf_root / "tools"
    guides_dir = tools_dir / "guides"
    if tool_hint.strip().lower() == "hub":
        return tools_dir / "GUIDE.md"
    mapping = (
        ("version-log", wf_root / "scripts" / "version_log_studio" / "GUIDE.md"),
        ("embed-studio", guides_dir / "embed_studio.md"),
        ("i18n-studio", tools_dir / "I18N_GUIDE.md"),
        ("wizard", guides_dir / "init_workflow.md"),
        ("init-workflow", guides_dir / "init_workflow.md"),
        ("exif", guides_dir / "exif_inspector.md"),
        ("text-inspector", guides_dir / "text_inspector.md"),
        ("image-tool", guides_dir / "image_tool.md"),
        ("webp", guides_dir / "webp_converter.md"),
        ("repo-guard", guides_dir / "repo_guard.md"),
        ("shared-library", guides_dir / "shared_lib.md"),
        ("shared-lib", guides_dir / "shared_lib.md"),
        ("tool-scaffolder", guides_dir / "tool_scaffolder.md"),
        ("scaffolder", guides_dir / "tool_scaffolder.md"),
        ("svg-studio", guides_dir / "svg_studio.md"),
        ("seo-inspector", guides_dir / "seo_inspector.md"),
        ("seo-studio", guides_dir / "seo_studio.md"),
        ("seo_studio", guides_dir / "seo_studio.md"),
        ("dep-auditor", guides_dir / "dep_auditor.md"),
        ("link-checker", guides_dir / "link_checker.md"),
        ("launcher-builder", guides_dir / "launcher_builder.md"),
        ("launcher", guides_dir / "launcher_builder.md"),
        ("git-workbench", guides_dir / "git_workbench.md"),
        ("git_workbench", guides_dir / "git_workbench.md"),
        ("release-bundle", guides_dir / "release_bundle.md"),
        ("release_bundle", guides_dir / "release_bundle.md"),
        ("repo-docs-studio", guides_dir / "repo_docs_studio.md"),
        ("repo_docs_studio", guides_dir / "repo_docs_studio.md"),
    )
    for token, cand in mapping:
        if token in hint and cand.is_file():
            return cand
    if default_path is not None and default_path.is_file():
        return default_path
    return tools_dir / "GUIDE.md"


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


_URL_CRED_MASK_RE = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)([^/@\s]+)@")


def mask_url_credentials(text: str) -> tuple[str, bool]:
    """Redact scheme://userinfo@host credentials while preserving SSH git@host URLs."""
    s = str(text or "")
    if not s or "://" not in s or "@" not in s:
        return s, False
    masked, count = _URL_CRED_MASK_RE.subn(r"\1***@", s)
    return masked, count > 0


def send_json(handler, payload, status: int = HTTPStatus.OK, *, nosniff: bool = False) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    send_bytes(handler, body, "application/json; charset=utf-8", status=status, nosniff=nosniff)


def read_json(handler, *, max_bytes: int = 2 * 1024 * 1024, require_non_empty: bool = False):
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length < 0 or length > max_bytes or (require_non_empty and length <= 0):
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
# Windows Recycle Bin & repository file traversal helpers
# ---------------------------------------------------------------------------

def can_use_recycle_bin() -> bool:
    """Return True when native Windows Recycle Bin deletion is available."""
    return sys.platform == 'win32'


def send_to_recycle_bin(paths: list[Path]) -> tuple[list[Path], str]:
    """Send files/directories to the Windows Recycle Bin via PowerShell VisualBasic FileSystem (pure stdlib).

    Never interpolates paths into script source (reads UTF-8 lines from stdin).
    Returns (removed_paths, error_message). Does NOT permanently delete on failure.
    """
    if sys.platform != 'win32':
        return [], 'Recycle Bin is only supported on Windows.'
    targets = [Path(p).resolve() for p in paths if Path(p).exists()]
    if not targets:
        return [], ''
    ps_script = (
        "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Add-Type -AssemblyName Microsoft.VisualBasic; "
        "while (($line = [Console]::In.ReadLine()) -ne $null) { "
        "  $p = $line.Trim(); if (-not $p) { continue }; "
        "  if (Test-Path -LiteralPath $p -PathType Container) { "
        "    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($p, 'OnlyErrorDialogs', 'SendToRecycleBin') "
        "  } elseif (Test-Path -LiteralPath $p -PathType Leaf) { "
        "    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($p, 'OnlyErrorDialogs', 'SendToRecycleBin') "
        "  } "
        "}"
    )
    payload = "\n".join(str(t) for t in targets) + "\n"
    try:
        proc = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', ps_script],
            input=payload,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=30,
        )
    except Exception as exc:
        return [], f'Failed to invoke Windows Recycle Bin: {exc}'
    removed = [t for t in targets if not t.exists()]
    err = (proc.stderr or proc.stdout or '').strip() if proc.returncode != 0 else ''
    return removed, err


DEFAULT_SKIP_DIRS = frozenset({
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    ".azu-backups", ".azu-shared-workflows", "backups", ".backups",
    ".cache", "dist", "build", ".pytest_cache",
})


def iter_repo_files(
    root: Path | str,
    *,
    skip_dirs: set[str] | frozenset[str] = DEFAULT_SKIP_DIRS,
    skip_hidden_dirs: bool = False,
    exts: set[str] | frozenset[str] | None = None,
    max_depth: int | None = None,
    max_files: int | None = None,
    exclude_prefixes: tuple[str, ...] | list[str] | None = None,
) -> list[Path]:
    """Walk root using os.walk with in-place directory pruning (avoids entering .git/node_modules/.venv)."""
    base = Path(root)
    if not base.is_dir():
        return []
    base_str = str(base)
    base_sep_count = base_str.rstrip(os.sep).count(os.sep)
    norm_excludes = tuple(
        str(x).replace("\\", "/").strip("/")
        for x in (exclude_prefixes or ())
        if str(x).replace("\\", "/").strip("/")
    )
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(base_str):
        depth = dirpath.rstrip(os.sep).count(os.sep) - base_sep_count
        rel_dir = "" if dirpath == base_str else Path(dirpath).relative_to(base).as_posix().strip("/")
        if max_depth is not None and depth >= max_depth:
            dirnames[:] = []
        else:
            kept_dirs = []
            for d in sorted(dirnames):
                if d in skip_dirs or (skip_hidden_dirs and d.startswith(".")):
                    continue
                if norm_excludes:
                    cand_rel = f"{rel_dir}/{d}" if rel_dir else d
                    if any(cand_rel == ep or cand_rel.startswith(ep + "/") for ep in norm_excludes):
                        continue
                kept_dirs.append(d)
            dirnames[:] = kept_dirs
        filenames.sort()
        dp_path = Path(dirpath)
        for fn in filenames:
            if exts is not None and os.path.splitext(fn)[1].lower() not in exts:
                continue
            out.append(dp_path / fn)
            if max_files is not None and len(out) >= max_files:
                return out
    return out


def format_bytes(num_bytes: int, *, iec: bool = True, decimals: int = 2) -> str:
    """Format a byte count into a human-readable string (IEC KiB/MiB or KB/MB)."""
    units = ("B", "KiB", "MiB", "GiB") if iec else ("B", "KB", "MB", "GB")
    val = float(max(0, int(num_bytes or 0)))
    for unit in units:
        if val < 1024.0 or unit == units[-1]:
            return f"{int(val)} {unit}" if unit == "B" else f"{val:.{decimals}f} {unit}"
        val /= 1024.0
    return f"{val:.{decimals}f} {units[-1]}"


def split_list_tokens(
    raw: str | list[str] | tuple[str, ...] | None, *, skip_comments: bool = False
) -> list[str]:
    """Split comma/newline-separated strings (or iterables) into deduplicated non-empty tokens."""
    if raw is None:
        return []
    parts = [str(x) for x in raw] if isinstance(raw, (list, tuple)) else re.split(r"[\r\n,]+", str(raw))
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        clean = part.strip()
        if not clean or (skip_comments and clean.startswith("#")):
            continue
        if clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def finalize_azu_backup(root: Path, dir_pattern: str = "", *, keep: int = 10, subdir: str = "") -> None:
    """Ensure .azu-backups/ is gitignored (when repo uses git) and prune older snapshot folders."""
    if (root / ".git").exists() or (root / ".gitignore").is_file():
        try:
            ensure_gitignore_entries(root, [".azu-backups/"])
        except OSError:
            pass
    if dir_pattern:
        target = (root / ".azu-backups" / subdir) if subdir else (root / ".azu-backups")
        prune_old_backups(target, dir_pattern, keep=keep)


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


# ---------------------------------------------------------------------------
# Shared .gitignore helper
# ---------------------------------------------------------------------------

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
    to_add: list[str] = []
    for entry in entries:
        cleaned = entry.strip()
        if cleaned and cleaned not in existing_lines:
            existing_lines.add(cleaned)
            to_add.append(cleaned)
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
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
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
        except (OSError, ValueError, KeyError, TypeError):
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


def _norm_target_paths(paths: list[str]) -> tuple[set[str], tuple[str, ...]]:
    exact = {p.replace("\\", "/").lstrip("./").rstrip("/") for p in paths if p}
    prefixes = tuple(t + "/" for t in exact if t)
    return exact, prefixes


def _any_path_matches(changed: set[str], exact: set[str], prefixes: tuple[str, ...]) -> bool:
    for rel in changed:
        if rel in exact or (prefixes and rel.startswith(prefixes)):
            return True
    return False


_RE_SEMVER_TAG = re.compile(r"^[A-Za-z]?(?P<maj>\d+)\.(?P<min>\d+)\.(?P<pat>\d+)(?:\.(?P<rev>\d+))?$")


def semver_tuple(ver: str) -> tuple[int, int, int, int] | None:
    m = _RE_SEMVER_TAG.match(str(ver or "").strip())
    if not m:
        return None
    return (
        int(m.group("maj")),
        int(m.group("min")),
        int(m.group("pat")),
        int(m.group("rev") or 0),
    )


def build_commit_earliest_tag_map(repo_root: Path) -> tuple[dict[str, str], str]:
    """Compute (commit_hash -> earliest semver tag, latest semver tag) in one git call."""
    rc, raw = _git_output(
        repo_root,
        ["log", "HEAD", "--tags", "--format=%H%x09%P%x09%D", "--decorate-refs=refs/tags/*"],
    )
    if rc != 0 or not raw:
        return {}, ""
    parents_map: dict[str, list[str]] = {}
    tag_to_commit: list[tuple[tuple[int, int, int, int], str, str]] = []
    for line in raw.splitlines():
        parts = line.split("\t")
        if not parts:
            continue
        chash = parts[0].strip()
        if not chash:
            continue
        parents_map[chash] = parts[1].strip().split() if len(parts) > 1 and parts[1].strip() else []
        if len(parts) > 2 and parts[2].strip():
            for dec in parts[2].split(","):
                dec = dec.strip()
                if dec.startswith("tag:"):
                    tname = dec[4:].strip()
                    tup = semver_tuple(tname)
                    if tup is not None:
                        tag_to_commit.append((tup, tname, chash))
    if not tag_to_commit:
        return {}, ""
    tag_to_commit.sort(key=lambda x: x[0])
    latest_tag = tag_to_commit[-1][1]
    commit_tag: dict[str, str] = {}
    for _, tname, start_hash in tag_to_commit:
        stack = [start_hash]
        while stack:
            cur = stack.pop()
            if cur in commit_tag:
                continue
            commit_tag[cur] = tname
            for parent in parents_map.get(cur) or ():
                if parent not in commit_tag:
                    stack.append(parent)
    return commit_tag, latest_tag


def _batch_last_commits(
    repo_root: Path,
    target_specs: dict[str, tuple[set[str], tuple[str, ...]]],
    *,
    max_commits: int = 400,
) -> dict[str, tuple[str, str, str]]:
    """Resolve latest (full_hash, short_hash, date) for multiple path targets via a single git log walk."""
    if not target_specs:
        return {}
    rc, out = _git_output(
        repo_root,
        ["log", f"-n{max_commits}", "--format=@@@%H|%h|%cs", "--name-only"],
    )
    if rc != 0 or not out:
        return {}
    remaining = set(target_specs.keys())
    found: dict[str, tuple[str, str, str]] = {}
    cur_info: tuple[str, str, str] | None = None
    for raw_line in out.splitlines():
        if raw_line.startswith("@@@"):
            body = raw_line[3:]
            parts = body.split("|", 2)
            if len(parts) == 3:
                cur_info = (parts[0], parts[1], parts[2])
            continue
        if not raw_line or cur_info is None:
            continue
        rel = raw_line.strip().strip('"').replace("\\", "/")
        if not rel:
            continue
        matched_keys = []
        for key in remaining:
            exact, prefixes = target_specs[key]
            if rel in exact or (prefixes and rel.startswith(prefixes)):
                found[key] = cur_info
                matched_keys.append(key)
        if matched_keys:
            remaining.difference_update(matched_keys)
            if not remaining:
                break
    return found


def resolve_target_version(
    repo_root: Path,
    paths: list[str],
    base_ver: str,
    dirty_paths: set[str],
    in_git: bool,
    latest_tag: str,
    *,
    commit_earliest_tag: dict[str, str] | None = None,
    commit_info: tuple[str, str, str] | None = None,
) -> dict:
    if not in_git:
        return {"version": base_ver, "status": "local", "label": f"{base_ver} · local"}

    bt = semver_tuple(base_ver)
    tt = semver_tuple(latest_tag)
    has_pending_release = bt is not None and (tt is None or bt > tt)
    dev_base = latest_tag or base_ver or "0.0.0"

    exact, prefixes = _norm_target_paths(paths)
    if _any_path_matches(dirty_paths, exact, prefixes):
        if has_pending_release:
            return {"version": base_ver, "status": "pending_release", "label": base_ver}
        return {"version": f"{dev_base}-dev", "status": "dev", "label": f"{dev_base}-dev"}

    if commit_info is not None:
        full_hash, short_hash, commit_date = commit_info
    else:
        rc, log_out = _git_output(repo_root, ["log", "-1", "--format=%H|%h|%cs", "--", *paths])
        if rc != 0 or "|" not in log_out:
            return {"version": base_ver, "status": "local", "label": f"{base_ver} · local"}
        full_hash, short_hash, commit_date = log_out.split("|", 2)

    tag_map = commit_earliest_tag if commit_earliest_tag is not None else build_commit_earliest_tag_map(repo_root)[0]
    earliest_tag = tag_map.get(full_hash, "")
    if earliest_tag:
        return {
            "version": earliest_tag,
            "status": "released",
            "label": f"{earliest_tag} ({short_hash})",
            "commit": short_hash,
            "date": commit_date,
        }

    if has_pending_release:
        return {
            "version": base_ver,
            "status": "pending_release",
            "label": f"{base_ver} ({short_hash})",
            "commit": short_hash,
            "date": commit_date,
        }
    return {
        "version": f"{dev_base}-dev",
        "status": "dev",
        "label": f"{dev_base}-dev ({short_hash})",
        "commit": short_hash,
        "date": commit_date,
    }


def resolve_repo_versions(repo_root: Path, targets: dict[str, list[str]]) -> dict:
    base_ver, _ = detect_base_version(repo_root)
    rc_head, _ = _git_output(repo_root, ["rev-parse", "HEAD"])
    if rc_head != 0:
        rc_top, _ = _git_output(repo_root, ["rev-parse", "--is-inside-work-tree"])
        in_git = rc_top == 0
    else:
        in_git = True
    dirty_paths: set[str] = set()
    latest_tag = ""
    commit_earliest_tag: dict[str, str] = {}
    batch_commits: dict[str, tuple[str, str, str]] = {}

    if in_git:
        rc_st, st_out = _git_output(repo_root, ["status", "--porcelain"])
        if rc_st == 0 and st_out:
            for line in st_out.splitlines():
                if len(line) > 3:
                    p = line[3:].strip().strip('"')
                    if " -> " in p:
                        p = p.split(" -> ", 1)[1].strip().strip('"')
                    dirty_paths.add(p.replace("\\", "/"))
        commit_earliest_tag, latest_tag = build_commit_earliest_tag_map(repo_root)
        clean_specs: dict[str, tuple[set[str], tuple[str, ...]]] = {}
        for key, paths in targets.items():
            exact, prefixes = _norm_target_paths(paths)
            if not _any_path_matches(dirty_paths, exact, prefixes):
                clean_specs[key] = (exact, prefixes)
        if len(clean_specs) > 1:
            batch_commits = _batch_last_commits(repo_root, clean_specs)

    resolved = {
        key: resolve_target_version(
            repo_root,
            paths,
            base_ver,
            dirty_paths,
            in_git,
            latest_tag,
            commit_earliest_tag=commit_earliest_tag,
            commit_info=batch_commits.get(key),
        )
        for key, paths in targets.items()
    }
    return {"base_version": base_ver, "latest_tag": latest_tag, "targets": resolved}


SHARED_UI_JS_PARTS = ('shared_ui.js', 'shared_ui_widgets.js', 'shared_ui_layout.js')


def read_shared_ui_bundle(base: Path | None = None) -> str:
    """Read and concatenate the core shared UI JS modules in load order."""
    asset_dir = Path(base) if base is not None else _resolve_asset_dir()
    parts = [
        (asset_dir / name).read_text(encoding='utf-8')
        for name in SHARED_UI_JS_PARTS
        if (asset_dir / name).is_file()
    ]
    return '\n'.join(parts)


def _resolve_asset_dir(root_dir: Path | None = None) -> Path:
    here = Path(__file__).resolve().parent
    if (here / 'shared_ui.js').is_file():
        return here
    if root_dir is not None:
        r = Path(root_dir)
        for cand in (r / '.azuworkflows' / '_azu_base', r / 'tools' / '_azu_base', r / 'tools'):
            if (cand / 'shared_ui.js').is_file():
                return cand
    return Path(__file__).resolve().parents[1] / 'tools'


_SHARED_UI_CACHE: dict[tuple[str, bool, bool], tuple[tuple[tuple[int, int] | None, ...], bytes]] = {}


def _asset_stat_sig(paths: tuple[Path, ...]) -> tuple[tuple[int, int] | None, ...]:
    sig: list[tuple[int, int] | None] = []
    for p in paths:
        try:
            st = p.stat()
            sig.append((st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append(None)
    return tuple(sig)


def _compact_json_for_script(path: Path) -> str:
    if not path.is_file():
        return '{}'
    try:
        return json.dumps(
            json.loads(path.read_text(encoding='utf-8')),
            ensure_ascii=False,
            separators=(',', ':'),
        ).replace('</', r'<\/')
    except (OSError, ValueError):
        return '{}'


_MODAL_TRIGGER_TOKENS = (
    b'azuOpenGhSetupModal',
    b'azuOpenStepperModal',
    b'azuOpenSettingsModal',
    b'/assets/hub/',
    b'/assets/wizard/',
    b'/assets/git_wb/',
    b'/assets/shared_lib/',
)



def _flatten_locale_dict(obj: object, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    if not isinstance(obj, dict):
        return out
    for k, v in obj.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(_flatten_locale_dict(v, key))
        elif isinstance(v, str):
            out[key] = v
    return out


def _locale_files_for_base(base: Path) -> tuple[Path, ...]:
    loc_dir = base / "locales"
    if not loc_dir.is_dir():
        return ()
    return tuple(sorted(p for p in loc_dir.glob("*.json") if p.is_file()))


def _load_semantic_locales(base: Path, lang: str | None = None) -> dict[str, dict[str, str]]:
    """Load flattened semantic key tables from tools/locales/*.json (optionally sliced by lang)."""
    files = _locale_files_for_base(base)
    if not files:
        return {}
    norm = (lang or "").strip().lower()
    want_all = not norm or norm in ("all", "full")
    canonical = "zh-Hant" if norm in ("zh", "zh-hant", "zh-tw") else norm
    out: dict[str, dict[str, str]] = {}
    for fp in files:
        code = fp.stem
        if not want_all and code.lower() not in (canonical.lower(), "en"):
            continue
        try:
            raw = json.loads(fp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        flat = _flatten_locale_dict(raw)
        if flat:
            out[code] = flat
    return out


def _build_lazy_i18n_bootstrap(i18n_path: Path) -> str:
    """Return minimal JSON bootstrap (policy + display_defaults + shared_ui_*) for lazy i18n loading."""
    if not i18n_path.is_file():
        return '{"_lazy":true}'
    try:
        full = json.loads(i18n_path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return '{"_lazy":true}'
    if not isinstance(full, dict):
        return '{"_lazy":true}'
    shared_ui_keys = {k for k in full if isinstance(k, str) and k.startswith("shared_ui_")}
    boot = {"_lazy": True}
    for k in sorted({"meta", "policy", "display_defaults"} | shared_ui_keys):
        if k in full:
            boot[k] = full[k]
    loc_codes = [p.stem for p in _locale_files_for_base(i18n_path.parent)]
    if loc_codes:
        boot["_locale_codes"] = loc_codes
    return json.dumps(boot, ensure_ascii=False, separators=(',', ':')).replace('</script>', r'<\/script>')


def _slice_i18n_packs_for_lang(i18n_path: Path, lang: str) -> bytes:
    """Return per-language sliced i18n_packs.json bytes to avoid shipping unused language tables."""
    raw = i18n_path.read_bytes()
    norm = (lang or "").strip().lower()
    locales_map = _load_semantic_locales(i18n_path.parent, lang)
    if not norm or norm in ("all", "full"):
        if not locales_map:
            return raw
        try:
            full_all = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return raw
        if isinstance(full_all, dict):
            full_all["locales"] = locales_map
            return json.dumps(full_all, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return raw
    try:
        full = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return raw
    if not isinstance(full, dict):
        return raw
    base_keep = {"meta", "policy", "display_defaults"} | {
        k for k in full if isinstance(k, str) and k.startswith("shared_ui_")
    }
    if norm == "en":
        keep = base_keep | {"zh_to_en", "zh_to_en_patterns"}
    elif norm in ("zh", "zh-hant", "zh-tw"):
        keep = base_keep | {"en_to_zh"}
    else:
        # Target language (e.g. ja) translates zh->en->lang and direct zh->lang
        keep = base_keep | {"zh_to_en", "zh_to_en_patterns", f"en_to_{norm}", f"zh_to_{norm}"}
    sliced = {k: v for k, v in full.items() if k in keep}
    if locales_map:
        sliced["locales"] = locales_map
    return json.dumps(sliced, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _extract_tokens_css(css_path: Path) -> bytes:
    if not css_path.is_file():
        return b""
    css_raw = css_path.read_text(encoding='utf-8')
    token_end = '/* === AZU_GLOBAL_TOKENS_END === */'
    comp_start = '/* === AZU_SHARED_COMPONENTS_START === */'
    token_css = css_raw.split(token_end, 1)[0] if token_end in css_raw else ''
    comp_css = css_raw.split(comp_start, 1)[1] if comp_start in css_raw else ''
    return f'{token_css}\n{comp_css}'.strip().encode('utf-8')


_THEME_BOOT_SCRIPT = (
    '<script data-azu-wf-shared="theme-boot">'
    '(function(){try{var p=new URLSearchParams(location.search).get("theme");'
    'var t=(p==="light"||p==="dark")?p:(localStorage.getItem("azu-theme")||localStorage.getItem("azu-tool-theme")||localStorage.getItem("azu_theme")||"");'
    'if(t==="light"||t==="dark"){document.documentElement.setAttribute("data-theme",t);}'
    '}catch(e){}})();'
    '</script>'
)


def _asset_ver_tag(p: Path) -> str:
    try:
        st = p.stat()
        return f"{st.st_mtime_ns:x}-{st.st_size:x}"
    except OSError:
        return "0"


def _favicon_search_dirs(base: Path) -> tuple[Path, ...]:
    """Search order for drop-in shared favicon files: assets/, tools/assets/, then tools/."""
    return (base.parent / "assets", base / "assets", base)


def _resolve_favicon_file(base: Path, fname: str) -> Path | None:
    for d in _favicon_search_dirs(base):
        cand = d / fname
        if cand.is_file():
            return cand
    return None


def resolve_favicon_path(root_dir: Path | None = None, *, prefer_svg: bool = True) -> Path | None:
    """Return the drop-in shared favicon path under assets/ (or tools/assets/, tools/)."""
    base = _resolve_asset_dir(root_dir)
    order = ("favicon.svg", "favicon.ico") if prefer_svg else ("favicon.ico", "favicon.svg")
    for name in order:
        cand = _resolve_favicon_file(base, name)
        if cand is not None:
            return cand
    return None


def _build_favicon_link_tag(base: Path) -> str:
    svg_p = _resolve_favicon_file(base, "favicon.svg")
    if svg_p is not None:
        return f'<link rel="icon" type="image/svg+xml" data-azu-wf-shared="favicon" href="/favicon.svg?v={_asset_ver_tag(svg_p)}">'
    ico_p = _resolve_favicon_file(base, "favicon.ico")
    if ico_p is not None:
        return f'<link rel="icon" data-azu-wf-shared="favicon" href="/favicon.ico?v={_asset_ver_tag(ico_p)}">'
    return ""


def serve_favicon(handler, req_path: str, root_dir: Path | None = None) -> bool:
    """Serve /favicon.svg or /favicon.ico from assets/ (or tools/) with ETag/Cache-Control, or 204 when absent."""
    if req_path not in ("/favicon.svg", "/favicon.ico"):
        return False
    base = _resolve_asset_dir(root_dir)
    fname = "favicon.svg" if req_path == "/favicon.svg" else "favicon.ico"
    target = _resolve_favicon_file(base, fname)
    if target is None:
        handler.send_response(HTTPStatus.NO_CONTENT)
        handler.end_headers()
        return True
    raw_url = getattr(handler, "path", "") or req_path
    qs = parse_qs(urlsplit(raw_url).query)
    has_ver = bool((qs.get("v") or [""])[0])
    cache_ctrl = "public, max-age=3600" if has_ver else "public, max-age=0, must-revalidate"
    st = target.stat()
    etag = f'"azu-{fname}-{st.st_mtime_ns:x}-{st.st_size:x}"'
    mime = "image/svg+xml" if fname.endswith(".svg") else "image/x-icon"
    send_bytes(handler, target.read_bytes(), mime, etag=etag, cache_control=cache_ctrl, nosniff=True)
    return True


def _build_external_shared_ui_snippet(
    base: Path,
    *,
    want_css: bool,
    want_diff: bool,
    want_modals: bool,
    want_favicon: bool = True,
) -> bytes:
    svgs_json = _compact_json_for_script(base / 'svgs.json')
    i18n_path = base / 'i18n_packs.json'
    css_path = base / 'base_ui.css'
    i18n_boot = _build_lazy_i18n_bootstrap(i18n_path)
    loc_files = _locale_files_for_base(base)
    i18n_ver = _asset_ver_tag(i18n_path) + (("-" + "-".join(_asset_ver_tag(p) for p in loc_files)) if loc_files else "")
    css_href = (
        f'/assets/shared/base_ui.css?v={_asset_ver_tag(css_path)}'
        if want_css
        else f'/assets/shared/base_ui_tokens.css?v={_asset_ver_tag(css_path)}'
    )
    css_tag = (
        f'<link rel="stylesheet" data-azu-wf-shared="{"css" if want_css else "tokens"}" href="{css_href}">'
        if css_path.is_file()
        else ''
    )
    script_names = ['shared_ui.js', 'shared_ui_widgets.js', 'shared_ui_layout.js']
    if want_modals:
        script_names.append('shared_ui_modals.js')
    script_names.append('markdown.js')
    if want_diff:
        script_names.append('diff_ui.js')
    ext_scripts = ''.join(
        f'<script src="/assets/shared/{name}?v={_asset_ver_tag(base / name)}"></script>'
        for name in script_names
        if (base / name).is_file()
    )
    favicon_tag = _build_favicon_link_tag(base) if want_favicon else ''
    return (
        f'{favicon_tag}{_THEME_BOOT_SCRIPT}{css_tag}'
        f'<script data-azu-wf-shared="ui">'
        f'window.AZU_WF_SVGS={svgs_json};'
        f'window.AZU_I18N_PACKS={i18n_boot};'
        f'window.AZU_I18N_PACK_URL="/assets/shared/i18n_packs.json?v={i18n_ver}";'
        f'</script>{ext_scripts}'
    ).encode('utf-8')


def inject_shared_ui(
    html_bytes: bytes,
    root_dir: Path | None = None,
    *,
    include_base_css: bool = False,
    include_diff_ui: bool | None = True,
    include_modals: bool | None = None,
    external_assets: bool = False,
) -> bytes:
    """Inject global SVG registry, shared UI scripts, and optional base_ui.css / diff_ui.js / modals (mtime-cached)."""
    if b'data-azu-wf-shared="ui"' in html_bytes:
        return html_bytes
    base = _resolve_asset_dir(root_dir)
    want_css = bool(include_base_css or (b'name="azu-base-ui"' in html_bytes))
    scan_bytes = html_bytes
    if (include_diff_ui is None or include_modals is None) and b'/assets/' in html_bytes:
        extra_chunks = [html_bytes]
        wf_root_for_assets = root_dir if root_dir is not None else base.parent
        for m in _UI_ASSET_TAG_RE.finditer(html_bytes.decode('utf-8', errors='ignore')):
            ap = resolve_ui_asset_path(m.group(1), wf_root=wf_root_for_assets)
            if ap is not None and ap.suffix.lower() == '.js' and ap.is_file():
                extra_chunks.append(ap.read_bytes())
        if len(extra_chunks) > 1:
            scan_bytes = b'\n'.join(extra_chunks)
    want_diff = bool(
        (b'AzuDiffUI' in scan_bytes or b'AzuSaveGuard' in scan_bytes)
        if include_diff_ui is None
        else include_diff_ui
    )
    want_modals = bool(
        any(tok in scan_bytes for tok in _MODAL_TRIGGER_TOKENS)
        if include_modals is None
        else include_modals
    )

    svgs_path = base / 'svgs.json'
    ui_js_path = base / 'shared_ui.js'
    widgets_js_path = base / 'shared_ui_widgets.js'
    layout_js_path = base / 'shared_ui_layout.js'
    modals_js_path = base / 'shared_ui_modals.js'
    md_js_path = base / 'markdown.js'
    diff_js_path = base / 'diff_ui.js'
    css_path = base / 'base_ui.css'
    i18n_path = base / 'i18n_packs.json'
    favicon_watched = tuple(
        d / fn for d in _favicon_search_dirs(base) for fn in ('favicon.svg', 'favicon.ico')
    )
    lower_head = html_bytes[:4096].lower()
    want_favicon = (b'rel="icon"' not in lower_head) and (b"rel='icon'" not in lower_head) and (b'rel="shortcut icon"' not in lower_head)
    watched = (
        (svgs_path, ui_js_path, widgets_js_path, layout_js_path, md_js_path, css_path, i18n_path)
        + _locale_files_for_base(base)
        + favicon_watched
        + ((modals_js_path,) if want_modals else ())
        + ((diff_js_path,) if want_diff else ())
    )
    cache_key = (str(base), want_css, want_diff, want_modals, bool(external_assets), want_favicon)
    sig = _asset_stat_sig(watched)
    cached = _SHARED_UI_CACHE.get(cache_key)
    if cached is not None and cached[0] == sig:
        snippet = cached[1]
    elif external_assets:
        snippet = _build_external_shared_ui_snippet(
            base, want_css=want_css, want_diff=want_diff, want_modals=want_modals, want_favicon=want_favicon
        )
        _SHARED_UI_CACHE[cache_key] = (sig, snippet)
    else:
        svgs_json = _compact_json_for_script(svgs_path)
        ui_parts = [
            p.read_text(encoding='utf-8').replace('</script>', r'<\/script>')
            for p in (ui_js_path, widgets_js_path, layout_js_path)
            if p.is_file()
        ]
        ui_js = '\n'.join(ui_parts)
        modals_js = (
            modals_js_path.read_text(encoding='utf-8').replace('</script>', r'<\/script>')
            if (want_modals and modals_js_path.is_file())
            else ''
        )
        md_js = md_js_path.read_text(encoding='utf-8').replace('</script>', r'<\/script>') if md_js_path.is_file() else ''
        diff_js = (
            diff_js_path.read_text(encoding='utf-8').replace('</script>', r'<\/script>')
            if (want_diff and diff_js_path.is_file())
            else ''
        )
        css_tag = ''
        if css_path.is_file():
            css_raw = css_path.read_text(encoding='utf-8').replace('</style>', r'<\/style>')
            if want_css:
                css_tag = f'<style data-azu-wf-shared="css">{css_raw}</style>'
            else:
                token_end = '/* === AZU_GLOBAL_TOKENS_END === */'
                comp_start = '/* === AZU_SHARED_COMPONENTS_START === */'
                token_css = css_raw.split(token_end, 1)[0] if token_end in css_raw else ''
                comp_css = css_raw.split(comp_start, 1)[1] if comp_start in css_raw else ''
                combined = f'{token_css}\n{comp_css}'.strip()
                if combined:
                    css_tag = f'<style data-azu-wf-shared="tokens">{combined}</style>'
        i18n_json = _compact_json_for_script(i18n_path)
        inline_locales = _load_semantic_locales(base)
        if inline_locales and i18n_path.is_file():
            try:
                _merged_i18n = json.loads(i18n_path.read_text(encoding='utf-8'))
                if isinstance(_merged_i18n, dict):
                    _merged_i18n['locales'] = inline_locales
                    i18n_json = json.dumps(_merged_i18n, ensure_ascii=False, separators=(',', ':')).replace('</script>', r'<\/script>')
            except (OSError, json.JSONDecodeError):
                pass
        js_parts = [p for p in (ui_js, modals_js, md_js, diff_js) if p]
        body_js = '\n'.join(js_parts)
        theme_boot = (
            '<script data-azu-wf-shared="theme-boot">'
            '(function(){try{var p=new URLSearchParams(location.search).get("theme");'
            'var t=(p==="light"||p==="dark")?p:(localStorage.getItem("azu-theme")||localStorage.getItem("azu-tool-theme")||localStorage.getItem("azu_theme")||"");'
            'if(t==="light"||t==="dark"){document.documentElement.setAttribute("data-theme",t);}'
            '}catch(e){}})();'
            '</script>'
        )
        favicon_tag = _build_favicon_link_tag(base) if want_favicon else ''
        snippet = f'{favicon_tag}{theme_boot}{css_tag}<script data-azu-wf-shared="ui">window.AZU_WF_SVGS={svgs_json};window.AZU_I18N_PACKS={i18n_json};{body_js}</script>'.encode('utf-8')
        _SHARED_UI_CACHE[cache_key] = (sig, snippet)

    if b'</head>' in html_bytes:
        return html_bytes.replace(b'</head>', snippet + b'</head>', 1)
    return snippet + html_bytes


_UI_ASSET_MOUNTS: dict[str, str] = {
    "vls": "scripts/version_log_studio/assets",
    "hub": "tools/hub_assets",
    "wizard": "tools/init_workflow_assets",
    "embed": "tools/embed_studio_assets",
    "image": "tools/image_tool_assets",
    "shared_lib": "tools/shared_lib_assets",
    "git_wb": "tools/git_workbench_assets",
    "i18n_studio": "tools/i18n_studio_assets",
    "repo_guard": "tools/repo_guard_assets",
    "exif_inspector": "tools/exif_inspector_assets",
    "tool_scaffolder": "tools/tool_scaffolder_assets",
    "release_bundle": "tools/release_bundle_assets",
    "svg_studio": "tools/svg_studio_assets",
    "dep_auditor": "tools/dep_auditor_assets",
    "launcher_builder": "tools/launcher_builder_assets",
    "link_checker": "tools/link_checker_assets",
    "media_pipeline": "tools/media_pipeline_assets",
    "seo_inspector": "tools/seo_inspector_assets",
    "seo_studio": "tools/seo_studio_assets",
    "repo_docs_studio": "tools/repo_docs_studio_assets",
    "text_inspector": "tools/text_inspector_assets",
    "webp_converter": "tools/webp_converter_assets",
}

_UI_ASSET_MIME: dict[str, str] = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}

_SHARED_ASSET_ALLOWLIST: frozenset[str] = frozenset({
    "base_ui.css",
    "base_ui_tokens.css",
    "shared_ui.js",
    "shared_ui_widgets.js",
    "shared_ui_layout.js",
    "shared_ui_modals.js",
    "markdown.js",
    "diff_ui.js",
    "svgs.json",
    "i18n_packs.json",
    "favicon.svg",
})

_UI_ASSET_TAG_RE = re.compile(
    r"""(?:href|src)=["'](/assets/(?:"""
    + "|".join(re.escape(k) for k in _UI_ASSET_MOUNTS)
    + r""")/[A-Za-z0-9._-]+\.(?:css|js))["']"""
)


def resolve_ui_asset_path(req_path: str, wf_root: Path | None = None) -> Path | None:
    """Resolve /assets/<namespace>/<filename> to a safe local .css/.js file, or None."""
    if not req_path or not req_path.startswith("/assets/"):
        return None
    parts = [p for p in req_path.split("/") if p]
    if len(parts) != 3 or parts[0] != "assets":
        return None
    ns, fname = parts[1], parts[2]
    rel_dir = _UI_ASSET_MOUNTS.get(ns)
    if not rel_dir or not fname or "/" in fname or "\\" in fname or ".." in fname:
        return None
    base_root = Path(wf_root).resolve() if wf_root is not None else Path(__file__).resolve().parents[1]
    mount_dir = (base_root / rel_dir).resolve()
    target = (mount_dir / fname).resolve()
    try:
        target.relative_to(mount_dir)
    except ValueError:
        return None
    if target.suffix.lower() not in _UI_ASSET_MIME or not target.is_file():
        return None
    return target


def serve_ui_asset(handler, req_path: str, wf_root: Path | None = None) -> bool:
    """Serve modular UI .css/.js/.json files mounted under /assets/<namespace>/<filename> with ETag & gzip."""
    if not req_path or not req_path.startswith("/assets/"):
        return False
    raw_url = getattr(handler, "path", "") or req_path
    qs = parse_qs(urlsplit(raw_url).query)
    has_ver = bool((qs.get("v") or [""])[0])
    cache_ctrl = "public, max-age=3600" if has_ver else "public, max-age=0, must-revalidate"

    if req_path.startswith("/assets/shared/"):
        parts = [p for p in req_path.split("/") if p]
        if len(parts) != 3 or parts[2] not in _SHARED_ASSET_ALLOWLIST:
            return False
        fname = parts[2]
        tools_dir = _resolve_asset_dir(wf_root)
        if fname == "base_ui_tokens.css":
            src = tools_dir / "base_ui.css"
            if not src.is_file():
                return False
            st = src.stat()
            etag = f'"azu-tokens-{st.st_mtime_ns:x}-{st.st_size:x}"'
            send_bytes(handler, _extract_tokens_css(src), _UI_ASSET_MIME[".css"], etag=etag, cache_control=cache_ctrl, nosniff=True)
            return True
        target = _resolve_favicon_file(tools_dir, fname) if fname == "favicon.svg" else (tools_dir / fname)
        if target is None or not target.is_file():
            return False
        st = target.stat()
        if fname == "i18n_packs.json":
            lang_q = ((qs.get("lang") or [""])[0]).strip().lower()
            loc_sig = "-".join(_asset_ver_tag(p) for p in _locale_files_for_base(tools_dir))
            etag = f'"azu-i18n-{lang_q or "all"}-{st.st_mtime_ns:x}-{st.st_size:x}-{loc_sig}"'
            payload = _slice_i18n_packs_for_lang(target, lang_q)
            send_bytes(handler, payload, _UI_ASSET_MIME[".json"], etag=etag, cache_control=cache_ctrl, nosniff=True)
            return True
        mime = _UI_ASSET_MIME.get(target.suffix.lower(), "application/octet-stream")
        etag = f'"azu-{fname}-{st.st_mtime_ns:x}-{st.st_size:x}"'
        send_bytes(handler, target.read_bytes(), mime, etag=etag, cache_control=cache_ctrl, nosniff=True)
        return True

    target = resolve_ui_asset_path(req_path, wf_root=wf_root)
    if target is None:
        return False
    st = target.stat()
    mime = _UI_ASSET_MIME[target.suffix.lower()]
    etag = f'"azu-{target.name}-{st.st_mtime_ns:x}-{st.st_size:x}"'
    send_bytes(handler, target.read_bytes(), mime, etag=etag, cache_control=cache_ctrl, nosniff=True)
    return True


def read_html_bundle(html_path: Path | str, wf_root: Path | None = None) -> str:
    """Read an HTML file together with any linked local /assets/<ns>/*.{css,js} files (for tests/audits)."""
    hp = Path(html_path)
    raw = hp.read_text(encoding="utf-8", errors="ignore")
    parts = [raw]
    base_root = Path(wf_root).resolve() if wf_root is not None else Path(__file__).resolve().parents[1]
    seen: set[str] = set()
    for m in _UI_ASSET_TAG_RE.finditer(raw):
        url = m.group(1)
        if url in seen:
            continue
        seen.add(url)
        ap = resolve_ui_asset_path(url, wf_root=base_root)
        if ap is not None and ap.is_file():
            txt = ap.read_text(encoding="utf-8", errors="ignore")
            if ap.suffix.lower() == ".css":
                parts.append(f"\n<style data-asset=\"{url}\">\n{txt}\n</style>")
            else:
                parts.append(f"\n<script data-asset=\"{url}\">\n{txt}\n</script>")
    return "".join(parts)


def dispatch_common_tool_get(
    handler,
    req_path: str,
    qs: dict[str, list[str]] | None = None,
    *,
    guide_path: Path | None = None,
    guide_path_prefix: str = "tools/",
    guide_missing_text: str = "# Guide not found",
    registry_root: Path | None = None,
    registry_loader=None,
    asset_root: Path | None = None,
    nosniff: bool = True,
) -> bool:
    """Handle shared GET /favicon.svg, /favicon.ico, /api/guide, and /api/registry routes across local tool servers."""
    if req_path in ("/favicon.svg", "/favicon.ico"):
        return serve_favicon(handler, req_path, asset_root)
    if req_path == "/api/guide" and guide_path is not None:
        base_gp = Path(guide_path)
        req_lang = ((qs or {}).get("lang") or [""])[0]
        eff_gp = resolve_localized_guide(base_gp, req_lang) or base_gp
        content = eff_gp.read_text(encoding="utf-8", errors="replace") if eff_gp.is_file() else guide_missing_text
        if base_gp.name == "shared_lib.md":
            try:
                import shared_lib as _shared_lib_mod
                content = _shared_lib_mod.append_catalog_reference_markdown(
                    content, lang=req_lang, wf_root=base_gp.parents[2]
                )
            except (ImportError, OSError, ValueError):
                pass
        send_json(
            handler,
            {"ok": True, "path": f"{guide_path_prefix}{eff_gp.name}", "content": content},
            nosniff=nosniff,
        )
        return True
    if req_path == "/api/registry" and (callable(registry_loader) or registry_root is not None):
        if callable(registry_loader):
            repos = registry_loader()
        else:
            rp = Path(registry_root).expanduser().resolve()
            repos = [{"repo_name": rp.name, "full_name": detect_github_slug(rp), "target_dir": str(rp)}]
        send_json(handler, {"ok": True, "repos": repos}, nosniff=nosniff)
        return True
    return False


_LOCAL_HTTP_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _extract_host_name(raw: str) -> str:
    val = str(raw or "").strip().lower()
    if not val:
        return ""
    if val.startswith("["):
        end = val.find("]")
        return val[1:end] if end > 1 else ""
    return val.split(":", 1)[0]


def guard_local_post(handler) -> bool:
    """Reject cross-origin / non-local POST requests to protect local-only tool APIs."""
    headers = getattr(handler, "headers", None)
    if headers is None:
        return True
    host_name = _extract_host_name(headers.get("Host") or "")
    if host_name and host_name not in _LOCAL_HTTP_HOSTS:
        send_json(handler, {"ok": False, "error": "Forbidden: non-local Host header."}, status=HTTPStatus.FORBIDDEN, nosniff=True)
        return False
    sec_fetch = str(headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sec_fetch == "cross-site":
        send_json(handler, {"ok": False, "error": "Forbidden: cross-site POST blocked."}, status=HTTPStatus.FORBIDDEN, nosniff=True)
        return False
    for hdr in ("Origin", "Referer"):
        raw_ref = str(headers.get(hdr) or "").strip()
        if not raw_ref:
            continue
        if raw_ref.lower() == "null":
            send_json(handler, {"ok": False, "error": "Forbidden: null Origin blocked."}, status=HTTPStatus.FORBIDDEN, nosniff=True)
            return False
        from urllib.parse import urlsplit as _urlsplit
        parsed = _urlsplit(raw_ref)
        ref_host = str(parsed.hostname or "").strip().lower()
        if ref_host not in _LOCAL_HTTP_HOSTS:
            send_json(handler, {"ok": False, "error": f"Forbidden: cross-origin {hdr} blocked."}, status=HTTPStatus.FORBIDDEN, nosniff=True)
            return False
    return True


def make_tool_handler(
    html_path: Path,
    *,
    root_dir: Path,
    title: str = "Local Tool",
    include_base_css: bool = True,
    extra_html_paths: tuple[str, ...] = (),
    on_get=None,
    on_post=None,
    on_get_direct=None,
    on_post_direct=None,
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
            if serve_ui_asset(self, path, root_p):
                return
            if path in ("/", "/index.html") or path in extra_html_paths:
                body = inject_shared_ui(html_p.read_bytes(), root_p, include_base_css=include_base_css, include_diff_ui=None, external_assets=True)
                send_bytes(self, body, "text/html; charset=utf-8", nosniff=True)
                return
            if path == "/api/versions":
                send_json(self, resolve_repo_versions(root_p, v_targets), nosniff=True)
                return
            eff_guide = guide_p
            if path == "/api/guide" and eff_guide is None:
                cand = resolve_tool_guide_path(
                    root_p,
                    self.headers.get("Referer") or "",
                    (qs.get("tool") or [""])[0],
                    default_path=root_p / "tools" / "GUIDE.md",
                )
                eff_guide = cand if cand.is_file() else None
                if eff_guide is None:
                    send_json(self, {"ok": True, "content": "# Guide not found"}, nosniff=True)
                    return
            if dispatch_common_tool_get(self, path, qs, guide_path=eff_guide, registry_root=root_p):
                return
            if callable(on_get):
                try:
                    res = on_get(path, qs)
                    if res is not None:
                        if len(res) == 2:
                            code, payload = res
                            send_json(self, payload, status=code, nosniff=True)
                        elif len(res) == 3:
                            code, raw_b, ctype = res
                            send_bytes(self, raw_b, ctype, status=code, nosniff=True)
                        else:
                            code, raw_b, ctype, extra_h = res
                            send_bytes(self, raw_b, ctype, status=code, nosniff=True, extra_headers=extra_h)
                        return
                except Exception as exc:
                    send_json(self, {"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST, nosniff=True)
                    return
            if callable(on_get_direct) and on_get_direct(self, path, qs):
                return
            send_json(self, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND, nosniff=True)

        def do_POST(self):
            if not guard_local_post(self):
                return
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
            if callable(on_post_direct):
                try:
                    if on_post_direct(self, path, data):
                        return
                except Exception as exc:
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
        except (tk.TclError, AttributeError, RuntimeError):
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
    include_base_css: bool = True,
    on_get=None,
    on_post=None,
    guide_path: Path | None = None,
    version_targets: dict[str, list[str]] | None = None,
    argv=None,
) -> int:
    """One-call local web tool server with --port, --no-open, auto-close watchdog, and shared UI injection."""
    import argparse

    ap = argparse.ArgumentParser(description=f"Launch {title}")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=default_port)
    ap.add_argument("--no-open", "--no-browser", dest="no_open", action="store_true")
    args = ap.parse_args(argv)

    handler_cls = make_tool_handler(
        html_path,
        root_dir=root_dir,
        title=title,
        include_base_css=include_base_css,
        on_get=on_get,
        on_post=on_post,
        guide_path=guide_path,
        version_targets=version_targets,
    )
    return run_tool_server(
        handler_cls,
        host=args.host,
        port=args.port,
        open_browser=not args.no_open,
        label=title,
    )


def run_tool_server(
    handler_cls,
    *,
    host: str = "127.0.0.1",
    port: int = 8780,
    open_browser: bool = True,
    label: str = "Local Tool",
) -> int:
    """Run a local ThreadingHTTPServer with open-port discovery, optional browser launch, and auto-close watchdog."""
    import webbrowser
    from http.server import ThreadingHTTPServer

    bound_port = find_open_port(host, int(port or 8780))
    url = f"http://{host}:{bound_port}/"
    server = ThreadingHTTPServer((host, bound_port), handler_cls)
    print(f"{label} running at {url}", flush=True)
    print("Close the browser tab or press Ctrl+C to stop.", flush=True)
    if open_browser and os.environ.get("AZUSTOCK_NO_BROWSER") != "1":
        state = make_auto_close_state()
        server._auto_close_state = state
        start_auto_close_watchdog(server, state, label)
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\nStopping {label}...")
    finally:
        server.server_close()
    return 0


def json_str(data: dict, key: str, default: str = "") -> str:
    val = data.get(key)
    return str(val if val else default)


def json_raw_str(data: dict, key: str) -> str:
    val = data.get(key)
    return "" if val is None else str(val)


def json_int(data: dict, key: str, default: int = 0) -> int:
    return int(data.get(key) or default)


def json_bool(data: dict, key: str, default: bool = False) -> bool:
    return bool(data.get(key, default))


def json_list(data: dict, key: str):
    val = data.get(key)
    return val if isinstance(val, list) else None


def json_dict(data: dict, key: str):
    val = data.get(key)
    return val if isinstance(val, dict) else None

def open_folder_in_os(path: Path | str) -> bool:
    """Open a local directory in the OS file explorer (Windows / macOS / Linux)."""
    target = Path(path).expanduser().resolve()
    if not target.is_dir():
        return False
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
        return True
    except OSError:
        return False


def reveal_path_in_os(path: Path | str) -> bool:
    """Reveal a local file in the OS file explorer (or open directory if folder)."""
    target = Path(path).expanduser().resolve()
    if not target.exists():
        return False
    if target.is_dir():
        return open_folder_in_os(target)
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", f"/select,{target}"])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target.parent)])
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
_GIT_META_CACHE: dict[tuple[str, str], tuple[float, tuple[int, int], str]] = {}
_GIT_META_LOCK = threading.Lock()
_GIT_META_TTL_SEC = 60.0


def parallel_map(fn, items, *, threshold: int = 2, max_workers: int | None = None) -> list:
    """Map fn over items in order, using ThreadPoolExecutor when len(items) >= threshold."""
    seq = list(items)
    if len(seq) >= max(2, int(threshold)):
        default_w = min(16, (os.cpu_count() or 4) + 2)
        workers = min(len(seq), max(1, int(max_workers) if max_workers is not None else default_w))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(fn, seq))
    return [fn(item) for item in seq]


def resolve_git_repo(target_dir: str | Path) -> tuple[Path | None, str]:
    """Resolve and validate that target_dir is inside a Git repository, returning repo toplevel."""
    raw = str(target_dir or "").strip()
    if not raw:
        return None, "Repository path is required"
    p = Path(raw).expanduser().resolve()
    if not p.is_dir():
        return None, f"Directory not found: {p}"
    rc, out, _ = run_git(p, ["rev-parse", "--show-toplevel"], timeout=5)
    if rc != 0 or not out.strip():
        return None, f"Not a Git repository: {p}"
    return Path(out.strip()), ""


def _resolve_git_dir(root: Path) -> Path | None:
    git_entry = root / ".git"
    if git_entry.is_dir():
        return git_entry
    if git_entry.is_file():
        try:
            first = git_entry.read_text(encoding="utf-8", errors="ignore").splitlines()[0].strip()
            if first.lower().startswith("gitdir:"):
                raw = first.split(":", 1)[1].strip()
                cand = (root / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
                if cand.is_dir():
                    return cand
        except (OSError, IndexError):
            pass
    return None


def _git_meta_stamp(root: Path) -> tuple[int, int]:
    git_dir = _resolve_git_dir(root)
    if git_dir is None:
        git_file = root / ".git"
        if git_file.is_file():
            try:
                return (git_file.stat().st_mtime_ns, 0)
            except OSError:
                return (0, 0)
        return (0, 0)
    mtimes: list[int] = []
    for name in ("HEAD", "config"):
        try:
            mtimes.append((git_dir / name).stat().st_mtime_ns)
        except OSError:
            mtimes.append(0)
    return (mtimes[0], mtimes[1])


def _get_git_meta_cached(kind: str, root: Path, loader) -> str:
    try:
        key_root = str(root.expanduser().resolve())
    except OSError:
        key_root = str(root)
    stamp = _git_meta_stamp(Path(key_root))
    now = time.monotonic()
    key = (kind, key_root)
    with _GIT_META_LOCK:
        hit = _GIT_META_CACHE.get(key)
        if hit is not None and hit[1] == stamp and (now - hit[0]) < _GIT_META_TTL_SEC:
            return hit[2]
    val = loader(Path(key_root))
    with _GIT_META_LOCK:
        if len(_GIT_META_CACHE) > 256:
            _GIT_META_CACHE.clear()
        _GIT_META_CACHE[key] = (now, stamp, val)
    return val


def invalidate_git_meta_cache(target_dir: str | Path | None = None) -> None:
    """Evict cached Git metadata (slug/actor) for target_dir, or all entries if None."""
    if target_dir is None:
        with _GIT_META_LOCK:
            _GIT_META_CACHE.clear()
        return
    try:
        key_root = str(Path(target_dir).expanduser().resolve())
    except OSError:
        key_root = str(target_dir)
    with _GIT_META_LOCK:
        for k in [k for k in _GIT_META_CACHE if k[1] == key_root]:
            _GIT_META_CACHE.pop(k, None)


AZU_WORKFLOWS_DIR = ".azuworkflows"


def resolve_azu_file(root_dir: Path | str, filename: str, *, legacy_rels: tuple[str, ...] = ()) -> Path:
    """Resolve a managed config/manifest file, preferring .azuworkflows/ then tools/ then legacy_rels."""
    root = Path(root_dir)
    for rel in (f"{AZU_WORKFLOWS_DIR}/{filename}", f"tools/{filename}", *legacy_rels):
        cand = root / rel
        if cand.is_file():
            return cand
    return root / AZU_WORKFLOWS_DIR / filename


def resolve_azu_write_path(root_dir: Path | str, filename: str, *, wf_root: Path | str | None = None) -> Path:
    """Resolve target write path: tools/ for azu-workflows itself or legacy-only repos; .azuworkflows/ otherwise."""
    root = Path(root_dir).resolve()
    if wf_root is not None and root == Path(wf_root).resolve():
        return root / "tools" / filename
    azu_dir = root / AZU_WORKFLOWS_DIR
    legacy_p = root / "tools" / filename
    if azu_dir.is_dir() or not legacy_p.is_file():
        return azu_dir / filename
    return legacy_p


def detect_github_slug(target_dir: str | Path, fallback_name: str = "") -> str:
    """Return 'owner/repo' parsed from git remote origin URL, or fallback_name / folder name."""
    root = Path(target_dir)
    fb = fallback_name or root.name

    def _load(resolved: Path) -> str:
        try:
            r = subprocess.run(
                ["git", "-C", str(resolved), "remote", "get-url", "origin"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            )
            if r.returncode == 0:
                url = r.stdout.strip()
                m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", url, re.I)
                if m:
                    return m.group(1)
        except (OSError, subprocess.SubprocessError):
            pass
        return ""

    return _get_git_meta_cached("slug", root, _load) or fb


def detect_git_actor(target_dir: str | Path) -> str:
    """Return local git user.name (or latest commit author) for local Discord embed preview."""
    root = Path(target_dir)

    def _load(resolved: Path) -> str:
        for cmd in (
            ["git", "-C", str(resolved), "config", "user.name"],
            ["git", "-C", str(resolved), "log", "-1", "--format=%an"],
        ):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3)
                if r.returncode == 0 and r.stdout.strip():
                    return r.stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass
        return ""

    return _get_git_meta_cached("actor", root, _load)


try:
    from .atomic_io import atomic_write_json, atomic_write_text
except ImportError:
    from atomic_io import atomic_write_json, atomic_write_text  # type: ignore[no-redef]


DEFAULT_AUDIT_SKIP_DIRS: frozenset[str] = frozenset({
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
    ".azu-backups", ".azu-shared-workflows", ".backups", "backups",
    ".gh-pages-temp", ".cache", "dist", "build", "tools/public-site-inventory",
})


def matches_any_glob(rel_posix: str, globs: tuple[str, ...] | list[str]) -> bool:
    """Return True if a POSIX relative path matches any glob or folder-prefix rule."""
    import fnmatch

    for pat in globs:
        clean = str(pat or "").replace("\\", "/").lstrip("/")
        if not clean:
            continue
        if clean.endswith("/") and (rel_posix == clean.rstrip("/") or rel_posix.startswith(clean)):
            return True
        if fnmatch.fnmatch(rel_posix, clean) or fnmatch.fnmatch(Path(rel_posix).name, clean):
            return True
    return False


def is_test_rel_path(rel_posix: str) -> bool:
    """Return True if a POSIX relative path belongs to a test directory or test_* file."""
    parts = [p.lower() for p in rel_posix.split("/")]
    return "tests" in parts or Path(rel_posix).name.lower().startswith("test_")


def append_step_summary(md: str) -> bool:
    """Append Markdown content to GITHUB_STEP_SUMMARY when running in GitHub Actions."""
    gh_sum = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if not gh_sum:
        return False
    with open(gh_sum, "a", encoding="utf-8") as fh:
        fh.write("\n" + md)
    return True
def find_winget_bin() -> str | None:
    """Locate winget.exe on Windows, checking WindowsApps when PATH is stale."""
    found = shutil.which("winget")
    if found:
        return found
    if sys.platform.startswith("win"):
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            cand = Path(local_app) / "Microsoft" / "WindowsApps" / "winget.exe"
            if cand.is_file():
                return str(cand)
    return None


def _ensure_dir_in_path(dir_path: Path) -> None:
    """Prepend dir_path to current process PATH if not already present (no Hub restart needed)."""
    d = str(dir_path)
    cur = os.environ.get("PATH", "")
    parts = [p for p in cur.split(os.pathsep) if p]
    norm_d = os.path.normcase(os.path.normpath(d))
    if not any(os.path.normcase(os.path.normpath(p)) == norm_d for p in parts):
        os.environ["PATH"] = d + (os.pathsep + cur if cur else "")


def find_gh_bin() -> str | None:
    """Locate GitHub CLI (gh) executable, checking common Windows install paths when PATH is stale."""
    found = shutil.which("gh")
    if found:
        return found
    if sys.platform.startswith("win"):
        candidates = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI" / "gh.exe",
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "GitHub CLI" / "gh.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "GitHub CLI" / "gh.exe",
        ]
        for cand in candidates:
            if cand.is_file():
                _ensure_dir_in_path(cand.parent)
                return str(cand)
    return None


def _default_gh_install_command() -> tuple[str, bool]:
    if sys.platform.startswith("win"):
        return "winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements", bool(find_winget_bin())
    if sys.platform == "darwin":
        return "brew install gh", False
    return "sudo apt install gh", False


def parse_gh_auth_accounts(auth_output: str) -> tuple[str, list[dict]]:
    """Parse all logged-in GitHub accounts, active flag, protocol, and token scopes from `gh auth status`."""
    active_user = ""
    accounts: list[dict] = []
    seen: dict[str, dict] = {}
    cur: dict | None = None
    for raw in str(auth_output or "").splitlines():
        ln = raw.strip()
        m = re.search(r"Logged in to\s+\S+\s+(?:account|as)\s+([A-Za-z0-9-]+)", ln, re.IGNORECASE)
        if m:
            uname = m.group(1)
            cur = seen.get(uname.lower())
            if cur is None:
                cur = {"user": uname, "active": False, "protocol": "", "scopes": []}
                seen[uname.lower()] = cur
                accounts.append(cur)
            continue
        if cur is not None:
            if "Active account:" in ln:
                is_act = "true" in ln.lower()
                cur["active"] = is_act
                if is_act:
                    active_user = cur["user"]
                continue
            mp = re.search(r"Git operations protocol:\s*([A-Za-z0-9_-]+)", ln, re.IGNORECASE)
            if mp:
                cur["protocol"] = mp.group(1).strip().lower()
                continue
            ms = re.search(r"Token scopes:\s*(.+)$", ln, re.IGNORECASE)
            if ms:
                raw_scopes = ms.group(1).strip()
                scopes = [s.strip().strip("'\"") for s in raw_scopes.split(",") if s.strip().strip("'\"")]
                cur["scopes"] = scopes
                continue
    if not active_user and accounts:
        active_user = accounts[0]["user"]
        accounts[0]["active"] = True
    return active_user, accounts


def is_gh_git_credential_configured() -> bool:
    """Return True if Git HTTPS credential helper for github.com is bound to gh CLI."""
    git_bin = shutil.which("git")
    if not git_bin:
        return False
    pattern = re.compile(r"(?:^|[\s/\\!\"'])gh(?:\.exe)?\s+auth\s+git-credential", re.IGNORECASE)
    for args in (
        [git_bin, "config", "--global", "--get-all", "credential.https://github.com.helper"],
        [git_bin, "config", "--get-all", "credential.https://github.com.helper"],
    ):
        try:
            proc = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=4,
                check=False,
            )
            if proc.returncode == 0 and pattern.search(proc.stdout or ""):
                return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False


def get_repo_git_author(target_dir: str | Path = "") -> dict:
    """Return effective git config user.name / user.email for target_dir (read-only)."""
    if not str(target_dir or "").strip():
        return {"name": "", "email": ""}
    cand = Path(str(target_dir)).expanduser().resolve()
    if not cand.is_dir():
        return {"name": "", "email": ""}
    rc_n, out_n, _ = run_git(cand, ["config", "user.name"], timeout=4)
    rc_e, out_e, _ = run_git(cand, ["config", "user.email"], timeout=4)
    return {
        "name": (out_n or "").strip() if rc_n == 0 else "",
        "email": (out_e or "").strip() if rc_e == 0 else "",
    }


def set_repo_git_author(target_dir: str | Path, name: str, email: str) -> dict:
    """Set local git config user.name and user.email for a repository."""
    raw_dir = str(target_dir or "").strip()
    if not raw_dir:
        return {"ok": False, "error": "Missing target repository directory."}
    cand = Path(raw_dir).expanduser().resolve()
    if not cand.is_dir():
        return {"ok": False, "error": f"Directory not found: {cand}"}
    rc_wt, out_wt, _ = run_git(cand, ["rev-parse", "--is-inside-work-tree"], timeout=4)
    if rc_wt != 0 or (out_wt or "").strip().lower() != "true":
        return {"ok": False, "error": "Target directory is not a Git repository."}
    clean_name = str(name or "").strip()
    clean_email = str(email or "").strip()
    if not clean_name or not clean_email:
        return {"ok": False, "error": "Commit author name and email cannot be empty."}
    if any(ch in clean_name + clean_email for ch in ("\n", "\r", "\x00")) or len(clean_name) > 200 or len(clean_email) > 200:
        return {"ok": False, "error": "Invalid commit author name or email format."}
    rc_n, _, err_n = run_git(cand, ["config", "--local", "user.name", clean_name], timeout=4)
    if rc_n != 0:
        return {"ok": False, "error": (err_n or "Failed to set user.name").strip()}
    rc_e, _, err_e = run_git(cand, ["config", "--local", "user.email", clean_email], timeout=4)
    if rc_e != 0:
        return {"ok": False, "error": (err_e or "Failed to set user.email").strip()}
    return {
        "ok": True,
        "repo_name": cand.name,
        "git_author": get_repo_git_author(cand),
    }


def get_gh_status(target_dir: str | Path = "") -> dict:
    """Inspect GitHub CLI installation & OAuth login state (including multi-account list)."""
    gh_bin = find_gh_bin()
    install_cmd, can_auto_install = _default_gh_install_command()
    login_cmd = "gh auth login --web -h github.com -p https"
    resolved_dir: Path | None = None
    if str(target_dir or "").strip():
        cand = Path(str(target_dir)).expanduser().resolve()
        if cand.is_dir():
            resolved_dir = cand
    base = {
        "ok": True,
        "gh_available": bool(gh_bin),
        "gh_bin": gh_bin or "",
        "gh_version": "",
        "gh_min_version": "2.40.0",
        "gh_version_ok": True,
        "authenticated": False,
        "gh_authenticated": False,
        "active_user": "",
        "gh_user": "",
        "accounts": [],
        "token_scopes": [],
        "git_protocol": "",
        "git_https_bound": is_gh_git_credential_configured(),
        "git_author": get_repo_git_author(resolved_dir) if resolved_dir else {"name": "", "email": ""},
        "repo_name": resolved_dir.name if resolved_dir else "",
        "platform": sys.platform,
        "install_cmd": install_cmd,
        "can_auto_install": can_auto_install,
        "login_cmd": login_cmd,
    }
    if not gh_bin:
        return base
    try:
        vproc = subprocess.run(
            [gh_bin, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        mv = re.search(r"gh version\s+(\d+)\.(\d+)\.(\d+)", (vproc.stdout or "") + " " + (vproc.stderr or ""), re.IGNORECASE)
        if mv:
            vt = (int(mv.group(1)), int(mv.group(2)), int(mv.group(3)))
            base["gh_version"] = f"{vt[0]}.{vt[1]}.{vt[2]}"
            base["gh_version_ok"] = vt >= (2, 40, 0)
    except (OSError, subprocess.SubprocessError):
        pass
    cwd = str(resolved_dir) if resolved_dir else None
    try:
        proc = subprocess.run(
            [gh_bin, "auth", "status"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        active_user, accounts = parse_gh_auth_accounts(out)
        if proc.returncode == 0 or accounts:
            base["authenticated"] = True
            base["gh_authenticated"] = True
            base["accounts"] = accounts
            active_acc = next((a for a in accounts if a.get("active")), accounts[0] if accounts else None)
            if active_acc:
                base["token_scopes"] = list(active_acc.get("scopes") or [])
                base["git_protocol"] = str(active_acc.get("protocol") or "")
            if active_user:
                base["active_user"] = active_user
                base["gh_user"] = active_user
            else:
                m = re.search(r"account\s+([A-Za-z0-9_.-]+)", out, re.IGNORECASE)
                if m:
                    base["active_user"] = m.group(1)
                    base["gh_user"] = m.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    return base


def switch_gh_account(target_dir: str | Path = "", user: str = "") -> dict:
    """Switch active GitHub CLI account via `gh auth switch --user <user>`."""
    gh_bin = find_gh_bin()
    if not gh_bin:
        return {"ok": False, "error": "GitHub CLI (gh) is not installed."}
    uname = str(user or "").strip()
    if not re.match(r"^[A-Za-z0-9-]{1,64}$", uname):
        return {"ok": False, "error": f"Invalid GitHub username: {user}"}
    cwd = None
    if str(target_dir or "").strip():
        cand = Path(str(target_dir)).expanduser().resolve()
        if cand.is_dir():
            cwd = str(cand)
    try:
        proc = subprocess.run(
            [gh_bin, "auth", "switch", "--user", uname],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc)}
    out_s = (proc.stdout or "").strip()
    err_s = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return {"ok": False, "error": (err_s or out_s or "gh auth switch failed").strip()}
    st = get_gh_status(target_dir)
    return {
        "ok": True,
        "user": st.get("active_user") or uname,
        "active_user": st.get("active_user") or uname,
        "accounts": st.get("accounts") or [],
        "git_author": get_repo_git_author(target_dir) if cwd else {"name": "", "email": ""},
        "output": (out_s or err_s).strip(),
    }


def install_gh_cli(target_dir: str | Path = "") -> dict:
    """Install GitHub CLI via winget on Windows (returns OS command on other platforms)."""
    install_cmd, _can_auto = _default_gh_install_command()
    if not sys.platform.startswith("win"):
        err_msg = f"Auto-install is supported on Windows via winget. Run manually: {install_cmd}"
        return {
            "ok": False,
            "ran": False,
            "supported": False,
            "command": install_cmd,
            "output": "",
            "error": err_msg,
            "stdout": "",
            "stderr": err_msg,
            "returncode": 1,
            "gh_available": bool(find_gh_bin()),
        }
    winget = find_winget_bin()
    if not winget:
        err_msg = "winget not found in PATH. Please install GitHub CLI from https://cli.github.com/."
        return {
            "ok": False,
            "ran": False,
            "supported": False,
            "command": install_cmd,
            "output": "",
            "error": err_msg,
            "stdout": "",
            "stderr": err_msg,
            "returncode": 1,
            "gh_available": bool(find_gh_bin()),
        }
    cwd = None
    if str(target_dir or "").strip():
        cand = Path(str(target_dir)).expanduser().resolve()
        if cand.is_dir():
            cwd = str(cand)
    args = [winget, "install", "--id", "GitHub.cli", "-e", "--accept-source-agreements", "--accept-package-agreements"]
    try:
        proc = subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=150,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "ok": False,
            "ran": True,
            "supported": True,
            "command": install_cmd,
            "output": "",
            "error": str(exc),
            "stdout": "",
            "stderr": str(exc),
            "returncode": 1,
            "gh_available": bool(find_gh_bin()),
        }
    gh_bin = find_gh_bin()
    out_s = (proc.stdout or "").strip()
    err_s = (proc.stderr or "").strip()
    ok = proc.returncode == 0 or bool(gh_bin)
    return {
        "ok": ok,
        "ran": True,
        "supported": True,
        "command": install_cmd,
        "output": "\n".join(p for p in (out_s, err_s) if p),
        "error": "" if ok else (err_s or f"winget exited with code {proc.returncode}"),
        "stdout": out_s,
        "stderr": err_s,
        "returncode": int(proc.returncode),
        "gh_available": bool(gh_bin),
        "gh_bin": gh_bin or "",
    }


def logout_gh_cli(target_dir: str | Path = "", user: str = "") -> dict:
    """Sign out of GitHub CLI (gh) for github.com without hanging on interactive prompts."""
    gh_bin = find_gh_bin()
    if not gh_bin:
        return {"ok": False, "error": "GitHub CLI (gh) is not installed."}
    st = get_gh_status(target_dir)
    target_user = str(user or st.get("active_user") or "").strip()
    args = [gh_bin, "auth", "logout", "-h", "github.com"]
    if target_user:
        args.extend(["-u", target_user])
    cwd = None
    if str(target_dir or "").strip():
        cand = Path(str(target_dir)).expanduser().resolve()
        if cand.is_dir():
            cwd = str(cand)
    try:
        proc = subprocess.run(
            args,
            cwd=cwd,
            input="Y\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc), "gh_status": get_gh_status(target_dir)}
    out_s = (proc.stdout or "").strip()
    err_s = (proc.stderr or "").strip()
    after = get_gh_status(target_dir)
    ok = proc.returncode == 0 or not after.get("authenticated")
    return {
        "ok": ok,
        "user": target_user,
        "output": "\n".join(p for p in (out_s, err_s) if p),
        "error": "" if ok else (err_s or out_s or "gh auth logout failed"),
        "gh_status": after,
    }


def launch_gh_login(target_dir: str | Path = "") -> dict:
    """Launch interactive 'gh auth login' window on Windows or return the command on other OS."""
    gh_bin = find_gh_bin()
    login_cmd = "gh auth login --web -h github.com -p https"
    if not gh_bin:
        return {"ok": False, "launched": False, "command": login_cmd, "error": "GitHub CLI (gh) is not installed yet."}
    cwd = None
    if str(target_dir or "").strip():
        cand = Path(str(target_dir)).expanduser().resolve()
        if cand.is_dir():
            cwd = str(cand)
    if sys.platform.startswith("win"):
        exe_cmd = f'"{gh_bin}" auth login --web -h github.com -p https' if " " in gh_bin else f"{gh_bin} auth login --web -h github.com -p https"
        try:
            subprocess.Popen(
                ["cmd", "/c", "start", "GitHub CLI Login", "cmd", "/k", exe_cmd],
                cwd=cwd,
            )
            return {"ok": True, "launched": True, "command": login_cmd}
        except OSError as exc:
            return {"ok": False, "launched": False, "command": login_cmd, "error": str(exc)}
    return {"ok": True, "launched": False, "command": login_cmd}


_GH_JOB_LOCK = threading.Lock()
_GH_JOBS: dict[str, dict] = {}
_GH_JOB_SEQ = 0
_GH_DEVICE_CODE_RE = re.compile(r"\b([A-Z0-9]{4}-[A-Z0-9]{4})\b")
_GH_DEVICE_URL_RE = re.compile(r"(https://github\.com/login/device\S*)", re.IGNORECASE)
_ANSI_ESC_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _clean_term_chunk(text: str) -> list[str]:
    cleaned = _ANSI_ESC_RE.sub("", text or "")
    out: list[str] = []
    for raw_line in cleaned.replace("\r\n", "\n").split("\n"):
        if "\r" in raw_line:
            segs = [s.strip() for s in raw_line.split("\r") if s.strip()]
            if segs:
                out.append(segs[-1])
        else:
            s = raw_line.rstrip()
            if s:
                out.append(s)
    return out


def start_gh_setup_job(action: str, target_dir: str | Path = "") -> dict:
    """Start an async streaming job ('install' or 'login') for the unified gh setup wizard."""
    global _GH_JOB_SEQ
    act = str(action or "").strip().lower()
    if act not in ("install", "login", "refresh-scopes"):
        return {"ok": False, "error": f"Unsupported action: {act}"}

    cwd = None
    if str(target_dir or "").strip():
        cand = Path(str(target_dir)).expanduser().resolve()
        if cand.is_dir():
            cwd = str(cand)

    install_cmd, _can_auto = _default_gh_install_command()
    login_cmd = "gh auth login --web -h github.com -p https"

    if act == "install":
        if not sys.platform.startswith("win"):
            return {
                "ok": False,
                "supported": False,
                "command": install_cmd,
                "error": f"Auto-install is supported on Windows via winget. Run manually: {install_cmd}",
            }
        winget = find_winget_bin()
        if not winget:
            return {
                "ok": False,
                "supported": False,
                "command": install_cmd,
                "error": "winget.exe not found. Please install GitHub CLI from https://cli.github.com/.",
            }
        argv = [winget, "install", "--id", "GitHub.cli", "-e", "--accept-source-agreements", "--accept-package-agreements"]
        display_cmd = install_cmd
    elif act == "refresh-scopes":
        gh_bin = find_gh_bin()
        refresh_cmd = "gh auth refresh -h github.com -s repo,workflow,read:org"
        if not gh_bin:
            return {"ok": False, "error": "GitHub CLI (gh) is not installed yet.", "command": refresh_cmd}
        argv = [gh_bin, "auth", "refresh", "-h", "github.com", "-s", "repo,workflow,read:org"]
        display_cmd = refresh_cmd
    else:
        gh_bin = find_gh_bin()
        if not gh_bin:
            return {"ok": False, "error": "GitHub CLI (gh) is not installed yet.", "command": login_cmd}
        argv = [gh_bin, "auth", "login", "--web", "-h", "github.com", "-p", "https"]
        display_cmd = login_cmd

    with _GH_JOB_LOCK:
        _GH_JOB_SEQ += 1
        job_id = f"ghjob_{_GH_JOB_SEQ}"
        job = {
            "id": job_id,
            "action": act,
            "command": display_cmd,
            "status": "running",
            "lines": [f"$ {display_cmd}"],
            "returncode": None,
            "device_code": "",
            "device_url": "",
            "error": "",
            "gh_status": None,
        }
        _GH_JOBS[job_id] = job
        # Keep at most 20 recent jobs
        if len(_GH_JOBS) > 20:
            oldest = list(_GH_JOBS.keys())[0]
            _GH_JOBS.pop(oldest, None)

    threading.Thread(
        target=_run_gh_setup_job_thread,
        args=(job, argv, cwd, act, target_dir),
        daemon=True,
    ).start()
    return {"ok": True, "job_id": job_id, "action": act, "command": display_cmd}


def _run_gh_setup_job_thread(job: dict, argv: list[str], cwd: str | None, act: str, target_dir: str | Path) -> None:
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except OSError as exc:
        with _GH_JOB_LOCK:
            job["lines"].append(f"[ERROR] {exc}")
            job["error"] = str(exc)
            job["returncode"] = 1
            job["status"] = "failed"
            job["gh_status"] = get_gh_status(target_dir)
        return

    sent_enter = False
    try:
        assert proc.stdout is not None
        for chunk in proc.stdout:
            new_lines = _clean_term_chunk(chunk)
            with _GH_JOB_LOCK:
                for ln in new_lines:
                    job["lines"].append(ln)
                    if act in ("login", "refresh-scopes"):
                        mc = _GH_DEVICE_CODE_RE.search(ln)
                        if mc and not job["device_code"]:
                            job["device_code"] = mc.group(1)
                        mu = _GH_DEVICE_URL_RE.search(ln)
                        if mu and not job["device_url"]:
                            job["device_url"] = mu.group(1)
                        if (not sent_enter) and ("press enter" in ln.lower() or "one-time code" in ln.lower()):
                            sent_enter = True
                            if not job["device_url"]:
                                job["device_url"] = "https://github.com/login/device"
                            try:
                                if proc.stdin:
                                    proc.stdin.write("\n")
                                    proc.stdin.flush()
                            except OSError:
                                pass
                if len(job["lines"]) > 400:
                    del job["lines"][:-400]
        rc = proc.wait(timeout=300)
    except Exception as exc:
        try:
            proc.kill()
        except OSError:
            pass
        with _GH_JOB_LOCK:
            job["lines"].append(f"[ERROR] {exc}")
            job["error"] = str(exc)
            job["returncode"] = 1
            job["status"] = "failed"
            job["gh_status"] = get_gh_status(target_dir)
        return
    finally:
        for stream in (proc.stdin, proc.stdout):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass

    st = get_gh_status(target_dir)
    ok = (rc == 0) or (act == "install" and bool(st.get("gh_available")))
    with _GH_JOB_LOCK:
        job["returncode"] = int(rc)
        job["gh_status"] = st
        if ok:
            job["status"] = "done"
            if act == "install":
                msg = "[OK] GitHub CLI (gh) detected and PATH refreshed (no Hub restart required)."
            elif act == "refresh-scopes":
                msg = "[OK] GitHub CLI token scopes refreshed."
            else:
                msg = f"[OK] Signed in to GitHub as {st.get('active_user') or 'GitHub'}."
            job["lines"].append(msg)
        else:
            job["status"] = "failed"
            job["error"] = f"Command exited with code {rc}"
            job["lines"].append(f"[FAILED] Process exited with code {rc}.")


def setup_gh_git_credential() -> dict:
    """Run `gh auth setup-git` so Git HTTPS pushes follow the active gh account."""
    gh_bin = find_gh_bin()
    if not gh_bin:
        return {"ok": False, "error": "GitHub CLI (gh) is not installed yet."}
    try:
        proc = subprocess.run(
            [gh_bin, "auth", "setup-git"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15.0,
        )
        out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        if proc.returncode != 0:
            return {"ok": False, "error": out or "gh auth setup-git failed"}
        return {"ok": True, "output": out or "Configured Git to use GitHub CLI credentials."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def poll_gh_setup_job(job_id: str, offset: int = 0) -> dict:
    """Poll streaming terminal output and status for a running gh setup job."""
    jid = str(job_id or "").strip()
    off = max(0, int(offset or 0))
    with _GH_JOB_LOCK:
        job = _GH_JOBS.get(jid)
        if not job:
            return {"ok": False, "error": "Job not found."}
        lines = job["lines"][off:]
        return {
            "ok": True,
            "job_id": jid,
            "action": job["action"],
            "command": job["command"],
            "status": job["status"],
            "lines": lines,
            "next_offset": len(job["lines"]),
            "returncode": job["returncode"],
            "device_code": job["device_code"],
            "device_url": job["device_url"],
            "error": job["error"],
            "gh_status": job["gh_status"],
        }


def run_git(
    root: Path,
    args: list[str],
    *,
    timeout: int = 15,
    env_extra: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run a git subcommand in root safely and return (returncode, stdout, stderr)."""
    env = dict(os.environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env_extra:
        env.update(env_extra)
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)


def parse_git_status_porcelain_b(raw: str) -> tuple[str, int, int, int]:
    """Parse `git status --porcelain=v1 -b` output into (branch, dirty_count, ahead, behind)."""
    branch = ""
    ahead = 0
    behind = 0
    dirty = 0
    for ln in (raw or "").splitlines():
        if not ln.strip():
            continue
        if ln.startswith("## "):
            hdr = ln[3:].strip()
            if hdr.startswith("HEAD (no branch)"):
                branch = "HEAD"
            else:
                m_unborn = re.match(r"^(?:No commits yet|Initial commit) on (.+)$", hdr)
                if m_unborn:
                    branch = m_unborn.group(1).strip()
                else:
                    main_part = hdr.split("...", 1)[0].strip()
                    branch = main_part.split(" [", 1)[0].strip()
            m_br = re.search(r"\[([^\]]+)\]$", hdr)
            if m_br:
                info = m_br.group(1)
                ma = re.search(r"ahead\s+(\d+)", info)
                mb = re.search(r"behind\s+(\d+)", info)
                if ma:
                    ahead = int(ma.group(1))
                if mb:
                    behind = int(mb.group(1))
        else:
            dirty += 1
    return branch, dirty, ahead, behind


def _run_git_ls_files(repo_str: str) -> frozenset[str]:
    try:
        r = subprocess.run(
            ["git", "-c", "core.quotepath=false", "ls-files", "-z"],
            cwd=repo_str,
            capture_output=True,
            timeout=5,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        if r.returncode != 0:
            return frozenset()
        raw = r.stdout.decode("utf-8", errors="ignore")
        return frozenset(p.replace("\\", "/") for p in raw.split("\x00") if p)
    except Exception:
        return frozenset()


@lru_cache(maxsize=16)
def _cached_git_tracked_files(repo_str: str, index_mtime_ns: int, index_size: int) -> frozenset[str]:
    del index_mtime_ns, index_size
    return _run_git_ls_files(repo_str)


def list_git_tracked_files(repo_root: Path | str) -> frozenset[str]:
    """Return POSIX relative paths tracked by Git, cached by .git/index mtime/size."""
    root = Path(repo_root).expanduser().resolve()
    git_dir = root / ".git"
    if not git_dir.exists():
        return frozenset()
    idx_file = git_dir / "index"
    try:
        if idx_file.is_file():
            st = idx_file.stat()
            return _cached_git_tracked_files(str(root), st.st_mtime_ns, st.st_size)
    except OSError:
        pass
    return _run_git_ls_files(str(root))


def run_audit_tool_cli(
    argv,
    *,
    description: str,
    label: str,
    default_root: Path | None = None,
    scan_fn,
    format_summary,
    has_failure,
    create_handler_fn,
    check_help: str = "Run CLI audit and exit non-zero on findings",
) -> int:
    """Shared CLI + local GUI launcher for standalone audit tools (--root/--port/--no-browser/--check/--json)."""
    import argparse
    try:
        from . import paths as _azu_paths
    except ImportError:
        from tools import paths as _azu_paths

    effective_default = default_root if default_root is not None else _azu_paths.resolve_work_root()
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("target_dir", nargs="?", type=Path, default=None, help="Target repository root directory (optional positional alias for --root)")
    parser.add_argument("--root", "--repo-root", dest="root", type=Path, default=None, help="Target repository root directory")
    parser.add_argument("--port", type=int, default=0, help="Port to bind for local GUI (0 for automatic)")
    parser.add_argument("--no-browser", "--no-open", dest="no_browser", action="store_true", help="Do not open browser automatically")
    parser.add_argument("--check", action="store_true", help=check_help)
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output CLI audit report as JSON")
    args = parser.parse_args(argv)
    resolved_root = (args.root or args.target_dir or effective_default).resolve()
    if args.check or args.as_json:
        rep = scan_fn(str(resolved_root))
        if args.as_json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            print(format_summary(rep))
        if rep.get("ok") is False:
            return 1
        if args.check and has_failure(rep):
            return 1
        return 0
    return run_tool_server(
        create_handler_fn(resolved_root),
        port=args.port,
        open_browser=not args.no_browser,
        label=label,
    )
