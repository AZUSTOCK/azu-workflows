"""Local web studio for editing, syncing, and previewing Discord release embeds."""
from __future__ import annotations
import argparse
import json
import os
import re
import subprocess
import sys
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
SCRIPTS_DIR = ROOT / "scripts"
for _p in (str(TOOLS_DIR), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backup_store import BackupStore  # noqa: E402
import discord_release  # noqa: E402
import tool_runtime  # noqa: E402

HTML_PATH = Path(__file__).resolve().with_name("embed_studio.html")
CONFIG_PATH = SCRIPTS_DIR / "discord_embed_config.json"
BACKUP_DIR = Path(__file__).resolve().parent / ".backups"
README_PATH = ROOT / "README.md"
GUIDE_PATH = Path(__file__).resolve().with_name("guides") / "embed_studio.md"
PREVIEW_SVG_PATH = ROOT / "docs" / "discord-release-preview.svg"
MAX_BACKUPS = 15

PALETTE_START = "<!-- STATUS_PALETTE_START -->"
PALETTE_END = "<!-- STATUS_PALETTE_END -->"


def _backup_store() -> BackupStore:
    return BackupStore(
        BACKUP_DIR,
        "discord_embed_config",
        ext=".json",
        max_backups=MAX_BACKUPS,
        name_pattern=r"^discord_embed_config_\d{8}_\d{6}.*\.json$",
    )


def create_backup() -> str | None:
    dst = _backup_store().create(CONFIG_PATH)
    return dst.name if dst is not None else None


_detect_github_slug = tool_runtime.detect_github_slug


def load_tracked_repo_choices() -> list[dict]:
    """Load tracked repository list from tools/.managed_repos.json for the Embed Studio selector."""
    reg_path = Path(__file__).resolve().parent / ".managed_repos.json"
    if not reg_path.is_file():
        return []
    try:
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        entries = data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []
    out = []
    seen = set()
    for e in entries:
        if not isinstance(e, dict):
            continue
        tdir = str(e.get("target_dir") or "").strip()
        rname = str(e.get("repo_name") or (Path(tdir).name if tdir else "")).strip()
        if not rname:
            continue
        full_name = _detect_github_slug(tdir, rname)
        key = full_name.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"repo_name": rname, "full_name": full_name, "target_dir": tdir})
    return out


