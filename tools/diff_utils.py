"""AZUSTOCK universal file diff utilities shared across local tools."""
from __future__ import annotations

import difflib
from pathlib import Path


def _norm(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def build_unified_diff(
    old_text: str | None,
    new_text: str | None,
    rel_path: str,
    *,
    context_lines: int = 3,
    include_content: bool = False,
) -> dict:
    """Compare old and new file content and return a unified diff with line counts."""
    old_exists = old_text is not None
    new_exists = new_text is not None
    old_norm = _norm(old_text or "")
    new_norm = _norm(new_text or "")

    if old_exists and new_exists and old_norm == new_norm:
        return {
            "rel_path": rel_path,
            "status": "unchanged",
            "has_changes": False,
            "added": 0,
            "removed": 0,
            "diff_text": "",
        }

    if not old_exists and new_exists:
        status = "added"
    elif old_exists and not new_exists:
        status = "deleted"
    else:
        status = "modified"

    old_lines = old_norm.splitlines(keepends=True) if old_exists else []
    new_lines = new_norm.splitlines(keepends=True) if new_exists else []
    diff_lines = [
        ln if ln.endswith("\n") else (ln + "\n")
        for ln in difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"a/{rel_path}" if old_exists else "/dev/null",
            tofile=f"b/{rel_path}" if new_exists else "/dev/null",
            n=context_lines,
        )
    ]
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    out = {
        "rel_path": rel_path,
        "status": status,
        "has_changes": True,
        "added": added,
        "removed": removed,
        "diff_text": "".join(diff_lines),
    }
    if include_content:
        out["old_text"] = old_norm if old_exists else None
        out["new_text"] = new_norm if new_exists else None
    return out


def diff_file_map(
    target_root: Path | str,
    expected_files: dict[str, str],
    *,
    context_lines: int = 3,
    include_unchanged: bool = False,
    include_content: bool = False,
) -> dict:
    """Diff a map of expected files against a target directory and return a structured report."""
    root = Path(target_root)
    files: list[dict] = []
    changed_files: list[str] = []
    added_total = 0
    removed_total = 0

    for rel, new_content in expected_files.items():
        dest = root / rel
        old_content = dest.read_text(encoding="utf-8", errors="replace") if dest.is_file() else None
        entry = build_unified_diff(old_content, new_content, rel, context_lines=context_lines, include_content=include_content)
        if entry["has_changes"]:
            changed_files.append(rel)
            added_total += entry["added"]
            removed_total += entry["removed"]
            files.append(entry)
        elif include_unchanged:
            files.append(entry)

    return {
        "has_changes": bool(changed_files),
        "changed_count": len(changed_files),
        "changed_files": changed_files,
        "added_total": added_total,
        "removed_total": removed_total,
        "files": files,
    }
