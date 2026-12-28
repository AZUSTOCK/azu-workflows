"""Cross-repository CI & GUI guard for backups, local state, secrets, custom forbidden filenames & large files (pure stdlib)."""
from __future__ import annotations

import argparse
import base64
from datetime import datetime
from fnmatch import fnmatch
import importlib
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent

FS_SKIP_DIRS = frozenset({
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".azu-shared-workflows",
    ".gh-pages-temp",
    ".pytest_cache",
})

FORBIDDEN_DIR_NAMES = frozenset({
    "backups",
    ".backups",
    ".azu-backups",
    ".cache",
})

FORBIDDEN_BASENAMES = frozenset({
    ".managed_repos.json",
    "pypi_wizard_state.json",
    ".azu_python",
    ".github_sync.json",
    ".secrets.json",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    ".npmrc",
    ".pypirc",
})

SAFE_ENV_NAMES = frozenset({
    ".env.example",
    ".env.sample",
    ".env.template",
    ".env.dist",
    ".env.schema",
})

FORBIDDEN_KEY_EXTS = frozenset({
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".keystore",
    ".kdbx",
})

MEDIA_EXTS = frozenset({
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".psd",
    ".clip",
    ".tif",
    ".tiff",
    ".bmp",
    ".raw",
})

DEFAULT_FORBID_PATTERNS: tuple[str, ...] = ("*_ori.*",)
PRESET_FORBID_PATTERNS: tuple[str, ...] = (
    "*_ori.*",
    "*_raw.*",
    "*_orig.*",
    "*_full.*",
    "*.psd",
    "*.clip",
    "*.ai",
    "*.xcf",
    "*.tif",
    "draft_*.*",
)

CONFIG_FILENAME = ".repo_guard.json"
GITIGNORE_SECTION_HEADER = "# Custom forbidden patterns (repo_guard)"
DEFAULT_MAX_FILE_MB = 10.0
MAX_SECRET_SCAN_BYTES = 2 * 1024 * 1024
INLINE_IGNORE_MARKER = "repo-guard: ignore"
RE_ORI_STEM = re.compile(r"_ori(?:$|[^a-z])")
_SPLIT_PATTERNS_RE = re.compile(r"[\r\n,;]+")

# High-precision credential signatures (built to avoid self-matching literals)
SECRET_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GITHUB_TOKEN", re.compile(
        r"\b(?:gh[posr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,})\b"
    )),
    ("DISCORD_WEBHOOK", re.compile(
        r"https?://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d{15,25}/[A-Za-z0-9_-]{30,}"
    )),
    ("AWS_ACCESS_KEY", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("PYPI_TOKEN", re.compile(r"\bpypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{40,}\b")),
    ("SLACK_TOKEN", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{20,}\b")),
    ("PRIVATE_KEY_HEADER", re.compile(
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?" + r"PRIVATE KEY-----"
    )),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
)



# Mandatory literal substrings for each SECRET_RULES entry (C-level bytes pre-filter, 0 false negatives)
_SECRET_RULE_LITERALS: dict[str, tuple[str, ...]] = {
    "GITHUB_TOKEN": ("ghp_", "gho_", "ghs_", "ghr_", "github_pat_"),
    "DISCORD_WEBHOOK": ("api/webhooks/",),
    "AWS_ACCESS_KEY": ("AKIA", "ASIA"),
    "PYPI_TOKEN": ("pypi-" + "AgEIcHlwaS5vcmc",),
    "SLACK_TOKEN": ("xoxb-", "xoxa-", "xoxp-", "xoxr-", "xoxs-"),
    "PRIVATE_KEY_HEADER": ("PRIVATE " + "KEY-----",),
    "GOOGLE_API_KEY": ("AIza",),
}
_SECRET_RULES_WITH_MARKERS: tuple[tuple[str, re.Pattern[str], tuple[bytes, ...], tuple[str, ...]], ...] = tuple(
    (
        rid,
        rx,
        tuple(m.encode("ascii") for m in _SECRET_RULE_LITERALS.get(rid, ())),
        _SECRET_RULE_LITERALS.get(rid, ()),
    )
    for rid, rx in SECRET_RULES
)


def normalize_patterns(raw: list[str] | tuple[str, ...] | str | None) -> tuple[str, ...]:
    """Normalize single/multi-value pattern inputs (splitting commas, semicolons, or newlines) and deduplicate."""
    if raw is None:
        return ()
    chunks: list[str] = []
    if isinstance(raw, str):
        chunks.extend(_SPLIT_PATTERNS_RE.split(raw))
    else:
        for item in raw:
            if item is None:
                continue
            chunks.extend(_SPLIT_PATTERNS_RE.split(str(item)))
    seen: set[str] = set()
    out: list[str] = []
    for chunk in chunks:
        clean = chunk.replace("\\", "/").strip()
        if not clean:
            continue
        key = clean.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(clean)
    return tuple(out)


def _strip_leading_dot_slash(pat: str) -> str:
    norm = pat.replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _match_glob(rel: str, name: str, pat: str, *, case_sensitive: bool = False, match_basename: bool = True) -> bool:
    """Match a filename glob, relative POSIX path glob, or directory prefix (handles leading ./ and **/ / /**)."""
    norm = _strip_leading_dot_slash(pat)
    if not norm:
        return False
    rel_s = rel.replace("\\", "/")
    name_s = name
    if not case_sensitive:
        norm = norm.lower()
        rel_s = rel_s.lower()
        name_s = name_s.lower()
    if norm.endswith("/"):
        return rel_s.startswith(norm) or (f"/{norm}" in rel_s)
    if "/" in norm:
        if fnmatch(rel_s, norm):
            return True
        if norm.startswith("**/"):
            sub = norm[3:]
            if fnmatch(rel_s, sub):
                return True
            if sub.endswith("/**"):
                mid = sub[:-3].rstrip("/") + "/"
                if rel_s.startswith(mid) or (f"/{mid}" in rel_s):
                    return True
        if norm.endswith("/**"):
            prefix = norm[:-3].rstrip("/") + "/"
            if rel_s.startswith(prefix):
                return True
        return False
    return (match_basename and fnmatch(name_s, norm)) or fnmatch(rel_s, norm)


def _match_forbidden_patterns(rel: str, name: str, patterns: tuple[str, ...]) -> list[str]:
    return [pat for pat in patterns if _match_glob(rel, name, pat, case_sensitive=False, match_basename=True)]


def _run_git_null_paths(root: Path, git_args: list[str]) -> list[str] | None:
    """Run a NUL-delimited Git file-listing command in a Git work tree, or return None."""
    try:
        git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        chk = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            env=git_env,
        )
        if chk.returncode != 0 or chk.stdout.strip().lower() != "true":
            return None
        res = subprocess.run(["git", "-C", str(root), *git_args], capture_output=True, timeout=15, env=git_env)
        if res.returncode != 0:
            return None
        items = [
            chunk.decode("utf-8", errors="surrogateescape").replace("\\", "/")
            for chunk in res.stdout.split(b"\x00")
            if chunk
        ]
        items.sort()
        return items
    except (OSError, subprocess.SubprocessError):
        return None


