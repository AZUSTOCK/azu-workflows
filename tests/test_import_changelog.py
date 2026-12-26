"""Tests for scripts/import_changelog.py (Keep-a-Changelog & SemVer migration)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import import_changelog, log_utils


SAMPLE_CHANGELOG = """# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- Work-in-progress item

## [1.3.0-rc.1] - 2026-12-20

### Added
- Experimental SemVer pre-release support

## [v1.2.0] - 2026-12-10

### Added
- New CLI command `azu-hub`

### Fixed
- Fixed Windows path normalization

```markdown
## [0.0.0] - 2020-01-01
### Added
- Fenced heading must be ignored
```

## 1.1.1 (2026-11-01)

### Fixed
- Patched edge case in parser
"""


class TestImportChangelog(unittest.TestCase):
    def test_parse_keep_a_changelog_semver_and_fences(self):
        entries = import_changelog.parse_keep_a_changelog(SAMPLE_CHANGELOG)
        self.assertEqual([e["version"] for e in entries], ["1.3.0-rc.1", "1.2.0", "1.1.1"])

        rc = entries[0]
        self.assertTrue(rc["prerelease"])
        self.assertEqual(rc["date"], "2026-12-20")
        self.assertEqual(rc["status"], "FEATURE")

        v12 = entries[1]
        self.assertFalse(v12["prerelease"])
        self.assertEqual(v12["date"], "2026-12-10")
        self.assertIn("## Add", v12["body"])
        self.assertIn("## Fix", v12["body"])
        self.assertIn("## [0.0.0] - 2020-01-01", v12["body"])

        v111 = entries[2]
        self.assertEqual(v111["status"], "FIX")
        self.assertEqual(v111["date"], "2026-11-01")

    def test_import_nested_and_roundtrip_with_log_utils(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cl = root / "CHANGELOG.md"
            cl.write_text(SAMPLE_CHANGELOG, encoding="utf-8")
            logs_dir = root / "logs"

            dry = import_changelog.import_changelog_to_logs(cl, logs_dir, prefix="v", dry_run=True)
            self.assertEqual(dry["written"], ["v1.3.0-rc.1", "v1.2.0", "v1.1.1"])
            self.assertFalse(logs_dir.exists())

            rep = import_changelog.import_changelog_to_logs(cl, logs_dir, prefix="v", layout="nested")
            self.assertEqual(rep["written"], ["v1.3.0-rc.1", "v1.2.0", "v1.1.1"])
            self.assertTrue((logs_dir / "v1.2" / "v1.2.0" / "detail.json").is_file())
            self.assertTrue((logs_dir / "v1.2" / "v1.2.0" / "update.md").is_file())

            detail = json.loads((logs_dir / "v1.3" / "v1.3.0-rc.1" / "detail.json").read_text(encoding="utf-8"))
            self.assertTrue(detail.get("prerelease"))

            # Re-running without overwrite skips existing
            rep2 = import_changelog.import_changelog_to_logs(cl, logs_dir, prefix="v", layout="nested")
            self.assertEqual(rep2["written"], [])
            self.assertEqual(rep2["skipped"], ["v1.3.0-rc.1", "v1.2.0", "v1.1.1"])

            # Verify log_utils can discover and parse the imported entries
            latest = log_utils.find_latest_log_entry(logs_dir)
            self.assertEqual(latest["version"], "1.3.0-rc.1")
            v12_entry = log_utils.find_log_entry_by_version(logs_dir, "v1.2.0")
            self.assertIsNotNone(v12_entry)
            parsed = log_utils.parse_changelog_markdown(v12_entry["body"])
            self.assertEqual(parsed["mode"], "flat")

    def test_import_flat_bare_semver_and_include_unreleased(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cl = root / "CHANGELOG.md"
            cl.write_text(SAMPLE_CHANGELOG, encoding="utf-8")
            logs_dir = root / "logs"

            rep = import_changelog.import_changelog_to_logs(
                cl,
                logs_dir,
                prefix="",
                layout="flat",
                include_unreleased=True,
            )
            self.assertIn("0.0.0-unreleased", rep["written"])
            self.assertTrue((logs_dir / "1.2.0" / "detail.json").is_file())
            unrel_detail = json.loads((logs_dir / "0.0.0-unreleased" / "detail.json").read_text(encoding="utf-8"))
            self.assertTrue(unrel_detail.get("hidden"))


if __name__ == "__main__":
    unittest.main()
