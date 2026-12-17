"""Shared .gitattributes export-ignore and .release_bundle.json helpers."""
from __future__ import annotations

from collections import deque
import fnmatch
from functools import lru_cache
from datetime import datetime
import json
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


def render_gitattributes_export_block(entries: list[str]) -> str:
    """Render the managed export-ignore marker block for .gitattributes."""
    clean = normalize_export_ignore_entries(entries)
    if not clean:
        return ""
    body = "\n".join(f"{pat} export-ignore" for pat in clean)
    return f"{EXPORT_IGNORE_BEGIN}\n{body}\n{EXPORT_IGNORE_END}\n"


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


def render_gitignore_managed_block(entries: list[str]) -> str:
    """Render the managed marker block for .gitignore."""
    clean = normalize_gitignore_entries(entries)
    if not clean:
        return ""
    return f"{GITIGNORE_BEGIN}\n" + "\n".join(clean) + f"\n{GITIGNORE_END}\n"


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
        compiled.append((pat, kind, negated, dir_only, re.compile(rx_str)))
    return compiled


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
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel_posix in included:
            src = root / rel_posix
            if not src.is_file():
                continue
            arc = _arc(rel_posix)
            if rel_posix.endswith(".sh"):
                write_zip_bytes(zf, arc, src.read_bytes(), mode=0o755, src=src)
            else:
                zf.write(src, arc)
            bundled.append(rel_posix)
        clean_tag = str(version_tag or "").strip()
        if cfg["version_json"] and clean_tag and "version.json" not in bundled:
            vdata = (json.dumps({"version": clean_tag}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            write_zip_bytes(zf, _arc("version.json"), vdata, mode=0o644)
            bundled.append("version.json")

    want_sha = cfg["sha256"] if sha256 is None else bool(sha256)
    sha_path_str = ""
    if want_sha:
        sha_path = zip_path.parent / "SHA256SUMS.txt"
        targets = sorted(zip_path.parent.glob("*.zip")) if (sha256 == "all") else [zip_path]
        if zip_path not in targets:
            targets.append(zip_path)
        write_sha256sums(targets, sha_path)
        sha_path_str = str(sha_path)

    return {
        "zip_path": str(zip_path),
        "zip_name": zip_path.name,
        "files": bundled,
        "size_bytes": zip_path.stat().st_size,
        "sha256_path": sha_path_str,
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
    zip_name = resolve_bundle_zip_name(cfg["zip_name"], root.name, version_tag or "v0.0.0")
    return {
        "ok": True,
        "target_dir": str(root),
        "repo_name": root.name,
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


def _resolve_safe_out_dir(root: Path, raw_out: str) -> Path:
    text = str(raw_out or "dist").strip() or "dist"
    cand = Path(text).expanduser()
    return (cand if cand.is_absolute() else (root / cand)).resolve()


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
    if req_path == "/api/release-bundle/preview":
        cfg = body.get("config") if isinstance(body.get("config"), dict) else None
        res = preview_release_bundle(
            target, config=cfg, version_tag=str(body.get("version_tag") or ""),
        )
        _tr.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/release-bundle/save-config":
        cfg = body.get("config") if isinstance(body.get("config"), dict) else {}
        res = save_repo_bundle_config(target, cfg)
        _tr.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    if req_path == "/api/release-bundle/build":
        root = Path(target).expanduser().resolve()
        if not root.is_dir():
            _tr.send_json(handler, {"ok": False, "error": f"Target directory does not exist: {root}"}, status=400)
            return True
        cfg = body.get("config") if isinstance(body.get("config"), dict) else load_repo_bundle_config(root)[0]
        out_dir = _resolve_safe_out_dir(root, str(body.get("out_dir") or "dist"))
        sha_mode = "all" if body.get("merge_sha256") else None
        res = build_generic_release_bundle(
            root, cfg, out_dir, version_tag=str(body.get("version_tag") or ""), sha256=sha_mode,
        )
        res["ok"] = True
        _tr.send_json(handler, res)
        return True
    if req_path == "/api/release-bundle/draft-release":
        try:
            from tools import git_workbench as _gw
        except ImportError:
            import git_workbench as _gw
        res = _gw.gh_create_draft_release(
            target,
            str(body.get("tag") or ""),
            title=str(body.get("title") or ""),
            notes=str(body.get("notes") or ""),
            files=body.get("files") if isinstance(body.get("files"), list) else [],
        )
        _tr.send_json(handler, res, status=200 if res.get("ok") else 400)
        return True
    return False


def create_handler(default_root: Path):
    return _tr.make_tool_handler(
        default_root=default_root,
        html_path=RELEASE_BUNDLE_HTML,
        default_root_path="/api/release-bundle/default-root",
        extra_html_paths=("/release-bundle",),
        on_post_direct=lambda h, p, b: handle_release_bundle_post(h, p, b, default_root=default_root),
    )


def main(argv: list[str] | None = None) -> int:
    return _tr.run_audit_tool_cli(
        argv,
        description="Release Bundle Studio & ZIP packager.",
        label="Release Bundle Studio",
        default_root=Path(__file__).resolve().parent.parent,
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
