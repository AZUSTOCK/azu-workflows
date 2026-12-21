"""Unified timestamped file backup store with automatic pruning (stdlib only)."""
from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path


class BackupStore:
    """Manage timestamped backups for a single configuration or data file."""

    def __init__(
        self,
        backup_dir: Path | str,
        prefix: str,
        *,
        ext: str = ".json",
        max_backups: int = 5,
        name_pattern: str | None = None,
    ):
        self.backup_dir = Path(backup_dir)
        self.prefix = str(prefix).strip("_")
        self.ext = ext if ext.startswith(".") else f".{ext}"
        self.max_backups = max(1, int(max_backups))
        self._name_re = re.compile(name_pattern) if name_pattern else None

    def list_backups(self) -> list[Path]:
        if not self.backup_dir.is_dir():
            return []
        pattern = f"{self.prefix}_*{self.ext}"
        matches = (
            p for p in self.backup_dir.glob(pattern)
            if self._name_re is None or self._name_re.match(p.name)
        )
        return sorted(matches, key=lambda p: (p.stat().st_mtime, p.name), reverse=True)

    def create(self, source_path: Path | str) -> Path | None:
        src = Path(source_path)
        if not src.is_file():
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        dst = self.backup_dir / f"{self.prefix}_{ts}{self.ext}"
        shutil.copy2(src, dst)
        self.prune()
        return dst

    def prune(self) -> int:
        removed = 0
        for stale in self.list_backups()[self.max_backups:]:
            try:
                stale.unlink()
                removed += 1
            except OSError:
                pass
        return removed


def _ensure_backup_gitignored(project_root: Path) -> None:
    try:
        try:
            from . import tool_runtime as _tr
        except ImportError:
            import tool_runtime as _tr  # type: ignore[no-redef]
        _tr.finalize_azu_backup(project_root)
        return
    except ImportError:
        pass
    if not (project_root / ".git").exists():
        return
    gi = project_root / ".gitignore"
    try:
        existing = gi.read_text(encoding="utf-8", errors="ignore") if gi.is_file() else ""
        if ".azu-backups/" not in {ln.strip() for ln in existing.splitlines()}:
            sep = "" if (not existing or existing.endswith("\n")) else "\n"
            gi.write_text(existing + sep + ".azu-backups/\n", encoding="utf-8")
    except OSError:
        pass


def backup_file(source_path: Path | str, project_root: Path | str, *, max_backups: int = 10) -> Path | None:
    """Create a timestamped backup of source_path inside project_root/.azu-backups."""
    src = Path(source_path)
    if not src.is_file():
        return None
    root = Path(project_root)
    backup_dir = root / ".azu-backups"
    prefix = re.sub(r"[^A-Za-z0-9._-]+", "_", src.stem).strip("_") or "file"
    ext = src.suffix or ".bak"
    dst = BackupStore(backup_dir, prefix=prefix, ext=ext, max_backups=max_backups).create(src)
    if dst is not None:
        _ensure_backup_gitignored(root)
    return dst


def resolve_backup_dir(target: Path | str, backup_id: str, *, prefix: str = "") -> Path:
    """Validate backup_id and resolve target/.azu-backups/<backup_id> safely within .azu-backups."""
    bid = str(backup_id or "").strip()
    if not bid or "/" in bid or "\\" in bid or (prefix and not bid.startswith(prefix)):
        raise ValueError(f"Invalid backup ID: {backup_id}")
    broot = (Path(target) / ".azu-backups").resolve()
    bdir = (broot / bid).resolve()
    bdir.relative_to(broot)
    if not bdir.is_dir():
        raise FileNotFoundError(f"Backup directory not found: {bid}")
    return bdir
