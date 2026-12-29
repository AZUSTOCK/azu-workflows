r"""Universal Project Hub launcher powered by azu-workflows hub.html (stdlib only).

Usage:
    python -m tools.project_hub --root "C:\Projects\azustock.github.io"
"""
from __future__ import annotations

import argparse
import atexit
import os
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hub_server  # noqa: E402
try:
    from . import paths as _azu_paths  # noqa: E402
except ImportError:
    from tools import paths as _azu_paths  # noqa: E402
import tool_runtime  # noqa: E402

HUB_HTML_PATH = TOOLS_DIR / "hub.html"


def _extract_md_title(md_path: Path) -> str:
    """Extract first Markdown H1 heading from a guide file, falling back to stem title."""
    try:
        with md_path.open("r", encoding="utf-8", errors="ignore") as fh:
            for _ in range(12):
                line = fh.readline()
                if not line:
                    break
                s = line.strip()
                if s.startswith("# "):
                    title = s[2:].strip().replace("`", "")
                    if title:
                        return title
    except OSError:
        pass
    return md_path.stem.replace("_", " ").title()


def _load_target_hub_config(project_root: Path) -> dict:
    cfg_path = hub_server.resolve_target_hub_config(project_root)
    cfg = hub_server.load_hub_config(cfg_path)
    if not cfg_path.is_file():
        cfg["brand"] = f"{project_root.name.upper()} HUB"
        cfg["title"] = f"{project_root.name} Local Tools Hub"
        cfg["subtitle"] = "Managed by azu-workflows Universal Project Hub."
        guide_dir = project_root / "guide"
        if guide_dir.is_dir():
            cfg["guides"] = [
                {"file": f"guide/{p.name}", "title": _extract_md_title(p), "summary": f"guide/{p.name}"}
                for p in sorted(guide_dir.glob("*.md"), key=lambda x: x.name.lower())
            ]
    return cfg



_WF_HUB_PROC: dict = {"proc": None, "url": ""}
_WF_HUB_LOCK = threading.Lock()


def _stop_workflows_hub() -> None:
    """Terminate the spawned azu-workflows Hub child process if still running."""
    proc = _WF_HUB_PROC.get("proc")
    _WF_HUB_PROC["proc"] = None
    _WF_HUB_PROC["url"] = ""
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass


atexit.register(_stop_workflows_hub)




_detect_repo_full_name = tool_runtime.detect_github_slug


