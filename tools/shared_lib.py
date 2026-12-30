"""Shared Library catalog, distribution, bridge generator, and cross-repo updater for AZUSTOCK/azu-workflows.

Unified consumption modes:
  - bridge: dynamic isolated loading from local azu-workflows (via azu_bridge.py)
  - vendor: direct single-file / pack copy with deterministic manifest.json (supports path_map)
  - hybrid: dynamic bridge first with vendored offline fallback copies
"""
from __future__ import annotations

import argparse
import ast
from datetime import datetime
import difflib
import hashlib
from http import HTTPStatus
import io
import json
from pathlib import Path
import re
import shutil
import sys
import zipfile

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import atomic_io as _atomic_io  # noqa: E402
except ImportError:
    from tools import atomic_io as _atomic_io  # type: ignore[no-redef] # noqa: E402

try:
    import tool_runtime  # noqa: E402
except ImportError:
    from tools import tool_runtime  # type: ignore[no-redef] # noqa: E402

try:
    import diff_utils as _diff_utils  # noqa: E402
except ImportError:
    try:
        from tools import diff_utils as _diff_utils  # type: ignore[no-redef] # noqa: E402
    except ImportError:
        _diff_utils = None  # type: ignore[assignment]

try:
    import hub_server as _hub_server  # noqa: E402
except ImportError:
    try:
        from tools import hub_server as _hub_server  # type: ignore[no-redef] # noqa: E402
    except ImportError:
        _hub_server = None  # type: ignore[assignment]

HTML_PATH = TOOLS_DIR / "shared_lib.html"
BACKUP_PREFIX = "shared_lib_"
DEFAULT_VENDOR_DIR = "tools/_azu_base"
ALT_MANIFEST_REL = "tools/.azu_lib_manifest.json"
DEFAULT_BRIDGE_REL = "tools/common/azu_bridge.py"
KNOWN_BRIDGE_PATHS = ("tools/common/version_bridge.py", DEFAULT_BRIDGE_REL, "tools/azu_bridge.py")
VALID_MODES = ("bridge", "vendor", "hybrid")

BASE_ASSET_FILES: tuple[str, ...] = (
    "atomic_io.py",
    "tool_runtime.py",
    "diff_utils.py",
    "json_utils.py",
    "backup_store.py",
    "base_ui.css",
    "shared_ui.js",
    "shared_ui_widgets.js",
    "shared_ui_layout.js",
    "shared_ui_modals.js",
    "diff_ui.js",
    "svgs.json",
    "i18n_packs.json",
)

OPTIONAL_PACKS: dict[str, tuple[str, ...]] = {
    "build_cache": ("build_cache.py",),
    "markdown_code": ("markdown_code.py",),
    "path_utils": ("path_utils.py",),
    "azu_bridge": ("azu_bridge_template.py",),
    "frontend_bundle": ("bundle_frontend.py",),
    "markdown_ui": ("markdown.js",),
    "i18n_studio": ("i18n_studio.py", "i18n_studio.html"),
    "exif_inspector": ("exif_inspector.py", "exif_inspector.html"),
    "text_inspector": ("text_inspector.py", "text_inspector.html"),
    "image_tool": ("image_tool.py", "image_tool.html", "image_tool_assets/image_tool.css", "image_tool_assets/image_tool.js"),
    "webp_converter": ("webp_converter.py", "webp_converter.html"),
    "repo_guard": ("repo_guard.py", "repo_guard.html"),
    "site_preview": ("site_preview.py", "site_preview_shell.html"),
}


def _mod(
    mid: str,
    name: str,
    category: str,
    files: tuple[str, ...],
    pack: str,
    summary: str,
    bridge_example: str,
    *,
    deps: tuple[str, ...] = (),
    optional_pip: tuple[str, ...] = (),
) -> dict:
    return {
        "id": mid,
        "name": name,
        "category": category,
        "files": files,
        "deps": deps,
        "optional_pip": optional_pip,
        "pack": pack,
        "summary": summary,
        "bridge_example": bridge_example,
    }


SHARED_CATALOG: tuple[dict, ...] = (
    _mod(
        "atomic_io", "Atomic File I/O", "python_core", ("atomic_io.py",), "core",
        "Zero-dependency atomic file writes (bytes, UTF-8 text, JSON) with change check and mode preservation.",
        "aio = load_azu_module('atomic_io', repo_root=ROOT)\naio.atomic_write_json('config.json', data)",
    ),
    _mod(
        "json_utils", "Strict JSON Utils", "python_core", ("json_utils.py",), "core",
        "Strict RFC 8259 JSON parser (rejects NaN/Infinity), pretty formatting, and atomic writes; standalone-safe.",
        "ju = load_azu_module('json_utils', repo_root=ROOT)\ndata = ju.read_strict_json('detail.json', dict)",
        deps=("atomic_io",),
    ),
    _mod(
        "build_cache", "Build Cache & PID Lock", "build", ("build_cache.py",), "build_cache",
        "Cross-platform PID file lock with stale recovery, SHA-256 build signatures, optional disk hash cache, and atomic writes.",
        "bc = load_azu_module('build_cache', repo_root=ROOT)\nwith bc.file_lock('.cache/build.lock'):\n    digest = bc.file_hash('main.js')",
        deps=("atomic_io",),
    ),
    _mod(
        "markdown_code", "Markdown Code Scanner", "text", ("markdown_code.py",), "markdown_code",
        "Pure-stdlib Markdown code-fence and inline-code scanner, masker, and outside-code text transformer.",
        "mc = load_azu_module('markdown_code', repo_root=ROOT)\nmasked = mc.mask_markdown_code(md_text)",
    ),
    _mod(
        "path_utils", "Path & Folder Lookup Utils", "python_core", ("path_utils.py",), "path_utils",
        "Reusable scan-skip directories, date regexes, _ori marker check, numeric folder prefix parser, and NFKC lookup aliases.",
        "pu = load_azu_module('path_utils', repo_root=ROOT)\norder, slug = pu.parse_folder_meta('01_demo')",
    ),
    _mod(
        "azu_bridge", "Dynamic Bridge Template", "python_core", ("azu_bridge_template.py",), "azu_bridge",
        "Drop-in dynamic bridge (AZU_WORKFLOWS_DIR -> ~/.azu_workflows_path -> sibling folders) with caching and compatibility aliases.",
        "from azu_bridge import load_azu_module\nmod = load_azu_module('markdown_code', repo_root=ROOT)",
    ),
    _mod(
        "backup_store", "Backup Snapshot Store", "python_core", ("backup_store.py",), "core",
        "Generic rotating file backup and restore snapshot store.",
        "bs = load_azu_module('backup_store', repo_root=ROOT)\nstore = bs.BackupStore('.azu-backups', 'cfg', max_backups=10)",
    ),
    _mod(
        "diff_utils", "Unified Diff Engine", "text", ("diff_utils.py",), "core",
        "Multi-file comparison and unified diff report builder for save previews and sync pipelines.",
        "du = load_azu_module('diff_utils', repo_root=ROOT)\nreport = du.diff_file_map(target_dir, expected_files)",
    ),
    _mod(
        "frontend_bundle", "Frontend JS Bundler", "build", ("bundle_frontend.py",), "frontend_bundle",
        "Deterministic multi-file dev (src/js/*.js) to single-file release JS bundler.",
        "bf = load_azu_module('bundle_frontend', repo_root=ROOT)\ntext = bf.assemble_js(ROOT)",
    ),
    _mod(
        "tool_runtime", "Local Web Tool Runtime", "web_runtime", ("tool_runtime.py",), "core",
        "Local HTTP tool server, foreground/background auto-close heartbeat, Recycle Bin helper, Git version resolver, and shared UI injector.",
        "rt = load_azu_module('tool_runtime', repo_root=ROOT)\nrt.send_to_recycle_bin([target_path])",
        deps=("atomic_io",),
    ),
    _mod(
        "web_ui_kit", "Shared Web UI Kit", "frontend_js",
        ("base_ui.css", "shared_ui.js", "shared_ui_widgets.js", "shared_ui_layout.js", "shared_ui_modals.js", "svgs.json", "i18n_packs.json"), "core",
        "Unified stylesheet, theme sync, toast, fetch, table sorting, dropdowns, shortcut save guard, and trilingual i18n engine.",
        "// Auto-injected by tool_runtime.inject_shared_ui(), or include shared_ui.js directly",
    ),
    _mod(
        "diff_ui", "Interactive Diff Modal (JS)", "frontend_js", ("diff_ui.js",), "core",
        "In-browser pre-save diff preview, per-file review modal, and history viewer.",
        "window.AzuDiffUI.openReviewModal({ title: 'Sync Preview', items })",
    ),
    _mod(
        "markdown_ui", "Lightweight Markdown Renderer (JS)", "frontend_js", ("markdown.js",), "markdown_ui",
        "Zero-dependency guide Markdown-to-HTML renderer (XSS-safe, no double escaping, delegates to global.azuEsc).",
        "const { html } = window.azuRenderMarkdown(mdText, { enableGuideLinks: true });",
    ),
    _mod(
        "repo_guard", "Repository Guard", "utility_tool", ("repo_guard.py", "repo_guard.html"), "repo_guard",
        "Scan tracked backups, .env/suspected secrets, forbidden filenames (including _ori), and oversized files.",
        "rg = load_azu_module('repo_guard', repo_root=ROOT)\nres = rg.scan_repository(ROOT)",
        deps=("tool_runtime",),
    ),
    _mod(
        "text_inspector", "Text & Encoding Inspector", "utility_tool",
        ("text_inspector.py", "text_inspector.html"), "text_inspector",
        "Detect NUL bytes, mixed UTF-16, U+FFFD mojibake, BOM, and unclosed Markdown code fences.",
        "run_azu_tool(ROOT, 'text_inspector', default_root=ROOT)",
        deps=("tool_runtime",),
    ),
    _mod(
        "exif_inspector", "EXIF & Copyright Inspector", "utility_tool",
        ("exif_inspector.py", "exif_inspector.html"), "exif_inspector",
        "Read and strip EXIF/XMP/GPS/copyright metadata across image formats with optional copyright preservation.",
        "ei = load_azu_module('exif_inspector', repo_root=ROOT)\nmeta = ei.read_image_metadata('photo.webp')",
        deps=("tool_runtime",), optional_pip=("Pillow",),
    ),
    _mod(
        "webp_converter", "WebP Batch Converter", "utility_tool",
        ("webp_converter.py", "webp_converter.html"), "webp_converter",
        "Multi-core parallel WebP conversion with _ori original protection and copyright EXIF embedding.",
        "wc = load_azu_module('webp_converter', repo_root=ROOT)\nwc.convert_single_image('a.png', quality=90)",
        deps=("tool_runtime",), optional_pip=("Pillow",),
    ),
    _mod(
        "image_tool", "Image Crop & Resize", "utility_tool",
        ("image_tool.py", "image_tool.html", "image_tool_assets/image_tool.css", "image_tool_assets/image_tool.js"), "image_tool",
        "Offline in-browser image cropping, proportional resizing, and multi-format export tool.",
        "run_azu_tool(ROOT, 'image_tool')",
        deps=("tool_runtime",),
    ),
    _mod(
        "site_preview", "Site Live Preview", "utility_tool",
        ("site_preview.py", "site_preview_shell.html"), "site_preview",
        "Local no-cache static site preview server with responsive device frames, PWA banner simulation, and raw 404 testing.",
        "python site_preview.py --dir . --port 8786",
    ),
)