def _git_tracked_files(root: Path) -> list[str] | None:
    """Return sorted repo-relative POSIX paths tracked by Git, or None if not in a Git work tree."""
    return _run_git_null_paths(root, ["ls-files", "-z"])


def _git_staged_files(root: Path) -> list[str] | None:
    """Return sorted repo-relative POSIX paths currently staged in Git index, or None if not in Git."""
    return _run_git_null_paths(root, ["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"])

def _fs_files(root: Path) -> list[str]:
    """Walk root on disk while intentionally keeping backup/cache dirs visible for auditing."""
    out: list[str] = []
    root_s = str(root)
    for dirpath, dirnames, filenames in os.walk(root_s):
        dirnames[:] = sorted(d for d in dirnames if d not in FS_SKIP_DIRS)
        filenames.sort()
        dp = Path(dirpath)
        for fn in filenames:
            out.append((dp / fn).relative_to(root).as_posix())
    return out


def _matches_ignore(rel: str, patterns: tuple[str, ...]) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return any(_match_glob(rel, name, pat, case_sensitive=False, match_basename=False) for pat in patterns)


def _scan_text_secrets(path: Path, *, file_size: int | None = None) -> list[tuple[str, int]]:
    """Return list of (rule_id, line_number) for matched credential patterns without exposing values."""
    try:
        sz = path.stat().st_size if file_size is None else file_size
        if sz > MAX_SECRET_SCAN_BYTES:
            return []
        with path.open("rb") as fh:
            head = fh.read(8192)
            if b"\x00" in head:
                return []
            rest = fh.read(MAX_SECRET_SCAN_BYTES - len(head) + 1)
        raw = head + rest
    except OSError:
        return []
    if len(raw) > MAX_SECRET_SCAN_BYTES:
        return []
    active = [
        (rule_id, regex, s_markers)
        for rule_id, regex, b_markers, s_markers in _SECRET_RULES_WITH_MARKERS
        if not b_markers or any(bm in raw for bm in b_markers)
    ]
    if not active:
        return []
    text = raw.decode("utf-8", errors="ignore")
    hits: list[tuple[str, int]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if INLINE_IGNORE_MARKER in line:
            continue
        for rule_id, regex, s_markers in active:
            if (not s_markers or any(sm in line for sm in s_markers)) and regex.search(line):
                hits.append((rule_id, lineno))
    return hits


def load_repo_config(target_dir: str | Path) -> dict:
    """Load optional .repo_guard.json from target_dir so GUI, CLI, and CI share rules."""
    root = Path(target_dir).expanduser().resolve()
    cfg_path = root / CONFIG_FILENAME
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}", "exists": False, "path": str(cfg_path), "config": {}}
    if not cfg_path.is_file():
        return {"ok": True, "exists": False, "path": str(cfg_path), "config": {}}
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": f"Invalid {CONFIG_FILENAME}: {exc}", "exists": True, "path": str(cfg_path), "config": {}}
    if not isinstance(raw, dict):
        return {"ok": False, "error": f"{CONFIG_FILENAME} must be a JSON object.", "exists": True, "path": str(cfg_path), "config": {}}
    cfg: dict = {}
    mode = str(raw.get("mode") or "").strip().lower()
    if mode in ("auto", "git", "fs"):
        cfg["mode"] = mode
    if "max_file_mb" in raw and raw["max_file_mb"] is not None:
        try:
            cfg["max_file_mb"] = max(0.0, float(raw["max_file_mb"]))
        except (TypeError, ValueError):
            pass
    if isinstance(raw.get("forbid_ori"), bool):
        cfg["forbid_ori"] = raw["forbid_ori"]
    if "forbid_patterns" in raw:
        cfg["forbid_patterns"] = list(normalize_patterns(raw.get("forbid_patterns")))
    if isinstance(raw.get("check_secrets"), bool):
        cfg["check_secrets"] = raw["check_secrets"]
    if "ignore_globs" in raw:
        cfg["ignore_globs"] = list(normalize_patterns(raw.get("ignore_globs")))
    return {"ok": True, "exists": True, "path": str(cfg_path), "config": cfg}


