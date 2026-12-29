"""Sync <package_name>/__init__.py __version__ from the latest tracked logs/**/detail.json entry."""
import argparse
import os
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from log_utils import find_latest_log_entry, normalize_pep440_version  # noqa: E402

VERSION_ASSIGN_RE = re.compile(r'^(__version__\s*=\s*["\'])([^"\']+)(["\'])', re.MULTILINE)


def sync_package_version(
    project_root: Path,
    package_name: str,
    logs_dir: str = "logs",
    *,
    check: bool = False,
    tag_prefix: str = "",
    raw: bool = False,
    allow_local: bool = False,
) -> tuple[str, bool]:
    entry = find_latest_log_entry(project_root / logs_dir)
    latest_version = entry["version"]
    if not raw:
        latest_version = normalize_pep440_version(
            latest_version,
            tag_prefix=tag_prefix,
            allow_local=allow_local,
        )
    detail_path = entry["detail_path"]
    init_path = project_root / package_name / "__init__.py"
    if not init_path.is_file():
        raise FileNotFoundError(f"Package __init__.py not found: {init_path}")
    init_text = init_path.read_text(encoding="utf-8")
    match = VERSION_ASSIGN_RE.search(init_text)
    if not match:
        raise ValueError(f"Could not find __version__ assignment in {init_path}")
    current = match.group(2)
    if current == latest_version:
        return latest_version, False
    if check:
        raise ValueError(
            f"Version mismatch: {init_path} has {current!r}, "
            f"but latest log ({detail_path.relative_to(project_root)}) has {latest_version!r}"
        )
    updated = VERSION_ASSIGN_RE.sub(rf"\g<1>{latest_version}\g<3>", init_text, count=1)
    init_path.write_text(updated, encoding="utf-8")
    return latest_version, True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, help="Importable Python package directory name")
    parser.add_argument("--logs-dir", default="logs", help="Logs directory relative to project root")
    parser.add_argument("--root", default=".", help="Project root directory")
    parser.add_argument(
        "--tag-prefix",
        default=os.getenv("TAG_PREFIX", ""),
        help="Optional custom version/tag prefix to strip before PEP 440 normalization",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Write version from detail.json verbatim without PEP 440 normalization",
    )
    parser.add_argument(
        "--allow-local",
        action="store_true",
        help="Allow PEP 440 +local version suffixes (disallowed on PyPI)",
    )
    parser.add_argument("--check", action="store_true", help="Fail if __version__ differs instead of updating")
    args = parser.parse_args(argv)
    try:
        version, changed = sync_package_version(
            Path(args.root).resolve(),
            args.package,
            args.logs_dir,
            check=args.check,
            tag_prefix=args.tag_prefix,
            raw=args.raw,
            allow_local=args.allow_local,
        )
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.check:
        print(f"Version in sync with {args.logs_dir}/: {version}")
    elif changed:
        print(f"Synced {args.package}/__init__.py __version__ -> {version}")
    else:
        print(f"{args.package}/__init__.py is already at {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
