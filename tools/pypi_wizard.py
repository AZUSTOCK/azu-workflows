"""4-step PyPI Package Publishing Wizard backend (zero external dependencies).

Provides:
- inspect_pypi_readiness: inspect local structure, workflow, wheel verification, and OIDC state.
- scaffold_pypi_structure: idempotently create missing pyproject.toml and src/<pkg>/__init__.py.
- verify_pypi_wheel: build wheel into a temp dir, install in a clean venv, and run smoke import.
- set_pypi_oidc_confirmed: persist per-repo GitHub Environment / PyPI OIDC confirmation flag.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import venv
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

try:
    from . import paths as _azu_paths  # noqa: E402
except ImportError:
    from tools import paths as _azu_paths  # noqa: E402

import atomic_io as _atomic_io  # noqa: E402
import tool_runtime  # noqa: E402

PY_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_STATE_FILENAME = "pypi_wizard_state.json"
_VERSION_RE = re.compile(r"""__version__\s*=\s*["']([^"']+)["']""")
_TOML_NAME_RE = re.compile(r"""^\s*name\s*=\s*["']([^"']+)["']""", re.MULTILINE)
_TOML_VER_RE = re.compile(r"""^\s*version\s*=\s*["']([^"']+)["']""", re.MULTILINE)
_TOML_BACKEND_RE = re.compile(r"""^\s*build-backend\s*=\s*["']([^"']+)["']""", re.MULTILINE)


def _norm_repo_key(target: Path) -> str:
    try:
        return str(target.resolve()).lower() if os.name == "nt" else str(target.resolve())
    except OSError:
        return str(target)


def _resolve_state_path(root_dir: Path = ROOT_DIR, *, for_write: bool = False) -> Path:
    """Resolve per-user PyPI wizard state path (never writes into read-only site-packages)."""
    base = Path(root_dir).expanduser().resolve()
    use_user_data = (
        base == ROOT_DIR.resolve()
        or _azu_paths._is_installed_package(base)
        or (base.exists() and not os.access(base, os.W_OK))
    )
    if use_user_data:
        primary = _azu_paths.get_user_data_dir() / _STATE_FILENAME
        if for_write or primary.is_file():
            return primary
        legacy = tool_runtime.resolve_azu_file(base, _STATE_FILENAME)
        return legacy if legacy.is_file() else primary
    if for_write:
        return tool_runtime.resolve_azu_write_path(base, _STATE_FILENAME, wf_root=base)
    return tool_runtime.resolve_azu_file(base, _STATE_FILENAME)


def _load_state_map(root_dir: Path = ROOT_DIR) -> dict[str, dict[str, Any]]:
    state_path = _resolve_state_path(root_dir, for_write=False)
    if not state_path.is_file():
        return {}
    try:
        raw = json.loads(state_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state_map(state_map: dict[str, dict[str, Any]], root_dir: Path = ROOT_DIR) -> None:
    state_path = _resolve_state_path(root_dir, for_write=True)
    _atomic_io.atomic_write_text(
        state_path,
        json.dumps(state_map, ensure_ascii=False, indent=2) + "\n",
    )


def _update_repo_state(target: Path, patch: dict[str, Any], root_dir: Path = ROOT_DIR) -> dict[str, Any]:
    state_map = _load_state_map(root_dir)
    key = _norm_repo_key(target)
    cur = state_map.get(key)
    entry = dict(cur) if isinstance(cur, dict) else {}
    entry.update(patch)
    state_map[key] = entry
    _save_state_map(state_map, root_dir)
    return entry


def _resolve_target_dir(target_dir: str | Path) -> Path:
    raw = str(target_dir or "").strip()
    if not raw:
        raise ValueError("Missing target_dir")
    resolved = Path(raw).expanduser().resolve()
    if not resolved.is_dir():
        raise ValueError(f"Directory not found: {resolved}")
    return resolved


def _parse_pyproject_meta(pyproject_path: Path) -> dict[str, str]:
    meta = {"project_name": "", "version": "", "build_backend": ""}
    if not pyproject_path.is_file():
        return meta
    try:
        text = pyproject_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return meta
    try:
        import tomllib  # Python 3.11+
        parsed = tomllib.loads(text)
        proj = parsed.get("project") if isinstance(parsed.get("project"), dict) else {}
        bs = parsed.get("build-system") if isinstance(parsed.get("build-system"), dict) else {}
        meta["project_name"] = str(proj.get("name") or "").strip()
        meta["version"] = str(proj.get("version") or "").strip()
        meta["build_backend"] = str(bs.get("build-backend") or "").strip()
        return meta
    except (ImportError, ValueError):
        pass
    m_name = _TOML_NAME_RE.search(text)
    m_ver = _TOML_VER_RE.search(text)
    m_be = _TOML_BACKEND_RE.search(text)
    if m_name:
        meta["project_name"] = m_name.group(1).strip()
    if m_ver:
        meta["version"] = m_ver.group(1).strip()
    if m_be:
        meta["build_backend"] = m_be.group(1).strip()
    return meta


def _find_pkg_init(target: Path, package_name: str) -> tuple[str, Path | None, str]:
    """Return (resolved_package_name, init_path_or_None, version_str)."""
    candidates: list[str] = []
    if package_name and PY_IDENT_RE.match(package_name):
        candidates.append(package_name)
    norm_from_dir = re.sub(r"[^A-Za-z0-9_]+", "_", target.name).strip("_").lower()
    if norm_from_dir and PY_IDENT_RE.match(norm_from_dir) and norm_from_dir not in candidates:
        candidates.append(norm_from_dir)

    for cand in candidates:
        for rel in (Path("src") / cand / "__init__.py", Path(cand) / "__init__.py"):
            full = target / rel
            if full.is_file():
                ver = _extract_init_version(full)
                return cand, full, ver

    # Fallback: scan src/*/__init__.py
    src_dir = target / "src"
    if src_dir.is_dir():
        for child in sorted(src_dir.iterdir()):
            if child.is_dir() and PY_IDENT_RE.match(child.name):
                init_p = child / "__init__.py"
                if init_p.is_file():
                    return child.name, init_p, _extract_init_version(init_p)

    chosen = candidates[0] if candidates else ""
    return chosen, None, ""


def _extract_init_version(init_path: Path) -> str:
    try:
        txt = init_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    m = _VERSION_RE.search(txt)
    return m.group(1).strip() if m else ""


def inspect_pypi_readiness(
    target_dir: str | Path,
    *,
    package_name: str = "",
    environment_name: str = "pypi",
    enable_testpypi: bool = False,
    owner_repo: str = "",
    root_dir: Path = ROOT_DIR,
) -> dict[str, Any]:
    target = _resolve_target_dir(target_dir)
    env_name = str(environment_name or "pypi").strip() or "pypi"
    pyproject_path = target / "pyproject.toml"
    has_pyproject = pyproject_path.is_file()
    py_meta = _parse_pyproject_meta(pyproject_path)

    hint_pkg = str(package_name or "").strip()
    if not hint_pkg and py_meta["project_name"]:
        hint_pkg = re.sub(r"[^A-Za-z0-9_]+", "_", py_meta["project_name"]).strip("_")
    resolved_pkg, pkg_init_path, init_version = _find_pkg_init(target, hint_pkg)
    has_pkg_init = pkg_init_path is not None

    wf_dir = target / ".github" / "workflows"
    detected_wf: Path | None = None
    wf_txt = ""
    if wf_dir.is_dir():
        preferred = [wf_dir / "pypi-publish.yml", wf_dir / "release.yml"]
        others = [p for p in sorted(wf_dir.glob("*.y*ml")) if p not in preferred]
        for cand in preferred + others:
            if not cand.is_file():
                continue
            try:
                txt = cand.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if cand.name == "pypi-publish.yml" or "reusable-pypi-publish.yml" in txt or "gh-action-pypi-publish" in txt:
                detected_wf = cand
                wf_txt = txt
                break
    has_workflow = detected_wf is not None
    wf_filename = detected_wf.name if detected_wf is not None else "release.yml"
    wf_rel_path = f".github/workflows/{wf_filename}"
    wf_has_testpypi = ("publish-testpypi:" in wf_txt) if has_workflow else False

    state_map = _load_state_map(root_dir)
    repo_state = state_map.get(_norm_repo_key(target)) or {}
    wheel_verified = bool(repo_state.get("wheel_verified", False))
    last_wheel = str(repo_state.get("last_wheel") or "")
    oidc_confirmed = bool(repo_state.get("oidc_confirmed", False))

    slug = str(owner_repo or "").strip() or tool_runtime.detect_github_slug(target, fallback_name=target.name)
    owner, repo = ("", target.name)
    if "/" in slug:
        owner, repo = [s.strip() for s in slug.split("/", 1)]

    gh_env_url = f"https://github.com/{owner}/{repo}/settings/environments" if owner and repo else "https://github.com"
    pypi_pub_url = "https://pypi.org/manage/account/publishing/"
    testpypi_pub_url = "https://test.pypi.org/manage/account/publishing/"

    step1_done = has_pyproject and has_pkg_init
    step2_done = has_workflow
    step3_done = wheel_verified
    step4_done = oidc_confirmed

    steps = {
        "structure": {
            "done": step1_done,
            "has_pyproject": has_pyproject,
            "has_pkg_init": has_pkg_init,
            "pkg_init_rel": pkg_init_path.relative_to(target).as_posix() if pkg_init_path else "",
            "version": init_version or py_meta["version"],
            "build_backend": py_meta["build_backend"],
            "project_name": py_meta["project_name"],
        },
        "workflow": {
            "done": step2_done,
            "path": wf_rel_path,
            "has_testpypi": wf_has_testpypi,
        },
        "verify": {
            "done": step3_done,
            "last_wheel": last_wheel,
        },
        "oidc": {
            "done": step4_done,
            "owner": owner,
            "repo": repo,
            "workflow_filename": wf_filename,
            "environment_name": env_name,
            "enable_testpypi": bool(enable_testpypi or wf_has_testpypi),
            "testpypi_environment": "testpypi",
            "github_env_url": gh_env_url,
            "pypi_publish_url": pypi_pub_url,
            "testpypi_publish_url": testpypi_pub_url,
        },
    }
    done_count = sum(1 for item in steps.values() if item["done"])
    return {
        "ok": True,
        "target_dir": str(target),
        "repo_name": target.name,
        "package_name": resolved_pkg,
        "owner_repo": slug,
        "environment_name": env_name,
        "enable_testpypi": bool(enable_testpypi or wf_has_testpypi),
        "steps": steps,
        "done_count": done_count,
        "total_count": 4,
        "all_done": done_count == 4,
    }


def scaffold_pypi_structure(
    target_dir: str | Path,
    package_name: str,
    *,
    version: str = "0.1.0",
    description: str = "",
    environment_name: str = "pypi",
    enable_testpypi: bool = False,
    owner_repo: str = "",
    root_dir: Path = ROOT_DIR,
) -> dict[str, Any]:
    target = _resolve_target_dir(target_dir)
    pkg = str(package_name or "").strip()
    if not pkg or not PY_IDENT_RE.match(pkg):
        raise ValueError(f"Invalid Python package_name: {pkg!r} (expected ^[A-Za-z_][A-Za-z0-9_]*$)")
    ver = str(version or "0.1.0").strip() or "0.1.0"
    desc = str(description or f"{target.name} Python package").strip()
    dist_name = target.name.lower().replace("_", "-")

    created: list[str] = []
    skipped: list[str] = []

    pyproject_path = target / "pyproject.toml"
    if not pyproject_path.exists():
        toml_body = (
            '[build-system]\n'
            'requires = ["hatchling>=1.25"]\n'
            'build-backend = "hatchling.build"\n\n'
            '[project]\n'
            f'name = "{dist_name}"\n'
            'dynamic = ["version"]\n'
            f'description = "{desc.replace(chr(34), chr(39))}"\n'
            'readme = "README.md"\n'
            'requires-python = ">=3.10"\n'
            'dependencies = []\n\n'
            '[tool.hatch.version]\n'
            f'path = "src/{pkg}/__init__.py"\n\n'
            '[tool.hatch.build.targets.wheel]\n'
            f'packages = ["src/{pkg}"]\n'
        )
        _atomic_io.atomic_write_text(pyproject_path, toml_body)
        created.append("pyproject.toml")
    else:
        skipped.append("pyproject.toml")

    src_init = target / "src" / pkg / "__init__.py"
    flat_init = target / pkg / "__init__.py"
    if not src_init.exists() and not flat_init.exists():
        init_body = (
            f'"""{pkg} package."""\n\n'
            f'__version__ = "{ver}"\n'
        )
        _atomic_io.atomic_write_text(src_init, init_body)
        created.append(f"src/{pkg}/__init__.py")
    else:
        skipped.append(
            src_init.relative_to(target).as_posix()
            if src_init.exists()
            else flat_init.relative_to(target).as_posix()
        )

    readiness = inspect_pypi_readiness(
        target,
        package_name=pkg,
        environment_name=environment_name,
        enable_testpypi=enable_testpypi,
        owner_repo=owner_repo,
        root_dir=root_dir,
    )
    return {
        "ok": True,
        "created": created,
        "skipped": skipped,
        "readiness": readiness,
    }


def _venv_python_path(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _run_subproc(cmd: list[str], cwd: Path, env: dict[str, str], timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )


def _run_venv_smoke_install(tmp_path: Path, whl: Path, pkg: str, env: dict[str, str], logs: list[str]) -> bool:
    venv_dir = tmp_path / "venv"
    logs.append("$ python -m venv <temp-venv> && pip install --no-deps --no-index <wheel>")
    try:
        venv.create(str(venv_dir), with_pip=True)
        vpy = _venv_python_path(venv_dir)
        res_inst = _run_subproc([str(vpy), "-m", "pip", "install", "--no-deps", "--no-index", str(whl)], tmp_path, env, 120)
        if res_inst.stdout.strip():
            logs.append(res_inst.stdout.strip())
        if res_inst.stderr.strip():
            logs.append(res_inst.stderr.strip())
        if res_inst.returncode != 0:
            return False
        if pkg:
            smoke_code = f"import {pkg}; print(getattr({pkg}, '__version__', 'ok'))"
            logs.append(f'$ <venv-python> -c "{smoke_code}"')
            res_smoke = _run_subproc([str(vpy), "-c", smoke_code], tmp_path, env, 60)
            if res_smoke.stdout.strip():
                logs.append(f"[OK] import {pkg} -> {res_smoke.stdout.strip()}")
            if res_smoke.stderr.strip():
                logs.append(res_smoke.stderr.strip())
            if res_smoke.returncode != 0:
                return False
        return True
    except subprocess.TimeoutExpired:
        logs.append("[ERROR] Clean venv verification timed out.")
        return False
    except OSError as exc:
        logs.append(f"[ERROR] Clean venv verification failed: {exc}")
        return False


def verify_pypi_wheel(
    target_dir: str | Path,
    *,
    package_name: str = "",
    environment_name: str = "pypi",
    enable_testpypi: bool = False,
    owner_repo: str = "",
    root_dir: Path = ROOT_DIR,
) -> dict[str, Any]:
    target = _resolve_target_dir(target_dir)
    if not (target / "pyproject.toml").is_file() and not (target / "setup.py").is_file():
        raise ValueError("pyproject.toml or setup.py not found in target directory.")

    info = inspect_pypi_readiness(
        target,
        package_name=package_name,
        environment_name=environment_name,
        enable_testpypi=enable_testpypi,
        owner_repo=owner_repo,
        root_dir=root_dir,
    )
    pkg = str(package_name or info.get("package_name") or "").strip()
    if pkg and not PY_IDENT_RE.match(pkg):
        raise ValueError(f"Invalid Python package_name: {pkg!r}")

    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["PYTHONIOENCODING"] = "utf-8"

    logs: list[str] = []
    wheel_name = ""
    wheel_size = 0
    passed = False

    with tempfile.TemporaryDirectory(prefix="azu_pypi_verify_") as tmp:
        tmp_path = Path(tmp)
        dist_dir = tmp_path / "dist"
        dist_dir.mkdir(parents=True, exist_ok=True)
        build_cmd = [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist_dir)]
        logs.append(f"$ {' '.join(build_cmd)}")
        try:
            res_build = _run_subproc(build_cmd, target, env, 120)
        except subprocess.TimeoutExpired:
            logs.append("[ERROR] Wheel build timed out after 120s.")
            return {"ok": True, "passed": False, "log": "\n".join(logs), "wheel_name": "", "wheel_size": 0, "readiness": info}
        if res_build.stdout.strip():
            logs.append(res_build.stdout.strip())
        if res_build.stderr.strip():
            logs.append(res_build.stderr.strip())
        if res_build.returncode != 0:
            if "No module named build" in (res_build.stderr or ""):
                logs.append("[HINT] Install the build frontend first: python -m pip install build")
            return {"ok": True, "passed": False, "log": "\n".join(logs), "wheel_name": "", "wheel_size": 0, "readiness": info}
        wheels = sorted(dist_dir.glob("*.whl"))
        if not wheels:
            logs.append("[ERROR] Build succeeded but no .whl file was produced.")
            return {"ok": True, "passed": False, "log": "\n".join(logs), "wheel_name": "", "wheel_size": 0, "readiness": info}
        whl = wheels[-1]
        wheel_name = whl.name
        wheel_size = whl.stat().st_size
        logs.append(f"[OK] Built {wheel_name} ({wheel_size:,} bytes)")
        passed = _run_venv_smoke_install(tmp_path, whl, pkg, env, logs)

    if passed:
        _update_repo_state(target, {"wheel_verified": True, "last_wheel": wheel_name}, root_dir=root_dir)
    readiness = inspect_pypi_readiness(
        target,
        package_name=pkg,
        environment_name=environment_name,
        enable_testpypi=enable_testpypi,
        owner_repo=owner_repo,
        root_dir=root_dir,
    )
    return {
        "ok": True,
        "passed": passed,
        "log": "\n".join(logs),
        "wheel_name": wheel_name,
        "wheel_size": wheel_size,
        "readiness": readiness,
    }


def set_pypi_oidc_confirmed(
    target_dir: str | Path,
    confirmed: bool,
    *,
    package_name: str = "",
    environment_name: str = "pypi",
    enable_testpypi: bool = False,
    owner_repo: str = "",
    root_dir: Path = ROOT_DIR,
) -> dict[str, Any]:
    target = _resolve_target_dir(target_dir)
    _update_repo_state(target, {"oidc_confirmed": bool(confirmed)}, root_dir=root_dir)
    readiness = inspect_pypi_readiness(
        target,
        package_name=package_name,
        environment_name=environment_name,
        enable_testpypi=enable_testpypi,
        owner_repo=owner_repo,
        root_dir=root_dir,
    )
    return {
        "ok": True,
        "confirmed": bool(confirmed),
        "readiness": readiness,
    }
