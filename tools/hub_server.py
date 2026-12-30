"""Hub manifest loader, CLI task runner, and subprocess tool lifecycle manager for azu-workflows."""
from __future__ import annotations

import atexit
import copy
from collections import deque
import importlib.util
import importlib.metadata
import json
import re
import shutil
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
for _p in (str(ROOT_DIR), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tool_runtime  # noqa: E402


def _load_paths_module():
    try:
        from . import paths as _azu_paths
    except ImportError:
        from tools import paths as _azu_paths
    return _azu_paths

HUB_CONFIG_PATH = TOOLS_DIR / "hub_config.json"


def resolve_github_repo_url(root_dir: Path, cfg: dict | None = None) -> str:
    """Resolve GitHub repository web URL from hub_config override or git remote origin."""
    explicit = str((cfg or {}).get("repo_url") or (cfg or {}).get("github_url") or "").strip()
    if explicit.startswith(("https://", "http://")):
        return explicit
    slug = tool_runtime.detect_github_slug(root_dir, fallback_name="__none__")
    if slug and slug != "__none__" and "/" in slug:
        return f"https://github.com/{slug}"
    return ""

_HUB_TASKS_STATE: dict[tuple[str, str], dict] = {}
_HUB_SUBPROCS: dict[str, dict] = {}
_HUB_LOCK = threading.Lock()


_AUTO_DISCOVER_SKIP = {"_azu_base", "__pycache__", "common", "tests", "test", "assets", ".backups", ".cache"}


def _auto_discover_tools(tools_root: Path, existing_tools: list[dict]) -> list[dict]:
    """Discover unregistered local web tools under tools/<id>/ and return Hub card entries."""
    if not tools_root.is_dir():
        return []
    known_ids = {str(t.get("id") or "").strip().lower() for t in existing_tools if isinstance(t, dict)}
    known_paths = set()
    for t in existing_tools:
        if isinstance(t, dict):
            for p in (t.get("paths") or []):
                known_paths.add(str(p).replace("\\", "/").strip("/").lower())
    discovered: list[dict] = []
    next_num = len(existing_tools) + 1
    for child in sorted(tools_root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith(".") or child.name in _AUTO_DISCOVER_SKIP:
            continue
        cid = child.name
        rel = f"tools/{cid}"
        rel_low = rel.lower()
        if cid.lower() in known_ids or rel_low in known_paths or any(kp.startswith(rel_low + "/") for kp in known_paths):
            continue
        py_files = sorted(p.stem for p in child.glob("*.py") if p.name != "__init__.py")
        if not py_files:
            continue
        has_web = False
        for stem in py_files:
            src = (child / f"{stem}.py").read_text(encoding="utf-8", errors="ignore")
            if any(k in src for k in ("serve_tool(", "HTTPServer", "ThreadingHTTPServer", "serve_local_http(")):
                has_web = True
                break
        if not has_web:
            continue
        mod_stem = cid if cid in py_files else py_files[0]
        discovered.append({
            "id": cid,
            "num": str(next_num),
            "name": cid.replace("_", " ").title(),
            "tag": "Auto",
            "mode": "subprocess",
            "module": f"tools.{cid}.{mod_stem}",
            "desc": f"Auto-discovered local tool ({rel}/)",
            "paths": [rel],
            "auto_discovered": True,
        })
        next_num += 1
    return discovered


def _tool_entry_available(repo_root: Path, entry: dict) -> bool:
    paths = entry.get("paths")
    if not isinstance(paths, list) or not paths:
        return True
    code_paths = [str(p) for p in paths if str(p).endswith((".py", ".html"))]
    if code_paths:
        return all((repo_root / p).exists() for p in code_paths)
    return any((repo_root / str(p)).exists() for p in paths)


def _task_entry_available(repo_root: Path, entry: dict) -> bool:
    cmd = entry.get("cmd")
    if not isinstance(cmd, list) or not cmd:
        return True
    first = str(cmd[0])
    if first == "-m" and len(cmd) >= 2:
        top_pkg = str(cmd[1]).split(".", 1)[0]
        if top_pkg == "tests" and not (repo_root / "tests").is_dir():
            return False
    elif first.endswith(".py") and not (repo_root / first).is_file():
        return False
    if "--logs-dir" in cmd:
        idx = cmd.index("--logs-dir")
        if idx + 1 < len(cmd) and not (repo_root / str(cmd[idx + 1])).is_dir():
            return False
    return True


def renumber_hub_entries(tools_list: list[dict], tasks_list: list[dict]) -> None:
    """Sequentially renumber numeric ``num`` labels across hub tools and tasks in place."""
    for idx, item in enumerate(tools_list, 1):
        if isinstance(item, dict) and str(item.get("num", "")).isdigit():
            item["num"] = str(idx)
    base_task_num = len(tools_list) + 1
    for offset, item in enumerate(tasks_list):
        if isinstance(item, dict) and str(item.get("num", "")).isdigit():
            item["num"] = str(base_task_num + offset)


def read_installed_license_text(package_name: str = "azu-workflows") -> str | None:
    """Read LICENSE from installed package dist-info metadata (PEP 639 / legacy fallback)."""
    try:
        dist = importlib.metadata.distribution(package_name)
    except importlib.metadata.PackageNotFoundError:
        return None
    for rel in ("licenses/LICENSE", "LICENSE"):
        try:
            text = dist.read_text(rel)
            if text:
                return text
        except OSError:
            continue
    return None


def _guide_entry_available(repo_root: Path, entry: dict) -> bool:
    rel = str(entry.get("file") or "").strip()
    if not rel:
        return True
    if (repo_root / rel).is_file():
        return True
    if rel.upper() == "LICENSE" and repo_root.resolve() == ROOT_DIR.resolve():
        return read_installed_license_text() is not None
    return False


def load_hub_config(config_path: Path = HUB_CONFIG_PATH) -> dict:
    cfg = {
        "brand": "AzuWorkflows",
        "title": "AzuWorkflows Local Tools Hub",
        "subtitle": "",
        "tools": [],
        "tasks": [],
        "guides": [],
    }
    if config_path.is_file():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                cfg = data
        except (OSError, ValueError):
            pass
    repo_root = config_path.resolve().parent.parent
    raw_tools = [t for t in (cfg.get("tools") or []) if isinstance(t, dict)]
    tools_list = [t for t in raw_tools if _tool_entry_available(repo_root, t)]
    raw_tasks = [t for t in (cfg.get("tasks") or []) if isinstance(t, dict)]
    tasks_list = [t for t in raw_tasks if _task_entry_available(repo_root, t)]
    raw_guides = [g for g in (cfg.get("guides") or []) if isinstance(g, dict)]
    guides_list = [g for g in raw_guides if _guide_entry_available(repo_root, g)]
    if len(tools_list) != len(raw_tools) or len(tasks_list) != len(raw_tasks):
        renumber_hub_entries(tools_list, tasks_list)
    tools_list.extend(_auto_discover_tools(config_path.parent, tools_list))
    cfg["tools"] = tools_list
    cfg["tasks"] = tasks_list
    cfg["guides"] = guides_list
    return cfg


def stop_all_hub_subprocs() -> None:
    with _HUB_LOCK:
        for rec in list(_HUB_SUBPROCS.values()):
            proc = rec.get("proc")
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        proc.kill()
                        proc.wait(timeout=1)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                if proc.stdout:
                    try:
                        proc.stdout.close()
                    except OSError:
                        pass
        _HUB_SUBPROCS.clear()


atexit.register(stop_all_hub_subprocs)


def start_hub_subproc_tool(tool_id: str, *, root_dir: Path = ROOT_DIR, config_path: Path | None = None) -> dict:
    cfg = load_hub_config(resolve_target_hub_config(root_dir, config_path))
    tdef = next((t for t in (cfg.get("tools") or []) if t.get("id") == tool_id), None)
    if not tdef or tdef.get("mode") != "subprocess" or not (tdef.get("module") or tdef.get("script")):
        raise ValueError(f"Tool '{tool_id}' is not a subprocess tool.")
    with _HUB_LOCK:
        cur = _HUB_SUBPROCS.get(tool_id)
        if cur and cur["proc"].poll() is None:
            return {"ok": True, "url": cur["url"]}
    port = tool_runtime.find_open_port("127.0.0.1", int(tdef.get("port") or 8810))
    url = f"http://127.0.0.1:{port}/"
    env = os.environ.copy()
    env["AZU_HUB_MANAGED"] = "1"
    env.update({"PYTHONUTF8": "1", "AZUSTOCK_NO_BROWSER": "1", "PYTHONUNBUFFERED": "1"})
    py_exe = get_project_python_override(Path(root_dir)) or sys.executable
    if tdef.get("script"):
        root_resolved = Path(root_dir).resolve()
        script_path = (root_resolved / str(tdef["script"])).resolve()
        try:
            script_path.relative_to(root_resolved)
        except ValueError as exc:
            raise ValueError(f"Tool '{tool_id}' script escapes project root: {tdef['script']}") from exc
        if not script_path.is_file():
            raise ValueError(f"Tool '{tool_id}' script not found: {tdef['script']}")
        cmd = [py_exe, "-u", str(script_path), *(tdef.get("base_args") or []), "--port", str(port), "--no-open"]
    else:
        cmd = [py_exe, "-u", "-m", str(tdef["module"]), *(tdef.get("base_args") or []), "--port", str(port), "--no-open"]
    proc = subprocess.Popen(
        cmd, cwd=str(root_dir), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    tail_lines: list[str] = []

    def _drain_stdout():
        if not proc.stdout:
            return
        try:
            for line in proc.stdout:
                tail_lines.append(line.rstrip())
                if len(tail_lines) > 25:
                    del tail_lines[:-25]
        except (OSError, ValueError):
            pass

    threading.Thread(target=_drain_stdout, daemon=True).start()
    with _HUB_LOCK:
        _HUB_SUBPROCS[tool_id] = {"proc": proc, "url": url}

    import socket as _sock
    ready = False
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            break
        try:
            with _sock.create_connection(("127.0.0.1", port), timeout=0.12):
                ready = True
                break
        except OSError:
            time.sleep(0.05)

    if proc.poll() is not None:
        with _HUB_LOCK:
            _HUB_SUBPROCS.pop(tool_id, None)
        err_tail = " | ".join(tail_lines[-4:]) if tail_lines else f"exit code {proc.returncode}"
        raise RuntimeError(f"Tool '{tool_id}' exited early: {err_tail}")
    if not ready:
        stop_hub_subproc_tool(tool_id)
        err_tail = " | ".join(tail_lines[-3:]) if tail_lines else "port did not open in time"
        raise RuntimeError(f"Tool '{tool_id}' timed out starting on port {port}: {err_tail}")
    return {"ok": True, "url": url}


def stop_hub_subproc_tool(tool_id: str) -> dict:
    with _HUB_LOCK:
        rec = _HUB_SUBPROCS.pop(tool_id, None)
    if rec and rec.get("proc") is not None and rec["proc"].poll() is None:
        try:
            rec["proc"].terminate()
        except OSError:
            pass
    return {"ok": True}



_MODULE_TO_PIP = {
    "PIL": "pillow",
    "fitz": "pymupdf",
    "yaml": "PyYAML",
    "cv2": "opencv-python",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
}
_PIP_TO_MODULE = {v.lower(): k for k, v in _MODULE_TO_PIP.items()}
_RE_NO_MODULE = re.compile(r"No module named ['\"]([A-Za-z0-9_.-]+)['\"]")
_RE_SAFE_PKG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_RE_REQ_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _module_is_available(mod_name: str) -> bool:
    top = mod_name.split(".")[0].strip()
    if not top:
        return True
    try:
        return importlib.util.find_spec(top) is not None
    except Exception:
        return False


def detect_missing_packages(output: str, root_dir: Path | None = None) -> tuple[list[str], str]:
    """Extract missing Python packages from task output and cross-check requirements.txt."""
    found_mods = []
    for m in _RE_NO_MODULE.finditer(output or ""):
        top = m.group(1).split(".")[0].strip()
        if top and top not in found_mods:
            found_mods.append(top)
    if not found_mods:
        return [], ""

    pkgs: list[str] = []
    seen: set[str] = set()
    for mod in found_mods:
        pip_name = _MODULE_TO_PIP.get(mod, mod)
        if _RE_SAFE_PKG.match(pip_name) and pip_name.lower() not in seen:
            seen.add(pip_name.lower())
            pkgs.append(pip_name)

    req_rel = ""
    if root_dir is not None:
        base = Path(root_dir)
        for rel in ("tools/requirements.txt", "requirements.txt"):
            cand = base / rel
            if cand.is_file():
                req_rel = rel
                try:
                    for raw_line in cand.read_text(encoding="utf-8", errors="ignore").splitlines():
                        line = raw_line.split("#", 1)[0].strip()
                        if not line or line.startswith("-"):
                            continue
                        rm = _RE_REQ_NAME.match(line)
                        if not rm:
                            continue
                        req_pkg = rm.group(1)
                        mod_name = _PIP_TO_MODULE.get(req_pkg.lower(), req_pkg.replace("-", "_"))
                        if not _module_is_available(mod_name) and _RE_SAFE_PKG.match(req_pkg):
                            if req_pkg.lower() not in seen:
                                seen.add(req_pkg.lower())
                                pkgs.append(req_pkg)
                except OSError:
                    pass
                break
    return pkgs, req_rel


def _validate_package_names(packages: list[str]) -> list[str]:
    clean: list[str] = []
    seen: set[str] = set()
    for raw in (packages or []):
        name = str(raw or "").strip()
        if not name or not _RE_SAFE_PKG.match(name):
            raise ValueError(f"Invalid package name: {raw!r}")
        key = name.lower()
        if key not in seen:
            seen.add(key)
            clean.append(name)
    if not clean:
        raise ValueError("No valid Python packages specified.")
    return clean


def install_python_packages(packages: list[str]) -> dict:
    """Install validated Python packages into the active interpreter via pip."""
    clean = _validate_package_names(packages)
    cmd = [sys.executable, "-m", "pip", "install", *clean]
    env = os.environ.copy()
    env.update({"PYTHONUTF8": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"})
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        env=env,
    )
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "packages": clean,
        "python_executable": sys.executable,
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "output": (proc.stdout or "")[-12000:],
    }



_PIP_INSTALLS: dict[str, dict] = {}


def resolve_target_hub_config(root_dir: Path | str, config_path: Path | None = None, *, for_write: bool = False) -> Path:
    """Resolve hub_config.json path, preferring .azuworkflows/hub_config.json for external projects."""
    if config_path is not None:
        return Path(config_path)
    root = Path(root_dir).resolve()
    if root == ROOT_DIR.resolve():
        return HUB_CONFIG_PATH
    if for_write:
        return tool_runtime.resolve_azu_write_path(root, "hub_config.json", wf_root=ROOT_DIR)
    return tool_runtime.resolve_azu_file(root, "hub_config.json")


def get_project_python_override(root_dir: Path | None) -> str:
    """Read optional per-project Python interpreter path from tools/.azu_python."""
    if root_dir is None:
        return ""
    p = tool_runtime.resolve_azu_file(root_dir, ".azu_python")
    if not p.is_file():
        return ""
    try:
        cand = p.read_text(encoding="utf-8").strip().splitlines()[0].strip().strip('"')
        if cand and Path(cand).is_file():
            return cand
    except (OSError, IndexError):
        pass
    return ""


def set_project_python_override(root_dir: Path, python_exe: str) -> dict:
    """Validate and save a per-project Python interpreter path to tools/.azu_python."""
    exe = str(python_exe or "").strip().strip('"')
    if not exe or not Path(exe).is_file():
        raise ValueError(f"Python executable not found: {exe}")
    probe = subprocess.run(
        [exe, "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
    )
    if probe.returncode != 0:
        raise ValueError(f"Not a valid Python executable: {exe}")
    ver = (probe.stdout or "").strip()
    target = tool_runtime.resolve_azu_write_path(root_dir, ".azu_python", wf_root=ROOT_DIR)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(exe + "\n", encoding="utf-8")
    saved_rel = target.relative_to(Path(root_dir).resolve()).as_posix()
    return {"ok": True, "python_executable": exe, "python_version": ver, "saved_to": saved_rel}


_PY_PROBE_CACHE: dict[tuple, tuple[float, dict | list | None]] = {}
_PY_PROBE_LOCK = threading.Lock()


def _probe_python_env(
    exe: str, *, active_key: str, probe_code: str, mods_json: str, clean_pkgs: list[str]
) -> dict | None:
    """Probe a single Python executable for version and package availability (60s TTL cache)."""
    ekey = exe.lower() if os.name == "nt" else exe
    try:
        mtime_ns = Path(exe).stat().st_mtime_ns
    except OSError:
        return None
    ck = (ekey, mtime_ns, tuple(clean_pkgs))
    now = time.monotonic()
    with _PY_PROBE_LOCK:
        cached = _PY_PROBE_CACHE.get(ck)
        if cached is not None and (now - cached[0]) < 60.0:
            return None if cached[1] is None else {**cached[1], "active": ekey == active_key}
    row: dict | None = None
    try:
        pr = subprocess.run(
            [exe, "-c", probe_code, mods_json],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=4,
        )
        if pr.returncode == 0:
            info = json.loads((pr.stdout or "").strip() or "{}")
            avail = info.get("avail") or []
            missing = [p for p in clean_pkgs if p not in avail]
            row = {
                "executable": exe,
                "version": info.get("ver") or "",
                "active": ekey == active_key,
                "available": avail,
                "missing": missing,
                "has_all": len(missing) == 0,
            }
    except (OSError, subprocess.SubprocessError, ValueError):
        row = None
    with _PY_PROBE_LOCK:
        if len(_PY_PROBE_CACHE) > 64:
            _PY_PROBE_CACHE.clear()
        _PY_PROBE_CACHE[ck] = (now, row)
    return row


def _discover_windows_python_candidates() -> list[str]:
    """Query `py -0p` and `where python` on Windows with a 60s TTL cache."""
    now = time.monotonic()
    ck = ("__win_cands__",)
    with _PY_PROBE_LOCK:
        cached = _PY_PROBE_CACHE.get(ck)
        if cached is not None and (now - cached[0]) < 60.0 and isinstance(cached[1], list):
            return list(cached[1])
    found: list[str] = []
    try:
        py_out = subprocess.run(
            ["py", "-0p"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=4,
        )
        if py_out.returncode == 0:
            for line in (py_out.stdout or "").splitlines():
                m = re.search(r"([A-Za-z]:\\[^\r\n]+?python\.exe)", line, re.I)
                if m:
                    found.append(m.group(1))
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        wh = subprocess.run(
            ["where", "python"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=4,
        )
        if wh.returncode == 0:
            for line in (wh.stdout or "").splitlines():
                if "WindowsApps" not in line and line.strip():
                    found.append(line.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    with _PY_PROBE_LOCK:
        _PY_PROBE_CACHE[ck] = (now, list(found))
    return found


def discover_python_envs(root_dir: Path | None = None, check_packages: list[str] | None = None) -> list[dict]:
    """Scan local Python interpreters and check whether requested packages are installed in each."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(p_str: str) -> None:
        s = str(p_str or "").strip().strip('"')
        if not s:
            return
        try:
            rp = str(Path(s).resolve())
        except OSError:
            return
        if not Path(rp).is_file():
            return
        key = rp.lower() if os.name == "nt" else rp
        if key not in seen:
            seen.add(key)
            candidates.append(rp)

    if root_dir is not None:
        base = Path(root_dir)
        override = get_project_python_override(base)
        if override:
            _add(override)
        for vdir in (".venv", "venv"):
            _add(str(base / vdir / "Scripts" / "python.exe"))
            _add(str(base / vdir / "bin" / "python"))

    _add(sys.executable)
    for name in ("python", "python3"):
        found = shutil.which(name)
        if found:
            _add(found)

    if os.name == "nt":
        for cand in _discover_windows_python_candidates():
            _add(cand)

    clean_pkgs = [str(p).strip() for p in (check_packages or []) if _RE_SAFE_PKG.match(str(p or "").strip())]
    check_mods = [(p, _PIP_TO_MODULE.get(p.lower(), p.replace("-", "_"))) for p in clean_pkgs]
    active_exe = get_project_python_override(root_dir) or sys.executable
    active_key = str(Path(active_exe).resolve()).lower() if os.name == "nt" else str(Path(active_exe).resolve())

    probe_code = (
        "import importlib.util, json, sys; "
        "mods = json.loads(sys.argv[1]); "
        "avail = [pkg for pkg, mod in mods if importlib.util.find_spec(mod) is not None]; "
        "print(json.dumps({'ver': f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}', 'avail': avail}))"
    )
    cands = candidates[:8]
    if not cands:
        return []
    mods_json = json.dumps(check_mods)
    probe = lambda exe: _probe_python_env(
        exe, active_key=active_key, probe_code=probe_code, mods_json=mods_json, clean_pkgs=clean_pkgs
    )
    probed = tool_runtime.parallel_map(probe, cands, threshold=2, max_workers=8)
    return [r for r in probed if r is not None]


def start_pip_install(packages: list[str], *, root_dir: Path | None = None, python_exe: str | None = None) -> dict:
    """Start pip install in a background thread with live streaming output."""
    clean = _validate_package_names(packages)

    py = str(python_exe or "").strip() or get_project_python_override(root_dir) or sys.executable
    if not Path(py).is_file():
        py = sys.executable

    install_id = "pip_" + uuid.uuid4().hex[:10]
    t0 = time.monotonic()
    state = {
        "install_id": install_id,
        "status": "running",
        "returncode": None,
        "packages": clean,
        "python_executable": py,
        "started_mono": t0,
        "elapsed": 0.0,
        "output": f"$ {py} -m pip install {' '.join(clean)}\n",
    }
    with _HUB_LOCK:
        if len(_PIP_INSTALLS) >= 20:
            oldest = next(iter(_PIP_INSTALLS))
            _PIP_INSTALLS.pop(oldest, None)
        _PIP_INSTALLS[install_id] = state

    def _runner():
        cmd = [py, "-m", "pip", "install", *clean]
        env = os.environ.copy()
        env.update({"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"})
        chunks: deque[str] = deque([state["output"]], maxlen=400)
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            if proc.stdout:
                for line in proc.stdout:
                    chunks.append(line)
                    with _HUB_LOCK:
                        state["output"] = "".join(chunks)
                        state["elapsed"] = round(time.monotonic() - t0, 1)
            rc = proc.wait()
            if rc == 0:
                with _PY_PROBE_LOCK:
                    _PY_PROBE_CACHE.clear()
            with _HUB_LOCK:
                state["status"] = "ok" if rc == 0 else "failed"
                state["returncode"] = rc
                state["elapsed"] = round(time.monotonic() - t0, 1)
        except Exception as exc:
            with _HUB_LOCK:
                state["status"] = "failed"
                state["returncode"] = -1
                state["output"] = (state.get("output") or "") + f"\n[ERR] {exc}\n"
                state["elapsed"] = round(time.monotonic() - t0, 1)

    threading.Thread(target=_runner, daemon=True).start()
    return get_pip_install_status(install_id)


def get_pip_install_status(install_id: str) -> dict:
    with _HUB_LOCK:
        st = dict(_PIP_INSTALLS.get(install_id) or {})
    if not st:
        raise ValueError(f"Unknown install_id: {install_id}")
    elapsed = round(time.monotonic() - st["started_mono"], 1) if st.get("status") == "running" else st.get("elapsed", 0.0)
    return {
        "ok": st.get("status") == "ok",
        "install_id": st["install_id"],
        "status": st["status"],
        "returncode": st.get("returncode"),
        "elapsed": elapsed,
        "packages": st.get("packages") or [],
        "python_executable": st.get("python_executable") or sys.executable,
        "output": st.get("output") or "",
    }


def _task_state_key(root_dir: Path | str | None, task_id: str) -> tuple[str, str]:
    base = Path(root_dir).resolve() if root_dir is not None else ROOT_DIR.resolve()
    return (os.path.normcase(str(base)), str(task_id))


def hub_task_snapshot(task_def: dict, *, root_dir: Path | str | None = None) -> dict:
    tid = task_def["id"]
    skey = _task_state_key(root_dir, tid)
    with _HUB_LOCK:
        st = dict(_HUB_TASKS_STATE.get(skey) or {})
    status = st.get("status", "idle")
    started = st.get("started_mono")
    elapsed = round((time.monotonic() - started), 1) if status == "running" and started else st.get("elapsed")
    snap = {
        "id": tid,
        "num": task_def.get("num", ""),
        "name": task_def.get("name", tid),
        "desc": task_def.get("desc", ""),
        "status": status,
        "elapsed": elapsed,
        "returncode": st.get("returncode"),
        "output": st.get("output", ""),
    }
    if isinstance(task_def.get("option_select"), dict):
        snap["option_select"] = task_def["option_select"]
    if st.get("missing_packages"):
        snap["missing_packages"] = list(st["missing_packages"])
        snap["requirements_file"] = st.get("requirements_file") or ""
        snap["python_executable"] = st.get("python_executable") or sys.executable
        snap["python_version"] = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    return snap



def extract_safe_task_env(body: dict | None) -> dict[str, str] | None:
    """Extract whitelisted AZU_* environment variables and output_mode from a /api/hub/run-task request."""
    if not isinstance(body, dict):
        return None
    extra_env: dict[str, str] = {}
    raw_env = body.get("env")
    if isinstance(raw_env, dict):
        for k, v in raw_env.items():
            ks = str(k).strip()
            if ks.startswith("AZU_") and v is not None:
                extra_env[ks] = str(v)
    out_mode = str(body.get("output_mode") or "").strip().lower()
    if out_mode in ("azucout", "table", "unittest"):
        extra_env["AZU_TEST_OUTPUT"] = out_mode
    return extra_env or None


BUILTIN_HUB_TASKS: tuple[dict, ...] = (
    {
        "id": "build_changelog",
        "num": "",
        "name": "Build / Check CHANGELOG.md",
        "desc": "Aggregate logs/ into a root CHANGELOG.md or verify freshness against release logs.",
        "cmd": [
            "{azu_workflows}/scripts/build_changelog.py",
            ".",
        ],
        "option_select": {
            "param": "changelog_mode",
            "env": "AZU_BUILD_CHANGELOG_MODE",
            "default": "generate",
            "label": "Mode",
            "title": "Select CHANGELOG.md build mode",
            "options": [
                {"value": "generate", "label": "Generate (CHANGELOG.md)"},
                {"value": "check", "label": "Check Freshness (--check)"},
            ],
        },
    },
    {
        "id": "clean_pycache",
        "num": "",
        "name": "Clean Python Cache (__pycache__)",
        "desc": "Remove __pycache__ directories and .pyc/.pyo files (skips .git, .venv, node_modules, and .azu-backups).",
        "cmd": [
            "{azu_workflows}/scripts/clean_pycache.py",
            ".",
        ],
        "option_select": {
            "param": "clean_mode",
            "env": "AZU_CLEAN_PYCACHE_MODE",
            "default": "clean",
            "label": "Mode",
            "title": "Select Python cache cleanup mode",
            "options": [
                {"value": "clean", "label": "Clean (__pycache__)"},
                {"value": "dry_run", "label": "Dry Run (Preview)"},
                {"value": "deep", "label": "Deep (+ .pytest_cache)"},
            ],
        },
    },
)


def _builtin_task_script_exists(spec: dict) -> bool:
    cmd = spec.get("cmd")
    if not isinstance(cmd, list) or not cmd:
        return True
    first = str(cmd[0]).replace("{azu_workflows}", str(ROOT_DIR))
    return Path(first).is_file()


def merge_builtin_hub_tasks(tasks: list[dict] | None) -> list[dict]:
    """Append built-in maintenance tasks (such as build_changelog, clean_pycache) unless already declared by the project."""
    merged = [dict(t) for t in (tasks or []) if isinstance(t, dict)]
    existing_ids = {str(t.get("id") or "").strip() for t in merged}
    for spec in BUILTIN_HUB_TASKS:
        if spec["id"] not in existing_ids and _builtin_task_script_exists(spec):
            merged.append(copy.deepcopy(spec))
    return merged


def _find_hub_task(cfg: dict, task_id: str) -> dict | None:
    return next((t for t in merge_builtin_hub_tasks(cfg.get("tasks")) if t.get("id") == task_id), None)


def _detect_repo_log_prefix(logs_dir: Path) -> str:
    """Infer tag prefix (e.g. 'U', 'v', 'release-') from version config or logs/."""
    repo_root = logs_dir.parent
    for rel in ("tools/.azu_versions.json", ".azu_versions.json"):
        cfg_path = repo_root / rel
        if cfg_path.is_file():
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(cfg, dict) and isinstance(cfg.get("version_prefix"), str):
                    return cfg["version_prefix"]
            except (OSError, ValueError):
                pass
    try:
        for child in sorted(logs_dir.iterdir()):
            if child.is_dir():
                m = re.match(r"^([A-Za-z][A-Za-z0-9_.-]*?)(?=\d+(?:\.\d+)+)", child.name)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return "v"


def list_hub_tasks_for_repo(root_dir: Path | str, *, config_path: Path | None = None) -> list[dict]:
    """Return tasks for a target repository, auto-detecting standard tasks when no custom tasks are declared."""
    eff_root = Path(root_dir).resolve()
    cfg_p = resolve_target_hub_config(eff_root, config_path)
    if config_path is not None or eff_root == ROOT_DIR.resolve():
        cfg = load_hub_config(cfg_p)
        return merge_builtin_hub_tasks(cfg.get("tasks"))
    if cfg_p.is_file():
        cfg = load_hub_config(cfg_p)
        declared = [dict(t) for t in (cfg.get("tasks") or []) if isinstance(t, dict)]
        if declared:
            return merge_builtin_hub_tasks(declared)
    auto_tasks: list[dict] = []
    runner_py, runner_mod = _resolve_test_runner_entry(eff_root)
    if runner_py is not None and runner_mod:
        rel_dir = runner_py.parent.relative_to(eff_root).as_posix()
        auto_tasks.append({
            "id": "unittest",
            "num": "",
            "name": "Run All Unit Tests",
            "desc": f"Run all unit tests under {rel_dir}/ with built-in table or native unittest reporting.",
            "cmd": ["-m", runner_mod],
            "option_select": {
                "param": "output_mode",
                "env": "AZU_TEST_OUTPUT",
                "default": "table",
                "label": "Output",
                "title": "Select test output renderer",
                "options": [
                    {"value": "table", "label": "Built-in Table"},
                    {"value": "unittest", "label": "Native unittest"},
                ],
            },
        })
    logs_name = "logs" if (eff_root / "logs").is_dir() else ("log" if (eff_root / "log").is_dir() else "")
    if logs_name and (ROOT_DIR / "scripts" / "log_release.py").is_file():
        tag_prefix = _detect_repo_log_prefix(eff_root / logs_name)
        auto_tasks.append({
            "id": "log_check",
            "num": "",
            "name": "Check Latest Release Log",
            "desc": "Parse the latest releasable tag and summary via scripts/log_release.py.",
            "cmd": ["{azu_workflows}/scripts/log_release.py", "--logs-dir", logs_name, "--tag-prefix", tag_prefix],
        })
    if (ROOT_DIR / "tools" / "svg_auditor.py").is_file():
        auto_tasks.append({
            "id": "svg_audit",
            "num": "",
            "name": "Audit SVG Icons (svg_auditor.py)",
            "desc": "Audit svgs.json for unused keys, broken icon references, and lingering inline <svg> tags.",
            "cmd": ["{azu_workflows}/tools/svg_auditor.py", "."],
        })
    if (ROOT_DIR / "tools" / "link_checker.py").is_file():
        auto_tasks.append({
            "id": "link_check",
            "num": "",
            "name": "Check External Links (link_checker.py)",
            "desc": "Scan Markdown and JSON files for external HTTP(S) links with dry-run listing or live HTTP verification.",
            "cmd": ["{azu_workflows}/tools/link_checker.py", "."],
            "option_select": {
                "param": "link_mode",
                "env": "AZU_LINK_CHECK_MODE",
                "default": "dry_run",
                "label": "Mode",
                "title": "Select link check mode",
                "options": [
                    {"value": "dry_run", "label": "Dry Run (List Only)"},
                    {"value": "live", "label": "Live HTTP Check"},
                ],
            },
        })
    return merge_builtin_hub_tasks(auto_tasks)


def _find_hub_task_for_repo(root_dir: Path | str, task_id: str, *, config_path: Path | None = None) -> dict | None:
    return next((t for t in list_hub_tasks_for_repo(root_dir, config_path=config_path) if t.get("id") == task_id), None)


def start_hub_task(task_id: str, *, root_dir: Path = ROOT_DIR, extra_env: dict[str, str] | None = None, config_path: Path | None = None) -> dict:
    eff_root = Path(root_dir).resolve()
    task_def = _find_hub_task_for_repo(eff_root, task_id, config_path=config_path)
    if not task_def:
        raise ValueError(f"Unknown task: {task_id}")
    skey = _task_state_key(eff_root, task_id)
    with _HUB_LOCK:
        cur = _HUB_TASKS_STATE.get(skey)
        if cur and cur.get("status") == "running":
            return hub_task_snapshot(task_def, root_dir=eff_root)
        state = {"status": "running", "started_mono": time.monotonic(), "elapsed": 0.0, "returncode": None, "output": "", "proc": None}
        _HUB_TASKS_STATE[skey] = state

    def _runner():
        t0 = state["started_mono"]
        py_exe = get_project_python_override(Path(root_dir)) or sys.executable
        wf_dir = str(ROOT_DIR)
        raw_args = [str(a).replace("{azu_workflows}", wf_dir) for a in (task_def.get("cmd") or [])]
        cmd = [py_exe, *raw_args]
        env = os.environ.copy()
        env.update({"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "FORCE_COLOR": "1", "AZUCOUT_FORCE_COLOR": "1", "AZU_HUB_TASK": "1", "AZU_WORKFLOWS_DIR": wf_dir})
        if extra_env:
            env.update({str(k): str(v) for k, v in extra_env.items() if v is not None})
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(root_dir), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            )
            with _HUB_LOCK:
                state["proc"] = proc
            out_chunks: deque[str] = deque(maxlen=500)
            if proc.stdout:
                for line in proc.stdout:
                    out_chunks.append(line)
                    with _HUB_LOCK:
                        state["output"] = "".join(out_chunks)
            rc = proc.wait()
            full_out = "".join(out_chunks)
            miss_pkgs, req_rel = detect_missing_packages(full_out, Path(root_dir)) if rc != 0 else ([], "")
            with _HUB_LOCK:
                if state["status"] != "stopped":
                    state["status"] = "ok" if rc == 0 else "failed"
                state["returncode"] = rc
                state["elapsed"] = round(time.monotonic() - t0, 1)
                state["proc"] = None
                if miss_pkgs:
                    state["missing_packages"] = miss_pkgs
                    state["requirements_file"] = req_rel
                    state["python_executable"] = py_exe
        except Exception as exc:
            with _HUB_LOCK:
                state["status"] = "failed"
                state["output"] = (state.get("output") or "") + f"\n[ERR] {exc}"
                state["elapsed"] = round(time.monotonic() - t0, 1)
                state["proc"] = None

    threading.Thread(target=_runner, daemon=True).start()
    return hub_task_snapshot(task_def, root_dir=eff_root)


def stop_hub_task(task_id: str, *, root_dir: Path = ROOT_DIR, config_path: Path | None = None) -> dict:
    eff_root = Path(root_dir).resolve()
    task_def = _find_hub_task_for_repo(eff_root, task_id, config_path=config_path)
    if not task_def:
        raise ValueError(f"Unknown task: {task_id}")
    skey = _task_state_key(eff_root, task_id)
    with _HUB_LOCK:
        st = _HUB_TASKS_STATE.get(skey)
        if st and st.get("proc") is not None:
            try:
                st["proc"].terminate()
            except OSError:
                pass
            st["status"] = "stopped"
            st["elapsed"] = round(time.monotonic() - (st.get("started_mono") or time.monotonic()), 1)
    return hub_task_snapshot(task_def, root_dir=eff_root)


def clear_hub_task(task_id: str, *, root_dir: Path = ROOT_DIR, config_path: Path | None = None) -> dict:
    eff_root = Path(root_dir).resolve()
    task_def = _find_hub_task_for_repo(eff_root, task_id, config_path=config_path)
    if not task_def:
        raise ValueError(f"Unknown task: {task_id}")
    skey = _task_state_key(eff_root, task_id)
    with _HUB_LOCK:
        st = _HUB_TASKS_STATE.get(skey)
        if st and st.get("status") != "running":
            _HUB_TASKS_STATE.pop(skey, None)
    return hub_task_snapshot(task_def, root_dir=eff_root)


def _discover_backup_roots(root_dir: Path) -> list[Path]:
    """Return all safe backup root directories under root_dir."""
    root = Path(root_dir).resolve()
    roots: list[Path] = []
    seen: set[Path] = set()

    def _add(p: Path) -> None:
        if p.is_dir():
            rp = p.resolve()
            if rp.is_relative_to(root) and rp not in seen:
                seen.add(rp)
                roots.append(rp)

    _add(root / ".azu-backups")
    tools_dir = root / "tools"
    if tools_dir.is_dir():
        _add(tools_dir / ".backups")
        _add(tools_dir / "backups")
        skip = {".git", "node_modules", "__pycache__", ".venv", "venv"}
        for p in sorted(tools_dir.rglob("*")):
            if not p.is_dir():
                continue
            if any(part in skip for part in p.relative_to(tools_dir).parts[:-1]):
                continue
            if p.name in (".backups", "backups"):
                _add(p)
    return roots


def _entry_stats(path: Path) -> tuple[int, int, float]:
    if path.is_file():
        st = path.stat()
        return 1, st.st_size, st.st_mtime
    total_files = 0
    total_bytes = 0
    latest_mtime = path.stat().st_mtime
    for f in path.rglob("*"):
        if f.is_file():
            try:
                st = f.stat()
                total_files += 1
                total_bytes += st.st_size
                if st.st_mtime > latest_mtime:
                    latest_mtime = st.st_mtime
            except OSError:
                pass
    return total_files, total_bytes, latest_mtime


def list_backup_target_repos(root_dir: Path, *, allow_tracked: bool | None = None) -> list[dict]:
    """Return allowed repositories for Hub Backup Manager (current root + tracked repos in AzuWorkflows Hub)."""
    cur = Path(root_dir).resolve()
    repos: list[dict] = [{"name": cur.name, "path": str(cur), "is_current": True}]
    seen = {os.path.normcase(str(cur))}
    use_tracked = (os.path.normcase(str(cur)) == os.path.normcase(str(ROOT_DIR.resolve()))) if allow_tracked is None else bool(allow_tracked)
    if not use_tracked:
        return repos
    try:
        from tools import init_workflow as _iw
        entries = _iw.load_registry() or []
    except Exception:
        entries = []
    for entry in entries:
        tdir = str(entry.get("target_dir") or "").strip()
        if not tdir:
            continue
        tp = Path(tdir).expanduser()
        if not tp.is_dir():
            continue
        res = tp.resolve()
        key = os.path.normcase(str(res))
        if key in seen:
            continue
        seen.add(key)
        repos.append({
            "name": str(entry.get("repo_name") or res.name),
            "path": str(res),
            "is_current": False,
        })
    return repos


def _resolve_allowed_backup_root(
    root_dir: Path,
    target_dir: str = "",
    *,
    allow_tracked: bool | None = None,
    allowed_repos: list[dict] | None = None,
) -> Path:
    """Resolve target_dir strictly against the Hub's allowed backup repositories."""
    cur = Path(root_dir).resolve()
    raw = str(target_dir or "").strip()
    if not raw:
        return cur
    cand = Path(raw).expanduser().resolve()
    cand_key = os.path.normcase(str(cand))
    repos = allowed_repos if allowed_repos is not None else list_backup_target_repos(cur, allow_tracked=allow_tracked)
    for item in repos:
        if os.path.normcase(str(item["path"])) == cand_key and cand.is_dir():
            return cand
    raise ValueError("Target repository is not in the allowed tracked repositories list.")


_USER_BACKUP_PREFIX = "@user-backups/init_workflow"


def _user_init_workflow_backup_dir(root: Path) -> Path:
    _azu_paths = _load_paths_module()
    return _azu_paths.get_backup_root("init_workflow") / _azu_paths.project_backup_bucket(root)


def list_repo_backups(root_dir: Path) -> dict:
    """List removable backup entries across .azu-backups, tools/.backups, and tools/**/backups."""
    from datetime import datetime
    root = Path(root_dir).resolve()
    items: list[dict] = []

    def _append_entry(entry_path: Path, broot_rel: str) -> None:
        fc, sz, mt = _entry_stats(entry_path)
        is_dir = entry_path.is_dir()
        restorable = bool(broot_rel == ".azu-backups" and is_dir and fc > 0)
        sample_files: list[str] = []
        if restorable:
            try:
                for p in sorted(entry_path.rglob("*")):
                    if p.is_file():
                        sample_files.append(p.relative_to(entry_path).as_posix())
                        if len(sample_files) >= 6:
                            break
            except OSError:
                sample_files = []
        items.append({
            "rel_path": entry_path.relative_to(root).as_posix(),
            "root": broot_rel,
            "kind": "dir" if is_dir else "file",
            "files": fc,
            "size": sz,
            "restorable": restorable,
            "sample_files": sample_files,
            "modified": datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M:%S"),
            "_mt": mt,
        })

    for broot in _discover_backup_roots(root):
        broot_rel = broot.relative_to(root).as_posix()
        try:
            children = sorted(broot.iterdir(), key=lambda x: x.name, reverse=True)
        except OSError:
            continue
        for child in children:
            if child.is_dir() and child.name in ("git_discard", "vls_discard"):
                try:
                    snaps = sorted(child.iterdir(), reverse=True)
                except OSError:
                    continue
                for snap in snaps:
                    _append_entry(snap, broot_rel)
                continue
            if child.is_dir() and child.name == "init_workflow":
                try:
                    sub_repos = sorted(child.iterdir())
                except OSError:
                    continue
                for sub_repo in sub_repos:
                    if sub_repo.is_dir():
                        try:
                            snaps = sorted(sub_repo.iterdir(), reverse=True)
                        except OSError:
                            continue
                        for snap in snaps:
                            _append_entry(snap, broot_rel)
                continue
            _append_entry(child, broot_rel)
    user_iw_dir = _user_init_workflow_backup_dir(root)
    if user_iw_dir.is_dir():
        try:
            for snap in sorted(user_iw_dir.iterdir(), reverse=True):
                fc, sz, mt = _entry_stats(snap)
                is_dir = snap.is_dir()
                items.append({
                    "rel_path": f"{_USER_BACKUP_PREFIX}/{snap.name}",
                    "root": _USER_BACKUP_PREFIX,
                    "kind": "dir" if is_dir else "file",
                    "files": fc,
                    "size": sz,
                    "restorable": False,
                    "sample_files": [],
                    "modified": datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M:%S"),
                    "_mt": mt,
                })
        except OSError:
            pass
    items.sort(key=lambda x: x["_mt"], reverse=True)
    for it in items:
        it.pop("_mt", None)
    total_size = sum(it["size"] for it in items)
    return {"ok": True, "root_dir": str(root), "items": items, "count": len(items), "total_size": total_size, "can_trash": tool_runtime.can_use_recycle_bin()}


def restore_repo_backup(root_dir: Path, rel_path: str) -> dict:
    """Restore files from a directory snapshot under .azu-backups/ back to their repo-relative paths."""
    import shutil as _shutil
    root = Path(root_dir).resolve()
    bk_root = (root / ".azu-backups").resolve()
    clean_rel = str(rel_path or "").strip().replace("\\", "/")
    if not clean_rel:
        return {"ok": False, "error": "Backup path is required."}
    target = (root / clean_rel).resolve()
    if target == bk_root or target == root or not target.is_relative_to(bk_root):
        return {"ok": False, "error": f"Invalid backup path: {clean_rel}"}
    if not target.is_dir():
        return {"ok": False, "error": f"Backup snapshot directory not found: {clean_rel}"}
    if target.name in ("git_discard", "vls_discard"):
        return {"ok": False, "error": "Please select a specific timestamped snapshot to restore."}

    restored: list[str] = []
    for src in sorted(target.rglob("*")):
        if not src.is_file():
            continue
        sub_rel = src.relative_to(target).as_posix()
        top_part = sub_rel.split("/", 1)[0]
        if top_part in (".git", ".azu-backups"):
            continue
        dest = (root / sub_rel).resolve()
        if not dest.is_relative_to(root) or dest == root:
            return {"ok": False, "error": f"Refusing to restore outside repository: {sub_rel}"}
        dest.parent.mkdir(parents=True, exist_ok=True)
        _shutil.copy2(src, dest)
        restored.append(sub_rel)

    if not restored:
        return {"ok": False, "error": "Backup snapshot contains no restorable files."}
    return {
        "ok": True,
        "rel_path": target.relative_to(root).as_posix(),
        "count": len(restored),
        "restored_files": restored,
    }


def _collect_valid_backup_targets(
    root: Path,
    rel_paths: list[str],
    allowed_roots: list[Path],
    user_iw_dir: Path,
) -> list[tuple[Path, int, str]]:
    valid_targets: list[tuple[Path, int, str]] = []
    seen_targets: set[Path] = set()
    user_prefix = f"{_USER_BACKUP_PREFIX}/"
    for rel in (rel_paths or []):
        if not isinstance(rel, str) or not rel.strip():
            continue
        raw = rel.strip()
        if raw.startswith(user_prefix):
            sub = raw[len(user_prefix):]
            if not sub or "/" in sub or "\\" in sub or sub in (".", ".."):
                continue
            target = (user_iw_dir / sub).resolve()
            if not target.is_relative_to(user_iw_dir) or target == user_iw_dir:
                continue
            label_rel = f"{_USER_BACKUP_PREFIX}/{target.name}"
        else:
            target = (root / raw).resolve()
            if target in allowed_roots or target == root or not any(target.is_relative_to(ar) for ar in allowed_roots):
                continue
            label_rel = target.relative_to(root).as_posix()
        if target in seen_targets or not target.exists():
            continue
        seen_targets.add(target)
        try:
            _, sz, _ = _entry_stats(target)
        except OSError:
            sz = 0
        valid_targets.append((target, sz, label_rel))
    return valid_targets


def _execute_backup_deletion(valid_targets: list[tuple[Path, int, str]], *, want_trash: bool) -> tuple[list[str], int, str]:
    import shutil as _shutil

    deleted: list[str] = []
    freed = 0
    error_msg = ""
    if want_trash and valid_targets:
        meta_map = {t: (sz, lbl) for t, sz, lbl in valid_targets}
        removed_paths, error_msg = tool_runtime.send_to_recycle_bin([t for t, _, _ in valid_targets])
        for rp in removed_paths:
            sz, lbl = meta_map.get(rp, (0, rp.name))
            deleted.append(lbl)
            freed += sz
        return deleted, freed, error_msg
    for target, sz, lbl in valid_targets:
        try:
            if target.is_dir():
                _shutil.rmtree(target)
            else:
                target.unlink(missing_ok=True)
            deleted.append(lbl)
            freed += sz
        except OSError as exc:
            error_msg = str(exc)
    return deleted, freed, error_msg


def _cleanup_empty_backup_subdirs(root: Path) -> None:
    iw_bk = root / "tools" / ".backups" / "init_workflow"
    candidates = [sub for sub in (list(iw_bk.iterdir()) if iw_bk.is_dir() else []) if sub.is_dir()]
    candidates.extend(root / ".azu-backups" / grp for grp in ("git_discard", "vls_discard"))
    for d in candidates:
        if d.is_dir():
            try:
                if not any(d.iterdir()):
                    d.rmdir()
            except OSError:
                pass


def delete_repo_backups(root_dir: Path, rel_paths: list[str], *, use_trash: bool = True) -> dict:
    """Delete selected backup files/directories (strictly confined to discovered backup roots).

    When use_trash=True on Windows, moves items to the Recycle Bin instead of permanently deleting.
    Never falls back to permanent deletion if Recycle Bin fails.
    """
    root = Path(root_dir).resolve()
    allowed_roots = _discover_backup_roots(root)
    user_iw_dir = _user_init_workflow_backup_dir(root).resolve()
    valid_targets = _collect_valid_backup_targets(root, rel_paths, allowed_roots, user_iw_dir)

    want_trash = bool(use_trash) and tool_runtime.can_use_recycle_bin()
    deleted, freed, error_msg = _execute_backup_deletion(valid_targets, want_trash=want_trash)
    _cleanup_empty_backup_subdirs(root)

    after = list_repo_backups(root)
    res = {
        "ok": not (error_msg and not deleted),
        "deleted": deleted,
        "count": len(deleted),
        "freed_bytes": freed,
        "trashed": want_trash,
        "permanent": not want_trash,
        "can_trash": after["can_trash"],
        "remaining": after["items"],
        "total_size": after["total_size"],
    }
    if error_msg:
        res["error"] = error_msg
    return res
DEFAULT_UPSTREAM_REPO = "AZUSTOCK/azu-workflows"
_RE_REPO_SLUG = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_RE_VER_NUMS = re.compile(r"^[vVuU]?(\d+(?:\.\d+)*)(.*)$")
_UPDATE_CHECK_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
_UPDATE_CACHE_TTL_SEC = 60.0


def parse_version_tag(tag: str) -> tuple[tuple[int, ...], bool, str]:
    """Parse a tag like 'U0.0.1-dev' into ((0, 0, 1), is_prerelease_or_dev, suffix)."""
    clean = str(tag or "").strip()
    m = _RE_VER_NUMS.match(clean)
    if not m:
        return (), False, clean
    nums = tuple(int(part) for part in m.group(1).split("."))
    rest = (m.group(2) or "").strip()
    suffix = rest.lstrip("-+._ ").lower()
    is_pre = bool(rest.startswith("-")) and bool(suffix)
    return nums, is_pre, suffix


def compare_release_versions(current_version: str, latest_tag: str) -> str:
    """Compare current_version against latest_tag -> update_available | up_to_date | dev | ahead | unknown."""
    cur_nums, cur_pre, cur_suf = parse_version_tag(current_version)
    lat_nums, lat_pre, _ = parse_version_tag(latest_tag)
    if not cur_nums or not lat_nums:
        return "unknown"
    width = max(len(cur_nums), len(lat_nums))
    c_pad = cur_nums + (0,) * (width - len(cur_nums))
    l_pad = lat_nums + (0,) * (width - len(lat_nums))
    if l_pad > c_pad:
        return "update_available"
    if l_pad < c_pad:
        return "ahead"
    if cur_pre and cur_suf.startswith("dev"):
        return "dev"
    if cur_pre and not lat_pre:
        return "update_available"
    return "up_to_date"


def check_github_latest_release(
    repo_slug: str = DEFAULT_UPSTREAM_REPO,
    current_version: str = "",
    *,
    timeout: float = 6.0,
    force: bool = False,
) -> dict:
    """Query GitHub Releases API (releases/latest) with short TTL cache and graceful offline errors."""
    from urllib.error import HTTPError, URLError
    from urllib.request import Request, urlopen

    slug = str(repo_slug or "").strip()
    if not _RE_REPO_SLUG.match(slug):
        slug = DEFAULT_UPSTREAM_REPO
    cur = str(current_version or "").strip() or "0.0.0"
    releases_url = f"https://github.com/{slug}/releases"
    cache_key = (slug.lower(), cur)
    now = time.monotonic()
    if not force:
        with _HUB_LOCK:
            cached = _UPDATE_CHECK_CACHE.get(cache_key)
            if cached and (now - cached[0]) < _UPDATE_CACHE_TTL_SEC:
                return {**cached[1], "cached": True}

    api_url = f"https://api.github.com/repos/{slug}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "azu-workflows-hub",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = Request(api_url, headers=headers, method="GET")
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Unexpected GitHub API response")
    except HTTPError as exc:
        if exc.code == 404:
            result = {
                "ok": True,
                "status": "no_release",
                "update_available": False,
                "repo": slug,
                "current_version": cur,
                "latest_tag": "",
                "releases_url": releases_url,
                "cached": False,
            }
            with _HUB_LOCK:
                if len(_UPDATE_CHECK_CACHE) > 64:
                    _UPDATE_CHECK_CACHE.clear()
                _UPDATE_CHECK_CACHE[cache_key] = (now, result)
            return result
        msg = "GitHub API rate limit exceeded (HTTP 403)" if exc.code == 403 else f"GitHub API HTTP {exc.code}"
        return {
            "ok": False,
            "status": "error",
            "update_available": False,
            "repo": slug,
            "current_version": cur,
            "releases_url": releases_url,
            "error": msg,
        }
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            "ok": False,
            "status": "error",
            "update_available": False,
            "repo": slug,
            "current_version": cur,
            "releases_url": releases_url,
            "error": str(exc),
        }

    result = _format_github_release_result(data, slug, cur, releases_url)
    with _HUB_LOCK:
        if len(_UPDATE_CHECK_CACHE) > 64:
            _UPDATE_CHECK_CACHE.clear()
        _UPDATE_CHECK_CACHE[cache_key] = (now, result)
    return result


def _format_github_release_result(data: dict, slug: str, cur: str, releases_url: str) -> dict:
    """Normalize a GitHub releases/latest JSON payload into Hub update-check format."""
    latest_tag = str(data.get("tag_name") or "").strip()
    html_url = str(data.get("html_url") or releases_url).strip()
    if not html_url.startswith("https://"):
        html_url = releases_url
    raw_assets = data.get("assets") if isinstance(data.get("assets"), list) else []
    assets = [
        {
            "name": str(a.get("name") or "").strip(),
            "size": int(a.get("size") or 0),
            "download_url": str(a.get("browser_download_url") or "").strip(),
        }
        for a in raw_assets[:12]
        if isinstance(a, dict) and str(a.get("browser_download_url") or "").strip().startswith("https://")
    ]
    status = compare_release_versions(cur, latest_tag)
    body_text = str(data.get("body") or "").strip()
    return {
        "ok": True,
        "status": status,
        "update_available": status == "update_available",
        "repo": slug,
        "current_version": cur,
        "latest_tag": latest_tag,
        "release_name": str(data.get("name") or latest_tag).strip(),
        "published_at": str(data.get("published_at") or "").strip(),
        "html_url": html_url,
        "releases_url": releases_url,
        "prerelease": bool(data.get("prerelease", False)),
        "assets": assets,
        "body_excerpt": body_text[:480] + ("…" if len(body_text) > 480 else ""),
        "cached": False,
    }


def prune_expired_backups(root_dir: Path, *, older_than_days: int = 30, use_trash: bool = True) -> dict:
    """Remove discovered backup snapshots whose mtime is older than older_than_days."""
    from datetime import datetime
    days = max(1, int(older_than_days or 30))
    cutoff = time.time() - (days * 86400)
    listed = list_repo_backups(root_dir)
    stale: list[str] = []
    for it in listed.get("items") or []:
        try:
            dt = datetime.strptime(it["modified"], "%Y-%m-%d %H:%M:%S")
            if dt.timestamp() < cutoff:
                stale.append(it["rel_path"])
        except (ValueError, KeyError):
            continue
    if not stale:
        return {
            "ok": True,
            "count": 0,
            "freed_bytes": 0,
            "older_than_days": days,
            "remaining": listed.get("items") or [],
            "total_size": listed.get("total_size", 0),
            "can_trash": listed.get("can_trash", False),
        }
    res = delete_repo_backups(root_dir, stale, use_trash=use_trash)
    res["older_than_days"] = days
    return res


prune_old_backups = prune_expired_backups


def check_repo_update(repo_root: Path, *, force: bool = False, timeout: float = 6.0) -> dict:
    """Resolve repo GitHub slug & local base version, then query releases/latest."""
    slug = tool_runtime.detect_github_slug(repo_root, fallback_name="")
    if "/" not in slug:
        slug = DEFAULT_UPSTREAM_REPO
    cur_ver = tool_runtime.detect_base_version(repo_root)[0]
    res = dict(check_github_latest_release(slug, cur_ver, timeout=timeout, force=force))
    res["is_git_repo"] = (repo_root / ".git").exists()
    res["is_portable"] = (repo_root / "runtime" / "python" / "python.exe").exists()
    return res


def run_git_self_update(repo_root: Path, *, timeout: float = 60.0) -> dict:
    """Safely fast-forward update a clean Git checkout of the Hub repository."""
    if not (repo_root / ".git").exists():
        return {"ok": False, "error": "目前非 Git 儲存庫安裝模式，請改由 GitHub Release 下載新版更新包覆蓋。"}

    try:
        rc, st_out, st_err = tool_runtime.run_git(repo_root, ["status", "--porcelain"], timeout=15)
        if rc != 0:
            return {"ok": False, "error": (st_err or st_out or "git status 失敗").strip()}
        if st_out.strip():
            return {"ok": False, "error": "工作區尚有未提交變更，為避免覆蓋本機修改，請先 commit 或 stash 後再更新。"}
        _, hb_out, _ = tool_runtime.run_git(repo_root, ["rev-parse", "--short", "HEAD"], timeout=10)
        head_before = hb_out.strip()
        f_rc, f_out, f_err = tool_runtime.run_git(repo_root, ["fetch", "--tags"], timeout=int(timeout))
        if f_rc != 0:
            err = (f_out + "\n" + f_err).strip()
            return {"ok": False, "error": err or "git fetch --tags 失敗"}
        p_rc, p_out, p_err = tool_runtime.run_git(repo_root, ["pull", "--ff-only"], timeout=int(timeout))
        out = (p_out + "\n" + p_err).strip()
        if p_rc != 0:
            return {"ok": False, "error": out or "git pull --ff-only 失敗"}
        _, ha_out, _ = tool_runtime.run_git(repo_root, ["rev-parse", "--short", "HEAD"], timeout=10)
        head_after = ha_out.strip()
        _UPDATE_CHECK_CACHE.clear()
        return {
            "ok": True,
            "before": head_before,
            "after": head_after,
            "updated": bool(head_before and head_after and head_before != head_after),
            "output": out[:800],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def build_hub_version_targets(cfg: dict, hub_paths: list[str]) -> dict[str, list[str]]:
    """Build version-resolver target map from a loaded hub_config dict."""
    targets: dict[str, list[str]] = {"hub": list(hub_paths)}
    for t in (cfg.get("tools") or []):
        if t.get("id") and t.get("paths"):
            targets["tool:" + t["id"]] = t["paths"]
    for g in (cfg.get("guides") or []):
        if g.get("file"):
            targets["guide:" + g["file"]] = [g["file"]]
    return targets


DEFAULT_CATEGORY_ORDER = ["project", "release", "guard", "media", "dev"]


def apply_tool_layout(all_tools: list[dict], cfg: dict) -> tuple[list[dict], dict]:
    """Filter hidden tools and apply tool_order / category_order from hub_config.json."""
    tool_order = [str(x).strip() for x in (cfg.get("tool_order") or []) if str(x).strip()]
    hidden_raw = [str(x).strip() for x in (cfg.get("hidden_tools") or []) if str(x).strip()]
    excl_raw = [str(x).strip() for x in (cfg.get("exclude_shared_tools") or []) if str(x).strip()]
    cat_order = [str(x).strip().lower() for x in (cfg.get("category_order") or []) if str(x).strip()]
    if not cat_order:
        cat_order = list(DEFAULT_CATEGORY_ORDER)

    hidden_set = set(hidden_raw) | set(excl_raw)
    order_idx = {tid: i for i, tid in enumerate(tool_order)}

    def _sort_key(item: tuple[int, dict]) -> tuple[int, int, int]:
        orig_i, t = item
        tid = str(t.get("id") or "")
        if tid in order_idx:
            return (0, order_idx[tid], orig_i)
        cat = str(t.get("category") or "project").strip().lower()
        c_rank = cat_order.index(cat) if cat in cat_order else len(cat_order)
        return (1, c_rank, orig_i)

    ordered_all = [t for _, t in sorted(enumerate(all_tools), key=_sort_key)]
    visible = [t for t in ordered_all if str(t.get("id") or "") not in hidden_set]
    meta_tools = [
        {
            "id": str(t.get("id") or ""),
            "name": str(t.get("name") or t.get("id") or ""),
            "tag": str(t.get("tag") or ""),
            "category": str(t.get("category") or "project"),
            "is_shared": bool(t.get("is_shared", False)),
            "hidden": str(t.get("id") or "") in hidden_set,
        }
        for t in ordered_all
    ]
    layout = {
        "tool_order": tool_order,
        "hidden_tools": sorted(hidden_set),
        "category_order": cat_order,
        "all_tools": meta_tools,
    }
    return visible, layout


def save_hub_tool_layout(config_path: Path, body: dict) -> dict:
    """Persist tool_order / hidden_tools / category_order to tools/hub_config.json."""
    cfg = {}
    if config_path.is_file():
        cfg = json.loads(config_path.read_text(encoding="utf-8-sig"))
    if body.get("reset"):
        cfg.pop("tool_order", None)
        cfg.pop("hidden_tools", None)
        cfg.pop("exclude_shared_tools", None)
        cfg["category_order"] = list(DEFAULT_CATEGORY_ORDER)
    else:
        if isinstance(body.get("tool_order"), list):
            clean_ord = [str(x).strip() for x in body["tool_order"] if str(x).strip()]
            if clean_ord:
                cfg["tool_order"] = clean_ord
            else:
                cfg.pop("tool_order", None)
        if isinstance(body.get("hidden_tools"), list):
            clean_hid = sorted({str(x).strip() for x in body["hidden_tools"] if str(x).strip()})
            if clean_hid:
                cfg["hidden_tools"] = clean_hid
            else:
                cfg.pop("hidden_tools", None)
            cfg.pop("exclude_shared_tools", None)
        if isinstance(body.get("category_order"), list):
            clean_cat = [str(x).strip().lower() for x in body["category_order"] if str(x).strip()]
            if clean_cat:
                cfg["category_order"] = clean_cat
    from tools import atomic_io
    atomic_io.atomic_write_json(config_path, cfg, indent=2)
    return {"ok": True, "config_path": str(config_path)}


def save_hub_metadata(config_path: Path, body: dict) -> dict:
    """Persist brand / title / subtitle to tools/hub_config.json (creating it if absent)."""
    cfg = {}
    if config_path.is_file():
        cfg = json.loads(config_path.read_text(encoding="utf-8-sig"))
    if body.get("reset"):
        for key in ("brand", "title", "subtitle"):
            cfg.pop(key, None)
    else:
        for key in ("brand", "title", "subtitle"):
            if key in body:
                val = str(body.get(key) or "").strip()
                if val:
                    cfg[key] = val
                else:
                    cfg.pop(key, None)
    from tools import atomic_io
    atomic_io.atomic_write_json(config_path, cfg, indent=2)
    return {
        "ok": True,
        "config_path": str(config_path),
        "brand": str(cfg.get("brand") or ""),
        "title": str(cfg.get("title") or ""),
        "subtitle": str(cfg.get("subtitle") or ""),
    }




def _scan_draft_logs(repo_root: Path) -> list[str]:
    """Return versions of hidden (draft) log entries under logs/."""
    logs_dir = repo_root / "logs"
    if not logs_dir.is_dir():
        return []
    drafts: list[str] = []
    for detail_p in sorted(logs_dir.rglob("detail.json")):
        rel_parts = detail_p.relative_to(logs_dir).parts
        if any(p.startswith("_") for p in rel_parts):
            continue
        try:
            data = json.loads(detail_p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("hidden") is True and not data.get("no_track"):
            drafts.append(str(data.get("version") or detail_p.parent.name))
    return drafts


def _probe_repo_git_summary(repo_path: Path | None) -> dict:
    """Return lightweight Git branch, ahead/behind, dirty, and stash counts for a repo."""
    empty = {"in_git": False, "branch": "", "ahead": 0, "behind": 0, "dirty": 0, "stash": 0}
    if not repo_path or not repo_path.is_dir():
        return empty
    rc, out, _ = tool_runtime.run_git(repo_path, ["status", "--porcelain=v1", "-b", "-uall"], timeout=8)
    if rc != 0:
        return empty
    branch, dirty, ahead, behind = tool_runtime.parse_git_status_porcelain_b(out)
    stash_cnt = 0
    sh_rc, sh_out, _ = tool_runtime.run_git(repo_path, ["stash", "list"], timeout=5)
    if sh_rc == 0:
        stash_cnt = sum(1 for ln in sh_out.splitlines() if ln.strip())
    return {
        "in_git": True,
        "branch": branch,
        "ahead": ahead,
        "behind": behind,
        "dirty": dirty,
        "stash": stash_cnt,
    }


def _run_on_managed_git_repos(worker, wf_root: Path = ROOT_DIR) -> list[dict]:
    """Run a per-repo Git worker in parallel across all managed registry entries."""
    from tools import init_workflow, tool_runtime

    entries = init_workflow.load_registry()

    def _run_one(entry: dict) -> dict:
        tdir = str(entry.get("target_dir") or "").strip()
        name = str(entry.get("repo_name") or (Path(tdir).name if tdir else ""))
        p_dir = Path(tdir).resolve() if tdir else None
        if not p_dir or not p_dir.is_dir():
            return {"repo_name": name, "target_dir": tdir, "ok": False, "skipped": True, "reason": "Directory not found"}
        g = _probe_repo_git_summary(p_dir)
        if not g.get("in_git"):
            return {"repo_name": name, "target_dir": tdir, "ok": False, "skipped": True, "reason": "Not a Git repo"}
        try:
            outcome = worker(p_dir, g)
            return {"repo_name": name, "target_dir": tdir, **outcome}
        except (OSError, subprocess.SubprocessError) as exc:
            return {"repo_name": name, "target_dir": tdir, "ok": False, "skipped": False, "reason": str(exc)}

    return tool_runtime.parallel_map(_run_one, entries, threshold=2, max_workers=6)


def fetch_all_managed_repos(wf_root: Path = ROOT_DIR) -> dict:
    """Run `git fetch --prune --tags` in parallel across all existing managed Git repos."""
    def _fetch(p_dir: Path, _g: dict) -> dict:
        rc, _, err = tool_runtime.run_git(p_dir, ["fetch", "--prune", "--tags"], timeout=25)
        return {
            "ok": rc == 0,
            "skipped": False,
            "reason": "" if rc == 0 else (err.strip() or "git fetch failed"),
        }

    results = _run_on_managed_git_repos(_fetch, wf_root)
    fetched = sum(1 for r in results if r.get("ok") and not r.get("skipped"))
    failed = sum(1 for r in results if not r.get("ok") and not r.get("skipped"))
    return {
        "ok": True,
        "fetched": fetched,
        "failed": failed,
        "results": results,
        "drift": build_multi_repo_drift_overview(wf_root),
    }




def batch_audit_managed_repos(root_dir: Path, mode: str = "repo_guard") -> dict:
    """Run repo_guard or dep_auditor in parallel across all managed repositories."""
    from concurrent.futures import ThreadPoolExecutor
    m = str(mode or "repo_guard").strip().lower()
    if m not in ("repo_guard", "dep_auditor"):
        return {"ok": False, "error": f"Unsupported batch audit mode: {mode}"}
    from tools import init_workflow
    raw_reg = init_workflow.load_registry()
    repos = raw_reg.get("repos") if isinstance(raw_reg, dict) else (raw_reg if isinstance(raw_reg, list) else [])
    if not repos:
        return {"ok": True, "mode": m, "total": 0, "clean": 0, "issues": 0, "results": []}

    def _audit_one(r: dict) -> dict:
        tdir = Path(str(r.get("target_dir") or "")).expanduser()
        name = str(r.get("repo_name") or tdir.name)
        if not tdir.is_dir():
            return {"repo_name": name, "target_dir": str(tdir), "ok": False, "errors": 1, "warnings": 0, "summary": "Directory missing"}
        try:
            if m == "repo_guard":
                from tools import repo_guard as _rg
                rep = _rg.scan_repository(tdir)
                fnds = rep.get("findings") or []
                errs = sum(1 for f in fnds if str(f.get("severity") or "").lower() == "error")
                warns = sum(1 for f in fnds if str(f.get("severity") or "").lower() in ("warn", "warning"))
                return {"repo_name": name, "target_dir": str(tdir), "ok": errs == 0, "errors": errs, "warnings": warns, "summary": f"error={errs}, warn={warns}"}
            else:
                from tools import dep_auditor as _da
                rep = _da.audit_dependencies_and_workflows(str(tdir))
                if not rep.get("ok"):
                    return {"repo_name": name, "target_dir": str(tdir), "ok": False, "errors": 1, "warnings": 0, "summary": str(rep.get("error") or "dep_auditor failed")}
                summ = rep.get("summary") or {}
                outdated = int(summ.get("outdated_or_warn") or 0)
                total_uses = int(summ.get("workflow_uses") or 0)
                return {"repo_name": name, "target_dir": str(tdir), "ok": outdated == 0, "errors": 0, "warnings": outdated, "summary": f"outdated={outdated}/{total_uses}"}
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            return {"repo_name": name, "target_dir": str(tdir), "ok": False, "errors": 1, "warnings": 0, "summary": str(exc)}

    with ThreadPoolExecutor(max_workers=min(6, max(1, len(repos)))) as pool:
        results = list(pool.map(_audit_one, repos))
    clean = sum(1 for x in results if x["ok"] and x["warnings"] == 0)
    issues = len(results) - clean
    return {"ok": True, "mode": m, "total": len(results), "clean": clean, "issues": issues, "results": results}


def pull_all_managed_repos(wf_root: Path = ROOT_DIR) -> dict:
    """Safely run `git pull --ff-only --tags` only on clean managed repos that are behind upstream."""
    def _pull(p_dir: Path, g: dict) -> dict:
        if g.get("dirty", 0) > 0:
            return {"ok": False, "skipped": True, "reason": f"Working tree dirty ({g['dirty']})"}
        if g.get("behind", 0) <= 0:
            return {"ok": True, "skipped": True, "reason": "Already up to date"}
        rc, out, err = tool_runtime.run_git(p_dir, ["pull", "--ff-only", "--tags"], timeout=30)
        return {
            "ok": rc == 0,
            "skipped": False,
            "reason": out.strip() if rc == 0 else (err.strip() or "git pull --ff-only failed"),
        }

    results = _run_on_managed_git_repos(_pull, wf_root)
    pulled = sum(1 for r in results if r.get("ok") and not r.get("skipped"))
    skipped = sum(1 for r in results if r.get("skipped"))
    failed = sum(1 for r in results if not r.get("ok") and not r.get("skipped"))
    return {
        "ok": True,
        "pulled": pulled,
        "skipped": skipped,
        "failed": failed,
        "results": results,
        "drift": build_multi_repo_drift_overview(wf_root),
    }


def build_multi_repo_drift_overview(wf_root: Path = ROOT_DIR) -> dict:
    """Aggregate workflow drift, shared-library drift, and draft logs across managed repos."""
    from concurrent.futures import ThreadPoolExecutor
    from tools import init_workflow, shared_lib, tool_runtime

    raw_reg = init_workflow.load_registry()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_wf = pool.submit(init_workflow.load_registry_with_status)
        f_lib = pool.submit(shared_lib.check_all_projects, raw_reg, wf_root=wf_root)
        wf_entries = f_wf.result()
        lib_report = f_lib.result()
    lib_by_path: dict[str, dict] = {}
    for proj in lib_report.get("repos") or []:
        tdir = str(proj.get("target_dir") or "")
        if tdir:
            lib_by_path[str(Path(tdir).resolve())] = proj

    rows: list[dict] = []
    wf_drift_count = 0
    lib_drift_count = 0
    draft_repo_count = 0

    drafts_by_idx = tool_runtime.parallel_map(
        lambda e: _scan_draft_logs(Path(str(e.get('target_dir') or '')).resolve()) if e.get('target_dir') and Path(str(e.get('target_dir') or '')).is_dir() else [],
        wf_entries,
        threshold=2,
        max_workers=8,
    )
    git_by_idx = tool_runtime.parallel_map(
        lambda e: _probe_repo_git_summary(Path(str(e.get('target_dir') or '')).resolve() if e.get('target_dir') else None),
        wf_entries,
        threshold=2,
        max_workers=8,
    )
    for idx, entry in enumerate(wf_entries):
        tdir = str(entry.get("target_dir") or "")
        repo_path = Path(tdir).resolve() if tdir else None
        exists = bool(repo_path and repo_path.is_dir())
        wf_status = str(entry.get("sync_state") or ("missing" if not exists else "unknown"))
        wf_changed = int((entry.get("diff_summary") or {}).get("changed_count") or len(entry.get("changed_files") or []))
        if wf_status == "outdated" or wf_changed > 0:
            wf_drift_count += 1

        lib_info = lib_by_path.get(str(repo_path), {}) if repo_path else {}
        lib_mode = str(lib_info.get("mode") or "")
        lib_changed = int(lib_info.get("changed_count") or 0)
        lib_outdated = bool(lib_info.get("outdated")) or lib_changed > 0
        if not exists:
            lib_status = "missing"
        elif not lib_info or lib_mode in ("", "none", "unmanaged", "missing"):
            lib_status = "unmanaged"
        else:
            lib_status = "outdated" if lib_outdated else "up_to_date"
        if lib_status == "outdated":
            lib_drift_count += 1

        drafts = drafts_by_idx[idx]
        if drafts:
            draft_repo_count += 1

        rows.append({
            "repo_name": str(entry.get("repo_name") or (repo_path.name if repo_path else tdir)),
            "target_dir": tdir,
            "exists": exists,
            "wf_status": wf_status,
            "wf_changed": wf_changed,
            "lib_status": lib_status,
            "lib_changed": lib_changed,
            "draft_logs": drafts,
            "git": git_by_idx[idx],
        })

    return {
        "ok": True,
        "summary": {
            "total": len(rows),
            "wf_drift": wf_drift_count,
            "lib_drift": lib_drift_count,
            "with_drafts": draft_repo_count,
        },
        "repos": rows,
    }



def _scan_repo_latest_log_version(repo_path: Path) -> str:
    def _ver_sort_key(v: str):
        return tuple(int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", str(v)))

    for log_dir_name in ("version_logs", "logs", "changelogs"):
        ld = repo_path / log_dir_name
        if not ld.is_dir():
            continue
        found_vers: list[str] = []
        for det in ld.rglob("detail.json"):
            if any(part.startswith((".", "_")) for part in det.relative_to(ld).parts[:-1]):
                continue
            ver_name = det.parent.name
            if ver_name and not ver_name.startswith((".", "_")):
                found_vers.append(ver_name)
        if not found_vers:
            found_vers = [
                p.stem for p in ld.glob("*.json")
                if not p.stem.startswith((".", "_")) and p.stem.lower() != "index"
            ]
        if found_vers:
            return max(found_vers, key=_ver_sort_key)

    cl = repo_path / "CHANGELOG.md"
    if cl.is_file():
        try:
            for ln in cl.read_text(encoding="utf-8", errors="ignore").splitlines()[:40]:
                m_v = re.match(r"^##\s+\[?([^\]\s]+)", ln.strip())
                if m_v and m_v.group(1).lower() not in ("unreleased",):
                    return m_v.group(1)
        except (OSError, ValueError):
            return ""
    return ""


def _measure_repo_backup_footprint(repo_path: Path) -> tuple[int, int]:
    bk_count, bk_bytes = 0, 0
    for bk_dir in (repo_path / ".azu-backups", repo_path / "tools" / ".backups", _user_init_workflow_backup_dir(repo_path)):
        if not bk_dir.is_dir():
            continue
        try:
            for item in bk_dir.rglob("*"):
                if item.is_file() and not item.is_symlink():
                    bk_count += 1
                    try:
                        bk_bytes += item.stat().st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return bk_count, bk_bytes


def _probe_single_repo_health(repo_path: Path, display_name: str = "") -> dict:
    """Inspect a single local repo's git branch/dirty/ahead/behind and version sync."""
    rec = {
        "name": display_name or repo_path.name,
        "path": str(repo_path),
        "exists": repo_path.is_dir(),
        "in_git": False,
        "branch": "-",
        "dirty_count": 0,
        "ahead": 0,
        "behind": 0,
        "tool_version": "",
        "latest_log_version": "",
        "version_synced": True,
    }
    if not repo_path.is_dir():
        return rec
    rc, out, _ = tool_runtime.run_git(repo_path, ["status", "--porcelain=v1", "-b", "-uall"], timeout=3)
    if rc == 0:
        rec["in_git"] = True
        branch, dirty_cnt, ahead, behind = tool_runtime.parse_git_status_porcelain_b(out)
        rec["branch"] = branch or "-"
        rec["ahead"] = ahead
        rec["behind"] = behind
        rec["dirty_count"] = dirty_cnt
    tv_path = repo_path / "tools" / "tool_versions.json"
    if tv_path.is_file():
        try:
            tv_data = json.loads(tv_path.read_text(encoding="utf-8"))
            rec["tool_version"] = str(tv_data.get("site_version") or tv_data.get("release_tag") or "").strip()
        except (OSError, ValueError):
            rec["tool_version"] = rec.get("tool_version", "")
    rec["latest_log_version"] = _scan_repo_latest_log_version(repo_path)
    if rec["tool_version"] and rec["latest_log_version"]:
        rec["version_synced"] = rec["tool_version"].lstrip("vV") == rec["latest_log_version"].lstrip("vV")
    bk_count, bk_bytes = _measure_repo_backup_footprint(repo_path)
    rec["backup_count"] = bk_count
    rec["backup_bytes"] = bk_bytes
    rec["wf_sync_status"] = "unmanaged"
    rec["wf_drift_count"] = 0
    return rec


def inspect_tracked_repos_health(root_dir: Path) -> dict:
    """Return a multi-repo health matrix for all tracked repos + current root_dir."""
    candidates: list[tuple[Path, str]] = []
    seen: set[str] = set()

    def _add(p: Path, label: str = "") -> None:
        try:
            rp = p.expanduser().resolve()
        except OSError:
            return
        key = str(rp).lower()
        if key in seen:
            return
        seen.add(key)
        candidates.append((rp, label or rp.name))

    _add(root_dir, root_dir.name)
    try:
        from tools import init_workflow as _iw
        reg = _iw.list_tracked_repos() if hasattr(_iw, "list_tracked_repos") else []
        for item in (reg or []):
            if isinstance(item, dict) and item.get("path"):
                _add(Path(str(item["path"])), str(item.get("name") or ""))
    except (ImportError, OSError, ValueError):
        reg = []
    if len(candidates) <= 1:
        repos = [_probe_single_repo_health(p, nm) for p, nm in candidates]
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(6, len(candidates))) as pool:
            repos = list(pool.map(lambda pair: _probe_single_repo_health(pair[0], pair[1]), candidates))
    # Attach lightweight workflow sync status from registry if available
    try:
        drift_info = build_multi_repo_drift_overview(root_dir)
        drift_map = {
            str(Path(str(r.get("target_dir") or "")).expanduser().resolve()).lower(): r
            for r in (drift_info.get("repos") or [])
            if r.get("target_dir")
        }
        for rp in repos:
            key = str(Path(rp["path"]).expanduser().resolve()).lower()
            dr = drift_map.get(key)
            if dr:
                wf_ch = int(dr.get("wf_changed") or 0)
                wf_st = str(dr.get("wf_status") or "")
                if not dr.get("exists", True):
                    rp["wf_sync_status"] = "missing"
                elif wf_ch > 0 or wf_st in ("outdated", "drift"):
                    rp["wf_sync_status"] = "drift"
                    rp["wf_drift_count"] = wf_ch or 1
                else:
                    rp["wf_sync_status"] = "synced"
    except (OSError, ValueError, RuntimeError):
        drift_map = {}
    summary = {
        "total": len(repos),
        "clean": sum(1 for r in repos if r.get("exists") and r.get("in_git") and not r.get("dirty_count")),
        "dirty": sum(1 for r in repos if r.get("exists") and r.get("in_git") and r.get("dirty_count")),
        "wf_drift": sum(1 for r in repos if r.get("wf_sync_status") == "drift"),
        "total_backup_bytes": sum(int(r.get("backup_bytes") or 0) for r in repos),
    }
    return {"ok": True, "count": len(repos), "summary": summary, "repos": repos}


def _dir_size_and_files(directory: Path) -> tuple[int, int]:
    files_n = 0
    total_b = 0
    if not directory.is_dir():
        return 0, 0
    for cur_root, _, files in os.walk(directory, followlinks=False):
        base = Path(cur_root)
        for nm in files:
            fp = base / nm
            try:
                if not fp.is_symlink():
                    total_b += fp.stat().st_size
                files_n += 1
            except OSError:
                pass
    return files_n, total_b


def _find_build_artifact_dirs(base_root: Path) -> list[Path]:
    found: list[Path] = []
    for name in ("build", "dist", "htmlcov"):
        cand = base_root / name
        if cand.is_dir() and not cand.is_symlink():
            found.append(cand)
    for cand in sorted(base_root.glob("*.egg-info")):
        if cand.is_dir() and not cand.is_symlink():
            found.append(cand)
    return found


def scan_repo_storage(root_dir: Path) -> dict:
    """Scan reclaimable cache/build directories and backup footprint for a repository."""
    from scripts import clean_pycache as _cp

    base = Path(root_dir).resolve()
    py_dirs, py_files = _cp.scan_pycache(base, include_deep=False)
    deep_all_dirs, _ = _cp.scan_pycache(base, include_deep=True)
    py_set = set(py_dirs)
    deep_dirs = [d for d in deep_all_dirs if d not in py_set]
    build_dirs = _find_build_artifact_dirs(base)

    def _summarize_dirs(dirs_list: list[Path], extra_files: list[Path] | None = None) -> tuple[int, int, list[str]]:
        f_cnt = 0
        b_cnt = 0
        paths: list[str] = []
        for d in dirs_list:
            fc, bc = _dir_size_and_files(d)
            f_cnt += fc
            b_cnt += bc
            paths.append(d.relative_to(base).as_posix() + "/")
        for ef in (extra_files or []):
            try:
                b_cnt += ef.stat().st_size
            except OSError:
                pass
            f_cnt += 1
            paths.append(ef.relative_to(base).as_posix())
        return f_cnt, b_cnt, paths

    py_fc, py_bc, py_paths = _summarize_dirs(py_dirs, py_files)
    dp_fc, dp_bc, dp_paths = _summarize_dirs(deep_dirs)
    bd_fc, bd_bc, bd_paths = _summarize_dirs(build_dirs)

    bk_dirs = [d for d in (base / ".azu-backups", base / "tools" / ".backups", _user_init_workflow_backup_dir(base)) if d.is_dir()]
    bk_fc, bk_bc, bk_paths = _summarize_dirs(bk_dirs)

    categories = [
        {
            "id": "pycache",
            "label": "Python Bytecode (__pycache__ / .pyc)",
            "cleanable": True,
            "dir_count": len(py_dirs),
            "file_count": py_fc,
            "bytes": py_bc,
            "paths": py_paths[:50],
        },
        {
            "id": "deep_cache",
            "label": "Tool Caches (.pytest_cache / .mypy_cache / .ruff_cache)",
            "cleanable": True,
            "dir_count": len(deep_dirs),
            "file_count": dp_fc,
            "bytes": dp_bc,
            "paths": dp_paths[:50],
        },
        {
            "id": "build_artifacts",
            "label": "Build Artifacts (build / dist / *.egg-info)",
            "cleanable": True,
            "dir_count": len(build_dirs),
            "file_count": bd_fc,
            "bytes": bd_bc,
            "paths": bd_paths[:50],
        },
        {
            "id": "backups",
            "label": "Local Backups (.azu-backups / tools/.backups)",
            "cleanable": False,
            "dir_count": len(bk_dirs),
            "file_count": bk_fc,
            "bytes": bk_bc,
            "paths": bk_paths[:50],
        },
    ]
    return {
        "ok": True,
        "target_dir": str(base),
        "repo_name": base.name,
        "categories": categories,
        "total_reclaimable_bytes": py_bc + dp_bc + bd_bc,
        "total_backup_bytes": bk_bc,
    }


def clean_repo_storage(root_dir: Path, categories: list[str], *, dry_run: bool = False) -> dict:
    """Clean selected cache/build categories under root_dir (backups are excluded for safety)."""
    from scripts import clean_pycache as _cp

    base = Path(root_dir).resolve()
    wanted = {str(c).strip().lower() for c in (categories or []) if str(c).strip()}
    removed: list[str] = []
    errors: list[str] = []
    reclaimed = 0

    if "pycache" in wanted or "deep_cache" in wanted:
        include_deep = "deep_cache" in wanted
        if "pycache" in wanted:
            res = _cp.clean_pycache(base, dry_run=dry_run, include_deep=include_deep)
            removed.extend([d + "/" for d in res.get("removed_dirs", [])])
            removed.extend(res.get("removed_files", []))
            reclaimed += int(res.get("reclaimed_bytes") or 0)
            errors.extend(res.get("errors") or [])
        else:
            py_dirs, _ = _cp.scan_pycache(base, include_deep=False)
            deep_all_dirs, _ = _cp.scan_pycache(base, include_deep=True)
            py_set = set(py_dirs)
            for d in [x for x in deep_all_dirs if x not in py_set]:
                rel = d.relative_to(base).as_posix() + "/"
                _, bc = _dir_size_and_files(d)
                if not dry_run:
                    try:
                        shutil.rmtree(d)
                    except OSError as exc:
                        errors.append(f"{rel}: {exc}")
                        continue
                removed.append(rel)
                reclaimed += bc

    if "build_artifacts" in wanted:
        for d in _find_build_artifact_dirs(base):
            rel = d.relative_to(base).as_posix() + "/"
            _, bc = _dir_size_and_files(d)
            if not dry_run:
                try:
                    shutil.rmtree(d)
                except OSError as exc:
                    errors.append(f"{rel}: {exc}")
                    continue
            removed.append(rel)
            reclaimed += bc

    refreshed = scan_repo_storage(base)
    return {
        "ok": not errors,
        "dry_run": dry_run,
        "removed": removed,
        "removed_count": len(removed),
        "reclaimed_bytes": reclaimed,
        "errors": errors,
        "scan": refreshed,
    }


def _resolve_test_runner_entry(base: Path) -> tuple[Path | None, str]:
    """Locate a project's run_tests.py entry and dotted module name."""
    for rel, mod in (
        (Path("tests") / "run_tests.py", "tests.run_tests"),
        (Path("tools") / "tests" / "run_tests.py", "tools.tests.run_tests"),
    ):
        cand = base / rel
        if cand.is_file():
            return cand, mod
    return None, ""


def _build_test_runner_cmd(
    root_dir: Path,
    *,
    category: str = "",
    keyword: str = "",
    last_failed: bool = False,
    changed: bool = False,
    jobs: int = 0,
    stream: bool = False,
) -> tuple[Path, list[str] | None, dict[str, str], str]:
    """Build run_tests.py command and environment for sync or streaming Hub runs."""
    base = Path(root_dir).resolve()
    runner_py, runner_mod = _resolve_test_runner_entry(base)
    if runner_py is None or not runner_mod:
        return base, None, {}, f"tests/run_tests.py or tools/tests/run_tests.py not found in {base.name}"
    py_exe = sys.executable
    cmd = [py_exe, "-u", "-m", runner_mod, "--json-report", "--json-progress"] if stream else [py_exe, "-m", runner_mod, "--json-report"]
    if category.strip():
        cmd.extend(["-c", category.strip()])
    if keyword.strip():
        cmd.extend(["-k", keyword.strip()])
    if last_failed:
        cmd.append("--lf")
    if changed:
        cmd.append("--changed")
    if int(jobs or 0) > 0:
        cmd.extend(["-j", str(int(jobs))])
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    if stream:
        env["PYTHONUNBUFFERED"] = "1"
    return base, cmd, env, ""


def run_visual_test_runner(
    root_dir: Path,
    *,
    category: str = "",
    keyword: str = "",
    last_failed: bool = False,
    changed: bool = False,
    jobs: int = 0,
) -> dict:
    """Invoke tests/run_tests.py --json-report in root_dir and return structured results."""
    base, cmd, env, err = _build_test_runner_cmd(
        root_dir, category=category, keyword=keyword, last_failed=last_failed, changed=changed, jobs=jobs, stream=False
    )
    if err or cmd is None:
        return {"ok": False, "error": err}
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(base),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Test runner timed out after 180s."}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    raw = (proc.stdout or "").strip()
    # Parse last non-empty JSON line in case anything printed earlier
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                data = json.loads(line)
                data["target_dir"] = str(base)
                return data
            except ValueError:
                pass
    return {
        "ok": False,
        "error": (proc.stderr or raw or f"Test runner exited with code {proc.returncode}")[:800],
    }


def stream_visual_test_runner(
    handler,
    root_dir: Path,
    *,
    category: str = "",
    keyword: str = "",
    last_failed: bool = False,
    changed: bool = False,
    jobs: int = 0,
) -> None:
    """Stream NDJSON progress and final report from tests/run_tests.py --json-report --json-progress."""
    base, cmd, env, err = _build_test_runner_cmd(
        root_dir, category=category, keyword=keyword, last_failed=last_failed, changed=changed, jobs=jobs, stream=True
    )

    def _send_ndjson(obj: dict) -> bool:
        try:
            raw_b = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
            handler.wfile.write(raw_b)
            handler.wfile.flush()
            return True
        except OSError:
            return False

    handler.send_response(200)
    handler.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
    handler.send_header("Cache-Control", "no-cache")
    handler.send_header("X-Accel-Buffering", "no")
    handler.end_headers()

    if err or cmd is None:
        _send_ndjson({"event": "error", "ok": False, "error": err})
        return

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(base),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
    except OSError as exc:
        _send_ndjson({"event": "error", "ok": False, "error": str(exc)})
        return

    emitted_done = False
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            s = line.strip()
            if not (s.startswith("{") and s.endswith("}")):
                continue
            try:
                data = json.loads(s)
            except ValueError:
                continue
            if isinstance(data, dict) and ("modules" in data or data.get("event") == "done"):
                data["target_dir"] = str(base)
                data.setdefault("event", "done")
                emitted_done = True
            if not _send_ndjson(data):
                proc.terminate()
                break
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        if not emitted_done:
            _send_ndjson({"event": "error", "ok": False, "error": "Test runner timed out."})
        return
    except OSError as exc:
        if not emitted_done:
            _send_ndjson({"event": "error", "ok": False, "error": str(exc)})
        return

    if not emitted_done:
        err_txt = ""
        try:
            err_txt = (proc.stderr.read() if proc.stderr else "").strip()
        except OSError:
            err_txt = ""
        _send_ndjson({
            "event": "error",
            "ok": False,
            "error": (err_txt or f"Test runner exited with code {proc.returncode}")[:800],
        })


def _readiness_chk_git(base: Path) -> tuple[str, str, list[str]]:
    if not (base / ".git").exists():
        return "skip", "Not a Git repository", []
    rc, out, _ = tool_runtime.run_git(base, ["status", "--porcelain", "-b", "-uall"], timeout=15)
    if rc != 0:
        return "warn", "git status failed", []
    lines = [ln for ln in out.splitlines() if ln.strip()]
    dirty = lines[1:] if lines and lines[0].startswith("##") else lines
    return ("pass", "Working tree is clean", []) if not dirty else ("warn", f"{len(dirty)} uncommitted change(s)", dirty[:8])


def _readiness_chk_repo_guard(base: Path) -> tuple[str, str, list[str]]:
    from tools import repo_guard as _rg
    r = _rg.scan_repository(base)
    s = r.get("summary") or {}
    err_n, warn_n = int(s.get("error") or 0), int(s.get("warn") or 0)
    details = [f"{f.get('severity','').upper()} {f.get('path','')}: {f.get('message','')}" for f in (r.get("findings") or [])[:8]]
    if err_n:
        return "fail", f"{err_n} error(s), {warn_n} warning(s)", details
    if warn_n:
        return "warn", f"0 errors, {warn_n} warning(s)", details
    return "pass", f"Scanned {s.get('scanned', 0)} file(s), 0 issues", []


def _readiness_chk_text(base: Path) -> tuple[str, str, list[str]]:
    from tools import text_inspector as _ti
    r = _ti.scan_directory(str(base))
    s = r.get("summary") or {}
    err_n, warn_n = int(s.get("error") or 0), int(s.get("warn") or 0)
    details = [f"{it.get('rel_path','')}: {', '.join(it.get('issues') or [])}" for it in (r.get("items") or []) if it.get("issues")][:8]
    if err_n:
        return "fail", f"{err_n} error(s), {warn_n} warning(s)", details
    if warn_n:
        return "warn", f"{warn_n} warning(s)", details
    return "pass", f"Scanned {s.get('total', 0)} file(s), all clean", []


def _readiness_chk_svg(base: Path) -> tuple[str, str, list[str]]:
    if not (base / "tools" / "svgs.json").is_file():
        return "skip", "No tools/svgs.json in repo", []
    from tools import svg_auditor as _sa
    r = _sa.audit_svgs(base)
    unused, missing, inline_n = r.get("unused_keys") or [], r.get("missing_refs") or [], len(r.get("inline_svgs") or [])
    details = [f"Missing: {x}" for x in missing[:3]] + [f"Unused: {x}" for x in unused[:3]] + ([f"Inline <svg>: {inline_n}"] if inline_n else [])
    if missing or inline_n:
        return "fail", f"{len(missing)} missing, {inline_n} inline <svg>, {len(unused)} unused", details
    if unused:
        return "warn", f"{len(unused)} unused SVG key(s)", details
    return "pass", f"{r.get('used_count', 0)}/{r.get('total_keys', 0)} keys used, 0 inline <svg>", []


def _readiness_chk_i18n(base: Path) -> tuple[str, str, list[str]]:
    if not (base / "tools" / "i18n_packs.json").is_file():
        return "skip", "No tools/i18n_packs.json in repo", []
    from tools import i18n_studio as _i18n
    untr = _i18n.scan_untranslated(base)
    packs = _i18n.load_packs(base)
    en_vals = set((packs.get("zh_to_en") or {}).values())
    miss_ja = [v for v in en_vals if v and v not in (packs.get("en_to_ja") or {})]
    if untr:
        return "fail", f"{len(untr)} untranslated, {len(miss_ja)} missing JA", [f"{x.get('source','')}: {x.get('text','')}" for x in untr[:5]]
    if miss_ja:
        return "warn", f"0 untranslated, {len(miss_ja)} missing JA", [f"Missing JA: {x}" for x in miss_ja[:5]]
    return "pass", "0 untranslated, 100% EN/JA coverage", []


def _readiness_chk_docs(base: Path) -> tuple[str, str, list[str]]:
    from tools import repo_docs_studio as _rds
    return _rds.check_repo_docs_readiness(base)


def _readiness_chk_dep(base: Path) -> tuple[str, str, list[str]]:
    from tools import dep_auditor as _da
    s = (_da.audit_dependencies_and_workflows(str(base)).get("summary") or {})
    warn_n = int(s.get("outdated_or_warn") or 0)
    if warn_n:
        return "warn", f"{warn_n} workflow/dependency warning(s)", []
    return "pass", f"{s.get('workflow_uses', 0)} workflow uses, {s.get('packages', 0)} package(s) clean", []


def _readiness_chk_tests(base: Path) -> tuple[str, str, list[str]]:
    runner_py, _ = _resolve_test_runner_entry(base)
    if runner_py is None:
        return "skip", "No tests/run_tests.py or tools/tests/run_tests.py in repo", []
    r = run_visual_test_runner(base)
    if not r.get("ok"):
        return "fail", r.get("error") or f"{r.get('failed', 0)} failed, {r.get('errors', 0)} errors", [f.get("id", "") for f in (r.get("failures") or [])][:8]
    return "pass", f"{r.get('passed', 0)}/{r.get('tests_run', 0)} passed ({r.get('wall_time', 0)}s)", []


def _readiness_chk_links(base: Path) -> tuple[str, str, list[str]]:
    from tools import link_checker as _lc
    r = _lc.check_repository_links(base, dry_run=False, timeout=8.0, retries=1)
    s = r.get("summary") or {}
    broken, warn_n = int(s.get("broken") or 0), int(s.get("warn") or 0)
    details = [f"{x.get('status','')} {x.get('url','')}" for x in (r.get("results") or []) if x.get("state") in ("broken", "warn")][:8]
    if broken:
        return "fail", f"{broken} broken, {warn_n} warning(s) / {s.get('total_urls', 0)} URLs", details
    if warn_n:
        return "warn", f"{warn_n} warning(s) / {s.get('total_urls', 0)} URLs", details
    return "pass", f"All {s.get('total_urls', 0)} external URL(s) reachable", []


def run_release_readiness(root_dir: Path, *, include_tests: bool = False, include_links: bool = False) -> dict:
    """Run parallel release readiness quality checks across repo tools."""
    from concurrent.futures import ThreadPoolExecutor

    base = Path(root_dir).resolve()
    t_all = time.perf_counter()

    def _run_one(cid: str, label: str, tool_id: str, fn) -> dict:
        t0 = time.perf_counter()
        try:
            st, msg, details = fn(base)
        except Exception as exc:
            st, msg, details = "fail", str(exc)[:200], []
        return {
            "id": cid, "label": label, "tool_id": tool_id, "status": st,
            "message": msg, "details": details[:8], "duration_s": round(time.perf_counter() - t0, 2),
        }

    tasks = [
        ("git_clean", "Git Working Tree", "git-workbench", _readiness_chk_git),
        ("repo_guard", "Repository Guard", "repo-guard", _readiness_chk_repo_guard),
        ("text_inspector", "Text & Encoding", "text-inspector", _readiness_chk_text),
        ("svg_auditor", "SVG Icon Audit", "svg-studio", _readiness_chk_svg),
        ("i18n_audit", "i18n Translation Coverage", "i18n-studio", _readiness_chk_i18n),
        ("dep_auditor", "Workflow & Dependencies", "dep-auditor", _readiness_chk_dep),
        ("repo_docs", "Docs & License", "repo-docs-studio", _readiness_chk_docs),
    ]
    if include_tests:
        tasks.append(("unittest", "Unit Test Suite", "", _readiness_chk_tests))
    if include_links:
        tasks.append(("link_checker", "External Links", "link-checker", _readiness_chk_links))

    with ThreadPoolExecutor(max_workers=min(6, len(tasks))) as pool:
        checks = [f.result() for f in [pool.submit(_run_one, cid, lbl, tid, fn) for cid, lbl, tid, fn in tasks]]

    counts = {k: sum(1 for c in checks if c["status"] == k) for k in ("pass", "warn", "fail", "skip")}
    overall = "fail" if counts["fail"] else ("warn" if counts["warn"] else "pass")
    return {
        "ok": True, "status": overall, "target_dir": str(base), "repo_name": base.name,
        "duration_s": round(time.perf_counter() - t_all, 2), "summary": counts, "checks": checks,
    }

def dispatch_common_hub_get(
    handler,
    req_path: str,
    qs: dict,
    *,
    root_dir: Path,
    load_cfg_fn=None,
    update_root: Path | None = None,
) -> bool:
    """Handle common /api/hub/* and shared tool GET endpoints for init_workflow and project_hub."""
    if req_path == "/api/hub/gh-user":
        if str((qs.get("force") or [""])[0]).strip().lower() in ("1", "true", "yes"):
            invalidate_gh_auth_user_cache()
        payload = get_gh_auth_user_cached()
        if hasattr(handler, "_send_json"):
            handler._send_json(payload)
        else:
            tool_runtime.send_json(handler, payload)
        return True
    if req_path == "/api/seo/asset":
        from tools import seo_inspector as _si
        _si.send_seo_asset(handler, qs, default_root=root_dir)
        return True
    if req_path == "/api/exif/preview":
        from tools import exif_inspector as _ei
        _ei.send_exif_preview(handler, qs)
        return True
    if req_path == "/api/backups":
        from tools import embed_studio as _es
        tool_runtime.send_json(handler, {"backups": _es.list_backups()})
        return True
    if req_path == "/api/hub/repos-health":
        tool_runtime.send_json(handler, inspect_tracked_repos_health(root_dir))
        return True
    if req_path == "/api/hub/gh-runs":
        from tools import init_workflow as _iw
        tgt = str((qs.get("target_dir") or [str(root_dir)])[0]).strip() or str(root_dir)
        lim = int((qs.get("limit") or ["5"])[0] or 5)
        tool_runtime.send_json(handler, _iw.fetch_gh_runs(tgt, limit=lim))
        return True
    if req_path == "/api/hub/gh-run-log":
        from tools import init_workflow as _iw
        tgt = str((qs.get("target_dir") or [str(root_dir)])[0]).strip() or str(root_dir)
        rid = str((qs.get("run_id") or [""])[0]).strip()
        tool_runtime.send_json(handler, _iw.fetch_gh_run_failed_log(tgt, rid))
        return True
    if req_path == "/api/hub/drift":
        tool_runtime.send_json(handler, build_multi_repo_drift_overview(root_dir))
        return True
    if req_path == "/api/hub/storage-scan":
        raw_tgt = str((qs.get("target_dir") or [""])[0]).strip()
        repos = list_backup_target_repos(root_dir)
        try:
            eff_root = _resolve_allowed_backup_root(root_dir, raw_tgt, allowed_repos=repos)
        except ValueError as exc:
            tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=403)
            return True
        res = scan_repo_storage(eff_root)
        res["repos"] = repos
        tool_runtime.send_json(handler, res)
        return True
    if req_path == "/api/hub/backups":
        raw_tgt = str((qs.get("target_dir") or [""])[0]).strip()
        repos = list_backup_target_repos(root_dir)
        try:
            eff_root = _resolve_allowed_backup_root(root_dir, raw_tgt, allowed_repos=repos)
        except ValueError as exc:
            tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=403)
            return True
        res = list_repo_backups(eff_root)
        res["target_dir"] = str(eff_root)
        res["repo_name"] = eff_root.name
        res["repos"] = repos
        tool_runtime.send_json(handler, res)
        return True
    if req_path == "/api/hub/check-update":
        force = (qs.get("force") or [""])[0].strip().lower() in ("1", "true", "yes")
        tool_runtime.send_json(handler, check_repo_update(update_root or root_dir, force=force))
        return True
    if req_path == "/api/hub/install-status":
        iid = (qs.get("id") or [""])[0]
        try:
            tool_runtime.send_json(handler, get_pip_install_status(iid))
        except Exception as exc:
            tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=400)
        return True
    if req_path == "/api/hub/python-envs":
        raw_p = (qs.get("packages") or [""])[0]
        pkgs = [x.strip() for x in raw_p.split(",") if x.strip()]
        tool_runtime.send_json(handler, {"ok": True, "envs": discover_python_envs(root_dir, pkgs)})
        return True
    if req_path == "/api/hub/task-status":
        tid = (qs.get("id") or [""])[0]
        raw_tgt = (qs.get("target_dir") or [""])[0]
        try:
            eff_root = _resolve_allowed_backup_root(root_dir, raw_tgt)
        except ValueError as exc:
            tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=400)
            return True
        if eff_root == Path(root_dir).resolve() and callable(load_cfg_fn):
            tdef = _find_hub_task(load_cfg_fn(), tid)
        else:
            tdef = _find_hub_task_for_repo(eff_root, tid)
        if not tdef:
            tool_runtime.send_json(handler, {"ok": False, "error": f"Task not found: {tid}"}, status=404)
            return True
        tool_runtime.send_json(handler, hub_task_snapshot(tdef, root_dir=eff_root))
        return True
    return False


def _hub_post_open_user_data(handler) -> None:
    user_dir = _load_paths_module().get_user_data_dir()
    user_dir.mkdir(parents=True, exist_ok=True)
    ok = tool_runtime.open_folder_in_os(user_dir)
    tool_runtime.send_json(handler, {"ok": ok, "path": str(user_dir)})


def _hub_post_task(handler, req_path: str, body: dict, *, root_dir: Path, config_path: Path | None) -> None:
    tid = str(body.get("id") or "").strip()
    eff_root = _resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or ""))
    eff_cfg = config_path if eff_root == Path(root_dir).resolve() else None
    if req_path == "/api/hub/run-task":
        res = start_hub_task(tid, root_dir=eff_root, extra_env=extract_safe_task_env(body), config_path=eff_cfg)
    elif req_path == "/api/hub/stop-task":
        res = stop_hub_task(tid, root_dir=eff_root, config_path=eff_cfg)
    else:
        res = clear_hub_task(tid, root_dir=eff_root, config_path=eff_cfg)
    tool_runtime.send_json(handler, res)


def _hub_post_test_runner(handler, req_path: str, body: dict, *, root_dir: Path) -> None:
    eff_root = _resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or ""))
    kw_args = dict(
        category=str(body.get("category") or ""),
        keyword=str(body.get("keyword") or ""),
        last_failed=bool(body.get("last_failed", False)),
        changed=bool(body.get("changed", False)),
        jobs=int(body.get("jobs") or 0),
    )
    if req_path.endswith("-stream"):
        stream_visual_test_runner(handler, eff_root, **kw_args)
    else:
        tool_runtime.send_json(handler, run_visual_test_runner(eff_root, **kw_args))


