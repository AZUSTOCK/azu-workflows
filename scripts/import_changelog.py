"""Import a standard Keep-a-Changelog (CHANGELOG.md) into AzuWorkflows logs/ entries."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.log_utils import _advance_fence, _clean_atx_text  # noqa: E402

# Matches:
#   ## [1.2.3] - 2026-01-15
#   ## [v1.2.3] - 2026-01-15
#   ## v1.2.3 (2026-01-15)
#   ## [1.2.3-beta.1] - 2026-01-15 [YANKED]
#   ## [Unreleased]
_RELEASE_H2_RE = re.compile(
    r"^##[ \t]+(?:\[([^\]]+)\]|([^\s(\[]+))"
    r"(?:[ \t]*[-–—][ \t]*(\d{4}-\d{2}-\d{2})|[ \t]*\((\d{4}-\d{2}-\d{2})\))?"
    r"(.*)$"
)
_H3_RE = re.compile(r"^###[ \t]+(.+?)\s*$")
_SEMVER_CORE_RE = re.compile(
    r"^[vVuU]?(\d+\.\d+(?:\.\d+){0,2})(-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)

_KEEP_A_CHANGELOG_MAP: dict[str, str] = {
    "added": "Add",
    "add": "Add",
    "changed": "Change / Update",
    "change": "Change / Update",
    "updated": "Change / Update",
    "update": "Change / Update",
    "fixed": "Fix",
    "fix": "Fix",
    "removed": "Remove",
    "remove": "Remove",
    "deprecated": "Notice",
    "security": "Notice",
    "notice": "Notice",
    "refactor": "Refactor",
    "refactored": "Refactor",
    "adjust": "Adjust",
    "adjusted": "Adjust",
}


def _infer_status(categories: list[str], prerelease: bool) -> str:
    lowered = {c.lower() for c in categories}
    if "add" in lowered:
        return "FEATURE"
    if "fix" in lowered and not (lowered - {"fix"}):
        return "FIX"
    if "refactor" in lowered:
        return "REFACTOR"
    if prerelease:
        return "BETA"
    return "UPDATE"


def _first_bullet_summary(body_lines: list[str], fallback: str) -> str:
    for line in body_lines:
        m = re.match(r"^\s*[-*+]\s+(.+?)\s*$", line)
        if m:
            text = re.sub(r"[`*_]", "", m.group(1)).strip()
            if text:
                return text[:140]
    return fallback


def parse_keep_a_changelog(
    markdown: str,
    *,
    include_unreleased: bool = False,
) -> list[dict]:
    """Parse Keep-a-Changelog Markdown into structured release dictionaries."""
    releases: list[dict] = []
    cur: dict | None = None
    fence = ""

    for raw_line in markdown.splitlines():
        fence, masked = _advance_fence(raw_line, fence)
        if not masked:
            m = _RELEASE_H2_RE.match(raw_line.strip())
            if m:
                raw_ver = (m.group(1) or m.group(2) or "").strip()
                date_str = (m.group(3) or m.group(4) or "").strip()
                if cur is not None:
                    releases.append(cur)
                cur = {
                    "raw_version": raw_ver,
                    "date": date_str,
                    "lines": [],
                }
                continue
        if cur is not None:
            cur["lines"].append(raw_line)

    if cur is not None:
        releases.append(cur)

    parsed: list[dict] = []
    for rel in releases:
        raw_ver = rel["raw_version"]
        if raw_ver.lower() == "unreleased":
            if not include_unreleased:
                continue
            core_ver = "0.0.0-unreleased"
            prerelease = True
            numeric_core = "0.0.0"
        else:
            vm = _SEMVER_CORE_RE.match(raw_ver)
            if not vm:
                continue
            numeric_core = vm.group(1)
            pre_suffix = vm.group(2) or ""
            core_ver = f"{numeric_core}{pre_suffix}"
            prerelease = bool(pre_suffix)

        # Normalize H3 Keep-a-Changelog sections into AzuWorkflows H2 sections
        out_lines: list[str] = []
        categories: list[str] = []
        inner_fence = ""
        for line in rel["lines"]:
            inner_fence, masked = _advance_fence(line, inner_fence)
            if not masked:
                h3 = _H3_RE.match(line.strip())
                if h3:
                    raw_heading = _clean_atx_text(h3.group(1))
                    mapped = _KEEP_A_CHANGELOG_MAP.get(raw_heading.lower(), raw_heading)
                    categories.append(mapped)
                    out_lines.append(f"## {mapped}")
                    continue
            out_lines.append(line)

        body = "\n".join(out_lines).strip()
        status = _infer_status(categories, prerelease)
        desc = _first_bullet_summary(out_lines, f"Release {core_ver}")
        parsed.append({
            "raw_version": raw_ver,
            "numeric_core": numeric_core,
            "version": core_ver,
            "date": rel["date"],
            "prerelease": prerelease,
            "status": status,
            "description": desc,
            "categories": categories,
            "body": body,
        })
    return parsed


def _group_folder(numeric_core: str, prefix: str) -> str:
    parts = numeric_core.split(".")
    major = parts[0] if len(parts) > 0 else "0"
    minor = parts[1] if len(parts) > 1 else "0"
    return f"{prefix}{major}.{minor}"


def import_changelog_to_logs(
    changelog_path: Path,
    logs_dir: Path,
    *,
    prefix: str = "v",
    layout: str = "nested",
    overwrite: bool = False,
    dry_run: bool = False,
    include_unreleased: bool = False,
) -> dict:
    """Convert a Keep-a-Changelog file into logs/ detail.json + update.md folders."""
    src = Path(changelog_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Changelog file not found: {src}")

    entries = parse_keep_a_changelog(
        src.read_text(encoding="utf-8"),
        include_unreleased=include_unreleased,
    )
    out_root = Path(logs_dir).expanduser().resolve()
    clean_prefix = str(prefix or "")

    written: list[str] = []
    skipped: list[str] = []
    conflicts: list[str] = []
    seen_targets: dict[Path, str] = {}

    for entry in entries:
        ver_label = f"{clean_prefix}{entry['version']}"
        raw_ver = str(entry.get("raw_version") or entry["version"])
        if layout == "flat":
            target_dir = out_root / ver_label
        else:
            target_dir = out_root / _group_folder(entry["numeric_core"], clean_prefix) / ver_label

        if target_dir in seen_targets:
            conflicts.append(f"{raw_ver} (collides with {seen_targets[target_dir]} -> {ver_label})")
            skipped.append(ver_label)
            continue
        seen_targets[target_dir] = raw_ver

        detail_path = target_dir / "detail.json"
        update_path = target_dir / "update.md"
        has_detail = detail_path.exists()
        has_update = update_path.exists()
        if (has_detail or has_update) and not overwrite:
            if has_detail != has_update:
                existing_name = "detail.json" if has_detail else "update.md"
                conflicts.append(f"{ver_label} (partial existing: {existing_name}; pass --overwrite to replace)")
            skipped.append(ver_label)
            continue

        detail_payload: dict = {
            "version": ver_label,
            "status": entry["status"],
            "description": entry["description"],
        }
        if entry["date"]:
            detail_payload["date"] = entry["date"]
        if entry["prerelease"]:
            detail_payload["prerelease"] = True
        if raw_ver.lower() == "unreleased":
            detail_payload["hidden"] = True

        update_body = entry["body"] or f"## Update\n\n- {entry['description']}\n"
        if not update_body.endswith("\n"):
            update_body += "\n"

        if not dry_run:
            detail_text = json.dumps(detail_payload, ensure_ascii=False, indent=2) + "\n"
            target_dir.mkdir(parents=True, exist_ok=True)
            orig_detail = detail_path.read_bytes() if detail_path.is_file() else None
            detail_tmp = target_dir / ".detail.json.tmp"
            update_tmp = target_dir / ".update.md.tmp"
            detail_replaced = False
            try:
                detail_tmp.write_text(detail_text, encoding="utf-8", newline="\n")
                update_tmp.write_text(update_body, encoding="utf-8", newline="\n")
                detail_tmp.replace(detail_path)
                detail_replaced = True
                update_tmp.replace(update_path)
            except Exception:
                if detail_replaced:
                    try:
                        if orig_detail is None:
                            detail_path.unlink(missing_ok=True)
                        else:
                            detail_path.write_bytes(orig_detail)
                    except OSError:
                        pass
                for tmp_f in (detail_tmp, update_tmp):
                    try:
                        tmp_f.unlink(missing_ok=True)
                    except OSError:
                        pass
                raise
        written.append(ver_label)

    return {
        "source": str(src),
        "logs_dir": str(out_root),
        "parsed_count": len(entries),
        "written": written,
        "skipped": skipped,
        "conflicts": conflicts,
        "dry_run": dry_run,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import a standard Keep-a-Changelog (CHANGELOG.md) into AzuWorkflows logs/ entries.",
    )
    parser.add_argument("changelog", nargs="?", default="CHANGELOG.md", help="Path to CHANGELOG.md (default: CHANGELOG.md)")
    parser.add_argument("--logs-dir", default="logs", help="Target logs/ directory (default: logs)")
    parser.add_argument("--prefix", default="v", help="Version prefix for generated folders/entries (default: v; use '' for bare SemVer)")
    parser.add_argument("--layout", choices=("nested", "flat"), default="nested", help="Folder layout: nested (v1.2/v1.2.3) or flat (v1.2.3)")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing detail.json and update.md files")
    parser.add_argument("--dry-run", action="store_true", help="Preview imported versions without writing files")
    parser.add_argument("--include-unreleased", action="store_true", help="Also import [Unreleased] section as hidden draft")
    args = parser.parse_args(argv)

    try:
        report = import_changelog_to_logs(
            Path(args.changelog),
            Path(args.logs_dir),
            prefix=args.prefix,
            layout=args.layout,
            overwrite=args.overwrite,
            dry_run=args.dry_run,
            include_unreleased=args.include_unreleased,
        )
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    mode = "DRY-RUN" if report["dry_run"] else "IMPORTED"
    print(f"[{mode}] Parsed {report['parsed_count']} release(s) from {report['source']}")
    for v in report["written"]:
        print(f"  [+] {v}")
    for v in report["skipped"]:
        print(f"  [SKIP] {v} (already exists; pass --overwrite to replace)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
