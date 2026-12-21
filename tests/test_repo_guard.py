"""Unit tests for tools/repo_guard.py (stdlib only)."""
from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

WF_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = WF_ROOT / "tools"
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import repo_guard  # noqa: E402


class TestRepoGuard(unittest.TestCase):
    def test_clean_repository_passes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")
            (root / ".env.example").write_text("API_KEY=replace_me\n", encoding="utf-8")
            (root / "my_origin.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            res = repo_guard.scan_repository(root, mode="fs", forbid_ori=True)
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["error"], 0)
            self.assertEqual(res["summary"]["warn"], 0)

    def test_detects_backups_local_state_env_keys_and_ori(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "tools" / "config" / "backups").mkdir(parents=True)
            (root / "tools" / "config" / "backups" / "snap.json").write_text("{}", encoding="utf-8")
            (root / "tools" / ".backups").mkdir(parents=True)
            (root / "tools" / ".backups" / "old.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
            (root / ".azu-backups" / "run1").mkdir(parents=True)
            (root / ".azu-backups" / "run1" / "a.txt").write_text("x", encoding="utf-8")
            (root / "tools" / ".azu_python").write_text("python3\n", encoding="utf-8")
            (root / ".env.local").write_text("SECRET=1\n", encoding="utf-8")
            (root / "cert.pem").write_text("dummy\n", encoding="utf-8")
            (root / "art_ori.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
            res = repo_guard.scan_repository(root, mode="fs", forbid_ori=True)
            codes = {(f["rel_path"], f["code"]) for f in res["findings"]}
            self.assertIn(("tools/config/backups/snap.json", "FORBIDDEN_DIR"), codes)
            self.assertIn(("tools/.backups/old.zip", "FORBIDDEN_DIR"), codes)
            self.assertIn((".azu-backups/run1/a.txt", "FORBIDDEN_DIR"), codes)
            self.assertIn(("tools/.azu_python", "FORBIDDEN_FILE"), codes)
            self.assertIn((".env.local", "FORBIDDEN_ENV"), codes)
            self.assertIn(("cert.pem", "FORBIDDEN_KEY"), codes)
            self.assertIn(("art_ori.webp", "ORIGINAL_MEDIA"), codes)

    def test_detects_secrets_without_leaking_value_and_respects_inline_ignore(self):
        fake_gh = "ghp_" + "A1b2C3d4E5f6" * 3  # 36 chars after prefix
        fake_wh = "https://discord.com/api/webhooks/123456789012345678/" + "xY9_" * 10
        fake_pk = "-----BEGIN " + "PRIVATE KEY-----"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "leak.py").write_text(
                f"t = '{fake_gh}'\n"
                f"w = '{fake_wh}'\n"
                f"k = '{fake_pk}'\n"
                f"ok = '{fake_gh}'  # repo-guard: ignore\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                rc = repo_guard.main([td, "--mode", "fs", "--json"])
            self.assertEqual(rc, 1)
            raw_out = buf.getvalue()
            # Never echo matched credential values in report
            self.assertNotIn(fake_gh, raw_out)
            self.assertNotIn(fake_wh, raw_out)
            data = json.loads(raw_out)
            got = [(f["code"], f["detail"]) for f in data["findings"]]
            self.assertEqual(len(got), 3)
            self.assertEqual({c for c, _ in got}, {"SECRET_GITHUB_TOKEN", "SECRET_DISCORD_WEBHOOK", "SECRET_PRIVATE_KEY_HEADER"})

    def test_large_file_warn_strict_and_ignore_glob(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            big = root / "assets" / "big.bin"
            big.parent.mkdir(parents=True)
            big.write_bytes(b"\x00" * (200 * 1024))
            rc_warn = repo_guard.main([td, "--mode", "fs", "--max-file-mb", "0.1"])
            self.assertEqual(rc_warn, 0)
            rc_strict = repo_guard.main([td, "--mode", "fs", "--max-file-mb", "0.1", "--strict-warn"])
            self.assertEqual(rc_strict, 1)
            rc_ignored = repo_guard.main([td, "--mode", "fs", "--max-file-mb", "0.1", "--strict-warn", "--ignore", "assets/*.bin"])
            self.assertEqual(rc_ignored, 0)

    def test_git_mode_checks_only_tracked_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
            (root / "ok.txt").write_text("clean\n", encoding="utf-8")
            subprocess.run(["git", "add", "ok.txt"], cwd=root, check=True, capture_output=True)
            # Untracked backup & .env must NOT trigger errors in git mode
            (root / ".backups").mkdir()
            (root / ".backups" / "local.zip").write_bytes(b"zip")
            (root / ".env").write_text("X=1\n", encoding="utf-8")
            res = repo_guard.scan_repository(root, mode="auto")
            self.assertEqual(res["mode"], "git")
            self.assertEqual(res["summary"]["error"], 0)
            # Once tracked, repo_guard MUST fail
            subprocess.run(["git", "add", "-f", ".backups/local.zip"], cwd=root, check=True, capture_output=True)
            res2 = repo_guard.scan_repository(root, mode="auto")
            self.assertEqual(res2["summary"]["error"], 1)
            self.assertEqual(res2["findings"][0]["code"], "FORBIDDEN_DIR")


    def test_custom_multi_forbid_patterns_cli_and_gui_handler(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "originals" / "sub").mkdir(parents=True)
            (root / "originals" / "sub" / "hero.png").write_bytes(b"PNG")
            (root / "art_RAW.png").write_bytes(b"PNG")
            (root / "cover.PSD").write_bytes(b"PSD")
            (root / "art_ori.webp").write_bytes(b"WEBP")
            (root / "clean.webp").write_bytes(b"WEBP")

            # Multiple custom patterns (basename globs + directory prefix), case-insensitive, deduped against forbid_ori
            res = repo_guard.scan_repository(
                root,
                mode="fs",
                forbid_ori=True,
                forbid_patterns=["*_ori.*", "*_raw.*, *.psd", "originals/"],
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["forbid_patterns"], ["*_ori.*", "*_raw.*", "*.psd", "originals/"])
            pairs = [(f["rel_path"], f["code"]) for f in res["findings"]]
            self.assertIn(("art_ori.webp", "ORIGINAL_MEDIA"), pairs)
            self.assertNotIn(("art_ori.webp", "FORBIDDEN_PATTERN"), pairs)
            self.assertIn(("art_RAW.png", "FORBIDDEN_PATTERN"), pairs)
            self.assertIn(("cover.PSD", "FORBIDDEN_PATTERN"), pairs)
            self.assertIn(("originals/sub/hero.png", "FORBIDDEN_PATTERN"), pairs)
            self.assertEqual(res["summary"]["clean"], 1)

            # CLI repeatable & comma-separated --forbid-pattern
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                rc = repo_guard.main([td, "--mode", "fs", "--forbid-pattern", "*_raw.*,*.psd", "--forbid-pattern", "originals/**", "--json"])
            self.assertEqual(rc, 1)
            data = json.loads(buf.getvalue())
            matched_paths = {f["rel_path"] for f in data["findings"] if f["code"] == "FORBIDDEN_PATTERN"}
            self.assertEqual(matched_paths, {"art_RAW.png", "cover.PSD", "originals/sub/hero.png"})

            # GUI POST handler
            gui_res = repo_guard.handle_guard_post("/api/repo-guard/scan", {
                "target_dir": td,
                "mode": "fs",
                "forbid_ori": False,
                "forbid_patterns": ["*.psd", "*_ori.*"],
            })
            self.assertIsNotNone(gui_res)
            self.assertEqual({f["rel_path"] for f in gui_res["findings"]}, {"cover.PSD", "art_ori.webp"})

    def test_repo_guard_html_exists_zero_emoji_zero_inline_svg(self):
        import re as _re
        from tools import tool_runtime
        html = tool_runtime.read_html_bundle(TOOLS_DIR / "repo_guard.html")
        emoji_re = _re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        self.assertEqual(emoji_re.findall(html), [])
        self.assertNotIn("<svg", html.lower())
        hc = json.loads((TOOLS_DIR / "hub_config.json").read_text(encoding="utf-8"))
        self.assertIn("repo-guard", {t["id"] for t in hc["tools"]})


    def test_glob_leading_dot_slash_and_unified_ignore(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "assets" / "demo").mkdir(parents=True)
            (root / "art_ori.png").write_bytes(b"PNG")
            (root / "assets" / "demo" / "big.bin").write_bytes(b"\x00" * (200 * 1024))
            res = repo_guard.scan_repository(
                root,
                mode="fs",
                max_file_mb=0.1,
                forbid_patterns=["./*_ori.*"],
                ignore_globs=["./assets/demo/**"],
            )
            self.assertEqual(res["summary"]["ignored"], 1)
            self.assertEqual(res["summary"]["warn"], 0)
            self.assertEqual([(f["rel_path"], f["code"]) for f in res["findings"]], [("art_ori.png", "FORBIDDEN_PATTERN")])
            # Root-anchored dir/** must not match nested sub/dir/** unless prefixed with **/
            self.assertFalse(repo_guard._match_glob("sub/assets/a.bin", "a.bin", "assets/**"))
            self.assertTrue(repo_guard._match_glob("assets/sub/a.bin", "a.bin", "assets/**"))
            self.assertTrue(repo_guard._match_glob("sub/assets/a.bin", "a.bin", "**/assets/**"))

    def test_init_workflow_and_repo_guard_html_have_no_missing_dom_ids(self):
        import re as _re
        shared_txt = (TOOLS_DIR / "shared_ui.js").read_text(encoding="utf-8")
        shared_ids = set(_re.findall(r'\bid\s*=\s*["\']([A-Za-z0-9_:-]+)["\']', shared_txt))
        for fname in ("init_workflow.html", "repo_guard.html", "tool_scaffolder.html"):
            txt = (TOOLS_DIR / fname).read_text(encoding="utf-8")
            defined = set(_re.findall(r'\bid\s*=\s*\\?["\']([A-Za-z0-9_:-]+)\\?["\']', txt)) | shared_ids
            refs = set()
            for pat in (
                r'document\.getElementById\(\s*["\']([A-Za-z0-9_:-]+)["\']\s*\)',
                r'\$\(\s*["\']([A-Za-z0-9_:-]+)["\']\s*\)',
            ):
                refs.update(_re.findall(pat, txt))
            missing = sorted(refs - defined)
            self.assertEqual(missing, [], f"Missing DOM IDs in {fname}: {missing}")


    def test_repo_guard_json_config_roundtrip_and_cli_merge(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "hero.psd").write_bytes(b"PSD")
            (root / "extra_raw.png").write_bytes(b"PNG")
            (root / "skip" / "big.bin").parent.mkdir()
            (root / "skip" / "big.bin").write_bytes(b"\x00" * (200 * 1024))

            saved = repo_guard.save_repo_config(root, {
                "mode": "fs",
                "max_file_mb": 0.1,
                "forbid_ori": False,
                "forbid_patterns": ["*.psd"],
                "check_secrets": True,
                "ignore_globs": ["skip/**"],
            })
            self.assertTrue(saved["ok"] and saved["changed"])
            loaded = repo_guard.load_repo_config(root)
            self.assertTrue(loaded["ok"] and loaded["exists"])
            self.assertEqual(loaded["config"]["forbid_patterns"], ["*.psd"])

            # Default scan uses .repo_guard.json and merges explicit extra patterns
            res = repo_guard.scan_repository(root, forbid_patterns=["*_raw.*"])
            self.assertTrue(res["config_used"])
            self.assertEqual(res["summary"]["ignored"], 1)
            self.assertEqual({f["rel_path"] for f in res["findings"]}, {"hero.psd", "extra_raw.png"})

            # GUI/explicit use_config=False bypasses .repo_guard.json
            res_gui = repo_guard.handle_guard_post("/api/repo-guard/scan", {
                "target_dir": td,
                "mode": "fs",
                "forbid_patterns": [],
                "use_config": False,
            })
            self.assertEqual(res_gui["findings"], [])

            # CLI --no-config bypasses .repo_guard.json
            rc_cfg = repo_guard.main([td, "--json"])
            self.assertEqual(rc_cfg, 1)
            rc_nocfg = repo_guard.main([td, "--no-config", "--mode", "fs", "--json"])
            self.assertEqual(rc_nocfg, 0)


    def test_gitignore_preview_apply_dedupe_and_backup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1) Create new .gitignore when missing
            plan1 = repo_guard.handle_guard_post("/api/repo-guard/preview-gitignore", {
                "target_dir": td,
                "forbid_patterns": ["*.psd", "*_raw.*"],
                "forbid_ori": True,
            })
            self.assertTrue(plan1["ok"])
            self.assertFalse(plan1["exists"])
            self.assertTrue(plan1["changed"])
            self.assertEqual(plan1["added"], ["*.psd", "*_raw.*", "*_ori.*"])
            self.assertEqual(plan1["diff"]["status"], "added")
            self.assertIn("+*.psd", plan1["diff"]["diff_text"])

            res1 = repo_guard.handle_guard_post("/api/repo-guard/apply-gitignore", {
                "target_dir": td,
                "forbid_patterns": ["*.psd", "*_raw.*"],
                "forbid_ori": True,
            })
            self.assertTrue(res1["ok"])
            self.assertTrue(res1["written"])
            self.assertEqual(res1["backup_path"], "")
            gi = root / ".gitignore"
            self.assertTrue(gi.is_file())
            self.assertIn(repo_guard.GITIGNORE_SECTION_HEADER, gi.read_text(encoding="utf-8"))

            # 2) Re-running with same patterns (mixed case) is a clean no-op
            plan2 = repo_guard.plan_gitignore_update(root, ["*.PSD", "*_RAW.*"], include_forbid_ori=True)
            self.assertFalse(plan2["changed"])
            self.assertEqual(plan2["added"], [])
            self.assertEqual(len(plan2["skipped"]), 3)

            # 3) Appending extra user section, then inserting new rule keeps user section intact & creates backup
            gi.write_text(gi.read_text(encoding="utf-8") + "\n# User rules\ndist/\n", encoding="utf-8")
            res3 = repo_guard.apply_gitignore_update(root, ["*.psd", "*.clip", "DIST/"], backup=True)
            self.assertTrue(res3["written"])
            self.assertEqual(res3["added"], ["*.clip"])
            self.assertTrue(res3["backup_path"].startswith(".azu-backups/repo_guard_"))
            self.assertTrue((root / res3["backup_path"]).is_file())
            final_text = gi.read_text(encoding="utf-8")
            self.assertLess(final_text.index("*.clip"), final_text.index("# User rules"))
            self.assertEqual(final_text.count(repo_guard.GITIGNORE_SECTION_HEADER), 1)
            self.assertIn(".azu-backups/", final_text)

        from tools import tool_runtime
        html = tool_runtime.read_html_bundle(TOOLS_DIR / "repo_guard.html")
        self.assertIn('id="writeGitignoreBtn"', html)
        self.assertIn('id="copyGitRmBtn"', html)
        self.assertIn("AzuSaveGuard", html)
        self.assertNotIn("<svg", html.lower())


    def test_blank_max_file_mb_treated_as_zero_disabled(self):
        self.assertEqual(repo_guard._parse_max_file_mb(""), 0.0)
        self.assertEqual(repo_guard._parse_max_file_mb("   "), 0.0)
        self.assertEqual(repo_guard._parse_max_file_mb(None), repo_guard.DEFAULT_MAX_FILE_MB)
        self.assertEqual(repo_guard._parse_max_file_mb(-5), 0.0)
        self.assertEqual(repo_guard._normalize_mode("GIT"), "git")
        self.assertEqual(repo_guard._normalize_mode("bogus"), "auto")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "big.bin").write_bytes(b"0" * (2 * 1024 * 1024))
            res_blank = repo_guard.handle_guard_post("/api/repo-guard/scan", {
                "target_dir": str(root),
                "mode": "fs",
                "max_file_mb": "",
                "check_secrets": False,
            })
            self.assertTrue(res_blank["ok"])
            self.assertEqual([f for f in res_blank["findings"] if f["code"] == "LARGE_FILE"], [])

            saved = repo_guard.save_repo_config(root, {"mode": "fs", "max_file_mb": ""})
            self.assertTrue(saved["ok"])
            self.assertEqual(saved["config"]["max_file_mb"], 0.0)

        from tools import tool_runtime
        html = tool_runtime.read_html_bundle(TOOLS_DIR / "repo_guard.html")
        self.assertIn("function getMaxFileMb()", html)
        self.assertIn('placeholder="0（留空停用）"', html)
        self.assertIn('class="azu-table-wrap is-empty"', html)


    def test_preview_masks_secrets_blocks_traversal_and_reveal_missing(self):
        from tools import tool_runtime

        self.assertFalse(tool_runtime.reveal_path_in_os(Path("/nonexistent_azu_path_12345")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_tok = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
            (root / "sample.py").write_bytes(
                ("\n".join([f"line_{i} = {i}" for i in range(1, 10)] + [f"tok = '{fake_tok}'", "after = 1"]) + "\n").encode("utf-8")
            )
            (root / "bin.dat").write_bytes(b"\x00\x01\x02\x03")
            (root / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)

            pv = repo_guard.handle_guard_post("/api/repo-guard/preview", {
                "target_dir": str(root), "rel_path": "sample.py", "line": 10, "context": 2,
            })
            self.assertTrue(pv["ok"])
            self.assertEqual(pv["kind"], "text")
            self.assertTrue(pv["masked"])
            focus_rows = [r for r in pv["lines"] if r["is_focus"]]
            self.assertEqual(len(focus_rows), 1)
            self.assertNotIn(fake_tok, focus_rows[0]["text"])
            self.assertIn("ghp_••••89", focus_rows[0]["text"])

            pv_bin = repo_guard.preview_repo_file(root, "bin.dat")
            self.assertTrue(pv_bin["ok"])
            self.assertEqual(pv_bin["kind"], "binary")

            pv_img = repo_guard.preview_repo_file(root, "pic.png")
            self.assertTrue(pv_img["ok"])
            self.assertEqual(pv_img["kind"], "image")
            self.assertTrue(pv_img["data_uri"].startswith("data:image/png;base64,"))

            bad_pv = repo_guard.preview_repo_file(root, "../outside.txt")
            self.assertFalse(bad_pv["ok"])
            bad_rev = repo_guard.handle_guard_post("/api/repo-guard/reveal", {
                "target_dir": str(root), "rel_path": "../outside.txt",
            })
            self.assertFalse(bad_rev["ok"])

        from tools import tool_runtime
        html = tool_runtime.read_html_bundle(TOOLS_DIR / "repo_guard.html")
        self.assertIn('id="rgPreviewModal"', html)
        self.assertIn('data-reveal=', html)
        self.assertIn('data-ignore=', html)
        self.assertNotIn("<svg", html.lower())

if __name__ == "__main__":
    unittest.main()
