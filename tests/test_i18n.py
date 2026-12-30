import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import i18n_studio, tool_scaffolder, tool_runtime


class TestInterfaceTranslations(unittest.TestCase):
    def test_scan_finds_static_attributes_scripts_and_generated_markup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            (tools / "hub.html").write_text(
                '<button aria-label="按鈕說明"><span></span>按鈕文字</button>'
                '<script>hubToast(`找到 ${count} 筆`);'
                "el.innerHTML = '<optgroup label=\"其他群組\"></optgroup>';</script>",
                encoding="utf-8",
            )
            (tools / "shared_ui.js").write_text("azuToast('共用提示')", encoding="utf-8")
            (tools / "tool_scaffolder.py").write_text(
                "template = '<!DOCTYPE html><button>產生的按鈕</button>'", encoding="utf-8"
            )
            found = {item["text"] for item in i18n_studio.scan_untranslated(root)}
            self.assertEqual(found, {"按鈕說明", "按鈕文字", "找到 ${count} 筆", "其他群組", "共用提示", "產生的按鈕"})

    def test_synced_base_injects_same_dictionary_as_hub(self):
        files = tool_scaffolder.build_azu_base_files()
        bundled = json.loads(files["tools/_azu_base/i18n_packs.json"])
        self.assertEqual(bundled, i18n_studio.load_packs())
        self.assertIn("i18n_packs.json", json.loads(files["tools/_azu_base/manifest.json"])["files"])
        html = tool_runtime.inject_shared_ui(b"<html><head></head></html>").decode()
        self.assertIn(bundled["zh_to_en"]["尚未儲存（暫存中）"], html)

    def test_editor_saves_japanese_shared_strings_and_regex_rules(self):
        packs = i18n_studio.load_packs()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tools").mkdir()
            i18n_studio.save_packs(packs, root)
            self.assertEqual(i18n_studio.load_packs(root), packs)
            self.assertEqual(i18n_studio.preview_save_packs(packs, root)["files"], [])

    def test_fixed_languages_survive_save_without_removing_translations(self):
        packs = {
            "zh_to_en": {"關閉": "Close", "未翻譯": ""},
            "zh_to_en_patterns": [[r"^第 (\d+) 行$", "Line $1", "zh"]],
            "shared_ui_zh": {"close": "關閉"},
            "display_defaults": {"phrases": {"關閉": "en", "未翻譯": "zh"}, "shared": {"close": "en"}},
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tools").mkdir()
            (root / "tools/hub.html").write_text("<button>未翻譯</button>", encoding="utf-8")
            i18n_studio.save_packs(packs, root)
            self.assertEqual(i18n_studio.load_packs(root), packs)
            self.assertEqual(i18n_studio.scan_untranslated(root), [])
            self.assertEqual(i18n_studio.preview_save_packs(packs, root)["files"], [])
            packs["display_defaults"]["phrases"]["未翻譯"] = "en"
            with self.assertRaises(ValueError):
                i18n_studio.save_packs(packs, root)
            self.assertEqual(i18n_studio.load_packs(root)["display_defaults"]["phrases"]["未翻譯"], "zh")

    def test_scan_catches_variables_ternaries_and_skips_dictionaries_and_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            (tools / "hub.html").write_text(
                "<script>"
                "// 註解內的中文應略過\n"
                "/* 區塊註解中文也應略過 */\n"
                "const I18N = { 'zh-TW': { a: '字典中文略過' } };\n"
                "window.azuRegisterPageMessages([['已註冊詞條', 'Registered']]);\n"
                "console.log('除錯訊息略過');\n"
                "const re = /正則中文略過/;\n"
                "const suffix = isDef ? ' (預設)' : '';\n"
                "const registered = azuFmt('已註冊詞條');\n"
                "const tpl = `<span>${ok ? '完成狀態' : '待處理'}</span>`;\n"
                "</script>",
                encoding="utf-8",
            )
            found = {item["text"] for item in i18n_studio.scan_untranslated(root)}
            self.assertEqual(found, {"(預設)", "完成狀態", "待處理"})

    def test_scan_catches_hardcoded_english_tooltips_and_toasts_on_cjk_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            (tools / "hub.html").write_text(
                '<button title="Undo (Ctrl+Z)" data-tooltip="Restore previous backup">復原</button>'
                '<script>showToast("Fetch failed", true);</script>',
                encoding="utf-8",
            )
            found = {(item["text"], item["kind"]) for item in i18n_studio.scan_untranslated(root)}
            self.assertIn(("Undo (Ctrl+Z)", "hardcoded-en title"), found)
            self.assertIn(("Restore previous backup", "hardcoded-en data-tooltip"), found)
            self.assertIn(("Fetch failed", "hardcoded-en toast"), found)

    def test_phrase_table_js_external_project_roundtrip_and_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            js_dir = root / "src" / "js"
            js_dir.mkdir(parents=True)
            (root / "draw_svg.html").write_text(
                '<button>匯出</button><button title="檢視：100%">新增畫板</button>',
                encoding="utf-8",
            )
            (js_dir / "app.js").write_text("const msg = '未收錄提示';", encoding="utf-8")
            (js_dir / "draw_svg_i18n.js").write_text(
                "(function () {\n"
                "  const PHRASES = /* AZU_I18N_PHRASES_START */ {\n"
                '    "匯出": {\n'
                '      "en": "Export",\n'
                '      "ja": "書出"\n'
                "    }\n"
                "  } /* AZU_I18N_PHRASES_END */;\n"
                "  const PATTERNS = [\n"
                "    { re: /^檢視：(.+)$/, en: (_, v) => `Zoom: ${v}` },\n"
                "  ];\n"
                "})();\n",
                encoding="utf-8",
            )
            state = i18n_studio.handle_i18n_get("/api/i18n-studio/state", qs={"target_dir": [str(root)]})
            self.assertEqual(state["project_mode"], "phrase_table_js")
            self.assertEqual(state["packs_path"], "src/js/draw_svg_i18n.js")
            self.assertEqual(state["packs"]["zh_to_en"]["匯出"], "Export")
            self.assertEqual(state["packs"]["zh_to_ja"]["匯出"], "書出")

            scan = i18n_studio.handle_i18n_get("/api/i18n-studio/scan", qs={"target_dir": [str(root)]})
            missing_texts = {item["text"] for item in scan["missing"]}
            self.assertEqual(missing_texts, {"新增畫板", "未收錄提示"})

            packs = state["packs"]
            packs["zh_to_en"]["新增畫板"] = "New Artboard"
            packs["zh_to_ja"]["新增畫板"] = "新規アートボード"
            prev = i18n_studio.handle_i18n_post("/api/i18n-studio/preview", {"target_dir": str(root), "packs": packs})
            self.assertEqual(len(prev["files"]), 1)
            saved = i18n_studio.handle_i18n_post("/api/i18n-studio/save", {"target_dir": str(root), "packs": packs})
            self.assertTrue(saved["ok"])
            self.assertTrue(saved["backup"].startswith(".azu-backups/"))

            updated_js = (js_dir / "draw_svg_i18n.js").read_text(encoding="utf-8")
            self.assertIn("const PATTERNS = [", updated_js)
            self.assertIn("New Artboard", updated_js)
            self.assertEqual(
                i18n_studio.handle_i18n_post("/api/i18n-studio/preview", {"target_dir": str(root), "packs": packs})["files"],
                [],
            )

    def test_scan_catches_english_source_pages_and_respects_page_en_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            (tools / "shared_lib.html").write_text(
                '<button title="Untranslated Tooltip">Dynamic Bridge (bridge)</button>'
                '<script>window.azuRegisterPageMessages([["已註冊", "Registered Button"]]);</script>'
                '<button>Registered Button</button>',
                encoding="utf-8",
            )
            found = {(item["text"], item["direction"]) for item in i18n_studio.scan_untranslated(root)}
            self.assertIn(("Dynamic Bridge (bridge)", "en_to_zh"), found)
            self.assertIn(("Untranslated Tooltip", "en_to_zh"), found)
            self.assertNotIn(("Registered Button", "en_to_zh"), found)

    def test_scan_catches_untranslated_english_tr_calls_in_shared_js(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            (tools / "i18n_packs.json").write_text(
                json.dumps({"zh_to_en": {}, "en_to_zh": {"Enabled": "已啟用"}}, ensure_ascii=False),
                encoding="utf-8",
            )
            (tools / "shared_ui_modals.js").write_text(
                "// _ghTr('Ignored Comment')\n"
                "const a = _ghTr('GitHub Wiki Setup');\n"
                "const b = tr('Active');\n"
                "const c = tr('Enabled');\n"
                "const d = window.azuTranslateText('Retry Connection');\n",
                encoding="utf-8",
            )
            found = {(item["text"], item["direction"], item["kind"]) for item in i18n_studio.scan_untranslated(root)}
            self.assertIn(("GitHub Wiki Setup", "en_to_zh", "hardcoded-en tr"), found)
            self.assertIn(("Active", "en_to_zh", "hardcoded-en tr"), found)
            self.assertIn(("Retry Connection", "en_to_zh", "hardcoded-en tr"), found)
            self.assertNotIn(("Enabled", "en_to_zh", "hardcoded-en tr"), found)
            self.assertNotIn(("Ignored Comment", "en_to_zh", "hardcoded-en tr"), found)

    def test_scan_catches_missing_japanese_entries_in_en_to_ja(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            (tools / "i18n_packs.json").write_text(
                json.dumps({
                    "zh_to_en": {},
                    "en_to_zh": {"Enabled": "已啟用", "Apply Now": "立即套用"},
                    "en_to_ja": {"Enabled": "有効"},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            found = {(item["text"], item["direction"], item["kind"]) for item in i18n_studio.scan_untranslated(root)}
            self.assertIn(("Apply Now", "en_to_ja", "missing-ja"), found)
            self.assertNotIn(("Enabled", "en_to_ja", "missing-ja"), found)

    def test_locales_json_dir_external_project_nested_roundtrip_and_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            loc_dir = root / "locales"
            src_dir = root / "src"
            loc_dir.mkdir()
            src_dir.mkdir()
            (loc_dir / "en.json").write_text(
                json.dumps({"nav": {"home": "Home", "about": "About"}}, indent=2) + "\n",
                encoding="utf-8",
            )
            (loc_dir / "ja.json").write_text(
                json.dumps({"nav": {"home": "ホーム"}}, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            (src_dir / "App.tsx").write_text(
                "export const Nav = () => [t('nav.home'), t('nav.missing')];\n",
                encoding="utf-8",
            )
            state = i18n_studio.handle_i18n_get("/api/i18n-studio/state", qs={"target_dir": [str(root)]})
            self.assertEqual(state["project_mode"], "locales_json_dir")
            self.assertEqual(state["packs_path"], "locales")
            self.assertEqual(state["packs"]["zh_to_en"]["nav.home"], "Home")
            self.assertEqual(state["packs"]["zh_to_ja"]["nav.home"], "ホーム")
            scan = i18n_studio.handle_i18n_get("/api/i18n-studio/scan", qs={"target_dir": [str(root)]})
            missing = {(it["text"], it["kind"]) for it in scan["missing"]}
            self.assertIn(("nav.about", "missing-ja"), missing)
            self.assertIn(("nav.missing", "missing-key"), missing)
            packs = state["packs"]
            packs["zh_to_ja"]["nav.about"] = "概要"
            prev = i18n_studio.handle_i18n_post("/api/i18n-studio/preview", {"target_dir": str(root), "packs": packs})
            self.assertEqual(len(prev["files"]), 1)
            saved = i18n_studio.handle_i18n_post("/api/i18n-studio/save", {"target_dir": str(root), "packs": packs})
            self.assertTrue(saved["ok"])
            self.assertIn("locales/ja.json", saved["files"])
            reloaded = json.loads((loc_dir / "ja.json").read_text(encoding="utf-8"))
            self.assertEqual(reloaded["nav"]["about"], "概要")
            self.assertEqual(
                i18n_studio.handle_i18n_post("/api/i18n-studio/preview", {"target_dir": str(root), "packs": packs})["files"],
                [],
            )

    def test_semantic_locales_parity_and_placeholders(self):
        repo_root = Path(__file__).resolve().parents[1]
        loc_dir = repo_root / "tools" / "locales"
        expected_langs = ("zh-Hant", "en", "ja")
        flat_by_lang = {}
        for lang in expected_langs:
            fp = loc_dir / f"{lang}.json"
            self.assertTrue(fp.is_file(), f"Missing semantic locale file: {fp}")
            data = json.loads(fp.read_text(encoding="utf-8"))
            flat = tool_runtime._flatten_locale_dict(data)
            self.assertTrue(flat, f"Locale file {fp.name} must not be empty")
            for k, v in flat.items():
                self.assertIsInstance(v, str, f"{lang}:{k} must be str")
                self.assertTrue(v.strip(), f"{lang}:{k} must not be blank")
            flat_by_lang[lang] = flat
        base_keys = set(flat_by_lang["zh-Hant"].keys())
        for lang in ("en", "ja"):
            other_keys = set(flat_by_lang[lang].keys())
            self.assertEqual(
                base_keys,
                other_keys,
                f"Locale key mismatch between zh-Hant and {lang}: "
                f"missing={sorted(base_keys - other_keys)}, extra={sorted(other_keys - base_keys)}",
            )
        ph_re = re.compile(r"\{(\w+)\}")
        for k in sorted(base_keys):
            base_ph = set(ph_re.findall(flat_by_lang["zh-Hant"][k]))
            for lang in ("en", "ja"):
                other_ph = set(ph_re.findall(flat_by_lang[lang][k]))
                self.assertEqual(
                    base_ph,
                    other_ph,
                    f"Placeholder mismatch for {k} in {lang}: zh-Hant={sorted(base_ph)} vs {lang}={sorted(other_ph)}",
                )

    def test_semantic_key_references_and_runtime_injection(self):
        repo_root = Path(__file__).resolve().parents[1]
        en_flat = tool_runtime._flatten_locale_dict(
            json.loads((repo_root / "tools" / "locales" / "en.json").read_text(encoding="utf-8"))
        )
        valid_keys = set(en_flat.keys())
        call_re = re.compile(r"\bazuT\(\s*['\"]([a-z0-9_]+(?:\.[a-z0-9_]+)+)['\"]")
        attr_re = re.compile(r"\bdata-i18n(?:-(?:title|placeholder|aria))?=\s*['\"]([a-z0-9_]+(?:\.[a-z0-9_]+)+)['\"]")
        missing_refs = []
        for folder in (repo_root / "tools", repo_root / "scripts"):
            if not folder.is_dir():
                continue
            for fp in folder.rglob("*"):
                if not fp.is_file() or fp.suffix not in (".html", ".js"):
                    continue
                if fp.name == "shared_ui.js":
                    continue
                src = fp.read_text(encoding="utf-8", errors="ignore")
                for rx in (call_re, attr_re):
                    for m in rx.finditer(src):
                        if m.group(1) not in valid_keys:
                            missing_refs.append((fp.relative_to(repo_root).as_posix(), m.group(1)))
        self.assertEqual(missing_refs, [], f"Undefined semantic i18n keys referenced: {missing_refs}")

        # Verify backend lazy bootstrap, lang-sliced endpoint, and inline injection all expose locales
        i18n_path = repo_root / "tools" / "i18n_packs.json"
        boot = json.loads(tool_runtime._build_lazy_i18n_bootstrap(i18n_path))
        self.assertNotIn("locales", boot)
        self.assertEqual(sorted(boot.get("_locale_codes", [])), ["en", "ja", "zh-Hant"])

        ja_sliced = json.loads(tool_runtime._slice_i18n_packs_for_lang(i18n_path, "ja").decode("utf-8"))
        self.assertIn("locales", ja_sliced)
        self.assertEqual(set(ja_sliced["locales"].keys()), {"ja", "en"})

        inline_html = tool_runtime.inject_shared_ui(
            b"<html><head></head><body></body></html>", root_dir=repo_root, external_assets=False
        ).decode("utf-8")
        self.assertIn('"locales":{', inline_html)

        # Verify shared_ui.js azuT + data-i18n* hydration inside Node VM (including inside translate="no")
        node_script = r"""
const fs = require('fs');
const vm = require('vm');
const sharedSrc = fs.readFileSync('tools/shared_ui.js', 'utf8');
const locales = {
  'zh-Hant': { 'common.action.delete': '刪除', 'gw.release.deleted_toast': '已刪除 Release {tag}' },
  'en': { 'common.action.delete': 'Delete', 'gw.release.deleted_toast': 'Deleted Release {tag}' },
  'ja': { 'common.action.delete': '削除', 'gw.release.deleted_toast': 'Release {tag} を削除しました' },
};
function makeEl(attrs, text) {
  const a = Object.assign({}, attrs || {});
  return {
    nodeType: 1,
    textContent: text || '',
    hasAttribute: (k) => Object.prototype.hasOwnProperty.call(a, k),
    getAttribute: (k) => (Object.prototype.hasOwnProperty.call(a, k) ? a[k] : null),
    setAttribute: (k, v) => { a[k] = String(v); },
    matches: (sel) => sel.split(',').some((s) => s.startsWith('[') && Object.prototype.hasOwnProperty.call(a, s.slice(1, -1))),
    closest: () => null,
    querySelectorAll: () => [],
    _attrs: a,
  };
}
const elText = makeEl({ 'data-i18n': 'common.action.delete' }, '刪除');
const elBtn = makeEl({ 'data-i18n-title': 'common.action.delete', 'aria-label': '刪除' }, '');
const elToast = makeEl({ 'data-i18n': 'gw.release.deleted_toast', 'data-i18n-params': '{"tag":"U0.2.0"}' }, '');
const doc = {
  documentElement: { lang: 'en', getAttribute: () => null, setAttribute: () => {} },
  head: { appendChild: () => {}, querySelector: () => null },
  body: {
    nodeType: 1,
    matches: () => false,
    querySelectorAll: (sel) => (sel.includes('data-i18n') ? [elText, elBtn, elToast] : []),
  },
  querySelector: () => null,
  querySelectorAll: () => [],
  getElementById: () => null,
  createElement: () => makeEl({}, ''),
  createTreeWalker: () => ({ nextNode: () => false }),
  addEventListener: () => {},
};
const store = { azu_ui_lang: 'en' };
const ctx = {
  window: null,
  document: doc,
  Node: { TEXT_NODE: 3, ELEMENT_NODE: 1 },
  NodeFilter: { SHOW_TEXT: 4 },
  CustomEvent: function (t, o) { this.type = t; this.detail = o && o.detail; },
  localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => { store[k] = String(v); } },
  location: { search: '', pathname: '/', origin: 'http://127.0.0.1' },
  navigator: { language: 'en' },
  AZU_I18N_PACKS: { locales },
  addEventListener: () => {},
  dispatchEvent: () => {},
  setTimeout: () => 0,
  clearTimeout: () => {},
  console,
  URLSearchParams,
};
ctx.window = ctx;
vm.runInNewContext(sharedSrc, ctx);
const res = {};
res.en_t = ctx.azuT('gw.release.deleted_toast', { tag: 'U0.2.0' });
res.en_fb = ctx.azuT('missing.key', 'Fallback');
ctx.azuApplyI18n();
res.en_dom = [elText.textContent, elBtn._attrs.title, elBtn._attrs['aria-label'], elToast.textContent];
ctx.azuSetLang('ja');
res.ja_t = ctx.azuT('gw.release.deleted_toast', { tag: 'U0.2.0' });
res.ja_dom = [elText.textContent, elBtn._attrs.title, elToast.textContent];
console.log(JSON.stringify(res));
"""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("Node.js unavailable")
        proc = subprocess.run(
            [node_bin, "-e", node_script],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node VM smoke test failed: {proc.stderr}")
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(out["en_t"], "Deleted Release U0.2.0")
        self.assertEqual(out["en_fb"], "Fallback")
        self.assertEqual(out["en_dom"], ["Delete", "Delete", "Delete", "Deleted Release U0.2.0"])
        self.assertEqual(out["ja_t"], "Release U0.2.0 を削除しました")
        self.assertEqual(out["ja_dom"], ["削除", "削除", "Release U0.2.0 を削除しました"])

    def test_legacy_zh_to_en_patterns_no_shadowing_and_no_cjk_leak(self):
        repo_root = Path(__file__).resolve().parents[1]
        packs = json.loads((repo_root / "tools" / "i18n_packs.json").read_text(encoding="utf-8"))
        compiled = []
        for idx, row in enumerate(packs.get("zh_to_en_patterns", [])):
            if isinstance(row, list) and len(row) >= 2:
                compiled.append((idx, row[0], row[1], re.compile(row[0])))

        def _synth(pat: str):
            s = pat
            if s.startswith("^"):
                s = s[1:]
            if s.endswith("$"):
                s = s[:-1]
            s = re.sub(r"\(\?:([^()|]+)(?:\|[^()]+)*\)", r"\1", s)
            s = re.sub(r"\(([^()|]+)\|[^()]+\)", r"\1", s)
            s = re.sub(r"\(\[\^[^\]]+\]\+\??\)", "SAMPLE", s)
            s = re.sub(r"\(\.\+\??\)", "SAMPLE", s)
            s = re.sub(r"\(\.\*\??\)", "SAMPLE", s)
            s = re.sub(r"\(\\d\+\)", "42", s)
            s = re.sub(r"\(\\S\+\)", "SAMPLE", s)
            s = re.sub(r"\(\[\\w\\-\.\]\+\)", "SAMPLE", s)
            s = re.sub(r"\\s\+", " ", s)
            s = re.sub(r"\\s\*", "", s)
            s = re.sub(r"\\([().\[\]{}+*?^$|\\])", r"\1", s)
            if any(c in s for c in ("(", ")", "[", "]", "\\", "|", "?", "*", "+")):
                return None
            return s

        shadowed = []
        cjk_leaks = []
        for idx, pat, _repl, rx in compiled:
            sample = _synth(pat)
            if not sample or not rx.search(sample):
                continue
            for j, pat2, repl2, rx2 in compiled:
                if rx2.search(sample):
                    if j != idx:
                        shadowed.append((idx, pat, j, pat2))
                    else:
                        out = rx2.sub(re.sub(r"\$(\d+)", r"\\\1", repl2), sample)
                        if re.search(r"[\u4e00-\u9fff]", out):
                            cjk_leaks.append((idx, pat, out))
                    break
        self.assertEqual(shadowed, [], f"Shadowed zh_to_en_patterns detected: {shadowed[:5]}")
        self.assertEqual(cjk_leaks, [], f"Residual CJK in zh_to_en_patterns output: {cjk_leaks[:5]}")
