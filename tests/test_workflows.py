"""Unit tests for azu-workflows scripts, config, and workflow YAML files."""
import json
import subprocess
import sys
import tempfile
import unittest
from tools.tool_runtime import read_html_bundle as _read_html_bundle
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import discord_release  # noqa: E402
import log_release  # noqa: E402


class TestDiscordRelease(unittest.TestCase):
    def test_config_loads_valid_hex_colors(self):
        cfg = discord_release.load_config(SCRIPTS_DIR / "discord_embed_config.json")
        self.assertIn("REFACTOR", cfg["colors"])
        self.assertRegex(cfg["default_color"], r"^#[0-9A-F]{6}$")

    def test_build_payload_with_bullets_links_thumbnail_and_mention(self):
        cfg = discord_release.load_config(SCRIPTS_DIR / "discord_embed_config.json")
        cfg["layout"]["include_bullets"] = True
        cfg["layout"]["max_bullets"] = 2
        release = {
            "tag_name": "v2.1.0",
            "name": "v2.1.0",
            "body": "## [HOTFIX] Fix critical bug\n\n- First item\n- Second item\n- Third item",
            "author": {"login": "tester"},
        }
        payload = discord_release.build_payload(
            release,
            "AZUSTOCK/demo",
            site_url="https://example.com",
            pypi_package="demo",
            docs_url="https://docs.example.com",
            changelog_url="https://example.com/changelog",
            thumbnail_url="https://example.com/thumb.png",
            mention_role_id="123456789012345678",
            config=cfg,
        )
        embed = payload["embeds"][0]
        self.assertEqual(embed["color"], 0xFF5722)
        self.assertEqual(embed["thumbnail"]["url"], "https://example.com/thumb.png")
        self.assertIn("- First item", embed["description"])
        self.assertIn("- Second item", embed["description"])
        self.assertNotIn("- Third item", embed["description"])
        self.assertIn("[Docs](https://docs.example.com)", embed["description"])
        self.assertIn("[Changelog](https://example.com/changelog)", embed["description"])
        self.assertEqual(payload["content"], "<@&123456789012345678>")
        self.assertEqual(payload["allowed_mentions"]["roles"], ["123456789012345678"])

    def test_non_mention_tag_does_not_ping_role(self):
        release = {"tag_name": "v1.0.1", "body": "## [PATCH] Minor tweak"}
        payload = discord_release.build_payload(
            release, "AZUSTOCK/demo", mention_role_id="123456789012345678"
        )
        self.assertNotIn("content", payload)
        self.assertEqual(payload["allowed_mentions"], {"parse": []})



    def test_github_repo_site_url_uses_view_repo_label_without_query(self):
        release = {"tag_name": "U0.0.1", "name": "U0.0.1", "body": "[NEW] Init", "html_url": "https://github.com/AZUSTOCK/azu-workflows/releases/tag/U0.0.1"}
        payload = discord_release.build_payload(
            release,
            "AZUSTOCK/azu-workflows",
            config=discord_release.load_config(),
            site_url="https://github.com/AZUSTOCK/azu-workflows",
        )
        desc = payload["embeds"][0]["description"]
        self.assertIn("[View Repo ↗](https://github.com/AZUSTOCK/azu-workflows)", desc)
        self.assertNotIn("Visit Website", desc)
        self.assertNotIn("/?v=U0.0.1", desc)

    def test_prerelease_styling_and_mention_suppression(self):
        from scripts import discord_release
        rel = {
            "tag_name": "v2.0.0-beta.1",
            "name": "v2.0.0-beta.1",
            "prerelease": True,
            "body": "## [MAJOR] Experimental beta build\n\n- New engine",
            "html_url": "https://github.com/AZUSTOCK/demo/releases/tag/v2.0.0-beta.1",
        }
        self.assertTrue(discord_release.is_prerelease(rel))
        self.assertTrue(discord_release.is_prerelease({"tag_name": "v1.2.0-rc.1"}))
        self.assertFalse(discord_release.is_prerelease({"tag_name": "v1.2.0", "prerelease": False}))
        payload = discord_release.build_payload(
            rel, "AZUSTOCK/demo", mention_role_id="123456789012345678"
        )
        embed = payload["embeds"][0]
        self.assertIn("PRE-RELEASE", embed["description"])
        self.assertEqual(embed["color"], 0xF59E0B)
        self.assertEqual(embed["footer"]["text"], "Pre-release · Version v2.0.0-beta.1")
        self.assertNotIn("content", payload)
        cfg = discord_release.normalize_config({
            "layout": {"suppress_mention_on_prerelease": False, "prerelease_color": ""}
        })
        payload2 = discord_release.build_payload(
            rel, "AZUSTOCK/demo", mention_role_id="123456789012345678", config=cfg
        )
        self.assertEqual(payload2.get("content"), "<@&123456789012345678>")
        self.assertEqual(payload2["embeds"][0]["color"], 0xE11D48)

    def test_extract_repo_workflow_context_honest_defaults(self):
        import tempfile
        from tools import embed_studio, project_hub
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wf = root / ".github" / "workflows"
            wf.mkdir(parents=True)
            (wf / "release.yml").write_text(
                "jobs:\n  notify:\n    with:\n      site_url: https://azustock.com\n      mention_role_id: ${{ secrets.ROLE_ID }}\n",
                encoding="utf-8",
            )
            (root / "logs" / "U1.7" / "U1.7.6").mkdir(parents=True)
            (root / "logs" / "U1.7" / "U1.7.6" / "update.md").write_text("## add\n- Real log\n", encoding="utf-8")
            (root / "logs" / "U1.7" / "U1.7.6" / "detail.json").write_text(
                '{"version": "U1.7.6", "status": "FEATURE", "date": "2026-12-04", "description": "Real summary"}',
                encoding="utf-8",
            )
            ctx = embed_studio._extract_repo_workflow_context(root)
            self.assertEqual(ctx["site_url"], "https://azustock.com")
            self.assertEqual(ctx["pypi_package"], "")
            self.assertEqual(ctx["mention_role_id"], "")
            self.assertEqual(ctx["latest"], "U1.7.6")
            self.assertTrue(any(v["version"] == "U1.7.6" for v in ctx["versions"]))
            (wf / "discord.yml").write_text("uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-discord-release.yml@main\n", encoding="utf-8")
            added = project_hub._detect_repo_builtin_tools(root, [])
            ids = [t["id"] for t in added]
            self.assertIn("azu_version_log", ids)
            self.assertNotIn("azu_embed_studio", ids)

