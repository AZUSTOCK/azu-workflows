"""Unit tests for azu-workflows scripts, config, and workflow YAML files."""
import json
import sys
import tempfile
import unittest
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
            bundled = brb.build_local_tools_bundle(Path(__file__).resolve().parent.parent, out_zip)
            self.assertTrue(out_zip.is_file())
            self.assertIn("tools/project_hub.py", bundled)
            self.assertIn("tools/init_workflow.py", bundled)
            self.assertIn("scripts/discord_release.py", bundled)
            self.assertIn("azu_hub.bat", bundled)
            # Maintainer-only and personal files must be excluded
            for forbidden in (
                "tools/i18n_studio.py",
                "tools/tool_scaffolder.py",
                "tools/.managed_repos.json",
                "tool_scaffolder.bat",
            ):
                self.assertNotIn(forbidden, bundled)
            self.assertFalse(any(p.startswith("tests/") or p.startswith("logs/") for p in bundled))
            self.assertFalse(any(p.startswith("examples/azustock.github.io/") for p in bundled))
            # Bundled hub_config.json should filter out excluded maintainer tool cards
            with zipfile.ZipFile(out_zip, "r") as zf:
                hc = json.loads(zf.read("tools/hub_config.json").decode("utf-8"))
            ids = {t.get("id") for t in hc.get("tools", [])}
            self.assertNotIn("tool-scaffolder", ids)
            self.assertNotIn("i18n-studio", ids)
            self.assertIn("wizard", ids)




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
        self.assertNotIn("changelog_url:", yml)


if __name__ == "__main__":
    unittest.main()
