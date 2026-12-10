"""Offline unit tests for Phase 5C tools/link_checker.py & reusable-link-check.yml."""
from __future__ import annotations

import ast
import http.server
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools import link_checker as lc

ROOT = Path(__file__).resolve().parent.parent


class _MockLinkHandler(http.server.BaseHTTPRequestHandler):
    flaky_hits = 0

    def log_message(self, format, *args):  # noqa: A002
        return

    def do_HEAD(self):
        if self.path == "/ok":
            self.send_response(200)
            self.end_headers()
        elif self.path == "/redir":
            self.send_response(301)
            self.send_header("Location", "/ok")
            self.end_headers()
        elif self.path == "/get-only":
            self.send_response(405)
            self.end_headers()
        elif self.path == "/forbidden":
            self.send_response(403)
            self.end_headers()
        elif self.path == "/flaky":
            _MockLinkHandler.flaky_hits += 1
            self.send_response(503 if _MockLinkHandler.flaky_hits == 1 else 200)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self):
        if self.path in ("/ok", "/get-only"):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        elif self.path == "/forbidden":
            self.send_response(403)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()


class TestLinkChecker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _MockLinkHandler.flaky_hits = 0
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockLinkHandler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thr = threading.Thread(target=cls.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        cls.thr.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_extraction_respects_code_blocks_ignore_marker_and_json(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "README.md").write_bytes((
                f"Check [good]({self.base}/ok#frag).\n"
                f"```\n{self.base}/in-code-block\n```\n"
                f"Skip {self.base}/ignored-line <!-- link-check: ignore -->\n"
                "Also skip https://example.com/demo and http://localhost:8000/dev\n"
            ).encode("utf-8"))
            (repo / "data.json").write_bytes(json.dumps({
                "$schema": f"{self.base}/schema-skipped",
                "url": f"{self.base}/get-only",
            }).encode("utf-8"))

            col = lc.collect_external_links(repo, allow_local=True)
            self.assertTrue(col["ok"])
            urls = set(col["url_map"].keys())
            self.assertIn(f"{self.base}/ok", urls)
            self.assertIn(f"{self.base}/get-only", urls)
            self.assertNotIn(f"{self.base}/in-code-block", urls)
            self.assertNotIn(f"{self.base}/ignored-line", urls)
            self.assertNotIn(f"{self.base}/schema-skipped", urls)

    def test_live_local_server_probing_retry_fallback_and_cli_exit_codes(self):
        _MockLinkHandler.flaky_hits = 0
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "doc.md").write_bytes((
                f"- {self.base}/ok\n"
                f"- {self.base}/redir\n"
                f"- {self.base}/get-only\n"
                f"- {self.base}/flaky\n"
                f"- {self.base}/forbidden\n"
                f"- {self.base}/missing\n"
            ).encode("utf-8"))

            rep = lc.check_repository_links(repo, allow_local=True, retries=1, timeout=5.0)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["summary"]["total_urls"], 6)
            self.assertEqual(rep["summary"]["ok"], 4)
            self.assertEqual(rep["summary"]["warn"], 1)
            self.assertEqual(rep["summary"]["broken"], 1)

            # --strict fails on broken; ignoring /missing passes --strict but fails --strict-warn
            self.assertEqual(lc.main([str(repo), "--allow-local", "--strict"]), 1)
            self.assertEqual(lc.main([str(repo), "--allow-local", "--ignore-url", "*/missing", "--strict"]), 0)
            self.assertEqual(lc.main([str(repo), "--allow-local", "--ignore-url", "*/missing", "--strict-warn"]), 1)

            # --dry-run + --json + GITHUB_STEP_SUMMARY
            sum_file = Path(td) / "summary.md"
            old_sum = os.environ.get("GITHUB_STEP_SUMMARY")
            os.environ["GITHUB_STEP_SUMMARY"] = str(sum_file)
            try:
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = lc.main([str(repo), "--allow-local", "--dry-run", "--json"])
                self.assertEqual(rc, 0)
                parsed = json.loads(buf.getvalue())
                self.assertTrue(parsed["dry_run"])
                self.assertEqual(parsed["summary"]["total_urls"], 6)
                self.assertIn("External Link Check", sum_file.read_text(encoding="utf-8"))
            finally:
                if old_sum is None:
                    os.environ.pop("GITHUB_STEP_SUMMARY", None)
                else:
                    os.environ["GITHUB_STEP_SUMMARY"] = old_sum

    def test_workflow_wiring_and_c1_length(self):
        wf = (ROOT / ".github/workflows/reusable-link-check.yml").read_text(encoding="utf-8")
        for tok in ("workflow_call:", "tools/link_checker.py", "ignore_domains:", "strict_warn:", "--retries"):
            self.assertIn(tok, wf)

        tree = ast.parse((ROOT / "tools/link_checker.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                self.assertLess(span, 130, f"{node.name} is {span} lines (>=130)")


if __name__ == "__main__":
    unittest.main()
