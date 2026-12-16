"""Unit tests for scripts/clean_pycache.py and Hub auto-mounted clean_pycache task."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import clean_pycache as cp
from tools import hub_server, project_hub


class CleanPycacheTests(unittest.TestCase):
    def _seed_tree(self, root: Path) -> None:
        (root / "pkg" / "__pycache__").mkdir(parents=True)
        (root / "pkg" / "__pycache__" / "mod.cpython-312.pyc").write_bytes(b"12345")
        (root / "pkg" / "stray.pyo").write_bytes(b"abc")
        (root / "pkg" / "keep.py").write_text("x = 1\n", encoding="utf-8")
        (root / ".pytest_cache" / "v").mkdir(parents=True)
        (root / ".pytest_cache" / "v" / "cache").write_text("ok", encoding="utf-8")
        # Protected directories that must never be touched
        for prot in (".venv", ".git", "node_modules", ".azu-backups"):
            p = root / prot / "__pycache__"
            p.mkdir(parents=True)
            (p / "protected.pyc").write_bytes(b"keep")

    def test_dry_run_lists_without_deleting(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_tree(root)
            res = cp.clean_pycache(root, dry_run=True)
            self.assertEqual(res["removed_dirs"], ["pkg/__pycache__"])
            self.assertEqual(res["removed_files"], ["pkg/stray.pyo"])
            self.assertTrue((root / "pkg" / "__pycache__" / "mod.cpython-312.pyc").is_file())
            self.assertTrue((root / "pkg" / "stray.pyo").is_file())

    def test_clean_removes_cache_and_preserves_protected_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_tree(root)
            res = cp.clean_pycache(root, dry_run=False, include_deep=False)
            self.assertEqual(res["removed_dirs"], ["pkg/__pycache__"])
            self.assertEqual(res["removed_files"], ["pkg/stray.pyo"])
            self.assertEqual(res["total_files"], 2)
            self.assertEqual(res["reclaimed_bytes"], 8)
            self.assertFalse((root / "pkg" / "__pycache__").exists())
            self.assertFalse((root / "pkg" / "stray.pyo").exists())
            self.assertTrue((root / "pkg" / "keep.py").is_file())
            self.assertTrue((root / ".pytest_cache").is_dir())
            for prot in (".venv", ".git", "node_modules", ".azu-backups"):
                self.assertTrue((root / prot / "__pycache__" / "protected.pyc").is_file())

    def test_deep_mode_removes_pytest_cache_via_env(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_tree(root)
            with mock.patch.dict(os.environ, {"AZU_CLEAN_PYCACHE_MODE": "deep"}):
                rc = cp.main([str(root)])
            self.assertEqual(rc, 0)
            self.assertFalse((root / "pkg" / "__pycache__").exists())
            self.assertFalse((root / ".pytest_cache").exists())
            self.assertTrue((root / ".venv" / "__pycache__" / "protected.pyc").is_file())

    def test_builtin_task_auto_mounted_in_project_hub(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            (proj / ".azuworkflows").mkdir()
            (proj / ".azuworkflows" / "hub_config.json").write_text(
                '{"brand": "DEMO", "title": "Demo", "tools": [], "tasks": []}\n',
                encoding="utf-8",
            )
            st = project_hub._build_project_hub_status(proj)
            task_ids = [t["id"] for t in st["tasks"]]
            self.assertIn("clean_pycache", task_ids)
            merged = hub_server.merge_builtin_hub_tasks([{"id": "clean_pycache", "name": "Custom"}])
            self.assertEqual(len([t for t in merged if t["id"] == "clean_pycache"]), 1)
            self.assertEqual(merged[0]["name"], "Custom")
            cfg_path = proj / ".azuworkflows" / "hub_config.json"
            self.assertIsNotNone(hub_server._find_hub_task({"tasks": []}, "clean_pycache"))
            self.assertEqual(hub_server.stop_hub_task("clean_pycache", config_path=cfg_path)["id"], "clean_pycache")
            self.assertEqual(hub_server.clear_hub_task("clean_pycache", config_path=cfg_path)["id"], "clean_pycache")


if __name__ == "__main__":
    unittest.main()