def _normalize_mode(raw_mode: object) -> str:
    mode = str(raw_mode or "auto").strip().lower()
    return mode if mode in ("auto", "git", "fs", "staged") else "auto"


def _parse_max_file_mb(raw_val: object, *, default: float = DEFAULT_MAX_FILE_MB) -> float:
    """Parse max_file_mb: blank string -> 0.0 (disabled), None -> default."""
    if raw_val is None:
        return max(0.0, float(default))
    if isinstance(raw_val, str) and not raw_val.strip():
        return 0.0
    try:
        return max(0.0, float(raw_val))
    except (TypeError, ValueError):
        return max(0.0, float(default))


def save_repo_config(target_dir: str | Path, raw_cfg: dict) -> dict:
    """Save normalized .repo_guard.json atomically into target_dir."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    mode = _normalize_mode(raw_cfg.get("mode"))
    max_mb = _parse_max_file_mb(raw_cfg.get("max_file_mb"))
    payload = {
        "schema_version": 1,
        "mode": mode,
        "max_file_mb": max_mb,
        "forbid_ori": bool(raw_cfg.get("forbid_ori", False)),
        "forbid_patterns": list(normalize_patterns(raw_cfg.get("forbid_patterns"))),
        "check_secrets": bool(raw_cfg.get("check_secrets", True)),
        "ignore_globs": list(normalize_patterns(raw_cfg.get("ignore_globs"))),
    }
    cfg_path = root / CONFIG_FILENAME
    rendered = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    changed = _atomic_write_text(cfg_path, rendered)
    return {"ok": True, "path": str(cfg_path), "changed": changed, "config": payload}


def _import_tool_module(mod_name: str):
    """Import a sibling module under tools/ optionally, returning None if unavailable."""
    if str(TOOLS_DIR) not in sys.path:
        sys.path.insert(0, str(TOOLS_DIR))
    try:
        return importlib.import_module(mod_name)
    except ImportError:
        return None


def _atomic_write_text(dest: Path, rendered: str) -> bool:
    """Write UTF-8 LF text atomically via tool_runtime when available."""
    tr = _import_tool_module("tool_runtime")
    if tr is not None:
        return tr.atomic_write_text(dest, rendered)
    changed = (not dest.is_file()) or (dest.read_text(encoding="utf-8", errors="replace") != rendered)
    if changed:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(rendered.encode("utf-8"))
    return changed


def _build_gitignore_diff(old_text: str | None, new_text: str) -> dict:
    du = _import_tool_module("diff_utils")
    if du is not None:
        return du.build_unified_diff(old_text, new_text, ".gitignore")
    import difflib
    old_lines = (old_text or "").splitlines(keepends=True) if old_text is not None else []
    new_lines = new_text.splitlines(keepends=True)
    dlines = [
        ln if ln.endswith("\n") else (ln + "\n")
        for ln in difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile="a/.gitignore" if old_text is not None else "/dev/null",
            tofile="b/.gitignore",
            n=3,
        )
    ]
    added = sum(1 for ln in dlines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in dlines if ln.startswith("-") and not ln.startswith("---"))
    has_chg = bool(dlines)
    return {
        "rel_path": ".gitignore",
        "status": "added" if (old_text is None and has_chg) else ("modified" if has_chg else "unchanged"),
        "has_changes": has_chg,
        "added": added,
        "removed": removed,
        "diff_text": "".join(dlines),
    }


def plan_gitignore_update(
    target_dir: str | Path,
    patterns: list[str] | tuple[str, ...] | str = (),
    *,
    include_forbid_ori: bool = False,
) -> dict:
    """Preview adding custom forbidden patterns into target_dir/.gitignore without duplicating existing lines."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    desired = list(normalize_patterns(patterns))
    if include_forbid_ori and all(p.lower() != "*_ori.*" for p in desired):
        desired.append("*_ori.*")
    gi_path = root / ".gitignore"
    exists = gi_path.is_file()
    old_text: str | None = None
    if exists:
        try:
            raw = gi_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return {"ok": False, "error": f"Failed to read .gitignore: {exc}"}
        old_text = raw.replace("\r\n", "\n").replace("\r", "\n")
    old_lines = old_text.splitlines() if old_text is not None else []
    existing_rules = {
        ln.strip().lower()
        for ln in old_lines
        if ln.strip() and not ln.strip().startswith("#")
    }
    missing = [pat for pat in desired if pat.lower() not in existing_rules]
    skipped = [pat for pat in desired if pat.lower() in existing_rules]

    if not missing:
        new_text = old_text if old_text is not None else ""
    else:
        header_idx = next(
            (i for i, ln in enumerate(old_lines) if ln.strip() == GITIGNORE_SECTION_HEADER),
            -1,
        )
        if header_idx >= 0:
            ins = header_idx + 1
            while ins < len(old_lines):
                st = old_lines[ins].strip()
                if not st or st.startswith("#"):
                    break
                ins += 1
            new_lines = [*old_lines[:ins], *missing, *old_lines[ins:]]
            new_text = "\n".join(new_lines) + "\n"
        else:
            body = list(old_lines)
            while body and body[-1] == "":
                body.pop()
            if body:
                body.append("")
            body.append(GITIGNORE_SECTION_HEADER)
            body.extend(missing)
            new_text = "\n".join(body) + "\n"

    diff_entry = _build_gitignore_diff(old_text, new_text) if missing else {
        "rel_path": ".gitignore",
        "status": "unchanged",
        "has_changes": False,
        "added": 0,
        "removed": 0,
        "diff_text": "",
    }
    return {
        "ok": True,
        "path": str(gi_path),
        "rel_path": ".gitignore",
        "exists": exists,
        "old_text": old_text,
        "new_text": new_text,
        "desired": desired,
        "added": missing,
        "skipped": skipped,
        "changed": bool(missing),
        "diff": diff_entry,
    }


