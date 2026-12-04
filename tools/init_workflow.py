"""Visual web wizard (and optional CLI) for installing AZUSTOCK/azu-workflows into target repos."""
import argparse
import json
import os
import re
import sys
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from workflow_generator import generate_workflows, write_workflows  # noqa: E402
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
I18N_HTML_PATH = TOOLS_DIR / "i18n_studio.html"
EXIF_HTML_PATH = TOOLS_DIR / "exif_inspector.html"
TEXT_INSPECTOR_HTML_PATH = TOOLS_DIR / "text_inspector.html"
HTML_PATH = TOOLS_DIR / "init_workflow.html"
GUIDE_PATH = TOOLS_DIR / "GUIDE.md"
import hub_server as _hub_server  # noqa: E402
import exif_inspector  # noqa: E402
import text_inspector  # noqa: E402
import i18n_studio  # noqa: E402
import tool_scaffolder  # noqa: E402
load_hub_config = _hub_server.load_hub_config
start_hub_subproc_tool = _hub_server.start_hub_subproc_tool
stop_hub_subproc_tool = _hub_server.stop_hub_subproc_tool
_hub_task_snapshot = _hub_server.hub_task_snapshot
start_hub_task = _hub_server.start_hub_task
stop_hub_task = _hub_server.stop_hub_task
clear_hub_task = _hub_server.clear_hub_task
BACKUP_ROOT = TOOLS_DIR / ".backups" / "init_workflow"
try:
    from diff_utils import diff_file_map
except ImportError:
    from tools.diff_utils import diff_file_map

REGISTRY_PATH = TOOLS_DIR / ".managed_repos.json"

def load_registry() -> list[dict]:
    if not REGISTRY_PATH.is_file():
        return []
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict) and item.get("target_dir")]
    except (OSError, ValueError):
        pass
    return []


def save_registry(entries: list[dict]) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def upsert_registry_entry(target_dir: str, options: dict, written: list[str]) -> list[dict]:
    resolved = str(Path(target_dir).expanduser().resolve())
    entries = load_registry()
    clean_opts = dict(options)
    clean_opts["scaffold_logs"] = False  # Never re-scaffold initial logs on future syncs
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    record = {
        "target_dir": resolved,
        "repo_name": Path(resolved).name,
        "workflows": list(options.get("workflows") or []),
        "options": clean_opts,
        "last_synced": now_str,
        "last_files": written,
    }
    idx = next(
        (i for i, e in enumerate(entries) if os.path.normcase(e.get("target_dir", "")) == os.path.normcase(resolved)),
        None,
    )
    if idx is not None:
        entries[idx] = record
    else:
        entries.append(record)
    save_registry(entries)
    return entries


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
    if not target_dir:
        return None
    resolved = os.path.normcase(str(Path(target_dir).expanduser().resolve()))
    raw_norm = os.path.normcase(target_dir)
    for e in load_registry():
        ed = str(e.get("target_dir") or "")
        if not ed:
            continue
        if os.path.normcase(ed) == raw_norm or os.path.normcase(str(Path(ed).expanduser().resolve())) == resolved:
            return e
    return None


def find_latest_repo_backup(repo_name: str) -> Path | None:
    if not BACKUP_ROOT.is_dir() or not repo_name:
        return None
    stamp_pat = re.compile(r"^\d{8}_\d{6}$")
    legacy_pat = re.compile(rf"^{re.escape(repo_name)}_(\d{{8}}_\d{{6}})$")
    candidates: list[tuple[str, Path]] = []
    repo_dir = BACKUP_ROOT / repo_name
    if repo_dir.is_dir():
        for p in repo_dir.iterdir():
            if p.is_dir() and stamp_pat.match(p.name):
                candidates.append((p.name, p))
    for p in BACKUP_ROOT.iterdir():
        if p.is_dir():
            m = legacy_pat.match(p.name)
            if m:
                candidates.append((m.group(1), p))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def _with_self_hosted_flag(target_dir: str | Path, options: dict) -> dict:
    """Enable self_hosted workflow generation when target_dir hosts reusable-log-release.yml."""
    opts = dict(options or {})
    if target_dir:
        try:
            tp = Path(target_dir).expanduser().resolve()
            if (tp / ".github" / "workflows" / "reusable-log-release.yml").is_file():
                opts["self_hosted"] = True
        except Exception:
            pass
    return opts


def _expected_files_for_repo(target: str, opts: dict) -> dict[str, str]:
    o = dict(opts or {})
    o["scaffold_logs"] = False
    expected = dict(generate_workflows(o)["files"])
    if target and (Path(target) / "tools" / "_azu_base").is_dir():
        expected.update(tool_scaffolder.build_azu_base_files(ROOT_DIR))
    return expected


def check_repo_sync_status(entry: dict) -> dict:
    target = entry.get("target_dir", "")
    repo_name = entry.get("repo_name") or (Path(target).name if target else "")
    has_backup = find_latest_repo_backup(repo_name) is not None
    if not target or not Path(target).is_dir():
        return {
            "sync_state": "missing",
            "changed_files": [],
            "has_backup": has_backup,
            "diff_summary": {"changed_count": 0, "added_total": 0, "removed_total": 0},
        }
    expected = _expected_files_for_repo(target, entry.get("options") or {})
    diff_report = diff_file_map(target, expected)
    changed = diff_report["changed_files"]
    return {
        "sync_state": "outdated" if changed else "up_to_date",
        "changed_files": changed,
        "has_backup": has_backup,
        "diff_summary": {
            "changed_count": diff_report["changed_count"],
            "added_total": diff_report["added_total"],
            "removed_total": diff_report["removed_total"],
        },
    }


