"""Visual web wizard (and optional CLI) for installing AZUSTOCK/azu-workflows into target repos."""
from __future__ import annotations
import argparse
import atexit
import threading
import ast
import hashlib
import json
import os
import re
import subprocess
import tempfile
import sys
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

TOOLS_DIR = Path(__file__).resolve().parent
_DEFAULT_ROOT_DIR = TOOLS_DIR.parent
ROOT_DIR = _DEFAULT_ROOT_DIR
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from workflow_generator import generate_workflows, write_workflows  # noqa: E402
import release_bundle  # noqa: E402
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import discord_release  # noqa: E402
import embed_studio as _embed_studio
import tool_runtime  # noqa: E402
EMBED_STUDIO_HTML_PATH = TOOLS_DIR / "embed_studio.html"
VERSION_LOG_HTML_PATH = ROOT_DIR / "scripts" / "version_log_studio" / "studio.html"

HUB_HTML_PATH = TOOLS_DIR / "hub.html"
SCAFFOLDER_HTML_PATH = TOOLS_DIR / "tool_scaffolder.html"
SHARED_LIB_HTML_PATH = TOOLS_DIR / "shared_lib.html"
I18N_HTML_PATH = TOOLS_DIR / "i18n_studio.html"
EXIF_HTML_PATH = TOOLS_DIR / "exif_inspector.html"
TEXT_INSPECTOR_HTML_PATH = TOOLS_DIR / "text_inspector.html"
REPO_GUARD_HTML_PATH = TOOLS_DIR / "repo_guard.html"
SVG_STUDIO_HTML_PATH = TOOLS_DIR / "svg_studio.html"
SEO_INSPECTOR_HTML_PATH = TOOLS_DIR / "seo_inspector.html"
SEO_STUDIO_HTML_PATH = TOOLS_DIR / "seo_studio.html"
DEP_AUDITOR_HTML_PATH = TOOLS_DIR / "dep_auditor.html"
LAUNCHER_BUILDER_HTML_PATH = TOOLS_DIR / "launcher_builder.html"
LINK_CHECKER_HTML_PATH = TOOLS_DIR / "link_checker.html"
GIT_WORKBENCH_HTML_PATH = TOOLS_DIR / "git_workbench.html"
RELEASE_BUNDLE_HTML_PATH = TOOLS_DIR / "release_bundle_studio.html"
REPO_DOCS_HTML_PATH = TOOLS_DIR / "repo_docs_studio.html"
IMAGE_TOOL_HTML_PATH = TOOLS_DIR / "image_tool.html"
WEBP_CONVERTER_HTML_PATH = TOOLS_DIR / "webp_converter.html"
HTML_PATH = TOOLS_DIR / "init_workflow.html"
GUIDE_PATH = TOOLS_DIR / "GUIDE.md"
import hub_server as _hub_server  # noqa: E402
try:
    import i18n_studio  # noqa: E402
except ImportError:
    i18n_studio = None  # type: ignore[assignment]
try:
    import tool_scaffolder  # noqa: E402
except ImportError:
    tool_scaffolder = None  # type: ignore[assignment]
try:
    import shared_lib  # noqa: E402
except ImportError:
    shared_lib = None  # type: ignore[assignment]
load_hub_config = _hub_server.load_hub_config
_hub_task_snapshot = _hub_server.hub_task_snapshot
import atomic_io as _atomic_io  # noqa: E402
try:
    from . import paths as _azu_paths  # noqa: E402
except ImportError:
    from tools import paths as _azu_paths  # noqa: E402
_DEFAULT_BACKUP_ROOT = _azu_paths.get_backup_root("init_workflow")
BACKUP_ROOT = _DEFAULT_BACKUP_ROOT
try:
    from diff_utils import diff_file_map
except ImportError:
    from tools.diff_utils import diff_file_map

LEGACY_REGISTRY_PATH = TOOLS_DIR / ".managed_repos.json"
_DEFAULT_REGISTRY_PATH = _azu_paths.get_registry_path()
REGISTRY_PATH = _DEFAULT_REGISTRY_PATH


def _active_registry_path() -> Path:
    """Return active registry path, honoring dynamic AZU_HOME and test monkeypatches."""
    if REGISTRY_PATH != _DEFAULT_REGISTRY_PATH:
        return Path(REGISTRY_PATH)
    return _azu_paths.get_registry_path()


def _active_backup_root() -> Path:
    """Return active backup root, honoring dynamic AZU_HOME and test monkeypatches."""
    if BACKUP_ROOT != _DEFAULT_BACKUP_ROOT:
        return Path(BACKUP_ROOT)
    return _azu_paths.get_backup_root("init_workflow")


def _active_template_bases_root() -> Path:
    """Return base-template snapshot directory colocated with the active registry."""
    return _active_registry_path().parent / "template_bases"


def _repo_base_dir(target_dir: str) -> Path:
    norm = os.path.normcase(str(Path(target_dir).expanduser().resolve()))
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
    return _active_template_bases_root() / digest


def _save_template_bases(target_dir: str, template_texts: dict[str, str] | None) -> None:
    if not target_dir or not isinstance(template_texts, dict) or not template_texts:
        return
    base_dir = _repo_base_dir(target_dir).resolve()
    for rel_path, content in template_texts.items():
        norm_rel = _norm_rel_path(rel_path)
        if not norm_rel or not isinstance(content, str):
            continue
        dest = (base_dir / norm_rel).resolve()
        try:
            dest.relative_to(base_dir)
        except ValueError:
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            norm_text = content.replace("\r\n", "\n").replace("\r", "\n")
            dest.write_text(norm_text, encoding="utf-8")
        except OSError:
            continue


def _load_template_base(target_dir: str, rel_path: str) -> str | None:
    norm_rel = _norm_rel_path(rel_path)
    if not target_dir or not norm_rel:
        return None
    base_dir = _repo_base_dir(target_dir).resolve()
    dest = (base_dir / norm_rel).resolve()
    try:
        dest.relative_to(base_dir)
    except ValueError:
        return None
    if not dest.is_file():
        return None
    try:
        return dest.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _three_way_merge_text(disk_text: str, base_text: str, new_tpl_text: str) -> tuple[str, str]:
    """Run `git merge-file -p` 3-way merge. Returns (merged_text, 'clean' | 'conflict' | 'unavailable')."""
    disk_n = str(disk_text or "").replace("\r\n", "\n").replace("\r", "\n")
    base_n = str(base_text or "").replace("\r\n", "\n").replace("\r", "\n")
    new_n = str(new_tpl_text or "").replace("\r\n", "\n").replace("\r", "\n")
    try:
        with tempfile.TemporaryDirectory(prefix="azu_merge_") as td:
            td_path = Path(td)
            f_disk = td_path / "disk.txt"
            f_base = td_path / "base.txt"
            f_new = td_path / "new.txt"
            f_disk.write_text(disk_n, encoding="utf-8")
            f_base.write_text(base_n, encoding="utf-8")
            f_new.write_text(new_n, encoding="utf-8")
            kw: dict = {
                "capture_output": True,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "timeout": 10,
            }
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.run(
                [
                    "git", "merge-file", "-p",
                    "-L", "Local (Disk)",
                    "-L", "Previous Template",
                    "-L", "New Template",
                    str(f_disk), str(f_base), str(f_new),
                ],
                **kw,
            )
        if proc.returncode == 0:
            return proc.stdout, "clean"
        if proc.returncode > 0:
            return proc.stdout, "conflict"
        return new_tpl_text, "unavailable"
    except (OSError, subprocess.SubprocessError):
        return new_tpl_text, "unavailable"


def load_registry() -> list[dict]:
    reg_path = _active_registry_path()
    if REGISTRY_PATH == _DEFAULT_REGISTRY_PATH and not reg_path.is_file():
        _azu_paths.migrate_legacy_registry(LEGACY_REGISTRY_PATH, reg_path)
    if not reg_path.is_file():
        return []
    try:
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict) and item.get("target_dir")]
    except (OSError, ValueError):
        pass
    return []


def save_registry(entries: list[dict]) -> None:
    reg_path = _active_registry_path()
    _atomic_io.atomic_write_json(reg_path, entries, indent=2)


def _clean_registry_options(options: dict) -> dict:
    clean_opts = {k: v for k, v in (options or {}).items() if not str(k).startswith("_")}
    clean_opts["scaffold_logs"] = False  # Never re-scaffold initial logs on future syncs
    if not clean_opts.get("manage_gitattributes"):
        clean_opts.pop("gitattributes_export_ignore", None)
    if not clean_opts.get("manage_gitignore"):
        clean_opts.pop("gitignore_entries", None)
    if not clean_opts.get("manage_release_bundle"):
        for _bk in ("bundle_zip_name", "bundle_include_paths", "bundle_exclude_globs", "bundle_wrap_root_dir", "bundle_version_json"):
            clean_opts.pop(_bk, None)
    return clean_opts


def _norm_rel_path(path: str) -> str:
    return str(path or "").replace("\\", "/").removeprefix("./")


def _find_registry_index(entries: list[dict], target_dir: str) -> int | None:
    if not target_dir or not str(target_dir).strip():
        return None
    raw_norm = os.path.normcase(str(target_dir).strip())
    resolved = os.path.normcase(str(Path(target_dir).expanduser().resolve()))
    for idx, e in enumerate(entries):
        ed = str(e.get("target_dir") or "").strip()
        if not ed:
            continue
        if os.path.normcase(ed) == raw_norm or os.path.normcase(str(Path(ed).expanduser().resolve())) == resolved:
            return idx
    return None


def upsert_registry_entry(
    target_dir: str,
    options: dict,
    written: list[str],
    *,
    template_hashes: dict[str, str] | None = None,
    template_texts: dict[str, str] | None = None,
    pinned_files: list[str] | None = None,
    removed_files: list[str] | None = None,
) -> list[dict]:
    resolved = str(Path(target_dir).expanduser().resolve())
    entries = load_registry()
    clean_opts = _clean_registry_options(options)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    idx = _find_registry_index(entries, resolved)
    prev = entries[idx] if idx is not None else {}
    merged_hashes = dict(prev.get("template_hashes") or {})
    if isinstance(template_hashes, dict):
        merged_hashes.update({_norm_rel_path(k): str(v) for k, v in template_hashes.items()})
    kept_pins = list(pinned_files) if pinned_files is not None else list(prev.get("pinned_files") or [])
    if removed_files:
        removed_norm = {_norm_rel_path(x) for x in removed_files if str(x).strip()}
        for rem in removed_norm:
            merged_hashes.pop(rem, None)
        kept_pins = [x for x in kept_pins if _norm_rel_path(x) not in removed_norm]
    record = {
        "target_dir": resolved,
        "repo_name": Path(resolved).name,
        "workflows": list(options.get("workflows") or []),
        "options": clean_opts,
        "last_synced": now_str,
        "last_files": written,
        "template_hashes": merged_hashes,
        "pinned_files": sorted({_norm_rel_path(x) for x in kept_pins if str(x).strip()}),
    }
    if idx is not None:
        entries[idx] = record
    else:
        entries.append(record)
    save_registry(entries)
    if isinstance(template_texts, dict) and template_texts:
        _save_template_bases(resolved, template_texts)
    return entries


def add_tracked_repo_entry(target_dir: str) -> dict:
    """Register an existing local project directory without requiring workflow installation."""
    raw = str(target_dir or "").strip()
    if not raw:
        raise ValueError("target_dir is required")
    p = Path(raw).expanduser().resolve()
    if not p.is_dir():
        raise ValueError(f"Directory does not exist: {p}")
    resolved = str(p)
    entries = load_registry()
    idx = _find_registry_index(entries, resolved)
    if idx is not None:
        return {
            "ok": True,
            "already_tracked": True,
            "entry": entries[idx],
            "repos": load_registry_with_status(),
        }
    record = {
        "target_dir": resolved,
        "repo_name": p.name,
        "workflows": [],
        "options": {},
        "last_synced": "",
        "last_files": [],
        "template_hashes": {},
        "pinned_files": [],
    }
    entries.append(record)
    save_registry(entries)
    return {
        "ok": True,
        "already_tracked": False,
        "entry": record,
        "repos": load_registry_with_status(),
    }


def prune_missing_registry_entries() -> tuple[list[dict], int]:
    """Remove tracked repository entries whose target_dir no longer exists on disk."""
    entries = load_registry()
    kept: list[dict] = []
    removed = 0
    for item in entries:
        tdir = str(item.get("target_dir") or "").strip()
        if tdir and Path(tdir).is_dir():
            kept.append(item)
        else:
            removed += 1
    if removed:
        save_registry(kept)
    return kept, removed


def remove_registry_entry(target_dir: str) -> list[dict]:
    resolved = str(Path(target_dir).expanduser().resolve()) if target_dir else ""
    entries = [
        e for e in load_registry()
        if os.path.normcase(e.get("target_dir", "")) != os.path.normcase(resolved)
        and e.get("target_dir", "") != target_dir
    ]
    save_registry(entries)
    return entries





def relocate_registry_entry(old_dir: str, new_dir: str) -> dict:
    """Update a moved/renamed tracked repository's path while preserving its options and history."""
    new_p = Path(new_dir).expanduser().resolve()
    if not new_p.is_dir():
        raise FileNotFoundError(f"Target directory does not exist: {new_p}")
    old_norm = os.path.normcase(old_dir or "")
    old_res = os.path.normcase(str(Path(old_dir).expanduser().resolve())) if old_dir else ""
    new_str = str(new_p)
    new_norm = os.path.normcase(new_str)

    entries = load_registry()
    updated = None
    deduped: list[dict] = []
    for e in entries:
        ed = str(e.get("target_dir") or "")
        ed_norm = os.path.normcase(ed)
        ed_res = os.path.normcase(str(Path(ed).expanduser().resolve())) if ed else ""
        if ed_norm in (old_norm, old_res) or ed_res in (old_norm, old_res):
            e = dict(e)
            e["target_dir"] = new_str
            e["repo_name"] = new_p.name
            updated = e
            deduped.append(e)
        elif ed_norm == new_norm or ed_res == new_norm:
            # Skip duplicate entry if new_dir already existed
            continue
        else:
            deduped.append(e)
    if updated is None:
        raise ValueError(f"Tracked entry not found for: {old_dir}")
    save_registry(deduped)
    return {"ok": True, "old_dir": old_dir, "new_dir": new_str, "repo_name": new_p.name, "entries": deduped}


def _find_registry_entry(target_dir: str) -> dict | None:
    entries = load_registry()
    idx = _find_registry_index(entries, target_dir)
    return entries[idx] if idx is not None else None


def _find_deselected_managed_workflows(
    target_dir: str,
    planned_files: dict[str, str],
    obsolete_files: list[str] | None = None,
) -> list[str]:
    """Return previously managed .github/workflows/*.yml|yaml files no longer in planned_files."""
    entry = _find_registry_entry(target_dir)
    if not entry:
        return []
    root = Path(target_dir).expanduser().resolve()
    planned_norm = {_norm_rel_path(k) for k in (planned_files or {}).keys()}
    obsolete_norm = {_norm_rel_path(x) for x in (obsolete_files or [])}
    prev_managed: set[str] = set()
    for rel in (entry.get("template_hashes") or {}).keys():
        prev_managed.add(_norm_rel_path(rel))
    for rel in (entry.get("last_files") or []):
        prev_managed.add(_norm_rel_path(rel))
    is_self_hosted = (root / ".github" / "workflows" / "reusable-log-release.yml").is_file()
    native_self_hosted_guards = {
        ".github/workflows/ci.yml": "reusable-python-ci.yml",
    }
    deselected: list[str] = []
    for rel in sorted(prev_managed):
        if not rel.startswith(".github/workflows/"):
            continue
        if not (rel.endswith(".yml") or rel.endswith(".yaml")):
            continue
        if Path(rel).name.startswith("reusable-"):
            continue
        if rel in planned_norm or rel in obsolete_norm:
            continue
        fpath = root / rel
        if not fpath.is_file():
            continue
        if is_self_hosted and rel in native_self_hosted_guards:
            reusable_marker = native_self_hosted_guards[rel]
            try:
                if reusable_marker not in fpath.read_text(encoding="utf-8", errors="ignore"):
                    continue
            except OSError:
                continue
        deselected.append(rel)
    return deselected


_BACKUP_META_FILENAME = "_azu_backup_meta.json"


def _backup_matches_target(snap_dir: Path, target_norm: str) -> bool:
    meta_file = snap_dir / _BACKUP_META_FILENAME
    if not meta_file.is_file():
        return True
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        stored = str(meta.get("target_dir") or "").strip()
        if stored:
            return os.path.normcase(str(Path(stored).expanduser().resolve())) == target_norm
    except (OSError, ValueError):
        return False
    return True


