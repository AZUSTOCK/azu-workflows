"""Unit tests for Phase 5B tools/svg_auditor.py."""
from __future__ import annotations

import ast
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools import svg_auditor

ROOT = Path(__file__).resolve().parent.parent


class TestSvgAuditor(unittest.TestCase):
    def test_detects_unused_missing_and_inline_svgs(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "tools").mkdir()
            (repo / "tools/svgs.json").write_bytes(json.dumps({
                "_meta": "ignored",
                "usedIcon": "<svg/>",
                "dynamicIcon": "<svg/>",
                "unusedIcon": "<svg/>",
            }).encode("utf-8"))
            (repo / "index.html").write_bytes((
                '<span data-svg="usedIcon"></span>\n'
                '<span data-svg="brokenIcon"></span>\n'
                '<svg viewBox="0 0 24 24"><path d="M0 0"/></svg>\n'
                '<svg viewBox="0 0 24 24"></svg> <!-- svg-audit: ignore -->\n'
            ).encode("utf-8"))
            (repo / "app.js").write_bytes((
                'const map = { a: "dynamicIcon" };\n'
                'const bg = "url(data:image/svg+xml,<svg/>)";\n'
            ).encode("utf-8"))

            rep = svg_auditor.audit_svgs(repo)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["total_keys"], 3)
            self.assertEqual(rep["unused_keys"], ["unusedIcon"])
            self.assertEqual(len(rep["missing_refs"]), 1)
            self.assertEqual(rep["missing_refs"][0]["key"], "brokenIcon")
            self.assertEqual(len(rep["inline_svgs"]), 1)
            self.assertEqual(rep["inline_svgs"][0]["line"], 3)

            # Strict flags
            self.assertEqual(svg_auditor.main([str(repo), "--strict-unused"]), 1)
            self.assertEqual(svg_auditor.main([str(repo), "--strict-missing"]), 1)
            self.assertEqual(svg_auditor.main([str(repo), "--strict-inline"]), 1)

            # Ignore glob skips index.html
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = svg_auditor.main([str(repo), "--ignore", "index.html", "--strict-inline", "--strict-missing", "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(parsed["missing_refs"], [])
            self.assertEqual(parsed["inline_svgs"], [])

    def test_auto_discovers_main_page_layout_and_c1_length(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "tools/config").mkdir(parents=True)
            (repo / "tools/config/svgs.json").write_bytes(json.dumps({
                "pin": "<svg/>",
                "endMarkers": ["<svg/>"],
            }).encode("utf-8"))
            (repo / "app.js").write_bytes(b"const a = GLOBAL_SVGS.pin; const b = GLOBAL_SVGS['endMarkers'];\n")
            rep = svg_auditor.audit_svgs(repo)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["svgs_file"], "tools/config/svgs.json")
            self.assertEqual(rep["unused_keys"], [])
            self.assertEqual(rep["missing_refs"], [])

        tree = ast.parse((ROOT / "tools/svg_auditor.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                self.assertLess(span, 130, f"{node.name} is {span} lines (>=130)")

    def test_markdown_inline_svg_refs_without_code_false_positives(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "tools/config").mkdir(parents=True)
            (repo / "tools/config/svgs.json").write_text(json.dumps({
                "articleIcon": "<svg/>",
                "codeExampleOnly": "<svg/>",
                "plainWord": "<svg/>",
            }), encoding="utf-8")
            (repo / "post.md").write_text(
                "Hello :svg[articleIcon|accent|1.2em]: world plainWord\n"
                "Inline `:svg[codeExampleOnly]:`\n"
                "```markdown\n:svg[codeExampleOnly]:\n<svg></svg>\n```\n",
                encoding="utf-8",
            )
            rep = svg_auditor.audit_svgs(repo)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["unused_keys"], ["codeExampleOnly", "plainWord"])
            self.assertEqual(rep["inline_svgs"], [])

    def test_runs_cleanly_on_azu_workflows_repo(self):
        rep = svg_auditor.audit_svgs(ROOT)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["svgs_file"], "tools/svgs.json")
        self.assertEqual(rep["missing_refs"], [])


if __name__ == "__main__":
    unittest.main()
