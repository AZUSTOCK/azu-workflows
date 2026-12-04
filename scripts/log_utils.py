"""Shared version-log scanner for logs/**/detail.json entries."""
import json
import os
import re
from pathlib import Path


def parse_version_tuple(version_str: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", str(version_str))]


def find_latest_log_entry(logs_dir: Path) -> dict:
    if not logs_dir.is_dir():
        raise FileNotFoundError(f"Logs directory not found: {logs_dir}")
    entries = []
    for folder, dirs, files in os.walk(logs_dir):
        dirs[:] = sorted(
            d for d in dirs
            if not d.startswith(".") and d != "_template"
        )
        if "detail.json" not in files:
            continue
        detail_path = Path(folder) / "detail.json"
        detail = json.loads(detail_path.read_text(encoding="utf-8"))
        if detail.get("no_track") is True or detail.get("hidden") is True:
            continue
        version = str(detail.get("version") or Path(folder).name).strip().lstrip("vVuU")
        if not version or any(ch.isspace() for ch in version):
            raise ValueError(f"Invalid version in {detail_path}: {version!r}")
        entries.append((parse_version_tuple(version), version, Path(folder), detail_path, detail))
    if not entries:
        raise ValueError(f"No tracked detail.json entries found in {logs_dir}")
    entries.sort(key=lambda item: item[0], reverse=True)
    _, version, folder_path, detail_path, detail = entries[0]
    update_md = folder_path / "update.md"
    status = str(detail.get("status") or "").strip().upper()
    desc = str(detail.get("description") or "").strip()
    discord_desc = str(detail.get("discord_description") or "").strip()
    if update_md.is_file():
        body = update_md.read_text(encoding="utf-8").strip()
    elif status and desc:
        body = f"## [{status}] {desc}"
    else:
        body = desc or f"Release {version}"
    return {
        "version": version,
        "status": status,
        "description": desc,
        "discord_description": discord_desc,
        "folder": folder_path,
        "detail_path": detail_path,
        "body": body,
    }
