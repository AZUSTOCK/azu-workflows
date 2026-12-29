"""Send lightweight CI failure alerts or GitHub Pages deploy notifications to Discord."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

try:
    from scripts.discord_release import (  # noqa: E402, F401
        DISCORD_SUPPRESS_NOTIFICATIONS_FLAG,
        append_thread_query,  # re-exported for callers
        send_discord_webhook,
    )
except ImportError:
    from discord_release import (  # noqa: E402, F401
        DISCORD_SUPPRESS_NOTIFICATIONS_FLAG,
        append_thread_query,  # re-exported for callers
        send_discord_webhook,
    )

COLOR_FAILURE = 0xEF4444
COLOR_PAGES_OK = 0x10B981


def apply_discord_delivery_options(
    payload: dict, *, thread_id: str = "", thread_name: str = "", silent: bool = False
) -> dict:
    """Apply Discord Forum thread_name and SUPPRESS_NOTIFICATIONS flag (4096) in-place."""
    t_name = str(thread_name or "").strip()
    if t_name and not str(thread_id or "").strip():
        payload["thread_name"] = t_name[:100]
    if silent:
        payload["flags"] = int(payload.get("flags") or 0) | DISCORD_SUPPRESS_NOTIFICATIONS_FLAG
    return payload


def build_failure_payload(
    *,
    repo: str,
    workflow: str,
    branch: str = "",
    sha: str = "",
    actor: str = "",
    run_url: str = "",
    reason: str = "",
    thread_id: str = "",
    thread_name: str = "",
    silent: bool = False,
) -> dict:
    """Build a compact Discord failure alert embed payload."""
    short_sha = sha[:7] if sha else ""
    lines = [f"## Workflow Failed: {workflow or 'CI'}", f"-# {repo}"]
    if reason:
        lines.append(reason.strip())
    fields = []
    if branch:
        fields.append({"name": "Branch", "value": f"`{branch}`", "inline": True})
    if short_sha:
        fields.append({"name": "Commit", "value": f"`{short_sha}`", "inline": True})
    if actor:
        fields.append({"name": "Actor", "value": f"`{actor}`", "inline": True})
    if run_url:
        lines.append(f"\n[View Workflow Run ↗]({run_url})")
    embed = {
        "description": "\n".join(lines),
        "color": COLOR_FAILURE,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer": {"text": f"{repo} • CI Alert"},
    }
    if fields:
        embed["fields"] = fields
    payload: dict = {"allowed_mentions": {"parse": []}, "embeds": [embed]}
    return apply_discord_delivery_options(payload, thread_id=thread_id, thread_name=thread_name, silent=silent)


def build_pages_success_payload(
    *,
    repo: str,
    page_url: str,
    branch: str = "",
    sha: str = "",
    file_count: str = "",
    total_size: str = "",
    run_url: str = "",
    thread_id: str = "",
    thread_name: str = "",
    silent: bool = False,
) -> dict:
    """Build a concise Discord Pages deployment success embed payload."""
    clean_url = str(page_url or "").strip()
    title_link = f"[{clean_url}]({clean_url})" if clean_url else repo
    lines = ["## Pages Deployed", f"-# {repo}", f"Live URL: {title_link}"]
    fields = []
    if branch:
        fields.append({"name": "Branch", "value": f"`{branch}`", "inline": True})
    if sha:
        fields.append({"name": "Commit", "value": f"`{sha[:7]}`", "inline": True})
    if file_count or total_size:
        meta = " / ".join(p for p in (f"{file_count} files" if file_count else "", total_size) if p)
        fields.append({"name": "Site Size", "value": meta, "inline": True})
    links = []
    if clean_url:
        links.append(f"[Open Site ↗]({clean_url})")
    if run_url:
        links.append(f"[Workflow Run]({run_url})")
    if links:
        lines.append("\n" + " · ".join(links))
    embed = {
        "description": "\n".join(lines),
        "color": COLOR_PAGES_OK,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer": {"text": f"{repo} • GitHub Pages"},
    }
    if fields:
        embed["fields"] = fields
    payload: dict = {"allowed_mentions": {"parse": []}, "embeds": [embed]}
    return apply_discord_delivery_options(payload, thread_id=thread_id, thread_name=thread_name, silent=silent)


def build_pypi_success_payload(
    *,
    repo: str,
    package: str,
    version: str = "",
    dist_count: str = "",
    run_url: str = "",
    stage: str = "published",
    thread_id: str = "",
    thread_name: str = "",
    silent: bool = False,
) -> dict:
    """Build a Discord embed payload for a PyPI build verification or publish event."""
    pkg = (package or repo.split("/")[-1]).strip()
    ver = (version or "").strip()
    pypi_url = f"https://pypi.org/project/{pkg}/" + (f"{ver.lstrip('vVuU')}/" if ver else "")
    is_verified_only = str(stage or "").strip().lower() == "verified"
    fields = [{"name": "Package", "value": f"[`{pkg}`]({pypi_url})", "inline": True}]
    if ver:
        fields.append({"name": "Version", "value": f"`{ver}`", "inline": True})
    if str(dist_count or "").strip():
        fields.append({"name": "Distributions", "value": str(dist_count).strip(), "inline": True})
    desc = (
        f"Verified distributions for **`{pkg}`** are ready for PyPI publish."
        if is_verified_only
        else f"Package **`{pkg}`** has been published to PyPI."
    )
    if run_url:
        desc += f"\n[View Workflow Run ↗]({run_url})"
    embed = {
        "title": f"[PYPI BUILD VERIFIED] {repo}" if is_verified_only else f"[PYPI PUBLISHED] {repo}",
        "url": run_url or pypi_url if is_verified_only else pypi_url,
        "description": desc,
        "color": 0x10B981,
        "fields": fields,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer": {"text": "AzuWorkflows PyPI Publisher"},
    }
    return apply_discord_delivery_options(
        {"embeds": [embed]}, thread_id=thread_id, thread_name=thread_name, silent=silent,
    )


def build_link_check_failed_payload(
    *,
    repo: str,
    branch: str = "",
    broken_count: str = "",
    run_url: str = "",
    thread_id: str = "",
    thread_name: str = "",
    silent: bool = False,
) -> dict:
    """Build a Discord embed payload when external link checking detects broken URLs."""
    fields = []
    if branch:
        fields.append({"name": "Branch", "value": f"`{branch}`", "inline": True})
    if str(broken_count or "").strip():
        fields.append({"name": "Broken Links", "value": str(broken_count).strip(), "inline": True})
    desc = f"External link check detected broken link(s) in **{repo}**."
    if run_url:
        desc += f"\n[Inspect Link Check Logs ↗]({run_url})"
    embed = {
        "title": f"[BROKEN LINKS] {repo}",
        "url": run_url or f"https://github.com/{repo}",
        "description": desc,
        "color": 0xF59E0B,
        "fields": fields,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer": {"text": "AzuWorkflows Link Checker"},
    }
    return apply_discord_delivery_options(
        {"embeds": [embed]}, thread_id=thread_id, thread_name=thread_name, silent=silent,
    )


def send_webhook(webhook_url: str, payload: dict, *, thread_id: str = "") -> int:
    res = send_discord_webhook(webhook_url, payload, thread_id=thread_id, wait=False)
    return int(res["status"])


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Send CI failure or Pages deploy notification to Discord.")
    parser.add_argument("--event", choices=("failure", "pages_success", "pypi_success", "link_check_failed"), required=True)
    parser.add_argument("--workflow", default=os.environ.get("GITHUB_WORKFLOW", ""))
    parser.add_argument("--page-url", default=os.environ.get("PAGE_URL", ""))
    parser.add_argument("--file-count", default=os.environ.get("SITE_FILE_COUNT", ""))
    parser.add_argument("--total-size", default=os.environ.get("SITE_TOTAL_SIZE", ""))
    parser.add_argument("--package", default=os.environ.get("PACKAGE_NAME", ""))
    parser.add_argument("--version", default=os.environ.get("RELEASE_TAG", ""))
    parser.add_argument("--dist-count", default=os.environ.get("DIST_COUNT", ""))
    parser.add_argument("--stage", choices=("published", "verified"), default="published")
    parser.add_argument("--broken-count", default=os.environ.get("BROKEN_LINK_COUNT", ""))
    parser.add_argument("--reason", default="")
    parser.add_argument("--thread-id", default=os.environ.get("DISCORD_THREAD_ID", ""))
    parser.add_argument("--thread-name", default=os.environ.get("DISCORD_THREAD_NAME", ""))
    parser.add_argument("--silent", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    env = os.environ
    repo = env.get("GITHUB_REPOSITORY", "owner/repo")
    branch = env.get("GITHUB_REF_NAME", "")
    sha = env.get("GITHUB_SHA", "")
    actor = env.get("GITHUB_ACTOR", "")
    server = env.get("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
    run_id = env.get("GITHUB_RUN_ID", "")
    run_url = f"{server}/{repo}/actions/runs/{run_id}" if run_id else ""
    silent = args.silent or env.get("SUPPRESS_NOTIFICATIONS", "").lower() == "true"

    if args.event == "failure":
        payload = build_failure_payload(
            repo=repo, workflow=args.workflow, branch=branch, sha=sha, actor=actor,
            run_url=run_url, reason=args.reason, thread_id=args.thread_id, thread_name=args.thread_name, silent=silent,
        )
    elif args.event == "pypi_success":
        payload = build_pypi_success_payload(
            repo=repo, package=args.package, version=args.version, dist_count=args.dist_count,
            run_url=run_url, stage=args.stage, thread_id=args.thread_id, thread_name=args.thread_name, silent=silent,
        )
    elif args.event == "link_check_failed":
        payload = build_link_check_failed_payload(
            repo=repo, branch=branch, broken_count=args.broken_count,
            run_url=run_url, thread_id=args.thread_id, thread_name=args.thread_name, silent=silent,
        )
    else:
        payload = build_pages_success_payload(
            repo=repo, page_url=args.page_url, branch=branch, sha=sha,
            file_count=args.file_count, total_size=args.total_size, run_url=run_url,
            thread_id=args.thread_id, thread_name=args.thread_name, silent=silent,
        )

    webhook = (env.get("WEBHOOK_URL") or env.get("ALERT_DISCORD_WEBHOOK") or env.get("DISCORD_WEBHOOK") or "").strip()
    if args.dry_run or not webhook:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    try:
        status = send_webhook(webhook, payload, thread_id=args.thread_id)
        print(f"Discord event '{args.event}' sent (HTTP {status}).")
        return 0
    except (HTTPError, URLError, TimeoutError, RuntimeError) as exc:
        print(f"[WARN] Failed to deliver Discord notification: {exc}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