def _repo_version_summary(target_dir: str) -> dict:
    if not target_dir or not Path(target_dir).is_dir():
        return {"latest_tag": "", "dev_count": 0}
    try:
        from scripts.version_log_studio.version_engine import VersionLogEngine
        st = VersionLogEngine(target_dir).resolve_all()
        dev_cnt = sum(
            1 for it in (st.get("items") or [])
            if (it.get("version_info") or {}).get("status") in ("dev", "pending_release")
        )
        return {"latest_tag": st.get("latest_tag") or st.get("latest_log_version") or "", "dev_count": dev_cnt}
    except Exception:
        return {"latest_tag": "", "dev_count": 0}


def export_settings_bundle() -> dict:
    cfg_dir = ROOT_DIR / "config" / "projects"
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
        "discord_embed_config": discord_release.load_config(_embed_studio.CONFIG_PATH),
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
        _embed_studio.atomic_write_json(_embed_studio.CONFIG_PATH, norm)
    if isinstance(bundle.get("project_configs"), dict):
        cfg_dir = ROOT_DIR / "config" / "projects"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        for fname, content in bundle["project_configs"].items():
            safe_name = Path(str(fname)).name
            if safe_name.endswith(".json") and isinstance(content, dict):
                (cfg_dir / safe_name).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                restored_projects += 1
    return {"ok": True, "restored_projects": restored_projects, "repos": load_registry_with_status()}


def load_registry_with_status() -> list[dict]:
    enriched = []
    for entry in load_registry():
        item = dict(entry)
        item.update(check_repo_sync_status(entry))
        item.update(_repo_version_summary(entry.get("target_dir", "")))
        enriched.append(item)
    return enriched


def rollback_registered_repo(entry: dict) -> dict:
    target = entry.get("target_dir", "")
    repo_name = entry.get("repo_name") or Path(target).name
    if not target or not Path(target).is_dir():
        return {"ok": False, "error": "Target folder not found."}
    backup_dir = find_latest_repo_backup(repo_name)
    if not backup_dir:
        return {"ok": False, "error": "No backup found for this repository."}
    root = Path(target).resolve()
    restored = []
    for src_file in sorted(backup_dir.rglob("*")):
        if not src_file.is_file():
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


def sync_registered_repo(entry: dict) -> dict:
    target = entry.get("target_dir", "")
    opts = dict(entry.get("options") or {})
    opts["scaffold_logs"] = False
    if not Path(target).is_dir():
        return {"target_dir": target, "repo_name": entry.get("repo_name", ""), "ok": False, "error": "Folder not found"}
    expected = _expected_files_for_repo(target, opts)
    if not expected:
        return {"target_dir": target, "repo_name": entry.get("repo_name", ""), "ok": False, "error": "No workflows configured"}
    backup_path = backup_existing_workflows(Path(target), list(expected.keys()))
    report = write_workflows(target, expected, overwrite=True)
    upsert_registry_entry(target, opts, report["written"])
    return {
        "target_dir": target,
        "repo_name": Path(target).name,
        "ok": True,
        "written": report["written"],
        "backup_path": backup_path,
    }


PY_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
URL_RE = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)
ROLE_ID_RE = re.compile(r"^[0-9]{15,22}$")

MSG = {
    "zh-TW": {
        "no_wf": "請至少勾選一個 Workflow。",
        "pkg_req": "啟用 PyPI 發布時，package_name 為必填。",
        "pkg_invalid": "package_name '{pkg}' 必須是合法的 Python 模組名稱（僅限英數底線，不可含連字號或空白）。",
        "branch_req": "啟用 GitHub Pages 時，deploy_branch 不可為空。",
        "pubdir_req": "啟用 GitHub Pages 時，publish_dir 不可為空。",
        "logsdir_req": "啟用 Log Release 時，logs_dir 不可為空。",
        "url_invalid": "{field} 必須為 http:// 或 https:// 開頭的完整網址。",
        "role_invalid": "mention_role_id 必須為 15–22 碼純數字 Discord Role ID。",
        "dir_empty": "請先選擇或輸入目標專案資料夾路徑。",
        "dir_missing": "找不到資料夾：{path}",
        "not_git": "此資料夾不含 .git 目錄，請確認是否選到正確的專案根目錄。",
        "dir_invalid": "目標資料夾無效。",
        "dialog_title": "選擇要套用 Workflow 的目標專案資料夾",
    },
    "en": {
        "no_wf": "Please select at least one workflow.",
        "pkg_req": "package_name is required when PyPI publishing is enabled.",
        "pkg_invalid": "package_name '{pkg}' must be a valid Python identifier (letters, digits, underscores only).",
        "branch_req": "deploy_branch cannot be empty when GitHub Pages is enabled.",
        "pubdir_req": "publish_dir cannot be empty when GitHub Pages is enabled.",
        "logsdir_req": "logs_dir cannot be empty when Log Release is enabled.",
        "url_invalid": "{field} must be a full URL starting with http:// or https://.",
        "role_invalid": "mention_role_id must be a 15–22 digit numeric Discord Role ID.",
        "dir_empty": "Please choose or enter a target repository folder path.",
        "dir_missing": "Folder not found: {path}",
        "not_git": "No .git directory found in this folder. Please verify this is the repository root.",
        "dir_invalid": "Invalid target folder.",
        "dialog_title": "Select target repository folder",
    },
    "ja": {
        "no_wf": "少なくとも1つのワークフローを選択してください。",
        "pkg_req": "PyPI 公開を有効にする場合、package_name は必須です。",
        "pkg_invalid": "package_name '{pkg}' は有効な Python モジュール名（英数字とアンダースコアのみ）にしてください。",
        "branch_req": "GitHub Pages を有効にする場合、deploy_branch は空にできません。",
        "pubdir_req": "GitHub Pages を有効にする場合、publish_dir は空にできません。",
        "logsdir_req": "Log Release を有効にする場合、logs_dir は空にできません。",
        "url_invalid": "{field} は http:// または https:// で始まる完全な URL を入力してください。",
        "role_invalid": "mention_role_id は 15〜22 桁の数字の Discord Role ID を入力してください。",
        "dir_empty": "対象リポジトリのフォルダを選択または入力してください。",
        "dir_missing": "フォルダが見つかりません：{path}",
        "not_git": "このフォルダに .git が見つかりません。リポジトリのルートか確認してください。",
        "dir_invalid": "対象フォルダが無効です。",
        "dialog_title": "ワークフローを適用する対象リポジトリを選択",
    },
}


