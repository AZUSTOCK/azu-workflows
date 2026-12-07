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


    def test_hub_backup_manager_list_delete_and_traversal_guard(self):
        from tools import hub_server
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keep_file = root / "README.md"
            keep_file.write_text("# Keep me\n", encoding="utf-8")
            b1 = root / ".azu-backups" / "text_fix_20261205_120000"
            b1.mkdir(parents=True)
            (b1 / "a.md").write_text("backup", encoding="utf-8")
            b2 = root / "tools" / ".backups"
            b2.mkdir(parents=True)
            (b2 / "snap.json").write_text("{}", encoding="utf-8")

            listed = hub_server.list_repo_backups(root)
            self.assertEqual(listed["count"], 2)
            # Attempt deleting a real repo file + one valid backup
            res = hub_server.delete_repo_backups(root, ["README.md", "../outside", ".azu-backups/text_fix_20261205_120000"], use_trash=False)
            self.assertEqual(res["count"], 1)
            self.assertTrue(res["permanent"])
            self.assertTrue(keep_file.is_file())
            self.assertFalse(b1.exists())
            self.assertEqual(len(res["remaining"]), 1)


    def test_hub_backup_manager_windows_recycle_bin_no_silent_permanent_delete(self):
        from unittest import mock
        from tools import hub_server
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bk = root / ".azu-backups" / "snap.json"
            bk.parent.mkdir(parents=True)
            bk.write_text("{}", encoding="utf-8")
            with mock.patch.object(hub_server.tool_runtime, "can_use_recycle_bin", return_value=True), \
                 mock.patch.object(hub_server.tool_runtime, "send_to_recycle_bin", return_value=([], "Shell error")):
                res = hub_server.delete_repo_backups(root, [".azu-backups/snap.json"], use_trash=True)
                self.assertFalse(res["ok"])
                self.assertEqual(res["count"], 0)
                self.assertTrue(bk.is_file())
            with mock.patch.object(hub_server.tool_runtime, "can_use_recycle_bin", return_value=True), \
                 mock.patch.object(hub_server.tool_runtime, "send_to_recycle_bin", side_effect=lambda ps: ([p.unlink() or p for p in ps], "")):
                res2 = hub_server.delete_repo_backups(root, [".azu-backups/snap.json"], use_trash=True)
                self.assertTrue(res2["ok"])
                self.assertTrue(res2["trashed"])
                self.assertEqual(res2["count"], 1)
                self.assertFalse(bk.exists())

    def test_markdown_local_links_and_images_checker(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "docs").mkdir()
            (root / "docs" / "ok.md").write_text("# ok\n", encoding="utf-8")
            (root / "docs" / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            md = root / "README.md"
            md.write_text(
                "# Title\n"
                "[Valid](docs/ok.md#sec)\n"
                "![ValidImg](docs/pic.png \"cap\")\n"
                "[RootOk](/docs/ok.md)\n"
                "[Web](https://example.com/404.md)\n"
                "[Mail](mailto:a@example.com)\n"
                "[Anchor](#title)\n"
                "![Data](data:image/png;base64,AA==)\n"
                "[Template](docs/{name}.md)\n"
                "`[InlineCode](missing-inline.md)`\n"
                "``inline `tick` [MultiTick](missing-multi.md)``\n"
                "````markdown\n"
                "```python\n"
                "[NestedFence](missing-nested.md)\n"
                "````\n"
                "```markdown\n"
                "[Fenced](missing-fence.md)\n"
                "![FencedImg](missing-fence.png)\n"
                "```\n"
                "~~~md\n"
                "[TildeFenced](missing-tilde.md)\n"
                "~~~\n"
                "[BrokenLink](docs/nope.md?x=1#h)\n"
                "![BrokenImg](docs/nope.png)\n",
                encoding="utf-8",
            )
            res = text_inspector.scan_directory(str(root))
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["error"], 0)
            self.assertEqual(res["summary"]["warn"], 1)
            readme_it = next(x for x in res["items"] if x["rel_path"] == "README.md")
            codes = [(i["code"], i["detail"]) for i in readme_it["issues"]]
            self.assertEqual(len(codes), 2)
            self.assertEqual(codes[0][0], "MD_BROKEN_LINK")
            self.assertIn("docs/nope.md", codes[0][1])
            self.assertEqual(codes[1][0], "MD_BROKEN_IMAGE")
            self.assertIn("docs/nope.png", codes[1][1])
            # CLI default exits 0 on warnings, --strict-warn exits 1
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(text_inspector.main([str(root), "--json"]), 0)
                self.assertEqual(text_inspector.main([str(root), "--strict-warn", "--json"]), 1)

    def test_reusable_python_ci_and_gates_exist(self):
        wf_dir = Path(__file__).resolve().parent.parent / ".github" / "workflows"
        py_ci = (wf_dir / "reusable-python-ci.yml").read_text(encoding="utf-8")
        ci = (wf_dir / "ci.yml").read_text(encoding="utf-8")
        pages = (wf_dir / "reusable-pages-deploy.yml").read_text(encoding="utf-8")
        for content in (py_ci, ci, pages):
            self.assertIn("text_inspector", content)
        self.assertIn("error::SyntaxWarning", py_ci)
        self.assertIn("error::SyntaxWarning", ci)
        self.assertIn("rm -rf .azu-shared-workflows", py_ci)
        self.assertIn("rm -rf .azu-shared-workflows", pages)
        try:
            import yaml
            for content in (py_ci, ci, pages):
                parsed = yaml.safe_load(content)
                self.assertIsInstance(parsed, dict)
                self.assertIn("jobs", parsed)
        except ImportError:
            pass

    def test_repo_version_summary_includes_git_status_keys(self):
        import subprocess
        import init_workflow
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            (root / "a.txt").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "add", "a.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "feat: init"], cwd=root, check=True)
            (root / "dirty.txt").write_text("untracked\n", encoding="utf-8")
            summary = init_workflow._repo_version_summary(str(root))
            self.assertTrue(summary["git_branch"])
            self.assertEqual(summary["git_dirty"], 1)
            self.assertEqual(summary["git_ahead"], 0)
            self.assertEqual(summary["git_behind"], 0)
            self.assertIn("pending_release", summary)

    def test_markdown_tilde_unclosed_fence_and_pending_release_semver(self):
        from unittest import mock
        import init_workflow
        from scripts.version_log_studio import version_engine
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "bad.md").write_text("# Hi\n~~~bash\necho 1\n", encoding="utf-8")
            res = text_inspector.inspect_file(root / "bad.md", "bad.md", repo_root=root)
            self.assertEqual([i["code"] for i in res["issues"]], ["MD_FENCE_UNCLOSED"])

            with mock.patch.object(version_engine.VersionLogEngine, "resolve_all", return_value={
                "in_git": False, "latest_tag": "v1.2.0", "latest_log_version": "v1.1.0", "items": [],
            }):
                s_old = init_workflow._repo_version_summary(str(root))
                self.assertFalse(s_old["pending_release"])
            with mock.patch.object(version_engine.VersionLogEngine, "resolve_all", return_value={
                "in_git": False, "latest_tag": "v1.2.0", "latest_log_version": "v1.3.0", "items": [],
            }):
                s_new = init_workflow._repo_version_summary(str(root))
                self.assertTrue(s_new["pending_release"])

    def test_parse_git_status_porcelain_b_and_iter_repo_files_pruning(self):
        import init_workflow
        import tool_runtime
        self.assertEqual(
            init_workflow._parse_git_status_porcelain_b("## main...origin/main [ahead 3, behind 2]\n M a.py\n?? b.py\n"),
            ("main", 2, 3, 2),
        )
        self.assertEqual(
            init_workflow._parse_git_status_porcelain_b("## No commits yet on dev\n?? x.txt\n"),
            ("dev", 1, 0, 0),
        )
        self.assertEqual(
            init_workflow._parse_git_status_porcelain_b("## HEAD (no branch)\n"),
            ("HEAD", 0, 0, 0),
        )
        self.assertEqual(
            init_workflow._parse_git_status_porcelain_b("## feature/fast [ahead 1]\n"),
            ("feature/fast", 0, 1, 0),
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "node_modules" / "pkg").mkdir(parents=True)
            (root / "node_modules" / "pkg" / "skip.py").write_text("x", encoding="utf-8")
            (root / "src" / "deep" / "sub").mkdir(parents=True)
            (root / "src" / "ok.py").write_text("x", encoding="utf-8")
            (root / "src" / "deep" / "sub" / "too_deep.py").write_text("x", encoding="utf-8")
            got = [p.relative_to(root).as_posix() for p in tool_runtime.iter_repo_files(root, exts={".py"}, max_depth=1)]
            self.assertEqual(got, ["src/ok.py"])

    def test_fix_files_dedupes_and_handles_abs_path_inside_root(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f = root / "sub" / "bom.txt"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"\xef\xbb\xbfhello\n")
            res = text_inspector.fix_files(td, [str(f), "./sub/bom.txt", "sub\\bom.txt"])
            self.assertTrue(res["ok"])
            self.assertEqual(res["fixed"], ["sub/bom.txt"])
            self.assertEqual(res["count"], 1)
            self.assertEqual(f.read_bytes(), b"hello\n")
            self.assertTrue((root / res["backup_dir"] / "sub/bom.txt").is_file())


if __name__ == "__main__":
    unittest.main()
