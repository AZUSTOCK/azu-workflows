"""Render and deliver a GitHub release using the configurable Discord embed layout."""
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

CONFIG_PATH = Path(__file__).resolve().with_name("discord_embed_config.json")

DEFAULT_CONFIG = {
    "default_color": "#44D4BE",
    "description_limit": 4000,
    "colors": {
        "NEW": "#EF4444", "LATEST": "#EF4444", "MAJOR": "#E11D48",
        "HOTFIX": "#FF5722", "BUG": "#FF5722", "WIP": "#F59E0B",
        "FEATURE": "#10B981", "STABLE": "#06B6D4", "UPDATED": "#38BDF8",
        "PATCH": "#38BDF8", "DEV": "#3B82F6", "REFACTOR": "#6366F1",
        "OC": "#A855F7", "FANART": "#EB4D9C", "ARCHIVED": "#9CA3AF",
    },
    "layout": {
        "title_suffix": "RELEASE",
        "show_repo_subtitle": True,
        "show_author": True,
        "author_mode": "actor",
        "author_name": "",
        "author_url": "",
        "author_icon_url": "",
        "show_timestamp": True,
        "website_label": "Visit Website ↗",
        "repo_label": "View Repo ↗",
        "pypi_label": "PyPI",
        "docs_label": "Docs",
        "changelog_label": "Changelog",
        "link_separator": " · ",
        "footer_template": "Version {tag}",
        "summary_heading_prefix": "### ",
        "fallback_to_title": True,
        "ignore_code_fences": True,
        "allow_plain_text_tag": True,
        "include_bullets": False,
        "max_bullets": 5,
        "mention_tags": ["MAJOR", "HOTFIX"],
        "prerelease_title_suffix": "PRE-RELEASE",
        "prerelease_color": "#F59E0B",
        "prerelease_footer_template": "Pre-release · Version {tag}",
        "suppress_mention_on_prerelease": True,
        "skip_prerelease": False,
    },
}

HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t]+|(?=\*\*\[))(.+?)\s*$")
STATUS = re.compile(r"^\[([A-Za-z][A-Za-z0-9_-]*)\][ \t]*(.*)$")
BULLET = re.compile(r"^ {0,2}[-*•][ \t]+(.+?)\s*$")
FENCE = re.compile(r"^ {0,3}(~{3,}|`{3,})(.*)$")
HEX_COLOR_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")
ROLE_ID_RE = re.compile(r"^[0-9]{15,22}$")
PRERELEASE_TAG_RE = re.compile(r"(?:^|[-._])(alpha|beta|rc|pre|dev)(?:[-._0-9]*)$", re.I)


def is_prerelease(release):
    """Return True if the GitHub release is flagged as prerelease or has a prerelease tag suffix."""
    if not isinstance(release, dict):
        return False
    if bool(release.get("prerelease")):
        return True
    tag = str(release.get("tag_name") or "").strip()
    return bool(tag and PRERELEASE_TAG_RE.search(tag))


def parse_hex_color(value, fallback=0x44D4BE):
    if isinstance(value, int):
        return max(0, min(0xFFFFFF, value))
    text = str(value or "").strip()
    if HEX_COLOR_RE.match(text):
        return int(text.lstrip("#"), 16)
    return fallback


