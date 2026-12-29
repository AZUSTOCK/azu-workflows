"""AzuWorkflows top-level namespace package.

Maps the repository's `tools/` and `scripts/` directories under `azu_workflows.*`
in PyPI wheels so installing `azu-workflows` never pollutes `site-packages` with
generic top-level `tools` or `scripts` packages.
"""

from __future__ import annotations

import importlib.metadata
import re
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent


def get_version() -> str:
    """Resolve installed package version, falling back to pyproject.toml in repo mode."""
    try:
        return importlib.metadata.version("azu-workflows")
    except importlib.metadata.PackageNotFoundError:
        pass
    pyproject = PKG_ROOT.parent / "pyproject.toml"
    if pyproject.is_file():
        m = re.search(
            r'(?m)^version\s*=\s*"([^"]+)"',
            pyproject.read_text(encoding="utf-8", errors="ignore"),
        )
        if m:
            return m.group(1)
    return "0.0.0-dev"


__version__ = get_version()
__all__ = ["PKG_ROOT", "__version__", "get_version"]
