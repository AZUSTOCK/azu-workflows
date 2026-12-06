"""Resolve the latest tracked logs/**/detail.json entry for automated GitHub Releases."""
import argparse
import json
import os
import sys
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from log_utils import find_latest_log_entry  # noqa: E402, F401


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


def release_exists(repo: str, tag: str, token: str = "", *, max_retries: int = 3, backoff_sec: float = 1.5) -> bool:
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
        return True
    # /releases/tags/{tag} returns 404 for draft releases; check recent releases list when authenticated
    if status == 404 and token:
        list_status, items = _github_get_json(
            f"https://api.github.com/repos/{repo}/releases?per_page=30",
            headers,
            max_retries=max_retries,
            backoff_sec=backoff_sec,
        )
        if list_status == 200 and isinstance(items, list):
            if any(isinstance(r, dict) and str(r.get("tag_name") or "").strip() == tag for r in items):
                return True
    return False


def main():
    parser = argparse.ArgumentParser(description="Inspect latest logs/ entry for GitHub Release creation.")
    parser.add_argument("--logs-dir", default="logs", help="Path to logs directory")
    parser.add_argument("--tag-prefix", default="v", help="Prefix prepended to version (default: v)")
    parser.add_argument("--body-out", default="", help="Optional path to write release body markdown")
    parser.add_argument("--check-github", action="store_true", help="Check if release tag already exists on GitHub")
    parser.add_argument("--title-format", choices=("tag", "summary"), default="tag", help="Release title format: tag (default) or summary")
    args = parser.parse_args()

    entry = find_latest_log_entry(Path(args.logs_dir))
    tag = f"{args.tag_prefix}{entry['version']}"
    release_desc = entry.get("discord_description") or entry["description"]
    if args.title_format == "summary":
        title = f"[{entry['status']}] {release_desc}" if entry["status"] and release_desc else (release_desc or tag)
    else:
        title = tag

    should_release = True
    if args.check_github:
        repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not repo:
            raise ValueError("GITHUB_REPOSITORY is required when --check-github is set.")
        if release_exists(repo, tag, token):
            should_release = False

    if args.body_out:
        Path(args.body_out).write_text(entry["body"] + "\n", encoding="utf-8")

    output_file = os.environ.get("GITHUB_OUTPUT", "").strip()
    outputs = {
        "version": entry["version"],
        "tag": tag,
        "title": title,
        "should_release": "true" if should_release else "false",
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
