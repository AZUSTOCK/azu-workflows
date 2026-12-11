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
