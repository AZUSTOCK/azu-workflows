"""Local i18n dictionary & missing-string scanner studio for azu-workflows (stdlib only)."""
from __future__ import annotations

import ast
import json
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


def _packs_path(wf_root: Path = ROOT_DIR) -> Path:
    return Path(wf_root) / PACKS_REL


def load_packs(wf_root: Path = ROOT_DIR) -> dict:
    p = _packs_path(wf_root)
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


def _extract_page_messages(js: str) -> set[str]:
    covered: set[str] = set()
    for m in _PAGE_MSG_CALL_RE.finditer(js):
        end = _skip_balanced_group(js, m.end() - 1)
        block = js[m.end():end]
        for pm in _PAGE_MSG_PAIR_RE.finditer(block):
            zh = _unescape_js(pm.group(1) or pm.group(2) or "").strip()
            en = _unescape_js(pm.group(3) or pm.group(4) or "").strip()
            if zh and en and zh != en:
                covered.add(zh)
    return covered


def _scan_script(js: str, emit) -> None:
    page_covered = _extract_page_messages(js)
    for raw, plus_before, plus_after in _iter_js_literals(js):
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


def scan_untranslated(wf_root: Path = ROOT_DIR) -> list[dict]:
    root = Path(wf_root)
    packs = load_packs(root)
    zh2en = packs.get("zh_to_en") or {}
    fixed_phrases = (packs.get("display_defaults") or {}).get("phrases", {})
    patterns = _compile_patterns(packs.get("zh_to_en_patterns") or [])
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
        missing.append({"text": t, "source": source, "kind": kind})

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

    en_covered: set[str] = set((packs.get("en_to_zh") or {}).keys())
    for pair in packs.get("shared_lib_messages") or []:
        if isinstance(pair, (list, tuple)) and len(pair) >= 2 and str(pair[1]).strip():
            en_covered.add(str(pair[1]).strip())
    for v in (packs.get("shared_ui_zh") or {}).keys():
        en_covered.add(str(v).strip())

    def _add_en(text: str, source: str, kind: str) -> None:
        t = text.strip()
        if not t or t in seen or not _is_hardcoded_en_ui(t, kind, en_covered):
            return
        seen.add(t)
        missing.append({"text": t, "source": source, "kind": kind})

    for rel in html_rels:
        p = root / rel
        if not p.is_file():
            continue
        html = p.read_text(encoding="utf-8", errors="ignore")
        is_cjk_page = bool(CJK_RE.search(html))
        page_en_covered = set(en_covered)
        if is_cjk_page:
            for js_m in re.finditer(r"<script\b[^>]*>(.*?)</script>", html, re.S | re.I):
                js_body = js_m.group(1)
                page_en_covered.update(_extract_page_messages(js_body))
                for m in _EN_TOAST_CALL_RE.finditer(js_body):
                    val = m.group(1).strip()
                    if val not in page_en_covered:
                        _add_en(val, rel, "hardcoded-en toast")

        def _emit_html(text: str, kind: str, _rel=rel, _is_cjk=is_cjk_page, _pec=page_en_covered) -> None:
            if CJK_RE.search(text):
                _add(text, _rel, kind)
            elif _is_cjk and kind in (_UI_ATTRS - {"placeholder"}):
                if text.strip() not in _pec:
                    _add_en(text, _rel, "hardcoded-en " + kind)

        _MarkupScanner(_emit_html, lambda js, _rel=rel: _scan_script(js, lambda tx, kd: _add(tx, _rel, kd))).feed(html)

    for rel in ("tools/shared_ui.js", "tools/diff_ui.js"):
        p = root / rel
        if p.is_file():
            _scan_script(p.read_text(encoding="utf-8"), lambda text, kind: _add(text, rel, kind))

    rel = "tools/tool_scaffolder.py"
    template_file = root / rel
    if template_file.is_file():
        # Read string literals from the generator; never execute it during a scan.
        tree = ast.parse(template_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("<!DOCTYPE html>"):
                emit = lambda text, kind: _add(text, rel, "template " + kind)
                _MarkupScanner(emit, lambda js: _scan_script(js, emit)).feed(node.value)

    for cfg_rel in ("tools/hub_config.json", "tools/.azu_versions.json"):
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
                    _add(obj, _rel, "config")
            _walk(hc)
        except (OSError, ValueError):
            pass

    return missing


def _normalize_packs(payload: dict) -> dict:
    shared = payload.get("shared_ui_zh") if isinstance(payload.get("shared_ui_zh"), dict) else {}
    zh2en = payload.get("zh_to_en") if isinstance(payload.get("zh_to_en"), dict) else {}
    raw_pats = payload.get("zh_to_en_patterns") if isinstance(payload.get("zh_to_en_patterns"), list) else []
    clean_pats = []
    for pair in raw_pats:
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            pat_s, rep_s = str(pair[0]).strip(), str(pair[1])
            if not pat_s and not rep_s.strip():
                raise ValueError("At least one language value must be non-empty.")
            if pat_s:
                re.compile(pat_s)  # validate regex
                entry = [pat_s, rep_s]
                if len(pair) > 2 and pair[2] in ("en", "zh"):
                    if pair[2] == "en" and not rep_s:
                        raise ValueError("Enter an English replacement before selecting English.")
                    entry.append(pair[2])
                clean_pats.append(entry)
    clean = {
        "shared_ui_zh": {str(k).strip(): str(v) for k, v in shared.items() if str(k).strip()},
        "zh_to_en": {str(k).strip(): str(v) for k, v in zh2en.items() if str(k).strip()},
        "zh_to_en_patterns": clean_pats,
    }
    # Preserve extensible future locale maps (e.g. shared_ui_ja, zh_to_ja, zh_to_ja_patterns)
    for extra_k, extra_v in payload.items():
        if extra_k in clean or extra_k in ("display_defaults", "policy"):
            continue
        if extra_k.startswith("shared_ui_") and isinstance(extra_v, dict):
            clean[extra_k] = {str(k).strip(): str(v) for k, v in extra_v.items() if str(k).strip()}
        elif extra_k.startswith("zh_to_") and extra_k.endswith("_patterns") and isinstance(extra_v, list):
            extra_pats = []
            for pair in extra_v:
                if isinstance(pair, (list, tuple)) and len(pair) >= 2 and str(pair[0]).strip():
                    re.compile(str(pair[0]))
                    extra_pats.append([str(x) for x in pair[:3]])
            clean[extra_k] = extra_pats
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

    policy = payload.get("policy")
    if isinstance(policy, dict):
        mode = str(policy.get("default_display") or "auto").strip()
        if mode not in ("auto", "en", "zh"):
            raise ValueError("Invalid unified display mode.")
        clean_policy = {"default_display": mode}
        if isinstance(policy.get("locales"), list):
            clean_policy["locales"] = [str(x).strip() for x in policy["locales"] if str(x).strip()]
        if isinstance(policy.get("planned_locales"), list):
            clean_policy["planned_locales"] = [str(x).strip() for x in policy["planned_locales"] if str(x).strip()]
        if clean_policy != {"default_display": "auto"} or "locales" in clean_policy or "planned_locales" in clean_policy:
            clean["policy"] = clean_policy

    defaults = payload.get("display_defaults") or {}
    if not isinstance(defaults, dict):
        raise ValueError("Invalid display defaults.")
    all_shared_keys = {}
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
    return clean


def preview_save_packs(payload: dict, wf_root: Path = ROOT_DIR) -> dict:
    clean = _normalize_packs(payload)
    new_text = json.dumps(clean, ensure_ascii=False, indent=2) + "\n"
    p = _packs_path(wf_root)
    old_text = p.read_text(encoding="utf-8") if p.is_file() else None
    diff = diff_utils.build_unified_diff(old_text, new_text, PACKS_REL)
    return {"ok": True, "diff": diff, "files": [diff] if diff["has_changes"] else []}


def save_packs(payload: dict, wf_root: Path = ROOT_DIR) -> dict:
    clean = _normalize_packs(payload)
    new_text = json.dumps(clean, ensure_ascii=False, indent=2) + "\n"
    p = _packs_path(wf_root)
    store = backup_store.BackupStore(Path(wf_root) / "tools" / ".backups", "i18n_packs", max_backups=5)
    bpath = store.create(p)
    backup_rel = bpath.relative_to(Path(wf_root)).as_posix() if bpath else ""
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
    ("hub", "Hub", ["tools/hub.html", "tools/hub_config.json"]),
    ("wizard", "Wizard", ["tools/init_workflow.html", "tools/init_workflow.py"]),
    ("embed", "Embed Style", ["tools/embed_studio.html", "tools/embed_studio.py"]),
    ("vls", "Version & Log", ["scripts/version_log_studio/studio.html"]),
    ("exif", "EXIF Inspector", ["tools/exif_inspector.html"]),
    ("text_inspector", "Text Inspector", ["tools/text_inspector.html"]),
    ("image_tool", "Image Crop & Resize", ["tools/image_tool.html"]),
    ("webp_converter", "WebP Converter", ["tools/webp_converter.html"]),
    ("scaffolder", "Tool Scaffolder", ["tools/tool_scaffolder.html", "tools/tool_scaffolder.py"]),
    ("i18n", "i18n Studio", ["tools/i18n_studio.html", "tools/i18n_studio.py"]),
    ("shared", "Shared UI", ["tools/shared_ui.js", "tools/diff_ui.js"]),
]


