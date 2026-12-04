"""Local web studio for editing, syncing, and previewing Discord release embeds."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
SCRIPTS_DIR = ROOT / "scripts"
for _p in (str(TOOLS_DIR), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import discord_release  # noqa: E402
import tool_runtime  # noqa: E402

HTML_PATH = Path(__file__).resolve().with_name("embed_studio.html")
CONFIG_PATH = SCRIPTS_DIR / "discord_embed_config.json"
BACKUP_DIR = Path(__file__).resolve().parent / ".backups"
README_PATH = ROOT / "README.md"
GUIDE_PATH = Path(__file__).resolve().with_name("GUIDE.md")
PREVIEW_SVG_PATH = ROOT / "docs" / "discord-release-preview.svg"
MAX_BACKUPS = 15

PALETTE_START = "<!-- STATUS_PALETTE_START -->"
PALETTE_END = "<!-- STATUS_PALETTE_END -->"


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def atomic_write_json(path: Path, data: dict) -> None:
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def create_backup() -> str | None:
    if not CONFIG_PATH.is_file():
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    name = f"discord_embed_config_{stamp}.json"
    (BACKUP_DIR / name).write_bytes(CONFIG_PATH.read_bytes())
    tool_runtime.prune_old_backups(BACKUP_DIR, r"^discord_embed_config_\d{8}_\d{6}.*\.json$", keep=MAX_BACKUPS)
    return name


_detect_github_slug = tool_runtime.detect_github_slug


def load_tracked_repo_choices() -> list[dict]:
    """從 tools/.managed_repos.json 載入已追蹤專案清單，供 Embed Studio 選單使用。"""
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
    if not BACKUP_DIR.is_dir():
        return []
    items = []
    for path in sorted(BACKUP_DIR.glob("discord_embed_config_*.json"), reverse=True):
        items.append({
            "name": path.name,
            "size": path.stat().st_size,
            "modified": datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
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
            atomic_write_text(README_PATH, new_text)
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
        atomic_write_text(PREVIEW_SVG_PATH, svg)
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
            capture_output=True, text=True, timeout=4,
        )
        if r.returncode == 0 and r.stdout.strip():
            author = r.stdout.strip()
    except Exception:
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
    except Exception:
        pass

    return {
        "repo": repo_slug,
        "author": author,
        "has_discord_workflow": has_discord_workflow,
        "versions": versions,
        "latest": latest,
        **wf_fields,
    }


def handle_embed_post(handler, path: str, data: dict) -> bool:
    """Shared POST dispatcher for Embed Studio endpoints (used by embed_studio and init_workflow)."""
    if path == "/api/config":
        try:
            normalized = discord_release.normalize_config(data.get("config", data))
            create_backup()
            atomic_write_json(CONFIG_PATH, normalized)
            tool_runtime.send_json(handler, {"ok": True, "config": normalized, "backups": list_backups()})
        except Exception as exc:
            tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/backups/restore":
        name = str(data.get("name") or "").strip()
        if not name or "/" in name or "\\" in name or not name.startswith("discord_embed_config_"):
            tool_runtime.send_json(handler, {"error": "Invalid backup name."}, status=HTTPStatus.BAD_REQUEST)
            return True
        target = BACKUP_DIR / name
        if not target.is_file():
            tool_runtime.send_json(handler, {"error": "Backup not found."}, status=HTTPStatus.NOT_FOUND)
            return True
        try:
            restored = discord_release.normalize_config(json.loads(target.read_text(encoding="utf-8")))
            create_backup()
            atomic_write_json(CONFIG_PATH, restored)
            tool_runtime.send_json(handler, {"ok": True, "config": restored, "backups": list_backups()})
        except Exception as exc:
            tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/sync-docs":
        try:
            cfg = discord_release.normalize_config(data.get("config")) if data.get("config") else discord_release.load_config(CONFIG_PATH)
            updated = sync_docs_from_config(cfg)
            tool_runtime.send_json(handler, {"ok": True, "updated": updated})
        except Exception as exc:
            tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/fetch-release":
        repo = str(data.get("repo") or "").strip()
        tag = str(data.get("tag") or "").strip()
        if "/" not in repo:
            tool_runtime.send_json(handler, {"error": "Repository must be in owner/repo format."}, status=HTTPStatus.BAD_REQUEST)
            return True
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
        return True

    if path == "/api/preview":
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
            )
            status, summary = discord_release.parse_summary(
                release["body"], release["name"], tag, layout=cfg["layout"]
            )
            embed = payload["embeds"][0]
            effective_cfg = discord_release.resolve_config_for_repo(cfg, repo)
            tool_runtime.send_json(handler, {
                "ok": True,
                "payload": payload,
                "meta": {
                    "status": status,
                    "summary": summary,
                    "color_hex": f"#{embed['color']:06X}",
                    "description_units": discord_release.units(embed["description"]),
                    "description_limit": cfg["description_limit"],
                    "is_prerelease": discord_release.is_prerelease(release),
                    "skip_prerelease": bool(effective_cfg["layout"].get("skip_prerelease", False)),
                },
            })
        except Exception as exc:
            tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/test-webhook":
        webhook = str(data.get("webhook_url") or "").strip()
        payload = data.get("payload")
        if not webhook.startswith(("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")):
            tool_runtime.send_json(
                handler,
                {"error": "Please enter a valid Discord webhook URL (https://discord.com/api/webhooks/...)."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return True
        if not isinstance(payload, dict):
            tool_runtime.send_json(handler, {"error": "Invalid payload."}, status=HTTPStatus.BAD_REQUEST)
            return True
        try:
            req = Request(
                webhook,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
            )
            with urlopen(req, timeout=15) as resp:
                tool_runtime.send_json(handler, {"ok": True, "status": resp.status})
        except HTTPError as err:
            tool_runtime.send_json(handler, {"error": f"Discord returned HTTP {err.code}."}, status=HTTPStatus.BAD_GATEWAY)
        except (URLError, TimeoutError) as err:
            tool_runtime.send_json(handler, {"error": f"Network error: {err}"}, status=HTTPStatus.BAD_GATEWAY)
        return True

    if path == "/api/repo-context":
        target_dir = str(data.get("target_dir") or "").strip() or str(ROOT)
        if not Path(target_dir).is_dir():
            tool_runtime.send_json(handler, {"error": "Local repository folder not found."}, status=HTTPStatus.BAD_REQUEST)
            return True
        try:
            ctx = _extract_repo_workflow_context(target_dir)
            tool_runtime.send_json(handler, {"ok": True, "context": ctx})
        except Exception as exc:
            tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/load-local-log":
        target_dir = str(data.get("target_dir") or "").strip()
        req_ver = str(data.get("version") or "").strip()
        if not target_dir or not Path(target_dir).is_dir():
            tool_runtime.send_json(handler, {"error": "Local repository folder not found."}, status=HTTPStatus.BAD_REQUEST)
            return True
        try:
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from scripts.version_log_studio.version_engine import VersionLogEngine
            eng = VersionLogEngine(target_dir, config_store_dir=ROOT / "config" / "projects")
            ver = req_ver or eng.latest_log_version()
            if not ver:
                tool_runtime.send_json(handler, {"error": "No local release logs found in this repository."}, status=HTTPStatus.NOT_FOUND)
                return True
            log_data = eng.read_log(ver)
            detail = log_data.get("detail") or {}
            status_val = str(detail.get("status") or "").strip().upper()
            desc_val = str(detail.get("discord_description") or detail.get("description") or "").strip()
            md_raw = str(log_data.get("markdown") or "").strip()
            body = md_raw
            if status_val and desc_val and not re.match(r"^#{1,3}\s+\[", md_raw):
                body = f"## [{status_val}] {desc_val}\n\n{md_raw}".strip()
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
                    "prerelease": bool(detail.get("prerelease", False)),
                },
            })
        except Exception as exc:
            tool_runtime.send_json(handler, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True

    return False


def make_handler():
    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            state = getattr(self.server, "_auto_close_state", None)
            if state is not None:
                tool_runtime.record_heartbeat(state)
            if self.path in ("/", "/index.html"):
                body = tool_runtime.inject_shared_ui(HTML_PATH.read_bytes(), ROOT)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if self.path == "/api/config":
                tool_runtime.send_json(self, {
                    "config": discord_release.load_config(CONFIG_PATH),
                    "config_path": str(CONFIG_PATH.relative_to(ROOT).as_posix()),
                    "backups": list_backups(),
                    "tracked_repos": load_tracked_repo_choices(),
                })
                return
            if self.path.split("?", 1)[0] == "/api/guide":
                from urllib.parse import parse_qs, urlsplit
                qs = parse_qs(urlsplit(self.path).query)
                req_lang = (qs.get("lang") or [""])[0]
                gp = tool_runtime.resolve_localized_guide(GUIDE_PATH, req_lang) or GUIDE_PATH
                content = gp.read_text(encoding="utf-8") if gp.is_file() else "# Guide not found"
                tool_runtime.send_json(self, {"ok": True, "path": f"tools/{gp.name}", "content": content})
                return
            if self.path == "/api/versions":
                tool_runtime.send_json(self, tool_runtime.resolve_repo_versions(ROOT, {
                    "tool": ["embed_studio.bat", "tools/embed_studio.py", "tools/embed_studio.html", "tools/tool_runtime.py"],
                    "guide": ["tools/GUIDE.md"],
                }))
                return
            if self.path == "/api/backups":
                tool_runtime.send_json(self, {"backups": list_backups()})
                return
            if self.path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
                return
            tool_runtime.send_json(self, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self):
            state = getattr(self.server, "_auto_close_state", None)
            if tool_runtime.handle_auto_close_post(self, self.path, state):
                return
            if state is not None:
                tool_runtime.record_heartbeat(state)
            try:
                data = tool_runtime.read_json(self)
            except ValueError as exc:
                tool_runtime.send_json(self, {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if handle_embed_post(self, self.path, data):
                return

            tool_runtime.send_json(self, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    return StudioHandler


def main():
    parser = argparse.ArgumentParser(description="Launch the local Discord Embed Studio.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Preferred port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser tab automatically")
    args = parser.parse_args()

    port = tool_runtime.find_open_port(args.host, args.port)
    url = f"http://{args.host}:{port}/"
    server = ThreadingHTTPServer((args.host, port), make_handler())
    print(f"azu-workflows Embed Studio running at {url}")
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
