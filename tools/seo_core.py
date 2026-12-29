"""Build-time generators and shared visibility rules for SEO & Atom feed files.

Python 3.9+, stdlib only. Used by generate_projects.py, release_validation.py, and seo_studio.
"""
from __future__ import annotations

import os

from datetime import date as _date
from pathlib import Path
import re
from typing import Any, Mapping, Sequence
from urllib.parse import quote
from xml.sax.saxutils import escape as _xml_escape

SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
ATOM_NS = "http://www.w3.org/2005/Atom"

DEFAULT_MAX_FEED_ENTRIES = 30
DEFAULT_RESERVED_ARTICLES = 15
DEFAULT_FEED_TIMEZONE = "+08:00"
DEFAULT_SITE_TITLE = "Site Feed"
DEFAULT_SITE_SUBTITLE = ""
DEFAULT_AUTHOR_NAME = "Site Author"
FALLBACK_ATOM_UPDATED = "1970-01-01T00:00:00Z"

VALID_URL_MODES = frozenset({"spa", "api"})
VALID_PDF_POLICIES = frozenset({"allow", "block_all", "block_paths"})
VALID_MEDIA_POLICIES = VALID_PDF_POLICIES
VALID_GENERIC_URL_STYLES = frozenset({"html", "clean", "slash"})
VALID_LASTMOD_SOURCES = frozenset({"auto", "git", "mtime", "none"})
PUBLISH_ROOT_CANDIDATES: tuple[str, ...] = ("dist", "docs", "public", "build", "out", "_site")
_SPECIAL_HTML_RE = re.compile(r"^(?:404\.html|google[0-9a-f]{8,}\.html|yandex_[0-9a-f]+\.html)$", re.I)
VALID_LOCK_RULE_TYPES = frozenset({"meta_noindex", "path_glob", "meta_match", "field_truthy", "field_equals"})
DEFAULT_STRUCTURED_LOCK_RULES: tuple[dict[str, Any], ...] = ()
DEFAULT_GENERIC_LOCK_RULES: tuple[dict[str, Any], ...] = (
    {"type": "meta_noindex", "label": "noindex", "enabled": True},
)

MEDIA_TYPE_EXTENSIONS: dict[str, tuple[str, ...]] = {
    "pdf": (".pdf",),
    "video": (".mp4", ".webm", ".mov", ".m4v", ".mkv"),
    "audio": (".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"),
    "archive": (".zip", ".rar", ".7z", ".tar", ".gz"),
    "image": (".webp", ".jpg", ".jpeg", ".png", ".gif", ".avif", ".svg"),
}
MEDIA_TYPE_LABELS: dict[str, str] = {
    "pdf": "PDF 文件",
    "video": "影片",
    "audio": "音訊",
    "archive": "壓縮檔",
    "image": "圖片",
}
_EXT_TO_MEDIA_TYPE: dict[str, str] = {
    ext: mtype for mtype, exts in MEDIA_TYPE_EXTENSIONS.items() for ext in exts
}
_EXT_RE = re.compile(r"^\.?[a-zA-Z0-9]{1,12}$")

DEFAULT_SEO_CONFIG: dict[str, Any] = {
    "sitemap": {
        "url_mode": "spa",
        "include_wip": False,
        "include_projects": True,
        "include_articles": True,
        "publish_root": "",
        "generic_url_style": "html",
        "lastmod_source": "auto",
        "exclude_special_html": True,
        "lock_rules": None,
        "exclude_categories": [],
        "overrides": {},
    },
    "robots": {
        "block_ai_crawlers": True,
        "block_api_share_pages": False,
        "block_source_files": False,
        "pdf_policy": "allow",
        "blocked_pdf_paths": [],
        "media_policies": {
            "pdf": "allow",
            "video": "allow",
            "audio": "allow",
            "archive": "allow",
            "image": "allow",
        },
        "blocked_media_paths": [],
        "blocked_extensions": [],
        "custom_allow": [],
        "custom_disallow": [],
        "extra_sitemaps": [],
    },
}


def classify_media_type(rel_path: str) -> str | None:
    """Return canonical media type ('pdf', 'video', 'audio', 'archive', 'image') for a path, else None."""
    ext = Path(str(rel_path or "")).suffix.lower()
    return _EXT_TO_MEDIA_TYPE.get(ext)


def normalize_extension(raw: Any) -> str:
    """Normalize an extension string like 'mp4' or '.MP4' -> '.mp4'; return '' if invalid."""
    text = str(raw or "").strip().lower()
    if not text or not _EXT_RE.match(text):
        return ""
    return text if text.startswith(".") else "." + text

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_XML_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_xml_text(value: Any) -> str:
    return _XML_ILLEGAL_RE.sub("", str(value or ""))


def _xml_text(value: Any) -> str:
    return _xml_escape(_clean_xml_text(value))


def _xml_attr(value: Any) -> str:
    return _xml_escape(_clean_xml_text(value), {'"': "&quot;", "'": "&apos;"})


def _normalize_origin(site_url: str) -> str:
    origin = str(site_url or "").strip().rstrip("/")
    if not origin:
        raise ValueError("site_url must be a non-empty origin URL")
    return origin


def normalize_robots_path(raw: Any, *, ensure_trailing_slash: bool = False) -> str:
    """Normalize a robots.txt Disallow path (must start with '/', no control chars)."""
    text = str(raw or "").strip().replace("\\", "/")
    if not text or any(c in text for c in ("\r", "\n", "\x00")):
        return ""
    if not text.startswith("/"):
        text = "/" + text
    text = re.sub(r"/{2,}", "/", text)
    if ensure_trailing_slash and not text.endswith("/"):
        text += "/"
    return text


def _dedupe_robots_paths(values: Any, *, ensure_trailing_slash: bool) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for p in values or ():
        norm = normalize_robots_path(p, ensure_trailing_slash=ensure_trailing_slash)
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result


