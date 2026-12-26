"""Unit tests for Wave 15 new tools (svg_studio, seo_inspector, dep_auditor) & Hub health helpers."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import dep_auditor, hub_server, init_workflow, seo_inspector, svg_studio  # noqa: E402


class TestSvgStudio(unittest.TestCase):
    def test_autodetect_nested_config_svgs_and_crud(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg_dir = root / "tools" / "config"
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "svgs.json").write_text(
                json.dumps({"star": '<svg viewBox="0 0 24 24"><path d="M0 0"/></svg>', "unusedIcon": '<svg viewBox="0 0 24 24"><circle r="2"/></svg>'}),
                encoding="utf-8",
            )
            (root / "index.html").write_text('<span data-svg="star"></span>', encoding="utf-8")

            scan = svg_studio.scan_svg_workspace(str(root))
            self.assertTrue(scan["ok"])
            self.assertEqual(scan["registry_rel"], "tools/config/svgs.json")
            self.assertEqual(scan["summary"]["total"], 2)
            self.assertEqual(scan["summary"]["used"], 1)
            self.assertEqual(scan["summary"]["unused"], 1)

            opt = svg_studio.optimize_svg_markup('<?xml version="1.0"?><!-- c --><svg xmlns="http://www.w3.org/2000/svg" fill="#ff0000"><path d="M1 1"/></svg>', to_current_color=True)
            self.assertNotIn("<?xml", opt)
            self.assertIn('fill="currentColor"', opt)

            up = svg_studio.upsert_svg_key(str(root), "newKey", '<svg viewBox="0 0 24 24" fill="#123456"><path d="M0 0"/></svg>')
            self.assertTrue(up["ok"])
            self.assertIn('fill="currentColor"', up["svg"])

            rm = svg_studio.delete_svg_keys(str(root), ["unusedIcon"])
            self.assertTrue(rm["ok"])
            self.assertEqual(rm["removed"], ["unusedIcon"])


    def test_rename_array_variants_hyphen_reject_and_markdown_refs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg_dir = root / "tools" / "config"
            cfg_dir.mkdir(parents=True)
            svg_a = '<svg viewBox="0 0 12 10"><polygon points="6,1 11,10 1,10"/></svg>'
            svg_b = '<svg viewBox="0 0 12 10" fill="none" stroke="currentColor"><polygon points="6,2 10,9 2,9"/></svg>'
            (cfg_dir / "svgs.json").write_text(
                json.dumps({"check-off": svg_a, "endMarker": [svg_a, svg_b], "articleOnly": svg_a}),
                encoding="utf-8",
            )
            (root / "article.md").write_text("Test :svg[articleOnly|ok]: here\n", encoding="utf-8")

            scan = svg_studio.scan_svg_workspace(str(root))
            self.assertTrue(scan["ok"])
            by_key = {it["key"]: it for it in scan["items"]}
            self.assertTrue(by_key["endMarker"]["is_array"])
            self.assertEqual(len(by_key["endMarker"]["variants"]), 2)
            self.assertEqual(by_key["endMarker"]["svg"], svg_a)
            self.assertTrue(by_key["articleOnly"]["used"])
            self.assertEqual(by_key["articleOnly"]["refs"], ["article.md"])

            bad = svg_studio.upsert_svg_key(str(root), "bad-key", svg_a)
            self.assertFalse(bad["ok"])

            ren = svg_studio.upsert_svg_key(str(root), "checkOff", svg_a, old_key="check-off")
            self.assertTrue(ren["ok"])
            self.assertEqual(ren["renamed_from"], "check-off")
            saved = json.loads((cfg_dir / "svgs.json").read_text(encoding="utf-8"))
            self.assertEqual(list(saved.keys()), ["checkOff", "endMarker", "articleOnly"])

            arr_res = svg_studio.upsert_svg_key(str(root), "endMarker", [svg_a, svg_b])
            self.assertTrue(arr_res["ok"])
            self.assertTrue(arr_res["is_array"])
            saved2 = json.loads((cfg_dir / "svgs.json").read_text(encoding="utf-8"))
            self.assertIsInstance(saved2["endMarker"], list)
            self.assertEqual(len(saved2["endMarker"]), 2)


class TestSeoInspector(unittest.TestCase):
    def test_seo_scan_html_robots_sitemap_and_local_og(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "assets").mkdir()
            (root / "assets" / "og.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (root / "index.html").write_text(
                '<!DOCTYPE html><html><head>'
                '<title>Azustock</title>'
                '<meta name="description" content="Personal site">'
                '<meta property="og:title" content="Azustock">'
                '<meta property="og:description" content="Desc">'
                '<meta property="og:image" content="https://azustock.com/assets/og.png">'
                '<meta name="twitter:card" content="summary_large_image">'
                '<link rel="canonical" href="https://azustock.com/">'
                '<link rel="icon" href="/assets/og.png">'
                '</head><body></body></html>',
                encoding="utf-8",
            )
            (root / "robots.txt").write_text("User-agent: GPTBot\nDisallow: /\nUser-agent: ClaudeBot\nDisallow: /\n", encoding="utf-8")
            (root / "sitemap.xml").write_text(
                '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                '<url><loc>https://azustock.com/</loc></url>'
                '<url><loc>https://azustock.com/missing.html</loc></url>'
                '</urlset>',
                encoding="utf-8",
            )
            res = seo_inspector.inspect_site_seo(str(root))
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["page_count"], 1)
            self.assertEqual(res["pages"][0]["score"], 100)
            self.assertEqual(res["pages"][0]["local_og_image"], "assets/og.png")
            self.assertEqual(res["summary"]["ai_bots_blocked"], 2)
            self.assertEqual(res["site_files"]["sitemap"]["missing_on_disk"], ["https://azustock.com/missing.html"])


class TestDepAuditor(unittest.TestCase):
    def test_workflow_audit_and_atomic_upgrade(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wf = root / ".github" / "workflows"
            wf.mkdir(parents=True)
            yml = wf / "ci.yml"
            yml.write_text(
                "jobs:\n  build:\n    steps:\n"
                "      - uses: actions/checkout@v3\n"
                "      - uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-pages-deploy.yml@main\n",
                encoding="utf-8",
            )
            (root / "package.json").write_text(json.dumps({"dependencies": {"esbuild": "^0.24.0"}}), encoding="utf-8")

            rep = dep_auditor.audit_dependencies_and_workflows(str(root))
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["summary"]["workflow_uses"], 2)
            self.assertEqual(rep["summary"]["outdated_or_warn"], 1)
            self.assertEqual(rep["summary"]["reusable_workflows"], 1)
            self.assertEqual(rep["summary"]["packages"], 1)

            upg = dep_auditor.upgrade_workflow_action(str(root), ".github/workflows/ci.yml", "actions/checkout@v3", "actions/checkout@v4")
            self.assertTrue(upg["ok"])
            self.assertIn("actions/checkout@v4", yml.read_text(encoding="utf-8"))


class TestHubHealthAndGhRuns(unittest.TestCase):
    def test_repo_health_and_gh_log_validation(self):
        res = hub_server.inspect_tracked_repos_health(ROOT)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["count"], 1)
        bad_log = init_workflow.fetch_gh_run_failed_log(str(ROOT), "not-a-number")
        self.assertFalse(bad_log["ok"])



    def test_cli_check_json_modes(self):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = dep_auditor.main(["--root", str(ROOT), "--json"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertTrue(parsed["ok"])

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = svg_studio.main(["--root", str(ROOT), "--check", "--json"])
        self.assertEqual(rc2, 0)
        parsed2 = json.loads(buf2.getvalue())
        self.assertEqual(parsed2["summary"]["unused"], 0)


    def test_split_ui_assets_resolution_and_security(self):
        from tools import tool_runtime
        for url in (
            "/assets/vls/studio.css",
            "/assets/vls/studio_core.js",
            "/assets/vls/studio_workspace.js",
            "/assets/vls/studio_preflight.js",
            "/assets/hub/hub.css",
            "/assets/hub/hub_core.js",
            "/assets/hub/hub_tasks.js",
            "/assets/hub/hub_modals.js",
            "/assets/hub/hub_projects.js",
            "/assets/wizard/init_workflow.css",
            "/assets/wizard/wizard_core.js",
            "/assets/wizard/wizard_builders.js",
            "/assets/wizard/wizard_registry.js",
            "/assets/embed/embed_studio.css",
            "/assets/embed/embed_studio.js",
            "/assets/image/image_tool.css",
            "/assets/image/image_tool.js",
            "/assets/shared_lib/shared_lib.css",
            "/assets/shared_lib/shared_lib.js",
        ):
            resolved = tool_runtime.resolve_ui_asset_path(url, wf_root=ROOT)
            self.assertIsNotNone(resolved, f"Asset not resolved: {url}")
            self.assertTrue(resolved.is_file(), f"Asset missing on disk: {url}")
        # Reject path traversal and non-css/js files
        self.assertIsNone(tool_runtime.resolve_ui_asset_path("/assets/hub/../hub.html", wf_root=ROOT))
        self.assertIsNone(tool_runtime.resolve_ui_asset_path("/assets/unknown/foo.js", wf_root=ROOT))

    def test_init_workflow_default_root_routes_for_new_tools(self):
        from tools import init_workflow
        sent = {}

        class _FakeHandler:
            def send_response(self, code): sent["status"] = code
            def send_header(self, k, v): pass
            def end_headers(self): pass
            class _WFile:
                def write(self, data): sent["body"] = data
            wfile = _WFile()

        for route in ("/api/svg-studio/default-root", "/api/seo/default-root", "/api/dep-auditor/default-root"):
            sent.clear()
            ok = init_workflow._serve_default_root(_FakeHandler(), route, default_root=ROOT)
            self.assertTrue(ok)
            self.assertEqual(sent.get("status"), 200)
            payload = json.loads(sent["body"].decode("utf-8"))
            self.assertTrue(payload.get("ok"))
            self.assertEqual(payload.get("root"), str(ROOT))


    def test_hub_probe_hierarchical_logs_and_health_scan(self):
        import hub_server

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "demo_repo"
            (repo / "logs" / "U0.0" / "U0.0.6").mkdir(parents=True)
            (repo / "logs" / "U0.0" / "U0.0.6" / "detail.json").write_text("{}", encoding="utf-8")
            (repo / "logs" / "U0.0" / "U0.0.10").mkdir(parents=True)
            (repo / "logs" / "U0.0" / "U0.0.10" / "detail.json").write_text("{}", encoding="utf-8")
            (repo / "logs" / "_template").mkdir(parents=True)
            (repo / "logs" / "_template" / "detail.json").write_text("{}", encoding="utf-8")

            rec = hub_server._probe_single_repo_health(repo, "demo_repo")
            self.assertTrue(rec["exists"])
            self.assertFalse(rec["in_git"])
            self.assertEqual(rec["latest_log_version"], "U0.0.10")

        health = hub_server.inspect_tracked_repos_health(ROOT)
        self.assertTrue(health.get("ok"))
        self.assertIsInstance(health.get("repos"), list)
        self.assertGreaterEqual(len(health["repos"]), 1)

    def test_run_audit_tool_cli_helper(self):
        import io
        from contextlib import redirect_stdout
        import tool_runtime

        with tempfile.TemporaryDirectory() as td:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = tool_runtime.run_audit_tool_cli(
                    ["--root", td, "--json", "--check"],
                    description="Demo Audit",
                    label="Demo",
                    default_root=Path(td),
                    scan_fn=lambda r: {"ok": True, "root": r, "issues": 0},
                    format_summary=lambda rep: "ok",
                    has_failure=lambda rep: rep.get("issues", 0) > 0,
                    create_handler_fn=lambda r: None,
                )
            self.assertEqual(rc, 0)
            out = json.loads(buf.getvalue())
            self.assertTrue(out["ok"])

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = tool_runtime.run_audit_tool_cli(
                    ["--root", td, "--check"],
                    description="Demo Audit",
                    label="Demo",
                    default_root=Path(td),
                    scan_fn=lambda r: {"ok": True, "issues": 2},
                    format_summary=lambda rep: f"issues={rep['issues']}",
                    has_failure=lambda rep: rep.get("issues", 0) > 0,
                    create_handler_fn=lambda r: None,
                )
            self.assertEqual(rc2, 1)
            self.assertIn("issues=2", buf2.getvalue())


class TestWave20LauncherLinkPwa(unittest.TestCase):
    def test_launcher_builder_cs_reg_and_protocol_dispatch(self):
        from tools import launcher_builder

        env = launcher_builder.inspect_launcher_env(ROOT)
        self.assertTrue(env["ok"])
        self.assertGreaterEqual(env["summary"]["bat_count"], 1)
        self.assertGreaterEqual(env["summary"]["preset_count"], 8)

        cs = launcher_builder.generate_launcher_cs(
            target_path=str(ROOT / "tools" / "project_hub.py"),
            mode="python",
            hide_console=True,
        )
        self.assertTrue(cs["ok"])
        self.assertIn("ProcessStartInfo", cs["cs_source"])
        self.assertIn("CreateNoWindow = HideConsole", cs["cs_source"])

        with tempfile.TemporaryDirectory() as td:
            built = launcher_builder.build_native_exe(
                output_dir=td,
                app_name="AzuHub",
                target_path=str(ROOT / "tools" / "project_hub.py"),
                hide_console=True,
            )
            self.assertTrue(built["ok"])
            self.assertTrue(Path(built.get("exe_path") or built.get("cs_path")).is_file())

        reg = launcher_builder.generate_protocol_reg("azu")
        self.assertTrue(reg["ok"])
        self.assertIn("HKEY_CURRENT_USER\\Software\\Classes\\azu", reg["reg_content"])

        parsed = launcher_builder.parse_azu_protocol_url(f"azu://seo-inspector?repo={ROOT}&port=8123")
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["tool_id"], "seo-inspector")
        self.assertIn("--port", parsed["cmd"])

        bad = launcher_builder.parse_azu_protocol_url("azu://evil-shell-cmd")
        self.assertFalse(bad["ok"])

        dry = launcher_builder.dispatch_protocol_url("azu://hub", dry_run=True)
        self.assertTrue(dry["ok"])
        self.assertEqual(dry["tool_id"], "hub")

    def test_seo_inspector_pwa_manifest_and_sw(self):
        from tools import seo_inspector

        with tempfile.TemporaryDirectory() as td:
            site = Path(td)
            (site / "icons").mkdir()
            (site / "icons" / "icon-192.png").write_bytes(b"png")
            (site / "icons" / "icon-512.png").write_bytes(b"png")
            (site / "app.js").write_text("console.log(1);", encoding="utf-8")
            (site / "index.html").write_text(
                '<!doctype html><html><head><title>Demo</title>'
                '<link rel="manifest" href="/manifest.json"></head>'
                '<body><script>navigator.serviceWorker.register("/sw.js");</script></body></html>',
                encoding="utf-8",
            )
            (site / "manifest.json").write_text(
                json.dumps({
                    "name": "Demo App",
                    "short_name": "Demo",
                    "start_url": "/",
                    "display": "standalone",
                    "theme_color": "#0ea5e9",
                    "background_color": "#0f172a",
                    "icons": [
                        {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
                        {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
                    ],
                }),
                encoding="utf-8",
            )
            (site / "sw.js").write_text(
                'const CACHE_NAME = "demo-v1"; const ASSETS = ["/index.html", "/app.js", "/missing.css"];',
                encoding="utf-8",
            )
            rep = seo_inspector.inspect_site_seo(str(site))
            self.assertTrue(rep["ok"])
            pwa = rep["pwa"]
            self.assertGreaterEqual(pwa["score"], 85)
            self.assertTrue(pwa["manifest"]["exists"])
            self.assertTrue(pwa["manifest"]["has_192"])
            self.assertTrue(pwa["manifest"]["has_512"])
            self.assertTrue(pwa["manifest"]["has_maskable"])
            self.assertTrue(pwa["service_worker"]["exists"])
            self.assertIn("demo-v1", pwa["service_worker"]["cache_names"])
            self.assertTrue(any("missing.css" in w for w in pwa["warnings"]))

    def test_hub_dispatch_utility_tool_post_for_all_direct_tools(self):
        import init_workflow

        sent = {}

        class _WFile:
            def write(self, data):
                sent["body"] = data

        class _FakeHandler:
            def send_response(self, status):
                sent["status"] = status

            def send_header(self, k, v):
                pass

            def end_headers(self):
                pass

            wfile = _WFile()

        for route, payload in (
            ("/api/svg-studio/scan", {"target_dir": str(ROOT)}),
            ("/api/seo/scan", {"target_dir": str(ROOT)}),
            ("/api/dep-auditor/scan", {"target_dir": str(ROOT)}),
            ("/api/launcher/inspect", {"target_dir": str(ROOT)}),
            ("/api/link-checker/scan", {"target_dir": str(ROOT), "dry_run": True}),
            ("/api/release-bundle/preview", {"target_dir": str(ROOT)}),
        ):
            sent.clear()
            ok = init_workflow.dispatch_utility_tool_post(_FakeHandler(), route, payload, default_root=ROOT)
            self.assertTrue(ok, f"Route failed to dispatch: {route}")
            self.assertEqual(sent.get("status"), 200, f"Unexpected status for {route}")
            data = json.loads(sent["body"].decode("utf-8"))
            self.assertTrue(data.get("ok"), f"Payload not ok for {route}: {data}")

    def test_new_tools_bilingual_guides_resolve(self):
        import tool_runtime

        for slug in ("svg-studio", "seo-inspector", "dep-auditor", "link-checker", "launcher-builder", "git-workbench", "release-bundle"):
            en_path = tool_runtime.resolve_tool_guide_path(ROOT, "", slug)
            self.assertTrue(en_path.is_file(), f"Missing EN guide for {slug}")
            self.assertNotEqual(en_path.name, "GUIDE.md", f"{slug} fell back to generic GUIDE.md")
            zh_path = tool_runtime.resolve_localized_guide(en_path, "zh-Hant")
            self.assertTrue(zh_path is not None and zh_path.is_file() and zh_path.name.endswith(".zh-Hant.md"))



class TestWave23GitWorkbenchAndReleaseBundle(unittest.TestCase):
    def _init_temp_git_repo(self, td: str) -> Path:
        import subprocess
        repo = Path(td)
        subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
        (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
        (repo / "app.py").write_text("print('v1')\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
        return repo

    def test_git_workbench_stash_branch_discard_undo_revert_ignore(self):
        import subprocess
        from tools import git_workbench

        with tempfile.TemporaryDirectory() as td:
            repo = self._init_temp_git_repo(td)

            # 1. Inspect
            st = git_workbench.inspect_git_workbench(repo)
            self.assertTrue(st["ok"])
            self.assertEqual(st["branch"], "main")
            self.assertEqual(len(st["commits"]), 1)

            # 2. Discard with backup
            (repo / "app.py").write_text("print('dirty')\n", encoding="utf-8")
            disc = git_workbench.git_discard_file(repo, "app.py")
            self.assertTrue(disc["ok"])
            self.assertTrue(disc.get("backup_rel"))
            self.assertTrue((repo / disc["backup_rel"]).is_file())
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8"), "print('v1')\n")

            # 3. Stash push / show / pop
            (repo / "app.py").write_text("print('stashed')\n", encoding="utf-8")
            sp = git_workbench.git_stash_push(repo, message="wip-test")
            self.assertTrue(sp["ok"])
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8"), "print('v1')\n")
            sh = git_workbench.git_stash_show(repo, "stash@{0}")
            self.assertTrue(sh["ok"])
            self.assertIn("stashed", sh["diff"])
            pop = git_workbench.git_stash_action(repo, "stash@{0}", "pop")
            self.assertTrue(pop["ok"])
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8"), "print('stashed')\n")

            # 4. Commit + diff + soft undo (unpushed)
            subprocess.run(["git", "add", "app.py"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: update app"], cwd=repo, check=True, capture_output=True)
            st2 = git_workbench.inspect_git_workbench(repo)
            top_sha = st2["commits"][0]["hash"]
            diff = git_workbench.git_commit_diff(repo, top_sha)
            self.assertTrue(diff["ok"])
            self.assertIn("stashed", diff["diff"])

            undone = git_workbench.git_undo_last_commit(repo)
            self.assertTrue(undone["ok"])
            st3 = git_workbench.inspect_git_workbench(repo)
            self.assertEqual(len(st3["commits"]), 1)

            # 5. Re-commit and safe revert
            subprocess.run(["git", "commit", "-m", "feat: update app 2"], cwd=repo, check=True, capture_output=True)
            top2 = git_workbench.inspect_git_workbench(repo)["commits"][0]["hash"]
            rev = git_workbench.git_revert_commit(repo, top2)
            self.assertTrue(rev["ok"])
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8"), "print('v1')\n")

            # 6. Branch create, switch, delete merged
            cr = git_workbench.git_branch_create(repo, "feat/demo")
            self.assertTrue(cr["ok"])
            sw = git_workbench.git_branch_switch(repo, "main")
            self.assertTrue(sw["ok"])
            dm = git_workbench.git_branch_delete_merged(repo)
            self.assertTrue(dm["ok"])
            self.assertIn("feat/demo", dm["deleted"])

            # 7. Ignore and untrack
            (repo / "secret.local").write_text("abc", encoding="utf-8")
            subprocess.run(["git", "add", "secret.local"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "track secret"], cwd=repo, check=True, capture_output=True)
            ig = git_workbench.git_ignore_and_untrack(repo, "secret.local")
            self.assertTrue(ig["ok"])
            self.assertTrue((repo / "secret.local").is_file())
            self.assertIn("secret.local", (repo / ".gitignore").read_text(encoding="utf-8"))

    def test_release_bundle_preview_save_and_build(self):
        from tools import release_bundle

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "src").mkdir()
            (repo / "tests").mkdir()
            (repo / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")
            (repo / "tests" / "test_main.py").write_text("assert True\n", encoding="utf-8")

            cfg = {
                "zip_name": "{repo}-{tag}.zip",
                "wrap_root_dir": True,
                "sha256": True,
                "version_json": True,
                "include_paths": [],
                "exclude_globs": ["tests/"],
            }
            saved = release_bundle.save_repo_bundle_config(repo, cfg)
            self.assertTrue(saved["ok"])
            self.assertTrue((repo / ".release_bundle.json").is_file())

            prev = release_bundle.preview_release_bundle(repo, version_tag="v2.0.0")
            self.assertTrue(prev["ok"])
            self.assertTrue(prev["config_exists"])
            self.assertIn("src/main.py", prev["included_sample"])
            self.assertIn("tests/test_main.py", prev["excluded_sample"])
            self.assertGreater(prev["total_bytes"], 0)
            self.assertTrue(prev["folder_breakdown"])

            built = release_bundle.build_generic_release_bundle(
                repo, cfg, repo / "dist", version_tag="v2.0.0"
            )
            self.assertTrue(Path(built["zip_path"]).is_file())
            self.assertTrue(Path(built["sha256_path"]).is_file())
            self.assertIn("version.json", built["files"])


    def test_wave24_staged_discard_tags_gh_signatures_launcher_and_prune_backups(self):
        import os, subprocess, time
        from tools import git_workbench, hub_server, launcher_builder, release_bundle

        # 1. Launcher protocol allows git-workbench & release-bundle
        for tid in ("git-workbench", "release-bundle"):
            parsed = launcher_builder.parse_azu_protocol_url(f"azu://{tid}?repo={ROOT}")
            self.assertTrue(parsed["ok"], f"Failed protocol parse for {tid}: {parsed}")
            self.assertIn("--root", parsed["cmd"])

        # 2. Staged file discard reverts to HEAD + Tag create/list/delete + gh signature kwargs
        with tempfile.TemporaryDirectory() as td:
            repo = self._init_temp_git_repo(td)
            (repo / "app.py").write_text("print('staged-dirty')\n", encoding="utf-8")
            subprocess.run(["git", "add", "app.py"], cwd=repo, check=True, capture_output=True)
            disc = git_workbench.git_discard_file(repo, "app.py")
            self.assertTrue(disc["ok"])
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8"), "print('v1')\n")

            tc = git_workbench.git_tag_create(repo, "v1.0.0", "First release")
            self.assertTrue(tc["ok"])
            insp = git_workbench.inspect_git_workbench(repo)
            self.assertEqual(insp["summary"]["tag_count"], 1)
            self.assertEqual(insp["tags"][0]["name"], "v1.0.0")
            td_res = git_workbench.git_tag_delete(repo, "v1.0.0")
            self.assertTrue(td_res["ok"])

            # Verify gh_rerun_failed_run & gh_create_draft_release accept failed_only and files kwargs
            r_bad = git_workbench.gh_rerun_failed_run(repo, "not-a-number", failed_only=False)
            self.assertFalse(r_bad["ok"])
            d_bad = git_workbench.gh_create_draft_release(repo, "bad tag!", files=[str(repo / "README.md")])
            self.assertFalse(d_bad["ok"])

            # 3. Backup prune removes old snapshots under .azu-backups/git_discard/
            old_snap = repo / ".azu-backups" / "git_discard" / "20200101_000000"
            old_snap.mkdir(parents=True, exist_ok=True)
            (old_snap / "old.txt").write_text("stale", encoding="utf-8")
            old_ts = time.time() - (45 * 86400)
            os.utime(old_snap / "old.txt", (old_ts, old_ts))
            os.utime(old_snap, (old_ts, old_ts))
            pruned = hub_server.prune_old_backups(repo, older_than_days=30, use_trash=False)
            self.assertTrue(pruned["ok"])
            self.assertGreaterEqual(pruned["count"], 1)
            self.assertFalse(old_snap.exists())

            # 4. Release bundle sha256="all" merges sibling zips
            dist = repo / "dist"
            b1 = release_bundle.build_generic_release_bundle(repo, {"zip_name": "app-full.zip"}, dist, sha256=True)
            b2 = release_bundle.build_generic_release_bundle(repo, {"zip_name": "app-slim.zip"}, dist, sha256="all")
            sha_txt = Path(b2["sha256_path"]).read_text(encoding="utf-8")
            self.assertIn("app-full.zip", sha_txt)
            self.assertIn("app-slim.zip", sha_txt)


    def test_azu_api_json_no_double_json_parse_on_azu_fetch(self):
        import re
        su = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        m = re.search(r"async function azuApiJson\(url, body\) \{[\s\S]*?\n  \}", su)
        self.assertIsNotNone(m)
        body = m.group(0)
        self.assertIn("return global.azuFetch(url, opts);", body)
        for hf in sorted((ROOT / "tools").glob("*.html")):
            lines = hf.read_text(encoding="utf-8").splitlines()
            for i, line in enumerate(lines):
                if "azuFetch" in line:
                    ctx = "\n".join(lines[i:i + 4])
                    self.assertNotIn(".json()", ctx, f"{hf.name}:{i+1} calls .json() on azuFetch result")


    def test_vls_studio_html_placeholder_replacement_valid_js(self):
        sh = (ROOT / "scripts" / "version_log_studio" / "studio.html").read_text(encoding="utf-8")
        self.assertEqual(sh.count("__VLS_API_PREFIX__"), 1)
        self.assertEqual(sh.count("__STUDIO_TOKEN__"), 1)
        rendered = sh.replace("__VLS_API_PREFIX__", "/api/vls").replace("__STUDIO_TOKEN__", "")
        self.assertIn("window.AZU_VLS_API_PREFIX = '/api/vls';", rendered)
        self.assertNotIn("window./api/vls", rendered)



    def test_wave30_workflow_usability_fixes(self):
        from tools import init_workflow, workflow_generator

        # 1. reusable-pages-deploy.yml decouples inspectors from python_version and uses python3
        pages_yml = (ROOT / ".github" / "workflows" / "reusable-pages-deploy.yml").read_text(encoding="utf-8")
        self.assertNotIn("&& inputs.python_version != ''", pages_yml)
        self.assertIn("python3 .azu-shared-workflows/tools/text_inspector.py", pages_yml)
        self.assertIn("python3 .azu-shared-workflows/tools/repo_guard.py", pages_yml)
        self.assertIn("python3 .azu-shared-workflows/scripts/site_health_check.py", pages_yml)

        # 2. reusable-python-ci.yml uses dedicated concurrency group to prevent caller deadlock
        pyci_yml = (ROOT / ".github" / "workflows" / "reusable-python-ci.yml").read_text(encoding="utf-8")
        self.assertIn("group: reusable-python-ci-${{ github.ref }}", pyci_yml)
        self.assertNotIn("group: python-ci-${{ github.ref }}", pyci_yml)

        # 3. Setup Wizard link_check generation and reverse-parsing round-trip
        gen = workflow_generator.generate_workflows({
            "workflows": ["link_check"],
            "link_check_target_dir": "docs",
            "link_check_include_html": True,
            "link_check_ignore_paths": "logs/,archive/",
            "link_check_ignore_domains": "localhost,example.com",
            "link_check_strict": False,
            "link_check_strict_warn": True,
            "link_check_schedule": "0 3 * * 0",
            "link_check_discord_alert": True,
        })
        lc_yml = gen["files"].get(".github/workflows/link-check.yml", "")
        self.assertIn("reusable-link-check.yml@main", lc_yml)
        self.assertIn('target_dir: "docs"', lc_yml)
        self.assertIn("include_html: true", lc_yml)
        self.assertIn('ignore_paths: "logs/,archive/"', lc_yml)
        self.assertIn('ignore_domains: "localhost,example.com"', lc_yml)
        self.assertIn("strict: false", lc_yml)
        self.assertIn("strict_warn: true", lc_yml)
        self.assertIn('cron: "0 3 * * 0"', lc_yml)
        self.assertIn("DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}", lc_yml)

        with tempfile.TemporaryDirectory() as td:
            wf_dir = Path(td) / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            (wf_dir / "link-check.yml").write_text(lc_yml, encoding="utf-8")
            parsed = init_workflow.parse_existing_workflows(td)
            self.assertIn("link_check", parsed["options"]["workflows"])
            self.assertEqual(parsed["options"].get("link_check_target_dir"), "docs")
            self.assertTrue(parsed["options"].get("link_check_include_html"))
            self.assertEqual(parsed["options"].get("link_check_ignore_paths"), "logs/,archive/")
            self.assertEqual(parsed["options"].get("link_check_ignore_domains"), "localhost,example.com")
            self.assertIs(parsed["options"].get("link_check_strict"), False)
            self.assertTrue(parsed["options"].get("link_check_strict_warn"))
            self.assertEqual(parsed["options"].get("link_check_schedule"), "0 3 * * 0")
            self.assertTrue(parsed["options"].get("link_check_discord_alert"))



    def test_branch_rich_metadata_auto_stash_switch_and_merge(self):
        import subprocess
        from tools import git_workbench
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-b", "main"], cwd=str(root), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(root), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(root), check=True, capture_output=True)
            (root / "style.css").write_text("body { color: black; }\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=str(root), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init style"], cwd=str(root), check=True, capture_output=True)

            # Create feature branch modifying style.css and adding feat.txt
            res_br = git_workbench.git_branch_create(root, "feat/demo", checkout=True)
            self.assertTrue(res_br["ok"])
            (root / "style.css").write_text("body { color: cyan; }\n", encoding="utf-8")
            (root / "feat.txt").write_text("hello\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=str(root), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat update"], cwd=str(root), check=True, capture_output=True)

            # Inspect rich branch metadata
            snap = git_workbench.inspect_git_workbench(root)
            self.assertTrue(snap["ok"])
            by_name = {b["name"]: b for b in snap["branches"]}
            self.assertEqual(by_name["feat/demo"]["subject"], "feat update")
            self.assertTrue(by_name["feat/demo"]["short_hash"])

            # Dirty style.css so switching to main triggers DIRTY_OVERWRITE
            (root / "style.css").write_text("body { color: yellow; }\n", encoding="utf-8")
            fail_sw = git_workbench.git_branch_switch(root, "main")
            self.assertFalse(fail_sw["ok"])
            self.assertEqual(fail_sw.get("code"), "DIRTY_OVERWRITE")
            self.assertIn("style.css", fail_sw.get("conflict_files", []))

            # Retry with auto_stash=True
            ok_sw = git_workbench.git_branch_switch(root, "main", auto_stash=True)
            self.assertTrue(ok_sw["ok"])
            self.assertTrue(ok_sw.get("auto_stashed"))

            # Merge feat/demo into main
            ok_merge = git_workbench.git_branch_merge(root, "feat/demo")
            self.assertTrue(ok_merge["ok"])
            self.assertTrue((root / "feat.txt").is_file())



    def test_git_workbench_terminal_exec_and_mirror_log(self):
        from tools import git_workbench
        git_workbench.git_term_clear()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Disallowed executable must be rejected
            bad = git_workbench.git_term_exec(root, "rm -rf /tmp/nope")
            self.assertFalse(bad["ok"])
            # Disallowed winget package must be rejected
            bad_w = git_workbench.git_term_exec(root, "winget install SomeRandomApp")
            self.assertFalse(bad_w["ok"])
            # Valid git init via terminal
            res = git_workbench.git_term_exec(root, "git init -b main")
            self.assertTrue(res["ok"])
            self.assertEqual(res["rc"], 0)
            self.assertEqual(res["entry"]["source"], "term")
            # Log should contain the recorded command
            log = git_workbench.git_term_log(0)
            self.assertTrue(log["ok"])
            self.assertTrue(any("git init -b main" in e["cmd"] for e in log["entries"]))




class TestGuideModalAutoInjection(unittest.TestCase):
    def test_guide_modal_auto_injection_and_all_slugs(self) -> None:
        import tool_runtime as _tr
        su = _tr.read_shared_ui_bundle(ROOT / "tools")
        self.assertIn("modal.id = 'guideModal'", su)
        self.assertIn("guideModalTitle", su)
        # Ensure zero CJK characters in shared_ui.js
        self.assertFalse(
            any("\u4e00" <= ch <= "\u9fff" for ch in su),
            "shared_ui.js must not contain CJK literals",
        )
        import re
        import tool_runtime
        html_files = sorted((ROOT / "tools").glob("*.html")) + [
            ROOT / "scripts" / "version_log_studio" / "studio.html"
        ]
        for hf in html_files:
            content = hf.read_text(encoding="utf-8")
            if 'id="openGuideBtn"' not in content:
                continue
            self.assertIn("</body>", content, f"{hf.name} missing </body> for shared_ui.js injection")
            m = re.search(r'data-guide-tool="([^"]+)"', content)
            if m:
                slug = m.group(1)
                en_path = tool_runtime.resolve_tool_guide_path(ROOT, "", slug)
                zh_path = tool_runtime.resolve_localized_guide(en_path, "zh-Hant")
                self.assertTrue(en_path.is_file(), f"Missing EN guide for {slug}: {en_path}")
                self.assertTrue(zh_path and zh_path.is_file(), f"Missing zh-Hant guide for {slug}")




class TestGitWorkbenchWave48FolderAndExplorer(unittest.TestCase):
    def test_folder_discard_ignore_and_explorer_status(self) -> None:
        import subprocess
        import git_workbench

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
            (repo / ".gitignore").write_text("ignored_dir/\nsecret.tmp\n", encoding="utf-8")
            (repo / "src").mkdir()
            (repo / "src" / "a.txt").write_text("v1\n", encoding="utf-8")
            (repo / "src" / "b.txt").write_text("v1\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

            (repo / "ignored_dir").mkdir()
            (repo / "ignored_dir" / "x.log").write_text("log\n", encoding="utf-8")
            (repo / "secret.tmp").write_text("tmp\n", encoding="utf-8")
            (repo / "untracked.txt").write_text("new\n", encoding="utf-8")
            (repo / "src" / "a.txt").write_text("v2\n", encoding="utf-8")
            (repo / "src" / "b.txt").write_text("v2\n", encoding="utf-8")

            tr = git_workbench.git_list_repo_tree(repo)
            self.assertTrue(tr["ok"])
            self.assertIn("src/a.txt", tr["tracked"])
            self.assertIn("secret.tmp", tr["ignored_files"])
            self.assertIn("ignored_dir", tr["ignored_dirs"])
            self.assertIn("untracked.txt", tr["files"])
            self.assertNotIn("untracked.txt", tr["tracked"])

            disc = git_workbench.git_discard_paths(repo, ["src/a.txt", "src/b.txt"])
            self.assertTrue(disc["ok"])
            self.assertEqual(disc["count"], 2)
            self.assertEqual((repo / "src" / "a.txt").read_text(encoding="utf-8"), "v1\n")
            self.assertEqual((repo / "src" / "b.txt").read_text(encoding="utf-8"), "v1\n")

            ig1 = git_workbench.git_ignore_and_untrack(repo, "src", is_dir=True, untrack=False)
            self.assertTrue(ig1["ok"])
            self.assertEqual(ig1["rule"], "src/")
            self.assertFalse(ig1["untracked"])
            self.assertIn("src/", (repo / ".gitignore").read_text(encoding="utf-8"))
            tr2 = git_workbench.git_list_repo_tree(repo)
            self.assertIn("src/a.txt", tr2["tracked"])

            ig2 = git_workbench.git_ignore_and_untrack(repo, "src", is_dir=True, untrack=True)
            self.assertTrue(ig2["ok"])
            self.assertTrue(ig2["untracked"])
            self.assertTrue((repo / "src" / "a.txt").is_file())
            tr3 = git_workbench.git_list_repo_tree(repo)
            self.assertNotIn("src/a.txt", tr3["tracked"])


    def test_git_resolve_conflict_ours_theirs_mark_and_traversal_guard(self):
        import subprocess
        from tools import git_workbench

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "conflict_repo"
            repo.mkdir()
            def _g(*args):
                subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True)
            _g("init")
            _g("config", "user.email", "test@example.com")
            _g("config", "user.name", "Test User")
            (repo / "cfg.txt").write_text("base\n", encoding="utf-8")
            _g("add", "cfg.txt")
            _g("commit", "-m", "base cfg")

            # Create diverging branch to trigger a real merge conflict
            _g("checkout", "-b", "feat/c")
            (repo / "cfg.txt").write_text("theirs\n", encoding="utf-8")
            _g("commit", "-am", "theirs change")

            _g("checkout", "-")
            (repo / "cfg.txt").write_text("ours\n", encoding="utf-8")
            _g("commit", "-am", "ours change")

            # Merge expecting conflict
            subprocess.run(["git", "merge", "feat/c"], cwd=str(repo), capture_output=True)
            st = git_workbench.git_status_only(repo)
            self.assertTrue(st["ok"])
            self.assertEqual((st.get("op_state") or {}).get("in_progress"), "merge")
            self.assertIn("cfg.txt", (st.get("op_state") or {}).get("conflict_files") or [])

            # Reject path traversal & bad strategy
            bad1 = git_workbench.git_resolve_conflict(repo, "../escape.txt", strategy="ours")
            self.assertFalse(bad1["ok"])
            bad2 = git_workbench.git_resolve_conflict(repo, "cfg.txt", strategy="invalid")
            self.assertFalse(bad2["ok"])

            # Resolve with theirs and verify content + staged state
            res = git_workbench.git_resolve_conflict(repo, "cfg.txt", strategy="theirs")
            self.assertTrue(res["ok"], res)
            self.assertEqual((repo / "cfg.txt").read_text(encoding="utf-8"), "theirs\n")
            st2 = git_workbench.git_status_only(repo)
            self.assertEqual((st2.get("op_state") or {}).get("conflict_files"), [])

    def test_release_bundle_diff_against_baseline_zip(self):
        from tools import release_bundle

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "bundle_diff_repo"
            repo.mkdir()
            (repo / "a.txt").write_text("hello\n", encoding="utf-8")
            (repo / "b.txt").write_text("old-content\n", encoding="utf-8")
            b1 = release_bundle.build_generic_release_bundle(
                repo, release_bundle.normalize_bundle_config({}), version_tag="v1.0.0", out_dir=repo / "dist",
            )
            self.assertTrue(Path(b1["zip_path"]).is_file(), b1)

            # Mutate repo: add c.txt, remove a.txt, grow b.txt
            (repo / "a.txt").unlink()
            (repo / "b.txt").write_text("new-longer-content-here\n", encoding="utf-8")
            (repo / "c.txt").write_text("added-file\n", encoding="utf-8")

            diff = release_bundle.diff_release_bundle(repo, version_tag="v1.1.0")
            self.assertTrue(diff["ok"], diff)
            self.assertTrue(diff["has_baseline"])
            self.assertEqual(diff["added_count"], 1)
            self.assertEqual(diff["removed_count"], 1)
            self.assertEqual(diff["changed_count"], 1)
            self.assertEqual(diff["added"][0]["path"], "c.txt")
            self.assertEqual(diff["removed"][0]["path"], "a.txt")
            self.assertEqual(diff["changed"][0]["path"], "b.txt")
            self.assertGreater(diff["changed"][0]["delta"], 0)


    def test_git_workbench_ext_compare_blame_restore_reset_reflog_rebase_remote_config_patch_worktree(self):
        import subprocess
        from tools import git_workbench_ext

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "ext_repo"
            repo.mkdir()
            def _g(*args):
                cp = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(cp.returncode, 0, f"git {args} failed: {cp.stderr}")
                return cp.stdout.strip()

            _g("init", "-b", "main")
            _g("config", "user.name", "Tester")
            _g("config", "user.email", "tester@example.com")
            (repo / "app.txt").write_text("line1\nline2\n", encoding="utf-8")
            _g("add", "app.txt")
            _g("commit", "-m", "initial commit")
            sha1 = _g("rev-parse", "HEAD")

            # Feature branch for compare & rebase
            _g("checkout", "-b", "feat/x")
            (repo / "app.txt").write_text("line1\nline2-feat\nline3\n", encoding="utf-8")
            _g("commit", "-am", "feat edit")
            sha2 = _g("rev-parse", "HEAD")

            # 1. Two-point compare
            cmp_res = git_workbench_ext.git_compare_refs(repo, "main", "feat/x")
            self.assertTrue(cmp_res["ok"], cmp_res)
            self.assertEqual(cmp_res["commit_count"], 1)
            self.assertEqual(cmp_res["file_count"], 1)
            self.assertEqual(cmp_res["files"][0]["path"], "app.txt")
            diff_res = git_workbench_ext.git_compare_refs(repo, "main", "feat/x", file_path="app.txt")
            self.assertTrue(diff_res["ok"], diff_res)
            self.assertIn("+line2-feat", diff_res["diff"])

            # 2. File blame & restore-file-at-commit + traversal guard
            bl = git_workbench_ext.git_file_blame(repo, "app.txt")
            self.assertTrue(bl["ok"], bl)
            self.assertEqual(bl["line_count"], 3)
            self.assertEqual(bl["lines"][0]["author"], "Tester")
            bad_restore = git_workbench_ext.git_restore_file_at_commit(repo, sha1, "../escape.txt")
            self.assertFalse(bad_restore["ok"])
            rst = git_workbench_ext.git_restore_file_at_commit(repo, sha1, "app.txt")
            self.assertTrue(rst["ok"], rst)
            self.assertEqual((repo / "app.txt").read_text(encoding="utf-8"), "line1\nline2\n")
            _g("checkout", "--", "app.txt")

            # 3. Patch export & apply
            pe = git_workbench_ext.git_patch_export(repo, sha=sha2)
            self.assertTrue(pe["ok"], pe)
            self.assertIn("line2-feat", pe["patch"])

            # 4. Reset & Reflog
            _g("checkout", "main")
            (repo / "other.txt").write_text("main-only\n", encoding="utf-8")
            _g("add", "other.txt")
            _g("commit", "-m", "main advance")
            _g("checkout", "feat/x")
            rb = git_workbench_ext.git_branch_rebase(repo, "main")
            self.assertTrue(rb["ok"], rb)
            self.assertTrue((repo / "other.txt").is_file())

            rf = git_workbench_ext.git_reflog(repo, limit=15)
            self.assertTrue(rf["ok"], rf)
            self.assertGreaterEqual(rf["count"], 2)
            rs = git_workbench_ext.git_reset_commit(repo, "HEAD~1", mode="soft")
            self.assertTrue(rs["ok"], rs)
            bad_mode = git_workbench_ext.git_reset_commit(repo, "HEAD", mode="bogus")
            self.assertFalse(bad_mode["ok"])

            # 5. Remotes add / toggle-protocol / remove
            ra = git_workbench_ext.git_remote_action(repo, "add", "origin", "https://github.com/AZUSTOCK/demo.git")
            self.assertTrue(ra["ok"], ra)
            rt = git_workbench_ext.git_remote_action(repo, "toggle-protocol", "origin")
            self.assertTrue(rt["ok"], rt)
            self.assertEqual(rt["updated_url"], "git@github.com:AZUSTOCK/demo.git")
            rd = git_workbench_ext.git_remote_action(repo, "remove", "origin")
            self.assertTrue(rd["ok"], rd)
            self.assertEqual(rd["remotes"], [])

            # 6. Local config get/set + allowlist guard + reflog selector support
            cmp_reflog = git_workbench_ext.git_compare_refs(repo, "HEAD@{1}", "HEAD")
            self.assertTrue(cmp_reflog["ok"], cmp_reflog)
            cs = git_workbench_ext.git_local_config_set(repo, {"user.name": "LocalDev", "fetch.prune": "true", "gpg.format": "ssh"})
            self.assertTrue(cs["ok"], cs)
            self.assertEqual(cs["local"]["user.name"], "LocalDev")
            self.assertEqual(cs["local"]["fetch.prune"], "true")
            self.assertEqual(cs["local"]["gpg.format"], "ssh")
            bad_cfg = git_workbench_ext.git_local_config_set(repo, {"core.sshCommand": "evil"})
            self.assertFalse(bad_cfg["ok"])

            # 7. Patch check & apply on working tree
            _g("reset", "--hard", sha1)
            pa_chk = git_workbench_ext.git_patch_apply(repo, pe["patch"], check_only=True)
            self.assertTrue(pa_chk["ok"], pa_chk)
            pa_run = git_workbench_ext.git_patch_apply(repo, pe["patch"], check_only=False)
            self.assertTrue(pa_run["ok"], pa_run)
            self.assertIn("line2-feat", (repo / "app.txt").read_text(encoding="utf-8"))

            # 8. Submodule & Worktree list
            sw = git_workbench_ext.git_submodule_worktree(repo, action="list")
            self.assertTrue(sw["ok"], sw)
            self.assertEqual(len(sw["worktrees"]), 1)
            self.assertTrue(sw["worktrees"][0]["is_main"])

    def test_dep_auditor_preview_upgrade_and_router_and_i18n_split_assets(self):
        from tools import default_root_router, dep_auditor, tool_runtime

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "dep_repo"
            wf = repo / ".github" / "workflows"
            wf.mkdir(parents=True)
            (wf / "ci.yml").write_text(
                "name: CI\non: [push]\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v3\n",
                encoding="utf-8",
            )
            pr = dep_auditor.preview_workflow_upgrades(str(repo))
            self.assertTrue(pr["ok"], pr)
            self.assertEqual(pr["total_files"], 1)
            self.assertGreaterEqual(pr["total_replacements"], 1)
            self.assertIn("-      - uses: actions/checkout@v3", pr["diffs"][0]["diff"])
            # Ensure preview did NOT mutate disk
            self.assertIn("actions/checkout@v3", (wf / "ci.yml").read_text(encoding="utf-8"))

        # Verify split i18n_studio assets resolve & shared_lib gets shared_ui_modals.js
        p_js = tool_runtime.resolve_ui_asset_path("/assets/i18n_studio/i18n_studio.js", ROOT)
        p_css = tool_runtime.resolve_ui_asset_path("/assets/i18n_studio/i18n_studio.css", ROOT)
        self.assertIsNotNone(p_js)
        self.assertIsNotNone(p_css)
        sl_injected = tool_runtime.inject_shared_ui(
            (ROOT / "tools" / "shared_lib.html").read_bytes(), ROOT, include_base_css=True,
        ).decode("utf-8")
        self.assertIn("azuOpenStepperModal", sl_injected)
        self.assertTrue(callable(default_root_router.serve_default_root))
        self.assertTrue(callable(default_root_router.dispatch_utility_tool_post))

    def test_git_hunk_staging_bisect_preflight_audits_and_hub_batch_audit(self):
        import subprocess
        from tools import git_workbench, git_workbench_ext, hub_server, release_bundle

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "hb_repo"
            repo.mkdir()
            def _g(*args):
                cp = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(cp.returncode, 0, f"git {args} failed: {cp.stderr}")
                return cp.stdout.strip()

            _g("init", "-b", "main")
            _g("config", "user.name", "Tester")
            _g("config", "user.email", "tester@example.com")
            _g("config", "core.autocrlf", "false")
            (repo / "demo.txt").write_text("a\nb\nc\nd\ne\n", encoding="utf-8", newline="\n")
            _g("add", "demo.txt")
            _g("commit", "-m", "good base")
            good_sha = _g("rev-parse", "HEAD")

            (repo / "demo.txt").write_text("a\nb-mid\nc\nd\ne\n", encoding="utf-8", newline="\n")
            _g("commit", "-am", "middle commit")
            (repo / "demo.txt").write_text("a\nb-mid\nc\nd\ne-bad\n", encoding="utf-8", newline="\n")
            _g("commit", "-am", "bad tip")

            # 1. Hunk-level stage & reverse unstage
            (repo / "demo.txt").write_text("a-edit\nb-mid\nc\nd\ne-bad\n", encoding="utf-8", newline="\n")
            diff_text = _g("diff", "--", "demo.txt")
            st_hunk = git_workbench_ext.git_apply_hunk(repo, diff_text, reverse=False)
            self.assertTrue(st_hunk["ok"], st_hunk)
            self.assertIn("a-edit", _g("diff", "--cached", "--", "demo.txt"))
            un_hunk = git_workbench_ext.git_apply_hunk(repo, diff_text, reverse=True)
            self.assertTrue(un_hunk["ok"], un_hunk)
            self.assertEqual(_g("diff", "--cached", "--", "demo.txt"), "")
            _g("checkout", "--", "demo.txt")

            # 2. Git Bisect start -> op_state detects bisect -> reset
            bs_start = git_workbench_ext.git_bisect_action(repo, "start", bad_ref="HEAD", good_ref=good_sha)
            self.assertTrue(bs_start["ok"], bs_start)
            self.assertTrue(bs_start["active"])
            st = git_workbench.git_status_only(repo)
            self.assertEqual((st.get("op_state") or {}).get("in_progress"), "bisect")
            bs_reset = git_workbench_ext.git_bisect_action(repo, "reset")
            self.assertTrue(bs_reset["ok"], bs_reset)
            self.assertFalse(bs_reset["active"])

            # 3. Release bundle preflight includes text_audit & svg_audit
            pf = release_bundle.preflight_release_bundle(repo)
            self.assertTrue(pf["ok"], pf)
            self.assertIn("text_audit", pf)
            self.assertIn("svg_audit", pf)
            self.assertEqual(pf["text_audit"]["errors"], 0)

            # 4. Hub batch_audit_managed_repos runs cleanly against a real existing repo
            from unittest.mock import patch as _patch
            fake_reg = {"repos": [{"repo_name": "demo", "target_dir": str(repo)}]}
            with _patch("tools.init_workflow.load_registry", return_value=fake_reg):
                res_rg = hub_server.batch_audit_managed_repos(repo, mode="repo_guard")
                self.assertTrue(res_rg["ok"], res_rg)
                self.assertEqual(res_rg["total"], 1)
                res_dep = hub_server.batch_audit_managed_repos(repo, mode="dep_auditor")
                self.assertTrue(res_dep["ok"], res_dep)
                self.assertEqual(res_dep["total"], 1)

    def test_git_diff_ignore_ws_and_ui_ergonomics_layout_keys(self):
        """Verify ignore_ws (-w) diff backend and UI ergonomics / layout persistence controls."""
        import subprocess
        import tempfile
        import git_workbench as gw

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            f = repo / "sample.py"
            f.write_text("def foo():\n    return 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "sample.py"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

            # Whitespace-only edit
            f.write_text("def foo():\n        return 1\n", encoding="utf-8")
            d_norm = gw.git_working_file_diff(repo, "sample.py", ignore_ws=False)
            d_ws = gw.git_working_file_diff(repo, "sample.py", ignore_ws=True)
            assert d_norm["ok"] and d_norm["diff"].strip(), "Normal diff should include whitespace change"
            assert d_ws["ok"] and not d_ws["diff"].strip(), "ignore_ws=True should ignore whitespace-only diff"

            subprocess.run(["git", "add", "sample.py"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "indent only"], cwd=repo, check=True)
            h = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
            cd_ws = gw.git_commit_diff(repo, h, ignore_ws=True)
            assert cd_ws["ok"] and not cd_ws["file_diffs"], "commit diff with ignore_ws=True should have no patch hunks"

        # Static check for Command Palette, layout keys, and flex-wrap fixes
        assert "azuOpenCommandPalette" in Path("tools/shared_ui_modals.js").read_text(encoding="utf-8")
        assert "azuRegisterCommands" in Path("tools/shared_ui.js").read_text(encoding="utf-8")
        gw_html = Path("tools/git_workbench.html").read_text(encoding="utf-8")
        for elem_id in ("gwCommitBoxToggleBtn", "gwCommitCollapsedBar", "gwCommitSplitMenuBtn", "gwDiffIgnoreWsBtn", "gwCommitIgnoreWsBtn"):
            assert elem_id in gw_html, f"Missing {elem_id} in git_workbench.html"
        assert "gwRecentCommitMsgSel" not in gw_html, "gwRecentCommitMsgSel should be removed"
        gw_css = Path("tools/git_workbench_assets/git_workbench.css").read_text(encoding="utf-8")
        assert ".gw-op-banner { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;" in gw_css
        assert 'data-resize-h-key="hub-ci-log"' in Path("tools/hub.html").read_text(encoding="utf-8")
        assert 'data-resize-h-key="i18n-miss-list"' in Path("tools/i18n_studio.html").read_text(encoding="utf-8")
        assert 'data-resize-h-key="exif-backup-list"' in Path("tools/exif_inspector.html").read_text(encoding="utf-8")
        assert 'data-resize-h-key="link-results"' in Path("tools/link_checker.html").read_text(encoding="utf-8")

    def test_privacy_and_access_boundaries_prefs_remote_mask_and_worktree_guards(self):
        """Verify sensitive prefs exclusion, remote credential masking, and worktree boundaries."""
        import subprocess
        import tempfile
        import git_workbench_ext as gwe

        # 1. Remote URL credential masking
        masked_https, hc1 = gwe._mask_remote_url("https://alice:ghp_secretToken999@github.com/org/repo.git")
        self.assertTrue(hc1)
        self.assertEqual(masked_https, "https://***@github.com/org/repo.git")
        self.assertNotIn("ghp_secretToken999", masked_https)
        ssh_url, hc2 = gwe._mask_remote_url("git@github.com:org/repo.git")
        self.assertFalse(hc2)
        self.assertEqual(ssh_url, "git@github.com:org/repo.git")

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "main_repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
            (repo / "a.txt").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "add", "a.txt"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

            # Remote list masks embedded token
            subprocess.run(["git", "remote", "add", "origin", "https://u:ghp_abc123@github.com/x/y.git"], cwd=repo, check=True)
            rl = gwe.git_remote_list(repo)
            self.assertTrue(rl["ok"])
            self.assertEqual(rl["remotes"][0]["fetch"], "https://***@github.com/x/y.git")
            self.assertTrue(rl["remotes"][0]["has_credentials"])

            # Worktree add rejects existing non-empty directory
            non_empty = Path(td) / "occupied"
            non_empty.mkdir()
            (non_empty / "keep.txt").write_text("data", encoding="utf-8")
            r_add = gwe.git_submodule_worktree(repo, action="worktree_add", path=str(non_empty))
            self.assertFalse(r_add["ok"])
            self.assertIn("not empty", r_add["error"])

            # Worktree remove rejects main repo or unregistered path
            r_rm_main = gwe.git_submodule_worktree(repo, action="worktree_remove", path=str(repo))
            self.assertFalse(r_rm_main["ok"])
            r_rm_unk = gwe.git_submodule_worktree(repo, action="worktree_remove", path=str(non_empty))
            self.assertFalse(r_rm_unk["ok"])

        # 2. shared_ui.js preference export/import strips webhooks, paths, and drafts
        import re as _re
        import tool_runtime as _tr
        su_txt = _tr.read_shared_ui_bundle(ROOT / "tools")
        m_re = _re.search(r"AZU_SENSITIVE_PREF_RE\s*=\s*/([^/]+)/([a-z]*)", su_txt)
        self.assertIsNotNone(m_re, "AZU_SENSITIVE_PREF_RE definition not found in shared_ui.js")
        flags = _re.IGNORECASE if "i" in m_re.group(2) else 0
        pref_re = _re.compile(m_re.group(1), flags)
        ok = lambda k: k.startswith("azu_") and not pref_re.search(k)
        for blocked in ("azu_embed_test_webhook", "azu_hub_active_repo", "azu_scaffolder_last_dir", "azu_gw_commit_draft"):
            self.assertFalse(ok(blocked), f"Should block sensitive pref: {blocked}")
        for allowed in ("azu_split_gw-changes", "azu_gw_diff_ignore_ws", "azu_ui_lang"):
            self.assertTrue(ok(allowed), f"Should allow benign pref: {allowed}")



    def test_cmd_log_masking_negative_content_length_and_bundle_filename_guard(self):
        import io
        import tempfile
        from tools import git_workbench, init_workflow, tool_runtime

        # 1) _record_cmd masks embedded URL credentials in cmd/stdout/stderr but preserves SSH
        entry = git_workbench._record_cmd(
            Path("."),
            "git",
            ["remote", "set-url", "origin", "https://alice:ghp_secret999@github.com/org/repo.git"],
            1,
            "origin https://bob:tok123@github.com/org/repo.git (fetch)",
            "fatal: https://carol:pw456@github.com/org/repo.git vs git@github.com:org/repo.git",
            source="term",
        )
        self.assertNotIn("ghp_secret999", entry["cmd"])
        self.assertIn("https://***@github.com/org/repo.git", entry["cmd"])
        self.assertNotIn("tok123", entry["stdout"])
        self.assertNotIn("pw456", entry["stderr"])
        self.assertIn("git@github.com:org/repo.git", entry["stderr"])

        # 2) read_json rejects negative Content-Length
        class _FakeHandler:
            headers = {"Content-Length": "-5"}
            rfile = io.BytesIO(b"")

        with self.assertRaises(ValueError):
            tool_runtime.read_json(_FakeHandler())

        # 3) import_settings_bundle rejects unsafe filenames & atomically writes valid JSON
        with tempfile.TemporaryDirectory() as tmp:
            orig_root = init_workflow.ROOT_DIR
            try:
                init_workflow.ROOT_DIR = Path(tmp)
                res = init_workflow.import_settings_bundle({
                    "project_configs": {
                        "../escape.json": {"bad": 1},
                        "sub\\escape.json": {"bad": 2},
                        ".json": {"bad": 3},
                        "valid-proj_1.json": {"ok": True},
                    }
                })
                self.assertTrue(res["ok"])
                self.assertEqual(res["restored_projects"], 1)
                cfg_dir = Path(tmp) / "config" / "projects"
                self.assertTrue((cfg_dir / "valid-proj_1.json").is_file())
                self.assertFalse((cfg_dir / ".json").exists())
                self.assertFalse((Path(tmp) / "config" / "escape.json").exists())
            finally:
                init_workflow.ROOT_DIR = orig_root



    def test_wave50_gh_avatar_changes_madu_filter_pinned_repos_links_and_notify(self):
        import shutil
        import subprocess
        from tools import git_workbench, hub_server

        import tempfile
        root_dir = Path(__file__).resolve().parent.parent
        # 1) HTML & JS contract checks
        gw_html = (root_dir / "tools" / "git_workbench.html").read_text(encoding="utf-8")
        for token in (
            'id="gwTopGhBadge"',
            'id="gwChangesSearch"',
            'data-gw-status-filter="M"',
            'data-gw-status-filter="A"',
            'data-gw-status-filter="D"',
            'data-gw-status-filter="U"',
            'id="openCommitGhBtn"',
            'id="gwChangesFilterResetBtn"',
            'id="gwCopyChangePathBtn"',
            'id="gwCopyCommitShaBtn"',
        ):
            self.assertIn(token, gw_html)

        hub_html = (root_dir / "tools" / "hub.html").read_text(encoding="utf-8")
        self.assertIn('id="hub-gh-user-pill"', hub_html)
        self.assertIn('id="hub-scenario-btn"', hub_html)
        self.assertIn('id="hub-scenario-backdrop"', hub_html)

        modals_js = (root_dir / "tools" / "shared_ui_modals.js").read_text(encoding="utf-8")
        self.assertIn("azuSetDesktopNotifyChk", modals_js)
        self.assertIn("Pinned Repos", modals_js)

        # 2) inspect_git_workbench exposes github_url & hub_server.get_gh_auth_user_cached returns structured dict
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "remote", "add", "origin", "https://github.com/octocat/demo.git"], cwd=tmp, check=True, capture_output=True)
            insp = git_workbench.inspect_git_workbench(tmp)
            self.assertEqual(insp.get("github_url"), "https://github.com/octocat/demo")
        gh_u = hub_server.get_gh_auth_user_cached(ttl=60.0)
        self.assertTrue(gh_u.get("ok"))
        self.assertIn("authenticated", gh_u)
        self.assertIn("user", gh_u)

        # 3) Node runtime verification of azuRenderGhAvatar, azuTogglePinnedRepo, and export filtering
        if shutil.which("node"):
            js_code = r"""
