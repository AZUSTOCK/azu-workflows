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

BASE_ASSET_FILES = (
    "tool_runtime.py",
    "diff_utils.py",
    "json_utils.py",
    "backup_store.py",
    "base_ui.css",
    "shared_ui.js",
    "diff_ui.js",
    "svgs.json",
    "i18n_packs.json",
)

OPTIONAL_PACKS: dict[str, tuple[str, ...]] = {
    "build_cache": ("build_cache.py",),
    "frontend_bundle": ("bundle_frontend.py",),
    "markdown_ui": ("markdown.js",),
    "i18n_studio": ("i18n_studio.py", "i18n_studio.html"),
    "exif_inspector": ("exif_inspector.py", "exif_inspector.html"),
    "text_inspector": ("text_inspector.py", "text_inspector.html"),
}


def _sha256_short(text: str) -> str:
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def _resolve_target_dir(target_dir: Path | str) -> Path:
    """Resolve and validate that target_dir is an existing directory."""
    target = Path(target_dir).expanduser().resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"目標專案目錄不存在：{target}")
    return target


def _make_version_engine(target: Path, wf_root: Path = WF_ROOT) -> VersionLogEngine:
    return VersionLogEngine(target, config_store_dir=Path(wf_root).resolve() / "config" / "projects")


def get_latest_azu_base_version(wf_root: Path = WF_ROOT) -> str:
    """Resolve the current version label of tools/_azu_base from azu-workflows."""
    root = Path(wf_root).resolve()
    try:
        vinfo = tool_runtime.resolve_repo_versions(
            root,
            {"base": [f"tools/{f}" for f in BASE_ASSET_FILES]},
        )
        base_ver = (vinfo.get("targets") or {}).get("base", {}).get("version") or vinfo.get("site_version") or ""
        if base_ver:
            return str(base_ver)
    except Exception:
        pass
    return "0.0.0"


def has_dynamic_azu_bridge(target_dir: Path | str, wf_root: Path = WF_ROOT) -> bool:
    """Return True if target_dir is azu-workflows itself or dynamically bridges ../azu-workflows."""
    tp = Path(target_dir).expanduser().resolve()
    if tp == Path(wf_root).expanduser().resolve():
        return True
    bridge_file = tp / "tools" / "common" / "version_bridge.py"
    if bridge_file.is_file():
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
    except Exception:
        pass
    tool_runtime.prune_old_backups(target / ".azu-backups", rf"^{re.escape(BACKUP_PREFIX)}\d{{8}}_\d{{6}}.*$", keep=5)
    return backup_rel