def apply_gitignore_update(
    target_dir: str | Path,
    patterns: list[str] | tuple[str, ...] | str = (),
    *,
    include_forbid_ori: bool = False,
    backup: bool = True,
) -> dict:
    """Write planned repo_guard rules into target_dir/.gitignore atomically with an optional backup."""
    plan = plan_gitignore_update(target_dir, patterns, include_forbid_ori=include_forbid_ori)
    if not plan.get("ok") or not plan.get("changed"):
        return {**plan, "written": False, "backup_path": ""}
    root = Path(target_dir).expanduser().resolve()
    gi_path = root / ".gitignore"
    backup_rel = ""
    if backup and gi_path.is_file():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        bk_dir = root / ".azu-backups" / f"repo_guard_{ts}"
        bk_dir.mkdir(parents=True, exist_ok=True)
        bk_file = bk_dir / ".gitignore"
        bk_file.write_bytes(gi_path.read_bytes())
        backup_rel = bk_file.relative_to(root).as_posix()
    _atomic_write_text(gi_path, plan["new_text"])
    if backup_rel:
        tr = _import_tool_module("tool_runtime")
        if tr is not None:
            tr.finalize_azu_backup(root, r"^repo_guard_\d{8}_\d{6}(?:_\d+)?$", keep=10)
    return {**plan, "written": True, "backup_path": backup_rel}


def _collect_scan_files(root: Path, eff_mode: str) -> tuple[str, list[str] | None]:
    if eff_mode == "staged":
        return "staged", _git_staged_files(root)
    if eff_mode == "git":
        return "git", _git_tracked_files(root)
    if eff_mode == "fs":
        return "fs", _fs_files(root)
    tracked = _git_tracked_files(root)
    if tracked is not None:
        return "git", tracked
    return "fs", _fs_files(root)


def _make_finding(rel_p: str, code: str, severity: str, detail: str, size: int = 0, **extra) -> dict:
    item = {"rel_path": rel_p, "code": code, "severity": severity, "detail": detail, "size": size}
    item.update(extra)
    return item


def _inspect_repo_file(
    full: Path,
    rel: str,
    *,
    forbid_ori: bool,
    custom_forbids: list[str],
    max_mb_val: float,
    max_bytes: int,
    check_secrets: bool,
) -> list[dict]:
    try:
        size = full.stat().st_size
    except OSError:
        size = 0
    parts = rel.split("/")
    name = parts[-1]
    name_low = name.lower()
    stem_low, ext_low = os.path.splitext(name_low)
    found: list[dict] = []

    bad_dirs = [d for d in parts[:-1] if d in FORBIDDEN_DIR_NAMES]
    if bad_dirs:
        found.append(_make_finding(rel, "FORBIDDEN_DIR", "error", f"Tracked file inside forbidden directory '{bad_dirs[0]}/'", size=size))

    if name_low in FORBIDDEN_BASENAMES:
        found.append(_make_finding(rel, "FORBIDDEN_FILE", "error", f"Forbidden local/secret filename '{name}'", size=size))
    elif (name_low == ".env" or name_low.startswith(".env.")) and name_low not in SAFE_ENV_NAMES:
        found.append(_make_finding(rel, "FORBIDDEN_ENV", "error", f"Environment secret file '{name}' should not be committed", size=size))
    elif ext_low in FORBIDDEN_KEY_EXTS:
        found.append(_make_finding(rel, "FORBIDDEN_KEY", "error", f"Private key/keystore extension '{ext_low}'", size=size))

    ori_flagged = False
    if forbid_ori and ext_low in MEDIA_EXTS and RE_ORI_STEM.search(stem_low):
        found.append(_make_finding(rel, "ORIGINAL_MEDIA", "error", "Original media file (*_ori.*) should stay excluded", size=size))
        ori_flagged = True

    if custom_forbids:
        for pat in _match_forbidden_patterns(rel, name, custom_forbids):
            if ori_flagged and pat.lower() == "*_ori.*":
                continue
            found.append(_make_finding(rel, "FORBIDDEN_PATTERN", "error", f"Matched custom forbidden filename pattern '{pat}'", size=size, pattern=pat))

    if max_bytes > 0 and size > max_bytes:
        mb = size / (1024 * 1024)
        found.append(_make_finding(rel, "LARGE_FILE", "warn", f"File size {mb:.2f} MiB exceeds {max_mb_val:g} MiB limit", size=size))

    if check_secrets and size <= MAX_SECRET_SCAN_BYTES:
        for rule_id, lineno in _scan_text_secrets(full, file_size=size):
            found.append(_make_finding(rel, f"SECRET_{rule_id}", "error", f"Possible {rule_id} matched at line {lineno}", size=size, line=lineno))
    return found