_BUILTIN_UTILITY_TOOLS: tuple[dict, ...] = (
    {
        "id": "azu_git_workbench",
        "aliases": ("git-workbench", "git_workbench"),
        "name": "Git Workbench",
        "tag": "Git",
        "category": "release",
        "url": "/git-workbench",
        "desc": "Manage Git stash, branches, commit diffs, backup-protected file discard, unpushed undo, safe revert, and .gitignore untrack.",
        "html": "git_workbench.html",
        "wf_paths": ["tools/git_workbench.py", "tools/git_workbench.html", "tools/git_workbench_assets"],
    },
    {
        "id": "azu_svg_studio",
        "aliases": ("svg-studio", "svg_studio"),
        "name": "SVG Icon Studio",
        "tag": "Media",
        "category": "media",
        "url": "/svg-studio",
        "desc": "Browse svgs.json icons visually, trace file references, remove unused keys, and optimize SVG markup with currentColor.",
        "html": "svg_studio.html",
        "wf_paths": ["tools/svg_studio.py", "tools/svg_studio.html"],
    },
    {
        "id": "azu_seo_inspector",
        "aliases": ("seo-inspector", "seo_inspector"),
        "name": "Meta / OG & SEO Inspector",
        "tag": "Lint",
        "category": "guard",
        "url": "/seo-inspector",
        "desc": "Audit static site HTML OG/Twitter/Canonical tags, robots.txt AI crawler guards, and sitemap.xml with live social card previews.",
        "html": "seo_inspector.html",
        "wf_paths": ["tools/seo_inspector.py", "tools/seo_inspector.html"],
    },
    {
        "id": "azu_seo_studio",
        "aliases": ("seo-studio", "seo_studio"),
        "name": "SEO & Sitemap Studio",
        "tag": "SEO",
        "category": "guard",
        "url": "/seo-studio",
        "desc": "Dual-mode sitemap.xml, robots.txt, AI crawler guard, and media indexing studio for Azustock sites and generic static HTML repositories.",
        "html": "seo_studio.html",
        "wf_paths": ["tools/seo_core.py", "tools/seo_studio.py", "tools/seo_studio.html", "tools/seo_studio_assets"],
    },
    {
        "id": "azu_dep_auditor",
        "aliases": ("dep-auditor", "dep_auditor"),
        "name": "Workflow & Dependency Auditor",
        "tag": "CI/CD",
        "category": "guard",
        "url": "/dep-auditor",
        "desc": "Audit .github/workflows Actions (including reusable workflows) and Python/Node dependencies with one-click major upgrades.",
        "html": "dep_auditor.html",
        "wf_paths": ["tools/dep_auditor.py", "tools/dep_auditor.html"],
    },
    {
        "id": "azu_repo_docs",
        "aliases": ("repo-docs-studio", "repo_docs_studio", "repo-docs"),
        "name": "Repo Docs Studio (README & LICENSE)",
        "tag": "Docs",
        "category": "release",
        "url": "/repo-docs-studio",
        "desc": "Auto-detect repo context to generate or partially update README.md (bilingual & marker-safe) and SPDX LICENSE files via offline templates or GitHub Licenses API.",
        "html": "repo_docs_studio.html",
        "wf_paths": ["tools/repo_docs_studio.py", "tools/repo_docs_studio.html", "tools/repo_docs_studio_assets", "tools/license_templates.json"],
    },
    {
        "id": "azu_link_checker",
        "aliases": ("link-checker", "link_checker"),
        "name": "External Link Checker",
        "tag": "Lint",
        "category": "guard",
        "url": "/link-checker",
        "desc": "Scan Markdown, JSON, and HTML external links with live HTTP status checks, single-link retry, and report export.",
        "html": "link_checker.html",
        "wf_paths": ["tools/link_checker.py", "tools/link_checker.html"],
    },
    {
        "id": "azu_launcher_builder",
        "aliases": ("launcher-builder", "launcher_builder", "launcher"),
        "name": "Windows Launcher & PWA Bridge",
        "tag": "Desktop",
        "category": "dev",
        "url": "/launcher-builder",
        "desc": "Compile lightweight native .exe launchers via Windows csc.exe, register azu:// protocol for PWA launching, and unblock scripts.",
        "html": "launcher_builder.html",
        "wf_paths": ["tools/launcher_builder.py", "tools/launcher_builder.html"],
    },
    {
        "id": "azu_release_bundle",
        "aliases": ("release-bundle", "release_bundle"),
        "name": "Release Bundle Studio",
        "tag": "Release",
        "category": "release",
        "url": "/release-bundle",
        "desc": "Preview .release_bundle.json file inclusion and size breakdown, build ZIP + SHA256SUMS.txt, and create GitHub Draft Releases.",
        "html": "release_bundle_studio.html",
        "wf_paths": ["tools/release_bundle.py", "tools/release_bundle_studio.html"],
    },
    {
        "id": "azu_repo_guard",
        "aliases": ("repo-guard", "repo_guard"),
        "name": "Repository Guard",
        "tag": "Guard",
        "category": "guard",
        "url": "/repo-guard",
        "desc": "Scan tracked backups, .env/keys, suspected secrets, and large files with custom forbidden patterns and .repo_guard.json.",
        "html": "repo_guard.html",
        "wf_paths": ["tools/repo_guard.py", "tools/repo_guard.html"],
    },
    {
        "id": "azu_text_inspector",
        "aliases": ("text-inspector", "text_inspector"),
        "name": "Text & Encoding Inspector",
        "tag": "Lint",
        "category": "guard",
        "url": "/text-inspector",
        "desc": "Scan text, Markdown, and JSON for NUL bytes, mixed UTF-16, U+FFFD mojibake, BOM, and unclosed code fences.",
        "html": "text_inspector.html",
        "wf_paths": ["tools/text_inspector.py", "tools/text_inspector.html"],
    },
    {
        "id": "azu_exif_inspector",
        "aliases": ("exif-inspector", "exif_inspector"),
        "name": "EXIF & Copyright Inspector",
        "tag": "Media",
        "category": "media",
        "url": "/exif-inspector",
        "desc": "Inspect JPEG/PNG/WebP/SVG EXIF, GPS, XMP, and copyright tags with backup-protected stripping.",
        "html": "exif_inspector.html",
        "wf_paths": ["tools/exif_inspector.py", "tools/exif_inspector.html"],
    },
    {
        "id": "azu_webp_converter",
        "aliases": ("webp-converter", "webp_converter"),
        "name": "WebP Batch Converter",
        "tag": "Media",
        "category": "media",
        "url": "/webp-converter",
        "desc": "Multi-core batch PNG/JPG/JPEG to WebP converter with _ori protection and pre-overwrite backups.",
        "html": "webp_converter.html",
        "wf_paths": ["tools/webp_converter.py", "tools/webp_converter.html"],
    },
    {
        "id": "azu_shared_library",
        "aliases": ("shared-library", "shared_library", "shared-lib"),
        "name": "Shared Library",
        "tag": "Library",
        "category": "dev",
        "url": "/shared-library",
        "desc": "Browse shared Python/JS utility modules with single-file/ZIP download, dynamic bridge, and diff-gated sync.",
        "html": "shared_lib.html",
        "wf_paths": ["tools/shared_lib.py", "tools/shared_lib.html", "tools/shared_lib_assets"],
    },
    {
        "id": "azu_image_tool",
        "aliases": ("image-tool", "image_tool"),
        "name": "Image Crop & Resize Tool",
        "tag": "Media",
        "category": "media",
        "url": "/image-tool",
        "desc": "Offline in-browser image cropping, proportional resizing, safe margins, and multi-format export.",
        "html": "image_tool.html",
        "wf_paths": ["tools/image_tool.py", "tools/image_tool.html", "tools/image_tool_assets"],
    },
    {
        "id": "azu_media_pipeline",
        "aliases": ("media-pipeline", "media_pipeline"),
        "name": "Media Publish Pipeline",
        "tag": "Media",
        "category": "media",
        "url": "/media-pipeline",
        "desc": "Batch crop/resize, WebP/PNG/JPEG conversion, and GPS stripping + copyright EXIF injection in one pipeline.",
        "html": "media_pipeline.html",
        "wf_paths": ["tools/media_pipeline.py", "tools/media_pipeline.html"],
    },
    {
        "id": "azu_i18n_studio",
        "aliases": ("i18n-studio", "i18n_studio"),
        "name": "i18n Studio",
        "tag": "i18n",
        "category": "dev",
        "url": "/i18n-studio",
        "desc": "Scan untranslated UI strings and manage multilingual translation packs or JS phrase tables for this project.",
        "html": "i18n_studio.html",
        "wf_paths": ["tools/i18n_studio.py", "tools/i18n_studio.html"],
    },
)
_BUILTIN_UTILITY_WF_PATHS: dict[str, list[str]] = {
    **{spec["id"]: list(spec["wf_paths"]) for spec in _BUILTIN_UTILITY_TOOLS},
    "azu_site_preview": ["tools/site_preview.py", "tools/site_preview_shell.html"],
}


