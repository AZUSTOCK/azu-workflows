"""One-click Python bytecode cache (__pycache__ / *.pyc / *.pyo) cleaner for AzuWorkflows."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (OSError, ValueError, AttributeError):
    pass

PROTECTED_DIRS = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    ".azu-backups",
    ".gh-pages-temp",
})

DEEP_CACHE_DIRS = frozenset({
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
})

BYTECODE_SUFFIXES = (".pyc", ".pyo")


def _format_bytes(size: int) -> str:
    try:
        from tools.tool_runtime import format_bytes
        return format_bytes(size)
    except ImportError:
        return f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B"


def _dir_stats(directory: Path) -> tuple[int, int]:
    file_count = 0
    total_bytes = 0
    for cur_root, _, files in os.walk(directory, followlinks=False):
        base = Path(cur_root)
        for name in files:
            p = base / name
            try:
                if not p.is_symlink():
                    total_bytes += p.stat().st_size
                file_count += 1
            except OSError:
                pass
    return file_count, total_bytes


def scan_pycache(root: Path, *, include_deep: bool = False) -> tuple[list[Path], list[Path]]:
    """Return (dirs_to_remove, standalone_files_to_remove) under root, skipping protected dirs and symlinks."""
    base_root = Path(root).resolve()
    target_dir_names = {"__pycache__"} | (set(DEEP_CACHE_DIRS) if include_deep else set())
    dirs_to_remove: list[Path] = []
    files_to_remove: list[Path] = []

    for cur_root, dirs, files in os.walk(base_root, topdown=True, followlinks=False):
        cur_path = Path(cur_root)
        kept_dirs: list[str] = []
        for d in sorted(dirs):
            full = cur_path / d
            if full.is_symlink():
                continue
            if d in PROTECTED_DIRS:
                continue
            if d in target_dir_names:
                dirs_to_remove.append(full)
                continue
            kept_dirs.append(d)
        dirs[:] = kept_dirs

        for f in sorted(files):
            if f.lower().endswith(BYTECODE_SUFFIXES):
                full_f = cur_path / f
                if not full_f.is_symlink():
                    files_to_remove.append(full_f)

    return dirs_to_remove, files_to_remove


def clean_pycache(root: Path, *, dry_run: bool = False, include_deep: bool = False) -> dict:
    """Clean __pycache__ directories and stray .pyc/.pyo files under root."""
    base_root = Path(root).resolve()
    if not base_root.is_dir():
        raise FileNotFoundError(f"Target directory does not exist: {base_root}")

    dirs_to_remove, files_to_remove = scan_pycache(base_root, include_deep=include_deep)
    removed_dirs: list[str] = []
    removed_files: list[str] = []
    nested_files = 0
    reclaimed_bytes = 0
    errors: list[str] = []

    for d in dirs_to_remove:
        rel = d.relative_to(base_root).as_posix()
        f_cnt, d_bytes = _dir_stats(d)
        if dry_run:
            removed_dirs.append(rel)
            nested_files += f_cnt
            reclaimed_bytes += d_bytes
            continue
        try:
            shutil.rmtree(d)
            removed_dirs.append(rel)
            nested_files += f_cnt
            reclaimed_bytes += d_bytes
        except OSError as exc:
            errors.append(f"{rel}: {exc}")

    for f in files_to_remove:
        rel = f.relative_to(base_root).as_posix()
        try:
            f_size = f.stat().st_size
        except OSError:
            f_size = 0
        if dry_run:
            removed_files.append(rel)
            reclaimed_bytes += f_size
            continue
        try:
            f.unlink()
            removed_files.append(rel)
            reclaimed_bytes += f_size
        except OSError as exc:
            errors.append(f"{rel}: {exc}")

    return {
        "root": str(base_root),
        "dry_run": dry_run,
        "include_deep": include_deep,
        "removed_dirs": removed_dirs,
        "removed_files": removed_files,
        "total_files": nested_files + len(removed_files),
        "reclaimed_bytes": reclaimed_bytes,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Clean Python __pycache__ directories and .pyc/.pyo files.")
    ap.add_argument("root", nargs="?", default=None, help="Target project root directory (default: .)")
    ap.add_argument("--root", dest="root_opt", default=None, help="Target project root directory (alias for positional root)")
    ap.add_argument("--dry-run", action="store_true", help="List cache paths without deleting")
    ap.add_argument("--include-pytest", "--deep", dest="deep", action="store_true", help="Also remove .pytest_cache / .mypy_cache / .ruff_cache")
    args = ap.parse_args(argv)

    env_mode = os.environ.get("AZU_CLEAN_PYCACHE_MODE", "").strip().lower()
    dry_run = args.dry_run or env_mode == "dry_run"
    include_deep = args.deep or env_mode == "deep"

    try:
        target_root = args.root_opt if args.root_opt is not None else (args.root if args.root is not None else ".")
        res = clean_pycache(Path(target_root), dry_run=dry_run, include_deep=include_deep)
    except FileNotFoundError as exc:
        print(f"[ERR] {exc}", file=sys.stderr, flush=True)
        return 1

    mode_tag = "DRY-RUN" if dry_run else ("DEEP CLEAN" if include_deep else "CLEAN")
    print(f"[{mode_tag}] Target: {res['root']}", flush=True)
    if not res["removed_dirs"] and not res["removed_files"]:
        print("[OK] No Python cache files found.", flush=True)
        return 0

    verb = "Would remove" if dry_run else "Removed"
    for rel in res["removed_dirs"]:
        print(f"  [DIR]  {rel}/", flush=True)
    for rel in res["removed_files"]:
        print(f"  [FILE] {rel}", flush=True)

    print(
        f"[OK] {verb} {len(res['removed_dirs'])} cache dir(s) and {res['total_files']} file(s) "
        f"({_format_bytes(res['reclaimed_bytes'])}).",
        flush=True,
    )
    if res["errors"]:
        for err in res["errors"]:
            print(f"[WARN] Failed to remove {err}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
