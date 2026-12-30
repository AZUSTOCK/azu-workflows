#!/usr/bin/env python3
"""Generate a root CHANGELOG.md by aggregating all non-hidden entries under logs/."""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import log_utils  # noqa: E402

_HEADING_RE = re.compile(r"^(#{1,5})\s+(.*)$")


def _demote_markdown_body(markdown: str) -> list[str]:
    """Demote headings inside an individual release update.md so they nest under ## [ver]."""
    out: list[str] = []
    fence = ""
    lines = markdown.replace("\r\n", "\n").splitlines()
    for idx, line in enumerate(lines):
        fence, is_fence = log_utils._advance_fence(line, fence)
        if is_fence or fence:
            out.append(line)
            continue
        m = _HEADING_RE.match(line)
        if m:
            hashes, text = m.group(1), m.group(2).strip()
            # Skip redundant top-level version title if it is just an H1 summary header on line 0
            if len(hashes) == 1 and idx == 0:
                out.append(f"**{text}**")
                continue
            level = min(6, len(hashes) + 1)
            out.append(f"{'#' * level} {text}")
            continue
        out.append(line)
    # Trim leading/trailing blank lines
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def collect_visible_entries(logs_dir: Path) -> list[dict]:
    """Return all non-hidden log entries sorted newest-first."""
    raw = log_utils._iter_tracked_log_entries(logs_dir)
    visible: list[dict] = []
    for ver_tuple, version, folder_path, detail_path, detail in raw:
        if detail.get("hidden") is True:
            continue
        entry = log_utils._build_log_entry(version, folder_path, detail_path, detail)
        entry["version"] = str(detail.get("version") or folder_path.name or version).strip()
        entry["detail"] = detail
        entry["_ver_tuple"] = ver_tuple
        visible.append(entry)
    visible.sort(key=lambda e: (e["_ver_tuple"], e["version"]), reverse=True)
    return visible


def render_changelog_markdown(
    logs_dir: Path,
    *,
    title: str = "Changelog",
    intro: str = "All notable changes to this project are documented in this file, generated from `logs/`.",
) -> tuple[str, int]:
    """Render a Keep-a-Changelog style Markdown document from logs/."""
    entries = collect_visible_entries(logs_dir)
    lines: list[str] = [f"# {title.strip() or 'Changelog'}", ""]
    if intro.strip():
        lines.extend([intro.strip(), ""])
    if not entries:
        lines.append("_No released entries found._")
        return "\n".join(lines).rstrip() + "\n", 0

    for entry in entries:
        ver = str(entry.get("version") or "").strip()
        detail = entry.get("detail") or {}
        date_str = str(detail.get("date") or detail.get("release_date") or "").strip()
        header = f"## [{ver}] - {date_str}" if date_str else f"## [{ver}]"
        lines.append(header)
        lines.append("")

        body_md = str(entry.get("body") or "")
        demoted = _demote_markdown_body(body_md)
        if demoted:
            lines.extend(demoted)
            lines.append("")
        else:
            summary = str(detail.get("summary") or detail.get("description") or "").strip()
            if summary:
                lines.extend([summary, ""])

    return "\n".join(lines).rstrip() + "\n", len(entries)


def _resolve_logs_dir(root: Path, logs_dir: str) -> Path:
    """Resolve logs directory, falling back from default 'logs' to singular 'log' if present."""
    ldir = Path(logs_dir)
    if not ldir.is_absolute():
        ldir = root / ldir
    if logs_dir == "logs" and not ldir.is_dir() and (root / "log").is_dir():
        return root / "log"
    return ldir


def write_changelog(
    project_root: Path,
    *,
    logs_dir: str = "logs",
    output: str = "CHANGELOG.md",
    title: str = "Changelog",
    check: bool = False,
) -> dict:
    """Build and optionally write CHANGELOG.md for project_root."""
    root = project_root.expanduser().resolve()
    ldir = _resolve_logs_dir(root, logs_dir)
    out_path = Path(output)
    if not out_path.is_absolute():
        out_path = root / out_path

    rendered, count = render_changelog_markdown(ldir, title=title)
    existing = out_path.read_text(encoding="utf-8") if out_path.is_file() else ""
    changed = existing != rendered
    if not check and changed:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8", newline="\n")
    return {
        "ok": True,
        "output": str(out_path),
        "rel_output": out_path.relative_to(root).as_posix() if root in out_path.parents or out_path.parent == root else str(out_path),
        "entries": count,
        "changed": changed,
        "written": (not check and changed),
        "markdown": rendered,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aggregate logs/ into a root CHANGELOG.md.")
    parser.add_argument("target", nargs="?", default=".", help="Project root directory (default: .)")
    parser.add_argument("--logs-dir", default="logs", help="Relative or absolute logs directory (default: logs)")
    parser.add_argument("--output", default="CHANGELOG.md", help="Output Markdown path (default: CHANGELOG.md)")
    parser.add_argument("--title", default="Changelog", help="Top-level heading title (default: Changelog)")
    parser.add_argument("--stdout", action="store_true", help="Print rendered Markdown to stdout without writing")
    parser.add_argument("--check", action="store_true", help="Exit 1 if output file is missing or out of date")
    args = parser.parse_args(argv)

    root = Path(args.target).expanduser().resolve()
    if not root.is_dir():
        print(f"[ERROR] Target directory not found: {root}", file=sys.stderr)
        return 1

    ldir = _resolve_logs_dir(root, args.logs_dir)
    if not ldir.is_dir():
        print(f"[ERROR] Logs directory not found: {ldir}", file=sys.stderr)
        return 1

    if args.stdout:
        rendered, _ = render_changelog_markdown(ldir, title=args.title)
        sys.stdout.write(rendered)
        return 0

    env_mode = os.environ.get("AZU_BUILD_CHANGELOG_MODE", "").strip().lower()
    check_mode = args.check or (env_mode == "check")
    res = write_changelog(root, logs_dir=str(ldir), output=args.output, title=args.title, check=check_mode)
    rel_logs = ldir.relative_to(root).as_posix() if root in ldir.parents or ldir.parent == root else str(ldir)
    if check_mode:
        if res["changed"]:
            print(f"[OUT OF DATE] {res['rel_output']} differs from {rel_logs}/ ({res['entries']} entries).")
            return 1
        print(f"[OK] {res['rel_output']} is up to date ({res['entries']} entries).")
        return 0
    action = "Updated" if res["written"] else "Already up to date"
    print(f"[OK] {action}: {res['rel_output']} ({res['entries']} entries).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