def _detect_repo_builtin_tools(proj: Path, existing_tools: list[dict]) -> list[dict]:
    """Auto-append single-repo Version Log / Discord Studio plus shared utility tools available in azu-workflows."""
    existing_ids = {str(t.get("id") or "").strip().lower() for t in existing_tools}
    existing_urls = {str(t.get("url") or "").strip().rstrip("/").lower() for t in existing_tools if t.get("url")}
    wf_dir = proj / ".github" / "workflows"
    wf_text = ""
    if wf_dir.is_dir():
        for yf in wf_dir.glob("*.yml"):
            try:
                wf_text += "\n" + yf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                pass
    has_logs = (proj / "logs").is_dir() or (proj / "log").is_dir() or ("reusable-log-release" in wf_text)
    has_discord = ("reusable-discord-release" in wf_text) or ("DISCORD_WEBHOOK" in wf_text)
    has_site = (proj / "index_local.html").is_file() or (proj / "index.html").is_file()

    added: list[dict] = []
    next_num = len(existing_tools) + 1
    if (
        has_site
        and (TOOLS_DIR / "site_preview.py").is_file()
        and not ({"azu_site_preview", "site_preview", "site-preview"} & existing_ids)
        and "/site-preview" not in existing_urls
    ):
        added.append({
            "id": "azu_site_preview",
            "aliases": ["site-preview", "site_preview"],
            "num": str(next_num),
            "name": "Site Live Preview",
            "tag": "Preview",
            "category": "project",
            "mode": "subprocess",
            "port": 8786,
            "desc": "Start a local zero-cache static server to preview the site (with PC/Tablet/Mobile shell and 404.html fallback).",
            "paths": ["tools/site_preview.py", "tools/site_preview_shell.html"],
        })
        next_num += 1
    if has_logs and "azu_version_log" not in existing_ids and "version-log" not in existing_ids:
        added.append({
            "id": "azu_version_log",
            "aliases": ["version-log", "version_log"],
            "num": str(next_num),
            "name": "Version & Release Log",
            "tag": "Logs",
            "category": "release",
            "mode": "route",
            "url": "/version-log",
            "desc": "Manage release logs, version tracking, and Discord Embed styles for this repository.",
            "paths": ["logs"],
        })
        next_num += 1
    if has_discord and not has_logs and "azu_embed_studio" not in existing_ids and "embed-studio" not in existing_ids:
        added.append({
            "id": "azu_embed_studio",
            "aliases": ["embed-studio", "embed_studio"],
            "num": str(next_num),
            "name": "Discord Embed Studio",
            "tag": "Discord",
            "category": "release",
            "mode": "route",
            "url": "/embed-studio",
            "desc": "Customize Discord release embed style and preview for this repository only.",
            "paths": [".github/workflows"],
        })
        next_num += 1
    for spec in _BUILTIN_UTILITY_TOOLS:
        if not (TOOLS_DIR / spec["html"]).is_file():
            continue
        names = {spec["id"].lower(), *(a.lower() for a in spec["aliases"])}
        if (names & existing_ids) or (spec["url"].lower() in existing_urls):
            continue
        added.append({
            "id": spec["id"],
            "aliases": list(spec.get("aliases") or ()),
            "num": str(next_num),
            "name": spec["name"],
            "tag": spec["tag"],
            "category": spec["category"],
            "mode": "route",
            "url": f"{spec['url']}?locked_repo=1",
            "desc": spec["desc"],
            "paths": list(spec["wf_paths"]),
        })
        next_num += 1
    return added


