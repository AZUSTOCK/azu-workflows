#!/usr/bin/env python3
"""Update a floating major Git tag (e.g. U0 -> U0.1.2, v1 -> v1.2.3) on release."""

from __future__ import annotations

import argparse
import base64
import os
import re
import subprocess
import sys
from pathlib import Path

_MAJOR_TAG_RE = re.compile(r"^([A-Za-z]?[0-9]+)\.")


def resolve_major_tag(tag: str) -> str:
    """Extract the floating major tag prefix (e.g. 'U0.1.2' -> 'U0', 'v1.2.3' -> 'v1')."""
    m = _MAJOR_TAG_RE.match(str(tag or "").strip())
    return m.group(1) if m else ""


def update_major_tag(
    tag: str,
    *,
    repo: str,
    token: str,
    cwd: str | Path = ".",
    dry_run: bool = False,
) -> str:
    """Force-update the floating major tag on origin to point to `tag`. Returns major tag or ''."""
    tag = str(tag or "").strip()
    major = resolve_major_tag(tag)
    if not major or major == tag:
        print(f"Skipping floating major tag update for '{tag}'.")
        return ""
    if dry_run:
        print(f"[DRY-RUN] Would update floating major tag {major} -> {tag}")
        return major
    if not repo or not token:
        raise ValueError("GITHUB_REPOSITORY and GH_TOKEN are required to push floating major tag.")

    remote_url = f"https://github.com/{repo}.git"
    basic_auth = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
    auth_header = f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic_auth}"
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"

    def _git(*args: str, auth: bool = False) -> None:
        cmd = ["git", *(["-c", auth_header] if auth else []), *args]
        try:
            subprocess.run(cmd, cwd=str(cwd), env=env, check=True, timeout=60)
        except subprocess.CalledProcessError as exc:
            safe_args = " ".join(args)
            raise RuntimeError(f"git {safe_args} failed with exit code {exc.returncode}") from None

    _git("config", "user.name", "github-actions[bot]")
    _git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    _git("fetch", "--tags", remote_url, auth=True)
    _git("tag", "-fa", major, "-m", f"Floating major tag {major} -> {tag}", tag)
    _git("push", remote_url, f"refs/tags/{major}", "--force", auth=True)
    print(f"Updated floating major tag {major} -> {tag}")
    return major


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Update floating major Git tag for a release.")
    parser.add_argument("--tag", default=os.environ.get("TAG", ""), help="Release tag (defaults to $TAG)")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""), help="owner/repo (defaults to $GITHUB_REPOSITORY)")
    parser.add_argument("--cwd", default=".", help="Git working directory")
    parser.add_argument("--dry-run", action="store_true", help="Print resolved major tag without running git")
    args = parser.parse_args(argv)
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    update_major_tag(args.tag, repo=args.repo, token=token, cwd=args.cwd, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