def _plan_hub_config_update(
    target: Path,
    clean_id: str,
    clean_name: str,
    tag: str,
    port: int,
    desc: str,
) -> str | None:
    """Return updated tools/hub_config.json text if target has hub_config.json and lacks clean_id."""
    hub_cfg_path = target / "tools" / "hub_config.json"
    if not hub_cfg_path.is_file():
        return None
    try:
        hcfg = json.loads(hub_cfg_path.read_text(encoding="utf-8-sig"))
        tools_list = hcfg.setdefault("tools", [])
        if any(isinstance(t, dict) and t.get("id") == clean_id for t in tools_list):
            return None
        next_num = str(len(tools_list) + 1)
        tools_list.append({
            "id": clean_id,
            "num": next_num,
            "name": clean_name,
            "tag": tag or "工具",
            "mode": "subprocess",
            "module": f"tools.{clean_id}.{clean_id}",
            "port": int(port or 8780),
            "desc": desc or f"{clean_name} 本機互動工具",
            "paths": [f"tools/{clean_id}"],
        })
        return json.dumps(hcfg, ensure_ascii=False, indent=2) + "\n"
    except (OSError, ValueError):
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
    safe_desc = desc or "在此撰寫客製化互動功能；樣式、深淺色、SVG 圖示、Toast、Loading 與智慧關閉均由共用底座自動提供。"
    tpl = """<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="azu-base-ui" content="1" />
  <title>__NAME__</title>
</head>
<body>
  <header class="azu-topbar">
    <div class="azu-row">
      <strong style="font-size:15px;">__NAME__</strong>
      <span class="azu-pill" id="toolVersionPill">工具 …</span>
      <span class="azu-pill warn" id="dirtyPill" style="display:none;">尚未儲存（暫存中）</span>
    </div>
    <div class="azu-row">
      <button type="button" class="azu-btn small" id="themeBtn"><span data-svg="sun"></span><span>深／淺色</span></button>
      <button type="button" class="azu-btn small danger" id="closeBtn"><span data-svg="x"></span><span>關閉工具</span></button>
    </div>
  </header>

  <main class="azu-main">
    <section class="azu-card">
      <h2>客製功能工作區</h2>
      <p style="margin:0 0 12px;color:var(--muted);">__DESC__</p>
      <div class="azu-field">
        <label for="customInput">範例輸入</label>
        <input id="customInput" class="azu-input" placeholder="輸入任意內容測試後端 API…" />
      </div>
      <div class="azu-row">
        <button type="button" class="azu-btn primary" id="runActionBtn"><span data-svg="sparkle"></span><span>執行自訂動作</span></button>
      </div>
      <pre id="resultBox" style="margin:12px 0 0;padding:10px;border-radius:8px;background:var(--panel-2);border:1px solid var(--border);font-size:12px;overflow:auto;">等待執行…</pre>
    </section>
  </main>

  <script>
    document.getElementById('themeBtn').onclick = () => {
      if (window.azuToggleTheme) window.azuToggleTheme();
    };
    document.getElementById('closeBtn').onclick = async () => {
      try { await fetch('/api/shutdown', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); } catch {}
      document.body.innerHTML = '<div style="padding:32px;">已安全關閉工具，可關閉此分頁。</div>';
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
          title: '儲存前差異比對預覽',
          files: [{ rel_path: 'draft.txt', old_text: saveTracker ? saveTracker.getCleanSnapshot() : '', new_text: inputEl.value }],
          onConfirm: async () => {
            if (saveTracker) saveTracker.markClean();
            if (window.azuToast) window.azuToast('已確認儲存');
          },
        });
      });
    }
    document.getElementById('runActionBtn').onclick = async () => {
      try {
        const text = document.getElementById('customInput').value;
        const d = await window.azuFetch('/api/action', { method: 'POST', body: { text }, label: '執行自訂動作' });
        const result = document.getElementById('resultBox');
        result.translate = false;
        result.textContent = JSON.stringify(d, null, 2);
        if (window.azuToast) window.azuToast('執行完成');
      } catch {}
    };
  </script>
</body>
</html>
"""
    return tpl.replace("__NAME__", name).replace("__DESC__", safe_desc)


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
        raise ValueError("tool_id 必須為小寫英文開頭，僅含小寫英數與底線（2–41 字元），例如 my_tool。")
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
    tag: str = "工具",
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

    hub_next = _plan_hub_config_update(target, clean_id, clean_name, tag, port, desc)
    if hub_next is not None:
        will_write["tools/hub_config.json"] = hub_next
        will_backup.append("tools/hub_config.json")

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
    current_ver = str(manifest.get("base_version") or ("舊版（無 manifest）" if (target / "tools" / "_azu_base").is_dir() else "尚未導入"))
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
    bid = str(backup_id or "").strip()
    if not bid or "/" in bid or "\\" in bid or not bid.startswith(BACKUP_PREFIX):
        raise ValueError(f"無效的備份名稱：{backup_id}")
    bdir = (target / ".azu-backups" / bid).resolve()
    bdir.relative_to((target / ".azu-backups").resolve())
    if not bdir.is_dir():
        raise FileNotFoundError(f"找不到備份資料夾：{bid}")
    return bdir