class TestLogRelease(unittest.TestCase):

    def test_release_exists_detects_draft_release_via_list_fallback(self):
        calls = []
        def fake_get(url, headers, max_retries=3, backoff_sec=1.5):
            calls.append(url)
            if "/releases/tags/" in url:
                return 404, None
            return 200, [{"tag_name": "U0.0.1", "draft": True}]
        with mock.patch.object(log_release, "_github_get_json", side_effect=fake_get):
            self.assertTrue(log_release.release_exists("AZUSTOCK/azu-workflows", "U0.0.1", "tok"))
            self.assertEqual(len(calls), 2)

    def test_discord_description_override_in_detail_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs_dir = Path(tmp) / "logs" / "U1.7" / "U1.7.6"
            logs_dir.mkdir(parents=True)
            (logs_dir / "detail.json").write_text(
                json.dumps({
                    "version": "U1.7.6",
                    "date": "2026-12-03",
                    "status": "REFACTOR",
                    "description": "主站中文摘要",
                    "discord_description": "Frontend modularization and CI migration",
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (logs_dir / "update.md").write_text("## refactor\n1. Split modules\n", encoding="utf-8")
            entry = log_release.find_latest_log_entry(Path(tmp) / "logs")
            self.assertEqual(entry["description"], "主站中文摘要")
            self.assertEqual(entry["discord_description"], "Frontend modularization and CI migration")
            from scripts.version_log_studio.version_engine import preview_discord_embed
            prev = preview_discord_embed("## refactor\n1. Split modules\n", "U1.7.6", "site", detail=entry)
            self.assertEqual(prev["tag"], "REFACTOR")
            self.assertEqual(prev["summary"], "Frontend modularization and CI migration")

    def test_find_latest_log_entry_skips_hidden_and_picks_highest_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs = Path(tmp) / "logs"
            v1 = logs / "v1.0" / "v1.0.0"
            v2 = logs / "v1.1" / "v1.1.0"
            v3 = logs / "v2.0" / "v2.0.0"
            for d in (v1, v2, v3):
                d.mkdir(parents=True)
            (v1 / "detail.json").write_text(json.dumps({"version": "1.0.0", "status": "FEATURE", "description": "Init"}))
            (v2 / "detail.json").write_text(json.dumps({"version": "1.1.0", "status": "PATCH", "description": "Latest"}))
            (v2 / "update.md").write_text("## [PATCH] Latest release notes")
            (v3 / "detail.json").write_text(json.dumps({"version": "2.0.0", "no_track": True, "description": "Draft"}))

            entry = log_release.find_latest_log_entry(logs)
            self.assertEqual(entry["version"], "1.1.0")
            self.assertIn("Latest release notes", entry["body"])




class TestWorkflowGenerator(unittest.TestCase):
    def test_generate_all_four_workflows_valid_yaml_and_write(self):
        tools_dir = ROOT / "tools"
        if str(tools_dir) not in sys.path:
            sys.path.insert(0, str(tools_dir))
        import workflow_generator

        result = workflow_generator.generate_workflows({
            "workflows": ["discord", "log_release", "pypi", "pages"],
            "site_url": "https://azustock.com",
            "package_name": "azucout",
            "tag_prefix": "v",
            "deploy_branch": "main",
            "cache_paths": "api/\ntools/.cache/",
            "use_gh_sync_token": True,
        })
        self.assertEqual(len(result["files"]), 2)
        self.assertGreaterEqual(len(result["checklist"]), 4)
        with tempfile.TemporaryDirectory() as tmp:
            rep = workflow_generator.write_workflows(tmp, result["files"])
            self.assertEqual(len(rep["written"]), 2)
            # Re-running without overwrite skips all 4
            rep2 = workflow_generator.write_workflows(tmp, result["files"], overwrite=False)
            self.assertEqual(len(rep2["skipped"]), 2)




class TestPerRepoOverridesAndSync(unittest.TestCase):
    def test_discord_per_repo_override_merges_cleanly(self):
        cfg = discord_release.load_config(SCRIPTS_DIR / "discord_embed_config.json")
        cfg["repo_overrides"] = {
            "AZUSTOCK/azucout": {
                "default_color": "#112233",
                "layout": {"title_suffix": "PYPI RELEASE", "include_bullets": True},
            }
        }
        rel = {"tag_name": "V0.0.2", "body": "## [PATCH] Fix ANSI\n\n- Strip escape codes"}
        p_custom = discord_release.build_payload(rel, "AZUSTOCK/azucout", config=cfg)
        p_other = discord_release.build_payload(rel, "AZUSTOCK/other", config=cfg)
        self.assertIn("PYPI RELEASE", p_custom["embeds"][0]["description"])
        self.assertIn("- Strip escape codes", p_custom["embeds"][0]["description"])
        self.assertIn("RELEASE", p_other["embeds"][0]["description"])
        self.assertNotIn("PYPI RELEASE", p_other["embeds"][0]["description"])

    def test_sync_version_from_logs(self):
        import sync_version_from_logs
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo").mkdir()
            (root / "demo/__init__.py").write_text('__version__ = "0.0.1"\n', encoding="utf-8")
            (root / "logs/V0.0/V0.0.2").mkdir(parents=True)
            (root / "logs/V0.0/V0.0.2/detail.json").write_text(json.dumps({"version": "0.0.2"}))
            ver, changed = sync_version_from_logs.sync_package_version(root, "demo")
            self.assertEqual(ver, "0.0.2")
            self.assertTrue(changed)
            self.assertIn('__version__ = "0.0.2"', (root / "demo/__init__.py").read_text(encoding="utf-8"))

    def test_normalize_pep440_version_prefixes_suffixes_and_local(self):
        import log_utils

        cases = [
            ("0.2.0", "", "0.2.0"),
            ("U0.2.0", "", "0.2.0"),
            ("v0.2.0", "", "0.2.0"),
            ("V1.0.0", "", "1.0.0"),
            ("r1.2.3", "", "1.2.3"),
            ("ver-1.2.3", "", "1.2.3"),
            ("release-1.2.3", "", "1.2.3"),
            ("release/1.2.3", "", "1.2.3"),
            ("U0.2.0-alpha.1", "", "0.2.0a1"),
            ("v0.2.0-beta.2", "", "0.2.0b2"),
            ("U0.2.0-rc.1", "", "0.2.0rc1"),
            ("release-1.0.0-dev.0", "", "1.0.0.dev0"),
            ("v1.0.0-post.1", "", "1.0.0.post1"),
            ("1!2.0.0-preview.3", "", "1!2.0.0rc3"),
            ("tool2-v1.0.0", "tool2-v", "1.0.0"),
            ("1.0.0", "tool2-v", "1.0.0"),
        ]
        for raw, pfx, expected in cases:
            with self.subTest(raw=raw, tag_prefix=pfx):
                self.assertEqual(
                    log_utils.normalize_pep440_version(raw, tag_prefix=pfx),
                    expected,
                )

        # Digit-containing prefix must not be stripped heuristically without tag_prefix
        with self.assertRaises(ValueError):
            log_utils.normalize_pep440_version("tool2-v1.0.0")

        # +local rejected by default for PyPI safety, permitted when allow_local=True
        with self.assertRaises(ValueError):
            log_utils.normalize_pep440_version("U0.2.0+abc123")
        self.assertEqual(
            log_utils.normalize_pep440_version("U0.2.0+abc123", allow_local=True),
            "0.2.0+abc123",
        )

        # Unknown non-PEP 440 suffixes fail fast
        for bad in ("0.2.0-hotfix", "U0.2.0-nightly", "1.0.0-lts", "not-a-version", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    log_utils.normalize_pep440_version(bad)

    def test_sync_version_from_logs_normalization_and_flags(self):
        import sync_version_from_logs

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo").mkdir()
            (root / "demo/__init__.py").write_text('__version__ = "0.0.1"\n', encoding="utf-8")

            # Prerelease & prefix normalization
            (root / "logs/U0.2/U0.2.0-rc.1").mkdir(parents=True)
            (root / "logs/U0.2/U0.2.0-rc.1/detail.json").write_text(
                json.dumps({"version": "U0.2.0-rc.1"}), encoding="utf-8"
            )
            ver, changed = sync_version_from_logs.sync_package_version(root, "demo")
            self.assertEqual(ver, "0.2.0rc1")
            self.assertTrue(changed)
            self.assertIn('__version__ = "0.2.0rc1"', (root / "demo/__init__.py").read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo").mkdir()
            (root / "demo/__init__.py").write_text('__version__ = "0.0.1"\n', encoding="utf-8")
            (root / "logs/tool2/tool2-v1.2.0").mkdir(parents=True)
            (root / "logs/tool2/tool2-v1.2.0/detail.json").write_text(
                json.dumps({"version": "tool2-v1.2.0"}), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                sync_version_from_logs.sync_package_version(root, "demo")
            ver, changed = sync_version_from_logs.sync_package_version(root, "demo", tag_prefix="tool2-v")
            self.assertEqual(ver, "1.2.0")
            self.assertTrue(changed)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo").mkdir()
            (root / "demo/__init__.py").write_text('__version__ = "0.0.1"\n', encoding="utf-8")
            (root / "logs/U0.3/U0.3.0+local1").mkdir(parents=True)
            (root / "logs/U0.3/U0.3.0+local1/detail.json").write_text(
                json.dumps({"version": "U0.3.0+local1"}), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                sync_version_from_logs.sync_package_version(root, "demo")
            ver, _ = sync_version_from_logs.sync_package_version(root, "demo", allow_local=True)
            self.assertEqual(ver, "0.3.0+local1")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo").mkdir()
            (root / "demo/__init__.py").write_text('__version__ = "0.0.1"\n', encoding="utf-8")
            (root / "logs/U0.4/U0.4.0-hotfix").mkdir(parents=True)
            (root / "logs/U0.4/U0.4.0-hotfix/detail.json").write_text(
                json.dumps({"version": "0.4.0-hotfix"}), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                sync_version_from_logs.sync_package_version(root, "demo")
            ver, _ = sync_version_from_logs.sync_package_version(root, "demo", raw=True)
            self.assertEqual(ver, "0.4.0-hotfix")




class TestToolRuntimeAndDevBat(unittest.TestCase):
    def test_core_utils_and_optional_base_packs(self):
        from tools import backup_store, build_cache, json_utils, tool_scaffolder
        with self.assertRaises(ValueError):
            json_utils.strict_json('{"x": NaN}')
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            cfg_p = tp / "cfg.json"
            self.assertTrue(json_utils.atomic_write_json(cfg_p, {"ok": True}))
            self.assertFalse(json_utils.atomic_write_json(cfg_p, {"ok": True}))
            self.assertEqual(json_utils.read_strict_json(cfg_p, dict), {"ok": True})
            store = backup_store.BackupStore(tp / "baks", "cfg", max_backups=2)
            for i in range(4):
                json_utils.atomic_write_json(cfg_p, {"v": i})
                store.create(cfg_p)
            self.assertEqual(len(store.list_backups()), 2)
            self.assertTrue(len(build_cache.sha256_file(cfg_p)) == 64)
        base_with_packs = tool_scaffolder.build_azu_base_files(packs=["build_cache", "i18n_studio"])
        self.assertIn("tools/_azu_base/json_utils.py", base_with_packs)
        self.assertIn("tools/_azu_base/backup_store.py", base_with_packs)
        self.assertIn("tools/_azu_base/build_cache.py", base_with_packs)
        self.assertIn("tools/_azu_base/i18n_studio.py", base_with_packs)
        manifest = json.loads(base_with_packs["tools/_azu_base/manifest.json"])
        self.assertEqual(manifest["packs"], ["core", "build_cache", "i18n_studio"])

    def test_exif_inspector_stdlib_scan_detects_exif_and_clean(self):
        from tools import exif_inspector
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            # Minimal JPEG with APP1 Exif header
            exif_seg = b"Exif\x00\x00II*\x00"
            jpg_exif = b"\xff\xd8\xff\xe1" + len(exif_seg + b"\x00\x00").to_bytes(2, "big") + exif_seg + b"\xff\xd9"
            (tp / "with_exif.jpg").write_bytes(jpg_exif)
            # Minimal clean JPEG (SOI + EOI)
            (tp / "clean.jpg").write_bytes(b"\xff\xd8\xff\xd9")
            res = exif_inspector.scan_directory(tp)
            self.assertEqual(res["total"], 2)
            self.assertEqual(res["with_metadata"], 1)
            self.assertEqual(res["clean"], 1)

    def test_no_control_chars_or_corrupted_bat_escapes(self):
        import re
        from tools import tool_scaffolder
        from scripts.version_log_studio import install_to_project
        ctrl_re = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
        for name, tpl in (
            ("PROJECT_HUB_BAT_TEMPLATE", tool_scaffolder.PROJECT_HUB_BAT_TEMPLATE),
            ("BAT_TEMPLATE", install_to_project.BAT_TEMPLATE),
        ):
            rendered = tpl.format(wf_abs=r"C:\Projects\azu-workflows")
            self.assertIsNone(ctrl_re.search(rendered), f"Control character found in {name}")
            self.assertNotIn("\tools\\", rendered, f"Corrupted tab-tools path in {name}")
            self.assertIn("\\azu-workflows\\tools\\", rendered, f"Missing literal azu-workflows tools path in {name}")
        for ext in ("*.py", "*.js", "*.html", "*.json", "*.bat", "*.yml"):
            for p in ROOT.rglob(ext):
                if "__pycache__" in p.parts or ".backups" in p.parts or ".git" in p.parts:
                    continue
                txt = p.read_text(encoding="utf-8", errors="ignore")
                self.assertIsNone(ctrl_re.search(txt), f"Control char found in {p.relative_to(ROOT)}")

    def test_universal_version_resolver_works_without_git(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import tool_runtime

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ver_dir = tmp_path / "logs" / "v0.2" / "v0.2.1"
            ver_dir.mkdir(parents=True)
            (ver_dir / "detail.json").write_text(
                json.dumps({"version": "0.2.1", "date": "2026-12-03", "status": "FEATURE", "description": "test"}),
                encoding="utf-8",
            )
            (ver_dir / "update.md").write_text("# v0.2.1\n- test\n", encoding="utf-8")
            res = tool_runtime.resolve_repo_versions(tmp_path, {"tool": ["tools/dev_panel.py"]})
            self.assertEqual(res["base_version"], "v0.2.1")
            self.assertEqual(res["targets"]["tool"]["status"], "local")
            self.assertEqual(res["targets"]["tool"]["version"], "v0.2.1")

    def test_auto_close_survives_tab_switch_and_stops_on_close(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import tool_runtime

        state = tool_runtime.make_auto_close_state()
        tool_runtime.record_heartbeat(state, {"visible": False})
        self.assertFalse(tool_runtime.should_auto_shutdown(state, state["last_seen"] + 60.0))
        tool_runtime.record_client_bye(state)
        self.assertTrue(tool_runtime.should_auto_shutdown(state, state["bye_at"] + 2.5))

    def test_generate_dev_bat_scaffold(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import workflow_generator

        res = workflow_generator.generate_workflows({
            "workflows": ["pages"],
            "scaffold_dev_bat": True,
            "dev_bat_name": "azusvg",
            "dev_panel_port": 8768,
        })
        self.assertIn("azusvg_dev.bat", res["files"])
        self.assertIn("tools/dev_panel.py", res["files"])
        compile(res["files"]["tools/dev_panel.py"], "tools/dev_panel.py", "exec")

    def test_auto_close_multi_tab_survives_closing_one_tab(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import tool_runtime

        state = tool_runtime.make_auto_close_state()
        tool_runtime.record_heartbeat(state, {"visible": True, "client_id": "tab_1"})
        tool_runtime.record_heartbeat(state, {"visible": False, "client_id": "tab_2"})
        # Closing tab_1 while tab_2 is in background must NOT shut down the server
        tool_runtime.record_client_bye(state, {"client_id": "tab_1"})
        t_after_tab1 = state["clients"]["tab_1"]["bye_at"] + 5.0
        self.assertFalse(tool_runtime.should_auto_shutdown(state, t_after_tab1))
        # Closing tab_2 as well shuts down after 2.2s
        tool_runtime.record_client_bye(state, {"client_id": "tab_2"})
        t_after_tab2 = state["clients"]["tab_2"]["bye_at"] + 2.5
        self.assertTrue(tool_runtime.should_auto_shutdown(state, t_after_tab2))

    def test_auto_close_handles_same_monotonic_tick_on_windows(self):
        import sys
        from unittest import mock
        sys.path.insert(0, str(ROOT / "tools"))
        import tool_runtime
        with mock.patch.object(tool_runtime.time, "monotonic", return_value=100.0):
            state = tool_runtime.make_auto_close_state()
            tool_runtime.record_heartbeat(state, {"visible": True, "client_id": "tab_1"})
            tool_runtime.record_client_bye(state, {"client_id": "tab_1"})
            self.assertTrue(tool_runtime.should_auto_shutdown(state, 102.5))
            # A subsequent visible heartbeat in the same tick clears bye_at
            tool_runtime.record_heartbeat(state, {"visible": True, "client_id": "tab_1"})
            self.assertFalse(tool_runtime.should_auto_shutdown(state, 102.5))
            # Legacy single-client mode (no client_id)
            legacy = tool_runtime.make_auto_close_state()
            tool_runtime.record_heartbeat(legacy, {"visible": True})
            tool_runtime.record_client_bye(legacy)
            self.assertTrue(tool_runtime.should_auto_shutdown(legacy, 102.5))



    def test_log_utils_tracks_archived_dirs_and_skips_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs = Path(tmp) / "logs"
            for rel, ver in [
                ("_template", "9.9.9"),
                ("history/v1.0/v1.0.0", "1.0.0"),
                ("_archive/v1.1/v1.1.0", "1.1.0"),
            ]:
                d = logs / rel
                d.mkdir(parents=True)
                (d / "detail.json").write_text(json.dumps({"version": ver, "status": "FEATURE", "description": ver}))
            entry = log_release.find_latest_log_entry(logs)
            self.assertEqual(entry["version"], "1.1.0")

    def test_combined_release_yml_passes_draft_prerelease_and_pages_python_roundtrip(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import init_workflow, workflow_generator

        gen = workflow_generator.generate_workflows({
            "workflows": ["pypi", "log_release", "pages"],
            "package_name": "demo_pkg",
            "draft": True,
            "prerelease": True,
            "pages_python_version": "3.11",
        })
        rel_yml = gen["files"][".github/workflows/release.yml"]
        self.assertIn("draft: true", rel_yml)
        self.assertIn("prerelease: true", rel_yml)
        with tempfile.TemporaryDirectory() as tmp:
            workflow_generator.write_workflows(tmp, gen["files"], overwrite=True)
            parsed = init_workflow.parse_existing_workflows(tmp)
            self.assertTrue(parsed["options"].get("draft"))
            self.assertTrue(parsed["options"].get("prerelease"))
            self.assertEqual(parsed["options"].get("pages_python_version"), "3.11")



    def test_discord_embed_author_modes_and_overrides(self):
        import scripts.discord_release as dr

        bot_release = {
            "tag_name": "U1.0.1.1",
            "name": "[PATCH] Hotfix",
            "body": "## [PATCH] Hotfix",
            "author": {"login": "github-actions[bot]", "avatar_url": "https://bot.example/a.png"},
        }
        p_actor = dr.build_payload(bot_release, "SomeOrg/demo-repo", github_actor="alice")
        self.assertEqual(p_actor["embeds"][0]["author"]["name"], "alice")
        self.assertEqual(p_actor["embeds"][0]["author"]["icon_url"], "https://github.com/alice.png")

        p_fallback = dr.build_payload(bot_release, "AZUSTOCK/azu-workflows", github_actor="github-actions[bot]")
        self.assertEqual(p_fallback["embeds"][0]["author"]["name"], "AZUSTOCK")
        self.assertEqual(p_fallback["embeds"][0]["author"]["url"], "https://github.com/AZUSTOCK")

        p_owner = dr.build_payload(bot_release, "OtherOrg/tool", author_mode="owner", github_actor="alice")
        self.assertEqual(p_owner["embeds"][0]["author"]["name"], "OtherOrg")
        self.assertEqual(p_owner["embeds"][0]["author"]["icon_url"], "https://github.com/OtherOrg.png")

        p_custom = dr.build_payload(
            bot_release,
            "AZUSTOCK/azu-workflows",
            author_mode="custom",
            author_name="AZUSTOCK",
            author_url="https://github.com/AZUSTOCK",
        )
        self.assertEqual(p_custom["embeds"][0]["author"]["name"], "AZUSTOCK")
        self.assertEqual(p_custom["embeds"][0]["author"]["icon_url"], "https://github.com/AZUSTOCK.png")




    def test_build_release_bundle_excludes_maintainer_files(self):
        import tempfile
        import zipfile
        import scripts.build_release_bundle as brb

        with tempfile.TemporaryDirectory() as tmp:
            out_zip = Path(tmp) / "azu-workflows-local-tools-U0.0.1.zip"
            bundled = brb.build_local_tools_bundle(Path(__file__).resolve().parent.parent, out_zip, version_tag="U0.0.1")
            self.assertTrue(out_zip.is_file())
            self.assertIn("tools/project_hub.py", bundled)
            self.assertIn("tools/init_workflow.py", bundled)
            self.assertIn("scripts/discord_release.py", bundled)
            self.assertIn("azu_hub.bat", bundled)
            self.assertIn("tools/repo_guard.py", bundled)
            self.assertIn("tools/repo_guard.html", bundled)
            self.assertIn("tools/shared_lib.py", bundled)
            self.assertIn("tools/shared_lib.html", bundled)
            self.assertIn("tools/atomic_io.py", bundled)
            self.assertIn("tools/json_utils.py", bundled)
            self.assertIn("tools/build_cache.py", bundled)
            self.assertIn("tools/markdown.js", bundled)
            # Maintainer-only and personal files must be excluded
            for forbidden in (
                "scripts/build_release_bundle.py",
                "scripts/verify_distributions.py",
                "scripts/log_release.py",
                "scripts/sync_version_from_logs.py",
                "tools/INTEGRATION_GUIDE.md",
                "tools/i18n_studio.py",
                "tools/tool_scaffolder.py",
                "tools/ui_kit.html",
                "tool_scaffolder.sh",
                "tools/SELF_HOSTING_GUIDE.md",
                "tools/.azu_versions.json",
                "tools/.managed_repos.json",
                "tool_scaffolder.bat",
            ):
                self.assertNotIn(forbidden, bundled)
            self.assertFalse(any(p.startswith("tests/") or p.startswith("logs/") for p in bundled))
            self.assertFalse(any(p.startswith("examples/azustock.github.io/") for p in bundled))
            # Bundled hub_config.json should filter out excluded cards and renumber sequentially
            with zipfile.ZipFile(out_zip, "r") as zf:
                hc_mode = (zf.getinfo("tools/hub_config.json").external_attr >> 16) & 0o777
                vj_mode = (zf.getinfo("version.json").external_attr >> 16) & 0o777
                self.assertEqual(hc_mode, 0o644)
                self.assertEqual(vj_mode, 0o644)
                hc = json.loads(zf.read("tools/hub_config.json").decode("utf-8"))
            tools_cfg = hc.get("tools", [])
            ids = {t.get("id") for t in tools_cfg}
            self.assertNotIn("tool-scaffolder", ids)
            self.assertNotIn("i18n-studio", ids)
            self.assertIn("wizard", ids)
            self.assertIn("shared-library", ids)
            self.assertEqual([t.get("num") for t in tools_cfg], [str(i) for i in range(1, len(tools_cfg) + 1)])
            task_ids = {t.get("id") for t in hc.get("tasks", [])}
            self.assertNotIn("unittest", task_ids)
            self.assertNotIn("log_check", task_ids)
            guide_files = {g.get("file") for g in hc.get("guides", [])}
            self.assertNotIn("tools/I18N_GUIDE.md", guide_files)
            self.assertNotIn("tools/INTEGRATION_GUIDE.md", guide_files)
            self.assertNotIn("tools/SELF_HOSTING_GUIDE.md", guide_files)
            # Local clutter patterns should be excluded while env templates remain allowed
            self.assertTrue(brb._should_exclude(Path("tools/.env")))
            self.assertTrue(brb._should_exclude(Path("tools/.env.local")))
            self.assertFalse(brb._should_exclude(Path("tools/.env.example")))
            self.assertFalse(brb._should_exclude(Path("tools/.env.dist")))
            self.assertFalse(brb._should_exclude(Path("tools/.env.schema")))
            self.assertTrue(brb._should_exclude(Path("tools/.DS_Store")))
            self.assertTrue(brb._should_exclude(Path("tools/Thumbs.db")))
            # Root-prefixed bundle wraps every entry inside top-level directory
            prefixed_zip = Path(tmp) / "prefixed.zip"
            brb.build_local_tools_bundle(Path(__file__).resolve().parent.parent, prefixed_zip, root_prefix="azu-workflows-local-tools-U0.0.1", version_tag="U0.0.1")
            with zipfile.ZipFile(prefixed_zip, "r") as pzf:
                names = pzf.namelist()
                self.assertTrue(all(n.startswith("azu-workflows-local-tools-U0.0.1/") for n in names))
                vdata = json.loads(pzf.read("azu-workflows-local-tools-U0.0.1/version.json").decode("utf-8"))
                self.assertEqual(vdata["version"], "U0.0.1")
            # Extracted bundle must import core launchers without maintainer modules
            extract_dir = Path(tmp) / "extracted"
            with zipfile.ZipFile(out_zip, "r") as zf:
                zf.extractall(extract_dir)
            proc = subprocess.run(
                [sys.executable, "-B", "-c", "import sys; sys.path.insert(0, '.'); import tools.init_workflow, tools.project_hub, tools.hub_server; assert tools.init_workflow.i18n_studio is None and tools.init_workflow.tool_scaffolder is None"],
                cwd=extract_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
            guide_files = {g.get("file") for g in hc.get("guides", [])}
            self.assertNotIn("tools/I18N_GUIDE.md", guide_files)
            self.assertIn("tools/GUIDE.md", guide_files)
            self.assertIn("tools/repo_guard.py", bundled)




    def test_self_hosted_release_workflow_preserves_local_uses_and_assets(self):
        from tools.workflow_generator import generate_workflows
        res = generate_workflows({
            "workflows": ["log_release", "discord"],
            "self_hosted": True,
            "logs_dir": "logs",
            "tag_prefix": "U",
            "site_url": "https://github.com/AZUSTOCK/azu-workflows",
            "author_mode": "owner",
        })
        self.assertIn(".github/workflows/release.yml", res["files"])
        self.assertNotIn(".github/workflows/discord-release.yml", res["files"])
        yml = res["files"][".github/workflows/release.yml"]
        self.assertIn("uses: ./.github/workflows/reusable-log-release.yml", yml)
        self.assertIn("uses: ./.github/workflows/reusable-discord-release.yml", yml)
        self.assertIn("release-assets:", yml)
        self.assertIn("build_release_bundle.py", yml)
        self.assertIn('site_url: "https://github.com/AZUSTOCK/azu-workflows"', yml)
        self.assertIn("verify:", yml)
        self.assertIn("uses: ./.github/workflows/ci.yml", yml)
        self.assertIn(".github/workflows/release-from-logs.yml", res.get("obsolete_files", []))
        self.assertIn(".github/workflows/discord-release.yml", res.get("obsolete_files", []))

    def test_self_hosted_custom_params_auto_detect_and_obsolete_cleanup(self):
        import tempfile
        from tools import hub_server, init_workflow
        from tools.workflow_generator import generate_workflows

        # Custom params on self_hosted workflow
        res = generate_workflows({
            "workflows": ["log_release", "discord"],
            "self_hosted": True,
            "logs_dir": "changelog",
            "tag_prefix": "V",
            "default_branch": "release",
            "draft": True,
            "prerelease": True,
            "title_format": "summary",
            "require_ci": False,
            "extra_with_yaml": "custom_flag: true",
            "site_url": "https://example.com",
            "author_mode": "actor",
        })
        yml = res["files"][".github/workflows/release.yml"]
        self.assertIn("branches: [release]", yml)
        self.assertIn('logs_dir: "changelog"', yml)
        self.assertIn('tag_prefix: "V"', yml)
        self.assertIn('title_format: "summary"', yml)
        self.assertIn("custom_flag: true", yml)
        self.assertIn("github.event_name != 'workflow_dispatch' || inputs.draft", yml)
        self.assertIn("github.event_name != 'workflow_dispatch' || inputs.prerelease", yml)
        self.assertNotIn("&& inputs.draft || true", yml)
        self.assertNotIn("\n  verify:\n", yml)

        # Auto-detection, roundtrip parse, and obsolete duplicate cleanup
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "azu-workflows"
            wf = repo / ".github" / "workflows"
            wf.mkdir(parents=True)
            (wf / "reusable-log-release.yml").write_text("name: Reusable\n", encoding="utf-8")
            (wf / "release.yml").write_text(yml, encoding="utf-8")
            (wf / "release-from-logs.yml").write_text("name: Legacy\n", encoding="utf-8")
            (wf / "discord-release.yml").write_text("name: Legacy Discord\n", encoding="utf-8")

            parsed = init_workflow.parse_existing_workflows(str(repo))
            self.assertTrue(parsed["options"].get("self_hosted"))
            self.assertEqual(parsed["options"].get("default_branch"), "release")
            self.assertEqual(parsed["options"].get("title_format"), "summary")
            self.assertTrue(parsed["options"].get("draft"))
            self.assertTrue(parsed["options"].get("prerelease"))
            self.assertEqual(
                sorted(parsed["obsolete_files"]),
                [".github/workflows/discord-release.yml", ".github/workflows/release-from-logs.yml"],
            )

            expected = init_workflow._expected_files_for_repo(str(repo), {
                "workflows": ["log_release", "discord"],
                "logs_dir": "logs",
                "tag_prefix": "U",
            })
            self.assertIn(".github/workflows/release.yml", expected)
            self.assertNotIn(".github/workflows/release-from-logs.yml", expected)
            self.assertNotIn(".github/workflows/discord-release.yml", expected)

            # Runtime hub_config filtering removes missing cards and renumbers
            tdir = repo / "tools"
            tdir.mkdir()
            (tdir / "a.py").write_text("", encoding="utf-8")
            (tdir / "a.html").write_text("", encoding="utf-8")
            (repo / "LICENSE").write_text("MIT", encoding="utf-8")
            hc_path = tdir / "hub_config.json"
            hc_path.write_text(json.dumps({
                "tools": [
                    {"id": "missing", "num": "1", "paths": ["tools/gone.py", "tools/gone.html"]},
                    {"id": "present", "num": "2", "paths": ["tools/a.py", "tools/a.html"]},
                ],
                "tasks": [
                    {"id": "unittest", "num": "3", "cmd": ["-m", "tests.run_tests"]},
                ],
                "guides": [
                    {"file": "tools/MISSING.md"},
                    {"file": "LICENSE"},
                ],
            }), encoding="utf-8")
            loaded = hub_server.load_hub_config(hc_path)
            self.assertEqual([t["id"] for t in loaded["tools"]], ["present"])
            self.assertEqual([t["num"] for t in loaded["tools"]], ["1"])
            self.assertEqual(loaded["tasks"], [])
            self.assertEqual([g["file"] for g in loaded["guides"]], ["LICENSE"])
        self.assertNotIn("changelog_url:", yml)


    def test_python_ci_workflow_generation_gates_and_roundtrip(self):
        import tempfile
        from tools import init_workflow
        from tools.workflow_generator import generate_workflows

        gen = generate_workflows({
            "workflows": ["python_ci", "pages", "log_release"],
            "owner_repo": "MYORG/azu-workflows",
            "ref": "U0.0.1",
            "default_branch": "develop",
            "title_format": "summary",
            "ci_python_version": "3.11",
            "ci_requirements_file": "requirements-dev.txt",
            "install_editable": True,
            "compile_paths": "src tests",
            "ci_test_command": "pytest -q",
            "check_text_encoding": False,
            "strict_text_warnings": True,
            "forbid_ori": True,
            "forbid_patterns": "*_raw.*, *.psd",
            "deploy_branch": "main",
            "publish_dir": "dist",
        })
        ci_yml = gen["files"][".github/workflows/ci.yml"]
        self.assertIn("uses: MYORG/azu-workflows/.github/workflows/reusable-python-ci.yml@U0.0.1", ci_yml)
        self.assertIn("branches: [develop]", ci_yml)
        self.assertIn('forbid_patterns: "*_raw.*, *.psd"', ci_yml)
        self.assertIn("install_editable: true", ci_yml)
        self.assertIn("check_text_encoding: false", ci_yml)
        pages_yml = gen["files"][".github/workflows/deploy.yml"]
        self.assertIn('forbid_patterns: "*_raw.*, *.psd"', pages_yml)
        log_yml = gen["files"][".github/workflows/release-from-logs.yml"]
        self.assertIn('title_format: "summary"', log_yml)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for rel, body in gen["files"].items():
                fp = root / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(body, encoding="utf-8")
            parsed = init_workflow.parse_existing_workflows(str(root))
            opts = parsed["options"]
            self.assertIn("python_ci", opts["workflows"])
            self.assertEqual(opts.get("owner_repo"), "MYORG/azu-workflows")
            self.assertEqual(opts.get("ref"), "U0.0.1")
            self.assertEqual(opts.get("forbid_patterns"), "*_raw.*, *.psd")
            self.assertIs(opts.get("check_text_encoding"), False)
            self.assertTrue(opts.get("forbid_ori"))
            self.assertTrue(opts.get("install_editable"))
            self.assertEqual(opts.get("ci_python_version"), "3.11")
            self.assertEqual(opts.get("title_format"), "summary")

        # Invalid owner_repo is rejected by validate_options
        errs = init_workflow.validate_options({"workflows": ["python_ci"], "owner_repo": "not-a-slug"})
        self.assertTrue(errs)


    def test_project_hub_mounts_five_utility_tools_and_api_routes(self):
        import json as _json
        import tempfile
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.request import Request, urlopen
        from tools import project_hub

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td).resolve()
            (proj / "README.md").write_text("# Demo\n", encoding="utf-8")
            (proj / "secret.env").write_text("ok=1\n", encoding="utf-8")
            (proj / ".env").write_text("TOKEN=1\n", encoding="utf-8")
            srv = ThreadingHTTPServer(("127.0.0.1", 0), project_hub.create_project_hub_handler(proj))
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/hub/status") as resp:
                    st = _json.loads(resp.read().decode("utf-8"))
                tool_ids = {t["id"] for t in st["tools"]}
                for expected_id in (
                    "azu_exif_inspector",
                    "azu_text_inspector",
                    "azu_repo_guard",
                    "azu_image_tool",
                    "azu_webp_converter",
                ):
                    self.assertIn(expected_id, tool_ids)

                for route in ("/exif-inspector", "/text-inspector", "/repo-guard", "/image-tool", "/webp-converter"):
                    with urlopen(f"http://127.0.0.1:{port}{route}") as resp:
                        self.assertEqual(resp.status, 200)
                        body = resp.read().decode("utf-8")
                        self.assertIn("AZU_WF_SVGS", body)

                for dr in (
                    "/api/exif/default-root",
                    "/api/text-inspector/default-root",
                    "/api/repo-guard/default-root",
                    "/api/webp/default-root",
                ):
                    with urlopen(f"http://127.0.0.1:{port}{dr}") as resp:
                        payload = _json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(payload["ok"])
                    self.assertEqual(Path(payload["target_dir"]).resolve(), proj)

                # POST /api/repo-guard/scan defaults target_dir to locked project
                req = Request(
                    f"http://127.0.0.1:{port}/api/repo-guard/scan",
                    data=b'{"mode":"fs"}',
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as resp:
                    rg = _json.loads(resp.read().decode("utf-8"))
                self.assertTrue(rg["ok"])
                self.assertTrue(any(f["code"] == "FORBIDDEN_ENV" for f in rg["findings"]))

                # POST /api/hub/delete-backups should not crash with NameError
                req_bk = Request(
                    f"http://127.0.0.1:{port}/api/hub/delete-backups",
                    data=b'{"rel_paths":[],"use_trash":false}',
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req_bk) as resp:
                    bk = _json.loads(resp.read().decode("utf-8"))
                self.assertTrue(bk["ok"])
                self.assertEqual(bk["count"], 0)

                # Versions endpoint includes mounted utility tools from WF_ROOT
                with urlopen(f"http://127.0.0.1:{port}/api/hub/versions") as resp:
                    vers = _json.loads(resp.read().decode("utf-8"))
                self.assertIn("tool:azu_repo_guard", vers["targets"])
            finally:
                srv.shutdown()
                srv.server_close()

    def test_hub_update_checker_and_package_validator(self):
        import json as _json
        from urllib.error import HTTPError, URLError
        from tools import hub_server

        # _validate_package_names regression test (previously infinite recursion)
        self.assertEqual(hub_server._validate_package_names(["Pillow", "pillow", "PyYAML"]), ["Pillow", "PyYAML"])
        with self.assertRaises(ValueError):
            hub_server._validate_package_names([])
        with self.assertRaises(ValueError):
            hub_server._validate_package_names(["bad;rm -rf /"])

        # Version comparator cases
        self.assertEqual(hub_server.compare_release_versions("U0.0.1", "U0.0.2"), "update_available")
        self.assertEqual(hub_server.compare_release_versions("U0.0.1", "U0.0.1.1"), "update_available")
        self.assertEqual(hub_server.compare_release_versions("U0.0.1", "U0.0.1"), "up_to_date")
        self.assertEqual(hub_server.compare_release_versions("U0.0.1-dev", "U0.0.1"), "dev")
        self.assertEqual(hub_server.compare_release_versions("U0.0.2", "U0.0.1"), "ahead")
        self.assertEqual(hub_server.compare_release_versions("v1.0.0-rc.1", "v1.0.0"), "update_available")

        class _FakeResp:
            def __init__(self, payload: dict):
                self._raw = _json.dumps(payload).encode("utf-8")
            def read(self):
                return self._raw
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        hub_server._UPDATE_CHECK_CACHE.clear()
        sample = {
            "tag_name": "U0.0.2",
            "name": "U0.0.2",
            "published_at": "2026-12-06T00:00:00Z",
            "html_url": "https://github.com/AZUSTOCK/azu-workflows/releases/tag/U0.0.2",
            "assets": [{
                "name": "azu-workflows-local-tools-U0.0.2.zip",
                "size": 12345,
                "browser_download_url": "https://github.com/AZUSTOCK/azu-workflows/releases/download/U0.0.2/azu-workflows-local-tools-U0.0.2.zip",
            }],
            "body": "Release notes",
        }
        with mock.patch("urllib.request.urlopen", return_value=_FakeResp(sample)):
            r1 = hub_server.check_github_latest_release("AZUSTOCK/azu-workflows", "U0.0.1", force=True)
            self.assertTrue(r1["ok"])
            self.assertTrue(r1["update_available"])
            self.assertEqual(r1["latest_tag"], "U0.0.2")
            self.assertEqual(len(r1["assets"]), 1)
            r_cached = hub_server.check_github_latest_release("AZUSTOCK/azu-workflows", "U0.0.1", force=False)
            self.assertTrue(r_cached["cached"])

        with mock.patch("urllib.request.urlopen", side_effect=HTTPError("https://api.github.com", 404, "Not Found", {}, None)):
            r404 = hub_server.check_github_latest_release("AZUSTOCK/azu-workflows", "U0.0.1", force=True)
            self.assertTrue(r404["ok"])
            self.assertEqual(r404["status"], "no_release")

        with mock.patch("urllib.request.urlopen", side_effect=URLError("offline")):
            roff = hub_server.check_github_latest_release("AZUSTOCK/azu-workflows", "U0.0.1", force=True)
            self.assertFalse(roff["ok"])
            self.assertEqual(roff["status"], "error")

        # Verify hub.html DOM hooks for P2-3 & P2-4
        hub_html = _read_html_bundle((ROOT / "tools" / "hub.html"))
        self.assertIn("getVisibleHubTabs", hub_html)
        self.assertIn('id="hub-check-update-btn"', hub_html)
        self.assertIn('id="ver-modal-check-update"', hub_html)
        self.assertNotIn("<svg", hub_html.lower())

    def test_shell_launchers_optional_reqs_and_bilingual_guides(self):
        import tempfile
        import zipfile
        import scripts.build_release_bundle as brb

        for sh_name in ("azu_hub.sh", "init_workflow.sh", "embed_studio.sh", "azu_version_log.sh"):
            p = ROOT / sh_name
            self.assertTrue(p.is_file(), f"Missing {sh_name}")
            raw = p.read_bytes()
            self.assertNotIn(b"\r\n", raw, f"{sh_name} must use LF line endings")
            self.assertTrue(raw.startswith(b"#!/usr/bin/env sh\n"))

        req = (ROOT / "requirements-optional.txt").read_text(encoding="utf-8")
        self.assertIn("Pillow", req)
        self.assertNotIn("azucout>=0.1.0", req)

        guide_en = (ROOT / "tools" / "GUIDE.md").read_text(encoding="utf-8")
        guide_zh = (ROOT / "tools" / "GUIDE.zh-Hant.md").read_text(encoding="utf-8")
        for kw in ("Image Crop & Resize Tool", "WebP Batch Converter", "Repository Guard", ".repo_guard.json", "azu_hub.sh", "requirements-optional.txt"):
            self.assertIn(kw, guide_en)
        for kw in ("圖片裁切與尺寸工具", "WebP 批次轉檔工具", "Repository Guard", ".repo_guard.json", "azu_hub.sh", "requirements-optional.txt"):
            self.assertIn(kw, guide_zh)

        with tempfile.TemporaryDirectory() as tmp:
            out_zip = Path(tmp) / "bundle.zip"
            bundled = brb.build_local_tools_bundle(ROOT, out_zip, version_tag="U0.0.1")
            self.assertIn("requirements-optional.txt", bundled)
            with zipfile.ZipFile(out_zip, "r") as zf:
                for sh_name in ("azu_hub.sh", "init_workflow.sh", "embed_studio.sh", "azu_version_log.sh"):
                    self.assertIn(sh_name, bundled)
                    mode = (zf.getinfo(sh_name).external_attr >> 16) & 0o777
                    self.assertEqual(mode & 0o111, 0o111, f"{sh_name} must be executable inside ZIP")

    def test_make_tool_handler_browse_folder_and_base_css_flag(self):
        import json as _json
        import tempfile
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.request import Request, urlopen
        from tools import tool_runtime

        with tempfile.TemporaryDirectory() as td:
            html_p = Path(td) / "sample.html"
            html_p.write_text("<!doctype html><html><head></head><body>ok</body></html>", encoding="utf-8")
            h_cls = tool_runtime.make_tool_handler(
                html_p,
                root_dir=ROOT,
                title="Custom Title",
                include_base_css=False,
            )
            srv = ThreadingHTTPServer(("127.0.0.1", 0), h_cls)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                with urlopen(f"http://127.0.0.1:{port}/") as resp:
                    body = resp.read().decode("utf-8")
                self.assertNotIn('data-azu-wf-shared="css"', body)
                captured = {}
                def _fake_pick(init_dir, title=""):
                    captured["title"] = title
                    return {"ok": True, "path": str(init_dir)}
                with mock.patch.object(tool_runtime, "pick_folder_dialog", side_effect=_fake_pick):
                    req = Request(
                        f"http://127.0.0.1:{port}/api/browse-folder",
                        data=b"{}",
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req) as resp:
                        res = _json.loads(resp.read().decode("utf-8"))
                self.assertTrue(res["ok"])
                self.assertEqual(captured["title"], "Custom Title - Select folder")
            finally:
                srv.shutdown()
                srv.server_close()

    def test_audit_regressions_py_launcher_regex_scaffolder_route_and_check_repo_update(self):
        import re as _re
        from tools import hub_server

        import ast as _ast
        hs_tree = _ast.parse((ROOT / "tools" / "hub_server.py").read_text(encoding="utf-8"))
        py_pats = [
            n.value for n in _ast.walk(hs_tree)
            if isinstance(n, _ast.Constant) and isinstance(n.value, str) and "python" in n.value and ".exe" in n.value and "[A-Za-z]:" in n.value
        ]
        self.assertEqual(len(py_pats), 1)
        sample = " -V:3.12 *        C:" + chr(92) + "Users" + chr(92) + "dev" + chr(92) + "Python312" + chr(92) + "python.exe"
        m = _re.search(py_pats[0], sample, _re.I)
        self.assertIsNotNone(m)
        self.assertTrue(m.group(1).endswith("Python312" + chr(92) + "python.exe"))

        from tools import tool_runtime
        ts_html = tool_runtime.read_html_bundle(ROOT / "tools" / "tool_scaffolder.html")
        self.assertNotIn("/api/browse-dir", ts_html)
        self.assertIn("/api/browse-folder", ts_html)

        with mock.patch.object(hub_server, "check_github_latest_release", return_value={"ok": True, "status": "up_to_date"}) as mk:
            out = hub_server.check_repo_update(ROOT, force=True)
        self.assertTrue(out["ok"])
        mk.assert_called_once()
        self.assertTrue(mk.call_args.kwargs.get("force"))

    def test_cli_launchers_accept_both_no_open_and_no_browser(self):
        from tools import embed_studio, init_workflow
        from scripts.version_log_studio import studio_server

        for rel in (
            ROOT / "tools" / "init_workflow.py",
            ROOT / "tools" / "embed_studio.py",
            ROOT / "scripts" / "version_log_studio" / "studio_server.py",
        ):
            txt = rel.read_text(encoding="utf-8")
            self.assertIn("--no-open", txt, f"{rel.name} must accept --no-open")
            self.assertIn("--no-browser", txt, f"{rel.name} must accept --no-browser")

        with mock.patch.object(init_workflow, "run_web_wizard") as mk_iw:
            with mock.patch.object(sys, "argv", ["init_workflow.py", "--no-open", "--port", "8799"]):
                init_workflow.main()
        mk_iw.assert_called_once()
        self.assertFalse(mk_iw.call_args.kwargs.get("open_browser", True))
        self.assertTrue(callable(embed_studio.main) and callable(studio_server.main))

    def test_project_hub_guide_favicon_stop_wf_hub_and_shared_dispatch(self):
        import json as _json
        import tempfile
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.request import urlopen
        from tools import hub_server, project_hub

        targets = hub_server.build_hub_version_targets(
            {"tools": [{"id": "t1", "paths": ["a.py"]}], "guides": [{"file": "GUIDE.md"}]},
            ["hub.html"],
        )
        self.assertEqual(targets, {"hub": ["hub.html"], "tool:t1": ["a.py"], "guide:GUIDE.md": ["GUIDE.md"]})

        # Verify _stop_workflows_hub terminates active mock child and clears global slot
        fake_proc = mock.Mock()
        fake_proc.poll.return_value = None
        project_hub._WF_HUB_PROC["proc"] = fake_proc
        project_hub._WF_HUB_PROC["url"] = "http://127.0.0.1:8788/"
        project_hub._stop_workflows_hub()
        fake_proc.terminate.assert_called_once()
        self.assertIsNone(project_hub._WF_HUB_PROC["proc"])
        self.assertEqual(project_hub._WF_HUB_PROC["url"], "")

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td).resolve()
            srv = ThreadingHTTPServer(("127.0.0.1", 0), project_hub.create_project_hub_handler(proj))
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/guide?lang=en") as resp:
                    self.assertEqual(resp.status, 200)
                    g_en = _json.loads(resp.read().decode("utf-8"))
                self.assertTrue(g_en["ok"])
                self.assertIn("GUIDE.md", g_en["path"])
                with urlopen(f"http://127.0.0.1:{port}/api/guide?lang=zh-Hant") as resp:
                    g_zh = _json.loads(resp.read().decode("utf-8"))
                self.assertTrue(g_zh["ok"])
                self.assertIn("GUIDE.zh-Hant.md", g_zh["path"])
                with urlopen(f"http://127.0.0.1:{port}/favicon.ico") as resp:
                    self.assertIn(resp.status, (200, 204))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_python39_annotations_and_subprocess_utf8_encoding(self):
        import ast as _ast

        for p in sorted(ROOT.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            tree = _ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
            has_fut = any(
                isinstance(n, _ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names)
                for n in tree.body
            )
            if not has_fut:
                for n in _ast.walk(tree):
                    if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                        anns = [n.returns] + [a.annotation for a in (*n.args.posonlyargs, *n.args.args, *n.args.kwonlyargs)]
                        for ann in anns:
                            if ann is not None:
                                has_pipe = any(isinstance(sub, _ast.BinOp) and isinstance(sub.op, _ast.BitOr) for sub in _ast.walk(ann))
                                self.assertFalse(has_pipe, f"{p.relative_to(ROOT)}:{n.lineno} uses PEP 604 union without future annotations")
            if p.relative_to(ROOT).parts[0] != "tests":
                for n in _ast.walk(tree):
                    if isinstance(n, _ast.Call) and isinstance(n.func, _ast.Attribute) and n.func.attr in ("run", "Popen"):
                        kws = {k.arg for k in n.keywords}
                        is_text = any(k.arg == "text" and isinstance(k.value, _ast.Constant) and k.value.value is True for k in n.keywords)
                        if is_text:
                            self.assertIn("encoding", kws, f"{p.relative_to(ROOT)}:{n.lineno} subprocess.{n.func.attr}(text=True) missing encoding=")

    def test_query_string_routing_and_standalone_studio_routes(self):
        import json as _json
        import tempfile
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.request import Request, urlopen
        from scripts.version_log_studio import studio_server
        from scripts.version_log_studio.version_engine import VersionLogEngine
        from tools import embed_studio, init_workflow, tool_runtime

        # embed_studio accepts query string on /, /api/versions, /api/backups
        es_srv = ThreadingHTTPServer(("127.0.0.1", 0), embed_studio.make_handler())
        threading.Thread(target=es_srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        try:
            ep = es_srv.server_address[1]
            for qp in ("/?t=1", "/api/versions?t=1", "/api/backups?t=1", "/api/config?t=1"):
                with urlopen(f"http://127.0.0.1:{ep}{qp}") as r:
                    self.assertEqual(r.status, 200)
        finally:
            es_srv.shutdown()
            es_srv.server_close()

        # init_workflow accepts query string on /api/versions, /api/backups, /api/config
        iw_srv = ThreadingHTTPServer(("127.0.0.1", 0), init_workflow.make_handler(tool_runtime.make_auto_close_state()))
        threading.Thread(target=iw_srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        try:
            ip = iw_srv.server_address[1]
            for qp in ("/api/versions?t=1", "/api/backups?t=1", "/api/config?t=1"):
                with urlopen(f"http://127.0.0.1:{ip}{qp}") as r:
                    self.assertEqual(r.status, 200)
        finally:
            iw_srv.shutdown()
            iw_srv.server_close()

        # studio_server standalone serves /api/guide, /api/versions, /api/registry, POST /api/browse-folder
        with tempfile.TemporaryDirectory() as td:
            eng = VersionLogEngine(Path(td))
            st_srv = ThreadingHTTPServer(("127.0.0.1", 0), studio_server.create_handler(eng, "test-tok"))
            threading.Thread(target=st_srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                sp = st_srv.server_address[1]
                for qp in ("/api/guide?lang=en", "/api/versions", "/api/registry"):
                    with urlopen(f"http://127.0.0.1:{sp}{qp}") as r:
                        self.assertEqual(r.status, 200)
                        data = _json.loads(r.read().decode("utf-8"))
                        self.assertTrue(isinstance(data, dict))
                with mock.patch.object(studio_server.tool_runtime, "pick_folder_dialog", return_value={"ok": True, "path": td}):
                    req = Request(
                        f"http://127.0.0.1:{sp}/api/browse-folder",
                        data=b"{}",
                        headers={"Content-Type": "application/json", "X-Studio-Token": "test-tok"},
                        method="POST",
                    )
                    with urlopen(req) as r:
                        bd = _json.loads(r.read().decode("utf-8"))
                self.assertTrue(bd["ok"])
                self.assertEqual(bd["path"], td)
            finally:
                st_srv.shutdown()
                st_srv.server_close()

    def test_ui_polish_grouping_collapsibles_sorting_and_labels(self):
        hc = json.loads((ROOT / "tools" / "hub_config.json").read_text(encoding="utf-8"))
        ids = [t["id"] for t in hc["tools"]]
        self.assertEqual(ids[:3], ["wizard", "embed-studio", "version-log"])
        self.assertEqual(ids[3:6], ["git-workbench", "repo-guard", "text-inspector"])
        self.assertEqual(ids[6:9], ["exif-inspector", "webp-converter", "image-tool"])
        self.assertEqual([t["num"] for t in hc["tools"]], [str(i) for i in range(1, len(ids) + 1)])

        hub_html = _read_html_bundle((ROOT / "tools" / "hub.html"))
        self.assertIn('id="tool-cat-bar"', hub_html)
        self.assertIn('id="qs-prev"', hub_html)
        self.assertIn('id="qs-next"', hub_html)

        studio_html = _read_html_bundle((ROOT / "scripts" / "version_log_studio" / "studio.html"))
        self.assertIn("切換資料夾…", studio_html)
        self.assertIn("在總管開啟", studio_html)
        self.assertIn('id="studio-more-btn"', studio_html)
        self.assertIn("@media (max-width: 860px)", studio_html)

        for rel in ("exif_inspector.html", "text_inspector.html", "webp_converter.html", "repo_guard.html"):
            from tools import tool_runtime
            h = tool_runtime.read_html_bundle(ROOT / "tools" / rel)
            self.assertIn('id="repoSelect"', h, f"{rel} missing repoSelect")
            self.assertIn("data-sort-key=", h, f"{rel} missing sortable headers")
            self.assertIn("azuBindTableSort", h, f"{rel} missing azuBindTableSort")
            self.assertNotIn("<svg", h.lower(), f"{rel} must not have inline SVG")
        self.assertIn('id="pilWarn"', (ROOT / "tools" / "exif_inspector.html").read_text(encoding="utf-8"))
        self.assertIn('id="webpOptsDetails"', (ROOT / "tools" / "webp_converter.html").read_text(encoding="utf-8"))
        self.assertIn('id="scanOptsDetails"', (ROOT / "tools" / "repo_guard.html").read_text(encoding="utf-8"))
        self.assertIn('id="rgExportBtn"', (ROOT / "tools" / "repo_guard.html").read_text(encoding="utf-8"))

        iw_html = _read_html_bundle((ROOT / "tools" / "init_workflow.html"))
        for eid in ("toggleTrackedBtn", "wizExpandAllBtn", "wizCollapseAllBtn"):
            self.assertIn(f'id="{eid}"', iw_html)

        es_html = _read_html_bundle((ROOT / "tools" / "embed_studio.html"))
        for key in ("tab_tags", "tab_layout", "tab_play", "btn_load_local", "sum_raw_json"):
            self.assertIn(f'data-i18n="embed.dict.{key}"', es_html)

    def test_r15_audit_fixes_routes_helpers_and_dedup(self):
        import http.server
        import threading
        import urllib.request
        from tools import tool_runtime

        # 1. Standalone make_tool_handler serves /api/registry, /api/guide, and /favicon.ico
        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            hp = troot / "dummy.html"
            hp.write_text("<html><body>ok</body></html>", encoding="utf-8")
            gp = troot / "GUIDE.md"
            gp.write_text("# Demo Guide", encoding="utf-8")
            handler_cls = tool_runtime.make_tool_handler(hp, root_dir=troot, guide_path=gp, title="Demo")
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
            th.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/registry", timeout=5) as r:
                    reg = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(reg["ok"])
                    self.assertEqual(len(reg["repos"]), 1)
                    self.assertEqual(reg["repos"][0]["repo_name"], troot.name)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/guide", timeout=5) as r:
                    gd = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(gd["ok"])
                    self.assertIn("Demo Guide", gd["content"])
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/favicon.ico", timeout=5) as r:
                    self.assertIn(r.status, (200, 204))
            finally:
                srv.shutdown()
                srv.server_close()

        # 2. markdown.js / diff_ui.js delegate to azuEsc
        md_js = (ROOT / "tools" / "markdown.js").read_text(encoding="utf-8")
        self.assertIn("global.azuEsc", md_js)
        self.assertNotIn("azuEscapeHtml", md_js)
        self.assertIn("&#39;", md_js)
        du_js = (ROOT / "tools" / "diff_ui.js").read_text(encoding="utf-8")
        self.assertIn("window.azuEsc", du_js)
        self.assertIn("&#39;", du_js)

        # 3. Dead #toast containers removed & studio/hub reuse shared_ui primitives
        for rel in (
            "scripts/version_log_studio/studio.html",
            "tools/embed_studio.html",
            "tools/i18n_studio.html",
            "tools/init_workflow.html",
        ):
            self.assertNotIn('id="toast"', (ROOT / rel).read_text(encoding="utf-8"), f"{rel} still has dead #toast")

        studio_html = _read_html_bundle((ROOT / "scripts/version_log_studio/studio.html"))
        self.assertIn("azuBindDropdownMenu", studio_html)
        self.assertNotIn("st-more-menu", studio_html)

        hub_html = _read_html_bundle((ROOT / "tools/hub.html"))
        self.assertNotIn('id="hub-toast"', hub_html)
        self.assertIn("getVisibleToolList", hub_html)
        self.assertIn("!Array.isArray(_sc)", hub_html)

        hc = json.loads((ROOT / "tools/hub_config.json").read_text(encoding="utf-8"))
        for t in hc["tools"]:
            self.assertIn(t.get("category"), {"release", "guard", "media", "dev"})

        # 4. All 4 scanners reuse azuBindBrowseFolder; empty chkAll reset & WebP ratio null handling
        for rel in ("exif_inspector.html", "text_inspector.html", "webp_converter.html", "repo_guard.html"):
            from tools import tool_runtime
            self.assertIn("azuBindBrowseFolder", tool_runtime.read_html_bundle(ROOT / "tools" / rel), rel)
        self.assertNotIn(") : -1;", tool_runtime.read_html_bundle(ROOT / "tools/webp_converter.html"))
        self.assertEqual(
            tool_runtime.read_html_bundle(ROOT / "tools/text_inspector.html").count("getElementById('chkAll').checked = false;"),
            2,
        )

        # 5. init_workflow.html removed unused state_outdated & MutationObserver, added all missing keys
        iw_html = _read_html_bundle((ROOT / "tools/init_workflow.html"))
        self.assertNotIn("state_outdated", iw_html)
        self.assertNotIn("MutationObserver", iw_html)
        _loc_packs = {lg: json.loads((ROOT / "tools" / "locales" / f"{lg}.json").read_text(encoding="utf-8")) for lg in ("zh-Hant", "en", "ja")}
        for k in ("wf_python_ci", "lbl_default_branch", "lbl_title_format", "lbl_require_ci", "grp_python_ci", "grp_gates", "lbl_forbid_patterns", "lbl_owner_repo"):
            for lg, lp in _loc_packs.items():
                self.assertIn(k, lp.get("init", {}).get("dict", {}), f"Missing init.dict.{k} in {lg}")


    def test_r16_performance_optimizations_and_equivalence(self):
        import shutil
        from unittest import mock
        from tools import hub_server, repo_guard, tool_runtime

        # 1. resolve_repo_versions batches git calls (<= 8 subprocesses for 17 hub targets)
        if shutil.which("git"):
            with tempfile.TemporaryDirectory() as td:
                gr = Path(td) / "repo"
                gr.mkdir()
                (gr / "tools").mkdir()
                (gr / "logs" / "U0.0" / "U0.0.1").mkdir(parents=True)
                (gr / "logs" / "U0.0" / "U0.0.1" / "update.md").write_text("# U0.0.1\n", encoding="utf-8")
                cfg = json.loads((ROOT / "tools" / "hub_config.json").read_text(encoding="utf-8"))
                targets = hub_server.build_hub_version_targets(cfg, ["tools/hub_config.json"])
                for paths in targets.values():
                    for rel in paths:
                        fp = gr / rel
                        if fp.suffix:
                            fp.parent.mkdir(parents=True, exist_ok=True)
                            fp.write_text("ok\n", encoding="utf-8")
                        else:
                            fp.mkdir(parents=True, exist_ok=True)
                            (fp / "mod.py").write_text("x = 1\n", encoding="utf-8")
                for cmd in (
                    ["git", "init", "-q"],
                    ["git", "config", "user.email", "t@example.com"],
                    ["git", "config", "user.name", "Test"],
                    ["git", "add", "."],
                    ["git", "commit", "-q", "-m", "init"],
                    ["git", "tag", "U0.0.1"],
                ):
                    subprocess.run(cmd, cwd=gr, check=True, capture_output=True)

                git_calls = []
                real_run = subprocess.run

                def spy(cmd, *a, **kw):
                    if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
                        git_calls.append(cmd)
                    return real_run(cmd, *a, **kw)

                with mock.patch.object(subprocess, "run", side_effect=spy):
                    res = tool_runtime.resolve_repo_versions(gr, targets)
                self.assertEqual(res["base_version"], "U0.0.1")
                self.assertLessEqual(len(git_calls), 8, f"Too many git calls: {len(git_calls)}")
                for info in res["targets"].values():
                    self.assertEqual(info["status"], "released")

                # Modify one file + commit: only matching targets become -dev
                (gr / "tools" / "repo_guard.py").write_text("ok = 2\n", encoding="utf-8")
                subprocess.run(["git", "add", "."], cwd=gr, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-q", "-m", "bump"], cwd=gr, check=True, capture_output=True)
                res2 = tool_runtime.resolve_repo_versions(gr, targets)
                self.assertEqual(res2["targets"]["tool:repo-guard"]["status"], "dev")
                self.assertEqual(res2["targets"]["tool:repo-guard"]["version"], "U0.0.1-dev")
                self.assertEqual(res2["targets"]["tool:text-inspector"]["status"], "released")
                self.assertEqual(res2["targets"]["tool:text-inspector"]["version"], "U0.0.1")

                # Add upcoming U0.0.2 log: modified target takes upcoming version (pending_release), untouched stays U0.0.1
                (gr / "logs" / "U0.0" / "U0.0.2").mkdir(parents=True)
                (gr / "logs" / "U0.0" / "U0.0.2" / "detail.json").write_text(
                    json.dumps({"version": "0.0.2", "date": "2026-12-21", "status": "UPDATE"}), encoding="utf-8"
                )
                (gr / "logs" / "U0.0" / "U0.0.2" / "update.md").write_text("# U0.0.2\n", encoding="utf-8")
                res3 = tool_runtime.resolve_repo_versions(gr, targets)
                self.assertEqual(res3["base_version"], "U0.0.2")
                self.assertEqual(res3["targets"]["tool:repo-guard"]["status"], "pending_release")
                self.assertEqual(res3["targets"]["tool:repo-guard"]["version"], "U0.0.2")
                self.assertEqual(res3["targets"]["tool:text-inspector"]["status"], "released")
                self.assertEqual(res3["targets"]["tool:text-inspector"]["version"], "U0.0.1")

        # 2. repo_guard per-rule literal pre-filter matches all 7 secret classes + skips oversized without read_bytes
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td) / "secrets.txt"
            samples = [
                "gh" + "p_" + "A" * 36,
                "https://discord.com/api/" + "webhooks/" + "1" * 18 + "/" + "B" * 32,
                "AK" + "IA" + "0123456789ABCDEF",
                "pypi-" + "AgEIcHlwaS5vcmc" + "C" * 42,
                "xo" + "xb-" + "1234567890-abcdefghij",
                "-----BEGIN RSA " + "PRIVATE KEY-----",
                "AI" + "za" + "D" * 35,
                ("gh" + "p_" + "Z" * 36) + " # repo-guard: ignore",
            ]
            tp.write_text("\n".join(samples) + "\n", encoding="utf-8")
            hits = repo_guard._scan_text_secrets(tp)
            self.assertEqual({rid for rid, _ in hits}, {rid for rid, _ in repo_guard.SECRET_RULES})
            self.assertEqual(len(hits), 7)

            big = Path(td) / "big.bin"
            big.write_bytes(b"small")
            with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("must not read oversized")):
                self.assertEqual(
                    repo_guard._scan_text_secrets(big, file_size=repo_guard.MAX_SECRET_SCAN_BYTES + 1),
                    [],
                )

        # 3. inject_shared_ui caches snippet & omits diff_ui.js when unused
        plain = b"<html><head></head><body>hi</body></html>"
        out_default = tool_runtime.inject_shared_ui(plain, ROOT)
        self.assertIn(b"AzuDiffUI", out_default)
        out_plain = tool_runtime.inject_shared_ui(plain, ROOT, include_diff_ui=None)
        self.assertNotIn(b"AzuDiffUI", out_plain)
        with_diff = b"<html><head></head><body><script>AzuSaveGuard</script></body></html>"
        out_diff = tool_runtime.inject_shared_ui(with_diff, ROOT, include_diff_ui=None)
        self.assertIn(b"AzuDiffUI", out_diff)
        self.assertGreater(len(out_diff) - len(out_plain), 30000)

        # 4. Frontend debounce & hub fast-path
        su = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("global.azuDebounce =", su)
        self.assertIn("_lastHlVal", su)
        self.assertIn("_syncCardSelectedClasses", _read_html_bundle((ROOT / "tools" / "hub.html")))
        for rel in ("exif_inspector.html", "text_inspector.html", "webp_converter.html", "repo_guard.html"):
            from tools import tool_runtime
            self.assertIn("azuDebounce", tool_runtime.read_html_bundle(ROOT / "tools" / rel), rel)


    def test_phase1_release_bundle_gitattributes_sha256_and_tag_override(self):
        import hashlib
        import http.server
        import threading
        import urllib.request
        import zipfile
        import scripts.build_release_bundle as brb
        from tools import init_workflow, release_bundle, tool_runtime
        from tools.workflow_generator import generate_workflows

        # 1. .gitattributes export-ignore merge, dedupe, idempotency, and removal
        existing_ga = "*.bat text eol=crlf\n*.sh text eol=lf\n/logs/ export-ignore\n/custom/ export-ignore\n"
        merged = release_bundle.merge_gitattributes_export_ignore(existing_ga, ["/.github/", "/logs/", "/tests/"])
        self.assertIn("*.bat text eol=crlf", merged)
        self.assertIn("/custom/ export-ignore", merged)
        self.assertEqual(merged.count("/logs/ export-ignore"), 1)
        self.assertIn(release_bundle.EXPORT_IGNORE_BEGIN, merged)
        parsed_ga = release_bundle.parse_gitattributes_export_ignore(merged)
        self.assertTrue(parsed_ga["managed"])
        self.assertEqual(parsed_ga["entries"], ["/.github/", "/logs/", "/tests/"])
        self.assertIn("/custom/", parsed_ga["all_entries"])
        # Re-merging same entries is strictly idempotent
        self.assertEqual(
            release_bundle.merge_gitattributes_export_ignore(merged, ["/.github/", "/logs/", "/tests/"]),
            merged,
        )
        # Empty entries removes only the managed block
        cleared = release_bundle.merge_gitattributes_export_ignore(merged, [])
        self.assertNotIn(release_bundle.EXPORT_IGNORE_BEGIN, cleared)
        self.assertIn("*.bat text eol=crlf", cleared)
        self.assertIn("/custom/ export-ignore", cleared)

        # 2. Generic release bundle build + SHA256SUMS.txt + CLI --config & preview
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "demo-app"
            (repo / "src").mkdir(parents=True)
            (repo / "tests").mkdir()
            (repo / ".github" / "workflows").mkdir(parents=True)
            (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
            (repo / "run.sh").write_bytes(b"#!/usr/bin/env sh\necho hi\n")
            (repo / "src" / "main.py").write_text("print('ok')\n", encoding="utf-8")
            (repo / "src" / "secret.pyc").write_bytes(b"pyc")
            (repo / "tests" / "test_a.py").write_text("pass\n", encoding="utf-8")
            (repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")
            (repo / ".gitattributes").write_text(existing_ga, encoding="utf-8")

            cfg = {
                "zip_name": "{repo}-dist-{tag}.zip",
                "include_paths": ["README.md", "run.sh", "src/"],
                "exclude_globs": ["*.pyc"],
                "wrap_root_dir": True,
                "version_json": True,
                "sha256": True,
            }
            (repo / ".release_bundle.json").write_text(
                release_bundle.render_bundle_config_json(cfg), encoding="utf-8"
            )
            out_dir = Path(td) / "dist"
            manifest = Path(td) / "assets.list"
            rc = brb.main([
                "--repo-root", str(repo),
                "--config", ".release_bundle.json",
                "--tag", "v1.2.3",
                "--out-dir", str(out_dir),
                "--list-assets-out", str(manifest),
            ])
            self.assertEqual(rc, 0)
            zip_path = out_dir / "demo-app-dist-v1.2.3.zip"
            sha_path = out_dir / "SHA256SUMS.txt"
            self.assertTrue(zip_path.is_file())
            self.assertTrue(sha_path.is_file())
            expected_hex = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            self.assertEqual(sha_path.read_text(encoding="utf-8").strip(), f"{expected_hex}  {zip_path.name}")
            listed = manifest.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(listed), 2)
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("demo-app-dist-v1.2.3/README.md", names)
                self.assertIn("demo-app-dist-v1.2.3/src/main.py", names)
                self.assertIn("demo-app-dist-v1.2.3/version.json", names)
                self.assertNotIn("demo-app-dist-v1.2.3/src/secret.pyc", names)
                self.assertNotIn("demo-app-dist-v1.2.3/tests/test_a.py", names)
                sh_mode = (zf.getinfo("demo-app-dist-v1.2.3/run.sh").external_attr >> 16) & 0o777
                self.assertEqual(sh_mode & 0o111, 0o111)

            # Preview counts & HTTP POST /api/release-bundle-preview
            pv = release_bundle.preview_release_export(repo, export_ignore="/.github/\n/tests/", bundle_config=cfg)
            self.assertGreaterEqual(pv["gitattributes"]["excluded_count"], 2)
            self.assertEqual(pv["bundle"]["included_count"], 3)

            srv = http.server.ThreadingHTTPServer(
                ("127.0.0.1", 0), init_workflow.make_handler(tool_runtime.make_auto_close_state())
            )
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                body = json.dumps({
                    "target_dir": str(repo),
                    "options": {
                        "gitattributes_export_ignore": "/.github/\n/tests/",
                        "manage_release_bundle": True,
                        "bundle_zip_name": "{repo}-dist-{tag}.zip",
                        "bundle_include_paths": "README.md\nrun.sh\nsrc/",
                        "bundle_exclude_globs": "*.pyc",
                    },
                }).encode("utf-8")
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/release-bundle-preview",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    hpv = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(hpv["ok"])
                self.assertEqual(hpv["bundle"]["included_count"], 3)
                self.assertEqual(hpv["existing_export_ignore"], ["/logs/", "/custom/"])
            finally:
                srv.shutdown()
                srv.server_close()

            # 3. Workflow generator + parse_existing_workflows roundtrip
            self.assertEqual(init_workflow.validate_options({"workflows": [], "manage_gitattributes": True}), [])
            gen = generate_workflows({
                "workflows": ["log_release"],
                "logs_dir": "logs",
                "tag_prefix": "v",
                "generate_release_notes": True,
                "generate_sha256": True,
                "allow_tag_override": True,
                "asset_files": "dist/*.whl",
                "manage_gitattributes": True,
                "gitattributes_export_ignore": "/.github/\n/tests/",
                "manage_release_bundle": True,
                "bundle_zip_name": "{repo}-{tag}.zip",
                "bundle_include_paths": "README.md\nsrc/",
                "bundle_exclude_globs": "*.pyc",
                "bundle_wrap_root_dir": False,
                "bundle_version_json": True,
                "_target_dir": str(repo),
            })
            wf_yml = gen["files"][".github/workflows/release-from-logs.yml"]
            self.assertIn("generate_release_notes: true", wf_yml)
            self.assertIn("generate_sha256: true", wf_yml)
            self.assertIn('bundle_config: ".release_bundle.json"', wf_yml)
            self.assertIn('asset_files: "dist/*.whl"', wf_yml)
            self.assertIn("tag_override:", wf_yml)
            self.assertIn("reupload_assets:", wf_yml)
            self.assertIn("*.bat text eol=crlf", gen["files"][".gitattributes"])
            self.assertIn("/.github/ export-ignore", gen["files"][".gitattributes"])
            (repo / ".github" / "workflows" / "release.yml").write_text(wf_yml, encoding="utf-8")
            (repo / ".gitattributes").write_text(gen["files"][".gitattributes"], encoding="utf-8")
            (repo / ".release_bundle.json").write_text(gen["files"][".release_bundle.json"], encoding="utf-8")

            parsed = init_workflow.parse_existing_workflows(str(repo))
            po = parsed["options"]
            self.assertTrue(po.get("generate_release_notes"))
            self.assertTrue(po.get("generate_sha256"))
            self.assertTrue(po.get("allow_tag_override"))
            self.assertEqual(po.get("asset_files"), "dist/*.whl")
            self.assertTrue(po.get("manage_gitattributes"))
            self.assertIn("/.github/", po.get("gitattributes_export_ignore", ""))
            self.assertTrue(po.get("manage_release_bundle"))
            self.assertFalse(po.get("bundle_wrap_root_dir"))
            self.assertTrue(po.get("bundle_version_json"))

        # 4. log_release.py --tag-override resolves specific older log and handles unknown tag
        with tempfile.TemporaryDirectory() as td:
            ldir = Path(td) / "logs"
            for ver, summary in (("1.0.0", "first release"), ("1.1.0", "second release")):
                vdir = ldir / f"v{ver[:3]}" / f"v{ver}"
                vdir.mkdir(parents=True)
                (vdir / "detail.json").write_text(
                    json.dumps({"version": ver, "date": "2026-12-01", "status": "FEATURE", "description": summary}),
                    encoding="utf-8",
                )
                (vdir / "update.md").write_text(f"## add\n1. {summary}\n", encoding="utf-8")
            body_out = Path(td) / "notes.md"
            p1 = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "log_release.py"), "--logs-dir", str(ldir), "--tag-prefix", "v", "--tag-override", "v1.0.0", "--body-out", str(body_out)],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            o1 = json.loads(p1.stdout)
            self.assertEqual(o1["tag"], "v1.0.0")
            self.assertEqual(o1["found_log"], "true")
            self.assertIn("first release", body_out.read_text(encoding="utf-8"))

            p2 = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "log_release.py"), "--logs-dir", str(ldir), "--tag-prefix", "v", "--tag-override", "v9.9.9", "--body-out", str(body_out)],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            o2 = json.loads(p2.stdout)
            self.assertEqual(o2["tag"], "v9.9.9")
            self.assertEqual(o2["found_log"], "false")

        # 5. Self-hosted release.yml byte-for-byte roundtrip + Wizard HTML trilingual keys
        parsed_self = init_workflow.parse_existing_workflows(str(ROOT))
        gen_self = generate_workflows(parsed_self["options"])
        self.assertEqual(
            gen_self["files"][".github/workflows/release.yml"],
            (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"),
        )
        reusable_txt = (ROOT / ".github" / "workflows" / "reusable-log-release.yml").read_text(encoding="utf-8")
        self.assertIn("generate_changelog: true", gen_self["files"][".github/workflows/release.yml"])
        self.assertIn("[skip ci]", reusable_txt)
        self.assertIn("git -C project add CHANGELOG.md", reusable_txt)
        for inp in ("tag_override:", "generate_release_notes:", "generate_changelog:", "bundle_config:", "asset_files:", "generate_sha256:", "reupload_assets:"):
            self.assertIn(inp, reusable_txt)
        iw_html = _read_html_bundle((ROOT / "tools" / "init_workflow.html"))
        _loc_packs = {lg: json.loads((ROOT / "tools" / "locales" / f"{lg}.json").read_text(encoding="utf-8")) for lg in ("zh-Hant", "en", "ja")}
        for key in ("grp_release_bundle", "lbl_gen_release_notes", "lbl_gen_changelog", "lbl_gen_sha256", "lbl_allow_tag_override", "lbl_manage_gitattributes", "lbl_manage_bundle", "btn_preview_bundle"):
            for lg, lp in _loc_packs.items():
                self.assertIn(key, lp.get("init", {}).get("dict", {}), f"Missing init.dict.{key} in {lg}")
        # Auto-import detection: unmanaged .gitattributes + scripts/build_release_bundle.py AST hint
        self.assertGreaterEqual(len(parsed_self.get("detected_export_ignore") or []), 25)
        self.assertFalse(parsed_self.get("gitattributes_managed"))
        self.assertFalse(parsed_self["options"].get("manage_gitattributes", False))
        det_b = parsed_self.get("detected_bundle") or {}
        self.assertEqual(det_b.get("source"), "scripts/build_release_bundle.py")
        self.assertEqual(det_b.get("zip_name"), "azu-workflows-local-tools-{tag}.zip")
        self.assertIn("tools/ui_kit.html", det_b.get("exclude_globs") or [])
        self.assertIn("applyDetectedReleaseConfig", iw_html)
        self.assertIn('id="relBundleHintPill"', iw_html)
        # Built-in local-tools CLI --sha256 smoke check
        with tempfile.TemporaryDirectory() as td:
            out_zip = Path(td) / "azu-local-U0.0.2.zip"
            rc2 = brb.main(["--repo-root", str(ROOT), "--tag", "U0.0.2", "--out", str(out_zip), "--sha256"])
            self.assertEqual(rc2, 0)
            self.assertTrue((Path(td) / "SHA256SUMS.txt").is_file())

    def test_phase2_3_4_pages_ci_pypi_and_discord_enhancements(self):
        import scripts.discord_notify_event as dne
        import scripts.discord_release as dr
        import scripts.site_health_check as shc
        from tools import init_workflow
        from tools.workflow_generator import generate_workflows

        # Phase 2: site_health_check publish_dir counting, required files & summary formatting
        with tempfile.TemporaryDirectory() as td:
            pub = Path(td) / "public"
            pub.mkdir()
            (pub / "index.html").write_text("<h1>Hi</h1>", encoding="utf-8")
            (pub / "CNAME").write_text("azustock.com\n", encoding="utf-8")
            h_ok = shc.check_publish_dir(pub, ["index.html", "CNAME"])
            self.assertTrue(h_ok["exists"])
            self.assertEqual(h_ok["file_count"], 2)
            self.assertEqual(h_ok["missing_required"], [])
            self.assertTrue(h_ok["standard"]["CNAME"])
            self.assertFalse(h_ok["standard"]["404.html"])
            md = shc.format_summary_md(h_ok, dry_run=True, should_deploy=False)
            self.assertIn("Dry-run", md)
            self.assertIn("`CNAME`: OK", md)
            self.assertEqual(shc.main(["--publish-dir", str(pub), "--site-health", "--required-files", "index.html,robots.txt"]), 1)
            self.assertEqual(shc.main(["--publish-dir", str(pub), "--site-health", "--required-files", "index.html,CNAME"]), 0)

        # Phase 4: discord_release prerelease routing, thread query, forum thread_name, flags 4096, assets field
        rel_pre = {
            "tag_name": "v2.0.0-rc.1",
            "name": "[PATCH] small fix",
            "body": "## fix\n1. quick tweak",
            "prerelease": True,
            "html_url": "https://github.com/AZUSTOCK/demo/releases/tag/v2.0.0-rc.1",
            "assets": [
                {"name": "demo-v2.0.0-rc.1.zip", "size": 512000, "browser_download_url": "https://example.com/demo.zip"},
                {"name": "SHA256SUMS.txt", "size": 96, "browser_download_url": "https://example.com/SHA256SUMS.txt"},
            ],
        }
        wh_url, used_pre = dr.resolve_webhook_url(rel_pre, "https://discord.com/api/webhooks/1/a", "https://discord.com/api/webhooks/2/b")
        self.assertTrue(used_pre)
        self.assertTrue(wh_url.endswith("/2/b"))
        wh_fallback, used_pre2 = dr.resolve_webhook_url(rel_pre, "https://discord.com/api/webhooks/1/a", "")
        self.assertFalse(used_pre2)
        self.assertTrue(wh_fallback.endswith("/1/a"))
        self.assertIn("thread_id=987654321012345678", dr.append_thread_query(wh_url + "?wait=true", "987654321012345678"))

        pl_forum = dr.build_payload(
            rel_pre, "AZUSTOCK/demo",
            include_assets=True, thread_name="Release v2.0.0-rc.1", silent_tags="PATCH, HOTFIX",
        )
        self.assertEqual(pl_forum.get("thread_name"), "Release v2.0.0-rc.1")
        self.assertEqual(pl_forum.get("flags"), 4096)
        asset_fields = [f for f in pl_forum["embeds"][0].get("fields", []) if f["name"] == "Assets"]
        self.assertEqual(len(asset_fields), 1)
        self.assertIn("demo-v2.0.0-rc.1.zip", asset_fields[0]["value"])
        self.assertIn("SHA256SUMS.txt", asset_fields[0]["value"])

        # thread_id suppresses thread_name (Discord rejects both)
        pl_tid = dr.build_payload(rel_pre, "AZUSTOCK/demo", thread_id="123456789012345678", thread_name="Ignored", suppress_notifications=True)
        self.assertNotIn("thread_name", pl_tid)
        self.assertEqual(pl_tid.get("flags"), 4096)

        # discord_notify_event payloads
        fp = dne.build_failure_payload(repo="AZUSTOCK/demo", workflow="Python CI", branch="main", sha="abcdef123456", actor="dev", run_url="https://github.com/AZUSTOCK/demo/actions/runs/1")
        self.assertEqual(fp["embeds"][0]["color"], dne.COLOR_FAILURE)
        self.assertIn("Python CI", fp["embeds"][0]["description"])
        pp = dne.build_pages_success_payload(repo="AZUSTOCK/site", page_url="https://azustock.com/", branch="main", sha="1234567890", file_count="42", total_size="3.10 MiB", silent=True)
        self.assertEqual(pp["embeds"][0]["color"], dne.COLOR_PAGES_OK)
        self.assertEqual(pp["flags"], 4096)
        self.assertIn("https://azustock.com/", pp["embeds"][0]["description"])

        # thread_id validation guard
        self.assertTrue(init_workflow.validate_options({"workflows": ["discord"], "discord_thread_id": "bad"}))
        self.assertEqual(init_workflow.validate_options({"workflows": ["discord"], "discord_thread_id": "123456789012345678"}), [])

        # Full workflow generation + parse_existing_workflows roundtrip for Phases 2, 3, and 4
        gen = generate_workflows({
            "workflows": ["pages", "python_ci", "pypi", "discord"],
            "package_name": "azucout",
            "pypi_smoke_import": True,
            "enable_testpypi": True,
            "pages_dry_run": True,
            "check_exif": True,
            "strict_exif": True,
            "check_webp": True,
            "webp_warn_kb": "300",
            "strict_webp": True,
            "site_health_check": True,
            "required_site_files": "CNAME, 404.html",
            "notify_pages_deploy": True,
            "pages_alert_webhook": True,
            "ci_python_versions": "3.9, 3.11, 3.12",
            "ci_os_list": "ubuntu-latest, windows-latest",
            "ci_timeout_minutes": "20",
            "ci_paths_ignore": "**.md, docs/**",
            "ci_run_ruff": True,
            "ci_run_pip_audit": True,
            "ci_alert_webhook": True,
            "use_prerelease_webhook": True,
            "discord_thread_id": "123456789012345678",
            "discord_silent_tags": "PATCH, HOTFIX",
            "discord_suppress_notifications": True,
            "discord_include_assets": True,
        })
        self.assertIn("publish-testpypi:", gen["files"][".github/workflows/release.yml"])
        self.assertIn("smoke_import: true", gen["files"][".github/workflows/release.yml"])
        self.assertIn("paths-ignore:", gen["files"][".github/workflows/ci.yml"])
        self.assertIn("timeout_minutes: 20", gen["files"][".github/workflows/ci.yml"])
        self.assertIn("run_ruff: true", gen["files"][".github/workflows/ci.yml"])
        self.assertIn("run_pip_audit: true", gen["files"][".github/workflows/ci.yml"])
        self.assertIn("ALERT_DISCORD_WEBHOOK", gen["files"][".github/workflows/ci.yml"])
        self.assertIn("site_health_check: true", gen["files"][".github/workflows/deploy.yml"])
        self.assertIn("webp_warn_kb: 300", gen["files"][".github/workflows/deploy.yml"])
        self.assertIn("notify_pages_deploy: true", gen["files"][".github/workflows/deploy.yml"])
        self.assertIn("PRERELEASE_DISCORD_WEBHOOK", gen["files"][".github/workflows/discord-release.yml"])
        self.assertIn("include_assets: true", gen["files"][".github/workflows/discord-release.yml"])

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "full"
            wf = repo / ".github" / "workflows"
            wf.mkdir(parents=True)
            for rel, content in gen["files"].items():
                dest = repo / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
            po = init_workflow.parse_existing_workflows(str(repo))["options"]
            self.assertTrue(po.get("pypi_smoke_import"))
            self.assertTrue(po.get("enable_testpypi"))
            self.assertTrue(po.get("pages_dry_run"))
            self.assertTrue(po.get("check_exif"))
            self.assertTrue(po.get("strict_exif"))
            self.assertTrue(po.get("check_webp"))
            self.assertEqual(po.get("webp_warn_kb"), "300")
            self.assertTrue(po.get("strict_webp"))
            self.assertTrue(po.get("site_health_check"))
            self.assertEqual(po.get("required_site_files"), "CNAME, 404.html")
            self.assertTrue(po.get("notify_pages_deploy"))
            self.assertTrue(po.get("pages_alert_webhook"))
            self.assertEqual(po.get("ci_python_versions"), "3.9, 3.11, 3.12")
            self.assertEqual(po.get("ci_os_list"), "ubuntu-latest, windows-latest")
            self.assertEqual(po.get("ci_timeout_minutes"), "20")
            self.assertEqual(po.get("ci_paths_ignore"), "**.md, docs/**")
            self.assertTrue(po.get("ci_run_ruff"))
            self.assertTrue(po.get("ci_run_pip_audit"))
            self.assertTrue(po.get("ci_alert_webhook"))
            self.assertTrue(po.get("use_prerelease_webhook"))
            self.assertEqual(po.get("discord_thread_id"), "123456789012345678")
            self.assertEqual(po.get("discord_silent_tags"), "PATCH, HOTFIX")
            self.assertTrue(po.get("discord_suppress_notifications"))
            self.assertTrue(po.get("discord_include_assets"))

    def test_audit3_b1_b8_r1_r5_d1_d4_regressions(self):
        import ast as _ast
        import re as _re
        try:
            import yaml
        except ImportError:
            yaml = None
        import scripts.build_release_bundle as brb
        import scripts.discord_notify_event as dne
        import scripts.discord_release as dr
        import scripts.site_health_check as shc
        from tools import build_cache, init_workflow, release_bundle, tool_runtime
        from tools.workflow_generator import generate_workflows

        # B1: No secrets.* in any job-level or step-level if: across all workflows + valid YAML
        for yml_p in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            txt = yml_p.read_text(encoding="utf-8")
            self.assertIsNone(_re.search(r"(?m)^\s+if:.*secrets\.", txt), f"{yml_p.name} uses secrets.* in if:")
            if yaml is not None:
                parsed = yaml.safe_load(txt)
                self.assertIsInstance(parsed, dict, yml_p.name)
                for jid, jdef in (parsed.get("jobs") or {}).items():
                    if not isinstance(jdef, dict):
                        continue
                    if "if" in jdef:
                        self.assertNotIn("secrets.", str(jdef["if"]), f"{yml_p.name}:{jid} uses secrets.* in job if:")
                    for sidx, step in enumerate(jdef.get("steps") or []):
                        if isinstance(step, dict) and "if" in step:
                            self.assertNotIn("secrets.", str(step["if"]), f"{yml_p.name}:{jid}:step[{sidx}] uses secrets.* in step if:")

        # B2: Self-hosted release.yml defines inputs.reupload_assets when referenced
        sh_gen = generate_workflows({
            "workflows": ["log_release"],
            "self_hosted": True,
            "allow_tag_override": True,
            "asset_files": "dist/*.zip",
        })
        sh_yml = sh_gen["files"][".github/workflows/release.yml"]
        self.assertIn("reupload_assets:", sh_yml)
        self.assertIn("      reupload_assets:\n        description:", sh_yml)
        if yaml is not None:
            sh_parsed = yaml.safe_load(sh_yml)
            sh_on = sh_parsed.get("on") or sh_parsed.get(True)
            self.assertIn("reupload_assets", sh_on["workflow_dispatch"]["inputs"])

        # B3: site_health_check distinguishes copyright-only EXIF from sensitive/GPS metadata
        safe_ids = frozenset((40093, 40092, 315, 33432))
        png_safe = frozenset(("author", "artist", "creator", "copyright", "rights"))
        item_copy = {
            "rel_path": "art.webp",
            "has_gps": False,
            "has_metadata": True,
            "has_copyright": True,
            "exif_entries": [{"tag_id": 315, "name": "Artist", "value": "AZU"}, {"tag_id": 33432, "name": "Copyright", "value": "AZU"}],
            "tags": {"Artist": "AZU", "Copyright": "AZU"},
            "text_fields": [],
            "chunks": ["EXIF"],
        }
        item_cam = {
            "rel_path": "photo.jpg",
            "has_gps": False,
            "has_metadata": True,
            "has_copyright": False,
            "exif_entries": [{"tag_id": 271, "name": "Make", "value": "Canon"}],
            "tags": {"Make": "Canon"},
            "text_fields": [],
            "chunks": ["APP1"],
        }
        item_gps = {**item_copy, "rel_path": "gps.jpg", "has_gps": True}
        self.assertEqual(shc._classify_exif_item(item_copy, copyright_tag_ids=safe_ids, png_safe_keys=png_safe), "copyright_only")
        self.assertEqual(shc._classify_exif_item(item_cam, copyright_tag_ids=safe_ids, png_safe_keys=png_safe), "sensitive")
        self.assertEqual(shc._classify_exif_item(item_gps, copyright_tag_ids=safe_ids, png_safe_keys=png_safe), "sensitive")
        fake_scan = {"total": 1, "with_metadata": 1, "with_gps": 0, "items": [item_copy]}
        with mock.patch("tools.exif_inspector.scan_directory", return_value=fake_scan):
            self.assertEqual(shc.main(["--check-exif", "--strict-exif"]), 0)
            self.assertEqual(shc.main(["--check-exif", "--strict-exif", "--include-copyright"]), 1)

        # B4 & B5: Windows compileall separator + log-release glob normalization/collision/traversal guard
        rpc = (ROOT / ".github" / "workflows" / "reusable-python-ci.yml").read_text(encoding="utf-8")
        m_rx = _re.search(r"compileall -q -x '([^']+)'", rpc)
        self.assertIsNotNone(m_rx)
        self.assertIsNotNone(_re.search(m_rx.group(1), "proj/.git/config"))
        self.assertIsNotNone(_re.search(m_rx.group(1), "proj" + chr(92) + ".git" + chr(92) + "config"))
        rlr = (ROOT / ".github" / "workflows" / "reusable-log-release.yml").read_text(encoding="utf-8")
        self.assertIn('raw_pat.lstrip("/")', rlr)
        self.assertIn("bundle_config escapes repository root", rlr)
        self.assertIn('"__".join(rel.parts)', rlr)

        # B6: required_site_files auto-enables site_health_check & unified Python release supports allow_tag_override
        pg_gen = generate_workflows({"workflows": ["pages"], "required_site_files": "CNAME", "pages_alert_webhook": True})
        self.assertIn("site_health_check: true", pg_gen["files"][".github/workflows/deploy.yml"])
        self.assertIn("alert_on_failure: true", pg_gen["files"][".github/workflows/deploy.yml"])
        uni_gen = generate_workflows({"workflows": ["pypi", "log_release"], "package_name": "demo", "allow_tag_override": True})
        uni_yml = uni_gen["files"][".github/workflows/release.yml"]
        self.assertIn("      tag:\n        description:", uni_yml)
        if yaml is not None:
            uni_parsed = yaml.safe_load(uni_yml)
            uni_on = uni_parsed.get("on") or uni_parsed.get(True)
            self.assertIn("tag", uni_on["workflow_dispatch"]["inputs"])
        self.assertIn("tag_override:", uni_gen["files"][".github/workflows/release.yml"])

        # B7: --config + --sha256-out works without --sha256 and leaves no stray SHA256SUMS.txt
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            (repo / ".release_bundle.json").write_text(json.dumps({"zip_name": "app-{tag}.zip", "sha256": False}), encoding="utf-8")
            out_dir = Path(td) / "dist"
            custom_sha = Path(td) / "custom.sha256"
            rc = brb.main(["--repo-root", str(repo), "--config", ".release_bundle.json", "--tag", "v1", "--out-dir", str(out_dir), "--sha256-out", str(custom_sha)])
            self.assertEqual(rc, 0)
            self.assertTrue(custom_sha.is_file())
            self.assertFalse((out_dir / "SHA256SUMS.txt").exists())

        # B8: numeric option validation for timeout_minutes and webp_warn_kb
        self.assertTrue(init_workflow.validate_options({"workflows": ["python_ci"], "ci_timeout_minutes": "0"}))
        self.assertTrue(init_workflow.validate_options({"workflows": ["python_ci"], "ci_timeout_minutes": "999"}))
        self.assertTrue(init_workflow.validate_options({"workflows": ["python_ci"], "ci_timeout_minutes": "abc"}))
        self.assertEqual(init_workflow.validate_options({"workflows": ["python_ci"], "ci_timeout_minutes": "15"}), [])
        self.assertTrue(init_workflow.validate_options({"workflows": ["pages"], "check_webp": True, "webp_warn_kb": "0"}))
        self.assertEqual(init_workflow.validate_options({"workflows": ["pages"], "check_webp": True, "webp_warn_kb": "250"}), [])

        # R1, R3, R4, R5, D1, D3: shared helpers & zero bare except Exception: pass/continue
        self.assertIs(release_bundle.sha256_file, build_cache.sha256_file)
        self.assertIs(dne.append_thread_query, dr.append_thread_query)
        self.assertFalse(hasattr(release_bundle, "DEFAULT_EXPORT_IGNORE_PRESETS"))
        self.assertEqual(tool_runtime.format_bytes(1536, iec=True, decimals=2), "1.50 KiB")
        self.assertEqual(tool_runtime.format_bytes(1536, iec=False, decimals=1), "1.5 KB")
        iw_html = _read_html_bundle((ROOT / "tools" / "init_workflow.html"))
        self.assertIn("const _WIZ_FIELDS =", iw_html)
        self.assertIn("function applyOptionsToDom(", iw_html)
        self.assertIn("data.total_scanned", iw_html)
        self.assertIn("el.defaultValue", iw_html)
        for pyf in sorted(ROOT.rglob("*.py")):
            if "__pycache__" in pyf.parts or pyf.relative_to(ROOT).parts[0] == "tests":
                continue
            tree = _ast.parse(pyf.read_text(encoding="utf-8"), filename=str(pyf))
            for node in _ast.walk(tree):
                if isinstance(node, _ast.ExceptHandler):
                    if node.type is None or (isinstance(node.type, _ast.Name) and node.type.id == "Exception"):
                        if len(node.body) == 1 and isinstance(node.body[0], (_ast.Pass, _ast.Continue)):
                            self.fail(f"Broad silent except in {pyf.relative_to(ROOT)}:{node.lineno}")

    def test_ux_wiring_layout_w1_w5_u1_u3_and_guides(self):
        import http.server
        import threading
        import urllib.request
        import scripts.site_health_check as shc
        from tools import init_workflow, tool_runtime

        # W5: site_health_check excludes non-hidden publish_dir from EXIF/WebP scans
        fake_exif = {
            "total": 2, "with_metadata": 2, "with_gps": 1,
            "items": [
                {"rel_path": "assets/hero.jpg", "has_gps": False, "has_metadata": True, "has_copyright": True, "exif_entries": [{"tag_id": 315, "name": "Artist", "value": "A"}], "tags": {"Artist": "A"}, "text_fields": [], "chunks": ["EXIF"]},
                {"rel_path": "public/assets/hero.jpg", "has_gps": True, "has_metadata": True, "has_copyright": False, "exif_entries": [], "tags": {}, "text_fields": [], "chunks": ["EXIF"]},
            ],
        }
        with mock.patch("tools.exif_inspector.scan_directory", return_value=fake_exif):
            ex_res = shc.run_exif_gate(ROOT, exclude_prefix="public")
        self.assertEqual(ex_res["total"], 1)
        self.assertEqual(ex_res["with_gps"], 0)
        self.assertEqual(ex_res["copyright_only_count"], 1)

        fake_webp = {
            "items": [
                {"rel_path": "img/a.png", "size": 600 * 1024, "status": "pending"},
                {"rel_path": "dist/img/a.png", "size": 600 * 1024, "status": "pending"},
            ],
            "summary": {"total": 2, "pending": 2},
        }
        with mock.patch("tools.webp_converter.scan_images", return_value=fake_webp):
            wb_res = shc.run_webp_gate(ROOT, warn_kb=500, exclude_prefix="dist")
        self.assertEqual(wb_res["total"], 1)
        self.assertEqual(wb_res["large_count"], 1)

        # W3: upsert_registry_entry does not persist unmanaged auto-imported gitattributes/bundle snapshots
        with tempfile.TemporaryDirectory() as td:
            reg_p = Path(td) / ".managed_repos.json"
            proj = Path(td) / "demo"
            proj.mkdir()
            with mock.patch.object(init_workflow, "REGISTRY_PATH", reg_p):
                entries = init_workflow.upsert_registry_entry(str(proj), {
                    "workflows": ["log_release"],
                    "manage_gitattributes": False,
                    "gitattributes_export_ignore": "/tests/\n/logs/",
                    "manage_release_bundle": False,
                    "bundle_include_paths": "README.md\nsrc/",
                    "bundle_exclude_globs": "*.pyc",
                }, [".github/workflows/release.yml"])
            saved = entries[0]["options"]
            self.assertNotIn("gitattributes_export_ignore", saved)
            self.assertNotIn("bundle_include_paths", saved)
            self.assertNotIn("bundle_exclude_globs", saved)

        # W1 + U3: HTTP /api/release-bundle-preview returns unmanaged builtin bundle preview & /api/embed-preview returns delivery meta + sample assets
        srv = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), init_workflow.make_handler(tool_runtime.make_auto_close_state())
        )
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        try:
            req_pv = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/release-bundle-preview",
                data=json.dumps({"target_dir": str(ROOT), "options": {"manage_release_bundle": False}}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_pv, timeout=8) as r:
                pv = json.loads(r.read().decode("utf-8"))
            self.assertTrue(pv["ok"])
            self.assertIn("bundle", pv)
            self.assertFalse(pv["bundle"]["managed"])
            self.assertEqual(pv["bundle"]["source"], "scripts/build_release_bundle.py")
            self.assertGreater(pv["bundle"]["included_count"], 20)

            req_ep = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/embed-preview",
                data=json.dumps({
                    "options": {
                        "prerelease": True,
                        "use_prerelease_webhook": True,
                        "discord_suppress_notifications": True,
                        "discord_thread_name": "Release Thread",
                        "discord_include_assets": True,
                        "generate_sha256": True,
                    },
                    "repo_name": "demo",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_ep, timeout=8) as r:
                ep = json.loads(r.read().decode("utf-8"))
            self.assertTrue(ep["ok"])
            dm = ep["meta"]["delivery"]
            self.assertTrue(dm["silent"])
            self.assertTrue(dm["prerelease_channel"])
            self.assertEqual(dm["thread_name"], "Release Thread")
            self.assertTrue(any(f["name"] == "Assets" and "SHA256SUMS.txt" in f["value"] for f in ep["payload"]["embeds"][0].get("fields", [])))
        finally:
            srv.shutdown()
            srv.server_close()

        # L1, L2, W1, W2, W4, U1, U2, U3 HTML contracts
        iw = _read_html_bundle((ROOT / "tools" / "init_workflow.html"))
        for token in (
            "details.opt-panel > summary > span { flex: 1 1 auto;",
            "container-type: inline-size;",
            "@container (max-width: 480px)",
            "function syncDependentControls()",
            "function updateReleaseBundlePill()",
            "function resetDetectedReleaseFields()",
            'id="toggleBundleRefBtn"',
            'id="dcDeliveryBadges"',
            'id="wrap_require_ci"',
            'id="relLogReleaseOpts"',
            'id="sha256NoAssetHint"',
            'id="siteHealthAutoNote"',
            "btn_write_mixed",
            "btn_write_cfg",
        ):
            self.assertIn(token, iw, f"Missing UI token: {token}")

        # DOC1: Bilingual guides document Phase 1-4 extensions
        for gname in ("GUIDE.md", "GUIDE.zh-Hant.md"):
            gtxt = (ROOT / "tools" / gname).read_text(encoding="utf-8")
            for kw in (".release_bundle.json", "SHA256SUMS.txt", "site_health_check", "smoke_import", "TestPyPI", "PRERELEASE_DISCORD_WEBHOOK", "ALERT_DISCORD_WEBHOOK"):
                self.assertIn(kw, gtxt, f"{gname} missing {kw}")

    def test_audit4_f1_f3_p1_p2_r1_r2_c1_regressions(self):
        from tools import exif_inspector, release_bundle, tool_runtime, webp_converter
        from tools.workflow_generator import generate_workflows

        # F1: Disabled parent gates omit child inputs; thread_id suppresses thread_name
        gen = generate_workflows({
            "workflows": ["python_ci", "discord"],
            "check_text_encoding": False,
            "strict_text_warnings": True,
            "check_repo_guard": False,
            "forbid_ori": True,
            "forbid_patterns": "*.psd",
            "discord_thread_id": "123456789012345678",
            "discord_thread_name": "Should Be Omitted",
        })
        ci_yml = gen["files"][".github/workflows/ci.yml"]
        self.assertIn("check_text_encoding: false", ci_yml)
        self.assertNotIn("strict_text_warnings:", ci_yml)
        self.assertIn("check_repo_guard: false", ci_yml)
        self.assertNotIn("forbid_ori:", ci_yml)
        self.assertNotIn("forbid_patterns:", ci_yml)
        dc_yml = gen["files"][".github/workflows/discord-release.yml"]
        self.assertIn('thread_id: "123456789012345678"', dc_yml)
        self.assertNotIn("thread_name:", dc_yml)

        # F3: iter_repo_files prunes exclude_prefixes during os.walk (before max_files / image scan)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "dist" / "img").mkdir(parents=True)
            (root / "src" / "img").mkdir(parents=True)
            (root / "dist" / "img" / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (root / "src" / "img" / "b.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            pruned = tool_runtime.iter_repo_files(root, exclude_prefixes=("dist",))
            rels = [p.relative_to(root).as_posix() for p in pruned]
            self.assertEqual(rels, ["src/img/b.png"])
            ex = exif_inspector.scan_directory(root, exclude_prefix="dist")
            self.assertEqual([it["rel_path"] for it in ex["items"]], ["src/img/b.png"])
            wb = webp_converter.scan_images(str(root), exclude_prefix="dist")
            self.assertEqual([it["rel_path"] for it in wb["items"]], ["src/img/b.png"])

        # P1: preview_release_export walks repository only ONCE even when bundle_config is provided
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "README.md").write_text("hi\n", encoding="utf-8")
            with mock.patch.object(release_bundle, "iter_repo_files", wraps=release_bundle.iter_repo_files) as spy:
                pv = release_bundle.preview_release_export(
                    root, export_ignore="/tests/", bundle_config={"zip_name": "a.zip", "include_paths": ["README.md"]}
                )
            self.assertEqual(spy.call_count, 1)
            self.assertEqual(pv["bundle"]["included_count"], 1)

        # R2: tool_runtime.split_list_tokens
        self.assertEqual(tool_runtime.split_list_tokens("a, b\n#c\na, d", skip_comments=True), ["a", "b", "d"])
        self.assertEqual(tool_runtime.split_list_tokens("a, #c\nb"), ["a", "#c", "b"])

        # F2, P2, C1 in init_workflow.html
        iw = _read_html_bundle((ROOT / "tools" / "init_workflow.html"))
        self.assertIn("if (el.disabled) return false;", iw)
        self.assertNotIn("bindWizCollapseHelpers", iw)
        idx_ei = iw.find('function _bindRulePresetGroup')
        self.assertGreater(idx_ei, 0)
        self.assertIn('"/api/read-existing"', iw[idx_ei:idx_ei + 1600])
        self.assertNotIn('"/api/release-bundle-preview"', iw[idx_ei:idx_ei + 1600])

    def test_perf_s1_s5_caches_single_roundtrip_compiled_matcher_and_parallel_scans(self):
        import os
        from unittest import mock
        from tools import hub_server, init_workflow, release_bundle, repo_guard, text_inspector, tool_runtime

        # S1: detect_github_slug / detect_git_actor cache hit + invalidation on .git/HEAD mtime change
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            git_dir = root / ".git"
            git_dir.mkdir()
            head_file = git_dir / "HEAD"
            cfg_file = git_dir / "config"
            head_file.write_text("ref: refs/heads/main\n", encoding="utf-8")
            cfg_file.write_text('[remote "origin"]\n\turl = https://github.com/AZUSTOCK/demo.git\n', encoding="utf-8")
            tool_runtime._GIT_META_CACHE.clear()
            fake_cp = mock.Mock(returncode=0, stdout="https://github.com/AZUSTOCK/demo.git\n")
            with mock.patch.object(tool_runtime.subprocess, "run", return_value=fake_cp) as spy:
                self.assertEqual(tool_runtime.detect_github_slug(root), "AZUSTOCK/demo")
                self.assertEqual(tool_runtime.detect_github_slug(root), "AZUSTOCK/demo")
                self.assertEqual(spy.call_count, 1)
                st = head_file.stat()
                os.utime(head_file, (st.st_atime, st.st_mtime + 10))
                self.assertEqual(tool_runtime.detect_github_slug(root), "AZUSTOCK/demo")
                self.assertEqual(spy.call_count, 2)

        # S1: _wiz_generate with include_inspect=True returns target_info in 1 roundtrip
        class _FakeHandler:
            def __init__(self):
                import io
                self.wfile = io.BytesIO()
                self.status = 200
            def send_response(self, status):
                self.status = status
            def send_header(self, _k, _v):
                pass
            def end_headers(self):
                pass
            def _send_json(self, obj, status=200):
                self.status = status
                self.wfile.write(json.dumps(obj).encode("utf-8"))
            @property
            def payload(self):
                return json.loads(self.wfile.getvalue().decode("utf-8"))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            h = _FakeHandler()
            handled = init_workflow.handle_wizard_post(
                h, "/api/generate",
                {"project_type": "python_lib", "workflows": ["python_ci"], "target_dir": str(root), "include_inspect": True},
            )
            self.assertTrue(handled)
            self.assertTrue(h.payload["ok"])
            self.assertIn("target_info", h.payload)
            self.assertTrue(h.payload["target_info"]["exists"])
        iw = _read_html_bundle((ROOT / "tools" / "init_workflow.html"))
        self.assertIn("include_inspect: wantInspect", iw)
        self.assertIn("_lastDcPreviewKey", iw)

        # S2: discover_python_envs TTL cache hit avoids re-probing subprocesses
        hub_server._PY_PROBE_CACHE.clear()
        with mock.patch.object(hub_server.subprocess, "run", wraps=hub_server.subprocess.run) as spy:
            envs1 = hub_server.discover_python_envs()
            first_calls = spy.call_count
            envs2 = hub_server.discover_python_envs()
            self.assertGreaterEqual(len(envs1), 1)
            self.assertEqual(len(envs1), len(envs2))
            self.assertEqual(spy.call_count, first_calls)

        # S3: _compile_git_patterns 100% equivalent to _match_git_pattern on edge cases
        edge_patterns = (
            "*.pyc", "**/*.pyc", "/docs/", "docs/", "sub/docs/", ".backups/",
            "a/**/c.txt", "dir/**", "/tools/foo", ".env.*", "file?.txt",
            "file[0-9].py", "file[!0-9].py", "/*_tmp/", "literal.dot.txt",
        )
        edge_paths = (
            "a.pyc", "sub/a.pyc", "docs/a.md", "sub/docs/a.md", "docs",
            ".backups/x.json", "sub/.backups/x.json", "a/c.txt", "a/b/c.txt",
            "dir/a.txt", "tools/foo", "tools/foo/bar.py", ".env.local",
            "file1.txt", "file/.txt", "file5.py", "filea.py",
            "x_tmp/a", "x_tmp", "literalXdotXtxt", "literal.dot.txt",
        )
        for pat in edge_patterns:
            rx = release_bundle._compile_git_patterns((pat,))
            for rel in edge_paths:
                slow = release_bundle._match_git_pattern(rel, pat)
                fast = rx.search(rel) is not None if rx is not None else False
                self.assertEqual(slow, fast, f"Mismatch for pattern={pat!r} path={rel!r}")

        # S4: parallel diff-all & sync-all write registry only once
        with tempfile.TemporaryDirectory() as td:
            r1 = Path(td) / "repo1"
            r2 = Path(td) / "repo2"
            r1.mkdir()
            r2.mkdir()
            reg_entries = [
                {"target_dir": str(r1), "repo_name": "repo1", "options": {"project_type": "python_lib", "workflows": ["python_ci"], "target_dir": str(r1)}},
                {"target_dir": str(r2), "repo_name": "repo2", "options": {"project_type": "static_site", "workflows": ["pages"], "target_dir": str(r2)}},
            ]
            h_diff = _FakeHandler()
            h_sync = _FakeHandler()
            with mock.patch.object(init_workflow, "load_registry", return_value=reg_entries), \
                 mock.patch.object(init_workflow, "load_registry_with_status", return_value=reg_entries), \
                 mock.patch.object(init_workflow, "save_registry") as save_spy:
                self.assertTrue(init_workflow._handle_registry_post(h_diff, "/api/registry/diff-all", {}))
                self.assertTrue(h_diff.payload["ok"])
                self.assertGreaterEqual(len(h_diff.payload["files"]), 2)
                self.assertTrue(init_workflow._handle_registry_post(h_sync, "/api/registry/sync-all", {}))
            self.assertTrue(h_sync.payload["ok"])
            self.assertEqual(len(h_sync.payload["results"]), 2)
            self.assertEqual(save_spy.call_count, 1)

        # S5: repo_guard parallel scan (>= 64 files) preserves exact deterministic order
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for idx in range(70):
                content = "ok\n" if idx % 10 != 0 else "secret_token_1234567890 = '" + "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789'\n"
                (root / f"f_{idx:03d}.py").write_text(content, encoding="utf-8")
            par_res = repo_guard.scan_repository(root, mode="fs")
            rels_found = [f["rel_path"] for f in par_res["findings"]]
            self.assertEqual(rels_found, sorted(rels_found))
            self.assertGreaterEqual(len(rels_found), 7)
        ti_src = (ROOT / "tools" / "text_inspector.py").read_text(encoding="utf-8")
        self.assertIn("threshold=64", ti_src)


    def test_audit5_b1_b4_d1_d2_r1_r2_regressions(self):
        import io
        from unittest import mock
        from tools import hub_server, init_workflow, release_bundle, tool_runtime

        # B1: pip install success invalidates _PY_PROBE_CACHE
        hub_src = (ROOT / "tools" / "hub_server.py").read_text(encoding="utf-8")
        self.assertIn("_PY_PROBE_CACHE.clear()", hub_src)

        # B2 & R2: sync_registered_repo(update_registry=True) does not leak _synced_opts,
        # and _clean_registry_options strips unmanaged .gitattributes / bundle snapshots in sync-all
        with tempfile.TemporaryDirectory() as td:
            r1 = Path(td) / "repo1"
            r1.mkdir()
            opts = {
                "workflows": ["python_ci"],
                "manage_gitattributes": False,
                "gitattributes_export_ignore": "/tests/",
                "manage_release_bundle": False,
                "bundle_zip_name": "stale.zip",
                "scaffold_logs": True,
                "_internal": 123,
            }
            cleaned = init_workflow._clean_registry_options(opts)
            self.assertNotIn("_internal", cleaned)
            self.assertFalse(cleaned["scaffold_logs"])
            self.assertNotIn("gitattributes_export_ignore", cleaned)
            self.assertNotIn("bundle_zip_name", cleaned)
            with mock.patch.object(init_workflow, "upsert_registry_entry"):
                res_one = init_workflow.sync_registered_repo(
                    {"target_dir": str(r1), "repo_name": "repo1", "options": opts},
                    update_registry=True,
                )
            self.assertTrue(res_one["ok"])
            self.assertNotIn("_synced_opts", res_one)

        # B3: refreshAllBtn resets _lastDcPreviewKey
        iw_html = _read_html_bundle((ROOT / "tools" / "init_workflow.html"))
        idx_ref = iw_html.find('$("refreshAllBtn")')
        self.assertIn('_lastDcPreviewKey = "";', iw_html[idx_ref:idx_ref + 160])

        # B4: _git_meta_stamp resolves gitdir from .git file (worktree/submodule)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "wt"
            real_git = Path(td) / "real_git"
            root.mkdir()
            real_git.mkdir()
            (real_git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (real_git / "config").write_text("[core]\n", encoding="utf-8")
            (root / ".git").write_text(f"gitdir: {real_git}\n", encoding="utf-8")
            stamp = tool_runtime._git_meta_stamp(root)
            self.assertGreater(stamp[0], 0)
            self.assertGreater(stamp[1], 0)

        # D1 & D2: _matches_any_include removed; _make_git_pattern_matcher works
        self.assertFalse(hasattr(release_bundle, "_matches_any_include"))
        m = release_bundle._make_git_pattern_matcher(["*.pyc", "docs/"])
        self.assertTrue(m("a/b.pyc"))
        self.assertTrue(m("docs/index.html"))
        self.assertFalse(m("src/main.py"))

        # R1: tool_runtime.parallel_map preserves exact order for both serial and parallel paths
        self.assertEqual(tool_runtime.parallel_map(lambda x: x * 2, [1, 2, 3], threshold=10), [2, 4, 6])
        self.assertEqual(tool_runtime.parallel_map(lambda x: x * 2, range(8), threshold=2, max_workers=4), [i * 2 for i in range(8)])


    def test_non_self_hosted_python_ci_gate_on_log_release_and_combined_pypi(self):
        from tools import workflow_generator
        res = workflow_generator.generate_workflows({
            "workflows": ["log_release", "python_ci"],
            "require_ci": True,
            "logs_dir": "logs",
            "tag_prefix": "v",
        })
        ci_yml = res["files"][".github/workflows/ci.yml"]
        log_yml = res["files"][".github/workflows/release-from-logs.yml"]
        self.assertIn("workflow_call:", ci_yml)
        self.assertIn("uses: ./.github/workflows/ci.yml", log_yml)
        self.assertIn("needs: [verify]", log_yml)

        # Without python_ci selected, log_release must not emit verify gate
        res_no_ci = workflow_generator.generate_workflows({
            "workflows": ["log_release"],
            "require_ci": True,
            "logs_dir": "logs",
            "tag_prefix": "v",
        })
        self.assertNotIn("needs: [verify]", res_no_ci["files"][".github/workflows/release-from-logs.yml"])

        # Combined PyPI + log_release + python_ci with require_ci
        res_comb = workflow_generator.generate_workflows({
            "workflows": ["pypi", "log_release", "python_ci"],
            "require_ci": True,
            "package_name": "demo_pkg",
        })
        rel_yml = res_comb["files"][".github/workflows/release.yml"]
        self.assertIn("uses: ./.github/workflows/ci.yml", rel_yml)
        self.assertIn("needs: [verify]", rel_yml)


    def test_pages_workflow_repository_dispatch_and_roundtrip(self):
        import tempfile
        from tools import init_workflow, workflow_generator

        res = workflow_generator.generate_workflows({
            "workflows": ["pages"],
            "deploy_branch": "main",
            "trigger_branches": "main",
            "publish_dir": ".gh-pages-temp",
            "pages_python_version": "3.12",
            "pages_node_version": "22",
            "requirements_file": "tools/requirements.txt",
            "pages_dispatch_types": "sync-github-metadata",
            "include_skip_github_input": True,
            "use_gh_sync_token": True,
        })
        deploy_yml = res["files"][".github/workflows/deploy.yml"]
        self.assertIn("repository_dispatch:", deploy_yml)
        self.assertIn("types: [sync-github-metadata]", deploy_yml)
        self.assertIn("inputs.skip_github != true", deploy_yml)

        # Reusable workflow must support repository_dispatch & AZU_WORKFLOWS_DIR
        reusable = (Path(__file__).resolve().parents[1] / ".github/workflows/reusable-pages-deploy.yml").read_text(encoding="utf-8")
        self.assertIn('"repository_dispatch"', reusable)
        self.assertIn("AZU_WORKFLOWS_DIR:", reusable)
        self.assertIn("DISPATCH_SOURCE_REPO:", reusable)

        # Round-trip parse via init_workflow (inline array)
        with tempfile.TemporaryDirectory() as td:
            wf_dir = Path(td) / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            (wf_dir / "deploy.yml").write_text(deploy_yml, encoding="utf-8", newline="\n")
            parsed = init_workflow.parse_existing_workflows(Path(td))
            self.assertEqual(parsed["options"].get("pages_dispatch_types"), "sync-github-metadata")
            self.assertTrue(parsed["options"].get("include_skip_github_input"))

            # Multi-line YAML list format
            multiline = deploy_yml.replace(
                "types: [sync-github-metadata]",
                "types:\n      - sync-github-metadata\n      - manual-sync",
            )
            (wf_dir / "deploy.yml").write_text(multiline, encoding="utf-8", newline="\n")
            parsed2 = init_workflow.parse_existing_workflows(Path(td))
            self.assertEqual(parsed2["options"].get("pages_dispatch_types"), "sync-github-metadata, manual-sync")


    def test_discord_release_repository_dispatch_and_roundtrip(self):
        import tempfile
        from tools import init_workflow, workflow_generator

        reusable = (Path(__file__).resolve().parents[1] / ".github/workflows/reusable-discord-release.yml").read_text(encoding="utf-8")
        self.assertIn("dispatch_repo:", reusable)
        self.assertIn("dispatch_event_type:", reusable)
        self.assertIn("dispatch_token:", reusable)
        self.assertIn("Notify target repository via repository_dispatch", reusable)

        # Standalone discord-release.yml gets dispatch_repo + dispatch_token
        res = workflow_generator.generate_workflows({
            "workflows": ["discord", "log_release"],
            "draft": True,
            "dispatch_repo": "AZUSTOCK/azustock.github.io",
            "dispatch_event_type": "sync-github-metadata",
            "dispatch_token_secret": "MAIN_PAGE_DISPATCH_TOKEN",
        })
        disc_yml = res["files"][".github/workflows/discord-release.yml"]
        self.assertIn('dispatch_repo: "AZUSTOCK/azustock.github.io"', disc_yml)
        self.assertIn("dispatch_token: ${{ secrets.MAIN_PAGE_DISPATCH_TOKEN }}", disc_yml)

        # Chained discord-notify inside release-from-logs.yml must NOT duplicate dispatch_repo
        res_chain = workflow_generator.generate_workflows({
            "workflows": ["discord", "log_release"],
            "draft": False,
            "chain_discord_from_log": True,
            "dispatch_repo": "AZUSTOCK/azustock.github.io",
        })
        log_yml = res_chain["files"][".github/workflows/release-from-logs.yml"]
        self.assertEqual(log_yml.count("dispatch_repo:"), 1)

        # Round-trip parse from standalone discord-release.yml
        with tempfile.TemporaryDirectory() as td:
            wf_dir = Path(td) / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            (wf_dir / "discord-release.yml").write_text(disc_yml, encoding="utf-8", newline="\n")
            parsed = init_workflow.parse_existing_workflows(Path(td))
            self.assertEqual(parsed["options"].get("dispatch_repo"), "AZUSTOCK/azustock.github.io")
            self.assertEqual(parsed["options"].get("dispatch_token_secret"), "MAIN_PAGE_DISPATCH_TOKEN")


    def test_wiz_write_only_writes_and_backs_up_changed_files(self):
        import tempfile
        from tools import init_workflow, workflow_generator

        from unittest import mock
        with tempfile.TemporaryDirectory() as td, mock.patch.object(init_workflow, "REGISTRY_PATH", Path(td) / ".managed_repos.json"), mock.patch.object(init_workflow, "BACKUP_ROOT", Path(td) / ".backups"):
            repo = Path(td)
            opts = {"workflows": ["pages"], "deploy_branch": "main", "publish_dir": ".gh-pages-temp"}
            gen = workflow_generator.generate_workflows(opts)
            workflow_generator.write_workflows(repo, gen["files"], overwrite=True)

            # Modify only one extra file to simulate partial change, or test unchanged skip
            sent = {}
            def fake_send(payload, status=200):
                sent["payload"] = payload
                sent["status"] = status

            init_workflow._wiz_write(fake_send, lambda: str(repo), {"options": opts, "overwrite": True})
            p = sent["payload"]
            self.assertTrue(p["ok"])
            self.assertEqual(p["written"], [])
            self.assertEqual(p["unchanged"], [".github/workflows/deploy.yml"])
            self.assertIsNone(p["backup_path"])

            # Now change deploy.yml on disk and verify overwrite=False skips vs overwrite=True backs up & writes
            (repo / ".github/workflows/deploy.yml").write_text("name: old\n", encoding="utf-8")
            init_workflow._wiz_write(fake_send, lambda: str(repo), {"options": opts, "overwrite": False})
            self.assertEqual(sent["payload"]["skipped"], [".github/workflows/deploy.yml"])
            self.assertIsNone(sent["payload"]["backup_path"])

            init_workflow._wiz_write(fake_send, lambda: str(repo), {"options": opts, "overwrite": True})
            self.assertEqual(sent["payload"]["written"], [".github/workflows/deploy.yml"])
            self.assertIsNotNone(sent["payload"]["backup_path"])


    def test_discord_embed_preview_description_priority_unified(self):
        import json, tempfile
        from tools import init_workflow
        from scripts.version_log_studio.version_engine import preview_discord_embed

        with tempfile.TemporaryDirectory() as td:
            log_dir = Path(td) / "logs" / "U1.0" / "U1.0.0"
            log_dir.mkdir(parents=True)
            md_body = "## [FIX] Body fallback summary\n\n- Detail bullet\n"
            (log_dir / "update.md").write_text(md_body, encoding="utf-8")

            def run_wiz():
                out = {}
                init_workflow._wiz_embed_preview(lambda p, **kw: out.update(p), lambda: td, {"options": {"tag_prefix": "U"}})
                return out["payload"]["embeds"][0]["description"]

            # 1) discord_description wins over description and body
            det1 = {"version": "U1.0.0", "status": "MAJOR", "description": "中文摘要", "discord_description": "English Discord Summary"}
            (log_dir / "detail.json").write_text(json.dumps(det1, ensure_ascii=False), encoding="utf-8")
            self.assertIn("English Discord Summary", run_wiz())
            self.assertEqual(preview_discord_embed(md_body, "U1.0.0", "demo", detail=det1)["summary"], "English Discord Summary")

            # 2) description wins over body when discord_description is blank
            det2 = {"version": "U1.0.0", "status": "MAJOR", "description": "中文摘要", "discord_description": ""}
            (log_dir / "detail.json").write_text(json.dumps(det2, ensure_ascii=False), encoding="utf-8")
            self.assertIn("中文摘要", run_wiz())
            self.assertEqual(preview_discord_embed(md_body, "U1.0.0", "demo", detail=det2)["summary"], "中文摘要")

            # 3) body fallback when both discord_description and description are blank
            det3 = {"version": "U1.0.0", "status": "MAJOR", "description": "", "discord_description": ""}
            (log_dir / "detail.json").write_text(json.dumps(det3, ensure_ascii=False), encoding="utf-8")
            self.assertIn("Body fallback summary", run_wiz())
            self.assertEqual(preview_discord_embed(md_body, "U1.0.0", "demo", detail=det3)["summary"], "Body fallback summary")

    def test_guard_local_post_csrf_protection(self):
        from types import SimpleNamespace
        from unittest import mock
        from tools import tool_runtime

        def make_req(headers: dict):
            return SimpleNamespace(headers=headers)

        with mock.patch.object(tool_runtime, "send_json") as m_send:
            self.assertTrue(tool_runtime.guard_local_post(make_req({"Host": "127.0.0.1:8787"})))
            self.assertTrue(tool_runtime.guard_local_post(make_req({"Host": "localhost:8787", "Origin": "http://127.0.0.1:8787"})))
            self.assertEqual(m_send.call_count, 0)

            self.assertFalse(tool_runtime.guard_local_post(make_req({"Host": "evil.example:8787"})))
            self.assertFalse(tool_runtime.guard_local_post(make_req({"Host": "127.0.0.1:8787", "Sec-Fetch-Site": "cross-site"})))
            self.assertFalse(tool_runtime.guard_local_post(make_req({"Host": "127.0.0.1:8787", "Origin": "https://evil.example"})))
            self.assertFalse(tool_runtime.guard_local_post(make_req({"Host": "127.0.0.1:8787", "Origin": "null"})))
            self.assertEqual(m_send.call_count, 4)

    def test_notify_dispatch_validation_and_payload(self):
        import json
        from unittest import mock
        from scripts import notify_dispatch

        self.assertFalse(notify_dispatch.send_dispatch("AZUSTOCK/azustock.github.io", ""))
        self.assertFalse(notify_dispatch.send_dispatch("bad repo", "tok"))

        captured = {}
        class _DummyResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_urlopen(req, timeout=20):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _DummyResp()

        import io, os, tempfile
        from contextlib import redirect_stdout
        with tempfile.TemporaryDirectory() as td:
            summary_file = Path(td) / "summary.md"
            buf = io.StringIO()
            with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary_file)}),                  mock.patch("urllib.request.urlopen", side_effect=fake_urlopen),                  redirect_stdout(buf):
                ok = notify_dispatch.send_dispatch(
                    "AZUSTOCK/azustock.github.io",
                    "tok_123",
                    event_type="",
                    source_repo="AZUSTOCK/azusvg",
                    tag="v1.0.0",
                )
            self.assertTrue(ok)
            self.assertIn("Sent repository_dispatch 'sync-github-metadata' to AZUSTOCK/azustock.github.io", buf.getvalue())
            self.assertIn("Cross-Repo Dispatch", summary_file.read_text(encoding="utf-8"))
        self.assertEqual(captured["url"], "https://api.github.com/repos/AZUSTOCK/azustock.github.io/dispatches")
        self.assertEqual(captured["body"]["event_type"], "sync-github-metadata")
        self.assertEqual(captured["body"]["client_payload"], {"source_repo": "AZUSTOCK/azusvg", "tag": "v1.0.0"})


    def test_multi_repo_drift_overview_and_draft_scan(self):
        import json, tempfile
        from unittest import mock
        from tools import hub_server

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            draft_dir = repo / "logs" / "v0.1" / "v0.1.0"
            draft_dir.mkdir(parents=True)
            (draft_dir / "detail.json").write_text(
                json.dumps({"version": "v0.1.0", "hidden": True}), encoding="utf-8"
            )
            pub_dir = repo / "logs" / "v0.0" / "v0.0.1"
            pub_dir.mkdir(parents=True)
            (pub_dir / "detail.json").write_text(
                json.dumps({"version": "v0.0.1", "hidden": False}), encoding="utf-8"
            )
            self.assertEqual(hub_server._scan_draft_logs(repo), ["v0.1.0"])

            fake_entries = [{
                "repo_name": "demo",
                "target_dir": str(repo),
                "sync_state": "outdated",
                "changed_files": [".github/workflows/ci.yml", ".github/workflows/deploy.yml"],
                "diff_summary": {"changed_count": 2, "added_total": 4, "removed_total": 1},
            }]
            fake_lib = {"repos": [{"target_dir": str(repo), "mode": "hybrid", "outdated": True, "changed_count": 1}]}
            with mock.patch("tools.init_workflow.load_registry_with_status", return_value=fake_entries), \
                 mock.patch("tools.shared_lib.check_all_projects", return_value=fake_lib):
                ov = hub_server.build_multi_repo_drift_overview()
            self.assertTrue(ov["ok"])
            self.assertEqual(ov["summary"]["total"], 1)
            self.assertEqual(ov["summary"]["wf_drift"], 1)
            self.assertEqual(ov["summary"]["lib_drift"], 1)
            self.assertEqual(ov["summary"]["with_drafts"], 1)
            self.assertEqual(ov["repos"][0]["draft_logs"], ["v0.1.0"])

    def test_audit_workflow_secrets_missing_and_stale(self):
        import json, tempfile
        from datetime import datetime, timedelta, timezone
        from unittest import mock
        from scripts.version_log_studio import version_engine

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            wf = repo / ".github" / "workflows" / "deploy.yml"
            wf.parent.mkdir(parents=True)
            wf.write_text(
                "secrets:\n  GH_SYNC_TOKEN: ${{ secrets.GH_SYNC_TOKEN }}\n  MAIN_PAGE_DISPATCH_TOKEN: ${{ secrets.MAIN_PAGE_DISPATCH_TOKEN }}\n  TOK: ${{ secrets.GITHUB_TOKEN }}\n",
                encoding="utf-8",
            )
            old_ts = (datetime.now(timezone.utc) - timedelta(days=320)).strftime("%Y-%m-%dT%H:%M:%SZ")
            fake_proc = mock.Mock(returncode=0, stdout=json.dumps([{"name": "GH_SYNC_TOKEN", "updatedAt": old_ts}]))
            with mock.patch("shutil.which", return_value="/usr/bin/gh"), \
                 mock.patch("subprocess.run", return_value=fake_proc):
                res = version_engine.audit_workflow_secrets(repo)
            self.assertTrue(res["gh_available"])
            self.assertEqual(res["required"], ["GH_SYNC_TOKEN", "MAIN_PAGE_DISPATCH_TOKEN"])
            self.assertEqual(res["missing"], ["MAIN_PAGE_DISPATCH_TOKEN"])
            self.assertEqual(len(res["stale"]), 1)
            self.assertEqual(res["stale"][0]["name"], "GH_SYNC_TOKEN")

    def test_node_ci_and_dependabot_generation_and_roundtrip(self):
        import tempfile
        from tools import init_workflow, workflow_generator

        reusable = (Path(__file__).resolve().parents[1] / ".github/workflows/reusable-node-ci.yml").read_text(encoding="utf-8")
        self.assertIn("package_manager:", reusable)
        self.assertIn("lint_command:", reusable)

        res = workflow_generator.generate_workflows({
            "workflows": ["node_ci", "log_release", "dependabot"],
            "require_ci": True,
            "node_ci_version": "22",
            "node_ci_pm": "pnpm",
            "node_ci_lint_cmd": "pnpm lint",
            "node_ci_test_cmd": "pnpm test",
            "node_ci_build_cmd": "pnpm build",
            "dependabot_interval": "monthly",
            "dependabot_pip": True,
        })
        node_yml = res["files"][".github/workflows/node-ci.yml"]
        self.assertIn("reusable-node-ci.yml@main", node_yml)
        self.assertIn('package_manager: "pnpm"', node_yml)
        self.assertIn("workflow_call:", node_yml)

        log_yml = res["files"][".github/workflows/release-from-logs.yml"]
        self.assertIn("verify-node:", log_yml)
        self.assertIn("uses: ./.github/workflows/node-ci.yml", log_yml)
        self.assertIn("needs: [verify-node]", log_yml)

        dep_yml = res["files"][".github/dependabot.yml"]
        self.assertIn('package-ecosystem: "github-actions"', dep_yml)
        self.assertIn('package-ecosystem: "pip"', dep_yml)
        self.assertIn('package-ecosystem: "npm"', dep_yml)
        self.assertIn('interval: "monthly"', dep_yml)

        with tempfile.TemporaryDirectory() as td:
            workflow_generator.write_workflows(td, res["files"], overwrite=True)
            parsed = init_workflow.parse_existing_workflows(td)
            self.assertIn("node_ci", parsed["options"]["workflows"])
            self.assertIn("dependabot", parsed["options"]["workflows"])
            self.assertEqual(parsed["options"].get("node_ci_pm"), "pnpm")
            self.assertEqual(parsed["options"].get("dependabot_interval"), "monthly")
            self.assertTrue(parsed["options"].get("dependabot_pip"))
            self.assertTrue(parsed["options"].get("dependabot_npm"))


    def test_local_ci_check_detection_and_builtin_build_action(self):
        import tempfile
        from scripts import local_ci_check
        from scripts.version_log_studio import version_engine

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "tests").mkdir()
            det = local_ci_check.detect_test_command(repo)
            self.assertIsNotNone(det)
            self.assertIn("unittest", det[1])

            eng = version_engine.VersionLogEngine(repo)
            actions = eng.list_build_actions()
            ids = [a["id"] for a in actions]
            self.assertIn("local_ci_dry_run", ids)


    def test_diff_ui_core_highlights_line_numbers_and_revert_blocks(self):
        import json, shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        js_path = Path(__file__).resolve().parents[1] / "tools" / "diff_ui.js"
        code = (
            "const fs = require('fs');"
            "global.window = { azuUiString: (k, fb) => fb };"
            f"eval(fs.readFileSync({json.dumps(str(js_path))}, 'utf8'));"
            "const nl = String.fromCharCode(10);"
            # 1. 600-line prefix/suffix trim
            "const a = Array.from({length: 600}, (_, i) => 'line-' + i);"
            "const b = a.slice();"
            "b[300] = 'line-300-changed'; b[301] = 'line-301-changed'; b[302] = 'line-302-changed';"
            "const bigRes = window.AzuDiffUI.buildLocalDiff(a.join(nl), b.join(nl), 'big.txt');"
            # 2. Multi-spot inline token highlight (2 separate edits on 1 line)
            "const sOld = 'alpha beta gamma delta epsilon';"
            "const sNew = 'alpha BETA gamma DELTA epsilon';"
            "const dInline = window.AzuDiffUI.buildLocalDiff(sOld, sNew, 'a.yml');"
            "const splitInline = window.AzuDiffUI.renderDiffHtml(dInline.diff_text, 'split', { allowRevert: true });"
            "const uniInline = window.AzuDiffUI.renderDiffHtml(dInline.diff_text, 'unified', { allowRevert: true });"
            # 3. Multi-hunk revertDiffBlock
            "const oldTxt = ['a1','a2','a3','a4','a5','a6','a7','a8','a9','a10'].join(nl) + nl;"
            "const newTxt = ['a1','X2','a3','a4','a5','a6','a7','a8','Y9','a10'].join(nl) + nl;"
            "const d1 = window.AzuDiffUI.buildLocalDiff(oldTxt, newTxt, 'f.yml');"
            "const splitMulti = window.AzuDiffUI.renderDiffHtml(d1.diff_text, 'split', { allowRevert: true });"
            "const uniMulti = window.AzuDiffUI.renderDiffHtml(d1.diff_text, 'unified', { allowRevert: true });"
            "const rev0 = window.AzuDiffUI.revertDiffBlock(oldTxt, newTxt, d1.diff_text, 0);"
            "const d2 = window.AzuDiffUI.buildLocalDiff(oldTxt, rev0, 'f.yml');"
            "const revAll = window.AzuDiffUI.revertDiffBlock(oldTxt, rev0, d2.diff_text, 0);"
            "console.log(JSON.stringify({bigRes: {added: bigRes.added, removed: bigRes.removed, has_changes: bigRes.has_changes}, splitInline, uniInline, splitMulti, uniMulti, rev0, revAll, oldTxt, d2Has: d2.has_changes}));"
        )
        proc = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
        out = json.loads(proc.stdout.strip())
        self.assertTrue(out["bigRes"]["has_changes"])
        self.assertEqual(out["bigRes"]["added"], 3)
        self.assertEqual(out["bigRes"]["removed"], 3)
        # Multi-spot word highlight: 'beta' and 'delta' highlighted separately, 'gamma' stays unhighlighted
        self.assertIn('<span class="azu-diff-hl-del">beta</span> gamma <span class="azu-diff-hl-del">delta</span>', out["splitInline"])
        self.assertIn('<span class="azu-diff-hl-add">BETA</span> gamma <span class="azu-diff-hl-add">DELTA</span>', out["splitInline"])
        self.assertIn('<span class="azu-diff-hl-del">beta</span> gamma <span class="azu-diff-hl-del">delta</span>', out["uniInline"])
        self.assertIn('<span class="azu-diff-hl-add">BETA</span> gamma <span class="azu-diff-hl-add">DELTA</span>', out["uniInline"])
        # Unified mode has table with line numbers and far-left downward arrow (&#8595;)
        self.assertIn("azu-diff-uni", out["uniInline"])
        self.assertIn("azu-diff-ln", out["uniInline"])
        self.assertIn("&#8595;", out["uniInline"])
        self.assertIn("&#8594;", out["splitInline"])
        # Multi-hunk markers & revert
        self.assertIn('data-azu-revert-block="0"', out["splitMulti"])
        self.assertIn('data-azu-revert-block="1"', out["splitMulti"])
        self.assertIn('data-azu-revert-block="0"', out["uniMulti"])
        self.assertIn('data-azu-revert-block="1"', out["uniMulti"])
        self.assertIn("a2", out["rev0"])
        self.assertIn("Y9", out["rev0"])
        self.assertTrue(out["d2Has"])
        self.assertEqual(out["revAll"], out["oldTxt"])
        self.assertIn('data-azu-ui-title="diffRevertBlock"', out["splitInline"])
        self.assertIn('data-azu-ui-title="diffRevertBlock"', out["uniInline"])



    def test_diff_ui_smart_alignment_subtoken_highlight_and_split_signs(self):
        import json, shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        js_path = Path(__file__).resolve().parents[1] / "tools" / "diff_ui.js"
        code = (
            "const fs = require('fs');"
            "global.window = { azuUiString: (k, fb) => fb };"
            f"eval(fs.readFileSync({json.dumps(str(js_path))}, 'utf8'));"
            "const nl = String.fromCharCode(10);"
            "const oldTxt = ['## change / update', '', '1. Unified layout and responsive stacking; moved Git Workbench.'].join(nl);"
            "const newTxt = ['## change / update', '1. Unified layout and responsive stacki123ng; moved Git Workbench.'].join(nl);"
            "const d = window.AzuDiffUI.buildLocalDiff(oldTxt, newTxt, 'update.md');"
            "const splitHtml = window.AzuDiffUI.renderDiffHtml(d.diff_text, 'split', { allowRevert: true });"
            "const uniHtml = window.AzuDiffUI.renderDiffHtml(d.diff_text, 'unified', { allowRevert: true });"
            "console.log(JSON.stringify({ splitHtml, uniHtml }));"
        )
        proc = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
        out = json.loads(proc.stdout.strip())
        # Smart alignment + sub-token char highlight: ONLY '123' highlighted, not whole word/paragraph
        self.assertIn('responsive stacki<span class="azu-diff-hl-add">123</span>ng;', out["splitHtml"])
        self.assertIn('responsive stacki<span class="azu-diff-hl-add">123</span>ng;', out["uniHtml"])
        # Deleted blank line gets is-blank highlight + empty hatched opposite cell + +/- sign gutters
        self.assertIn('azu-diff-code azu-diff-del is-blank', out["splitHtml"])
        self.assertIn('azu-diff-empty-cell', out["splitHtml"])
        self.assertIn('azu-diff-sign is-del', out["splitHtml"])
        self.assertIn('azu-diff-sign is-add', out["splitHtml"])

    def test_shared_ui_persist_modal_size_and_gh_dialog_no_ref_error(self):
        import tool_runtime
        tools_dir = Path(__file__).resolve().parents[1] / "tools"
        sui = tool_runtime.read_shared_ui_bundle(tools_dir)
        modals = (tools_dir / "shared_ui_modals.js").read_text(encoding="utf-8")
        self.assertIn("function azuPersistModalSize(", sui)
        self.assertIn("global.azuPersistModalSize = azuPersistModalSize;", sui)
        # Ensure _ensureGhSetupDialog uses azuPersistModalSize and never references undeclared cfg/closed/resizeObs
        gh_start = modals.index("function _ensureGhSetupDialog()")
        gh_end = modals.index("function azuOpenGhSetupModal(")
        gh_body = modals[gh_start:gh_end]
        self.assertIn("azuPersistModalSize(modalEl, 'azu_modal_size_gh_setup'", gh_body)
        self.assertNotIn("cfg.splitKey", gh_body)
        # Ensure azuOpenStepperModal wires azuPersistModalSize and disconnects on close
        st_start = modals.index("function azuOpenStepperModal(")
        st_end = modals.index("global.azuOpenStepperModal = azuOpenStepperModal;")
        st_body = modals[st_start:st_end]
        self.assertIn("azuPersistModalSize(", st_body)
        self.assertIn("stopResizePersist()", st_body)

    def test_diff_ui_toolbar_target_merges_controls_for_wizards_only(self):
        root = Path(__file__).resolve().parents[1]
        du = (root / "tools" / "diff_ui.js").read_text(encoding="utf-8")
        ws = (root / "scripts" / "version_log_studio" / "assets" / "studio_workspace.js").read_text(encoding="utf-8")
        gw = (root / "tools" / "git_workbench_assets" / "gw_github.js").read_text(encoding="utf-8")
        self.assertIn("opts.toolbarTarget", du)
        self.assertIn("azu-diff-inline-acts", du)
        self.assertIn("azu-diff-merged-body", du)
        self.assertIn("toolbarTarget: document.getElementById('pf-diff-toolbar')", ws)
        self.assertIn('data-svg="textareaExpand"', ws)
        self.assertIn("toolbarTarget: q('#gwQpDiffToolbar')", gw)
        self.assertIn('data-svg="textareaExpand"', gw)



    def test_wiz_write_respects_skip_files(self):
        import tempfile
        from tools import init_workflow
        from unittest import mock
        with tempfile.TemporaryDirectory() as td, mock.patch.object(init_workflow, "REGISTRY_PATH", Path(td) / ".managed_repos.json"), mock.patch.object(init_workflow, "BACKUP_ROOT", Path(td) / ".backups"):
            repo = Path(td)
            (repo / ".github" / "workflows").mkdir(parents=True)
            keep_path = repo / ".github" / "workflows" / "release-from-logs.yml"
            keep_path.write_text("original: true\n", encoding="utf-8")
            sent = []
            def _send(payload, status=None):
                sent.append((payload, status))
            data = {
                "overwrite": True,
                "skip_files": [".github/workflows/release-from-logs.yml"],
                "options": {"workflows": ["log_release", "dependabot"], "dependabot_pip": True},
                "lang": "zh-TW",
            }
            init_workflow._wiz_write(_send, lambda: str(repo), data)
            self.assertEqual(len(sent), 1)
            payload = sent[0][0]
            self.assertTrue(payload["ok"])
            self.assertEqual(keep_path.read_text(encoding="utf-8"), "original: true\n")
            self.assertIn(".github/workflows/release-from-logs.yml", payload["skipped"])
            self.assertIn(".github/workflows/release-from-logs.yml", payload["discarded"])
            self.assertIn(".github/dependabot.yml", payload["written"])


    def test_shared_ui_pointer_drag_supports_wheel_and_reorder(self):
        import shutil
        if not shutil.which("node"):
            self.skipTest("node not installed")
        js = r'''
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const listeners = {};
const bodyCls = new Set();
const makeEl = (tag) => {
  const el = {
    tagName: (tag || "DIV").toUpperCase(),
    nodeType: 1,
    style: {},
    dataset: {},
    children: [],
    scrollTop: 0,
    scrollLeft: 0,
    scrollHeight: 800,
    clientHeight: 200,
    _ls: {},
    classList: {
      add: (...c) => c.forEach((x) => el._cls.add(x)),
      remove: (...c) => c.forEach((x) => el._cls.delete(x)),
      contains: (x) => el._cls.has(x),
      toggle: (x, f) => (f ? el._cls.add(x) : el._cls.delete(x)),
    },
    _cls: new Set(),
    addEventListener: (t, fn) => { (el._ls[t] = el._ls[t] || []).push(fn); },
    removeEventListener: (t, fn) => { el._ls[t] = (el._ls[t] || []).filter((f) => f !== fn); },
    appendChild: (c) => { c.parentNode = el; c.parentElement = el; el.children.push(c); return c; },
    contains: (c) => el === c || el.children.includes(c),
    closest: (sel) => (sel === ".row" && el._cls.has("row") ? el : null),
    querySelector: () => null,
    querySelectorAll: (sel) => (sel === ".row" ? el.children : []),
    getBoundingClientRect: () => ({ top: el._top || 0, bottom: (el._top || 0) + 40, left: 0, right: 200, width: 200, height: 40 }),
    removeAttribute: () => {},
  };
  return el;
};
const list = makeEl("DIV");
const r0 = makeEl("DIV"); r0._cls.add("row"); r0._top = 0; list.appendChild(r0);
const r1 = makeEl("DIV"); r1._cls.add("row"); r1._top = 40; list.appendChild(r1);
let hitEl = r1;
const doc = {
  readyState: "loading",
  querySelector: () => null,
  body: { classList: { add: (c) => bodyCls.add(c), remove: (c) => bodyCls.delete(c) }, appendChild: () => {} },
  head: { appendChild: () => {} },
  documentElement: { style: {}, dataset: {}, getAttribute: () => "dark", setAttribute: () => {}, scrollTop: 0, clientHeight: 400, scrollHeight: 800 },
  createElement: makeEl,
  getElementById: () => null,
  querySelectorAll: () => [],
  elementFromPoint: () => hitEl,
  addEventListener: () => {},
  removeEventListener: () => {},
};
doc.scrollingElement = doc.documentElement;
const win = {
  document: doc,
  innerWidth: 1024,
  innerHeight: 768,
  localStorage: { getItem: () => null, setItem: () => {} },
  getComputedStyle: (el) => ({ overflowY: el === list ? "auto" : "visible" }),
  addEventListener: (t, fn) => { (listeners[t] = listeners[t] || []).push(fn); },
  removeEventListener: (t, fn) => { listeners[t] = (listeners[t] || []).filter((f) => f !== fn); },
  requestAnimationFrame: () => 1,
  cancelAnimationFrame: () => {},
  setTimeout,
};
const _ctx = { window: win, document: doc, setTimeout, clearTimeout, Math, Number, Array, Set, Date };
for (const p of process.argv.slice(1)) vm.runInNewContext(fs.readFileSync(p, "utf8"), _ctx);
let moved = null;
win.azuBindDragReorder(list, ".row", (from, to) => { moved = [from, to]; });
list._ls.pointerdown[0]({ button: 0, isPrimary: true, clientX: 10, clientY: 10, target: r0 });
listeners.pointermove[0]({ clientX: 10, clientY: 70, preventDefault: () => {} });
assert.strictEqual(bodyCls.has("azu-dragging-sort"), true);
listeners.wheel[0]({ deltaY: 120, deltaX: 0, deltaMode: 0, preventDefault: () => {}, stopPropagation: () => {} });
assert.strictEqual(list.scrollTop, 120);
listeners.pointerup[0]({ clientX: 10, clientY: 70 });
assert.deepStrictEqual(moved, [0, 1]);
assert.strictEqual(bodyCls.has("azu-dragging-sort"), false);
'''
        proc = subprocess.run(
            [
                "node", "-e", js,
                str(ROOT / "tools" / "shared_ui.js"),
                str(ROOT / "tools" / "shared_ui_widgets.js"),
                str(ROOT / "tools" / "shared_ui_layout.js"),
            ],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        self.assertEqual(proc.returncode, 0)

    def test_shared_ui_tooltip_keycap_formatter(self):
        import json, shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        js_path = Path(__file__).resolve().parents[1] / "tools" / "shared_ui.js"
        code = (
            "const fs = require('fs');"
            "const noop = () => {};"
            "global.window = { addEventListener: noop, dispatchEvent: noop, location: { search: '', pathname: '/' }, matchMedia: () => ({ matches: false, addEventListener: noop }) };"
            "global.document = { readyState: 'loading', addEventListener: noop, documentElement: { lang: '', setAttribute: noop, getAttribute: () => '' }, head: { appendChild: noop }, querySelectorAll: () => [], querySelector: () => null, getElementById: () => null, createElement: () => ({ style: {}, setAttribute: noop, querySelector: () => ({}) }) };"
            "global.localStorage = { getItem: () => null, setItem: noop };"
            f"eval(fs.readFileSync({json.dumps(str(js_path))}, 'utf8'));"
            "const a = window.azuFormatTooltipHtml('Save changes (Ctrl+S)');"
            "const b = window.azuFormatTooltipHtml('Overwrite (auto-backup)');"
            "console.log(JSON.stringify({a, b}));"
        )
        proc = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
        out = json.loads(proc.stdout.strip())
        self.assertIn('<kbd class="azu-tip-kbd">Ctrl+S</kbd>', out["a"])
        self.assertNotIn('<kbd', out["b"])
        self.assertIn('(auto-backup)', out["b"])


    def test_site_preview_shell_raw_404_and_project_hub_automount(self):
        import urllib.error
        import urllib.request
        from tools import project_hub, site_preview

        with tempfile.TemporaryDirectory() as tmp:
            site_dir = Path(tmp)
            (site_dir / "index.html").write_text("<!doctype html><html><body>HELLO_SITE</body></html>", encoding="utf-8")
            (site_dir / "404.html").write_text("<!doctype html><html><body>CUSTOM_404</body></html>", encoding="utf-8")

            # Project Hub auto-mounts azu_site_preview when index.html exists
            mounted = project_hub._detect_repo_builtin_tools(site_dir, [])
            self.assertTrue(any(t["id"] == "azu_site_preview" for t in mounted))
            # Skips duplicate mount if site_preview is already registered locally
            deduped = project_hub._detect_repo_builtin_tools(site_dir, [{"id": "site_preview", "url": "/sp"}])
            self.assertFalse(any(t["id"] == "azu_site_preview" for t in deduped))

            res = site_preview.start_background_preview(site_dir, port=0)
            self.assertTrue(res["ok"])
            base_url = res["url"]
            try:
                with urllib.request.urlopen(base_url, timeout=3) as resp:
                    shell_html = resp.read().decode("utf-8")
                self.assertIn("Site Live Preview", shell_html)
                self.assertIn("/index.html", shell_html)

                with urllib.request.urlopen(base_url + "?raw=1", timeout=3) as resp:
                    raw_html = resp.read().decode("utf-8")
                self.assertIn("HELLO_SITE", raw_html)

                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(base_url + "does-not-exist.html", timeout=3)
                self.assertEqual(ctx.exception.code, 404)
                self.assertIn("CUSTOM_404", ctx.exception.read().decode("utf-8"))
            finally:
                site_preview.stop_background_preview()


    def test_hub_managed_projects_and_open_project_preview_routes(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from tools import init_workflow, site_preview, tool_runtime

        with tempfile.TemporaryDirectory() as tmp:
            site_dir = Path(tmp) / "new_site"
            site_dir.mkdir()
            (site_dir / "index.html").write_text("<!doctype html><html><body>NEW_SITE</body></html>", encoding="utf-8")

            orig_reg = init_workflow.REGISTRY_PATH
            reg_file = Path(tmp) / ".managed_repos.json"
            reg_file.write_text(
                json.dumps([{"repo_name": "new_site", "target_dir": str(site_dir)}]),
                encoding="utf-8",
            )
            init_workflow.REGISTRY_PATH = reg_file
            srv = ThreadingHTTPServer(("127.0.0.1", 0), init_workflow.make_handler(tool_runtime.make_auto_close_state()))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hub/managed-projects", timeout=3) as resp:
                    listed = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(listed["ok"])
                self.assertEqual(len(listed["projects"]), 1)
                self.assertTrue(listed["projects"][0]["has_site"])
                self.assertFalse(listed["projects"][0]["has_logs"])

                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/hub/open-project-preview",
                    data=json.dumps({"target_dir": str(site_dir)}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=3) as resp:
                    launched = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(launched["ok"])
                with urllib.request.urlopen(launched["url"] + "?raw=1", timeout=3) as resp:
                    self.assertIn("NEW_SITE", resp.read().decode("utf-8"))
            finally:
                site_preview.stop_background_preview()
                srv.shutdown()
                srv.server_close()
                init_workflow.REGISTRY_PATH = orig_reg


    def test_hub_metadata_save_and_reset(self):
        from tools import hub_server

        with tempfile.TemporaryDirectory() as tmp:
            cfg_p = Path(tmp) / "tools" / "hub_config.json"
            self.assertFalse(cfg_p.exists())

            res = hub_server.save_hub_metadata(cfg_p, {
                "brand": "MY SITE HUB",
                "title": "我的新網站工具中心",
                "subtitle": "管理靜態網站與預覽",
            })
            self.assertTrue(res["ok"])
            self.assertTrue(cfg_p.is_file())
            saved = json.loads(cfg_p.read_text(encoding="utf-8"))
            self.assertEqual(saved["brand"], "MY SITE HUB")
            self.assertEqual(saved["title"], "我的新網站工具中心")
            self.assertEqual(saved["subtitle"], "管理靜態網站與預覽")

            res_reset = hub_server.save_hub_metadata(cfg_p, {"reset": True})
            self.assertTrue(res_reset["ok"])
            after_reset = json.loads(cfg_p.read_text(encoding="utf-8"))
            self.assertNotIn("brand", after_reset)
            self.assertNotIn("title", after_reset)
            self.assertNotIn("subtitle", after_reset)


class TestDiscordStatusSafeguard(unittest.TestCase):
    def test_multi_tag_status_falls_back_to_primary_token(self):
        self.assertEqual(discord_release.normalize_primary_status("REFACTOR, FEATURE"), "REFACTOR")
        self.assertEqual(discord_release.normalize_primary_status(" , fix / ui "), "FIX")
        self.assertEqual(discord_release.normalize_primary_status(""), "")

        status, summary = discord_release.resolve_summary(
            "## add\n- item",
            "U0.1.0",
            "U0.1.0",
            detail={"status": "REFACTOR, FEATURE", "description": "Workflow refactor"},
        )
        self.assertEqual(status, "REFACTOR")
        self.assertEqual(summary, "[REFACTOR] Workflow refactor")

        payload = discord_release.build_payload(
            {"tag_name": "U0.1.0", "name": "U0.1.0", "body": "## add\n- item", "draft": False},
            "AZUSTOCK/azusvg",
            mention_role_id="123456789012345678",
            config={
                "colors": {"REFACTOR": "#123456"},
                "default_color": "#44D4BE",
                "layout": {"mention_tags": ["REFACTOR"]},
            },
            detail={"status": "REFACTOR, FEATURE", "description": "Workflow refactor"},
        )
        self.assertEqual(payload["embeds"][0]["color"], 0x123456)
        self.assertEqual(payload.get("content"), "<@&123456789012345678>")



class TestGitignoreAndRuleTree(unittest.TestCase):
    def test_merge_and_parse_gitignore_managed_block(self):
        import release_bundle

        existing = "# manual rules\nnode_modules/\n.env\n"
        merged = release_bundle.merge_gitignore_managed_block(existing, ["__pycache__/", "*.py[cod]", ".backups/"])
        self.assertIn("node_modules/", merged)
        self.assertIn(release_bundle.GITIGNORE_BEGIN, merged)
        self.assertIn("__pycache__/", merged)

        parsed = release_bundle.parse_gitignore_entries(merged)
        self.assertTrue(parsed["managed"])
        self.assertEqual(parsed["entries"], ["__pycache__/", "*.py[cod]", ".backups/"])
        self.assertIn("node_modules/", parsed["manual_entries"])
        self.assertIn(".env", parsed["manual_entries"])

        # Re-merging with updated rules replaces only managed block
        updated = release_bundle.merge_gitignore_managed_block(merged, ["desktop.ini"])
        self.assertIn("node_modules/", updated)
        self.assertNotIn("__pycache__/", updated)
        self.assertIn("desktop.ini", updated)

    def test_workflow_generator_builds_managed_gitignore(self):
        import release_bundle
        import workflow_generator

        files, checklist = workflow_generator.build_release_bundle_files({
            "manage_gitignore": True,
            "gitignore_entries": "desktop.ini\n*.min.*\n",
            "_existing_gitignore": "node_modules/\n",
        })
        self.assertIn(".gitignore", files)
        self.assertIn("node_modules/", files[".gitignore"])
        self.assertIn(release_bundle.GITIGNORE_BEGIN, files[".gitignore"])
        self.assertIn("desktop.ini", files[".gitignore"])
        self.assertIn("*.min.*", files[".gitignore"])

    def test_preview_repo_rule_tree_and_wizard_route(self):
        import tempfile
        import release_bundle
        import init_workflow

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "README.md").write_text("# hi\n", encoding="utf-8")
            (root / "desktop.ini").write_text("x", encoding="utf-8")
            (root / "local.log").write_text("log", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "guide.md").write_text("doc", encoding="utf-8")
            (root / ".gitignore").write_text("*.log\n", encoding="utf-8")
            (root / ".gitattributes").write_text("* text=auto\n", encoding="utf-8")

            res_gi = release_bundle.preview_repo_rule_tree(
                root, mode="gitignore", managed_rules="desktop.ini\n"
            )
            self.assertTrue(res_gi["ok"])
            self.assertEqual(res_gi["mode"], "gitignore")
            by_path = {n["path"]: n for n in res_gi["tree"]}
            self.assertTrue(by_path["desktop.ini"]["ignored"])
            self.assertEqual(by_path["desktop.ini"]["kind"], "managed")
            self.assertTrue(by_path["local.log"]["ignored"])
            self.assertEqual(by_path["local.log"]["kind"], "manual")
            self.assertFalse(by_path["README.md"]["ignored"])

            res_ga = release_bundle.preview_repo_rule_tree(
                root, mode="gitattributes", managed_rules="/docs/\n"
            )
            self.assertTrue(res_ga["ok"])
            by_path_ga = {n["path"]: n for n in res_ga["tree"]}
            self.assertTrue(by_path_ga["docs"]["ignored"])
            self.assertEqual(by_path_ga["docs"]["kind"], "managed")
            self.assertTrue(by_path_ga["docs"]["children"][0]["ignored"])

            # Verify POST /api/repo-rule-tree route signature via _wiz_repo_rule_tree
            captured = {}
            def _fake_send(payload, status=200):
                captured["payload"] = payload
                captured["status"] = status
            init_workflow._wiz_repo_rule_tree(
                _fake_send, lambda: str(root), {"mode": "gitignore", "managed_rules": "desktop.ini"}
            )
            self.assertTrue(captured["payload"]["ok"])
            self.assertGreaterEqual(captured["payload"]["ignored_count"], 2)


    def test_preview_rule_tree_bfs_keeps_root_files_and_scoped_ext_patterns(self):
        import tempfile
        import release_bundle

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            big = root / "aaa_big_dir"
            big.mkdir()
            for i in range(40):
                (big / f"f_{i:02d}.png").write_text("x", encoding="utf-8")
            (root / "assets").mkdir()
            (root / "assets" / "hero.png").write_text("x", encoding="utf-8")
            (root / "assets" / "note.txt").write_text("x", encoding="utf-8")
            (root / "README.md").write_text("# hi\n", encoding="utf-8")

            # Small max_nodes still guarantees root files appear first via BFS
            res = release_bundle.preview_repo_rule_tree(
                root, mode="gitignore", managed_rules="assets/*.png\n", max_nodes=15
            )
            top_names = [n["name"] for n in res["tree"]]
            self.assertIn("README.md", top_names)
            self.assertIn("assets", top_names)

            # Scoped folder extension pattern matches only assets/*.png
            res_full = release_bundle.preview_repo_rule_tree(
                root, mode="gitignore", managed_rules="assets/*.png\n", max_nodes=200
            )
            assets_node = next(n for n in res_full["tree"] if n["name"] == "assets")
            kids = {c["name"]: c for c in assets_node["children"]}
            self.assertTrue(kids["hero.png"]["ignored"])
            self.assertEqual(kids["hero.png"]["rule"], "assets/*.png")
            self.assertFalse(kids["note.txt"]["ignored"])
            big_node = next(n for n in res_full["tree"] if n["name"] == "aaa_big_dir")
            self.assertFalse(big_node["children"][0]["ignored"])

    def test_preview_rule_tree_supports_negation_rules(self):
        import tempfile
        import release_bundle

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.json").write_text("{}", encoding="utf-8")
            (root / "keep.json").write_text("{}", encoding="utf-8")
            (root / ".gitignore").write_text("*.json\n!keep.json\n", encoding="utf-8")

            res = release_bundle.preview_repo_rule_tree(root, mode="gitignore", managed_rules="")
            by_name = {n["name"]: n for n in res["tree"]}
            self.assertTrue(by_name["a.json"]["ignored"])
            self.assertFalse(by_name["keep.json"]["ignored"])

    def test_preview_rule_tree_bundle_mode_include_and_exclude(self):
        import tempfile
        import release_bundle

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
            (root / "src" / "temp.pyc").write_bytes(b"0")
            (root / "README.md").write_text("# hi\n", encoding="utf-8")
            (root / "secret.env").write_text("k=v\n", encoding="utf-8")

            res = release_bundle.preview_repo_rule_tree(
                root,
                mode="bundle",
                managed_rules="*.pyc\n",
                include_paths="src/\nREADME.md\n",
            )
            self.assertEqual(res["mode"], "bundle")
            by_name = {n["name"]: n for n in res["tree"]}
            self.assertFalse(by_name["README.md"]["ignored"])
            self.assertTrue(by_name["secret.env"]["ignored"])
            self.assertEqual(by_name["secret.env"]["rule"], "outside include_paths")
            src_kids = {c["name"]: c for c in by_name["src"]["children"]}
            self.assertFalse(src_kids["app.py"]["ignored"])
            self.assertTrue(src_kids["temp.pyc"]["ignored"])
            self.assertEqual(src_kids["temp.pyc"]["kind"], "managed")


    def test_audit6_cli_webhook_svg_and_backup_isolation_fixes(self):
        import io
        import subprocess
        from unittest import mock
        from urllib.error import HTTPError
        from tools import embed_studio, svg_auditor

        # 1. install_to_project.py works when invoked directly as a standalone script
        proc_inst = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "version_log_studio" / "install_to_project.py"), "--help"],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(proc_inst.returncode, 0, proc_inst.stderr)

        # 2. local_ci_check.py supports --help cleanly
        proc_ci = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "local_ci_check.py"), "--help"],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(proc_ci.returncode, 0, proc_ci.stderr)
        self.assertIn("target", proc_ci.stdout.lower())

        # 3. _ep_test_webhook appends thread_id, allows canary/ptb, and surfaces Discord HTTP error JSON
        captured = {}
        class _FakeResp:
            status = 200
            def read(self): return b'{"id": "555"}'
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def _fake_urlopen(req, timeout=15):
            captured["url"] = req.full_url
            return _FakeResp()
        sent = []
        with mock.patch.object(embed_studio, "urlopen", side_effect=_fake_urlopen), \
             mock.patch.object(embed_studio.tool_runtime, "send_json", side_effect=lambda h, d, status=200: sent.append((status, d))):
            embed_studio._ep_test_webhook(None, {
                "webhook_url": "https://canary.discord.com/api/webhooks/123/abc",
                "thread_id": "987654321",
                "payload": {"embeds": [{"title": "ok"}]},
            })
        self.assertEqual(captured["url"], "https://canary.discord.com/api/webhooks/123/abc?thread_id=987654321&wait=true")
        self.assertTrue(sent[-1][1]["ok"])

        err_body = io.BytesIO(b'{"message": "Invalid Form Body", "errors": {"embeds": {}}}')
        http_err = HTTPError("https://discord.com/api/webhooks/1/2", 400, "Bad Request", {}, err_body)
        with mock.patch.object(embed_studio, "urlopen", side_effect=http_err), \
             mock.patch.object(embed_studio.tool_runtime, "send_json", side_effect=lambda h, d, status=200: sent.append((status, d))):
            embed_studio._ep_test_webhook(None, {
                "webhook_url": "https://ptb.discord.com/api/webhooks/1/2",
                "payload": {"embeds": [{}]},
            })
        self.assertIn("Invalid Form Body", sent[-1][1]["error"])
        self.assertIn("embeds", sent[-1][1]["error"])

        # 4. Zero inline <svg> across the entire repository (including site_preview_shell.html)
        rep = svg_auditor.audit_svgs(ROOT)
        self.assertEqual(rep["inline_svgs"], [])
        self.assertEqual(rep["missing_refs"], [])
        self.assertEqual(rep["unused_keys"], [])




class TestWorkflowFullEnhancements(unittest.TestCase):
    def test_community_governance_files_generated(self):
        from tools import workflow_generator
        res = workflow_generator.generate_workflows({"workflows": ["community"], "owner_repo": "AZUSTOCK/demo"})
        files = res["files"]
        self.assertIn(".github/ISSUE_TEMPLATE/bug_report.md", files)
        self.assertIn(".github/ISSUE_TEMPLATE/feature_request.md", files)
        self.assertIn(".github/PULL_REQUEST_TEMPLATE.md", files)
        self.assertIn("SECURITY.md", files)
        self.assertIn("AZUSTOCK/demo", files["SECURITY.md"])

    def test_pre_commit_hook_install_status_uninstall(self):
        import tempfile
        from tools import init_workflow
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".git" / "hooks").mkdir(parents=True)
            st0 = init_workflow.get_pre_commit_status(str(root))
            self.assertTrue(st0["ok"] and st0["is_git"] and not st0["installed"])
            ins = init_workflow.install_pre_commit_hook(str(root), action="install")
            self.assertTrue(ins["ok"] and ins["installed"] and ins["managed"])
            rem = init_workflow.install_pre_commit_hook(str(root), action="uninstall")
            self.assertTrue(rem["ok"] and not rem["installed"])

    def test_gh_health_extracts_required_secrets(self):
        import tempfile
        from unittest import mock
        from tools import init_workflow
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wf = root / ".github" / "workflows"
            wf.mkdir(parents=True)
            (wf / "release.yml").write_text(
                "on:\n  release:\n    types: [published]\n# optional: ${{ secrets.COMMENTED_SECRET }}\nenv:\n  A: ${{ secrets.DISCORD_WEBHOOK }} # ${{ secrets.INLINE_COMMENT_SECRET }}\n  B: ${{ secrets.GITHUB_TOKEN }}\n",
                encoding="utf-8",
            )
            (wf / "reusable-pages.yml").write_text(
                "on:\n  workflow_call:\n    secrets:\n      GH_SYNC_TOKEN:\n        required: false\njobs:\n  b:\n    env:\n      T: ${{ secrets.GH_SYNC_TOKEN }}\n      A: ${{ secrets.ALERT_DISCORD_WEBHOOK }}\n",
                encoding="utf-8",
            )
            with mock.patch("tools.init_workflow.tool_runtime.find_gh_bin", return_value=None):
                res = init_workflow.check_repo_gh_health(str(root))
            self.assertTrue(res["ok"])
            self.assertFalse(res["gh_available"])
            self.assertFalse(res["gh_authenticated"])
            self.assertEqual(res["required_secrets"], ["DISCORD_WEBHOOK"])

    def test_set_repo_gh_secret_validates_and_passes_via_stdin_only(self):
        import tempfile
        from unittest import mock
        from tools import init_workflow
        with tempfile.TemporaryDirectory() as td:
            bad_name = init_workflow.set_repo_gh_secret(td, "GITHUB_BAD", "val")
            self.assertFalse(bad_name["ok"])
            bad_chars = init_workflow.set_repo_gh_secret(td, "bad-name", "val")
            self.assertFalse(bad_chars["ok"])
            empty_val = init_workflow.set_repo_gh_secret(td, "DISCORD_WEBHOOK", "   ")
            self.assertFalse(empty_val["ok"])

            captured = {}
            class _Proc:
                returncode = 0
                stdout = ""
                stderr = ""
            def _fake_run(cmd, **kw):
                captured["cmd"] = list(cmd)
                captured["input"] = kw.get("input")
                return _Proc()

            with mock.patch("tools.init_workflow.tool_runtime.get_gh_status", return_value={"gh_bin": "gh", "authenticated": True}),                  mock.patch("tools.init_workflow.subprocess.run", side_effect=_fake_run):
                ok_res = init_workflow.set_repo_gh_secret(td, "DISCORD_WEBHOOK", "https://discord.example/secret-token")
            self.assertTrue(ok_res["ok"])
            self.assertEqual(captured["cmd"], ["gh", "secret", "set", "DISCORD_WEBHOOK"])
            self.assertNotIn("secret-token", " ".join(captured["cmd"]))
            self.assertEqual(captured["input"], "https://discord.example/secret-token")

    def test_notify_dispatch_multi_repo_parse_and_summary(self):
        import os, tempfile
        from unittest import mock
        from scripts import notify_dispatch

        repos = notify_dispatch.parse_dispatch_repos(
            "AZUSTOCK/site-a, https://github.com/AZUSTOCK/site-b.git\nazustock/site-a ; AZUSTOCK/site-c"
        )
        self.assertEqual(repos, ["AZUSTOCK/site-a", "AZUSTOCK/site-b", "AZUSTOCK/site-c"])

        called_urls = []

        class _DummyResp:
            status = 204
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def _fake_urlopen(req, timeout=20):
            called_urls.append(req.full_url)
            return _DummyResp()

        with tempfile.TemporaryDirectory() as td:
            summary_file = Path(td) / "summary.md"
            env = {
                "GH_TOKEN": "ghp_test_token",
                "DISPATCH_REPO": "AZUSTOCK/self-repo, AZUSTOCK/target-1, AZUSTOCK/target-2",
                "DISPATCH_EVENT": "sync-github-metadata",
                "SOURCE_REPO": "AZUSTOCK/self-repo",
                "RELEASE_TAG": "U1.0.0",
                "GITHUB_STEP_SUMMARY": str(summary_file),
            }
            with mock.patch.dict(os.environ, env, clear=False), mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen):
                rc = notify_dispatch.main()
            self.assertEqual(rc, 0)
            self.assertEqual(
                called_urls,
                [
                    "https://api.github.com/repos/AZUSTOCK/target-1/dispatches",
                    "https://api.github.com/repos/AZUSTOCK/target-2/dispatches",
                ],
            )
            summary_txt = summary_file.read_text(encoding="utf-8")
            self.assertIn("AZUSTOCK/target-1", summary_txt)
            self.assertIn("AZUSTOCK/target-2", summary_txt)
            self.assertIn("Skipped self-dispatch", summary_txt)

    def test_tool_runtime_gh_status_and_install_fallback(self):
        from unittest import mock
        from tools import tool_runtime

        with mock.patch("tools.tool_runtime.find_gh_bin", return_value=None):
            st = tool_runtime.get_gh_status()
            self.assertTrue(st["ok"])
            self.assertFalse(st["gh_available"])
            self.assertFalse(st["authenticated"])
            self.assertTrue(bool(st["install_cmd"]))
            self.assertIn("gh auth login", st["login_cmd"])

        with mock.patch("sys.platform", "linux"), mock.patch("tools.tool_runtime.find_gh_bin", return_value=None):
            res = tool_runtime.install_gh_cli()
            self.assertFalse(res["ok"])
            self.assertFalse(res["ran"])
            self.assertIn("apt", res["command"])

            job = tool_runtime.start_gh_setup_job("install")
            self.assertFalse(job["ok"])
            self.assertFalse(job["supported"])

            bad = tool_runtime.start_gh_setup_job("unknown")
            self.assertFalse(bad["ok"])

            miss = tool_runtime.poll_gh_setup_job("nonexistent_job", 0)
            self.assertFalse(miss["ok"])

            cleaned = tool_runtime._clean_term_chunk("Downloading 10%\rDownloading 100%\n\x1b[32mDone\x1b[0m\n")
            self.assertEqual(cleaned, ["Downloading 100%", "Done"])

            lo = tool_runtime.logout_gh_cli()
            self.assertFalse(lo["ok"])



    def test_sync_registered_repo_merges_disk_options_without_deleting_manual_flags(self):
        from tools import init_workflow
        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = Path(tmp) / "demo_site"
            repo_dir.mkdir(parents=True, exist_ok=True)
            reg_file = Path(tmp) / ".managed_repos.json"
            base_opts = {
                "workflows": ["pages"],
                "owner_repo": "AZUSTOCK/demo_site",
                "default_branch": "main",
                "deploy_branch": "gh-pages",
                "build_command": "python build.py",
                "publish_dir": "dist",
                "check_exif": False,
                "site_health_check": False,
                "pages_alert_webhook": False,
            }
            updated_opts = {
                **base_opts,
                "check_exif": True,
                "site_health_check": True,
                "pages_alert_webhook": True,
            }
            # Write the newer deploy.yml directly to disk (simulating manual edits on target repo)
            gen_new = init_workflow.generate_workflows(updated_opts)
            init_workflow.write_workflows(str(repo_dir), gen_new["files"], overwrite=True)
            deploy_yml = repo_dir / ".github" / "workflows" / "deploy.yml"
            disk_before = deploy_yml.read_text(encoding="utf-8")

            with mock.patch.object(init_workflow, "REGISTRY_PATH", reg_file):
                init_workflow.upsert_registry_entry(str(repo_dir), base_opts, [".github/workflows/deploy.yml"])
                before_list = init_workflow.load_registry_with_status()
                self.assertEqual(len(before_list), 1)
                # Merge-aware sync recognizes manual disk flags and does not propose deleting them
                self.assertEqual(before_list[0]["sync_state"], "up_to_date")

                # Running sync merges disk options into .managed_repos.json without wiping deploy.yml flags
                res = init_workflow.sync_registered_repo(before_list[0])
                self.assertTrue(res["ok"])
                self.assertEqual(res["written"], [])
                self.assertEqual(deploy_yml.read_text(encoding="utf-8"), disk_before)

                after_list = init_workflow.load_registry_with_status()
                self.assertEqual(after_list[0]["sync_state"], "up_to_date")
                self.assertTrue(after_list[0]["options"].get("check_exif"))
                self.assertTrue(after_list[0]["options"].get("site_health_check"))
                self.assertTrue(after_list[0]["options"].get("pages_alert_webhook"))



    def test_hub_backup_manager_cross_tracked_repo_allowlist_and_delete(self):
        from tools import hub_server, init_workflow
        with tempfile.TemporaryDirectory() as tmp:
            hub_root = Path(tmp) / "azu_hub"
            ext_repo = Path(tmp) / "ext_site"
            untracked = Path(tmp) / "secret_other"
            for d in (hub_root, ext_repo, untracked):
                d.mkdir(parents=True, exist_ok=True)
            bk_file = ext_repo / ".azu-backups" / "text_fix_20261217" / "demo.md"
            bk_file.parent.mkdir(parents=True, exist_ok=True)
            bk_file.write_text("backup content", encoding="utf-8")

            reg_file = Path(tmp) / ".managed_repos.json"
            with mock.patch.object(init_workflow, "REGISTRY_PATH", reg_file):
                init_workflow.upsert_registry_entry(str(ext_repo), {"workflows": ["pages"]}, [])
                repos = hub_server.list_backup_target_repos(hub_root, allow_tracked=True)
                paths = [r["path"] for r in repos]
                self.assertIn(str(hub_root.resolve()), paths)
                self.assertIn(str(ext_repo.resolve()), paths)

                # Locked single-repo Project Hub only sees itself
                locked_repos = hub_server.list_backup_target_repos(ext_repo, allow_tracked=False)
                self.assertEqual(len(locked_repos), 1)
                self.assertEqual(locked_repos[0]["path"], str(ext_repo.resolve()))

                # Allowlist permits tracked repo and rejects untracked directory
                resolved = hub_server._resolve_allowed_backup_root(hub_root, str(ext_repo), allow_tracked=True)
                self.assertEqual(resolved, ext_repo.resolve())
                with self.assertRaises(ValueError):
                    hub_server._resolve_allowed_backup_root(hub_root, str(untracked), allow_tracked=True)

                # Listing and deleting backups inside tracked external repo works cleanly
                listed = hub_server.list_repo_backups(resolved)
                self.assertEqual(len(listed["items"]), 1)
                rel = listed["items"][0]["rel_path"]
                del_res = hub_server.delete_repo_backups(resolved, [rel], use_trash=False)
                self.assertTrue(del_res["ok"])
                self.assertEqual(del_res["count"], 1)
                self.assertEqual(del_res["remaining"], [])



class TestGhMultiAccountSwitching(unittest.TestCase):
    def test_parse_gh_auth_accounts_multi_and_legacy(self):
        from tools import tool_runtime

        multi_out = """
github.com
  ✓ Logged in to github.com account work-bot (keyring)
  - Active account: false
  - Git operations protocol: https

  ✓ Logged in to github.com account Kazekawa-azusa (keyring)
  - Active account: true
  - Git operations protocol: https
"""
        active, accs = tool_runtime.parse_gh_auth_accounts(multi_out)
        self.assertEqual(active, "Kazekawa-azusa")
        self.assertEqual(
            accs,
            [
                {"user": "work-bot", "active": False, "protocol": "https", "scopes": []},
                {"user": "Kazekawa-azusa", "active": True, "protocol": "https", "scopes": []},
            ],
        )

        legacy_out = "github.com\n  ✓ Logged in to github.com as solo-dev (oauth_token)\n"
        active2, accs2 = tool_runtime.parse_gh_auth_accounts(legacy_out)
        self.assertEqual(active2, "solo-dev")
        self.assertEqual(accs2, [{"user": "solo-dev", "active": True, "protocol": "", "scopes": []}])

    def test_switch_gh_account_validation_and_success(self):
        from tools import tool_runtime

        with mock.patch.object(tool_runtime, "find_gh_bin", return_value="/usr/bin/gh"):
            bad = tool_runtime.switch_gh_account("", "bad user;rm -rf")
            self.assertFalse(bad["ok"])
            self.assertIn("Invalid GitHub username", bad["error"])

            fake_proc = mock.Mock(returncode=0, stdout="Switched active account for github.com to work-bot", stderr="")
            fake_status = {
                "ok": True,
                "gh_available": True,
                "authenticated": True,
                "active_user": "work-bot",
                "gh_user": "work-bot",
                "accounts": [
                    {"user": "work-bot", "active": True},
                    {"user": "Kazekawa-azusa", "active": False},
                ],
            }
            with mock.patch("subprocess.run", return_value=fake_proc) as m_run, \
                 mock.patch.object(tool_runtime, "get_gh_status", return_value=fake_status), \
                 mock.patch.object(tool_runtime, "get_repo_git_author", return_value={"name": "Work Dev", "email": "dev@work.test"}):
                with tempfile.TemporaryDirectory() as td:
                    res = tool_runtime.switch_gh_account(td, "work-bot")
            self.assertTrue(res["ok"])
            self.assertEqual(res["active_user"], "work-bot")
            self.assertEqual(len(res["accounts"]), 2)
            self.assertEqual(res["git_author"], {"name": "Work Dev", "email": "dev@work.test"})
            self.assertEqual(m_run.call_args[0][0], ["/usr/bin/gh", "auth", "switch", "--user", "work-bot"])

    def test_hub_gh_user_cache_includes_accounts_and_invalidation(self):
        from tools import hub_server, tool_runtime

        hub_server.invalidate_gh_auth_user_cache()
        s1 = {
            "ok": True,
            "gh_available": True,
            "authenticated": True,
            "active_user": "acct-a",
            "accounts": [{"user": "acct-a", "active": True}, {"user": "acct-b", "active": False}],
        }
        s2 = {
            "ok": True,
            "gh_available": True,
            "authenticated": True,
            "active_user": "acct-b",
            "accounts": [{"user": "acct-a", "active": False}, {"user": "acct-b", "active": True}],
        }
        with mock.patch.object(hub_server.tool_runtime, "get_gh_status", side_effect=[s1, s2]) as m_st:
            r1 = hub_server.get_gh_auth_user_cached(ttl=60.0)
            self.assertEqual(r1["user"], "acct-a")
            self.assertEqual(len(r1["accounts"]), 2)
            # Cached hit should not re-query
            r1_cached = hub_server.get_gh_auth_user_cached(ttl=60.0)
            self.assertEqual(r1_cached["user"], "acct-a")
            self.assertEqual(m_st.call_count, 1)
            # Force refresh bypasses cache
            r2 = hub_server.get_gh_auth_user_cached(ttl=60.0, force=True)
            self.assertEqual(r2["user"], "acct-b")
            self.assertEqual(m_st.call_count, 2)
        hub_server.invalidate_gh_auth_user_cache()


class TestGitWorkbenchAdvancedUx(unittest.TestCase):
    def test_git_ls_files_and_local_config_env_hint(self):
        from tools import git_workbench_ext

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Local Tester"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "tester@example.test"], cwd=repo, check=True, capture_output=True)
            (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
            (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md", "app.py"], cwd=repo, check=True, capture_output=True)

            ls_res = git_workbench_ext.git_ls_files(repo, limit=10)
            self.assertTrue(ls_res["ok"])
            self.assertEqual(ls_res["files"], ["README.md", "app.py"])
            self.assertEqual(ls_res["total"], 2)
            self.assertFalse(ls_res["truncated"])

            cfg_res = git_workbench_ext.git_local_config_get(repo)
            self.assertTrue(cfg_res["ok"])
            self.assertEqual(cfg_res["local"]["user.name"], "Local Tester")
            self.assertIn("global_author", cfg_res)
            self.assertIn("credential_helper", cfg_res)


class TestGitWorkbenchGhExt(unittest.TestCase):
    def test_parse_gh_token_scopes_active_account(self):
        from tools import git_workbench_gh_ext

        sample = """
github.com
  ✓ Logged in to github.com account old-user (keyring)
  - Active account: false
  - Token scopes: 'gist', 'read:org'

  ✓ Logged in to github.com account active-user (keyring)
  - Active account: true
  - Token scopes: 'gist', 'read:org', 'repo', 'workflow'
"""
        scopes = git_workbench_gh_ext.parse_gh_token_scopes(sample)
        self.assertEqual(scopes, ["gist", "read:org", "repo", "workflow"])

    def test_gh_ext_input_validations(self):
        from tools import git_workbench_gh_ext

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            bad_var = git_workbench_gh_ext.gh_variable_set(repo, "123-BAD", "val")
            self.assertFalse(bad_var["ok"])
            self.assertIn("Invalid variable name", bad_var["error"])

            bad_issue = git_workbench_gh_ext.gh_issue_toggle(repo, "not-a-num")
            self.assertFalse(bad_issue["ok"])
            self.assertIn("Invalid issue number", bad_issue["error"])

            bad_topic = git_workbench_gh_ext.gh_repo_meta_update(repo, add_topic="Bad Topic!!")
            self.assertFalse(bad_topic["ok"])
            self.assertIn("Invalid topic name", bad_topic["error"])


class TestGitWorkbenchDeepOps(unittest.TestCase):
    def test_conflict_blocks_parse_and_apply(self):
        from tools import git_workbench_deep

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            f = repo / "demo.txt"
            f.write_text(
                "top\n"
                "<<<<<<< HEAD\nours-1\n=======\ntheirs-1\n>>>>>>> feat\n"
                "mid\n"
                "<<<<<<< HEAD\nours-2\n=======\ntheirs-2\n>>>>>>> feat\n"
                "bot\n",
                encoding="utf-8",
            )
            info = git_workbench_deep.git_conflict_blocks_get(repo, "demo.txt")
            self.assertTrue(info["ok"])
            self.assertEqual(info["conflict_count"], 2)

            res = git_workbench_deep.git_conflict_blocks_apply(repo, "demo.txt", ["theirs", "both_ours_first"], stage=True)
            self.assertTrue(res["ok"])
            self.assertEqual(res["resolved_blocks"], 2)
            self.assertEqual(f.read_text(encoding="utf-8"), "top\ntheirs-1\nmid\nours-2\ntheirs-2\nbot\n")

    def test_interactive_rebase_squash_and_reword(self):
        from tools import git_workbench_deep

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.test"], cwd=repo, check=True, capture_output=True)
            for idx, msg in enumerate(("base", "wip 1", "wip 2"), 1):
                (repo / f"f{idx}.txt").write_text(f"{msg}\n", encoding="utf-8")
                subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", msg], cwd=repo, check=True, capture_output=True)

            listed = git_workbench_deep.git_unpushed_commits_list(repo, limit=2)
            self.assertTrue(listed["ok"])
            self.assertEqual(len(listed["commits"]), 2)
            base_sha = listed["base_sha"]
            c1, c2 = listed["commits"]

            rb = git_workbench_deep.git_interactive_rebase_plan(
                repo,
                base_sha,
                [
                    {"sha": c1["sha"], "action": "reword", "message": "feat: combined"},
                    {"sha": c2["sha"], "action": "drop"},
                ],
            )
            self.assertTrue(rb["ok"], rb)
            log_out = subprocess.run(["git", "log", "--pretty=format:%s"], cwd=repo, check=True, capture_output=True, text=True).stdout
            self.assertEqual(log_out.splitlines(), ["feat: combined", "base"])

    def test_managed_pre_commit_hooks_lifecycle_and_custom_guard(self):
        from tools import git_workbench_deep

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            st0 = git_workbench_deep.git_hooks_status(repo)
            self.assertTrue(st0["ok"])
            self.assertFalse(st0["exists"])

            en = git_workbench_deep.git_hooks_set(repo, enabled=True, checks=["repo_guard", "text_inspector"])
            self.assertTrue(en["ok"])
            self.assertTrue(en["managed"])
            self.assertEqual(en["checks"], ["repo_guard", "text_inspector"])

            dis = git_workbench_deep.git_hooks_set(repo, enabled=False)
            self.assertTrue(dis["ok"])
            self.assertFalse(dis["exists"])

            # Custom hook must not be overwritten without force=True
            hook_p = repo / ".git" / "hooks" / "pre-commit"
            hook_p.write_text("#!/bin/sh\necho custom\n", encoding="utf-8")
            blocked = git_workbench_deep.git_hooks_set(repo, enabled=True, checks=["repo_guard"], force=False)
            self.assertFalse(blocked["ok"])
            self.assertIn("custom pre-commit hook", blocked["error"])


    def test_hub_workspace_ops_env_inspect_and_save(self):
        from tools import hub_workspace_ops

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            (repo / ".gitignore").write_text(".env\n", encoding="utf-8")
            (repo / ".env.example").write_text("API_KEY=sample\nDEBUG=true\n", encoding="utf-8")
            (repo / ".env").write_text("API_KEY=secret123\nEXTRA_VAR=ok\n", encoding="utf-8")

            insp = hub_workspace_ops.env_inspect(repo)
            self.assertTrue(insp["ok"])
            self.assertTrue(insp["git_ignored"])
            by_key = {x["key"]: x["status"] for x in insp["items"]}
            self.assertEqual(by_key["API_KEY"], "ok")
            self.assertEqual(by_key["DEBUG"], "missing")
            self.assertEqual(by_key["EXTRA_VAR"], "extra")

            saved = hub_workspace_ops.env_save(
                repo,
                [{"key": "API_KEY", "value": "newval"}, {"key": "DEBUG", "value": "false"}],
            )
            self.assertTrue(saved["ok"])
            self.assertEqual(saved["saved_count"], 2)
            self.assertIn("DEBUG=false", (repo / ".env").read_text(encoding="utf-8"))

            bad = hub_workspace_ops.env_save(repo, [{"key": "BAD KEY!", "value": "1"}])
            self.assertFalse(bad["ok"])

    def test_hub_workspace_ops_cross_repo_search_and_ports(self):
        import threading
        from tools import hub_workspace_ops

        with tempfile.TemporaryDirectory() as td:
            r1 = Path(td) / "alpha"
            r2 = Path(td) / "beta"
            r1.mkdir()
            r2.mkdir()
            (r1 / "main.py").write_text("# TODO: refactor parser\nprint('hi')\n", encoding="utf-8")
            (r2 / "app.js").write_text("// FIXME: check timeout\n", encoding="utf-8")

            res = hub_workspace_ops.cross_repo_search(
                [{"name": "alpha", "path": str(r1)}, {"name": "beta", "path": str(r2)}],
                "TODO|FIXME",
                is_regex=True,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["scanned_repos"], 2)
            self.assertEqual(res["count"], 2)
            repos_hit = {m["repo"] for m in res["matches"]}
            self.assertEqual(repos_hit, {"alpha", "beta"})

            ports = hub_workspace_ops.list_runtime_ports({}, threading.Lock())
            self.assertTrue(ports["ok"])
            self.assertIsInstance(ports["items"], list)


    def test_interactive_rebase_squash_before_reword_preserves_message(self):
        from tools import git_workbench_deep

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.test"], cwd=repo, check=True, capture_output=True)
            for idx, msg in enumerate(("base", "feat a", "squash me", "rename me"), 1):
                (repo / f"s{idx}.txt").write_text(f"{msg}\n", encoding="utf-8")
                subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", msg], cwd=repo, check=True, capture_output=True)

            listed = git_workbench_deep.git_unpushed_commits_list(repo, limit=3)
            self.assertTrue(listed["ok"])
            c1, c2, c3 = listed["commits"]
            rb = git_workbench_deep.git_interactive_rebase_plan(
                repo,
                listed["base_sha"],
                [
                    {"sha": c1["sha"], "action": "pick", "message": ""},
                    {"sha": c2["sha"], "action": "squash", "message": ""},
                    {"sha": c3["sha"], "action": "reword", "message": "chore: final renamed"},
                ],
            )
            self.assertTrue(rb["ok"], rb)
            subjects = subprocess.run(
                ["git", "log", "--pretty=format:%s"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.splitlines()
            self.assertEqual(subjects[0], "chore: final renamed")
            self.assertEqual(subjects[-1], "base")
            self.assertEqual(len(subjects), 3)


    def test_git_workbench_insights_history_signing_large_objects_and_stats(self):
        from tools import git_workbench_insights as gwi

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.test"], cwd=repo, check=True, capture_output=True)

            f = repo / "demo.txt"
            f.write_text("v1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: v1"], cwd=repo, check=True, capture_output=True)

            f.write_text("v2 " + ("x" * 2048) + "\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: v2"], cwd=repo, check=True, capture_output=True)

            hist = gwi.git_file_history(repo, "demo.txt", limit=10)
            self.assertTrue(hist["ok"])
            self.assertEqual(len(hist["commits"]), 2)
            v1_sha = hist["commits"][1]["sha"]

            restored = gwi.git_restore_file_version(repo, "demo.txt", v1_sha)
            self.assertTrue(restored["ok"])
            self.assertEqual(f.read_text(encoding="utf-8"), "v1\n")

            s_set = gwi.git_signing_set(repo, enabled=True, fmt="ssh", signing_key="/tmp/fake_key.pub")
            self.assertTrue(s_set["ok"])
            self.assertTrue(s_set["enabled"])
            self.assertEqual(s_set["format"], "ssh")

            large = gwi.git_large_objects_scan(repo, top_n=5)
            self.assertTrue(large["ok"])
            self.assertGreaterEqual(large["total_blobs"], 2)
            self.assertGreaterEqual(large["items"][0]["size"], 2048)

            ins = gwi.git_repo_insights(repo, days=90)
            self.assertTrue(ins["ok"])
            self.assertEqual(ins["total_commits"], 2)
            self.assertEqual(ins["authors"][0]["name"], "Tester")
            self.assertEqual(ins["hotspots"][0]["path"], "demo.txt")

            fsck = gwi.git_repo_maintain(repo, "fsck")
            self.assertTrue(fsck["ok"])


    def test_release_exclusions_wiki_timeout_and_extracted_assets(self):
        from scripts import build_release_bundle as brb
        from tools import tool_runtime

        ga = (ROOT / ".gitattributes").read_text(encoding="utf-8")
        for expected_line in (
            "/tools/tool_scaffolder_assets/ export-ignore",
            "/tools/i18n_studio_assets/ export-ignore",
            "/tools/guides/tool_scaffolder.md export-ignore",
            "/tools/guides/tool_scaffolder.zh-Hant.md export-ignore",
        ):
            self.assertIn(expected_line, ga)

        for excluded_rel in (
            Path("tools/i18n_studio_assets/i18n_studio.js"),
            Path("tools/tool_scaffolder_assets/tool_scaffolder.js"),
            Path("tools/I18N_GUIDE.zh-Hant.md"),
            Path("tools/guides/tool_scaffolder.md"),
            Path("tools/guides/tool_scaffolder.zh-Hant.md"),
        ):
            self.assertTrue(brb._should_exclude(excluded_rel), f"Should exclude {excluded_rel}")

        rws = (ROOT / ".github/workflows/reusable-wiki-sync.yml").read_text(encoding="utf-8")
        self.assertIn("timeout-minutes:", rws)

        for ns in (
            "dep_auditor",
            "launcher_builder",
            "link_checker",
            "media_pipeline",
            "seo_inspector",
            "text_inspector",
            "webp_converter",
        ):
            resolved = tool_runtime.resolve_ui_asset_path(f"/assets/{ns}/{ns}.js", ROOT)
            self.assertIsNotNone(resolved, f"Asset mount missing for {ns}")
            self.assertTrue(resolved.is_file(), f"Asset file missing for {ns}")

    def test_unified_favicon_svg_hook(self):
        import io
        from tools import tool_runtime

        class _DummyHandler:
            def __init__(self, path):
                self.path = path
                self.headers = {}
                self.status = None
                self.resp_headers = {}
                self.wfile = io.BytesIO()

            def send_response(self, code):
                self.status = int(code)

            def send_header(self, k, v):
                self.resp_headers[k.lower()] = v

            def end_headers(self):
                pass

        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            fake_tools = fake_root / "tools"
            fake_tools.mkdir()
            (fake_tools / "svgs.json").write_text("{}", encoding="utf-8")
            (fake_tools / "i18n_packs.json").write_text("{}", encoding="utf-8")
            (fake_tools / "shared_ui.js").write_text("", encoding="utf-8")
            (fake_tools / "shared_ui_widgets.js").write_text("", encoding="utf-8")
            (fake_tools / "shared_ui_layout.js").write_text("", encoding="utf-8")
            (fake_tools / "markdown.js").write_text("", encoding="utf-8")

            html = b"<html><head><title>T</title></head><body></body></html>"
            with mock.patch.object(tool_runtime, "_resolve_asset_dir", return_value=fake_tools):
                self._assert_favicon_hook_behavior(tool_runtime, fake_root, fake_tools, html, _DummyHandler)

    def _assert_favicon_hook_behavior(self, tool_runtime, fake_root, fake_tools, html, _DummyHandler):
            # Absent favicon.svg -> no broken link tag, HTTP 204 on /favicon.svg and /favicon.ico
            out_absent = tool_runtime.inject_shared_ui(html, fake_root, external_assets=True)
            self.assertNotIn(b'data-azu-wf-shared="favicon"', out_absent)
            h_svg_404 = _DummyHandler("/favicon.svg")
            self.assertTrue(tool_runtime.dispatch_common_tool_get(h_svg_404, "/favicon.svg", asset_root=fake_root))
            self.assertEqual(h_svg_404.status, 204)
            h_ico_404 = _DummyHandler("/favicon.ico")
            self.assertTrue(tool_runtime.dispatch_common_tool_get(h_ico_404, "/favicon.ico", asset_root=fake_root))
            self.assertEqual(h_ico_404.status, 204)

            # Present tools/favicon.svg -> auto-injected link tag + HTTP 200 image/svg+xml
            svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32"/></svg>'
            (fake_tools / "favicon.svg").write_bytes(svg_bytes)
            out_ext = tool_runtime.inject_shared_ui(html, fake_root, external_assets=True)
            self.assertIn(b'rel="icon" type="image/svg+xml" data-azu-wf-shared="favicon" href="/favicon.svg?v=', out_ext)
            out_inline = tool_runtime.inject_shared_ui(html, fake_root, external_assets=False)
            self.assertIn(b'rel="icon" type="image/svg+xml" data-azu-wf-shared="favicon" href="/favicon.svg?v=', out_inline)

            # Respect custom page favicon without duplicating
            custom_html = b'<html><head><link rel="icon" href="/custom.svg"></head><body></body></html>'
            out_custom = tool_runtime.inject_shared_ui(custom_html, fake_root, external_assets=True)
            self.assertNotIn(b'data-azu-wf-shared="favicon"', out_custom)

            h_svg = _DummyHandler("/favicon.svg?v=123")
            self.assertTrue(tool_runtime.dispatch_common_tool_get(h_svg, "/favicon.svg", asset_root=fake_root))
            self.assertEqual(h_svg.status, 200)
            self.assertEqual(h_svg.resp_headers.get("content-type"), "image/svg+xml")
            self.assertEqual(h_svg.wfile.getvalue(), svg_bytes)

            h_shared = _DummyHandler("/assets/shared/favicon.svg?v=123")
            self.assertTrue(tool_runtime.serve_ui_asset(h_shared, "/assets/shared/favicon.svg", wf_root=fake_root))
            self.assertEqual(h_shared.status, 200)
            self.assertEqual(h_shared.resp_headers.get("content-type"), "image/svg+xml")

            # Root assets/favicon.svg takes precedence over tools/favicon.svg
            assets_svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></svg>'
            fake_assets = fake_root / "assets"
            fake_assets.mkdir()
            (fake_assets / "favicon.svg").write_bytes(assets_svg)
            self.assertEqual(tool_runtime.resolve_favicon_path(fake_root), fake_assets / "favicon.svg")
            h_assets = _DummyHandler("/favicon.svg?v=456")
            self.assertTrue(tool_runtime.dispatch_common_tool_get(h_assets, "/favicon.svg", asset_root=fake_root))
            self.assertEqual(h_assets.status, 200)
            self.assertEqual(h_assets.wfile.getvalue(), assets_svg)
            h_shared_assets = _DummyHandler("/assets/shared/favicon.svg?v=456")
            self.assertTrue(tool_runtime.serve_ui_asset(h_shared_assets, "/assets/shared/favicon.svg", wf_root=fake_root))
            self.assertEqual(h_shared_assets.wfile.getvalue(), assets_svg)


    def test_opt_in_remove_deselected_managed_workflows(self):
        import os
        from tools import init_workflow
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            azu_home = root / "_azu_home"
            azu_home.mkdir()
            repo = root / "demo_repo"
            repo.mkdir()
            (repo / ".git").mkdir()

            orig_env = os.environ.get("AZU_HOME")
            os.environ["AZU_HOME"] = str(azu_home)
            try:
                resp = {}
                def _send(payload, status=200):
                    resp.clear()
                    resp.update(payload)
                    resp["_status"] = status

                eff = lambda: str(repo)

                # 1. Install discord + wiki_sync workflows (separate .yml files)
                opts_both = {"workflows": ["discord", "wiki_sync"], "ref": "main"}
                init_workflow._wiz_write(_send, eff, {"options": opts_both, "overwrite": True})
                self.assertTrue(resp.get("ok"), resp)
                wiki_wf = repo / ".github" / "workflows" / "wiki-sync.yml"
                rel_wf = repo / ".github" / "workflows" / "discord-release.yml"
                self.assertTrue(wiki_wf.is_file())
                self.assertTrue(rel_wf.is_file())

                # Add an unmanaged handwritten workflow
                custom_wf = repo / ".github" / "workflows" / "custom-handwritten.yml"
                custom_wf.write_text("name: Custom\non: workflow_dispatch\n", encoding="utf-8")

                # 2. Diff preview after unchecking wiki_sync -> detects ONLY managed deselected file
                opts_only_discord = {"workflows": ["discord"], "ref": "main"}
                init_workflow._wiz_diff_preview(_send, eff, {"options": opts_only_discord})
                self.assertTrue(resp.get("ok"), resp)
                self.assertEqual(resp.get("deselected_managed_files"), [".github/workflows/wiki-sync.yml"])

                # 3. Default write (remove_deselected omitted / False) keeps wiki-sync.yml untouched
                init_workflow._wiz_write(_send, eff, {"options": opts_only_discord, "overwrite": False})
                self.assertTrue(resp.get("ok"), resp)
                self.assertEqual(resp.get("removed"), [])
                self.assertTrue(wiki_wf.is_file())
                self.assertTrue(custom_wf.is_file())

                # 4. Opt-in write (remove_deselected=True, overwrite=False) backs up & deletes ONLY wiki-sync.yml
                init_workflow._wiz_write(_send, eff, {"options": opts_only_discord, "overwrite": False, "remove_deselected": True})
                self.assertTrue(resp.get("ok"), resp)
                self.assertEqual(resp.get("removed"), [".github/workflows/wiki-sync.yml"])
                self.assertEqual(resp.get("removed_deselected"), [".github/workflows/wiki-sync.yml"])
                self.assertFalse(wiki_wf.is_file())
                self.assertTrue(rel_wf.is_file())
                self.assertTrue(custom_wf.is_file())
                self.assertTrue(resp.get("backup_path"))
                self.assertTrue((Path(resp["backup_path"]) / ".github" / "workflows" / "wiki-sync.yml").is_file())

                # 5. Registry cleaned up -> subsequent diff preview reports no deselected files
                entry = init_workflow._find_registry_entry(str(repo))
                self.assertIsNotNone(entry)
                self.assertNotIn(".github/workflows/wiki-sync.yml", entry.get("template_hashes") or {})
                init_workflow._wiz_diff_preview(_send, eff, {"options": opts_only_discord})
                self.assertEqual(resp.get("deselected_managed_files"), [])
            finally:
                if orig_env is None:
                    os.environ.pop("AZU_HOME", None)
                else:
                    os.environ["AZU_HOME"] = orig_env


    def test_separate_package_name_and_pypi_package_distribution(self) -> None:
        from tools.init_workflow import generate_workflows, inspect_target_dir, validate_options
        info = inspect_target_dir(str(Path(__file__).resolve().parent.parent))
        self.assertTrue(info["valid"])
        self.assertEqual(info["detected_package"], "azu_workflows")
        self.assertEqual(info["detected_pypi_package"], "azu-workflows")

        opts = {
            "workflows": ["discord", "log_release", "pypi"],
            "package_name": "azu_workflows",
            "pypi_package": "azu-workflows",
        }
        self.assertEqual(validate_options(opts), [])
        files = generate_workflows(opts)["files"]
        self.assertIn('package_name: "azu_workflows"', files[".github/workflows/release.yml"])
        self.assertIn('pypi_package: "azu-workflows"', files[".github/workflows/release.yml"])
        sh_files = generate_workflows({**opts, "self_hosted": True})["files"]
        self.assertIn('package_name: "azu_workflows"', sh_files[".github/workflows/pypi-publish.yml"])
        self.assertIn('pypi_package: "azu-workflows"', sh_files[".github/workflows/release.yml"])

        bad_errs = validate_options({
            "workflows": ["discord", "pypi"],
            "package_name": "azu_workflows",
            "pypi_package": "bad pkg!",
        })
        self.assertTrue(any("pypi_package" in e for e in bad_errs))

if __name__ == "__main__":
    unittest.main()
