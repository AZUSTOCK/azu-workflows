"""Resolve the latest (or overridden) tracked logs/**/detail.json entry for automated GitHub Releases."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from log_utils import assemble_release_body, find_latest_log_entry, find_log_entry_by_version  # noqa: E402, F401


def _github_get_json(url: str, headers: dict, *, max_retries: int = 3, backoff_sec: float = 1.5):
    req = Request(url, headers=headers)
    for attempt in range(1, max(1, max_retries) + 1):
        try:
            with urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    return 200, json.loads(resp.read().decode("utf-8"))
                return resp.status, None
        except HTTPError as err:
            if err.code == 404:
                return 404, None
            if err.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                time.sleep(backoff_sec * attempt)
                continue
            raise
        except (URLError, TimeoutError):
            if attempt < max_retries:
                time.sleep(backoff_sec * attempt)
                continue
            raise
    return 0, None


def get_release_state(repo: str, tag: str, token: str = "", *, max_retries: int = 3, backoff_sec: float = 1.5) -> tuple[bool, bool]:
    """Return (exists, is_draft) for a GitHub Release matching tag."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Mozilla/5.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    status, _ = _github_get_json(
        f"https://api.github.com/repos/{repo}/releases/tags/{quote(tag, safe='')}",
        headers,
        max_retries=max_retries,
        backoff_sec=backoff_sec,
    )
    if status == 200:
        return True, False
    # /releases/tags/{tag} returns 404 for draft releases; check recent releases list when authenticated
    if status == 404 and token:
        list_status, items = _github_get_json(
            f"https://api.github.com/repos/{repo}/releases?per_page=30",
            headers,
            max_retries=max_retries,
            backoff_sec=backoff_sec,
        )
        if list_status == 200 and isinstance(items, list):
            for r in items:
                if isinstance(r, dict) and str(r.get("tag_name") or "").strip() == tag:
                    return True, bool(r.get("draft"))
    return False, False


def release_exists(repo: str, tag: str, token: str = "", *, max_retries: int = 3, backoff_sec: float = 1.5) -> bool:
    exists, _ = get_release_state(repo, tag, token, max_retries=max_retries, backoff_sec=backoff_sec)
    return exists


def _resolve_target_entry(logs_dir: Path, tag_prefix: str, tag_override: str) -> tuple[dict, str, bool]:
    """Return (entry, tag, found_log) for either an explicit tag override or latest log."""
    override = str(tag_override or "").strip()
    if not override:
        entry = find_latest_log_entry(logs_dir)
        return entry, f"{tag_prefix}{entry['version']}", True

    ver_cand = override
    if tag_prefix and ver_cand.startswith(tag_prefix):
        ver_cand = ver_cand[len(tag_prefix):]
    matched = find_log_entry_by_version(logs_dir, ver_cand) if logs_dir.is_dir() else None
    if matched is not None:
        return matched, override, True
    fallback = {
        "version": ver_cand.lstrip("vVuU") or override,
        "status": "",
        "description": "",
        "discord_description": "",
        "body": f"Release {override}",
        "release_body": f"Release {override}",
        "mode": "flat",
    }
    return fallback, override, False


def main():
    parser = argparse.ArgumentParser(description="Inspect latest logs/ entry for GitHub Release creation.")
    parser.add_argument("--logs-dir", default="logs", help="Path to logs directory")
    parser.add_argument("--tag-prefix", default="v", help="Prefix prepended to version (default: v)")
    parser.add_argument("--tag-override", default="", help="Optional explicit tag override (e.g. for asset rebuilds)")
    parser.add_argument("--body-out", default="", help="Optional path to write release body markdown")
    parser.add_argument("--check-github", action="store_true", help="Check if release tag already exists on GitHub")
    parser.add_argument("--title-format", choices=("tag", "summary"), default="tag", help="Release title format: tag (default) or summary")
    args = parser.parse_args()

    entry, tag, found_log = _resolve_target_entry(Path(args.logs_dir), args.tag_prefix, args.tag_override)
    release_desc = entry.get("discord_description") or entry["description"]
    if args.title_format == "summary":
        title = f"[{entry['status']}] {release_desc}" if entry["status"] and release_desc else (release_desc or tag)
    else:
        title = tag

    should_release = True
    existing_draft = False
    if args.check_github:
        repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not repo:
            raise ValueError("GITHUB_REPOSITORY is required when --check-github is set.")
        exists, is_draft = get_release_state(repo, tag, token)
        if exists:
            should_release = False
            existing_draft = is_draft

    if args.body_out:
        assembled = entry.get("release_body") or assemble_release_body(
            entry["body"], status=entry["status"], summary=release_desc
        )
        Path(args.body_out).write_text(assembled + "\n", encoding="utf-8")

    output_file = os.environ.get("GITHUB_OUTPUT", "").strip()
    outputs = {
        "version": entry["version"],
        "tag": tag,
        "title": title,
        "mode": entry.get("mode", "flat"),
        "found_log": "true" if found_log else "false",
        "should_release": "true" if should_release else "false",
        "existing_draft": "true" if existing_draft else "false",
    }
    if output_file:
        with open(output_file, "a", encoding="utf-8") as stream:
            for k, v in outputs.items():
                stream.write(f"{k}={v}\n")
    print(json.dumps(outputs, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(str(exc))
