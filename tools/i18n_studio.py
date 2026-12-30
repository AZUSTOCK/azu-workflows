"""Local i18n dictionary & missing-string scanner studio for azu-workflows (stdlib only)."""
from __future__ import annotations

import ast
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import backup_store  # noqa: E402
import diff_utils  # noqa: E402
import json_utils  # noqa: E402
import tool_runtime  # noqa: E402

PACKS_REL = "tools/i18n_packs.json"
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
SCAN_HTML_FILES = [
    "tools/hub.html",
    "tools/init_workflow.html",
    "tools/embed_studio.html",
    "tools/tool_scaffolder.html",
    "tools/i18n_studio.html",
    "tools/exif_inspector.html",
    "tools/text_inspector.html",
    "tools/image_tool.html",
    "tools/webp_converter.html",
    "tools/repo_guard.html",
    "tools/shared_lib.html",
    "tools/ui_kit.html",
    "scripts/version_log_studio/studio.html",
]


PHRASES_START_MARKER = "/* AZU_I18N_PHRASES_START */"
PHRASES_END_MARKER = "/* AZU_I18N_PHRASES_END */"
_SKIP_DIRS = tool_runtime.DEFAULT_SKIP_DIRS | {".gh-pages-temp"}
_JS_PATTERN_RE = re.compile(r"\bre\s*:\s*/((?:\\.|[^/\n])+)/")

_LOCALE_CODE_RE = re.compile(r"^[a-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})?$")
_LOCALE_DIR_CANDIDATES = (
    "locales", "locale", "i18n",
    "tools/locales",
    "src/locales", "src/locale", "src/i18n",
    "public/locales", "assets/locales",
)
_LOCALE_SRC_EXTS = {".html", ".js", ".jsx", ".ts", ".tsx", ".vue"}
_LOCALE_T_CALL_RE = re.compile(
    r"""(?:\bazuT|\$t|\bi18n\.t|\bt)\s*\(\s*(?:"([A-Za-z0-9_.:-]+)"|'([A-Za-z0-9_.:-]+)')"""
)
_LOCALE_DATA_I18N_RE = re.compile(
    r"""\bdata-i18n(?:-[a-z-]+)?\s*=\s*(?:"([A-Za-z0-9_.-]+)"|'([A-Za-z0-9_.-]+)')"""
)


def _detect_locales_json_dir(root: Path) -> dict | None:
    """Detect standard multi-file locales/*.json directory (e.g. en.json, zh-TW.json, ja.json)."""
    for rel_dir in _LOCALE_DIR_CANDIDATES:
        cand_dir = root / rel_dir
        if not cand_dir.is_dir():
            continue
        locale_files: dict[str, Path] = {}
        for fp in sorted(cand_dir.glob("*.json")):
            if fp.is_file() and _LOCALE_CODE_RE.match(fp.stem):
                locale_files[fp.stem] = fp
        if len(locale_files) >= 2 or (
            len(locale_files) == 1 and next(iter(locale_files)) in {"en", "zh", "zh-TW", "zh-Hant", "zh-CN", "ja"}
        ):
            return {
                "mode": "locales_json_dir",
                "dict_rel": cand_dir.relative_to(root).as_posix(),
                "dict_path": cand_dir,
                "locale_files": locale_files,
            }
    return None


