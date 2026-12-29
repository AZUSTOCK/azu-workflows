"""Shared .gitattributes export-ignore and .release_bundle.json helpers."""
from __future__ import annotations

from collections import deque
import fnmatch
from functools import lru_cache
from datetime import datetime
import functools
import json
import shutil
import os
import re
import zipfile
from pathlib import Path

try:
    from tools import tool_runtime as _tr
    from tools.build_cache import sha256_file
    from tools.tool_runtime import iter_repo_files as _rt_iter_repo_files, list_git_tracked_files, split_list_tokens
except ImportError:
    import tool_runtime as _tr
    from build_cache import sha256_file
    from tool_runtime import iter_repo_files as _rt_iter_repo_files, list_git_tracked_files, split_list_tokens

EXPORT_IGNORE_BEGIN = "# >>> AZUSTOCK release export-ignore >>>"
EXPORT_IGNORE_END = "# <<< AZUSTOCK release export-ignore <<<"
GITIGNORE_BEGIN = "# >>> AZUSTOCK managed gitignore >>>"
GITIGNORE_END = "# <<< AZUSTOCK managed gitignore <<<"

DEFAULT_SYSTEM_EXCLUDE_DIRS: frozenset[str] = frozenset({
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "node_modules",
})

DEFAULT_SYSTEM_EXCLUDE_FILES: frozenset[str] = frozenset({
    ".DS_Store",
    "Thumbs.db",
})

