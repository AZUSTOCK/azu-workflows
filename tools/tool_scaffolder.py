"""Universal local tool scaffolder & _azu_base vendor builder for AZUSTOCK/azu-workflows."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import shlex
import subprocess
import tempfile
import time
import sys
from datetime import datetime
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts.version_log_studio.version_engine import VersionLogEngine, render_standard_bat  # noqa: E402
import diff_utils  # noqa: E402
import tool_runtime  # noqa: E402

TOOL_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
BACKUP_PREFIX = "scaffolder_"

try:
    import shared_lib as _shared_lib  # noqa: E402
except ImportError:
    try:
        from tools import shared_lib as _shared_lib  # type: ignore[no-redef] # noqa: E402
    except ImportError:
        _shared_lib = None  # type: ignore[assignment]

BASE_ASSET_FILES = (
    _shared_lib.BASE_ASSET_FILES
    if _shared_lib is not None
    else (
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
)

OPTIONAL_PACKS: dict[str, tuple[str, ...]] = (
    dict(_shared_lib.OPTIONAL_PACKS)
    if _shared_lib is not None
    else {
        "build_cache": ("build_cache.py",),
        "markdown_code": ("markdown_code.py",),
        "path_utils": ("path_utils.py",),
        "azu_bridge": ("azu_bridge_template.py",),
        "frontend_bundle": ("bundle_frontend.py",),
        "markdown_ui": ("markdown.js",),
        "i18n_studio": ("i18n_studio.py", "i18n_studio.html"),
        "exif_inspector": ("exif_inspector.py", "exif_inspector.html"),
        "text_inspector": ("text_inspector.py", "text_inspector.html"),
        "image_tool": ("image_tool.py", "image_tool.html"),
        "webp_converter": ("webp_converter.py", "webp_converter.html"),
        "repo_guard": ("repo_guard.py", "repo_guard.html"),
    }
)


def _sha256_short(text: str) -> str:
    if _shared_lib is not None:
        return _shared_lib.sha256_short(text)
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def _resolve_target_dir(target_dir: Path | str) -> Path:
    """Resolve and validate that target_dir is an existing directory."""
    target = Path(target_dir).expanduser().resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"Target project directory not found: {target}")
    return target


def _make_version_engine(target: Path, wf_root: Path = WF_ROOT) -> VersionLogEngine:
    return VersionLogEngine(target, config_store_dir=Path(wf_root).resolve() / "config" / "projects")


def get_latest_azu_base_version(wf_root: Path = WF_ROOT) -> str:
    """Resolve the current version label of tools/_azu_base from azu-workflows."""
    if _shared_lib is not None:
        return _shared_lib.get_latest_library_version(wf_root)
    root = Path(wf_root).resolve()
    try:
        vinfo = tool_runtime.resolve_repo_versions(
            root,
            {"base": [f"tools/{f}" for f in BASE_ASSET_FILES]},
        )
        base_ver = (vinfo.get("targets") or {}).get("base", {}).get("version") or vinfo.get("site_version") or ""
        if base_ver:
            return str(base_ver)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "0.0.0"


def has_dynamic_azu_bridge(target_dir: Path | str, wf_root: Path = WF_ROOT) -> bool:
    """Return True if target_dir is azu-workflows itself or dynamically bridges ../azu-workflows."""
    if _shared_lib is not None:
        return _shared_lib.has_dynamic_bridge(target_dir, wf_root)
    tp = Path(target_dir).expanduser().resolve()
    if tp == Path(wf_root).expanduser().resolve():
        return True
    for rel in ("tools/common/version_bridge.py", "tools/common/azu_bridge.py", "tools/azu_bridge.py"):
        if (tp / rel).is_file():
            return True
    return False


def read_target_azu_base_manifest(target_dir: Path | str) -> dict:
    """Read tools/_azu_base/manifest.json from a target project if present."""
    manifest_path = Path(target_dir).expanduser().resolve() / "tools" / "_azu_base" / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def build_azu_base_files(wf_root: Path = WF_ROOT, *, packs: list[str] | tuple[str, ...] | None = None) -> dict[str, str]:
    """Return the vendored tools/_azu_base/* file map (with deterministic manifest.json) synced from azu-workflows."""
    if _shared_lib is not None:
        return _shared_lib.build_base_files_for_packs(wf_root, packs=packs)
    root = Path(wf_root).resolve()
    src_tools = root / "tools"
    files: dict[str, str] = {
        "tools/_azu_base/__init__.py": '"""Synced shared local tool base runtime (managed by azu-workflows)."""\n',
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
            files[f"tools/_azu_base/{fname}"] = content
            hashes[fname] = _sha256_short(content)

    manifest = {
        "schema": 1,
        "source": "AZUSTOCK/azu-workflows",
        "base_version": get_latest_azu_base_version(root),
        "packs": enabled_packs,
        "files": hashes,
    }
    files["tools/_azu_base/manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return files


def _backup_existing_files(target: Path, rel_paths: list[str]) -> str | None:
    """Backup existing files before overwriting into .azu-backups/scaffolder_<ts>/."""
    if _shared_lib is not None:
        return _shared_lib.backup_files(target, rel_paths, prefix=BACKUP_PREFIX, keep=5)
    existing = [rel for rel in rel_paths if (target / rel).is_file()]
    if not existing:
        return None
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
    backup_rel = f".azu-backups/{BACKUP_PREFIX}{ts}"
    backup_root = target / backup_rel
    for rel in existing:
        src = target / rel
        dst = backup_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    try:
        tool_runtime.ensure_gitignore_entries(target, [".azu-backups/"])
    except OSError:
        pass
    tool_runtime.prune_old_backups(target / ".azu-backups", rf"^{re.escape(BACKUP_PREFIX)}\d{{8}}_\d{{6}}.*$", keep=5)
    return backup_rel


_HUB_ENTRY_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,63}$")


def _load_or_init_hub_config(target: Path, *, create_if_missing: bool) -> tuple[Path, dict, bool]:
    """Load target hub_config.json or initialize a minimal skeleton when create_if_missing is True."""
    existing = tool_runtime.resolve_azu_file(target, "hub_config.json")
    if existing.is_file():
        cfg = json.loads(existing.read_text(encoding="utf-8-sig"))
        if not isinstance(cfg, dict):
            raise ValueError(f"Invalid hub_config.json root object: {existing}")
        return existing, cfg, False
    write_path = tool_runtime.resolve_azu_write_path(target, "hub_config.json", wf_root=WF_ROOT)
    if not create_if_missing:
        raise FileNotFoundError(f"hub_config.json not found in {target}")
    brand = re.sub(r"[^A-Za-z0-9_-]+", "-", target.name).strip("-").upper() or "PROJECT"
    skeleton = {
        "brand": brand,
        "title": f"{target.name} Local Tools Hub",
        "tools": [],
        "tasks": [],
    }
    return write_path, skeleton, True


def _find_hub_entry_index(items: list, eid: str) -> int | None:
    return next((i for i, it in enumerate(items) if isinstance(it, dict) and str(it.get("id") or "").strip() == eid), None)


def upsert_hub_entry(
    target_dir: Path | str,
    *,
    kind: str,
    entry: dict,
    create_if_missing: bool = True,
    overwrite: bool = False,
    dry_run: bool = False,
) -> dict:
    """Add or update a tool or CLI task entry in target's hub_config.json."""
    if kind not in ("tool", "task"):
        raise ValueError(f"Invalid entry kind: {kind!r} (expected 'tool' or 'task')")
    eid = str(entry.get("id") or "").strip()
    if not _HUB_ENTRY_ID_RE.fullmatch(eid):
        raise ValueError(f"Invalid id {eid!r}: must start with a letter and use 2-64 letters, digits, '_' or '-'.")

    target = _resolve_target_dir(target_dir)
    cfg_path, hcfg, created = _load_or_init_hub_config(target, create_if_missing=create_if_missing)
    rel_cfg = cfg_path.relative_to(target).as_posix()
    list_key = "tools" if kind == "tool" else "tasks"
    items = hcfg.setdefault(list_key, [])
    if not isinstance(items, list):
        raise ValueError(f"hub_config.json field '{list_key}' must be a list.")

    existing_idx = _find_hub_entry_index(items, eid)
    if existing_idx is not None and not overwrite:
        raise ValueError(f"{kind.capitalize()} '{eid}' already exists in {rel_cfg} (use --force to overwrite).")

    normalized = dict(entry)
    normalized["id"] = eid
    if existing_idx is not None:
        prev_num = items[existing_idx].get("num")
        if "num" not in normalized and prev_num is not None:
            normalized["num"] = prev_num
        items[existing_idx] = normalized
        action = "updated"
    else:
        if "num" not in normalized:
            normalized["num"] = str(len(items) + 1) if kind == "tool" else ""
        items.append(normalized)
        action = "added"

    rendered = json.dumps(hcfg, ensure_ascii=False, indent=2) + "\n"
    backup_dir = None
    if not dry_run:
        if not created:
            backup_dir = _backup_existing_files(target, [rel_cfg])
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        tool_runtime.atomic_write_text(cfg_path, rendered)
    return {
        "ok": True,
        "action": action,
        "kind": kind,
        "id": eid,
        "config_path": rel_cfg,
        "created_config": created,
        "dry_run": dry_run,
        "backup_dir": backup_dir,
        "entry": normalized,
        "content": rendered,
    }


def remove_hub_entry(
    target_dir: Path | str,
    entry_id: str,
    *,
    kind: str | None = None,
    dry_run: bool = False,
) -> dict:
    """Remove a tool or CLI task entry by id from target's hub_config.json."""
    if kind not in (None, "tool", "task"):
        raise ValueError(f"Invalid entry kind: {kind!r}")
    eid = str(entry_id or "").strip()
    if not eid:
        raise ValueError("Entry id is required.")
    target = _resolve_target_dir(target_dir)
    cfg_path, hcfg, _ = _load_or_init_hub_config(target, create_if_missing=False)
    rel_cfg = cfg_path.relative_to(target).as_posix()

    search_keys = [("tool", "tools")] if kind == "tool" else ([("task", "tasks")] if kind == "task" else [("tool", "tools"), ("task", "tasks")])
    removed_kind = None
    for k_name, list_key in search_keys:
        items = hcfg.get(list_key)
        if not isinstance(items, list):
            continue
        idx = _find_hub_entry_index(items, eid)
        if idx is not None:
            items.pop(idx)
            removed_kind = k_name
            break
    if removed_kind is None:
        raise KeyError(f"Entry '{eid}' not found in {rel_cfg}.")

    rendered = json.dumps(hcfg, ensure_ascii=False, indent=2) + "\n"
    backup_dir = None
    if not dry_run:
        backup_dir = _backup_existing_files(target, [rel_cfg])
        tool_runtime.atomic_write_text(cfg_path, rendered)
    return {
        "ok": True,
        "action": "removed",
        "kind": removed_kind,
        "id": eid,
        "config_path": rel_cfg,
        "dry_run": dry_run,
        "backup_dir": backup_dir,
        "content": rendered,
    }


def list_hub_entries(target_dir: Path | str) -> dict:
    """Return tools[] and tasks[] from target's hub_config.json without mutating disk."""
    target = _resolve_target_dir(target_dir)
    try:
        cfg_path, hcfg, _ = _load_or_init_hub_config(target, create_if_missing=False)
    except FileNotFoundError:
        rel_cfg = tool_runtime.resolve_azu_file(target, "hub_config.json").relative_to(target).as_posix()
        return {"ok": True, "exists": False, "config_path": rel_cfg, "tools": [], "tasks": []}
    rel_cfg = cfg_path.relative_to(target).as_posix()
    return {
        "ok": True,
        "exists": True,
        "config_path": rel_cfg,
        "tools": [t for t in (hcfg.get("tools") or []) if isinstance(t, dict)],
        "tasks": [t for t in (hcfg.get("tasks") or []) if isinstance(t, dict)],
    }


def _plan_hub_config_update(
    target: Path,
    clean_id: str,
    clean_name: str,
    tag: str,
    port: int,
    desc: str,
) -> tuple[str, str] | None:
    """Return (rel_config_path, updated_text) if target has hub_config.json and lacks clean_id."""
    try:
        res = upsert_hub_entry(
            target,
            kind="tool",
            entry={
                "id": clean_id,
                "name": clean_name,
                "tag": tag or "Tool",
                "mode": "subprocess",
                "module": f"tools.{clean_id}.{clean_id}",
                "port": int(port or 8780),
                "desc": desc or f"{clean_name} local interactive tool",
                "paths": [f"tools/{clean_id}"],
            },
            create_if_missing=False,
            overwrite=False,
            dry_run=True,
        )
        return res["config_path"], res["content"]
    except (FileNotFoundError, ValueError, OSError):
        return None


def _render_custom_tool_py(tool_id: str, name: str, port: int) -> str:
    return f'''"""{name} — local web tool built on AZUSTOCK shared base runtime."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools._azu_base.tool_runtime import serve_tool  # noqa: E402

HTML_PATH = Path(__file__).resolve().with_name("{tool_id}.html")


def handle_get(path: str, qs: dict):
    if path == "/api/hello":
        return 200, {{"ok": True, "tool": "{tool_id}", "project": ROOT.name}}
    return None


def handle_post(path: str, data: dict):
    if path == "/api/action":
        text = str(data.get("text") or "").strip()
        return 200, {{"ok": True, "echo": text, "length": len(text)}}
    return None


def main(argv=None) -> int:
    return serve_tool(
        HTML_PATH,
        root_dir=ROOT,
        title="{name}",
        default_port={port},
        on_get=handle_get,
        on_post=handle_post,
        version_targets={{"tool": ["tools/{tool_id}"]}},
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _render_custom_tool_html(tool_id: str, name: str, desc: str) -> str:
    safe_desc = desc or "Write custom interactive workflows here; styling, themes, SVG icons, toast, loading, and auto-close are provided by the shared base."
    tpl = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="azu-base-ui" content="1" />
  <!-- Shared components in tools/base_ui.css: .azu-shell, .azu-split, .azu-sidebar, .azu-splitter, .azu-hsplitter, .azu-resizable-box,
       .azu-btn, .azu-input-box, .azu-toggle-pill, .azu-switch, .azu-tabs, .azu-menu-wrap,
       .azu-picker, .azu-block-card, .azu-table-wrap/.azu-table, .azu-collapse, .azu-modal. -->
  <title>__NAME__</title>
</head>
<body>
  <header class="azu-topbar">
    <div class="azu-row">
      <strong style="font-size:15px;">__NAME__</strong>
      <span class="azu-pill" id="toolVersionPill" data-i18n="scaf_tpl.tool_ver_placeholder">Tool ...</span>
      <span class="azu-pill warn" id="dirtyPill" style="display:none;" data-i18n="common.status.unsaved_staged">Unsaved (staged)</span>
    </div>
    <div class="azu-row">
      <button type="button" class="azu-btn small" id="themeBtn"><span data-svg="sun"></span><span data-i18n="common.nav.theme">Theme</span></button>
      <button type="button" class="azu-btn small danger" id="closeBtn"><span data-svg="x"></span><span data-i18n="common.nav.close_tool">Close Tool</span></button>
    </div>
  </header>

  <main class="azu-main">
    <section class="azu-card">
      <h2 data-i18n="scaf_tpl.custom_workspace">Custom Workspace</h2>
      <p style="margin:0 0 12px;color:var(--muted);">__DESC__</p>
      <div class="azu-field">
        <label for="customInput" data-i18n="scaf_tpl.sample_input">Sample Input</label>
        <input id="customInput" class="azu-input" placeholder="Enter any text to test the backend API..." data-i18n-placeholder="scaf_tpl.sample_input_ph" />
      </div>
      <div class="azu-row">
        <button type="button" class="azu-btn primary" id="runActionBtn"><span data-svg="sparkle"></span><span data-i18n="scaf_tpl.run_custom_action">Run Custom Action</span></button>
      </div>
      <pre id="resultBox" class="azu-resizable-box" data-resize-h-key="__SLUG__-result" style="margin:12px 0 0;padding:10px;border-radius:8px;background:var(--panel-2);border:1px solid var(--border);font-size:12px;" data-i18n="scaf_tpl.ready_dots">Ready...</pre>
    </section>
  </main>

  <script>
    const azuT = (k, p, fb) => (typeof window.azuT === 'function' ? window.azuT(k, p, fb) : (typeof p === 'string' ? p : (fb || k)));
    document.getElementById('themeBtn').onclick = () => {
      if (window.azuToggleTheme) window.azuToggleTheme();
    };
    document.getElementById('closeBtn').onclick = async () => {
      try { await window.azuFetch('/api/shutdown', { method: 'POST', body: {}, label: false, silent: true }); } catch {}
      document.body.innerHTML = '<div style="padding:32px;">' + azuT('scaf_tpl.tool_stopped', 'Tool stopped safely. You may close this tab.') + '</div>';
    };
    const inputEl = document.getElementById('customInput');
    const dirtyPill = document.getElementById('dirtyPill');
    const saveTracker = window.AzuSaveGuard ? window.AzuSaveGuard.createTracker({
      getSnapshot: () => inputEl.value,
      onDirtyChange: (d) => { dirtyPill.style.display = d ? 'inline-flex' : 'none'; },
    }) : null;
    inputEl.addEventListener('input', () => { if (saveTracker) saveTracker.sync(); });
    if (window.AzuSaveGuard) {
      window.AzuSaveGuard.bindCtrlS(() => {
        window.AzuSaveGuard.confirmAndSave({
          title: azuT('scaf_tpl.diff_preview_title', 'Diff Preview Before Saving'),
          files: [{ rel_path: 'draft.txt', old_text: saveTracker ? saveTracker.getCleanSnapshot() : '', new_text: inputEl.value }],
          onConfirm: async () => {
            if (saveTracker) saveTracker.markClean();
            if (window.azuToast) window.azuToast(azuT('scaf_tpl.save_confirmed', 'Save confirmed'));
          },
        });
      });
    }
    document.getElementById('runActionBtn').onclick = async () => {
      try {
        const text = document.getElementById('customInput').value;
        const d = await window.azuFetch('/api/action', { method: 'POST', body: { text }, label: azuT('scaf_tpl.run_custom_action', 'Run Custom Action') });
        const result = document.getElementById('resultBox');
        result.removeAttribute('data-i18n');
        result.translate = false;
        result.textContent = JSON.stringify(d, null, 2);
        if (window.azuToast) window.azuToast(azuT('scaf_tpl.action_completed', 'Action completed'));
      } catch {}
    };
    function renderDynamicUi() {
      // Re-render any JS-generated sections here when the user switches UI language.
    }
    window.addEventListener('azu:langchange', () => {
      try { renderDynamicUi(); } catch (_) {}
    });
  </script>
</body>
</html>
"""
    return tpl.replace("__NAME__", name).replace("__DESC__", safe_desc).replace("__SLUG__", tool_id)


def build_new_tool_scaffold(
    tool_id: str,
    name: str,
    *,
    desc: str = "",
    port: int = 8780,
    include_bat: bool = True,
    wf_root: Path = WF_ROOT,
) -> dict[str, str]:
    clean_id = str(tool_id or "").strip().lower()
    if not TOOL_ID_RE.match(clean_id):
        raise ValueError("tool_id must start with a lowercase letter and contain only lowercase letters, digits, and underscores (2-41 chars), e.g. my_tool.")
    clean_name = str(name or clean_id).strip()
    files = build_azu_base_files(wf_root)
    files[f"tools/{clean_id}/__init__.py"] = ""
    files[f"tools/{clean_id}/{clean_id}.py"] = _render_custom_tool_py(clean_id, clean_name, int(port or 8780))
    files[f"tools/{clean_id}/{clean_id}.html"] = _render_custom_tool_html(clean_id, clean_name, desc)
    if include_bat:
        files[f"tools/{clean_id}/start_{clean_id}.bat"] = render_standard_bat(
            f"-m tools.{clean_id}.{clean_id}", chdir_rel="..\\.."
        )
    return files


def preview_scaffold_tool(
    target_dir: Path | str,
    tool_id: str,
    name: str,
    *,
    desc: str = "",
    tag: str = "Tool",
    port: int = 8780,
    include_bat: bool = True,
    overwrite_base: bool = True,
    overwrite_tool: bool = False,
    wf_root: Path = WF_ROOT,
) -> dict:
    """Dry-run diff preview before writing a new tool scaffold, hub_config update, or base files."""
    target = _resolve_target_dir(target_dir)
    clean_id = str(tool_id or "").strip().lower()
    clean_name = str(name or clean_id).strip()
    all_files = build_new_tool_scaffold(
        clean_id, clean_name, desc=desc, port=port, include_bat=include_bat, wf_root=wf_root
    )
    will_write: dict[str, str] = {}
    skipped: list[str] = []
    will_backup: list[str] = []
    for rel, content in all_files.items():
        dest = (target / rel).resolve()
        dest.relative_to(target)
        is_base = rel.startswith("tools/_azu_base/")
        can_write = overwrite_base if is_base else overwrite_tool
        if dest.is_file() and not can_write:
            skipped.append(rel)
            continue
        will_write[rel] = content
        if dest.is_file():
            will_backup.append(rel)

    hub_plan = _plan_hub_config_update(target, clean_id, clean_name, tag, port, desc)
    if hub_plan is not None:
        hub_rel, hub_next = hub_plan
        will_write[hub_rel] = hub_next
        will_backup.append(hub_rel)

    report = diff_utils.diff_file_map(target, will_write)
    changed_set = set(report["changed_files"])
    return {
        "ok": True,
        "target_dir": str(target),
        "tool_id": clean_id,
        "skipped": skipped,
        "will_backup": [p for p in will_backup if p in changed_set],
        **report,
    }


def preview_sync_azu_base(target_dir: Path | str, *, wf_root: Path = WF_ROOT, packs: list[str] | None = None) -> dict:
    """Dry-run diff preview for syncing tools/_azu_base/ with local-modification detection."""
    target = _resolve_target_dir(target_dir)
    manifest = read_target_azu_base_manifest(target)
    eff_packs = packs if packs is not None else (manifest.get("packs") or [])
    expected = build_azu_base_files(wf_root, packs=eff_packs)
    report = diff_utils.diff_file_map(target, expected)
    recorded_hashes = manifest.get("files") if isinstance(manifest.get("files"), dict) else {}
    locally_modified: list[str] = []
    for fobj in (report.get("files") or []):
        rel = str(fobj.get("rel_path") or fobj.get("path") or "")
        fname = rel.split("tools/_azu_base/", 1)[-1] if "tools/_azu_base/" in rel else ""
        disk_p = target / rel
        is_local_mod = False
        if fname and fname != "manifest.json" and disk_p.is_file() and fname in recorded_hashes:
            try:
                if _sha256_short(disk_p.read_text(encoding="utf-8", errors="ignore")) != recorded_hashes[fname]:
                    is_local_mod = True
                    locally_modified.append(rel)
            except OSError:
                pass
        fobj["locally_modified"] = is_local_mod
        if rel in expected:
            fobj["before_text"] = disk_p.read_text(encoding="utf-8", errors="ignore") if disk_p.is_file() else ""
            fobj["after_text"] = expected[rel]
    current_ver = str(manifest.get("base_version") or ("Legacy (no manifest)" if (target / "tools" / "_azu_base").is_dir() else "Not installed"))
    latest_ver = get_latest_azu_base_version(wf_root)
    changed_set = set(report["changed_files"])
    will_backup = [rel for rel in expected if rel in changed_set and (target / rel).is_file()]
    return {
        "ok": True,
        "target_dir": str(target),
        "has_azu_base": (target / "tools" / "_azu_base").is_dir(),
        "current_base_version": current_ver,
        "latest_base_version": latest_ver,
        "will_backup": will_backup,
        "packs": [p for p in eff_packs if p in OPTIONAL_PACKS],
        "locally_modified": locally_modified,
        **report,
    }


def sync_azu_base_to_project(target_dir: Path | str, *, wf_root: Path = WF_ROOT, packs: list[str] | None = None, selected_files: list[str] | None = None) -> dict:
    """Sync tools/_azu_base/* (including manifest.json) into target project with automatic backup."""
    target = _resolve_target_dir(target_dir)
    eff_packs = packs if packs is not None else (read_target_azu_base_manifest(target).get("packs") or [])
    expected = build_azu_base_files(wf_root, packs=eff_packs)
    if selected_files is not None:
        prev_manifest = read_target_azu_base_manifest(target)
        prev_hashes = prev_manifest.get("files") if isinstance(prev_manifest.get("files"), dict) else {}
        allow = set(selected_files) | {"tools/_azu_base/manifest.json"}
        if "tools/_azu_base/manifest.json" in expected:
            m_obj = json.loads(expected["tools/_azu_base/manifest.json"])
            new_hashes = m_obj.get("files") or {}
            merged_hashes = {}
            for fname, hval in new_hashes.items():
                rel_k = f"tools/_azu_base/{fname}"
                if rel_k in allow:
                    merged_hashes[fname] = hval
                elif fname in prev_hashes:
                    merged_hashes[fname] = prev_hashes[fname]
            m_obj["files"] = merged_hashes
            expected["tools/_azu_base/manifest.json"] = json.dumps(m_obj, ensure_ascii=False, indent=2) + "\n"
        expected = {k: v for k, v in expected.items() if k in allow}
    report = diff_utils.diff_file_map(target, expected)
    changed = report["changed_files"]
    backup_dir = _backup_existing_files(target, changed)
    written: list[str] = []
    for rel in changed:
        dest = (target / rel).resolve()
        dest.relative_to(target)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(expected[rel], encoding="utf-8", newline="\n")
        written.append(rel)
    return {
        "ok": True,
        "target_dir": str(target),
        "base_version": get_latest_azu_base_version(wf_root),
        "written": written,
        "backup_dir": backup_dir,
    }


def list_scaffolder_backups(target_dir: Path | str) -> list[dict]:
    """List scaffolder backup snapshots under <target>/.azu-backups/scaffolder_* newest first."""
    if _shared_lib is not None:
        return _shared_lib.list_backups(target_dir, prefix=BACKUP_PREFIX)
    target = Path(target_dir).expanduser().resolve()
    broot = target / ".azu-backups"
    if not broot.is_dir():
        return []
    out: list[dict] = []
    for child in sorted(broot.iterdir(), key=lambda p: p.name, reverse=True):
        if not child.is_dir() or not child.name.startswith(BACKUP_PREFIX):
            continue
        files = sorted(
            p.relative_to(child).as_posix()
            for p in child.rglob("*")
            if p.is_file()
        )
        if not files:
            continue
        out.append({
            "id": child.name,
            "rel_dir": f".azu-backups/{child.name}",
            "file_count": len(files),
            "files": files,
        })
    return out


def _resolve_backup_dir(target: Path, backup_id: str) -> Path:
    try:
        from tools import backup_store as _bs
    except ImportError:
        import backup_store as _bs  # type: ignore[no-redef]
    return _bs.resolve_backup_dir(target, backup_id, prefix=BACKUP_PREFIX)


def preview_restore_backup(target_dir: Path | str, backup_id: str) -> dict:
    """Preview unified diff between current target files and a scaffolder backup snapshot."""
    if _shared_lib is not None:
        return _shared_lib.preview_restore_backup(target_dir, backup_id, prefix=BACKUP_PREFIX)
    target = Path(target_dir).expanduser().resolve()
    bdir = _resolve_backup_dir(target, backup_id)
    expected: dict[str, str] = {}
    for fp in sorted(bdir.rglob("*")):
        if fp.is_file():
            rel = fp.relative_to(bdir).as_posix()
            expected[rel] = fp.read_text(encoding="utf-8", errors="replace")
    report = diff_utils.diff_file_map(target, expected)
    return {
        "ok": True,
        "target_dir": str(target),
        "backup_id": backup_id,
        **report,
    }


def restore_scaffolder_backup(target_dir: Path | str, backup_id: str) -> dict:
    """Restore files from a scaffolder backup snapshot back into the target project."""
    if _shared_lib is not None:
        return _shared_lib.restore_backup(target_dir, backup_id, prefix=BACKUP_PREFIX, keep=5)
    target = Path(target_dir).expanduser().resolve()
    bdir = _resolve_backup_dir(target, backup_id)
    restored: list[str] = []
    for fp in sorted(bdir.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(bdir).as_posix()
        dest = (target / rel).resolve()
        dest.relative_to(target)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fp, dest)
        restored.append(rel)
    return {
        "ok": True,
        "target_dir": str(target),
        "backup_id": backup_id,
        "restored": restored,
    }


def register_tool_tracking(
    target_dir: Path | str,
    tool_id: str,
    name: str = "",
    *,
    include_bat: bool = False,
    wf_root: Path = WF_ROOT,
) -> dict:
    """Register an existing tools/<tool_id> folder into VersionLogEngine and optionally create start_<id>.bat."""
    target = _resolve_target_dir(target_dir)
    clean_id = str(tool_id or "").strip()
    tool_dir = target / "tools" / clean_id
    if not clean_id or not tool_dir.is_dir():
        raise FileNotFoundError(f"Tool directory not found: tools/{clean_id}")
    clean_name = str(name or clean_id.replace("_", " ").title()).strip()

    eng = _make_version_engine(target, wf_root)
    eng.upsert_item({
        "id": clean_id,
        "name": clean_name,
        "category": "tool",
        "paths": [f"tools/{clean_id}"],
    })

    bat_written = None
    if include_bat:
        bat_rel = f"tools/{clean_id}/start_{clean_id}.bat"
        bat_path = target / bat_rel
        if not bat_path.is_file():
            py_candidates = sorted(p.stem for p in tool_dir.glob("*.py") if p.name != "__init__.py")
            mod_stem = clean_id if clean_id in py_candidates else (py_candidates[0] if py_candidates else clean_id)
            bat_content = render_standard_bat(f"-m tools.{clean_id}.{mod_stem}", chdir_rel="..\\..")
            bat_path.write_bytes(bat_content.encode("utf-8"))
            bat_written = bat_rel

    return {
        "ok": True,
        "target_dir": str(target),
        "tool_id": clean_id,
        "version_registered": True,
        "bat_written": bat_written,
    }


def _build_tool_bat_content(target: Path, clean_id: str) -> tuple[str, str]:
    tool_dir = (target / "tools" / clean_id).resolve()
    tool_dir.relative_to(target)
    if not clean_id or not tool_dir.is_dir():
        raise FileNotFoundError(f"Tool directory not found: tools/{clean_id}")
    py_candidates = sorted(p.stem for p in tool_dir.glob("*.py") if p.name != "__init__.py")
    mod_stem = clean_id if clean_id in py_candidates else (py_candidates[0] if py_candidates else clean_id)
    bat_rel = f"tools/{clean_id}/start_{clean_id}.bat"
    bat_content = render_standard_bat(f"-m tools.{clean_id}.{mod_stem}", chdir_rel=r"..\..")
    return bat_rel, bat_content


def preview_create_tool_bat(target_dir: Path | str, tool_id: str) -> dict:
    """Preview unified diff for generating tools/<tool_id>/start_<tool_id>.bat."""
    target = _resolve_target_dir(target_dir)
    bat_rel, bat_content = _build_tool_bat_content(target, str(tool_id or "").strip())
    report = diff_utils.diff_file_map(target, {bat_rel: bat_content})
    return {"ok": True, "target_dir": str(target), "bat_rel": bat_rel, **report}


def create_tool_bat(target_dir: Path | str, tool_id: str) -> dict:
    """Write tools/<tool_id>/start_<tool_id>.bat (with backup if overwriting)."""
    target = _resolve_target_dir(target_dir)
    bat_rel, bat_content = _build_tool_bat_content(target, str(tool_id or "").strip())
    backup_dir = _backup_existing_files(target, [bat_rel])
    dest = (target / bat_rel).resolve()
    dest.relative_to(target)
    dest.write_bytes(bat_content.encode("utf-8"))
    return {"ok": True, "target_dir": str(target), "bat_written": bat_rel, "backup_dir": backup_dir}


def _compute_updated_tracking_config(eng: VersionLogEngine, changes: list[dict]) -> tuple[dict, list[str], list[str]]:
    import copy
    cfg = copy.deepcopy(eng.load_config())
    items = list(cfg.get("items") or [])
    added_ids: list[str] = []
    removed_ids: list[str] = []

    for ch in (changes or []):
        cid = str(ch.get("id") or "").strip()
        if not cid:
            continue
        want_tracked = bool(ch.get("tracked"))
        rel_dir = f"tools/{cid}"
        cname = str(ch.get("name") or cid.replace("_", " ").title()).strip()

        existing_idx = next(
            (i for i, it in enumerate(items)
             if str(it.get("id") or "") == cid
             or rel_dir in [str(p).replace("\\", "/").strip("/") for p in (it.get("paths") or [])]),
            None,
        )
        if want_tracked and existing_idx is None:
            items.append({
                "id": cid,
                "name": cname,
                "category": "tool",
                "paths": [rel_dir],
            })
            added_ids.append(cid)
        elif not want_tracked and existing_idx is not None:
            removed_id = str(items[existing_idx].get("id") or cid)
            items.pop(existing_idx)
            removed_ids.append(removed_id)

    cfg["items"] = items
    return cfg, added_ids, removed_ids


def preview_tracking_changes(target_dir: Path | str, changes: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Dry-run diff preview for batch adding/removing tool tracking in config/projects/<slug>.json."""
    target = _resolve_target_dir(target_dir)
    eng = _make_version_engine(target, wf_root)
    old_text = eng.config_path.read_text(encoding="utf-8") if eng.config_path.is_file() else None
    new_cfg, added_ids, removed_ids = _compute_updated_tracking_config(eng, changes)
    new_text = json.dumps(new_cfg, ensure_ascii=False, indent=2) + "\n"
    rel_path = f"config/projects/{eng.config_path.name}"
    entry = diff_utils.build_unified_diff(old_text, new_text, rel_path)
    has_changes = bool(entry["has_changes"] and (added_ids or removed_ids))
    return {
        "ok": True,
        "target_dir": str(target),
        "config_rel": rel_path,
        "added_ids": added_ids,
        "removed_ids": removed_ids,
        "has_changes": has_changes,
        "changed_count": 1 if has_changes else 0,
        "added_total": entry["added"] if has_changes else 0,
        "removed_total": entry["removed"] if has_changes else 0,
        "files": [entry] if has_changes else [],
    }


def apply_tracking_changes(target_dir: Path | str, changes: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Apply batch add/remove tool tracking changes to VersionLogEngine config."""
    target = _resolve_target_dir(target_dir)
    eng = _make_version_engine(target, wf_root)
    new_cfg, added_ids, removed_ids = _compute_updated_tracking_config(eng, changes)
    if added_ids or removed_ids:
        eng.save_config(new_cfg)
    return {
        "ok": True,
        "target_dir": str(target),
        "config_rel": f"config/projects/{eng.config_path.name}",
        "added_ids": added_ids,
        "removed_ids": removed_ids,
    }


def _parse_bat_launch_args(tool_dir: Path) -> list[str] | None:
    """Parse `python -m <mod> [args...]` from start_*.bat (or any .bat) in tool_dir."""
    bats = sorted(tool_dir.glob("start_*.bat")) + [
        p for p in sorted(tool_dir.glob("*.bat")) if not p.name.startswith("start_")
    ]
    for bp in bats:
        txt = bp.read_text(encoding="utf-8", errors="ignore")
        for line in txt.splitlines():
            m = re.search(r"(?:python|py\s+-3)\s+(-m\s+\S+.*)$", line.strip(), flags=re.IGNORECASE)
            if not m:
                continue
            raw_args = m.group(1).strip()
            try:
                parts = shlex.split(raw_args, posix=False)
            except ValueError:
                parts = raw_args.split()
            cleaned = [p.strip('"') for p in parts if p and not p.startswith("%")]
            if len(cleaned) >= 2 and cleaned[0] == "-m":
                return cleaned
    return None


def launch_project_tool(target_dir: Path | str, tool_id: str) -> dict:
    """Launch an existing local tool under <target>/tools/<tool_id>/ using its .bat command or web entry."""
    target = _resolve_target_dir(target_dir)
    clean_id = str(tool_id or "").strip()
    tool_dir = (target / "tools" / clean_id).resolve()
    tool_dir.relative_to(target)
    if not tool_dir.is_dir():
        raise FileNotFoundError(f"Tool directory not found: tools/{clean_id}")

    bat_args = _parse_bat_launch_args(tool_dir)
    if bat_args:
        cmd = [sys.executable, *bat_args]
        label = " ".join(bat_args[1:])
    else:
        py_candidates = sorted(p.stem for p in tool_dir.glob("*.py") if p.name != "__init__.py")
        if not py_candidates:
            raise FileNotFoundError(f"No runnable .py entry file found under tools/{clean_id}/")
        mod_stem = None
        for cand in (f"{clean_id}_web", clean_id):
            if cand in py_candidates:
                mod_stem = cand
                break
        if not mod_stem:
            for cand in py_candidates:
                src = (tool_dir / f"{cand}.py").read_text(encoding="utf-8", errors="ignore")
                if any(k in src for k in ("serve_tool(", "HTTPServer", "ThreadingHTTPServer", "web_server")):
                    mod_stem = cand
                    break
        mod_stem = mod_stem or py_candidates[0]
        cmd = [sys.executable, "-m", f"tools.{clean_id}.{mod_stem}"]
        label = f"tools.{clean_id}.{mod_stem}"

    env = os.environ.copy()
    env.pop("AZUSTOCK_NO_BROWSER", None)
    env["PYTHONUTF8"] = "1"
    log_fp = tempfile.TemporaryFile(mode="w+b")
    popen_kwargs: dict = {
        "cwd": str(target),
        "env": env,
        "stdout": log_fp,
        "stderr": subprocess.STDOUT,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(cmd, **popen_kwargs)
        time.sleep(0.45)
        rc = proc.poll()
        if rc is not None:
            log_fp.seek(0)
            out = log_fp.read(1200).decode("utf-8", errors="replace").strip()
            snippet = out.splitlines()[-1] if out else "No output (may be a non-web CLI script or missing arguments)"
            raise RuntimeError(f"Tool exited immediately (exit={rc}): {snippet}")
    finally:
        log_fp.close()

    return {
        "ok": True,
        "target_dir": str(target),
        "tool_id": clean_id,
        "module": label,
        "pid": proc.pid,
    }

def scaffold_tool_to_project(
    target_dir: Path | str,
    tool_id: str,
    name: str,
    *,
    desc: str = "",
    tag: str = "Tool",
    port: int = 8780,
    include_bat: bool = True,
    overwrite_base: bool = True,
    overwrite_tool: bool = False,
    register_version: bool = True,
    wf_root: Path = WF_ROOT,
) -> dict:
    target = _resolve_target_dir(target_dir)

    clean_id = str(tool_id or "").strip().lower()
    clean_name = str(name or clean_id).strip()
    files = build_new_tool_scaffold(
        clean_id, clean_name, desc=desc, port=port, include_bat=include_bat, wf_root=wf_root
    )
    to_write: list[tuple[str, str]] = []
    skipped: list[str] = []
    for rel, content in files.items():
        dest = (target / rel).resolve()
        dest.relative_to(target)
        is_base = rel.startswith("tools/_azu_base/")
        can_write = overwrite_base if is_base else overwrite_tool
        if dest.exists() and not can_write:
            skipped.append(rel)
            continue
        to_write.append((rel, content))

    hub_updated = False
    hub_plan = _plan_hub_config_update(target, clean_id, clean_name, tag, port, desc)
    if hub_plan is not None:
        hub_rel, hub_next = hub_plan
        to_write.append((hub_rel, hub_next))
        hub_updated = True

    will_change = diff_utils.diff_file_map(target, dict(to_write))["changed_files"]
    backup_dir = _backup_existing_files(target, will_change)

    written: list[str] = []
    for rel, content in to_write:
        dest = (target / rel).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".bat"):
            dest.write_bytes(content.encode("utf-8"))
        else:
            dest.write_text(content, encoding="utf-8", newline="\n")
        written.append(rel)

    version_registered = False
    if register_version:
        eng = _make_version_engine(target, wf_root)
        eng.upsert_item({
            "id": clean_id,
            "name": clean_name,
            "category": "tool",
            "paths": [f"tools/{clean_id}"],
        })
        version_registered = True

    return {
        "ok": True,
        "target_dir": str(target),
        "tool_id": clean_id,
        "written": written,
        "skipped": skipped,
        "backup_dir": backup_dir,
        "hub_updated": hub_updated,
        "version_registered": version_registered,
        "base_version": get_latest_azu_base_version(wf_root),
    }


def _inspect_single_tool_dir(
    child: Path,
    hub_meta: dict[str, dict],
    tracked_by_id: dict[str, dict],
    tracked_by_rel: dict[str, dict],
) -> dict | None:
    """Inspect a single tools/<id>/ directory and return its descriptor dict, or None if not a tool."""
    py_files = sorted(p.name for p in child.glob("*.py") if p.name != "__init__.py")
    html_files = sorted(p.name for p in child.glob("*.html"))
    bat_files = sorted(p.name for p in child.glob("*.bat"))
    if not py_files and not html_files:
        return None
    uses_base = False
    has_web_entry = False
    detected_port: int | None = None
    for pf in py_files:
        src = (child / pf).read_text(encoding="utf-8", errors="ignore")
        if "_azu_base" in src or "serve_tool(" in src:
            uses_base = True
            has_web_entry = True
        elif any(k in src for k in ("HTTPServer", "ThreadingHTTPServer", "web_server")):
            has_web_entry = True
        pm = re.search(r"default_port\s*=\s*(\d+)", src)
        if pm:
            detected_port = int(pm.group(1))
    if not html_files and not bat_files and not has_web_entry and child.name not in hub_meta:
        return None
    hm = hub_meta.get(child.name, {})
    final_port = int(hm["port"]) if hm.get("port") else detected_port
    rel_dir = f"tools/{child.name}"
    tracked = tracked_by_id.get(child.name) or tracked_by_rel.get(rel_dir)
    vinfo = (tracked or {}).get("version_info") or {}
    return {
        "id": child.name,
        "name": str(hm.get("name") or (tracked or {}).get("name") or child.name.replace("_", " ").title()),
        "tag": str(hm.get("tag") or "Tool"),
        "desc": str(hm.get("desc") or ""),
        "port": final_port,
        "rel_dir": rel_dir,
        "abs_dir": str(child),
        "py_files": py_files,
        "html_files": html_files,
        "bat_files": bat_files,
        "uses_azu_base": uses_base,
        "in_hub_config": child.name in hub_meta,
        "is_tracked": bool(tracked),
        "version": str(vinfo.get("version") or ""),
        "version_status": str(vinfo.get("status") or ("untracked" if not tracked else "unknown")),
    }


def list_project_tools(target_dir: Path | str, *, wf_root: Path = WF_ROOT) -> dict:
    """Scan existing tools under target/tools/, their versions, ports, backups, and base update status."""
    target = _resolve_target_dir(target_dir)
    tools_dir = target / "tools"
    base_dir = tools_dir / "_azu_base"
    has_base = base_dir.is_dir()
    uses_dynamic_bridge = (not has_base) and has_dynamic_azu_bridge(target, wf_root)
    latest_base_version = get_latest_azu_base_version(wf_root)
    manifest = read_target_azu_base_manifest(target)
    current_base_version = str(manifest.get("base_version") or ("Legacy (no manifest)" if has_base else ""))

    base_outdated = False
    base_changed_files: list[str] = []
    if has_base:
        diff_res = diff_utils.diff_file_map(target, build_azu_base_files(wf_root, packs=manifest.get("packs") or []))
        base_outdated = bool(diff_res["has_changes"])
        base_changed_files = list(diff_res["changed_files"])

    tracked_by_id: dict[str, dict] = {}
    tracked_by_rel: dict[str, dict] = {}
    site_version = ""
    try:
        eng = _make_version_engine(target, wf_root)
        state = eng.resolve_all()
        site_version = str(state.get("site_version") or state.get("latest_tag") or "")
        for it in (state.get("items") or []):
            iid = str(it.get("id") or "")
            if iid:
                tracked_by_id[iid] = it
            for p in (it.get("paths") or []):
                norm_p = str(p).replace("\\", "/").strip("/")
                if norm_p:
                    tracked_by_rel[norm_p] = it
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        pass

    skip_dirs = {"_azu_base", "__pycache__", "common", "tests", "test", "assets", ".backups", ".cache"}
    hub_meta: dict[str, dict] = {}
    hub_cfg = tool_runtime.resolve_azu_file(target, "hub_config.json")
    if hub_cfg.is_file():
        try:
            for item in (json.loads(hub_cfg.read_text(encoding="utf-8-sig")).get("tools") or []):
                if isinstance(item, dict) and item.get("id"):
                    hub_meta[str(item["id"])] = item
        except (OSError, ValueError):
            pass

    items: list[dict] = []
    used_ports_set: set[int] = set()
    if tools_dir.is_dir():
        for child in sorted(tools_dir.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir() or child.name.startswith(".") or child.name in skip_dirs:
                continue
            item = _inspect_single_tool_dir(child, hub_meta, tracked_by_id, tracked_by_rel)
            if item is None:
                continue
            if item["port"]:
                used_ports_set.add(item["port"])
            items.append(item)

    next_port = 8780
    while next_port in used_ports_set:
        next_port += 1

    return {
        "ok": True,
        "target_dir": str(target),
        "site_version": site_version,
        "has_azu_base": has_base,
        "uses_dynamic_bridge": uses_dynamic_bridge,
        "base_outdated": base_outdated,
        "current_base_version": current_base_version,
        "installed_packs": [p for p in (manifest.get("packs") or []) if p in OPTIONAL_PACKS],
        "available_packs": list(OPTIONAL_PACKS.keys()),
        "latest_base_version": latest_base_version,
        "base_changed_count": len(base_changed_files),
        "base_changed_files": base_changed_files,
        "used_ports": sorted(used_ports_set),
        "next_suggested_port": next_port,
        "backups": list_scaffolder_backups(target),
        "tools": items,
    }


def check_all_tracked_bases(repos: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Batch-check tools/_azu_base/ status across all tracked repositories."""
    latest_ver = get_latest_azu_base_version(wf_root)
    expected = build_azu_base_files(wf_root)
    rows: list[dict] = []
    outdated_count = 0
    for r in (repos or []):
        tdir = str(r.get("target_dir") or "").strip()
        rname = str(r.get("repo_name") or Path(tdir).name or tdir)
        if not tdir:
            continue
        tp = Path(tdir).expanduser()
        if not tp.is_dir():
            rows.append({
                "repo_name": rname,
                "target_dir": tdir,
                "exists": False,
                "has_azu_base": False,
                "base_outdated": False,
                "current_base_version": "",
                "base_changed_count": 0,
            })
            continue
        has_base = (tp / "tools" / "_azu_base").is_dir()
        uses_bridge = (not has_base) and has_dynamic_azu_bridge(tp, wf_root)
        manifest = read_target_azu_base_manifest(tp) if has_base else {}
        cur_ver = str(manifest.get("base_version") or ("Legacy (no manifest)" if has_base else ("Dynamic bridge (../azu-workflows)" if uses_bridge else "Not installed")))
        changed_count = 0
        outdated = False
        if has_base:
            repo_packs = manifest.get("packs") if isinstance(manifest.get("packs"), list) else []
            repo_expected = build_azu_base_files(wf_root, packs=repo_packs) if repo_packs else expected
            d = diff_utils.diff_file_map(tp, repo_expected)
            outdated = bool(d["has_changes"])
            changed_count = int(d["changed_count"])
            if outdated:
                outdated_count += 1
        rows.append({
            "repo_name": rname,
            "target_dir": str(tp.resolve()),
            "exists": True,
            "has_azu_base": has_base,
            "uses_dynamic_bridge": uses_bridge,
            "base_outdated": outdated,
            "current_base_version": cur_ver,
            "base_changed_count": changed_count,
        })
    return {
        "ok": True,
        "latest_base_version": latest_ver,
        "outdated_count": outdated_count,
        "repos": rows,
    }


def preview_sync_all_bases(repos: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Preview combined tools/_azu_base/ diffs across all tracked repos needing import or update."""
    latest_ver = get_latest_azu_base_version(wf_root)
    expected = build_azu_base_files(wf_root)
    all_files: list[dict] = []
    target_repos: list[dict] = []
    added_total = 0
    removed_total = 0
    will_backup_count = 0

    for r in (repos or []):
        tdir = str(r.get("target_dir") or "").strip()
        rname = str(r.get("repo_name") or Path(tdir).name or tdir)
        if not tdir:
            continue
        tp = Path(tdir).expanduser()
        if not tp.is_dir():
            continue
        has_base = (tp / "tools" / "_azu_base").is_dir()
        if (not has_base) and has_dynamic_azu_bridge(tp, wf_root):
            continue
        repo_manifest = read_target_azu_base_manifest(tp) if has_base else {}
        repo_packs = repo_manifest.get("packs") if isinstance(repo_manifest.get("packs"), list) else []
        repo_expected = build_azu_base_files(wf_root, packs=repo_packs) if repo_packs else expected
        diff_res = diff_utils.diff_file_map(tp, repo_expected)
        if not diff_res["has_changes"]:
            continue
        target_repos.append({"repo_name": rname, "target_dir": str(tp.resolve()), "changed_count": diff_res["changed_count"]})
        added_total += diff_res["added_total"]
        removed_total += diff_res["removed_total"]
        for f in diff_res["files"]:
            if (tp / f["rel_path"]).is_file():
                will_backup_count += 1
            all_files.append({**f, "rel_path": f"[{rname}] {f['rel_path']}"})

    return {
        "ok": True,
        "latest_base_version": latest_ver,
        "target_count": len(target_repos),
        "target_repos": target_repos,
        "has_changes": bool(all_files),
        "changed_count": len(all_files),
        "added_total": added_total,
        "removed_total": removed_total,
        "will_backup_count": will_backup_count,
        "files": all_files,
    }


def sync_all_tracked_bases(repos: list[dict], *, wf_root: Path = WF_ROOT) -> dict:
    """Import or update tools/_azu_base/ across all existing tracked repos (with automatic backup)."""
    latest_ver = get_latest_azu_base_version(wf_root)
    results: list[dict] = []
    for r in (repos or []):
        tdir = str(r.get("target_dir") or "").strip()
        rname = str(r.get("repo_name") or Path(tdir).name or tdir)
        if not tdir:
            continue
        tp = Path(tdir).expanduser()
        if not tp.is_dir():
            continue
        if (not (tp / "tools" / "_azu_base").is_dir()) and has_dynamic_azu_bridge(tp, wf_root):
            continue
        res = sync_azu_base_to_project(tp, wf_root=wf_root)
        if res["written"]:
            results.append({
                "repo_name": rname,
                "target_dir": res["target_dir"],
                "written_count": len(res["written"]),
                "backup_dir": res.get("backup_dir"),
            })
    return {
        "ok": True,
        "base_version": latest_ver,
        "updated_count": len(results),
        "results": results,
    }




PROJECT_HUB_BAT_TEMPLATE = r"""@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
for %%I in ("%~dp0.") do set "PROJECT_ROOT=%%~fI"
set "AZU_WF_DIR=%AZU_WORKFLOWS_DIR%"

if not defined AZU_WF_DIR (
    if exist "%USERPROFILE%\.azu_workflows_path" (
        set /p AZU_WF_DIR=<"%USERPROFILE%\.azu_workflows_path"
    )
)
if defined AZU_WF_DIR (
    if not exist "%AZU_WF_DIR%\tools\project_hub.py" set "AZU_WF_DIR="
)
if not defined AZU_WF_DIR (
    if exist "{wf_abs}\tools\project_hub.py" (
        set "AZU_WF_DIR={wf_abs}"
    ) else if exist "%~dp0..\azu-workflows\tools\project_hub.py" (
        set "AZU_WF_DIR=%~dp0..\azu-workflows"
    ) else if exist "%~dp0..\azu-workflow\tools\project_hub.py" (
        set "AZU_WF_DIR=%~dp0..\azu-workflow"
    )
)

if not exist "%AZU_WF_DIR%\tools\project_hub.py" (
    echo [ERROR] azu-workflows directory not found. Run azu-workflows Hub once or set AZU_WORKFLOWS_DIR.
    pause
    exit /b 1
)

set "AZU_PY="
if exist "%PROJECT_ROOT%\.azuworkflows\.azu_python" (
    set /p AZU_PY=<"%PROJECT_ROOT%\.azuworkflows\.azu_python"
) else if exist "%PROJECT_ROOT%\tools\.azu_python" (
    set /p AZU_PY=<"%PROJECT_ROOT%\tools\.azu_python"
)
if defined AZU_PY (
    if not exist "%AZU_PY%" set "AZU_PY="
)
if not defined AZU_PY (
    if exist "%PROJECT_ROOT%\.venv\Scripts\python.exe" set "AZU_PY=%PROJECT_ROOT%\.venv\Scripts\python.exe"
)
if not defined AZU_PY (
    if exist "%PROJECT_ROOT%\venv\Scripts\python.exe" set "AZU_PY=%PROJECT_ROOT%\venv\Scripts\python.exe"
)

if defined AZU_PY (
    "%AZU_PY%" "%AZU_WF_DIR%\tools\project_hub.py" --root "%PROJECT_ROOT%" %*
) else (
    where py >nul 2>nul
    if %ERRORLEVEL%==0 (
        py -3 "%AZU_WF_DIR%\tools\project_hub.py" --root "%PROJECT_ROOT%" %*
    ) else (
        python "%AZU_WF_DIR%\tools\project_hub.py" --root "%PROJECT_ROOT%" %*
    )
)
if errorlevel 1 pause
endlocal
"""


def _scaffold_tool_args(target_dir: str, data: dict, wf_root: Path) -> tuple[tuple, dict]:
    return (
        (target_dir, str(data.get("tool_id") or "").strip(), str(data.get("name") or "").strip()),
        {
            "desc": str(data.get("desc") or "").strip(),
            "tag": str(data.get("tag") or "Tool").strip(),
            "port": int(data.get("port") or 8780),
            "include_bat": bool(data.get("include_bat", True)),
            "overwrite_base": bool(data.get("overwrite_base", True)),
            "overwrite_tool": bool(data.get("overwrite_tool", False)),
            "wf_root": wf_root,
        },
    )


def _attach_registry_repos(res: dict, load_registry_status_fn) -> dict:
    if callable(load_registry_status_fn):
        res["repos"] = load_registry_status_fn()
    return res


def handle_scaffolder_post(
    path: str,
    data: dict,
    *,
    wf_root: Path = WF_ROOT,
    load_registry_fn=None,
    load_registry_status_fn=None,
) -> tuple[int, dict] | None:
    """Unified POST dispatcher for /api/scaffold-* endpoints (used by init_workflow)."""
    if not path.startswith("/api/scaffold-"):
        return None
    target_dir = str(data.get("target_dir") or "").strip()
    tool_id = str(data.get("tool_id") or "").strip()
    backup_id = str(data.get("backup_id") or "").strip()
    packs = data.get("packs") if isinstance(data.get("packs"), list) else None
    sel_files = data.get("selected_files") if isinstance(data.get("selected_files"), list) else None
    repos = load_registry_fn() if callable(load_registry_fn) else []

    def _run_tool(fn, *, attach_repos: bool = False) -> dict:
        args, kwargs = _scaffold_tool_args(target_dir, data, wf_root)
        res = fn(*args, **kwargs)
        return _attach_registry_repos(res, load_registry_status_fn) if attach_repos else res

    routes = {
        "/api/scaffold-tool/preview": lambda: _run_tool(preview_scaffold_tool),
        "/api/scaffold-tool": lambda: _run_tool(scaffold_tool_to_project, attach_repos=True),
        "/api/scaffold-tool/register": lambda: register_tool_tracking(
            target_dir, tool_id, str(data.get("name") or "").strip(),
            include_bat=bool(data.get("include_bat", False)), wf_root=wf_root,
        ),
        "/api/scaffold-tracking/preview": lambda: preview_tracking_changes(target_dir, data.get("changes") or [], wf_root=wf_root),
        "/api/scaffold-tracking/apply": lambda: apply_tracking_changes(target_dir, data.get("changes") or [], wf_root=wf_root),
        "/api/scaffold-bat/preview": lambda: preview_create_tool_bat(target_dir, tool_id),
        "/api/scaffold-bat/create": lambda: create_tool_bat(target_dir, tool_id),
        "/api/scaffold-tool/launch": lambda: launch_project_tool(target_dir, tool_id),
        "/api/scaffold-base/preview": lambda: preview_sync_azu_base(target_dir, wf_root=wf_root, packs=packs),
        "/api/scaffold-base/sync": lambda: _attach_registry_repos(
            sync_azu_base_to_project(target_dir, wf_root=wf_root, packs=packs, selected_files=sel_files),
            load_registry_status_fn,
        ),
        "/api/scaffold-base/check-all": lambda: check_all_tracked_bases(repos, wf_root=wf_root),
        "/api/scaffold-base/preview-all": lambda: preview_sync_all_bases(repos, wf_root=wf_root),
        "/api/scaffold-base/sync-all": lambda: _attach_registry_repos(
            sync_all_tracked_bases(repos, wf_root=wf_root), load_registry_status_fn,
        ),
        "/api/scaffold-backups/preview": lambda: preview_restore_backup(target_dir, backup_id),
        "/api/scaffold-backups/restore": lambda: restore_scaffolder_backup(target_dir, backup_id),
    }
    handler = routes.get(path)
    if handler is None:
        return None
    try:
        return 200, handler()
    except Exception as exc:
        return 400, {"ok": False, "error": str(exc)}



def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Scaffold a new AZUSTOCK local web tool using the shared base runtime.")
    ap.add_argument("target", type=Path, help="Target project root directory")
    ap.add_argument("--id", required=True, dest="tool_id", help="Tool ID (snake_case, e.g. asset_manager)")
    ap.add_argument("--name", required=True, help="Display name of the tool")
    ap.add_argument("--desc", default="", help="Short description")
    ap.add_argument("--tag", default="Tool", help="Short category tag")
    ap.add_argument("--port", type=int, default=8780, help="Default local port")
    ap.add_argument("--no-bat", action="store_true", help="Skip generating start_<id>.bat")
    ap.add_argument("--overwrite-tool", action="store_true", help="Overwrite existing tool files")
    args = ap.parse_args(argv)
    res = scaffold_tool_to_project(
        args.target,
        args.tool_id,
        args.name,
        desc=args.desc,
        tag=args.tag,
        port=args.port,
        include_bat=not args.no_bat,
        overwrite_tool=args.overwrite_tool,
    )
    print(f"[OK] Scaffolded tool {res['tool_id']} in {res['target_dir']}")
    if res.get("backup_dir"):
        print(f"  [BACKUP] {res['backup_dir']}")
    for p in res["written"]:
        print(f"  [WRITTEN] {p}")
    for p in res["skipped"]:
        print(f"  [SKIPPED] {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
