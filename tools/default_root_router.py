#!/usr/bin/env python3
"""Default-root GET & utility tool POST router extracted from init_workflow.py."""
from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from tools import exif_inspector, repo_guard, text_inspector, tool_runtime, webp_converter

WF_ROOT = Path(__file__).resolve().parent.parent


def serve_default_root(
    handler,
    req_path: str,
    default_root: Path | None = None,
    *,
    root_dir: Path | None = None,
) -> bool:
    """Serve /api/*/default-root JSON payloads and utility GET endpoints for local tools."""
    fallback = root_dir if root_dir is not None else WF_ROOT
    base = str(default_root if default_root is not None else fallback)
    locked = default_root is not None
    if req_path == "/api/exif/default-root":
        handler._send_json({"ok": True, "target_dir": base, "locked": locked, "has_pil": exif_inspector.HAS_PIL})
        return True
    if req_path == "/api/text-inspector/default-root":
        handler._send_json({"ok": True, "target_dir": base, "locked": locked})
        return True
    if req_path == "/api/lib/default-root":
        handler._send_json({"ok": True, "target_dir": base, "locked": locked})
        return True
    if req_path in (
        "/api/svg-studio/default-root",
        "/api/seo/default-root",
        "/api/dep-auditor/default-root",
        "/api/launcher/default-root",
        "/api/link-checker/default-root",
        "/api/git-wb/default-root",
        "/api/release-bundle/default-root",
        "/api/docs/default-root",
    ):
        tool_runtime.send_json(handler, {"ok": True, "root": base, "locked": locked})
        return True
    if req_path == "/api/release-bundle/download":
        from tools import release_bundle as _rb

        qs = parse_qs(urlsplit(getattr(handler, "path", "") or "").query)
        return _rb.handle_release_bundle_get(handler, req_path, qs, default_root=Path(base))
    if req_path == "/api/repo-guard/default-root":
        handler._send_json({
            "ok": True,
            "target_dir": base,
            "locked": locked,
            "defaults": list(repo_guard.DEFAULT_FORBID_PATTERNS),
            "presets": list(repo_guard.PRESET_FORBID_PATTERNS),
            "default_max_file_mb": repo_guard.DEFAULT_MAX_FILE_MB,
        })
        return True
    if req_path == "/api/webp/default-root":
        handler._send_json({"ok": True, "target_dir": base, "locked": locked, "has_pil": webp_converter.HAS_PIL})
        return True
    if req_path == "/api/media-pipeline/default-root":
        from tools import media_pipeline as _mp

        handler._send_json({"ok": True, "default_root": base, "target_dir": base, "locked": locked, "has_pil": _mp.HAS_PILLOW})
        return True
    return False


def dispatch_utility_tool_post(
    handler,
    req_path: str,
    data: dict,
    *,
    default_root: Path | None = None,
    root_dir: Path | None = None,
) -> bool:
    """Dispatch POST requests for integrated utility tools."""
    fallback = root_dir if root_dir is not None else WF_ROOT
    payload = data
    if default_root is not None and not str(data.get("target_dir") or "").strip():
        payload = {**data, "target_dir": str(default_root)}
    for _prefix, _mod_name, _fn_name in (
        ("/api/svg-studio/", "tools.svg_studio", "handle_svg_studio_post"),
        ("/api/seo/", "tools.seo_inspector", "handle_seo_post"),
        ("/api/seo-studio/", "tools.seo_studio", "handle_seo_studio_post"),
        ("/api/dep-auditor/", "tools.dep_auditor", "handle_dep_auditor_post"),
        ("/api/launcher/", "tools.launcher_builder", "handle_launcher_post"),
        ("/api/link-checker/", "tools.link_checker", "handle_link_checker_post"),
        ("/api/git-wb/", "tools.git_workbench", "handle_git_workbench_post"),
        ("/api/release-bundle/", "tools.release_bundle", "handle_release_bundle_post"),
        ("/api/docs/", "tools.repo_docs_studio", "handle_repo_docs_post"),
    ):
        if req_path.startswith(_prefix):
            try:
                _fn = getattr(__import__(_mod_name, fromlist=[_fn_name]), _fn_name)
                if _fn(handler, req_path, payload, default_root=default_root):
                    return True
            except Exception as exc:
                tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return True
    for _prefix, _handler in (
        ("/api/exif/", exif_inspector.handle_exif_post),
        ("/api/text-inspector/", text_inspector.handle_text_post),
        ("/api/repo-guard/", repo_guard.handle_guard_post),
        ("/api/webp/", webp_converter.handle_webp_post),
    ):
        if req_path.startswith(_prefix):
            try:
                res = _handler(req_path, payload)
            except Exception as exc:
                handler._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return True
            if res is not None:
                handler._send_json(res)
                return True
    if req_path.startswith("/api/media-pipeline/"):
        from tools import media_pipeline as _mp

        mp_res = _mp.handle_media_pipeline_post(req_path, payload, default_root=default_root or fallback)
        if mp_res is not None:
            tool_runtime.send_json(handler, mp_res[1], status=mp_res[0])
            return True
    return False
