"""Audit svgs.json for unused keys, missing icon references, and lingering inline <svg> tags."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.tool_runtime import DEFAULT_AUDIT_SKIP_DIRS, is_test_rel_path, iter_repo_files, matches_any_glob  # noqa: E402

DEFAULT_SVG_CANDIDATES: tuple[str, ...] = (
    "tools/svgs.json",
    "tools/config/svgs.json",
    "svgs.json",
)

SCAN_EXTS: frozenset[str] = frozenset({
    ".html", ".htm", ".js", ".cjs", ".mjs", ".ts", ".jsx", ".tsx", ".py", ".css",
})

MARKDOWN_EXTS: frozenset[str] = frozenset({
    ".md", ".markdown",
})

INLINE_SVG_EXTS: frozenset[str] = frozenset({
    ".html", ".htm", ".js", ".cjs", ".mjs", ".ts", ".jsx", ".tsx", ".py",
})

INLINE_IGNORE_MARKER = "svg-audit: ignore"

# Explicit icon-key lookup patterns (used to detect broken/missing keys)
_EXPLICIT_REF_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"""data-svg=["']([A-Za-z0-9_-]+)["']"""),
    re.compile(r"""\b(?:azuSvg|getSvg|svgIcon)\s*\(\s*["']([A-Za-z0-9_-]+)["']"""),
    re.compile(r"""\b(?:GLOBAL_SVGS|AZU_SVGS)\s*\.\s*([A-Za-z0-9_]+)"""),
    re.compile(r"""\b(?:GLOBAL_SVGS|AZU_SVGS)\s*\[\s*["']([A-Za-z0-9_-]+)["']\s*\]"""),
)

# Markdown inline SVG syntax: :svg[name]:, :svg[name|color]:, :svg[name|color|size]:
MD_INLINE_SVG_RE = re.compile(r":svg\[([A-Za-z0-9_-]+)(?:\|[^|\]]*)?(?:\|[^|\]]*)?\]:")
_MD_FENCED_CODE_RE = re.compile(r"(^|\n)([`~]{3,})[^\n]*\n[\s\S]*?\n\2[ \t]*(?=\n|$)")
_MD_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")

_INLINE_SVG_TAG_RE = re.compile(r"<\s*svg(?:\s+[^>]*>|[^>]*>.*?</\s*svg\s*>)", re.IGNORECASE)
_DATA_URI_SVG_RE = re.compile(r"data:image/svg\+xml", re.IGNORECASE)
_IDENT_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]+")


def extract_markdown_svg_keys(text: str) -> set[str]:
    """Extract :svg[key...]: references from Markdown prose (excluding code fences/inline code)."""
    if ":svg[" not in text:
        return set()
    cleaned = _MD_FENCED_CODE_RE.sub(r"\1", text)
    cleaned = _MD_INLINE_CODE_RE.sub("", cleaned)
    return {m.group(1) for m in MD_INLINE_SVG_RE.finditer(cleaned)}


def find_svgs_file(repo_root: Path, explicit: str | Path | None = None) -> Path | None:
    """Locate svgs.json either from explicit path or standard Azustock locations."""
    root = Path(repo_root).expanduser().resolve()
    if explicit and str(explicit).strip():
        cand = Path(explicit).expanduser()
        if not cand.is_absolute():
            cand = (root / cand).resolve()
        return cand if cand.is_file() else None
    for rel in DEFAULT_SVG_CANDIDATES:
        cand = root / rel
        if cand.is_file():
            return cand
    for cur_dir, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in DEFAULT_AUDIT_SKIP_DIRS)
        for fn in sorted(files):
            if "svgs" in fn and fn.endswith(".json"):
                cand = Path(cur_dir) / fn
                if cand.is_file():
                    return cand
    return None


def _is_minified_or_generated(rel_posix: str, root: Path) -> bool:
    name = Path(rel_posix).name.lower()
    if name.endswith(".min.js") or name.endswith(".min.css"):
        return True
    if rel_posix == "main.js" and (root / "src" / "js").is_dir():
        return True
    return False


def _load_svg_keys(svgs_path: Path) -> list[str]:
    data = json.loads(svgs_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"svgs.json must be a JSON object: {svgs_path}")
    return sorted(str(k) for k in data.keys() if not str(k).startswith("_"))


def _scan_file_text(
    rel_posix: str,
    text: str,
    *,
    key_patterns: dict[str, re.Pattern[str]],
    key_set: frozenset[str],
    ident_keys: frozenset[str] | None = None,
    check_inline: bool,
) -> tuple[set[str], list[dict], list[dict]]:
    """Scan a single source file for used keys, missing explicit keys, and inline <svg> tags."""
    used: set[str] = set()
    missing: list[dict] = []
    inline_hits: list[dict] = []

    if ident_keys:
        used.update(set(_IDENT_TOKEN_RE.findall(text)) & ident_keys)
    for key, pat in key_patterns.items():
        if pat.search(text):
            used.add(key)

    for ref_re in _EXPLICIT_REF_PATTERNS:
        for m in ref_re.finditer(text):
            ref_key = m.group(1)
            if ref_key in key_set:
                used.add(ref_key)
            else:
                lineno = text.count("\n", 0, m.start()) + 1
                missing.append({"rel_path": rel_posix, "line": lineno, "key": ref_key})

    if check_inline and "svg" in text.lower():
        for lineno, line in enumerate(text.splitlines(), 1):
            if "svg" not in line.lower() or INLINE_IGNORE_MARKER in line:
                continue
            if _INLINE_SVG_TAG_RE.search(line) and not _DATA_URI_SVG_RE.search(line):
                snippet = line.strip()
                if len(snippet) > 120:
                    snippet = snippet[:117] + "..."
                inline_hits.append({"rel_path": rel_posix, "line": lineno, "snippet": snippet})

    return used, missing, inline_hits


