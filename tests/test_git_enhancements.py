"""Unit tests for the 5 Git enhancement features across Version Log Studio, Hub, Repo Guard, and Changelog."""
from __future__ import annotations

import json
import os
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
from tools import git_workbench, hub_server, init_workflow, repo_guard  # noqa: E402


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

            # AZU_BUILD_CHANGELOG_MODE=check detects stale CHANGELOG.md and passes when fresh
            with mock.patch.dict(os.environ, {"AZU_BUILD_CHANGELOG_MODE": "check"}):
                self.assertEqual(build_changelog.main([str(repo)]), 0)
            (repo / "CHANGELOG.md").write_text("stale\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"AZU_BUILD_CHANGELOG_MODE": "check"}):
                self.assertEqual(build_changelog.main([str(repo)]), 1)
            with mock.patch.dict(os.environ, {"AZU_BUILD_CHANGELOG_MODE": "generate"}):
                self.assertEqual(build_changelog.main([str(repo)]), 0)
            self.assertIn("## [v0.2.0] - 2026-11-01", (repo / "CHANGELOG.md").read_text(encoding="utf-8"))

            # Built-in Hub task auto-mounted with generate/check options and deep-copy isolation
            merged = hub_server.merge_builtin_hub_tasks([])
            cl_task = next((t for t in merged if t.get("id") == "build_changelog"), None)
            self.assertIsNotNone(cl_task)
            self.assertEqual(cl_task["option_select"]["env"], "AZU_BUILD_CHANGELOG_MODE")
            self.assertEqual([o["value"] for o in cl_task["option_select"]["options"]], ["generate", "check"])
            cl_task["option_select"]["options"].append({"value": "mutated", "label": "Mutated"})
            merged_again = hub_server.merge_builtin_hub_tasks([])
            cl_again = next(t for t in merged_again if t.get("id") == "build_changelog")
            self.assertEqual([o["value"] for o in cl_again["option_select"]["options"]], ["generate", "check"])

        # Singular log/ fallback and missing-logs error guard
        with tempfile.TemporaryDirectory() as td_sing:
            sing = Path(td_sing)
            d = sing / "log" / "v1" / "v1.0.0"
            d.mkdir(parents=True)
            (d / "detail.json").write_text(json.dumps({"version": "v1.0.0", "date": "2026-12-01", "hidden": False}), encoding="utf-8")
            (d / "update.md").write_text("# [NEW] First\n", encoding="utf-8")
            self.assertEqual(build_changelog.main([str(sing)]), 0)
            self.assertIn("## [v1.0.0] - 2026-12-01", (sing / "CHANGELOG.md").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td_empty:
            empty_repo = Path(td_empty)
            self.assertEqual(build_changelog.main([str(empty_repo)]), 1)
            self.assertFalse((empty_repo / "CHANGELOG.md").exists())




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


    def test_8_git_workbench_zero_to_one_init_clone_and_gh_create(self):
        from tools import git_workbench as gw

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)

            # 1. git_init_repo fails for missing dir when create_dir=False, succeeds when create_dir=True
            new_repo = base / "nested" / "brand-new-app"
            r_fail = gw.git_init_repo(new_repo, default_branch="main", create_dir=False)
            self.assertFalse(r_fail["ok"])
            self.assertFalse(new_repo.exists())

            r_ok = gw.git_init_repo(new_repo, default_branch="main", create_dir=True, initial_commit=False)
            self.assertTrue(r_ok["ok"], r_ok)
            self.assertTrue(r_ok["created_dir"])
            self.assertTrue((new_repo / ".git").is_dir())

            # Configure identity and create a commit so we can test bare clone & gh_repo_create --push
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(new_repo), check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(new_repo), check=True)
            (new_repo / "README.md").write_text("# Brand New\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=str(new_repo), check=True)
            subprocess.run(["git", "commit", "-q", "-m", "Initial commit"], cwd=str(new_repo), check=True)

            # 2. git_clone_repo validation & real clone from local bare repo (file://)
            self.assertFalse(gw.git_clone_repo("ftp://bad.example/repo.git", base / "c0")["ok"])
            non_empty = base / "occupied"
            non_empty.mkdir()
            (non_empty / "x.txt").write_text("hi", encoding="utf-8")
            self.assertFalse(gw.git_clone_repo("https://example.com/a/b.git", non_empty)["ok"])

            bare = base / "remote.git"
            subprocess.run(["git", "clone", "--bare", "-q", str(new_repo), str(bare)], check=True)
            clone_dst = base / "cloned" / "app"
            r_clone = gw.git_clone_repo(bare.as_uri(), clone_dst, branch="main", shallow=True)
            self.assertTrue(r_clone["ok"], r_clone)
            self.assertEqual(Path(r_clone["target_dir"]).resolve(), clone_dst.resolve())
            self.assertTrue((clone_dst / ".git").is_dir())
            self.assertTrue((clone_dst / "README.md").is_file())

            # 3. gh_repo_create validation, command args, and no-commit push fallback
            calls = []

            def fake_run_gh(_root, args, timeout=60, stdin_text=None):
                calls.append(list(args))
                return 0, "https://github.com/demo/brand-new-app\n", ""

            with mock.patch.object(gw, "_run_gh", side_effect=fake_run_gh):
                self.assertFalse(gw.gh_repo_create(new_repo, name="../bad", visibility="private")["ok"])
                self.assertFalse(gw.gh_repo_create(new_repo, name="ok-name", visibility="secret")["ok"])

                r_gh = gw.gh_repo_create(new_repo, name="brand-new-app", visibility="private", description="Demo repo", push=True)
                self.assertTrue(r_gh["ok"], r_gh)
                self.assertTrue(r_gh["pushed"])
                self.assertIn("--private", calls[-1])
                self.assertIn("--push", calls[-1])
                self.assertIn("--description", calls[-1])

                # Repo with no commits yet skips --push with a warning
                empty_repo = base / "empty-init"
                gw.git_init_repo(empty_repo, default_branch="main", create_dir=True)
                r_gh_empty = gw.gh_repo_create(empty_repo, name="empty-init", visibility="public", push=True)
                self.assertTrue(r_gh_empty["ok"], r_gh_empty)
                self.assertFalse(r_gh_empty["pushed"])
                self.assertTrue(bool(r_gh_empty["warning"]))
                self.assertIn("--public", calls[-1])
                self.assertNotIn("--push", calls[-1])

                # Existing origin remote is rejected cleanly
                subprocess.run(["git", "remote", "add", "origin", "https://github.com/demo/existing.git"], cwd=str(empty_repo), check=True)
                r_dup = gw.gh_repo_create(empty_repo, name="empty-init", visibility="private", push=False)
                self.assertFalse(r_dup["ok"])
                self.assertIn("already exists", r_dup["error"])

    def test_9_git_workbench_flags_lfs_and_unified_cmd_log(self):
        from tools import git_workbench as gw
        from tools import git_workbench_insights as gw_ins

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bare = base / "origin.git"
            repo = base / "proj"
            subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
            repo.mkdir()
            _init_git_repo(repo)
            (repo / "a.txt").write_text("v1\n", encoding="utf-8")

            # 1. git_commit with signoff=True and no_verify=True
            r_c = gw.git_commit(repo, "feat: add a", stage_all=True, signoff=True, no_verify=True)
            self.assertTrue(r_c["ok"], r_c)
            body = subprocess.run(["git", "log", "-1", "--pretty=%B"], cwd=str(repo), capture_output=True, text=True, check=True).stdout
            self.assertIn("Signed-off-by:", body)

            # 2. git_push(force_with_lease=True) & git_pull(rebase=True)
            subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=str(repo), check=True)
            r_p1 = gw.git_push(repo, force_with_lease=True)
            self.assertTrue(r_p1["ok"], r_p1)
            self.assertTrue(r_p1["force_with_lease"])

            r_pl = gw.git_pull(repo, rebase=True)
            self.assertTrue(r_pl["ok"], r_pl)
            self.assertTrue(r_pl["rebase"])

            # 3. git_lfs_status / git_lfs_action validation & mocked execution
            self.assertFalse(gw.git_lfs_action(repo, "bogus")["ok"])
            self.assertFalse(gw.git_lfs_action(repo, "track", "")["ok"])
            self.assertFalse(gw.git_lfs_action(repo, "track", "--evil")["ok"])

            lfs_calls = []

            def fake_lfs_git(_root, args, timeout=15, **kwargs):
                lfs_calls.append(list(args))
                if args[:2] == ["lfs", "version"]:
                    return 0, "git-lfs/3.5.1 (GitHub; linux amd64)", ""
                if args[:2] == ["lfs", "track"] and len(args) == 2:
                    return 0, "Listing tracked patterns\n    *.psd (.gitattributes)\n", ""
                if args[:2] == ["lfs", "ls-files"]:
                    return 0, "abcdef1234567890 * assets/art.psd\n", ""
                return 0, "Tracking \"*.psd\"", ""

            with mock.patch.object(gw, "_run_git", side_effect=fake_lfs_git):
                st = gw.git_lfs_status(repo)
                self.assertTrue(st["ok"])
                self.assertTrue(st["installed"])
                self.assertIn("*.psd", st["patterns"])
                self.assertEqual(st["files"][0]["path"], "assets/art.psd")
                self.assertTrue(st["files"][0]["downloaded"])

                act = gw.git_lfs_action(repo, "track", "*.wav")
                self.assertTrue(act["ok"])
                self.assertIn(["lfs", "track", "*.wav"], lfs_calls)

            # 4. Insights module commands now flow into gw._CMD_LOG (visible in terminal)
            gw.git_term_clear()
            r_sig = gw_ins.git_signing_set(repo, enabled=False)
            self.assertTrue(r_sig["ok"], r_sig)
            log_res = gw.git_term_log(0)
            cmds = [e.get("cmd", "") for e in log_res.get("entries", [])]
            self.assertTrue(any("commit.gpgsign" in c for c in cmds), cmds)


    def test_gh_scope_refresh_modal_and_push_recovery_wiring(self):
        self.assertIn("/api/git-wb/gh-setup-git", git_workbench._GIT_WB_POST_ROUTES)
        self.assertIn("/api/git-wb/git-author-set", git_workbench._GIT_WB_POST_ROUTES)

        shared_ui = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("btn.innerHTML === htmlDuringBusy", shared_ui)

        modals_js = (ROOT / "tools" / "shared_ui_modals.js").read_text(encoding="utf-8")
        self.assertIn("autoAction: ''", modals_js)
        self.assertIn("autoAct === 'refresh-scopes'", modals_js)

        gw_term = (ROOT / "tools" / "git_workbench_assets" / "gw_terminal.js").read_text(encoding="utf-8")
        self.assertIn("setupGitUrl: '/api/git-wb/gh-setup-git'", gw_term)
        self.assertIn("setAuthorUrl: '/api/git-wb/git-author-set'", gw_term)
        self.assertIn("window.gwOpenGhSetupModal = openGhSetupModal;", gw_term)

        gw_gh = (ROOT / "tools" / "git_workbench_assets" / "gw_github.js").read_text(encoding="utf-8")
        self.assertIn('id="ghRefreshScopeBtn"', gw_gh)
        self.assertIn("autoAction: 'refresh-scopes'", gw_gh)

        gw_core = (ROOT / "tools" / "git_workbench_assets" / "gw_core.js").read_text(encoding="utf-8")
        self.assertIn("window.gwHandleGitActionError = gwHandleGitActionError;", gw_core)
        self.assertIn("function openRebasePushRecoveryWizard(", gw_core)

    def test_pull_fetch_ux_auto_sync_and_recovery_wiring(self):
        gw_html = (ROOT / "tools" / "git_workbench.html").read_text(encoding="utf-8")
        self.assertIn('id="gwFetchBtn"', gw_html)
        self.assertIn('id="gwQuickFetchBtn"', gw_html)
        self.assertIn('gw-pull-btn', gw_html)
        gw_css = (ROOT / "tools" / "git_workbench_assets" / "git_workbench.css").read_text(encoding="utf-8")
        self.assertIn(".gw-pull-btn", gw_css)
        self.assertIn(".gw-fetch-btn", gw_css)
        gw_core = (ROOT / "tools" / "git_workbench_assets" / "gw_core.js").read_text(encoding="utf-8")
        self.assertIn("function _gwScheduleBgFetch(", gw_core)
        self.assertIn("inspectRepo({ forceFetch: true })", gw_core)
        self.assertIn("if (action === 'pull')", gw_core)
        self.assertIn("rebase: true", gw_core)

    def test_gh_repo_rename_validation_confirmation_and_origin_url_sync(self):
        from tools import git_workbench_gh_ext as gh_ext

        self.assertEqual(
            gh_ext._rewrite_github_remote_repo_name("https://github.com/AZUSTOCK/old-repo.git", "new-repo"),
            "https://github.com/AZUSTOCK/new-repo.git",
        )
        self.assertEqual(
            gh_ext._rewrite_github_remote_repo_name("git@github.com:AZUSTOCK/old-repo.git", "new-repo"),
            "git@github.com:AZUSTOCK/new-repo.git",
        )
        self.assertEqual(
            gh_ext._rewrite_github_remote_repo_name("ssh://git@github.com/AZUSTOCK/old-repo.git", "new-repo"),
            "ssh://git@github.com/AZUSTOCK/new-repo.git",
        )

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_git_repo(repo)
            from tools import tool_runtime
            subprocess.run(
                ["git", "remote", "add", "origin", "https://github.com/AZUSTOCK/old-repo.git"],
                cwd=str(repo),
                check=True,
            )
            subprocess.run(
                ["git", "remote", "set-url", "--push", "origin", "git@github.com:AZUSTOCK/old-repo.git"],
                cwd=str(repo),
                check=True,
            )
            self.assertEqual(tool_runtime.detect_github_slug(repo), "AZUSTOCK/old-repo")

            bad_name = gh_ext.gh_repo_rename(repo, "../bad", confirm_name="../bad")
            self.assertFalse(bad_name["ok"])

            bad_confirm = gh_ext.gh_repo_rename(repo, "new-repo", confirm_name="wrong")
            self.assertFalse(bad_confirm["ok"])

            same_name = gh_ext.gh_repo_rename(repo, "old-repo", confirm_name="old-repo")
            self.assertFalse(same_name["ok"])

            def _fake_gh(_root, args, timeout=20):
                if args[:2] == ["repo", "rename"]:
                    return 0, "Renamed to AZUSTOCK/new-repo", ""
                if args[:2] == ["repo", "view"]:
                    return 0, json.dumps({
                        "nameWithOwner": "AZUSTOCK/new-repo",
                        "description": "Demo",
                        "homepageUrl": "",
                        "repositoryTopics": [],
                        "url": "https://github.com/AZUSTOCK/new-repo",
                    }), ""
                return 0, "", ""

            with mock.patch.object(gh_ext, "_run_gh", side_effect=_fake_gh):
                res = gh_ext.gh_repo_rename(repo, "new-repo", confirm_name="new-repo")
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["renamed_from"], "old-repo")
            self.assertEqual(res["renamed_to"], "new-repo")
            self.assertTrue(res["origin_updated"])
            cur_origin = subprocess.run(
                ["git", "remote", "get-url", "origin"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(cur_origin, "https://github.com/AZUSTOCK/new-repo.git")
            cur_push = subprocess.run(
                ["git", "config", "--get", "remote.origin.pushurl"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(cur_push, "git@github.com:AZUSTOCK/new-repo.git")
            self.assertEqual(tool_runtime.detect_github_slug(repo), "AZUSTOCK/new-repo")

        gw_html = (ROOT / "tools" / "git_workbench.html").read_text(encoding="utf-8")
        self.assertIn('id="ghMetaRenameIn"', gw_html)
        self.assertIn('id="ghMetaRenameBtn"', gw_html)
        gw_gh = (ROOT / "tools" / "git_workbench_assets" / "gw_github.js").read_text(encoding="utf-8")
        self.assertIn("/api/git-wb/gh-repo-rename", gw_gh)
        self.assertIn("loadGithubOverview({ force: true })", gw_gh)

    def test_branch_delete_and_clean_merged_with_remote_option(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bare = base / "origin.git"
            repo = base / "repo"
            bare.mkdir()
            repo.mkdir()
            subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(bare)], check=True, capture_output=True)
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "push", "-u", "origin", "main"], check=True, capture_output=True)

            # Create and push feat/single, merge back to main
            subprocess.run(["git", "-C", str(repo), "checkout", "-b", "feat/single"], check=True, capture_output=True)
            (repo / "a.txt").write_text("a\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "feat a"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "push", "-u", "origin", "feat/single"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "checkout", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "merge", "feat/single"], check=True, capture_output=True)

            res = git_workbench.git_branch_delete(repo, "feat/single", delete_remote=True)
            self.assertTrue(res["ok"])
            self.assertTrue(res["remote_deleted"])
            rem_heads = subprocess.run(["git", "-C", str(bare), "branch"], capture_output=True, text=True, check=True).stdout
            self.assertNotIn("feat/single", rem_heads)

            # Local-only branch with delete_remote=True should skip cleanly
            subprocess.run(["git", "-C", str(repo), "branch", "feat/local-only"], check=True, capture_output=True)
            res_loc = git_workbench.git_branch_delete(repo, "feat/local-only", delete_remote=True)
            self.assertTrue(res_loc["ok"])
            self.assertTrue(res_loc["remote_skipped"])
            self.assertEqual(res_loc["remote_error"], "")

            # Batch clean merged with delete_remote=True
            subprocess.run(["git", "-C", str(repo), "checkout", "-b", "feat/batch"], check=True, capture_output=True)
            (repo / "b.txt").write_text("b\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "feat b"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "push", "-u", "origin", "feat/batch"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "checkout", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "merge", "feat/batch"], check=True, capture_output=True)

            res_clean = git_workbench.git_branch_delete_merged(repo, delete_remote=True)
            self.assertTrue(res_clean["ok"])
            self.assertIn("feat/batch", res_clean["deleted"])
            self.assertIn("feat/batch", res_clean["remote_deleted"])
            self.assertEqual(res_clean["remote_failed"], [])
            rem_heads2 = subprocess.run(["git", "-C", str(bare), "branch"], capture_output=True, text=True, check=True).stdout
            self.assertNotIn("feat/batch", rem_heads2)

            # Remote-only branch: visible in inspect_git_repo, checkout & track, and direct remote delete
            subprocess.run(["git", "-C", str(repo), "checkout", "-b", "feat/remote-only"], check=True, capture_output=True)
            (repo / "ro.txt").write_text("remote only\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "remote only"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "push", "-u", "origin", "feat/remote-only"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "checkout", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "branch", "-D", "feat/remote-only"], check=True, capture_output=True)

            rep = git_workbench.inspect_git_workbench(repo)
            rem_map = {rb["full_name"]: rb for rb in rep.get("remote_branches", [])}
            self.assertIn("origin/feat/remote-only", rem_map)
            self.assertFalse(rem_map["origin/feat/remote-only"]["has_local"])

            rco = git_workbench.git_remote_branch_checkout(repo, "origin/feat/remote-only")
            self.assertTrue(rco["ok"], rco)
            self.assertEqual(rco["branch"], "feat/remote-only")

            subprocess.run(["git", "-C", str(repo), "checkout", "main"], check=True, capture_output=True)
            rdel_rem = git_workbench.git_remote_branch_delete(repo, "origin", "feat/remote-only")
            self.assertTrue(rdel_rem["ok"], rdel_rem)
            self.assertTrue(rdel_rem["remote_deleted"])
            rep2 = git_workbench.inspect_git_workbench(repo)
            self.assertNotIn("origin/feat/remote-only", {rb["full_name"] for rb in rep2.get("remote_branches", [])})

            # Protected branches (main / origin/main) are flagged and blocked from deletion
            self.assertTrue(any(b["name"] == "main" and b.get("protected") for b in rep2.get("branches", [])))
            self.assertTrue(any(rb["full_name"] == "origin/main" and rb.get("protected") for rb in rep2.get("remote_branches", [])))
            r_prot_rem = git_workbench.git_remote_branch_delete(repo, "origin", "main")
            self.assertFalse(r_prot_rem["ok"])
            self.assertIn("Protected", r_prot_rem["error"])
            subprocess.run(["git", "-C", str(repo), "checkout", "-b", "feat/tmp-cur"], check=True, capture_output=True)
            r_prot_loc = git_workbench.git_branch_delete(repo, "main", force=True)
            self.assertFalse(r_prot_loc["ok"])
            self.assertIn("Protected", r_prot_loc["error"])

            # Per-repo custom branch protection toggle stored in .git/config
            subprocess.run(["git", "-C", str(repo), "checkout", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "branch", "release-keep"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "push", "-u", "origin", "release-keep"], check=True, capture_output=True)
            r_set = git_workbench.git_branch_set_protected(repo, "release-keep", True)
            self.assertTrue(r_set["ok"], r_set)
            self.assertTrue(r_set["protected"])
            rep3 = git_workbench.inspect_git_workbench(repo)
            self.assertTrue(any(b["name"] == "release-keep" and b.get("protected") for b in rep3["branches"]))
            self.assertTrue(any(rb["full_name"] == "origin/release-keep" and rb.get("protected") for rb in rep3["remote_branches"]))
            self.assertNotIn("release-keep", rep3["merged_cleanable"])
            self.assertEqual(rep3["files"], [])  # stored in .git/config, working tree stays clean
            self.assertFalse(git_workbench.git_branch_delete(repo, "release-keep", force=True)["ok"])
            self.assertFalse(git_workbench.git_remote_branch_delete(repo, "origin", "release-keep")["ok"])

            # Unprotect custom branch -> now cleanable & deletable
            r_unset = git_workbench.git_branch_set_protected(repo, "release-keep", False)
            self.assertTrue(r_unset["ok"], r_unset)
            self.assertFalse(r_unset["protected"])
            rep4 = git_workbench.inspect_git_workbench(repo)
            self.assertTrue(any(b["name"] == "release-keep" and not b.get("protected") for b in rep4["branches"]))
            self.assertIn("release-keep", rep4["merged_cleanable"])
            self.assertTrue(git_workbench.git_branch_delete(repo, "release-keep", delete_remote=True)["ok"])

            # Unprotect a default-protected branch (develop) -> deletable, then re-protect
            subprocess.run(["git", "-C", str(repo), "branch", "develop"], check=True, capture_output=True)
            self.assertFalse(git_workbench.git_branch_delete(repo, "develop")["ok"])
            self.assertTrue(git_workbench.git_branch_set_protected(repo, "develop", False)["ok"])
            self.assertTrue(git_workbench.git_branch_delete(repo, "develop")["ok"])
            self.assertTrue(git_workbench.git_branch_set_protected(repo, "develop", True)["ok"])
            self.assertTrue(git_workbench._is_background_probe("git", ["config", "--local", "--get-regexp", r"^azu-wb\.(protected|unprotected)branches$"]))
            self.assertTrue(git_workbench._is_background_probe("git", ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"]))
            self.assertFalse(git_workbench._is_background_probe("git", ["config", "--local", "azu-wb.protectedBranches", "foo"]))


    def test_diff_ui_arrows_gutter_stage_fold_and_ruler(self):
        import json, shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        js_path = Path(__file__).resolve().parents[1] / "tools" / "diff_ui.js"
        code = (
            "const fs = require('fs');"
            "global.window = { azuUiString: (k, fb) => fb, azuSvg: (k, sz, fb) => `<svg data-k=\"${k}\">${fb || ''}</svg>` };"
            f"eval(fs.readFileSync({json.dumps(str(js_path))}, 'utf8'));"
            "const nl = String.fromCharCode(10);"
            "const oldArr = Array.from({length: 30}, (_, i) => 'line-' + (i + 1));"
            "const newArr = oldArr.slice();"
            "newArr[2] = 'line-3-MOD';"
            "newArr[25] = 'line-26-MOD';"
            "const oldTxt = oldArr.join(nl) + nl;"
            "const newTxt = newArr.join(nl) + nl;"
            "const d = window.AzuDiffUI.buildLocalDiff(oldTxt, newTxt, 'demo.txt');"
            "const rb = []; const rm = { totalRows: 1 }; const fi = { totalGaps: 0, collapsedGaps: 0 };"
            "const splitFolded = window.AzuDiffUI.renderDiffHtml(d.diff_text, 'split', { allowRevert: true, allowStageBlock: 'stage', oldText: oldTxt, newText: newTxt, fullFile: false, _rulerBlocks: rb, _rulerMeta: rm, _foldInfo: fi });"
            "const splitFull = window.AzuDiffUI.renderDiffHtml(d.diff_text, 'split', { allowRevert: true, allowStageBlock: 'unstage', oldText: oldTxt, newText: newTxt, fullFile: true });"
            "const uniFolded = window.AzuDiffUI.renderDiffHtml(d.diff_text, 'unified', { allowRevert: true, allowStageBlock: 'stage', oldText: oldTxt, newText: newTxt, fullFile: false });"
            "console.log(JSON.stringify({ splitFolded, splitFull, uniFolded, rb, rm, fi }));"
        )
        proc = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
        out = json.loads(proc.stdout.strip())
        # 1. Right arrow in split, down arrow in unified
        self.assertIn('data-k="arrowRight"', out["splitFolded"])
        self.assertIn('data-k="arrowDown"', out["uniFolded"])
        # 2. Gutter stage (+) and unstage (-)
        self.assertIn('data-azu-stage-block="0"', out["splitFolded"])
        self.assertIn('data-k="plus"', out["splitFolded"])
        self.assertIn('data-azu-stage-mode="unstage"', out["splitFull"])
        self.assertIn('data-k="minus"', out["splitFull"])
        # 3. Collapsible unchanged gaps vs full file expansion
        self.assertIn('azu-diff-fold-row', out["splitFolded"])
        self.assertIn('data-azu-expand-gap="0"', out["splitFolded"])
        self.assertGreaterEqual(out["fi"]["collapsedGaps"], 1)
        self.assertNotIn('azu-diff-fold-row', out["splitFull"])
        self.assertIn('line-15', out["splitFull"])
        # 4. Overview ruler metadata
        self.assertEqual(len(out["rb"]), 2)
        self.assertEqual(out["rb"][0]["kind"], "mod")

    def test_working_file_diff_scope_untracked_and_block_patch_stage_unstage(self):
        import json, shutil, subprocess, tempfile
        import git_workbench
        import git_workbench_ext
        if not shutil.which("git") or not shutil.which("node"):
            self.skipTest("git or node not installed")
        js_path = Path(__file__).resolve().parents[1] / "tools" / "diff_ui.js"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
            f = root / "sample.txt"
            orig = "\n".join(f"row-{i}" for i in range(1, 25)) + "\n"
            f.write_text(orig, encoding="utf-8")
            subprocess.run(["git", "add", "sample.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=root, check=True)

            # Modify block 0 (row-2) and block 1 (row-20)
            lines = orig.splitlines()
            lines[1] = "row-2-edited"
            lines[19] = "row-20-edited"
            f.write_text("\n".join(lines) + "\n", encoding="utf-8")

            # Unstaged diff
            d_unstaged = git_workbench.git_working_file_diff(root, "sample.txt", scope="unstaged")
            self.assertTrue(d_unstaged["ok"])
            self.assertEqual(d_unstaged["scope"], "unstaged")
            self.assertFalse(d_unstaged["untracked"])

            # Build single-block patch via AzuDiffUI.buildBlockPatch and stage block 0
            node_cmd = (
                "const fs = require('fs');"
                "global.window = {};"
                f"eval(fs.readFileSync({json.dumps(str(js_path))}, 'utf8'));"
                f"const diff = {json.dumps(d_unstaged['diff'])};"
                "console.log(JSON.stringify({ p0: window.AzuDiffUI.buildBlockPatch(diff, 0) }));"
            )
            patch0 = json.loads(subprocess.run(["node", "-e", node_cmd], capture_output=True, text=True, check=True).stdout)["p0"]
            self.assertIn("row-2-edited", patch0)
            self.assertNotIn("row-20-edited", patch0)

            res_stage = git_workbench_ext.git_apply_hunk(root, patch0, reverse=False)
            self.assertTrue(res_stage["ok"], res_stage)

            # Now staged diff has ONLY block 0, unstaged diff has ONLY block 1
            d_st = git_workbench.git_working_file_diff(root, "sample.txt", scope="staged")
            d_un = git_workbench.git_working_file_diff(root, "sample.txt", scope="unstaged")
            self.assertEqual(d_st["scope"], "staged")
            self.assertIn("row-2-edited", d_st["diff"])
            self.assertNotIn("row-20-edited", d_st["diff"])
            self.assertIn("row-20-edited", d_un["diff"])
            self.assertNotIn("row-2-edited", d_un["diff"])

            # Unstage block 0
            res_unstage = git_workbench_ext.git_apply_hunk(root, patch0, reverse=True)
            self.assertTrue(res_unstage["ok"], res_unstage)

            # Untracked files (non-empty and empty)
            u1 = root / "new_note.md"
            u1.write_text("# Hello\nWorld\n", encoding="utf-8")
            du1 = git_workbench.git_working_file_diff(root, "new_note.md")
            self.assertTrue(du1["untracked"])
            self.assertEqual(du1["scope"], "untracked")
            self.assertEqual(du1["file_diffs"][0]["new_text"], "# Hello\nWorld\n")

            u2 = root / "empty_new.txt"
            u2.write_text("", encoding="utf-8")
            du2 = git_workbench.git_working_file_diff(root, "empty_new.txt")
            self.assertTrue(du2["untracked"])
            self.assertEqual(len(du2["file_diffs"]), 1)
            self.assertEqual(du2["file_diffs"][0]["new_text"], "")

if __name__ == "__main__":
    unittest.main()
