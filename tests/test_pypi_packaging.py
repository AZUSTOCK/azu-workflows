"""Tests for PyPI-safe path decoupling (tools/paths.py), Hub user backups, and unified `azu` CLI."""

from __future__ import annotations

import io
import json
import os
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
                snap = azu_paths.get_backup_root("init_workflow") / repo.name / "20261226_120000"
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
        self.assertIn("scripts/verify_distributions.py", pub_txt)
        self.assertNotIn("twine check", pub_txt)

if __name__ == "__main__":
    unittest.main()
