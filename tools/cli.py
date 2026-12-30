"""Unified CLI entry point for AzuWorkflows (`azu`).

Usage:
    azu                     Launch Universal Project Hub for the current repo
    azu hub [args...]       Launch Universal Project Hub
    azu init [args...]      Launch Workflow Setup Wizard / non-interactive CLI
    azu git [args...]       Launch Git Workbench (or `--check` / `--json`)
    azu docs [args...]      Launch Repo Docs Studio (README & LICENSE)
    azu changelog [args...] Import Keep-a-Changelog (CHANGELOG.md) into logs/
    azu tool [args...]      Register, list, or remove tools and tasks in hub_config.json
    azu paths [--json]      Print resolved package, user-data, and work-root paths
    azu help [command]      Show help for `azu` or a specific subcommand
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import TextIO

_TOOLS_DIR = Path(__file__).resolve().parent
_PKG_ROOT = _TOOLS_DIR.parent
for _p in (str(_PKG_ROOT), str(_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from azu_workflows import get_version  # noqa: E402
try:
    from . import paths as _paths  # noqa: E402
except ImportError:
    from tools import paths as _paths  # noqa: E402

_SUBCOMMANDS: dict[str, tuple[str, str]] = {
    "hub": ("tools.project_hub", "Launch Universal Project Hub for the current project"),
    "init": ("tools.init_workflow", "Launch GitHub Actions Workflow Setup Wizard"),
    "git": ("tools.git_workbench", "Launch Git Workbench (branches, stash, history, undo)"),
    "docs": ("tools.repo_docs_studio", "Launch Repo Docs Studio (README & LICENSE)"),
    "changelog": ("scripts.import_changelog", "Import CHANGELOG.md into AzuWorkflows logs/"),
    "tool": ("tools.tool_cli", "Register, list, or remove project tools and CLI tasks in hub_config.json"),
}


def _import_subcommand(mod_name: str):
    resolved = _paths.resolve_module_name(mod_name)
    try:
        return importlib.import_module(resolved)
    except ModuleNotFoundError as exc:
        missing = str(getattr(exc, "name", "") or "")
        if resolved != mod_name and (missing == resolved or resolved.startswith(f"{missing}.")):
            return importlib.import_module(mod_name)
        raise


def _invoke_subcommand(prog: str, mod_name: str, rest: list[str]) -> int:
    import argparse

    mod = _import_subcommand(mod_name)
    old_argv0 = sys.argv[0] if sys.argv else ""
    if sys.argv:
        sys.argv[0] = prog
    orig_init = argparse.ArgumentParser.__init__

    def _patched_init(self, *args, **kwargs):
        if not args and kwargs.get("prog") is None:
            kwargs["prog"] = prog
        elif args and args[0] is None:
            args = (prog, *args[1:])
        return orig_init(self, *args, **kwargs)

    argparse.ArgumentParser.__init__ = _patched_init  # type: ignore[method-assign]
    try:
        return int(mod.main(rest) or 0)
    finally:
        argparse.ArgumentParser.__init__ = orig_init  # type: ignore[method-assign]
        if sys.argv:
            sys.argv[0] = old_argv0


def _print_help(stream: TextIO | None = None) -> None:
    out = sys.stdout if stream is None else stream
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
        "  help        Show help for azu or a specific subcommand",
        "",
        "Options:",
        "  -h, --help     Show this help message and exit",
        "  -V, --version  Show version and exit",
        "",
        "Run 'azu <command> --help' (or 'azu help <command>') for subcommand options.",
    ])
    print("\n".join(lines), file=out)


def _print_paths_help(stream: TextIO | None = None) -> None:
    out = sys.stdout if stream is None else stream
    print("\n".join([
        "Usage:",
        "  azu paths [--json]",
        "",
        "Print resolved package, user-data (AZU_HOME), cache, registry, backup, and work-root paths.",
        "",
        "Options:",
        "  --json      Output paths as formatted JSON",
        "  -h, --help  Show this help message and exit",
    ]), file=out)


def _run_paths(rest: list[str]) -> int:
    if any(flag in ("-h", "--help") for flag in rest):
        _print_paths_help()
        return 0
    unknown = [arg for arg in rest if arg != "--json"]
    if unknown:
        print(f"[ERROR] Unknown option for 'azu paths': {' '.join(unknown)}\n", file=sys.stderr)
        _print_paths_help(sys.stderr)
        return 2
    info = _paths.describe_paths()
    if "--json" in rest:
        try:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        except UnicodeEncodeError:
            print(json.dumps(info, ensure_ascii=True, indent=2))
    else:
        for k, v in info.items():
            print(f"{k}: {v}")
    return 0


def _run_help(rest: list[str]) -> int:
    if not rest:
        _print_help()
        return 0
    target = rest[0]
    if target == "paths":
        _print_paths_help()
        return 0
    if target in _SUBCOMMANDS:
        mod_name, _ = _SUBCOMMANDS[target]
        return _invoke_subcommand(f"azu {target}", mod_name, ["--help"])
    print(f"[ERROR] Unknown command: {target}\n", file=sys.stderr)
    _print_help(sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    try:
        if args and args[0] in ("-h", "--help"):
            _print_help()
            return 0
        if args and args[0] in ("-V", "--version"):
            print(f"azu-workflows {get_version()}")
            return 0

        if not args or args[0].startswith("-"):
            return _invoke_subcommand("azu", "tools.project_hub", args)

        cmd, rest = args[0], args[1:]
        if cmd == "help":
            return _run_help(rest)
        if cmd == "paths":
            return _run_paths(rest)

        if cmd in _SUBCOMMANDS:
            mod_name, _ = _SUBCOMMANDS[cmd]
            return _invoke_subcommand(f"azu {cmd}", mod_name, rest)

        print(f"[ERROR] Unknown command: {cmd}\n", file=sys.stderr)
        _print_help(sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
