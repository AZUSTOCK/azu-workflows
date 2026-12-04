"""Unit tests for tools/text_inspector.py."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from tools import text_inspector


class TextInspectorTests(unittest.TestCase):
    def test_detects_trailing_utf16_nul_and_fixes_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            md = root / "README.md"
            md.write_bytes(b"# Title\n\nClean body.\n#\x00 \x00a\x00z\x00u\x00\r\x00\n\x00")
            res = text_inspector.scan_directory(str(root))
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["error"], 1)
            item = res["items"][0]
            self.assertTrue(item["auto_fixable"])
            self.assertTrue(any(i["code"] == "NULL_BYTES" for i in item["issues"]))

            fx = text_inspector.fix_files(str(root), ["README.md"])
            self.assertEqual(fx["count"], 1)
            self.assertTrue((root / fx["backup_dir"] / "README.md").is_file())
            self.assertEqual(md.read_bytes(), b"# Title\n\nClean body.\n")

    def test_detects_mojibake_bom_json_and_unclosed_fence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bad.json").write_bytes(b"\xef\xbb\xbf{\"a\": \xef\xbf\xbd}")
            (root / "open.md").write_text("# Hi\n\n```python\nprint(1)\n", encoding="utf-8")
            (root / "ok.md").write_text("# Clean\n\nAll good.\n", encoding="utf-8")
            res = text_inspector.scan_directory(str(root))
            by_name = {it["rel_path"]: it for it in res["items"]}
            bad_codes = {i["code"] for i in by_name["bad.json"]["issues"]}
            self.assertIn("UTF8_BOM", bad_codes)
            self.assertIn("MOJIBAKE_FFFD", bad_codes)
            self.assertIn("JSON_SYNTAX", bad_codes)
            md_codes = {i["code"] for i in by_name["open.md"]["issues"]}
            self.assertIn("MD_FENCE_UNCLOSED", md_codes)
            self.assertEqual(by_name["ok.md"]["status"], "clean")



    def test_fixes_utf16_bom_trailing_fragment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            md = root / "README.md"
            md.write_bytes(b"# Title\n\xff\xfe#\x00 \x00a\x00z\x00u\x00\r\x00\n\x00")
            fx = text_inspector.fix_files(str(root), ["README.md"])
            self.assertEqual(fx["count"], 1)
            self.assertEqual(md.read_bytes(), b"# Title\n")

if __name__ == "__main__":
    unittest.main()