def _tr(lang: str, key: str, **kwargs) -> str:
    table = MSG.get(lang) or MSG["zh-TW"]
    return table[key].format(**kwargs)



find_open_port = tool_runtime.find_open_port


def validate_options(options: dict, lang: str = "zh-TW") -> list[str]:
    errors = []
    selected = set(options.get("workflows") or [])
    if not selected and not options.get("scaffold_logs"):
        errors.append(_tr(lang, "no_wf"))
    if "pypi" in selected:
        pkg = str(options.get("package_name") or "").strip()
        if not pkg:
            errors.append(_tr(lang, "pkg_req"))
        elif not PY_IDENT_RE.match(pkg):
            errors.append(_tr(lang, "pkg_invalid", pkg=pkg))
    if "pages" in selected:
        if "deploy_branch" in options and not str(options.get("deploy_branch") or "").strip():
            errors.append(_tr(lang, "branch_req"))
        if "publish_dir" in options and not str(options.get("publish_dir") or "").strip():
            errors.append(_tr(lang, "pubdir_req"))
    if "log_release" in selected or options.get("scaffold_logs"):
        if "logs_dir" in options and not str(options.get("logs_dir") or "").strip():
            errors.append(_tr(lang, "logsdir_req"))
    for field in ("site_url", "banner_url", "thumbnail_url", "docs_url", "changelog_url", "author_url", "author_icon_url"):
        val = str(options.get(field) or "").strip()
        if val and not URL_RE.match(val):
            errors.append(_tr(lang, "url_invalid", field=field))
    role_id = str(options.get("mention_role_id") or "").strip()
    if role_id and not ROLE_ID_RE.match(role_id):
        errors.append(_tr(lang, "role_invalid"))
    return errors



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


def parse_existing_workflows(target_dir: str) -> dict:
    """Inspect actual .github/workflows/*.yml files on disk and reconstruct wizard options."""
    root = Path(target_dir).expanduser().resolve()
    wf_dir = root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return {"found": False, "files": [], "options": {"workflows": []}}

    workflows = []
    opts: dict = {}
    read_files = []

    for yml_path in sorted(wf_dir.glob("*.yml")):
        if yml_path.name.startswith("reusable-"):
            continue
        txt = yml_path.read_text(encoding="utf-8", errors="ignore")
        matched = False
        if "reusable-discord-release.yml" in txt:
            matched = True
            if "discord" not in workflows:
                workflows.append("discord")
            for k in ("site_url", "banner_url", "thumbnail_url", "docs_url", "changelog_url", "mention_role_id", "author_mode", "author_name", "author_url", "author_icon_url", "pypi_package"):
                v = _extract_yaml_scalar(txt, k)
                if v:
                    opts[k] = v
            if opts.get("pypi_package") and not opts.get("package_name"):
                opts["package_name"] = opts["pypi_package"]
        if "reusable-log-release.yml" in txt:
            matched = True
            if "log_release" not in workflows:
                workflows.append("log_release")
            for k in ("logs_dir", "tag_prefix"):
                v = _extract_yaml_scalar(txt, k)
                if v:
                    opts[k] = v
            if _extract_yaml_scalar(txt, "draft").lower() == "true":
                opts["draft"] = True
            if _extract_yaml_scalar(txt, "prerelease").lower() == "true":
                opts["prerelease"] = True
            if "reusable-discord-release.yml" in txt:
                opts["chain_discord_from_log"] = True
        if "reusable-pypi-publish.yml" in txt:
            matched = True
            if "pypi" not in workflows:
                workflows.append("pypi")
            for k in ("package_name", "environment_name", "exclude_dirs", "python_version", "test_command", "version_check_command"):
                v = _extract_yaml_scalar(txt, k)
                if v:
                    opts[k] = v
            if _extract_yaml_scalar(txt, "sync_version_from_logs").lower() == "true":
                opts["sync_version_from_logs"] = True
        if "reusable-pages-deploy.yml" in txt:
            matched = True
            if "pages" not in workflows:
                workflows.append("pages")
            for k, opt_k in (
                ("deploy_branch", "deploy_branch"),
                ("publish_dir", "publish_dir"),
                ("python_version", "pages_python_version"),
                ("node_version", "pages_node_version"),
                ("requirements_file", "requirements_file"),
                ("inventory_dir", "inventory_dir"),
                ("cache_key_prefix", "cache_key_prefix"),
            ):
                v = _extract_yaml_scalar(txt, k)
                if v:
                    opts[opt_k] = v
            tc = _extract_yaml_block(txt, "test_command")
            if tc:
                opts["pages_test_command"] = tc
            bc = _extract_yaml_block(txt, "build_command")
            if bc:
                opts["build_command"] = bc
            if "skip_github" in txt:
                opts["include_skip_github_input"] = True
            cp = _extract_yaml_block(txt, "cache_paths")
            if cp:
                opts["cache_paths"] = cp
            if "GH_SYNC_TOKEN" in txt:
                opts["use_gh_sync_token"] = True
            bm = re.search(r'branches:\s*\[([^\]]+)\]', txt)
            if bm:
                opts["trigger_branches"] = ", ".join(b.strip() for b in bm.group(1).split(",") if b.strip())
        if matched:
            rm = re.search(r'azu-workflows/\.github/workflows/[A-Za-z0-9_.-]+\.yml@([^\s]+)', txt)
            if rm and rm.group(1) != "main":
                opts["ref"] = rm.group(1)
            read_files.append(f".github/workflows/{yml_path.name}")

    opts["workflows"] = workflows
    return {"found": len(workflows) > 0, "files": read_files, "options": opts}