_EXPORT_IGNORE_LINE_RE = re.compile(r"^\s*(.+?)\s+export-ignore(?:\s*(?:#.*)?)?$")
_SAFE_TAG_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _split_raw_items(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    return split_list_tokens(raw, skip_comments=True)


def normalize_export_ignore_entries(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    """Normalize export-ignore path lines (stripping optional trailing 'export-ignore')."""
    out: list[str] = []
    seen: set[str] = set()
    for item in _split_raw_items(raw):
        m = _EXPORT_IGNORE_LINE_RE.match(item)
        path_pat = (m.group(1) if m else item).strip().replace("\\", "/")
        if not path_pat or path_pat in seen:
            continue
        seen.add(path_pat)
        out.append(path_pat)
    return out


def normalize_pattern_list(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    """Normalize newline- or comma-separated path/glob patterns to POSIX slashes."""
    out: list[str] = []
    seen: set[str] = set()
    for item in _split_raw_items(raw):
        pat = item.replace("\\", "/").strip()
        if pat.startswith("./"):
            pat = pat[2:]
        if pat and pat not in seen:
            seen.add(pat)
            out.append(pat)
    return out


def _parse_managed_block(
    text: str,
    begin_marker: str,
    end_marker: str,
    extract_fn,
) -> dict:
    """Parse manual and managed entries from a marker-delimited rule file."""
    src = str(text or "").replace("\r\n", "\n")
    has_begin = begin_marker in src
    has_end = end_marker in src
    managed = has_begin and has_end and src.index(begin_marker) < src.index(end_marker)
    managed_entries: list[str] = []
    manual_entries: list[str] = []
    all_entries: list[str] = []
    in_block = False
    for line in src.splitlines():
        stripped = line.strip()
        if stripped == begin_marker:
            in_block = True
            continue
        if stripped == end_marker:
            in_block = False
            continue
        if not stripped or stripped.startswith("#"):
            continue
        pat = extract_fn(line, stripped)
        if not pat:
            continue
        if pat not in all_entries:
            all_entries.append(pat)
        if in_block:
            if pat not in managed_entries:
                managed_entries.append(pat)
        else:
            if pat not in manual_entries:
                manual_entries.append(pat)
    return {
        "managed": managed,
        "entries": managed_entries if managed else all_entries,
        "all_entries": all_entries,
        "manual_entries": manual_entries,
    }


def _merge_managed_block(
    existing_text: str,
    clean_entries: list[str],
    begin_marker: str,
    end_marker: str,
    format_line_fn,
    extract_key_fn,
) -> str:
    """Merge a managed marker block into an existing rule file while preserving manual lines."""
    src = str(existing_text or "").replace("\r\n", "\n")
    block = (
        f"{begin_marker}\n" + "\n".join(format_line_fn(p) for p in clean_entries) + f"\n{end_marker}\n"
        if clean_entries
        else ""
    )
    pat = re.compile(
        rf"(?ms)^{re.escape(begin_marker)}\n.*?^{re.escape(end_marker)}[ \t]*\n?"
    )
    if pat.search(src):
        merged = pat.sub(block if block else "", src, count=1)
        merged = re.sub(r"\n{3,}", "\n\n", merged).strip("\n")
        return (merged + "\n") if merged else ""
    if not block:
        return src
    clean_set = set(clean_entries)
    kept_lines = [ln for ln in src.splitlines() if extract_key_fn(ln) not in clean_set]
    prefix = "\n".join(kept_lines).rstrip("\n")
    return f"{prefix}\n\n{block}" if prefix else block


def parse_gitattributes_export_ignore(text: str) -> dict:
    """Extract export-ignore entries from .gitattributes and detect managed marker block."""
    def _extract(line: str, _stripped: str) -> str:
        m = _EXPORT_IGNORE_LINE_RE.match(line)
        return m.group(1).strip() if m else ""

    return _parse_managed_block(text, EXPORT_IGNORE_BEGIN, EXPORT_IGNORE_END, _extract)


def merge_gitattributes_export_ignore(existing_text: str, entries: list[str]) -> str:
    """Merge managed export-ignore block into existing .gitattributes without losing other rules."""
    clean = normalize_export_ignore_entries(entries)

    def _key(line: str) -> str:
        m = _EXPORT_IGNORE_LINE_RE.match(line)
        return m.group(1).strip() if m else ""

    return _merge_managed_block(
        existing_text, clean, EXPORT_IGNORE_BEGIN, EXPORT_IGNORE_END,
        lambda pat: f"{pat} export-ignore", _key,
    )


def normalize_gitignore_entries(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    """Normalize .gitignore entries (strip whitespace, skip comments/blanks, preserve order)."""
    seen: set[str] = set()
    out: list[str] = []
    for item in _split_raw_items(raw):
        cleaned = item.strip()
        if not cleaned or cleaned.startswith("#"):
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def parse_gitignore_entries(text: str) -> dict:
    """Extract .gitignore entries and detect managed marker block."""
    return _parse_managed_block(text, GITIGNORE_BEGIN, GITIGNORE_END, lambda _ln, st: st)


def merge_gitignore_managed_block(existing_text: str, entries: list[str]) -> str:
    """Merge managed .gitignore block into existing .gitignore without losing hand-written rules."""
    clean = normalize_gitignore_entries(entries)
    return _merge_managed_block(
        existing_text, clean, GITIGNORE_BEGIN, GITIGNORE_END,
        lambda pat: pat, lambda ln: ln.strip(),
    )


_list_git_tracked_files = list_git_tracked_files


def _compile_rule_entries(rules: list[str], kind: str) -> list[tuple[str, str, bool, bool, re.Pattern]]:
    """Precompile gitignore/export-ignore rules using _git_pattern_to_regex for fast tree evaluation."""
    compiled: list[tuple[str, str, bool, bool, re.Pattern]] = []
    for raw_pat in rules:
        pat = str(raw_pat or "").strip()
        if not pat or pat.startswith("#"):
            continue
        negated = pat.startswith("!")
        eff = pat[1:].strip() if negated else pat
        if not eff:
            continue
        dir_only = eff.endswith("/")
        rx_str = _git_pattern_to_regex(eff)
        if not rx_str:
            continue
        compiled.append((pat, kind, negated, dir_only, _compile_cached_regex(rx_str)))
    return compiled


@functools.lru_cache(maxsize=512)
def _compile_cached_regex(rx_str: str) -> re.Pattern:
    return re.compile(rx_str)


def _match_compiled_rule(
    rel_posix: str, is_dir: bool, dir_only: bool, rx: re.Pattern
) -> str:
    """Return 'direct', 'inherited', or '' for a single precompiled pattern."""
    if is_dir:
        if rx.match(rel_posix) or rx.match(rel_posix + "/__probe__"):
            parts = rel_posix.split("/")
            for i in range(1, len(parts)):
                if rx.match("/".join(parts[:i]) + "/__probe__"):
                    return "inherited"
            return "direct"
        return ""
    if dir_only:
        return "inherited" if rx.match(rel_posix) else ""
    if rx.match(rel_posix):
        parts = rel_posix.split("/")
        for i in range(1, len(parts)):
            if rx.match("/".join(parts[:i]) + "/__probe__"):
                return "inherited"
        return "direct"
    return ""


def _resolve_rule_tree_inputs(
    root: Path,
    eff_mode: str,
    managed_rules: str | list[str] | tuple[str, ...] | None,
    include_paths: str | list[str] | tuple[str, ...] | None,
):
    """Resolve (managed, manual, inc_matcher) for preview_repo_rule_tree."""
    if eff_mode == "gitattributes":
        managed = normalize_export_ignore_entries(managed_rules)
        ga_p = root / ".gitattributes"
        parsed = parse_gitattributes_export_ignore(ga_p.read_text(encoding="utf-8", errors="ignore")) if ga_p.is_file() else {"manual_entries": []}
        managed_set = set(managed)
        return managed, [p for p in parsed.get("manual_entries", []) if p not in managed_set], None
    if eff_mode == "bundle":
        managed = normalize_pattern_list(managed_rules)
        inc_list = normalize_pattern_list(include_paths)
        return managed, [], (_build_include_matcher(inc_list) if inc_list else None)
    managed = normalize_gitignore_entries(managed_rules)
    gi_p = root / ".gitignore"
    parsed = parse_gitignore_entries(gi_p.read_text(encoding="utf-8", errors="ignore")) if gi_p.is_file() else {"manual_entries": []}
    managed_set = set(managed)
    return managed, [p for p in parsed.get("manual_entries", []) if p not in managed_set], None


def _scan_dir_entries(cur_dir: str, skip_dirs: set[str]) -> list[tuple]:
    """Scan and sort directory entries (dirs first, case-insensitive) while skipping excluded folders."""
    raw_entries: list[tuple] = []
    try:
        with os.scandir(cur_dir) as it:
            for de in it:
                try:
                    d_flag = de.is_dir(follow_symlinks=False)
                except OSError:
                    d_flag = False
                if d_flag and de.name in skip_dirs:
                    continue
                f_size = 0
                if not d_flag:
                    try:
                        f_size = de.stat(follow_symlinks=False).st_size
                    except OSError:
                        f_size = 0
                raw_entries.append((not d_flag, de.name.lower(), de.name, de.path, d_flag, f_size))
    except OSError:
        return []
    raw_entries.sort()
    return raw_entries


def preview_repo_rule_tree(
    repo_root: Path | str,
    *,
    mode: str = "gitignore",
    managed_rules: str | list[str] | tuple[str, ...] | None = None,
    manual_rules: list[str] | tuple[str, ...] | None = None,
    include_paths: str | list[str] | tuple[str, ...] | None = None,
    max_nodes: int = 3000,
) -> dict:
    """Build a VS Code-style repo tree annotated with .gitignore, .gitattributes, or .release_bundle.json rule hits."""
    root = Path(repo_root).expanduser().resolve()
    raw_mode = str(mode or "").strip().lower()
    eff_mode = raw_mode if raw_mode in ("gitignore", "gitattributes", "bundle") else "gitignore"
    skip_dirs = {".git", "node_modules", ".venv", "venv", ".gh-pages-temp"}
    if manual_rules is not None:
        managed = list(managed_rules or []) if isinstance(managed_rules, (list, tuple)) else normalize_pattern_list(managed_rules)
        manual = list(manual_rules)
        inc_list = normalize_pattern_list(include_paths) if eff_mode == "bundle" else []
        inc_matcher = _build_include_matcher(inc_list) if inc_list else None
    else:
        managed, manual, inc_matcher = _resolve_rule_tree_inputs(root, eff_mode, managed_rules, include_paths)

    compiled_rules = _compile_rule_entries(manual, "manual") + _compile_rule_entries(managed, "managed")
    has_negation = any(neg for _, _, neg, _, _ in compiled_rules)
    rev_rules = list(reversed(compiled_rules))
    tracked_files = _list_git_tracked_files(root) if eff_mode == "gitignore" else frozenset()
    node_count = 0
    truncated = False
    kept_files = ignored_files = tracked_ignored = kept_bytes = ignored_bytes = large_kept = 0
    tracked_ignored_paths: list[str] = []
    rule_hits: dict[str, int] = {}
    large_threshold = 5 * 1024 * 1024

    def _eval(rel_posix: str, is_dir: bool, parent_ev: dict | None) -> dict:
        if not has_negation and parent_ev is not None and parent_ev["ignored"] and parent_ev["rule"] != "outside include_paths":
            return {"ignored": True, "kind": parent_ev["kind"], "direct": False, "rule": parent_ev["rule"]}
        for pat, kind, negated, dir_only, rx in rev_rules:
            m = _match_compiled_rule(rel_posix, is_dir, dir_only, rx)
            if not m:
                continue
            if negated:
                return {"ignored": False, "kind": "", "direct": False, "rule": ""}
            is_direct = (m == "direct") and not (parent_ev is not None and parent_ev["ignored"] and parent_ev["rule"] == pat)
            return {"ignored": True, "kind": kind, "direct": is_direct, "rule": pat}
        if inc_matcher is not None and not is_dir and not inc_matcher(rel_posix):
            return {"ignored": True, "kind": "manual", "direct": False, "rule": "outside include_paths"}
        return {"ignored": False, "kind": "", "direct": False, "rule": ""}

    tree: list[dict] = []
    queue: deque[tuple[str, str, int, list[dict], dict | None]] = deque([(str(root), "", 0, tree, None)])
    while queue:
        cur_dir, rel_prefix, depth, target_list, parent_ev = queue.popleft()
        raw_entries = _scan_dir_entries(cur_dir, skip_dirs)
        for _, _, name, full_path, is_dir, f_size in raw_entries:
            if node_count >= max_nodes:
                truncated = True
                break
            rel = f"{rel_prefix}/{name}" if rel_prefix else name
            node_count += 1
            ev = _eval(rel, is_dir, parent_ev)
            is_tracked = (rel in tracked_files) if not is_dir else False
            if not is_dir:
                if ev["ignored"]:
                    ignored_files += 1
                    ignored_bytes += f_size
                    if ev["rule"]:
                        rule_hits[ev["rule"]] = rule_hits.get(ev["rule"], 0) + 1
                    if is_tracked:
                        tracked_ignored += 1
                        tracked_ignored_paths.append(rel)
                else:
                    kept_files += 1
                    kept_bytes += f_size
                    if f_size >= large_threshold:
                        large_kept += 1
            node: dict = {
                "name": name,
                "path": rel,
                "dir": is_dir,
                "size": f_size,
                "tracked": is_tracked,
                **ev,
            }
            if is_dir and depth < 4:
                children: list[dict] = []
                node["children"] = children
                queue.append((full_path, rel, depth + 1, children, ev))
            target_list.append(node)

    return {
        "ok": True,
        "mode": eff_mode,
        "tree": tree,
        "kept_count": kept_files,
        "ignored_count": ignored_files,
        "kept_bytes": kept_bytes,
        "ignored_bytes": ignored_bytes,
        "large_kept_count": large_kept,
        "rule_hits": rule_hits,
        "tracked_ignored_count": tracked_ignored,
        "tracked_ignored_paths": tracked_ignored_paths,
        "truncated": truncated,
        "manual_entries": manual,
        "managed_entries": managed,
    }


def normalize_bundle_config(raw: dict | None) -> dict:
    """Normalize a .release_bundle.json dictionary to canonical schema v1."""
    src = raw if isinstance(raw, dict) else {}
    zip_name = str(src.get("zip_name") or "{repo}-{tag}.zip").strip() or "{repo}-{tag}.zip"
    if not zip_name.lower().endswith(".zip"):
        zip_name += ".zip"
    return {
        "schema_version": 1,
        "zip_name": zip_name,
        "include_paths": normalize_pattern_list(src.get("include_paths")),
        "exclude_globs": normalize_pattern_list(src.get("exclude_globs")),
        "wrap_root_dir": bool(src.get("wrap_root_dir", True)),
        "version_json": bool(src.get("version_json", False)),
        "sha256": bool(src.get("sha256", False)),
    }


def render_bundle_config_json(config: dict) -> str:
    """Serialize normalized .release_bundle.json with stable indentation."""
    return json.dumps(normalize_bundle_config(config), ensure_ascii=False, indent=2) + "\n"


def _match_git_pattern(rel_posix: str, pattern: str) -> bool:
    """Match a POSIX relative file path against a gitattributes/bundle pattern."""
    raw = str(pattern or "").strip().replace("\\", "/")
    if not raw or raw.startswith("#"):
        return False
    anchored = raw.startswith("/")
    dir_only = raw.endswith("/")
    core = raw.strip("/")
    if not core:
        return False
    parts = rel_posix.split("/")
    has_slash = "/" in core

    if dir_only:
        if anchored or has_slash:
            return rel_posix == core or rel_posix.startswith(core + "/") or fnmatch.fnmatch(rel_posix, core + "/*")
        return any(fnmatch.fnmatch(seg, core) for seg in parts[:-1])

    if core.startswith("**/"):
        tail = core[3:]
        if _match_git_pattern(rel_posix, tail):
            return True
        for idx in range(1, len(parts)):
            if fnmatch.fnmatch("/".join(parts[idx:]), tail):
                return True
        return False

    if "/**/" in core:
        regex_s = re.escape(core).replace(r"/\*\*/", r"/(?:.+/)?").replace(r"\*\*", r".*").replace(r"\*", r"[^/]*").replace(r"\?", r".")
        return re.fullmatch(regex_s, rel_posix) is not None

    if core.endswith("/**"):
        base = core[:-3].rstrip("/")
        return rel_posix == base or rel_posix.startswith(base + "/")

    if anchored or has_slash:
        return fnmatch.fnmatch(rel_posix, core) or rel_posix.startswith(core + "/")

    return fnmatch.fnmatch(parts[-1], core) or any(fnmatch.fnmatch(seg, core) for seg in parts[:-1])


def _glob_to_rx(glob_pat: str, *, allow_slash: bool = True) -> str:
    """Convert a single fnmatch-style glob into a regex fragment."""
    out: list[str] = []
    star = ".*" if allow_slash else "[^/]*"
    qmark = "." if allow_slash else "[^/]"
    i, n = 0, len(glob_pat)
    while i < n:
        c = glob_pat[i]
        i += 1
        if c == "*":
            out.append(star)
        elif c == "?":
            out.append(qmark)
        elif c == "[":
            j = i
            if j < n and glob_pat[j] in ("!", "^"):
                j += 1
            if j < n and glob_pat[j] == "]":
                j += 1
            while j < n and glob_pat[j] != "]":
                j += 1
            if j >= n:
                out.append(r"\[")
            else:
                stuff = glob_pat[i:j].replace("\\", r"\\")
                if stuff.startswith("!"):
                    stuff = "^" + stuff[1:]
                elif stuff.startswith("^"):
                    stuff = "\\" + stuff
                prefix = "" if allow_slash else "(?!/)"
                out.append(f"{prefix}[{stuff}]")
                i = j + 1
        else:
            out.append(re.escape(c))
    return "".join(out)


def _git_pattern_to_regex(pattern: str) -> str | None:
    raw = str(pattern or "").strip().replace("\\", "/")
    if not raw or raw.startswith("#"):
        return None
    anchored = raw.startswith("/")
    dir_only = raw.endswith("/")
    core = raw.strip("/")
    if not core:
        return None
    has_slash = "/" in core
    if dir_only:
        if anchored or has_slash:
            base_esc = re.escape(core)
            glob_slash = _glob_to_rx(core + "/*", allow_slash=True)
            return rf"^(?:{base_esc}(?:/.*)?|{glob_slash})$"
        seg = _glob_to_rx(core, allow_slash=False)
        return rf"^(?:.*/)?{seg}/.*$"
    if core.startswith("**/"):
        tail = core[3:]
        sub = _git_pattern_to_regex(tail)
        tail_rx = _glob_to_rx(tail, allow_slash=True)
        return rf"(?:{sub}|^(?:.+/)?{tail_rx}$)" if sub else rf"^(?:.+/)?{tail_rx}$"
    if "/**/" in core:
        regex_s = re.escape(core).replace(r"/\*\*/", r"/(?:.+/)?").replace(r"\*\*", r".*").replace(r"\*", r"[^/]*").replace(r"\?", r".")
        return rf"^{regex_s}$"
    if core.endswith("/**"):
        base = re.escape(core[:-3].rstrip("/"))
        return rf"^{base}(?:/.*)?$"
    if anchored or has_slash:
        rx = _glob_to_rx(core, allow_slash=True)
        base_esc = re.escape(core)
        return rf"^(?:{rx}|{base_esc}/.*)$"
    seg = _glob_to_rx(core, allow_slash=False)
    return rf"^(?:.*/)?{seg}(?:/.*)?$"


@lru_cache(maxsize=64)
def _compile_git_patterns(patterns: tuple[str, ...]) -> re.Pattern[str] | None:
    parts = [rx for pat in patterns if (rx := _git_pattern_to_regex(pat))]
    if not parts:
        return None
    try:
        return re.compile("|".join(f"(?:{p})" for p in parts))
    except re.error:
        return None


def _build_include_matcher(includes: list[str]):
    if not includes:
        return lambda _rel: True
    exact_or_dir: list[str] = []
    glob_pats: list[str] = []
    for pat in includes:
        clean = pat.strip().replace("\\", "/")
        if clean.startswith("./"):
            clean = clean[2:]
        if not clean:
            continue
        if any(ch in clean for ch in ("*", "?", "[")):
            glob_pats.append(clean)
        else:
            exact_or_dir.append(clean)
    dir_prefixes = tuple(p.strip("/") + "/" for p in exact_or_dir if p.strip("/"))
    exact_set = frozenset(p.strip("/") for p in exact_or_dir if not p.endswith("/") and p.strip("/"))
    glob_match = _make_git_pattern_matcher(glob_pats)

    def _match(rel_posix: str) -> bool:
        return rel_posix in exact_set or rel_posix.startswith(dir_prefixes) or glob_match(rel_posix)

    return _match


def _make_git_pattern_matcher(patterns: list[str] | tuple[str, ...]):
    pats = tuple(patterns)
    if not pats:
        return lambda _rel: False
    rx = _compile_git_patterns(pats)
    if rx is not None:
        search = rx.search
        return lambda rel: search(rel) is not None
    return lambda rel: any(_match_git_pattern(rel, pat) for pat in pats)


def iter_repo_files(repo_root: Path, *, max_scan: int = 10000) -> tuple[list[str], bool]:
    """Walk repo_root yielding sorted relative POSIX paths (always skipping .git)."""
    root = Path(repo_root).resolve()
    limit = max(1, int(max_scan))
    paths = _rt_iter_repo_files(root, skip_dirs=frozenset({".git"}), max_files=limit + 1)
    truncated = len(paths) > limit
    files = [fp.relative_to(root).as_posix() for fp in paths[:limit] if fp.is_file()]
    return files, truncated


def _is_system_clutter(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    if any(seg in DEFAULT_SYSTEM_EXCLUDE_DIRS for seg in parts[:-1]):
        return True
    return parts[-1] in DEFAULT_SYSTEM_EXCLUDE_FILES


def collect_bundle_files(
    repo_root: Path,
    config: dict,
    *,
    max_scan: int = 10000,
    pre_scanned: tuple[list[str], bool] | None = None,
) -> tuple[list[str], list[str], bool]:
    """Partition repository files into (included, excluded, truncated) for a bundle config."""
    cfg = normalize_bundle_config(config)
    all_files, truncated = pre_scanned if pre_scanned is not None else iter_repo_files(repo_root, max_scan=max_scan)
    inc_match = _build_include_matcher(cfg["include_paths"])
    exc_match = _make_git_pattern_matcher(cfg["exclude_globs"])
    included: list[str] = []
    excluded: list[str] = []
    for rel in all_files:
        if _is_system_clutter(rel) or not inc_match(rel) or exc_match(rel):
            excluded.append(rel)
            continue
        included.append(rel)
    return included, excluded, truncated


def preview_release_export(
    repo_root: Path,
    *,
    export_ignore: str | list[str] | tuple[str, ...] | None = None,
    bundle_config: dict | None = None,
    sample_limit: int = 80,
) -> dict:
    """Simulate .gitattributes export-ignore and optional .release_bundle.json inclusion."""
    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Target directory does not exist: {root}")
    all_files, truncated = iter_repo_files(root)
    ei_rules = normalize_export_ignore_entries(export_ignore)
    ei_match = _make_git_pattern_matcher(ei_rules)
    ei_kept: list[str] = []
    ei_ignored: list[str] = []
    for rel in all_files:
        if ei_match(rel):
            ei_ignored.append(rel)
        else:
            ei_kept.append(rel)

    out: dict = {
        "ok": True,
        "repo_name": root.name,
        "total_scanned": len(all_files),
        "truncated": truncated,
        "gitattributes": {
            "rules_count": len(ei_rules),
            "included_count": len(ei_kept),
            "excluded_count": len(ei_ignored),
            "included_sample": ei_kept[:sample_limit],
            "excluded_sample": ei_ignored[:sample_limit],
        },
    }
    if bundle_config is not None:
        cfg = normalize_bundle_config(bundle_config)
        b_inc, b_exc, b_trunc = collect_bundle_files(root, cfg, pre_scanned=(all_files, truncated))
        out["truncated"] = truncated or b_trunc
        out["bundle"] = {
            "zip_name": resolve_bundle_zip_name(cfg["zip_name"], root.name, "v0.0.0"),
            "included_count": len(b_inc),
            "excluded_count": len(b_exc),
            "included_sample": b_inc[:sample_limit],
            "excluded_sample": b_exc[:sample_limit],
        }
    return out


def resolve_bundle_zip_name(template: str, repo_name: str, version_tag: str = "") -> str:
    """Resolve {repo}, {tag}, {date}, {date_compact}, and {year} placeholders safely."""
    safe_repo = _SAFE_TAG_RE.sub("-", str(repo_name or "release").strip()).strip(".-") or "release"
    safe_tag = _SAFE_TAG_RE.sub("-", str(version_tag or "dev").strip()).strip(".-") or "dev"
    now = datetime.now()
    raw = (
        str(template or "{repo}-{tag}.zip")
        .replace("{repo}", safe_repo)
        .replace("{tag}", safe_tag)
        .replace("{date}", now.strftime("%Y-%m-%d"))
        .replace("{date_compact}", now.strftime("%Y%m%d"))
        .replace("{year}", now.strftime("%Y"))
    )
    name = Path(raw).name.strip()
    if not name or name in (".", ".."):
        name = f"{safe_repo}-{safe_tag}.zip"
    if not name.lower().endswith(".zip"):
        name += ".zip"
    return name


def write_zip_bytes(
    zf: zipfile.ZipFile,
    arcname: str,
    data: bytes,
    *,
    mode: int = 0o644,
    src: Path | None = None,
) -> None:
    """Write raw bytes to a ZipFile with normalized POSIX file permissions."""
    zi = zipfile.ZipInfo.from_file(src, arcname) if src is not None else zipfile.ZipInfo(arcname)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = (0o100000 | mode) << 16
    zf.writestr(zi, data)


def write_sha256sums(file_paths: list[Path], out_path: Path) -> str:
    """Write standard '<sha256>  <filename>\\n' checksum manifest and return its text."""
    out = Path(out_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    seen: set[str] = set()
    for fp in sorted((Path(p).resolve() for p in file_paths), key=lambda p: p.name.lower()):
        if not fp.is_file() or fp == out or fp.name in seen:
            continue
        seen.add(fp.name)
        lines.append(f"{sha256_file(fp)}  {fp.name}")
    content = ("\n".join(lines) + "\n") if lines else ""
    out.write_text(content, encoding="utf-8", newline="\n")
    return content


def build_generic_release_bundle(
    repo_root: Path,
    config: dict,
    out_dir: Path,
    *,
    version_tag: str = "",
    out_zip: Path | None = None,
    sha256: bool | None = None,
) -> dict:
    """Build a release ZIP from a .release_bundle.json config (+ optional SHA256SUMS.txt)."""
    root = Path(repo_root).resolve()
    cfg = normalize_bundle_config(config)
    zip_name = resolve_bundle_zip_name(cfg["zip_name"], root.name, version_tag)
    zip_path = Path(out_zip).resolve() if out_zip is not None else (Path(out_dir).resolve() / zip_name)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    prefix = zip_path.stem if cfg["wrap_root_dir"] else ""

    def _arc(rel_posix: str) -> str:
        return f"{prefix}/{rel_posix}" if prefix else rel_posix

    included, _, _ = collect_bundle_files(root, cfg, max_scan=100000)
    bundled: list[str] = []
    raw_bytes = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel_posix in included:
            src = root / rel_posix
            if not src.is_file():
                continue
            try:
                raw_bytes += src.stat().st_size
            except OSError:
                pass
            arc = _arc(rel_posix)
            if rel_posix.endswith(".sh"):
                write_zip_bytes(zf, arc, src.read_bytes(), mode=0o755, src=src)
            else:
                zf.write(src, arc)
            bundled.append(rel_posix)
        clean_tag = str(version_tag or "").strip()
        if cfg["version_json"] and clean_tag and "version.json" not in bundled:
            vdata = (json.dumps({"version": clean_tag}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            raw_bytes += len(vdata)
            write_zip_bytes(zf, _arc("version.json"), vdata, mode=0o644)
            bundled.append("version.json")

    want_sha = cfg["sha256"] if sha256 is None else bool(sha256)
    sha_path_str = ""
    sha_text = ""
    if want_sha:
        sha_path = zip_path.parent / "SHA256SUMS.txt"
        targets = sorted(zip_path.parent.glob("*.zip")) if (sha256 == "all") else [zip_path]
        if zip_path not in targets:
            targets.append(zip_path)
        sha_text = write_sha256sums(targets, sha_path)
        sha_path_str = str(sha_path)

    zip_size = zip_path.stat().st_size
    ratio = round((1.0 - (zip_size / raw_bytes)) * 100.0, 1) if raw_bytes > 0 else 0.0
    return {
        "zip_path": str(zip_path),
        "zip_name": zip_path.name,
        "files": bundled,
        "size_bytes": zip_size,
        "raw_bytes": raw_bytes,
        "compression_saved_pct": ratio,
        "sha256_path": sha_path_str,
        "sha256_text": sha_text,
    }


RELEASE_BUNDLE_HTML = Path(__file__).resolve().parent / "release_bundle_studio.html"


def load_repo_bundle_config(repo_root: Path) -> tuple[dict, bool]:
    """Load .release_bundle.json from repo_root if present, returning (config, exists)."""
    cfg_path = Path(repo_root).resolve() / ".release_bundle.json"
    if not cfg_path.is_file():
        return normalize_bundle_config({}), False
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        return normalize_bundle_config(raw if isinstance(raw, dict) else {}), True
    except Exception:
        return normalize_bundle_config({}), False


def save_repo_bundle_config(repo_root: str | Path, config: dict) -> dict:
    """Persist normalized .release_bundle.json atomically in repo_root."""
    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Target directory does not exist: {root}"}
    cfg = normalize_bundle_config(config)
    cfg_path = root / ".release_bundle.json"
    _tr.atomic_write_text(cfg_path, render_bundle_config_json(cfg))
    return {"ok": True, "path": str(cfg_path), "config": cfg}


def detect_release_context(repo_root: str | Path, version_tag: str = "") -> dict:
    """Auto-detect suggested version tag, matching changelog notes, and Git dirty state."""
    root = Path(repo_root).expanduser().resolve()
    suggested_tag = ""
    is_git_repo = False
    branch = ""
    dirty_files = 0
    local_tags: list[str] = []
    local_branches: list[str] = []

    if (root / ".git").exists():
        is_git_repo = True
        rc_t, out_t, _ = _tr.run_git(root, ["tag", "--sort=-creatordate"], timeout=8)
        if rc_t == 0 and out_t.strip():
            local_tags = [ln.strip() for ln in out_t.splitlines() if ln.strip()]
            suggested_tag = local_tags[0]
        rc_b, out_b, _ = _tr.run_git(root, ["branch", "--format=%(refname:short)"], timeout=8)
        if rc_b == 0 and out_b.strip():
            local_branches = [ln.strip() for ln in out_b.splitlines() if ln.strip()]
        rc_s, out_s, _ = _tr.run_git(root, ["status", "--porcelain", "-b", "-uall"], timeout=8)
        if rc_s == 0:
            lines = out_s.splitlines()
            if lines and lines[0].startswith("## "):
                head_txt = lines[0][3:].strip()
                branch = head_txt.split("...", 1)[0].split(" ", 1)[0].strip()
            dirty_files = sum(1 for ln in lines[1:] if ln.strip())

    if not suggested_tag:
        try:
            base_ver, _ = _tr.detect_base_version(root)
            if base_ver:
                suggested_tag = str(base_ver).strip()
        except (OSError, ValueError, RuntimeError):
            suggested_tag = "" 
    if not suggested_tag:
        suggested_tag = "v1.0.0"

    eff_tag = str(version_tag or "").strip() or suggested_tag
    notes = ""
    notes_source = ""
    for logs_name in ("logs", "log"):
        logs_dir = root / logs_name
        if not logs_dir.is_dir():
            continue
        norm_tag = eff_tag.lstrip("vV")
        cands = sorted(logs_dir.rglob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        matched = None
        for p in cands:
            stem = p.stem
            if stem == eff_tag or stem.lstrip("vV") == norm_tag or eff_tag in stem:
                matched = p
                break
        if matched is None and cands:
            for p in cands:
                if "template" not in p.stem.lower() and not p.name.startswith("."):
                    matched = p
                    break
        if matched is not None:
            try:
                notes = matched.read_text(encoding="utf-8", errors="ignore").strip()
                notes_source = matched.relative_to(root).as_posix()
            except OSError:
                pass
            break

    return {
        "suggested_tag": suggested_tag,
        "is_git_repo": is_git_repo,
        "branch": branch,
        "dirty_files": dirty_files,
        "tag_local_exists": eff_tag in set(local_tags),
        "local_tags": local_tags[:60],
        "local_branches": local_branches[:40],
        "suggested_notes": notes,
        "notes_source": notes_source,
    }


def preflight_release_bundle(
    repo_root: str | Path,
    *,
    config: dict | None = None,
    version_tag: str = "",
) -> dict:
    """Run pre-release checks: repo_guard scan, Git dirty/tag check, and bundle preview."""
    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Target directory does not exist: {root}"}
    prev = preview_release_bundle(root, config=config, version_tag=version_tag)
    if not prev.get("ok"):
        return prev
    ctx = detect_release_context(root, version_tag=version_tag or prev.get("suggested_tag") or "")
    guard_errors = 0
    guard_warnings = 0
    guard_findings: list[dict] = []
    try:
        try:
            from tools import repo_guard as _rg
        except ImportError:
            import repo_guard as _rg
        rep = _rg.scan_repository(root)
        findings = rep.get("findings") or []
        for f in findings:
            sev = str(f.get("severity") or "").lower()
            if sev == "error":
                guard_errors += 1
            elif sev == "warn" or sev == "warning":
                guard_warnings += 1
        guard_findings = [
            {
                "severity": f.get("severity", ""),
                "rule": f.get("rule", ""),
                "path": f.get("path", ""),
                "message": f.get("message", ""),
            }
            for f in findings[:30]
        ]
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        guard_findings.append(
            {"severity": "warn", "rule": "GUARD_UNAVAILABLE", "path": "", "message": str(exc)}
        )
        guard_warnings += 1
    text_audit = {"errors": 0, "warnings": 0, "scanned": 0}
    try:
        try:
            from tools import text_inspector as _ti
        except ImportError:
            import text_inspector as _ti
        ti_rep = _ti.scan_directory(root)
        ti_sum = ti_rep.get("summary") or {}
        text_audit = {
            "errors": int(ti_sum.get("errors") or 0),
            "warnings": int(ti_sum.get("warnings") or 0),
            "scanned": int(ti_sum.get("files_scanned") or 0),
        }
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        text_audit["error"] = str(exc)
    svg_audit = {"available": False, "missing": 0, "inline": 0, "unused": 0}
    if (root / "tools" / "svgs.json").is_file():
        try:
            try:
                from tools import svg_auditor as _sa
            except ImportError:
                import svg_auditor as _sa
            sa_rep = _sa.audit_repository(root)
            svg_audit = {
                "available": True,
                "missing": len(sa_rep.get("missing_refs") or []),
                "inline": len(sa_rep.get("inline_svgs") or []),
                "unused": len(sa_rep.get("unused_keys") or []),
            }
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            svg_audit["error"] = str(exc)
    return {
        "ok": True,
        "target_dir": str(root),
        "context": ctx,
        "guard": {
            "errors": guard_errors,
            "warnings": guard_warnings,
            "findings": guard_findings,
        },
        "text_audit": text_audit,
        "svg_audit": svg_audit,
        "preview": prev,
    }


def preview_release_bundle(
    repo_root: str | Path,
    *,
    config: dict | None = None,
    version_tag: str = "",
    sample_limit: int = 200,
) -> dict:
    """Preview included/excluded files, folder size breakdown, and resolved zip name."""
    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Target directory does not exist: {root}"}
    disk_cfg, cfg_exists = load_repo_bundle_config(root)
    cfg = normalize_bundle_config(config) if isinstance(config, dict) else disk_cfg
    included, excluded, truncated = collect_bundle_files(root, cfg, max_scan=50000)

    total_bytes = 0
    folder_stats: dict[str, list[int]] = {}
    sized_files: list[tuple[int, str]] = []
    for rel in included:
        fp = root / rel
        try:
            sz = fp.stat().st_size if fp.is_file() else 0
        except OSError:
            sz = 0
        total_bytes += sz
        top = rel.split("/", 1)[0] if "/" in rel else "(root)"
        bucket = folder_stats.setdefault(top, [0, 0])
        bucket[0] += 1
        bucket[1] += sz
        sized_files.append((sz, rel))

    folder_breakdown = [
        {"folder": k, "files": v[0], "bytes": v[1]}
        for k, v in sorted(folder_stats.items(), key=lambda kv: (-kv[1][1], kv[0]))
    ]
    sized_files.sort(key=lambda t: (-t[0], t[1]))
    largest = [{"path": p, "bytes": sz} for sz, p in sized_files[:15]]
    ctx = detect_release_context(root, version_tag=version_tag)
    eff_tag = str(version_tag or "").strip() or ctx["suggested_tag"]
    zip_name = resolve_bundle_zip_name(cfg["zip_name"], root.name, eff_tag or "v0.0.0")
    return {
        "ok": True,
        "target_dir": str(root),
        "repo_name": root.name,
        "suggested_tag": ctx["suggested_tag"],
        "context": ctx,
        "config": cfg,
        "config_exists": cfg_exists,
        "zip_name": zip_name,
        "included_count": len(included),
        "excluded_count": len(excluded),
        "total_bytes": total_bytes,
        "truncated": truncated,
        "folder_breakdown": folder_breakdown[:40],
        "largest_files": largest,
        "included_sample": included[:sample_limit],
        "excluded_sample": excluded[:sample_limit],
    }


def _rel_or_str(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _select_baseline_zip(
    root: Path,
    cfg: dict,
    available: list[Path],
    *,
    version_tag: str,
    compare_zip: str,
) -> tuple[Path | None, str | None]:
    if compare_zip:
        cand = Path(compare_zip).expanduser()
        cand = (cand if cand.is_absolute() else (root / cand)).resolve()
        try:
            cand.relative_to(root)
        except ValueError:
            return None, "Baseline ZIP path escapes repository root"
        if not cand.is_file():
            return None, f"Baseline ZIP not found: {compare_zip}"
        return cand, None
    if not available:
        return None, None
    ctx = detect_release_context(root, version_tag=version_tag)
    eff_tag = str(version_tag or "").strip() or ctx["suggested_tag"]
    cur_name = resolve_bundle_zip_name(cfg["zip_name"], root.name, eff_tag or "v0.0.0")
    others = [p for p in available if p.name != cur_name]
    return (others[0] if others else available[0]), None


def _read_zip_size_map(base_path: Path) -> dict[str, int]:
    prev_map: dict[str, int] = {}
    with zipfile.ZipFile(base_path, "r") as zf:
        infos = [zi for zi in zf.infolist() if not zi.is_dir()]
        names = [zi.filename for zi in infos]
        strip_prefix = ""
        if names and all("/" in n for n in names):
            first = names[0].split("/", 1)[0]
            if all(n.startswith(first + "/") for n in names):
                strip_prefix = first + "/"
        for zi in infos:
            rel = zi.filename[len(strip_prefix):] if strip_prefix else zi.filename
            prev_map[rel] = zi.file_size
    return prev_map


def _compute_bundle_size_diff(
    cur_map: dict[str, int],
    prev_map: dict[str, int],
) -> tuple[list[dict], list[dict], list[dict]]:
    added = sorted(
        [{"path": p, "bytes": cur_map[p]} for p in (cur_map.keys() - prev_map.keys())],
        key=lambda x: (-x["bytes"], x["path"]),
    )
    removed = sorted(
        [{"path": p, "bytes": prev_map[p]} for p in (prev_map.keys() - cur_map.keys())],
        key=lambda x: (-x["bytes"], x["path"]),
    )
    changed = sorted(
        [
            {"path": p, "prev_bytes": prev_map[p], "cur_bytes": cur_map[p], "delta": cur_map[p] - prev_map[p]}
            for p in (cur_map.keys() & prev_map.keys())
            if cur_map[p] != prev_map[p]
        ],
        key=lambda x: (-abs(x["delta"]), x["path"]),
    )
    return added, removed, changed


def diff_release_bundle(
    repo_root: str | Path,
    *,
    config: dict | None = None,
    version_tag: str = "",
    compare_zip: str = "",
) -> dict:
    """Compare current bundle file list/sizes against a previous release ZIP."""
    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Target directory does not exist: {root}"}
    disk_cfg, _ = load_repo_bundle_config(root)
    cfg = normalize_bundle_config(config) if isinstance(config, dict) else disk_cfg
    out_dir = _resolve_safe_out_dir(root, cfg.get("output_dir") or "dist")
    available = (
        sorted([p for p in out_dir.glob("*.zip") if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True)
        if out_dir.is_dir()
        else []
    )
    avail_rels = [_rel_or_str(p, root) for p in available[:30]]
    base_path, err = _select_baseline_zip(root, cfg, available, version_tag=version_tag, compare_zip=compare_zip)
    if err:
        return {"ok": False, "error": err}

    included, _, _ = collect_bundle_files(root, cfg, max_scan=50000)
    skip_zips = set(avail_rels)
    cur_map: dict[str, int] = {}
    for rel in included:
        if rel in skip_zips:
            continue
        fp = root / rel
        try:
            cur_map[rel] = fp.stat().st_size if fp.is_file() else 0
        except OSError:
            cur_map[rel] = 0
    cur_total = sum(cur_map.values())

    if base_path is None:
        return {
            "ok": True,
            "has_baseline": False,
            "baseline_zip": "",
            "available_zips": avail_rels,
            "added": [],
            "removed": [],
            "changed": [],
            "added_count": 0,
            "removed_count": 0,
            "changed_count": 0,
            "prev_total_bytes": 0,
            "cur_total_bytes": cur_total,
            "total_delta_bytes": 0,
        }

    try:
        prev_map = _read_zip_size_map(base_path)
    except (OSError, zipfile.BadZipFile) as exc:
        return {"ok": False, "error": f"Failed to read baseline ZIP: {exc}"}

    added, removed, changed = _compute_bundle_size_diff(cur_map, prev_map)
    prev_total = sum(prev_map.values())
    return {
        "ok": True,
        "has_baseline": True,
        "baseline_zip": _rel_or_str(base_path, root),
        "available_zips": avail_rels,
        "added": added[:100],
        "removed": removed[:100],
        "changed": changed[:100],
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "prev_total_bytes": prev_total,
        "cur_total_bytes": cur_total,
        "total_delta_bytes": cur_total - prev_total,
    }


def _resolve_safe_out_dir(root: Path, raw_out: str) -> Path:
    text = str(raw_out or "dist").strip() or "dist"
    cand = Path(text).expanduser()
    return (cand if cand.is_absolute() else (root / cand)).resolve()


def _normalize_archive_filename(fmt_s: str, output_name: str) -> str:
    ext = ".zip" if fmt_s == "zip" else ".tar.gz"
    default_name = f"test-release{ext}"
    out_name = re.sub(r"[^A-Za-z0-9._-]+", "-", str(output_name or default_name).strip()).strip("-") or default_name
    if not out_name.lower().endswith(ext):
        out_name += ext
    return out_name


def _inspect_archive_entries(work_path: Path, fmt_s: str) -> tuple[list[dict], int]:
    import tarfile

    files: list[dict] = []
    uncompressed = 0
    if fmt_s == "zip":
        with zipfile.ZipFile(work_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                size = int(info.file_size)
                files.append({
                    "path": info.filename.replace("\\", "/"),
                    "bytes": size,
                    "compressed_bytes": int(info.compress_size),
                })
                uncompressed += size
    else:
        with tarfile.open(work_path, mode="r:gz") as tf:
            for mem in tf:
                if not mem.isfile():
                    continue
                size = int(mem.size)
                files.append({
                    "path": mem.name.replace("\\", "/"),
                    "bytes": size,
                    "compressed_bytes": 0,
                })
                uncompressed += size
    files.sort(key=lambda x: x["path"])
    return files, uncompressed


def _list_archive_excluded_tracked(root: Path, ref_s: str, included_set: set[str]) -> list[str]:
    rc_ls, out_ls, _ = _tr.run_git(root, ["ls-tree", "-r", "--name-only", ref_s], timeout=20)
    if rc_ls != 0:
        return []
    excluded = [
        rel
        for ln in (out_ls or "").splitlines()
        if (rel := ln.strip().replace("\\", "/")) and rel not in included_set
    ]
    excluded.sort()
    return excluded


def preview_git_archive(
    target_dir: str | Path,
    *,
    ref: str = "HEAD",
    fmt: str = "zip",
    write_output: bool = False,
    out_dir: str = "dist",
    output_name: str = "",
) -> dict:
    """Run real `git archive` (respecting .gitattributes export-ignore) to preview or export release archive contents."""
    import subprocess
    import tarfile
    import tempfile

    root, err = _tr.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    ref_s = str(ref or "HEAD").strip() or "HEAD"
    if ref_s.startswith("-") or any(c.isspace() or c == "\x00" for c in ref_s):
        return {"ok": False, "error": f"Invalid git ref: {ref_s}"}
    fmt_s = str(fmt or "zip").strip().lower()
    if fmt_s not in ("zip", "tar.gz"):
        return {"ok": False, "error": f"Unsupported archive format: {fmt_s}"}

    out_name = _normalize_archive_filename(fmt_s, output_name)
    output_rel_path = ""
    tmp_dir_ctx = None
    if write_output:
        safe_out = _resolve_safe_out_dir(root, out_dir or "dist")
        safe_out.mkdir(parents=True, exist_ok=True)
        work_path = (safe_out / out_name).resolve()
        work_path.relative_to(root)
        output_rel_path = work_path.relative_to(root).as_posix()
    else:
        tmp_dir_ctx = tempfile.TemporaryDirectory(prefix="azu_archive_")
        work_path = Path(tmp_dir_ctx.name) / out_name

    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    cmd = ["git", "-c", "core.quotepath=false", "archive", f"--format={fmt_s}", f"--output={work_path}", ref_s]
    try:
        try:
            proc = subprocess.run(cmd, cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60, env=env)
        except (OSError, subprocess.SubprocessError) as exc:
            if write_output:
                work_path.unlink(missing_ok=True)
            return {"ok": False, "error": f"git archive failed: {exc}"}
        if proc.returncode != 0:
            if write_output:
                work_path.unlink(missing_ok=True)
            err_msg = (proc.stderr or b"").decode("utf-8", errors="replace").strip() or "git archive failed."
            return {"ok": False, "error": err_msg}

        archive_bytes = work_path.stat().st_size if work_path.is_file() else 0
        try:
            files, uncompressed = _inspect_archive_entries(work_path, fmt_s)
        except (zipfile.BadZipFile, tarfile.TarError, OSError) as exc:
            if write_output:
                work_path.unlink(missing_ok=True)
            return {"ok": False, "error": f"Failed to inspect archive: {exc}"}
    finally:
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()

    excluded_tracked = _list_archive_excluded_tracked(root, ref_s, {f["path"] for f in files})
    return {
        "ok": True,
        "ref": ref_s,
        "format": fmt_s,
        "command": f"git archive --format={fmt_s} --output={out_name} {ref_s}",
        "total_files": len(files),
        "archive_bytes": archive_bytes,
        "uncompressed_bytes": uncompressed,
        "excluded_count": len(excluded_tracked),
        "files_sample": files[:2000],
        "files_truncated": len(files) > 2000,
        "excluded_sample": excluded_tracked[:500],
        "excluded_truncated": len(excluded_tracked) > 500,
        "output_rel_path": output_rel_path,
        "output_name": out_name,
    }


def _rb_post_build(target: str, body: dict) -> dict:
    root = Path(target).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Target directory does not exist: {root}"}
    cfg = body.get("config") if isinstance(body.get("config"), dict) else load_repo_bundle_config(root)[0]
    out_dir = _resolve_safe_out_dir(root, str(body.get("out_dir") or "dist"))
    sha_mode = "all" if body.get("merge_sha256") else None
    res = build_generic_release_bundle(root, cfg, out_dir, version_tag=str(body.get("version_tag") or ""), sha256=sha_mode)
    res["ok"] = True
    return res


def _rb_post_open_dir(target: str, body: dict) -> dict:
    root = Path(target).expanduser().resolve()
    out_dir = _resolve_safe_out_dir(root, str(body.get("out_dir") or "dist"))
    if not out_dir.is_dir():
        return {"ok": False, "error": f"Output directory does not exist: {out_dir}"}
    try:
        import subprocess, sys
        if sys.platform == "win32":
            os.startfile(str(out_dir))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(out_dir)])
        else:
            subprocess.Popen(["xdg-open", str(out_dir)])
    except Exception as exc:
        return {"ok": False, "error": f"Failed to open folder: {exc}"}
    return {"ok": True, "opened": True, "path": str(out_dir)}


def _rb_post_draft_release(target: str, body: dict) -> dict:
    try:
        from tools import git_workbench as _gw
    except ImportError:
        import git_workbench as _gw
    return _gw.gh_create_draft_release(
        target,
        str(body.get("tag") or ""),
        title=str(body.get("title") or ""),
        notes=str(body.get("notes") or ""),
        files=body.get("files") if isinstance(body.get("files"), list) else [],
        prerelease=bool(body.get("prerelease", False)),
    )


def handle_release_bundle_post(
    handler,
    req_path: str,
    body: dict,
    *,
    default_root: Path,
) -> bool:
    """Handle /api/release-bundle/* POST requests for standalone or Hub mounting."""
    if not req_path.startswith("/api/release-bundle/"):
        return False
    target = str(body.get("target_dir") or default_root).strip() or str(default_root)
    opt_cfg = body.get("config") if isinstance(body.get("config"), dict) else None
    routes = {
        "/api/release-bundle/preview": lambda: preview_release_bundle(target, config=opt_cfg, version_tag=str(body.get("version_tag") or "")),
        "/api/release-bundle/save-config": lambda: save_repo_bundle_config(target, opt_cfg or {}),
        "/api/release-bundle/build": lambda: _rb_post_build(target, body),
        "/api/release-bundle/git-archive-preview": lambda: preview_git_archive(
            target,
            ref=str(body.get("ref") or "HEAD"),
            fmt=str(body.get("format") or "zip"),
            write_output=bool(body.get("write_output", False)),
            out_dir=str(body.get("out_dir") or "dist"),
            output_name=str(body.get("output_name") or ""),
        ),
        "/api/release-bundle/diff": lambda: diff_release_bundle(
            target, config=opt_cfg, version_tag=str(body.get("version_tag") or ""), compare_zip=str(body.get("compare_zip") or ""),
        ),
        "/api/release-bundle/preflight": lambda: preflight_release_bundle(target, config=opt_cfg, version_tag=str(body.get("version_tag") or "")),
        "/api/release-bundle/open-dir": lambda: _rb_post_open_dir(target, body),
        "/api/release-bundle/draft-release": lambda: _rb_post_draft_release(target, body),
    }
    fn = routes.get(req_path)
    if fn is None:
        return False
    res = fn()
    _tr.send_json(handler, res, status=200 if res.get("ok") else 400)
    return True


def handle_release_bundle_get(handler, req_path: str, qs: dict, *, default_root: Path) -> bool:
    """Handle /api/release-bundle/download GET for built ZIP or SHA256SUMS.txt files."""
    if req_path != "/api/release-bundle/download":
        return False
    raw_target = (qs.get("target_dir") or [str(default_root)])[0]
    raw_file = (qs.get("file") or [""])[0]
    if not raw_file:
        _tr.send_json(handler, {"ok": False, "error": "Missing file parameter"}, status=400)
        return True
    root = Path(str(raw_target or default_root)).expanduser().resolve()
    raw_p = Path(str(raw_file)).expanduser()
    cand = raw_p.resolve() if raw_p.is_absolute() else (root / raw_p).resolve()
    name_l = cand.name.lower()
    is_allowed = name_l.endswith(".zip") or name_l.endswith(".txt") or name_l.endswith(".tar.gz")
    if not is_allowed or not cand.is_file():
        _tr.send_json(handler, {"ok": False, "error": "Requested archive file not found"}, status=404)
        return True
    try:
        cand.relative_to(root)
    except ValueError:
        _tr.send_json(handler, {"ok": False, "error": "File is outside target repository"}, status=403)
        return True
    file_size = cand.stat().st_size
    if name_l.endswith(".zip"):
        ctype = "application/zip"
    elif name_l.endswith(".tar.gz"):
        ctype = "application/gzip"
    else:
        ctype = "text/plain; charset=utf-8"
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Disposition", f'attachment; filename="{cand.name}"')
    handler.send_header("Content-Length", str(file_size))
    handler.end_headers()
    with cand.open("rb") as fh:
        shutil.copyfileobj(fh, handler.wfile, 65536)
    return True


def create_handler(default_root: Path):
    def _on_post(h, p, b):
        if handle_release_bundle_post(h, p, b, default_root=default_root):
            return True
        if p in ("/api/git-wb/tag-create", "/api/git-wb/tag-push"):
            try:
                from tools import git_workbench as _gw
            except ImportError:
                import git_workbench as _gw
            return _gw.handle_git_workbench_post(h, p, b, default_root=default_root)
        return False

    return _tr.make_tool_handler(
        RELEASE_BUNDLE_HTML,
        root_dir=Path(__file__).resolve().parent.parent,
        title="Release Bundle Studio",
        extra_html_paths=("/release-bundle",),
        on_get=lambda p, _qs: (200, {"ok": True, "root": str(default_root)}) if p == "/api/release-bundle/default-root" else None,
        on_get_direct=lambda h, p, qs: handle_release_bundle_get(h, p, qs, default_root=default_root),
        on_post_direct=_on_post,
    )


def main(argv: list[str] | None = None) -> int:
    return _tr.run_audit_tool_cli(
        argv,
        description="Release Bundle Studio & ZIP packager.",
        label="Release Bundle Studio",
        scan_fn=preview_release_bundle,
        format_summary=lambda rep: (
            f"Release Bundle ({rep.get('zip_name') or '-'}): "
            f"included={rep.get('included_count', 0)} "
            f"excluded={rep.get('excluded_count', 0)} "
            f"bytes={rep.get('total_bytes', 0)}"
        ),
        has_failure=lambda rep: not rep.get("ok"),
        create_handler_fn=create_handler,
        check_help="Preview release bundle inclusion and exit non-zero on error",
    )


if __name__ == "__main__":
    raise SystemExit(main())