def list_backups() -> list[dict]:
    items = []
    for path in sorted(_backup_store().list_backups(), key=lambda p: p.name, reverse=True):
        st = path.stat()
        items.append({
            "name": path.name,
            "size": st.st_size,
            "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return items


def build_palette_markdown(cfg: dict) -> str:
    lines = [
        "| Status Tag (`[TAG]`) | Accent Color | Swatch |",
        "| --- | --- | --- |",
    ]
    for tag, hex_color in cfg["colors"].items():
        clean = hex_color.lstrip("#").upper()
        lines.append(
            f"| `{tag}` | `#{clean}` | ![#{clean}](https://img.shields.io/badge/%20-{clean}?style=flat-square) |"
        )
    default_clean = cfg["default_color"].lstrip("#").upper()
    lines.append(
        f"| *(Default / untagged)* | `#{default_clean}` | ![#{default_clean}](https://img.shields.io/badge/%20-{default_clean}?style=flat-square) |"
    )
    return "\n".join(lines)


def sync_docs_from_config(cfg: dict) -> list[str]:
    updated = []
    if README_PATH.is_file():
        text = README_PATH.read_text(encoding="utf-8")
        pattern = re.compile(
            re.escape(PALETTE_START) + r".*?" + re.escape(PALETTE_END),
            re.DOTALL,
        )
        replacement = f"{PALETTE_START}\n{build_palette_markdown(cfg)}\n{PALETTE_END}"
        if pattern.search(text):
            new_text = pattern.sub(replacement, text, count=1)
            tool_runtime.atomic_write_text(README_PATH, new_text)
            updated.append("README.md")

    if PREVIEW_SVG_PATH.is_file():
        svg = PREVIEW_SVG_PATH.read_text(encoding="utf-8")
        accent = cfg["colors"].get("REFACTOR") or cfg["default_color"]
        svg = re.sub(
            r'(<rect x="70" y="48" width="4" height="424" rx="2" fill=")#[0-9A-Fa-f]{6}("/>)',
            rf"\g<1>{accent}\g<2>",
            svg,
        )
        svg = re.sub(
            r'(<path d="M70 54 a6 6 0 0 1 6 -6 h0 v424 h0 a6 6 0 0 1 -6 -6 z" fill=")#[0-9A-Fa-f]{6}("/>)',
            rf"\g<1>{accent}\g<2>",
            svg,
        )
        suffix = cfg["layout"].get("title_suffix", "RELEASE").strip()
        suffix_text = f" {suffix}" if suffix else ""
        svg = re.sub(
            r'(<tspan fill="#F2F3F5">)[^<]*(</tspan>)',
            rf"\g<1>{suffix_text}\g<2>",
            svg,
            count=1,
        )
        tool_runtime.atomic_write_text(PREVIEW_SVG_PATH, svg)
        updated.append("docs/discord-release-preview.svg")
    return updated



def _extract_repo_workflow_context(target_dir: str | Path) -> dict:
    """Extract real repository metadata, workflow inputs, and local log versions without fake defaults."""
    root = Path(target_dir).resolve()
    repo_slug = _detect_github_slug(root, root.name)
    author = ""
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "config", "--get", "user.name"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4,
        )
        if r.returncode == 0 and r.stdout.strip():
            author = r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    if not author and "/" in repo_slug:
        author = repo_slug.split("/", 1)[0]

    wf_fields = {
        "site_url": "",
        "pypi_package": "",
        "docs_url": "",
        "changelog_url": "",
        "banner_url": "",
        "thumbnail_url": "",
        "mention_role_id": "",
        "author_mode": "",
        "author_name": "",
        "author_url": "",
        "author_icon_url": "",
    }
    has_discord_workflow = False
    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir():
        for yf in sorted(wf_dir.glob("*.yml")):
            if yf.name.startswith("reusable-"):
                continue
            try:
                text = yf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if "reusable-discord-release.yml" in text or "discord_release.py" in text:
                has_discord_workflow = True
            for key in list(wf_fields.keys()):
                if wf_fields[key]:
                    continue
                m = re.search(rf"(?m)^[ 	]*{re.escape(key)}[ 	]*:[ 	]*(.+?)[ 	]*$", text)
                if not m:
                    continue
                val = m.group(1).strip()
                if "#" in val and not val.startswith(("http://", "https://")):
                    val = val.split("#", 1)[0].strip()
                val = val.strip('"').strip("'").strip()
                if not val or "${{" in val:
                    continue
                wf_fields[key] = val

    versions = []
    latest = ""
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from scripts.version_log_studio.version_engine import VersionLogEngine
        eng = VersionLogEngine(root, config_store_dir=ROOT / "config" / "projects")
        latest = eng.latest_log_version() or ""
        logs = eng.list_logs() or []
        for item in logs:
            v = str(item.get("version") or "").strip()
            if not v:
                continue
            versions.append({
                "version": v,
                "display_version": str(item.get("display_version") or v),
                "status": str(item.get("status") or ""),
                "date": str(item.get("date") or ""),
                "archived": bool(item.get("archived", False)),
            })
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        pass

    return {
        "target_dir": str(root),
        "repo": repo_slug,
        "author": author,
        "has_discord_workflow": has_discord_workflow,
        "versions": versions,
        "latest": latest,
        **wf_fields,
    }


def _ep_save_config(handler, data: dict) -> None:
    try:
        normalized = discord_release.normalize_config(data.get("config", data))
        create_backup()
        tool_runtime.atomic_write_json(CONFIG_PATH, normalized)
        tool_runtime.send_json(handler, {"ok": True, "config": normalized, "backups": list_backups()})
    except Exception as exc:
        tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _ep_restore_backup(handler, data: dict) -> None:
    name = str(data.get("name") or "").strip()
    if not name or "/" in name or "\\" in name or not name.startswith("discord_embed_config_"):
        tool_runtime.send_json(handler, {"error": "Invalid backup name."}, status=HTTPStatus.BAD_REQUEST)
        return
    target = BACKUP_DIR / name
    if not target.is_file():
        tool_runtime.send_json(handler, {"error": "Backup not found."}, status=HTTPStatus.NOT_FOUND)
        return
    try:
        restored = discord_release.normalize_config(json.loads(target.read_text(encoding="utf-8")))
        create_backup()
        tool_runtime.atomic_write_json(CONFIG_PATH, restored)
        tool_runtime.send_json(handler, {"ok": True, "config": restored, "backups": list_backups()})
    except Exception as exc:
        tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _ep_sync_docs(handler, data: dict) -> None:
    try:
        cfg = discord_release.normalize_config(data.get("config")) if data.get("config") else discord_release.load_config(CONFIG_PATH)
        updated = sync_docs_from_config(cfg)
        tool_runtime.send_json(handler, {"ok": True, "updated": updated})
    except Exception as exc:
        tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _ep_fetch_release(handler, data: dict) -> None:
    repo = str(data.get("repo") or "").strip()
    tag = str(data.get("tag") or "").strip()
    if "/" not in repo:
        tool_runtime.send_json(handler, {"error": "Repository must be in owner/repo format."}, status=HTTPStatus.BAD_REQUEST)
        return
    try:
        rel = discord_release.fetch_release(repo, tag, os.environ.get("GITHUB_TOKEN", ""))
        tool_runtime.send_json(handler, {
            "ok": True,
            "release": {
                "tag": rel.get("tag_name") or "",
                "title": rel.get("name") or "",
                "body": rel.get("body") or "",
                "author": (rel.get("author") or {}).get("login") or "",
                "published_at": rel.get("published_at") or "",
            },
        })
    except HTTPError as err:
        tool_runtime.send_json(handler, {"error": f"GitHub API returned HTTP {err.code}."}, status=HTTPStatus.BAD_GATEWAY)
    except (URLError, TimeoutError) as err:
        tool_runtime.send_json(handler, {"error": f"Network error: {err}"}, status=HTTPStatus.BAD_GATEWAY)


def _ep_preview(handler, data: dict) -> None:
    try:
        cfg = discord_release.normalize_config(data.get("config"))
        sample = data.get("sample") or {}
        repo = str(sample.get("repo") or tool_runtime.detect_github_slug(ROOT) or "owner/repo").strip()
        tag = str(sample.get("tag") or "v1.6.2").strip()
        release = {
            "tag_name": tag,
            "name": str(sample.get("title") or tag),
            "body": str(sample.get("body") or ""),
            "prerelease": bool(sample.get("prerelease", False)),
            "html_url": f"https://github.com/{repo}/releases/tag/{tag}",
            "published_at": str(sample.get("published_at") or "2026-12-01T10:13:00Z"),
            "author": {
                "login": str(sample.get("author") or "org-owner").strip(),
                "avatar_url": str(sample.get("avatar_url") or "").strip(),
            },
        }
        sample_detail = sample.get("detail") if isinstance(sample.get("detail"), dict) else None
        payload = discord_release.build_payload(
            release,
            repo,
            site_url=str(sample.get("site_url") or "").strip(),
            banner_url=str(sample.get("banner_url") or "").strip(),
            pypi_package=str(sample.get("pypi_package") or "").strip(),
            thumbnail_url=str(sample.get("thumbnail_url") or "").strip(),
            docs_url=str(sample.get("docs_url") or "").strip(),
            changelog_url=str(sample.get("changelog_url") or "").strip(),
            mention_role_id=str(sample.get("mention_role_id") or "").strip(),
            author_mode=str(sample.get("author_mode") or "").strip(),
            author_name=str(sample.get("author_name") or "").strip(),
            author_url=str(sample.get("author_url") or "").strip(),
            author_icon_url=str(sample.get("author_icon_url") or "").strip(),
            github_actor=str(sample.get("author") or "").strip(),
            config=cfg,
            detail=sample_detail,
        )
        effective_cfg = discord_release.resolve_config_for_repo(cfg, repo)
        status, summary = discord_release.resolve_summary(
            release["body"],
            release["name"],
            tag,
            layout=effective_cfg["layout"],
            detail=sample_detail,
        )
        embed = payload["embeds"][0]
        parsed_meta = discord_release.parse_changelog_markdown(
            release["body"],
            ignore_fences=bool(effective_cfg["layout"].get("ignore_code_fences", True)),
        )
        tool_runtime.send_json(handler, {
            "ok": True,
            "payload": payload,
            "meta": {
                "status": status,
                "summary": summary,
                "color_hex": f"#{embed['color']:06X}",
                "description_units": discord_release.units(embed["description"]),
                "description_limit": effective_cfg["description_limit"],
                "total_units": discord_release.embed_total_units(embed),
                "total_limit": discord_release.EMBED_MAX_TOTAL,
                "changelog_mode": parsed_meta["mode"],
                "field_count": len(embed.get("fields") or []),
                "is_prerelease": discord_release.is_prerelease(release),
                "skip_prerelease": bool(effective_cfg["layout"].get("skip_prerelease", False)),
            },
        })
    except Exception as exc:
        tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


_VALID_WEBHOOK_PREFIXES = (
    "https://discord.com/api/webhooks/",
    "https://discordapp.com/api/webhooks/",
    "https://canary.discord.com/api/webhooks/",
    "https://ptb.discord.com/api/webhooks/",
)


def _parse_webhook_target(handler, data: dict) -> tuple[str, str, str] | None:
    webhook = str(data.get("webhook_url") or "").strip()
    if not webhook.startswith(_VALID_WEBHOOK_PREFIXES):
        tool_runtime.send_json(
            handler,
            {"error": "Please enter a valid Discord webhook URL (https://discord.com/api/webhooks/...)."},
            status=HTTPStatus.BAD_REQUEST,
        )
        return None
    return (
        webhook,
        str(data.get("thread_id") or "").strip(),
        str(data.get("message_id") or "").strip(),
    )


def _run_webhook_request(handler, action) -> None:
    try:
        tool_runtime.send_json(handler, action())
    except RuntimeError as err:
        tool_runtime.send_json(handler, {"error": str(err)}, status=HTTPStatus.BAD_GATEWAY)
    except (URLError, TimeoutError) as err:
        tool_runtime.send_json(handler, {"error": f"Network error: {err}"}, status=HTTPStatus.BAD_GATEWAY)


def _ep_test_webhook(handler, data: dict) -> None:
    parsed = _parse_webhook_target(handler, data)
    if parsed is None:
        return
    webhook, thread_id, message_id = parsed
    payload = data.get("payload")
    if not isinstance(payload, dict):
        tool_runtime.send_json(handler, {"error": "Invalid payload."}, status=HTTPStatus.BAD_REQUEST)
        return

    def _send() -> dict:
        res = discord_release.send_discord_webhook(
            webhook, payload, thread_id=thread_id, message_id=message_id, wait=True, timeout=15, opener=urlopen,
        )
        return {"ok": True, "status": res["status"], "message_id": res.get("message_id", "")}

    _run_webhook_request(handler, _send)


def _ep_delete_webhook_message(handler, data: dict) -> None:
    parsed = _parse_webhook_target(handler, data)
    if parsed is None:
        return
    webhook, thread_id, message_id = parsed
    if not message_id or not message_id.isdigit():
        tool_runtime.send_json(
            handler,
            {"error": "A valid numeric Discord message_id is required."},
            status=HTTPStatus.BAD_REQUEST,
        )
        return

    def _delete() -> dict:
        res = discord_release.delete_discord_webhook_message(
            webhook, message_id, thread_id=thread_id, timeout=15, opener=urlopen,
        )
        return {"ok": True, "status": int(res["status"]), "message_id": message_id}

    _run_webhook_request(handler, _delete)


def _ep_repo_context(handler, data: dict) -> None:
    target_dir = str(data.get("target_dir") or "").strip() or str(ROOT)
    if not Path(target_dir).is_dir():
        tool_runtime.send_json(handler, {"error": "Local repository folder not found."}, status=HTTPStatus.BAD_REQUEST)
        return
    try:
        ctx = _extract_repo_workflow_context(target_dir)
        tool_runtime.send_json(handler, {"ok": True, "context": ctx})
    except Exception as exc:
        tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _ep_load_local_log(handler, data: dict) -> None:
    target_dir = str(data.get("target_dir") or "").strip() or str(ROOT)
    req_ver = str(data.get("version") or "").strip()
    if not Path(target_dir).is_dir():
        tool_runtime.send_json(handler, {"error": "Local repository folder not found."}, status=HTTPStatus.BAD_REQUEST)
        return
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from scripts.version_log_studio.version_engine import VersionLogEngine
        eng = VersionLogEngine(target_dir, config_store_dir=ROOT / "config" / "projects")
        ver = req_ver or eng.latest_log_version()
        if not ver:
            tool_runtime.send_json(handler, {"error": "No local release logs found in this repository."}, status=HTTPStatus.NOT_FOUND)
            return
        log_data = eng.read_log(ver)
        detail = log_data.get("detail") or {}
        status_val = str(detail.get("status") or "").strip().upper()
        desc_val = str(detail.get("discord_description") or detail.get("description") or "").strip()
        from scripts.log_utils import assemble_release_body
        md_raw = str(log_data.get("markdown") or "").strip()
        body = assemble_release_body(md_raw, status=status_val, summary=desc_val)
        display_ver = str(detail.get("version") or ver).strip() or ver
        title = f"[{status_val}] {desc_val}".strip() if status_val and desc_val else display_ver
        tool_runtime.send_json(handler, {
            "ok": True,
            "release": {
                "repo": _detect_github_slug(target_dir, Path(target_dir).name),
                "tag": display_ver,
                "folder_version": ver,
                "title": title,
                "body": body,
                "detail": detail,
                "prerelease": bool(detail.get("prerelease", False)),
            },
        })
    except Exception as exc:
        tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


_EMBED_POST_ROUTES = {
    "/api/config": _ep_save_config,
    "/api/backups/restore": _ep_restore_backup,
    "/api/sync-docs": _ep_sync_docs,
    "/api/fetch-release": _ep_fetch_release,
    "/api/preview": _ep_preview,
    "/api/test-webhook": _ep_test_webhook,
    "/api/delete-webhook-message": _ep_delete_webhook_message,
    "/api/repo-context": _ep_repo_context,
    "/api/load-local-log": _ep_load_local_log,
}


def handle_embed_post(handler, path: str, data: dict) -> bool:
    """Shared POST dispatcher for Embed Studio endpoints (used by embed_studio and init_workflow)."""
    fn = _EMBED_POST_ROUTES.get(path)
    if fn is None:
        return False
    fn(handler, data)
    return True


def make_handler():
    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            req_path = parsed.path
            state = getattr(self.server, "_auto_close_state", None)
            if state is not None:
                tool_runtime.record_heartbeat(state)
            if tool_runtime.serve_ui_asset(self, req_path, ROOT):
                return
            if req_path in ("/", "/index.html"):
                body = tool_runtime.inject_shared_ui(HTML_PATH.read_bytes(), ROOT)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path == "/api/config":
                tool_runtime.send_json(self, {
                    "config": discord_release.load_config(CONFIG_PATH),
                    "config_path": str(CONFIG_PATH.relative_to(ROOT).as_posix()),
                    "backups": list_backups(),
                    "tracked_repos": load_tracked_repo_choices(),
                })
                return
            if tool_runtime.dispatch_common_tool_get(
                self, req_path, parse_qs(parsed.query), guide_path=GUIDE_PATH
            ):
                return
            if req_path == "/api/versions":
                tool_runtime.send_json(self, tool_runtime.resolve_repo_versions(ROOT, {
                    "tool": ["embed_studio.bat", "tools/embed_studio.py", "tools/embed_studio.html", "tools/embed_studio_assets", "tools/tool_runtime.py"],
                    "guide": ["tools/GUIDE.md"],
                }))
                return
            if req_path == "/api/backups":
                tool_runtime.send_json(self, {"backups": list_backups()})
                return
            tool_runtime.send_json(self, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self):
            if not tool_runtime.guard_local_post(self):
                return
            req_path = urlsplit(self.path).path
            state = getattr(self.server, "_auto_close_state", None)
            if tool_runtime.handle_auto_close_post(self, req_path, state):
                return
            if state is not None:
                tool_runtime.record_heartbeat(state)
            try:
                data = tool_runtime.read_json(self)
            except ValueError as exc:
                tool_runtime.send_json(self, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if handle_embed_post(self, req_path, data):
                return

            tool_runtime.send_json(self, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    return StudioHandler


def main():
    parser = argparse.ArgumentParser(description="Launch the local Discord Embed Studio.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Preferred port (default: 8765)")
    parser.add_argument("--no-browser", "--no-open", dest="no_browser", action="store_true", help="Do not open a browser tab automatically")
    args = parser.parse_args()

    port = tool_runtime.find_open_port(args.host, args.port)
    url = f"http://{args.host}:{port}/"
    server = ThreadingHTTPServer((args.host, port), make_handler())
    print(f"AzuWorkflows Embed Studio running at {url}")
    print(f"Editing: {CONFIG_PATH}")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        state = tool_runtime.make_auto_close_state()
        server._auto_close_state = state
        tool_runtime.start_auto_close_watchdog(server, state, "Embed Studio")
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Embed Studio...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
