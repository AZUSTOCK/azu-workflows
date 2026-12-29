"""Unit tests for tools/pypi_wizard.py and its _WIZARD_POST_ROUTES integration."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import init_workflow  # noqa: E402
import pypi_wizard  # noqa: E402


class TestPyPiWizard(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.repo = self.tmp / "demo-pkg"
        self.repo.mkdir()
        self.azu_home = self.tmp / "azu_home"
        self.azu_home.mkdir()
        self._env_patch = mock.patch.dict(os.environ, {"AZU_HOME": str(self.azu_home)})
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._tmp.cleanup()

    def test_inspect_empty_repo_reports_zero_done(self) -> None:
        res = pypi_wizard.inspect_pypi_readiness(
            self.repo, package_name="demo_pkg", owner_repo="AZUSTOCK/demo-pkg", root_dir=self.azu_home
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["done_count"], 0)
        self.assertEqual(res["total_count"], 4)
        self.assertFalse(res["all_done"])
        self.assertFalse(res["steps"]["structure"]["done"])
        self.assertFalse(res["steps"]["workflow"]["done"])
        self.assertFalse(res["steps"]["verify"]["done"])
        self.assertFalse(res["steps"]["oidc"]["done"])
        self.assertEqual(res["steps"]["oidc"]["owner"], "AZUSTOCK")
        self.assertEqual(res["steps"]["oidc"]["repo"], "demo-pkg")
        self.assertIn("AZUSTOCK/demo-pkg/settings/environments", res["steps"]["oidc"]["github_env_url"])

    def test_scaffold_is_idempotent_and_validates_package_name(self) -> None:
        with self.assertRaises(ValueError):
            pypi_wizard.scaffold_pypi_structure(self.repo, "../bad", root_dir=self.azu_home)

        r1 = pypi_wizard.scaffold_pypi_structure(self.repo, "demo_pkg", version="0.2.0", root_dir=self.azu_home)
        self.assertTrue(r1["ok"])
        self.assertIn("pyproject.toml", r1["created"])
        self.assertIn("src/demo_pkg/__init__.py", r1["created"])
        self.assertTrue(r1["readiness"]["steps"]["structure"]["done"])
        self.assertEqual(r1["readiness"]["steps"]["structure"]["version"], "0.2.0")

        # Running a second time must not overwrite existing files
        r2 = pypi_wizard.scaffold_pypi_structure(self.repo, "demo_pkg", version="9.9.9", root_dir=self.azu_home)
        self.assertEqual(r2["created"], [])
        self.assertEqual(len(r2["skipped"]), 2)
        self.assertEqual(r2["readiness"]["steps"]["structure"]["version"], "0.2.0")

    def test_workflow_detection_and_oidc_persistence(self) -> None:
        wf = self.repo / ".github" / "workflows" / "pypi-publish.yml"
        wf.parent.mkdir(parents=True, exist_ok=True)
        wf.write_text("jobs:\n  publish-testpypi:\n    uses: test\n", encoding="utf-8")

        r_on = pypi_wizard.set_pypi_oidc_confirmed(self.repo, True, owner_repo="AZUSTOCK/demo-pkg", root_dir=self.azu_home)
        self.assertTrue(r_on["ok"])
        self.assertTrue(r_on["confirmed"])
        self.assertTrue(r_on["readiness"]["steps"]["workflow"]["done"])
        self.assertTrue(r_on["readiness"]["steps"]["workflow"]["has_testpypi"])
        self.assertTrue(r_on["readiness"]["steps"]["oidc"]["done"])
        self.assertEqual(r_on["readiness"]["done_count"], 2)

        r_off = pypi_wizard.set_pypi_oidc_confirmed(self.repo, False, owner_repo="AZUSTOCK/demo-pkg", root_dir=self.azu_home)
        self.assertFalse(r_off["confirmed"])
        self.assertFalse(r_off["readiness"]["steps"]["oidc"]["done"])

    def test_verify_wheel_requires_pyproject(self) -> None:
        with self.assertRaises(ValueError):
            pypi_wizard.verify_pypi_wheel(self.repo, package_name="demo_pkg", root_dir=self.azu_home)

    def test_wizard_routes_registered(self) -> None:
        for route in (
            "/api/pypi/readiness",
            "/api/pypi/scaffold",
            "/api/pypi/verify-wheel",
            "/api/pypi/oidc-confirm",
        ):
            self.assertIn(route, init_workflow._WIZARD_POST_ROUTES)


    def test_detects_unified_release_yml_workflow_and_oidc_filename(self) -> None:
        wf = self.repo / ".github" / "workflows" / "release.yml"
        wf.parent.mkdir(parents=True, exist_ok=True)
        wf.write_text(
            "jobs:\n  build:\n    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-pypi-publish.yml@main\n",
            encoding="utf-8",
        )
        res = pypi_wizard.inspect_pypi_readiness(self.repo, owner_repo="AZUSTOCK/demo-pkg", root_dir=self.azu_home)
        self.assertTrue(res["steps"]["workflow"]["done"])
        self.assertEqual(res["steps"]["workflow"]["path"], ".github/workflows/release.yml")
        self.assertEqual(res["steps"]["oidc"]["workflow_filename"], "release.yml")

    def test_default_root_writes_state_to_azu_home_not_repo_tools(self) -> None:
        res = pypi_wizard.set_pypi_oidc_confirmed(self.repo, True)
        self.assertTrue(res["ok"])
        self.assertTrue(res["confirmed"])
        self.assertTrue((self.azu_home / "pypi_wizard_state.json").is_file())
        self.assertFalse((ROOT / "tools" / "pypi_wizard_state.json").exists())


if __name__ == "__main__":
    unittest.main()