def normalize_config(raw=None):
    raw = raw if isinstance(raw, dict) else {}
    merged = {
        "default_color": str(raw.get("default_color") or DEFAULT_CONFIG["default_color"]).strip(),
        "description_limit": int(raw.get("description_limit") or DEFAULT_CONFIG["description_limit"]),
        "colors": {},
        "layout": dict(DEFAULT_CONFIG["layout"]),
    }
    raw_colors = raw.get("colors") if isinstance(raw.get("colors"), dict) else DEFAULT_CONFIG["colors"]
    for key, val in raw_colors.items():
        clean_key = str(key).strip().upper()
        clean_val = str(val).strip()
        if clean_key and HEX_COLOR_RE.match(clean_val):
            merged["colors"][clean_key] = "#" + clean_val.lstrip("#").upper()
    if not HEX_COLOR_RE.match(merged["default_color"]):
        merged["default_color"] = DEFAULT_CONFIG["default_color"]
    else:
        merged["default_color"] = "#" + merged["default_color"].lstrip("#").upper()
    merged["description_limit"] = max(256, min(4096, merged["description_limit"]))

    raw_layout = raw.get("layout") if isinstance(raw.get("layout"), dict) else {}
    for key, default_val in DEFAULT_CONFIG["layout"].items():
        if key not in raw_layout:
            continue
        val = raw_layout[key]
        if isinstance(default_val, bool):
            merged["layout"][key] = bool(val)
        elif isinstance(default_val, int):
            try:
                merged["layout"][key] = max(1, min(20, int(val)))
            except (TypeError, ValueError):
                merged["layout"][key] = default_val
        elif isinstance(default_val, list):
            items = val if isinstance(val, list) else str(val).split(",")
            merged["layout"][key] = [
                str(item).strip().upper() for item in items if str(item).strip()
            ]
        elif key == "prerelease_color":
            cval = str(val or "").strip()
            merged["layout"][key] = ("#" + cval.lstrip("#").upper()) if HEX_COLOR_RE.match(cval) else ""
        else:
            merged["layout"][key] = str(val)
    raw_overrides = raw.get("repo_overrides") if isinstance(raw.get("repo_overrides"), dict) else {}
    overrides = {}
    for repo_key, ov in raw_overrides.items():
        clean_repo = str(repo_key).strip()
        if not clean_repo or not isinstance(ov, dict):
            continue
        norm_ov = {}
        if ov.get("default_color") and HEX_COLOR_RE.match(str(ov["default_color"]).strip()):
            norm_ov["default_color"] = "#" + str(ov["default_color"]).strip().lstrip("#").upper()
        if ov.get("description_limit") is not None:
            try:
                norm_ov["description_limit"] = max(256, min(4096, int(ov["description_limit"])))
            except (TypeError, ValueError):
                pass
        if isinstance(ov.get("colors"), dict):
            ov_colors = {}
            for ck, cv in ov["colors"].items():
                k2, v2 = str(ck).strip().upper(), str(cv).strip()
                if k2 and HEX_COLOR_RE.match(v2):
                    ov_colors[k2] = "#" + v2.lstrip("#").upper()
            if ov_colors:
                norm_ov["colors"] = ov_colors
        if isinstance(ov.get("layout"), dict):
            ov_layout = {}
            for lk, default_val in DEFAULT_CONFIG["layout"].items():
                if lk not in ov["layout"]:
                    continue
                lv = ov["layout"][lk]
                if isinstance(default_val, bool):
                    ov_layout[lk] = bool(lv)
                elif isinstance(default_val, int):
                    try:
                        ov_layout[lk] = max(1, min(20, int(lv)))
                    except (TypeError, ValueError):
                        pass
                elif isinstance(default_val, list):
                    items = lv if isinstance(lv, list) else str(lv).split(",")
                    ov_layout[lk] = [str(i).strip().upper() for i in items if str(i).strip()]
                elif lk == "prerelease_color":
                    cval = str(lv or "").strip()
                    ov_layout[lk] = ("#" + cval.lstrip("#").upper()) if HEX_COLOR_RE.match(cval) else ""
                else:
                    ov_layout[lk] = str(lv)
            if ov_layout:
                norm_ov["layout"] = ov_layout
        overrides[clean_repo] = norm_ov
    merged["repo_overrides"] = overrides
    return merged


def resolve_config_for_repo(cfg: dict, repo: str = "") -> dict:
    """Merge per-repo override (matching full 'owner/repo' or short 'repo' case-insensitively) onto global config."""
    base = normalize_config(cfg)
    overrides = base.get("repo_overrides") or {}
    if not repo or not overrides:
        return base
    repo_clean = str(repo).strip().lower()
    short_name = repo_clean.split("/")[-1]
    matched = None
    for key, ov in overrides.items():
        if key.lower() == repo_clean:
            matched = ov
            break
    if matched is None:
        for key, ov in overrides.items():
            if "/" not in key and key.lower() == short_name:
                matched = ov
                break
    if not matched:
        return base
    merged = {
        "default_color": matched.get("default_color", base["default_color"]),
        "description_limit": matched.get("description_limit", base["description_limit"]),
        "colors": {**base["colors"], **(matched.get("colors") or {})},
        "layout": {**base["layout"], **(matched.get("layout") or {})},
        "repo_overrides": overrides,
    }
    return merged


