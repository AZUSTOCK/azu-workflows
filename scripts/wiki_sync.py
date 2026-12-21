#!/usr/bin/env python3
"""Zero-dependency Markdown-to-GitHub-Wiki publisher and dry-run previewer."""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

_LINK_OR_IMG_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(\s+\"[^\"]*\")?\)")
_LINE_TOKEN_RE = re.compile(r"(!?\[[^\]]*\]\([^)\s]+(?:\s+\"[^\"]*\")?\))|(`+[^`]*`+)")
_H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.M)
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


def _split_patterns(raw: str) -> list[str]:
    return [p.strip().replace("\\", "/") for p in re.split(r"[,\n;]+", str(raw or "")) if p.strip()]


def _matches_any(rel_posix: str, patterns: list[str]) -> bool:
    name = rel_posix.rsplit("/", 1)[-1]
    for pat in patterns:
        if fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(name, pat):
            return True
    return False


def _normalize_rel_path(rel_dir_posix: str, target_path: str) -> str:
    joined = Path(rel_dir_posix, target_path).as_posix() if rel_dir_posix else Path(target_path).as_posix()
    parts: list[str] = []
    for seg in joined.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
        else:
            parts.append(seg)
    return "/".join(parts)


def _rewrite_rel_links_and_images(
    md_text: str,
    rel_dir_posix: str,
    rel_to_slug: dict[str, str],
    root: Path,
    repo_slug: str,
    branch: str,
    *,
    rewrite_images: bool = True,
) -> str:
    has_repo = bool(repo_slug and "/" in repo_slug)
    raw_base = f"https://raw.githubusercontent.com/{repo_slug}/{branch}/" if has_repo else ""
    repo_base = f"https://github.com/{repo_slug}/" if has_repo else ""

    def _repl(m: re.Match) -> str:
        bang, label, target, title = m.group(1), m.group(2), m.group(3), m.group(4) or ""
        low = target.lower()
        if low.startswith(("http://", "https://", "mailto:", "tel:", "data:", "#", "//")):
            return m.group(0)
        path_part, sep_hash, frag = target.partition("#")
        anchor = f"#{frag}" if sep_hash else ""
        if not path_part:
            return m.group(0)
        norm = _normalize_rel_path(rel_dir_posix, path_part)
        if not norm:
            return m.group(0)
        if bang == "!":
            if rewrite_images and raw_base:
                return f"![{label}]({raw_base}{norm}{anchor}{title})"
            return m.group(0)
        if norm in rel_to_slug:
            return f"[{label}]({rel_to_slug[norm]}{anchor}{title})"
        if repo_base:
            is_dir = path_part.endswith("/") or (root / norm).is_dir()
            kind = "tree" if is_dir else "blob"
            return f"[{label}]({repo_base}{kind}/{branch}/{norm}{anchor}{title})"
        return m.group(0)

    def _rewrite_line(line: str) -> str:
        def _tok(m: re.Match) -> str:
            if m.group(2) is not None:
                return m.group(2)
            return _LINK_OR_IMG_RE.sub(_repl, m.group(1))
        return _LINE_TOKEN_RE.sub(_tok, line)

    out: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in md_text.splitlines(keepends=True):
        m_fence = _FENCE_RE.match(line)
        if m_fence:
            marker = m_fence.group(1)
            if not fence_char:
                fence_char, fence_len = marker[0], len(marker)
                out.append(line)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not line[m_fence.end():].strip():
                fence_char, fence_len = "", 0
                out.append(line)
                continue
        out.append(line if fence_char else _rewrite_line(line))
    return "".join(out)


def _extract_title(md_text: str, fallback: str) -> str:
    m = _H1_RE.search(md_text)
    if m:
        return m.group(1).strip()
    return fallback.replace("-", " ").replace("_", " ").strip() or fallback


_LANG_SUFFIX_MAP = (
    (".zh-hant", "zh-Hant"),
    (".zh-tw", "zh-Hant"),
    (".zh-hans", "zh-Hans"),
    (".zh-cn", "zh-Hans"),
    (".ja", "ja"),
    (".jp", "ja"),
    (".ko", "ko"),
    (".en", "en"),
)
_LANG_GROUP_LABELS = {
    "en": "English",
    "zh-Hant": "繁體中文",
    "zh-Hans": "简体中文",
    "ja": "日本語",
    "ko": "한국어",
}
_LANG_GROUP_ORDER = ("en", "zh-Hant", "zh-Hans", "ja", "ko")


def _detect_suffix_lang(stem: str) -> tuple[str, str] | None:
    low = stem.lower()
    for suffix, code in _LANG_SUFFIX_MAP:
        if low.endswith(suffix):
            return stem[-len(suffix):], code
    return None