def audit_svgs(
    repo_root: str | Path,
    *,
    svgs_file: str | Path | None = None,
    ignore_globs: tuple[str, ...] | list[str] = (),
    include_tests: bool = False,
) -> dict:
    """Audit svgs.json usage, broken references, and lingering hand-written <svg> tags."""
    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}

    svgs_path = find_svgs_file(root, svgs_file)
    if svgs_path is None:
        return {"ok": False, "error": "Could not locate svgs.json (checked tools/svgs.json, tools/config/svgs.json, svgs.json)"}

    keys = _load_svg_keys(svgs_path)
    key_set = frozenset(keys)
    ident_keys = frozenset(k for k in keys if _IDENT_TOKEN_RE.fullmatch(k))
    key_patterns = {
        k: re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(k)}(?![A-Za-z0-9_-])")
        for k in keys
        if k not in ident_keys
    }
    ignores = tuple(str(g).strip() for g in ignore_globs if str(g).strip())

    try:
        svgs_rel = svgs_path.resolve().relative_to(root).as_posix()
    except ValueError:
        svgs_rel = ""

    used_keys: set[str] = set()
    key_refs: dict[str, list[str]] = {k: [] for k in keys}
    missing_refs: list[dict] = []
    inline_svgs: list[dict] = []
    scanned_files = 0

    for fp in iter_repo_files(root, skip_dirs=DEFAULT_AUDIT_SKIP_DIRS):
        if not fp.is_file():
            continue
        ext = fp.suffix.lower()
        is_md = ext in MARKDOWN_EXTS
        if not is_md and ext not in SCAN_EXTS:
            continue
        rel = fp.relative_to(root).as_posix()
        if rel == svgs_rel or _is_minified_or_generated(rel, root) or matches_any_glob(rel, ignores):
            continue
        is_test = is_test_rel_path(rel)
        if is_test and not include_tests:
            continue
        if rel.endswith("svg_auditor.py"):
            continue
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned_files += 1
        if is_md:
            md_hits = extract_markdown_svg_keys(text) & key_set
            used_keys.update(md_hits)
            for k in sorted(md_hits):
                key_refs[k].append(rel)
            continue
        check_inline = (ext in INLINE_SVG_EXTS) and not is_test
        f_used, f_missing, f_inline = _scan_file_text(
            rel, text, key_patterns=key_patterns, key_set=key_set, ident_keys=ident_keys, check_inline=check_inline,
        )
        used_keys.update(f_used)
        for k in sorted(f_used):
            key_refs[k].append(rel)
        missing_refs.extend(f_missing)
        inline_svgs.extend(f_inline)

    unused_keys = [k for k in keys if k not in used_keys]
    missing_refs.sort(key=lambda x: (x["rel_path"], x["line"], x["key"]))
    inline_svgs.sort(key=lambda x: (x["rel_path"], x["line"]))

    return {
        "ok": True,
        "repo_root": str(root),
        "svgs_file": svgs_rel or str(svgs_path),
        "scanned_files": scanned_files,
        "total_keys": len(keys),
        "used_count": len(used_keys),
        "unused_keys": unused_keys,
        "key_refs": key_refs,
        "missing_refs": missing_refs,
        "inline_svgs": inline_svgs,
    }


def format_report_text(report: dict) -> str:
    """Format an audit_svgs() report into a concise human-readable CLI summary."""
    if not report.get("ok"):
        return f"[ERROR] {report.get('error') or 'SVG audit failed'}"
    lines = [
        f"SVG Audit ({report['svgs_file']})",
        f"  Scanned: {report['scanned_files']} file(s) | Keys: {report['used_count']}/{report['total_keys']} used",
        f"  Unused keys: {len(report['unused_keys'])} | Missing refs: {len(report['missing_refs'])} | Inline <svg>: {len(report['inline_svgs'])}",
    ]
    if report["unused_keys"]:
        lines.append("  Unused: " + ", ".join(report["unused_keys"]))
    for m in report["missing_refs"][:20]:
        lines.append(f"  [MISSING] {m['rel_path']}:{m['line']} -> {m['key']}")
    for h in report["inline_svgs"][:20]:
        lines.append(f"  [INLINE]  {h['rel_path']}:{h['line']} | {h['snippet']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit svgs.json usage and lingering inline <svg> tags.")
    parser.add_argument("target_dir", nargs="?", default=".", help="Repository root to scan (default: .)")
    parser.add_argument("--svgs-file", default="", help="Explicit path to svgs.json")
    parser.add_argument("--ignore", action="append", default=[], help="Glob pattern to ignore (repeatable)")
    parser.add_argument("--include-tests", action="store_true", help="Include test files in reference scan")
    parser.add_argument("--strict-unused", action="store_true", help="Exit 1 if unused svgs.json keys exist")
    parser.add_argument("--strict-missing", action="store_true", help="Exit 1 if missing icon key refs exist")
    parser.add_argument("--strict-inline", action="store_true", help="Exit 1 if inline <svg> tags exist")
    parser.add_argument("--strict", action="store_true", help="Enable all strict checks")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args(argv)

    rep = audit_svgs(
        args.target_dir,
        svgs_file=args.svgs_file or None,
        ignore_globs=args.ignore,
        include_tests=args.include_tests,
    )
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(format_report_text(rep))

    if not rep.get("ok"):
        return 1
    fail = False
    if (args.strict or args.strict_unused) and rep["unused_keys"]:
        fail = True
    if (args.strict or args.strict_missing) and rep["missing_refs"]:
        fail = True
    if (args.strict or args.strict_inline) and rep["inline_svgs"]:
        fail = True
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