def _hub_post_backups(handler, req_path: str, body: dict, *, root_dir: Path) -> None:
    eff_root = _resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or ""))
    if req_path == "/api/hub/prune-backups":
        res = prune_expired_backups(eff_root, older_than_days=int(body.get("older_than_days") or 30), use_trash=bool(body.get("use_trash", True)))
    elif req_path == "/api/hub/delete-backups":
        res = delete_repo_backups(eff_root, list(body.get("rel_paths") or []), use_trash=bool(body.get("use_trash", True)))
    else:
        res = restore_repo_backup(eff_root, str(body.get("rel_path") or ""))
    tool_runtime.send_json(handler, res)


def _hub_post_send_checked(handler, res: dict) -> None:
    tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)


def _hub_post_install_packages(handler, body: dict, *, root_dir: Path) -> None:
    pkgs = body.get("packages") if isinstance(body.get("packages"), list) else []
    res = start_pip_install(pkgs, root_dir=root_dir, python_exe=body.get("python_executable")) if body.get("stream", True) else install_python_packages(pkgs)
    tool_runtime.send_json(handler, res)


def dispatch_common_hub_post(
    handler,
    req_path: str,
    body: dict,
    *,
    root_dir: Path,
    config_path: Path | None = None,
) -> bool:
    """Handle common /api/hub/* POST endpoints shared by init_workflow and project_hub."""
    tid = str(body.get("id") or "").strip()
    try:
        if _handle_hub_gh_post(handler, req_path, body, root_dir=root_dir):
            return True
        from tools import hub_workspace_ops as _hwo
        if _hwo.handle_hub_workspace_ops_post(handler, req_path, body, root_dir=root_dir, hub_module=sys.modules[__name__]):
            return True
        routes = {
            "/api/hub/start-tool": lambda: tool_runtime.send_json(handler, start_hub_subproc_tool(tid, root_dir=root_dir, config_path=config_path)),
            "/api/hub/stop-tool": lambda: tool_runtime.send_json(handler, stop_hub_subproc_tool(tid)),
            "/api/hub/git-fetch-all": lambda: tool_runtime.send_json(handler, fetch_all_managed_repos(root_dir)),
            "/api/hub/git-pull-all": lambda: tool_runtime.send_json(handler, pull_all_managed_repos(root_dir)),
            "/api/hub/self-update": lambda: _hub_post_send_checked(handler, run_git_self_update(root_dir)),
            "/api/hub/batch-audit": lambda: _hub_post_send_checked(handler, batch_audit_managed_repos(root_dir, mode=str(body.get("mode") or "repo_guard"))),
            "/api/hub/run-task": lambda: _hub_post_task(handler, req_path, body, root_dir=root_dir, config_path=config_path),
            "/api/hub/stop-task": lambda: _hub_post_task(handler, req_path, body, root_dir=root_dir, config_path=config_path),
            "/api/hub/clear-task": lambda: _hub_post_task(handler, req_path, body, root_dir=root_dir, config_path=config_path),
            "/api/hub/install-packages": lambda: _hub_post_install_packages(handler, body, root_dir=root_dir),
            "/api/hub/open-user-data": lambda: _hub_post_open_user_data(handler),
            "/api/hub/storage-clean": lambda: tool_runtime.send_json(
                handler,
                clean_repo_storage(
                    _resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or "")),
                    body.get("categories") if isinstance(body.get("categories"), list) else ["pycache"],
                    dry_run=bool(body.get("dry_run", False)),
                ),
            ),
            "/api/hub/readiness": lambda: tool_runtime.send_json(
                handler,
                run_release_readiness(
                    _resolve_allowed_backup_root(root_dir, str(body.get("target_dir") or "")),
                    include_tests=bool(body.get("include_tests", False)),
                    include_links=bool(body.get("include_links", False)),
                ),
            ),
            "/api/hub/test-runner": lambda: _hub_post_test_runner(handler, req_path, body, root_dir=root_dir),
            "/api/hub/test-runner-stream": lambda: _hub_post_test_runner(handler, req_path, body, root_dir=root_dir),
            "/api/hub/prune-backups": lambda: _hub_post_backups(handler, req_path, body, root_dir=root_dir),
            "/api/hub/delete-backups": lambda: _hub_post_backups(handler, req_path, body, root_dir=root_dir),
            "/api/hub/restore-backup": lambda: _hub_post_backups(handler, req_path, body, root_dir=root_dir),
            "/api/hub/set-python": lambda: tool_runtime.send_json(handler, set_project_python_override(root_dir, str(body.get("python_executable") or ""))),
            "/api/hub/tool-layout": lambda: tool_runtime.send_json(handler, save_hub_tool_layout(resolve_target_hub_config(root_dir, config_path), body)),
            "/api/hub/metadata": lambda: tool_runtime.send_json(handler, save_hub_metadata(resolve_target_hub_config(root_dir, config_path), body)),
            "/api/hub/registry/add": lambda: _hub_post_registry(handler, req_path, body),
            "/api/hub/registry/delete": lambda: _hub_post_registry(handler, req_path, body),
            "/api/hub/registry/prune-missing": lambda: _hub_post_registry(handler, req_path, body),
            "/api/hub/registry/readiness": lambda: _hub_post_registry(handler, req_path, body),
            "/api/hub/registry/quick-init": lambda: _hub_post_registry(handler, req_path, body),
        }
        fn = routes.get(req_path)
        if fn is None:
            return False
        fn()
        return True
    except Exception as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=400)
        return True


