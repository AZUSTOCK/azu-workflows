import json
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
