"""AZUSTOCK Meta / OG 分享卡片與 SEO 檢查器 (SEO & Social Card Inspector).

Scans static website repositories for HTML meta/OG/Twitter/canonical/favicon tags,
robots.txt AI-crawler protection rules, sitemap.xml disk coverage, feed.xml, CNAME,
and serves local og:image previews for live X / Discord / Facebook social cards.
"""
from __future__ import annotations

import html as _html
import json
import os
import mimetypes
import re
import sys
import xml.etree.ElementTree as ET
from http import HTTPStatus
import fnmatch
from pathlib import Path
from urllib.parse import urlsplit

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
for _p in (str(REPO_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tools import tool_runtime  # noqa: E402
from tools.seo_core import AI_CRAWLER_USER_AGENTS as _AI_BOTS  # noqa: E402

SEO_INSPECTOR_HTML = TOOLS_DIR / "seo_inspector.html"
_SKIP_DIRS = tool_runtime.DEFAULT_SKIP_DIRS | {"tools", "scripts", "tests", ".github"}
_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ico", ".avif"}
_SPECIAL_EXEMPT_RE = re.compile(r"^(?:404\.html|google[0-9a-f]{8,}\.html|yandex_[0-9a-f]+\.html)$", re.I)
_LOCAL_HTML_RE = re.compile(r"(?:^|/)[^/]*_local\.html$", re.I)


def _load_exclusion_patterns(root: Path) -> list[str]:
    """Collect path exclusion patterns from robots.txt (User-agent: *) and SEO config lock_rules."""
    patterns: list[str] = []
    rp = root / "robots.txt"
    if rp.is_file():
        in_star = False
        for line in rp.read_text(encoding="utf-8", errors="ignore").splitlines():
            clean = line.split("#", 1)[0].strip()
            if not clean:
                continue
            low = clean.lower()
            if low.startswith("user-agent:"):
                in_star = clean.split(":", 1)[1].strip() == "*"
            elif in_star and low.startswith("disallow:"):
                val = clean.split(":", 1)[1].strip()
                if val and val != "/" and val not in patterns:
                    patterns.append(val)
    for cfg_rel in (".azu-seo.json", "tools/config/site_config.json"):
        cp = root / cfg_rel
        if not cp.is_file():
            continue
        try:
            data = json.loads(cp.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, json.JSONDecodeError):
            continue
        seo_sec = data.get("seo") if isinstance(data, dict) else None
        sm = seo_sec.get("sitemap") if isinstance(seo_sec, dict) else None
        rules = sm.get("lock_rules") if isinstance(sm, dict) else None
        if isinstance(rules, list):
            for r in rules:
                if isinstance(r, dict) and r.get("enabled", True) and r.get("type") == "path_glob":
                    pat = str(r.get("pattern") or "").strip().replace("\\", "/")
                    if pat and pat not in patterns:
                        patterns.append(pat)
    return patterns


def _detect_page_exemption(
    rel_path: str,
    meta_by_name: dict[str, str],
    meta_by_prop: dict[str, str],
    excl_patterns: list[str],
) -> tuple[bool, bool, str]:
    """Return (is_noindex, is_share_page, exclude_reason) for non-public/utility HTML pages."""
    name = rel_path.rsplit("/", 1)[-1]
    robots_val = str(meta_by_name.get("robots") or "").lower()
    is_noindex = "noindex" in robots_val
    is_nofollow = "nofollow" in robots_val
    has_og_card = bool(meta_by_prop.get("og:title") or meta_by_prop.get("og:image"))
    is_share_page = bool(is_noindex and not is_nofollow and has_og_card)

    if _SPECIAL_EXEMPT_RE.match(name):
        return is_noindex, False, "錯誤／驗證頁"
    if _LOCAL_HTML_RE.search(rel_path):
        return is_noindex, False, "本機開發頁"
    if rel_path.lower().startswith("private/"):
        return is_noindex, False, "私有目錄"
    rel_slash = "/" + rel_path.lstrip("/")
    for pat in excl_patterns:
        norm = pat.replace("\\", "/")
        if norm.endswith("/"):
            if rel_path.startswith(norm.lstrip("/")) or rel_slash.startswith(norm):
                return is_noindex, False, f"規則排除 ({pat})"
        elif fnmatch.fnmatch(rel_path, norm.lstrip("/")) or fnmatch.fnmatch(rel_slash, norm):
            return is_noindex, False, f"規則排除 ({pat})"
    if is_noindex and not is_share_page:
        return True, False, "noindex"
    return is_noindex, is_share_page, ""


def _page_group_key(rel_path: str) -> str:
    """Return the top-level folder label for a page path."""
    parts = [p for p in rel_path.split("/") if p]
    if len(parts) <= 1:
        return "根目錄"
    return f"{parts[0]}/"


def _parse_attrs(tag_str: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for m in re.finditer(r'([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'=<>`]+))', tag_str):
        k = m.group(1).lower()
        v = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else (m.group(4) or ""))
        attrs[k] = _html.unescape(v.strip())
    return attrs


def _resolve_local_asset(root: Path, page_path: Path, ref_url: str) -> str:
    """Resolve an absolute/relative URL or domain URL to an existing repo-relative file path."""
    u = str(ref_url or "").strip()
    if not u or u.startswith("data:"):
        return ""
    parsed = urlsplit(u)
    path_part = parsed.path if parsed.scheme in ("http", "https") else u.split("?", 1)[0].split("#", 1)[0]
    if not path_part:
        return ""
    candidates: list[Path] = []
    if path_part.startswith("/"):
        candidates.append((root / path_part.lstrip("/")).resolve())
    else:
        candidates.append((page_path.parent / path_part).resolve())
        candidates.append((root / path_part).resolve())
    for cand in candidates:
        try:
            rel = cand.relative_to(root).as_posix()
        except ValueError:
            continue
        if cand.is_file():
            return rel
    return ""


def _inspect_html_page(root: Path, html_path: Path, excl_patterns: list[str] | None = None) -> dict:
    raw = html_path.read_text(encoding="utf-8", errors="ignore")
    head_idx = raw.lower().find("</head>")
    head = raw[: head_idx + 7] if head_idx != -1 else raw[:8192]
    m_title = re.search(r"<title[^>]*>([\s\S]*?)</title>", head, re.I)
    title = _html.unescape(re.sub(r"\s+", " ", m_title.group(1)).strip()) if m_title else ""

    meta_by_name: dict[str, str] = {}
    meta_by_prop: dict[str, str] = {}
    for m in re.finditer(r"<meta\b[^>]+>", head, re.I):
        a = _parse_attrs(m.group(0))
        content = a.get("content", "")
        if a.get("name"):
            meta_by_name[a["name"].lower()] = content
        if a.get("property"):
            meta_by_prop[a["property"].lower()] = content

    canonical = ""
    manifest = ""
    favicons: list[str] = []
    feed_href = ""
    for m in re.finditer(r"<link\b[^>]+>", head, re.I):
        a = _parse_attrs(m.group(0))
        rel = a.get("rel", "").lower()
        href = a.get("href", "")
        if not href:
            continue
        if "canonical" in rel:
            canonical = href
        elif "manifest" in rel:
            manifest = href
        elif "icon" in rel:
            favicons.append(href)
        elif "alternate" in rel and ("rss" in a.get("type", "").lower() or "atom" in a.get("type", "").lower()):
            feed_href = href

    og_image = meta_by_prop.get("og:image", "")
    tw_image = meta_by_name.get("twitter:image", "")
    local_og = _resolve_local_asset(root, html_path, og_image or tw_image)

    rel_path = html_path.relative_to(root).as_posix()
    is_noindex, is_share_page, exclude_reason = _detect_page_exemption(rel_path, meta_by_name, meta_by_prop, excl_patterns or [])
    excluded = bool(exclude_reason)

    errors: list[str] = []
    advice: list[str] = []
    score = 100
    if not title:
        errors.append("缺少 <title>")
        score -= 20
    elif len(title) > 70:
        advice.append(f"<title> 偏長（{len(title)} 字元）")
        score -= 5
    desc = meta_by_name.get("description", "")
    if not desc:
        errors.append("缺少 meta description")
        score -= 15
    if not meta_by_prop.get("og:title"):
        advice.append("缺少 og:title")
        score -= 12
    if not meta_by_prop.get("og:description"):
        advice.append("缺少 og:description")
        score -= 10
    if not og_image:
        advice.append("缺少 og:image")
        score -= 15
    elif not local_og and (og_image.startswith("/") or og_image.startswith(".")):
        errors.append(f"本機找不到 og:image：{og_image}")
        score -= 10
    if not meta_by_name.get("twitter:card"):
        advice.append("缺少 twitter:card")
        score -= 8
    if not canonical:
        advice.append("缺少 canonical 連結")
        score -= 8
    if not favicons:
        advice.append("缺少 favicon")
        score -= 5

    warnings = errors + advice
    final_score = max(0, score)
    grade = "exempt" if excluded else ("good" if final_score >= 90 else ("warn" if final_score >= 70 else "poor"))

    return {
        "rel_path": rel_path,
        "group": _page_group_key(rel_path),
        "noindex": is_noindex,
        "is_share_page": is_share_page,
        "excluded": excluded,
        "exclude_reason": exclude_reason,
        "grade": grade,
        "title": title,
        "description": desc,
        "theme_color": meta_by_name.get("theme-color", ""),
        "canonical": canonical,
        "manifest": manifest,
        "manifest_exists": bool(_resolve_local_asset(root, html_path, manifest)) if manifest else False,
        "favicons": favicons[:6],
        "feed_href": feed_href,
        "og": {
            "type": meta_by_prop.get("og:type", ""),
            "site_name": meta_by_prop.get("og:site_name", ""),
            "url": meta_by_prop.get("og:url", ""),
            "title": meta_by_prop.get("og:title", ""),
            "description": meta_by_prop.get("og:description", ""),
            "image": og_image,
            "image_width": meta_by_prop.get("og:image:width", ""),
            "image_height": meta_by_prop.get("og:image:height", ""),
        },
        "twitter": {
            "card": meta_by_name.get("twitter:card", ""),
            "title": meta_by_name.get("twitter:title", ""),
            "description": meta_by_name.get("twitter:description", ""),
            "image": tw_image,
        },
        "local_og_image": local_og,
        "score": final_score,
        "errors": errors,
        "advice": advice,
        "warnings": warnings,
    }


def _inspect_robots(root: Path) -> dict:
    rp = root / "robots.txt"
    if not rp.is_file():
        return {"exists": False, "ai_bots_blocked": [], "has_sitemap_line": False}
    txt = rp.read_text(encoding="utf-8", errors="ignore")
    blocked = [b for b in _AI_BOTS if re.search(rf"User-agent:\s*{re.escape(b)}\b", txt, re.I)]
    return {
        "exists": True,
        "ai_bots_blocked": blocked,
        "has_sitemap_line": bool(re.search(r"^\s*Sitemap:\s*https?://", txt, re.I | re.M)),
    }


def _inspect_sitemap(root: Path) -> dict:
    sp = root / "sitemap.xml"
    if not sp.is_file():
        return {"exists": False, "url_count": 0, "missing_on_disk": []}
    urls: list[str] = []
    missing: list[str] = []
    try:
        tree = ET.fromstring(sp.read_text(encoding="utf-8", errors="ignore"))
        for el in tree.iter():
            if el.tag.endswith("loc") and el.text:
                u = el.text.strip()
                urls.append(u)
                p_part = urlsplit(u).path.lstrip("/")
                if not p_part:
                    cand = root / "index.html"
                elif p_part.endswith("/"):
                    cand = root / p_part / "index.html"
                else:
                    cand = root / p_part
                if not cand.exists() and not (root / p_part / "index.html").exists():
                    missing.append(u)
    except Exception:
        return {"exists": True, "url_count": 0, "missing_on_disk": [], "parse_error": True}
    return {"exists": True, "url_count": len(urls), "missing_on_disk": missing[:30]}



def _inspect_pwa_manifest(root: Path, manifest_ref: str) -> tuple[dict, int, list[str]]:
    """Audit manifest.json / site.webmanifest fields and icon assets on disk."""
    candidates = []
    if manifest_ref and not re.match(r"^https?://", manifest_ref, re.I):
        candidates.append(root / manifest_ref.lstrip("/"))
    candidates.extend([root / "manifest.json", root / "site.webmanifest", root / "manifest.webmanifest"])
    manifest_path = next((c for c in candidates if c.is_file()), None)
    info: dict = {
        "exists": manifest_path is not None,
        "rel_path": manifest_path.relative_to(root).as_posix() if manifest_path else "",
        "linked_in_html": bool(manifest_ref),
        "fields": {},
        "missing_fields": [],
        "icons": [],
        "has_192": False,
        "has_512": False,
        "has_maskable": False,
        "parse_error": False,
    }
    warnings: list[str] = []
    if manifest_path is None:
        return info, 0, ["Missing manifest.json / site.webmanifest"]

    score = 20
    try:
        mdata = json.loads(manifest_path.read_text(encoding="utf-8", errors="ignore"))
    except ValueError:
        info["parse_error"] = True
        return info, score, ["Manifest JSON parse error"]
    if not isinstance(mdata, dict):
        return info, score, warnings

    for fk in ("name", "short_name", "start_url", "display", "theme_color", "background_color"):
        val = str(mdata.get(fk) or "").strip()
        info["fields"][fk] = val
        if val:
            score += 5
        else:
            info["missing_fields"].append(fk)
    if info["missing_fields"]:
        warnings.append("Missing manifest fields: " + ", ".join(info["missing_fields"]))

    icons_out = []
    for ic in (mdata.get("icons") if isinstance(mdata.get("icons"), list) else [])[:24]:
        if not isinstance(ic, dict):
            continue
        src = str(ic.get("src") or "").strip()
        sizes = str(ic.get("sizes") or "").strip()
        purpose = str(ic.get("purpose") or "any").strip()
        info["has_192"] = info["has_192"] or ("192x192" in sizes)
        info["has_512"] = info["has_512"] or ("512x512" in sizes)
        info["has_maskable"] = info["has_maskable"] or ("maskable" in purpose.lower())
        local_rel, exists_on_disk = "", False
        if src and not re.match(r"^https?://", src, re.I):
            rel_clean = src.split("?")[0].split("#")[0].lstrip("/")
            cand_ic = (root / rel_clean) if src.startswith("/") else (manifest_path.parent / rel_clean)
            if cand_ic.is_file():
                exists_on_disk = True
                try:
                    local_rel = cand_ic.resolve().relative_to(root).as_posix()
                except ValueError:
                    local_rel = ""
        icons_out.append({
            "src": src, "sizes": sizes, "purpose": purpose, "type": str(ic.get("type") or ""),
            "exists_on_disk": exists_on_disk, "local_rel": local_rel,
        })
    info["icons"] = icons_out
    score += (10 if info["has_192"] else 0) + (10 if info["has_512"] else 0) + (5 if info["has_maskable"] else 0)
    if not info["has_192"]:
        warnings.append("Missing 192x192 icon in manifest")
    if not info["has_512"]:
        warnings.append("Missing 512x512 icon in manifest")
    if not info["has_maskable"]:
        warnings.append("No maskable icon declared in manifest")
    missing_ic = [i["src"] for i in icons_out if i["src"] and not re.match(r"^https?://", i["src"], re.I) and not i["exists_on_disk"]]
    if missing_ic:
        warnings.append(f"Manifest icon file(s) missing on disk: {', '.join(missing_ic[:5])}")
    return info, score, warnings


def _inspect_pwa_sw(root: Path, sw_ref: str, sw_registered_in: list[str]) -> tuple[dict, int, list[str]]:
    """Audit Service Worker file, registration calls, and precached local assets."""
    sw_cands = []
    if sw_ref and not re.match(r"^https?://", sw_ref, re.I):
        sw_cands.append(root / sw_ref.split("?")[0].lstrip("/"))
    sw_cands.extend([root / "sw.js", root / "service-worker.js", root / "service_worker.js"])
    sw_path = next((c for c in sw_cands if c.is_file()), None)

    if not sw_registered_in:
        js_cands = list(root.glob("*.js"))[:15] + (list((root / "assets").glob("*.js"))[:15] if (root / "assets").is_dir() else [])
        for jp in js_cands:
            try:
                jtxt = jp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            m_sw2 = re.search(r"""serviceWorker\.register\(\s*["']([^"']+)["']""", jtxt)
            if m_sw2:
                sw_registered_in.append(jp.relative_to(root).as_posix())
                if not sw_path:
                    cand = root / m_sw2.group(1).split("?")[0].lstrip("/")
                    if cand.is_file():
                        sw_path = cand

    score, warnings, precache_assets, cache_names = 0, [], [], []
    if sw_path is not None:
        score += 15
        sw_txt = sw_path.read_text(encoding="utf-8", errors="ignore")
        cache_names = sorted(set(re.findall(r"""CACHE_NAME\s*=\s*["'`]([^"'`]+)["'`]""", sw_txt)))
        seen_a: set[str] = set()
        for m_a in re.finditer(r"""["']((?:\./|/)[^"'\s]{1,120})["']""", sw_txt):
            ap = m_a.group(1).split("?")[0].split("#")[0]
            if ap in seen_a or ap in ("/", "./") or not re.search(r"\.[a-z0-9]{2,5}$", ap, re.I):
                continue
            seen_a.add(ap)
            precache_assets.append({"path": ap, "exists_on_disk": (root / ap.lstrip("./").lstrip("/")).is_file()})
            if len(precache_assets) >= 40:
                break
        miss_pc = [a["path"] for a in precache_assets if not a["exists_on_disk"]]
        if miss_pc:
            warnings.append(f"SW precache asset(s) missing on disk: {', '.join(miss_pc[:5])}")
        else:
            score += 5
    else:
        warnings.append("No Service Worker file (sw.js / service-worker.js) found")

    if sw_registered_in:
        score += 5
    else:
        warnings.append("No navigator.serviceWorker.register() call detected")

    sw_info = {
        "exists": sw_path is not None,
        "rel_path": sw_path.relative_to(root).as_posix() if sw_path else "",
        "registered_in": sw_registered_in[:10],
        "cache_names": cache_names,
        "precache_assets": precache_assets,
    }
    return sw_info, score, warnings


def _inspect_pwa(root: Path, html_files: list[Path]) -> dict:
    """Audit PWA manifest.json / site.webmanifest, icon assets, and Service Worker registration."""
    manifest_ref, sw_ref = "", ""
    sw_registered_in: list[str] = []
    for hp in html_files[:30]:
        try:
            htxt = hp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not manifest_ref:
            m_man = re.search(
                r"""<link[^>]*rel=["']manifest["'][^>]*href=["']([^"']+)["']|<link[^>]*href=["']([^"']+)["'][^>]*rel=["']manifest["']""",
                htxt,
                re.I,
            )
            if m_man:
                manifest_ref = (m_man.group(1) or m_man.group(2) or "").strip()
        m_sw = re.search(r"""serviceWorker\.register\(\s*["']([^"']+)["']""", htxt)
        if m_sw:
            sw_ref = sw_ref or m_sw.group(1).strip()
            sw_registered_in.append(hp.relative_to(root).as_posix())

    man_info, man_score, man_warns = _inspect_pwa_manifest(root, manifest_ref)
    sw_info, sw_score, sw_warns = _inspect_pwa_sw(root, sw_ref, sw_registered_in)
    return {
        "score": min(100, man_score + sw_score),
        "manifest": man_info,
        "service_worker": sw_info,
        "warnings": man_warns + sw_warns,
    }


def inspect_site_seo(target_dir: str, *, max_pages: int = 200) -> dict:
    """Audit site-level SEO files and HTML meta/OG/Twitter tags."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return {"ok": False, "error": f"目錄不存在：{root}"}

    html_files: list[Path] = []
    for cur_dir, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        for fn in sorted(files):
            if fn.lower().endswith(".html"):
                html_files.append(Path(cur_dir) / fn)
                if len(html_files) >= max_pages:
                    break
        if len(html_files) >= max_pages:
            break
    # Prioritize root index.html first
    html_files.sort(key=lambda p: (0 if p == root / "index.html" else 1, p.relative_to(root).as_posix()))

    excl_patterns = _load_exclusion_patterns(root)
    pages = [_inspect_html_page(root, p, excl_patterns) for p in html_files]
    audited_pages = [p for p in pages if not p.get("excluded")]
    score_pool = audited_pages or pages
    avg_score = round(sum(p["score"] for p in score_pool) / len(score_pool)) if score_pool else 0
    pages_with_warn = sum(1 for p in audited_pages if p["warnings"])
    excluded_count = len(pages) - len(audited_pages)

    cname_path = root / "CNAME"
    cname_val = cname_path.read_text(encoding="utf-8", errors="ignore").strip() if cname_path.is_file() else ""
    site_files = {
        "robots": _inspect_robots(root),
        "sitemap": _inspect_sitemap(root),
        "feed_exists": (root / "feed.xml").is_file() or (root / "rss.xml").is_file(),
        "not_found_exists": (root / "404.html").is_file(),
        "cname": cname_val,
    }
    pwa_info = _inspect_pwa(root, html_files)
    return {
        "ok": True,
        "target_dir": str(root),
        "summary": {
            "page_count": len(pages),
            "audited_count": len(audited_pages),
            "excluded_count": excluded_count,
            "avg_score": avg_score,
            "pages_with_warnings": pages_with_warn,
            "ai_bots_blocked": len(site_files["robots"]["ai_bots_blocked"]),
            "sitemap_urls": site_files["sitemap"]["url_count"],
            "pwa_score": pwa_info["score"],
        },
        "site_files": site_files,
        "pwa": pwa_info,
        "pages": pages,
    }


def send_seo_asset(handler, qs: dict, *, default_root: Path | None = None) -> None:
    """Safely serve a local image asset referenced by og:image for card preview."""
    tgt = str((qs.get("target_dir") or [str(default_root or REPO_ROOT)])[0]).strip()
    rel = str((qs.get("rel") or [""])[0]).strip().lstrip("/")
    if not tgt or not rel:
        tool_runtime.send_json(handler, {"ok": False, "error": "Missing parameters"}, HTTPStatus.BAD_REQUEST)
        return
    root = Path(tgt).expanduser().resolve()
    cand = (root / rel).resolve()
    try:
        cand.relative_to(root)
    except ValueError:
        tool_runtime.send_json(handler, {"ok": False, "error": "Forbidden path"}, HTTPStatus.FORBIDDEN)
        return
    if not cand.is_file() or cand.suffix.lower() not in _IMG_EXTS:
        tool_runtime.send_json(handler, {"ok": False, "error": "Image not found"}, HTTPStatus.NOT_FOUND)
        return
    ctype = mimetypes.guess_type(cand.name)[0] or "application/octet-stream"
    tool_runtime.send_bytes(handler, cand.read_bytes(), ctype)


def handle_seo_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    if req_path == "/api/seo/scan":
        tgt = str(data.get("target_dir") or (default_root or REPO_ROOT)).strip()
        tool_runtime.send_json(handler, inspect_site_seo(tgt))
        return True
    return False


def create_handler(default_root: Path):
    def _on_get_direct(h, p, qs):
        if p == "/api/seo/asset":
            send_seo_asset(h, qs, default_root=default_root)
            return True
        return False

    return tool_runtime.make_tool_handler(
        SEO_INSPECTOR_HTML,
        root_dir=REPO_ROOT,
        title="Meta / OG, PWA & SEO Inspector",
        extra_html_paths=("/seo-inspector",),
        on_get=lambda p, _qs: (HTTPStatus.OK, {"ok": True, "root": str(default_root)}) if p == "/api/seo/default-root" else None,
        on_get_direct=_on_get_direct,
        on_post_direct=lambda h, p, d: handle_seo_post(h, p, d, default_root=default_root),
    )


def main(argv=None) -> int:
    return tool_runtime.run_audit_tool_cli(
        argv,
        description="AZUSTOCK Meta / OG Share Card & SEO Inspector",
        label="SEO Inspector",
        scan_fn=inspect_site_seo,
        format_summary=lambda rep: (
            f"SEO Inspector: pages={(rep.get('summary') or {}).get('page_count', 0)} "
            f"avg_score={(rep.get('summary') or {}).get('avg_score', 0)} "
            f"ai_bots_blocked={(rep.get('summary') or {}).get('ai_bots_blocked', 0)} "
            f"sitemap_missing={len(((rep.get('site_files') or {}).get('sitemap') or {}).get('missing_on_disk') or [])}"
        ),
        has_failure=lambda rep: (
            not rep.get("ok")
            or len(((rep.get("site_files") or {}).get("sitemap") or {}).get("missing_on_disk") or []) > 0
        ),
        create_handler_fn=create_handler,
        check_help="Run CLI SEO audit and exit non-zero on missing sitemap files",
    )


if __name__ == "__main__":
    raise SystemExit(main())