def _start_workflows_hub() -> dict:
    """Start (or reuse) azu-workflows' own Hub server on a free local port."""
    return tool_runtime.start_managed_http_subproc(
        _WF_HUB_PROC,
        cmd_prefix=[sys.executable, "-m", _azu_paths.resolve_module_name("tools.init_workflow")],
        cwd=WF_ROOT,
        preferred_port=8788,
        label="azu-workflows Hub",
        lock=_WF_HUB_LOCK,
    )


_PROJECT_HUB_STATIC_PAGES: dict[str, tuple[Path, bool | None]] = {
    "/": (HUB_HTML_PATH, None),
    "/index.html": (HUB_HTML_PATH, None),
    "/hub": (HUB_HTML_PATH, None),
    "/embed-studio": (TOOLS_DIR / "embed_studio.html", None),
    "/azu-embed-studio": (TOOLS_DIR / "embed_studio.html", None),
    "/ui-kit": (TOOLS_DIR / "ui_kit.html", True),
    "/wizard": (TOOLS_DIR / "init_workflow.html", None),
    "/azu-wizard": (TOOLS_DIR / "init_workflow.html", None),
    "/exif-inspector": (TOOLS_DIR / "exif_inspector.html", True),
    "/text-inspector": (TOOLS_DIR / "text_inspector.html", True),
    "/repo-guard": (TOOLS_DIR / "repo_guard.html", True),
    "/svg-studio": (TOOLS_DIR / "svg_studio.html", True),
    "/seo-inspector": (TOOLS_DIR / "seo_inspector.html", True),
    "/seo-studio": (TOOLS_DIR / "seo_studio.html", True),
    "/dep-auditor": (TOOLS_DIR / "dep_auditor.html", True),
    "/link-checker": (TOOLS_DIR / "link_checker.html", True),
    "/launcher-builder": (TOOLS_DIR / "launcher_builder.html", True),
    "/git-workbench": (TOOLS_DIR / "git_workbench.html", True),
    "/release-bundle": (TOOLS_DIR / "release_bundle_studio.html", True),
    "/repo-docs-studio": (TOOLS_DIR / "repo_docs_studio.html", True),
    "/image-tool": (TOOLS_DIR / "image_tool.html", False),
    "/webp-converter": (TOOLS_DIR / "webp_converter.html", True),
    "/media-pipeline": (TOOLS_DIR / "media_pipeline.html", True),
    "/i18n-studio": (TOOLS_DIR / "i18n_studio.html", True),
    "/shared-library": (TOOLS_DIR / "shared_lib.html", True),
    "/azu-shared-library": (TOOLS_DIR / "shared_lib.html", True),
}


_VLS_ENGINE_CACHE: dict[tuple[str, str], object] = {}


def _get_project_vls_engine(proj: Path):
    from scripts.version_log_studio.version_engine import VersionLogEngine
    cfg_dir = _azu_paths.get_project_configs_dir(WF_ROOT)
    key = (str(proj.resolve()), str(cfg_dir.resolve()))
    eng = _VLS_ENGINE_CACHE.get(key)
    if eng is None:
        eng = VersionLogEngine(proj, config_store_dir=cfg_dir)
        _VLS_ENGINE_CACHE[key] = eng
    return eng


def _serve_project_vls_get(handler, proj: Path, req_path: str, qs: dict) -> None:
    from scripts.version_log_studio.studio_server import handle_vls_get, send_vls_media
    eng = _get_project_vls_engine(proj)
    sub = req_path[len("/api/vls"):]
    if sub == "/managed-projects":
        handler._send_json({"ok": True, "projects": [{"name": proj.name, "path": str(proj), "locked": True}], "current": str(proj)})
        return
    if sub == "/media":
        send_vls_media(handler, eng, qs)
        return
    code, payload = handle_vls_get(eng, sub, qs)
    handler._send_json(payload, HTTPStatus(code))


