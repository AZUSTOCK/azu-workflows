"""Unified CLI entry point for AzuWorkflows (`azu`).

Usage:
    azu                     Launch Universal Project Hub for the current repo
    azu hub [args...]       Launch Universal Project Hub
    azu init [args...]      Launch Workflow Setup Wizard / non-interactive CLI
    azu git [args...]       Launch Git Workbench (or `--check` / `--json`)
    azu docs [args...]      Launch Repo Docs Studio (README & LICENSE)
    azu changelog [args...] Import Keep-a-Changelog (CHANGELOG.md) into logs/
    azu paths               Print resolved package, user-data, and work-root paths
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
_PKG_ROOT = _TOOLS_DIR.parent
for _p in (str(_PKG_ROOT), str(_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from azu_workflows import get_version  # noqa: E402
import paths as _paths  # noqa: E402

_SUBCOMMANDS: dict[str, tuple[str, str]] = {
    "hub": ("tools.project_hub", "Launch Universal Project Hub for the current project"),
    "init": ("tools.init_workflow", "Launch GitHub Actions Workflow Setup Wizard"),
    "git": ("tools.git_workbench", "Launch Git Workbench (branches, stash, history, undo)"),
    "docs": ("tools.repo_docs_studio", "Launch Repo Docs Studio (README & LICENSE)"),
    "changelog": ("scripts.import_changelog", "Import CHANGELOG.md into AzuWorkflows logs/"),
}


def _print_help() -> None:
    lines = [
        f"azu-workflows {get_version()}",
        "",
        "Usage:",
        "  azu [command] [options]",
        "",
        "Commands:",
        "  (default)   Launch Universal Project Hub for the current repository",
    ]
    for name, (_, desc) in _SUBCOMMANDS.items():
        lines.append(f"  {name:<11} {desc}")
    lines.extend([
        "  paths       Print resolved package, user-data, and work-root paths",
        "",
        "Options:",
        "  -h, --help     Show this help message and exit",
        "  -V, --version  Show version and exit",
    ])
    print("\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if args and args[0] in ("-h", "--help"):
        _print_help()
        return 0
    if args and args[0] in ("-V", "--version"):
        print(f"azu-workflows {get_version()}")
        return 0

    if not args or args[0].startswith("-"):
        mod = importlib.import_module(_paths.resolve_module_name("tools.project_hub"))
        return int(mod.main(args) or 0)

    cmd, rest = args[0], args[1:]
    if cmd == "paths":
        info = _paths.describe_paths()
        if "--json" in rest:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            for k, v in info.items():
                print(f"{k}: {v}")
        return 0

    if cmd in _SUBCOMMANDS:
        mod_name, _ = _SUBCOMMANDS[cmd]
        mod = importlib.import_module(_paths.resolve_module_name(mod_name))
        return int(mod.main(rest) or 0)

    print(f"[ERROR] Unknown command: {cmd}\n", file=sys.stderr)
    _print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
