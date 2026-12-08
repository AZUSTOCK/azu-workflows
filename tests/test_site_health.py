"""Unit tests for Phase 5A site_health_check (feed.xml + size diff baseline)."""
from __future__ import annotations

import ast
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import site_health_check as shc

ROOT = Path(__file__).resolve().parent.parent


class TestSiteHealthPhase5A(unittest.TestCase):
    def test_standard_files_includes_feed_xml(self):
        self.assertIn("feed.xml", shc.STANDARD_SITE_FILES)
        with tempfile.TemporaryDirectory() as td:
            pub = Path(td) / "pub"
            pub.mkdir()
            (pub / "index.html").write_bytes(b"<h1>ok</h1>")
            (pub / "feed.xml").write_bytes(b"<feed/>")
            h = shc.check_publish_dir(pub)
            self.assertTrue(h["standard"]["feed.xml"])
            self.assertFalse(h["standard"]["sitemap.xml"])
            md = shc.format_summary_md(h)
            self.assertIn("`feed.xml`: OK", md)
            self.assertIn("`sitemap.xml`: missing", md)

    def test_snapshot_roundtrip_and_size_diff_growth_warning(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pub = tmp / "pub"
            pub.mkdir()
            (pub / "index.html").write_bytes(b"a" * 1000)
            (pub / "app.js").write_bytes(b"b" * 2000)
            snap = tmp / "snap.json"

            h1 = shc.check_publish_dir(pub)
            shc.write_size_snapshot(h1, snap)
            raw_snap = snap.read_bytes()
            self.assertNotIn(b"\r", raw_snap)
            parsed = json.loads(raw_snap.decode("utf-8"))
            self.assertEqual(parsed["total_bytes"], 3000)
            self.assertEqual(parsed["file_count"], 2)

            # Grow app.js and add big.webp, remove index.html
            (pub / "index.html").unlink()
            (pub / "app.js").write_bytes(b"b" * 3500)
            (pub / "big.webp").write_bytes(b"c" * 5000)

            h2 = shc.check_publish_dir(pub)
            diff = shc.compare_publish_baseline(h2["file_map"], snap, warn_kb=5, warn_pct=20.0)
            self.assertTrue(diff["available"])
            self.assertEqual(diff["prev_total_bytes"], 3000)
            self.assertEqual(diff["curr_total_bytes"], 8500)
            self.assertEqual(diff["delta_bytes"], 5500)
            self.assertEqual(diff["added_count"], 1)
            self.assertEqual(diff["removed_count"], 1)
            self.assertEqual(diff["changed_count"], 1)
            self.assertTrue(diff["warning"])
            self.assertEqual(diff["top_growth"][0]["path"], "big.webp")
            self.assertEqual(diff["top_shrink"][0]["path"], "index.html")

            md = shc.format_summary_md(h2, size_diff=diff)
            self.assertIn("Size diff vs baseline", md)
            self.assertIn("[WARNING]", md)
            self.assertIn("`big.webp`", md)

    def test_baseline_supports_list_inventory_and_missing_file(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            missing = tmp / "nope.json"
            res_missing = shc.compare_publish_baseline({"a.txt": 10}, missing)
            self.assertFalse(res_missing["available"])
            self.assertFalse(res_missing["warning"])

            inv = tmp / "inventory.json"
            inv.write_bytes(json.dumps({
                "files": [
                    {"path": "index.html", "size": 100},
                    {"rel_path": "style.css", "bytes": 200},
                ]
            }).encode("utf-8"))
            diff = shc.compare_publish_baseline({"index.html": 120, "style.css": 180}, inv, warn_kb=10, warn_pct=10.0)
            self.assertTrue(diff["available"])
            self.assertEqual(diff["delta_bytes"], 0)
            self.assertEqual(diff["changed_count"], 2)
            self.assertFalse(diff["warning"])

    def test_cli_strict_size_diff_and_github_output(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pub = tmp / "pub"
            pub.mkdir()
            (pub / "index.html").write_bytes(b"x" * 1000)
            base = tmp / "base.json"
            out_snap = tmp / "next.json"
            gh_out = tmp / "gh_out.txt"

            self.assertEqual(shc.main(["--publish-dir", str(pub), "--write-snapshot", str(base)]), 0)
            (pub / "bundle.js").write_bytes(b"y" * 2048)

            old_gh = os.environ.get("GITHUB_OUTPUT")
            os.environ["GITHUB_OUTPUT"] = str(gh_out)
            try:
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc_warn = shc.main([
                        "--publish-dir", str(pub),
                        "--baseline-json", str(base),
                        "--write-snapshot", str(out_snap),
                        "--size-warn-kb", "1",
                        "--size-warn-pct", "50",
                        "--json",
                    ])
                self.assertEqual(rc_warn, 0)
                payload = json.loads(buf.getvalue())
                self.assertTrue(payload["size_diff"]["warning"])
                self.assertNotIn("file_map", payload["health"])
                self.assertTrue(out_snap.is_file())
                self.assertIn("size_delta=+", gh_out.read_text(encoding="utf-8"))

                rc_fail = shc.main([
                    "--publish-dir", str(pub),
                    "--baseline-json", str(base),
                    "--size-warn-kb", "1",
                    "--strict-size-diff",
                ])
                self.assertEqual(rc_fail, 1)
            finally:
                if old_gh is None:
                    os.environ.pop("GITHUB_OUTPUT", None)
                else:
                    os.environ["GITHUB_OUTPUT"] = old_gh

    def test_reusable_pages_deploy_wires_size_diff_and_c1_length(self):
        wf = (ROOT / ".github/workflows/reusable-pages-deploy.yml").read_text(encoding="utf-8")
        for tok in ("feed.xml", "size_baseline_json:", "size_snapshot_out:", "size_warn_kb:", "size_warn_pct:", "strict_size_diff:", "size_delta:"):
            self.assertIn(tok, wf)

        tree = ast.parse((ROOT / "scripts/site_health_check.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                self.assertLess(span, 130, f"{node.name} is {span} lines (>=130)")


if __name__ == "__main__":
    unittest.main()