def _detect_page_lang(slug: str, title: str) -> str:
    matched = _detect_suffix_lang(slug)
    if matched:
        return matched[1]
    if re.search(r"[\u3040-\u30ff]", title):
        return "ja"
    if re.search(r"[\uac00-\ud7af]", title):
        return "ko"
    if re.search(r"[\u4e00-\u9fff]", title):
        return "zh-Hant"
    return "en"


def _safe_wiki_stem(rel_posix: str) -> str:
    stem = rel_posix[:-3] if rel_posix.lower().endswith(".md") else rel_posix
    flat = re.sub(r"[^A-Za-z0-9._-]+", "-", stem.replace("/", "-")).strip("-")
    return flat or "Page"


def _collect_root_readmes(
    root: Path,
    patterns: list[str],
) -> tuple[list[tuple[str, str, str]], set[str], dict[str, str], set[str], list[tuple[str, str, str]]]:
    raw_pages: list[tuple[str, str, str]] = []
    used_page_names: set[str] = set()
    rel_to_slug: dict[str, str] = {}
    synced_root_readmes: set[str] = set()
    home_lang_entries: list[tuple[str, str, str]] = []

    readme_path = root / "README.md"
    if readme_path.is_file():
        txt = readme_path.read_text(encoding="utf-8", errors="replace")
        raw_pages.append(("Home.md", "", txt))
        used_page_names.add("Home.md")
        rel_to_slug["README.md"] = "Home"
        synced_root_readmes.add("README.md")

    for loc_readme in sorted(root.glob("README.*.md")):
        if not loc_readme.is_file():
            continue
        try:
            loc_readme.resolve().relative_to(root)
        except (OSError, ValueError):
            continue
        if _matches_any(loc_readme.name, patterns):
            continue
        matched = _detect_suffix_lang(loc_readme.stem)
        if not matched:
            continue
        raw_suffix, lang_code = matched
        page_name = f"Home{raw_suffix}.md"
        if page_name in used_page_names:
            continue
        txt = loc_readme.read_text(encoding="utf-8", errors="replace")
        raw_pages.append((page_name, "", txt))
        used_page_names.add(page_name)
        rel_to_slug[loc_readme.name] = page_name[:-3]
        synced_root_readmes.add(loc_readme.name)
        home_lang_entries.append((lang_code, _LANG_GROUP_LABELS.get(lang_code, lang_code), page_name[:-3]))

    return raw_pages, used_page_names, rel_to_slug, synced_root_readmes, home_lang_entries


def _build_sidebar(
    pages: dict[str, str],
    home_lang_entries: list[tuple[str, str, str]],
    sidebar_entries: list[tuple[str, str]],
) -> str:
    sb_lines = ["### Navigation", ""]
    if "Home.md" in pages:
        sb_lines.append("- [[Home]]")
    if home_lang_entries:
        order_idx = {code: i for i, code in enumerate(_LANG_GROUP_ORDER)}
        for _, label, slug in sorted(home_lang_entries, key=lambda x: (order_idx.get(x[0], 99), x[2])):
            sb_lines.append(f"- [Home ({label})]({slug})")
    grouped: dict[str, list[tuple[str, str]]] = {}
    for title, slug in sidebar_entries:
        lang = _detect_page_lang(slug, title)
        grouped.setdefault(lang, []).append((title, slug))
    if len(grouped) > 1:
        ordered_langs = [c for c in _LANG_GROUP_ORDER if c in grouped] + [
            c for c in grouped if c not in _LANG_GROUP_ORDER
        ]
        for lang in ordered_langs:
            sb_lines.extend(["", f"#### {_LANG_GROUP_LABELS.get(lang, lang)}"])
            for title, slug in grouped[lang]:
                sb_lines.append(f"- [{title}]({slug})")
    else:
        for title, slug in sidebar_entries:
            sb_lines.append(f"- [{title}]({slug})")
    return "\n".join(sb_lines) + "\n"


