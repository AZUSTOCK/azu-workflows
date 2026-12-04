"""Hub manifest loader, CLI task runner, and subprocess tool lifecycle manager for azu-workflows."""
from __future__ import annotations

import atexit
import importlib.util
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

HUB_CONFIG_PATH = TOOLS_DIR / "hub_config.json"

_HUB_TASKS_STATE: dict[str, dict] = {}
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


def load_hub_config(config_path: Path = HUB_CONFIG_PATH) -> dict:
    cfg = {
        "brand": "AZU-WORKFLOWS HUB",
        "title": "Azu-Workflows Local Hub",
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
    tools_list = list(cfg.get("tools") or [])
    tools_list.extend(_auto_discover_tools(config_path.parent, tools_list))
    cfg["tools"] = tools_list
    return cfg


def stop_all_hub_subprocs() -> None:
    with _HUB_LOCK:
        for rec in list(_HUB_SUBPROCS.values()):
            proc = rec.get("proc")
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        _HUB_SUBPROCS.clear()


atexit.register(stop_all_hub_subprocs)


def start_hub_subproc_tool(tool_id: str, *, root_dir: Path = ROOT_DIR, config_path: Path | None = None) -> dict:
    cfg = load_hub_config(config_path or (Path(root_dir) / 'tools' / 'hub_config.json' if Path(root_dir).resolve() != ROOT_DIR.resolve() else HUB_CONFIG_PATH))
    tdef = next((t for t in (cfg.get("tools") or []) if t.get("id") == tool_id), None)
    if not tdef or tdef.get("mode") != "subprocess" or not tdef.get("module"):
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
        except Exception:
            pass

    threading.Thread(target=_drain_stdout, daemon=True).start()
    with _HUB_LOCK:
        _HUB_SUBPROCS[tool_id] = {"proc": proc, "url": url}

    import socket as _sock
    ready = False
    deadline = time.monotonic() + 8.0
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
    clean = _validate_package_names(packages)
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


def get_project_python_override(root_dir: Path | None) -> str:
    """Read optional per-project Python interpreter path from tools/.azu_python."""
    if root_dir is None:
        return ""
    p = Path(root_dir) / "tools" / ".azu_python"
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
        timeout=5,
    )
    if probe.returncode != 0:
        raise ValueError(f"Not a valid Python executable: {exe}")
    ver = (probe.stdout or "").strip()
    target = Path(root_dir) / "tools" / ".azu_python"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(exe + "\n", encoding="utf-8")
    return {"ok": True, "python_executable": exe, "python_version": ver, "saved_to": "tools/.azu_python"}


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
        try:
            py_out = subprocess.run(
                ["py", "-0p"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=4,
            )
            if py_out.returncode == 0:
                for line in (py_out.stdout or "").splitlines():
                    m = re.search(r"([A-Za-z]:\[^\r\n]+?python\.exe)", line, re.I)
                    if m:
                        _add(m.group(1))
        except Exception:
            pass
        try:
            wh = subprocess.run(
                ["where", "python"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=4,
            )
            if wh.returncode == 0:
                for line in (wh.stdout or "").splitlines():
                    if "WindowsApps" not in line:
                        _add(line.strip())
        except Exception:
            pass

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
    results: list[dict] = []
    for exe in candidates[:8]:
        try:
            pr = subprocess.run(
                [exe, "-c", probe_code, json.dumps(check_mods)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=4,
            )
            if pr.returncode != 0:
                continue
            info = json.loads((pr.stdout or "").strip() or "{}")
            avail = info.get("avail") or []
            missing = [p for p in clean_pkgs if p not in avail]
            ekey = exe.lower() if os.name == "nt" else exe
            results.append({
                "executable": exe,
                "version": info.get("ver") or "",
                "active": ekey == active_key,
                "available": avail,
                "missing": missing,
                "has_all": len(missing) == 0,
            })
        except Exception:
            continue
    return results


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
        chunks = [state["output"]]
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
                        state["output"] = "".join(chunks[-400:])
                        state["elapsed"] = round(time.monotonic() - t0, 1)
            rc = proc.wait()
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


def hub_task_snapshot(task_def: dict) -> dict:
    tid = task_def["id"]
    with _HUB_LOCK:
        st = dict(_HUB_TASKS_STATE.get(tid) or {})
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


def start_hub_task(task_id: str, *, root_dir: Path = ROOT_DIR, extra_env: dict[str, str] | None = None, config_path: Path | None = None) -> dict:
    cfg = load_hub_config(config_path or (Path(root_dir) / 'tools' / 'hub_config.json' if Path(root_dir).resolve() != ROOT_DIR.resolve() else HUB_CONFIG_PATH))
    task_def = next((t for t in cfg.get("tasks") or [] if t.get("id") == task_id), None)
    if not task_def:
        raise ValueError(f"Unknown task: {task_id}")
    with _HUB_LOCK:
        cur = _HUB_TASKS_STATE.get(task_id)
        if cur and cur.get("status") == "running":
            return hub_task_snapshot(task_def)
        state = {"status": "running", "started_mono": time.monotonic(), "elapsed": 0.0, "returncode": None, "output": "", "proc": None}
        _HUB_TASKS_STATE[task_id] = state

    def _runner():
        t0 = state["started_mono"]
        py_exe = get_project_python_override(Path(root_dir)) or sys.executable
        cmd = [py_exe, *(task_def.get("cmd") or [])]
        env = os.environ.copy()
        env.update({"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "FORCE_COLOR": "1", "AZUCOUT_FORCE_COLOR": "1", "AZU_HUB_TASK": "1"})
        if extra_env:
            env.update({str(k): str(v) for k, v in extra_env.items() if v is not None})
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(root_dir), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            )
            with _HUB_LOCK:
                state["proc"] = proc
            out_chunks = []
            if proc.stdout:
                for line in proc.stdout:
                    out_chunks.append(line)
                    with _HUB_LOCK:
                        state["output"] = "".join(out_chunks[-500:])
            rc = proc.wait()
            full_out = "".join(out_chunks[-500:])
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
    return hub_task_snapshot(task_def)


def stop_hub_task(task_id: str, *, config_path: Path | None = None) -> dict:
    cfg = load_hub_config(config_path or HUB_CONFIG_PATH)
    task_def = next((t for t in cfg.get("tasks") or [] if t.get("id") == task_id), None)
    if not task_def:
        raise ValueError(f"Unknown task: {task_id}")
    with _HUB_LOCK:
        st = _HUB_TASKS_STATE.get(task_id)
        if st and st.get("proc") is not None:
            try:
                st["proc"].terminate()
            except OSError:
                pass
            st["status"] = "stopped"
            st["elapsed"] = round(time.monotonic() - (st.get("started_mono") or time.monotonic()), 1)
    return hub_task_snapshot(task_def)


def clear_hub_task(task_id: str, *, config_path: Path | None = None) -> dict:
    cfg = load_hub_config(config_path or HUB_CONFIG_PATH)
    task_def = next((t for t in cfg.get("tasks") or [] if t.get("id") == task_id), None)
    if not task_def:
        raise ValueError(f"Unknown task: {task_id}")
    with _HUB_LOCK:
        st = _HUB_TASKS_STATE.get(task_id)
        if st and st.get("status") != "running":
            _HUB_TASKS_STATE.pop(task_id, None)
    return hub_task_snapshot(task_def)