def scan_repository(
    target_dir: str | Path,
    *,
    mode: str = "auto",
    max_file_mb: float | None = None,
    forbid_ori: bool | None = None,
    forbid_patterns: list[str] | tuple[str, ...] | str = (),
    check_secrets: bool | None = None,
    ignore_globs: list[str] | tuple[str, ...] | str = (),
    use_config: bool = True,
    only_paths: list[str] | tuple[str, ...] | None = None,
) -> dict:
    """Inspect tracked (or filesystem) files for backups, local state, secrets, forbidden patterns, and large files."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}

    repo_cfg: dict = {}
    config_used = False
    if use_config:
        loaded_cfg = load_repo_config(root)
        if not loaded_cfg.get("ok"):
            return {"ok": False, "error": loaded_cfg.get("error", f"Invalid {CONFIG_FILENAME}")}
        if loaded_cfg.get("exists"):
            repo_cfg = loaded_cfg.get("config") or {}
            config_used = True

    eff_mode = mode if mode in ("git", "fs", "staged") else str(repo_cfg.get("mode") or "auto")
    if only_paths is not None:
        used_mode = "selected"
        rels = sorted({
            _strip_leading_dot_slash(str(x).strip().replace("\\", "/"))
            for x in only_paths
            if str(x).strip()
        })
    else:
        used_mode, rels = _collect_scan_files(root, eff_mode)
    if rels is None:
        return {"ok": False, "error": f"Not a Git work tree: {root}"}

    eff_forbid_ori = bool(repo_cfg.get("forbid_ori", False)) if forbid_ori is None else bool(forbid_ori)
    eff_check_secrets = bool(repo_cfg.get("check_secrets", True)) if check_secrets is None else bool(check_secrets)
    raw_max_mb = repo_cfg.get("max_file_mb", DEFAULT_MAX_FILE_MB) if max_file_mb is None else max_file_mb
    ignores = normalize_patterns([*(repo_cfg.get("ignore_globs") or ()), *normalize_patterns(ignore_globs)])
    custom_forbids = normalize_patterns([*(repo_cfg.get("forbid_patterns") or ()), *normalize_patterns(forbid_patterns)])
    max_mb_val = _parse_max_file_mb(raw_max_mb)
    max_bytes = int(max_mb_val * 1024 * 1024)

    targets: list[tuple[Path, str]] = []
    ignored_count = 0
    for rel in rels:
        if _matches_ignore(rel, ignores):
            ignored_count += 1
            continue
        full = root / rel
        if not full.is_file() or full.is_symlink():
            continue
        targets.append((full, rel))

    def _scan_one(pair: tuple[Path, str]) -> tuple[str, list[dict]]:
        return pair[1], _inspect_repo_file(
            pair[0], pair[1],
            forbid_ori=eff_forbid_ori,
            custom_forbids=custom_forbids,
            max_mb_val=max_mb_val,
            max_bytes=max_bytes,
            check_secrets=eff_check_secrets,
        )

    if len(targets) >= 64:
        workers = min(16, (os.cpu_count() or 4) + 2)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            per_file = list(pool.map(_scan_one, targets))
    else:
        per_file = [_scan_one(pair) for pair in targets]

    scanned = len(targets)
    findings: list[dict] = []
    affected_files: set[str] = set()
    for rel, hits in per_file:
        if hits:
            affected_files.add(rel)
            findings.extend(hits)

    return {
        "ok": True,
        "target_dir": str(root),
        "mode": used_mode,
        "forbid_patterns": list(custom_forbids),
        "config_used": config_used,
        "config_file": CONFIG_FILENAME if config_used else "",
        "summary": {
            "scanned": scanned,
            "ignored": ignored_count,
            "clean": max(0, scanned - len(affected_files)),
            "error": sum(1 for f in findings if f["severity"] == "error"),
            "warn": sum(1 for f in findings if f["severity"] == "warn"),
        },
        "findings": findings,
    }


_PREVIEW_IMAGE_MIMES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".ico": "image/x-icon",
    ".avif": "image/avif",
}
_PREVIEW_MAX_TEXT_BYTES = 512 * 1024
_PREVIEW_MAX_IMAGE_BYTES = 2 * 1024 * 1024


def _resolve_safe_target(target_dir: str | Path, rel_path: str) -> tuple[Path | None, str | None]:
    """Resolve rel_path strictly inside target_dir without allowing traversal outside root."""
    if not str(target_dir or "").strip() or not str(rel_path or "").strip():
        return None, "Missing target_dir or rel_path"
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return None, f"Folder not found: {root}"
    clean_rel = str(rel_path).replace("\\", "/").lstrip("/")
    cand = (root / clean_rel).resolve()
    try:
        cand.relative_to(root)
    except ValueError:
        return None, "Path escapes target repository root"
    if not cand.exists():
        return None, f"File not found: {clean_rel}"
    return cand, None


def _mask_secret_line(line: str) -> tuple[str, bool]:
    """Mask any SECRET_RULES match in a single text line so credentials never leak in preview."""
    masked = False
    out = line

    def _repl(match: re.Match[str]) -> str:
        nonlocal masked
        masked = True
        token = match.group(0)
        if len(token) <= 8:
            return "*" * len(token)
        return f"{token[:4]}••••{token[-2:]}"

    for _, regex in SECRET_RULES:
        out = regex.sub(_repl, out)
    return out, masked


def preview_repo_file(
    target_dir: str | Path,
    rel_path: str,
    *,
    line: int = 0,
    context: int = 5,
) -> dict:
    """Return a safe, secret-masked preview payload for text, image, or binary findings."""
    full, err = _resolve_safe_target(target_dir, rel_path)
    if err or full is None:
        return {"ok": False, "error": err or "Invalid path"}
    if not full.is_file():
        return {"ok": False, "error": "Target is not a regular file"}

    size = full.stat().st_size
    ext = full.suffix.lower()
    norm_rel = str(rel_path).replace("\\", "/").lstrip("/")

    if ext in _PREVIEW_IMAGE_MIMES:
        if size > _PREVIEW_MAX_IMAGE_BYTES:
            return {"ok": True, "kind": "image", "rel_path": norm_rel, "size": size, "too_large": True, "data_uri": ""}
        b64 = base64.b64encode(full.read_bytes()).decode("ascii")
        return {
            "ok": True,
            "kind": "image",
            "rel_path": norm_rel,
            "size": size,
            "too_large": False,
            "data_uri": f"data:{_PREVIEW_IMAGE_MIMES[ext]};base64,{b64}",
        }

    try:
        with full.open("rb") as fh:
            raw = fh.read(_PREVIEW_MAX_TEXT_BYTES + 1)
    except OSError as exc:
        return {"ok": False, "error": str(exc)}

    truncated = len(raw) > _PREVIEW_MAX_TEXT_BYTES
    if truncated:
        raw = raw[:_PREVIEW_MAX_TEXT_BYTES]
    if b"\x00" in raw[:4096]:
        return {"ok": True, "kind": "binary", "rel_path": norm_rel, "size": size, "ext": ext or "(none)"}

    all_lines = raw.decode("utf-8", errors="replace").splitlines()
    total_lines = len(all_lines)
    focus = max(0, int(line or 0))
    ctx = max(1, min(20, int(context or 5)))
    if focus > 0 and focus <= total_lines:
        start_idx = max(1, focus - ctx)
        end_idx = min(total_lines, focus + ctx)
    else:
        start_idx = 1
        end_idx = min(total_lines, 30)

    masked_any = False
    preview_lines: list[dict] = []
    for no in range(start_idx, end_idx + 1):
        safe_txt, did_mask = _mask_secret_line(all_lines[no - 1])
        if did_mask:
            masked_any = True
        preview_lines.append({"no": no, "text": safe_txt, "is_focus": no == focus})

    return {
        "ok": True,
        "kind": "text",
        "rel_path": norm_rel,
        "size": size,
        "focus_line": focus,
        "total_lines": total_lines,
        "truncated": truncated,
        "masked": masked_any,
        "inline_ignore_marker": INLINE_IGNORE_MARKER,
        "lines": preview_lines,
    }


_HOOK_MARKER = "# azu-workflows-pre-commit"
_HOOK_DIR_NAME = ".githooks"


def _render_precommit_hook(wf_root: Path) -> str:
    wf_posix = wf_root.resolve().as_posix()
    return (
        "#!/usr/bin/env sh\n"
        f"{_HOOK_MARKER}\n"
        "set -e\n"
        f'WF_DIR="${{AZU_WORKFLOWS_DIR:-{wf_posix}}}"\n'
        'if [ ! -f "$WF_DIR/tools/repo_guard.py" ]; then\n'
        '  echo "[azu-pre-commit] AzuWorkflows not found at $WF_DIR; skipping."\n'
        "  exit 0\n"
        "fi\n"
        "PY_BIN=python3\n"
        "command -v python3 >/dev/null 2>&1 || PY_BIN=python\n"
        '"$PY_BIN" "$WF_DIR/tools/repo_guard.py" . --staged\n'
        'if [ "${AZU_PRECOMMIT_TEXT_INSPECT:-0}" = "1" ] && [ -f "$WF_DIR/tools/text_inspector.py" ]; then\n'
        '  "$PY_BIN" "$WF_DIR/tools/text_inspector.py" .\n'
        "fi\n"
    )


def _run_git(root: Path, args: list[str], *, timeout: int = 5) -> tuple[int, str, str]:
    tr = _import_tool_module("tool_runtime")
    if tr is not None:
        return tr.run_git(root, args, timeout=timeout)
    env = dict(os.environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)


def get_precommit_hook_status(target_dir: str | Path) -> dict:
    """Inspect whether target_dir is a Git repo with an AzuWorkflows-managed pre-commit hook."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "in_git": False, "installed": False, "error": f"Directory not found: {root}"}
    chk_rc, chk_out, _ = _run_git(root, ["rev-parse", "--is-inside-work-tree"], timeout=5)
    if chk_rc != 0 or chk_out.strip().lower() != "true":
        return {"ok": True, "in_git": False, "installed": False, "hooks_path": "", "hook_file": ""}
    hp_rc, hp_out, _ = _run_git(root, ["config", "--local", "--get", "core.hooksPath"], timeout=5)
    hooks_path = hp_out.strip() if hp_rc == 0 else ""
    hook_file = root / _HOOK_DIR_NAME / "pre-commit"
    managed = False
    if hook_file.is_file():
        try:
            managed = _HOOK_MARKER in hook_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            managed = False
    installed = managed and hooks_path.rstrip("/") == _HOOK_DIR_NAME
    return {
        "ok": True,
        "in_git": True,
        "installed": installed,
        "managed_file_exists": managed,
        "hooks_path": hooks_path,
        "hook_file": f"{_HOOK_DIR_NAME}/pre-commit",
    }