def find_latest_repo_backup(repo_name: str, target_dir: str | Path | None = None) -> Path | None:
    backup_root = _active_backup_root()
    if not backup_root.is_dir() or (not repo_name and not target_dir):
        return None
    stamp_pat = re.compile(r"^\d{8}_\d{6}(?:_\d{6})?$")
    candidates: list[tuple[str, Path]] = []
    if target_dir:
        resolved_target = Path(target_dir).expanduser().resolve()
        target_norm = os.path.normcase(str(resolved_target))
        bucket_dir = backup_root / _azu_paths.project_backup_bucket(resolved_target)
        if bucket_dir.is_dir():
            for p in bucket_dir.iterdir():
                if p.is_dir() and stamp_pat.match(p.name) and _backup_matches_target(p, target_norm):
                    candidates.append((p.name, p))
        if not candidates:
            return None
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        return candidates[0][1]

    legacy_pat = re.compile(rf"^{re.escape(repo_name)}_(\d{{8}}_\d{{6}}(?:_\d{{6}})?)$")
    scoped_pat = re.compile(rf"^{re.escape(repo_name)}_[0-9a-f]{{10}}$")
    repo_dir = backup_root / repo_name
    if repo_dir.is_dir():
        for p in repo_dir.iterdir():
            if p.is_dir() and stamp_pat.match(p.name):
                candidates.append((p.name, p))
    for bdir in backup_root.iterdir():
        if bdir.is_dir() and scoped_pat.match(bdir.name):
            for p in bdir.iterdir():
                if p.is_dir() and stamp_pat.match(p.name):
                    candidates.append((p.name, p))
    for p in backup_root.iterdir():
        if p.is_dir():
            m = legacy_pat.match(p.name)
            if m:
                candidates.append((m.group(1), p))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def _with_self_hosted_flag(target_dir: str | Path, options: dict) -> dict:
    """Attach resolved _target_dir and enable self_hosted when reusable-log-release.yml exists."""
    opts = dict(options or {})
    if target_dir:
        try:
            tp = Path(target_dir).expanduser().resolve()
            if tp.is_dir():
                opts["_target_dir"] = str(tp)
            if (tp / ".github" / "workflows" / "reusable-log-release.yml").is_file():
                opts["self_hosted"] = True
        except (OSError, RuntimeError, ValueError):
            pass
    return opts


def _merge_disk_options(target: str, opts: dict) -> dict:
    """Merge existing workflow options parsed from target disk into saved registry options (2-way merge)."""
    merged = dict(opts or {})
    if not target or not Path(target).is_dir():
        return merged
    try:
        parsed = parse_existing_workflows(target)
    except (OSError, RuntimeError, ValueError):
        return merged
    if not parsed.get("found"):
        return merged
    p_opts = dict(parsed.get("options") or {})
    disk_wfs = list(p_opts.pop("workflows", None) or [])
    saved_wfs = list(merged.get("workflows") or [])
    merged.update(p_opts)
    merged["workflows"] = saved_wfs if saved_wfs else disk_wfs
    return merged


def _plan_repo_sync(target: str, opts: dict) -> tuple[dict, dict[str, str], list[str]]:
    o = _with_self_hosted_flag(target, _merge_disk_options(target, opts))
    o["scaffold_logs"] = False
    gen = generate_workflows(o)
    expected = dict(gen["files"])
    if tool_scaffolder is not None and target and (Path(target) / "tools" / "_azu_base").is_dir():
        _bm = tool_scaffolder.read_target_azu_base_manifest(target)
        _bp = _bm.get("packs") if isinstance(_bm.get("packs"), list) else None
        expected.update(tool_scaffolder.build_azu_base_files(ROOT_DIR, packs=_bp))
    obsolete = list(gen.get("obsolete_files") or [])
    return o, expected, obsolete


def _expected_files_for_repo(target: str, opts: dict) -> dict[str, str]:
    _, expected, _ = _plan_repo_sync(target, opts)
    return expected



_CUSTOM_BLOCK_RE = re.compile(
    r"(?m)^([ \t]*#\s*azu:custom-start\b[^\n]*\n.*?^[ \t]*#\s*azu:custom-end\b[^\n]*)",
    re.DOTALL,
)
_IGNORE_HEADER_RE = re.compile(r"#\s*azu-workflows\s*:\s*ignore\b", re.IGNORECASE)


def _sha256_text(text: str) -> str:
    norm = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _is_file_ignored_by_header(disk_text: str) -> bool:
    head = "\n".join(str(disk_text or "").splitlines()[:5])
    return bool(_IGNORE_HEADER_RE.search(head))


def _preserve_custom_blocks(disk_text: str, template_text: str) -> str:
    """Preserve `# azu:custom-start ... # azu:custom-end` blocks from disk into template."""
    disk_blocks = [m.group(1) for m in _CUSTOM_BLOCK_RE.finditer(disk_text or "")]
    if not disk_blocks:
        return template_text
    tpl_norm = str(template_text or "").replace("\r\n", "\n")
    if _CUSTOM_BLOCK_RE.search(tpl_norm):
        it = iter(disk_blocks)
        return _CUSTOM_BLOCK_RE.sub(lambda m: next(it, m.group(1)), tpl_norm)
    suffix = "\n\n" + "\n\n".join(disk_blocks) + "\n"
    return tpl_norm.rstrip("\n") + suffix


def _plan_effective_expected(target: str, entry: dict) -> tuple[dict, dict[str, str], list[str], dict]:
    """3-Way sync planner: respects pinned_files, header ignore, custom blocks, and template_hashes baseline."""
    opts, raw_expected, obsolete = _plan_repo_sync(target, entry.get("options") or {})
    root = Path(target)
    pinned_set = {_norm_rel_path(x) for x in (entry.get("pinned_files") or []) if str(x).strip()}
    base_hashes = dict(entry.get("template_hashes") or {})

    sync_expected: dict[str, str] = {}
    all_tpl_hashes: dict[str, str] = {}
    all_tpl_texts: dict[str, str] = {}
    pinned_files: list[str] = []
    header_ignored_files: list[str] = []
    local_custom_files: list[str] = []
    template_update_files: list[str] = []
    auto_merged_files: list[str] = []
    conflict_files: list[str] = []

    for rel_path, tpl_content in raw_expected.items():
        norm_rel = _norm_rel_path(rel_path)
        tpl_hash = _sha256_text(tpl_content)
        all_tpl_hashes[norm_rel] = tpl_hash
        all_tpl_texts[norm_rel] = tpl_content
        dest = root / rel_path
        if not dest.is_file():
            if norm_rel in pinned_set:
                pinned_files.append(rel_path)
            else:
                sync_expected[rel_path] = tpl_content
                template_update_files.append(rel_path)
            continue

        disk_text = dest.read_text(encoding="utf-8", errors="replace")
        if norm_rel in pinned_set:
            pinned_files.append(rel_path)
            continue
        if _is_file_ignored_by_header(disk_text):
            header_ignored_files.append(rel_path)
            continue

        merged_tpl = _preserve_custom_blocks(disk_text, tpl_content)
        local_hash = _sha256_text(disk_text)
        merged_hash = _sha256_text(merged_tpl)
        if local_hash == merged_hash:
            continue

        base_h = base_hashes.get(norm_rel)
        if base_h and base_h == tpl_hash:
            local_custom_files.append(rel_path)
            continue

        if base_h and base_h != local_hash:
            base_text = _load_template_base(target, norm_rel)
            if base_text is not None and _sha256_text(base_text) == base_h:
                merged_3way, merge_status = _three_way_merge_text(disk_text, base_text, merged_tpl)
                if merge_status == "clean":
                    if _sha256_text(merged_3way) == local_hash:
                        local_custom_files.append(rel_path)
                        continue
                    sync_expected[rel_path] = merged_3way
                    auto_merged_files.append(rel_path)
                    continue
                if merge_status == "conflict":
                    sync_expected[rel_path] = merged_3way
                    conflict_files.append(rel_path)
                    continue
            sync_expected[rel_path] = merged_tpl
            conflict_files.append(rel_path)
        else:
            sync_expected[rel_path] = merged_tpl
            template_update_files.append(rel_path)

    meta = {
        "pinned_files": sorted(pinned_files),
        "header_ignored_files": sorted(header_ignored_files),
        "local_custom_files": sorted(local_custom_files),
        "template_update_files": sorted(template_update_files),
        "auto_merged_files": sorted(auto_merged_files),
        "conflict_files": sorted(conflict_files),
        "all_template_hashes": all_tpl_hashes,
        "all_template_texts": all_tpl_texts,
    }
    return opts, sync_expected, obsolete, meta


def pin_registered_repo_file(target_dir: str, rel_path: str, pinned: bool = True) -> dict:
    norm_rel = _norm_rel_path(rel_path)
    if not norm_rel:
        return {"ok": False, "error": "Missing file path"}
    entries = load_registry()
    idx = _find_registry_index(entries, target_dir)
    if idx is None:
        return {"ok": False, "error": "Tracked repository not found."}
    pins = {_norm_rel_path(x) for x in (entries[idx].get("pinned_files") or []) if str(x).strip()}
    if pinned:
        pins.add(norm_rel)
    else:
        pins.discard(norm_rel)
    entries[idx]["pinned_files"] = sorted(pins)
    save_registry(entries)
    return {"ok": True, "pinned_files": entries[idx]["pinned_files"], "repos": load_registry_with_status()}


def accept_registered_repo_baseline(target_dir: str, files: list[str] | None = None) -> dict:
    entries = load_registry()
    idx = _find_registry_index(entries, target_dir)
    if idx is None:
        return {"ok": False, "error": "Tracked repository not found."}
    entry = entries[idx]
    _, _, _, meta = _plan_effective_expected(entry.get("target_dir", ""), entry)
    all_h = meta.get("all_template_hashes") or {}
    all_t = meta.get("all_template_texts") or {}
    cur_h = dict(entry.get("template_hashes") or {})
    accepted_texts: dict[str, str] = {}
    if files:
        wanted = {_norm_rel_path(x) for x in files if str(x).strip()}
        updated = 0
        for k in wanted:
            if k in all_h:
                cur_h[k] = all_h[k]
                if k in all_t:
                    accepted_texts[k] = all_t[k]
                updated += 1
    else:
        cur_h.update(all_h)
        accepted_texts = dict(all_t)
        updated = len(all_h)
    entries[idx]["template_hashes"] = cur_h
    save_registry(entries)
    if accepted_texts:
        _save_template_bases(entry.get("target_dir", ""), accepted_texts)
    return {"ok": True, "accepted_count": updated, "repos": load_registry_with_status()}


def check_repo_sync_status(entry: dict) -> dict:
    target = entry.get("target_dir", "")
    repo_name = entry.get("repo_name") or (Path(target).name if target else "")
    has_backup = find_latest_repo_backup(repo_name, target_dir=target) is not None
    if not target or not Path(target).is_dir():
        return {
            "sync_state": "missing",
            "sync_detail": "missing",
            "changed_files": [],
            "pinned_files": list(entry.get("pinned_files") or []),
            "header_ignored_files": [],
            "local_custom_files": [],
            "template_update_files": [],
            "auto_merged_files": [],
            "conflict_files": [],
            "has_backup": has_backup,
            "diff_summary": {"changed_count": 0, "added_total": 0, "removed_total": 0},
        }
    _, sync_expected, _, meta = _plan_effective_expected(target, entry)
    diff_report = diff_file_map(target, sync_expected) if sync_expected else {"changed_files": [], "changed_count": 0, "added_total": 0, "removed_total": 0}
    changed = diff_report["changed_files"]
    if changed:
        if meta["conflict_files"]:
            sync_detail = "conflict"
        elif meta["auto_merged_files"] and not meta["template_update_files"]:
            sync_detail = "auto_merge"
        else:
            sync_detail = "template_update"
    elif meta["pinned_files"] or meta["header_ignored_files"] or meta["local_custom_files"]:
        sync_detail = "customized"
    else:
        sync_detail = "synced"
    return {
        "sync_state": "outdated" if changed else "up_to_date",
        "sync_detail": sync_detail,
        "changed_files": changed,
        "pinned_files": meta["pinned_files"],
        "header_ignored_files": meta["header_ignored_files"],
        "local_custom_files": meta["local_custom_files"],
        "template_update_files": meta["template_update_files"],
        "auto_merged_files": meta["auto_merged_files"],
        "conflict_files": meta["conflict_files"],
        "has_backup": has_backup,
        "diff_summary": {
            "changed_count": diff_report["changed_count"],
            "added_total": diff_report["added_total"],
            "removed_total": diff_report["removed_total"],
        },
    }


_parse_git_status_porcelain_b = tool_runtime.parse_git_status_porcelain_b


def _repo_version_summary(target_dir: str) -> dict:
    empty = {
        "latest_tag": "",
        "dev_count": 0,
        "git_branch": "",
        "git_dirty": 0,
        "git_ahead": 0,
        "git_behind": 0,
        "pending_release": False,
    }
    if not target_dir or not Path(target_dir).is_dir():
        return empty
    try:
        from scripts.version_log_studio.version_engine import VersionLogEngine, _run_git, semver_tuple
        repo_path = Path(target_dir)
        st = VersionLogEngine(repo_path).resolve_all()
        dev_cnt = sum(
            1 for it in (st.get("items") or [])
            if (it.get("version_info") or {}).get("status") in ("dev", "pending_release")
        )
        latest_tag = str(st.get("latest_tag") or "").strip()
        latest_log = str(st.get("latest_log_version") or "").strip()
        git_branch = ""
        git_dirty = 0
        git_ahead = 0
        git_behind = 0
        if st.get("in_git"):
            porcelain = _run_git(repo_path, ["status", "--porcelain=v1", "-b", "-uall"]) or ""
            git_branch, git_dirty, git_ahead, git_behind = _parse_git_status_porcelain_b(porcelain)
        lt = semver_tuple(latest_log)
        tt = semver_tuple(latest_tag)
        if lt is not None:
            pending_release = tt is None or lt > tt
        else:
            pending_release = bool(latest_log and not latest_tag)
        return {
            "latest_tag": latest_tag or latest_log,
            "dev_count": dev_cnt,
            "git_branch": git_branch,
            "git_dirty": git_dirty,
            "git_ahead": git_ahead,
            "git_behind": git_behind,
            "pending_release": pending_release,
        }
    except Exception:
        return empty


def _project_configs_dir() -> Path:
    if ROOT_DIR != _DEFAULT_ROOT_DIR:
        return Path(ROOT_DIR) / "config" / "projects"
    return _azu_paths.get_project_configs_dir(ROOT_DIR)


def export_settings_bundle() -> dict:
    cfg_dir = _project_configs_dir()
    projects = {}
    if cfg_dir.is_dir():
        for p in sorted(cfg_dir.glob("*.json")):
            try:
                projects[p.name] = json.loads(p.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                pass
    return {
        "schema_version": 1,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "managed_repos": load_registry(),
        "discord_embed_config": _embed_studio.load_effective_config(),
        "project_configs": projects,
    }


def import_settings_bundle(bundle: dict) -> dict:
    if not isinstance(bundle, dict):
        raise ValueError("Invalid bundle format.")
    restored_projects = 0
    if isinstance(bundle.get("managed_repos"), list):
        save_registry([e for e in bundle["managed_repos"] if isinstance(e, dict) and e.get("target_dir")])
    if isinstance(bundle.get("discord_embed_config"), dict):
        norm = discord_release.normalize_config(bundle["discord_embed_config"])
        _embed_studio.create_backup()
        embed_cfg_path = _embed_studio.resolve_config_path()
        embed_cfg_path.parent.mkdir(parents=True, exist_ok=True)
        tool_runtime.atomic_write_json(embed_cfg_path, norm)
    if isinstance(bundle.get("project_configs"), dict):
        cfg_dir = _project_configs_dir()
        cfg_dir.mkdir(parents=True, exist_ok=True)
        for fname, content in bundle["project_configs"].items():
            raw_fname = str(fname or "").strip()
            if "/" in raw_fname or "\\" in raw_fname:
                continue
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.json", raw_fname) and isinstance(content, dict):
                tool_runtime.atomic_write_json(cfg_dir / raw_fname, content)
                restored_projects += 1
    return {"ok": True, "restored_projects": restored_projects, "repos": load_registry_with_status()}


_READINESS_README_NAMES = {"readme.md", "readme.rst", "readme.txt", "readme"}
_READINESS_LICENSE_NAMES = {"license", "license.md", "license.txt", "copying", "copying.md", "copying.txt"}
_STARTER_GITIGNORE = (
    "# Python\n"
    "__pycache__/\n"
    "*.py[cod]\n"
    ".venv/\n"
    "venv/\n"
    "dist/\n"
    "build/\n"
    ".pytest_cache/\n"
    "\n"
    "# Node / Frontend\n"
    "node_modules/\n"
    "\n"
    "# OS / Editor / Env\n"
    ".DS_Store\n"
    "Thumbs.db\n"
    ".vscode/\n"
    ".idea/\n"
    "*.log\n"
    ".env\n"
    ".env.local\n"
)


def check_repo_readiness(target_dir: str) -> dict:
    raw = str(target_dir or "").strip()
    if not raw:
        return {
            "exists": False,
            "target_dir": "",
            "repo_name": "",
            "checks": {"git": False, "gitignore": False, "workflows": False, "readme": False, "license": False},
            "done_count": 0,
            "total_count": 5,
            "missing_count": 5,
        }
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        return {
            "exists": False,
            "target_dir": str(root),
            "repo_name": root.name,
            "checks": {"git": False, "gitignore": False, "workflows": False, "readme": False, "license": False},
            "done_count": 0,
            "total_count": 5,
            "missing_count": 5,
        }
    has_git = (root / ".git").exists()
    has_gitignore = (root / ".gitignore").is_file()
    wf_dir = root / ".github" / "workflows"
    has_workflows = False
    if wf_dir.is_dir():
        try:
            has_workflows = any(
                p.is_file() and p.suffix.lower() in {".yml", ".yaml"}
                for p in wf_dir.iterdir()
            )
        except OSError:
            has_workflows = False
    has_readme = False
    has_license = False
    try:
        for p in root.iterdir():
            if not p.is_file():
                continue
            lname = p.name.lower()
            if lname in _READINESS_README_NAMES:
                has_readme = True
            if lname in _READINESS_LICENSE_NAMES:
                has_license = True
            if has_readme and has_license:
                break
    except OSError:
        pass
    checks = {
        "git": has_git,
        "gitignore": has_gitignore,
        "workflows": has_workflows,
        "readme": has_readme,
        "license": has_license,
    }
    done_count = sum(1 for v in checks.values() if v)
    return {
        "exists": True,
        "target_dir": str(root),
        "repo_name": root.name,
        "checks": checks,
        "done_count": done_count,
        "total_count": 5,
        "missing_count": 5 - done_count,
    }


def quick_init_repo_item(target_dir: str, item: str) -> dict:
    raw = str(target_dir or "").strip()
    if not raw:
        raise ValueError("target_dir is required")
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Target folder does not exist: {root}")
    key = str(item or "").strip().lower()
    if key == "git":
        if (root / ".git").exists():
            return {"ok": True, "item": "git", "already_exists": True, "readiness": check_repo_readiness(str(root)), "repos": load_registry_with_status()}
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        cp = subprocess.run(
            ["git", "init"],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            env=env,
            check=False,
        )
        if cp.returncode != 0:
            raise RuntimeError((cp.stderr or cp.stdout or "git init failed").strip())
        return {"ok": True, "item": "git", "already_exists": False, "readiness": check_repo_readiness(str(root)), "repos": load_registry_with_status()}
    if key == "gitignore":
        gi_path = root / ".gitignore"
        if gi_path.is_file():
            return {"ok": True, "item": "gitignore", "already_exists": True, "readiness": check_repo_readiness(str(root)), "repos": load_registry_with_status()}
        tool_runtime.atomic_write_text(gi_path, _STARTER_GITIGNORE)
        return {"ok": True, "item": "gitignore", "already_exists": False, "readiness": check_repo_readiness(str(root)), "repos": load_registry_with_status()}
    raise ValueError(f"Unsupported quick-init item: {item!r}")


def _enrich_registry_entry(entry: dict) -> dict:
    item = dict(entry)
    item.update(check_repo_sync_status(entry))
    item.update(_repo_version_summary(entry.get("target_dir", "")))
    item["readiness"] = check_repo_readiness(entry.get("target_dir", ""))
    return item


def load_registry_with_status() -> list[dict]:
    return tool_runtime.parallel_map(_enrich_registry_entry, load_registry(), threshold=2, max_workers=8)


def rollback_registered_repo(entry: dict) -> dict:
    target = entry.get("target_dir", "")
    repo_name = entry.get("repo_name") or Path(target).name
    if not target or not Path(target).is_dir():
        return {"ok": False, "error": "Target folder not found."}
    backup_dir = find_latest_repo_backup(repo_name, target_dir=target)
    if not backup_dir:
        return {"ok": False, "error": "No backup found for this repository."}
    root = Path(target).resolve()
    restored = []
    for src_file in sorted(backup_dir.rglob("*")):
        if not src_file.is_file() or src_file.name == _BACKUP_META_FILENAME:
            continue
        rel = src_file.relative_to(backup_dir)
        dest = (root / rel).resolve()
        dest.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src_file.read_bytes())
        restored.append(rel.as_posix())
    return {
        "ok": True,
        "repo_name": repo_name,
        "restored": restored,
        "backup_used": str(backup_dir),
    }