def _flatten_locale_json(obj: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (obj or {}).items():
        full_k = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(_flatten_locale_json(v, full_k))
        elif isinstance(v, (str, int, float)):
            out[full_k] = str(v)
    return out


def _unflatten_locale_json(flat: dict[str, str], template: dict | None = None) -> dict:
    use_nested = bool(template and any(isinstance(v, dict) for v in template.values()))
    if not use_nested:
        return dict(flat)
    out: dict = {}
    for k, v in flat.items():
        parts = k.split(".")
        cur = out
        for part in parts[:-1]:
            nxt = cur.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[part] = nxt
            cur = nxt
        cur[parts[-1]] = v
    return out


def _iter_locale_project_sources(root: Path, dict_rel: str) -> list[str]:
    rels: list[str] = []
    dict_prefix = dict_rel.rstrip("/")
    for cur_dir, dirs, files in os.walk(root):
        cur_p = Path(cur_dir)
        dirs[:] = sorted(
            d for d in dirs
            if d not in _SKIP_DIRS
            and not d.startswith(".")
            and (cur_p / d).relative_to(root).as_posix() != dict_prefix
        )
        for fn in sorted(files):
            if fn.startswith(".") or fn.endswith(".min.js"):
                continue
            cand = cur_p / fn
            if cand.suffix.lower() not in _LOCALE_SRC_EXTS:
                continue
            rel = cand.relative_to(root).as_posix()
            if rel.startswith(dict_rel + "/"):
                continue
            rels.append(rel)
    return rels


def _read_locales_flat_maps(locale_files: dict[str, Path]) -> tuple[list[str], dict[str, dict[str, str]], list[str]]:
    ordered_locs: list[str] = [p for p in ("en", "zh-Hant", "zh-TW", "zh", "ja") if p in locale_files]
    ordered_locs.extend(loc for loc in sorted(locale_files.keys()) if loc not in ordered_locs)
    flat_maps: dict[str, dict[str, str]] = {}
    all_keys: list[str] = []
    seen_k: set[str] = set()
    for loc in ordered_locs:
        try:
            raw = json.loads(locale_files[loc].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        fmap = _flatten_locale_json(raw if isinstance(raw, dict) else {})
        flat_maps[loc] = fmap
        for k in fmap.keys():
            if k not in seen_k:
                seen_k.add(k)
                all_keys.append(k)
    return ordered_locs, flat_maps, all_keys


def _load_locales_json_dir(info: dict) -> dict:
    locale_files: dict[str, Path] = info.get("locale_files") or {}
    ordered_locs, flat_maps, all_keys = _read_locales_flat_maps(locale_files)
    packs: dict = {
        "shared_ui_zh": {},
        "zh_to_en": {},
        "zh_to_en_patterns": [],
        "policy": {"default_display": "auto", "locales": ordered_locs},
    }
    for loc in ordered_locs:
        packs[f"zh_to_{loc}"] = {k: flat_maps[loc].get(k, "") for k in all_keys}
    if "en" not in flat_maps and ordered_locs:
        packs["zh_to_en"] = dict(packs[f"zh_to_{ordered_locs[0]}"])
    return packs


def _render_locales_json_dir(info: dict, payload: dict) -> list[tuple[str, Path, str | None, str]]:
    locale_files: dict[str, Path] = info.get("locale_files") or {}
    base_dir: Path = info["dict_path"]
    dict_rel: str = info["dict_rel"]
    target_locs: list[str] = list(locale_files.keys())
    pol_locs = (payload.get("policy") or {}).get("locales") if isinstance(payload.get("policy"), dict) else []
    for loc in pol_locs or []:
        s = str(loc).strip()
        if s and _LOCALE_CODE_RE.match(s) and s not in target_locs and isinstance(payload.get(f"zh_to_{s}"), dict):
            target_locs.append(s)
    rendered: list[tuple[str, Path, str | None, str]] = []
    for loc in target_locs:
        fmap = payload.get(f"zh_to_{loc}")
        if not isinstance(fmap, dict):
            continue
        fp = locale_files.get(loc) or (base_dir / f"{loc}.json")
        old_text = fp.read_text(encoding="utf-8") if fp.is_file() else None
        template = None
        if old_text is not None:
            try:
                parsed = json.loads(old_text)
                if isinstance(parsed, dict):
                    template = parsed
            except ValueError:
                template = None
        clean_flat = {str(k).strip(): str(v) for k, v in fmap.items() if str(k).strip()}
        new_obj = _unflatten_locale_json(clean_flat, template)
        new_text = json.dumps(new_obj, ensure_ascii=False, indent=2) + "\n"
        rendered.append((f"{dict_rel}/{loc}.json", fp, old_text, new_text))
    return rendered


def _scan_locales_json_project(root: Path, info: dict) -> tuple[list[dict], int]:
    locale_files: dict[str, Path] = info.get("locale_files") or {}
    ordered_locs, flat_maps, all_keys = _read_locales_flat_maps(locale_files)
    seen_k: set[str] = set(all_keys)
    missing: list[dict] = []
    seen_m: set[tuple[str, str]] = set()
    for k in all_keys:
        for loc in ordered_locs:
            if not str(flat_maps[loc].get(k, "")).strip():
                sig = (k, f"missing-{loc}")
                if sig not in seen_m:
                    seen_m.add(sig)
                    missing.append({
                        "text": k,
                        "source": f"{info['dict_rel']}/{loc}.json",
                        "kind": f"missing-{loc}",
                        "direction": f"locale_{loc}",
                    })
    src_rels = _iter_locale_project_sources(root, info["dict_rel"])
    for rel in src_rels:
        try:
            txt = (root / rel).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in _LOCALE_T_CALL_RE.finditer(txt):
            key = (m.group(1) or m.group(2) or "").strip()
            if len(key) < 2 or key in seen_k or key.endswith("."):
                continue
            if info.get("dict_rel") == "tools/locales" and "." not in key:
                continue
            sig = (key, "missing-key")
            if sig not in seen_m:
                seen_m.add(sig)
                missing.append({"text": key, "source": rel, "kind": "missing-key", "direction": "locale_key"})
        for m in _LOCALE_DATA_I18N_RE.finditer(txt):
            key = (m.group(1) or m.group(2) or "").strip()
            if "." not in key or key in seen_k:
                continue
            sig = (key, "missing-key")
            if sig not in seen_m:
                seen_m.add(sig)
                missing.append({"text": key, "source": rel, "kind": "missing-key", "direction": "locale_key"})
    return missing, len(locale_files) + len(src_rels)


def _scan_missing_ja(packs: dict, missing: list[dict]) -> None:
    en2zh = packs.get("en_to_zh") or {}
    en2ja = packs.get("en_to_ja")
    if not isinstance(en2ja, dict) or not en2ja:
        return
    for en_key, zh_val in en2zh.items():
        k = str(en_key).strip()
        if k and str(zh_val or "").strip() and not str(en2ja.get(en_key) or en2ja.get(k) or "").strip():
            missing.append({"text": k, "source": PACKS_REL, "kind": "missing-ja", "direction": "en_to_ja"})



def detect_project_i18n(target_root: Path = ROOT_DIR, source_mode: str = "") -> dict:
    """Detect whether target_root uses azu_packs, locales_json_dir, or a phrase-table JS/JSON file."""
    root = Path(target_root).resolve()
    sm = str(source_mode or "").strip().lower()
    if sm == "locales":
        loc_dir = _detect_locales_json_dir(root)
        if loc_dir:
            return loc_dir
    packs_p = root / PACKS_REL
    if packs_p.is_file() or root == ROOT_DIR.resolve():
        return {"mode": "azu_packs", "dict_rel": PACKS_REL, "dict_path": packs_p}

    # Priority search for JS files with AZU_I18N_PHRASES_START / END markers
    candidates: list[Path] = []
    seen_c: set[Path] = set()
    for pat in ("src/js/*i18n*.js", "js/*i18n*.js", "tools/*i18n*.js", "src/js/*.js", "js/*.js"):
        for cand in sorted(root.glob(pat)):
            if cand.is_file() and not cand.name.endswith(".min.js") and cand not in seen_c:
                seen_c.add(cand)
                candidates.append(cand)
    for cand in candidates:
        try:
            txt = cand.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if PHRASES_START_MARKER in txt and PHRASES_END_MARKER in txt:
            return {
                "mode": "phrase_table_js",
                "dict_rel": cand.relative_to(root).as_posix(),
                "dict_path": cand,
            }

    # Fallback: standalone phrase-table JSON file
    for rel in ("src/js/i18n_phrases.json", "i18n_phrases.json"):
        jp = root / rel
        if jp.is_file():
            return {"mode": "phrase_table_json", "dict_rel": rel, "dict_path": jp}

    # Standard multi-file locales/*.json directory
    loc_dir = _detect_locales_json_dir(root)
    if loc_dir:
        return loc_dir

    return {"mode": "azu_packs", "dict_rel": PACKS_REL, "dict_path": packs_p}


def _resolve_target_root(target_dir: str | None, wf_root: Path = ROOT_DIR) -> tuple[Path, bool]:
    raw = str(target_dir or "").strip()
    if not raw:
        return Path(wf_root).resolve(), True
    cand = Path(raw).expanduser().resolve()
    if not cand.is_dir():
        raise ValueError(f"Target directory does not exist: {raw}")
    is_builtin = cand == Path(wf_root).resolve()
    return cand, is_builtin


def _extract_phrase_table_from_js(raw_text: str) -> dict:
    s_idx = raw_text.find(PHRASES_START_MARKER)
    e_idx = raw_text.find(PHRASES_END_MARKER, s_idx + len(PHRASES_START_MARKER)) if s_idx != -1 else -1
    if s_idx == -1 or e_idx == -1:
        raise ValueError("Missing AZU_I18N_PHRASES_START / AZU_I18N_PHRASES_END markers.")
    json_str = raw_text[s_idx + len(PHRASES_START_MARKER):e_idx].strip()
    data = json.loads(json_str)
    if not isinstance(data, dict):
        raise ValueError("Phrase table JSON must be an object.")
    return data


def _extract_js_regex_patterns(raw_text: str) -> list[re.Pattern]:
    out: list[re.Pattern] = []
    m = re.search(r"\b(?:const|let|var)\s+PATTERNS\s*=\s*\[", raw_text)
    if not m:
        return out
    block = raw_text[m.end():]
    end_idx = block.find("];")
    if end_idx != -1:
        block = block[:end_idx]
    for pm in _JS_PATTERN_RE.finditer(block):
        try:
            out.append(re.compile(pm.group(1)))
        except re.error:
            continue
    return out


def _phrase_table_to_packs(phrases: dict) -> dict:
    langs: list[str] = ["en"]
    seen_l = {"en"}
    if any(isinstance(v, dict) and "ja" in v for v in phrases.values()):
        langs.append("ja")
        seen_l.add("ja")
    for v in phrases.values():
        if isinstance(v, dict):
            for lk in v.keys():
                code = str(lk).strip()
                if code and code != "zh" and code not in seen_l:
                    seen_l.add(code)
                    langs.append(code)
    packs: dict = {
        "shared_ui_zh": {},
        "zh_to_en": {},
        "zh_to_en_patterns": [],
        "policy": {"default_display": "auto", "locales": ["zh-Hant"] + langs},
    }
    for lang in langs:
        packs[f"zh_to_{lang}"] = {}
    for zh_key, entry in phrases.items():
        k = str(zh_key).strip()
        if not k:
            continue
        emap = entry if isinstance(entry, dict) else {}
        for lang in langs:
            packs[f"zh_to_{lang}"][k] = str(emap.get(lang) or "")
    return packs


def _packs_to_phrase_table(payload: dict) -> dict:
    lang_maps: dict[str, dict] = {}
    ordered_langs: list[str] = []
    for k, v in payload.items():
        if k.startswith("zh_to_") and not k.endswith("_patterns") and isinstance(v, dict):
            lang = k[6:].strip()
            if lang and lang != "zh":
                lang_maps[lang] = v
                ordered_langs.append(lang)
    # Keep deterministic order: en, ja, then remaining in insertion order
    langs: list[str] = []
    for pref in ("en", "ja"):
        if pref in lang_maps:
            langs.append(pref)
    for lang in ordered_langs:
        if lang not in langs:
            langs.append(lang)
    if not langs:
        langs = ["en"]
        lang_maps["en"] = {}

    ordered_keys: list[str] = []
    seen_k: set[str] = set()
    for lang in langs:
        for raw_k in lang_maps.get(lang, {}).keys():
            k = str(raw_k).strip()
            if k and k not in seen_k:
                seen_k.add(k)
                ordered_keys.append(k)

    phrases: dict[str, dict[str, str]] = {}
    for k in ordered_keys:
        entry: dict[str, str] = {}
        for lang in langs:
            val = str(lang_maps.get(lang, {}).get(k) or "")
            if val or lang in ("en", "ja"):
                entry[lang] = val
        phrases[k] = entry
    return phrases


def _render_phrase_table_js(old_text: str, phrases: dict) -> str:
    s_idx = old_text.find(PHRASES_START_MARKER)
    e_idx = old_text.find(PHRASES_END_MARKER, s_idx + len(PHRASES_START_MARKER)) if s_idx != -1 else -1
    if s_idx == -1 or e_idx == -1:
        raise ValueError("Missing AZU_I18N_PHRASES_START / AZU_I18N_PHRASES_END markers.")
    line_start = old_text.rfind("\n", 0, s_idx) + 1
    indent_m = re.match(r"[ \t]*", old_text[line_start:s_idx])
    indent = indent_m.group(0) if indent_m else ""
    json_lines = json.dumps(phrases, ensure_ascii=False, indent=2).splitlines()
    formatted = json_lines[0] + "\n" + "\n".join(indent + ln for ln in json_lines[1:])
    return old_text[:s_idx] + f"{PHRASES_START_MARKER} {formatted} {PHRASES_END_MARKER}" + old_text[e_idx + len(PHRASES_END_MARKER):]


def _iter_phrase_project_sources(root: Path, dict_rel: str) -> tuple[list[str], list[str]]:
    """Return (html_rels, js_rels) for a phrase-table frontend project."""
    html_rels: list[str] = []
    top_htmls = sorted(cand.relative_to(root).as_posix() for cand in root.glob("*.html") if cand.is_file())
    if len(top_htmls) > 1 and "index.html" in top_htmls:
        top_htmls = [h for h in top_htmls if h != "index.html"]
    html_rels.extend(top_htmls)

    js_rels: list[str] = []
    for sub in ("src/js", "js"):
        sub_dir = root / sub
        if not sub_dir.is_dir():
            continue
        for cand in sorted(sub_dir.rglob("*.js")):
            if any(part in _SKIP_DIRS or part.startswith(".") for part in cand.parts):
                continue
            if cand.name.endswith(".min.js"):
                continue
            rel = cand.relative_to(root).as_posix()
            if rel == dict_rel:
                continue
            js_rels.append(rel)
    return html_rels, js_rels


def load_packs(wf_root: Path = ROOT_DIR, source_mode: str = "") -> dict:
    info = detect_project_i18n(wf_root, source_mode=source_mode)
    if info["mode"] == "phrase_table_js":
        raw = info["dict_path"].read_text(encoding="utf-8")
        return _phrase_table_to_packs(_extract_phrase_table_from_js(raw))
    if info["mode"] == "phrase_table_json":
        data = json.loads(info["dict_path"].read_text(encoding="utf-8"))
        return _phrase_table_to_packs(data if isinstance(data, dict) else {})
    if info["mode"] == "locales_json_dir":
        return _load_locales_json_dir(info)
    p = info["dict_path"]
    if not p.is_file():
        return {"shared_ui_zh": {}, "zh_to_en": {}, "zh_to_en_patterns": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("shared_ui_zh", {})
            data.setdefault("zh_to_en", {})
            data.setdefault("zh_to_en_patterns", [])
            return data
    except (OSError, ValueError):
        pass
    return {"shared_ui_zh": {}, "zh_to_en": {}, "zh_to_en_patterns": []}


def _compile_patterns(raw_patterns: list) -> list[tuple[re.Pattern, str, str]]:
    out = []
    for pair in raw_patterns or []:
        if isinstance(pair, (list, tuple)) and len(pair) >= 2 and (pair[1] or (len(pair) > 2 and pair[2] == "zh")):
            try:
                rep = re.sub(r"\$(\d+)", r"\\\1", str(pair[1]))
                mode = str(pair[2]) if len(pair) > 2 and pair[2] in ("en", "zh") else "en"
                out.append((re.compile(str(pair[0])), rep, mode))
            except re.error:
                continue
    return out


def _is_covered(text: str, zh2en: dict, patterns: list) -> bool:
    t = text.strip()
    if not t or not CJK_RE.search(t):
        return True
    if t in ("\u7e41\u9ad4\u4e2d\u6587", "\u65e5\u672c\u8a9e", "\u7e41"):
        return True
    if zh2en.get(t) and zh2en[t] != t:
        return True
    m = re.match(r"^\[\d+\]\s+(.+)$", t)
    if m and zh2en.get(m.group(1)):
        return True
    cur = t
    for item in patterns:
        if isinstance(item, tuple):
            pat, rep, mode = item
            if mode == "zh" and pat.search(cur):
                return True
            if pat.search(cur):
                try:
                    cur = pat.sub(rep, cur)
                except re.error:
                    return True
        elif item.search(cur):
            return True
    return not CJK_RE.search(cur)


# The application runs on the Python standard library. Scan all non-comment,
# non-dictionary JS string/template literals and HTML markup without evaluating scripts.
_UI_ATTRS = {"placeholder", "title", "label", "aria-label", "alt", "data-tooltip"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_REGEX_PREV = set("(=,:;[!&|?{}+-*~^%<>")
_REGEX_KW = {"return", "case", "throw", "in", "of", "typeof", "void", "delete", "new", "else", "do"}
_SKIP_BLOCK_RE = re.compile(
    r"(?:\b(?:const|let|var)\s+\w*I18N\w*\s*=\s*\{"
    r"|\bazuRegisterPageMessages\s*\("
    r"|\bconsole\.(?:log|warn|error|info|debug)\s*\("
    r"|\bnew\s+RegExp\s*\()"
)
_ATTR_FRAG_RE = re.compile(r'''\b(?:placeholder|title|label|aria-label|alt|data-tooltip)\s*=\s*(?:"([^"\n]+)"|'([^'\n]+)')''')
_EN_UI_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_EN_TOAST_CALL_RE = re.compile(
    r"""\b(?:toast|showToast|showSyncBanner|azuToast|alert|confirm)\s*\(\s*(?:[A-Za-z0-9_.]+\s*\|\|\s*)?["']([A-Za-z][^"'\n]{2,})["']"""
)
_EN_ALLOWED_ATTR_TOKENS = {
    "language", "github", "discord", "pypi", "json", "yaml", "utf-8", "html", "css", "js", "svg",
    "url", "cli", "api", "exif", "webp", "sha-256", "pwa", "toc", "main", "azustock",
    "site live preview", "azu-workflows", "azuworkflows", "close",
}


def _is_hardcoded_en_ui(text: str, kind: str, en_covered: set[str]) -> bool:
    t = text.strip()
    if not t or CJK_RE.search(t) or not _EN_UI_WORD_RE.search(t):
        return False
    if kind == "placeholder":
        return False
    low = t.lower()
    if low in _EN_ALLOWED_ATTR_TOKENS:
        return False
    if low.startswith(("http://", "https://", "/", "api/", "ex:", "azu", "tools/", "scripts/", "#")):
        return False
    if t in en_covered:
        return False
    # Ignore pure technical identifiers (snake_case, kebab-case, UPPER_SNAKE, camelCase single token)
    if " " not in t and (
        "_" in t or "-" in t or "." in t or "/" in t or t.isupper() or (t[0].islower() and any(c.isupper() for c in t))
    ):
        return False
    return True


class _MarkupScanner(HTMLParser):
    def __init__(self, emit, script=None):
        super().__init__(convert_charrefs=True)
        self.emit = emit
        self.script = script
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        ignore = (self.stack and self.stack[-1][1]) or attrs.get("translate") == "no"
        if not ignore:
            for key in _UI_ATTRS:
                if attrs.get(key):
                    self.emit(attrs[key], key)
        if tag not in _VOID_TAGS:
            self.stack.append((tag, bool(ignore or "data-i18n" in attrs or tag in {"style", "code", "textarea"})))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        tag, skip = self.stack[-1] if self.stack else ("", False)
        if skip:
            return
        if tag == "script":
            if self.script:
                self.script(data)
        else:
            self.emit(data, "text")


def _extract_balanced_template(js: str, start: int) -> tuple[str, list[str], int]:
    """Extract a JS backtick template literal with nested ${...} expressions."""
    n = len(js)
    i = start + 1
    out: list[str] = []
    exprs: list[str] = []
    while i < n:
        ch = js[i]
        if ch == "\\" and i + 1 < n:
            out.append(js[i:i + 2])
            i += 2
            continue
        if ch == "`":
            return "".join(out), exprs, i + 1
        if ch == "$" and i + 1 < n and js[i + 1] == "{":
            depth = 1
            j = i + 2
            in_q = ""
            while j < n and depth > 0:
                c = js[j]
                if in_q:
                    if c == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if c == in_q:
                        in_q = ""
                else:
                    if c == "`":
                        _, _, j = _extract_balanced_template(js, j)
                        continue
                    if c in ("'", '"'):
                        in_q = c
                    elif c == "{":
                        depth += 1
                    elif c == "}":
                        depth -= 1
                j += 1
            expr_body = js[i + 2:j - 1]
            exprs.append(expr_body)
            if "{" in expr_body or "}" in expr_body or "\n" in expr_body or len(expr_body) > 32:
                out.append("${expr}")
            else:
                out.append("${" + expr_body + "}")
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out), exprs, n


def _skip_js_comment(js: str, i: int) -> int:
    """If js[i:] starts a // or /* */ comment, return the index after it; else i."""
    n = len(js)
    if js[i] == "/" and i + 1 < n:
        if js[i + 1] == "/":
            nl = js.find("\n", i + 2)
            return n if nl == -1 else nl + 1
        if js[i + 1] == "*":
            end = js.find("*/", i + 2)
            return n if end == -1 else end + 2
    return i


def _scan_js_quoted(js: str, i: int) -> tuple[str | None, int]:
    """Scan a single- or double-quoted JS string starting at i; return (content_or_None, next_idx)."""
    n = len(js)
    q = js[i]
    j = i + 1
    while j < n:
        if js[j] == "\\" and j + 1 < n:
            j += 2
            continue
        if js[j] in (q, "\n"):
            break
        j += 1
    if j < n and js[j] == q:
        return js[i + 1:j], j + 1
    return None, j + 1


def _skip_balanced_group(js: str, open_pos: int) -> int:
    """Skip a balanced {...} or (...) block in JS, respecting strings and comments."""
    n = len(js)
    open_ch = js[open_pos]
    close_ch = "}" if open_ch == "{" else ")"
    depth = 1
    i = open_pos + 1
    while i < n and depth > 0:
        nxt = _skip_js_comment(js, i)
        if nxt != i:
            i = nxt
            continue
        ch = js[i]
        if ch == "`":
            _, _, i = _extract_balanced_template(js, i)
            continue
        if ch in ("'", '"'):
            _, i = _scan_js_quoted(js, i)
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
        i += 1
    return i


def _iter_js_literals(js: str):
    """Yield (text, plus_before, plus_after) for all JS string/template literals."""
    n = len(js)
    i = 0
    last_sig = ""
    last_word = ""
    while i < n:
        ch = js[i]
        if ch.isspace():
            i += 1
            continue
        nxt = _skip_js_comment(js, i)
        if nxt != i:
            i = nxt
            continue
        if ch == "/" and (last_sig in _REGEX_PREV or last_word in _REGEX_KW or not last_sig):
            j = i + 1
            in_cls = False
            while j < n:
                c = js[j]
                if c == "\\" and j + 1 < n:
                    j += 2
                    continue
                if c == "[":
                    in_cls = True
                elif c == "]":
                    in_cls = False
                elif c == "/" and not in_cls:
                    j += 1
                    while j < n and js[j].isalpha():
                        j += 1
                    break
                elif c == "\n":
                    break
                j += 1
            i, last_sig, last_word = j, ")", ""
            continue
        if ch.isalpha() or ch in ("_", "$"):
            bm = _SKIP_BLOCK_RE.match(js, i)
            if bm:
                i = _skip_balanced_group(js, bm.end() - 1)
                last_sig, last_word = ")", ""
                continue
            j = i + 1
            while j < n and (js[j].isalnum() or js[j] in ("_", "$")):
                j += 1
            last_word, last_sig, i = js[i:j], "id", j
            continue
        if ch in ("'", '"'):
            plus_before = last_sig == "+"
            lit, nxt = _scan_js_quoted(js, i)
            if lit is not None:
                yield lit, plus_before, js[nxt:nxt + 10].lstrip().startswith("+")
            i, last_sig, last_word = nxt, ")", ""
            continue
        if ch == "`":
            plus_before = last_sig == "+"
            body, exprs, nxt = _extract_balanced_template(js, i)
            yield body, plus_before, js[nxt:nxt + 10].lstrip().startswith("+")
            for ex in exprs:
                yield from _iter_js_literals(ex)
            i, last_sig, last_word = nxt, ")", ""
            continue
        last_sig, last_word, i = ch, "", i + 1


_JS_ESC_MAP = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", "'": "'", '"': '"', "`": "`"}
_JS_ESC_RE = re.compile(r'''\\(?:u([0-9a-fA-F]{4})|([nrt\\'"`]))''')
_PAGE_MSG_CALL_RE = re.compile(r"\bazuRegisterPageMessages\s*\(")
_PAGE_MSG_PAIR_RE = re.compile(r'''\[\s*(?:"((?:\\.|[^"\\\n])+)"|'((?:\\.|[^'\\\n])+)')\s*,\s*(?:"((?:\\.|[^"\\\n])+)"|'((?:\\.|[^'\\\n])+)')''')


def _unescape_js(raw: str) -> str:
    def _rep(m: re.Match) -> str:
        if m.group(1):
            return chr(int(m.group(1), 16))
        return _JS_ESC_MAP.get(m.group(2), m.group(0))
    return _JS_ESC_RE.sub(_rep, raw)


def _extract_page_message_pairs(js: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for m in _PAGE_MSG_CALL_RE.finditer(js):
        end = _skip_balanced_group(js, m.end() - 1)
        block = js[m.end():end]
        for pm in _PAGE_MSG_PAIR_RE.finditer(block):
            zh = _unescape_js(pm.group(1) or pm.group(2) or "").strip()
            en = _unescape_js(pm.group(3) or pm.group(4) or "").strip()
            if zh and en and zh != en:
                pairs.append((zh, en))
    return pairs


def _extract_page_messages(js: str) -> set[str]:
    return {zh for zh, _ in _extract_page_message_pairs(js)}


def _extract_page_en_messages(js: str) -> set[str]:
    return {en for _, en in _extract_page_message_pairs(js)}


_EN_TR_FN_NAMES = {"tr", "_tr", "_ghTr", "hubTr", "tx", "azuTranslateText"}


def _scan_en_tr_calls(js: str, emit) -> None:
    """Extract English string literals passed to translation helpers (tr, _ghTr, azuTranslateText, etc.)."""
    n = len(js)
    i = 0
    while i < n:
        nxt = _skip_js_comment(js, i)
        if nxt != i:
            i = nxt
            continue
        ch = js[i]
        if ch in ("'", '"'):
            _, i = _scan_js_quoted(js, i)
            continue
        if ch == "`":
            _, exprs, i = _extract_balanced_template(js, i)
            for ex in exprs:
                _scan_en_tr_calls(ex, emit)
            continue
        if ch.isalpha() or ch in ("_", "$"):
            j = i + 1
            while j < n and (js[j].isalnum() or js[j] in ("_", "$")):
                j += 1
            ident = js[i:j]
            i = j
            if ident in _EN_TR_FN_NAMES:
                k = i
                while k < n and js[k].isspace():
                    k += 1
                if k < n and js[k] == "(":
                    k += 1
                    while k < n and js[k].isspace():
                        k += 1
                    if k < n and js[k] in ("'", '"'):
                        lit, after_q = _scan_js_quoted(js, k)
                        if lit is not None:
                            text = _unescape_js(lit).strip()
                            if text and not CJK_RE.search(text):
                                emit(text, "hardcoded-en tr")
                        i = after_q
                        continue
            continue
        i += 1


_BILINGUAL_SEARCH_KEYS_RE = re.compile(r"\bkeys\s*:\s*['\"][^'\"\n]*['\"]")
_ADD_BTN_ACT_KEYS_RE = re.compile(r"(\baddBtnAct\s*\(\s*[^,]+,[^,]+,[^,]+,\s*)['\"][^'\"\n]*['\"]")
_AZU_T_HEAD_RE = re.compile(r"""\bazuT\s*\(\s*['"][a-z0-9_]+(?:\.[a-z0-9_]+)+['"]\s*,\s*""")


def _strip_azu_t_fallbacks(js: str) -> str:
    """Replace fallback string literals in azuT(key, [paramsObj,] 'fallback') with '' even when paramsObj contains nested {}."""
    out = []
    pos = 0
    n = len(js)
    for m in _AZU_T_HEAD_RE.finditer(js):
        if m.start() < pos:
            continue
        i = m.end()
        if i < n and js[i] == '{':
            depth = 1
            j = i + 1
            in_q = None
            while j < n and depth > 0:
                ch = js[j]
                if in_q:
                    if ch == '\\':
                        j += 2
                        continue
                    if ch == in_q:
                        in_q = None
                    j += 1
                    continue
                if ch in ("'", '"', '`'):
                    in_q = ch
                elif ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                j += 1
            while j < n and js[j] in ' \t\r\n':
                j += 1
            if j < n and js[j] == ',':
                j += 1
                while j < n and js[j] in ' \t\r\n':
                    j += 1
                i = j
        if i < n and js[i] in ("'", '"'):
            q = js[i]
            j = i + 1
            while j < n:
                if js[j] == '\\':
                    j += 2
                    continue
                if js[j] == q:
                    j += 1
                    break
                if js[j] == '\n':
                    break
                j += 1
            if j <= n and js[j - 1] == q:
                out.append(js[pos:i])
                out.append("''")
                pos = j
    out.append(js[pos:])
    return ''.join(out)


def _scan_script(js: str, emit) -> None:
    page_covered = _extract_page_messages(js)
    js_clean = _strip_azu_t_fallbacks(
        _ADD_BTN_ACT_KEYS_RE.sub(r"\1''", _BILINGUAL_SEARCH_KEYS_RE.sub("keys: ''", js)),
    )
    for raw, plus_before, plus_after in _iter_js_literals(js_clean):
        text = _unescape_js(raw)
        if not CJK_RE.search(text):
            continue
        if "<" in text and ">" in text:
            _MarkupScanner(emit).feed(text)
            continue
        attr_hits = [m.group(1) or m.group(2) for m in _ATTR_FRAG_RE.finditer(text)]
        if attr_hits:
            for val in attr_hits:
                if CJK_RE.search(val) and val.strip() not in page_covered:
                    emit(val, "script")
            continue
        if plus_before and plus_after:
            text = "${expr} " + text.strip() + " ${expr}"
        elif plus_before:
            text = "${expr} " + text.lstrip()
        elif plus_after:
            text = text.rstrip() + " ${expr}"
        if text.strip() in page_covered:
            continue
        emit(text, "script")


def _scan_phrase_table_project(root: Path, info: dict) -> tuple[list[dict], int]:
    packs = load_packs(root)
    zh2en = packs.get("zh_to_en") or {}
    patterns: list = []
    if info["mode"] == "phrase_table_js" and info["dict_path"].is_file():
        patterns = _extract_js_regex_patterns(info["dict_path"].read_text(encoding="utf-8", errors="ignore"))
    seen: set[str] = set()
    missing: list[dict] = []

    def _add(text: str, source: str, kind: str) -> None:
        t = text.strip()
        if not t or t in seen or not CJK_RE.search(t):
            return
        seen.add(t)
        example = re.sub(r"\$\{[^{}]*\}", "1", t) if "${" in t else t
        if _is_covered(example, zh2en, patterns):
            return
        missing.append({"text": t, "source": source, "kind": kind})

    html_rels, js_rels = _iter_phrase_project_sources(root, info["dict_rel"])
    for rel in html_rels:
        p = root / rel
        if not p.is_file():
            continue
        html = tool_runtime.read_html_bundle(p, wf_root=root)
        _MarkupScanner(
            lambda tx, kd, _rel=rel: _add(tx, _rel, kd),
            lambda js, _rel=rel: _scan_script(js, lambda tx, kd: _add(tx, _rel, kd)),
        ).feed(html)
    for rel in js_rels:
        p = root / rel
        if not p.is_file():
            continue
        _scan_script(p.read_text(encoding="utf-8", errors="ignore"), lambda tx, kd, _rel=rel: _add(tx, _rel, kd))
    zh2ja = packs.get("zh_to_ja")
    if isinstance(zh2ja, dict) and zh2ja:
        for zh_k, en_v in zh2en.items():
            k = str(zh_k).strip()
            if k and str(en_v or "").strip() and not str(zh2ja.get(k, "")).strip():
                missing.append({"text": k, "source": info["dict_rel"], "kind": "missing-ja", "direction": "zh_to_ja"})
    return missing, len(html_rels) + len(js_rels)


def _scan_project_js_files(root: Path, add_zh, add_en) -> None:
    shared_js_rels = ("tools/shared_ui.js", "tools/shared_ui_widgets.js", "tools/shared_ui_layout.js", "tools/shared_ui_modals.js", "tools/diff_ui.js")
    for rel in shared_js_rels:
        p = root / rel
        if p.is_file():
            js_txt = p.read_text(encoding="utf-8")
            _scan_script(js_txt, lambda text, kind, _rel=rel: add_zh(text, _rel, kind))
            _scan_en_tr_calls(js_txt, lambda text, kind, _rel=rel: add_en(text, _rel, kind))
    for base_sub in ("tools", "scripts"):
        sub_dir = root / base_sub
        if not sub_dir.is_dir():
            continue
        for cand in sorted(sub_dir.rglob("*.js")):
            if any(part.startswith(".") or part == "node_modules" for part in cand.parts) or cand.name.endswith(".min.js"):
                continue
            rel = cand.relative_to(root).as_posix()
            if rel in shared_js_rels:
                continue
            js_txt = cand.read_text(encoding="utf-8", errors="ignore")
            if "_assets/" in rel or "/assets/" in rel:
                _scan_script(js_txt, lambda text, kind, _rel=rel: add_zh(text, _rel, kind))
            _scan_en_tr_calls(js_txt, lambda text, kind, _rel=rel: add_en(text, _rel, kind))


def _scan_project_hub_injected(root: Path, add_zh, add_en) -> None:
    for cfg_rel in (".azuworkflows/hub_config.json", ".azuworkflows/.azu_versions.json", "tools/hub_config.json", "tools/.azu_versions.json"):
        hc_path = root / cfg_rel
        if not hc_path.is_file():
            continue
        try:
            hc = json.loads(hc_path.read_text(encoding="utf-8"))
            def _walk(obj, _rel=cfg_rel):
                if isinstance(obj, dict):
                    for v in obj.values():
                        _walk(v, _rel)
                elif isinstance(obj, list):
                    for v in obj:
                        _walk(v, _rel)
                elif isinstance(obj, str) and CJK_RE.search(obj):
                    add_zh(obj, _rel, "config")
            _walk(hc)
        except (OSError, ValueError):
            pass
    ph_rel = "tools/project_hub.py"
    ph_path = root / ph_rel
    if not ph_path.is_file():
        return
    try:
        ph_tree = ast.parse(ph_path.read_text(encoding="utf-8"))
        for node in ast.walk(ph_tree):
            if not isinstance(node, ast.Dict):
                continue
            for k_node, v_node in zip(node.keys, node.values):
                if (
                    isinstance(k_node, ast.Constant)
                    and k_node.value in ("name", "desc")
                    and isinstance(v_node, ast.Constant)
                    and isinstance(v_node.value, str)
                ):
                    val = v_node.value.strip()
                    if CJK_RE.search(val):
                        add_zh(val, ph_rel, f"project_hub {k_node.value}")
                    else:
                        add_en(val, ph_rel, f"project_hub {k_node.value}")
    except (OSError, SyntaxError):
        pass


def _collect_scan_html_rels(root: Path) -> list[str]:
    html_rels = list(SCAN_HTML_FILES)
    seen_rels = set(html_rels)
    for base_sub in ("tools", "scripts"):
        sub_dir = root / base_sub
        if not sub_dir.is_dir():
            continue
        for cand in sorted(sub_dir.rglob("*.html")):
            if any(part.startswith(".") or part == "node_modules" for part in cand.parts):
                continue
            rel_s = cand.relative_to(root).as_posix()
            if rel_s not in seen_rels:
                seen_rels.add(rel_s)
                html_rels.append(rel_s)
    return html_rels


def _build_en_coverage(packs: dict) -> tuple[set[str], list[re.Pattern]]:
    en_covered: set[str] = set((packs.get("en_to_zh") or {}).keys())
    en_template_pats: list[re.Pattern] = []
    for pair in packs.get("shared_lib_messages") or []:
        if not (isinstance(pair, (list, tuple)) and len(pair) >= 2):
            continue
        en_s = str(pair[1]).strip()
        if en_s:
            en_covered.add(en_s)
        if "{" in en_s:
            pat_s = re.sub(r"\\\{\d+\\\}", ".+", re.escape(en_s))
            try:
                en_template_pats.append(re.compile("^" + pat_s + "$"))
            except re.error:
                pass
    for v in (packs.get("shared_ui_zh") or {}).keys():
        en_covered.add(str(v).strip())
    return en_covered, en_template_pats


def _scan_single_html_file(root: Path, rel: str, en_covered: set[str], add_zh, add_en) -> None:
    p = root / rel
    if not p.is_file():
        return
    html = p.read_text(encoding="utf-8", errors="ignore")
    html_no_script = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", html, flags=re.S | re.I)
    is_cjk_page = bool(CJK_RE.search(html_no_script))
    page_en_covered = set(en_covered)
    for js_m in re.finditer(r"<script\b[^>]*>(.*?)</script>", html, re.S | re.I):
        js_body = js_m.group(1)
        page_en_covered.update(_extract_page_en_messages(js_body))
        if is_cjk_page:
            for m in _EN_TOAST_CALL_RE.finditer(js_body):
                val = m.group(1).strip()
                if val not in page_en_covered:
                    add_en(val, rel, "hardcoded-en toast", page_en_covered)
        _scan_en_tr_calls(js_body, lambda tx, kd: add_en(tx, rel, kd, page_en_covered))

    ui_non_placeholder = _UI_ATTRS - {"placeholder"}

    def _emit_html(text: str, kind: str) -> None:
        if CJK_RE.search(text):
            add_zh(text, rel, kind)
        elif is_cjk_page and kind in ui_non_placeholder:
            if text.strip() not in page_en_covered:
                add_en(text, rel, "hardcoded-en " + kind, page_en_covered)
        elif (not is_cjk_page) and kind in ({"text"} | ui_non_placeholder):
            norm = " ".join(text.split())
            if norm and norm not in page_en_covered:
                add_en(norm, rel, "hardcoded-en " + kind, page_en_covered)

    _MarkupScanner(_emit_html, lambda js: _scan_script(js, lambda tx, kd: add_zh(tx, rel, kd))).feed(html)


def _scan_scaffolder_templates(root: Path, add_zh) -> None:
    rel = "tools/tool_scaffolder.py"
    template_file = root / rel
    if not template_file.is_file():
        return
    # Read string literals from the generator; never execute it during a scan.
    tree = ast.parse(template_file.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("<!DOCTYPE html>"):
            emit = lambda text, kind: add_zh(text, rel, "template " + kind)
            _MarkupScanner(emit, lambda js: _scan_script(js, emit)).feed(node.value)


def scan_untranslated(wf_root: Path = ROOT_DIR) -> list[dict]:
    root = Path(wf_root)
    info = detect_project_i18n(root)
    if info["mode"] in ("phrase_table_js", "phrase_table_json"):
        return _scan_phrase_table_project(root, info)[0]
    if info["mode"] == "locales_json_dir":
        return _scan_locales_json_project(root, info)[0]

    packs = load_packs(root)
    zh2en = packs.get("zh_to_en") or {}
    fixed_phrases = (packs.get("display_defaults") or {}).get("phrases", {})
    patterns = _compile_patterns(packs.get("zh_to_en_patterns") or [])
    en_covered, en_template_pats = _build_en_coverage(packs)
    seen: set[str] = set()
    missing: list[dict] = []

    def _add(text: str, source: str, kind: str) -> None:
        t = text.strip()
        if not t or t in seen:
            return
        seen.add(t)
        example = re.sub(r"\$\{[^{}]*\}", "1", t) if "${" in t else t
        if example in fixed_phrases or _is_covered(example, zh2en, patterns):
            return
        missing.append({"text": t, "source": source, "kind": kind, "direction": "zh_to_en"})

    def _add_en(text: str, source: str, kind: str, page_cov: set[str] | None = None) -> None:
        t = " ".join(text.split())
        cov = page_cov if page_cov is not None else en_covered
        if not t or t in seen or not _is_hardcoded_en_ui(t, kind, cov):
            return
        if any(ep.match(t) for ep in en_template_pats):
            return
        seen.add(t)
        missing.append({"text": t, "source": source, "kind": kind, "direction": "en_to_zh"})

    for rel in _collect_scan_html_rels(root):
        _scan_single_html_file(root, rel, en_covered, _add, _add_en)
    _scan_project_js_files(root, _add, _add_en)
    _scan_scaffolder_templates(root, _add)
    _scan_project_hub_injected(root, _add, _add_en)
    _scan_missing_ja(packs, missing)
    return missing


def _normalize_zh_to_en_patterns(raw_pats: list) -> list:
    clean_pats = []
    for pair in raw_pats:
        if not (isinstance(pair, (list, tuple)) and len(pair) >= 2):
            continue
        pat_s, rep_s = str(pair[0]).strip(), str(pair[1])
        if not pat_s and not rep_s.strip():
            raise ValueError("At least one language value must be non-empty.")
        if not pat_s:
            continue
        re.compile(pat_s)  # validate regex
        entry = [pat_s, rep_s]
        if len(pair) > 2 and pair[2] in ("en", "zh"):
            if pair[2] == "en" and not rep_s:
                raise ValueError("Enter an English replacement before selecting English.")
            entry.append(pair[2])
        clean_pats.append(entry)
    return clean_pats


def _normalize_extra_patterns(extra_v: list) -> list:
    extra_pats = []
    for pair in extra_v:
        if isinstance(pair, (list, tuple)) and len(pair) >= 2 and str(pair[0]).strip():
            re.compile(str(pair[0]))
            extra_pats.append([str(x) for x in pair[:3]])
    return extra_pats


def _normalize_extra_pack_fields(payload: dict, clean: dict) -> None:
    """Preserve extensible locale maps (e.g. shared_ui_ja, en_to_ja, en_to_<lang>, and legacy zh_to_<lang>)."""
    for extra_k, extra_v in payload.items():
        if extra_k in clean or extra_k in ("display_defaults", "policy"):
            continue
        if extra_k.startswith("shared_ui_") and isinstance(extra_v, dict):
            clean[extra_k] = {str(k).strip(): str(v) for k, v in extra_v.items() if str(k).strip()}
        elif extra_k.startswith("zh_to_") and extra_k.endswith("_patterns") and isinstance(extra_v, list):
            clean[extra_k] = _normalize_extra_patterns(extra_v)
        elif extra_k.startswith(("zh_to_", "en_to_")) and isinstance(extra_v, dict):
            clean[extra_k] = {str(k): str(v) for k, v in extra_v.items() if str(k).strip()}
        elif extra_k == "wizard_messages" and isinstance(extra_v, dict):
            clean[extra_k] = {
                str(loc).strip(): {str(k): str(v) for k, v in mp.items() if str(k).strip()}
                for loc, mp in extra_v.items()
                if str(loc).strip() and isinstance(mp, dict)
            }
        elif extra_k.endswith("_messages") and isinstance(extra_v, list):
            clean[extra_k] = [
                [str(x) for x in row[:3]]
                for row in extra_v
                if isinstance(row, (list, tuple)) and len(row) == 3
            ]


def _normalize_pack_policy(policy) -> dict | None:
    if not isinstance(policy, dict):
        return None
    mode = str(policy.get("default_display") or "auto").strip()
    if mode != "auto" and not re.fullmatch(r"[A-Za-z0-9_-]{2,16}", mode):
        raise ValueError("Invalid unified display mode.")
    clean_policy: dict = {"default_display": mode}
    for key in ("locales", "planned_locales"):
        if isinstance(policy.get(key), list):
            clean_policy[key] = [str(x).strip() for x in policy[key] if str(x).strip()]
    if clean_policy in ({"default_display": "auto"}, {"default_display": "auto", "locales": ["en", "zh-Hant", "ja"]}):
        return None
    return clean_policy


def _normalize_display_defaults(defaults, clean: dict) -> None:
    if not isinstance(defaults, dict):
        raise ValueError("Invalid display defaults.")
    all_shared_keys: dict = {}
    for k, v in clean.items():
        if k.startswith("shared_ui_") and isinstance(v, dict):
            all_shared_keys.update(v)
    for group, allowed in (("phrases", clean["zh_to_en"]), ("shared", all_shared_keys)):
        choices = defaults.get(group, {})
        if not isinstance(choices, dict):
            raise ValueError("Invalid display defaults.")
        selected = {k: lang for k, lang in choices.items() if k in allowed and lang in ("zh", "en", "ja")}
        if group == "phrases" and any(lang == "en" and not allowed[k] for k, lang in selected.items()):
            raise ValueError("Enter an English translation before selecting English.")
        if selected:
            clean.setdefault("display_defaults", {})[group] = selected


def _normalize_packs(payload: dict) -> dict:
    shared = payload.get("shared_ui_zh") if isinstance(payload.get("shared_ui_zh"), dict) else {}
    zh2en = payload.get("zh_to_en") if isinstance(payload.get("zh_to_en"), dict) else {}
    raw_pats = payload.get("zh_to_en_patterns") if isinstance(payload.get("zh_to_en_patterns"), list) else []
    clean = {
        "shared_ui_zh": {str(k).strip(): str(v) for k, v in shared.items() if str(k).strip()},
        "zh_to_en": {str(k).strip(): str(v) for k, v in zh2en.items() if str(k).strip()},
        "zh_to_en_patterns": _normalize_zh_to_en_patterns(raw_pats),
    }
    _normalize_extra_pack_fields(payload, clean)
    clean_policy = _normalize_pack_policy(payload.get("policy"))
    if clean_policy is not None:
        clean["policy"] = clean_policy
    _normalize_display_defaults(payload.get("display_defaults") or {}, clean)
    return clean


def preview_save_packs(payload: dict, wf_root: Path = ROOT_DIR, source_mode: str = "") -> dict:
    root = Path(wf_root)
    info = detect_project_i18n(root, source_mode=source_mode)
    p = info["dict_path"]
    old_text = p.read_text(encoding="utf-8") if p.is_file() else None
    if info["mode"] == "phrase_table_js":
        phrases = _packs_to_phrase_table(payload)
        if old_text is None:
            raise ValueError(f"Dictionary file not found: {info['dict_rel']}")
        new_text = _render_phrase_table_js(old_text, phrases)
        diff = diff_utils.build_unified_diff(old_text, new_text, info["dict_rel"])
        return {"ok": True, "diff": diff, "files": [diff] if diff["has_changes"] else []}
    if info["mode"] == "phrase_table_json":
        phrases = _packs_to_phrase_table(payload)
        new_text = json.dumps(phrases, ensure_ascii=False, indent=2) + "\n"
        diff = diff_utils.build_unified_diff(old_text, new_text, info["dict_rel"])
        return {"ok": True, "diff": diff, "files": [diff] if diff["has_changes"] else []}
    if info["mode"] == "locales_json_dir":
        diffs = []
        for rel_p, _fp, old_t, new_t in _render_locales_json_dir(info, payload):
            d = diff_utils.build_unified_diff(old_t, new_t, rel_p)
            if d["has_changes"]:
                diffs.append(d)
        return {"ok": True, "diff": diffs[0] if diffs else {"has_changes": False}, "files": diffs}
    clean = _normalize_packs(payload)
    new_text = json.dumps(clean, ensure_ascii=False, indent=2) + "\n"
    diff = diff_utils.build_unified_diff(old_text, new_text, PACKS_REL)
    return {"ok": True, "diff": diff, "files": [diff] if diff["has_changes"] else []}


def save_packs(payload: dict, wf_root: Path = ROOT_DIR, source_mode: str = "") -> dict:
    root = Path(wf_root)
    info = detect_project_i18n(root, source_mode=source_mode)
    p = info["dict_path"]
    if info["mode"] == "locales_json_dir":
        store = backup_store.BackupStore(root / ".azu-backups", "i18n_locales", max_backups=5)
        written, last_bak = [], ""
        for rel_p, fp, old_t, new_t in _render_locales_json_dir(info, payload):
            if old_t == new_t:
                continue
            bpath = store.create(fp) if fp.is_file() else None
            if bpath:
                last_bak = bpath.relative_to(root).as_posix()
            json_utils.atomic_write_text(fp, new_t)
            written.append(rel_p)
        return {
            "ok": True,
            "path": info["dict_rel"],
            "files": written,
            "backup": last_bak,
            "counts": {"zh_to_en": len(payload.get("zh_to_en") or {}), "zh_to_en_patterns": 0, "shared_ui_zh": 0},
        }
    if info["mode"] in ("phrase_table_js", "phrase_table_json"):
        phrases = _packs_to_phrase_table(payload)
        if info["mode"] == "phrase_table_js":
            if not p.is_file():
                raise ValueError(f"Dictionary file not found: {info['dict_rel']}")
            new_text = _render_phrase_table_js(p.read_text(encoding="utf-8"), phrases)
        else:
            new_text = json.dumps(phrases, ensure_ascii=False, indent=2) + "\n"
        store = backup_store.BackupStore(root / ".azu-backups", "i18n_phrases", max_backups=5)
        bpath = store.create(p)
        backup_rel = bpath.relative_to(root).as_posix() if bpath else ""
        json_utils.atomic_write_text(p, new_text)
        return {
            "ok": True,
            "path": info["dict_rel"],
            "backup": backup_rel,
            "counts": {
                "zh_to_en": len(phrases),
                "zh_to_en_patterns": 0,
                "shared_ui_zh": 0,
            },
        }
    clean = _normalize_packs(payload)
    new_text = json.dumps(clean, ensure_ascii=False, indent=2) + "\n"
    store = backup_store.BackupStore(root / "tools" / ".backups", "i18n_packs", max_backups=5)
    bpath = store.create(p)
    backup_rel = bpath.relative_to(root).as_posix() if bpath else ""
    json_utils.atomic_write_text(p, new_text)
    return {
        "ok": True,
        "path": PACKS_REL,
        "backup": backup_rel,
        "counts": {
            "zh_to_en": len(clean["zh_to_en"]),
            "zh_to_en_patterns": len(clean["zh_to_en_patterns"]),
            "shared_ui_zh": len(clean["shared_ui_zh"]),
        },
    }



TOOL_GROUP_DEFS = [
    ("hub", "Hub", ["tools/hub.html", "tools/hub_assets", "tools/hub_config.json", "tools/project_hub.py"]),
    ("wizard", "Wizard", ["tools/init_workflow.html", "tools/init_workflow_assets", "tools/init_workflow.py"]),
    ("embed", "Embed Style", ["tools/embed_studio.html", "tools/embed_studio_assets", "tools/embed_studio.py"]),
    ("vls", "Version & Log", ["scripts/version_log_studio/studio.html", "scripts/version_log_studio/assets"]),
    ("exif", "EXIF Inspector", ["tools/exif_inspector.html"]),
    ("text_inspector", "Text Inspector", ["tools/text_inspector.html"]),
    ("image_tool", "Image Crop & Resize", ["tools/image_tool.html", "tools/image_tool_assets"]),
    ("webp_converter", "WebP Converter", ["tools/webp_converter.html"]),
    ("scaffolder", "Tool Scaffolder", ["tools/tool_scaffolder.html", "tools/tool_scaffolder.py"]),
    ("i18n", "i18n Studio", ["tools/i18n_studio.html", "tools/i18n_studio.py"]),
    ("git_wb", "Git Workbench", ["tools/git_workbench.html", "tools/git_workbench_assets"]),
    ("shared", "Shared UI", ["tools/shared_ui.js", "tools/shared_ui_widgets.js", "tools/shared_ui_layout.js", "tools/shared_ui_modals.js", "tools/diff_ui.js"]),
]


def build_tool_index(packs: dict, wf_root: Path = ROOT_DIR, source_mode: str = "") -> dict:
    """Map each zh_to_en key to the list of tool group IDs where it appears."""
    root = Path(wf_root)
    info = detect_project_i18n(root, source_mode=source_mode)
    if info["mode"] in ("phrase_table_js", "phrase_table_json", "locales_json_dir"):
        if info["mode"] == "locales_json_dir":
            all_rels = _iter_locale_project_sources(root, info["dict_rel"])
        else:
            html_rels, js_rels = _iter_phrase_project_sources(root, info["dict_rel"])
            all_rels = html_rels + js_rels
        file_texts: dict[str, str] = {}
        for rel in all_rels:
            p = root / rel
            try:
                file_texts[rel] = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                file_texts[rel] = ""
        index: dict[str, list[str]] = {}
        active_gids: set[str] = set()
        for key in (packs.get("zh_to_en") or {}).keys():
            matched = [rel for rel, txt in file_texts.items() if key and key in txt]
            if matched:
                active_gids.update(matched)
                index[key] = matched
            else:
                index[key] = ["other"]
        groups = [
            {"id": rel, "label": Path(rel).name}
            for rel in all_rels
            if rel in active_gids
        ] + [{"id": "other", "label": "Other"}]
        return {"groups": groups, "index": index}

    file_texts = {}
    for gid, _label, rels in TOOL_GROUP_DEFS:
        buf = []
        for rel in rels:
            p = root / rel
            if p.is_file():
                try:
                    buf.append(p.read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    pass
        file_texts[gid] = "\n".join(buf)

    index = {}
    for key in (packs.get("zh_to_en") or {}).keys():
        matched = [gid for gid, txt in file_texts.items() if key and key in txt]
        index[key] = matched if matched else ["other"]
    groups = [{"id": gid, "label": lbl} for gid, lbl, _ in TOOL_GROUP_DEFS] + [{"id": "other", "label": "Other"}]
    return {"groups": groups, "index": index}


def _collect_unused_corpus(root: Path, info: dict) -> str:
    """Read project source files into one corpus string for unused-key detection."""
    rels: list[str] = []
    if info["mode"] == "locales_json_dir":
        rels = _iter_locale_project_sources(root, info["dict_rel"])
        if (root / "tools" / "tool_scaffolder.py").is_file() and "tools/tool_scaffolder.py" not in rels:
            rels.append("tools/tool_scaffolder.py")
    elif info["mode"] in ("phrase_table_js", "phrase_table_json"):
        html_rels, js_rels = _iter_phrase_project_sources(root, info["dict_rel"])
        rels = html_rels + js_rels
    else:
        seen: set[str] = set()
        for base_dir in ("tools", "scripts"):
            d = root / base_dir
            if not d.is_dir():
                continue
            for f in sorted(d.rglob("*")):
                if not f.is_file() or "__pycache__" in f.parts:
                    continue
                if f.suffix.lower() not in (".html", ".js", ".py") and f.name not in ("hub_config.json", ".azu_versions.json"):
                    continue
                rel = f.relative_to(root).as_posix()
                if rel not in seen:
                    seen.add(rel)
                    rels.append(rel)
    buf: list[str] = []
    for rel in rels:
        fp = root / rel
        if fp.is_file():
            try:
                raw = fp.read_text(encoding="utf-8", errors="ignore")
                buf.append(raw)
                suf = fp.suffix.lower()
                if suf == ".html":
                    buf.append(html.unescape(raw))
                elif suf in (".js", ".py"):
                    # Decode common string-literal escapes (\n, \t, \\) so multi-line or regex keys match
                    buf.append(raw.replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\"))
            except OSError:
                pass
    return "\n".join(buf)


def _is_dynamic_fragment_risk(key: str) -> bool:
    s = str(key or "").strip()
    if len(s) <= 2:
        return True
    if s.endswith((":", "：", "(", "（", "-", "—", "/")) or s.startswith((")", "）", "，", "。", "、", "：", ":")):
        return True
    return False


def _aho_corasick_find_present(corpus: str, keys: list[str]) -> set[str]:
    """Single-pass Aho-Corasick multi-pattern matcher returning all keys present in corpus."""
    if not corpus or not keys:
        return set()
    from collections import deque

    # Parallel arrays keep per-node overhead minimal in pure Python
    goto: list[dict[str, int]] = [{}]
    fail: list[int] = [0]
    out: list[list[str]] = [[]]

    for key in set(keys):
        if not key:
            continue
        state = 0
        for ch in key:
            nxt = goto[state].get(ch)
            if nxt is None:
                nxt = len(goto)
                goto[state][ch] = nxt
                goto.append({})
                fail.append(0)
                out.append([])
            state = nxt
        out[state].append(key)

    q: deque[int] = deque()
    for ch, nxt in goto[0].items():
        fail[nxt] = 0
        q.append(nxt)
    while q:
        r = q.popleft()
        for ch, u in goto[r].items():
            q.append(u)
            f = fail[r]
            while f and ch not in goto[f]:
                f = fail[f]
            fail[u] = goto[f].get(ch, 0)
            if out[fail[u]]:
                out[u].extend(out[fail[u]])

    found: set[str] = set()
    state = 0
    root_goto = goto[0]
    for ch in corpus:
        nxt = goto[state].get(ch)
        if nxt is None:
            while state and ch not in goto[state]:
                state = fail[state]
            nxt = goto[state].get(ch, 0) if state else root_goto.get(ch, 0)
        state = nxt
        if out[state]:
            found.update(out[state])
    return found


def scan_unused(packs: dict | None = None, wf_root: Path = ROOT_DIR, source_mode: str = "") -> list[dict]:
    """Find zh_to_en / en_to_ja dictionary entries not referenced anywhere in project sources."""
    root = Path(wf_root)
    info = detect_project_i18n(root, source_mode=source_mode)
    if packs is None:
        packs = load_packs(root, source_mode=source_mode)
    corpus = _collect_unused_corpus(root, info)
    unused: list[dict] = []

    zh2en = packs.get("zh_to_en") or {}
    zh_keys = [k for k in zh2en.keys() if k] if isinstance(zh2en, dict) else []

    en2ja: dict = {}
    en_keys_to_check: list[str] = []
    referenced_en: set[str] = set()
    check_en2ja = info["mode"] not in ("phrase_table_js", "phrase_table_json", "locales_json_dir")
    if check_en2ja:
        referenced_en = {str(v) for v in (zh2en.values() if isinstance(zh2en, dict) else ()) if isinstance(v, str) and v}
        for extra_map in ("shared_ui_zh", "shared_ui_ja", "en_to_zh"):
            m = packs.get(extra_map)
            if isinstance(m, dict):
                referenced_en.update(str(k) for k in m.keys() if k)
        en2ja = packs.get("en_to_ja") or {}
        if isinstance(en2ja, dict):
            en_keys_to_check = [k for k in en2ja.keys() if k and k not in referenced_en]

    present = _aho_corasick_find_present(corpus, zh_keys + en_keys_to_check)

    if isinstance(zh2en, dict):
        for key, val in zh2en.items():
            if not key:
                continue
            if key not in present:
                if info["mode"] == "locales_json_dir" and ".dict." in key:
                    sub = key.split(".dict.", 1)[1]
                    if f'"{sub}"' in corpus or f"'{sub}'" in corpus:
                        continue
                unused.append({
                    "section": "zh_to_en",
                    "key": key,
                    "value": str(val or ""),
                    "dynamic_risk": _is_dynamic_fragment_risk(key),
                })

    if check_en2ja and isinstance(en2ja, dict):
        for key, val in en2ja.items():
            if not key:
                continue
            if key not in referenced_en and key not in present:
                unused.append({
                    "section": "en_to_ja",
                    "key": key,
                    "value": str(val or ""),
                    "dynamic_risk": _is_dynamic_fragment_risk(key),
                })
    return unused


def handle_i18n_get(sub_path: str, wf_root: Path = ROOT_DIR, qs: dict | None = None) -> dict | None:
    target_param = ((qs or {}).get("target_dir") or [""])[0]
    source_mode = ((qs or {}).get("source_mode") or [""])[0].strip().lower()
    target_root, is_builtin = _resolve_target_root(target_param, wf_root)
    if sub_path == "/api/i18n-studio/state":
        info = detect_project_i18n(target_root, source_mode=source_mode)
        has_dict = info["dict_path"].is_dir() if info["mode"] == "locales_json_dir" else info["dict_path"].is_file()
        if not is_builtin and not has_dict:
            raise ValueError(
                "No supported i18n dictionary found in target folder "
                "(expected tools/i18n_packs.json, locales/*.json, or a JS file with AZU_I18N_PHRASES_START/END markers)."
            )
        avail_modes: list[str] = []
        if _detect_locales_json_dir(target_root):
            avail_modes.append("locales")
        if (target_root / PACKS_REL).is_file():
            avail_modes.append("packs")
        packs = load_packs(target_root, source_mode=source_mode)
        ti = build_tool_index(packs, target_root, source_mode=source_mode)
        return {
            "ok": True,
            "packs": packs,
            "packs_path": info["dict_rel"],
            "project_mode": info["mode"],
            "source_mode": "locales" if info["mode"] == "locales_json_dir" else "packs",
            "available_modes": avail_modes,
            "target_dir": "" if is_builtin else str(target_root),
            "project_name": target_root.name,
            "tool_groups": ti["groups"],
            "tool_index": ti["index"],
        }
    if sub_path == "/api/i18n-studio/scan":
        info = detect_project_i18n(target_root, source_mode=source_mode)
        if info["mode"] in ("phrase_table_js", "phrase_table_json"):
            items, scanned_files = _scan_phrase_table_project(target_root, info)
        elif info["mode"] == "locales_json_dir":
            items, scanned_files = _scan_locales_json_project(target_root, info)
        else:
            items = scan_untranslated(target_root)
            html_cnt = (
                len(list((target_root / "tools").glob("*.html")))
                + len(list((target_root / "scripts").rglob("*.html")))
                if (target_root / "tools").is_dir() else len(SCAN_HTML_FILES)
            )
            scanned_files = html_cnt + 5
        unused = scan_unused(load_packs(target_root, source_mode=source_mode), target_root, source_mode=source_mode)
        affected = len({it.get("source") for it in items if it.get("source")})
        summary = {
            "scanned_files": scanned_files,
            "missing": len(items),
            "unused": len(unused),
            "affected_files": affected,
            "clean_files": max(0, scanned_files - affected),
        }
        return {
            "ok": True,
            "missing": items,
            "count": len(items),
            "unused": unused,
            "unused_count": len(unused),
            "summary": summary,
        }
    return None


def handle_i18n_post(sub_path: str, body: dict, wf_root: Path = ROOT_DIR) -> dict | None:
    target_root, _ = _resolve_target_root(body.get("target_dir"), wf_root)
    source_mode = str(body.get("source_mode") or "").strip().lower()
    if sub_path == "/api/i18n-studio/preview":
        return preview_save_packs(body.get("packs") or body, wf_root=target_root, source_mode=source_mode)
    if sub_path == "/api/i18n-studio/save":
        return save_packs(body.get("packs") or body, wf_root=target_root, source_mode=source_mode)
    return None


def main(argv=None) -> int:
    def _on_get(path, _qs):
        try:
            result = handle_i18n_get(path, ROOT_DIR, _qs)
        except ValueError as exc:
            return (400, {"ok": False, "error": str(exc)})
        return (200, result) if result is not None else None

    def _on_post(path, body):
        result = handle_i18n_post(path, body, ROOT_DIR)
        return (200, result) if result is not None else None

    return tool_runtime.serve_tool(
        TOOLS_DIR / "i18n_studio.html",
        root_dir=ROOT_DIR,
        title="i18n Studio",
        default_port=8776,
        argv=argv,
        on_get=_on_get,
        on_post=_on_post,
        guide_path=TOOLS_DIR / "I18N_GUIDE.md",
        version_targets={"tool": ["tools/i18n_studio.py", "tools/i18n_studio.html", "tools/i18n_packs.json"]},
    )


if __name__ == "__main__":
    raise SystemExit(main())