def inspect_target_dir(target_dir: str, planned_files: list[str] | None = None, lang: str = "zh-TW") -> dict:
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

    detected_pkg = ""
    if has_pyproject:
        guess = resolved.name.replace("-", "_")
        if PY_IDENT_RE.match(guess) and (resolved / guess / "__init__.py").is_file():
            detected_pkg = guess
        else:
            for child in sorted(resolved.iterdir()):
                if child.is_dir() and not child.name.startswith((".", "_")) and (child / "__init__.py").is_file():
                    if PY_IDENT_RE.match(child.name):
                        detected_pkg = child.name
                        break

    conflicts = [rel for rel in (planned_files or []) if (resolved / rel).exists()]
    warnings = [_tr(lang, "not_git")] if not is_git else []

    return {
        "valid": True,
        "exists": True,
        "path": str(resolved),
        "repo_name": resolved.name,
        "is_git": is_git,
        "has_pyproject": has_pyproject,
        "has_logs": has_logs,
        "detected_package": detected_pkg,
        "existing_workflows": existing_wfs,
        "conflicts": conflicts,
        "warnings": warnings,
    }


def backup_existing_workflows(target_root: Path, rel_paths: list[str]) -> str | None:
    existing = [rel for rel in rel_paths if (target_root / rel).is_file()]
    if not existing:
        return None
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    repo_backup_root = BACKUP_ROOT / target_root.name
    dest_root = repo_backup_root / stamp
    for rel in existing:
        src = target_root / rel
        dst = dest_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
    tool_runtime.prune_old_backups(repo_backup_root, r"^\d{8}_\d{6}$", keep=5)
    tool_runtime.prune_old_backups(BACKUP_ROOT, rf"^{re.escape(target_root.name)}_\d{{8}}_\d{{6}}$", keep=0)
    return str(dest_root)


def open_folder_dialog(initial_dir: str = "", lang: str = "zh-TW") -> str:
    start = initial_dir if initial_dir and Path(initial_dir).is_dir() else str(ROOT_DIR.parent)
    res = tool_runtime.pick_folder_dialog(start, title=_tr(lang, "dialog_title"))
    return str(res.get("path") or "") if res.get("ok") else ""