CATALOG_BY_ID: dict[str, dict] = {item["id"]: item for item in SHARED_CATALOG}

CATEGORIES: tuple[dict[str, str], ...] = (
    {"id": "all", "label": "All"},
    {"id": "python_core", "label": "Python Core"},
    {"id": "build", "label": "Build & Cache"},
    {"id": "text", "label": "Text & Markdown"},
    {"id": "web_runtime", "label": "Web Runtime"},
    {"id": "frontend_js", "label": "Frontend JS/CSS"},
    {"id": "utility_tool", "label": "Utility Tools"},
)

_VER_DIR_RE = re.compile(r"^[A-Za-z]?(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?$")


def sha256_short(text: str) -> str:
    """Return deterministic 12-hex SHA-256 digest of LF-normalized UTF-8 text."""
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def _normalize_rel(rel: str) -> str:
    s = str(rel or "").replace("\\", "/").strip()
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def _safe_target_file(target: Path, rel: str) -> Path:
    norm = _normalize_rel(rel)
    if not norm or norm.startswith("/") or ".." in Path(norm).parts:
        raise ValueError(f"Unsafe relative path: {rel}")
    dest = (target / norm).resolve()
    dest.relative_to(target.resolve())
    return dest


def _fallback_diff_file_map(target: Path, expected: dict[str, str]) -> dict:
    """Stdlib unified-diff fallback matching diff_utils.diff_file_map() & diff_ui.js status contract."""
    files: list[dict] = []
    changed_files: list[str] = []
    added_total = 0
    removed_total = 0
    for rel in sorted(expected):
        after_norm = expected[rel].replace("\r\n", "\n")
        disk_p = target / rel
        if disk_p.is_file():
            before_text = disk_p.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n")
            if before_text == after_norm:
                files.append({
                    "rel_path": rel,
                    "path": rel,
                    "status": "unchanged",
                    "added": 0,
                    "removed": 0,
                    "diff": "",
                })
                continue
            status = "modified"
        else:
            before_text = ""
            status = "new"
        udiff = [
            ln if ln.endswith("\n") else (ln + "\n")
            for ln in difflib.unified_diff(
                before_text.splitlines(keepends=True),
                after_norm.splitlines(keepends=True),
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
                n=3,
            )
        ]
        added = sum(1 for ln in udiff if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in udiff if ln.startswith("-") and not ln.startswith("---"))
        added_total += added
        removed_total += removed
        changed_files.append(rel)
        files.append({
            "rel_path": rel,
            "path": rel,
            "status": status,
            "added": added,
            "removed": removed,
            "diff": "".join(udiff),
        })
    return {
        "has_changes": bool(changed_files),
        "changed_count": len(changed_files),
        "changed_files": changed_files,
        "added_total": added_total,
        "removed_total": removed_total,
        "files": files,
    }


def diff_file_map(target: Path, expected: dict[str, str]) -> dict:
    if _diff_utils is not None and hasattr(_diff_utils, "diff_file_map"):
        return _diff_utils.diff_file_map(target, expected)
    return _fallback_diff_file_map(target, expected)


def _read_fallback_version(root: Path) -> str:
    """Resolve version from tools/tool_versions.json or logs/ when git metadata is unavailable."""
    snap = root / "tools" / "tool_versions.json"
    if snap.is_file():
        try:
            data = json.loads(snap.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                base_item = (data.get("items") or {}).get("azu_base") or {}
                ver = str(base_item.get("version") or data.get("site_version") or data.get("latest_tag") or "").strip()
                if ver:
                    return ver
        except (OSError, ValueError):
            pass
    logs_dir = root / "logs"
    if logs_dir.is_dir():
        best_key: tuple[int, int, int, int] = (-1, -1, -1, -1)
        best_name = ""
        for p in logs_dir.rglob("update.md"):
            name = p.parent.name
            m = _VER_DIR_RE.match(name)
            if not m:
                continue
            key = (int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0))
            if key > best_key:
                best_key = key
                best_name = name
        if best_name:
            return best_name
    return "0.0.0"


def get_latest_library_version(wf_root: Path = WF_ROOT) -> str:
    """Resolve current version label of shared library assets in azu-workflows."""
    root = Path(wf_root).resolve()
    try:
        vinfo = tool_runtime.resolve_repo_versions(
            root,
            {"base": [f"tools/{f}" for f in BASE_ASSET_FILES]},
        )
        ver = str((vinfo.get("targets") or {}).get("base", {}).get("version") or vinfo.get("site_version") or "").strip()
        if ver and ver != "0.0.0":
            return ver
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return _read_fallback_version(root)


def has_dynamic_bridge(target_dir: Path | str, wf_root: Path = WF_ROOT) -> bool:
    """Return True if target_dir is azu-workflows itself or contains a known bridge file."""
    tp = Path(target_dir).expanduser().resolve()
    if tp == Path(wf_root).expanduser().resolve():
        return True
    return any((tp / rel).is_file() for rel in KNOWN_BRIDGE_PATHS)


def read_project_manifest(target_dir: Path | str) -> tuple[dict, str]:
    """Read project's shared library manifest and return (dict, relative_path_or_empty)."""
    tp = Path(target_dir).expanduser().resolve()
    for rel in (".azuworkflows/.azu_lib_manifest.json", ALT_MANIFEST_REL, ".azuworkflows/_azu_base/manifest.json", f"{DEFAULT_VENDOR_DIR}/manifest.json"):
        cand = tp / rel
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    return data, rel
            except (OSError, ValueError):
                return {}, ""
    return {}, ""


