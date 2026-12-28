"""Shared version-log scanner and Flat/Scoped Markdown changelog parser."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Iterator

CANONICAL_CATEGORIES: tuple[str, ...] = (
    "refactor",
    "add",
    "change / update",
    "adjust",
    "fix",
    "remove",
    "notice",
)

CATEGORY_SHORT_LABELS: dict[str, str] = {
    "change / update": "update",
}

_FENCE_RE = re.compile(r"^ {0,3}(~{3,}|`{3,})(.*)$")
_H2_RE = re.compile(r"^##[ \t]+(.+?)\s*$")
_H3_RE = re.compile(r"^###[ \t]+(.+?)\s*$")
_LIST_ITEM_RE = re.compile(r"^ {0,3}(?:[-*+•]|\d+\.)[ \t]+(.+?)\s*$")
_TAGGED_HEADING_RE = re.compile(
    r"^ {0,3}#{1,6}(?:[ \t]+|(?=\*\*\[))(?:\*\*|__)?\[([A-Za-z][A-Za-z0-9_-]*)\][ \t]*(.*)$"
)
_TRAILING_ATX_RE = re.compile(r"[ \t]+#+[ \t]*$")
_TRAILING_PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")
_RE_SCOPE_FRONTEND = re.compile(r"^frontend\b", re.IGNORECASE)
_RE_SCOPE_TOOLING_ZH = re.compile(r"^(?:tooling|backend|build|pipeline|dev\s*tools)\b", re.IGNORECASE)
_RE_SCOPE_TOOLING = re.compile(r"^tooling\b", re.IGNORECASE)
_RE_SCOPE_BACKEND = re.compile(r"^backend\b", re.IGNORECASE)
_RE_SCOPE_BUILD = re.compile(r"^(?:build|pipeline|dev\s*tools)\b", re.IGNORECASE)
_RE_SCOPE_DOCS = re.compile(r"^docs?\b", re.IGNORECASE)


_PRE_STAGE_RANK = {
    "dev": -1,
    "a": 0,
    "alpha": 0,
    "b": 1,
    "beta": 1,
    "c": 2,
    "pre": 2,
    "preview": 2,
    "rc": 2,
}
_VER_SPLIT_RE = re.compile(
    r"^(?:[A-Za-z]+[-_/]?)?(?P<core>\d+(?:\.\d+)*)(?:[-._]?(?P<pre>[A-Za-z][A-Za-z0-9._-]*))?(?:\+.*)?$"
)
_LEADING_TAG_PREFIX_RE = re.compile(r"^[A-Za-z]+[-_/]?(?=\d)")
_PEP440_RE = re.compile(
    r"^"
    r"(?:(?P<epoch>\d+)!)?"
    r"(?P<release>\d+(?:\.\d+)*)"
    r"(?:[-_.]?(?P<pre_l>alpha|beta|preview|pre|a|b|c|rc)[-_.]?(?P<pre_n>\d+)?)?"
    r"(?:-(?P<post_n1>\d+)|[-_.]?(?P<post_l>post|rev|r)[-_.]?(?P<post_n2>\d+)?)?"
    r"(?:[-_.]?(?P<dev_l>dev)[-_.]?(?P<dev_n>\d+)?)?"
    r"(?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?"
    r"$",
    re.IGNORECASE,
)
_PEP440_PRE_CANON = {
    "a": "a",
    "alpha": "a",
    "b": "b",
    "beta": "b",
    "c": "rc",
    "pre": "rc",
    "preview": "rc",
    "rc": "rc",
}


def _canonicalize_pep440(candidate: str, *, raw_input: str, allow_local: bool) -> str | None:
    """Parse `candidate` strictly against PEP 440 and return its canonical string, or None."""
    m = _PEP440_RE.match(candidate)
    if not m:
        return None
    local = m.group("local")
    if local is not None and not allow_local:
        raise ValueError(
            f"Version {raw_input!r} contains PEP 440 local identifier '+{local}', "
            "which is disallowed on PyPI (pass allow_local=True / --allow-local to permit it)."
        )
    parts: list[str] = []
    epoch = m.group("epoch")
    if epoch is not None and int(epoch) != 0:
        parts.append(f"{int(epoch)}!")
    parts.append(".".join(str(int(seg)) for seg in m.group("release").split(".")))
    pre_l = m.group("pre_l")
    if pre_l is not None:
        pre_n = int(m.group("pre_n")) if m.group("pre_n") is not None else 0
        parts.append(f"{_PEP440_PRE_CANON[pre_l.lower()]}{pre_n}")
    if m.group("post_n1") is not None:
        parts.append(f".post{int(m.group('post_n1'))}")
    elif m.group("post_l") is not None:
        post_n = int(m.group("post_n2")) if m.group("post_n2") is not None else 0
        parts.append(f".post{post_n}")
    if m.group("dev_l") is not None:
        dev_n = int(m.group("dev_n")) if m.group("dev_n") is not None else 0
        parts.append(f".dev{dev_n}")
    if local is not None:
        norm_segs = [
            str(int(seg)) if seg.isdigit() else seg.lower()
            for seg in re.split(r"[-_.]", local)
        ]
        parts.append("+" + ".".join(norm_segs))
    return "".join(parts)


def normalize_pep440_version(
    raw: str,
    *,
    tag_prefix: str = "",
    allow_local: bool = False,
) -> str:
    """Normalize a tag or log version string into a canonical PyPI-safe PEP 440 version.

    Prefix stripping runs in two stages:
      1. If `tag_prefix` is given and matches the start of `raw`, strip it explicitly.
      2. Otherwise try `raw` directly; if invalid, strip a conservative leading alphabetic
         prefix before a digit (e.g. `v`, `V`, `u`, `U`, `r`, `ver-`, `release-`).

    Standard PEP 440 pre/post/dev suffixes are canonicalized (`-rc.1` -> `rc1`,
    `-alpha.1` -> `a1`, `-beta.2` -> `b2`, `-dev.0` -> `.dev0`, `-post.1` -> `.post1`).
    Local `+...` suffixes are rejected unless `allow_local=True`, and non-PEP 440 custom
    suffixes (e.g. `-hotfix`, `-nightly`) raise ValueError.
    """
    text = str(raw or "").strip()
    if not text:
        raise ValueError("Empty version string")

    if tag_prefix:
        candidate = text[len(tag_prefix):] if text.startswith(tag_prefix) else text
        normalized = _canonicalize_pep440(candidate, raw_input=raw, allow_local=allow_local)
        if normalized is not None:
            return normalized
    else:
        normalized = _canonicalize_pep440(text, raw_input=raw, allow_local=allow_local)
        if normalized is not None:
            return normalized
        stripped = _LEADING_TAG_PREFIX_RE.sub("", text, count=1)
        if stripped != text:
            normalized = _canonicalize_pep440(stripped, raw_input=raw, allow_local=allow_local)
            if normalized is not None:
                return normalized

    raise ValueError(
        f"Invalid PEP 440 version {raw!r}. "
        "Use a standard PEP 440 version (e.g. 0.2.0, 0.2.0rc1, 0.2.0.dev0, 0.2.0.post1), "
        "or pass --tag-prefix for custom prefixes containing digits."
    )


def parse_version_tuple(version_str: str) -> tuple:
    """Return a sortable key where stable releases rank higher than prereleases of the same core."""
    raw = str(version_str or "").strip()
    m = _VER_SPLIT_RE.match(raw)
    if not m:
        nums = tuple(int(x) for x in re.findall(r"\d+", raw))
        return (nums, 1, 0, ())
    core = tuple(int(x) for x in m.group("core").split("."))
    pre = m.group("pre")
    if not pre:
        return (core, 1, 0, ())
    pre_tokens = re.findall(r"[A-Za-z]+|\d+", pre.lower())
    stage = pre_tokens[0] if pre_tokens and pre_tokens[0].isalpha() else ""
    rank = _PRE_STAGE_RANK.get(stage, 0)
    pre_key = tuple((0, int(tok)) if tok.isdigit() else (1, tok) for tok in pre_tokens)
    return (core, 0, rank, pre_key)


def _advance_fence(line: str, fence: str) -> tuple[str, bool]:
    """Advance fenced-code state for `line`; return (next_fence, is_masked)."""
    mark = _FENCE_RE.match(line)
    if mark:
        marker, tail = mark.groups()
        if not fence:
            return marker, True
        if marker[0] == fence[0] and len(marker) >= len(fence) and not tail.strip():
            return "", True
    return fence, bool(fence)


def iter_unmasked_lines(text: str, *, ignore_fences: bool = True) -> Iterator[str]:
    """Yield lines from Markdown text, skipping fenced code blocks (``` and ~~~)."""
    fence = ""
    cleaned = str(text or "").lstrip("\ufeff").replace("\r\n", "\n")
    for line in cleaned.splitlines():
        if ignore_fences:
            fence, masked = _advance_fence(line, fence)
            if masked:
                continue
        yield line


def _clean_atx_text(text: str) -> str:
    return _TRAILING_ATX_RE.sub("", str(text or "").strip()).strip()


def normalize_category(heading: str) -> str:
    """Normalize a changelog category heading (case-insensitive, uniform slash spacing)."""
    cleaned = _clean_atx_text(heading).lower()
    cleaned = re.sub(r"\s*/\s*", " / ", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    return cleaned


def category_rank(heading: str) -> int:
    """Return canonical sort order index for a category heading."""
    norm = normalize_category(heading)
    try:
        return CANONICAL_CATEGORIES.index(norm)
    except ValueError:
        return len(CANONICAL_CATEGORIES)


def category_short_label(category: str) -> str:
    """Return compact display label for category stats (e.g. 'change / update' -> 'update')."""
    norm = normalize_category(category)
    return CATEGORY_SHORT_LABELS.get(norm, norm)


def short_scope_label(title: str, *, locale: str = "en") -> str:
    """Return display label for a ## <Scope> heading.

    With locale='zh', mirrors the site frontend auto-tab label map:
      - /^frontend\\b/i -> 前端
      - /^(tooling|backend|build|pipeline|dev\\s*tools)\\b/i -> 工具與建置
      - /^docs?\\b/i -> 文件
      - otherwise strip trailing '(...)' note.
    With locale='en', strips trailing '(...)' notes while preserving readable names.
    """
    raw = _clean_atx_text(title)
    if not raw:
        return ""
    if locale.lower().startswith("zh"):
        if _RE_SCOPE_FRONTEND.match(raw):
            return "前端"
        if _RE_SCOPE_TOOLING_ZH.match(raw):
            return "工具與建置"
        if _RE_SCOPE_DOCS.match(raw):
            return "文件"
    stripped = _TRAILING_PAREN_RE.sub("", raw).strip()
    return stripped or raw


def short_scope_tag(title: str) -> str:
    """Return concise bracket prefix tag for flat-merged scoped entries."""
    raw = _clean_atx_text(title)
    if _RE_SCOPE_FRONTEND.match(raw):
        return "Frontend"
    if _RE_SCOPE_TOOLING.match(raw):
        return "Tooling"
    if _RE_SCOPE_BACKEND.match(raw):
        return "Backend"
    if _RE_SCOPE_BUILD.match(raw):
        return "Build"
    if _RE_SCOPE_DOCS.match(raw):
        return "Docs"
    stripped = _TRAILING_PAREN_RE.sub("", raw).strip()
    return stripped or raw


def _extract_list_items(lines: list[str], *, ignore_fences: bool = True) -> list[str]:
    """Extract top-level ordered/unordered list items from section lines (fence-aware)."""
    items: list[str] = []
    fence = ""
    i = 0
    total = len(lines)
    while i < total:
        line = lines[i]
        if ignore_fences:
            fence, masked = _advance_fence(line, fence)
            if masked:
                i += 1
                continue
        m = _LIST_ITEM_RE.match(line)
        if m:
            first = m.group(1).strip()
            parts = [first] if first else []
            i += 1
            while i < total:
                nxt = lines[i]
                if not nxt.strip():
                    break
                if ignore_fences and _FENCE_RE.match(nxt):
                    break
                if _LIST_ITEM_RE.match(nxt):
                    break
                if nxt.startswith((" ", "\t")):
                    cont = nxt.strip()
                    if cont:
                        parts.append(cont)
                    i += 1
                    continue
                break
            text = " ".join(parts).strip()
            if text:
                items.append(text)
            continue
        i += 1
    return items


def _split_h3_sections(lines: list[str], *, ignore_fences: bool = True) -> tuple[str, list[dict]]:
    """Split a single ## scope body into optional intro text and ### subsections."""
    intro_lines: list[str] = []
    raw_h3s: list[dict] = []
    cur: dict | None = None
    fence = ""
    for line in lines:
        masked = False
        if ignore_fences:
            fence, masked = _advance_fence(line, fence)
        if not masked:
            hm = _H3_RE.match(line)
            if hm:
                heading = _clean_atx_text(hm.group(1))
                cur = {"raw_heading": heading, "lines": []}
                raw_h3s.append(cur)
                continue
        if cur is not None:
            cur["lines"].append(line)
        else:
            intro_lines.append(line)
    sections = []
    for entry in raw_h3s:
        items = _extract_list_items(entry["lines"], ignore_fences=ignore_fences)
        sections.append({
            "category": normalize_category(entry["raw_heading"]),
            "raw_heading": entry["raw_heading"],
            "items": items,
        })
    return "\n".join(intro_lines).strip(), sections


def parse_changelog_markdown(markdown: str, *, ignore_fences: bool = True) -> dict:
    """Parse update.md into structured Flat or Scoped model without overwriting duplicate categories.

    Scoped trigger rule (matches site frontend auto-tab enhancement):
      - At least 2 top-level unmasked `## ` headings, AND
      - Every `## ` section contains at least 1 unmasked `### ` heading.
    """
    cleaned = str(markdown or "").lstrip("\ufeff").replace("\r\n", "\n")
    preamble_lines: list[str] = []
    raw_h2s: list[dict] = []
    cur: dict | None = None
    fence = ""

    for line in cleaned.splitlines():
        masked = False
        if ignore_fences:
            fence, masked = _advance_fence(line, fence)
        if not masked:
            hm = _H2_RE.match(line)
            if hm:
                heading = _clean_atx_text(hm.group(1))
                cur = {"title": heading, "lines": []}
                raw_h2s.append(cur)
                continue
        if cur is not None:
            cur["lines"].append(line)
        else:
            preamble_lines.append(line)

    preamble = "\n".join(preamble_lines).strip()

    split_scopes = [
        (h2["title"], *_split_h3_sections(h2["lines"], ignore_fences=ignore_fences))
        for h2 in raw_h2s
    ]
    is_scoped = len(split_scopes) >= 2 and all(len(subs) >= 1 for _, _, subs in split_scopes)

    if is_scoped:
        scopes = []
        section_count = 0
        total_items = 0
        for title, intro, subs in split_scopes:
            cnt = sum(len(sec["items"]) for sec in subs)
            section_count += len(subs)
            total_items += cnt
            scopes.append({
                "title": title,
                "label": short_scope_label(title, locale="en"),
                "label_zh": short_scope_label(title, locale="zh"),
                "tag": short_scope_tag(title),
                "preamble": intro,
                "sections": subs,
                "item_count": cnt,
            })
        return {
            "mode": "scoped",
            "preamble": preamble,
            "scopes": scopes,
            "sections": [],
            "section_count": section_count,
            "total_items": total_items,
        }

    flat_sections = []
    for h2 in raw_h2s:
        items = _extract_list_items(h2["lines"], ignore_fences=ignore_fences)
        flat_sections.append({
            "category": normalize_category(h2["title"]),
            "raw_heading": h2["title"],
            "items": items,
        })
    return {
        "mode": "flat",
        "preamble": preamble,
        "scopes": [],
        "sections": flat_sections,
        "section_count": len(flat_sections),
        "total_items": sum(len(s["items"]) for s in flat_sections),
    }


def is_scoped_log(markdown: str, *, ignore_fences: bool = True) -> bool:
    """Return True if markdown satisfies the Scoped Changelog dual-level rule."""
    return parse_changelog_markdown(markdown, ignore_fences=ignore_fences)["mode"] == "scoped"


def flatten_sections(parsed_or_md: dict | str, *, prefix_scope: bool = False) -> list[dict]:
    """Flatten parsed changelog (or raw markdown) into merged category sections.

    Duplicate category names across scopes (or within the same log) are accumulated
    in order and NEVER overwritten. Ordered by CANONICAL_CATEGORIES first, then custom
    categories in first-seen order.
    """
    parsed = parse_changelog_markdown(parsed_or_md) if isinstance(parsed_or_md, str) else parsed_or_md
    buckets: dict[str, list[str]] = {}
    order: list[str] = []

    def _add(cat_raw: str, items: list[str], scope_tag: str = "") -> None:
        cat = normalize_category(cat_raw)
        if cat not in buckets:
            buckets[cat] = []
            order.append(cat)
        for it in items:
            buckets[cat].append(f"[{scope_tag}] {it}" if (prefix_scope and scope_tag) else it)

    if parsed.get("mode") == "scoped":
        for scope in parsed.get("scopes") or []:
            tag = str(scope.get("tag") or short_scope_tag(scope.get("title") or ""))
            for sec in scope.get("sections") or []:
                _add(sec.get("category") or sec.get("raw_heading") or "", sec.get("items") or [], tag)
    else:
        for sec in parsed.get("sections") or []:
            _add(sec.get("category") or sec.get("raw_heading") or "", sec.get("items") or "")

    first_seen = {cat: idx for idx, cat in enumerate(order)}
    sorted_cats = sorted(order, key=lambda c: (category_rank(c), first_seen[c]))
    return [{"category": cat, "items": buckets[cat]} for cat in sorted_cats]


def has_tagged_heading(markdown: str, *, ignore_fences: bool = True) -> bool:
    """Return True if markdown already starts with / contains an unmasked #[STATUS] heading."""
    for line in iter_unmasked_lines(markdown, ignore_fences=ignore_fences):
        m = _TAGGED_HEADING_RE.match(line)
        if m and m.group(2).strip():
            return True
    return False


def assemble_release_body(markdown: str, *, status: str = "", summary: str = "") -> str:
    """Prepend `# [STATUS] <summary>` unless markdown already has a tagged heading.

    Uses H1 (`# `) so top-level `## <Scope>` and `### <category>` headings remain intact
    without level conflicts or breaking scoped detection.
    """
    body = str(markdown or "").lstrip("\ufeff").replace("\r\n", "\n").strip()
    st = str(status or "").strip().upper()
    sm = str(summary or "").strip()
    if body and has_tagged_heading(body):
        return body
    if st and sm:
        # Avoid doubling [STATUS] if summary already starts with it
        if re.match(r"^\[[A-Za-z][A-Za-z0-9_-]*\]", sm):
            header = f"# {sm}"
        else:
            header = f"# [{st}] {sm}"
        return f"{header}\n\n{body}" if body else header
    return body or sm


def _iter_tracked_log_entries(logs_dir: Path) -> list[tuple[list[int], str, Path, Path, dict]]:
    if not logs_dir.is_dir():
        raise FileNotFoundError(f"Logs directory not found: {logs_dir}")
    entries: list[tuple[list[int], str, Path, Path, dict]] = []
    for folder, dirs, files in os.walk(logs_dir):
        dirs[:] = sorted(
            d for d in dirs
            if not d.startswith(".") and d != "_template"
        )
        if "detail.json" not in files:
            continue
        detail_path = Path(folder) / "detail.json"
        detail = json.loads(detail_path.read_text(encoding="utf-8"))
        if detail.get("no_track") is True or detail.get("hidden") is True:
            continue
        version = str(detail.get("version") or Path(folder).name).strip().lstrip("vVuU")
        if not version or any(ch.isspace() for ch in version):
            raise ValueError(f"Invalid version in {detail_path}: {version!r}")
        entries.append((parse_version_tuple(version), version, Path(folder), detail_path, detail))
    return entries


def _build_log_entry(version: str, folder_path: Path, detail_path: Path, detail: dict) -> dict:
    update_md = folder_path / "update.md"
    status = str(detail.get("status") or "").strip().upper()
    desc = str(detail.get("description") or "").strip()
    discord_desc = str(detail.get("discord_description") or "").strip()
    release_summary = discord_desc or desc
    if update_md.is_file():
        body = update_md.read_text(encoding="utf-8").strip()
        release_body = assemble_release_body(body, status=status, summary=release_summary)
    elif status and release_summary:
        body = f"## [{status}] {desc or release_summary}"
        release_body = f"# [{status}] {release_summary}"
    else:
        body = desc or f"Release {version}"
        release_body = release_summary or f"Release {version}"
    parsed = parse_changelog_markdown(body)
    return {
        "version": version,
        "status": status,
        "description": desc,
        "discord_description": discord_desc,
        "folder": folder_path,
        "detail_path": detail_path,
        "body": body,
        "release_body": release_body,
        "mode": parsed["mode"],
    }


def find_latest_log_entry(logs_dir: Path) -> dict:
    entries = _iter_tracked_log_entries(logs_dir)
    if not entries:
        raise ValueError(f"No tracked detail.json entries found in {logs_dir}")
    entries.sort(key=lambda item: item[0], reverse=True)
    _, version, folder_path, detail_path, detail = entries[0]
    return _build_log_entry(version, folder_path, detail_path, detail)


def find_log_entry_by_version(logs_dir: Path, target_version: str) -> dict | None:
    """Find a tracked log entry matching target_version (with or without leading prefix)."""
    want = str(target_version or "").strip()
    want_stripped = want.lstrip("vVuU")
    if not want:
        return None
    for _, version, folder_path, detail_path, detail in _iter_tracked_log_entries(logs_dir):
        if version == want or version == want_stripped or folder_path.name == want:
            return _build_log_entry(version, folder_path, detail_path, detail)
    return None
_FALLBACK_UPDATE_MD = "\n\n".join(f"## {cat}\n1. " for cat in CANONICAL_CATEGORIES) + "\n"
_FALLBACK_GUIDE_MD = (
    "# Version Log Convention (`logs/`)\n\n"
    "Folder layout: `logs/vX.Y/vX.Y.Z/{detail.json, update.md}` (e.g. `logs/v0.0/v0.0.1/`).\n\n"
    "Canonical category order: "
    + " -> ".join(f"`{cat}`" for cat in CANONICAL_CATEGORIES)
    + ".\n\n"
    "- **Flat (default)**: `## <category>`\n"
    "- **Scoped (dual-level)**: at least 2 top-level `## <Scope>` headings, each containing at least 1 `### <category>`.\n"
)


def load_log_templates(
    repo_root: Path | None = None,
    *,
    logs_dir: str = "logs",
    prefix: str = "v",
) -> dict[str, str]:
    """Load canonical update.md and LOG_CONVENTION.md from logs/_template/ as single source of truth."""
    base = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[1]
    tpl_dir = base / "logs" / "_template"
    upd_path = tpl_dir / "update.md"
    guide_path = tpl_dir / "LOG_CONVENTION.md"
    update_md = upd_path.read_text(encoding="utf-8") if upd_path.is_file() else _FALLBACK_UPDATE_MD
    guide_md = guide_path.read_text(encoding="utf-8") if guide_path.is_file() else _FALLBACK_GUIDE_MD
    clean_dir = str(logs_dir or "logs").strip("/") or "logs"
    clean_pfx = str(prefix if prefix is not None else "v")
    if clean_dir != "logs":
        guide_md = guide_md.replace("logs/", f"{clean_dir}/")
    if clean_pfx != "v":
        guide_md = (
            guide_md
            .replace("v0.0.1", f"{clean_pfx}0.0.1")
            .replace("v0.0", f"{clean_pfx}0.0")
            .replace("vX.Y.Z", f"{clean_pfx}X.Y.Z")
            .replace("vX.Y", f"{clean_pfx}X.Y")
        )
    return {"update.md": update_md, "LOG_CONVENTION.md": guide_md}