def install_precommit_hook(target_dir: str | Path, *, wf_root: Path = WF_ROOT) -> dict:
    """Install .githooks/pre-commit and set local git core.hooksPath."""
    st = get_precommit_hook_status(target_dir)
    if not st.get("ok"):
        return st
    if not st.get("in_git"):
        return {"ok": False, "error": "Target directory is not a Git repository."}
    root = Path(target_dir).expanduser().resolve()
    hook_dir = root / _HOOK_DIR_NAME
    hook_file = hook_dir / "pre-commit"
    if hook_file.is_file() and not st.get("managed_file_exists"):
        return {"ok": False, "error": f"Existing custom {hook_file.relative_to(root).as_posix()} is not managed by AzuWorkflows."}
    hook_dir.mkdir(parents=True, exist_ok=True)
    hook_file.write_bytes(_render_precommit_hook(wf_root).encode("utf-8"))
    try:
        os.chmod(hook_file, 0o755)
    except OSError:
        pass
    prev_hooks_path = st.get("hooks_path", "").strip()
    if prev_hooks_path and prev_hooks_path.rstrip("/") != _HOOK_DIR_NAME:
        _run_git(root, ["config", "--local", "azuworkflows.prevHooksPath", prev_hooks_path], timeout=5)
    cfg_rc, _, cfg_err = _run_git(root, ["config", "--local", "core.hooksPath", _HOOK_DIR_NAME], timeout=5)
    if cfg_rc != 0:
        return {"ok": False, "error": cfg_err.strip() or "Failed to set git core.hooksPath"}
    return {**get_precommit_hook_status(root), "ok": True, "action": "installed"}


