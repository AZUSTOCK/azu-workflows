"""Build the wheel and smoke-test it in an isolated, read-only install prefix.

Verifies:
  1. Wheel top-level directories contain only `azu_workflows` and `*.dist-info`
     (zero `tools/` or `scripts/` namespace pollution in site-packages).
  2. Installing into a read-only (`0555`/`0444`) site-packages works cleanly.
  3. A user project with its own `tools/` and `scripts/` packages is NOT shadowed.
  4. `azu`, `azu-workflows`, all `azu <subcommand>` commands, and subprocess
     `-m azu_workflows.tools.*` all work from inside that colliding user project.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def _run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    kwargs.setdefault("timeout", 120)
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )


def _clean_build_artifacts(repo: Path) -> None:
    for stale in (repo / "build", *repo.glob("*.egg-info")):
        if stale.exists():
            shutil.rmtree(stale, ignore_errors=True)


def _chmod_tree(
    root: Path,
    *,
    dir_mode: int,
    file_mode: int,
    topdown: bool = True,
    ignore_errors: bool = False,
) -> None:
    if not root.exists():
        return

    def _apply(path: str, mode: int) -> None:
        if ignore_errors:
            try:
                os.chmod(path, mode)
            except OSError:
                pass
        else:
            os.chmod(path, mode)

    for cur, _dirs, files in os.walk(root, topdown=topdown):
        if topdown:
            _apply(cur, dir_mode)
        for fname in files:
            _apply(os.path.join(cur, fname), file_mode)
        if not topdown:
            _apply(cur, dir_mode)


def _find_prefix_subdir(
    prefix_dir: Path,
    names: tuple[str, ...],
    proc: subprocess.CompletedProcess[str],
) -> Path:
    candidates: list[Path] = []
    for name in names:
        candidates.extend(p for p in prefix_dir.rglob(name) if p.is_dir())
    if not candidates:
        label = "/".join(names)
        raise RuntimeError(
            f"No {label} directory found under {prefix_dir}.\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    candidates.sort(key=lambda p: (len(p.parts), p.as_posix()))
    return candidates[0]


def _install_wheel_to_prefix(whl: Path, prefix_dir: Path) -> tuple[Path, Path]:
    r = _run([
        sys.executable, "-m", "pip", "install",
        "--no-deps", "--ignore-installed", "--no-warn-script-location",
        "--prefix", str(prefix_dir), str(whl),
    ])
    if r.returncode != 0:
        raise RuntimeError(f"pip install --prefix failed:\n{r.stderr}")

    site_pkgs = _find_prefix_subdir(prefix_dir, ("site-packages", "dist-packages"), r)
    bin_dir = _find_prefix_subdir(prefix_dir, ("bin", "Scripts"), r)

    # Lock installed package read-only on POSIX
    if os.name != "nt":
        _chmod_tree(site_pkgs, dir_mode=0o555, file_mode=0o444, topdown=False)
    return site_pkgs, bin_dir


def verify_wheel_install(repo_root: Path) -> int:
    repo = repo_root.resolve()
    tmp_base = Path(tempfile.mkdtemp(prefix="azu_wheel_smoke_"))
    try:
        dist_dir = tmp_base / "dist"
        prefix_dir = tmp_base / "prefix"
        proj_dir = tmp_base / "user_proj"
        azu_home = tmp_base / "azu_home"
        for d in (dist_dir, prefix_dir, proj_dir, azu_home):
            d.mkdir(parents=True)

        _clean_build_artifacts(repo)

        wheel_cmd = [sys.executable, "-m", "pip", "wheel", "--no-deps"]
        if importlib.util.find_spec("setuptools") is not None and importlib.util.find_spec("packaging.licenses") is not None:
            wheel_cmd.append("--no-build-isolation")
        wheel_cmd.extend(["-w", str(dist_dir), str(repo)])
        r = _run(wheel_cmd)
        if r.returncode != 0:
            print(f"[FAIL] pip wheel failed:\n{r.stderr}", file=sys.stderr)
            return 1

        whl = next(dist_dir.glob("*.whl"), None)
        if whl is None:
            print(f"[FAIL] No wheel produced in {dist_dir}", file=sys.stderr)
            return 1
        with zipfile.ZipFile(whl) as zf:
            top_dirs = sorted({n.split("/")[0] for n in zf.namelist()})
        if len(top_dirs) != 2 or top_dirs[0] != "azu_workflows" or not top_dirs[1].endswith(".dist-info"):
            print(f"[FAIL] Unexpected wheel top-level dirs: {top_dirs}", file=sys.stderr)
            return 1
        print(f"[OK] Wheel top-level namespace clean: {top_dirs}")

        try:
            site_pkgs, bin_dir = _install_wheel_to_prefix(whl, prefix_dir)
        except RuntimeError as exc:
            print(f"[FAIL] {exc}", file=sys.stderr)
            return 1

        # Colliding user project with its own tools/ and scripts/
        r = _run(["git", "init", "-q"], cwd=proj_dir, timeout=30)
        if r.returncode != 0:
            print(f"[FAIL] git init failed:\n{r.stderr}", file=sys.stderr)
            return 1
        (proj_dir / "tools").mkdir()
        (proj_dir / "tools" / "__init__.py").write_text('OWNER = "USER_PROJECT"\n', encoding="utf-8")
        (proj_dir / "scripts").mkdir()
        (proj_dir / "scripts" / "__init__.py").write_text('OWNER = "USER_PROJECT"\n', encoding="utf-8")
        nested = proj_dir / "src" / "app"
        nested.mkdir(parents=True)

        env = os.environ.copy()
        env["PYTHONPATH"] = str(site_pkgs)
        env["AZU_HOME"] = str(azu_home)

        # 1) User project's own imports must not be shadowed
        r = _run(
            [sys.executable, "-c", "import tools, scripts; assert tools.OWNER == 'USER_PROJECT' and scripts.OWNER == 'USER_PROJECT'"],
            cwd=proj_dir,
            env=env,
        )
        if r.returncode != 0:
            print(f"[FAIL] Namespace collision detected:\n{r.stderr}", file=sys.stderr)
            return 1
        print("[OK] User project tools/ and scripts/ are not shadowed")

        # 2) CLI & subprocess module checks from nested dir inside colliding repo
        exe_ext = ".exe" if os.name == "nt" else ""
        azu_bin = str(bin_dir / f"azu{exe_ext}")
        azu_wf_bin = str(bin_dir / f"azu-workflows{exe_ext}")
        checks = [
            [azu_bin, "--version"],
            [azu_wf_bin, "--version"],
            [sys.executable, "-m", "azu_workflows", "--version"],
            [azu_bin, "paths", "--json"],
            [azu_bin, "git", "--json"],
            [azu_bin, "hub", "--help"],
            [azu_bin, "init", "--help"],
            [azu_bin, "docs", "--help"],
            [azu_bin, "changelog", "--help"],
            [azu_bin, "tool", "--help"],
            [sys.executable, "-m", "azu_workflows.tools.project_hub", "--help"],
            [sys.executable, "-m", "azu_workflows.tools.init_workflow", "--help"],
        ]
        for cmd in checks:
            r = _run(cmd, cwd=nested, env=env, timeout=20)
            if r.returncode != 0:
                print(f"[FAIL] Command failed: {cmd}\n{r.stderr}", file=sys.stderr)
                return 1
            if "paths" in cmd:
                info = json.loads(r.stdout)
                if Path(info["work_root"]).resolve() != proj_dir.resolve():
                    print(f"[FAIL] Unexpected work_root: {info['work_root']} != {proj_dir}", file=sys.stderr)
                    return 1
        # 3) Verify PyPI wizard state writes into AZU_HOME (not read-only site-packages)
        r = _run(
            [
                sys.executable,
                "-c",
                (
                    "import pathlib; "
                    "from azu_workflows.tools import pypi_wizard; "
                    "res = pypi_wizard.set_pypi_oidc_confirmed(pathlib.Path.cwd(), True); "
                    "assert res.get('ok') and res.get('confirmed'); "
                    "rd = pypi_wizard.inspect_pypi_readiness(pathlib.Path.cwd()); "
                    "assert rd['steps']['oidc']['done']"
                ),
            ],
            cwd=proj_dir,
            env=env,
            timeout=20,
        )
        if r.returncode != 0:
            print(f"[FAIL] Read-only pypi_wizard state persistence failed:\n{r.stderr}", file=sys.stderr)
            return 1
        if not (azu_home / "pypi_wizard_state.json").is_file():
            print(f"[FAIL] Expected state file in AZU_HOME: {azu_home / 'pypi_wizard_state.json'}", file=sys.stderr)
            return 1
        print(f"[OK] All {len(checks)} read-only CLI, module & AZU_HOME state checks passed")
        return 0
    finally:
        _clean_build_artifacts(repo)
        _chmod_tree(tmp_base, dir_mode=0o755, file_mode=0o644, topdown=True, ignore_errors=True)
        shutil.rmtree(tmp_base, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    repo = Path(argv[0]).resolve() if argv else Path(__file__).resolve().parent.parent
    return verify_wheel_install(repo)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