const fs = require('fs');
const vm = require('vm');
const store = {};
const ctx = {
  window: {},
  document: { hidden: true, documentElement: { getAttribute() { return 'dark'; }, setAttribute() {}, style: { setProperty() {}, removeProperty() {} } }, head: { appendChild() {} }, body: { appendChild() {} }, createElement() { return { style: {}, dataset: {} }; }, addEventListener() {}, querySelectorAll() { return []; }, getElementById() { return null; } },
  localStorage: {
    get length() { return Object.keys(store).length; },
    key(i) { return Object.keys(store)[i] || null; },
    getItem(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem(k, v) { store[k] = String(v); },
    removeItem(k) { delete store[k]; },
  },
  addEventListener() {}, removeEventListener() {}, matchMedia() { return { matches: false, addEventListener() {} }; }, location: { href: 'http://127.0.0.1/', search: '', pathname: '/' }, navigator: { language: 'zh-TW' }, console, setTimeout() { return 0; }, clearTimeout() {},
};
ctx.window = ctx;
for (const f of ['tools/shared_ui.js', 'tools/shared_ui_widgets.js', 'tools/shared_ui_layout.js']) {
  vm.runInNewContext(fs.readFileSync(f, 'utf8'), ctx);
}
const av = ctx.azuRenderGhAvatar('octocat-dev', 20);
if (!av.includes('https://github.com/octocat-dev.png?size=64') || !av.includes('referrerpolicy="no-referrer"') || !av.includes('>OC<')) throw new Error('Bad avatar: ' + av);
if (ctx.azuRenderGhAvatar('../evil', 20) !== '') throw new Error('Invalid user should return empty');
const p1 = ctx.azuTogglePinnedRepo('MyRepo', '/tmp/my-repo');
if (!p1 || ctx.azuGetPinnedRepos().length !== 1) throw new Error('Pin failed');
ctx.localStorage.setItem('azu_theme', 'dark');
const exp = JSON.parse(ctx.azuExportPreferences());
if (exp.prefs.azu_pinned_repos) throw new Error('Pinned repos must not leak in export');
if (exp.prefs.azu_theme !== 'dark') throw new Error('Theme should export');
const p2 = ctx.azuTogglePinnedRepo('MyRepo', '/tmp/my-repo');
if (p2 || ctx.azuGetPinnedRepos().length !== 0) throw new Error('Unpin failed');
console.log('NODE_OK');
"""
            res = subprocess.run(["node", "-e", js_code], cwd=str(root_dir), capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stderr + res.stdout)
            self.assertIn("NODE_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()


class TestWave32GitWorkbenchAndRepoLock(unittest.TestCase):
    def test_git_init_repo_and_non_git_inspect(self):
        import subprocess
        from tools import git_workbench

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "hello.txt").write_text("hi\n", encoding="utf-8")

            # Non-git folder should return ok=True, is_git_repo=False
            pre = git_workbench.inspect_git_workbench(folder)
            self.assertTrue(pre["ok"])
            self.assertFalse(pre["is_git_repo"])

            # Invalid remote URL rejected
            bad = git_workbench.git_init_repo(folder, default_branch="main", remote_url="ftp://bad")
            self.assertFalse(bad["ok"])

            # Initialize with branch + remote
            res = git_workbench.git_init_repo(
                folder,
                default_branch="main",
                remote_url="https://github.com/example/demo.git",
                initial_commit=False,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["branch"], "main")
            self.assertTrue((folder / ".git").is_dir())

            # Re-initializing an existing git repo fails cleanly
            dup = git_workbench.git_init_repo(folder)
            self.assertFalse(dup["ok"])

            # Configure identity and create commit + branch for graph & file_diffs test
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "add", "."], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=folder, check=True, capture_output=True)
            git_workbench.git_branch_create(folder, "feat/tree", checkout=True)
            (folder / "hello.txt").write_text("hi\nworld\n", encoding="utf-8")
            (folder / "new.py").write_text("x = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: add branch node"], cwd=folder, check=True, capture_output=True)

            post = git_workbench.inspect_git_workbench(folder)
            self.assertTrue(post["ok"])
            self.assertTrue(post["is_git_repo"])
            commits = post["commits"]
            self.assertGreaterEqual(len(commits), 2)
            head_commit = commits[0]
            self.assertTrue(head_commit["is_head"])
            self.assertEqual(len(head_commit["parents"]), 1)
            self.assertTrue(any(b["label"] == "feat/tree" and b["kind"] == "head" for b in head_commit["ref_badges"]))

            diff = git_workbench.git_commit_diff(folder, head_commit["hash"])
            self.assertTrue(diff["ok"])
            fdiffs = diff.get("file_diffs") or []
            self.assertEqual(len(fdiffs), 2)
            by_path = {f["rel_path"]: f for f in fdiffs}
            self.assertEqual(by_path["hello.txt"]["status"], "modified")
            self.assertEqual(by_path["hello.txt"]["added"], 1)
            self.assertEqual(by_path["new.py"]["status"], "added")

    def test_project_hub_locked_repo_urls_and_default_root_flag(self):
        from tools import project_hub
        import init_workflow

        with tempfile.TemporaryDirectory() as td:
            added = project_hub._detect_repo_builtin_tools(Path(td), [])
            util_urls = [t["url"] for t in added if t["id"] != "azu_embed_studio"]
            self.assertTrue(len(util_urls) >= 5)
            for u in util_urls:
                self.assertTrue(u.endswith("?locked_repo=1"), f"Expected ?locked_repo=1 on {u}")

        sent = {}

        class _WFile:
            def write(self, data):
                sent["body"] = data

        class _FakeHandler:
            def _send_json(self, obj, status=200):
                sent["json"] = obj

            def send_response(self, status):
                sent["status"] = status

            def send_header(self, k, v):
                pass

            def end_headers(self):
                pass

            wfile = _WFile()

        # Locked when default_root is provided (consumer Project Hub)
        sent.clear()
        self.assertTrue(init_workflow._serve_default_root(_FakeHandler(), "/api/git-wb/default-root", default_root=ROOT))
        self.assertTrue(json.loads(sent["body"].decode("utf-8")).get("locked"))

        # Unlocked when default_root is None (AzuWorkflows Hub)
        sent.clear()
        self.assertTrue(init_workflow._serve_default_root(_FakeHandler(), "/api/git-wb/default-root", default_root=None))
        self.assertFalse(json.loads(sent["body"].decode("utf-8")).get("locked"))

    def test_git_workbench_html_and_full_width_css_contracts(self):
        html = (ROOT / "tools" / "git_workbench.html").read_text(encoding="utf-8")
        gw_core = (ROOT / "tools" / "git_workbench_assets" / "gw_core.js").read_text(encoding="utf-8")
        gw_rules = (ROOT / "tools" / "git_workbench_assets" / "gw_rules.js").read_text(encoding="utf-8")
        self.assertIn("/assets/git_wb/git_workbench.css", html)
        self.assertIn("/assets/git_wb/gw_core.js", html)
        self.assertIn("commitGraphCanvas", html)
        self.assertIn("AzuDiffUI.renderFileDiffs", gw_core)
        self.assertIn("/api/git-wb/init-repo", gw_core + gw_rules)
        css = (ROOT / "tools" / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn("max-width: none;", css)
        self.assertIn(".azu-input.azu-input-locked", css)

    def test_git_term_exec_blocks_dangerous_git_and_winget_flags(self):
        from tools import git_workbench, tool_runtime
        self.assertIsNotNone(tool_runtime.resolve_ui_asset_path("/assets/git_wb/gw_core.js", ROOT))
        # Dangerous git config/exec override flags must be rejected
        for bad in (
            "git -c core.sshCommand=calc status",
            "git -ccore.sshCommand=calc status",
            "git --config-env=core.sshCommand=FOO status",
            "git --exec-path=/tmp status",
            "git clone --upload-pack=calc https://example.com/a.git",
            "git push --receive-pack=calc origin main",
            "winget install Evil.Pkg --id GitHub.cli",
            "winget install Evil.Pkg --note GitHub.cli",
            "winget upgrade --id GitHub.cli",
            "winget install --id GitHub.cli --source evil",
        ):
            r = git_workbench.git_term_exec(ROOT, bad)
            self.assertFalse(r.get("ok"), f"Expected blocked command to fail: {bad}")
        # Legitimate commands pass argument validation
        self.assertIsNone(git_workbench._validate_git_term_args("git", ["status"]))
        self.assertIsNone(git_workbench._validate_git_term_args("git", ["commit", "-m", "-c allow in message"]))
        self.assertIsNone(git_workbench._validate_git_term_args("winget", ["install", "--id", "GitHub.cli", "-e", "--accept-source-agreements"]))

    def test_shared_ui_modals_on_demand_injection_and_hygiene(self):
        import re as _re
        from tools import tool_runtime
        modals = (ROOT / "tools" / "shared_ui_modals.js").read_text(encoding="utf-8")
        self.assertIsNone(_re.search(r"[一-鿿぀-ヿ]", modals), "shared_ui_modals.js must not contain CJK")
        self.assertEqual(len(_re.findall(r"^\(function\s*\(", modals, flags=_re.M)), 1)
        light_html = b"<html><head></head><body><div>Simple Tool</div></body></html>"
        injected_light = tool_runtime.inject_shared_ui(light_html, ROOT)
        self.assertNotIn(b"azuOpenGhSetupModal", injected_light)
        heavy_html = b'<html><head></head><body><script src="/assets/git_wb/gw_core.js"></script></body></html>'
        injected_heavy = tool_runtime.inject_shared_ui(heavy_html, ROOT)
        self.assertIn(b"azuOpenGhSetupModal", injected_heavy)

    def test_git_status_only_and_commits_pagination_filtering(self):
        import subprocess
        from tools import git_workbench

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            subprocess.run(["git", "init", "-b", "main"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=folder, check=True, capture_output=True)

            # Create 4 commits on main
            for idx in range(1, 5):
                (folder / f"f{idx}.txt").write_text(f"v{idx}\n", encoding="utf-8")
                subprocess.run(["git", "add", "."], cwd=folder, check=True, capture_output=True)
                msg = f"feat: alpha item {idx}" if idx % 2 == 0 else f"chore: beta item {idx}"
                subprocess.run(["git", "commit", "-m", msg], cwd=folder, check=True, capture_output=True)

            # Create a side branch with 2 unique commits
            subprocess.run(["git", "checkout", "-b", "feat/side"], cwd=folder, check=True, capture_output=True)
            for idx in range(1, 3):
                (folder / f"side{idx}.txt").write_text(f"s{idx}\n", encoding="utf-8")
                subprocess.run(["git", "add", "."], cwd=folder, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", f"side: feature {idx}"], cwd=folder, check=True, capture_output=True)

            # Make 1 staged + 1 untracked change and verify git_status_only
            (folder / "f1.txt").write_text("modified\n", encoding="utf-8")
            subprocess.run(["git", "add", "f1.txt"], cwd=folder, check=True, capture_output=True)
            (folder / "untracked.txt").write_text("new\n", encoding="utf-8")

            st = git_workbench.git_status_only(folder)
            self.assertTrue(st["ok"])
            self.assertTrue(st["is_git_repo"])
            self.assertEqual(st["branch"], "feat/side")
            self.assertEqual(st["summary"]["dirty_files"], 2)
            self.assertEqual(st["summary"]["staged_files"], 1)
            self.assertEqual(st["summary"]["unstaged_files"], 1)
            self.assertNotIn("commits", st)

            # Pagination: 6 total commits -> limit=3 returns 3 with has_more=True, skip=3 returns 3 with has_more=False
            p1 = git_workbench.git_commits_page(folder, skip=0, limit=3)
            self.assertTrue(p1["ok"])
            self.assertEqual(len(p1["commits"]), 3)
            self.assertTrue(p1["has_more"])
            p2 = git_workbench.git_commits_page(folder, skip=3, limit=3)
            self.assertTrue(p2["ok"])
            self.assertEqual(len(p2["commits"]), 3)
            self.assertFalse(p2["has_more"])
            self.assertEqual(len({c["hash"] for c in p1["commits"] + p2["commits"]}), 6)

            # Branch filter: main only has 4 commits (excludes side commits)
            main_only = git_workbench.git_commits_page(folder, branch="main", limit=20)
            self.assertTrue(main_only["ok"])
            self.assertEqual(len(main_only["commits"]), 4)
            self.assertFalse(any("side:" in c["subject"] for c in main_only["commits"]))

            # Message keyword search
            q_res = git_workbench.git_commits_page(folder, query="alpha", limit=20)
            self.assertTrue(q_res["ok"])
            self.assertEqual(len(q_res["commits"]), 2)
            self.assertTrue(all("alpha" in c["subject"] for c in q_res["commits"]))

            # Full parallel inspect_git_workbench returns commits_has_more=False for 6 commits
            full = git_workbench.inspect_git_workbench(folder)
            self.assertTrue(full["ok"])
            self.assertIn("commits_has_more", full)
            self.assertFalse(full["commits_has_more"])
            self.assertEqual(len(full["commits"]), 6)

    def test_git_branch_rename_delete_cherry_pick_amend_and_op_state(self):
        import subprocess
        from tools import git_workbench

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            subprocess.run(["git", "init", "-b", "main"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=folder, check=True, capture_output=True)

            (folder / "a.txt").write_text("v1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=folder, check=True, capture_output=True)
            c1 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()

            # Amend last unpushed commit
            (folder / "a.txt").write_text("v1-amended\n", encoding="utf-8")
            am = git_workbench.git_commit(folder, "init amended", stage_all=True, amend=True)
            self.assertTrue(am["ok"])

            # Create branch from commit & tag on commit
            c_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()
            br = git_workbench.git_branch_create(folder, "feat/old", checkout=True, start_point=c_head)
            self.assertTrue(br["ok"])
            tg = git_workbench.git_tag_create(folder, "v0.1.0", "first", target_ref=c_head)
            self.assertTrue(tg["ok"])

            # Add commit on feat/old, rename branch, cherry-pick onto main
            (folder / "b.txt").write_text("cherry\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: add b"], cwd=folder, check=True, capture_output=True)
            c_pick = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()

            rn = git_workbench.git_branch_rename(folder, "feat/old", "feat/renamed")
            self.assertTrue(rn["ok"])

            subprocess.run(["git", "checkout", "main"], cwd=folder, check=True, capture_output=True)
            # Sync preview shows 1 incoming commit from feat/renamed
            sp = git_workbench.git_sync_preview(folder, "feat/renamed")
            self.assertTrue(sp["ok"])
            self.assertEqual(len(sp["incoming"]), 1)

            # Safe delete of unmerged branch fails with NOT_MERGED, force delete succeeds
            d_fail = git_workbench.git_branch_delete(folder, "feat/renamed", force=False)
            self.assertFalse(d_fail["ok"])
            self.assertEqual(d_fail.get("code"), "NOT_MERGED")

            cp = git_workbench.git_cherry_pick(folder, c_pick)
            self.assertTrue(cp["ok"])
            self.assertTrue((folder / "b.txt").is_file())

            d_ok = git_workbench.git_branch_delete(folder, "feat/renamed", force=True)
            self.assertTrue(d_ok["ok"])

            # Op state detection (clean -> none; simulated MERGE_HEAD -> merge)
            st_clean = git_workbench.git_status_only(folder)
            self.assertEqual(st_clean["op_state"]["in_progress"], "")
            self.assertFalse(git_workbench.git_abort_op(folder)["ok"])
            (folder / ".git" / "MERGE_HEAD").write_text(c_pick + "\n", encoding="utf-8")
            st_merge = git_workbench.git_status_only(folder)
            self.assertEqual(st_merge["op_state"]["in_progress"], "merge")
            (folder / ".git" / "MERGE_HEAD").unlink()

    def test_release_bundle_context_preflight_compression_and_modals_injection(self):
        import subprocess
        from tools import release_bundle, tool_runtime

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            subprocess.run(["git", "init", "-b", "main"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=folder, check=True, capture_output=True)
            (folder / "app.py").write_text("print('hello world')\n" * 40, encoding="utf-8")
            (folder / "logs").mkdir()
            (folder / "logs" / "v2.3.0.md").write_text("# v2.3.0\n- Added wizard\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "release prep"], cwd=folder, check=True, capture_output=True)
            subprocess.run(["git", "tag", "-a", "v2.3.0", "-m", "v2.3.0"], cwd=folder, check=True, capture_output=True)

            pf = release_bundle.preflight_release_bundle(folder)
            self.assertTrue(pf["ok"])
            self.assertEqual(pf["context"]["suggested_tag"], "v2.3.0")
            self.assertIn("Added wizard", pf["context"]["suggested_notes"])
            self.assertEqual(pf["context"]["dirty_files"], 0)
            self.assertEqual(pf["guard"]["errors"], 0)

            res = release_bundle.build_generic_release_bundle(
                folder,
                {"zip_name": "{repo}-{tag}.zip", "sha256": True},
                folder / "dist",
                version_tag="v2.3.0",
            )
            self.assertGreater(res["raw_bytes"], 0)
            self.assertIn("compression_saved_pct", res)
            self.assertIn("v2.3.0.zip", res["sha256_text"])

            # Verify shared_ui_modals.js is auto-injected into release_bundle_studio.html
            rb_bytes = (ROOT / "tools" / "release_bundle_studio.html").read_bytes()
            injected = tool_runtime.inject_shared_ui(rb_bytes, ROOT)
            self.assertIn(b"azuOpenStepperModal", injected)


    def test_wiki_sync_builder_and_roundtrip(self):
        from scripts import wiki_sync
        from tools import workflow_generator, init_workflow, git_workbench

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "README.md").write_text(
                "# My Project\n\n![logo](assets/logo.png)\n",
                encoding="utf-8",
            )
            docs = root / "docs"
            (docs / "guides").mkdir(parents=True)
            (docs / "getting-started.md").write_text("# Getting Started\n\nHello!\n", encoding="utf-8")
            (docs / "guides" / "advanced.md").write_text("# Advanced Usage\n\n![diag](../img/d.svg)\n", encoding="utf-8")
            (docs / "draft.tmp.md").write_text("# Draft\n", encoding="utf-8")

            built = wiki_sync.build_wiki_pages(
                root,
                docs_dir="docs",
                sync_readme=True,
                generate_sidebar=True,
                exclude_patterns="*.tmp.md",
                rewrite_images=True,
                repo_slug="AZUSTOCK/demo",
                branch="main",
            )
            self.assertTrue(built["ok"])
            pages = built["pages"]
            self.assertIn("Home.md", pages)
            self.assertIn("_Sidebar.md", pages)
            self.assertIn("getting-started.md", pages)
            self.assertIn("guides-advanced.md", pages)
            self.assertNotIn("draft.tmp.md", pages)
            self.assertIn("https://raw.githubusercontent.com/AZUSTOCK/demo/main/assets/logo.png", pages["Home.md"])
            self.assertIn("https://raw.githubusercontent.com/AZUSTOCK/demo/main/docs/img/d.svg", pages["guides-advanced.md"])
            self.assertIn("[Getting Started](getting-started)", pages["_Sidebar.md"])
            self.assertIn("[Advanced Usage](guides-advanced)", pages["_Sidebar.md"])

            # Path traversal guard
            bad = wiki_sync.build_wiki_pages(root, docs_dir="../outside")
            self.assertFalse(bad["ok"])

            # Git Workbench dry-run preview API helper works even without git init
            pv = git_workbench.gh_wiki_preview(root, docs_dir="docs", exclude_patterns="*.tmp.md")
            self.assertTrue(pv["ok"])
            self.assertGreaterEqual(pv["page_count"], 4)
            self.assertIn("_Sidebar.md", [p["filename"] for p in pv["pages"]])

            # Workflow generator + init_workflow round-trip
            files = workflow_generator.generate_workflows({
                "workflows": ["wiki_sync"],
                    "wiki_docs_dir": "docs/wiki",
                    "wiki_exclude_patterns": "drafts/**",
                    "wiki_sync_readme": False,
                    "wiki_generate_sidebar": True,
                    "wiki_rewrite_images": False,
                    "wiki_python_version": "3.11",
            })["files"]
            self.assertIn(".github/workflows/wiki-sync.yml", files)
            wf_dir = root / ".github" / "workflows"
            wf_dir.mkdir(parents=True, exist_ok=True)
            (wf_dir / "wiki-sync.yml").write_text(files[".github/workflows/wiki-sync.yml"], encoding="utf-8")

            parsed = init_workflow.parse_existing_workflows(str(root))
            parsed_opts = parsed.get("options", {})
            parsed_wfs = parsed_opts.get("workflows", [])
            self.assertIn("wiki_sync", parsed_wfs)
            self.assertEqual(parsed_opts.get("wiki_docs_dir"), "docs/wiki")
            self.assertEqual(parsed_opts.get("wiki_exclude_patterns"), "drafts/**")
            self.assertIs(parsed_opts.get("wiki_sync_readme"), False)
            self.assertIs(parsed_opts.get("wiki_generate_sidebar", True), True)
            self.assertIs(parsed_opts.get("wiki_rewrite_images"), False)
            self.assertEqual(parsed_opts.get("wiki_python_version"), "3.11")

        # UI contracts
        self.assertIn("azuOpenWikiSetupModal", (ROOT / "tools" / "shared_ui_modals.js").read_text(encoding="utf-8"))
        self.assertIn('id="wf_wiki_sync"', (ROOT / "tools" / "init_workflow.html").read_text(encoding="utf-8"))
        self.assertIn('id="ghWikiSetupBtn"', (ROOT / "tools" / "git_workbench.html").read_text(encoding="utf-8"))
        self.assertTrue((ROOT / ".github" / "workflows" / "reusable-wiki-sync.yml").is_file())

        # Standalone init_workflow.handle_wizard_post routes /api/git-wb/wiki-preview
        captured = {}
        class _DummyH:
            pass
        orig_send = init_workflow.tool_runtime.send_json
        try:
            def _cap_send(_h, payload, status=200):
                captured["payload"] = payload
                captured["status"] = int(status)
            init_workflow.tool_runtime.send_json = _cap_send
            handled = init_workflow.handle_wizard_post(
                _DummyH(), "/api/git-wb/wiki-preview", {"target_dir": str(ROOT), "docs_dir": "docs"}
            )
            self.assertTrue(handled)
            self.assertEqual(captured.get("status"), 200)
            self.assertTrue(captured.get("payload", {}).get("ok"))
        finally:
            init_workflow.tool_runtime.send_json = orig_send

        # Shared modal dedup + resize persistence contracts
        sm_txt = (ROOT / "tools" / "shared_ui_modals.js").read_text(encoding="utf-8")
        self.assertIn("function _postModalJson(", sm_txt)
        self.assertIn("azu_modal_size_wiki_setup", sm_txt)
        hp_txt = (ROOT / "tools" / "hub_assets" / "hub_projects.js").read_text(encoding="utf-8")
        self.assertIn("azu_modal_size_hub_scenario", hp_txt)
        self.assertIn("azu_modal_size_hub_drift", hp_txt)

    def test_memory_resize_and_privacy_boundary_regressions(self):
        from scripts import wiki_sync
        from tools import init_workflow, project_hub

        # 1. wiki_sync skips symlinks escaping repo root and skips .azu-backups/ when docs_dir="."
        with tempfile.TemporaryDirectory() as outer, tempfile.TemporaryDirectory() as td:
            root = Path(td)
            secret_md = Path(outer) / "outside.md"
            secret_md.write_text("# Secret Outside\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
            (root / ".azu-backups").mkdir()
            (root / ".azu-backups" / "old.md").write_text("# Backup\n", encoding="utf-8")
            link_path = root / "docs" / "escape.md"
            try:
                link_path.symlink_to(secret_md)
                symlink_ok = True
            except OSError:
                symlink_ok = False
            res = wiki_sync.build_wiki_pages(root, docs_dir=".", sync_readme=False, generate_sidebar=False)
            self.assertTrue(res.get("ok"))
            files = res.get("pages", {})
            self.assertIn("docs-guide.md", files)
            self.assertNotIn(".azu-backups-old.md", files)
            self.assertFalse(any("old" in k for k in files))
            if symlink_ok:
                self.assertFalse(any("escape" in k for k in files))

        # 2. init_workflow._handle_hub_get handles /api/hub/gh-user without NameError
        sent = {}
        class _FakeHubH:
            def _send_json(self, payload, status=200):
                sent["payload"] = payload
                sent["status"] = status
        orig_fn = init_workflow._hub_server.get_gh_auth_user_cached
        try:
            init_workflow._hub_server.get_gh_auth_user_cached = lambda: {"ok": True, "user": "tester"}
            handled = init_workflow._handle_hub_get(_FakeHubH(), "/api/hub/gh-user", {})
            self.assertTrue(handled)
            self.assertEqual(sent.get("payload", {}).get("user"), "tester")
        finally:
            init_workflow._hub_server.get_gh_auth_user_cached = orig_fn

        # 3. project_hub clamps target_dir BEFORE embed_studio dispatch
        ph_src = (ROOT / "tools" / "project_hub.py").read_text(encoding="utf-8")
        self.assertLess(ph_src.index("resolved_tgt.is_relative_to(proj)"), ph_src.index("_es.handle_embed_post("))

        # 4. shared_ui.js & hub_projects.js & embed_studio.js memory/privacy contracts
        import tool_runtime as _tr
        su_src = _tr.read_shared_ui_bundle(ROOT / "tools")
        self.assertIn("azu_hub_tr_split_pct", su_src)
        self.assertIn("azu_vls_side_w", su_src)
        self.assertIn("author_profile", su_src)
        self.assertIn("'azu-theme'", su_src)
        hp_src = (ROOT / "tools" / "hub_assets" / "hub_projects.js").read_text(encoding="utf-8")
        self.assertIn("azu_modal_size_hub_backup", hp_src)
        es_src = (ROOT / "tools" / "embed_studio_assets" / "embed_studio.js").read_text(encoding="utf-8")
        self.assertIn('sessionStorage.getItem("azu_embed_test_webhook")', es_src)
        self.assertNotIn('localStorage.setItem("azu_embed_test_webhook"', es_src)
        self.assertNotIn('localStorage.setItem(WH_PROFILES_KEY', es_src)