def _serve_project_static_page(handler, req_path: str) -> bool:
    static_entry = _PROJECT_HUB_STATIC_PAGES.get("/" if req_path == "/" else req_path.rstrip("/"))
    if static_entry is None:
        return False
    static_html, inc_css = static_entry
    if not static_html.is_file():
        handler._send_json({"ok": False, "error": f"Tool page not found: {static_html.name}"}, HTTPStatus.NOT_FOUND)
        return True
    raw_html = static_html.read_bytes()
    body = (
        tool_runtime.inject_shared_ui(raw_html, WF_ROOT, external_assets=True)
        if inc_css is None
        else tool_runtime.inject_shared_ui(raw_html, WF_ROOT, include_base_css=inc_css, include_diff_ui=None, external_assets=True)
    )
    handler._send_html(body)
    return True


def _build_project_hub_status(proj: Path) -> dict:
    cfg = _load_target_hub_config(proj)
    local_tools = [{**t, "category": t.get("category") or "project", "is_shared": False} for t in (cfg.get("tools") or [])]
    shared_tools = [{**t, "is_shared": True} for t in _detect_repo_builtin_tools(proj, local_tools)]
    visible_tools, tool_layout = hub_server.apply_tool_layout([*local_tools, *shared_tools], cfg)
    return {
        "ok": True,
        "brand": cfg.get("brand") or f"{proj.name.upper()} HUB",
        "title": cfg.get("title") or proj.name,
        "subtitle": cfg.get("subtitle") or "",
        "project_root": str(proj),
        "is_project_hub": True,
        "has_scaffolder": (TOOLS_DIR / "tool_scaffolder.py").is_file(),
        "has_shared_lib": (TOOLS_DIR / "shared_lib.py").is_file(),
        "tools": visible_tools,
        "tool_layout": tool_layout,
        "tasks": [hub_server.hub_task_snapshot(t, root_dir=proj) for t in hub_server.merge_builtin_hub_tasks(cfg.get("tasks"))],
        "tasks_target_dir": str(proj),
        "tasks_target_name": proj.name,
        "guides": cfg.get("guides") or [],
        "repo_url": hub_server.resolve_github_repo_url(proj, cfg),
        "wf_repo_url": hub_server.resolve_github_repo_url(WF_ROOT),
        "i18n": cfg.get("i18n") if isinstance(cfg.get("i18n"), dict) else {},
    }


def _resolve_wf_paths_for_tool(tool_spec: dict) -> list[str] | None:
    """Return azu-workflows repo-relative paths if tool_spec is borrowed from azu-workflows."""
    tid = str(tool_spec.get("id") or "").strip().lower()
    if tid in ("azu_version_log", "version-log", "version_log"):
        return ["scripts/version_log_studio"]
    if tid in ("azu_embed_studio", "embed-studio", "embed_studio"):
        return ["tools/embed_studio.py", "tools/embed_studio.html", "tools/embed_studio_assets"]
    if tid in ("azu_site_preview", "site_preview", "site-preview"):
        return list(_BUILTIN_UTILITY_WF_PATHS["azu_site_preview"])
    if tid in ("wizard", "init_workflow", "init-workflow"):
        return ["tools/init_workflow.py", "tools/init_workflow.html", "tools/init_workflow_assets", "tools/workflow_generator.py"]
    for spec in _BUILTIN_UTILITY_TOOLS:
        names = {spec["id"].lower(), *(a.lower() for a in spec.get("aliases", ()))}
        if tid in names:
            return list(spec["wf_paths"])
    # Detect tools synced into .azuworkflows/ inside the target project
    raw_paths = []
    if tool_spec.get("script"):
        raw_paths.append(str(tool_spec["script"]))
    for p in (tool_spec.get("paths") or []):
        raw_paths.append(str(p))
    mapped: list[str] = []
    for rp in raw_paths:
        norm = rp.replace("\\", "/").removeprefix("./")
        if norm.startswith(".azuworkflows/"):
            rel = norm[len(".azuworkflows/"):]
            if (WF_ROOT / "tools" / rel).exists():
                cand = f"tools/{rel}"
            elif (WF_ROOT / rel).exists():
                cand = rel
            else:
                cand = f"tools/{rel}"
            if cand not in mapped:
                mapped.append(cand)
    return mapped or None