def _resolve_module_ids(ids: list[str] | tuple[str, ...], *, include_deps: bool = True) -> list[str]:
    """Expand requested module/pack IDs into a deterministic topologically ordered module list."""
    ordered: list[str] = []
    visiting: set[str] = set()

    def _visit(mid: str) -> None:
        if mid in ordered or mid in visiting:
            return
        entry = CATALOG_BY_ID.get(mid)
        if entry is None:
            return
        visiting.add(mid)
        if include_deps:
            for dep in entry["deps"]:
                _visit(dep)
        visiting.discard(mid)
        ordered.append(mid)

    for raw in ids:
        key = str(raw or "").strip()
        if not key:
            continue
        if key in CATALOG_BY_ID:
            _visit(key)
        else:
            for it in SHARED_CATALOG:
                if it["pack"] == key:
                    _visit(it["id"])
    return ordered


def _extract_python_symbols(src: str) -> list[dict[str, str]]:
    """Extract top-level public function/class signatures from Python source via AST."""
    symbols: list[dict[str, str]] = []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return symbols
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            args = [a.arg for a in node.args.args]
            if node.args.vararg:
                args.append(f"*{node.args.vararg.arg}")
            args.extend(f"{a.arg}=..." for a in node.args.kwonlyargs)
            if node.args.kwarg:
                args.append(f"**{node.args.kwarg.arg}")
            doc = (ast.get_docstring(node) or "").splitlines()[0][:100] if ast.get_docstring(node) else ""
            symbols.append({"kind": "func", "name": node.name, "signature": f"{node.name}({', '.join(args)})", "doc": doc})
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            doc = (ast.get_docstring(node) or "").splitlines()[0][:100] if ast.get_docstring(node) else ""
            symbols.append({"kind": "class", "name": node.name, "signature": f"class {node.name}", "doc": doc})
    return symbols


def _extract_js_symbols(src: str) -> list[dict[str, str]]:
    """Extract window.* / global.* exports from JS source."""
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for m in re.finditer(r"(?:window|global)\.(azu[A-Za-z0-9_]*|Azu[A-Za-z0-9_]*)\s*=", src):
        name = m.group(1)
        if name not in seen:
            seen.add(name)
            out.append({"kind": "export", "name": name, "signature": f"window.{name}", "doc": ""})
    return out


def list_catalog(wf_root: Path = WF_ROOT, *, include_symbols: bool = True) -> dict:
    """Build catalog metadata payload describing every available shared module."""
    root = Path(wf_root).resolve()
    tools_dir = root / "tools"
    items: list[dict] = []
    for entry in SHARED_CATALOG:
        file_infos: list[dict] = []
        symbols: list[dict] = []
        all_present = True
        total_bytes = 0
        for fname in entry["files"]:
            fp = tools_dir / fname
            if not fp.is_file():
                all_present = False
                file_infos.append({"name": fname, "exists": False, "size": 0, "lines": 0, "sha256": ""})
                continue
            raw = fp.read_text(encoding="utf-8", errors="ignore")
            sz = fp.stat().st_size
            total_bytes += sz
            file_infos.append({
                "name": fname,
                "exists": True,
                "size": sz,
                "lines": len(raw.splitlines()),
                "sha256": sha256_short(raw),
            })
            if include_symbols:
                if fname.endswith(".py"):
                    symbols.extend(_extract_python_symbols(raw))
                elif fname.endswith(".js"):
                    symbols.extend(_extract_js_symbols(raw))
        items.append({
            "id": entry["id"],
            "name": entry["name"],
            "category": entry["category"],
            "pack": entry["pack"],
            "files": file_infos,
            "file_names": list(entry["files"]),
            "deps": list(entry["deps"]),
            "optional_pip": list(entry["optional_pip"]),
            "summary": entry["summary"],
            "bridge_example": entry["bridge_example"],
            "available": all_present,
            "partial": any(f["exists"] for f in file_infos) and not all_present,
            "total_bytes": total_bytes,
            "symbols": symbols[:40],
        })
    return {
        "ok": True,
        "version": get_latest_library_version(root),
        "workflows_root": str(root),
        "categories": list(CATEGORIES),
        "items": items,
    }


def _load_guide_i18n(lang: str, wf_root: Path = WF_ROOT) -> dict[str, str]:
    """Load localized UI/module strings from tools/i18n_packs.json for auto-generated guide Markdown."""
    norm = str(lang or "").strip().lower()
    idx = 0 if norm.startswith("zh") else (2 if norm.startswith("ja") else -1)
    if idx < 0:
        return {}
    packs_file = Path(wf_root).resolve() / "tools" / "i18n_packs.json"
    if not packs_file.is_file():
        return {}
    try:
        data = json.loads(packs_file.read_text(encoding="utf-8"))
        rows = data.get("shared_lib_messages", [])
        out: dict[str, str] = {}
        for row in rows:
            if isinstance(row, list) and len(row) > max(1, idx) and row[1] and row[idx]:
                out[str(row[1])] = str(row[idx])
        return out
    except (OSError, ValueError):
        return {}


def _demote_guide_headings(md_text: str) -> str:
    """Strip top H1 and demote remaining Markdown headings so embedded tool guides stay under H4+."""
    out: list[str] = []
    in_fence = False
    for line in md_text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence:
            if line.startswith("# "):
                continue
            if line.startswith("## "):
                out.append("#### " + line[3:])
                continue
            if line.startswith("### "):
                out.append("##### " + line[4:])
                continue
        out.append(line)
    return "\n".join(out).strip()


def append_catalog_reference_markdown(base_md: str, *, lang: str = "en", wf_root: Path = WF_ROOT) -> str:
    """Append an auto-generated, localized per-module reference section to the Shared Library guide."""
    root = Path(wf_root).resolve()
    tr = _load_guide_i18n(lang, root)

    def _t(key: str) -> str:
        return str(tr.get(key) or key)

    cat = list_catalog(root)
    items = cat.get("items") or []
    cat_labels = {str(c.get("id") or ""): str(c.get("label") or "") for c in (cat.get("categories") or [])}
    guides_dir = root / "tools" / "guides"
    lines = [
        base_md.rstrip(),
        "",
        f"## {_t('Module Reference')}",
        "",
    ]
    for it in items:
        mid = str(it.get("id") or "")
        name = str(it.get("name") or mid)
        summary = _t(str(it.get("summary") or ""))
        cat_id = str(it.get("category") or "")
        cat_label = _t(cat_labels.get(cat_id) or cat_id)
        pack = str(it.get("pack") or "")
        files = it.get("files") or []
        file_desc = ", ".join(
            f"`{f['name']}` ({f['lines']}L)" if f.get("exists") else f"`{f['name']}`"
            for f in files
        )
        deps = it.get("deps") or []
        pip_pkgs = it.get("optional_pip") or []
        lines.append(f"### {name} ({mid})")
        lines.append("")
        if summary:
            lines.append(summary)
            lines.append("")
        lines.append(f"- **{_t('Category')}**: {cat_label} | **{_t('Pack')}**: `{pack}`")
        if file_desc:
            lines.append(f"- **{_t('Files')}**: {file_desc}")
        if deps:
            dep_str = ", ".join(f"`{d}`" for d in deps)
            lines.append(f"- **{_t('Dependencies')}**: {dep_str}")
        if pip_pkgs:
            pip_str = ", ".join(f"`{p}`" for p in pip_pkgs)
            lines.append(f"- **{_t('Optional Packages')}**: {pip_str}")
        symbols = it.get("symbols") or []
        if symbols:
            lines.append("")
            lines.append(f"#### {_t('Exported API')}")
            lines.append("")
            for sym in symbols:
                sig = str(sym.get("signature") or sym.get("name") or "")
                doc = str(sym.get("doc") or "").strip()
                if doc:
                    lines.append(f"- `{sig}` — {doc}")
                else:
                    lines.append(f"- `{sig}`")
        snippet = render_bridge_snippet([mid]).rstrip()
        if snippet:
            lines.append("")
            lines.append(f"#### {_t('Bridge Usage Example')}")
            lines.append("")
            lines.append("```python")
            lines.append(snippet)
            lines.append("```")
        tool_guide = guides_dir / f"{mid}.md"
        if tool_guide.is_file():
            eff_tg = tool_runtime.resolve_localized_guide(tool_guide, lang) or tool_guide
            if eff_tg.is_file():
                embedded = _demote_guide_headings(eff_tg.read_text(encoding="utf-8", errors="replace"))
                if embedded:
                    lines.append("")
                    lines.append(f"#### {_t('Standalone Tool Guide')}")
                    lines.append("")
                    lines.append(embedded)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_bridge_snippet(module_ids: list[str] | tuple[str, ...]) -> str:
    """Render ready-to-copy Python snippet demonstrating dynamic bridge calls for selected modules."""
    resolved = _resolve_module_ids(module_ids, include_deps=False) or ["json_utils"]
    lines = [
        "from pathlib import Path",
        "from tools.common.azu_bridge import load_azu_module, run_azu_tool",
        "",
        "ROOT = Path(__file__).resolve().parents[1]",
        "",
    ]
    for mid in resolved:
        entry = CATALOG_BY_ID.get(mid)
        if entry:
            lines.extend([f"# {entry['name']} ({mid})", entry["bridge_example"], ""])
    return "\n".join(lines).rstrip() + "\n"


