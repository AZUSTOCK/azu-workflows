"""Render and deliver a GitHub release using the configurable Discord embed layout."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from log_utils import (  # noqa: E402
    category_rank,
    category_short_label,
    flatten_sections,
    iter_unmasked_lines,
    normalize_category,
    parse_changelog_markdown,
)

CONFIG_PATH = Path(__file__).resolve().with_name("discord_embed_config.json")
SCOPED_MODES = ("scope_fields", "flat_merge", "off")
EMBED_MAX_FIELDS = 25
EMBED_MAX_FIELD_NAME = 256
EMBED_MAX_FIELD_VALUE = 1024
EMBED_MAX_DESC = 4096
EMBED_MAX_FOOTER = 2048
EMBED_MAX_AUTHOR = 256
EMBED_MAX_TITLE = 256
EMBED_MAX_TOTAL = 6000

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
        "scoped_mode": "scope_fields",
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
BULLET = re.compile(r"^ {0,2}(?:[-*•]|\d+\.)[ \t]+(.+?)\s*$")
HEX_COLOR_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")
GITHUB_REPO_URL_RE = re.compile(r"^https?://(?:www\.)?github\.com/[^/\s]+/[^/\s#?]+$", re.IGNORECASE)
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


def _normalize_colors(raw_colors) -> dict[str, str]:
    out: dict[str, str] = {}
    if not isinstance(raw_colors, dict):
        return out
    for key, val in raw_colors.items():
        clean_key = str(key).strip().upper()
        clean_val = str(val).strip()
        if clean_key and HEX_COLOR_RE.match(clean_val):
            out[clean_key] = "#" + clean_val.lstrip("#").upper()
    return out


def _normalize_layout(raw_layout, *, keep_defaults: bool) -> dict:
    out = dict(DEFAULT_CONFIG["layout"]) if keep_defaults else {}
    if not isinstance(raw_layout, dict):
        return out
    for key, default_val in DEFAULT_CONFIG["layout"].items():
        if key not in raw_layout:
            continue
        val = raw_layout[key]
        if isinstance(default_val, bool):
            out[key] = bool(val)
        elif isinstance(default_val, int):
            try:
                out[key] = max(1, min(20, int(val)))
            except (TypeError, ValueError):
                if keep_defaults:
                    out[key] = default_val
        elif isinstance(default_val, list):
            items = val if isinstance(val, list) else str(val).split(",")
            out[key] = [str(item).strip().upper() for item in items if str(item).strip()]
        elif key == "prerelease_color":
            cval = str(val or "").strip()
            out[key] = ("#" + cval.lstrip("#").upper()) if HEX_COLOR_RE.match(cval) else ""
        elif key == "scoped_mode":
            sval = str(val or "").strip().lower()
            if sval in SCOPED_MODES:
                out[key] = sval
            elif keep_defaults:
                out[key] = default_val
        else:
            out[key] = str(val)
    return out


def normalize_config(raw=None):
    raw = raw if isinstance(raw, dict) else {}
    default_col = str(raw.get("default_color") or DEFAULT_CONFIG["default_color"]).strip()
    if HEX_COLOR_RE.match(default_col):
        default_col = "#" + default_col.lstrip("#").upper()
    else:
        default_col = DEFAULT_CONFIG["default_color"]
    merged = {
        "default_color": default_col,
        "description_limit": max(256, min(4096, int(raw.get("description_limit") or DEFAULT_CONFIG["description_limit"]))),
        "colors": _normalize_colors(raw.get("colors") if isinstance(raw.get("colors"), dict) else DEFAULT_CONFIG["colors"]),
        "layout": _normalize_layout(raw.get("layout"), keep_defaults=True),
    }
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
        ov_colors = _normalize_colors(ov.get("colors"))
        if ov_colors:
            norm_ov["colors"] = ov_colors
        ov_layout = _normalize_layout(ov.get("layout"), keep_defaults=False)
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


def normalize_primary_status(raw: str | None) -> str:
    """Normalize a status string to its single primary uppercase tag (first comma-separated token)."""
    text = str(raw or "").strip().upper()
    if not text:
        return ""
    for part in re.split(r"[,;/|]+", text):
        token = part.strip()
        if token:
            return token
    return ""


def resolve_summary(body, title, tag, *, layout=None, detail=None, prefer_detail: bool = True) -> tuple[str, str]:
    """Resolve (status, summary) from body + optional detail.json.

    When prefer_detail=True (default for Discord payloads), detail.json status and
    discord_description/description take precedence; when False (legacy editor preview),
    an explicit tagged heading in body wins with detail.json as fallback.
    """
    body_status, body_summary = parse_summary(body, title, tag, layout=layout)
    if not isinstance(detail, dict):
        return body_status, body_summary
    det_status = normalize_primary_status(detail.get("status"))
    det_desc = str(detail.get("discord_description") or detail.get("description") or "").strip()
    if not prefer_detail and body_status:
        return body_status, body_summary
    if det_desc:
        status = det_status or body_status
        summary = det_desc if STATUS.match(det_desc) else (f"[{status}] {det_desc}" if status else det_desc)
    else:
        status = body_status or det_status
        summary = body_summary
    return status, summary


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


def embed_total_units(embed: dict) -> int:
    """Compute total Discord Embed character count in UTF-16 code units."""
    total = 0
    if embed.get("title"):
        total += units(str(embed["title"]))
    if embed.get("description"):
        total += units(str(embed["description"]))
    footer = embed.get("footer")
    if isinstance(footer, dict) and footer.get("text"):
        total += units(str(footer["text"]))
    author = embed.get("author")
    if isinstance(author, dict) and author.get("name"):
        total += units(str(author["name"]))
    for fld in (embed.get("fields") or []):
        if isinstance(fld, dict):
            total += units(str(fld.get("name") or ""))
            total += units(str(fld.get("value") or ""))
    return total


def _truncate_with_note(text: str, limit: int, note: str = "") -> str:
    if units(text) <= limit:
        return text
    if note and units(note) + 4 <= limit:
        room = limit - units(note)
        return truncate(text, room) + note
    return truncate(text, limit)


def _format_bullets_for_field(items: list[str], *, max_items: int, budget: int, more_url: str = "", header_line: str = "") -> str:
    lines: list[str] = [header_line] if header_line else []
    total_items = len(items)
    shown = 0
    cap = max(1, max_items)
    per_item_cap = max(80, min(260, (budget - (units(header_line) + 1 if header_line else 0)) // max(1, min(total_items, cap))))
    for item in items[:cap]:
        bullet = f"- {truncate(item.strip(), per_item_cap)}"
        remaining_after = total_items - (shown + 1)
        tail = f"… (+{remaining_after} more)" if remaining_after > 0 else ""
        if tail and more_url:
            tail = f"… (+{remaining_after} more · [details]({more_url}))"
        candidate_lines = lines + [bullet] + ([tail] if tail else [])
        candidate = "\n".join(candidate_lines)
        if units(candidate) <= budget:
            lines.append(bullet)
            shown += 1
        else:
            break
    remaining = total_items - shown
    if remaining > 0:
        note_full = f"… (+{remaining} more · [details]({more_url}))" if more_url else f"… (+{remaining} more)"
        note_short = f"… (+{remaining} more)"
        base = "\n".join(lines)
        sep = "\n" if base else ""
        if units(base + sep + note_full) <= budget:
            lines.append(note_full)
        elif units(base + sep + note_short) <= budget:
            lines.append(note_short)
    result = "\n".join(lines).strip()
    if not result:
        result = truncate(header_line or f"{total_items} items", budget)
    return _truncate_with_note(result, budget)


def build_scoped_fields(parsed: dict, layout: dict, *, more_url: str = "") -> list[dict]:
    """Build Discord embed fields for a Scoped Changelog (scope_fields or flat_merge)."""
    mode = str(layout.get("scoped_mode") or "scope_fields").strip().lower()
    if parsed.get("mode") != "scoped" or mode == "off":
        return []
    include_bullets = bool(layout.get("include_bullets", False))
    max_bullets = max(1, min(20, int(layout.get("max_bullets", 5) or 5)))
    fields: list[dict] = []

    if mode == "flat_merge":
        merged = flatten_sections(parsed, prefix_scope=True)
        for sec in merged:
            items = sec.get("items") or []
            cat = sec.get("category") or "other"
            name = truncate(f"{cat} ({len(items)})", EMBED_MAX_FIELD_NAME)
            if items:
                val = _format_bullets_for_field(
                    items,
                    max_items=max_bullets,
                    budget=EMBED_MAX_FIELD_VALUE,
                    more_url=more_url,
                )
            else:
                val = "*(empty)*"
            fields.append({"name": name, "value": val, "inline": False})
        return fields

    # Default: scope_fields (Mode 1 — one field per ## <Scope>)
    for scope in (parsed.get("scopes") or []):
        label = str(scope.get("label") or scope.get("title") or "Scope").strip()
        item_count = int(scope.get("item_count") or 0)
        name = truncate(f"{label} ({item_count})", EMBED_MAX_FIELD_NAME)
        cat_counts: dict[str, int] = {}
        cat_order: list[str] = []
        all_items: list[str] = []
        for sec in (scope.get("sections") or []):
            cat = normalize_category(sec.get("category") or sec.get("raw_heading") or "")
            items = sec.get("items") or []
            if cat not in cat_counts:
                cat_counts[cat] = 0
                cat_order.append(cat)
            cat_counts[cat] += len(items)
            all_items.extend(items)
        first_seen = {c: idx for idx, c in enumerate(cat_order)}
        ordered_cats = sorted(cat_order, key=lambda c: (category_rank(c), first_seen[c]))
        stat_parts = [f"{category_short_label(c)} {cat_counts[c]}" for c in ordered_cats if cat_counts[c] > 0]
        if not stat_parts:
            sec_cnt = len(scope.get("sections") or [])
            stats_line = f"{sec_cnt} sections" if sec_cnt else "0 items"
        else:
            stats_line = " · ".join(stat_parts)
        if include_bullets and all_items:
            val = _format_bullets_for_field(
                all_items,
                max_items=max_bullets,
                budget=EMBED_MAX_FIELD_VALUE,
                more_url=more_url,
                header_line=f"**{stats_line}**",
            )
        else:
            val = _truncate_with_note(stats_line, EMBED_MAX_FIELD_VALUE)
        fields.append({"name": name, "value": val, "inline": False})
    return fields


def _make_overflow_field(count: int, more_url: str = "") -> dict:
    ov_val = (
        f"+{count} more sections · [View full release notes]({more_url})"
        if more_url
        else f"+{count} more sections"
    )
    return {
        "name": "More changes",
        "value": truncate(ov_val, EMBED_MAX_FIELD_VALUE),
        "inline": False,
    }


def _enforce_embed_limits(embed: dict, *, more_url: str = "") -> dict:
    """Enforce Discord Embed hard limits (25 fields, 256/1024/2048/4096/6000 UTF-16 units)."""
    if embed.get("title"):
        embed["title"] = truncate(str(embed["title"]), EMBED_MAX_TITLE)
    if embed.get("description"):
        embed["description"] = truncate(str(embed["description"]), EMBED_MAX_DESC)
    if isinstance(embed.get("footer"), dict) and embed["footer"].get("text"):
        embed["footer"]["text"] = truncate(str(embed["footer"]["text"]), EMBED_MAX_FOOTER)
    if isinstance(embed.get("author"), dict) and embed["author"].get("name"):
        embed["author"]["name"] = truncate(str(embed["author"]["name"]), EMBED_MAX_AUTHOR)

    raw_fields = embed.get("fields")
    if isinstance(raw_fields, list):
        more_note = f"\n… [Full notes]({more_url})" if more_url else ""
        cleaned: list[dict] = []
        for fld in raw_fields:
            if not isinstance(fld, dict):
                continue
            fname = truncate(str(fld.get("name") or "\u200b"), EMBED_MAX_FIELD_NAME) or "\u200b"
            fval = _truncate_with_note(str(fld.get("value") or "\u200b"), EMBED_MAX_FIELD_VALUE, more_note) or "\u200b"
            cleaned.append({"name": fname, "value": fval, "inline": bool(fld.get("inline", False))})
        overflow_cnt = 0
        if len(cleaned) > EMBED_MAX_FIELDS:
            overflow_cnt = len(cleaned) - (EMBED_MAX_FIELDS - 1)
            cleaned = cleaned[:EMBED_MAX_FIELDS - 1]
            cleaned.append(_make_overflow_field(overflow_cnt, more_url))
        embed["fields"] = cleaned

        # Trim total UTF-16 units down to EMBED_MAX_TOTAL (6000)
        if embed_total_units(embed) > EMBED_MAX_TOTAL and embed["fields"]:
            # Phase 1: shrink content field values from bottom to top, keeping "More changes" link intact
            for idx in range(len(embed["fields"]) - 1, -1, -1):
                if embed["fields"][idx].get("name") == "More changes" and overflow_cnt > 0:
                    continue
                excess = embed_total_units(embed) - EMBED_MAX_TOTAL
                if excess <= 0:
                    break
                cur_val = embed["fields"][idx]["value"]
                cur_u = units(cur_val)
                target_u = max(48, cur_u - excess)
                if target_u < cur_u:
                    embed["fields"][idx]["value"] = _truncate_with_note(cur_val, target_u)
            # Phase 2: drop trailing fields into a single overflow notice if still above 6000
            dropped = overflow_cnt
            while embed["fields"] and embed_total_units(embed) > EMBED_MAX_TOTAL:
                removed = embed["fields"].pop()
                if removed.get("name") != "More changes":
                    dropped += 1
            if dropped > 0 and len(embed["fields"]) < EMBED_MAX_FIELDS:
                ov_field = _make_overflow_field(dropped, more_url)
                if embed_total_units(embed) + units(ov_field["name"]) + units(ov_field["value"]) <= EMBED_MAX_TOTAL:
                    embed["fields"].append(ov_field)
        if not embed["fields"]:
            embed.pop("fields", None)

    if embed_total_units(embed) > EMBED_MAX_TOTAL and embed.get("description"):
        excess = embed_total_units(embed) - EMBED_MAX_TOTAL
        desc_u = units(embed["description"])
        embed["description"] = truncate(embed["description"], max(1, desc_u - excess))
    return embed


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


def _resolve_more_url(tag: str, release_url: str, *, site_url: str = "", changelog_url: str = "") -> str:
    if changelog_url:
        return changelog_url
    clean_site = site_url.rstrip("/")
    if clean_site and not GITHUB_REPO_URL_RE.match(clean_site):
        return f"{clean_site}/?v={quote(tag, safe='')}"
    return release_url


def _build_footer_links(
    tag: str,
    layout: dict,
    *,
    site_url: str = "",
    pypi_package: str = "",
    docs_url: str = "",
    changelog_url: str = "",
    compare_url: str = "",
) -> str:
    links = []
    if site_url:
        clean_site = site_url.rstrip("/")
        if GITHUB_REPO_URL_RE.match(clean_site):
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
    if compare_url:
        compare_label = layout.get("compare_label", "Compare ↗") or "Compare ↗"
        links.append(f"[{compare_label}]({compare_url})")
    sep = layout.get("link_separator", " · ")
    return "\n" + sep.join(links) if links else ""



DISCORD_SUPPRESS_NOTIFICATIONS_FLAG = 4096


def _fmt_asset_size(num_bytes: int) -> str:
    repo_root = str(_SCRIPTS_DIR.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from tools.tool_runtime import format_bytes
    return format_bytes(num_bytes, iec=False, decimals=1)


def _build_assets_field(release: dict, *, max_assets: int = 6) -> dict | None:
    raw = release.get("assets")
    if not isinstance(raw, list) or not raw:
        return None
    lines: list[str] = []
    valid = [a for a in raw if isinstance(a, dict) and str(a.get("name") or "").strip()]
    if not valid:
        return None
    for asset in valid[:max_assets]:
        name = str(asset["name"]).strip()
        url = str(asset.get("browser_download_url") or "").strip()
        sz = _fmt_asset_size(asset.get("size") or 0)
        label = f"[{name}]({url})" if url.startswith(("http://", "https://")) else f"`{name}`"
        lines.append(f"• {label} ({sz})")
    if len(valid) > max_assets:
        lines.append(f"… +{len(valid) - max_assets} more")
    return {"name": "Assets", "value": "\n".join(lines), "inline": False}


def append_thread_query(webhook_url: str, thread_id: str) -> str:
    """Attach ?thread_id=<id> safely to a Discord webhook URL."""
    clean_id = str(thread_id or "").strip()
    return _set_query_param(webhook_url, "thread_id", clean_id) if clean_id else webhook_url


def _set_query_param(url: str, key: str, value: str) -> str:
    parts = urlsplit(url)
    params = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != key]
    params.append((key, value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment))


def _build_webhook_message_url(webhook_url: str, message_id: str, thread_id: str = "") -> str:
    parts = urlsplit(webhook_url.strip())
    base_path = parts.path.rstrip("/")
    msg_path = f"{base_path}/messages/{quote(message_id.strip(), safe='')}"
    url = urlunsplit((parts.scheme, parts.netloc, msg_path, parts.query, parts.fragment))
    return append_thread_query(url, thread_id)


def format_discord_http_error(err: HTTPError) -> tuple[str, float | None]:
    """Extract human-readable Discord JSON error detail and optional retry_after seconds."""
    detail = ""
    retry_after: float | None = None
    try:
        hdr_ra = err.headers.get("Retry-After") if err.headers else None
        if hdr_ra is not None:
            retry_after = float(hdr_ra)
    except (TypeError, ValueError):
        retry_after = None
    try:
        raw = err.read(2048).decode("utf-8", errors="replace").strip()
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    if retry_after is None and parsed.get("retry_after") is not None:
                        try:
                            retry_after = float(parsed["retry_after"])
                        except (TypeError, ValueError):
                            pass
                    msg = str(parsed.get("message") or "").strip()
                    fields = parsed.get("errors")
                    if msg and isinstance(fields, dict) and fields:
                        detail = f"{msg} ({', '.join(str(k) for k in list(fields.keys())[:4])})"
                    else:
                        detail = msg or raw[:200]
                else:
                    detail = raw[:200]
            except ValueError:
                detail = raw[:200]
    except Exception:
        detail = ""
    text = f"Discord returned HTTP {err.code}: {detail}" if detail else f"Discord returned HTTP {err.code}."
    return text, retry_after


def send_discord_webhook(
    webhook_url: str,
    payload: dict,
    *,
    thread_id: str = "",
    message_id: str = "",
    wait: bool = True,
    max_retries: int = 3,
    timeout: int = 15,
    opener=None,
) -> dict:
    """POST (or PATCH when message_id is set) a Discord webhook payload with 429/5xx retry."""
    clean_mid = str(message_id or "").strip()
    if clean_mid:
        target_url = _build_webhook_message_url(webhook_url, clean_mid, thread_id=thread_id)
        method = "PATCH"
    else:
        target_url = append_thread_query(webhook_url.strip(), thread_id)
        if wait:
            target_url = _set_query_param(target_url, "wait", "true")
        method = "POST"
    encoded = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}

    open_fn = opener or urlopen
    last_err: Exception | None = None
    for attempt in range(max(1, int(max_retries))):
        req = Request(target_url, data=encoded, headers=headers, method=method)
        try:
            with open_fn(req, timeout=timeout) as resp:
                raw_body = resp.read().decode("utf-8", errors="replace").strip()
                parsed_body = None
                if raw_body:
                    try:
                        parsed_body = json.loads(raw_body)
                    except ValueError:
                        parsed_body = None
                ret_mid = str(parsed_body.get("id") or clean_mid) if isinstance(parsed_body, dict) else clean_mid
                return {"status": int(resp.status), "message_id": ret_mid, "method": method, "body": parsed_body}
        except HTTPError as err:
            err_text, retry_after = format_discord_http_error(err)
            is_retryable = err.code == 429 or (500 <= err.code < 600)
            if is_retryable and attempt + 1 < max_retries:
                delay = min(10.0, max(0.2, retry_after if retry_after is not None else (1.5 * (attempt + 1))))
                time.sleep(delay)
                last_err = RuntimeError(err_text)
                continue
            raise RuntimeError(err_text) from err
    raise last_err or RuntimeError("Discord webhook delivery failed.")


def delete_discord_webhook_message(
    webhook_url: str,
    message_id: str,
    *,
    thread_id: str = "",
    timeout: int = 15,
    opener=None,
) -> dict:
    """DELETE a previously sent Discord webhook message by ID."""
    clean_mid = str(message_id or "").strip()
    if not clean_mid:
        raise ValueError("message_id is required")
    target_url = _build_webhook_message_url(webhook_url, clean_mid, thread_id=thread_id)
    open_fn = opener or urlopen
    req = Request(target_url, headers={"User-Agent": "Mozilla/5.0"}, method="DELETE")
    try:
        with open_fn(req, timeout=timeout) as resp:
            return {"ok": True, "status": int(resp.status), "message_id": clean_mid}
    except HTTPError as err:
        err_text, _ = format_discord_http_error(err)
        raise RuntimeError(err_text) from err


def resolve_webhook_url(release: dict, stable_webhook: str, prerelease_webhook: str = "") -> tuple[str, bool]:
    """Select prerelease webhook when release is prerelease and alternate webhook is configured."""
    pre = str(prerelease_webhook or "").strip()
    if is_prerelease(release) and pre:
        return pre, True
    return str(stable_webhook or "").strip(), False


def _finalize_payload_options(
    payload: dict,
    *,
    status: str,
    prerelease: bool,
    layout: dict,
    mention_role_id: str = "",
    thread_id: str = "",
    thread_name: str = "",
    suppress_notifications: bool = False,
    silent_tags: str = "",
) -> dict:
    role_id = str(mention_role_id or "").strip()
    mention_tags = set(layout.get("mention_tags") or [])
    suppress_pre_mention = prerelease and bool(layout.get("suppress_mention_on_prerelease", True))
    if role_id and ROLE_ID_RE.match(role_id) and status in mention_tags and not suppress_pre_mention:
        payload["content"] = f"<@&{role_id}>"
        payload["allowed_mentions"] = {"parse": [], "roles": [role_id]}
    t_name = str(thread_name or "").strip()
    if t_name and not str(thread_id or "").strip():
        payload["thread_name"] = t_name[:100]
    silent_set = {x.strip().upper() for x in re.split(r"[\r\n,]+", str(silent_tags or "")) if x.strip()}
    if suppress_notifications or (status and status.upper() in silent_set):
        payload["flags"] = int(payload.get("flags") or 0) | DISCORD_SUPPRESS_NOTIFICATIONS_FLAG
    return payload


def _build_embed_description(
    *, tag: str, url: str, repo: str, body: str, summary: str,
    prerelease: bool, layout: dict, desc_limit: int,
    use_scoped_fields: bool, ignore_fences: bool, footer_links: str,
) -> str:
    title_suffix = (
        (layout.get("prerelease_title_suffix") or layout.get("title_suffix", "RELEASE"))
        if prerelease else layout.get("title_suffix", "RELEASE")
    ).strip()
    header = f"## [{tag}]({url})" + (f" {title_suffix}" if title_suffix else "") + (
        f"\n-# {repo}" if layout.get("show_repo_subtitle", True) else ""
    )
    room = desc_limit - units(header + footer_links)
    if room < 0:
        raise ValueError("The release header and links exceed the description limit.")
    summary_prefix = layout.get("summary_heading_prefix", "### ")
    prefix_units = units("\n" + summary_prefix)
    if summary and room > prefix_units:
        header += "\n" + summary_prefix + truncate(summary, room - prefix_units)
        room = desc_limit - units(header + footer_links)
    if layout.get("include_bullets", False) and not use_scoped_fields and room > 4:
        bullets = extract_bullets(body, max_bullets=int(layout.get("max_bullets", 5)), ignore_fences=ignore_fences)
        if bullets:
            header += truncate("\n" + "\n".join(bullets), room)
    return header + footer_links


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
    detail=None,
    include_assets=False,
    thread_id="",
    thread_name="",
    suppress_notifications=False,
    silent_tags="",
    compare_url="",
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
    status, summary = resolve_summary(body, release.get("name") or tag, tag, layout=layout, detail=detail)
    ignore_fences = bool(layout.get("ignore_code_fences", True))
    parsed_log = parse_changelog_markdown(body, ignore_fences=ignore_fences)
    scoped_mode = str(layout.get("scoped_mode") or "scope_fields").strip().lower()
    use_scoped_fields = parsed_log["mode"] == "scoped" and scoped_mode != "off"

    prerelease = is_prerelease(release)
    footer_links = _build_footer_links(
        tag, layout, site_url=site_url, pypi_package=pypi_package, docs_url=docs_url,
        changelog_url=changelog_url, compare_url=compare_url,
    )
    description = _build_embed_description(
        tag=tag, url=url, repo=repo, body=body, summary=summary, prerelease=prerelease,
        layout=layout, desc_limit=desc_limit, use_scoped_fields=use_scoped_fields,
        ignore_fences=ignore_fences, footer_links=footer_links,
    )

    footer_template = (
        str(layout.get("prerelease_footer_template"))
        if (prerelease and str(layout.get("prerelease_footer_template") or "").strip())
        else layout.get("footer_template", "Version {tag}")
    )
    footer_text = footer_template.replace("{tag}", tag).replace("{repo}", repo).replace("{status}", status)

    embed_color = color_map.get(status, default_color)
    pre_color_raw = str(layout.get("prerelease_color") or "").strip()
    if prerelease and HEX_COLOR_RE.match(pre_color_raw):
        embed_color = parse_hex_color(pre_color_raw, embed_color)

    embed = {
        "description": description,
        "color": embed_color,
    }
    more_link = _resolve_more_url(tag, url, site_url=site_url, changelog_url=changelog_url)
    if use_scoped_fields:
        scoped_fields = build_scoped_fields(parsed_log, layout, more_url=more_link)
        if scoped_fields:
            embed["fields"] = scoped_fields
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

    if include_assets:
        assets_field = _build_assets_field(release)
        if assets_field:
            embed.setdefault("fields", []).append(assets_field)
    _enforce_embed_limits(embed, more_url=more_link)
    payload = {"allowed_mentions": {"parse": []}, "embeds": [embed]}
    return _finalize_payload_options(
        payload,
        status=status,
        prerelease=prerelease,
        layout=layout,
        mention_role_id=mention_role_id,
        thread_id=thread_id,
        thread_name=thread_name,
        suppress_notifications=bool(suppress_notifications),
        silent_tags=silent_tags,
    )


def fetch_release(repo, tag, token=""):
    suffix = f"tags/{quote(tag, safe='')}" if tag else "latest"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Mozilla/5.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/repos/{repo}/releases/{suffix}", headers=headers)
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def main(argv: list[str] | None = None):
    import argparse
    parser = argparse.ArgumentParser(
        description="Format and send GitHub Release announcements to Discord via webhook (configured by GitHub Actions env vars).",
        epilog="Required env vars: GITHUB_REPOSITORY, GITHUB_EVENT_NAME (and GITHUB_EVENT_PATH for release events, or INPUT_TAG/GITHUB_TOKEN); DISCORD_WEBHOOK when sending.",
    )
    parser.parse_args(argv)
    env = os.environ
    repo = env.get("GITHUB_REPOSITORY", "").strip()
    if not repo:
        raise ValueError("Missing required environment variable: GITHUB_REPOSITORY (run with --help for usage).")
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
        include_assets=env.get("INCLUDE_ASSETS", "").lower() == "true",
        thread_id=env.get("DISCORD_THREAD_ID", "").strip(),
        thread_name=env.get("DISCORD_THREAD_NAME", "").strip(),
        suppress_notifications=env.get("SUPPRESS_NOTIFICATIONS", "").lower() == "true",
        silent_tags=env.get("SILENT_TAGS", "").strip(),
        compare_url=(
            env.get("COMPARE_URL", "").strip()
            or (
                f"https://github.com/{repo}/compare/{quote(env.get('PREVIOUS_TAG', '').strip(), safe='')}...{quote(str(release.get('tag_name') or '').strip(), safe='')}"
                if env.get("PREVIOUS_TAG", "").strip() and str(release.get("tag_name") or "").strip()
                else ""
            )
        ),
    )
    desc = payload["embeds"][0]["description"]
    sent_mid = ""
    if send:
        thread_id = env.get("DISCORD_THREAD_ID", "").strip()
        message_id = env.get("DISCORD_MESSAGE_ID", "").strip()
        webhook, used_pre = resolve_webhook_url(
            release,
            env.get("DISCORD_WEBHOOK", "").strip(),
            env.get("PRERELEASE_DISCORD_WEBHOOK", "").strip(),
        )
        if not webhook:
            raise ValueError("DISCORD_WEBHOOK is required to send a notification.")
        res = send_discord_webhook(webhook, payload, thread_id=thread_id, message_id=message_id, wait=True)
        sent_mid = str(res.get("message_id") or "")
        ch_note = " [prerelease channel]" if used_pre else ""
        verb = "updated" if res.get("method") == "PATCH" else "sent"
        mid_note = f" (message_id={sent_mid})" if sent_mid else ""
        print(f"Discord notification {verb}{ch_note} (HTTP {res['status']}){mid_note}.")
        if sent_mid and env.get("GITHUB_OUTPUT"):
            with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as gh_out:
                gh_out.write(f"message_id={sent_mid}\n")
        mode = (
            f"Updated Discord message `{sent_mid}`"
            if res.get("method") == "PATCH"
            else ("Sent to Discord (prerelease channel)" if used_pre else "Sent to Discord")
        )
        if sent_mid and res.get("method") != "PATCH":
            mode = f"{mode} (`message_id={sent_mid}`)"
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
    except (KeyError, ValueError, OSError, RuntimeError) as error:
        sys.exit(str(error))