def _build_project_hub_versions(proj: Path) -> dict:
    cfg = _load_target_hub_config(proj)
    targets = hub_server.build_hub_version_targets(
        cfg,
        [hub_server.resolve_target_hub_config(proj).relative_to(proj).as_posix(), tool_runtime.resolve_azu_file(proj, ".azu_versions.json").relative_to(proj).as_posix(), "azu_project_hub.bat"],
    )
    wf_targets: dict[str, list[str]] = {}
    # Re-route any hub_config.json tool borrowed from azu-workflows so its version follows azu-workflows
    for t in (cfg.get("tools") or []):
        tid = str(t.get("id") or "").strip()
        if not tid:
            continue
        wf_paths = _resolve_wf_paths_for_tool(t)
        if wf_paths:
            targets.pop(f"tool:{tid}", None)
            wf_targets[f"tool:{tid}"] = wf_paths
    res = tool_runtime.resolve_repo_versions(proj, targets)
    for bt in _detect_repo_builtin_tools(proj, cfg.get("tools") or []):
        bid = str(bt.get("id") or "").strip()
        if not bid:
            continue
        wf_paths = _resolve_wf_paths_for_tool(bt)
        if wf_paths:
            wf_targets[f"tool:{bid}"] = wf_paths
    if wf_targets:
        wf_tmap = tool_runtime.resolve_repo_versions(WF_ROOT, wf_targets).get("targets") or {}
        for rec in wf_tmap.values():
            if isinstance(rec, dict):
                rec["version_source"] = "azu-workflows"
        if isinstance(res.get("targets"), dict):
            res["targets"].update(wf_tmap)
        else:
            res["targets"] = dict(wf_tmap)
    return res


def _run_project_base_sync(
    proj: Path, *, preview: bool, packs: list | None = None, selected_files: list | None = None
) -> tuple[dict, HTTPStatus]:
    try:
        from tools import tool_scaffolder
        res = (
            tool_scaffolder.preview_sync_azu_base(proj, wf_root=WF_ROOT)
            if preview
            else tool_scaffolder.sync_azu_base_to_project(proj, wf_root=WF_ROOT, packs=packs, selected_files=selected_files)
        )
        return res, HTTPStatus.OK
    except ImportError:
        try:
            from tools import shared_lib as _sl
            res = (
                _sl.preview_project_apply(proj, wf_root=WF_ROOT)
                if preview
                else _sl.apply_project_sync(proj, wf_root=WF_ROOT, packs=packs, selected_files=selected_files)
            )
            return res, HTTPStatus.OK
        except ImportError:
            return (
                {"ok": False, "available": False, "error": "Neither tool_scaffolder nor shared_lib is included in this package."},
                HTTPStatus.NOT_FOUND,
            )


