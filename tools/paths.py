"""Centralized path resolution for AzuWorkflows (PyPI & editable/repo safe).

Separates three distinct roots so installed packages never write into read-only
site-packages or treat site-packages as the user's target project:
  - PKG_ROOT:      read-only bundled package assets (HTML, CSS, JS, guides, templates)
  - USER_DATA_DIR: writable per-user state (managed repos, backups, global prefs)
  - WORK_ROOT:     target repository/project directory (cwd / nearest .git root)
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
PKG_ROOT = TOOLS_DIR.parent
SCRIPTS_DIR = PKG_ROOT / "scripts"


def _is_installed_package(root: Path = PKG_ROOT) -> bool:
    """Return True when running from an installed site-packages/dist-packages layout."""
    parts = {p.lower() for p in root.resolve().parts}
    if "site-packages" in parts or "dist-packages" in parts:
        return True
    return not (root / ".git").exists()


def get_user_data_dir() -> Path:
    """Return the cross-platform writable user data directory for AzuWorkflows.

    Override with ``AZU_HOME`` or ``AZU_WORKFLOWS_HOME`` environment variable.
    """
    override = (os.environ.get("AZU_HOME") or os.environ.get("AZU_WORKFLOWS_HOME") or "").strip()
    if override:
        return Path(override).expanduser().resolve()

    home = Path.home()
    if sys.platform == "win32":
        local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
        base = Path(local_app) if local_app else (home / "AppData" / "Local")
        return base / "azu-workflows"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "azu-workflows"
    xdg = (os.environ.get("XDG_DATA_HOME") or "").strip()
    base = Path(xdg).expanduser() if xdg else (home / ".local" / "share")
    return base / "azu-workflows"


def get_cache_dir(subdir: str = "") -> Path:
    """Return the cross-platform writable cache directory for AzuWorkflows."""
    azu_home = (os.environ.get("AZU_HOME") or os.environ.get("AZU_WORKFLOWS_HOME") or "").strip()
    if azu_home:
        base = Path(azu_home).expanduser().resolve() / "cache"
    elif sys.platform == "win32":
        local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
        base = (Path(local_app) if local_app else (Path.home() / "AppData" / "Local")) / "azu-workflows" / "cache"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches" / "azu-workflows"
    else:
        xdg = (os.environ.get("XDG_CACHE_HOME") or "").strip()
        base = (Path(xdg).expanduser() if xdg else (Path.home() / ".cache")) / "azu-workflows"

    clean = str(subdir or "").strip().strip("/\\")
    return (base / clean) if clean else base


def get_registry_path() -> Path:
    """Return the persistent managed-repositories registry JSON path."""
    return get_user_data_dir() / "managed_repos.json"


def get_backup_root(namespace: str = "init_workflow") -> Path:
    """Return the writable backup directory for a given tool namespace."""
    clean = str(namespace or "default").strip().strip("/\\") or "default"
    return get_user_data_dir() / "backups" / clean


def migrate_legacy_registry(
    legacy_path: Path | None = None,
    target_path: Path | None = None,
) -> bool:
    """Copy legacy tools/.managed_repos.json to USER_DATA_DIR once if target is absent."""
    src = legacy_path or (TOOLS_DIR / ".managed_repos.json")
    dst = target_path or get_registry_path()
    try:
        if dst.is_file() or not src.is_file():
            return False
        if src.resolve() == dst.resolve():
            return False
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return True
    except OSError:
        return False


def _find_git_root(start: Path | None = None) -> Path | None:
    """Walk upward from ``start`` (default cwd) to locate the nearest .git root."""
    cur = (start or Path.cwd()).expanduser().resolve()
    if cur.is_file():
        cur = cur.parent
    for cand in (cur, *cur.parents):
        if (cand / ".git").exists():
            return cand
    return None


def resolve_work_root(explicit: str | Path | None = None) -> Path:
    """Resolve the target project root (explicit path > nearest .git root > cwd).

    Never silently falls back to site-packages/dist-packages.
    """
    if explicit is not None and str(explicit).strip():
        return Path(explicit).expanduser().resolve()
    git_root = _find_git_root()
    if git_root is not None:
        return git_root
    return Path.cwd().resolve()


def resolve_module_name(rel_module: str) -> str:
    """Resolve 'tools.X' / 'scripts.Y' to 'azu_workflows.tools.X' when installed under azu_workflows."""
    clean = str(rel_module or "").strip()
    if not clean or clean.startswith("azu_workflows."):
        return clean
    if _is_installed_package() or importlib.util.find_spec(f"azu_workflows.{clean}") is not None:
        return f"azu_workflows.{clean}"
    return clean


def describe_paths() -> dict[str, str]:
    """Return a diagnostic dictionary of all resolved AzuWorkflows paths."""
    return {
        "pkg_root": str(PKG_ROOT),
        "tools_dir": str(TOOLS_DIR),
        "scripts_dir": str(SCRIPTS_DIR),
        "installed_package": str(_is_installed_package()),
        "user_data_dir": str(get_user_data_dir()),
        "cache_dir": str(get_cache_dir()),
        "registry_path": str(get_registry_path()),
        "backup_root": str(get_backup_root()),
        "work_root": str(resolve_work_root()),
    }
