"""Tests for PyPI-safe path decoupling (tools/paths.py), Hub user backups, and unified `azu` CLI."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import cli as azu_cli
from tools import hub_server
from tools import init_workflow
from tools import paths as azu_paths
from tools import repo_docs_studio
from tools import tool_runtime


class TestPathsDecoupling(unittest.TestCase):
    def test_user_data_and_cache_dir_respect_azu_home_env(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"AZU_HOME": td}, clear=False):
                base = Path(td).resolve()
                self.assertEqual(azu_paths.get_user_data_dir(), base)
                self.assertEqual(azu_paths.get_cache_dir("licenses"), base / "cache" / "licenses")
                self.assertEqual(repo_docs_studio._license_cache_dir(), base / "cache" / "licenses")
                self.assertEqual(azu_paths.get_registry_path(), base / "managed_repos.json")
                self.assertEqual(
                    azu_paths.get_backup_root("init_workflow"),
                    base / "backups" / "init_workflow",
                )

    def test_dynamic_azu_home_updates_init_workflow_registry_and_backups(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"AZU_HOME": td}, clear=False):
                init_workflow.save_registry([{"target_dir": "/tmp/dyn_demo"}])
                expected = Path(td).resolve() / "managed_repos.json"
                self.assertTrue(expected.is_file())
                loaded = init_workflow.load_registry()
                self.assertEqual(loaded, [{"target_dir": "/tmp/dyn_demo"}])

    def test_registry_and_backup_are_outside_pkg_root(self):
        pkg_root = azu_paths.PKG_ROOT.resolve()
        reg = init_workflow.REGISTRY_PATH.resolve()
        bkp = init_workflow.BACKUP_ROOT.resolve()
        self.assertNotIn(pkg_root, reg.parents)
        self.assertNotIn(pkg_root, bkp.parents)

    def test_migrate_legacy_registry_copies_once_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            legacy = root / "legacy" / ".managed_repos.json"
            legacy.parent.mkdir(parents=True)
            payload = [{"target_dir": "/tmp/demo", "name": "demo"}]
            legacy.write_text(json.dumps(payload), encoding="utf-8")

            dst = root / "user_data" / "managed_repos.json"
            self.assertTrue(azu_paths.migrate_legacy_registry(legacy, dst))
            self.assertTrue(dst.is_file())
            self.assertEqual(json.loads(dst.read_text(encoding="utf-8")), payload)
            self.assertFalse(azu_paths.migrate_legacy_registry(legacy, dst))

    def test_resolve_work_root_finds_nearest_git_root_from_subdir(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td).resolve()
            (repo / ".git").mkdir()
            nested = repo / "src" / "pkg"
            nested.mkdir(parents=True)
            old_cwd = Path.cwd()
            try:
                os.chdir(nested)
                self.assertEqual(azu_paths.resolve_work_root(), repo)
            finally:
                os.chdir(old_cwd)

    def test_resolve_work_root_never_returns_pkg_root_from_external_dir(self):
        with tempfile.TemporaryDirectory() as td:
            plain = Path(td).resolve()
            old_cwd = Path.cwd()
            try:
                os.chdir(plain)
                resolved = azu_paths.resolve_work_root()
                self.assertNotEqual(resolved, azu_paths.PKG_ROOT.resolve())
            finally:
                os.chdir(old_cwd)

    def test_hub_backup_manager_lists_and_deletes_user_init_workflow_backups_with_traversal_guard(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            repo = base / "my_demo_repo"
            repo.mkdir()
            azu_home = base / "azu_home"
            with mock.patch.dict(os.environ, {"AZU_HOME": str(azu_home)}, clear=False):
                snap = azu_paths.get_backup_root("init_workflow") / azu_paths.project_backup_bucket(repo) / "20261226_120000"
                snap.mkdir(parents=True)
                (snap / "release.yml").write_text("name: release\n", encoding="utf-8")

                listed = hub_server.list_repo_backups(repo)
                rels = [it["rel_path"] for it in listed["items"]]
                self.assertIn("@user-backups/init_workflow/20261226_120000", rels)

                # Traversal attempt must be ignored
                bad = hub_server.delete_repo_backups(repo, ["@user-backups/init_workflow/../escape"], use_trash=False)
                self.assertEqual(bad["deleted"], [])
                self.assertTrue(snap.is_dir())

                # Valid deletion removes only that snapshot
                ok = hub_server.delete_repo_backups(
                    repo, ["@user-backups/init_workflow/20261226_120000"], use_trash=False
                )
                self.assertEqual(ok["deleted"], ["@user-backups/init_workflow/20261226_120000"])
                self.assertFalse(snap.exists())

    def test_run_audit_tool_cli_defaults_to_work_root_when_omitted(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td).resolve()
            (repo / ".git").mkdir()
            nested = repo / "pkg"
            nested.mkdir()
            seen_roots: list[str] = []
            old_cwd = Path.cwd()
            try:
                os.chdir(nested)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = tool_runtime.run_audit_tool_cli(
                        ["--json"],
                        description="dummy",
                        label="Dummy",
                        scan_fn=lambda r: (seen_roots.append(r), {"ok": True, "root": r})[1],
                        format_summary=lambda rep: "ok",
                        has_failure=lambda rep: False,
                        create_handler_fn=lambda r: None,
                    )
                self.assertEqual(rc, 0)
                self.assertEqual(seen_roots, [str(repo)])
            finally:
                os.chdir(old_cwd)


class TestUnifiedCli(unittest.TestCase):
    def test_cli_version_and_help(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = azu_cli.main(["--version"])
        self.assertEqual(rc, 0)
        self.assertIn("azu-workflows", buf.getvalue())

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = azu_cli.main(["--help"])
        self.assertEqual(rc, 0)
        self.assertIn("azu [command]", buf.getvalue())

    def test_cli_paths_json(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = azu_cli.main(["paths", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        for key in ("pkg_root", "user_data_dir", "cache_dir", "registry_path", "backup_root", "work_root"):
            self.assertIn(key, data)

    def test_cli_unknown_command_returns_2(self):
        with mock.patch("sys.stderr", new=io.StringIO()), mock.patch("sys.stdout", new=io.StringIO()):
            rc = azu_cli.main(["nonexistent-subcmd"])
        self.assertEqual(rc, 2)


    def test_pyproject_packages_strictly_under_azu_workflows_namespace(self):
        pp = (azu_paths.PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"azu_workflows" = "azu_workflows"', pp)
        self.assertIn('"azu_workflows.tools" = "tools"', pp)
        self.assertIn('"azu_workflows.scripts" = "scripts"', pp)
        self.assertIn('azu = "azu_workflows.tools.cli:main"', pp)

    def test_resolve_module_name_prefixes_when_installed(self):
        with mock.patch.object(azu_paths, "_is_installed_package", return_value=True):
            self.assertEqual(azu_paths.resolve_module_name("tools.project_hub"), "azu_workflows.tools.project_hub")
            self.assertEqual(
                azu_paths.resolve_module_name("azu_workflows.tools.project_hub"),
                "azu_workflows.tools.project_hub",
            )

    def test_ci_and_pypi_publish_workflows_wire_wheel_smoke_and_oidc(self):
        ci_txt = (azu_paths.PKG_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/verify_wheel_install.py", ci_txt)
        from scripts import verify_wheel_install as vwi

        with tempfile.TemporaryDirectory() as td:
            prefix = Path(td)
            # Shallowest bin/ and site-packages/ win over nested dirs of the same name
            top_sp = prefix / "lib" / "python3.12" / "site-packages"
            nested_bin = top_sp / "azu_workflows" / "bin"
            top_bin = prefix / "bin"
            nested_bin.mkdir(parents=True)
            top_bin.mkdir(parents=True)

            seen_cmds: list[list[str]] = []

            def fake_run(cmd, **_kw):
                seen_cmds.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

            with mock.patch.object(vwi, "_run", side_effect=fake_run):
                sp, bd = vwi._install_wheel_to_prefix(prefix / "demo.whl", prefix)
            try:
                self.assertEqual(sp, top_sp)
                self.assertEqual(bd, top_bin)
                self.assertIn("--ignore-installed", seen_cmds[0])
            finally:
                vwi._chmod_tree(prefix, dir_mode=0o755, file_mode=0o644, topdown=True, ignore_errors=True)

            empty_prefix = Path(td) / "empty_prefix"
            empty_prefix.mkdir()
            fake_proc = subprocess.CompletedProcess(["pip"], 0, stdout="Requirement already satisfied", stderr="warn")
            with mock.patch.object(vwi, "_run", return_value=fake_proc):
                with self.assertRaises(RuntimeError) as cm:
                    vwi._install_wheel_to_prefix(prefix / "demo.whl", empty_prefix)
            self.assertIn("Requirement already satisfied", str(cm.exception))
        pub_txt = (azu_paths.PKG_ROOT / ".github" / "workflows" / "pypi-publish.yml").read_text(encoding="utf-8")
        self.assertIn("id-token: write", pub_txt)
        self.assertIn("pypa/gh-action-pypi-publish@release/v1", pub_txt)
        self.assertIn("testpypi", pub_txt)


    def test_single_get_version_source_and_reusable_publish_workflow(self):
        import re
        import azu_workflows

        self.assertIs(azu_cli.get_version, azu_workflows.get_version)
        pp = (azu_paths.PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pp)
        self.assertIsNotNone(m)
        self.assertEqual(azu_workflows.get_version(), m.group(1))

        pub_txt = (azu_paths.PKG_ROOT / ".github" / "workflows" / "pypi-publish.yml").read_text(encoding="utf-8")
        self.assertIn("./.github/workflows/reusable-pypi-publish.yml", pub_txt)
        reusable_txt = (azu_paths.PKG_ROOT / ".github" / "workflows" / "reusable-pypi-publish.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/verify_distributions.py", reusable_txt)
        self.assertIn("twine check --strict", reusable_txt)
        self.assertIn('"packaging>=24.2"', reusable_txt)


    def test_embed_studio_and_init_workflow_decouple_writes_when_installed(self):
        from tools import embed_studio

        with tempfile.TemporaryDirectory() as td:
            azu_home = Path(td).resolve()
            with mock.patch.dict(os.environ, {"AZU_HOME": str(azu_home)}, clear=False):
                with mock.patch.object(azu_paths, "_is_installed_package", return_value=True):
                    self.assertEqual(
                        embed_studio.resolve_config_path(),
                        azu_home / "discord_embed_config.json",
                    )
                    self.assertEqual(
                        embed_studio.resolve_backup_dir(),
                        azu_home / "backups" / "embed_studio",
                    )
                    self.assertEqual(
                        init_workflow._project_configs_dir(),
                        azu_home / "projects",
                    )
                    self.assertEqual(embed_studio.sync_docs_from_config({}), [])
                    cfg = embed_studio.load_effective_config()
                    self.assertIsInstance(cfg, dict)

    def test_uvx_entrypoint_main_module_py_typed_and_readme_absolute_links(self):
        import re

        pp = (azu_paths.PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('azu-workflows = "azu_workflows.tools.cli:main"', pp)
        self.assertIn('license = "MIT"', pp)
        self.assertIn('license-files = ["LICENSE"]', pp)
        self.assertTrue((azu_paths.PKG_ROOT / "azu_workflows" / "__main__.py").is_file())
        self.assertTrue((azu_paths.PKG_ROOT / "azu_workflows" / "py.typed").is_file())
        self.assertTrue((azu_paths.PKG_ROOT / "MANIFEST.in").is_file())

        readme = (azu_paths.PKG_ROOT / "README.md").read_text(encoding="utf-8")
        rel_links = re.findall(r"!?\[[^\]]*\]\((?!https?://|#|mailto:)([^)]+)\)", readme)
        self.assertEqual(rel_links, [], f"PyPI README must not contain relative links: {rel_links}")


    def test_launcher_builder_uses_module_invocation_when_installed(self):
        from tools import launcher_builder

        with mock.patch.object(azu_paths, "_is_installed_package", return_value=True):
            parsed = launcher_builder.parse_azu_protocol_url("azu://hub?port=8123")
            self.assertTrue(parsed["ok"])
            self.assertIn("-m", parsed["cmd"])
            self.assertIn("azu_workflows.tools.project_hub", parsed["cmd"])

            reg = launcher_builder.generate_protocol_reg("azu")
            self.assertTrue(reg["ok"])
            self.assertIn("-m azu_workflows.tools.launcher_builder", reg["command"])
            self.assertIn("AzuWorkflows Protocol", reg["reg_content"])

    def test_webp_converter_supports_exclude_globs_and_neutral_seo_defaults(self):
        from tools import seo_core, webp_converter

        self.assertNotIn("Azustock", seo_core.DEFAULT_SITE_TITLE)
        self.assertNotIn("風川梓", seo_core.DEFAULT_AUTHOR_NAME)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "keep.png").write_bytes(b"png")
            (root / "photo.orig.png").write_bytes(b"png")
            (root / "raw").mkdir()
            (root / "raw" / "draft.jpg").write_bytes(b"jpg")

            res = webp_converter.scan_images(
                str(root),
                skip_token="",
                exclude_globs=["*.orig.png", "raw/*"],
            )
            self.assertTrue(res["ok"])
            by_rel = {item["rel_path"]: item["status"] for item in res["items"]}
            self.assertEqual(by_rel["keep.png"], "pending")
            self.assertEqual(by_rel["photo.orig.png"], "ignored")
            self.assertEqual(by_rel["raw/draft.jpg"], "ignored")

    def test_cli_help_subcommand_paths_help_and_source_tree_main_module(self):
        import sys
        from tools import cli

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["help"])
        self.assertEqual(rc, 0)
        self.assertIn("azu <command> --help", buf.getvalue())

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["paths", "--help"])
        self.assertEqual(rc, 0)
        self.assertIn("--json", buf.getvalue())

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["help", "paths"])
        self.assertEqual(rc, 0)
        self.assertIn("--json", buf.getvalue())

        proc = subprocess.run(
            [sys.executable, "-m", "azu_workflows", "--help"],
            cwd=str(azu_paths.PKG_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("azu-workflows", proc.stdout)

        proc_sub = subprocess.run(
            [sys.executable, "-m", "azu_workflows", "git", "--help"],
            cwd=str(azu_paths.PKG_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        self.assertEqual(proc_sub.returncode, 0, proc_sub.stderr)
        self.assertIn("usage:", proc_sub.stdout.lower())



    def test_pyproject_excludes_local_state_and_ci_includes_macos(self):
        pp = (azu_paths.PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("[tool.setuptools.exclude-package-data]", pp)
        self.assertIn('".managed_repos.json"', pp)
        self.assertIn('".backups/*"', pp)
        mf = (azu_paths.PKG_ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn(".managed_repos.json", mf)
        self.assertIn("prune tools/.backups", mf)
        ci_txt = (azu_paths.PKG_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("macos-latest", ci_txt)

    def test_verify_distributions_rejects_forbidden_local_state_and_bytecode(self):
        import zipfile
        from scripts import verify_distributions

        def _make_wheel(dest: Path, extra_entry: tuple[str, bytes] | None = None) -> Path:
            whl = dest / "azu_workflows-0.2.0-py3-none-any.whl"
            with zipfile.ZipFile(whl, "w") as zf:
                zf.writestr(
                    "azu_workflows-0.2.0.dist-info/METADATA",
                    "Metadata-Version: 2.1\nName: azu-workflows\nVersion: 0.2.0\n",
                )
                zf.writestr("azu_workflows/__init__.py", "__version__ = '0.2.0'\n")
                if extra_entry is not None:
                    zf.writestr(extra_entry[0], extra_entry[1])
            return whl

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            clean_whl = _make_wheel(base)
            name, ver = verify_distributions.read_distribution(clean_whl, {"logs"})
            self.assertEqual((name, str(ver)), ("azu-workflows", "0.2.0"))

            for bad_path in (
                "azu_workflows/tools/.managed_repos.json",
                "azu_workflows/tools/.backups/old.yml",
                "azu_workflows/tools/.env",
                "azu_workflows/tools/__pycache__/cli.cpython-312.pyc",
            ):
                bad_whl = _make_wheel(base, (bad_path, b"x"))
                with self.assertRaises(ValueError, msg=f"Expected rejection for {bad_path}"):
                    verify_distributions.read_distribution(bad_whl, {"logs"})

    def test_cli_error_streams_unknown_paths_flag_prog_name_and_keyboard_interrupt(self):
        import sys

        # Unknown command must keep stdout empty and write to stderr
        err_buf, out_buf = io.StringIO(), io.StringIO()
        with mock.patch("sys.stderr", err_buf), mock.patch("sys.stdout", out_buf):
            rc = azu_cli.main(["nonexistent-subcmd"])
        self.assertEqual(rc, 2)
        self.assertEqual(out_buf.getvalue(), "")
        self.assertIn("Unknown command", err_buf.getvalue())
        self.assertIn("Usage:", err_buf.getvalue())

        # `azu help <unknown>` must also keep stdout empty
        err_buf, out_buf = io.StringIO(), io.StringIO()
        with mock.patch("sys.stderr", err_buf), mock.patch("sys.stdout", out_buf):
            rc = azu_cli.main(["help", "nonexistent-subcmd"])
        self.assertEqual(rc, 2)
        self.assertEqual(out_buf.getvalue(), "")
        self.assertIn("Unknown command", err_buf.getvalue())

        # `azu paths --bogus-flag` must fail with rc=2 and clean stdout
        err_buf, out_buf = io.StringIO(), io.StringIO()
        with mock.patch("sys.stderr", err_buf), mock.patch("sys.stdout", out_buf):
            rc = azu_cli.main(["paths", "--bogus-flag"])
        self.assertEqual(rc, 2)
        self.assertEqual(out_buf.getvalue(), "")
        self.assertIn("Unknown option", err_buf.getvalue())

        # Subcommand help via `python -m azu_workflows <cmd> --help` shows `usage: azu <cmd>`
        proc = subprocess.run(
            [sys.executable, "-m", "azu_workflows", "git", "--help"],
            cwd=str(azu_paths.PKG_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("usage: azu git", proc.stdout)

        # In-process check: _invoke_subcommand must force prog="azu git" even if Python 3.14
        # argparse defaults prog to `python.exe -m azu_workflows` when prog=None, and restore __init__.
        import argparse
        orig_ap_init = argparse.ArgumentParser.__init__
        out_help = io.StringIO()
        with mock.patch("sys.stdout", out_help):
            with self.assertRaises(SystemExit) as cm_help:
                azu_cli._invoke_subcommand("azu git", "tools.git_workbench", ["--help"])
        self.assertEqual(cm_help.exception.code, 0)
        self.assertIn("usage: azu git", out_help.getvalue())
        self.assertIs(argparse.ArgumentParser.__init__, orig_ap_init)

        # KeyboardInterrupt returns standard POSIX 130
        with mock.patch.object(azu_cli, "_invoke_subcommand", side_effect=KeyboardInterrupt):
            self.assertEqual(azu_cli.main(["git"]), 130)



    def test_hub_license_guide_falls_back_to_installed_dist_info(self):

        class _FakeDist:
            def read_text(self, rel: str):
                if rel == "licenses/LICENSE":
                    return "MIT License\n\nCopyright (c) Test"
                return None

        with mock.patch("importlib.metadata.distribution", return_value=_FakeDist()):
            txt = hub_server.read_installed_license_text()
            self.assertIsNotNone(txt)
            self.assertIn("MIT License", txt)

            with tempfile.TemporaryDirectory() as td:
                fake_root = Path(td).resolve()
                fake_tools = fake_root / "tools"
                fake_tools.mkdir()
                cfg_file = fake_tools / "hub_config.json"
                cfg_file.write_text(
                    json.dumps({"guides": [{"file": "LICENSE", "title": "License"}]}),
                    encoding="utf-8",
                )
                with mock.patch.object(hub_server, "ROOT_DIR", fake_root):
                    cfg = hub_server.load_hub_config(cfg_file)
                self.assertEqual([g["file"] for g in cfg["guides"]], ["LICENSE"])

    def test_cli_tool_add_list_remove_dry_run_force_and_auto_init(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td).resolve()
            cfg_path = proj / ".azuworkflows" / "hub_config.json"

            # --dry-run previews without creating hub_config.json
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = azu_cli.main(["tool", "add", "my_tool", "tools/my_tool.py", "--root", str(proj), "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertIn("[DRY-RUN]", buf.getvalue())
            self.assertFalse(cfg_path.exists())

            # add script tool auto-creates .azuworkflows/hub_config.json
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = azu_cli.main(["tool", "add", "my_tool", "tools/my_tool.py", "--root", str(proj), "--port", "8791", "--tag", "Utility"])
            self.assertEqual(rc, 0)
            self.assertTrue(cfg_path.is_file())
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(cfg["tools"][0]["id"], "my_tool")
            self.assertEqual(cfg["tools"][0]["script"], "tools/my_tool.py")
            self.assertEqual(cfg["tools"][0]["port"], 8791)

            # duplicate id fails without --force, succeeds with --force
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc_dup = azu_cli.main(["tool", "add", "my_tool", "pkg.mod", "--root", str(proj)])
            self.assertEqual(rc_dup, 1)
            self.assertIn("--force", err.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                rc_upd = azu_cli.main(["tool", "add", "my_tool", "pkg.mod", "--root", str(proj), "--name", "Updated Tool", "--force"])
            self.assertEqual(rc_upd, 0)
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(cfg["tools"][0]["module"], "pkg.mod")
            self.assertEqual(cfg["tools"][0]["name"], "Updated Tool")

            # add --task with --cmd and --vls-expose
            with contextlib.redirect_stdout(io.StringIO()):
                rc_task = azu_cli.main([
                    "tool", "add", "build_assets", "--task", "--cmd", "scripts/build.py --strict .",
                    "--vls-expose", "--root", str(proj),
                ])
            self.assertEqual(rc_task, 0)

            # list --json returns both tool and task
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_ls = azu_cli.main(["tool", "list", "--root", str(proj), "--json"])
            self.assertEqual(rc_ls, 0)
            listed = json.loads(buf.getvalue())
            self.assertEqual([t["id"] for t in listed["tools"]], ["my_tool"])
            self.assertEqual([t["id"] for t in listed["tasks"]], ["build_assets"])
            self.assertEqual(listed["tasks"][0]["cmd"], ["scripts/build.py", "--strict", "."])
            self.assertTrue(listed["tasks"][0]["vls_expose"])

            # remove removes entry and creates backup
            with contextlib.redirect_stdout(io.StringIO()):
                rc_rm = azu_cli.main(["tool", "remove", "my_tool", "--root", str(proj)])
            self.assertEqual(rc_rm, 0)
            cfg_after = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(cfg_after["tools"], [])
            self.assertEqual(len(cfg_after["tasks"]), 1)

    def test_cli_tool_scaffolder_and_build_changelog_edge_cases(self):
        from scripts import build_changelog
        from tools import tool_cli, tool_scaffolder

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td).resolve()
            # 1) Absolute .py path is classified as script (not url) and normalized relative to root
            abs_script = proj / "tools" / "abs_demo" / "abs_demo.py"
            abs_script.parent.mkdir(parents=True, exist_ok=True)
            abs_script.write_text("from tools._azu_base.tool_runtime import serve_tool\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                rc = azu_cli.main(["tool", "add", "abs_demo", str(abs_script), "--root", str(proj)])
            self.assertEqual(rc, 0)
            cfg_path = proj / ".azuworkflows" / "hub_config.json"
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(cfg["tools"][0]["script"], "tools/abs_demo/abs_demo.py")
            self.assertNotIn("url", cfg["tools"][0])

            # 2) list_project_tools & scaffold_tool_to_project respect .azuworkflows/hub_config.json
            listed = tool_scaffolder.list_project_tools(proj)
            demo_item = next(it for it in listed["tools"] if it["id"] == "abs_demo")
            self.assertTrue(demo_item["in_hub_config"])

            prev = tool_scaffolder.preview_scaffold_tool(proj, "second_tool", "Second Tool")
            self.assertIn(".azuworkflows/hub_config.json", prev["changed_files"])
            self.assertNotIn("tools/hub_config.json", prev["changed_files"])

            scaf_res = tool_scaffolder.scaffold_tool_to_project(proj, "second_tool", "Second Tool", register_version=False)
            self.assertTrue(scaf_res["hub_updated"])
            self.assertFalse((proj / "tools" / "hub_config.json").exists())
            cfg2 = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual([t["id"] for t in cfg2["tools"]], ["abs_demo", "second_tool"])

            # 3) --port range validation rejects 0, negative, and >65535
            for bad_port in ("0", "-1", "70000"):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc_bad = azu_cli.main(["tool", "add", "bad_p", "tools/x.py", "--port", bad_port, "--root", str(proj)])
                self.assertEqual(rc_bad, 1)
                self.assertIn("Invalid port", err.getvalue())

            # 4) Windows command splitting preserves backslashes and unwraps quotes
            self.assertEqual(
                tool_cli._split_cmd_string('python scripts\\run.py "my arg"', is_windows=True),
                ["python", "scripts\\run.py", "my arg"],
            )

            # 5) build_changelog writes pure LF line endings
            log_dir = proj / "logs" / "U0.1.0"
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / "detail.json").write_text('{"version": "U0.1.0", "date": "2026-01-01"}', encoding="utf-8")
            (log_dir / "update.md").write_text("# U0.1.0\n\n- Initial release\n", encoding="utf-8")
            res = build_changelog.write_changelog(proj)
            self.assertTrue(res["written"])
            raw = (proj / "CHANGELOG.md").read_bytes()
            self.assertNotIn(b"\r\n", raw)

    def test_gh_run_job_log_prefers_job_api_and_falls_back_cleanly(self):
        from tools import git_workbench as gw

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td).resolve()
            calls: list[list[str]] = []

            def fake_run_gh(_root, args, **_kw):
                calls.append(list(args))
                if args[:1] == ["api"]:
                    return 0, "2026-12-30T05:58:01.0000000Z ##[group]Run pytest\n2026-12-30T05:58:02.0000000Z ok\n", ""
                return 1, "", "still in progress"

            with mock.patch.object(gw, "_resolve_git_root", return_value=(proj, "")),                  mock.patch.object(gw, "_resolve_github_repo_url", return_value="https://github.com/AZUSTOCK/azu-workflows"),                  mock.patch.object(gw, "_run_gh", side_effect=fake_run_gh):
                res = gw.gh_run_job_log(proj, "163067219803")
            self.assertTrue(res["ok"])
            self.assertEqual(calls, [["api", "--allow-escape-sequences", "repos/AZUSTOCK/azu-workflows/actions/jobs/163067219803/logs"]])

            # Older gh (<2.97) without --allow-escape-sequences retries cleanly without the flag
            legacy_calls: list[list[str]] = []

            def fake_run_gh_legacy(_root, args, **_kw):
                legacy_calls.append(list(args))
                if "--allow-escape-sequences" in args:
                    return 1, "", "unknown flag: --allow-escape-sequences"
                return 0, "2026-12-30T05:58:02.0000000Z ok\n", ""

            with mock.patch.object(gw, "_resolve_git_root", return_value=(proj, "")), mock.patch.object(gw, "_resolve_github_repo_url", return_value="https://github.com/AZUSTOCK/azu-workflows"), mock.patch.object(gw, "_run_gh", side_effect=fake_run_gh_legacy):
                res_leg = gw.gh_run_job_log(proj, "163067219803")
            self.assertTrue(res_leg["ok"])
            self.assertEqual(
                legacy_calls,
                [
                    ["api", "--allow-escape-sequences", "repos/AZUSTOCK/azu-workflows/actions/jobs/163067219803/logs"],
                    ["api", "repos/AZUSTOCK/azu-workflows/actions/jobs/163067219803/logs"],
                ],
            )

            # When both job API and run view fail, return ok=False with error message
            def fake_run_gh_fail(_root, _args, **_kw):
                return 1, "", "run is still in progress"

            with mock.patch.object(gw, "_resolve_git_root", return_value=(proj, "")),                  mock.patch.object(gw, "_resolve_github_repo_url", return_value="https://github.com/AZUSTOCK/azu-workflows"),                  mock.patch.object(gw, "_run_gh", side_effect=fake_run_gh_fail):
                res_fail = gw.gh_run_job_log(proj, "163067219803")
            self.assertFalse(res_fail["ok"])
            self.assertIn("still in progress", res_fail["error"])

            # gh_run_failed_log returns ok=False on non-zero rc instead of treating stderr as log, and strips ANSI
            with mock.patch.object(gw, "_resolve_git_root", return_value=(proj, "")),                  mock.patch.object(gw, "_run_gh", return_value=(1, "", "run is still in progress")):
                fl_err = gw.gh_run_failed_log(proj, "999")
            self.assertFalse(fl_err["ok"])
            self.assertIn("still in progress", fl_err["error"])

            with mock.patch.object(gw, "_resolve_git_root", return_value=(proj, "")),                  mock.patch.object(gw, "_run_gh", return_value=(0, "\x1b[31mFAIL\x1b[0m line", "")):
                fl_ok = gw.gh_run_failed_log(proj, "999")
            self.assertTrue(fl_ok["ok"])
            self.assertEqual(fl_ok["failed_log"], "FAIL line")

            # Raw timestamped API logs containing two or more tabs must still split via steps_meta
            tab_log = (
                "2026-12-30T05:58:01.0000000Z Current runner version: 2.321.0\n"
                "2026-12-30T05:58:02.0000000Z ##[group]Run pytest\n"
                "2026-12-30T05:58:03.0000000Z colA\tcolB\tcolC\n"
            )
            steps_meta = [
                {"number": 1, "name": "Set up job", "status": "completed", "conclusion": "success", "startedAt": "2026-12-30T05:58:01Z", "completedAt": "2026-12-30T05:58:01Z"},
                {"number": 2, "name": "Run pytest", "status": "completed", "conclusion": "success", "startedAt": "2026-12-30T05:58:02Z", "completedAt": "2026-12-30T05:58:04Z"},
            ]
            steps_logs, step_order = gw._split_gh_job_log_by_steps(tab_log, steps_meta)
            self.assertEqual(step_order, ["Set up job", "Run pytest"])
            self.assertIn("colA\tcolB\tcolC", steps_logs["Run pytest"])




class TestAuditBatch1And2Regressions(unittest.TestCase):
    """Regression coverage for P0 (A1-A3, B1-B3) and P1 (C1-C6, D, E3) audit fixes."""

    def test_a1_and_d_self_hosted_pypi_preserves_release_yml_and_uses_single_target_choice(self):
        from tools import workflow_generator as wg

        gen = wg.generate_workflows({
            "workflows": ["log_release", "pypi", "discord"],
            "self_hosted": True,
            "package_name": "demo_pkg",
            "enable_testpypi": True,
        })
        files = gen["files"]
        self.assertIn(".github/workflows/release.yml", files)
        self.assertIn(".github/workflows/pypi-publish.yml", files)
        self.assertIn("reusable-log-release.yml", files[".github/workflows/release.yml"])
        self.assertIn("reusable-discord-release.yml", files[".github/workflows/release.yml"])
        pypi_yml = files[".github/workflows/pypi-publish.yml"]
        self.assertIn("type: choice", pypi_yml)
        self.assertIn("default: build-only", pypi_yml)
        self.assertIn("inputs.target == 'pypi'", pypi_yml)
        self.assertIn("inputs.target == 'testpypi'", pypi_yml)
        self.assertIn("!github.event.release.draft && !github.event.release.prerelease", pypi_yml)

        unified = wg.generate_workflows({
            "workflows": ["log_release", "pypi"],
            "package_name": "demo_pkg",
            "enable_testpypi": True,
        })
        rel_yml = unified["files"][".github/workflows/release.yml"]
        self.assertIn("always() && !cancelled() && needs.log-release.result != 'failure' && needs.log-release.result != 'cancelled' && needs.build.result == 'success'", rel_yml)
        self.assertIn("inputs.target == 'pypi'", rel_yml)
        self.assertNotIn("inputs.publish", rel_yml)

    def test_a2_same_named_projects_have_isolated_backups_and_rollback(self):

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            azu_home = base / "azu_home"
            proj_a = base / "dir_a" / "demo"
            proj_b = base / "dir_b" / "demo"
            (proj_a / ".github" / "workflows").mkdir(parents=True)
            (proj_b / ".github" / "workflows").mkdir(parents=True)
            wf_a = proj_a / ".github" / "workflows" / "release.yml"
            wf_b = proj_b / ".github" / "workflows" / "release.yml"
            wf_a.write_text("alpha\n", encoding="utf-8")
            wf_b.write_text("beta\n", encoding="utf-8")

            with mock.patch.dict(os.environ, {"AZU_HOME": str(azu_home)}):
                init_workflow.backup_existing_workflows(proj_a, [".github/workflows/release.yml"])
                init_workflow.backup_existing_workflows(proj_b, [".github/workflows/release.yml"])
                wf_a.write_text("mutated-a\n", encoding="utf-8")
                rb = init_workflow.rollback_registered_repo({"repo_name": "demo", "target_dir": str(proj_a)})
                self.assertTrue(rb["ok"])
                self.assertEqual(wf_a.read_text(encoding="utf-8"), "alpha\n")
                self.assertFalse((proj_a / "_azu_backup_meta.json").exists())
                listed_a = hub_server.list_repo_backups(proj_a)
                self.assertEqual(listed_a["count"], 1)

    def test_a3_import_changelog_preserves_partial_existing_and_flags_build_collisions(self):
        from scripts import import_changelog as ic

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cl = base / "CHANGELOG.md"
            cl.write_text(
                "# Changelog\n\n"
                "## [1.2.3+build.1] - 2026-01-01\n- First build\n\n"
                "## [1.2.3+build.2] - 2026-01-02\n- Second build\n\n"
                "## [1.0.0] - 2025-12-01\n- New body\n",
                encoding="utf-8",
            )
            logs_dir = base / "logs"
            partial = logs_dir / "v1.0" / "v1.0.0"
            partial.mkdir(parents=True)
            (partial / "update.md").write_text("PRESERVE ME\n", encoding="utf-8")

            res = ic.import_changelog_to_logs(cl, logs_dir, prefix="v", overwrite=False)
            self.assertEqual((partial / "update.md").read_text(encoding="utf-8"), "PRESERVE ME\n")
            self.assertIn("v1.0.0", res["skipped"])
            self.assertTrue(any("partial existing" in c for c in res["conflicts"]))
            self.assertTrue(any("collides with" in c for c in res["conflicts"]))

    def test_b2_c2_b3_pyproject_python310_no_azucout_and_verify_distributions_tags(self):
        import sys
        from scripts import verify_distributions as vd

        pp = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('requires-python = ">=3.10"', pp)
        self.assertNotIn("Python :: 3.9", pp)
        self.assertNotIn("azucout", pp)
        self.assertEqual(str(vd._normalize_release_tag("U0.2.0")), "0.2.0")
        self.assertEqual(str(vd._normalize_release_tag("v0.2.0")), "0.2.0")
        with self.assertRaises(ValueError):
            vd._normalize_release_tag("not-a-version")
        self.assertEqual(str(vd._normalize_release_tag("release-0.2.0-rc.1")), "0.2.0rc1")
        self.assertEqual(str(vd._normalize_release_tag("tool2-v0.2.0", tag_prefix="tool2-v")), "0.2.0")
        with self.assertRaises(ValueError):
            vd._normalize_release_tag("0.2.0+local1")
        self.assertEqual(str(vd._normalize_release_tag("0.2.0+local1", allow_local=True)), "0.2.0+local1")
        with self.assertRaises(ValueError):
            vd._normalize_release_tag("U0.2.0-hotfix")

        # Isolated mode (`python -I`, as invoked by CI) must still import sibling log_utils cleanly
        repo_root = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            [sys.executable, "-I", str(repo_root / "scripts" / "verify_distributions.py"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--allow-local", proc.stdout)

        wf_txt = (repo_root / ".github" / "workflows" / "reusable-pypi-publish.yml").read_text(encoding="utf-8")
        self.assertIn("tag_prefix:", wf_txt)
        self.assertIn('--tag-prefix "$TAG_PREFIX"', wf_txt)
        self.assertIn("TAG_PREFIX: ${{ inputs.tag_prefix }}", wf_txt)

    def test_c4_precommit_hooks_compile_valid_flags_and_restore_custom_hooks_path(self):
        from tools import git_workbench_deep as gwd
        from tools import repo_guard

        compile(init_workflow._PRE_COMMIT_BODY, "pre-commit", "exec")
        self.assertNotIn("\x00", init_workflow._PRE_COMMIT_BODY)
        self.assertIn("--strict-warn", init_workflow._PRE_COMMIT_BODY)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)
            subprocess.run(["git", "config", "--local", "core.hooksPath", ".custom_hooks"], cwd=str(repo), check=True)

            inst = repo_guard.install_precommit_hook(repo)
            self.assertTrue(inst["ok"])
            self.assertEqual(inst["hooks_path"], ".githooks")
            uninst = repo_guard.uninstall_precommit_hook(repo)
            self.assertTrue(uninst["ok"])
            self.assertEqual(uninst["hooks_path"], ".custom_hooks")

            gwd_res = gwd.git_hooks_set(repo, enabled=True, checks=["repo_guard", "text_inspector"], force=True)
            self.assertTrue(gwd_res["ok"])
            hook_txt = (repo / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8")
            self.assertNotIn("--check .", hook_txt)
            self.assertIn("--staged .", hook_txt)
            self.assertIn("--strict-warn .", hook_txt)

    def test_c5_c6_e3_version_order_empty_git_branch_diff_ui_and_cli_validation(self):
        from scripts import log_utils
        from tools import git_workbench, project_hub

        # C5: stable release > prerelease
        self.assertGreater(log_utils.parse_version_tuple("1.2.3"), log_utils.parse_version_tuple("1.2.3-rc.1"))
        self.assertGreater(log_utils.parse_version_tuple("1.2.3-rc.2"), log_utils.parse_version_tuple("1.2.3-beta.1"))

        # C6: empty Git repo branch is not "No"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "empty_repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "main"], cwd=str(repo), check=True, capture_output=True)
            st = git_workbench._parse_status(repo)
            self.assertTrue(st["ok"])
            self.assertEqual(st["branch"], "main")

        # E3: unknown workflow rejected; invalid port rejected
        errs = init_workflow.validate_options({"workflows": ["fake"]})
        self.assertTrue(any("Unknown workflow" in e for e in errs))
        with self.assertRaises(SystemExit) as cm:
            project_hub.main(["--port", "65536"])
        self.assertEqual(cm.exception.code, 2)

        # C6: diff_ui.js preserves --- OLD and +++ NEW inside hunk (skip JS runtime check if node is absent)
        import shutil
        node_bin = shutil.which("node")
        if node_bin:
            node_check = (
                "const fs=require('fs'), vm=require('vm');"
                "const code=fs.readFileSync('tools/diff_ui.js','utf8');"
                "const ctx={window:{azuUiString:(k,f)=>f||k},document:{},console};"
                "vm.runInNewContext(code, ctx);"
                r"const d='--- a/f.txt\n+++ b/f.txt\n@@ -1 +1 @@\n--- OLD\n+++ NEW\n';"
                "const s=ctx.window.AzuDiffUI.renderDiffHtml(d, {mode:'split'});"
                "const u=ctx.window.AzuDiffUI.renderDiffHtml(d, {mode:'unified'});"
                "if(!s.includes('OLD')||!s.includes('NEW')||!u.includes('OLD')||!u.includes('NEW')) process.exit(1);"
            )
            proc = subprocess.run([node_bin, "-e", node_check], cwd=str(Path(__file__).resolve().parents[1]), capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)


    def test_cli_flag_consistency_aliases_and_discord_release_help(self):
        from scripts import build_release_bundle, clean_pycache, discord_release, site_health_check
        from tools import dep_auditor, project_hub, seo_inspector

        # 1. project_hub accepts --no-browser alias for --no-open
        with self.assertRaises(SystemExit) as cm:
            project_hub.main(["--no-browser", "--port", "70000"])
        self.assertEqual(cm.exception.code, 2)

        # 2. run_audit_tool_cli tools accept positional target_dir and --root
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            self.assertEqual(seo_inspector.main([str(t), "--json"]), 0)
            self.assertEqual(dep_auditor.main([str(t), "--json"]), 0)
            # clean_pycache accepts both positional and --root
            self.assertEqual(clean_pycache.main(["--dry-run", "--root", str(t)]), 0)
            # site_health_check accepts --root alias for --repo-root
            sp = site_health_check._build_arg_parser().parse_args(["--root", str(t)])
            self.assertEqual(sp.repo_root, str(t))
            # build_release_bundle accepts --root and --output aliases
            out_zip = t / "bundle.zip"
            self.assertEqual(build_release_bundle.main(["--root", str(t), "--output", str(out_zip)]), 0)
            self.assertTrue(out_zip.is_file())

        # 3. discord_release supports --help cleanly
        with self.assertRaises(SystemExit) as cm_h:
            discord_release.main(["--help"])
        self.assertEqual(cm_h.exception.code, 0)


    def test_r2_audit_all_seven_fixes_and_validate_options_refactor(self):
        from scripts import import_changelog
        from scripts.version_log_studio import install_to_project as itp
        from tools import embed_studio, paths as canonical_paths, project_hub, text_inspector, workflow_generator

        # 1. P0: canonical single tools.paths module identity across tools
        self.assertIs(init_workflow._azu_paths, canonical_paths)
        self.assertIs(project_hub._azu_paths, canonical_paths)
        self.assertIs(embed_studio._azu_paths, canonical_paths)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()

            # 2. P1: text_inspector single-file scan (pre-commit passes clean text, blocks BOM)
            clean_f = root / "clean.txt"
            clean_f.write_text("hello world\n", encoding="utf-8")
            bom_f = root / "bom.txt"
            bom_f.write_bytes(b"\xef\xbb\xbfhello\n")
            self.assertEqual(text_inspector.main([str(clean_f), "--strict-warn"]), 0)
            self.assertEqual(text_inspector.main([str(bom_f), "--strict-warn"]), 1)

            # 3. P1 & P2: backup deduplication preserves original backup; same-named & CJK status isolated
            azu_home = root / "azu_home"
            proj_a = root / "org_a" / "中文專案"
            proj_b = root / "org_b" / "中文專案"
            proj_a.mkdir(parents=True)
            proj_b.mkdir(parents=True)
            wf_a = proj_a / ".github" / "workflows" / "ci.yml"
            wf_a.parent.mkdir(parents=True)
            wf_a.write_text("name: ORIGINAL\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"AZU_HOME": str(azu_home)}):
                orig_snap = init_workflow.backup_existing_workflows(proj_a, [".github/workflows/ci.yml"])
                self.assertIsNotNone(orig_snap)
                wf_a.write_text("name: V2\n", encoding="utf-8")
                v2_snap = init_workflow.backup_existing_workflows(proj_a, [".github/workflows/ci.yml"])
                # Repeated identical backups must NOT create duplicates or evict orig_snap
                for _ in range(7):
                    same = init_workflow.backup_existing_workflows(proj_a, [".github/workflows/ci.yml"])
                    self.assertEqual(same, v2_snap)
                self.assertTrue(Path(orig_snap).is_dir(), "Original backup was evicted by duplicate backups!")

                # P2: check_repo_sync_status isolates backup status for same-named CJK projects
                st_a = init_workflow.check_repo_sync_status({"target_dir": str(proj_a), "repo_name": proj_a.name, "options": {}})
                st_b = init_workflow.check_repo_sync_status({"target_dir": str(proj_b), "repo_name": proj_b.name, "options": {}})
                self.assertTrue(st_a["has_backup"])
                self.assertFalse(st_b["has_backup"])

            # 4. P1: install_to_project writes config to AZU_HOME when installed (not read-only wf_root)
            ro_wf = root / "site-packages" / "azu_workflows"
            (ro_wf / "scripts").mkdir(parents=True)
            proj_c = root / "proj_c"
            proj_c.mkdir()
            with (
                mock.patch.dict(os.environ, {"AZU_HOME": str(azu_home)}),
                mock.patch.object(itp, "_load_templates", return_value={"update.md": "# Tpl\n", "LOG_CONVENTION.md": "# Conv\n", "README.md": "# Guide\n"}),
            ):
                res = itp.install_to_project(proj_c, wf_root=ro_wf)
                self.assertTrue(Path(res["config_path"]).resolve().is_relative_to(azu_home.resolve()))

            # 5. P1: import_changelog rolls back detail.json if update.md replace fails
            logs_dir = root / "logs"
            v_dir = logs_dir / "v1.0" / "v1.0.0"
            v_dir.mkdir(parents=True)
            (v_dir / "detail.json").write_text('{"version": "v1.0.0", "old": true}\n', encoding="utf-8")
            (v_dir / "update.md").write_text("# Old\n", encoding="utf-8")
            cl = root / "CHANGELOG.md"
            cl.write_text("# Changelog\n\n## [1.0.0] - 2026-12-01\n### Added\n- New\n", encoding="utf-8")
            real_replace = Path.replace
            def flaky_replace(self_p, target_p):
                if Path(target_p).name == "update.md":
                    raise OSError("Simulated disk failure on update.md")
                return real_replace(self_p, target_p)
            with mock.patch.object(Path, "replace", flaky_replace):
                with self.assertRaises(OSError):
                    import_changelog.import_changelog_to_logs(cl, logs_dir, prefix="v", layout="nested", overwrite=True)
            self.assertIn('"old": true', (v_dir / "detail.json").read_text(encoding="utf-8"))
            self.assertFalse((v_dir / ".detail.json.tmp").exists())
            self.assertFalse((v_dir / ".update.md.tmp").exists())

        # 6. P1: Combined release.yml guards against failed verify / log-release on workflow_dispatch
        gen = workflow_generator.generate_workflows({
            "workflows": ["log_release", "pypi", "python_ci"],
            "package_name": "demo_pkg",
            "require_ci": True,
            "enable_testpypi": True,
        })
        rel_yml = gen["files"][".github/workflows/release.yml"]
        self.assertIn("needs: [verify, log-release]", rel_yml)
        self.assertIn("needs.verify.result != 'failure'", rel_yml)
        self.assertIn("needs.log-release.result != 'failure'", rel_yml)


    def test_ui_button_routes_and_html_nesting_fixes(self):
        import http.client
        from http.server import ThreadingHTTPServer
        import threading
        import re
        from tools import project_hub, release_bundle
        from scripts.version_log_studio import studio_server
        from scripts.version_log_studio.version_engine import VersionLogEngine

        def _req(port, method, path, body=None, extra_headers=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            headers = {"Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}", **(extra_headers or {})}
            payload = None
            if body is not None:
                payload = json.dumps(body).encode("utf-8")
                headers["Content-Type"] = "application/json"
            conn.request(method, path, body=payload, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            conn.close()
            return resp.status, raw

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo_proj"
            proj.mkdir()
            (proj / "dist").mkdir()
            zip_file = proj / "dist" / "demo-v1.zip"
            zip_file.write_bytes(b"PK\x05\x06" + b"\x00" * 18)

            # 1 & 2. Project Hub: POST /api/i18n-studio/preview & GET /api/release-bundle/download
            ph_srv = ThreadingHTTPServer(("127.0.0.1", 0), project_hub.create_project_hub_handler(proj))
            ph_port = ph_srv.server_address[1]
            t1 = threading.Thread(target=ph_srv.serve_forever, daemon=True)
            t1.start()
            try:
                code, raw = _req(ph_port, "POST", "/api/i18n-studio/preview", {"target_dir": str(proj), "packs": {}})
                self.assertNotEqual(code, 404, f"Project Hub /api/i18n-studio/preview returned 404: {raw!r}")
                from urllib.parse import urlencode
                qs_dl = urlencode({"file": "dist/demo-v1.zip", "target_dir": str(proj)})
                code_dl, raw_dl = _req(ph_port, "GET", f"/api/release-bundle/download?{qs_dl}")
                self.assertEqual(code_dl, 200, f"Project Hub /api/release-bundle/download failed: {raw_dl!r}")
                self.assertTrue(raw_dl.startswith(b"PK"))
            finally:
                ph_srv.shutdown()
                ph_srv.server_close()

            # 3. Standalone release_bundle: POST /api/git-wb/tag-create dispatched (not 404)
            rb_srv = ThreadingHTTPServer(("127.0.0.1", 0), release_bundle.create_handler(proj))
            rb_port = rb_srv.server_address[1]
            t2 = threading.Thread(target=rb_srv.serve_forever, daemon=True)
            t2.start()
            try:
                code, raw = _req(rb_port, "POST", "/api/git-wb/tag-create", {"target_dir": str(proj), "tag": ""})
                self.assertNotEqual(code, 404, f"Standalone release_bundle tag-create returned 404: {raw!r}")
            finally:
                rb_srv.shutdown()
                rb_srv.server_close()

            # 4. Standalone studio_server: GET /api/config & POST /api/preview
            eng = VersionLogEngine(proj, config_store_dir=Path(td) / "cfg_store")
            vls_srv = ThreadingHTTPServer(("127.0.0.1", 0), studio_server.create_handler(eng, token="tok"))
            vls_port = vls_srv.server_address[1]
            t3 = threading.Thread(target=vls_srv.serve_forever, daemon=True)
            t3.start()
            try:
                code_cfg, raw_cfg = _req(vls_port, "GET", "/api/config")
                self.assertEqual(code_cfg, 200, f"Standalone VLS /api/config failed: {raw_cfg!r}")
                self.assertIn("config", json.loads(raw_cfg.decode("utf-8")))
                code_pv, raw_pv = _req(vls_port, "POST", "/api/preview", {"tag": "v1.0.0", "body": "- Init"}, extra_headers={"X-Studio-Token": "tok"})
                self.assertEqual(code_pv, 200, f"Standalone VLS /api/preview failed: {raw_pv!r}")
            finally:
                vls_srv.shutdown()
                vls_srv.server_close()

        # 5. No invalid <a><button> nesting in HTML files
        repo_root = Path(__file__).resolve().parent.parent
        for folder in (repo_root / "tools", repo_root / "scripts"):
            for hf in folder.rglob("*.html"):
                html = hf.read_text(encoding="utf-8")
                self.assertIsNone(
                    re.search(r"<a\b[^>]*>\s*<button\b", html, re.I),
                    f"Invalid <a><button> nesting in {hf.relative_to(repo_root)}",
                )

    def test_docs_and_pyproject_metadata_anti_drift(self):
        """Ensure guides/README stay aligned with pyproject.toml Python floor & extras."""
        import re

        repo_root = Path(__file__).resolve().parent.parent
        pp_text = (repo_root / "pyproject.toml").read_text(encoding="utf-8")

        # Parse optional-dependencies keys (tomllib on 3.11+, regex fallback on 3.10)
        try:
            import tomllib  # type: ignore[import-not-found]
            pp_data = tomllib.loads(pp_text)
            project = pp_data["project"]
            valid_extras = set(project.get("optional-dependencies", {}).keys())
            keywords = set(project.get("keywords", []))
            classifiers = set(project.get("classifiers", []))
        except ModuleNotFoundError:
            opt_block = re.search(
                r"(?ms)^\[project\.optional-dependencies\]\s*(.*?)(?:^\[|\Z)",
                pp_text,
            )
            valid_extras = set(re.findall(r"(?m)^([A-Za-z0-9_-]+)\s*=", opt_block.group(1) if opt_block else ""))
            keywords = set(re.findall(r'"([a-z0-9-]+)"', pp_text))
            classifiers = set(re.findall(r'"([^"]+ :: [^"]+)"', pp_text))

        self.assertTrue({"cli", "git", "zero-dependency", "reusable-workflows"}.issubset(keywords))
        self.assertIn("Typing :: Typed", classifiers)
        self.assertIn("Environment :: Console", classifiers)
        self.assertIn("media", valid_extras)

        doc_paths = [
            repo_root / "README.md",
            repo_root / "README.zh-Hant.md",
            repo_root / "README.ja.md",
            repo_root / "tools" / "GUIDE.md",
            repo_root / "tools" / "GUIDE.zh-Hant.md",
            repo_root / "scripts" / "version_log_studio" / "README.md",
        ]
        for dp in doc_paths:
            txt = dp.read_text(encoding="utf-8")
            rel = dp.relative_to(repo_root)
            self.assertNotRegex(
                txt,
                r"Python\s+3\.9\+",
                f"Stale Python 3.9+ requirement found in {rel}",
            )
            for extra in re.findall(r"azu-workflows\[([A-Za-z0-9_-]+)\]", txt):
                self.assertIn(
                    extra,
                    valid_extras,
                    f"Unknown optional extra azu-workflows[{extra}] referenced in {rel}",
                )

if __name__ == "__main__":
    unittest.main()