def _dispatch_project_hub_get(handler, proj: Path, req_path: str, qs: dict) -> None:
    if tool_runtime.serve_ui_asset(handler, req_path, WF_ROOT):
        return
    if req_path in ("/version-log", "/version-log/", "/azu-version-log", "/azu-version-log/"):
        vls_html = (WF_ROOT / "scripts" / "version_log_studio" / "studio.html").read_text(encoding="utf-8")
        body = tool_runtime.inject_shared_ui(
            vls_html.replace("__VLS_API_PREFIX__", "/api/vls").replace("__STUDIO_TOKEN__", "").encode("utf-8"),
            WF_ROOT,
            external_assets=True,
        )
        handler._send_html(body)
        return
    if req_path.startswith("/api/vls/"):
        _serve_project_vls_get(handler, proj, req_path, qs)
        return
    if _serve_project_static_page(handler, req_path):
        return
    if req_path.startswith("/api/i18n-studio/"):
        import i18n_studio as _i18n
        eff_qs = dict(qs or {})
        if not (eff_qs.get("target_dir") or [""])[0]:
            eff_qs["target_dir"] = [str(proj)]
        try:
            res = _i18n.handle_i18n_get(req_path, wf_root=WF_ROOT, qs=eff_qs)
            if res is not None:
                handler._send_json(res)
                return
        except Exception as exc:
            handler._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
    if req_path.startswith("/api/lib/"):
        import shared_lib as _sl
        if _sl.handle_shared_lib_get(handler, req_path, qs, wf_root=WF_ROOT, default_root=proj, locked=True):
            return
    if req_path.endswith("/default-root") or req_path == "/api/release-bundle/download":
        import init_workflow as _iw
        if _iw._serve_default_root(handler, req_path, default_root=proj):
            return
    if req_path == "/api/wizard-context":
        handler._send_json({"ok": True, "locked_target_dir": str(proj), "repo_name": proj.name, "full_name": _detect_repo_full_name(proj)})
        return
    if req_path == "/api/config":
        try:
            from tools import embed_studio as _es
        except ImportError:
            import embed_studio as _es
        full_name = _detect_repo_full_name(proj)
        handler._send_json(
            _es.build_config_payload(
                WF_ROOT,
                locked_repo=full_name,
                tracked_repos=[{"repo_name": proj.name, "full_name": full_name, "target_dir": str(proj), "locked": True}],
            )
        )
        return
    if req_path == "/api/hub/status":
        handler._send_json(_build_project_hub_status(proj))
        return
    if hub_server.dispatch_common_hub_get(handler, req_path, qs, root_dir=proj, load_cfg_fn=lambda: _load_target_hub_config(proj), update_root=WF_ROOT):
        return
    if req_path == "/api/hub/versions":
        handler._send_json(_build_project_hub_versions(proj))
        return
    if req_path == "/api/hub/base-update":
        payload, status = _run_project_base_sync(proj, preview=True)
        handler._send_json(payload, status)
        return
    if req_path == "/api/hub/guide":
        rel = (qs.get("file") or [""])[0].strip().lstrip("/")
        proj_res = proj.resolve()
        target = (proj_res / rel).resolve()
        if not rel or proj_res not in target.parents or not target.is_file():
            if rel.upper() == "LICENSE" and proj_res == WF_ROOT.resolve():
                lic_text = hub_server.read_installed_license_text()
                if lic_text is not None:
                    handler._send_json({"ok": True, "file": rel, "content": lic_text})
                    return
            handler._send_json({"ok": False, "error": "Guide not found"}, HTTPStatus.NOT_FOUND)
            return
        req_lang = (qs.get("lang") or [""])[0]
        eff_target = tool_runtime.resolve_localized_guide(target, req_lang) or target
        if proj_res not in eff_target.resolve().parents or not eff_target.is_file():
            eff_target = target
        handler._send_json({"ok": True, "file": rel, "content": eff_target.read_text(encoding="utf-8", errors="replace")})
        return
    _guide_gp = tool_runtime.resolve_tool_guide_path(
        WF_ROOT, handler.headers.get("Referer") or "", (qs.get("tool") or [""])[0], default_path=TOOLS_DIR / "GUIDE.md"
    )
    if tool_runtime.dispatch_common_tool_get(handler, req_path, qs, guide_path=_guide_gp, registry_root=proj):
        return
    if req_path == "/api/versions":
        handler._send_json(tool_runtime.resolve_repo_versions(WF_ROOT, {"tool": ["tools/embed_studio.py", "tools/embed_studio.html", "tools/embed_studio_assets"]}))
        return
    handler._send_json({"ok": False, "error": "Not Found"}, HTTPStatus.NOT_FOUND)


def _dispatch_project_hub_post(handler, proj: Path, cfg_path: Path, req_path: str, body: dict) -> None:
    if req_path in ("/api/hub/start-tool", "/api/hub/stop-tool") and str(body.get("id") or "").strip() == "azu_site_preview":
        try:
            from tools import site_preview as _sp
        except ImportError:
            import site_preview as _sp
        handler._send_json(_sp.start_background_preview(proj, port=8786) if req_path.endswith("/start-tool") else _sp.stop_background_preview())
        return
    if hub_server.dispatch_common_hub_post(handler, req_path, body, root_dir=proj, config_path=cfg_path):
        return
    if req_path.startswith("/api/lib/"):
        import shared_lib as _sl
        lib_res = _sl.handle_shared_lib_post(
            req_path, body, wf_root=WF_ROOT, default_target_dir=proj,
            load_registry_fn=lambda: [{"repo_name": proj.name, "target_dir": str(proj)}],
        )
        if lib_res is not None:
            handler._send_json(lib_res[1], status=lib_res[0])
            return
    if req_path.startswith("/api/i18n-studio/"):
        try:
            from tools import i18n_studio as _i18n
        except ImportError:
            import i18n_studio as _i18n
        eff_body = dict(body or {})
        if not str(eff_body.get("target_dir") or "").strip():
            eff_body["target_dir"] = str(proj)
        try:
            res = _i18n.handle_i18n_post(req_path, eff_body, wf_root=WF_ROOT)
            if res is not None:
                handler._send_json(res)
                return
        except Exception as exc:
            handler._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
    if req_path == "/api/hub/base-sync":
        sel = body.get("selected_files") if isinstance(body.get("selected_files"), list) else None
        packs = body.get("packs") if isinstance(body.get("packs"), list) else None
        payload, status = _run_project_base_sync(proj, preview=False, packs=packs, selected_files=sel)
        handler._send_json(payload, status)
        return
    if req_path == "/api/hub/open-workflows-hub":
        handler._send_json(_start_workflows_hub())
        return
    if req_path.startswith("/api/vls/"):
        from scripts.version_log_studio.studio_server import handle_vls_post
        sub = req_path[len("/api/vls"):]
        if sub == "/switch-project":
            handler._send_json({"ok": False, "error": "Locked to current repository."}, HTTPStatus.FORBIDDEN)
            return
        eng = _get_project_vls_engine(proj)
        code, payload = handle_vls_post(eng, sub, body, wf_root=WF_ROOT)
        handler._send_json(payload, HTTPStatus(code))
        return
    if req_path in ("/api/repo-context", "/api/load-local-log") and not body.get("target_dir"):
        body = {**body, "target_dir": str(proj)}
    raw_tgt = str(body.get("target_dir") or "").strip()
    if not raw_tgt:
        body = {**body, "target_dir": str(proj)}
    else:
        try:
            resolved_tgt = Path(raw_tgt).expanduser().resolve()
            if not resolved_tgt.is_relative_to(proj):
                body = {**body, "target_dir": str(proj)}
        except (OSError, ValueError):
            body = {**body, "target_dir": str(proj)}
    import embed_studio as _es
    if _es.handle_embed_post(handler, req_path, body):
        return
    import init_workflow as _iw
    if req_path == "/api/browse-folder":
        lang = str(body.get("lang") or "zh-TW")
        raw_init = str(body.get("initial_dir") or "").strip()
        init_dir = str(proj)
        if raw_init:
            try:
                cand_init = Path(raw_init).expanduser().resolve()
                if cand_init.is_relative_to(proj):
                    init_dir = str(cand_init)
            except (OSError, ValueError):
                pass
        chosen = _iw.open_folder_dialog(init_dir, lang=lang)
        handler._send_json({"ok": True, "path": chosen})
        return
    if _iw.dispatch_utility_tool_post(handler, req_path, body, default_root=proj):
        return
    if _iw.handle_wizard_post(handler, req_path, body, locked_target_dir=proj):
        return
    handler._send_json({"ok": False, "error": "Not Found"}, HTTPStatus.NOT_FOUND)