def _remove_obsolete_workflows(target_root: Path, obsolete_rels: list[str]) -> list[str]:
    removed: list[str] = []
    root = target_root.expanduser().resolve()
    for rel in obsolete_rels:
        dest = (root / rel).resolve()
        try:
            dest.relative_to(root)
        except ValueError:
            continue
        if dest.is_file():
            dest.unlink()
            removed.append(rel)
    return removed


def _normalize_override_maps(data: dict | None) -> tuple[set[str], dict[str, str]]:
    """Normalize skip_files list and file_overrides dict from request payload."""
    payload = data if isinstance(data, dict) else {}
    skip_files = {
        str(item).replace("\\", "/").removeprefix("./")
        for item in (payload.get("skip_files") or [])
        if str(item).strip()
    }
    raw_overrides = payload.get("file_overrides") or {}
    file_overrides = {
        str(k).replace("\\", "/").removeprefix("./"): str(v)
        for k, v in raw_overrides.items()
        if isinstance(v, str)
    } if isinstance(raw_overrides, dict) else {}
    return skip_files, file_overrides


def _filter_changed_files(
    root_path: Path,
    expected: dict[str, str],
    skip_files: set[str],
    file_overrides: dict[str, str],
) -> tuple[dict[str, str], list[str], list[str]]:
    """Apply skip_files and file_overrides and split into (changed, unchanged, discarded)."""
    changed_files: dict[str, str] = {}
    unchanged_files: list[str] = []
    discarded_files: list[str] = []
    for rel_path, content in expected.items():
        norm_rel = rel_path.replace("\\", "/").removeprefix("./")
        if norm_rel in skip_files:
            discarded_files.append(rel_path)
            continue
        if norm_rel in file_overrides:
            content = file_overrides[norm_rel]
        dest = root_path / rel_path
        if dest.is_file() and dest.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n") == content.replace("\r\n", "\n").replace("\r", "\n"):
            unchanged_files.append(rel_path)
        else:
            changed_files[rel_path] = content
    return changed_files, unchanged_files, discarded_files


def sync_registered_repo(
    entry: dict,
    *,
    update_registry: bool = True,
    skip_files: set[str] | None = None,
    file_overrides: dict[str, str] | None = None,
) -> dict:
    target = entry.get("target_dir", "")
    if not Path(target).is_dir():
        return {"target_dir": target, "repo_name": entry.get("repo_name", ""), "ok": False, "error": "Folder not found"}
    opts, sync_expected, obsolete_candidates, meta = _plan_effective_expected(target, entry)
    all_tpl_hashes = meta.get("all_template_hashes") or {}
    all_tpl_texts = meta.get("all_template_texts") or {}
    if not all_tpl_hashes:
        return {"target_dir": target, "repo_name": entry.get("repo_name", ""), "ok": False, "error": "No workflows configured"}
    target_root = Path(target)
    skips = skip_files or set()
    overrides = file_overrides or {}
    changed_files, unchanged_files, discarded_files = _filter_changed_files(target_root, sync_expected, skips, overrides)
    obsolete_present = [
        rel for rel in obsolete_candidates
        if (target_root / rel).is_file() and _norm_rel_path(rel) not in skips
    ]
    backup_targets = list(changed_files.keys()) + obsolete_present
    backup_path = backup_existing_workflows(target_root, backup_targets) if backup_targets else None
    report = write_workflows(target, changed_files, overwrite=True) if changed_files else {"target_dir": str(target_root.resolve()), "written": [], "skipped": [], "gitignore_added": []}
    if discarded_files:
        report["skipped"] = list(report.get("skipped") or []) + discarded_files
    removed = _remove_obsolete_workflows(target_root, obsolete_present)
    if update_registry:
        upsert_registry_entry(target, opts, report["written"], template_hashes=all_tpl_hashes, template_texts=all_tpl_texts)
    elif all_tpl_texts:
        _save_template_bases(target, all_tpl_texts)
    result = {
        "target_dir": target,
        "repo_name": target_root.name,
        "ok": True,
        "written": report["written"],
        "skipped": report.get("skipped") or [],
        "unchanged": unchanged_files,
        "removed": removed,
        "backup_path": backup_path,
    }
    if not update_registry:
        result["_synced_opts"] = opts
        result["_template_hashes"] = all_tpl_hashes
    return result


PY_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PYPI_DIST_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$")
URL_RE = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)
ROLE_ID_RE = re.compile(r"^[0-9]{15,22}$")

_DEFAULT_EN_MSG: dict[str, str] = {
    "no_wf": "Please select at least one workflow.",
    "pkg_req": "package_name is required when PyPI publishing is enabled.",
    "pkg_invalid": "package_name '{pkg}' must be a valid Python identifier (letters, digits, underscores only).",
    "pypi_pkg_invalid": "pypi_package '{pkg}' must be a valid PyPI distribution name (letters, digits, hyphens, underscores, or dots).",
    "branch_req": "deploy_branch cannot be empty when GitHub Pages is enabled.",
    "pubdir_req": "publish_dir cannot be empty when GitHub Pages is enabled.",
    "logsdir_req": "logs_dir cannot be empty when Log Release is enabled.",
    "url_invalid": "{field} must be a full URL starting with http:// or https://.",
    "role_invalid": "mention_role_id must be a 15-22 digit numeric Discord Role ID.",
    "thread_invalid": "thread_id must be a 15-22 digit numeric Discord Thread ID.",
    "timeout_invalid": "timeout_minutes must be an integer between 1 and 360.",
    "webp_kb_invalid": "webp_warn_kb must be a positive integer (KiB).",
    "dir_empty": "Please choose or enter a target repository folder path.",
    "dir_missing": "Folder not found: {path}",
    "not_git": "No .git directory found in this folder. Please verify this is the repository root.",
    "obsolete_wf": "Duplicate legacy workflow(s) detected ({files}). Overwrite mode will back up and remove them in favor of unified release.yml.",
    "dir_invalid": "Invalid target folder.",
    "owner_repo_invalid": "owner_repo must be in owner/repo format (e.g. AZUSTOCK/azu-workflows).",
    "dialog_title": "Select target repository folder",
}


def _load_wizard_messages() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {"en": dict(_DEFAULT_EN_MSG)}
    packs_path = TOOLS_DIR / "i18n_packs.json"
    if packs_path.is_file():
        try:
            packs = json.loads(packs_path.read_text(encoding="utf-8"))
            wm = packs.get("wizard_messages")
            if isinstance(wm, dict):
                for loc, table in wm.items():
                    if isinstance(table, dict):
                        merged = dict(_DEFAULT_EN_MSG)
                        merged.update({str(k): str(v) for k, v in table.items()})
                        out[str(loc)] = merged
        except (OSError, ValueError):
            pass
    out.setdefault("zh-TW", dict(_DEFAULT_EN_MSG))
    out.setdefault("ja", dict(_DEFAULT_EN_MSG))
    return out


MSG = _load_wizard_messages()

def _tr(lang: str, key: str, **kwargs) -> str:
    table = MSG.get(lang) or MSG["zh-TW"]
    return table[key].format(**kwargs)



find_open_port = tool_runtime.find_open_port


_KNOWN_WORKFLOWS = frozenset({
    "log_release", "discord", "pypi", "pages", "python_ci",
    "node_ci", "link_check", "wiki_sync", "dependabot", "community",
})


_MANAGE_OPTION_KEYS = ("scaffold_logs", "manage_gitattributes", "manage_gitignore", "manage_release_bundle")
_URL_OPTION_KEYS = ("site_url", "banner_url", "thumbnail_url", "docs_url", "changelog_url", "author_url", "author_icon_url")
_OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _validate_workflow_selection(options: dict, selected: set[str], lang: str) -> list[str]:
    errors: list[str] = []
    unknown_wfs = sorted(w for w in selected if w not in _KNOWN_WORKFLOWS)
    if unknown_wfs:
        errors.append(f"Unknown workflow(s): {', '.join(unknown_wfs)}. Valid options: {', '.join(sorted(_KNOWN_WORKFLOWS))}")
    if not selected and not any(options.get(k) for k in _MANAGE_OPTION_KEYS):
        errors.append(_tr(lang, "no_wf"))
    return errors


def _validate_workflow_fields(options: dict, selected: set[str], lang: str) -> list[str]:
    errors: list[str] = []
    if "pypi" in selected:
        pkg = str(options.get("package_name") or "").strip()
        if not pkg:
            errors.append(_tr(lang, "pkg_req"))
        elif not PY_IDENT_RE.match(pkg):
            errors.append(_tr(lang, "pkg_invalid", pkg=pkg))
    pypi_pkg = str(options.get("pypi_package") or "").strip()
    if pypi_pkg and not PYPI_DIST_RE.match(pypi_pkg):
        errors.append(_tr(lang, "pypi_pkg_invalid", pkg=pypi_pkg))
    if "pages" in selected:
        for key, msg_key in (("deploy_branch", "branch_req"), ("publish_dir", "pubdir_req")):
            if key in options and not str(options.get(key) or "").strip():
                errors.append(_tr(lang, msg_key))
    if ("log_release" in selected or options.get("scaffold_logs")) and "logs_dir" in options:
        if not str(options.get("logs_dir") or "").strip():
            errors.append(_tr(lang, "logsdir_req"))
    return errors


def _validate_urls_and_ids(options: dict, lang: str) -> list[str]:
    errors: list[str] = []
    owner_repo = str(options.get("owner_repo") or "").strip()
    if owner_repo and not _OWNER_REPO_RE.match(owner_repo):
        errors.append(_tr(lang, "owner_repo_invalid"))
    for field in _URL_OPTION_KEYS:
        val = str(options.get(field) or "").strip()
        if val and not URL_RE.match(val):
            errors.append(_tr(lang, "url_invalid", field=field))
    for field, msg_key in (("mention_role_id", "role_invalid"), ("discord_thread_id", "thread_invalid")):
        val = str(options.get(field) or "").strip()
        if val and not ROLE_ID_RE.match(val):
            errors.append(_tr(lang, msg_key))
    return errors


def _validate_numeric_options(options: dict, selected: set[str], lang: str) -> list[str]:
    errors: list[str] = []
    if "python_ci" in selected:
        raw_tm = str(options.get("ci_timeout_minutes") or "").strip()
        if raw_tm and (not raw_tm.isdigit() or not (1 <= int(raw_tm) <= 360)):
            errors.append(_tr(lang, "timeout_invalid"))
    if "pages" in selected and bool(options.get("check_webp", False)):
        raw_kb = str(options.get("webp_warn_kb") or "").strip()
        if raw_kb and (not raw_kb.isdigit() or int(raw_kb) < 1):
            errors.append(_tr(lang, "webp_kb_invalid"))
    return errors


def validate_options(options: dict, lang: str = "zh-TW") -> list[str]:
    selected = set(options.get("workflows") or [])
    return [
        *_validate_workflow_selection(options, selected, lang),
        *_validate_workflow_fields(options, selected, lang),
        *_validate_urls_and_ids(options, lang),
        *_validate_numeric_options(options, selected, lang),
    ]



def _extract_yaml_scalar(text: str, key: str) -> str:
    m = re.search(rf'^\s*{re.escape(key)}\s*:\s*(.+?)\s*$', text, re.MULTILINE)
    if not m:
        return ""
    val = m.group(1).strip()
    if val in ("|", ">", "|-", ">-"):
        return ""
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        val = val[1:-1]
    if val.startswith("${{"):
        return ""
    return val.strip()


def _extract_yaml_block(text: str, key: str) -> str:
    m = re.search(rf'^([ \t]*){re.escape(key)}\s*:\s*\|-?\s*\n((?:\1[ \t]+.*\n?)+)', text, re.MULTILINE)
    if not m:
        return _extract_yaml_scalar(text, key)
    lines = m.group(2).splitlines()
    if not lines:
        return ""
    min_indent = min(len(line) - len(line.lstrip()) for line in lines if line.strip())
    return "\n".join(line[min_indent:] for line in lines).strip()


def _parse_scalar_map(txt: str, opts: dict, keys) -> None:
    for item in keys:
        src_k, dst_k = item if isinstance(item, tuple) else (item, item)
        v = _extract_yaml_scalar(txt, src_k)
        if v:
            opts[dst_k] = v


def _parse_bool_map(txt: str, opts: dict, specs) -> None:
    """Parse boolean YAML scalars into opts: each spec is (src_key, dst_key, match_val) or (key, match_val)."""
    for spec in specs:
        if len(spec) == 2:
            src_k, dst_k, match_val = spec[0], spec[0], spec[1]
        else:
            src_k, dst_k, match_val = spec
        if _extract_yaml_scalar(txt, src_k).lower() == ("true" if match_val else "false"):
            opts[dst_k] = match_val


def _add_wf_id(workflows: list[str], wf_id: str) -> None:
    if wf_id not in workflows:
        workflows.append(wf_id)


def _parse_dispatch_opts(txt: str, opts: dict) -> None:
    d_repo = _extract_yaml_scalar(txt, "dispatch_repo")
    if d_repo:
        opts["dispatch_repo"] = d_repo
    d_evt = _extract_yaml_scalar(txt, "dispatch_event_type")
    if d_evt:
        opts["dispatch_event_type"] = d_evt
    m_dtok = re.search(r"dispatch_token:\s*\$\{\{\s*secrets\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}", txt)
    if m_dtok:
        opts["dispatch_token_secret"] = m_dtok.group(1)


