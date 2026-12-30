"""CLI for registering, listing, and removing project tools and CLI tasks in hub_config.json.

Usage:
    azu tool add <id> <script_or_module> [--name ...] [--port 8780] [--tag Tool] [--force] [--dry-run]
    azu tool add <id> --task --cmd "scripts/run.py ." [--name ...] [--vls-expose] [--force] [--dry-run]
    azu tool list [--root <dir>] [--json]
    azu tool remove <id> [--root <dir>] [--tool | --task] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
_PKG_ROOT = _TOOLS_DIR.parent
for _p in (str(_PKG_ROOT), str(_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from . import paths as _paths  # noqa: E402
    from . import tool_scaffolder as _scaffolder  # noqa: E402
except ImportError:
    from tools import paths as _paths  # noqa: E402
    from tools import tool_scaffolder as _scaffolder  # noqa: E402


def _normalize_rel_path(root: Path, raw_path: str) -> str:
    p = Path(raw_path)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return p.as_posix()
    rel = raw_path.replace("\\", "/").strip()
    while rel.startswith("./"):
        rel = rel[2:]
    return rel


def _default_display_name(entry_id: str, explicit_name: str) -> str:
    return (explicit_name or entry_id.replace("_", " ").replace("-", " ").title()).strip()


def _split_cmd_string(raw_cmd: str, *, is_windows: bool | None = None) -> list[str]:
    win = (os.name == "nt") if is_windows is None else is_windows
    if not win:
        return shlex.split(raw_cmd, posix=True)
    parts = shlex.split(raw_cmd, posix=False)
    cleaned: list[str] = []
    for p in parts:
        if len(p) >= 2 and p[0] == p[-1] and p[0] in ('"', "'"):
            cleaned.append(p[1:-1])
        else:
            cleaned.append(p)
    return cleaned


def _safe_print_text(text: str, *, end: str = "\n") -> None:
    try:
        print(text, end=end)
    except UnicodeEncodeError:
        print(text.encode("ascii", "backslashreplace").decode("ascii"), end=end)


def _safe_print_json(data: dict) -> None:
    try:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(data, ensure_ascii=True, indent=2))


def _build_tool_entry(args: argparse.Namespace, root: Path) -> dict:
    clean_id = args.entry_id.strip()
    display_name = _default_display_name(clean_id, args.name)
    entry: dict = {
        "id": clean_id,
        "name": display_name,
        "tag": (args.tag or "Tool").strip(),
        "desc": (args.desc or f"{display_name} local interactive tool").strip(),
    }
    if args.category:
        entry["category"] = args.category.strip()

    script_val = (args.script or "").strip()
    module_val = (args.module or "").strip()
    url_val = (args.url or "").strip()
    pos_target = (args.target or "").strip()

    if not any((script_val, module_val, url_val)) and pos_target:
        if pos_target.startswith(("http://", "https://")):
            url_val = pos_target
        elif pos_target.endswith(".py"):
            script_val = pos_target
        elif pos_target.startswith("/"):
            url_val = pos_target
        elif "/" in pos_target or "\\" in pos_target:
            script_val = pos_target
        else:
            module_val = pos_target

    if not any((script_val, module_val, url_val)):
        raise ValueError("Specify a script path, Python module, or URL (positional target, --script, --module, or --url).")

    if url_val:
        entry["url"] = url_val
    else:
        entry["mode"] = "subprocess"
        port = 8780 if args.port is None else int(args.port)
        if not (1 <= port <= 65535):
            raise ValueError(f"Invalid port {port}: must be between 1 and 65535.")
        entry["port"] = port
        if script_val:
            rel_script = _normalize_rel_path(root, script_val)
            entry["script"] = rel_script
            entry["paths"] = [rel_script]
        else:
            entry["module"] = module_val
            entry["paths"] = [module_val.replace(".", "/") + ".py"]
    return entry


def _build_task_entry(args: argparse.Namespace) -> dict:
    clean_id = args.entry_id.strip()
    display_name = _default_display_name(clean_id, args.name)
    raw_cmd = (args.cmd or args.target or "").strip()
    if not raw_cmd:
        raise ValueError("Task registration requires --cmd (or a positional command string).")
    cmd_parts = _split_cmd_string(raw_cmd)
    if not cmd_parts:
        raise ValueError("Task command cannot be empty.")
    entry: dict = {
        "id": clean_id,
        "name": display_name,
        "desc": (args.desc or f"Run {display_name}").strip(),
        "cmd": cmd_parts,
    }
    if args.vls_expose:
        entry["vls_expose"] = True
    return entry


def _cmd_add(args: argparse.Namespace, root: Path) -> int:
    try:
        kind = "task" if args.task else "tool"
        entry = _build_task_entry(args) if args.task else _build_tool_entry(args, root)
        res = _scaffolder.upsert_hub_entry(
            root,
            kind=kind,
            entry=entry,
            create_if_missing=True,
            overwrite=bool(args.force),
            dry_run=bool(args.dry_run),
        )
    except (ValueError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"[DRY-RUN] Would {res['action']} {kind} '{res['id']}' in {res['config_path']}")
        _safe_print_text(res["content"], end="")
        return 0

    verb = "Updated" if res["action"] == "updated" else "Registered"
    suffix = " (created hub_config.json)" if res.get("created_config") else ""
    print(f"[OK] {verb} {kind} '{res['id']}' in {res['config_path']}{suffix}")
    if res.get("backup_dir"):
        print(f"  [BACKUP] {res['backup_dir']}")
    if args.track and not args.task:
        try:
            _scaffolder.register_tool_tracking(root, res["id"], entry["name"])
            print(f"  [TRACKED] Added '{res['id']}' to version tracking config")
        except Exception as exc:
            print(f"  [WARN] Version tracking skipped: {exc}", file=sys.stderr)
    return 0


def _cmd_list(args: argparse.Namespace, root: Path) -> int:
    try:
        info = _scaffolder.list_hub_entries(root)
    except (ValueError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    if args.json:
        _safe_print_json(info)
        return 0
    if not info["exists"]:
        print(f"[INFO] No hub_config.json found in {root} (expected {info['config_path']}).")
        return 0
    print(f"Config: {info['config_path']}")
    tools = info["tools"]
    tasks = info["tasks"]
    print(f"Tools ({len(tools)}):")
    if tools:
        for t in tools:
            target = t.get("script") or t.get("module") or t.get("url") or ""
            print(f"  - {t.get('id', '?')}: {t.get('name', '')} [{target}]")
    else:
        print("  (none)")
    print(f"Tasks ({len(tasks)}):")
    if tasks:
        for tk in tasks:
            cmd_str = " ".join(str(x) for x in (tk.get("cmd") or []))
            print(f"  - {tk.get('id', '?')}: {tk.get('name', '')} [{cmd_str}]")
    else:
        print("  (none)")
    return 0


def _cmd_remove(args: argparse.Namespace, root: Path) -> int:
    kind = "tool" if args.tool else ("task" if args.task else None)
    try:
        res = _scaffolder.remove_hub_entry(root, args.entry_id.strip(), kind=kind, dry_run=bool(args.dry_run))
    except (FileNotFoundError, KeyError, ValueError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"[DRY-RUN] Would remove {res['kind']} '{res['id']}' from {res['config_path']}")
        _safe_print_text(res["content"], end="")
        return 0

    print(f"[OK] Removed {res['kind']} '{res['id']}' from {res['config_path']}")
    if res.get("backup_dir"):
        print(f"  [BACKUP] {res['backup_dir']}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    default_root = _paths.resolve_work_root()
    ap = argparse.ArgumentParser(
        description="Register, list, or remove custom tools and CLI tasks in hub_config.json."
    )
    sub = ap.add_subparsers(dest="subcommand", metavar="<subcommand>")

    p_add = sub.add_parser("add", help="Register a custom tool or CLI task in hub_config.json")
    p_add.add_argument("entry_id", metavar="id", help="Unique identifier (e.g. my_tool)")
    p_add.add_argument("target", nargs="?", default="", help="Script path (.py), Python module, URL, or task command")
    p_add.add_argument("--root", type=Path, default=default_root, help="Target project root directory")
    p_add.add_argument("--task", action="store_true", help="Register as a CLI task under tasks[] instead of tools[]")
    p_add.add_argument("--name", default="", help="Display name (defaults to Title Case of id)")
    p_add.add_argument("--desc", default="", help="Short description")
    p_add.add_argument("--tag", default="Tool", help="Short category tag for tools (default: Tool)")
    p_add.add_argument("--category", default="", help="Optional category key for tools")
    p_add.add_argument("--port", type=int, default=8780, help="Default local port for subprocess tools (default: 8780)")
    p_add.add_argument("--script", default="", help="Explicit script path for subprocess tool")
    p_add.add_argument("--module", default="", help="Explicit Python module for subprocess tool")
    p_add.add_argument("--url", default="", help="Explicit URL path for mounted/external tool")
    p_add.add_argument("--cmd", default="", help="Command string for --task (split with shell quoting)")
    p_add.add_argument("--vls-expose", action="store_true", help="Expose task as a build action in Version Log Studio")
    p_add.add_argument("--track", action="store_true", help="Also register tool in version tracking config")
    p_add.add_argument("--force", action="store_true", help="Overwrite an existing entry with the same id")
    p_add.add_argument("--dry-run", action="store_true", help="Preview resulting hub_config.json without writing")
    p_add.set_defaults(func=_cmd_add)

    p_list = sub.add_parser("list", help="List registered tools and tasks from hub_config.json")
    p_list.add_argument("--root", type=Path, default=default_root, help="Target project root directory")
    p_list.add_argument("--json", action="store_true", help="Output as formatted JSON")
    p_list.set_defaults(func=_cmd_list)

    p_rm = sub.add_parser("remove", help="Remove a registered tool or task by id")
    p_rm.add_argument("entry_id", metavar="id", help="Entry id to remove")
    p_rm.add_argument("--root", type=Path, default=default_root, help="Target project root directory")
    grp = p_rm.add_mutually_exclusive_group()
    grp.add_argument("--tool", action="store_true", help="Remove only from tools[]")
    grp.add_argument("--task", action="store_true", help="Remove only from tasks[]")
    p_rm.add_argument("--dry-run", action="store_true", help="Preview resulting hub_config.json without writing")
    p_rm.set_defaults(func=_cmd_remove)

    return ap


def main(argv: list[str] | None = None) -> int:
    ap = _build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "subcommand", None):
        ap.print_help()
        return 0
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"[ERROR] Target directory not found: {root}", file=sys.stderr)
        return 1
    return int(args.func(args, root))


if __name__ == "__main__":
    raise SystemExit(main())