def build_download_payload(
    ids: list[str] | tuple[str, ...],
    *,
    fmt: str = "zip",
    include_deps: bool = True,
    wf_root: Path = WF_ROOT,
) -> tuple[bytes, str, str]:
    """Build downloadable bytes for format='file' | 'zip' | 'bridge'. Returns (bytes, content_type, filename)."""
    root = Path(wf_root).resolve()
    tools_dir = root / "tools"
    clean_fmt = str(fmt or "zip").strip().lower()
    ver = get_latest_library_version(root)

    if clean_fmt == "bridge":
        tpl = tools_dir / "azu_bridge_template.py"
        if not tpl.is_file():
            raise FileNotFoundError("Missing tools/azu_bridge_template.py")
        body = tpl.read_text(encoding="utf-8")
        if ids:
            snippet_comment = "\n".join(f"#   {ln}" if ln else "#" for ln in render_bridge_snippet(ids).splitlines())
            body = body.rstrip() + f"\n\n# --- Selected modules ({ver}) usage example ---\n{snippet_comment}\n"
        return body.encode("utf-8"), "text/x-python; charset=utf-8", "azu_bridge.py"

    resolved_ids = _resolve_module_ids(ids, include_deps=include_deps)
    if not resolved_ids:
        raise ValueError("Please select at least one valid shared module.")

    file_names: list[str] = []
    for mid in resolved_ids:
        for fn in CATALOG_BY_ID[mid]["files"]:
            if fn not in file_names and (tools_dir / fn).is_file():
                file_names.append(fn)
    if not file_names:
        raise FileNotFoundError("Selected module files are not present in this package.")

    if clean_fmt == "file":
        first = file_names[0]
        ext_types = {
            ".py": "text/x-python; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".html": "text/html; charset=utf-8",
        }
        ctype = ext_types.get(Path(first).suffix.lower(), "application/octet-stream")
        out_name = "azu_bridge.py" if first == "azu_bridge_template.py" else first
        return (tools_dir / first).read_bytes(), ctype, out_name

    buf = io.BytesIO()
    hashes: dict[str, str] = {}
    packs: list[str] = []
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for mid in resolved_ids:
            pk = CATALOG_BY_ID[mid]["pack"]
            if pk not in packs:
                packs.append(pk)
        for fn in file_names:
            text = (tools_dir / fn).read_text(encoding="utf-8")
            zf.writestr(fn, text.encode("utf-8"))
            hashes[fn] = sha256_short(text)
        manifest = {
            "schema": 2,
            "source": "AZUSTOCK/azu-workflows",
            "mode": "vendor",
            "base_version": ver,
            "target_dir": DEFAULT_VENDOR_DIR,
            "bridge_path": "",
            "preserve_bridge": False,
            "modules": resolved_ids,
            "packs": packs,
            "path_map": {},
            "files": hashes,
        }
        zf.writestr("manifest.json", (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        readme = (
            f"# azu-workflows Shared Library ({ver})\n\n"
            f"Modules: {', '.join(resolved_ids)}\n\n"
            "## Quick usage\n"
            "Place these files into your project (default: `tools/_azu_base/`) "
            "and track updates with `Shared Library` in azu-workflows Hub.\n\n"
            "```python\n"
            f"{render_bridge_snippet(resolved_ids).rstrip()}\n"
            "```\n"
        )
        zf.writestr("README_USAGE.md", readme.encode("utf-8"))
    label = resolved_ids[0] if len(resolved_ids) == 1 else f"{len(resolved_ids)}-modules"
    return buf.getvalue(), "application/zip", f"azu-shared-{label}-{ver}.zip"


def build_base_files_for_packs(
    wf_root: Path = WF_ROOT,
    *,
    packs: list[str] | tuple[str, ...] | None = None,
) -> dict[str, str]:
    """Shared _azu_base schema-1 builder (used directly by tool_scaffolder.build_azu_base_files)."""
    root = Path(wf_root).resolve()
    src_tools = root / "tools"
    files: dict[str, str] = {
        f"{DEFAULT_VENDOR_DIR}/__init__.py": '"""Synced shared local tool base runtime (managed by azu-workflows)."""\n',
    }
    enabled_packs = ["core"]
    asset_list = list(BASE_ASSET_FILES)
    for pk in (packs or []):
        if pk in OPTIONAL_PACKS and pk not in enabled_packs:
            enabled_packs.append(pk)
            for extra_f in OPTIONAL_PACKS[pk]:
                if extra_f not in asset_list:
                    asset_list.append(extra_f)
    hashes: dict[str, str] = {}
    for fname in asset_list:
        src = src_tools / fname
        if src.is_file():
            content = src.read_text(encoding="utf-8")
            files[f"{DEFAULT_VENDOR_DIR}/{fname}"] = content
            hashes[fname] = sha256_short(content)
    manifest = {
        "schema": 1,
        "source": "AZUSTOCK/azu-workflows",
        "base_version": get_latest_library_version(root),
        "packs": enabled_packs,
        "files": hashes,
    }
    files[f"{DEFAULT_VENDOR_DIR}/manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return files


def build_project_expected_files(
    *,
    mode: str,
    modules: list[str] | tuple[str, ...] | None = None,
    packs: list[str] | tuple[str, ...] | None = None,
    vendor_dir: str = DEFAULT_VENDOR_DIR,
    bridge_path: str = DEFAULT_BRIDGE_REL,
    path_map: dict[str, str] | None = None,
    manifest_rel: str = "",
    include_deps: bool = True,
    preserve_bridge: bool = False,
    bridge_exists: bool = False,
    wf_root: Path = WF_ROOT,
) -> tuple[dict[str, str], dict]:
    """Compute target relative path -> text content map for bridge / vendor / hybrid mode."""
    clean_mode = str(mode or "vendor").strip().lower()
    if clean_mode not in VALID_MODES:
        raise ValueError(f"Unsupported mode: {mode} (valid: {', '.join(VALID_MODES)})")

    root = Path(wf_root).resolve()
    src_tools = root / "tools"
    norm_vdir = _normalize_rel(vendor_dir or DEFAULT_VENDOR_DIR).rstrip("/")
    norm_bridge = _normalize_rel(bridge_path or DEFAULT_BRIDGE_REL)
    clean_map: dict[str, str] = {}
    for k, v in (path_map or {}).items():
        fk = Path(str(k)).name
        fv = _normalize_rel(str(v))
        if fk and fv:
            clean_map[fk] = fv

    req_ids: list[str] = list(modules) if modules is not None else (list(packs) if packs is not None else ["core"])
    resolved_mods = _resolve_module_ids(req_ids, include_deps=include_deps)
    enabled_packs: list[str] = []
    for mid in resolved_mods:
        pk = CATALOG_BY_ID[mid]["pack"]
        if pk not in enabled_packs:
            enabled_packs.append(pk)

    expected: dict[str, str] = {}
    hashes: dict[str, str] = {}
    file_to_dest: dict[str, str] = {}
    skip_bridge = bool(preserve_bridge and bridge_exists)

    if clean_mode in ("bridge", "hybrid") and not skip_bridge:
        tpl = src_tools / "azu_bridge_template.py"
        if tpl.is_file():
            btxt = tpl.read_text(encoding="utf-8")
            expected[norm_bridge] = btxt
            hashes[Path(norm_bridge).name] = sha256_short(btxt)
            file_to_dest[Path(norm_bridge).name] = norm_bridge

    if clean_mode in ("vendor", "hybrid"):
        if norm_vdir == DEFAULT_VENDOR_DIR and not clean_map:
            expected[f"{norm_vdir}/__init__.py"] = (
                '"""Synced shared local tool base runtime (managed by azu-workflows)."""\n'
            )
        for mid in resolved_mods:
            if mid == "azu_bridge":
                continue
            for fname in CATALOG_BY_ID[mid]["files"]:
                src = src_tools / fname
                if not src.is_file():
                    continue
                dest_rel = clean_map.get(fname, f"{norm_vdir}/{fname}")
                txt = src.read_text(encoding="utf-8")
                expected[dest_rel] = txt
                hashes[fname] = sha256_short(txt)
                file_to_dest[fname] = dest_rel

    if manifest_rel:
        eff_manifest_rel = _normalize_rel(manifest_rel)
    elif clean_mode == "bridge" or clean_map or norm_vdir != DEFAULT_VENDOR_DIR:
        eff_manifest_rel = ALT_MANIFEST_REL
    else:
        eff_manifest_rel = f"{norm_vdir}/manifest.json"

    manifest = {
        "schema": 2,
        "source": "AZUSTOCK/azu-workflows",
        "mode": clean_mode,
        "base_version": get_latest_library_version(root),
        "target_dir": norm_vdir,
        "bridge_path": norm_bridge if clean_mode in ("bridge", "hybrid") else "",
        "preserve_bridge": bool(preserve_bridge),
        "modules": resolved_mods,
        "packs": enabled_packs,
        "path_map": clean_map,
        "files": hashes,
    }
    expected[eff_manifest_rel] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return expected, {"manifest": manifest, "manifest_rel": eff_manifest_rel, "file_to_dest": file_to_dest}


def backup_files(target: Path, rel_paths: list[str], *, prefix: str = BACKUP_PREFIX, keep: int = 5) -> str | None:
    """Backup existing files into <target>/.azu-backups/<prefix><ts>/ and prune older snapshots."""
    existing = [rel for rel in rel_paths if (target / rel).is_file()]
    if not existing:
        return None
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
    backup_rel = f".azu-backups/{prefix}{ts}"
    backup_root = target / backup_rel
    for rel in existing:
        src = _safe_target_file(target, rel)
        dst = backup_root / _normalize_rel(rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    try:
        tool_runtime.ensure_gitignore_entries(target, [".azu-backups/"])
    except OSError:
        pass
    tool_runtime.prune_old_backups(
        target / ".azu-backups",
        rf"^{re.escape(prefix)}\d{{8}}_\d{{6}}.*$",
        keep=keep,
    )
    return backup_rel


def _detect_bridge_rel(target: Path) -> str:
    for cand in KNOWN_BRIDGE_PATHS:
        if (target / cand).is_file():
            return cand
    return DEFAULT_BRIDGE_REL


def _infer_project_config(target: Path, wf_root: Path) -> dict:
    manifest, manifest_rel = read_project_manifest(target)
    has_base_dir = (target / ".azuworkflows" / "_azu_base").is_dir() or (target / DEFAULT_VENDOR_DIR).is_dir()
    bridge_detected = has_dynamic_bridge(target, wf_root)
    if manifest:
        mode = str(manifest.get("mode") or ("vendor" if has_base_dir else ("bridge" if bridge_detected else "vendor")))
        if mode not in VALID_MODES:
            mode = "vendor"
        vdir = str(manifest.get("target_dir") or DEFAULT_VENDOR_DIR)
        bpath = str(manifest.get("bridge_path") or "") or _detect_bridge_rel(target)
        mods = manifest.get("modules") if isinstance(manifest.get("modules"), list) else None
        packs = manifest.get("packs") if isinstance(manifest.get("packs"), list) else ["core"]
        pmap = manifest.get("path_map") if isinstance(manifest.get("path_map"), dict) else {}
        preserve_bridge = bool(manifest.get("preserve_bridge", False))
    else:
        mode = "vendor" if has_base_dir else ("bridge" if bridge_detected else "none")
        vdir = DEFAULT_VENDOR_DIR
        bpath = _detect_bridge_rel(target)
        mods = None
        packs = ["core"]
        pmap = {}
        preserve_bridge = bpath == "tools/common/version_bridge.py"
    return {
        "manifest": manifest,
        "manifest_rel": manifest_rel,
        "mode": mode,
        "target_dir": vdir,
        "bridge_path": bpath,
        "modules": mods,
        "packs": packs,
        "path_map": pmap,
        "has_azu_base": has_base_dir,
        "has_dynamic_bridge": bridge_detected,
        "preserve_bridge": preserve_bridge,
    }


def _annotate_local_mods(target: Path, report: dict, expected: dict[str, str], manifest: dict, manifest_rel: str) -> list[str]:
    recorded = manifest.get("files") if isinstance(manifest.get("files"), dict) else {}
    locally_modified: list[str] = []
    for fobj in (report.get("files") or []):
        rel = str(fobj.get("rel_path") or fobj.get("path") or "")
        fname = Path(rel).name
        disk_p = target / rel
        is_mod = False
        if rel != manifest_rel and disk_p.is_file() and fname in recorded:
            try:
                if sha256_short(disk_p.read_text(encoding="utf-8", errors="ignore")) != recorded[fname]:
                    is_mod = True
                    locally_modified.append(rel)
            except OSError:
                pass
        fobj["locally_modified"] = is_mod
        if rel in expected:
            fobj["before_text"] = disk_p.read_text(encoding="utf-8", errors="ignore") if disk_p.is_file() else ""
            fobj["after_text"] = expected[rel]
    return locally_modified


def _prepare_project_plan(
    target_dir: Path | str,
    *,
    mode: str | None = None,
    modules: list[str] | None = None,
    packs: list[str] | None = None,
    vendor_dir: str | None = None,
    bridge_path: str | None = None,
    path_map: dict[str, str] | None = None,
    include_deps: bool = True,
    preserve_bridge: bool | None = None,
    wf_root: Path = WF_ROOT,
) -> tuple[Path, Path, dict, dict[str, str], dict]:
    """Single source of truth for resolving project config & computing expected file map."""
    target = Path(target_dir).expanduser().resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"Target project directory not found: {target}")
    root = Path(wf_root).resolve()
    cfg = _infer_project_config(target, root)
    eff_mode = mode if mode in VALID_MODES else (cfg["mode"] if cfg["mode"] in VALID_MODES else "vendor")
    eff_vdir = vendor_dir if vendor_dir is not None else cfg["target_dir"]
    eff_bpath = bridge_path if bridge_path is not None else cfg["bridge_path"]
    eff_map = path_map if path_map is not None else cfg["path_map"]
    eff_preserve = cfg["preserve_bridge"] if preserve_bridge is None else bool(preserve_bridge)
    eff_mods = modules if modules is not None else cfg["modules"]
    eff_packs = packs if packs is not None else cfg["packs"]
    keep_manifest_rel = cfg["manifest_rel"] if (path_map is None and vendor_dir is None) else ""
    if not keep_manifest_rel and (target / ".azuworkflows").is_dir() and (eff_mode == "bridge" or eff_map or eff_vdir != DEFAULT_VENDOR_DIR):
        keep_manifest_rel = ".azuworkflows/.azu_lib_manifest.json"
    expected, meta = build_project_expected_files(
        mode=eff_mode,
        modules=eff_mods,
        packs=eff_packs,
        vendor_dir=eff_vdir,
        bridge_path=eff_bpath,
        path_map=eff_map,
        manifest_rel=keep_manifest_rel,
        include_deps=include_deps,
        preserve_bridge=eff_preserve,
        bridge_exists=(target / _normalize_rel(eff_bpath)).is_file(),
        wf_root=root,
    )
    meta["mode"] = eff_mode
    meta["vendor_dir"] = eff_vdir
    meta["bridge_path"] = eff_bpath
    return target, root, cfg, expected, meta


def inspect_project(target_dir: Path | str, *, wf_root: Path = WF_ROOT) -> dict:
    """Inspect a project's Shared Library status, mode, installed modules, and backups."""
    target = Path(target_dir).expanduser().resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"Target project directory not found: {target}")
    root = Path(wf_root).resolve()
    latest_ver = get_latest_library_version(root)
    cfg = _infer_project_config(target, root)
    manifest = cfg["manifest"]
    changed_count = 0
    locally_modified: list[str] = []
    outdated = False
    if cfg["mode"] in ("vendor", "hybrid"):
        _t, _r, _c, expected, meta = _prepare_project_plan(target, wf_root=root)
        rep = diff_file_map(target, expected)
        locally_modified = _annotate_local_mods(target, rep, expected, manifest, meta["manifest_rel"])
        changed_count = int(rep["changed_count"])
        outdated = bool(rep["has_changes"])
    resolved_mods = _resolve_module_ids(
        cfg["modules"] if cfg["modules"] is not None else cfg["packs"],
        include_deps=False,
    ) if cfg["mode"] != "none" else []
    cur_label = str(
        manifest.get("base_version")
        or ("Dynamic bridge" if cfg["mode"] == "bridge" else ("Legacy (no manifest)" if cfg["has_azu_base"] else "Not attached"))
    )
    return {
        "ok": True,
        "target_dir": str(target),
        "repo_name": target.name,
        "latest_version": latest_ver,
        "current_version": cur_label,
        "mode": cfg["mode"],
        "vendor_dir": cfg["target_dir"],
        "bridge_path": cfg["bridge_path"],
        "manifest_rel": cfg["manifest_rel"],
        "modules": resolved_mods,
        "packs": cfg["packs"],
        "path_map": cfg["path_map"],
        "preserve_bridge": cfg["preserve_bridge"],
        "has_azu_base": cfg["has_azu_base"],
        "has_dynamic_bridge": cfg["has_dynamic_bridge"],
        "outdated": outdated,
        "changed_count": changed_count,
        "locally_modified": locally_modified,
        "backups": list_backups(target),
    }


def _find_orphaned_files(
    target: Path,
    cfg: dict,
    new_expected: dict[str, str],
    new_manifest_rel: str,
) -> list[str]:
    """Return previously tracked files that exist on disk but are no longer in new_expected."""
    prev_manifest = cfg.get("manifest") or {}
    prev_files = prev_manifest.get("files") if isinstance(prev_manifest.get("files"), dict) else {}
    if not prev_files:
        return []
    prev_vdir = _normalize_rel(str(prev_manifest.get("target_dir") or DEFAULT_VENDOR_DIR)).rstrip("/")
    prev_map = prev_manifest.get("path_map") if isinstance(prev_manifest.get("path_map"), dict) else {}
    prev_bridge = _normalize_rel(str(prev_manifest.get("bridge_path") or ""))
    prev_bridge_name = Path(prev_bridge).name if prev_bridge else ""
    expected_norm = {_normalize_rel(k) for k in new_expected}
    expected_norm.add(_normalize_rel(new_manifest_rel))
    if cfg.get("manifest_rel"):
        expected_norm.add(_normalize_rel(cfg["manifest_rel"]))
    if cfg.get("preserve_bridge") and prev_bridge:
        expected_norm.add(prev_bridge)

    orphans: list[str] = []
    for fname in sorted(prev_files):
        clean_fn = Path(str(fname)).name
        if clean_fn in prev_map:
            rel = _normalize_rel(str(prev_map[clean_fn]))
        elif prev_bridge and clean_fn == prev_bridge_name:
            rel = prev_bridge
        else:
            rel = f"{prev_vdir}/{clean_fn}"
        if rel in expected_norm or rel in orphans:
            continue
        try:
            disk_p = _safe_target_file(target, rel)
        except ValueError:
            continue
        if disk_p.is_file():
            orphans.append(rel)
    return orphans


def _make_deleted_diff_entry(target: Path, rel: str) -> dict:
    disk_p = _safe_target_file(target, rel)
    before_text = disk_p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    if _diff_utils is not None and hasattr(_diff_utils, "build_unified_diff"):
        entry = _diff_utils.build_unified_diff(before_text, None, rel)
        diff_text = entry["diff_text"]
        removed = entry["removed"]
    else:
        udiff = [
            ln if ln.endswith("\n") else (ln + "\n")
            for ln in difflib.unified_diff(
                before_text.splitlines(keepends=True),
                [],
                fromfile=f"a/{rel}",
                tofile="/dev/null",
                n=3,
            )
        ]
        diff_text = "".join(udiff)
        removed = sum(1 for ln in udiff if ln.startswith("-") and not ln.startswith("---"))
    return {
        "rel_path": rel,
        "path": rel,
        "status": "deleted",
        "added": 0,
        "removed": removed,
        "diff": diff_text,
        "locally_modified": False,
        "before_text": before_text,
        "after_text": "",
    }


def preview_project_apply(target_dir: Path | str, *, remove_orphans: bool = False, **kwargs) -> dict:
    """Dry-run diff preview for attaching or updating Shared Library files in a target project."""
    target, root, cfg, expected, meta = _prepare_project_plan(target_dir, **kwargs)
    report = diff_file_map(target, expected)
    locally_modified = _annotate_local_mods(target, report, expected, cfg["manifest"], meta["manifest_rel"])
    orphaned_files = _find_orphaned_files(target, cfg, expected, meta["manifest_rel"])
    if remove_orphans and orphaned_files:
        files_list = list(report["files"])
        changed_files = list(report["changed_files"])
        removed_total = int(report.get("removed_total") or 0)
        for rel in orphaned_files:
            entry = _make_deleted_diff_entry(target, rel)
            files_list.append(entry)
            changed_files.append(rel)
            removed_total += int(entry["removed"])
        report = {
            **report,
            "has_changes": bool(changed_files),
            "changed_count": len(changed_files),
            "changed_files": changed_files,
            "removed_total": removed_total,
            "files": files_list,
        }
    changed_set = set(report["changed_files"])
    will_backup = [rel for rel in (*expected.keys(), *(orphaned_files if remove_orphans else ())) if rel in changed_set and (target / rel).is_file()]
    latest_ver = get_latest_library_version(root)
    cur_ver = str(cfg["manifest"].get("base_version") or "Not attached")
    return {
        "ok": True,
        "target_dir": str(target),
        "mode": meta["mode"],
        "vendor_dir": meta["vendor_dir"],
        "bridge_path": meta["bridge_path"],
        "manifest_rel": meta["manifest_rel"],
        "current_version": cur_ver,
        "latest_version": latest_ver,
        "current_base_version": cur_ver,
        "latest_base_version": latest_ver,
        "modules": meta["manifest"]["modules"],
        "packs": meta["manifest"]["packs"],
        "locally_modified": locally_modified,
        "orphaned_files": orphaned_files,
        "remove_orphans": bool(remove_orphans),
        "will_backup": will_backup,
        "bridge_snippet": render_bridge_snippet(meta["manifest"]["modules"]),
        **report,
    }

def apply_project_sync(target_dir: Path | str, *, selected_files: list[str] | None = None, remove_orphans: bool = False, **kwargs) -> dict:
    """Apply Shared Library files atomically into target project with automatic backup."""
    target, root, cfg, expected, meta = _prepare_project_plan(target_dir, **kwargs)
    mrel = meta["manifest_rel"]
    if selected_files is not None:
        allow = {_normalize_rel(s) for s in selected_files} | {mrel}
        prev_hashes = cfg["manifest"].get("files") if isinstance(cfg["manifest"].get("files"), dict) else {}
        if mrel in expected:
            mobj = json.loads(expected[mrel])
            merged: dict[str, str] = {}
            f2d = meta["file_to_dest"]
            for fname, hval in (mobj.get("files") or {}).items():
                dest_rel = f2d.get(fname, f"{_normalize_rel(meta['vendor_dir'])}/{fname}")
                if dest_rel in allow:
                    merged[fname] = hval
                elif fname in prev_hashes:
                    merged[fname] = prev_hashes[fname]
            mobj["files"] = merged
            expected[mrel] = json.dumps(mobj, ensure_ascii=False, indent=2) + "\n"
        expected = {k: v for k, v in expected.items() if k in allow}

    orphaned_all = _find_orphaned_files(target, cfg, expected, mrel)
    to_remove: list[str] = []
    if remove_orphans and orphaned_all:
        if selected_files is not None:
            sel_norm = {_normalize_rel(s) for s in selected_files}
            to_remove = [rel for rel in orphaned_all if rel in sel_norm]
        else:
            to_remove = list(orphaned_all)

    report = diff_file_map(target, expected)
    changed = list(report["changed_files"])
    backup_dir = backup_files(target, [*changed, *to_remove])
    written: list[str] = []
    for rel in changed:
        dest = _safe_target_file(target, rel)
        _atomic_io.atomic_write_text(dest, expected[rel], encoding="utf-8", newline="\n")
        written.append(rel)
    removed: list[str] = []
    for rel in to_remove:
        dest = _safe_target_file(target, rel)
        if dest.is_file():
            dest.unlink()
            removed.append(rel)
    latest_ver = get_latest_library_version(root)
    return {
        "ok": True,
        "target_dir": str(target),
        "mode": meta["mode"],
        "version": latest_ver,
        "base_version": latest_ver,
        "manifest_rel": mrel,
        "written": written,
        "removed": removed,
        "orphaned_files": [r for r in orphaned_all if r not in removed],
        "backup_dir": backup_dir,
    }


def list_backups(target_dir: Path | str, *, prefix: str = BACKUP_PREFIX) -> list[dict]:
    """List backup snapshots under <target>/.azu-backups/<prefix>* newest first."""
    target = Path(target_dir).expanduser().resolve()
    broot = target / ".azu-backups"
    if not broot.is_dir():
        return []
    out: list[dict] = []
    for child in sorted(broot.iterdir(), key=lambda p: p.name, reverse=True):
        if not child.is_dir() or not child.name.startswith(prefix):
            continue
        files = sorted(p.relative_to(child).as_posix() for p in child.rglob("*") if p.is_file())
        if files:
            out.append({
                "id": child.name,
                "rel_dir": f".azu-backups/{child.name}",
                "file_count": len(files),
                "files": files,
            })
    return out


def _resolve_backup_dir(target: Path, backup_id: str, *, prefix: str = BACKUP_PREFIX) -> Path:
    from tools import backup_store as _bs
    return _bs.resolve_backup_dir(target, backup_id, prefix=prefix)


def _read_backup_map(bdir: Path) -> dict[str, str]:
    return {
        p.relative_to(bdir).as_posix(): p.read_text(encoding="utf-8", errors="replace")
        for p in sorted(bdir.rglob("*"))
        if p.is_file()
    }


def _read_backup_bytes_map(bdir: Path) -> dict[str, bytes]:
    return {
        p.relative_to(bdir).as_posix(): p.read_bytes()
        for p in sorted(bdir.rglob("*"))
        if p.is_file()
    }


def delete_backups(
    target_dir: Path | str,
    backup_ids: list[str] | tuple[str, ...],
    *,
    prefix: str = BACKUP_PREFIX,
    use_trash: bool = True,
) -> dict:
    """Delete one or more backup snapshots under <target>/.azu-backups/<prefix>* (preferring Recycle Bin)."""
    import shutil as _shutil

    target = Path(target_dir).expanduser().resolve()
    valid_dirs: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for raw_id in (backup_ids or []):
        bid = str(raw_id or "").strip()
        if not bid or bid in seen:
            continue
        bdir = _resolve_backup_dir(target, bid, prefix=prefix)
        seen.add(bid)
        valid_dirs.append((bid, bdir))
    if not valid_dirs:
        raise ValueError("Please select at least one valid backup snapshot.")

    deleted: list[str] = []
    error_msg = ""
    want_trash = bool(use_trash) and tool_runtime.can_use_recycle_bin()
    if want_trash:
        dir_to_id = {bdir: bid for bid, bdir in valid_dirs}
        removed_paths, error_msg = tool_runtime.send_to_recycle_bin([bdir for _, bdir in valid_dirs])
        for rp in removed_paths:
            bid = dir_to_id.get(rp) or rp.name
            deleted.append(bid)
    else:
        for bid, bdir in valid_dirs:
            try:
                _shutil.rmtree(bdir)
                deleted.append(bid)
            except OSError as exc:
                error_msg = str(exc)

    return {
        "ok": not error_msg or bool(deleted),
        "target_dir": str(target),
        "deleted": deleted,
        "deleted_count": len(deleted),
        "use_trash": want_trash,
        "error": error_msg,
        "backups": list_backups(target, prefix=prefix),
    }


def preview_restore_backup(target_dir: Path | str, backup_id: str, *, prefix: str = BACKUP_PREFIX) -> dict:
    target = Path(target_dir).expanduser().resolve()
    bdir = _resolve_backup_dir(target, backup_id, prefix=prefix)
    report = diff_file_map(target, _read_backup_map(bdir))
    return {"ok": True, "target_dir": str(target), "backup_id": backup_id, **report}


def restore_backup(target_dir: Path | str, backup_id: str, *, prefix: str = BACKUP_PREFIX, keep: int = 5) -> dict:
    target = Path(target_dir).expanduser().resolve()
    bdir = _resolve_backup_dir(target, backup_id, prefix=prefix)
    raw_map = _read_backup_bytes_map(bdir)
    changed: list[str] = []
    for rel, raw_bytes in raw_map.items():
        dest = _safe_target_file(target, rel)
        if not dest.is_file() or dest.read_bytes() != raw_bytes:
            changed.append(rel)
    safety_backup = backup_files(target, changed, prefix=prefix, keep=keep)
    restored: list[str] = []
    for rel in changed:
        dest = _safe_target_file(target, rel)
        _atomic_io.atomic_write_bytes(dest, raw_map[rel])
        restored.append(rel)
    return {
        "ok": True,
        "target_dir": str(target),
        "backup_id": backup_id,
        "restored": restored,
        "safety_backup": safety_backup,
        "backup_dir": safety_backup,
    }


def _iter_valid_repos(repos: list[dict]):
    for r in (repos or []):
        tdir = str(r.get("target_dir") or "").strip()
        if not tdir:
            continue
        yield str(r.get("repo_name") or Path(tdir).name or tdir), tdir, Path(tdir).expanduser()


def check_all_projects(repos: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Batch-check Shared Library status across tracked repos (respecting each repo's mode/packs/path_map)."""
    root = Path(wf_root).resolve()
    items = list(_iter_valid_repos(repos))

    def _inspect_one(item: tuple[str, str, Path]) -> dict:
        rname, tdir, tp = item
        if not tp.is_dir():
            return {
                "repo_name": rname, "target_dir": tdir, "exists": False,
                "mode": "missing", "outdated": False, "changed_count": 0,
                "current_version": "", "locally_modified": [],
            }
        info = inspect_project(tp, wf_root=root)
        return {
            "repo_name": rname,
            "target_dir": info["target_dir"],
            "exists": True,
            "mode": info["mode"],
            "current_version": info["current_version"],
            "outdated": info["outdated"],
            "changed_count": info["changed_count"],
            "packs": info["packs"],
            "modules": info["modules"],
            "locally_modified": info["locally_modified"],
        }

    try:
        from tools import tool_runtime
        rows = tool_runtime.parallel_map(_inspect_one, items, threshold=2, max_workers=8)
    except Exception:
        rows = [_inspect_one(it) for it in items]
    outdated_count = sum(1 for r in rows if r.get("outdated"))
    return {
        "ok": True,
        "latest_version": get_latest_library_version(root),
        "outdated_count": outdated_count,
        "repos": rows,
    }


def preview_sync_all_projects(repos: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Preview combined diffs across tracked vendor/hybrid projects (skips pure bridge & unattached repos)."""
    root = Path(wf_root).resolve()
    all_files: list[dict] = []
    target_repos: list[dict] = []
    skipped_bridge: list[str] = []
    added_total = 0
    removed_total = 0
    will_backup_count = 0

    for rname, _tdir, tp in _iter_valid_repos(repos):
        if not tp.is_dir():
            continue
        cfg = _infer_project_config(tp, root)
        if cfg["mode"] == "bridge":
            skipped_bridge.append(rname)
            continue
        if cfg["mode"] not in ("vendor", "hybrid"):
            continue
        prev = preview_project_apply(tp, wf_root=root)
        if not prev["has_changes"]:
            continue
        target_repos.append({
            "repo_name": rname, "target_dir": str(tp.resolve()),
            "mode": cfg["mode"], "changed_count": prev["changed_count"],
        })
        added_total += int(prev.get("added_total") or 0)
        removed_total += int(prev.get("removed_total") or 0)
        will_backup_count += len(prev.get("will_backup") or [])
        for f in prev["files"]:
            if f.get("status") != "unchanged":
                all_files.append({**f, "rel_path": f"[{rname}] {f['rel_path']}"})

    return {
        "ok": True,
        "latest_version": get_latest_library_version(root),
        "target_count": len(target_repos),
        "target_repos": target_repos,
        "skipped_bridge": skipped_bridge,
        "has_changes": bool(all_files),
        "changed_count": len(all_files),
        "added_total": added_total,
        "removed_total": removed_total,
        "will_backup_count": will_backup_count,
        "files": all_files,
    }


def sync_all_projects(repos: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Sync all tracked vendor/hybrid projects (preserves each repo's packs/path_map; skips pure bridge repos)."""
    root = Path(wf_root).resolve()
    results: list[dict] = []
    skipped_bridge: list[str] = []
    for rname, _tdir, tp in _iter_valid_repos(repos):
        if not tp.is_dir():
            continue
        cfg = _infer_project_config(tp, root)
        if cfg["mode"] == "bridge":
            skipped_bridge.append(rname)
            continue
        if cfg["mode"] not in ("vendor", "hybrid"):
            continue
        res = apply_project_sync(tp, wf_root=root)
        if res["written"]:
            results.append({
                "repo_name": rname,
                "target_dir": res["target_dir"],
                "mode": res["mode"],
                "written_count": len(res["written"]),
                "backup_dir": res.get("backup_dir"),
            })
    return {
        "ok": True,
        "version": get_latest_library_version(root),
        "updated_count": len(results),
        "skipped_bridge": skipped_bridge,
        "results": results,
    }


def check_remote_release_update(wf_root: Path = WF_ROOT, *, force: bool = False) -> dict:
    """Check GitHub latest release of AZUSTOCK/azu-workflows via hub_server helper."""
    root = Path(wf_root).resolve()
    if _hub_server is not None and hasattr(_hub_server, "check_repo_update"):
        try:
            return _hub_server.check_repo_update(root, force=force)
        except Exception as exc:
            return {"ok": False, "error": str(exc), "current": get_latest_library_version(root)}
    return {"ok": True, "current": get_latest_library_version(root), "latest": "", "update_available": False}


def resolve_shared_lib_get(
    req_path: str,
    qs: dict,
    *,
    wf_root: Path = WF_ROOT,
    default_root: Path | None = None,
    locked: bool = False,
):
    """Single GET router returning (status, json_dict) or (status, bytes, ctype, headers) or None."""
    if not req_path.startswith("/api/lib/"):
        return None
    if req_path == "/api/lib/default-root":
        return 200, {
            "ok": True,
            "target_dir": str(default_root if default_root is not None else wf_root),
            "locked": bool(locked),
        }
    if req_path == "/api/lib/catalog":
        inc_sym = (qs.get("symbols") or ["1"])[0] != "0"
        return 200, list_catalog(wf_root, include_symbols=inc_sym)
    if req_path == "/api/lib/snippet":
        ids = [x.strip() for x in (qs.get("ids") or [""])[0].split(",") if x.strip()]
        return 200, {"ok": True, "ids": ids, "snippet": render_bridge_snippet(ids)}
    if req_path == "/api/lib/download":
        ids = [x.strip() for x in (qs.get("ids") or [""])[0].split(",") if x.strip()]
        fmt = (qs.get("format") or ["zip"])[0].strip().lower()
        inc_deps = (qs.get("deps") or ["1"])[0] != "0"
        payload, ctype, filename = build_download_payload(ids, fmt=fmt, include_deps=inc_deps, wf_root=wf_root)
        safe_fn = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
        return 200, payload, ctype, {"Content-Disposition": f'attachment; filename="{safe_fn}"'}
    if req_path == "/api/lib/remote-update":
        force = (qs.get("force") or ["0"])[0] == "1"
        return 200, check_remote_release_update(wf_root, force=force)
    return None


def handle_shared_lib_get(
    handler,
    req_path: str,
    qs: dict,
    *,
    wf_root: Path = WF_ROOT,
    default_root: Path | None = None,
    locked: bool = False,
) -> bool:
    """HTTP handler wrapper over resolve_shared_lib_get() for init_workflow & project_hub."""
    if not req_path.startswith("/api/lib/"):
        return False
    try:
        res = resolve_shared_lib_get(req_path, qs, wf_root=wf_root, default_root=default_root, locked=locked)
        if res is None:
            return False
        if len(res) == 2:
            tool_runtime.send_json(handler, res[1], status=res[0])
        else:
            tool_runtime.send_bytes(handler, res[1], res[2], status=res[0], nosniff=True, extra_headers=res[3])
        return True
    except Exception as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True


def _extract_project_kwargs(data: dict, wf_root: Path) -> dict:
    return {
        "mode": data.get("mode"),
        "modules": data.get("modules") if isinstance(data.get("modules"), list) else None,
        "packs": data.get("packs") if isinstance(data.get("packs"), list) else None,
        "vendor_dir": data.get("vendor_dir") if isinstance(data.get("vendor_dir"), str) else None,
        "bridge_path": data.get("bridge_path") if isinstance(data.get("bridge_path"), str) else None,
        "path_map": data.get("path_map") if isinstance(data.get("path_map"), dict) else None,
        "include_deps": bool(data.get("include_deps", True)),
        "preserve_bridge": data.get("preserve_bridge") if isinstance(data.get("preserve_bridge"), bool) else None,
        "wf_root": wf_root,
    }


def handle_shared_lib_post(
    path: str,
    data: dict,
    *,
    wf_root: Path = WF_ROOT,
    default_target_dir: Path | None = None,
    load_registry_fn=None,
    load_registry_status_fn=None,
) -> tuple[int, dict] | None:
    """Unified POST dispatcher for /api/lib/* endpoints."""
    if not path.startswith("/api/lib/"):
        return None
    target_dir = str(data.get("target_dir") or (str(default_target_dir) if default_target_dir else "")).strip()
    try:
        if path == "/api/lib/project/inspect":
            return 200, inspect_project(target_dir, wf_root=wf_root)
        if path == "/api/lib/project/preview":
            return 200, preview_project_apply(target_dir, remove_orphans=bool(data.get("remove_orphans", False)), **_extract_project_kwargs(data, wf_root))
        if path == "/api/lib/project/apply":
            sel = data.get("selected_files") if isinstance(data.get("selected_files"), list) else None
            res = apply_project_sync(target_dir, selected_files=sel, remove_orphans=bool(data.get("remove_orphans", False)), **_extract_project_kwargs(data, wf_root))
            if callable(load_registry_status_fn):
                res["repos"] = load_registry_status_fn()
            return 200, res
        if path == "/api/lib/check-all":
            repos = load_registry_fn() if callable(load_registry_fn) else (data.get("repos") or [])
            return 200, check_all_projects(repos, wf_root=wf_root)
        if path == "/api/lib/preview-all":
            repos = load_registry_fn() if callable(load_registry_fn) else (data.get("repos") or [])
            return 200, preview_sync_all_projects(repos, wf_root=wf_root)
        if path == "/api/lib/sync-all":
            repos = load_registry_fn() if callable(load_registry_fn) else (data.get("repos") or [])
            res = sync_all_projects(repos, wf_root=wf_root)
            if callable(load_registry_status_fn):
                res["repos"] = load_registry_status_fn()
            return 200, res
        if path == "/api/lib/backups/preview":
            return 200, preview_restore_backup(target_dir, str(data.get("backup_id") or "").strip())
        if path == "/api/lib/backups/restore":
            return 200, restore_backup(target_dir, str(data.get("backup_id") or "").strip())
        if path == "/api/lib/backups/delete":
            raw_ids = data.get("backup_ids")
            if not isinstance(raw_ids, list):
                single_id = str(data.get("backup_id") or "").strip()
                raw_ids = [single_id] if single_id else []
            return 200, delete_backups(target_dir, raw_ids, use_trash=bool(data.get("use_trash", True)))
        return None
    except Exception as exc:
        return 400, {"ok": False, "error": str(exc)}


def _load_default_registry() -> list[dict]:
    reg_path = TOOLS_DIR / ".managed_repos.json"
    if not reg_path.is_file():
        return []
    try:
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [r for r in data if isinstance(r, dict) and r.get("target_dir")]
    except (OSError, ValueError):
        pass
    return []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AZUSTOCK Shared Library manager (Web UI & CLI)")
    ap.add_argument("--port", type=int, default=8786, help="Local HTTP server port (Web UI mode)")
    ap.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("catalog", help="List available shared library modules as JSON")
    p_dl = sub.add_parser("download", help="Export selected modules to a file or ZIP")
    p_dl.add_argument("ids", nargs="+", help="Module or pack IDs")
    p_dl.add_argument("--format", choices=("file", "zip", "bridge"), default="zip")
    p_dl.add_argument("--no-deps", action="store_true")
    p_dl.add_argument("-o", "--out", type=Path, required=True)

    p_ins = sub.add_parser("inspect", help="Inspect a target project's shared library status")
    p_ins.add_argument("target", type=Path)

    p_sync = sub.add_parser("sync", help="Attach or sync shared library into a target project")
    p_sync.add_argument("target", type=Path)
    p_sync.add_argument("--mode", choices=VALID_MODES, default=None)
    p_sync.add_argument("--modules", nargs="*", default=None)
    p_sync.add_argument("--vendor-dir", default=None)
    p_sync.add_argument("--dry-run", action="store_true")
    p_sync.add_argument("--remove-orphans", action="store_true", help="Backup and remove previously tracked files no longer selected")

    args = ap.parse_args(argv)
    if args.cmd == "catalog":
        print(json.dumps(list_catalog(WF_ROOT, include_symbols=False), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "download":
        data, _ct, _fn = build_download_payload(args.ids, fmt=args.format, include_deps=not args.no_deps, wf_root=WF_ROOT)
        _atomic_io.atomic_write_bytes(args.out, data)
        print(f"[OK] Exported {len(data)} bytes -> {args.out}")
        return 0
    if args.cmd == "inspect":
        print(json.dumps(inspect_project(args.target, wf_root=WF_ROOT), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "sync":
        fn = preview_project_apply if args.dry_run else apply_project_sync
        print(json.dumps(fn(args.target, mode=args.mode, modules=args.modules, vendor_dir=args.vendor_dir, remove_orphans=args.remove_orphans, wf_root=WF_ROOT), ensure_ascii=False, indent=2))
        return 0

    srv_argv = ["--port", str(args.port)]
    if args.no_open:
        srv_argv.append("--no-open")
    tool_runtime.serve_tool(
        HTML_PATH,
        root_dir=WF_ROOT,
        title="AZUSTOCK · Shared Library",
        default_port=args.port,
        include_base_css=True,
        on_get=lambda p, qs: resolve_shared_lib_get(p, qs, wf_root=WF_ROOT),
        on_post=lambda p, d: handle_shared_lib_post(p, d, wf_root=WF_ROOT, load_registry_fn=_load_default_registry),
        version_targets={"shared_library": ["tools/shared_lib.py", "tools/shared_lib.html", "tools/shared_lib_assets"]},
        argv=srv_argv,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