def _parse_log_release_yml(txt: str, yml_name: str, is_self_hosted: bool, workflows: list[str], opts: dict) -> None:
    _add_wf_id(workflows, "log_release")
    _parse_scalar_map(txt, opts, ("logs_dir", "tag_prefix", "title_format"))
    is_manual_only = (yml_name == "release-from-logs.yml") and not bool(re.search(r"(?m)^\s{2}push\s*:", txt))
    if is_manual_only:
        opts["log_release_manual_only"] = True
    draft_val = _extract_yaml_scalar(txt, "draft").lower()
    draft_input_default_true = bool(re.search(r"(?ms)^\s{6}draft:\s*\n(?:\s{8}[^\n]+\n)*?\s{8}default:\s*true\b", txt))
    if draft_val == "true" or draft_input_default_true or re.search(r"(?m)^\s*draft:\s*(?:true|\$\{\{[^}]*inputs\.draft\s*\|\|\s*true)", txt):
        opts["draft"] = True
    else:
        opts["draft"] = False
    pre_val = _extract_yaml_scalar(txt, "prerelease").lower()
    pre_input_default_true = bool(re.search(r"(?ms)^\s{6}prerelease:\s*\n(?:\s{8}[^\n]+\n)*?\s{8}default:\s*true\b", txt))
    if pre_val == "true" or pre_input_default_true or re.search(r"(?m)^\s*prerelease:\s*(?:true|\$\{\{[^}]*inputs\.prerelease\s*\|\|\s*true)", txt):
        opts["prerelease"] = True
    bm_rel = re.search(r"branches:\s*\[([^\]]+)\]", txt)
    if bm_rel:
        first_br = bm_rel.group(1).split(",")[0].strip().strip("'\"")
        if first_br:
            opts["default_branch"] = first_br
    if "reusable-discord-release.yml" in txt:
        opts["chain_discord_from_log"] = True
    elif yml_name == "release-from-logs.yml":
        opts["chain_discord_from_log"] = False
    _parse_bool_map(txt, opts, (("generate_release_notes", True), ("generate_changelog", True), ("generate_sha256", True), ("update_major_tag", True)))
    opts["update_draft"] = not bool(re.search(r"(?m)^\s*update_draft:\s*false\b", txt))
    bcfg = _extract_yaml_scalar(txt, "bundle_config")
    if bcfg:
        opts["bundle_config"] = bcfg
    af = _extract_yaml_block(txt, "asset_files") or _extract_yaml_scalar(txt, "asset_files")
    if af:
        opts["asset_files"] = af
    if re.search(r"(?m)^\s*tag_override\s*:", txt):
        opts["allow_tag_override"] = True
    _parse_dispatch_opts(txt, opts)
    opts["build_portable_bundle"] = ("win64-portable" in txt or "\n  portable-bundle:" in txt)
    if yml_name == "release.yml" and is_self_hosted:
        opts["require_ci"] = ("\n  verify:" in txt)
        if "--sha256" in txt:
            opts["generate_sha256"] = True


def _parse_pages_yml(txt: str, workflows: list[str], opts: dict) -> None:
    _add_wf_id(workflows, "pages")
    _parse_scalar_map(txt, opts, (
        "deploy_branch", "publish_dir",
        ("python_version", "pages_python_version"),
        ("node_version", "pages_node_version"),
        "requirements_file", "inventory_dir", "cache_key_prefix",
    ))
    for blk_k, opt_k in (("test_command", "pages_test_command"), ("build_command", "build_command"), ("cache_paths", "cache_paths")):
        val = _extract_yaml_block(txt, blk_k)
        if val:
            opts[opt_k] = val
    if "skip_github" in txt:
        opts["include_skip_github_input"] = True
    if "GH_SYNC_TOKEN" in txt:
        opts["use_gh_sync_token"] = True
    if "ALERT_DISCORD_WEBHOOK" in txt or _extract_yaml_scalar(txt, "alert_on_failure").lower() == "true":
        opts["pages_alert_webhook"] = True
    for bool_k, opt_k in (
        ("dry_run", "pages_dry_run"),
        ("check_exif", "check_exif"),
        ("strict_exif", "strict_exif"),
        ("check_webp", "check_webp"),
        ("strict_webp", "strict_webp"),
        ("site_health_check", "site_health_check"),
        ("notify_pages_deploy", "notify_pages_deploy"),
    ):
        if _extract_yaml_scalar(txt, bool_k).lower() == "true":
            opts[opt_k] = True
    _parse_scalar_map(txt, opts, ("webp_warn_kb",))
    rsf = _extract_yaml_block(txt, "required_site_files") or _extract_yaml_scalar(txt, "required_site_files")
    if rsf:
        opts["required_site_files"] = rsf
    bm = re.search(r"branches:\s*\[([^\]]+)\]", txt)
    if bm:
        opts["trigger_branches"] = ", ".join(b.strip() for b in bm.group(1).split(",") if b.strip())
    dm = re.search(r"repository_dispatch:\s*\n\s*types:\s*(?:\[([^\]]+)\]|((?:\n\s*-\s*[^\n]+)+))", txt)
    if dm:
        if dm.group(1):
            dtypes = [t.strip().strip("\"'") for t in dm.group(1).split(",") if t.strip()]
        else:
            dtypes = [re.sub(r"^\s*-\s*", "", ln).strip().strip("\"'") for ln in dm.group(2).splitlines() if ln.strip()]
        if dtypes:
            opts["pages_dispatch_types"] = ", ".join(dtypes)


def _parse_python_ci_yml(txt: str, workflows: list[str], opts: dict) -> None:
    _add_wf_id(workflows, "python_ci")
    _parse_scalar_map(txt, opts, (
        ("python_version", "ci_python_version"),
        ("python_versions", "ci_python_versions"),
        ("os_list", "ci_os_list"),
        ("requirements_file", "ci_requirements_file"),
        ("timeout_minutes", "ci_timeout_minutes"),
        "compile_paths",
    ))
    for bool_k, opt_k in (("install_editable", "install_editable"), ("run_ruff", "ci_run_ruff"), ("run_pip_audit", "ci_run_pip_audit")):
        if _extract_yaml_scalar(txt, bool_k).lower() == "true":
            opts[opt_k] = True
    if "ALERT_DISCORD_WEBHOOK" in txt or _extract_yaml_scalar(txt, "alert_on_failure").lower() == "true":
        opts["ci_alert_webhook"] = True
    pi_m = re.search(r"(?m)^    paths-ignore:\s*\n((?:      - .+\n?)+)", txt)
    if pi_m:
        pi_vals = [ln.strip()[2:].strip().strip("'\"") for ln in pi_m.group(1).splitlines() if ln.strip().startswith("- ")]
        if pi_vals:
            opts["ci_paths_ignore"] = ", ".join(pi_vals)
    ctc = _extract_yaml_block(txt, "test_command") or _extract_yaml_scalar(txt, "test_command")
    if ctc:
        opts["ci_test_command"] = ctc
    bm_ci = re.search(r"branches:\s*\[([^\]]+)\]", txt)
    if bm_ci and not opts.get("default_branch"):
        opts["default_branch"] = bm_ci.group(1).split(",")[0].strip().strip("'\"")


def _parse_quality_gates_yml(txt: str, opts: dict) -> None:
    _parse_bool_map(txt, opts, (
        ("check_text_encoding", False),
        ("strict_text_warnings", True),
        ("check_repo_guard", False),
        ("forbid_ori", True),
    ))
    fp = _extract_yaml_block(txt, "forbid_patterns") or _extract_yaml_scalar(txt, "forbid_patterns")
    if fp:
        opts["forbid_patterns"] = fp


def _detect_builtin_bundle_script(root: Path) -> dict | None:
    """Safely inspect scripts/build_release_bundle.py top-level literals without executing it."""
    script_p = root / "scripts" / "build_release_bundle.py"
    if not script_p.is_file():
        return None
    try:
        src = script_p.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(src, filename=str(script_p))
    except (OSError, SyntaxError):
        return None
    consts: dict[str, list[str]] = {}
    wanted = {
        "ROOT_FILES", "INCLUDE_DIRS", "EXCLUDED_SCRIPT_FILES",
        "EXCLUDED_TOOL_FILES", "EXCLUDED_FILENAMES", "EXCLUDED_DIR_NAMES",
    }
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in wanted:
                try:
                    val = ast.literal_eval(node.value)
                    if isinstance(val, (list, tuple, set, frozenset)):
                        consts[name] = [str(x) for x in val]
                except (ValueError, TypeError):
                    pass
    if not consts.get("ROOT_FILES") and not consts.get("INCLUDE_DIRS"):
        return None
    includes = list(consts.get("ROOT_FILES") or []) + [f"{d.strip('/')}/" for d in (consts.get("INCLUDE_DIRS") or [])]
    excludes = (
        [f"scripts/{f}" for f in sorted(consts.get("EXCLUDED_SCRIPT_FILES") or [])]
        + [f"tools/{f}" for f in sorted(consts.get("EXCLUDED_TOOL_FILES") or [])]
        + [f"{d.strip('/')}/" for d in sorted(consts.get("EXCLUDED_DIR_NAMES") or [])]
        + sorted(consts.get("EXCLUDED_FILENAMES") or [])
        + ["*.pyc", "*.pyo", ".env", ".env.*"]
    )
    if "azustock.github.io" in src:
        excludes.insert(0, "examples/azustock.github.io/")
    m_stem = re.search(r'bundle_stem\s*=\s*f"([^"{]+)-\{args\.tag\}"', src)
    zip_name = f"{m_stem.group(1)}-{{tag}}.zip" if m_stem else f"{root.name}-{{tag}}.zip"
    return {
        "source": "scripts/build_release_bundle.py",
        "zip_name": zip_name,
        "include_paths": includes,
        "exclude_globs": excludes,
        "wrap_root_dir": True,
        "version_json": True,
    }


def _parse_release_config_files(root: Path, opts: dict, read_files: list[str]) -> dict:
    """Load optional .release_bundle.json, .gitattributes export-ignore, and script hints."""
    detected_ei: list[str] = []
    ga_managed = False
    detected_bundle: dict | None = None
    rb_path = root / ".release_bundle.json"
    if rb_path.is_file():
        try:
            raw_cfg = json.loads(rb_path.read_text(encoding="utf-8-sig"))
            cfg = release_bundle.normalize_bundle_config(raw_cfg)
            opts["manage_release_bundle"] = True
            opts["bundle_zip_name"] = cfg["zip_name"]
            opts["bundle_include_paths"] = "\n".join(cfg["include_paths"])
            opts["bundle_exclude_globs"] = "\n".join(cfg["exclude_globs"])
            opts["bundle_wrap_root_dir"] = cfg["wrap_root_dir"]
            opts["bundle_version_json"] = cfg["version_json"]
            if cfg["sha256"]:
                opts["generate_sha256"] = True
            read_files.append(".release_bundle.json")
        except (OSError, ValueError):
            pass
    else:
        detected_bundle = _detect_builtin_bundle_script(root)
    ga_path = root / ".gitattributes"
    if ga_path.is_file():
        try:
            parsed_ga = release_bundle.parse_gitattributes_export_ignore(
                ga_path.read_text(encoding="utf-8", errors="ignore")
            )
            detected_ei = parsed_ga["all_entries"]
            ga_managed = bool(parsed_ga["managed"])
            if ga_managed:
                opts["manage_gitattributes"] = True
                opts["gitattributes_export_ignore"] = "\n".join(parsed_ga["entries"])
                read_files.append(".gitattributes")
        except OSError:
            pass
    detected_gi: list[str] = []
    gi_managed = False
    gi_path = root / ".gitignore"
    if gi_path.is_file():
        try:
            parsed_gi = release_bundle.parse_gitignore_entries(
                gi_path.read_text(encoding="utf-8", errors="ignore")
            )
            detected_gi = parsed_gi["all_entries"]
            gi_managed = bool(parsed_gi["managed"])
            if gi_managed:
                opts["manage_gitignore"] = True
                opts["gitignore_entries"] = "\n".join(parsed_gi["entries"])
                read_files.append(".gitignore")
        except OSError:
            pass
    return {
        "detected_export_ignore": detected_ei,
        "gitattributes_managed": ga_managed,
        "detected_gitignore": detected_gi,
        "gitignore_managed": gi_managed,
        "detected_bundle": detected_bundle,
    }


def _parse_single_workflow_yml(
    txt: str, yml_name: str, is_self_hosted: bool, workflows: list[str], opts: dict
) -> bool:
    """Parse one caller workflow YAML into workflows/opts; returns True if recognized."""
    matched = False
    if "reusable-discord-release.yml" in txt:
        matched = True
        _add_wf_id(workflows, "discord")
        _parse_scalar_map(txt, opts, (
            "site_url", "banner_url", "thumbnail_url", "docs_url", "changelog_url", "mention_role_id",
            "author_mode", "author_name", "author_url", "author_icon_url", "pypi_package",
            ("thread_id", "discord_thread_id"), ("thread_name", "discord_thread_name"), ("silent_tags", "discord_silent_tags"),
        ))
        _parse_bool_map(txt, opts, (
            ("suppress_notifications", "discord_suppress_notifications", True),
            ("include_assets", "discord_include_assets", True),
        ))
        if "PRERELEASE_DISCORD_WEBHOOK" in txt:
            opts["use_prerelease_webhook"] = True
        if opts.get("pypi_package") and not opts.get("package_name") and PY_IDENT_RE.match(str(opts["pypi_package"])):
            opts["package_name"] = opts["pypi_package"]
        _parse_dispatch_opts(txt, opts)
    if "reusable-log-release.yml" in txt:
        matched = True
        _parse_log_release_yml(txt, yml_name, is_self_hosted, workflows, opts)
    if "reusable-pypi-publish.yml" in txt:
        matched = True
        _add_wf_id(workflows, "pypi")
        _parse_scalar_map(txt, opts, ("package_name", "environment_name", "exclude_dirs", "python_version", "test_command", "version_check_command"))
        _parse_bool_map(txt, opts, (("sync_version_from_logs", True), ("smoke_import", "pypi_smoke_import", True)))
        if "publish-testpypi:" in txt:
            opts["enable_testpypi"] = True
    if "reusable-pages-deploy.yml" in txt:
        matched = True
        _parse_pages_yml(txt, workflows, opts)
    if "reusable-node-ci.yml" in txt:
        matched = True
        _add_wf_id(workflows, "node_ci")
        _parse_scalar_map(txt, opts, (
            ("node_version", "node_ci_version"),
            ("package_manager", "node_ci_pm"),
            ("working_directory", "node_ci_workdir"),
            ("install_command", "node_ci_install_cmd"),
            ("lint_command", "node_ci_lint_cmd"),
            ("test_command", "node_ci_test_cmd"),
            ("build_command", "node_ci_build_cmd"),
        ))
    if "reusable-python-ci.yml" in txt:
        matched = True
        _parse_python_ci_yml(txt, workflows, opts)
    if "reusable-link-check.yml" in txt:
        matched = True
        _add_wf_id(workflows, "link_check")
        _parse_scalar_map(txt, opts, (
            ("target_dir", "link_check_target_dir"),
            ("ignore_paths", "link_check_ignore_paths"),
            ("ignore_domains", "link_check_ignore_domains"),
        ))
        _parse_bool_map(txt, opts, (
            ("include_html", "link_check_include_html", True),
            ("strict", "link_check_strict", False),
            ("strict_warn", "link_check_strict_warn", True),
        ))
        cm = re.search(r"""cron:\s*["']?([^"'\r\n]+)["']?""", txt)
        opts["link_check_schedule"] = cm.group(1).strip() if cm else ""
        if "DISCORD_WEBHOOK:" in txt:
            opts["link_check_discord_alert"] = True
    if "reusable-wiki-sync.yml" in txt:
        matched = True
        _add_wf_id(workflows, "wiki_sync")
        _parse_scalar_map(txt, opts, (
            ("docs_dir", "wiki_docs_dir"),
            ("exclude_patterns", "wiki_exclude_patterns"),
            ("python_version", "wiki_python_version"),
        ))
        _parse_bool_map(txt, opts, (
            ("sync_readme", "wiki_sync_readme", False),
            ("generate_sidebar", "wiki_generate_sidebar", False),
            ("rewrite_images", "wiki_rewrite_images", False),
        ))
    if "reusable-pages-deploy.yml" in txt or "reusable-python-ci.yml" in txt:
        _parse_quality_gates_yml(txt, opts)
    if matched:
        om = re.search(r"uses:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/\.github/workflows/reusable-[A-Za-z0-9_.-]+\.yml@([^\s]+)", txt)
        if om:
            if om.group(1) != "AZUSTOCK/azu-workflows":
                opts["owner_repo"] = om.group(1)
            if om.group(2) != "main":
                opts["ref"] = om.group(2)
    return matched


def _parse_aux_repo_files(root: Path, workflows: list[str], opts: dict, read_files: list[str]) -> None:
    """Detect dependabot.yml and open-source community governance templates."""
    dep_path = root / ".github" / "dependabot.yml"
    if dep_path.is_file():
        dep_txt = dep_path.read_text(encoding="utf-8", errors="ignore")
        _add_wf_id(workflows, "dependabot")
        read_files.append(".github/dependabot.yml")
        dep_iv = _extract_yaml_scalar(dep_txt, "interval")
        if dep_iv in ("daily", "weekly", "monthly"):
            opts["dependabot_interval"] = dep_iv
        if '"pip"' in dep_txt or "package-ecosystem: pip" in dep_txt:
            opts["dependabot_pip"] = True
        if '"npm"' in dep_txt or "package-ecosystem: npm" in dep_txt:
            opts["dependabot_npm"] = True
    community_candidates = (
        ".github/ISSUE_TEMPLATE/bug_report.md",
        ".github/ISSUE_TEMPLATE/feature_request.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        "SECURITY.md",
    )
    found_community = [rel for rel in community_candidates if (root / rel).is_file()]
    if found_community:
        _add_wf_id(workflows, "community")
        read_files.extend(found_community)


def parse_existing_workflows(target_dir: str) -> dict:
    """Inspect actual .github/workflows/*.yml files on disk and reconstruct wizard options."""
    root = Path(target_dir).expanduser().resolve()
    wf_dir = root / ".github" / "workflows"
    if not wf_dir.is_dir():
        opts_only: dict = {"workflows": []}
        read_only: list[str] = []
        rel_meta = _parse_release_config_files(root, opts_only, read_only)
        return {"found": len(read_only) > 0, "files": read_only, "options": opts_only, **rel_meta}

    workflows: list[str] = []
    opts: dict = {}
    read_files: list[str] = []
    is_self_hosted = (wf_dir / "reusable-log-release.yml").is_file()
    if is_self_hosted:
        opts["self_hosted"] = True

    yml_paths = sorted(
        wf_dir.glob("*.yml"),
        key=lambda p: (0 if p.name in ("release-from-logs.yml", "discord-release.yml") else 1 if p.name != "release.yml" else 2, p.name),
    )
    for yml_path in yml_paths:
        if yml_path.name.startswith("reusable-"):
            continue
        txt = yml_path.read_text(encoding="utf-8", errors="ignore")
        if _parse_single_workflow_yml(txt, yml_path.name, is_self_hosted, workflows, opts):
            read_files.append(f".github/workflows/{yml_path.name}")

    if "pypi" in workflows and not opts.get("package_name"):
        detected = _detect_python_package(root)
        if detected:
            opts["package_name"] = detected

    opts["workflows"] = workflows
    _parse_aux_repo_files(root, workflows, opts, read_files)
    rel_meta = _parse_release_config_files(root, opts, read_files)
    obsolete = [
        f".github/workflows/{legacy}"
        for legacy in ("release-from-logs.yml", "discord-release.yml")
        if is_self_hosted and (wf_dir / "release.yml").is_file() and (wf_dir / legacy).is_file()
    ]
    return {
        "found": len(workflows) > 0 or len(read_files) > 0,
        "files": read_files,
        "options": opts,
        "obsolete_files": obsolete,
        **rel_meta,
    }