def build_tool_index(packs: dict, wf_root: Path = ROOT_DIR) -> dict:
    """Map each zh_to_en key to the list of tool group IDs where it appears."""
    file_texts: dict[str, str] = {}
    for gid, _label, rels in TOOL_GROUP_DEFS:
        buf = []
        for rel in rels:
            p = wf_root / rel
            if p.is_file():
                try:
                    buf.append(p.read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    pass
        file_texts[gid] = "\n".join(buf)

    index: dict[str, list[str]] = {}
    for key in (packs.get("zh_to_en") or {}).keys():
        matched = [gid for gid, txt in file_texts.items() if key and key in txt]
        index[key] = matched if matched else ["other"]
    groups = [{"id": gid, "label": lbl} for gid, lbl, _ in TOOL_GROUP_DEFS] + [{"id": "other", "label": "Other"}]
    return {"groups": groups, "index": index}


def handle_i18n_get(sub_path: str, wf_root: Path = ROOT_DIR) -> dict | None:
    if sub_path == "/api/i18n-studio/state":
        packs = load_packs(wf_root)
        ti = build_tool_index(packs, wf_root)
        return {"ok": True, "packs": packs, "packs_path": "tools/i18n_packs.json", "tool_groups": ti["groups"], "tool_index": ti["index"]}
    if sub_path == "/api/i18n-studio/scan":
        items = scan_untranslated(wf_root)
        html_cnt = (
            len(list((wf_root / "tools").glob("*.html")))
            + len(list((wf_root / "scripts").rglob("*.html")))
            if (wf_root / "tools").is_dir() else len(SCAN_HTML_FILES)
        )
        scanned_files = html_cnt + 5
        affected = len({it.get("source") for it in items if it.get("source")})
        summary = {
            "scanned_files": scanned_files,
            "missing": len(items),
            "affected_files": affected,
            "clean_files": max(0, scanned_files - affected),
        }
        return {"ok": True, "missing": items, "count": len(items), "summary": summary}
    return None


def handle_i18n_post(sub_path: str, body: dict, wf_root: Path = ROOT_DIR) -> dict | None:
    if sub_path == "/api/i18n-studio/preview":
        return preview_save_packs(body.get("packs") or body, wf_root=wf_root)
    if sub_path == "/api/i18n-studio/save":
        return save_packs(body.get("packs") or body, wf_root=wf_root)
    return None


def main(argv=None) -> int:
    def _on_get(path, _qs):
        result = handle_i18n_get(path, ROOT_DIR)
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
