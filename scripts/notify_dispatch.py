#!/usr/bin/env python3
"""Send a GitHub repository_dispatch event without failing the caller release."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def send_dispatch(
    dispatch_repo: str,
    token: str,
    *,
    event_type: str = "sync-github-metadata",
    source_repo: str = "",
    tag: str = "",
) -> bool:
    repo = str(dispatch_repo or "").strip()
    tok = str(token or "").strip()
    if not repo:
        return False
    if not tok:
        print(f"::warning::dispatch_repo ({repo}) is set, but secrets.dispatch_token is missing; skipping repository_dispatch.")
        return False
    if not _REPO_RE.fullmatch(repo):
        print(f"::warning::Invalid dispatch_repo format '{repo}' (expected owner/repo); skipping.")
        return False

    payload = json.dumps({
        "event_type": str(event_type or "").strip() or "sync-github-metadata",
        "client_payload": {
            "source_repo": str(source_repo or "").strip(),
            "tag": str(tag or "").strip(),
        },
    }).encode("utf-8")

    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/dispatches",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "azu-workflows-dispatch",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20):
            return True
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"::warning::Failed to send repository_dispatch to {repo} ({exc}).")
        return False


def main() -> int:
    send_dispatch(
        os.environ.get("DISPATCH_REPO", ""),
        os.environ.get("GH_TOKEN", ""),
        event_type=os.environ.get("DISPATCH_EVENT", "sync-github-metadata"),
        source_repo=os.environ.get("SOURCE_REPO", ""),
        tag=os.environ.get("RELEASE_TAG", ""),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