def _detect_python_package(root: Path) -> str:
    """Return the primary importable Python package directory name under root, or empty string."""
    guess = root.name.replace("-", "_")
    if PY_IDENT_RE.match(guess) and (root / guess / "__init__.py").is_file():
        return guess
    for child in sorted(root.iterdir()):
        if child.is_dir() and not child.name.startswith((".", "_")) and (child / "__init__.py").is_file():
            if PY_IDENT_RE.match(child.name):
                return child.name
    return ""


def _detect_pypi_distribution(root: Path) -> str:
    """Read [project].name from pyproject.toml if present and valid as a PyPI distribution name."""
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return ""
    try:
        raw = pyproject.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    m_sec = re.search(r"(?m)^\[project\]\s*$", raw)
    if not m_sec:
        return ""
    rest = raw[m_sec.end():]
    next_sec = re.search(r"(?m)^\[", rest)
    block = rest[:next_sec.start()] if next_sec else rest
    m_name = re.search(r'''(?m)^\s*name\s*=\s*["']([^"']+)["']''', block)
    cand = m_name.group(1).strip() if m_name else ""
    return cand if cand and PYPI_DIST_RE.match(cand) else ""


def inspect_target_dir(target_dir: str, planned_files: list[str] | None = None, lang: str = "zh-TW", obsolete_files: list[str] | None = None) -> dict:
    raw = str(target_dir or "").strip()
    if not raw:
        return {"valid": False, "exists": False, "error": _tr(lang, "dir_empty")}
    path = Path(raw).expanduser()
    if not path.exists() or not path.is_dir():
        return {"valid": False, "exists": False, "path": str(path), "error": _tr(lang, "dir_missing", path=path)}

    resolved = path.resolve()
    is_git = (resolved / ".git").exists()
    has_pyproject = (resolved / "pyproject.toml").is_file() or (resolved / "setup.py").is_file()
    has_logs = (resolved / "logs").is_dir()
    wf_dir = resolved / ".github" / "workflows"
    existing_wfs = sorted(f.name for f in wf_dir.glob("*.yml")) if wf_dir.is_dir() else []

    detected_pkg = _detect_python_package(resolved) if has_pyproject else ""
    detected_pypi = _detect_pypi_distribution(resolved) if has_pyproject else ""

    conflicts = [rel for rel in (planned_files or []) if (resolved / rel).exists()]
    obsolete_present = [rel for rel in (obsolete_files or []) if (resolved / rel).is_file()]
    warnings = [_tr(lang, "not_git")] if not is_git else []
    if obsolete_present:
        warnings.append(_tr(lang, "obsolete_wf", files=", ".join(Path(p).name for p in obsolete_present)))

    return {
        "valid": True,
        "exists": True,
        "path": str(resolved),
        "repo_name": resolved.name,
        "is_git": is_git,
        "has_pyproject": has_pyproject,
        "has_logs": has_logs,
        "detected_package": detected_pkg,
        "detected_pypi_package": detected_pypi,
        "existing_workflows": existing_wfs,
        "conflicts": conflicts,
        "obsolete_files": obsolete_present,
        "self_hosted": (wf_dir / "reusable-log-release.yml").is_file(),
        "warnings": warnings,
    }


