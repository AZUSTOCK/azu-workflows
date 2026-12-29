#!/usr/bin/env python3
"""Run local CI dry-run checks (text_inspector, repo_guard, and detected test suite)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

WF_ROOT = Path(__file__).resolve().parents[1]


def _run_step(title: str, cmd: list[str], cwd: Path, *, env: dict[str, str] | None = None) -> int:
    print(f"\n=== [CI] {title} ===", flush=True)
    print(f"$ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, check=False, timeout=600)
    status = "PASS" if proc.returncode == 0 else f"FAIL (exit {proc.returncode})"
    print(f"--- {title}: {status} ---", flush=True)
    return proc.returncode


def detect_test_command(repo_root: Path) -> tuple[str, list[str]] | None:
    """Detect the primary local test runner for a repository."""
    if (repo_root / "tools" / "tests" / "run_tests.py").is_file():
        return ("Project test suite (tools.tests.run_tests)", [sys.executable, "-m", "tools.tests.run_tests", "--output", "table", "-q"])
    if (repo_root / "tests").is_dir():
        return ("Python unittest (tests/)", [sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    pkg = repo_root / "package.json"
    if pkg.is_file() and shutil.which("npm"):
        try:
            data = json.loads(pkg.read_text(encoding="utf-8-sig"))
            test_sc = str((data.get("scripts") or {}).get("test") or "").strip()
            if test_sc and "no test specified" not in test_sc:
                return ("Node.js tests (npm test)", ["npm", "test"])
        except (OSError, ValueError):
            pass
    return None


def run_local_ci(repo_root: Path) -> int:
    root = repo_root.expanduser().resolve()
    if not root.is_dir():
        print(f"[ERROR] Target repository not found: {root}", flush=True)
        return 1

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["AZU_WORKFLOWS_DIR"] = str(WF_ROOT)

    steps: list[tuple[str, list[str]]] = []
    ti = WF_ROOT / "tools" / "text_inspector.py"
    if ti.is_file():
        steps.append(("Text & Encoding Inspector", [sys.executable, str(ti), "."]))
    rg = WF_ROOT / "tools" / "repo_guard.py"
    if rg.is_file():
        steps.append(("Repository Guard", [sys.executable, str(rg), "."]))
    test_step = detect_test_command(root)
    if test_step:
        steps.append(test_step)

    failed = 0
    for title, cmd in steps:
        if _run_step(title, cmd, root, env=env) != 0:
            failed += 1

    print("\n" + ("=" * 48), flush=True)
    if failed:
        print(f"[LOCAL CI FAILED] {failed}/{len(steps)} step(s) failed.", flush=True)
        return 1
    print(f"[LOCAL CI PASSED] All {len(steps)} step(s) passed.", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run local CI dry-run checks (text_inspector, repo_guard, and detected test suite)."
    )
    parser.add_argument("target", nargs="?", default=None, help="Target repository directory (default: current directory)")
    ns = parser.parse_args(argv)
    target = Path(ns.target) if ns.target else Path.cwd()
    return run_local_ci(target)


if __name__ == "__main__":
    raise SystemExit(main())