def preview_restore_backup(target_dir: Path | str, backup_id: str) -> dict:
    """Preview unified diff between current target files and a scaffolder backup snapshot."""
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
        raise FileNotFoundError(f"找不到工具目錄：tools/{clean_id}")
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
        raise FileNotFoundError(f"找不到工具目錄：tools/{clean_id}")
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
        raise FileNotFoundError(f"找不到工具目錄：tools/{clean_id}")

    bat_args = _parse_bat_launch_args(tool_dir)
    if bat_args:
        cmd = [sys.executable, *bat_args]
        label = " ".join(bat_args[1:])
    else:
        py_candidates = sorted(p.stem for p in tool_dir.glob("*.py") if p.name != "__init__.py")
        if not py_candidates:
            raise FileNotFoundError(f"tools/{clean_id}/ 下找不到可執行的 .py 入口檔")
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
            snippet = out.splitlines()[-1] if out else "無輸出（可能為非網頁 CLI 腳本或缺少啟動參數）"
            raise RuntimeError(f"工具啟動後立即結束 (exit={rc})：{snippet}")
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
    tag: str = "工具",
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
    hub_next = _plan_hub_config_update(target, clean_id, clean_name, tag, port, desc)
    if hub_next is not None:
        to_write.append(("tools/hub_config.json", hub_next))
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