def uninstall_precommit_hook(target_dir: str | Path) -> dict:
    """Remove AzuWorkflows-managed .githooks/pre-commit and unset core.hooksPath when matching."""
    st = get_precommit_hook_status(target_dir)
    if not st.get("ok"):
        return st
    if not st.get("in_git"):
        return {"ok": False, "error": "Target directory is not a Git repository."}
    root = Path(target_dir).expanduser().resolve()
    hook_file = root / _HOOK_DIR_NAME / "pre-commit"
    if hook_file.is_file():
        if not st.get("managed_file_exists"):
            return {"ok": False, "error": "Existing pre-commit hook is not managed by AzuWorkflows."}
        hook_file.unlink()
        try:
            if not any((root / _HOOK_DIR_NAME).iterdir()):
                (root / _HOOK_DIR_NAME).rmdir()
        except OSError:
            pass
    if st.get("hooks_path", "").rstrip("/") == _HOOK_DIR_NAME:
        prev_rc, prev_out, _ = _run_git(root, ["config", "--local", "--get", "azuworkflows.prevHooksPath"], timeout=5)
        prev_val = prev_out.strip() if prev_rc == 0 else ""
        if prev_val:
            _run_git(root, ["config", "--local", "core.hooksPath", prev_val], timeout=5)
            _run_git(root, ["config", "--local", "--unset", "azuworkflows.prevHooksPath"], timeout=5)
        else:
            _run_git(root, ["config", "--local", "--unset", "core.hooksPath"], timeout=5)
    return {**get_precommit_hook_status(root), "ok": True, "action": "uninstalled"}


def handle_guard_post(sub_path: str, body: dict) -> dict | None:
    """Handle /api/repo-guard/* POST requests for Hub and standalone GUI mode."""
    if sub_path == "/api/repo-guard/scan":
        mode = _normalize_mode(body.get("mode"))
        return scan_repository(
            body.get("target_dir") or str(WF_ROOT),
            mode=mode,
            max_file_mb=body.get("max_file_mb", DEFAULT_MAX_FILE_MB),
            forbid_ori=bool(body.get("forbid_ori", False)),
            forbid_patterns=body.get("forbid_patterns") or (),
            check_secrets=bool(body.get("check_secrets", True)),
            ignore_globs=body.get("ignore_globs") or (),
            use_config=bool(body.get("use_config", False)),
        )
    if sub_path == "/api/repo-guard/load-config":
        return load_repo_config(body.get("target_dir") or str(WF_ROOT))
    if sub_path == "/api/repo-guard/save-config":
        cfg = body.get("config") if isinstance(body.get("config"), dict) else body
        return save_repo_config(body.get("target_dir") or "", cfg)
    if sub_path == "/api/repo-guard/preview-gitignore":
        return plan_gitignore_update(
            body.get("target_dir") or "",
            body.get("forbid_patterns") or (),
            include_forbid_ori=bool(body.get("forbid_ori", False)),
        )
    if sub_path == "/api/repo-guard/apply-gitignore":
        return apply_gitignore_update(
            body.get("target_dir") or "",
            body.get("forbid_patterns") or (),
            include_forbid_ori=bool(body.get("forbid_ori", False)),
            backup=bool(body.get("backup", True)),
        )
    if sub_path == "/api/repo-guard/preview":
        return preview_repo_file(
            body.get("target_dir") or str(WF_ROOT),
            str(body.get("rel_path") or ""),
            line=int(body.get("line") or 0),
            context=int(body.get("context") or 5),
        )
    if sub_path == "/api/repo-guard/reveal":
        full, err = _resolve_safe_target(body.get("target_dir") or str(WF_ROOT), str(body.get("rel_path") or ""))
        if err or full is None:
            return {"ok": False, "error": err or "Invalid path"}
        tr = _import_tool_module("tool_runtime")
        opened = bool(tr and tr.reveal_path_in_os(full))
        return {"ok": opened, "path": str(full), "error": "" if opened else "Failed to reveal file in OS explorer"}
    if sub_path == "/api/repo-guard/hook-status":
        return get_precommit_hook_status(body.get("target_dir") or str(WF_ROOT))
    if sub_path == "/api/repo-guard/install-hook":
        return install_precommit_hook(body.get("target_dir") or str(WF_ROOT))
    if sub_path == "/api/repo-guard/uninstall-hook":
        return uninstall_precommit_hook(body.get("target_dir") or str(WF_ROOT))
    return None