def create_project_hub_handler(project_root: Path):
    proj = project_root.resolve()
    cfg_path = hub_server.resolve_target_hub_config(proj)

    class ProjectHubHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send_json(self, obj, status=HTTPStatus.OK):
            tool_runtime.send_json(self, obj, status=int(status))

        def _send_html(self, raw: bytes):
            tool_runtime.send_bytes(self, raw, "text/html; charset=utf-8")

        def do_GET(self):
            parsed = urlsplit(self.path)
            state = getattr(self.server, "_auto_close_state", None)
            if state is not None:
                tool_runtime.record_heartbeat(state)
            try:
                _dispatch_project_hub_get(self, proj, parsed.path, parse_qs(parsed.query))
            except FileNotFoundError as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self):
            if not tool_runtime.guard_local_post(self):
                return
            req_path = urlsplit(self.path).path
            state = getattr(self.server, "_auto_close_state", None)
            if req_path == "/api/shutdown":
                self._send_json({"ok": True})
                hub_server.stop_all_hub_subprocs()
                _stop_workflows_hub()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if tool_runtime.handle_auto_close_post(self, req_path, state):
                return
            try:
                body = tool_runtime.read_json(self, max_bytes=2 * 1024 * 1024, require_non_empty=False)
                if not isinstance(body, dict):
                    body = {}
                if state is not None:
                    tool_runtime.record_heartbeat(state)
                _dispatch_project_hub_post(self, proj, cfg_path, req_path, body)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return ProjectHubHandler


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="AZUSTOCK Universal Project Hub")
    parser.add_argument("--root", type=Path, default=_azu_paths.resolve_work_root(), help="Target repository root directory")
    parser.add_argument("--port", type=int, default=0, help="Port to bind (0 for automatic)")
    parser.add_argument("--no-open", "--no-browser", dest="no_open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)
    if not (0 <= args.port <= 65535):
        parser.error(f"--port must be between 0 and 65535 (got {args.port})")
    tool_runtime.record_workflows_root(WF_ROOT)
    proj = args.root.expanduser().resolve()
    if not proj.is_dir():
        print(f"[ERROR] Project directory not found: {proj}", file=sys.stderr)
        return 1

    port = args.port or tool_runtime.find_open_port("127.0.0.1", 8790)
    server = ThreadingHTTPServer(("127.0.0.1", port), create_project_hub_handler(proj))
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"AZUSTOCK Universal Project Hub ({proj.name}) running at {url}", flush=True)
    print("Close the browser tab or press Ctrl+C to stop.", flush=True)

    if not args.no_open and os.environ.get("AZUSTOCK_NO_BROWSER") != "1":
        state = tool_runtime.make_auto_close_state()
        server._auto_close_state = state
        tool_runtime.start_auto_close_watchdog(server, state, f"{proj.name} Hub")
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped Project Hub.")
    finally:
        hub_server.stop_all_hub_subprocs()
        _stop_workflows_hub()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