def _snapshot_payload(snap_dir: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    if not snap_dir.is_dir():
        return out
    for fp in snap_dir.rglob("*"):
        if fp.is_file() and fp.name != _BACKUP_META_FILENAME:
            out[fp.relative_to(snap_dir).as_posix()] = fp.read_bytes()
    return out


def backup_existing_workflows(target_root: Path, rel_paths: list[str]) -> str | None:
    resolved_target = Path(target_root).expanduser().resolve()
    existing = [rel for rel in rel_paths if (resolved_target / rel).is_file()]
    if not existing:
        return None
    payload = {Path(rel).as_posix(): (resolved_target / rel).read_bytes() for rel in existing}
    backup_root = _active_backup_root()
    repo_backup_root = backup_root / _azu_paths.project_backup_bucket(resolved_target)
    latest_snap = find_latest_repo_backup(resolved_target.name, target_dir=resolved_target)
    if latest_snap is not None and _snapshot_payload(latest_snap) == payload:
        return str(latest_snap)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dest_root = repo_backup_root / stamp
    for rel, raw_bytes in payload.items():
        dst = dest_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw_bytes)
    meta_path = dest_root / _BACKUP_META_FILENAME
    meta_path.write_text(
        json.dumps({"target_dir": str(resolved_target), "repo_name": resolved_target.name}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    tool_runtime.prune_old_backups(repo_backup_root, r"^\d{8}_\d{6}(?:_\d{6})?$", keep=5)
    return str(dest_root)


def open_folder_dialog(initial_dir: str = "", lang: str = "zh-TW") -> str:
    start = initial_dir if initial_dir and Path(initial_dir).is_dir() else str(ROOT_DIR.parent)
    res = tool_runtime.pick_folder_dialog(start, title=_tr(lang, "dialog_title"))
    return str(res.get("path") or "") if res.get("ok") else ""



def _wiz_read_existing(_send, _eff_target, data: dict) -> None:
    target = _eff_target()
    if not target or not Path(target).expanduser().is_dir():
        _send({"ok": False, "error": "Folder not found."}, status=HTTPStatus.BAD_REQUEST)
        return
    parsed = parse_existing_workflows(target)
    _send({"ok": True, **parsed})


def _wiz_inspect_target(_send, _eff_target, data: dict) -> None:
    target = _eff_target()
    options = _with_self_hosted_flag(target, data.get("options") or {})
    gen = generate_workflows(options) if (options.get("workflows") or options.get("scaffold_logs") or options.get("manage_gitattributes") or options.get("manage_gitignore") or options.get("manage_release_bundle")) else {"files": {}, "obsolete_files": []}
    planned = list(gen["files"].keys())
    lang = str(data.get("lang") or "zh-TW")
    info = inspect_target_dir(target, planned, lang=lang, obsolete_files=gen.get("obsolete_files"))
    _send({"ok": True, **info})


def _wiz_generate(_send, _eff_target, data: dict) -> None:
    lang = str(data.get("lang") or "zh-TW")
    target = _eff_target()
    opts = _with_self_hosted_flag(target, data)
    errors = validate_options(opts, lang=lang)
    generated = generate_workflows(opts)
    payload = {"ok": len(errors) == 0, "errors": errors, "self_hosted": bool(opts.get("self_hosted")), **generated}
    if bool(data.get("include_inspect")) and target:
        info = inspect_target_dir(
            target,
            list(generated["files"].keys()),
            lang=lang,
            obsolete_files=generated.get("obsolete_files"),
        )
        payload["target_info"] = {"ok": True, **info}
    _send(payload)


def _wiz_diff_preview(_send, _eff_target, data: dict) -> None:
    target = _eff_target()
    options = _with_self_hosted_flag(target, data.get("options") or {})
    if not target or not Path(target).is_dir():
        _send({"ok": False, "error": "Target folder not found."}, status=HTTPStatus.BAD_REQUEST)
        return
    gen = generate_workflows(options)
    obsolete_present = [rel for rel in (gen.get("obsolete_files") or []) if (Path(target) / rel).is_file()]
    deselected_present = _find_deselected_managed_workflows(target, gen["files"], obsolete_present)
    _send({
        "ok": True,
        "diff": diff_file_map(target, gen["files"], include_content=True),
        "obsolete_files": obsolete_present,
        "deselected_managed_files": deselected_present,
    })


def _wiz_write(_send, _eff_target, data: dict) -> None:
    target_dir = _eff_target()
    overwrite = bool(data.get("overwrite", False))
    remove_deselected = bool(data.get("remove_deselected", False))
    options = _with_self_hosted_flag(target_dir, data.get("options") or {})
    lang = str(data.get("lang") or "zh-TW")
    errors = validate_options(options, lang=lang)
    if errors:
        _send({"ok": False, "error": errors[0], "errors": errors}, status=HTTPStatus.BAD_REQUEST)
        return
    generated = generate_workflows(options)
    info = inspect_target_dir(
        target_dir,
        list(generated["files"].keys()),
        lang=lang,
        obsolete_files=generated.get("obsolete_files"),
    )
    if not info.get("valid"):
        _send({"ok": False, "error": info.get("error", _tr(lang, "dir_invalid"))}, status=HTTPStatus.BAD_REQUEST)
        return
    root_path = Path(info["path"])
    skip_files, file_overrides = _normalize_override_maps(data)
    changed_files, unchanged_files, discarded_files = _filter_changed_files(root_path, generated["files"], skip_files, file_overrides)
    obsolete_present = [
        rel for rel in (info.get("obsolete_files") or [])
        if rel.replace("\\", "/") not in skip_files
    ]
    deselected_present = [
        rel for rel in _find_deselected_managed_workflows(info["path"], generated["files"], obsolete_present)
        if rel not in skip_files
    ]
    deselected_to_remove = deselected_present if remove_deselected else []
    modified_conflicts = [rel for rel in (info.get("conflicts") or []) if rel in changed_files]
    backup_targets: list[str] = []
    if overwrite:
        backup_targets.extend(modified_conflicts)
        backup_targets.extend(obsolete_present)
    if deselected_to_remove:
        backup_targets.extend(deselected_to_remove)
    backup_targets = list(dict.fromkeys(backup_targets))
    backup_path = backup_existing_workflows(root_path, backup_targets) if backup_targets else None
    report = write_workflows(info["path"], changed_files, overwrite=overwrite, gitignore_entries=generated.get("gitignore_entries"))
    if discarded_files:
        report["skipped"] = list(report.get("skipped") or []) + discarded_files
    report["unchanged"] = unchanged_files
    report["discarded"] = discarded_files
    removed_obsolete = _remove_obsolete_workflows(root_path, obsolete_present) if overwrite else []
    removed_deselected = _remove_obsolete_workflows(root_path, deselected_to_remove) if deselected_to_remove else []
    removed = removed_obsolete + removed_deselected
    if options.get("workflows"):
        tpl_hashes = {
            _norm_rel_path(k): _sha256_text(v)
            for k, v in (generated.get("files") or {}).items()
        }
        upsert_registry_entry(
            info["path"],
            options,
            report["written"],
            template_hashes=tpl_hashes,
            template_texts=dict(generated.get("files") or {}),
            removed_files=removed,
        )
    repos = load_registry_with_status()
    _send({
        "ok": True,
        **report,
        "removed": removed,
        "removed_deselected": removed_deselected,
        "backup_path": backup_path,
        "checklist": generated["checklist"],
        "repos": repos,
    })


def _apply_preview_release_extras(release: dict, opts: dict, repo_slug: str, tag: str) -> dict:
    """Attach optional prerelease flag and sample asset list for live Discord embed preview."""
    is_pre = bool(opts.get("prerelease", False))
    if is_pre:
        release["prerelease"] = True
    if bool(opts.get("discord_include_assets", False)):
        repo_short = repo_slug.split("/")[-1] if "/" in repo_slug else (repo_slug or "project")
        zip_tpl = str(opts.get("bundle_zip_name") or "{repo}-{tag}.zip").strip() or "{repo}-{tag}.zip"
        zip_nm = release_bundle.resolve_bundle_zip_name(zip_tpl, repo_short, tag)
        tag_url = release["html_url"]
        assets = [{"name": zip_nm, "size": 524288, "browser_download_url": tag_url}]
        if bool(opts.get("generate_sha256", False)):
            assets.append({"name": "SHA256SUMS.txt", "size": 128, "browser_download_url": tag_url})
        release["assets"] = assets
    return {
        "include_assets": bool(opts.get("discord_include_assets", False)),
        "thread_id": str(opts.get("discord_thread_id") or "").strip(),
        "thread_name": str(opts.get("discord_thread_name") or "").strip(),
        "suppress_notifications": bool(opts.get("discord_suppress_notifications", False)),
        "silent_tags": str(opts.get("discord_silent_tags") or "").strip(),
        "prerelease_routing": bool(opts.get("use_prerelease_webhook", False)),
        "prerelease_channel": bool(opts.get("use_prerelease_webhook", False) and is_pre),
    }


def _opt_str(d: dict, key: str, default: str = "") -> str:
    return str(d.get(key) or default).strip()


def _resolve_embed_preview_source(opts: dict, target_dir_raw: str) -> dict:
    prefix = _opt_str(opts, "tag_prefix", "v")
    raw_ver = _opt_str(opts, "init_version", "0.0.1").lstrip("vVuU") or "0.0.1"
    status_tag = _opt_str(opts, "init_status", "MAJOR").upper() or "MAJOR"
    desc_line = _opt_str(opts, "init_description", "project online") or "project online"
    result = {
        "tag": f"{prefix}{raw_ver}",
        "status_tag": status_tag,
        "desc_line": desc_line,
        "body_md": f"## [{status_tag}] {desc_line}\n\n- Preview generated from current Discord options",
        "latest_detail": None,
        "source_kind": "sample",
    }
    if not target_dir_raw:
        return result
    tp = Path(target_dir_raw).expanduser()
    logs_dir_name = _opt_str(opts, "logs_dir", "logs") or "logs"
    cand_logs = tp / logs_dir_name
    if not cand_logs.is_dir() and (tp / "log").is_dir():
        cand_logs = tp / "log"
    if not cand_logs.is_dir():
        return result
    try:
        import log_utils
        latest = log_utils.find_latest_log_entry(cand_logs)
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        return result
    if not latest:
        return result
    ver_str = _opt_str(latest, "version")
    result.update({
        "tag": ver_str if ver_str.lower().startswith(prefix.lower()) else f"{prefix}{ver_str}",
        "status_tag": _opt_str(latest, "status").upper(),
        "desc_line": _opt_str(latest, "discord_description") or _opt_str(latest, "description"),
        "body_md": str(latest.get("body") or ""),
        "latest_detail": {
            "status": latest.get("status") or "",
            "description": latest.get("description") or "",
            "discord_description": latest.get("discord_description") or "",
        },
        "source_kind": "local_log",
    })
    return result


def _resolve_embed_preview_repo_context(data: dict, opts: dict, target_dir_raw: str) -> dict:
    tp = Path(target_dir_raw).expanduser() if target_dir_raw else None
    repo_name = str(data.get("repo_name") or (tp.name if tp else "") or opts.get("package_name") or "project-repo").strip()
    eff_site = _opt_str(opts, "site_url")
    m_site = re.match(r"^https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+?)(?:\.git)?/?$", eff_site, re.IGNORECASE)
    site_slug = f"{m_site.group(1)}/{m_site.group(2)}" if m_site else ""
    detected_slug = tool_runtime.detect_github_slug(tp) if tp else ""
    valid_slug = detected_slug if "/" in detected_slug else ""
    fallback_slug = repo_name if "/" in repo_name else f"owner/{repo_name}"
    repo_slug = str(data.get("repo_slug") or valid_slug or site_slug or fallback_slug).strip()
    wfs = set(data.get("workflows") or opts.get("workflows") or [])
    pkg_fallback = opts.get("package_name") if ("pypi" in wfs or "pypi-publish" in wfs) else ""
    return {
        "eff_site": eff_site,
        "repo_slug": repo_slug,
        "repo_owner": repo_slug.split("/")[0] if "/" in repo_slug else "owner",
        "detected_actor": tool_runtime.detect_git_actor(tp) if tp else "",
        "eff_pypi": str(opts.get("pypi_package") or pkg_fallback or "").strip(),
    }


def _build_embed_preview_meta(payload: dict, resolved_cfg: dict, cfg: dict, tag: str, source_kind: str, dc_ext: dict) -> dict:
    embed = payload["embeds"][0]
    resolved_layout = resolved_cfg.get("layout") if isinstance(resolved_cfg, dict) else {}
    layout_dict = resolved_layout if isinstance(resolved_layout, dict) else {}
    resolved_defaults = {
        k: _opt_str(layout_dict, k)
        for k in ("author_mode", "author_name", "author_url", "author_icon_url")
        if _opt_str(layout_dict, k)
    }
    colors = (resolved_cfg.get("colors") if isinstance(resolved_cfg, dict) else None) or cfg.get("colors") or {}
    return {
        "color_hex": f"#{embed['color']:06X}",
        "tag": tag,
        "source": source_kind,
        "status_colors": colors,
        "resolved_defaults": resolved_defaults,
        "delivery": {
            "silent": bool(int(payload.get("flags") or 0) & discord_release.DISCORD_SUPPRESS_NOTIFICATIONS_FLAG),
            "thread_id": dc_ext["thread_id"],
            "thread_name": str(payload.get("thread_name") or ""),
            "prerelease_routing": dc_ext["prerelease_routing"],
            "prerelease_channel": dc_ext["prerelease_channel"],
            "include_assets": dc_ext["include_assets"],
        },
    }


def _wiz_embed_preview(_send, _eff_target, data: dict) -> None:
    try:
        cfg = discord_release.load_config(_embed_studio.CONFIG_PATH)
        opts = data.get("options") or data
        target_dir_raw = _eff_target()
        src = _resolve_embed_preview_source(opts, target_dir_raw)
        ctx = _resolve_embed_preview_repo_context(data, opts, target_dir_raw)
        tag, status_tag, desc_line = src["tag"], src["status_tag"], src["desc_line"]
        repo_slug = ctx["repo_slug"]
        resolved_cfg = discord_release.resolve_config_for_repo(cfg, repo_slug)
        release_name = f"[{status_tag}] {desc_line}".strip() if (status_tag and desc_line) else (desc_line or tag)
        release = {
            "tag_name": tag,
            "name": release_name,
            "body": src["body_md"],
            "html_url": f"https://github.com/{repo_slug}/releases/tag/{tag}",
            "published_at": "2026-12-01T10:13:00Z",
            "author": {"login": ctx["repo_owner"], "avatar_url": ""},
        }
        dc_ext = _apply_preview_release_extras(release, opts, repo_slug, tag)
        payload = discord_release.build_payload(
            release, repo_slug,
            site_url=ctx["eff_site"],
            banner_url=_opt_str(opts, "banner_url"),
            pypi_package=ctx["eff_pypi"],
            thumbnail_url=_opt_str(opts, "thumbnail_url"),
            docs_url=_opt_str(opts, "docs_url"),
            changelog_url=_opt_str(opts, "changelog_url"),
            mention_role_id=_opt_str(opts, "mention_role_id"),
            author_mode=_opt_str(opts, "author_mode"),
            author_name=_opt_str(opts, "author_name"),
            author_url=_opt_str(opts, "author_url"),
            author_icon_url=_opt_str(opts, "author_icon_url"),
            github_actor=ctx["detected_actor"],
            config=resolved_cfg,
            include_assets=dc_ext["include_assets"],
            thread_id=dc_ext["thread_id"],
            thread_name=dc_ext["thread_name"],
            suppress_notifications=dc_ext["suppress_notifications"],
            silent_tags=dc_ext["silent_tags"],
            detail=src["latest_detail"],
        )
        meta = _build_embed_preview_meta(payload, resolved_cfg, cfg, tag, src["source_kind"], dc_ext)
        _send({"ok": True, "payload": payload, "meta": meta})
    except Exception as exc:
        _send({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _wiz_release_bundle_preview(_send, _eff_target, data: dict) -> None:
    target = _eff_target()
    if not target or not Path(target).expanduser().is_dir():
        _send({"ok": False, "error": "Target folder not found."}, status=HTTPStatus.BAD_REQUEST)
        return
    root = Path(target).expanduser().resolve()
    opts = data.get("options") if isinstance(data.get("options"), dict) else data
    ei_raw = opts.get("gitattributes_export_ignore") if "gitattributes_export_ignore" in opts else data.get("export_ignore")
    managed_bundle = bool(opts.get("manage_release_bundle"))
    has_bundle_json = (root / ".release_bundle.json").is_file()
    det_bundle = None if has_bundle_json else _detect_builtin_bundle_script(root)
    b_cfg = data.get("bundle_config") if isinstance(data.get("bundle_config"), dict) else None
    bundle_source = ".release_bundle.json"
    if b_cfg is None and (managed_bundle or det_bundle is not None):
        has_form_inc = bool(str(opts.get("bundle_include_paths") or "").strip())
        if managed_bundle or has_form_inc:
            b_cfg = {
                "zip_name": str(opts.get("bundle_zip_name") or "{repo}-{tag}.zip"),
                "include_paths": opts.get("bundle_include_paths") or "",
                "exclude_globs": opts.get("bundle_exclude_globs") or "",
                "wrap_root_dir": bool(opts.get("bundle_wrap_root_dir", True)),
                "version_json": bool(opts.get("bundle_version_json", False)),
                "sha256": bool(opts.get("generate_sha256", False)),
            }
            if not managed_bundle and det_bundle is not None:
                bundle_source = det_bundle.get("source") or "scripts/build_release_bundle.py"
        elif det_bundle is not None:
            b_cfg = dict(det_bundle)
            bundle_source = det_bundle.get("source") or "scripts/build_release_bundle.py"
    try:
        res = release_bundle.preview_release_export(root, export_ignore=ei_raw or "", bundle_config=b_cfg)
        if isinstance(res.get("bundle"), dict):
            res["bundle"]["managed"] = managed_bundle or isinstance(data.get("bundle_config"), dict)
            res["bundle"]["source"] = bundle_source
        ga_path = root / ".gitattributes"
        if ga_path.is_file():
            res["existing_export_ignore"] = release_bundle.parse_gitattributes_export_ignore(
                ga_path.read_text(encoding="utf-8", errors="ignore")
            )["all_entries"]
        else:
            res["existing_export_ignore"] = []
        if det_bundle is not None:
            res["detected_bundle"] = det_bundle
        _send(res)
    except Exception as exc:
        _send({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _wiz_repo_rule_tree(_send, _eff_target, data):
    target = _eff_target()
    if not target or not Path(target).expanduser().is_dir():
        _send({"ok": False, "error": "Target folder not found."}, status=HTTPStatus.BAD_REQUEST)
        return
    root = Path(target).expanduser().resolve()
    mode = str(data.get("mode") or "gitignore").strip().lower()
    opts = data.get("options") if isinstance(data.get("options"), dict) else {}
    managed_rules = data.get("managed_rules")
    if managed_rules is None:
        if mode == "gitattributes":
            managed_rules = opts.get("gitattributes_export_ignore")
        elif mode == "bundle":
            managed_rules = opts.get("bundle_exclude_globs")
        else:
            managed_rules = opts.get("gitignore_entries")
    include_paths = data.get("include_paths")
    if include_paths is None and mode == "bundle":
        include_paths = opts.get("bundle_include_paths")
    try:
        res = release_bundle.preview_repo_rule_tree(
            root, mode=mode, managed_rules=managed_rules or "", include_paths=include_paths or ""
        )
        _send(res)
    except Exception as exc:
        _send({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)



_PRE_COMMIT_MARKER = "# AZUWORKFLOWS_PRE_COMMIT"
_PRE_COMMIT_BODY = r"""#!/usr/bin/env python3
# AZUWORKFLOWS_PRE_COMMIT
import fnmatch
import os
import subprocess
import sys
from pathlib import Path


def _staged_files(root: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"],
        cwd=str(root),
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [p for p in proc.stdout.decode("utf-8", errors="replace").split("\0") if p]


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    staged = _staged_files(root)
    if not staged:
        return 0
    errors: list[str] = []
    for rel in staged:
        norm = rel.replace("\\", "/")
        name = os.path.basename(norm)
        if name == ".env" or name.startswith(".env.") or fnmatch.fnmatch(norm, "*_ori.*"):
            errors.append(f"[guard] Forbidden staged file: {norm}")
            continue
        fp = root / norm
        if fp.is_file() and fp.stat().st_size > 10 * 1024 * 1024:
            errors.append(f"[guard] File exceeds 10 MiB ({fp.stat().st_size // (1024*1024)} MiB): {norm}")
    text_insp = root / "tools" / "text_inspector.py"
    if text_insp.is_file():
        for rel in staged:
            fp = root / rel.replace("\\", "/")
            if not fp.is_file():
                continue
            r = subprocess.run([sys.executable, str(text_insp), "--strict-warn", str(fp)], cwd=str(root), check=False)
            if r.returncode != 0:
                errors.append(f"[text_inspector] Encoding or text check failed: {rel}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""


def get_pre_commit_status(target_dir: str) -> dict:
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else None
    if not root or not root.is_dir():
        return {"ok": False, "error": "Target directory does not exist."}
    git_dir = root / ".git"
    if not git_dir.exists():
        return {"ok": True, "is_git": False, "installed": False, "managed": False, "hook_path": ""}
    hook_path = git_dir / "hooks" / "pre-commit"
    if not hook_path.is_file():
        return {"ok": True, "is_git": True, "installed": False, "managed": False, "hook_path": str(hook_path)}
    txt = hook_path.read_text(encoding="utf-8", errors="ignore")
    return {
        "ok": True,
        "is_git": True,
        "installed": True,
        "managed": _PRE_COMMIT_MARKER in txt,
        "hook_path": str(hook_path),
    }


def install_pre_commit_hook(target_dir: str, action: str = "install") -> dict:
    st = get_pre_commit_status(target_dir)
    if not st.get("ok"):
        return st
    if not st.get("is_git"):
        return {"ok": False, "error": "Target directory is not a Git repository (.git not found)."}
    hook_path = Path(st["hook_path"])
    if action == "status":
        return st
    if action == "uninstall":
        if not hook_path.is_file():
            return {**st, "changed": False, "message": "pre-commit hook is not installed."}
        if not st.get("managed"):
            return {"ok": False, "error": "Existing pre-commit hook is not managed by AzuWorkflows; refusing to delete."}
        hook_path.unlink()
        return {"ok": True, "is_git": True, "installed": False, "managed": False, "hook_path": str(hook_path), "changed": True}
    hook_path.parent.mkdir(parents=True, exist_ok=True)
    if hook_path.is_file() and not st.get("managed"):
        backup_existing_workflows(Path(target_dir).resolve(), [".git/hooks/pre-commit"])
    hook_path.write_text(_PRE_COMMIT_BODY, encoding="utf-8", newline="\n")
    try:
        mode = hook_path.stat().st_mode
        hook_path.chmod(mode | 0o111)
    except OSError:
        pass
    return {"ok": True, "is_git": True, "installed": True, "managed": True, "hook_path": str(hook_path), "changed": True}


def _is_reusable_workflow_call_only(txt: str) -> bool:
    """Return True when a workflow YAML only triggers via `on: workflow_call`."""
    lines = txt.splitlines()
    for idx, line in enumerate(lines):
        m_inline = re.match(r"""^["']?on["']?\s*:\s*(.+?)\s*(?:#.*)?$""", line)
        if not m_inline:
            if re.match(r"""^["']?on["']?\s*:\s*(?:#.*)?$""", line):
                triggers: set[str] = set()
                base_indent: int | None = None
                for sub in lines[idx + 1:]:
                    stripped = sub.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    indent = len(sub) - len(sub.lstrip(" "))
                    if indent == 0:
                        break
                    if base_indent is None:
                        base_indent = indent
                    if indent == base_indent:
                        km = re.match(r'^([A-Za-z0-9_-]+)\s*:', stripped)
                        if km:
                            triggers.add(km.group(1))
                return triggers == {"workflow_call"}
            continue
        val = m_inline.group(1).strip().strip("[]").strip()
        parts = [p.strip().strip("'\"") for p in val.split(",") if p.strip()]
        return parts == ["workflow_call"]
    return False


def check_repo_gh_health(target_dir: str) -> dict:
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else None
    if not root or not root.is_dir():
        return {"ok": False, "error": "Target directory does not exist."}
    required_secrets: set[str] = set()
    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir():
        for yml in wf_dir.glob("*.y*ml"):
            txt = yml.read_text(encoding="utf-8", errors="ignore")
            if _is_reusable_workflow_call_only(txt):
                continue
            code_txt = "\n".join(
                re.sub(r"(?:^|\s)#.*$", "", ln)
                for ln in txt.splitlines()
                if not ln.lstrip().startswith("#")
            )
            for m in re.finditer(r"secrets\.([A-Z0-9_]+)", code_txt):
                name = m.group(1)
                if name != "GITHUB_TOKEN":
                    required_secrets.add(name)
    gh_status = tool_runtime.get_gh_status(root)
    gh_bin = gh_status.get("gh_bin") or ""
    if not gh_bin:
        return {
            "ok": True,
            "gh_available": False,
            "gh_authenticated": False,
            "install_cmd": gh_status.get("install_cmd", ""),
            "can_auto_install": bool(gh_status.get("can_auto_install", False)),
            "login_cmd": gh_status.get("login_cmd", ""),
            "required_secrets": sorted(required_secrets),
            "configured_secrets": [],
            "missing_secrets": sorted(required_secrets),
            "recent_runs": [],
            "error": "GitHub CLI (gh) not found in PATH.",
        }
    configured: list[str] = []
    sec_err = ""
    sec_proc = subprocess.run(
        [gh_bin, "secret", "list"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
        check=False,
    )
    if sec_proc.returncode == 0:
        for line in sec_proc.stdout.splitlines():
            parts = line.strip().split()
            if parts:
                configured.append(parts[0])
    else:
        sec_err = (sec_proc.stderr or sec_proc.stdout or "").strip()
    runs: list[dict] = []
    run_err = ""
    run_proc = subprocess.run(
        [gh_bin, "run", "list", "--limit", "5", "--json", "databaseId,displayTitle,status,conclusion,workflowName,url,createdAt"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
        check=False,
    )
    if run_proc.returncode == 0:
        try:
            runs = json.loads(run_proc.stdout or "[]")
        except ValueError:
            runs = []
    else:
        run_err = (run_proc.stderr or run_proc.stdout or "").strip()
    missing = sorted(s for s in required_secrets if s not in set(configured))
    return {
        "ok": True,
        "gh_available": True,
        "gh_authenticated": bool(gh_status.get("authenticated", False)),
        "install_cmd": gh_status.get("install_cmd", ""),
        "can_auto_install": bool(gh_status.get("can_auto_install", False)),
        "login_cmd": gh_status.get("login_cmd", ""),
        "required_secrets": sorted(required_secrets),
        "configured_secrets": sorted(set(configured)),
        "missing_secrets": missing,
        "recent_runs": runs,
        "error": sec_err or run_err,
    }


_GH_SECRET_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")


def set_repo_gh_secret(target_dir: str, name: str, value: str) -> dict:
    """Set a GitHub Actions repository secret via `gh secret set` using stdin (never CLI args)."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else None
    if not root or not root.is_dir():
        return {"ok": False, "name": "", "error": "Target directory does not exist."}
    sec_name = str(name or "").strip()
    if not _GH_SECRET_NAME_RE.match(sec_name) or sec_name.startswith("GITHUB_"):
        return {"ok": False, "name": sec_name, "error": "Invalid secret name (must match A-Z, 0-9, _ and not start with GITHUB_)."}
    sec_val = str(value or "")
    if not sec_val.strip():
        return {"ok": False, "name": sec_name, "error": "Secret value cannot be empty."}
    gh_status = tool_runtime.get_gh_status(root)
    gh_bin = gh_status.get("gh_bin") or ""
    if not gh_bin:
        return {"ok": False, "name": sec_name, "error": "GitHub CLI (gh) not found in PATH."}
    if not gh_status.get("authenticated", False):
        return {"ok": False, "name": sec_name, "error": "GitHub CLI is not authenticated. Sign in first."}
    try:
        proc = subprocess.run(
            [gh_bin, "secret", "set", sec_name],
            cwd=str(root),
            input=sec_val,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "name": sec_name, "error": "Timed out while setting secret via gh CLI."}
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "Failed to set secret.").strip()
        if sec_val and sec_val in err:
            err = err.replace(sec_val, "***")
        return {"ok": False, "name": sec_name, "error": err[:300]}
    return {"ok": True, "name": sec_name, "error": ""}


def fetch_gh_runs(target_dir: str, limit: int = 5) -> dict:
    """List recent GitHub Actions workflow runs for target_dir using gh CLI."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else None
    if not root or not root.is_dir():
        return {"ok": False, "error": "Target directory does not exist."}
    gh_bin = tool_runtime.find_gh_bin()
    if not gh_bin:
        return {"ok": True, "gh_available": False, "runs": [], "error": "GitHub CLI (gh) not found in PATH."}
    lim = max(1, min(20, int(limit or 5)))
    proc = subprocess.run(
        [
            gh_bin, "run", "list", "--limit", str(lim),
            "--json", "databaseId,displayTitle,status,conclusion,workflowName,headBranch,url,createdAt,updatedAt",
        ],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        return {"ok": True, "gh_available": True, "runs": [], "error": (proc.stderr or proc.stdout or "").strip()}
    try:
        runs = json.loads(proc.stdout or "[]")
    except ValueError:
        runs = []
    return {"ok": True, "gh_available": True, "runs": runs if isinstance(runs, list) else [], "error": ""}


def fetch_gh_run_failed_log(target_dir: str, run_id: str | int) -> dict:
    """Fetch failed-step logs for a specific GitHub Actions run ID via gh CLI."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else None
    if not root or not root.is_dir():
        return {"ok": False, "error": "Target directory does not exist."}
    rid = str(run_id or "").strip()
    if not rid.isdigit():
        return {"ok": False, "error": "Invalid run_id (must be numeric)."}
    gh_bin = tool_runtime.find_gh_bin()
    if not gh_bin:
        return {"ok": False, "error": "GitHub CLI (gh) not found in PATH."}
    proc = subprocess.run(
        [gh_bin, "run", "view", rid, "--log-failed"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0 and not out:
        return {"ok": False, "run_id": rid, "log": "", "error": err or f"gh exited with {proc.returncode}"}
    # Cap log length for snappy UI rendering
    if len(out) > 24000:
        out = out[-24000:]
    return {"ok": True, "run_id": rid, "log": out or "(No failed step output)", "error": ""}


def _wiz_gh_health(_send, _eff_target, data: dict) -> None:
    _send(check_repo_gh_health(_eff_target()))


def _wiz_gh_secret_set(_send, _eff_target, data: dict) -> None:
    res = set_repo_gh_secret(_eff_target(), str(data.get("name") or ""), str(data.get("value") or ""))
    _send(res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)


def _wiz_gh_status(_send, _eff_target, data: dict) -> None:
    _send(tool_runtime.get_gh_status(_eff_target()))


def _wiz_gh_install(_send, _eff_target, data: dict) -> None:
    _send(tool_runtime.install_gh_cli())


def _wiz_gh_launch_login(_send, _eff_target, data: dict) -> None:
    _send(tool_runtime.launch_gh_login(_eff_target()))


def _wiz_gh_job_start(_send, _eff_target, data: dict) -> None:
    _send(tool_runtime.start_gh_setup_job(str(data.get("action") or ""), _eff_target()))


def _wiz_gh_job_poll(_send, _eff_target, data: dict) -> None:
    _send(tool_runtime.poll_gh_setup_job(str(data.get("job_id") or ""), int(data.get("offset") or 0)))


def _wiz_gh_logout(_send, _eff_target, data: dict) -> None:
    _send(tool_runtime.logout_gh_cli(_eff_target(), str(data.get("user") or "")))


def _wiz_pre_commit(_send, _eff_target, data: dict) -> None:
    action = str(data.get("action") or "status").strip().lower()
    if action not in ("status", "install", "uninstall"):
        action = "status"
    _send(install_pre_commit_hook(_eff_target(), action=action))


def _wiz_wiki_delegate(send, eff_target, data, action: str):
    from tools import git_workbench
    tgt = eff_target() or str(ROOT_DIR)
    if action == "status":
        res = git_workbench.gh_wiki_status(tgt)
    elif action == "enable":
        res = git_workbench.gh_wiki_enable(tgt)
    else:
        res = git_workbench.gh_wiki_preview(
            tgt,
            docs_dir=str(data.get("docs_dir") or "docs"),
            sync_readme=bool(data.get("sync_readme", True)),
            generate_sidebar=bool(data.get("generate_sidebar", True)),
            exclude_patterns=str(data.get("exclude_patterns") or ""),
            rewrite_images=bool(data.get("rewrite_images", True)),
            repo=str(data.get("repo") or ""),
            branch=str(data.get("branch") or "main"),
        )
    send(res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)


def _wiz_pypi_delegate(send, eff_target, data, action: str):
    try:
        from . import pypi_wizard as _pw
    except ImportError:
        import pypi_wizard as _pw
    tgt = eff_target()
    pkg = str(data.get("package_name") or "").strip()
    env_name = str(data.get("environment_name") or "pypi").strip() or "pypi"
    en_test = bool(data.get("enable_testpypi", False))
    owner_repo = str(data.get("owner_repo") or "").strip()
    try:
        if action == "readiness":
            res = _pw.inspect_pypi_readiness(
                tgt, package_name=pkg, environment_name=env_name,
                enable_testpypi=en_test, owner_repo=owner_repo, root_dir=ROOT_DIR,
            )
        elif action == "scaffold":
            res = _pw.scaffold_pypi_structure(
                tgt, pkg,
                version=str(data.get("version") or "0.1.0"),
                description=str(data.get("description") or ""),
                environment_name=env_name, enable_testpypi=en_test,
                owner_repo=owner_repo, root_dir=ROOT_DIR,
            )
        elif action == "verify":
            res = _pw.verify_pypi_wheel(
                tgt, package_name=pkg, environment_name=env_name,
                enable_testpypi=en_test, owner_repo=owner_repo, root_dir=ROOT_DIR,
            )
        else:
            res = _pw.set_pypi_oidc_confirmed(
                tgt, bool(data.get("confirmed", True)),
                package_name=pkg, environment_name=env_name,
                enable_testpypi=en_test, owner_repo=owner_repo, root_dir=ROOT_DIR,
            )
        send(res, HTTPStatus.OK)
    except (ValueError, OSError) as exc:
        send({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)


_WIZARD_POST_ROUTES = {
    "/api/read-existing": _wiz_read_existing,
    "/api/inspect-target": _wiz_inspect_target,
    "/api/generate": _wiz_generate,
    "/api/diff-preview": _wiz_diff_preview,
    "/api/write": _wiz_write,
    "/api/embed-preview": _wiz_embed_preview,
    "/api/release-bundle-preview": _wiz_release_bundle_preview,
    "/api/repo-rule-tree": _wiz_repo_rule_tree,
    "/api/gh-health": _wiz_gh_health,
    "/api/gh-secret-set": _wiz_gh_secret_set,
    "/api/gh-status": _wiz_gh_status,
    "/api/gh-install": _wiz_gh_install,
    "/api/gh-launch-login": _wiz_gh_launch_login,
    "/api/gh-job-start": _wiz_gh_job_start,
    "/api/gh-job-poll": _wiz_gh_job_poll,
    "/api/gh-logout": _wiz_gh_logout,
    "/api/pre-commit": _wiz_pre_commit,
    "/api/git-wb/wiki-status": lambda s, e, d: _wiz_wiki_delegate(s, e, d, "status"),
    "/api/git-wb/wiki-enable": lambda s, e, d: _wiz_wiki_delegate(s, e, d, "enable"),
    "/api/git-wb/wiki-preview": lambda s, e, d: _wiz_wiki_delegate(s, e, d, "preview"),
    "/api/pypi/readiness": lambda s, e, d: _wiz_pypi_delegate(s, e, d, "readiness"),
    "/api/pypi/scaffold": lambda s, e, d: _wiz_pypi_delegate(s, e, d, "scaffold"),
    "/api/pypi/verify-wheel": lambda s, e, d: _wiz_pypi_delegate(s, e, d, "verify"),
    "/api/pypi/oidc-confirm": lambda s, e, d: _wiz_pypi_delegate(s, e, d, "oidc"),
}


def handle_wizard_post(handler, req_path: str, data: dict, locked_target_dir: str | Path | None = None) -> bool:
    """Handle core workflow wizard POST endpoints (reusable by both init_workflow and project_hub)."""
    fn = _WIZARD_POST_ROUTES.get(req_path)
    if fn is None:
        return False

    def _send(payload: dict, status: HTTPStatus = HTTPStatus.OK):
        tool_runtime.send_json(handler, payload, status=status)

    def _eff_target() -> str:
        if locked_target_dir is not None:
            return str(Path(locked_target_dir).resolve())
        return str(data.get("target_dir") or "").strip()

    fn(_send, _eff_target, data)
    return True


def _serve_static_tool_page(handler, req_path: str) -> bool:
    """Serve static HTML tool pages with shared UI injection via a declarative route map."""
    norm = "/" if req_path in ("/", "/index.html") else req_path.rstrip("/")
    static_pages = {
        "/": (HUB_HTML_PATH, None),
        "/hub": (HUB_HTML_PATH, None),
        "/wizard": (HTML_PATH, None),
        "/embed-studio": (EMBED_STUDIO_HTML_PATH, None),
        "/exif-inspector": (EXIF_HTML_PATH, True),
        "/text-inspector": (TEXT_INSPECTOR_HTML_PATH, True),
        "/repo-guard": (REPO_GUARD_HTML_PATH, True),
        "/svg-studio": (SVG_STUDIO_HTML_PATH, True),
        "/seo-inspector": (SEO_INSPECTOR_HTML_PATH, True),
        "/seo-studio": (SEO_STUDIO_HTML_PATH, True),
        "/dep-auditor": (DEP_AUDITOR_HTML_PATH, True),
        "/launcher-builder": (LAUNCHER_BUILDER_HTML_PATH, True),
        "/link-checker": (LINK_CHECKER_HTML_PATH, True),
        "/git-workbench": (GIT_WORKBENCH_HTML_PATH, True),
        "/release-bundle": (RELEASE_BUNDLE_HTML_PATH, True),
        "/repo-docs-studio": (REPO_DOCS_HTML_PATH, True),
        "/image-tool": (IMAGE_TOOL_HTML_PATH, False),
        "/webp-converter": (WEBP_CONVERTER_HTML_PATH, True),
        "/media-pipeline": (TOOLS_DIR / "media_pipeline.html", True),
        "/ui-kit": (TOOLS_DIR / "ui_kit.html", True),
    }
    entry = static_pages.get(norm)
    if entry is not None:
        html_path, inc_css = entry
        raw = html_path.read_bytes()
        body = tool_runtime.inject_shared_ui(raw, ROOT_DIR, external_assets=True) if inc_css is None else tool_runtime.inject_shared_ui(raw, ROOT_DIR, include_base_css=inc_css, include_diff_ui=None, external_assets=True)
        tool_runtime.send_bytes(handler, body, "text/html; charset=utf-8")
        return True
    optional_pages = {
        "/i18n-studio": ("i18n_studio", i18n_studio, I18N_HTML_PATH),
        "/tool-scaffolder": ("tool_scaffolder", tool_scaffolder, SCAFFOLDER_HTML_PATH),
        "/shared-library": ("shared_lib", shared_lib, SHARED_LIB_HTML_PATH),
    }
    opt = optional_pages.get(norm)
    if opt is not None:
        mod_name, mod_obj, html_path = opt
        if mod_obj is None or not html_path.is_file():
            handler._send_json({"ok": False, "error": f"{mod_name} is not included in this package."}, status=HTTPStatus.NOT_FOUND)
            return True
        body = tool_runtime.inject_shared_ui(html_path.read_bytes(), ROOT_DIR, include_base_css=True, external_assets=True)
        tool_runtime.send_bytes(handler, body, "text/html; charset=utf-8")
        return True
    return False


def _serve_default_root(handler, req_path: str, default_root: Path | None = None) -> bool:
    """Serve /api/*/default-root JSON payloads for integrated local tools."""
    from tools import default_root_router as _drr
    return _drr.serve_default_root(handler, req_path, default_root=default_root, root_dir=ROOT_DIR)


def dispatch_utility_tool_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    """Dispatch POST requests for integrated utility tools."""
    from tools import default_root_router as _drr
    return _drr.dispatch_utility_tool_post(handler, req_path, data, default_root=default_root, root_dir=ROOT_DIR)


def _handle_hub_get(handler, req_path: str, req_qs: dict) -> bool:
    if req_path == "/api/hub/status":
        cfg = load_hub_config()
        visible_tools, tool_layout = _hub_server.apply_tool_layout(cfg.get("tools", []), cfg)
        raw_tgt = (req_qs.get("target_dir") or [""])[0]
        try:
            eff_root = _hub_server._resolve_allowed_backup_root(ROOT_DIR, raw_tgt)
        except ValueError:
            eff_root = ROOT_DIR.resolve()
        if eff_root == ROOT_DIR.resolve():
            task_defs = _hub_server.merge_builtin_hub_tasks(cfg.get("tasks"))
        else:
            task_defs = _hub_server.list_hub_tasks_for_repo(eff_root)
        handler._send_json({
            "brand": cfg.get("brand", "AzuWorkflows"),
            "title": cfg.get("title", "AzuWorkflows Local Tools Hub"),
            "subtitle": cfg.get("subtitle", ""),
            "tools": visible_tools,
            "tool_layout": tool_layout,
            "tasks": [_hub_task_snapshot(t, root_dir=eff_root) for t in task_defs],
            "tasks_target_dir": str(eff_root),
            "tasks_target_name": eff_root.name,
            "guides": cfg.get("guides", []),
            "repo_url": _hub_server.resolve_github_repo_url(ROOT_DIR, cfg),
        })
        return True
    if req_path == "/api/hub/managed-projects":
        rows = []
        for entry in load_registry():
            raw_dir = str(entry.get("target_dir") or "").strip()
            if not raw_dir:
                continue
            p = Path(raw_dir)
            exists = p.is_dir()
            rows.append({
                "repo_name": str(entry.get("repo_name") or p.name),
                "target_dir": raw_dir,
                "exists": exists,
                "has_site": exists and ((p / "index_local.html").is_file() or (p / "index.html").is_file()),
                "has_logs": exists and ((p / "logs").is_dir() or (p / "log").is_dir()),
            })
        handler._send_json({"ok": True, "projects": rows})
        return True
    if _hub_server.dispatch_common_hub_get(handler, req_path, req_qs, root_dir=ROOT_DIR, load_cfg_fn=load_hub_config):
        return True
    if req_path == "/api/hub/versions":
        cfg = load_hub_config()
        targets = _hub_server.build_hub_version_targets(
            cfg,
            ["tools/hub.html", "tools/hub_assets", "tools/hub_config.json", "tools/tool_runtime.py", "tools/shared_ui.js", "tools/shared_ui_widgets.js", "tools/shared_ui_layout.js"],
        )
        handler._send_json(tool_runtime.resolve_repo_versions(ROOT_DIR, targets))
        return True
    if req_path == "/api/hub/guide":
        cfg = load_hub_config()
        req_file = (req_qs.get("file") or [""])[0]
        allowed = {g.get("file") for g in (cfg.get("guides") or []) if g.get("file")}
        if req_file not in allowed:
            handler._send_json({"error": "Guide not found"}, status=HTTPStatus.NOT_FOUND)
            return True
        gp = (ROOT_DIR / req_file).resolve()
        req_lang = (req_qs.get("lang") or [""])[0]
        eff_gp = tool_runtime.resolve_localized_guide(gp, req_lang) or gp
        if eff_gp.is_file():
            content = eff_gp.read_text(encoding="utf-8")
        elif req_file.strip().lstrip("/").upper() == "LICENSE":
            content = _hub_server.read_installed_license_text() or "# Guide not found"
        else:
            content = "# Guide not found"
        handler._send_json({"ok": True, "file": req_file, "content": content})
        return True
    return False


def _handle_vls_get(handler, req_path: str, req_qs: dict) -> None:
    from scripts.version_log_studio.studio_server import handle_vls_get, send_vls_media
    from scripts.version_log_studio.version_engine import VersionLogEngine
    target_root = Path((req_qs.get("root") or [str(ROOT_DIR)])[0]).expanduser().resolve()
    eng = VersionLogEngine(target_root, config_store_dir=_project_configs_dir())
    sub = req_path[len("/api/vls"):]
    try:
        if sub == "/media":
            send_vls_media(handler, eng, req_qs)
            return
        code, payload = handle_vls_get(eng, sub, req_qs)
        handler._send_json(payload, status=code)
    except FileNotFoundError as exc:
        handler._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
    except Exception as exc:
        handler._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _handle_optional_tool_get(handler, req_path: str, req_qs: dict) -> bool:
    if req_path.startswith("/api/i18n-studio/"):
        if i18n_studio is None:
            handler._send_json({"ok": False, "error": "i18n_studio is not included in this package."}, status=HTTPStatus.NOT_FOUND)
            return True
        try:
            res = i18n_studio.handle_i18n_get(req_path, ROOT_DIR, req_qs)
        except ValueError as exc:
            handler._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return True
        if res is not None:
            handler._send_json(res)
            return True
    if req_path.startswith("/api/lib/"):
        if shared_lib is None:
            handler._send_json({"ok": False, "error": "shared_lib is not included in this package."}, status=HTTPStatus.NOT_FOUND)
            return True
        if shared_lib.handle_shared_lib_get(handler, req_path, req_qs, wf_root=ROOT_DIR):
            return True
    if req_path == "/api/scaffold-tools":
        if tool_scaffolder is None:
            handler._send_json({"ok": False, "error": "tool_scaffolder is not included in this package."}, status=HTTPStatus.NOT_FOUND)
            return True
        target = (req_qs.get("target_dir") or [""])[0].strip()
        if not target:
            handler._send_json({"ok": False, "error": "target_dir is required"}, status=HTTPStatus.BAD_REQUEST)
            return True
        try:
            handler._send_json(tool_scaffolder.list_project_tools(target, wf_root=ROOT_DIR))
        except Exception as exc:
            handler._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True
    return False


def _handle_misc_get(handler, req_path: str, req_qs: dict) -> bool:
    if req_path in ("/version-log", "/version-log/"):
        raw_html = VERSION_LOG_HTML_PATH.read_text(encoding="utf-8")
        body = tool_runtime.inject_shared_ui(raw_html.replace("__VLS_API_PREFIX__", "/api/vls").replace("__STUDIO_TOKEN__", "").encode("utf-8"), ROOT_DIR, external_assets=True)
        tool_runtime.send_bytes(handler, body, "text/html; charset=utf-8")
        return True
    if req_path == "/api/config":
        eff_path = _embed_studio.resolve_config_path()
        try:
            disp_path = str(eff_path.relative_to(ROOT_DIR).as_posix())
        except ValueError:
            disp_path = str(eff_path)
        handler._send_json({
            "config": _embed_studio.load_effective_config(),
            "config_path": disp_path,
            "backups": _embed_studio.list_backups(),
            "tracked_repos": _embed_studio.load_tracked_repo_choices(),
        })
        return True
    if req_path in ("/api/guide", "/api/registry", "/favicon.svg", "/favicon.ico"):
        ref = handler.headers.get("Referer") or ""
        tool_hint = (req_qs.get("tool") or [""])[0]
        base_gp = tool_runtime.resolve_tool_guide_path(
            ROOT_DIR, ref, tool_hint, default_path=TOOLS_DIR / "guides" / "init_workflow.md"
        )
        return bool(tool_runtime.dispatch_common_tool_get(
            handler, req_path, req_qs, guide_path=base_gp, guide_missing_text="", registry_loader=load_registry_with_status,
        ))
    if req_path == "/api/versions":
        handler._send_json(tool_runtime.resolve_repo_versions(ROOT_DIR, {
            "tool": ["init_workflow.bat", "tools/init_workflow.py", "tools/init_workflow.html", "tools/init_workflow_assets", "tools/tool_runtime.py"],
            "guide": ["tools/GUIDE.md"],
        }))
        return True
    if req_path == "/api/wizard-context":
        req_target = (req_qs.get("target") or [""])[0].strip()
        tpath = Path(req_target).expanduser().resolve() if req_target else ROOT_DIR.resolve()
        handler._send_json({"ok": True, "locked_target_dir": str(tpath), "repo_name": tpath.name})
        return True
    if req_path == "/api/export-bundle":
        handler._send_json({"ok": True, "bundle": export_settings_bundle()})
        return True
    return False


_PROJECT_HUB_PROCS: dict[str, dict] = {}
_PROJECT_HUB_LOCK = threading.Lock()


def _stop_managed_project_hubs() -> None:
    with _PROJECT_HUB_LOCK:
        for rec in list(_PROJECT_HUB_PROCS.values()):
            proc = rec.get("proc")
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        _PROJECT_HUB_PROCS.clear()


atexit.register(_stop_managed_project_hubs)


def _start_managed_project_hub(proj_dir: Path) -> dict:
    key = str(proj_dir.resolve())
    return tool_runtime.start_managed_http_subproc(
        _PROJECT_HUB_PROCS,
        key,
        cmd_prefix=[sys.executable, "-m", _azu_paths.resolve_module_name("tools.project_hub"), "--root", key],
        cwd=ROOT_DIR,
        preferred_port=8790,
        label="Project Hub",
        lock=_PROJECT_HUB_LOCK,
    )


def _reg_post_relocate(handler, data: dict) -> None:
    try:
        handler._send_json(relocate_registry_entry(str(data.get("old_dir") or ""), str(data.get("new_dir") or "")))
    except Exception as exc:
        handler._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def _reg_post_diff(handler, data: dict) -> None:
    target = str(data.get("target_dir") or "").strip()
    match = _find_registry_entry(target)
    if not match:
        handler._send_json({"ok": False, "error": "Tracked repository not found."}, status=HTTPStatus.NOT_FOUND)
        return
    _, sync_expected, _, meta = _plan_effective_expected(target, match)
    handler._send_json({
        "ok": True,
        "repo_name": match.get("repo_name") or Path(target).name,
        "target_dir": target,
        "pinned_files": meta["pinned_files"],
        "header_ignored_files": meta["header_ignored_files"],
        "local_custom_files": meta["local_custom_files"],
        "auto_merged_files": meta["auto_merged_files"],
        "conflict_files": meta["conflict_files"],
        "diff": diff_file_map(target, sync_expected, include_content=True),
    })


def _reg_post_sync_or_rollback(handler, data: dict, *, is_sync: bool) -> None:
    match = _find_registry_entry(str(data.get("target_dir") or ""))
    if not match:
        handler._send_json({"ok": False, "error": "Tracked repo not found."}, status=HTTPStatus.NOT_FOUND)
        return
    if is_sync:
        skip_files, file_overrides = _normalize_override_maps(data)
        res = sync_registered_repo(match, skip_files=skip_files, file_overrides=file_overrides)
    else:
        res = rollback_registered_repo(match)
    handler._send_json({"ok": res["ok"], "result": res, "repos": load_registry_with_status()})


def _reg_post_diff_all(handler, _data: dict) -> None:
    entries = [e for e in load_registry() if e.get("target_dir") and Path(e.get("target_dir", "")).is_dir()]

    def _diff_one(e: dict) -> list[dict]:
        tdir = e.get("target_dir", "")
        _, sync_expected, _, _ = _plan_effective_expected(tdir, e)
        rep = diff_file_map(tdir, sync_expected, include_content=True)
        rname = e.get("repo_name") or Path(tdir).name
        return [{**f, "rel_path": f"[{rname}] {f['rel_path']}", "repo_target_dir": tdir, "orig_rel_path": f["rel_path"]} for f in rep["files"]]

    chunks = tool_runtime.parallel_map(_diff_one, entries, threshold=2, max_workers=8)
    handler._send_json({"ok": True, "files": [item for chunk in chunks for item in chunk]})


def _merge_synced_registry_entry(entry: dict, res: dict, now_str: str) -> dict:
    if not res.get("ok"):
        return entry
    synced_opts = _clean_registry_options(res.get("_synced_opts") or entry.get("options") or {})
    merged_hashes = dict(entry.get("template_hashes") or {})
    if isinstance(res.get("_template_hashes"), dict):
        merged_hashes.update({_norm_rel_path(k): str(v) for k, v in res["_template_hashes"].items()})
    return {
        **entry,
        "repo_name": res.get("repo_name") or entry.get("repo_name"),
        "workflows": list(synced_opts.get("workflows") or entry.get("workflows") or []),
        "options": synced_opts,
        "last_synced": now_str,
        "last_files": list(res.get("written") or []),
        "template_hashes": merged_hashes,
    }


def _reg_post_sync_all(handler, data: dict) -> None:
    entries = load_registry()
    raw_per_repo = data.get("per_repo_overrides") if isinstance(data.get("per_repo_overrides"), dict) else {}
    norm_per_repo = {
        os.path.normcase(str(k).strip()): _normalize_override_maps(v)
        for k, v in raw_per_repo.items()
        if isinstance(v, dict)
    }

    def _sync_entry(e: dict) -> dict:
        tkey = os.path.normcase(str(e.get("target_dir") or "").strip())
        skips, ovs = norm_per_repo.get(tkey, (set(), {}))
        return sync_registered_repo(e, update_registry=False, skip_files=skips, file_overrides=ovs)

    raw_results = tool_runtime.parallel_map(_sync_entry, entries, threshold=2, max_workers=8)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    results = [{k: v for k, v in res.items() if not k.startswith("_")} for res in raw_results]
    updated_entries = [_merge_synced_registry_entry(entry, res, now_str) for entry, res in zip(entries, raw_results)]
    if any(r.get("ok") for r in results):
        save_registry(updated_entries)
    handler._send_json({"ok": True, "results": results, "repos": load_registry_with_status()})


def _handle_registry_post(handler, req_path: str, data: dict) -> bool:
    routes = {
        "/api/registry/relocate": _reg_post_relocate,
        "/api/registry/delete": lambda h, d: (
            remove_registry_entry(str(d.get("target_dir") or "")),
            h._send_json({"ok": True, "repos": load_registry_with_status()}),
        ),
        "/api/registry/prune-missing": lambda h, _d: h._send_json(
            {"ok": True, "removed_count": prune_missing_registry_entries()[1], "repos": load_registry_with_status()}
        ),
        "/api/registry/pin-file": lambda h, d: _send_ok_or_bad_req(
            h,
            pin_registered_repo_file(
                str(d.get("target_dir") or ""),
                str(d.get("rel_path") or ""),
                pinned=bool(d.get("pinned", True)),
            ),
        ),
        "/api/registry/accept-baseline": lambda h, d: _send_ok_or_bad_req(
            h,
            accept_registered_repo_baseline(
                str(d.get("target_dir") or ""),
                files=d.get("files") if isinstance(d.get("files"), list) else None,
            ),
        ),
        "/api/registry/diff": _reg_post_diff,
        "/api/registry/sync-one": lambda h, d: _reg_post_sync_or_rollback(h, d, is_sync=True),
        "/api/registry/rollback": lambda h, d: _reg_post_sync_or_rollback(h, d, is_sync=False),
        "/api/registry/diff-all": _reg_post_diff_all,
        "/api/registry/sync-all": _reg_post_sync_all,
    }
    fn = routes.get(req_path)
    if fn is None:
        return False
    fn(handler, data)
    return True


def _send_ok_or_bad_req(handler, res: dict) -> None:
    handler._send_json(res, status=HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)


def _handle_optional_tool_post(handler, req_path: str, data: dict) -> bool:
    if req_path.startswith("/api/i18n-studio/"):
        if i18n_studio is None:
            handler._send_json({"ok": False, "error": "i18n_studio is not included in this package."}, status=HTTPStatus.NOT_FOUND)
            return True
        try:
            res = i18n_studio.handle_i18n_post(req_path, data, ROOT_DIR)
        except (ValueError, re.error) as exc:
            handler._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return True
        if res is not None:
            handler._send_json(res)
            return True
    if req_path.startswith("/api/lib/"):
        if shared_lib is None:
            handler._send_json({"ok": False, "error": "shared_lib is not included in this package."}, status=HTTPStatus.NOT_FOUND)
            return True
        lib_res = shared_lib.handle_shared_lib_post(
            req_path, data, wf_root=ROOT_DIR, load_registry_fn=load_registry, load_registry_status_fn=load_registry_with_status,
        )
        if lib_res is not None:
            handler._send_json(lib_res[1], status=lib_res[0])
            return True
    if tool_scaffolder is not None:
        scaff_res = tool_scaffolder.handle_scaffolder_post(
            req_path, data, wf_root=ROOT_DIR, load_registry_fn=load_registry, load_registry_status_fn=load_registry_with_status,
        )
        if scaff_res is not None:
            handler._send_json(scaff_res[1], status=scaff_res[0])
            return True
    return False


def _handle_vls_post(handler, req_path: str, data: dict) -> None:
    from scripts.version_log_studio.studio_server import handle_vls_post
    from scripts.version_log_studio.version_engine import VersionLogEngine
    target_root = Path(str(data.get("root") or ROOT_DIR)).expanduser().resolve()
    eng = VersionLogEngine(target_root, config_store_dir=_project_configs_dir())
    try:
        code, payload = handle_vls_post(eng, req_path[len("/api/vls"):], data, wf_root=ROOT_DIR)
        handler._send_json(payload, status=code)
    except Exception as exc:
        handler._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def make_handler(server_ref: dict):
    class WizardHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send_json(self, payload, status=HTTPStatus.OK):
            tool_runtime.send_json(self, payload, status=status)

        def _read_json(self):
            return tool_runtime.read_json(self)

        def _touch(self, payload=None):
            tool_runtime.record_heartbeat(server_ref, payload)

        def do_GET(self):
            self._touch()
            parsed_req = urlsplit(self.path)
            req_path, req_qs = parsed_req.path, parse_qs(parsed_req.query)
            if tool_runtime.serve_ui_asset(self, req_path, ROOT_DIR) or _serve_static_tool_page(self, req_path) or _serve_default_root(self, req_path):
                return
            if req_path.startswith("/api/vls/"):
                _handle_vls_get(self, req_path, req_qs)
                return
            if (
                _handle_hub_get(self, req_path, req_qs)
                or _handle_misc_get(self, req_path, req_qs)
                or _handle_optional_tool_get(self, req_path, req_qs)
            ):
                return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self):
            if not tool_runtime.guard_local_post(self):
                return
            req_path = urlsplit(self.path).path
            if tool_runtime.handle_auto_close_post(self, req_path, server_ref, shutdown_server=server_ref.get("server")):
                return
            self._touch()
            try:
                data = self._read_json()
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if req_path == "/api/browse-folder":
                chosen = open_folder_dialog(str(data.get("initial_dir") or ""), lang=str(data.get("lang") or "zh-TW"))
                self._send_json({"ok": True, "path": chosen})
                return
            if req_path == "/api/open-folder":
                target = str(data.get("target_dir") or ROOT_DIR).strip()
                self._send_json({"ok": tool_runtime.open_folder_in_os(target), "path": target})
                return
            if req_path == "/api/import-bundle":
                try:
                    self._send_json(import_settings_bundle(data.get("bundle") or data))
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if req_path in ("/api/hub/open-project-hub", "/api/hub/open-project-preview"):
                try:
                    raw_dir = str(data.get("target_dir") or "").strip()
                    if not raw_dir:
                        raise ValueError("Missing target_dir")
                    proj_dir = Path(raw_dir).resolve()
                    if not proj_dir.is_dir():
                        raise FileNotFoundError(f"Directory not found: {proj_dir}")
                    if req_path == "/api/hub/open-project-preview":
                        try:
                            from tools import site_preview as _sp
                        except ImportError:
                            import site_preview as _sp
                        self._send_json(_sp.start_background_preview(proj_dir, port=8786))
                    else:
                        self._send_json(_start_managed_project_hub(proj_dir))
                except (OSError, RuntimeError, ValueError) as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if (
                handle_wizard_post(self, req_path, data)
                or _handle_registry_post(self, req_path, data)
                or _hub_server.dispatch_common_hub_post(self, req_path, data, root_dir=ROOT_DIR)
                or dispatch_utility_tool_post(self, req_path, data)
                or _handle_optional_tool_post(self, req_path, data)
                or _embed_studio.handle_embed_post(self, req_path, data)
            ):
                return
            if req_path.startswith("/api/vls/"):
                _handle_vls_post(self, req_path, data)
                return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    return WizardHandler


_HUB_TOOL_PAGES: tuple[str, ...] = (
    "wizard",
    "embed-studio",
    "version-log",
    "git-workbench",
    "repo-guard",
    "text-inspector",
    "exif-inspector",
    "webp-converter",
    "image-tool",
    "media-pipeline",
    "shared-library",
    "tool-scaffolder",
    "i18n-studio",
    "svg-studio",
    "seo-inspector",
    "dep-auditor",
    "link-checker",
    "launcher-builder",
    "release-bundle",
    "repo-docs-studio",
    "seo-studio",
)


def run_web_wizard(host: str, port: int, open_browser: bool, open_page: str = "hub", initial_root: str = ""):
    actual_port = find_open_port(host, port)
    if open_page == "version-log" and initial_root:
        suffix = f"?tool=version-log&root={quote(initial_root)}"
    elif open_page in _HUB_TOOL_PAGES:
        suffix = f"?tool={open_page}"
    else:
        suffix = ""
    url = f"http://{host}:{actual_port}/{suffix}"
    server_ref = tool_runtime.make_auto_close_state()
    server = ThreadingHTTPServer((host, actual_port), make_handler(server_ref))
    server_ref["server"] = server

    if open_browser:
        tool_runtime.record_workflows_root(ROOT_DIR)
        tool_runtime.start_auto_close_watchdog(server, server_ref, "local server")

    print(f"AZUSTOCK Workflow Setup Wizard running at {url}")
    print("Close the wizard from the web page or press Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Setup Wizard...")
    finally:
        server.server_close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Launch the AZUSTOCK/azu-workflows setup wizard.")
    parser.add_argument("--target", help="Target repository directory (enables non-interactive CLI mode)")
    parser.add_argument("--workflows", default="discord", help="Comma-separated: discord,log_release,pypi,pages,python_ci,node_ci,link_check,wiki_sync,dependabot,community")
    parser.add_argument("--package-name", default="", help="Python package name for pypi/discord")
    parser.add_argument("--site-url", default="", help="Public site URL for Discord embed")
    parser.add_argument("--banner-url", default="", help="Public banner URL for Discord embed")
    parser.add_argument("--tag-prefix", default="v", help="Tag prefix for log_release")
    parser.add_argument("--deploy-branch", default="main", help="Deploy branch for pages")
    parser.add_argument("--publish-dir", default=".gh-pages-temp", help="Publish directory for pages")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing workflow files")
    parser.add_argument("--host", default="127.0.0.1", help="Web wizard bind host")
    parser.add_argument("--port", type=int, default=8770, help="Web wizard preferred port")
    parser.add_argument("--root", default="", help="Initial project root for version-log page")
    parser.add_argument("pos_root", nargs="?", default="", help="Optional dragged folder path for version-log page")
    parser.add_argument("--no-browser", "--no-open", dest="no_browser", action="store_true", help="Do not auto-open browser tab")
    parser.add_argument("--open", "--page", dest="open_page", choices=["hub", *_HUB_TOOL_PAGES], default="hub", help="Initial page to open")
    args = parser.parse_args(argv)

    if not args.target:
        initial_root = args.root or args.pos_root
        run_web_wizard(args.host, args.port, open_browser=not args.no_browser, open_page=args.open_page, initial_root=initial_root)
        return

    opts = {
        "workflows": [w.strip() for w in args.workflows.split(",") if w.strip()],
        "package_name": args.package_name,
        "pypi_package": args.package_name,
        "site_url": args.site_url,
        "banner_url": args.banner_url,
        "tag_prefix": args.tag_prefix,
        "deploy_branch": args.deploy_branch,
        "publish_dir": args.publish_dir,
    }
    errors = validate_options(opts)
    if errors:
        for err in errors:
            print(f"[ERROR] {err}", file=sys.stderr)
        sys.exit(1)

    target_root = Path(args.target).expanduser().resolve()
    if not target_root.is_dir():
        print(f"[ERROR] Target directory does not exist: {target_root}", file=sys.stderr)
        sys.exit(1)
    opts = _with_self_hosted_flag(target_root, opts)
    result = generate_workflows(opts)
    obsolete_present = [rel for rel in (result.get("obsolete_files") or []) if (target_root / rel).is_file()]
    existing_changed = []
    for rel, new_content in (result.get("files") or {}).items():
        disk_p = target_root / rel
        if disk_p.is_file():
            new_bytes = new_content.encode("utf-8") if isinstance(new_content, str) else bytes(new_content)
            if disk_p.read_bytes() != new_bytes:
                existing_changed.append(rel)
    backup_targets = list(dict.fromkeys([*existing_changed, *obsolete_present]))
    try:
        if args.overwrite and backup_targets:
            backup_existing_workflows(target_root, backup_targets)
        report = write_workflows(target_root, result["files"], overwrite=args.overwrite)
    except OSError as exc:
        print(f"[ERROR] Failed to write workflows: {exc}", file=sys.stderr)
        sys.exit(1)
    removed = _remove_obsolete_workflows(target_root, obsolete_present) if args.overwrite else []
    print(f"Target: {report['target_dir']}")
    for path in report["written"]:
        print(f"  [WRITTEN] {path}")
    for path in removed:
        print(f"  [REMOVED] {path} (backed up)")
    for path in report["skipped"]:
        print(f"  [SKIPPED] {path} (already exists; pass --overwrite to replace)")
    if result["checklist"]:
        print("\nNext steps on GitHub:")
        for idx, item in enumerate(result["checklist"], 1):
            print(f"  {idx}. {item}")


if __name__ == "__main__":
    main()