def _run_guard_gui(args) -> int:
    """Launch Repository Guard local web GUI."""
    tool_runtime = _import_tool_module("tool_runtime")
    if tool_runtime is None:
        raise RuntimeError("tool_runtime.py is required for --gui mode.")
    default_root = str(args.root.expanduser().resolve())

    def _on_get(path, _qs):
        if path == "/api/repo-guard/default-root":
            return (200, {
                "ok": True,
                "target_dir": default_root,
                "defaults": list(DEFAULT_FORBID_PATTERNS),
                "presets": list(PRESET_FORBID_PATTERNS),
                "default_max_file_mb": DEFAULT_MAX_FILE_MB,
            })
        return None

    def _on_post(path, body):
        res = handle_guard_post(path, body)
        return (200, res) if res is not None else None

    return tool_runtime.serve_tool(
        TOOLS_DIR / "repo_guard.html",
        root_dir=WF_ROOT,
        title="Repository Guard",
        default_port=args.port,
        argv=["--no-open"] if args.no_open else [],
        on_get=_on_get,
        on_post=_on_post,
        guide_path=TOOLS_DIR / "guides" / "repo_guard.md",
        version_targets={"tool": ["tools/repo_guard.py", "tools/repo_guard.html"]},
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lightweight CI & GUI guard for backups, local state, secrets, custom forbidden filenames, and large files."
    )
    parser.add_argument("target", nargs="?", default=".", help="Repository directory to scan (default: .)")
    parser.add_argument("--mode", choices=("auto", "git", "fs", "staged"), default="auto", help="File discovery mode")
    parser.add_argument("--staged", action="store_true", help="Scan only Git staged files (alias for --mode staged)")
    parser.add_argument("--install-hook", action="store_true", help="Install AzuWorkflows pre-commit hook into target Git repo")
    parser.add_argument("--uninstall-hook", action="store_true", help="Remove AzuWorkflows pre-commit hook from target Git repo")
    parser.add_argument(
        "--max-file-mb",
        type=float,
        default=None,
        help=f"Warn on files larger than N MiB (0 to disable, default: {DEFAULT_MAX_FILE_MB:g})",
    )
    parser.add_argument("--forbid-ori", action="store_true", help="Fail when *_ori.* media files are tracked")
    parser.add_argument(
        "--forbid-pattern",
        action="append",
        default=[],
        metavar="GLOB",
        help="Custom forbidden filename/path glob (repeatable; comma/newline separated supported)",
    )
    parser.add_argument("--no-secrets", action="store_true", help="Skip regex credential scanning")
    parser.add_argument("--no-config", action="store_true", help=f"Ignore repository {CONFIG_FILENAME} settings")
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="Glob pattern (repo-relative POSIX) to ignore (repeatable)",
    )
    parser.add_argument("--strict-warn", action="store_true", help="Exit 1 when warnings (e.g. large files) are found")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON report")
    parser.add_argument("--gui", action="store_true", help="Launch local web GUI mode")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Default folder for GUI mode")
    parser.add_argument("--port", type=int, default=8789, help="Port to bind in GUI mode")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically in GUI mode")
    args = parser.parse_args(argv)
    if args.install_hook:
        res = install_precommit_hook(args.target)
        print(json.dumps(res, ensure_ascii=False) if args.json else (f"[OK] Installed {res.get('hook_file')}" if res.get("ok") else f"[ERROR] {res.get('error')}"))
        return 0 if res.get("ok") else 1
    if args.uninstall_hook:
        res = uninstall_precommit_hook(args.target)
        print(json.dumps(res, ensure_ascii=False) if args.json else ("[OK] Uninstalled pre-commit hook" if res.get("ok") else f"[ERROR] {res.get('error')}"))
        return 0 if res.get("ok") else 1
    if args.staged:
        args.mode = "staged"

    if args.gui:
        return _run_guard_gui(args)

    res = scan_repository(
        args.target,
        mode=args.mode,
        max_file_mb=args.max_file_mb,
        forbid_ori=True if args.forbid_ori else None,
        forbid_patterns=args.forbid_pattern,
        check_secrets=False if args.no_secrets else None,
        ignore_globs=args.ignore,
        use_config=not args.no_config,
    )
    if not res.get("ok"):
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(res.get("error"), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        s = res["summary"]
        print(
            f"Repo guard ({res['mode']}) scanned {s['scanned']} file(s) in {res['target_dir']} | "
            f"error={s['error']} warn={s['warn']}"
            + (f" ignored={s['ignored']}" if s["ignored"] else "")
        )
        for item in res["findings"]:
            print(f"  [{item['severity'].upper()}:{item['code']}] {item['rel_path']}: {item['detail']}")

    s = res["summary"]
    if s["error"] > 0 or (args.strict_warn and s["warn"] > 0):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
