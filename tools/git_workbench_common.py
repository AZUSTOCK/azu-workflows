"""Shared delegation helpers for git_workbench_* submodules.

Centralizes repo resolution, git/gh invocation, and safe relative path checks
without introducing circular imports with `tools.git_workbench`.
"""
from __future__ import annotations

from pathlib import Path

from tools import tool_runtime


def resolve_repo(target_dir: str | Path) -> tuple[Path | None, str]:
    return tool_runtime.resolve_git_repo(target_dir)


def run_git(
    root: Path,
    args: list[str],
    *,
    timeout: int = 30,
    env_extra: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    from tools import git_workbench as _gw
    return _gw._run_git(root, args, timeout=timeout, env_extra=env_extra)


def run_gh(
    root: Path,
    args: list[str],
    *,
    timeout: int = 20,
) -> tuple[int, str, str]:
    from tools import git_workbench as _gw
    return _gw._run_gh(root, args, timeout=timeout)


def safe_rel(root: Path, rel_path: str) -> tuple[str, Path | None, str]:
    from tools import git_workbench as _gw
    return _gw._safe_rel_path(root, rel_path)


def safe_rel_str(root: Path, rel_path: str) -> tuple[str | None, str]:
    rel, _, err = safe_rel(root, rel_path)
    return (rel or None), err


def safe_rel_full(root: Path, rel_path: str) -> tuple[Path | None, str]:
    _, full, err = safe_rel(root, rel_path)
    return full, err