def handle_wizard_post(handler, req_path: str, data: dict, locked_target_dir: str | Path | None = None) -> bool:
    """Handle core workflow wizard POST endpoints (reusable by both init_workflow and project_hub)."""
    def _send(payload: dict, status: HTTPStatus = HTTPStatus.OK):
        tool_runtime.send_json(handler, payload, status=status)

    def _eff_target() -> str:
        if locked_target_dir is not None:
            return str(Path(locked_target_dir).resolve())
        return str(data.get("target_dir") or "").strip()

    if req_path == "/api/read-existing":
        target = _eff_target()
        if not target or not Path(target).expanduser().is_dir():
            _send({"ok": False, "error": "Folder not found."}, status=HTTPStatus.BAD_REQUEST)
            return True
        parsed = parse_existing_workflows(target)
        _send({"ok": True, **parsed})
        return True

    if req_path == "/api/inspect-target":
        options = data.get("options") or {}
        planned = list(generate_workflows(options)["files"].keys()) if (options.get("workflows") or options.get("scaffold_logs")) else []
        lang = str(data.get("lang") or "zh-TW")
        info = inspect_target_dir(_eff_target(), planned, lang=lang)
        _send({"ok": True, **info})
        return True

    if req_path == "/api/generate":
        lang = str(data.get("lang") or "zh-TW")
        errors = validate_options(data, lang=lang)
        generated = generate_workflows(data)
        _send({"ok": len(errors) == 0, "errors": errors, **generated})
        return True

    if req_path == "/api/diff-preview":
        target = _eff_target()
        options = data.get("options") or {}
        if not target or not Path(target).is_dir():
            _send({"ok": False, "error": "Target folder not found."}, status=HTTPStatus.BAD_REQUEST)
            return True
        expected = generate_workflows(options)["files"]
        _send({"ok": True, "diff": diff_file_map(target, expected)})
        return True

    if req_path == "/api/write":
        target_dir = _eff_target()
        overwrite = bool(data.get("overwrite", False))
        options = data.get("options") or {}
        lang = str(data.get("lang") or "zh-TW")
        errors = validate_options(options, lang=lang)
        if errors:
            _send({"ok": False, "error": errors[0], "errors": errors}, status=HTTPStatus.BAD_REQUEST)
            return True
        generated = generate_workflows(options)
        info = inspect_target_dir(target_dir, list(generated["files"].keys()), lang=lang)
        if not info.get("valid"):
            _send({"ok": False, "error": info.get("error", _tr(lang, "dir_invalid"))}, status=HTTPStatus.BAD_REQUEST)
            return True
        backup_path = None
        if overwrite and info.get("conflicts"):
            backup_path = backup_existing_workflows(Path(info["path"]), info["conflicts"])
        report = write_workflows(info["path"], generated["files"], overwrite=overwrite, gitignore_entries=generated.get("gitignore_entries"))
        if options.get("workflows"):
            upsert_registry_entry(info["path"], options, report["written"])
        repos = load_registry_with_status()
        _send({
            "ok": True,
            **report,
            "backup_path": backup_path,
            "checklist": generated["checklist"],
            "repos": repos,
        })
        return True

    if req_path == "/api/embed-preview":
        try:
            cfg = discord_release.load_config(_embed_studio.CONFIG_PATH)
            opts = data.get("options") or data
            target_dir_raw = _eff_target()
            repo_name = str(data.get("repo_name") or (Path(target_dir_raw).name if target_dir_raw else "") or opts.get("package_name") or "project-repo").strip()
            prefix = str(opts.get("tag_prefix") or "v").strip()
            raw_ver = str(opts.get("init_version") or "0.0.1").strip().lstrip("vVuU") or "0.0.1"
            tag = f"{prefix}{raw_ver}"
            status_tag = str(opts.get("init_status") or "MAJOR").strip().upper() or "MAJOR"
            desc_line = str(opts.get("init_description") or "project online").strip() or "project online"
            body_md = f"## [{status_tag}] {desc_line}\n\n- Preview generated from current Discord options"
            source_kind = "sample"
            logs_dir_name = str(opts.get("logs_dir") or "logs").strip() or "logs"
            if target_dir_raw:
                tp = Path(target_dir_raw).expanduser()
                cand_logs = tp / logs_dir_name
                if not cand_logs.is_dir() and (tp / "log").is_dir():
                    cand_logs = tp / "log"
                    logs_dir_name = "log"
                if cand_logs.is_dir():
                    try:
                        import log_utils
                        latest = log_utils.find_latest_log_entry(cand_logs)
                        if latest:
                            ver_str = str(latest.get("version") or "").strip()
                            tag = ver_str if ver_str.lower().startswith(prefix.lower()) else f"{prefix}{ver_str}"
                            status_tag = str(latest.get("status") or status_tag).strip().upper() or status_tag
                            desc_line = str(latest.get("description") or desc_line).strip() or desc_line
                            body_md = str(latest.get("body") or body_md)
                            source_kind = "local_log"
                    except Exception:
                        pass
            eff_site = str(opts.get("site_url") or "").strip()
            m_site = re.match(r"^https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+?)(?:\.git)?/?$", eff_site, re.IGNORECASE)
            site_slug = f"{m_site.group(1)}/{m_site.group(2)}" if m_site else ""
            detected_slug = tool_runtime.detect_github_slug(Path(target_dir_raw).expanduser()) if target_dir_raw else ""
            valid_slug = detected_slug if "/" in detected_slug else ""
            repo_slug = str(data.get("repo_slug") or valid_slug or site_slug or (repo_name if "/" in repo_name else f"owner/{repo_name}")).strip()
            detected_actor = tool_runtime.detect_git_actor(Path(target_dir_raw).expanduser()) if target_dir_raw else ""
            repo_owner = repo_slug.split("/")[0] if "/" in repo_slug else "owner"
            resolved_cfg = discord_release.resolve_config_for_repo(cfg, repo_slug)
            eff_banner = str(opts.get("banner_url") or "").strip()
            eff_thumb = str(opts.get("thumbnail_url") or "").strip()
            eff_docs = str(opts.get("docs_url") or "").strip()
            eff_changelog = str(opts.get("changelog_url") or "").strip()
            eff_role = str(opts.get("mention_role_id") or "").strip()
            wfs = set(data.get("workflows") or opts.get("workflows") or [])
            eff_pypi = str(opts.get("pypi_package") or (opts.get("package_name") if ("pypi" in wfs or "pypi-publish" in wfs) else "") or "").strip()
            release = {
                "tag_name": tag,
                "name": f"[{status_tag}] {desc_line}",
                "body": body_md,
                "html_url": f"https://github.com/{repo_slug}/releases/tag/{tag}",
                "published_at": "2026-12-01T10:13:00Z",
                "author": {"login": repo_owner, "avatar_url": ""},
            }
            payload = discord_release.build_payload(
                release,
                repo_slug,
                site_url=eff_site,
                banner_url=eff_banner,
                pypi_package=eff_pypi,
                thumbnail_url=eff_thumb,
                docs_url=eff_docs,
                changelog_url=eff_changelog,
                mention_role_id=eff_role,
                author_mode=str(opts.get("author_mode") or "").strip(),
                author_name=str(opts.get("author_name") or "").strip(),
                author_url=str(opts.get("author_url") or "").strip(),
                author_icon_url=str(opts.get("author_icon_url") or "").strip(),
                github_actor=detected_actor,
                config=resolved_cfg,
            )
            embed = payload["embeds"][0]
            _send({
                "ok": True,
                "payload": payload,
                "meta": {
                    "color_hex": f"#{embed['color']:06X}",
                    "tag": tag,
                    "source": source_kind,
                },
            })
        except Exception as exc:
            _send({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        return True

    return False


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
            req_path = parsed_req.path
            req_qs = parse_qs(parsed_req.query)
            if req_path in ("/", "/index.html", "/hub", "/hub/"):
                body = tool_runtime.inject_shared_ui(HUB_HTML_PATH.read_bytes(), ROOT_DIR)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path in ("/wizard", "/wizard/"):
                body = tool_runtime.inject_shared_ui(HTML_PATH.read_bytes(), ROOT_DIR)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path in ("/exif-inspector", "/exif-inspector/"):
                raw = EXIF_HTML_PATH.read_bytes()
                body = tool_runtime.inject_shared_ui(raw, ROOT_DIR, include_base_css=True)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path == "/api/exif/default-root":
                self._send_json({"ok": True, "target_dir": str(ROOT_DIR), "has_pil": exif_inspector.HAS_PIL})
                return
            if req_path in ("/text-inspector", "/text-inspector/"):
                raw = TEXT_INSPECTOR_HTML_PATH.read_bytes()
                body = tool_runtime.inject_shared_ui(raw, ROOT_DIR, include_base_css=True)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path == "/api/text-inspector/default-root":
                self._send_json({"ok": True, "target_dir": str(ROOT_DIR)})
                return
            if req_path in ("/i18n-studio", "/i18n-studio/"):
                raw = I18N_HTML_PATH.read_bytes()
                body = tool_runtime.inject_shared_ui(raw, ROOT_DIR, include_base_css=True)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path.startswith("/api/i18n-studio/"):
                res = i18n_studio.handle_i18n_get(req_path, ROOT_DIR)
                if res is not None:
                    self._send_json(res)
                    return
            if req_path in ("/tool-scaffolder", "/tool-scaffolder/"):
                body = tool_runtime.inject_shared_ui(SCAFFOLDER_HTML_PATH.read_bytes(), ROOT_DIR, include_base_css=True)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path == "/api/hub/status":
                cfg = load_hub_config()
                self._send_json({
                    "brand": cfg.get("brand", "AZU-WORKFLOWS HUB"),
                    "title": cfg.get("title", "Azu-Workflows 本機工具中心"),
                    "subtitle": cfg.get("subtitle", ""),
                    "tools": cfg.get("tools", []),
                    "tasks": [_hub_task_snapshot(t) for t in (cfg.get("tasks") or [])],
                    "guides": cfg.get("guides", []),
                })
                return
            if req_path == "/api/hub/versions":
                cfg = load_hub_config()
                targets = {"hub": ["tools/hub.html", "tools/hub_config.json", "tools/tool_runtime.py", "tools/shared_ui.js"]}
                for t in (cfg.get("tools") or []):
                    if t.get("id") and t.get("paths"):
                        targets["tool:" + t["id"]] = t["paths"]
                for g in (cfg.get("guides") or []):
                    if g.get("file"):
                        targets["guide:" + g["file"]] = [g["file"]]
                self._send_json(tool_runtime.resolve_repo_versions(ROOT_DIR, targets))
                return
            if req_path == "/api/hub/guide":
                cfg = load_hub_config()
                req_file = (req_qs.get("file") or [""])[0]
                allowed = {g.get("file") for g in (cfg.get("guides") or []) if g.get("file")}
                if req_file not in allowed:
                    self._send_json({"error": "Guide not found"}, status=HTTPStatus.NOT_FOUND)
                    return
                gp = (ROOT_DIR / req_file).resolve()
                content = gp.read_text(encoding="utf-8") if gp.is_file() else "# Guide not found"
                self._send_json({"ok": True, "file": req_file, "content": content})
                return
            if req_path == "/api/hub/install-status":
                iid = (parse_qs(urlsplit(self.path).query).get("id") or [""])[0]
                try:
                    from tools.hub_server import get_pip_install_status
                    self._send_json(get_pip_install_status(iid))
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if req_path == "/api/hub/python-envs":
                raw_p = (parse_qs(urlsplit(self.path).query).get("packages") or [""])[0]
                pkgs = [x.strip() for x in raw_p.split(",") if x.strip()]
                from tools.hub_server import discover_python_envs
                self._send_json({"ok": True, "envs": discover_python_envs(ROOT_DIR, pkgs)})
                return
            if req_path == "/api/hub/task-status":
                tid = (req_qs.get("id") or [""])[0]
                cfg = load_hub_config()
                tdef = next((t for t in cfg.get("tasks") or [] if t.get("id") == tid), None)
                if not tdef:
                    self._send_json({"error": "Task not found"}, status=HTTPStatus.NOT_FOUND)
                    return
                self._send_json(_hub_task_snapshot(tdef))
                return
            if req_path in ("/version-log", "/version-log/"):
                raw_html = VERSION_LOG_HTML_PATH.read_text(encoding="utf-8")
                body = tool_runtime.inject_shared_ui(raw_html.replace("__VLS_API_PREFIX__", "/api/vls").replace("__STUDIO_TOKEN__", "").encode("utf-8"), ROOT_DIR)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if req_path.startswith("/api/vls/"):
                from scripts.version_log_studio.studio_server import handle_vls_get
                from scripts.version_log_studio.version_engine import VersionLogEngine
                target_root = Path((req_qs.get("root") or [str(ROOT_DIR)])[0]).expanduser().resolve()
                eng = VersionLogEngine(target_root)
                try:
                    code, payload = handle_vls_get(eng, req_path[len("/api/vls"):], req_qs)
                    self._send_json(payload, status=code)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if req_path in ("/embed-studio", "/embed-studio/"):
                body = tool_runtime.inject_shared_ui(EMBED_STUDIO_HTML_PATH.read_bytes(), ROOT_DIR)
                tool_runtime.send_bytes(self, body, "text/html; charset=utf-8")
                return
            if self.path == "/api/config":
                self._send_json({
                    "config": discord_release.load_config(_embed_studio.CONFIG_PATH),
                    "config_path": str(_embed_studio.CONFIG_PATH.relative_to(ROOT_DIR).as_posix()),
                    "backups": _embed_studio.list_backups(),
                    "tracked_repos": _embed_studio.load_tracked_repo_choices(),
                })
                return
            if self.path == "/api/backups":
                self._send_json({"backups": _embed_studio.list_backups()})
                return
            if req_path == "/api/guide":
                ref = self.headers.get("Referer") or ""
                use_i18n = "/i18n-studio" in ref or (req_qs.get("tool") or [""])[0] == "i18n-studio"
                base_gp = (TOOLS_DIR / "I18N_GUIDE.md") if use_i18n else GUIDE_PATH
                req_lang = (req_qs.get("lang") or [""])[0]
                gp = tool_runtime.resolve_localized_guide(base_gp, req_lang) or base_gp
                rel_gp = f"tools/{gp.name}"
                content = gp.read_text(encoding="utf-8") if gp.is_file() else ""
                self._send_json({"ok": True, "path": rel_gp, "content": content})
                return
            if self.path == "/api/versions":
                self._send_json(tool_runtime.resolve_repo_versions(ROOT_DIR, {
                    "tool": ["init_workflow.bat", "tools/init_workflow.py", "tools/init_workflow.html", "tools/tool_runtime.py"],
                    "guide": ["tools/GUIDE.md"],
                }))
                return
            if req_path == "/api/wizard-context":
                req_target = (req_qs.get("target") or [""])[0].strip()
                tpath = Path(req_target).expanduser().resolve() if req_target else ROOT_DIR.resolve()
                self._send_json({
                    "ok": True,
                    "locked_target_dir": str(tpath),
                    "repo_name": tpath.name,
                })
                return
            if req_path == "/api/registry":
                self._send_json({"ok": True, "repos": load_registry_with_status()})
                return
            if req_path == "/api/export-bundle":
                self._send_json({"ok": True, "bundle": export_settings_bundle()})
                return
            if req_path == "/api/scaffold-tools":
                target = (req_qs.get("target_dir") or [""])[0].strip()
                if not target:
                    self._send_json({"ok": False, "error": "target_dir is required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                try:
                                self._send_json(tool_scaffolder.list_project_tools(target, wf_root=ROOT_DIR))
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if req_path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
                return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self):
            if tool_runtime.handle_auto_close_post(self, self.path, server_ref, shutdown_server=server_ref.get("server")):
                return
            self._touch()
            try:
                data = self._read_json()
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if self.path == "/api/browse-folder":
                lang = str(data.get("lang") or "zh-TW")
                chosen = open_folder_dialog(str(data.get("initial_dir") or ""), lang=lang)
                self._send_json({"ok": True, "path": chosen})
                return

            if handle_wizard_post(self, self.path, data):
                return

            if self.path == "/api/registry/relocate":
                try:
                    res = relocate_registry_entry(str(data.get("old_dir") or ""), str(data.get("new_dir") or ""))
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if self.path == "/api/registry/delete":
                remove_registry_entry(str(data.get("target_dir") or ""))
                repos = load_registry_with_status()
                self._send_json({"ok": True, "repos": repos})
                return

            if self.path == "/api/registry/diff":
                target = str(data.get("target_dir") or "").strip()
                match = _find_registry_entry(target)
                if not match:
                    self._send_json({"ok": False, "error": "Tracked repository not found."}, status=HTTPStatus.NOT_FOUND)
                    return
                expected = _expected_files_for_repo(target, match.get("options") or {})
                self._send_json({
                    "ok": True,
                    "repo_name": match.get("repo_name") or Path(target).name,
                    "target_dir": target,
                    "diff": diff_file_map(target, expected),
                })
                return
            if self.path == "/api/registry/sync-one":
                target = str(data.get("target_dir") or "")
                match = _find_registry_entry(target)
                if not match:
                    self._send_json({"ok": False, "error": "Tracked repo not found."}, status=HTTPStatus.NOT_FOUND)
                    return
                res = sync_registered_repo(match)
                self._send_json({"ok": res["ok"], "result": res, "repos": load_registry_with_status()})
                return

            if self.path == "/api/registry/rollback":
                target = str(data.get("target_dir") or "")
                match = _find_registry_entry(target)
                if not match:
                    self._send_json({"ok": False, "error": "Tracked repo not found."}, status=HTTPStatus.NOT_FOUND)
                    return
                res = rollback_registered_repo(match)
                self._send_json({"ok": res["ok"], "result": res, "repos": load_registry_with_status()})
                return

            if self.path in ("/api/hub/start-tool", "/api/hub/stop-tool"):
                tid = str(data.get("id") or "").strip()
                try:
                    res = start_hub_subproc_tool(tid) if self.path == "/api/hub/start-tool" else stop_hub_subproc_tool(tid)
                    self._send_json(res)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if self.path in ("/api/hub/run-task", "/api/hub/stop-task", "/api/hub/clear-task"):
                tid = str(data.get("id") or "").strip()
                try:
                    if self.path == "/api/hub/run-task":
                        from tools.hub_server import extract_safe_task_env
                        self._send_json(start_hub_task(tid, extra_env=extract_safe_task_env(data)))
                    elif self.path == "/api/hub/stop-task":
                        self._send_json(stop_hub_task(tid))
                    else:
                        self._send_json(clear_hub_task(tid))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if self.path == "/api/hub/install-packages":
                try:
                    pkgs = data.get("packages") if isinstance(data.get("packages"), list) else []
                    from tools.hub_server import install_python_packages, start_pip_install
                    if data.get("stream", True):
                        self._send_json(start_pip_install(pkgs, root_dir=ROOT_DIR, python_exe=data.get("python_executable")))
                    else:
                        self._send_json(install_python_packages(pkgs))
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            if self.path == "/api/hub/set-python":
                try:
                    from tools.hub_server import set_project_python_override
                    self._send_json(set_project_python_override(ROOT_DIR, str(data.get("python_executable") or "")))
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            req_path = urlsplit(self.path).path
            if req_path.startswith("/api/exif/"):
                try:
                    res = exif_inspector.handle_exif_post(req_path, data)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                    return
                if res is not None:
                    self._send_json(res)
                    return
            if req_path.startswith("/api/text-inspector/"):
                try:
                    res = text_inspector.handle_text_post(req_path, data)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                    return
                if res is not None:
                    self._send_json(res)
                    return
            if req_path.startswith("/api/i18n-studio/"):
                try:
                    res = i18n_studio.handle_i18n_post(req_path, data, ROOT_DIR)
                except (ValueError, re.error) as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                    return
                if res is not None:
                    self._send_json(res)
                    return
            scaff_res = tool_scaffolder.handle_scaffolder_post(
                self.path,
                data,
                wf_root=ROOT_DIR,
                load_registry_fn=load_registry,
                load_registry_status_fn=load_registry_with_status,
            )
            if scaff_res is not None:
                self._send_json(scaff_res[1], status=scaff_res[0])
                return

            if self.path == "/api/open-folder":
                target = str(data.get("target_dir") or ROOT_DIR).strip()
                self._send_json({"ok": tool_runtime.open_folder_in_os(target), "path": target})
                return

            if self.path == "/api/import-bundle":
                try:
                    res = import_settings_bundle(data.get("bundle") or data)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if self.path == "/api/registry/diff-all":
                all_files = []
                for e in load_registry():
                    tdir = e.get("target_dir", "")
                    if not tdir or not Path(tdir).is_dir():
                        continue
                    rep = diff_file_map(tdir, _expected_files_for_repo(tdir, e.get("options") or {}))
                    rname = e.get("repo_name") or Path(tdir).name
                    for f in rep["files"]:
                        item = dict(f)
                        item["rel_path"] = f"[{rname}] {f['rel_path']}"
                        all_files.append(item)
                self._send_json({"ok": True, "files": all_files})
                return

            if self.path == "/api/registry/sync-all":
                results = [sync_registered_repo(e) for e in load_registry()]
                self._send_json({"ok": True, "results": results, "repos": load_registry_with_status()})
                return

            if _embed_studio.handle_embed_post(self, req_path, data):
                return
            if self.path.startswith("/api/vls/"):
                from scripts.version_log_studio.studio_server import handle_vls_post
                from scripts.version_log_studio.version_engine import VersionLogEngine
                target_root = Path(str(data.get("root") or ROOT_DIR)).expanduser().resolve()
                eng = VersionLogEngine(target_root)
                try:
                    code, payload = handle_vls_post(eng, self.path[len("/api/vls"):], data, wf_root=ROOT_DIR)
                    self._send_json(payload, status=code)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    return WizardHandler


def run_web_wizard(host: str, port: int, open_browser: bool, open_page: str = "hub", initial_root: str = ""):
    actual_port = find_open_port(host, port)
    if open_page == "embed-studio":
        suffix = "?tool=embed-studio"
    elif open_page == "version-log":
        suffix = f"?tool=version-log&root={quote(initial_root)}" if initial_root else "?tool=version-log"
    elif open_page == "wizard":
        suffix = "?tool=wizard"
    elif open_page == "exif-inspector":
        suffix = "?tool=exif-inspector"
    elif open_page == "text-inspector":
        suffix = "?tool=text-inspector"
    elif open_page == "i18n-studio":
        suffix = "?tool=i18n-studio"
    elif open_page == "tool-scaffolder":
        suffix = "?tool=tool-scaffolder"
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


def main():
    parser = argparse.ArgumentParser(description="Launch the AZUSTOCK/azu-workflows setup wizard.")
    parser.add_argument("--target", help="Target repository directory (enables non-interactive CLI mode)")
    parser.add_argument("--workflows", default="discord", help="Comma-separated: discord,log_release,pypi,pages")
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
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser tab")
    parser.add_argument("--open", "--page", dest="open_page", choices=["hub", "wizard", "embed-studio", "version-log", "tool-scaffolder", "i18n-studio", "exif-inspector", "text-inspector"], default="hub", help="Initial page to open")
    args = parser.parse_args()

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

    result = generate_workflows(opts)
    report = write_workflows(args.target, result["files"], overwrite=args.overwrite)
    print(f"Target: {report['target_dir']}")
    for path in report["written"]:
        print(f"  [WRITTEN] {path}")
    for path in report["skipped"]:
        print(f"  [SKIPPED] {path} (already exists; pass --overwrite to replace)")
    if result["checklist"]:
        print("\nNext steps on GitHub:")
        for idx, item in enumerate(result["checklist"], 1):
            print(f"  {idx}. {item}")


if __name__ == "__main__":
    main()