def _hub_post_registry(handler, req_path: str, body: dict) -> None:
    """Handle Hub quick tracked-project add, remove, and prune-missing endpoints."""
    from tools import init_workflow as _iw

    if req_path == "/api/hub/registry/add":
        try:
            res = _iw.add_tracked_repo_entry(str(body.get("target_dir") or ""))
        except ValueError as exc:
            tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=400)
            return
        tool_runtime.send_json(handler, res)
        return
    if req_path == "/api/hub/registry/delete":
        tdir = str(body.get("target_dir") or "").strip()
        if not tdir:
            tool_runtime.send_json(handler, {"ok": False, "error": "target_dir is required"}, status=400)
            return
        _iw.remove_registry_entry(tdir)
        tool_runtime.send_json(handler, {"ok": True, "repos": _iw.load_registry_with_status()})
        return
    if req_path == "/api/hub/registry/prune-missing":
        _kept, removed = _iw.prune_missing_registry_entries()
        tool_runtime.send_json(handler, {"ok": True, "removed_count": removed, "repos": _iw.load_registry_with_status()})
        return
    if req_path == "/api/hub/registry/readiness":
        tdir = str(body.get("target_dir") or "").strip()
        if not tdir:
            tool_runtime.send_json(handler, {"ok": False, "error": "target_dir is required"}, status=400)
            return
        tool_runtime.send_json(handler, {"ok": True, "readiness": _iw.check_repo_readiness(tdir)})
        return
    if req_path == "/api/hub/registry/quick-init":
        try:
            res = _iw.quick_init_repo_item(str(body.get("target_dir") or ""), str(body.get("item") or ""))
        except (ValueError, RuntimeError) as exc:
            tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=400)
            return
        tool_runtime.send_json(handler, res)
        return