def build_wiki_pages(
    root_dir: str | Path,
    *,
    docs_dir: str = "docs",
    sync_readme: bool = True,
    generate_sidebar: bool = True,
    exclude_patterns: str = "",
    rewrite_images: bool = True,
    repo_slug: str = "",
    branch: str = "main",
) -> dict:
    """Collect Markdown files and build flat GitHub Wiki page map + optional _Sidebar.md."""
    root = Path(root_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Root directory not found: {root}"}

    patterns = _split_patterns(exclude_patterns)
    if sync_readme:
        raw_pages, used_page_names, rel_to_slug, synced_root_readmes, home_lang_entries = _collect_root_readmes(
            root, patterns
        )
    else:
        raw_pages, used_page_names, rel_to_slug, synced_root_readmes, home_lang_entries = [], set(), {}, set(), []
    sidebar_entries: list[tuple[str, str]] = []

    rel_docs = str(docs_dir or "docs").strip().replace("\\", "/").strip("/")
    src_dir = (root / rel_docs).resolve() if rel_docs and rel_docs != "." else root
    try:
        src_dir.relative_to(root)
    except ValueError:
        return {"ok": False, "error": "docs_dir must stay inside repository root."}

    _skip_parts = frozenset({
        ".git", ".azu-backups", ".azu-shared-workflows",
        "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache",
    })
    if src_dir.is_dir():
        for md_file in sorted(src_dir.rglob("*.md")):
            if not md_file.is_file():
                continue
            try:
                md_file.resolve().relative_to(root)
            except (OSError, ValueError):
                continue
            rel_from_root = md_file.relative_to(root).as_posix()
            rel_from_src = md_file.relative_to(src_dir).as_posix()
            if any(part in _skip_parts for part in md_file.relative_to(root).parts[:-1]):
                continue
            if sync_readme and rel_from_root in synced_root_readmes:
                continue
            if generate_sidebar and md_file.name == "_Sidebar.md":
                continue
            if _matches_any(rel_from_src, patterns) or _matches_any(rel_from_root, patterns):
                continue
            stem = _safe_wiki_stem(rel_from_src)
            page_name = f"{stem}.md"
            idx = 2
            while page_name in used_page_names:
                page_name = f"{stem}-{idx}.md"
                idx += 1
            txt = md_file.read_text(encoding="utf-8", errors="replace")
            rel_parent = md_file.parent.relative_to(root).as_posix()
            if rel_parent == ".":
                rel_parent = ""
            raw_pages.append((page_name, rel_parent, txt))
            used_page_names.add(page_name)
            rel_to_slug[rel_from_root] = page_name[:-3]
            sidebar_entries.append((_extract_title(txt, page_name[:-3]), page_name[:-3]))

    pages: dict[str, str] = {}
    for page_name, rel_parent, txt in raw_pages:
        pages[page_name] = _rewrite_rel_links_and_images(
            txt,
            rel_parent,
            rel_to_slug,
            root,
            repo_slug,
            branch,
            rewrite_images=rewrite_images,
        )

    if generate_sidebar:
        pages["_Sidebar.md"] = _build_sidebar(pages, home_lang_entries, sidebar_entries)

    return {
        "ok": True,
        "docs_dir": rel_docs or ".",
        "pages": pages,
        "summary": {
            "count": len(pages),
            "files": sorted(pages.keys()),
            "sidebar_preview": pages.get("_Sidebar.md", ""),
        },
    }


def write_wiki_pages(pages: dict[str, str], out_dir: str | Path) -> list[str]:
    """Write generated Wiki pages into out_dir (preserving .git)."""
    dest = Path(out_dir).expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for fname, content in sorted(pages.items()):
        safe = Path(fname).name
        if not safe.endswith(".md"):
            continue
        (dest / safe).write_text(content, encoding="utf-8", newline="\n")
        written.append(safe)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build or sync Markdown docs to GitHub Wiki format.")
    ap.add_argument("--root", default=".", help="Repository root directory")
    ap.add_argument("--docs-dir", default="docs", help="Docs directory relative to root")
    ap.add_argument("--no-readme", action="store_true", help="Do not map README.md to Home.md")
    ap.add_argument("--no-sidebar", action="store_true", help="Do not generate _Sidebar.md")
    ap.add_argument("--exclude", default="", help="Comma-separated glob patterns to exclude")
    ap.add_argument("--no-rewrite-images", action="store_true", help="Keep relative image paths unchanged")
    ap.add_argument("--repo", default="", help="GitHub owner/repo slug for raw image links")
    ap.add_argument("--branch", default="main", help="Branch name for raw image links")
    ap.add_argument("--out-dir", default="", help="Output directory (cloned .wiki.git working tree)")
    ap.add_argument("--dry-run", action="store_true", help="Preview pages without writing")
    ap.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = ap.parse_args(argv)

    res = build_wiki_pages(
        args.root,
        docs_dir=args.docs_dir,
        sync_readme=not args.no_readme,
        generate_sidebar=not args.no_sidebar,
        exclude_patterns=args.exclude,
        rewrite_images=not args.no_rewrite_images,
        repo_slug=args.repo,
        branch=args.branch,
    )
    if not res.get("ok"):
        print(res.get("error") or "Wiki sync failed.", file=sys.stderr)
        return 1

    written: list[str] = []
    if args.out_dir and not args.dry_run:
        written = write_wiki_pages(res["pages"], args.out_dir)

    if args.json:
        print(json.dumps({"ok": True, "summary": res["summary"], "written": written}, ensure_ascii=False, indent=2))
    else:
        print(f"Prepared {res['summary']['count']} Wiki page(s): {', '.join(res['summary']['files'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