def normalize_publish_root(raw: Any) -> str:
    """Normalize a relative publish root folder (e.g. 'dist', 'docs'); '' means repo root."""
    text = str(raw or "").strip().replace("\\", "/").strip("/")
    if not text or text == ".":
        return ""
    if any(c in text for c in ("\r", "\n", "\x00")):
        return ""
    parts = [p for p in text.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        return ""
    return "/".join(parts)


def normalize_sitemap_url(raw: Any) -> str:
    """Normalize an absolute http(s) sitemap URL; return '' if invalid."""
    text = str(raw or "").strip()
    if not text or any(c in text for c in ("\r", "\n", "\x00", " ")):
        return ""
    if not re.match(r"^https?://[^\s/]+/.+", text, re.I):
        return ""
    return text


def _validate_sitemap_section(sitemap: Any) -> None:
    if not isinstance(sitemap, Mapping):
        raise ValueError("seo.sitemap must be an object")
    if "url_mode" in sitemap and str(sitemap["url_mode"]).strip().lower() not in VALID_URL_MODES:
        raise ValueError(f"Invalid seo.sitemap.url_mode: {sitemap['url_mode']!r}")
    if "generic_url_style" in sitemap and str(sitemap["generic_url_style"]).strip().lower() not in VALID_GENERIC_URL_STYLES:
        raise ValueError(f"Invalid seo.sitemap.generic_url_style: {sitemap['generic_url_style']!r}")
    if "lastmod_source" in sitemap and str(sitemap["lastmod_source"]).strip().lower() not in VALID_LASTMOD_SOURCES:
        raise ValueError(f"Invalid seo.sitemap.lastmod_source: {sitemap['lastmod_source']!r}")
    if "publish_root" in sitemap:
        pr = sitemap["publish_root"]
        if not isinstance(pr, str) or ".." in pr.replace("\\", "/").split("/") or any(c in pr for c in ("\r", "\n", "\x00")):
            raise ValueError(f"Invalid seo.sitemap.publish_root: {pr!r}")
    for bkey in ("include_wip", "include_projects", "include_articles", "exclude_special_html"):
        if bkey in sitemap and not isinstance(sitemap[bkey], bool):
            raise ValueError(f"seo.sitemap.{bkey} must be a boolean")
    if "lock_rules" in sitemap and sitemap["lock_rules"] is not None:
        lr = sitemap["lock_rules"]
        if not isinstance(lr, list):
            raise ValueError("seo.sitemap.lock_rules must be a list or null")
        for idx, rule in enumerate(lr):
            if not isinstance(rule, Mapping):
                raise ValueError(f"seo.sitemap.lock_rules[{idx}] must be an object")
            rtype = str(rule.get("type") or "").strip().lower()
            if rtype not in VALID_LOCK_RULE_TYPES:
                raise ValueError(f"Invalid seo.sitemap.lock_rules[{idx}].type: {rtype!r}")
    if "exclude_categories" in sitemap:
        cats = sitemap["exclude_categories"]
        if not isinstance(cats, list) or any(not isinstance(c, str) or not c.strip() for c in cats):
            raise ValueError("seo.sitemap.exclude_categories must be a list of non-empty strings")
    if "overrides" in sitemap:
        if not isinstance(sitemap["overrides"], Mapping):
            raise ValueError("seo.sitemap.overrides must be an object")
        for k, v in sitemap["overrides"].items():
            if not isinstance(k, str) or not k.strip() or not isinstance(v, Mapping):
                raise ValueError(f"Invalid seo.sitemap.overrides entry: {k!r}")
            if "include" in v and not isinstance(v["include"], bool):
                raise ValueError(f"seo.sitemap.overrides[{k!r}].include must be a boolean")
            if "lastmod" in v and v["lastmod"] not in (None, ""):
                if not parse_iso_date(v["lastmod"]):
                    raise ValueError(f"Invalid seo.sitemap.overrides[{k!r}].lastmod: {v['lastmod']!r}")


def _validate_robots_section(robots: Any) -> None:
    if not isinstance(robots, Mapping):
        raise ValueError("seo.robots must be an object")
    for bkey in ("block_ai_crawlers", "block_api_share_pages", "block_source_files"):
        if bkey in robots and not isinstance(robots[bkey], bool):
            raise ValueError(f"seo.robots.{bkey} must be a boolean")
    if "pdf_policy" in robots and str(robots["pdf_policy"]).strip().lower() not in VALID_PDF_POLICIES:
        raise ValueError(f"Invalid seo.robots.pdf_policy: {robots['pdf_policy']!r}")
    if "media_policies" in robots:
        mp = robots["media_policies"]
        if not isinstance(mp, Mapping):
            raise ValueError("seo.robots.media_policies must be an object")
        for mtype, mpol in mp.items():
            if mtype not in MEDIA_TYPE_EXTENSIONS:
                raise ValueError(f"Invalid seo.robots.media_policies type: {mtype!r}")
            if str(mpol).strip().lower() not in VALID_MEDIA_POLICIES:
                raise ValueError(f"Invalid seo.robots.media_policies[{mtype!r}]: {mpol!r}")
    if "blocked_extensions" in robots:
        exts = robots["blocked_extensions"]
        if not isinstance(exts, list) or any(not normalize_extension(x) for x in exts):
            raise ValueError("seo.robots.blocked_extensions must be a list of valid extensions (e.g. .psd)")
    if "extra_sitemaps" in robots:
        extra = robots["extra_sitemaps"]
        if not isinstance(extra, list) or any(not normalize_sitemap_url(u) for u in extra):
            raise ValueError("seo.robots.extra_sitemaps must be a list of valid http(s) sitemap URLs")
    for lkey in ("blocked_pdf_paths", "blocked_media_paths", "custom_allow", "custom_disallow"):
        if lkey in robots:
            vals = robots[lkey]
            if not isinstance(vals, list) or any(
                not isinstance(x, str) or any(c in x for c in ("\r", "\n", "\x00"))
                for x in vals
            ):
                raise ValueError(f"seo.robots.{lkey} must be a list of single-line strings")


def validate_seo_config(seo: Any) -> None:
    """Validate optional site_config['seo'] structure against Single Source of Truth rules."""
    if seo is None:
        return
    if not isinstance(seo, Mapping):
        raise ValueError("seo must be an object")
    if seo.get("sitemap") is not None:
        _validate_sitemap_section(seo.get("sitemap"))
    if seo.get("robots") is not None:
        _validate_robots_section(seo.get("robots"))


def _normalize_sitemap_config(raw_sm: Mapping[str, Any]) -> dict[str, Any]:
    dsm = DEFAULT_SEO_CONFIG["sitemap"]
    url_mode = str(raw_sm.get("url_mode") or dsm["url_mode"]).strip().lower()
    if url_mode not in VALID_URL_MODES:
        url_mode = dsm["url_mode"]
    generic_url_style = str(raw_sm.get("generic_url_style") or dsm["generic_url_style"]).strip().lower()
    if generic_url_style not in VALID_GENERIC_URL_STYLES:
        generic_url_style = dsm["generic_url_style"]
    lastmod_source = str(raw_sm.get("lastmod_source") or dsm["lastmod_source"]).strip().lower()
    if lastmod_source not in VALID_LASTMOD_SOURCES:
        lastmod_source = dsm["lastmod_source"]
    publish_root = normalize_publish_root(raw_sm.get("publish_root", dsm["publish_root"]))

    exclude_categories: list[str] = []
    seen_cats: set[str] = set()
    for c in raw_sm.get("exclude_categories") or ():
        cs = str(c or "").strip()
        if cs and cs.lower() not in seen_cats:
            seen_cats.add(cs.lower())
            exclude_categories.append(cs)

    clean_overrides: dict[str, dict[str, Any]] = {}
    raw_overrides = raw_sm.get("overrides")
    if isinstance(raw_overrides, Mapping):
        for k, v in raw_overrides.items():
            key = str(k or "").strip()
            if not key or not isinstance(v, Mapping):
                continue
            item: dict[str, Any] = {}
            if isinstance(v.get("include"), bool):
                item["include"] = v["include"]
            lm = parse_iso_date(v.get("lastmod"))
            if lm:
                item["lastmod"] = lm
            if item:
                clean_overrides[key] = item

    return {
        "url_mode": url_mode,
        "include_wip": bool(raw_sm["include_wip"]) if "include_wip" in raw_sm else dsm["include_wip"],
        "include_projects": bool(raw_sm["include_projects"]) if "include_projects" in raw_sm else dsm["include_projects"],
        "include_articles": bool(raw_sm["include_articles"]) if "include_articles" in raw_sm else dsm["include_articles"],
        "publish_root": publish_root,
        "generic_url_style": generic_url_style,
        "lastmod_source": lastmod_source,
        "exclude_special_html": bool(raw_sm["exclude_special_html"]) if "exclude_special_html" in raw_sm else dsm["exclude_special_html"],
        "lock_rules": normalize_lock_rules(raw_sm["lock_rules"]) if "lock_rules" in raw_sm and raw_sm["lock_rules"] is not None else None,
        "exclude_categories": exclude_categories,
        "overrides": clean_overrides,
    }


def _normalize_robots_config(raw_rb: Mapping[str, Any]) -> dict[str, Any]:
    drb = DEFAULT_SEO_CONFIG["robots"]
    raw_mp = raw_rb.get("media_policies") if isinstance(raw_rb.get("media_policies"), Mapping) else {}
    pdf_policy = str(raw_mp.get("pdf") or raw_rb.get("pdf_policy") or drb["pdf_policy"]).strip().lower()
    if pdf_policy not in VALID_PDF_POLICIES:
        pdf_policy = drb["pdf_policy"]

    media_policies: dict[str, str] = {}
    for mtype, default_pol in drb["media_policies"].items():
        if mtype == "pdf":
            media_policies[mtype] = pdf_policy
        else:
            pol = str(raw_mp.get(mtype) or default_pol).strip().lower()
            media_policies[mtype] = pol if pol in VALID_MEDIA_POLICIES else default_pol

    blocked_extensions: list[str] = []
    seen_exts: set[str] = set()
    for ext_raw in raw_rb.get("blocked_extensions") or ():
        ext = normalize_extension(ext_raw)
        if ext and ext not in seen_exts:
            seen_exts.add(ext)
            blocked_extensions.append(ext)

    extra_sitemaps: list[str] = []
    seen_sm: set[str] = set()
    for sm_raw in raw_rb.get("extra_sitemaps") or ():
        sm_url = normalize_sitemap_url(sm_raw)
        if sm_url and sm_url not in seen_sm:
            seen_sm.add(sm_url)
            extra_sitemaps.append(sm_url)

    return {
        "block_ai_crawlers": bool(raw_rb["block_ai_crawlers"]) if "block_ai_crawlers" in raw_rb else drb["block_ai_crawlers"],
        "block_api_share_pages": bool(raw_rb["block_api_share_pages"]) if "block_api_share_pages" in raw_rb else drb["block_api_share_pages"],
        "block_source_files": bool(raw_rb["block_source_files"]) if "block_source_files" in raw_rb else drb["block_source_files"],
        "pdf_policy": pdf_policy,
        "blocked_pdf_paths": _dedupe_robots_paths(raw_rb.get("blocked_pdf_paths"), ensure_trailing_slash=True),
        "media_policies": media_policies,
        "blocked_media_paths": _dedupe_robots_paths(raw_rb.get("blocked_media_paths"), ensure_trailing_slash=True),
        "blocked_extensions": blocked_extensions,
        "custom_allow": _dedupe_robots_paths(raw_rb.get("custom_allow"), ensure_trailing_slash=False),
        "custom_disallow": _dedupe_robots_paths(raw_rb.get("custom_disallow"), ensure_trailing_slash=False),
        "extra_sitemaps": extra_sitemaps,
    }


def normalize_seo_config(seo_config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return a clean deep-copied SEO config merged with defaults."""
    raw = seo_config if isinstance(seo_config, Mapping) else {}
    raw_sm = raw.get("sitemap") if isinstance(raw.get("sitemap"), Mapping) else {}
    raw_rb = raw.get("robots") if isinstance(raw.get("robots"), Mapping) else {}
    return {
        "sitemap": _normalize_sitemap_config(raw_sm),
        "robots": _normalize_robots_config(raw_rb),
    }


def normalize_lock_rules(raw_rules: Any) -> list[dict[str, Any]]:
    """Normalize a list of configurable lock rules."""
    if not isinstance(raw_rules, Sequence) or isinstance(raw_rules, (str, bytes)):
        return []
    out: list[dict[str, Any]] = []
    for item in raw_rules:
        if not isinstance(item, Mapping):
            continue
        rtype = str(item.get("type") or "").strip().lower()
        if rtype not in VALID_LOCK_RULE_TYPES:
            continue
        enabled = bool(item.get("enabled", True))
        label = str(item.get("label") or "").strip()
        if rtype == "meta_noindex":
            out.append({"type": rtype, "label": label or "noindex", "enabled": enabled})
        elif rtype == "path_glob":
            pat = str(item.get("pattern") or "").strip().replace("\\", "/")
            if pat:
                out.append({"type": rtype, "pattern": pat, "label": label or f"路徑 {pat}", "enabled": enabled})
        elif rtype == "meta_match":
            mname = str(item.get("name") or "").strip().lower()
            mval = str(item.get("value") or "").strip()
            if mname:
                out.append({"type": rtype, "name": mname, "value": mval, "label": label or f"meta:{mname}", "enabled": enabled})
        elif rtype == "field_truthy":
            fld = str(item.get("field") or "").strip()
            if fld:
                out.append({"type": rtype, "field": fld, "label": label or fld, "enabled": enabled})
        elif rtype == "field_equals":
            fld = str(item.get("field") or "").strip()
            val = str(item.get("value") or "").strip()
            if fld:
                out.append({"type": rtype, "field": fld, "value": val, "label": label or f"{fld}={val}", "enabled": enabled})
    return out


def resolve_lock_rules(seo_config: Mapping[str, Any] | None = None, mode: str = "azustock_site") -> list[dict[str, Any]]:
    """Return effective lock rules for the given mode, falling back to mode defaults when unset."""
    cfg = normalize_seo_config(seo_config)["sitemap"]
    custom = cfg.get("lock_rules")
    if custom is not None:
        return [dict(r) for r in custom]
    defaults = DEFAULT_GENERIC_LOCK_RULES if mode == "generic_static" else DEFAULT_STRUCTURED_LOCK_RULES
    return [dict(r) for r in defaults]


def evaluate_entry_lock_reasons(entry: Mapping[str, Any], lock_rules: Sequence[Mapping[str, Any]]) -> list[str]:
    """Evaluate configurable lock rules against a structured project/article entry."""
    import fnmatch
    reasons: list[str] = []
    entry_id = str(entry.get("id") or "")
    for rule in lock_rules:
        if not rule.get("enabled", True):
            continue
        rtype = str(rule.get("type") or "")
        label = str(rule.get("label") or rtype)
        matched = False
        if rtype == "field_truthy":
            fld = str(rule.get("field") or "")
            matched = bool(fld and is_truthy_flag(entry.get(fld)))
        elif rtype == "field_equals":
            fld = str(rule.get("field") or "")
            val = str(rule.get("value") or "").strip().lower()
            matched = bool(fld and str(entry.get(fld) or "").strip().lower() == val)
        elif rtype == "path_glob" and entry_id:
            pat = str(rule.get("pattern") or "").strip()
            matched = bool(pat and (fnmatch.fnmatch(entry_id, pat) or fnmatch.fnmatch("/" + entry_id, pat)))
        if matched and label not in reasons:
            reasons.append(label)
    return reasons


def evaluate_page_lock_reasons(page: Mapping[str, Any], lock_rules: Sequence[Mapping[str, Any]]) -> list[str]:
    """Evaluate configurable lock rules against a scanned static HTML page."""
    import fnmatch
    reasons: list[str] = []
    rel = str(page.get("rel_path") or "").lstrip("/")
    rel_slash = "/" + rel
    meta_tags = page.get("meta_tags") if isinstance(page.get("meta_tags"), Mapping) else {}
    for rule in lock_rules:
        if not rule.get("enabled", True):
            continue
        rtype = str(rule.get("type") or "")
        label = str(rule.get("label") or rtype)
        matched = False
        if rtype == "meta_noindex":
            matched = bool(page.get("noindex"))
        elif rtype == "path_glob" and rel:
            pat = str(rule.get("pattern") or "").strip().replace("\\", "/")
            if pat.endswith("/"):
                norm_p = pat.lstrip("/")
                matched = rel.startswith(norm_p) or rel_slash.startswith(pat)
            elif pat:
                matched = fnmatch.fnmatch(rel, pat.lstrip("/")) or fnmatch.fnmatch(rel_slash, pat)
        elif rtype == "meta_match":
            mname = str(rule.get("name") or "").strip().lower()
            mval = str(rule.get("value") or "").strip().lower()
            if mname and mname in meta_tags:
                actual = str(meta_tags[mname] or "").lower()
                matched = (not mval) or (mval in actual)
        if matched and label not in reasons:
            reasons.append(label)
    return reasons


def is_truthy_flag(value: Any) -> bool:
    """Treat booleans and non-empty strings (e.g. sensitive template expressions) as active flags."""
    if value is None or value is False or value == 0:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return bool(value)


_FIELD_CAT_VISIBILITY_RE = re.compile(
    r"(?:hidden|lock|key|sensitive|private|secret|visibility|auth|access|restrict|noindex|exclude|nsfw)",
    re.I,
)
_FIELD_CAT_STATUS_RE = re.compile(
    r"^(?:is_|has_|pinned$|status$|state$|archived$|wip$|draft$|featured$|active$|published$|enabled$)",
    re.I,
)
_FIELD_CAT_TAXONOMY_RE = re.compile(
    r"(?:category|group|order|sort|lang|locale|section|type|kind|series|collection)",
    re.I,
)
_FIELD_CAT_META_RE = re.compile(
    r"(?:path|image|cover|link|url|meta|version|read_|min_|max_|count|size|author|license|theme)",
    re.I,
)


def _classify_field_category(name: str, dominant_type: str) -> str:
    if _FIELD_CAT_VISIBILITY_RE.search(name):
        return "visibility"
    if _FIELD_CAT_STATUS_RE.search(name) or dominant_type == "bool":
        return "status"
    if _FIELD_CAT_TAXONOMY_RE.search(name):
        return "taxonomy"
    if _FIELD_CAT_META_RE.search(name):
        return "meta"
    return "custom"


def collect_structured_field_catalog(projects: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Auto-discover candidate scalar fields with inferred type, occurrence count, and generic category."""
    skip = {"id", "title", "desc", "description", "articles", "tags", "date", "updated", "url", "image", "cover", "content", "path", "file"}
    counts: dict[str, int] = {}
    type_votes: dict[str, dict[str, int]] = {}
    for proj in projects:
        if not isinstance(proj, Mapping):
            continue
        for obj in (proj, *(a for a in (proj.get("articles") or ()) if isinstance(a, Mapping))):
            for k, v in obj.items():
                ks = str(k or "").strip()
                if not ks or ks in skip or ks.startswith("_"):
                    continue
                if not (isinstance(v, (bool, str, int, float)) or v is None):
                    continue
                counts[ks] = counts.get(ks, 0) + 1
                tv = type_votes.setdefault(ks, {})
                if isinstance(v, bool):
                    tname = "bool"
                elif isinstance(v, (int, float)):
                    tname = "num"
                elif isinstance(v, str):
                    tname = "str"
                else:
                    tname = ""
                if tname:
                    tv[tname] = tv.get(tname, 0) + 1
    out: list[dict[str, Any]] = []
    for ks in sorted(counts):
        tv = type_votes.get(ks) or {}
        dom = max(tv.items(), key=lambda x: x[1])[0] if tv else "str"
        out.append({
            "name": ks,
            "type": dom,
            "count": counts[ks],
            "category": _classify_field_category(ks, dom),
        })
    return out


def evaluate_entry_lock_indices(entry: Mapping[str, Any], lock_rules: Sequence[Mapping[str, Any]]) -> list[int]:
    """Return 0-based indices of enabled lock rules matched by a structured entry."""
    hits: list[int] = []
    for idx, rule in enumerate(lock_rules):
        if evaluate_entry_lock_reasons(entry, (rule,)):
            hits.append(idx)
    return hits


def evaluate_page_lock_indices(page: Mapping[str, Any], lock_rules: Sequence[Mapping[str, Any]]) -> list[int]:
    """Return 0-based indices of enabled lock rules matched by a scanned static HTML page."""
    hits: list[int] = []
    for idx, rule in enumerate(lock_rules):
        if evaluate_page_lock_reasons(page, (rule,)):
            hits.append(idx)
    return hits


def _is_entry_excluded(
    entry: Mapping[str, Any],
    *,
    include_wip: bool,
    lock_rules: Sequence[Mapping[str, Any]] = (),
) -> bool:
    if lock_rules and evaluate_entry_lock_reasons(entry, lock_rules):
        return True
    if not include_wip and is_truthy_flag(entry.get("is_wip")):
        return True
    return False


def is_public_indexable(
    project: Mapping[str, Any],
    article: Mapping[str, Any] | None = None,
    *,
    include_wip: bool = True,
    seo_config: Mapping[str, Any] | None = None,
) -> bool:
    """Return True only when a project (and optional article) is safe for public SEO/feed output."""
    if not isinstance(project, Mapping):
        return False
    lock_rules = resolve_lock_rules(seo_config, "azustock_site")
    if _is_entry_excluded(project, include_wip=include_wip, lock_rules=lock_rules):
        return False
    if article is not None:
        if not isinstance(article, Mapping):
            return False
        if _is_entry_excluded(article, include_wip=include_wip, lock_rules=lock_rules):
            return False
    return True


def _is_public_log_record(rec: Any) -> bool:
    """Return True when a changelogs.json record is public (non-hidden, < 4 version segments)."""
    if not isinstance(rec, Mapping):
        return False
    if is_truthy_flag(rec.get("hidden")) or is_truthy_flag(rec.get("is_hidden")):
        return False
    version = str(rec.get("version") or rec.get("id") or "").strip()
    return version.count(".") < 3


def parse_iso_date(raw: Any) -> str | None:
    """Return canonical YYYY-MM-DD when raw is a strict valid calendar date, else None."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not _ISO_DATE_RE.fullmatch(text):
        return None
    try:
        _date.fromisoformat(text)
    except ValueError:
        return None
    return text


def project_share_relpath(project_id: str) -> str:
    return f"api/{project_id}/index.html"


def article_share_relpath(project_id: str, article_id: str) -> str:
    return f"api/{project_id}/{article_id}/index.html"


def project_share_url(site_url: str, project_id: str) -> str:
    origin = _normalize_origin(site_url)
    return f"{origin}/api/{quote(str(project_id), safe='')}/index.html"


def article_share_url(site_url: str, project_id: str, article_id: str) -> str:
    origin = _normalize_origin(site_url)
    return f"{origin}/api/{quote(str(project_id), safe='')}/{quote(str(article_id), safe='')}/index.html"


def project_spa_url(site_url: str, project_id: str) -> str:
    origin = _normalize_origin(site_url)
    return f"{origin}/?p={quote(str(project_id), safe='')}"


def article_spa_url(site_url: str, project_id: str, article_id: str) -> str:
    origin = _normalize_origin(site_url)
    return f"{origin}/?p={quote(str(project_id), safe='')}&a={quote(str(article_id), safe='')}"


def sitemap_entry_url(site_url: str, project_id: str, article_id: str | None = None, *, url_mode: str = "spa") -> str:
    mode = str(url_mode or "spa").strip().lower()
    if mode == "api":
        return article_share_url(site_url, project_id, article_id) if article_id else project_share_url(site_url, project_id)
    return article_spa_url(site_url, project_id, article_id) if article_id else project_spa_url(site_url, project_id)


def changelog_url(site_url: str, version: str) -> str:
    origin = _normalize_origin(site_url)
    return f"{origin}/?sys=changelog&v={quote(str(version), safe='')}"


def _collect_entry_lock_reasons(
    project: Mapping[str, Any],
    article: Mapping[str, Any] | None,
    lock_rules: Sequence[Mapping[str, Any]],
) -> list[str]:
    reasons: list[str] = []
    for obj in (project, article):
        if isinstance(obj, Mapping):
            for r in evaluate_entry_lock_reasons(obj, lock_rules):
                if r not in reasons:
                    reasons.append(r)
    return reasons


def _evaluate_default_sitemap_inclusion(
    project: Mapping[str, Any],
    article: Mapping[str, Any] | None,
    cfg: Mapping[str, Any],
    is_wip: bool,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    default_included = True
    excluded_cats = {c.lower() for c in cfg.get("exclude_categories") or ()}
    proj_cat = str(project.get("category") or "").strip().lower() if isinstance(project, Mapping) else ""
    if proj_cat and proj_cat in excluded_cats:
        default_included = False
        reasons.append("category_excluded")
    if article is None and not cfg["include_projects"]:
        default_included = False
        reasons.append("projects_disabled")
    if article is not None and not cfg["include_articles"]:
        default_included = False
        reasons.append("articles_disabled")
    if is_wip and not cfg["include_wip"]:
        default_included = False
        reasons.append("wip")
    return default_included, reasons


def evaluate_sitemap_entry(
    project: Mapping[str, Any],
    article: Mapping[str, Any] | None = None,
    *,
    site_url: str = "",
    seo_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate sitemap inclusion, lock status, reasons, and resolved lastmod for a project or article."""
    cfg = normalize_seo_config(seo_config)["sitemap"]
    proj_id = str(project.get("id") or "") if isinstance(project, Mapping) else ""
    art_id = str(article.get("id") or "") if isinstance(article, Mapping) else ""
    key = f"{proj_id}/{art_id}" if article is not None else proj_id

    hard_reasons = _collect_entry_lock_reasons(project, article, resolve_lock_rules(seo_config, "azustock_site"))
    override = cfg["overrides"].get(key)
    entry_obj = article if article is not None else project
    base_date = parse_iso_date(entry_obj.get("date")) if isinstance(entry_obj, Mapping) else None
    lastmod = override.get("lastmod") if override and override.get("lastmod") else base_date
    has_valid_ids = bool(proj_id and (article is None or art_id))
    loc = sitemap_entry_url(site_url, proj_id, art_id if article is not None else None, url_mode=cfg["url_mode"]) if (site_url and has_valid_ids) else ""

    if hard_reasons or not has_valid_ids:
        return {
            "key": key,
            "loc": loc,
            "included": False,
            "locked_excluded": True,
            "reasons": hard_reasons or ["invalid_id"],
            "override": override,
            "lastmod": lastmod,
            "default_lastmod": base_date,
        }

    is_wip = bool(
        is_truthy_flag(project.get("is_wip"))
        or (article is not None and is_truthy_flag(article.get("is_wip")))
    )
    default_included, reasons = _evaluate_default_sitemap_inclusion(project, article, cfg, is_wip)
    included = default_included
    if override and "include" in override:
        included = bool(override["include"])
        if included and not default_included:
            reasons.append("manual_include")
        elif not included:
            reasons.append("manual_exclude")

    return {
        "key": key,
        "loc": loc,
        "included": included,
        "locked_excluded": False,
        "reasons": reasons,
        "override": override,
        "lastmod": lastmod,
        "default_lastmod": base_date,
        "default_included": default_included,
        "is_wip": is_wip,
    }


AI_CRAWLER_USER_AGENTS: tuple[str, ...] = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "Claude-Web",
    "anthropic-ai",
    "Google-Extended",
    "GoogleOther",
    "CCBot",
    "Bytespider",
    "Meta-ExternalAgent",
    "Meta-ExternalFetcher",
    "FacebookBot",
    "Applebot-Extended",
    "Amazonbot",
    "PerplexityBot",
    "Diffbot",
    "Omgilibot",
    "cohere-ai",
    "ImagesiftBot",
)


def compute_robots_allow_rules(seo_config: Mapping[str, Any] | None = None) -> list[str]:
    """Return ordered, deduplicated custom Allow rules under User-agent: * from seo_config."""
    rb = normalize_seo_config(seo_config)["robots"]
    return list(rb["custom_allow"])


def compute_robots_disallow_rules(seo_config: Mapping[str, Any] | None = None) -> list[str]:
    """Return ordered, deduplicated Disallow rules under User-agent: * from seo_config."""
    rb = normalize_seo_config(seo_config)["robots"]
    rules: list[str] = []
    seen: set[str] = set()

    def _add(rule: str) -> None:
        if rule and rule not in seen:
            seen.add(rule)
            rules.append(rule)

    def _add_ext_rule(prefix: str, ext: str) -> None:
        # RFC 9309: '$' anchors to the end of path+query, so emit both exact-end
        # and query-string forms to block cache-busted URLs (e.g. .pdf?v=...)
        # without prefix-colliding with longer extensions (e.g. .js vs .json).
        _add(f"{prefix}*{ext}$")
        _add(f"{prefix}*{ext}?*")

    if rb["block_api_share_pages"]:
        _add("/api/")
    if rb["block_source_files"]:
        _add_ext_rule("/", ".md")
        for rule in ("/tools/", "/src/", "/locales/", "/logs/"):
            _add(rule)

    media_policies = rb["media_policies"]
    media_folders = rb["blocked_media_paths"]
    pdf_folders = list(dict.fromkeys([*rb["blocked_pdf_paths"], *media_folders]))

    for mtype, exts in MEDIA_TYPE_EXTENSIONS.items():
        pol = media_policies.get(mtype, "allow")
        if pol == "block_all":
            for ext in exts:
                _add_ext_rule("/", ext)
        elif pol == "block_paths":
            folders = pdf_folders if mtype == "pdf" else media_folders
            for folder in folders:
                norm = normalize_robots_path(folder, ensure_trailing_slash=True)
                if norm:
                    for ext in exts:
                        _add_ext_rule(norm, ext)

    for ext in rb["blocked_extensions"]:
        _add_ext_rule("/", ext)

    for custom in rb["custom_disallow"]:
        _add(custom)

    return rules


def _robots_rule_matches(norm_path: str, rule: str) -> bool:
    if not rule:
        return False
    end_anchor = rule.endswith("$")
    pattern_body = rule[:-1] if end_anchor else rule
    regex_str = "^" + re.escape(pattern_body).replace(r"\*", ".*") + ("$" if end_anchor else "")
    case_insensitive = bool(re.search(r"\.[a-z0-9]{1,12}(?:\?\*)?$", pattern_body, re.IGNORECASE))
    return bool(re.match(regex_str, norm_path, flags=re.IGNORECASE if case_insensitive else 0))


def evaluate_robots_path(
    rel_path: str,
    disallow_rules: Sequence[str],
    allow_rules: Sequence[str] = (),
) -> dict[str, Any]:
    """Evaluate a path against robots.txt Allow/Disallow rules using Google's longest-match precedence."""
    norm = "/" + str(rel_path or "").strip().lstrip("/").replace("\\", "/")
    best_allow = ""
    for rule in ("/", *allow_rules):
        if _robots_rule_matches(norm, rule) and len(rule) > len(best_allow):
            best_allow = rule
    best_disallow = ""
    for rule in disallow_rules:
        if _robots_rule_matches(norm, rule) and len(rule) > len(best_disallow):
            best_disallow = rule

    if best_disallow and len(best_disallow) > len(best_allow):
        return {
            "path": norm,
            "allowed": False,
            "matched_rule": best_disallow,
            "matched_type": "disallow",
        }
    if best_allow and best_allow != "/":
        return {
            "path": norm,
            "allowed": True,
            "matched_rule": best_allow,
            "matched_type": "allow",
        }
    return {
        "path": norm,
        "allowed": True,
        "matched_rule": None,
        "matched_type": "default",
    }


def render_robots_txt(
    site_url: str,
    *,
    block_ai_crawlers: bool | None = None,
    seo_config: Mapping[str, Any] | None = None,
) -> str:
    """Render robots.txt allowing standard search engines while applying configured AI/media/custom rules."""
    origin = _normalize_origin(site_url)
    cfg = normalize_seo_config(seo_config)
    use_block_ai = cfg["robots"]["block_ai_crawlers"] if block_ai_crawlers is None else bool(block_ai_crawlers)
    allow_rules = compute_robots_allow_rules(cfg)
    disallow_rules = compute_robots_disallow_rules(cfg)

    lines: list[str] = []
    if use_block_ai:
        lines.append("# Block major AI training and scraping crawlers")
        for agent in AI_CRAWLER_USER_AGENTS:
            lines.append(f"User-agent: {agent}")
        lines.append("Disallow: /")
        lines.append("")
    lines.extend([
        "# Allow standard search engines",
        "User-agent: *",
        "Allow: /",
    ])
    for rule in allow_rules:
        if rule != "/":
            lines.append(f"Allow: {rule}")
    for rule in disallow_rules:
        lines.append(f"Disallow: {rule}")
    primary_sitemap = f"{origin}/sitemap.xml"
    lines.extend([
        "",
        f"Sitemap: {primary_sitemap}",
    ])
    for extra in cfg["robots"].get("extra_sitemaps") or ():
        if extra != primary_sitemap:
            lines.append(f"Sitemap: {extra}")
    return "\n".join(lines) + "\n"


def render_sitemap_xml(
    projects_doc: Mapping[str, Any] | None,
    site_url: str,
    *,
    logs_doc: Mapping[str, Any] | None = None,
    seo_config: Mapping[str, Any] | None = None,
) -> tuple[str, int]:
    """Render deterministic UTF-8 LF sitemap.xml; returns (xml_text, url_count)."""
    origin = _normalize_origin(site_url)
    cfg = normalize_seo_config(seo_config)
    url_entries: list[tuple[str, str | None]] = []
    seen_locs: set[str] = set()
    latest_dates: list[str] = []

    if isinstance(projects_doc, Mapping):
        for project in projects_doc.get("projects") or ():
            if not isinstance(project, Mapping):
                continue
            proj_id = str(project.get("id") or "")
            if not proj_id:
                continue
            proj_eval = evaluate_sitemap_entry(project, None, site_url=origin, seo_config=cfg)
            if proj_eval["included"] and proj_eval["loc"]:
                if proj_eval["lastmod"]:
                    latest_dates.append(proj_eval["lastmod"])
                if proj_eval["loc"] not in seen_locs:
                    seen_locs.add(proj_eval["loc"])
                    url_entries.append((proj_eval["loc"], proj_eval["lastmod"]))

            # Even if include_projects is False (or project page manually excluded),
            # non-locked public articles can still be indexed individually.
            if proj_eval["locked_excluded"]:
                continue

            for article in project.get("articles") or ():
                if not isinstance(article, Mapping):
                    continue
                art_id = str(article.get("id") or "")
                if not art_id:
                    continue
                art_eval = evaluate_sitemap_entry(project, article, site_url=origin, seo_config=cfg)
                if not art_eval["included"] or not art_eval["loc"]:
                    continue
                if art_eval["lastmod"]:
                    latest_dates.append(art_eval["lastmod"])
                if art_eval["loc"] not in seen_locs:
                    seen_locs.add(art_eval["loc"])
                    url_entries.append((art_eval["loc"], art_eval["lastmod"]))

    if isinstance(logs_doc, Mapping):
        for rec in logs_doc.get("logs") or ():
            if not _is_public_log_record(rec):
                continue
            log_date = parse_iso_date(rec.get("date"))
            if log_date:
                latest_dates.append(log_date)

    home_lastmod = max(latest_dates) if latest_dates else None
    all_entries = [(f"{origin}/", home_lastmod), *url_entries]

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<urlset xmlns="{SITEMAP_NS}">',
    ]
    for loc, lastmod in all_entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{_xml_text(loc)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n", len(all_entries)


def _dedupe_categories(values: Sequence[Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = str(raw or "").strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def render_atom_feed_xml(
    projects_doc: Mapping[str, Any] | None,
    logs_doc: Mapping[str, Any] | None,
    site_url: str,
    *,
    max_entries: int = DEFAULT_MAX_FEED_ENTRIES,
    reserved_articles: int = DEFAULT_RESERVED_ARTICLES,
    site_title: str = DEFAULT_SITE_TITLE,
    site_subtitle: str = DEFAULT_SITE_SUBTITLE,
    author_name: str = DEFAULT_AUTHOR_NAME,
    tz_offset: str = DEFAULT_FEED_TIMEZONE,
) -> tuple[str, int]:
    """Render deterministic Atom 1.0 feed.xml with reserved article slots; returns (xml_text, entry_count)."""
    origin = _normalize_origin(site_url)
    limit = max(0, int(max_entries))
    raw_articles: list[dict[str, Any]] = []
    raw_logs: list[dict[str, Any]] = []

    if isinstance(projects_doc, Mapping):
        for project in projects_doc.get("projects") or ():
            if not isinstance(project, Mapping):
                continue
            proj_id = str(project.get("id") or "")
            if not proj_id or not is_public_indexable(project, include_wip=False):
                continue
            proj_title = str(project.get("title") or proj_id).strip()
            for article in project.get("articles") or ():
                if not isinstance(article, Mapping):
                    continue
                art_id = str(article.get("id") or "")
                if not art_id or not is_public_indexable(project, article, include_wip=False):
                    continue
                art_date = parse_iso_date(article.get("date"))
                if not art_date:
                    continue
                art_title = str(article.get("title") or art_id).strip()
                display_title = (
                    f"{art_title} — {proj_title}"
                    if proj_title and proj_title != art_title
                    else art_title
                )
                href = article_share_url(origin, proj_id, art_id)
                tags = article.get("tags") if isinstance(article.get("tags"), list) else []
                raw_articles.append({
                    "kind": "article",
                    "date": art_date,
                    "sort_id": f"{proj_id}/{art_id}",
                    "title": display_title,
                    "id": href,
                    "link": href,
                    "updated": f"{art_date}T00:00:00{tz_offset}",
                    "summary": str(article.get("description") or "").strip(),
                    "categories": _dedupe_categories(tags),
                })

    if isinstance(logs_doc, Mapping):
        for rec in logs_doc.get("logs") or ():
            if not _is_public_log_record(rec):
                continue
            version = str(rec.get("version") or rec.get("id") or "").strip()
            log_date = parse_iso_date(rec.get("date"))
            if not version or not log_date:
                continue
            status = str(rec.get("status") or "").strip()
            display_title = f"[{status}] {version}" if status else version
            href = changelog_url(origin, version)
            cats = ["changelog"]
            if status:
                cats.append(status.lower())
            raw_logs.append({
                "kind": "changelog",
                "date": log_date,
                "sort_id": version,
                "title": display_title,
                "id": href,
                "link": href,
                "updated": f"{log_date}T00:00:00{tz_offset}",
                "summary": str(rec.get("description") or "").strip(),
                "categories": _dedupe_categories(cats),
            })

    sort_key = lambda item: (item["date"], 1 if item["kind"] == "changelog" else 0, item["sort_id"])
    raw_articles.sort(key=sort_key, reverse=True)
    raw_logs.sort(key=sort_key, reverse=True)
    quota = max(0, min(int(reserved_articles), limit, len(raw_articles)))
    guaranteed = raw_articles[:quota]
    remainder = sorted(raw_articles[quota:] + raw_logs, key=sort_key, reverse=True)
    entries = sorted(guaranteed + remainder[: max(0, limit - len(guaranteed))], key=sort_key, reverse=True)
    feed_updated = entries[0]["updated"] if entries else FALLBACK_ATOM_UPDATED

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<feed xmlns="{ATOM_NS}" xml:lang="zh-TW">',
        f"  <title>{_xml_text(site_title)}</title>",
        f"  <subtitle>{_xml_text(site_subtitle)}</subtitle>",
        f'  <link href="{_xml_attr(origin + "/feed.xml")}" rel="self" type="application/atom+xml"/>',
        f'  <link href="{_xml_attr(origin + "/")}" rel="alternate" type="text/html"/>',
        f"  <id>{_xml_text(origin + '/feed.xml')}</id>",
        f"  <updated>{feed_updated}</updated>",
        "  <author>",
        f"    <name>{_xml_text(author_name)}</name>",
        "  </author>",
    ]
    for item in entries:
        lines.append("  <entry>")
        lines.append(f"    <title>{_xml_text(item['title'])}</title>")
        lines.append(f'    <link href="{_xml_attr(item["link"])}" rel="alternate" type="text/html"/>')
        lines.append(f"    <id>{_xml_text(item['id'])}</id>")
        lines.append(f"    <updated>{item['updated']}</updated>")
        if item["summary"]:
            lines.append(f'    <summary type="text">{_xml_text(item["summary"])}</summary>')
        for cat in item["categories"]:
            lines.append(f'    <category term="{_xml_attr(cat)}"/>')
        lines.append("  </entry>")
    lines.append("</feed>")
    return "\n".join(lines) + "\n", len(entries)


# ============================================================================
# Dual-Mode Generic Static Site Support (AzuWorkflows SEO & Sitemap Studio)
# ============================================================================

GENERIC_SKIP_DIRS = frozenset({
    ".git", "node_modules", ".azu-backups", "__pycache__", ".venv", "venv",
    "tools", "scripts", "tests", ".github", "dist", "build", "_site", ".next",
})

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_META_TAG_RE = re.compile(r"<meta\s+([^>]+?)/?>", re.I | re.S)
_LINK_TAG_RE = re.compile(r"<link\s+([^>]+?)/?>", re.I | re.S)
_ATTR_RE = re.compile(r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))""")
_SITEMAP_LOC_RE = re.compile(r"<loc>\s*(https?://[^<\s]+?)\s*</loc>", re.I)


def detect_seo_mode(root: Path) -> str:
    """Detect whether target repo is an Azustock site or a generic static website."""
    cfg_path = Path(root) / "tools" / "config" / "site_config.json"
    if cfg_path.is_file():
        return "azustock_site"
    return "generic_static"


def _parse_html_attrs(tag_attrs: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in _ATTR_RE.finditer(tag_attrs or ""):
        k = m.group(1).lower()
        v = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else (m.group(4) or ""))
        out[k] = v.strip()
    return out


def infer_static_site_url(root: Path, saved_url: str = "") -> str:
    """Infer canonical site origin from saved config, CNAME, index.html canonical, or sitemap.xml."""
    cand = str(saved_url or "").strip().rstrip("/")
    if cand and re.match(r"^https?://", cand, re.I):
        return cand
    cname = Path(root) / "CNAME"
    if cname.is_file():
        try:
            line = cname.read_text(encoding="utf-8-sig").strip().splitlines()[0].strip()
            if line and "." in line and " " not in line:
                return line.rstrip("/") if re.match(r"^https?://", line, re.I) else f"https://{line.rstrip('/')}"
        except (OSError, IndexError):
            pass
    idx = Path(root) / "index.html"
    if idx.is_file():
        try:
            raw = idx.read_text(encoding="utf-8", errors="ignore")[:16000]
            for lm in _LINK_TAG_RE.finditer(raw):
                attrs = _parse_html_attrs(lm.group(1))
                if attrs.get("rel", "").lower() == "canonical" and re.match(r"^https?://", attrs.get("href", ""), re.I):
                    from urllib.parse import urlsplit
                    sp = urlsplit(attrs["href"])
                    if sp.scheme and sp.netloc:
                        return f"{sp.scheme}://{sp.netloc}"
        except OSError:
            pass
    sm = Path(root) / "sitemap.xml"
    if sm.is_file():
        try:
            raw = sm.read_text(encoding="utf-8", errors="ignore")[:16000]
            m = _SITEMAP_LOC_RE.search(raw)
            if m:
                from urllib.parse import urlsplit
                sp = urlsplit(m.group(1))
                if sp.scheme and sp.netloc:
                    return f"{sp.scheme}://{sp.netloc}"
        except OSError:
            pass
    return "https://example.com"


def _is_skipped_path(rel_parts: tuple[str, ...]) -> bool:
    for part in rel_parts[:-1]:
        if part in GENERIC_SKIP_DIRS or part.startswith("."):
            return True
    return False


def is_special_html_path(rel_posix: str) -> bool:
    """Return True for 404.html or search-engine verification HTML files."""
    name = Path(str(rel_posix or "")).name
    return bool(_SPECIAL_HTML_RE.match(name))


def format_generic_url_path(rel_posix: str, style: str = "html") -> str:
    """Format a relative .html path according to generic_url_style ('html' | 'clean' | 'slash')."""
    low = rel_posix.lower()
    if low == "index.html":
        return "/"
    if low.endswith("/index.html"):
        return "/" + rel_posix[:-len("index.html")]
    st = str(style or "html").strip().lower()
    if st == "clean" and low.endswith(".html"):
        return "/" + rel_posix[:-5]
    if st == "slash" and low.endswith(".html"):
        return "/" + rel_posix[:-5] + "/"
    return "/" + rel_posix


def resolve_publish_root(repo_root: Path, publish_root: str = "") -> Path:
    """Resolve repo_root / publish_root safely; fallback to repo_root if empty or invalid."""
    base = Path(repo_root).expanduser().resolve()
    rel = normalize_publish_root(publish_root)
    if not rel:
        return base
    cand = (base / rel).resolve()
    if cand.is_relative_to(base) and cand.is_dir():
        return cand
    return base


def _iter_pruned_html_files(scan_root: Path, *, in_subdir: bool) -> list[Path]:
    """Walk scan_root for *.html files while pruning skipped directories in-place."""
    out: list[Path] = []
    if not scan_root.is_dir():
        return out
    for cur_dir, dirs, files in os.walk(scan_root):
        cur_p = Path(cur_dir)
        rel_dir_parts = cur_p.relative_to(scan_root).parts
        pruned: list[str] = []
        for d in sorted(dirs):
            if in_subdir:
                if d.startswith(".") or d == "node_modules":
                    continue
            elif _is_skipped_path((*rel_dir_parts, d, "_")):
                continue
            pruned.append(d)
        dirs[:] = pruned
        for fn in sorted(files):
            if fn.lower().endswith(".html"):
                out.append(cur_p / fn)
    return out


def detect_publish_roots(repo_root: Path) -> list[dict[str, Any]]:
    """Detect candidate publish directories (repo root + existing dist/docs/public/build/out/_site with HTML)."""
    base = Path(repo_root).expanduser().resolve()
    results: list[dict[str, Any]] = []
    root_html = sum(1 for _ in _iter_pruned_html_files(base, in_subdir=False)) if base.is_dir() else 0
    results.append({"path": "", "label": "專案根目錄 (.)", "html_count": root_html})
    for cand in PUBLISH_ROOT_CANDIDATES:
        sub = base / cand
        if not sub.is_dir():
            continue
        cnt = sum(1 for _ in _iter_pruned_html_files(sub, in_subdir=True))
        if cnt > 0:
            results.append({"path": cand, "label": f"{cand}/", "html_count": cnt})
    return results


def get_git_lastmod_map(repo_root: Path) -> dict[str, str]:
    """Return {repo_rel_posix: 'YYYY-MM-DD'} from a single fast git log pass; {} on failure."""
    base = Path(repo_root).expanduser().resolve()
    if not (base / ".git").exists():
        return {}
    git_args = ["log", "--name-only", "--pretty=format:__AZU_DATE__:%cs", "-n", "400"]
    try:
        from tools import tool_runtime as _tr
        rc, stdout, _ = _tr.run_git(base, git_args, timeout=5)
    except ImportError:
        import os
        import subprocess
        env = dict(os.environ)
        env.setdefault("GIT_TERMINAL_PROMPT", "0")
        try:
            proc = subprocess.run(
                ["git", "-c", "core.quotepath=false", *git_args],
                cwd=str(base),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                env=env,
                check=False,
            )
            rc, stdout = proc.returncode, proc.stdout or ""
        except (OSError, subprocess.SubprocessError):
            return {}
    if rc != 0:
        return {}
    out: dict[str, str] = {}
    cur_date = ""
    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("__AZU_DATE__:"):
            cand = line.split(":", 1)[1].strip()
            cur_date = cand if parse_iso_date(cand) else ""
        elif cur_date:
            norm = line.replace("\\", "/").lstrip("/")
            out.setdefault(norm, cur_date)
    return out


def scan_static_html_pages(
    root: Path,
    *,
    repo_root: Path | None = None,
    url_style: str = "html",
    lastmod_source: str = "auto",
) -> list[dict[str, Any]]:
    """Scan a generic static publish root for .html pages and extract basic SEO metadata."""
    from datetime import datetime, timezone
    import html as _html

    scan_root = Path(root).resolve()
    git_base = Path(repo_root).resolve() if repo_root is not None else scan_root
    lm_src = str(lastmod_source or "auto").strip().lower()
    if lm_src not in VALID_LASTMOD_SOURCES:
        lm_src = "auto"
    git_map = get_git_lastmod_map(git_base) if lm_src in ("auto", "git") else {}
    in_subdir = scan_root != git_base

    pages: list[dict[str, Any]] = []
    if not scan_root.is_dir():
        return pages
    for path in _iter_pruned_html_files(scan_root, in_subdir=in_subdir):
        rel = path.relative_to(scan_root)
        rel_posix = rel.as_posix()
        try:
            head_raw = path.read_text(encoding="utf-8", errors="ignore")[:24000]
            mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%d")
        except OSError:
            head_raw = ""
            mtime = ""
        tm = _TITLE_RE.search(head_raw)
        title = _html.unescape(re.sub(r"\s+", " ", tm.group(1)).strip()) if tm else rel_posix
        desc = ""
        noindex = False
        meta_tags: dict[str, str] = {}
        for mm in _META_TAG_RE.finditer(head_raw):
            attrs = _parse_html_attrs(mm.group(1))
            name = attrs.get("name", "").lower()
            content = _html.unescape(attrs.get("content", "").strip())
            if name:
                meta_tags.setdefault(name, content)
            if name == "description" and not desc:
                desc = content
            elif name == "robots" and "noindex" in content.lower():
                noindex = True

        try:
            repo_rel = path.relative_to(git_base).as_posix()
        except ValueError:
            repo_rel = rel_posix
        git_date = git_map.get(repo_rel, "")
        if lm_src == "none":
            resolved_lm = ""
        elif lm_src == "git":
            resolved_lm = git_date
        elif lm_src == "mtime":
            resolved_lm = mtime
        else:
            resolved_lm = git_date or mtime

        folder = rel.parts[0] if len(rel.parts) > 1 else "_root"
        pages.append({
            "rel_path": rel_posix,
            "url_path": format_generic_url_path(rel_posix, url_style),
            "folder": folder,
            "title": title or rel_posix,
            "description": desc,
            "lastmod": resolved_lm,
            "noindex": noindex,
            "meta_tags": meta_tags,
            "special_excluded": is_special_html_path(rel_posix),
        })
    return pages


def render_generic_sitemap_xml(
    site_url: str,
    pages: Sequence[Mapping[str, Any]],
    seo: Mapping[str, Any] | None = None,
) -> str:
    """Render sitemap.xml for generic static HTML repositories."""
    origin = _normalize_origin(site_url)
    cfg = normalize_seo_config(seo)
    sm = cfg["sitemap"]
    overrides = sm.get("overrides") or {}
    exclude_special = bool(sm.get("exclude_special_html", True))
    lm_src = sm.get("lastmod_source", "auto")
    url_style = sm.get("generic_url_style", "html")

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<urlset xmlns="{SITEMAP_NS}">',
    ]
    lock_rules = resolve_lock_rules(cfg, "generic_static")
    for pg in pages:
        key = str(pg.get("rel_path") or "")
        ov = overrides.get(key)
        if evaluate_page_lock_reasons(pg, lock_rules):
            continue
        is_special = bool(pg.get("special_excluded")) or is_special_html_path(key)
        if is_special and exclude_special and not (isinstance(ov, Mapping) and ov.get("include") is True):
            continue
        if isinstance(ov, Mapping) and ov.get("include") is False:
            continue
        url_path = format_generic_url_path(key, url_style) if key else str(pg.get("url_path") or "/")
        loc = origin + (url_path if url_path.startswith("/") else "/" + url_path)
        ov_lastmod = parse_iso_date(ov.get("lastmod")) if isinstance(ov, Mapping) else None
        lastmod = ov_lastmod or ("" if lm_src == "none" else parse_iso_date(pg.get("lastmod")))
        lines.append("  <url>")
        lines.append(f"    <loc>{_xml_text(loc)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"