def load_config(path=CONFIG_PATH):
    try:
        if Path(path).is_file():
            return normalize_config(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return normalize_config(DEFAULT_CONFIG)


def clean_heading(line):
    heading = HEADING.match(line)
    text = heading.group(1) if heading else line.strip()
    text = re.sub(r"[ \t]+#+[ \t]*$", "", text).strip()
    for marker in ("**", "__"):
        if text.startswith(marker):
            end = text.find(marker, len(marker))
            if end != -1:
                return (text[len(marker):end] + text[end + len(marker):]).strip()
    return text


def tagged(text):
    match = STATUS.match(text)
    if match and match[2].strip():
        status = match[1].upper()
        return status, f"[{status}] {match[2].strip()}"
    return None


def iter_unmasked_lines(body, ignore_fences=True):
    fence = ""
    for line in body.lstrip("\ufeff").splitlines():
        if ignore_fences:
            mark = FENCE.match(line)
            if mark:
                marker, tail = mark.groups()
                if not fence:
                    fence = marker
                    continue
                if marker[0] == fence[0] and len(marker) >= len(fence) and not tail.strip():
                    fence = ""
                    continue
            if fence:
                continue
        yield line


def parse_summary(body, title, tag, layout=None):
    layout = layout or DEFAULT_CONFIG["layout"]
    ignore_fences = bool(layout.get("ignore_code_fences", True))
    allow_plain = bool(layout.get("allow_plain_text_tag", True))
    fallback_to_title = bool(layout.get("fallback_to_title", True))

    plain = None
    for line in iter_unmasked_lines(body, ignore_fences=ignore_fences):
        candidate = tagged(clean_heading(line))
        if candidate:
            if HEADING.match(line):
                return candidate
            if allow_plain and plain is None and not line.startswith(("    ", "\t")):
                plain = candidate
    if plain:
        return plain
    if fallback_to_title:
        fallback = clean_heading(title)
        if fallback and fallback != tag:
            return tagged(fallback) or ("", fallback)
    return "", ""


def extract_bullets(body, max_bullets=5, ignore_fences=True):
    bullets = []
    for line in iter_unmasked_lines(body, ignore_fences=ignore_fences):
        match = BULLET.match(line)
        if match:
            item = match.group(1).strip()
            if item:
                bullets.append(f"- {item}")
                if len(bullets) >= max_bullets:
                    break
    return bullets


def units(text):
    return len(text.encode("utf-16-le")) // 2


def truncate(text, limit):
    encoded = text.encode("utf-16-le")
    if len(encoded) <= 2 * limit:
        return text
    if limit < 3:
        return "." * limit
    return encoded[:2 * (limit - 3)].decode("utf-16-le", errors="ignore") + "..."


def resolve_embed_author(
    release,
    repo,
    layout,
    *,
    author_mode="",
    author_name="",
    author_url="",
    author_icon_url="",
    github_actor="",
):
    """Resolve Discord embed author dict from per-repo overrides, global defaults, or actor/owner."""
    mode = str(author_mode or layout.get("author_mode") or "actor").strip().lower()
    eff_name = str(author_name or layout.get("author_name") or "").strip()
    eff_url = str(author_url or layout.get("author_url") or "").strip()
    eff_icon = str(author_icon_url or layout.get("author_icon_url") or "").strip()
    repo_s = str(repo or "").strip()
    repo_owner = repo_s.split("/", 1)[0].strip() if "/" in repo_s else ""

    if mode == "custom" or eff_name:
        name = eff_name or repo_owner
        if not name:
            return None
        res = {"name": name}
        if eff_url:
            res["url"] = eff_url
        if eff_icon:
            res["icon_url"] = eff_icon
        elif eff_url.startswith("https://github.com/"):
            handle = eff_url.rstrip("/").split("/")[-1]
            if handle:
                res["icon_url"] = f"https://github.com/{handle}.png"
        return res

    if mode == "owner":
        if repo_owner:
            return {
                "name": repo_owner,
                "url": f"https://github.com/{repo_owner}",
                "icon_url": f"https://github.com/{repo_owner}.png",
            }
        # Local repo without GitHub remote: fall back to git actor if valid, else plain name without broken GitHub URL
        actor_fb = str(github_actor or "").strip()
        if actor_fb and not actor_fb.endswith("[bot]"):
            return {
                "name": actor_fb,
                "url": f"https://github.com/{actor_fb}",
                "icon_url": f"https://github.com/{actor_fb}.png",
            }
        return {"name": repo_s} if repo_s else None

    if mode == "release":
        author = release.get("author") or {}
        login = str(author.get("login") or "").strip()
        if not login:
            return None
        res = {"name": login}
        if author.get("html_url"):
            res["url"] = author["html_url"]
        if author.get("avatar_url"):
            res["icon_url"] = author["avatar_url"]
        return res

    # Default "actor": prefer real GitHub pusher/actor, falling back to repo owner if bot or empty
    actor = str(github_actor or "").strip()
    if not actor or actor.endswith("[bot]"):
        rel_login = str((release.get("author") or {}).get("login") or "").strip()
        if rel_login and not rel_login.endswith("[bot]"):
            actor = rel_login
        else:
            actor = repo_owner
    if not actor:
        return None
    return {
        "name": actor,
        "url": f"https://github.com/{actor}",
        "icon_url": f"https://github.com/{actor}.png",
    }


def build_payload(
    release,
    repo,
    site_url="",
    banner_url="",
    pypi_package="",
    thumbnail_url="",
    docs_url="",
    changelog_url="",
    mention_role_id="",
    author_mode="",
    author_name="",
    author_url="",
    author_icon_url="",
    github_actor="",
    config=None,
):
    raw_cfg = normalize_config(config) if config is not None else load_config()
    cfg = resolve_config_for_repo(raw_cfg, repo)
    layout = cfg["layout"]
    color_map = {k: parse_hex_color(v) for k, v in cfg["colors"].items()}
    default_color = parse_hex_color(cfg["default_color"])
    desc_limit = cfg["description_limit"]

    tag = (release.get("tag_name") or "").strip()
    if release.get("draft") or not tag:
        raise ValueError("A published release with a tag is required.")
    url = release.get("html_url") or f"https://github.com/{repo}/releases/tag/{quote(tag, safe='')}"
    body = release.get("body") or ""
    status, summary = parse_summary(body, release.get("name") or tag, tag, layout=layout)

    prerelease = is_prerelease(release)
    if prerelease:
        title_suffix = (layout.get("prerelease_title_suffix") or layout.get("title_suffix", "RELEASE")).strip()
    else:
        title_suffix = layout.get("title_suffix", "RELEASE").strip()
    title_line = f"## [{tag}]({url})" + (f" {title_suffix}" if title_suffix else "")
    header = title_line + (f"\n-# {repo}" if layout.get("show_repo_subtitle", True) else "")

    links = []
    if site_url:
        clean_site = site_url.rstrip("/")
        if re.match(r"^https?://(?:www\.)?github\.com/[^/\s]+/[^/\s#?]+$", clean_site, re.IGNORECASE):
            repo_label = layout.get("repo_label", "View Repo ↗") or "View Repo ↗"
            links.append(f"[{repo_label}]({clean_site})")
        else:
            website_label = layout.get("website_label", "Visit Website ↗") or "Visit Website ↗"
            links.append(f"[{website_label}]({clean_site}/?v={quote(tag, safe='')})")
    if pypi_package:
        pypi_label = layout.get("pypi_label", "PyPI") or "PyPI"
        links.append(f"[{pypi_label}](https://pypi.org/project/{quote(pypi_package, safe='')}/)")
    if docs_url:
        docs_label = layout.get("docs_label", "Docs") or "Docs"
        links.append(f"[{docs_label}]({docs_url})")
    if changelog_url:
        changelog_label = layout.get("changelog_label", "Changelog") or "Changelog"
        links.append(f"[{changelog_label}]({changelog_url})")

    sep = layout.get("link_separator", " · ")
    footer_links = "\n" + sep.join(links) if links else ""

    room = desc_limit - units(header + footer_links)
    if room < 0:
        raise ValueError("The release header and links exceed the description limit.")

    summary_prefix = layout.get("summary_heading_prefix", "### ")
    prefix_units = units("\n" + summary_prefix)
    if summary and room > prefix_units:
        summary_block = "\n" + summary_prefix + truncate(summary, room - prefix_units)
        header += summary_block
        room = desc_limit - units(header + footer_links)

    if layout.get("include_bullets", False) and room > 4:
        bullets = extract_bullets(
            body,
            max_bullets=int(layout.get("max_bullets", 5)),
            ignore_fences=bool(layout.get("ignore_code_fences", True)),
        )
        if bullets:
            bullet_block = "\n" + "\n".join(bullets)
            header += truncate(bullet_block, room)

    if prerelease and str(layout.get("prerelease_footer_template") or "").strip():
        footer_template = str(layout.get("prerelease_footer_template"))
    else:
        footer_template = layout.get("footer_template", "Version {tag}")
    footer_text = footer_template.replace("{tag}", tag).replace("{repo}", repo).replace("{status}", status)

    embed_color = color_map.get(status, default_color)
    pre_color_raw = str(layout.get("prerelease_color") or "").strip()
    if prerelease and HEX_COLOR_RE.match(pre_color_raw):
        embed_color = parse_hex_color(pre_color_raw, embed_color)

    embed = {
        "description": header + footer_links,
        "color": embed_color,
    }
    if footer_text.strip():
        embed["footer"] = {"text": footer_text}
    if layout.get("show_timestamp", True):
        embed["timestamp"] = release.get("published_at") or release.get("created_at") or datetime.now(timezone.utc).isoformat()
    if layout.get("show_author", True):
        resolved_author = resolve_embed_author(
            release,
            repo,
            layout,
            author_mode=author_mode,
            author_name=author_name,
            author_url=author_url,
            author_icon_url=author_icon_url,
            github_actor=github_actor,
        )
        if resolved_author:
            embed["author"] = resolved_author
    if thumbnail_url:
        embed["thumbnail"] = {"url": thumbnail_url}
    if banner_url:
        embed["image"] = {"url": banner_url}

    payload = {"allowed_mentions": {"parse": []}, "embeds": [embed]}
    role_id = str(mention_role_id or "").strip()
    mention_tags = set(layout.get("mention_tags") or [])
    suppress_pre_mention = prerelease and bool(layout.get("suppress_mention_on_prerelease", True))
    if role_id and ROLE_ID_RE.match(role_id) and status in mention_tags and not suppress_pre_mention:
        payload["content"] = f"<@&{role_id}>"
        payload["allowed_mentions"] = {"parse": [], "roles": [role_id]}
    return payload


def fetch_release(repo, tag, token=""):
    suffix = f"tags/{quote(tag, safe='')}" if tag else "latest"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Mozilla/5.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/repos/{repo}/releases/{suffix}", headers=headers)
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def main():
    env = os.environ
    repo = env["GITHUB_REPOSITORY"]
    if env["GITHUB_EVENT_NAME"] == "release":
        release = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["release"]
        send = True
    else:
        release = fetch_release(repo, env.get("INPUT_TAG", "").strip(), env.get("GITHUB_TOKEN", ""))
        send = env.get("INPUT_SEND", "").lower() == "true"
    effective_cfg = resolve_config_for_repo(load_config(), repo)
    if is_prerelease(release) and bool(effective_cfg["layout"].get("skip_prerelease", False)):
        msg = "Skipped Discord notification for prerelease (skip_prerelease=true)."
        print(msg)
        if env.get("GITHUB_STEP_SUMMARY"):
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
                stream.write(f"**{msg}**\n")
        return
    payload = build_payload(
        release,
        repo,
        site_url=env.get("SITE_URL", "").strip(),
        banner_url=env.get("BANNER_URL", "").strip(),
        pypi_package=env.get("PYPI_PACKAGE", "").strip(),
        thumbnail_url=env.get("THUMBNAIL_URL", "").strip(),
        docs_url=env.get("DOCS_URL", "").strip(),
        changelog_url=env.get("CHANGELOG_URL", "").strip(),
        mention_role_id=env.get("MENTION_ROLE_ID", "").strip(),
        author_mode=env.get("AUTHOR_MODE", "").strip(),
        author_name=env.get("AUTHOR_NAME", "").strip(),
        author_url=env.get("AUTHOR_URL", "").strip(),
        author_icon_url=env.get("AUTHOR_ICON_URL", "").strip(),
        github_actor=env.get("GITHUB_ACTOR", "").strip(),
    )
    desc = payload["embeds"][0]["description"]
    if send:
        webhook = env.get("DISCORD_WEBHOOK", "").strip()
        if not webhook:
            raise ValueError("DISCORD_WEBHOOK is required to send a notification.")
        request = Request(webhook, data=json.dumps(payload).encode(), headers={
            "Content-Type": "application/json", "User-Agent": "Mozilla/5.0",
        })
        with urlopen(request, timeout=15) as response:
            print(f"Discord notification sent (HTTP {response.status}).")
        mode = "Sent to Discord"
    else:
        print(desc)
        print(f"Embed color: #{payload['embeds'][0]['color']:06X}")
        if payload.get("content"):
            print(f"Mention: {payload['content']}")
        mode = "Preview only (not sent)"
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(f"**{mode}**\n\n{desc}\n")


if __name__ == "__main__":
    try:
        main()
    except HTTPError as error:
        sys.exit(f"Request failed (HTTP {error.code}).")
    except (URLError, TimeoutError):
        sys.exit("Network request failed. Check the channel before retrying a send.")
    except (KeyError, ValueError, OSError) as error:
        sys.exit(str(error))
