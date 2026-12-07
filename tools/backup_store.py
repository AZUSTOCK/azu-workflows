"""Unified timestamped file backup store with automatic pruning (stdlib only)."""
from __future__ import annotations

import re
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
        dst.write_bytes(src.read_bytes())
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
