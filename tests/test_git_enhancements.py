"""Unit tests for the 5 Git enhancement features across Version Log Studio, Hub, Repo Guard, and Changelog."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "tools"), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_changelog  # noqa: E402
from scripts.version_log_studio.version_engine import VersionLogEngine  # noqa: E402
from tools import hub_server, init_workflow, repo_guard  # noqa: E402


def _init_git_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(repo), check=True)


class TestGitEnhancements(unittest.TestCase):
    def test_1_selective_staging_diff_and_repo_guard_commit_gate(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_git_repo(repo)
            (repo / "keep.txt").write_text("hello\n", encoding="utf-8")
            subprocess.run(["git", "add", "keep.txt"], cwd=str(repo), check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)

            (repo / "keep.txt").write_text("hello world\n", encoding="utf-8")
            (repo / "draft.txt").write_text("untracked draft\n", encoding="utf-8")
            (repo / ".env").write_text("SECRET_KEY=12345\n", encoding="utf-8")

            eng = VersionLogEngine(repo, config_store_dir=repo / ".vls_cfg")

            # Diff on modified tracked file
            diff_res = eng.git_file_diff("keep.txt")
            self.assertTrue(diff_res["ok"])
            self.assertIn("+hello world", diff_res["diff"])

            # Guard blocks committing forbidden .env
            blocked = eng.git_commit_all("bad commit", paths=[".env"], run_guard=True)
            self.assertFalse(blocked["ok"])
            self.assertTrue(blocked.get("blocked_by_guard"))

            # Selective staging commits only keep.txt and leaves draft.txt untouched
            ok_res = eng.git_commit_all("update keep only", paths=["keep.txt"], run_guard=True)
            self.assertTrue(ok_res["ok"], ok_res)
            self.assertTrue(ok_res["commit_hash"])
            st = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo), capture_output=True, text=True, check=True)
            self.assertNotIn("keep.txt", st.stdout)
            self.assertIn("draft.txt", st.stdout)

    def test_2_local_git_tag_create_alignment_and_delete(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_git_repo(repo)
            (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=str(repo), check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)

            eng = VersionLogEngine(repo, config_store_dir=repo / ".vls_cfg")
            c_res = eng.git_tag_create("v1.2.3", "Release v1.2.3", push=False)
            self.assertTrue(c_res["ok"], c_res)
            self.assertEqual(c_res["preflight"]["summary"]["latest_local_tag"], "v1.2.3")
            self.assertIn("v1.2.3", c_res["preflight"]["summary"]["local_tags"])

            d_res = eng.git_tag_delete("v1.2.3", remote=False)
            self.assertTrue(d_res["ok"], d_res)
            self.assertNotIn("v1.2.3", d_res["preflight"]["summary"]["local_tags"])

    def test_3_hub_git_summary_and_fetch_all_managed_repos(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            remote = base / "remote.git"
            repo = base / "proj"
            subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
            repo.mkdir()
            _init_git_repo(repo)
            (repo / "a.txt").write_text("v1\n", encoding="utf-8")
            subprocess.run(["git", "add", "a.txt"], cwd=str(repo), check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)
            subprocess.run(["git", "remote", "add", "origin", str(remote)], cwd=str(repo), check=True)
            subprocess.run(["git", "push", "-q", "-u", "origin", "HEAD"], cwd=str(repo), check=True)
            (repo / "dirty.txt").write_text("x\n", encoding="utf-8")

            summary = hub_server._probe_repo_git_summary(repo)
            self.assertTrue(summary["in_git"])
            self.assertEqual(summary["dirty"], 1)

            reg_path = base / ".managed_repos.json"
            reg_path.write_text(json.dumps([{"repo_name": "proj", "target_dir": str(repo)}]), encoding="utf-8")
            with mock.patch.object(init_workflow, "REGISTRY_PATH", reg_path):
                res = hub_server.fetch_all_managed_repos(ROOT)
            self.assertTrue(res["ok"])
            self.assertEqual(res["fetched"], 1)
            self.assertEqual(res["failed"], 0)
            self.assertTrue(res["drift"]["repos"][0]["git"]["in_git"])

    def test_4_repo_guard_staged_mode_and_precommit_hook_lifecycle(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_git_repo(repo)
            (repo / "ok.txt").write_text("clean\n", encoding="utf-8")
            (repo / ".env").write_text("TOKEN=1\n", encoding="utf-8")
            subprocess.run(["git", "add", "ok.txt"], cwd=str(repo), check=True)

            # --staged only sees ok.txt, not unstaged .env
            rep_clean = repo_guard.scan_repository(repo, mode="staged", use_config=False)
            self.assertTrue(rep_clean["ok"])
            self.assertEqual(rep_clean["summary"]["error"], 0)

            # Install, verify, and uninstall pre-commit hook
            st0 = repo_guard.get_precommit_hook_status(repo)
            self.assertTrue(st0["in_git"])
            self.assertFalse(st0["installed"])

            inst = repo_guard.install_precommit_hook(repo, wf_root=ROOT)
            self.assertTrue(inst["ok"], inst)
            self.assertTrue(inst["installed"])
            self.assertTrue((repo / ".githooks" / "pre-commit").is_file())

            uninst = repo_guard.uninstall_precommit_hook(repo)
            self.assertTrue(uninst["ok"], uninst)
            self.assertFalse(uninst["installed"])
            self.assertFalse((repo / ".githooks" / "pre-commit").exists())

    def test_5_build_changelog_aggregates_visible_logs_and_checks_freshness(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            for ver, hidden, date_s, md in [
                ("v0.1.0", False, "2026-10-01", "# [NEW] Initial\n\n## Added\n- First release\n"),
                ("v0.2.0", False, "2026-11-01", "# [FEATURE] Second\n\n## Added\n- New tool\n"),
                ("v0.3.0", True, "2026-12-01", "# [WIP] Hidden draft\n\n## Added\n- Secret WIP\n"),
            ]:
                d = repo / "logs" / "v0" / ver
                d.mkdir(parents=True)
                (d / "detail.json").write_text(json.dumps({"version": ver, "date": date_s, "hidden": hidden}), encoding="utf-8")
                (d / "update.md").write_text(md, encoding="utf-8")

            res = build_changelog.write_changelog(repo)
            self.assertTrue(res["ok"])
            self.assertTrue(res["written"])
            self.assertEqual(res["entries"], 2)
            out_txt = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
            self.assertIn("## [v0.2.0] - 2026-11-01", out_txt)
            self.assertIn("## [v0.1.0] - 2026-10-01", out_txt)
            self.assertNotIn("v0.3.0", out_txt)
            self.assertLess(out_txt.index("v0.2.0"), out_txt.index("v0.1.0"))

            # --check passes when up to date
            self.assertEqual(build_changelog.main([str(repo), "--check"]), 0)




class TestGitWorkbenchSourceControl(unittest.TestCase):
    def test_file_diff_partial_revert_stage_commit_and_explorer(self):
        import subprocess
        from tools import git_workbench as gw

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            subprocess.run(["git", "init", "-b", "main"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=root, check=True, capture_output=True)
            sub = root / "src"
            sub.mkdir()
            f = sub / "app.py"
            f.write_text("line1\nline2\nline3\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "add", "-A"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "initial"], cwd=root, check=True, capture_output=True)

            # Modify file with CRLF (simulating Windows working tree) and verify LF normalization
            f.write_text("line1\r\nline2_mod\r\nline3\r\n", encoding="utf-8", newline="")
            diff_res = gw.git_working_file_diff(root, "src/app.py")
            self.assertTrue(diff_res["ok"])
            self.assertEqual(len(diff_res["file_diffs"]), 1)
            self.assertEqual(diff_res["file_diffs"][0]["old_text"], "line1\nline2\nline3\n")
            self.assertEqual(diff_res["file_diffs"][0]["new_text"], "line1\nline2_mod\nline3\n")

            # Apply partial revert text with automatic backup
            apply_res = gw.git_apply_file_text(root, "src/app.py", "line1\nline2_partial\nline3\n")
            self.assertTrue(apply_res["ok"])
            self.assertTrue(apply_res["backup_rel"].startswith(".azu-backups/git_discard/"))
            self.assertEqual(f.read_text(encoding="utf-8"), "line1\nline2_partial\nline3\n")

            # Stage, unstage, stage again, and commit
            st_res = gw.git_stage_files(root, ["src/app.py"], unstage=False)
            self.assertTrue(st_res["ok"])
            un_res = gw.git_stage_files(root, ["src/app.py"], unstage=True)
            self.assertTrue(un_res["ok"])
            c_res = gw.git_commit(root, "feat: partial update", stage_all=True)
            self.assertTrue(c_res["ok"])

            # Explorer tree & read-only preview
            tree_res = gw.git_list_repo_tree(root)
            self.assertTrue(tree_res["ok"])
            self.assertIn("src/app.py", tree_res["files"])
            self.assertFalse(any(p.startswith(".git/") or p.startswith(".azu-backups/") for p in tree_res["files"]))
            prev_res = gw.git_read_file_preview(root, "src/app.py")
            self.assertTrue(prev_res["ok"])
            self.assertFalse(prev_res["binary"])
            self.assertIn("line2_partial", prev_res["content"])




    def test_gh_actions_management_and_dispatch_parser(self):
        from unittest.mock import patch
        import tools.git_workbench as gw

        # 1. Local workflow_dispatch parser detects release.yml inputs
        parsed = gw._parse_local_workflow_dispatch(ROOT)
        self.assertIn("release.yml", parsed)
        self.assertTrue(parsed["release.yml"]["has_dispatch"])
        inp_names = {x["name"]: x for x in parsed["release.yml"]["inputs"]}
        self.assertIn("draft", inp_names)
        self.assertEqual(inp_names["draft"]["type"], "boolean")
        self.assertIn("reusable-log-release.yml", parsed)
        self.assertFalse(parsed["reusable-log-release.yml"]["has_dispatch"])

        # 1b. Stdlib fallback parser works identically when PyYAML is unavailable
        import sys
        with patch.dict(sys.modules, {"yaml": None}):
            parsed_fb = gw._parse_local_workflow_dispatch(ROOT)
        self.assertTrue(parsed_fb["release.yml"]["has_dispatch"])
        fb_names = {x["name"]: x for x in parsed_fb["release.yml"]["inputs"]}
        self.assertIn("draft", fb_names)
        self.assertEqual(fb_names["draft"]["type"], "boolean")
        self.assertIs(fb_names["draft"]["default"], True)
        self.assertFalse(parsed_fb["reusable-log-release.yml"]["has_dispatch"])

        # 2. gh_workflow_run / toggle / cancel / delete validation & command args
        calls = []

        def fake_run_gh(_root, args, timeout=25, stdin_text=None):
            calls.append(list(args))
            return 0, "ok", ""

        with patch.object(gw, "_resolve_git_root", return_value=(ROOT, "")), patch.object(gw, "_run_gh", side_effect=fake_run_gh):
            r1 = gw.gh_workflow_run(ROOT, "release.yml", "main", {"draft": True, "prerelease": False})
            self.assertTrue(r1["ok"])
            self.assertEqual(calls[-1], ["workflow", "run", "release.yml", "--ref", "main", "-f", "draft=true", "-f", "prerelease=false"])

            bad_wf = gw.gh_workflow_run(ROOT, "../evil.yml", "main")
            self.assertFalse(bad_wf["ok"])

            r2 = gw.gh_workflow_toggle(ROOT, "release.yml", enable=False)
            self.assertTrue(r2["ok"])
            self.assertEqual(calls[-1], ["workflow", "disable", "release.yml"])

            r3 = gw.gh_workflow_toggle(ROOT, "release.yml", enable=True)
            self.assertTrue(r3["ok"])
            self.assertEqual(calls[-1], ["workflow", "enable", "release.yml"])

            r4 = gw.gh_run_cancel(ROOT, "123456")
            self.assertTrue(r4["ok"])
            self.assertEqual(calls[-1], ["run", "cancel", "123456"])

            r5 = gw.gh_run_delete(ROOT, "123456")
            self.assertTrue(r5["ok"])
            self.assertEqual(calls[-1], ["run", "delete", "123456"])

            self.assertFalse(gw.gh_run_cancel(ROOT, "abc")["ok"])
            self.assertFalse(gw.gh_run_delete(ROOT, "abc")["ok"])


if __name__ == "__main__":
    unittest.main()