def _handle_hub_gh_post(handler, req_path: str, body: dict, *, root_dir: Path) -> bool:
    """Handle GitHub-related /api/hub/gh-* POST actions."""
    tgt = str(body.get("target_dir") or root_dir).strip() or str(root_dir)
    if req_path == "/api/hub/gh-auth-switch":
        res = tool_runtime.switch_gh_account(tgt, str(body.get("user") or ""))
        if res.get("ok"):
            invalidate_gh_auth_user_cache()
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/gh-status":
        invalidate_gh_auth_user_cache()
        res = tool_runtime.get_gh_status(tgt)
        tool_runtime.send_json(handler, res)
        return True
    if req_path == "/api/hub/gh-logout":
        res = tool_runtime.logout_gh_cli(tgt, str(body.get("user") or ""))
        if res.get("ok"):
            invalidate_gh_auth_user_cache()
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/gh-job-start":
        res = tool_runtime.start_gh_setup_job(str(body.get("action") or ""), tgt)
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/gh-job-poll":
        res = tool_runtime.poll_gh_setup_job(str(body.get("job_id") or ""), int(body.get("offset") or 0))
        if res.get("done"):
            invalidate_gh_auth_user_cache()
        tool_runtime.send_json(handler, res)
        return True
    if req_path == "/api/hub/gh-setup-git":
        res = tool_runtime.setup_gh_git_credential()
        if res.get("ok"):
            invalidate_gh_auth_user_cache()
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/git-author-set":
        res = tool_runtime.set_repo_git_author(
            tgt,
            str(body.get("name") or ""),
            str(body.get("email") or ""),
        )
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/hub/gh-rerun":
        from tools import git_workbench as _gw
        rid = str(body.get("run_id") or "").strip()
        res = _gw.gh_rerun_failed_run(tgt, rid, failed_only=bool(body.get("failed_only", True)))
        tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    return False


