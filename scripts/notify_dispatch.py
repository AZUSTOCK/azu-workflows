#!/usr/bin/env python3
"""Send GitHub repository_dispatch event(s) without failing the caller release."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_GH_URL_RE = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?(?:[/?#].*)?$", re.IGNORECASE)
_SPLIT_RE = re.compile(r"[,，;\r\n]+")


def _write_step_summary(line: str) -> None:
    summary_path = str(os.environ.get("GITHUB_STEP_SUMMARY") or "").strip()
    if not summary_path:
        return
    try:
        with open(summary_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(line.rstrip("\n") + "\n")
    except OSError:
        pass


def parse_dispatch_repos(raw: str) -> list[str]:
    """Parse comma/newline-separated owner/repo targets with case-insensitive deduplication."""
    seen: set[str] = set()
    repos: list[str] = []
    for part in _SPLIT_RE.split(str(raw or "")):
        repo = part.strip()
        if not repo:
            continue
        m = _GH_URL_RE.match(repo)
        if m:
            repo = m.group(1)
        key = repo.lower()
        if key not in seen:
            seen.add(key)
            repos.append(repo)
    return repos


def send_dispatch(
    dispatch_repo: str,
    token: str,
    *,
    event_type: str = "sync-github-metadata",
    source_repo: str = "",
    tag: str = "",
) -> bool:
    repos = parse_dispatch_repos(dispatch_repo)
    tok = str(token or "").strip()
    evt = str(event_type or "").strip() or "sync-github-metadata"
    src = str(source_repo or "").strip()
    rel_tag = str(tag or "").strip()
    if not repos:
        return False
    if not tok:
        joined = ", ".join(repos)
        print(f"::warning::dispatch_repo ({joined}) is set, but secrets.dispatch_token is missing; skipping repository_dispatch.")
        _write_step_summary(f"- **Cross-Repo Dispatch**: Skipped `{joined}` (`secrets.dispatch_token` not configured).")
        return False

    payload = json.dumps({
        "event_type": evt,
        "client_payload": {
            "source_repo": src,
            "tag": rel_tag,
        },
    }).encode("utf-8")

    ref_info = f" ({src} @ {rel_tag})" if (src and rel_tag) else (f" ({rel_tag})" if rel_tag else "")
    any_ok = False
    for repo in repos:
        if not _REPO_RE.fullmatch(repo):
            print(f"::warning::Invalid dispatch_repo format '{repo}' (expected owner/repo); skipping.")
            _write_step_summary(f"- **Cross-Repo Dispatch**: Skipped invalid target `{repo}` (expected `owner/repo`).")
            continue
        if src and repo.lower() == src.lower():
            print(f"Skipping self-dispatch to {repo}.")
            _write_step_summary(f"- **Cross-Repo Dispatch**: Skipped self-dispatch `{repo}`.")
            continue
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
                print(f"Sent repository_dispatch '{evt}' to {repo}{ref_info}.")
                _write_step_summary(f"- **Cross-Repo Dispatch**: Sent `{evt}` to `{repo}`{ref_info}.")
                any_ok = True
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"::warning::Failed to send repository_dispatch to {repo} ({exc}).")
            _write_step_summary(f"- **Cross-Repo Dispatch**: Failed to notify `{repo}` (`{exc}`).")
    return any_ok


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
