"""AZUSTOCK SEO & Sitemap Studio — 雙模式（Azustock 站台 / 通用靜態網站）SEO、Sitemap 與 robots.txt 管理工具。

Python 3.10+, stdlib only. 整合於 AzuWorkflows tool_runtime，支援獨立啟動與 Hub 掛載。
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime
import difflib
import hashlib
from http import HTTPStatus
import json
import os
from pathlib import Path
import re
import sys
import threading
from typing import Any, Mapping

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
for _p in (str(REPO_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tools import seo_core  # noqa: E402
from tools import tool_runtime  # noqa: E402
from tools.atomic_io import atomic_write_bytes  # noqa: E402

SEO_STUDIO_HTML = TOOLS_DIR / "seo_studio.html"
MAX_BACKUPS = 20
ENGINE_LOCK = threading.RLock()

_ORI_RE = re.compile(r"_ori$", re.I)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _format_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _unified_diff(old_text: str, new_text: str, fromfile: str, tofile: str) -> str:
    if old_text == new_text:
        return ""
    lines = difflib.unified_diff(
        old_text.splitlines(),
        new_text.splitlines(),
        fromfile=fromfile,
        tofile=tofile,
        lineterm="",
    )
    out = "\n".join(lines)
    return (out + "\n") if out else ""


def _read_optional_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _read_optional_text(path: Path) -> str:
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except OSError:
        return ""


def _collect_parent_folders(rel_paths: list[str]) -> list[str]:
    folders: set[str] = set()
    for rel in rel_paths:
        parts = Path(rel).parts[:-1]
        for depth in range(1, len(parts) + 1):
            folders.add("/" + "/".join(parts[:depth]) + "/")
    return sorted(folders)


def scan_media_files(root: Path, mode: str, *, in_subdir: bool = False) -> tuple[list[dict[str, str]], list[str]]:
    """Scan media files for Azustock (projects/) or generic static repositories."""
    root = Path(root).resolve()
    media_files: list[dict[str, str]] = []
    seen: set[str] = set()

    if mode == "azustock_site":
        projects_dir = root / "projects"
        if projects_dir.is_dir():
            for path in sorted(projects_dir.rglob("*")):
                if not path.is_file() or _ORI_RE.search(path.stem):
                    continue
                rel = path.relative_to(root).as_posix()
                mtype = seo_core.classify_media_type(rel)
                if mtype and rel not in seen:
                    seen.add(rel)
                    media_files.append({
                        "rel_path": rel,
                        "url_path": "/" + rel,
                        "type": mtype,
                        "ext": path.suffix.lower(),
                    })
        else:
            inv = root / "tools" / "config" / "public_inventory.txt"
            if inv.is_file():
                for line in _read_optional_text(inv).splitlines():
                    rel = line.strip().lstrip("/")
                    if not rel.startswith("projects/"):
                        continue
                    mtype = seo_core.classify_media_type(rel)
                    if mtype and rel not in seen:
                        seen.add(rel)
                        media_files.append({
                            "rel_path": rel,
                            "url_path": "/" + rel,
                            "type": mtype,
                            "ext": Path(rel).suffix.lower(),
                        })
    else:
        if root.is_dir():
            walk_paths: list[Path] = []
            for cur_dir, dirs, files in os.walk(root):
                cur_p = Path(cur_dir)
                rel_dir_parts = cur_p.relative_to(root).parts
                if in_subdir:
                    dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "node_modules")
                else:
                    dirs[:] = sorted(d for d in dirs if not seo_core._is_skipped_path((*rel_dir_parts, d, "_")))
                for fn in sorted(files):
                    walk_paths.append(cur_p / fn)
            for path in walk_paths:
                rel_obj = path.relative_to(root)
                if not in_subdir and seo_core._is_skipped_path(rel_obj.parts):
                    continue
                rel = rel_obj.as_posix()
                mtype = seo_core.classify_media_type(rel)
                if mtype and rel not in seen:
                    seen.add(rel)
                    media_files.append({
                        "rel_path": rel,
                        "url_path": "/" + rel,
                        "type": mtype,
                        "ext": path.suffix.lower(),
                    })

    folders = _collect_parent_folders([m["rel_path"] for m in media_files])
    return media_files, folders



_REASON_TEXT: dict[str, str] = {
    "hidden": "已隱藏",
    "lock_hidden": "隱藏鎖",
    "required_key": "需解鎖金鑰",
    "sensitive": "敏感內容",
    "wip": "WIP 施工中",
    "category_excluded": "分類已排除",
    "projects_disabled": "未啟用專案頁預設收錄",
    "articles_disabled": "「預設收錄文章頁」已關閉",
    "manual_include": "單頁覆寫：強制收錄",
    "manual_exclude": "單頁覆寫：手動排除",
    "noindex": "網頁含 noindex 標籤",
    "special_html": "系統特殊頁自動排除",
    "invalid_id": "缺少有效 ID",
}


def _format_decision_reason(
    *,
    included: bool,
    locked: bool,
    reasons: list[str],
    category_label: str = "",
) -> str:
    if locked:
        labels = [_REASON_TEXT.get(r, r) for r in reasons] or ["安全鎖定"]
        return f"安全鎖定排除（{'、'.join(labels)}）"
    if "manual_include" in reasons:
        return "單頁覆寫：強制收錄"
    if "manual_exclude" in reasons:
        return "單頁覆寫：手動排除"
    if not included:
        parts = []
        for r in reasons:
            if r == "category_excluded" and category_label:
                parts.append(f"分類「{category_label}」已整批排除")
            else:
                parts.append(_REASON_TEXT.get(r, r))
        return f"依規則排除（{'、'.join(parts)}）" if parts else "依規則排除"
    return "符合預設規則收錄"


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _audit_azustock_health(projects: list[dict[str, Any]], seo_cfg: Mapping[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    for proj in projects:
        if not isinstance(proj, dict):
            continue
        pid = str(proj.get("id") or "")
        cat = str(proj.get("category") or "")
        p_eval = seo_core.evaluate_sitemap_entry(proj, None, seo_config=seo_cfg)
        if p_eval["included"]:
            title = _clean_text(proj.get("title") or pid)
            desc = _clean_text(proj.get("description") or "")
            if not desc:
                issues.append({"severity": "warn", "kind": "project", "key": pid, "title": title, "category": cat, "code": "missing_description", "message": "缺少專案簡介 (description)"})
            elif len(desc) < 18:
                issues.append({"severity": "info", "kind": "project", "key": pid, "title": title, "category": cat, "code": "short_description", "message": f"簡介偏短（{len(desc)} 字）"})
        for art in proj.get("articles") or []:
            if not isinstance(art, dict):
                continue
            aid = str(art.get("id") or "")
            a_eval = seo_core.evaluate_sitemap_entry(proj, art, seo_config=seo_cfg)
            if not a_eval["included"]:
                continue
            title = _clean_text(art.get("title") or aid)
            desc = _clean_text(art.get("summary") or art.get("description") or "")
            if not desc:
                issues.append({"severity": "warn", "kind": "article", "key": f"{pid}/{aid}", "title": title, "category": cat, "code": "missing_description", "message": "缺少文章摘要 (summary / description)"})
            elif len(desc) > 170:
                issues.append({"severity": "info", "kind": "article", "key": f"{pid}/{aid}", "title": title, "category": cat, "code": "long_description", "message": f"摘要偏長（{len(desc)} 字，搜尋結果可能截斷）"})
    warn_count = sum(1 for i in issues if i["severity"] == "warn")
    return {"issues": issues, "total": len(issues), "warn_count": warn_count, "info_count": len(issues) - warn_count}


def _audit_generic_health(pages: list[dict[str, Any]], seo_cfg: Mapping[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    sm = seo_cfg.get("sitemap") or {}
    overrides = sm.get("overrides") or {}
    exclude_special = bool(sm.get("exclude_special_html", True))
    lock_rules = seo_core.resolve_lock_rules(seo_cfg, "generic_static")
    for pg in pages:
        rel = pg["rel_path"]
        ov = overrides.get(rel)
        if seo_core.evaluate_page_lock_reasons(pg, lock_rules) or (isinstance(ov, Mapping) and ov.get("include") is False):
            continue
        if pg.get("special_excluded") and exclude_special and not (isinstance(ov, Mapping) and ov.get("include") is True):
            continue
        title = _clean_text(pg.get("title") or "")
        desc = _clean_text(pg.get("description") or "")
        if not title or title == rel:
            issues.append({"severity": "warn", "kind": "page", "key": rel, "title": rel, "category": pg["folder"], "code": "missing_title", "message": "缺少 <title> 標籤"})
        if not desc:
            issues.append({"severity": "warn", "kind": "page", "key": rel, "title": title or rel, "category": pg["folder"], "code": "missing_description", "message": "缺少 <meta name=\"description\">"})
        elif len(desc) > 170:
            issues.append({"severity": "info", "kind": "page", "key": rel, "title": title or rel, "category": pg["folder"], "code": "long_description", "message": f"描述偏長（{len(desc)} 字，搜尋結果可能截斷）"})
    warn_count = sum(1 for i in issues if i["severity"] == "warn")
    return {"issues": issues, "total": len(issues), "warn_count": warn_count, "info_count": len(issues) - warn_count}


class SeoStudioEngine:
    """Dual-mode SEO & Sitemap Studio backend engine."""

    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        self.mode = seo_core.detect_seo_mode(self.root)
        self.site_config_path = self.root / "tools" / "config" / "site_config.json"
        self.generic_config_path = self.root / ".azu-seo.json"
        self.projects_path = self.root / "all_projects.json"
        self.backup_dir = self.root / ".azu-backups" / "seo_studio"

    def _read_config_bundle(self) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
        """Return (raw_doc, digest, site_url, normalized_seo)."""
        if self.mode == "azustock_site":
            raw = self.site_config_path.read_text(encoding="utf-8-sig")
            doc = json.loads(raw)
            site_url = str((doc.get("site") or {}).get("url") or "https://example.com").strip().rstrip("/")
            seo_cfg = seo_core.normalize_seo_config(doc.get("seo"))
            return doc, _digest(raw), site_url, seo_cfg
        raw = _read_optional_text(self.generic_config_path)
        doc = json.loads(raw) if raw.strip() else {}
        if not isinstance(doc, dict):
            doc = {}
        site_url = seo_core.infer_static_site_url(self.root, str(doc.get("site_url") or ""))
        seo_cfg = seo_core.normalize_seo_config(doc.get("seo"))
        digest_src = raw or _format_json({"site_url": site_url, "seo": seo_cfg})
        return doc, _digest(digest_src), site_url, seo_cfg

    def _list_backups(self) -> list[dict[str, Any]]:
        if not self.backup_dir.is_dir():
            return []
        items = []
        for p in sorted(self.backup_dir.glob("*.json"), reverse=True)[:MAX_BACKUPS]:
            try:
                st = p.stat()
                items.append({
                    "name": p.name,
                    "size": st.st_size,
                    "modified_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                })
            except OSError:
                continue
        return items

    def _resolve_output_dir(self, seo_cfg: Mapping[str, Any] | None = None) -> Path:
        if self.mode != "generic_static":
            return self.root
        pr = str(((seo_cfg or {}).get("sitemap") or {}).get("publish_root") or "")
        return seo_core.resolve_publish_root(self.root, pr)

    def _write_backup(self, config_raw: str, out_dir: Path | None = None) -> str:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
        name = f"seo_backup_{ts}.json"
        target_dir = out_dir or self.root
        snap = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "mode": self.mode,
            "config_raw": config_raw,
            "sitemap_xml": _read_optional_text(target_dir / "sitemap.xml"),
            "robots_txt": _read_optional_text(target_dir / "robots.txt"),
        }
        atomic_write_bytes(self.backup_dir / name, _format_json(snap).encode("utf-8"))
        # Prune old backups beyond MAX_BACKUPS
        for old in sorted(self.backup_dir.glob("*.json"), reverse=True)[MAX_BACKUPS:]:
            try:
                old.unlink()
            except OSError:
                pass
        return name

    @staticmethod
    def _build_stats(
        *,
        total_urls: int,
        project_urls: int,
        total_projects: int,
        article_urls: int,
        total_articles: int,
        media_total: int,
        media_blocked: int,
    ) -> dict[str, int]:
        return {
            "total_urls": total_urls,
            "url_count": total_urls,
            "project_urls": project_urls,
            "article_urls": article_urls,
            "included_projects": project_urls,
            "total_projects": total_projects,
            "included_articles": article_urls,
            "total_articles": total_articles,
            "media_total": media_total,
            "media_blocked": media_blocked,
        }

    def _build_media_summary(
        self,
        seo_cfg: dict[str, Any],
        media_files: list[dict[str, str]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
        allow_rules = seo_core.compute_robots_allow_rules(seo_cfg)
        disallow_rules = seo_core.compute_robots_disallow_rules(seo_cfg)
        type_stats: dict[str, dict[str, Any]] = {
            mtype: {
                "id": mtype,
                "label": seo_core.MEDIA_TYPE_LABELS[mtype],
                "extensions": list(exts),
                "total": 0,
                "blocked": 0,
            }
            for mtype, exts in seo_core.MEDIA_TYPE_EXTENSIONS.items()
        }
        annotated: list[dict[str, Any]] = []
        blocked_total = 0
        for mf in media_files:
            ev = seo_core.evaluate_robots_path(mf["url_path"], disallow_rules, allow_rules)
            is_blocked = not bool(ev.get("allowed", True))
            mtype = mf["type"]
            type_stats[mtype]["total"] += 1
            if is_blocked:
                type_stats[mtype]["blocked"] += 1
                blocked_total += 1
            annotated.append({
                **mf,
                "blocked": is_blocked,
                "matched_rule": ev["matched_rule"],
                "matched_type": ev["matched_type"],
            })
        return list(type_stats.values()), annotated, blocked_total

    def _evaluate_azustock(
        self,
        seo_cfg: dict[str, Any],
        site_url: str,
        media_files: list[dict[str, str]],
    ) -> tuple[Any, ...]:
        all_projects = _read_optional_json(self.projects_path)
        projects = all_projects.get("projects") if isinstance(all_projects.get("projects"), list) else []
        lock_rules = seo_core.resolve_lock_rules(seo_cfg, "azustock_site")
        lock_hits = [0] * len(lock_rules)
        available_fields = seo_core.collect_structured_field_catalog(projects)
        cat_counts: dict[str, dict[str, Any]] = {}
        tree: list[dict[str, Any]] = []
        included_projects = 0
        included_articles = 0
        total_articles = 0

        for proj in projects:
            if not isinstance(proj, dict):
                continue
            pid = str(proj.get("id") or "")
            cat = str(proj.get("category") or "other")
            cc = cat_counts.setdefault(cat, {"id": cat, "label": cat, "projects": 0, "articles": 0})
            cc["projects"] += 1
            p_ev = seo_core.evaluate_sitemap_entry(proj, None, site_url=site_url, seo_config=seo_cfg)
            p_rule_idx = seo_core.evaluate_entry_lock_indices(proj, lock_rules)
            for idx in p_rule_idx:
                lock_hits[idx] += 1
            if p_ev["included"]:
                included_projects += 1
            art_nodes = []
            for art in proj.get("articles") or []:
                if not isinstance(art, dict):
                    continue
                aid = str(art.get("id") or "")
                cc["articles"] += 1
                total_articles += 1
                a_ev = seo_core.evaluate_sitemap_entry(proj, art, site_url=site_url, seo_config=seo_cfg)
                a_rule_idx = sorted(set(p_rule_idx) | set(seo_core.evaluate_entry_lock_indices(art, lock_rules)))
                for idx in a_rule_idx:
                    lock_hits[idx] += 1
                if a_ev["included"]:
                    included_articles += 1
                art_nodes.append({
                    "id": aid,
                    "key": f"{pid}/{aid}",
                    "title": _clean_text(art.get("title") or aid),
                    "date": str(art.get("date") or art.get("updated") or ""),
                    "default_lastmod": str(a_ev.get("default_lastmod") or ""),
                    "included": a_ev["included"],
                    "locked_excluded": a_ev["locked_excluded"],
                    "override": a_ev["override"],
                    "reasons": a_ev["reasons"],
                    "matched_lock_rules": a_rule_idx,
                    "decision_reason": _format_decision_reason(
                        included=a_ev["included"],
                        locked=a_ev["locked_excluded"],
                        reasons=a_ev["reasons"],
                        category_label=cat,
                    ),
                    "is_wip": bool(art.get("is_wip") or proj.get("is_wip")),
                })
            tree.append({
                "id": pid,
                "key": pid,
                "title": _clean_text(proj.get("title") or pid),
                "category": cat,
                "category_label": cat,
                "default_lastmod": str(p_ev.get("default_lastmod") or ""),
                "included": p_ev["included"],
                "locked_excluded": p_ev["locked_excluded"],
                "override": p_ev["override"],
                "reasons": p_ev["reasons"],
                "matched_lock_rules": p_rule_idx,
                "decision_reason": _format_decision_reason(
                    included=p_ev["included"],
                    locked=p_ev["locked_excluded"],
                    reasons=p_ev["reasons"],
                    category_label=cat,
                ),
                "is_wip": bool(proj.get("is_wip")),
                "articles": art_nodes,
            })

        media_types, annotated_media, blocked_media = self._build_media_summary(seo_cfg, media_files)
        sitemap_xml, url_count = seo_core.render_sitemap_xml(all_projects, site_url, seo_config=seo_cfg)
        robots_txt = seo_core.render_robots_txt(site_url, seo_config=seo_cfg)
        seo_audit = _audit_azustock_health(projects, seo_cfg)
        stats = self._build_stats(
            total_urls=url_count,
            project_urls=included_projects,
            total_projects=len(tree),
            article_urls=included_articles,
            total_articles=total_articles,
            media_total=len(annotated_media),
            media_blocked=blocked_media,
        )
        categories = sorted(cat_counts.values(), key=lambda c: c["id"])
        return tree, categories, media_types, annotated_media, seo_audit, sitemap_xml, robots_txt, stats, lock_hits, available_fields

    def _evaluate_generic(
        self,
        seo_cfg: dict[str, Any],
        site_url: str,
        media_files: list[dict[str, str]],
        out_dir: Path,
    ) -> tuple[Any, ...]:
        sm = seo_cfg.get("sitemap") or {}
        pages = seo_core.scan_static_html_pages(
            out_dir,
            repo_root=self.root,
            url_style=str(sm.get("generic_url_style") or "html"),
            lastmod_source=str(sm.get("lastmod_source") or "auto"),
        )
        overrides = sm.get("overrides") or {}
        exclude_special = bool(sm.get("exclude_special_html", True))
        lock_rules = seo_core.resolve_lock_rules(seo_cfg, "generic_static")
        lock_hits = [0] * len(lock_rules)
        by_folder: dict[str, list[dict[str, Any]]] = {}
        included_pages = 0
        for pg in pages:
            rel = pg["rel_path"]
            ov = overrides.get(rel)
            lock_reasons = seo_core.evaluate_page_lock_reasons(pg, lock_rules)
            rule_idx = seo_core.evaluate_page_lock_indices(pg, lock_rules)
            for idx in rule_idx:
                lock_hits[idx] += 1
            locked = bool(lock_reasons)
            is_special = bool(pg.get("special_excluded")) and exclude_special
            if locked:
                inc, reasons = False, lock_reasons
            elif isinstance(ov, Mapping) and ov.get("include") is False:
                inc, reasons = False, ["manual_exclude"]
            elif isinstance(ov, Mapping) and ov.get("include") is True:
                inc, reasons = True, ["manual_include"]
            elif is_special:
                inc, reasons = False, ["special_html"]
            else:
                inc, reasons = True, []
            if inc:
                included_pages += 1
            by_folder.setdefault(pg["folder"], []).append({
                "id": rel,
                "key": rel,
                "title": pg["title"],
                "date": pg["lastmod"],
                "default_lastmod": pg["lastmod"],
                "included": inc,
                "locked_excluded": locked,
                "override": ov,
                "reasons": reasons,
                "matched_lock_rules": rule_idx,
                "decision_reason": _format_decision_reason(included=inc, locked=locked, reasons=reasons),
                "is_wip": False,
            })

        tree = []
        for folder, items in sorted(by_folder.items()):
            label = "根目錄頁面 (/)" if folder == "_root" else f"{folder}/"
            tree.append({
                "id": folder,
                "key": f"__folder__:{folder}",
                "title": label,
                "category": folder,
                "included": any(i["included"] for i in items),
                "locked_excluded": True,
                "override": None,
                "reasons": [],
                "is_wip": False,
                "articles": items,
            })

        media_types, annotated_media, blocked_media = self._build_media_summary(seo_cfg, media_files)
        sitemap_xml = seo_core.render_generic_sitemap_xml(site_url, pages, seo_cfg)
        robots_txt = seo_core.render_robots_txt(site_url, seo_config=seo_cfg)
        seo_audit = _audit_generic_health(pages, seo_cfg)
        url_count = sitemap_xml.count("<url>")
        stats = self._build_stats(
            total_urls=url_count,
            project_urls=len(tree),
            total_projects=len(tree),
            article_urls=included_pages,
            total_articles=len(pages),
            media_total=len(annotated_media),
            media_blocked=blocked_media,
        )
        return tree, [], media_types, annotated_media, seo_audit, sitemap_xml, robots_txt, stats, lock_hits, []

    def _evaluate(self, seo_cfg: dict[str, Any], site_url: str) -> dict[str, Any]:
        out_dir = self._resolve_output_dir(seo_cfg)
        media_files, media_folders = scan_media_files(out_dir, self.mode, in_subdir=(out_dir != self.root))
        disk_sitemap = _read_optional_text(out_dir / "sitemap.xml")
        disk_robots = _read_optional_text(out_dir / "robots.txt")
        if self.mode == "azustock_site":
            tree, categories, media_types, annotated_media, seo_audit, sitemap_xml, robots_txt, stats, lock_hits, available_fields = (
                self._evaluate_azustock(seo_cfg, site_url, media_files)
            )
            publish_roots: list[dict[str, Any]] = []
        else:
            tree, categories, media_types, annotated_media, seo_audit, sitemap_xml, robots_txt, stats, lock_hits, available_fields = (
                self._evaluate_generic(seo_cfg, site_url, media_files, out_dir)
            )
            publish_roots = seo_core.detect_publish_roots(self.root)
        output_rel = "" if out_dir == self.root else out_dir.relative_to(self.root).as_posix()
        sm_label = f"{output_rel}/sitemap.xml" if output_rel else "sitemap.xml"
        rb_label = f"{output_rel}/robots.txt" if output_rel else "robots.txt"
        cfg_path = self.site_config_path if self.mode == "azustock_site" else self.generic_config_path
        file_exists = {
            "config": cfg_path.is_file(),
            "sitemap": (out_dir / "sitemap.xml").is_file(),
            "robots": (out_dir / "robots.txt").is_file(),
        }
        config_diff = ""
        if self.mode == "generic_static":
            disk_cfg = _read_optional_text(self.generic_config_path)
            next_cfg = _format_json({"site_url": site_url, "seo": seo_cfg})
            cfg_from = ".azu-seo.json (disk)" if file_exists["config"] else "/dev/null"
            config_diff = _unified_diff(disk_cfg, next_cfg, cfg_from, ".azu-seo.json (preview)")
        sm_from = f"{sm_label} (disk)" if file_exists["sitemap"] else "/dev/null"
        rb_from = f"{rb_label} (disk)" if file_exists["robots"] else "/dev/null"
        return {
            "seo": seo_cfg,
            "tree": tree,
            "categories": categories,
            "media_types": media_types,
            "media_files": annotated_media,
            "media_folders": media_folders,
            "publish_roots": publish_roots,
            "output_rel": output_rel,
            "file_exists": file_exists,
            "effective_lock_rules": seo_core.resolve_lock_rules(seo_cfg, self.mode),
            "lock_rule_hits": lock_hits,
            "lock_rules_source": "config" if (seo_cfg.get("sitemap") or {}).get("lock_rules") is not None else "default",
            "available_fields": [f["name"] if isinstance(f, dict) else str(f) for f in available_fields],
            "available_field_meta": [f for f in available_fields if isinstance(f, dict)],
            "seo_audit": seo_audit,
            "preview": {
                "sitemap_xml": sitemap_xml,
                "robots_txt": robots_txt,
                "config_diff": config_diff,
                "sitemap_diff": _unified_diff(disk_sitemap, sitemap_xml, sm_from, f"{sm_label} (preview)"),
                "robots_diff": _unified_diff(disk_robots, robots_txt, rb_from, f"{rb_label} (preview)"),
                "stats": stats,
            },
        }

    def get_state(self) -> dict[str, Any]:
        with ENGINE_LOCK:
            _, digest, site_url, seo_cfg = self._read_config_bundle()
            ev = self._evaluate(seo_cfg, site_url)
            return {
                "ok": True,
                "mode": self.mode,
                "target_dir": str(self.root),
                "project_name": self.root.name,
                "site_url": site_url,
                "config_rel": "tools/config/site_config.json" if self.mode == "azustock_site" else ".azu-seo.json",
                "digest": digest,
                "backups": self._list_backups(),
                **ev,
            }

    def preview(self, seo_payload: Any, site_url_override: str = "") -> dict[str, Any]:
        with ENGINE_LOCK:
            _, _, default_url, _ = self._read_config_bundle()
            seo_core.validate_seo_config(seo_payload)
            seo_cfg = seo_core.normalize_seo_config(seo_payload)
            site_url = str(site_url_override or "").strip().rstrip("/") or default_url
            ev = self._evaluate(seo_cfg, site_url)
            return {"ok": True, "mode": self.mode, "site_url": site_url, **ev}

    def test_path(self, seo_payload: Any, raw_path: str) -> dict[str, Any]:
        with ENGINE_LOCK:
            seo_core.validate_seo_config(seo_payload)
            seo_cfg = seo_core.normalize_seo_config(seo_payload)
            allow_rules = seo_core.compute_robots_allow_rules(seo_cfg)
            disallow_rules = seo_core.compute_robots_disallow_rules(seo_cfg)
            norm = seo_core.normalize_robots_path(raw_path)
            if not norm:
                raise ValueError("請輸入有效的站內路徑（例如 /assets/demo.pdf）")
            ev = seo_core.evaluate_robots_path(norm, disallow_rules, allow_rules)
            return {"ok": True, "path": norm, **ev}

    def save(
        self,
        seo_payload: Any,
        *,
        expected_digest: str = "",
        generate_files: bool = True,
        site_url_override: str = "",
    ) -> dict[str, Any]:
        with ENGINE_LOCK:
            doc, current_digest, default_url, _ = self._read_config_bundle()
            if expected_digest and expected_digest != current_digest:
                raise RuntimeError("設定檔在開啟後已被外部修改，請先點「重新載入」再儲存。")
            seo_core.validate_seo_config(seo_payload)
            seo_cfg = seo_core.normalize_seo_config(seo_payload)
            site_url = str(site_url_override or "").strip().rstrip("/") or default_url

            old_raw = (
                self.site_config_path.read_text(encoding="utf-8-sig")
                if self.mode == "azustock_site"
                else _read_optional_text(self.generic_config_path)
            )
            out_dir = self._resolve_output_dir(seo_cfg)
            backup_name = self._write_backup(old_raw, out_dir=out_dir)

            written: list[str] = []
            if self.mode == "azustock_site":
                next_doc = copy.deepcopy(doc)
                next_doc["seo"] = seo_cfg
                atomic_write_bytes(self.site_config_path, _format_json(next_doc).encode("utf-8"))
                written.append("tools/config/site_config.json")
            else:
                next_doc = {"site_url": site_url, "seo": seo_cfg}
                atomic_write_bytes(self.generic_config_path, _format_json(next_doc).encode("utf-8"))
                written.append(".azu-seo.json")

            if generate_files:
                ev = self._evaluate(seo_cfg, site_url)
                out_dir.mkdir(parents=True, exist_ok=True)
                atomic_write_bytes(out_dir / "sitemap.xml", ev["preview"]["sitemap_xml"].encode("utf-8"))
                atomic_write_bytes(out_dir / "robots.txt", ev["preview"]["robots_txt"].encode("utf-8"))
                prefix = f"{ev['output_rel']}/" if ev.get("output_rel") else ""
                written.extend([f"{prefix}sitemap.xml", f"{prefix}robots.txt"])

            return {
                "ok": True,
                "backup": backup_name,
                "written": written,
                "state": self.get_state(),
            }

    def restore(self, backup_name: str, *, generate_files: bool = True) -> dict[str, Any]:
        with ENGINE_LOCK:
            safe_name = Path(str(backup_name or "")).name
            if not safe_name or not safe_name.endswith(".json"):
                raise ValueError("無效的備份檔名。")
            target = (self.backup_dir / safe_name).resolve()
            if not target.is_relative_to(self.backup_dir.resolve()) or not target.is_file():
                raise FileNotFoundError(f"找不到備份檔案：{safe_name}")
            snap = json.loads(target.read_text(encoding="utf-8-sig"))
            cfg_raw = str(snap.get("config_raw") or "")
            if self.mode == "azustock_site" and cfg_raw.strip():
                doc = json.loads(cfg_raw)
                return self.save(doc.get("seo"), generate_files=generate_files)
            if self.mode == "generic_static":
                doc = json.loads(cfg_raw) if cfg_raw.strip() else {}
                return self.save(
                    doc.get("seo"),
                    generate_files=generate_files,
                    site_url_override=str(doc.get("site_url") or ""),
                )
            raise ValueError("備份內容無法還原至目前模式。")


def _resolve_root(data: Mapping[str, Any] | None, default_root: Path | None) -> Path:
    raw = str((data or {}).get("target_dir") or "").strip()
    if raw:
        p = Path(raw).expanduser().resolve()
        if not p.is_dir():
            raise ValueError(f"目標目錄不存在：{raw}")
        return p
    if default_root is not None:
        return Path(default_root).expanduser().resolve()
    return REPO_ROOT


def handle_seo_studio_post(
    handler,
    req_path: str,
    data: dict,
    *,
    default_root: Path | None = None,
) -> bool:
    """Handle POST /api/seo-studio/* requests for Hub and standalone runtime."""
    if not req_path.startswith("/api/seo-studio/"):
        return False
    try:
        root = _resolve_root(data, default_root)
        engine = SeoStudioEngine(root)
        if req_path == "/api/seo-studio/state":
            tool_runtime.send_json(handler, engine.get_state())
            return True
        if req_path == "/api/seo-studio/preview":
            res = engine.preview(data.get("seo"), site_url_override=str(data.get("site_url") or ""))
            tool_runtime.send_json(handler, res)
            return True
        if req_path == "/api/seo-studio/test-path":
            res = engine.test_path(data.get("seo"), str(data.get("path") or ""))
            tool_runtime.send_json(handler, res)
            return True
        if req_path == "/api/seo-studio/save":
            res = engine.save(
                data.get("seo"),
                expected_digest=str(data.get("digest") or ""),
                generate_files=bool(data.get("generate_files", True)),
                site_url_override=str(data.get("site_url") or ""),
            )
            tool_runtime.send_json(handler, res)
            return True
        if req_path == "/api/seo-studio/restore":
            res = engine.restore(
                str(data.get("name") or ""),
                generate_files=bool(data.get("generate_files", True)),
            )
            tool_runtime.send_json(handler, res)
            return True
        tool_runtime.send_json(handler, {"ok": False, "error": "Not Found"}, HTTPStatus.NOT_FOUND)
        return True
    except FileNotFoundError as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, HTTPStatus.NOT_FOUND)
        return True
    except RuntimeError as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, HTTPStatus.CONFLICT)
        return True
    except ValueError as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
        return True
    except Exception as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
        return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AZUSTOCK SEO & Sitemap Studio (Dual-Mode)")
    parser.add_argument("--port", type=int, default=0, help="Port to listen on (default: auto)")
    parser.add_argument("--target", "--root", dest="target", type=str, default="", help="Initial target repository directory")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)
    default_root = Path(args.target).expanduser().resolve() if args.target else None
    tool_runtime.run_tool_server(
        html_path=SEO_STUDIO_HTML,
        title="SEO & Sitemap Studio",
        port=args.port,
        open_browser=not args.no_open,
        extra_html_paths=("/seo-studio",),
        guide_path=TOOLS_DIR / "guides" / "seo_studio.md",
        on_post_direct=lambda h, p, d: handle_seo_studio_post(h, p, d, default_root=default_root),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