def list_project_tools(target_dir: Path | str, *, wf_root: Path = WF_ROOT) -> dict:
    """掃描目標專案 tools/ 下已建立的工具清單、個別版本、Port 使用情形、備份清單與底座更新狀態。"""
    target = _resolve_target_dir(target_dir)
    tools_dir = target / "tools"
    base_dir = tools_dir / "_azu_base"
    has_base = base_dir.is_dir()
    uses_dynamic_bridge = (not has_base) and has_dynamic_azu_bridge(target, wf_root)
    latest_base_version = get_latest_azu_base_version(wf_root)
    manifest = read_target_azu_base_manifest(target)
    current_base_version = str(manifest.get("base_version") or ("舊版（無 manifest）" if has_base else ""))

    base_outdated = False
    base_changed_files: list[str] = []
    if has_base:
        diff_res = diff_utils.diff_file_map(target, build_azu_base_files(wf_root))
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
    except Exception:
        pass

    skip_dirs = {"_azu_base", "__pycache__", "common", "tests", "test", "assets", ".backups", ".cache"}
    hub_meta: dict[str, dict] = {}
    hub_cfg = tools_dir / "hub_config.json"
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
            py_files = sorted(p.name for p in child.glob("*.py") if p.name != "__init__.py")
            html_files = sorted(p.name for p in child.glob("*.html"))
            bat_files = sorted(p.name for p in child.glob("*.bat"))
            if not py_files and not html_files:
                continue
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
            # Skip pure helper library directories (no HTML, no .bat, no web server, not in hub_config)
            if not html_files and not bat_files and not has_web_entry and child.name not in hub_meta:
                continue
            hm = hub_meta.get(child.name, {})
            final_port = int(hm["port"]) if hm.get("port") else detected_port
            if final_port:
                used_ports_set.add(final_port)
            rel_dir = f"tools/{child.name}"
            tracked = tracked_by_id.get(child.name) or tracked_by_rel.get(rel_dir)
            vinfo = (tracked or {}).get("version_info") or {}
            items.append({
                "id": child.name,
                "name": str(hm.get("name") or (tracked or {}).get("name") or child.name.replace("_", " ").title()),
                "tag": str(hm.get("tag") or "工具"),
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
            })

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
        cur_ver = str(manifest.get("base_version") or ("舊版（無 manifest）" if has_base else ("動態橋接 (../azu-workflows)" if uses_bridge else "尚未導入")))
        changed_count = 0
        outdated = False
        if has_base:
            d = diff_utils.diff_file_map(tp, expected)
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
        diff_res = diff_utils.diff_file_map(tp, expected)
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
if exist "%PROJECT_ROOT%\tools\.azu_python" (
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


def build_managed_template_files(target_dir: Path | str, wf_root: Path = WF_ROOT, *, include_project_hub_bat: bool = False) -> dict[str, str]:
    """Build expected managed template files (logs/_template/* and optional azu_project_hub.bat) for diff tracking."""
    target = _resolve_target_dir(target_dir)
    from scripts.version_log_studio import install_to_project as _itp
    logs_dir = "logs"
    if (target / "log").is_dir() and not (target / "logs").is_dir():
        logs_dir = "log"
    expected: dict[str, str] = {
        f"{logs_dir}/_template/detail.json": json.dumps(_itp.TEMPLATE_DETAIL, ensure_ascii=False, indent=2) + "\n",
        f"{logs_dir}/_template/update.md": _itp.TEMPLATE_UPDATE_MD,
        f"{logs_dir}/_template/LOG_CONVENTION.md": _itp.TEMPLATE_GUIDE_MD,
    }
    if include_project_hub_bat or (target / "azu_project_hub.bat").is_file():
        expected["azu_project_hub.bat"] = PROJECT_HUB_BAT_TEMPLATE.format(wf_abs=str(Path(wf_root).resolve()))
    return expected


def preview_sync_templates(target_dir: Path | str, wf_root: Path = WF_ROOT, *, include_project_hub_bat: bool = False) -> dict:
    """Compare target repo's logs/_template/* and optional azu_project_hub.bat against latest azu-workflows templates."""
    target = _resolve_target_dir(target_dir)
    expected = build_managed_template_files(target, wf_root=wf_root, include_project_hub_bat=include_project_hub_bat)
    report = diff_utils.diff_file_map(target, expected)
    will_backup = [rel for rel in report["changed_files"] if (target / rel).is_file()]
    return {
        "ok": True,
        "target_dir": str(target),
        "will_backup": will_backup,
        "will_backup_count": len(will_backup),
        **report,
    }


def apply_sync_templates(target_dir: Path | str, wf_root: Path = WF_ROOT, *, include_project_hub_bat: bool = False) -> dict:
    """Apply updated templates (logs/_template/* and optional azu_project_hub.bat) with automatic backup."""
    target = _resolve_target_dir(target_dir)
    expected = build_managed_template_files(target, wf_root=wf_root, include_project_hub_bat=include_project_hub_bat)
    report = diff_utils.diff_file_map(target, expected)
    if not report["has_changes"]:
        return {"ok": True, "written": [], "backup_dir": "", "changed_count": 0}
    to_write = {rel: expected[rel] for rel in report["changed_files"]}
    backup_dir = _backup_existing_files(target, list(to_write.keys()))
    for rel, content in to_write.items():
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".bat"):
            dest.write_bytes(content.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
        else:
            dest.write_text(content, encoding="utf-8", newline="\n")
    return {
        "ok": True,
        "target_dir": str(target),
        "written": sorted(to_write.keys()),
        "backup_dir": backup_dir,
        "changed_count": len(to_write),
    }


def launch_project_hub(target_dir: Path | str, wf_root: Path = WF_ROOT) -> dict:
    """Launch Universal Project Hub for a target repository in a background process."""
    target = _resolve_target_dir(target_dir)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    cmd = [sys.executable, str(Path(wf_root) / "tools" / "project_hub.py"), "--root", str(target)]
    proc = subprocess.Popen(cmd, cwd=str(wf_root), env=env)
    return {"ok": True, "pid": proc.pid, "target_dir": str(target)}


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
        if path == "/api/scaffolder/preview-templates":
            return preview_sync_templates(body.get("target_dir") or "", wf_root=wf_root, include_project_hub_bat=bool(body.get("include_project_hub_bat")))
        if path == "/api/scaffolder/apply-templates":
            return apply_sync_templates(body.get("target_dir") or "", wf_root=wf_root, include_project_hub_bat=bool(body.get("include_project_hub_bat")))
        if path == "/api/scaffolder/launch-project-hub":
            return launch_project_hub(body.get("target_dir") or "", wf_root=wf_root)
        return None
    target_dir = str(data.get("target_dir") or "").strip()
    try:
        if path == "/api/scaffold-tool/preview":
            return 200, preview_scaffold_tool(
                target_dir,
                str(data.get("tool_id") or "").strip(),
                str(data.get("name") or "").strip(),
                desc=str(data.get("desc") or "").strip(),
                tag=str(data.get("tag") or "工具").strip(),
                port=int(data.get("port") or 8780),
                include_bat=bool(data.get("include_bat", True)),
                overwrite_base=bool(data.get("overwrite_base", True)),
                overwrite_tool=bool(data.get("overwrite_tool", False)),
                wf_root=wf_root,
            )
        if path == "/api/scaffold-tool":
            res = scaffold_tool_to_project(
                target_dir,
                str(data.get("tool_id") or "").strip(),
                str(data.get("name") or "").strip(),
                desc=str(data.get("desc") or "").strip(),
                tag=str(data.get("tag") or "工具").strip(),
                port=int(data.get("port") or 8780),
                include_bat=bool(data.get("include_bat", True)),
                overwrite_base=bool(data.get("overwrite_base", True)),
                overwrite_tool=bool(data.get("overwrite_tool", False)),
                wf_root=wf_root,
            )
            if callable(load_registry_status_fn):
                res["repos"] = load_registry_status_fn()
            return 200, res
        if path == "/api/scaffold-tool/register":
            return 200, register_tool_tracking(
                target_dir,
                str(data.get("tool_id") or "").strip(),
                str(data.get("name") or "").strip(),
                include_bat=bool(data.get("include_bat", False)),
                wf_root=wf_root,
            )
        if path == "/api/scaffold-tracking/preview":
            return 200, preview_tracking_changes(target_dir, data.get("changes") or [], wf_root=wf_root)
        if path == "/api/scaffold-tracking/apply":
            return 200, apply_tracking_changes(target_dir, data.get("changes") or [], wf_root=wf_root)
        if path == "/api/scaffold-bat/preview":
            return 200, preview_create_tool_bat(target_dir, str(data.get("tool_id") or "").strip())
        if path == "/api/scaffold-bat/create":
            return 200, create_tool_bat(target_dir, str(data.get("tool_id") or "").strip())
        if path == "/api/scaffold-tool/launch":
            return 200, launch_project_tool(target_dir, str(data.get("tool_id") or "").strip())
        if path == "/api/scaffold-base/preview":
            packs = data.get("packs") if isinstance(data.get("packs"), list) else None
            return 200, preview_sync_azu_base(target_dir, wf_root=wf_root, packs=packs)
        if path == "/api/scaffold-base/sync":
            packs = data.get("packs") if isinstance(data.get("packs"), list) else None
            sel_files = data.get("selected_files") if isinstance(data.get("selected_files"), list) else None
            res = sync_azu_base_to_project(target_dir, wf_root=wf_root, packs=packs, selected_files=sel_files)
            if callable(load_registry_status_fn):
                res["repos"] = load_registry_status_fn()
            return 200, res
        if path == "/api/scaffold-base/check-all":
            repos = load_registry_fn() if callable(load_registry_fn) else []
            return 200, check_all_tracked_bases(repos, wf_root=wf_root)
        if path == "/api/scaffold-base/preview-all":
            repos = load_registry_fn() if callable(load_registry_fn) else []
            return 200, preview_sync_all_bases(repos, wf_root=wf_root)
        if path == "/api/scaffold-base/sync-all":
            repos = load_registry_fn() if callable(load_registry_fn) else []
            res = sync_all_tracked_bases(repos, wf_root=wf_root)
            if callable(load_registry_status_fn):
                res["repos"] = load_registry_status_fn()
            return 200, res
        if path == "/api/scaffold-backups/preview":
            return 200, preview_restore_backup(target_dir, str(data.get("backup_id") or "").strip())
        if path == "/api/scaffold-backups/restore":
            return 200, restore_scaffolder_backup(target_dir, str(data.get("backup_id") or "").strip())
        return None
    except Exception as exc:
        return 400, {"ok": False, "error": str(exc)}



def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Scaffold a new AZUSTOCK local web tool using the shared base runtime.")
    ap.add_argument("target", type=Path, help="Target project root directory")
    ap.add_argument("--id", required=True, dest="tool_id", help="Tool ID (snake_case, e.g. asset_manager)")
    ap.add_argument("--name", required=True, help="Display name of the tool")
    ap.add_argument("--desc", default="", help="Short description")
    ap.add_argument("--tag", default="工具", help="Short category tag")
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
    print(f"[OK] 已於 {res['target_dir']} 建立工具模板：{res['tool_id']}")
    if res.get("backup_dir"):
        print(f"  [BACKUP] {res['backup_dir']}")
    for p in res["written"]:
        print(f"  [WRITTEN] {p}")
    for p in res["skipped"]:
        print(f"  [SKIPPED] {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