_GH_USER_CACHE: dict = {"ts": 0.0, "data": None}


def invalidate_gh_auth_user_cache() -> None:
    """Clear the cached GitHub CLI active account snapshot."""
    with _HUB_LOCK:
        _GH_USER_CACHE["ts"] = 0.0
        _GH_USER_CACHE["data"] = None


def get_gh_auth_user_cached(*, ttl: float = 60.0, force: bool = False) -> dict:
    """Return cached active GitHub CLI login user and account list without blocking Hub startup."""
    now = time.monotonic()
    if not force:
        with _HUB_LOCK:
            cached = _GH_USER_CACHE.get("data")
            if cached is not None and (now - float(_GH_USER_CACHE.get("ts") or 0.0)) < ttl:
                return dict(cached)
    st = tool_runtime.get_gh_status()
    user = str(st.get("active_user") or st.get("gh_user") or "").strip()
    res = {
        "ok": True,
        "gh_available": bool(st.get("gh_available")),
        "authenticated": bool(st.get("authenticated") and user),
        "user": user,
        "accounts": list(st.get("accounts") or []),
        "git_https_bound": bool(st.get("git_https_bound")),
        "token_scopes": list(st.get("token_scopes") or []),
    }
    with _HUB_LOCK:
        _GH_USER_CACHE["ts"] = now
        _GH_USER_CACHE["data"] = dict(res)
    return res
