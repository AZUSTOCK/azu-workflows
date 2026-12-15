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


if __name__ == "__main__":
    unittest.main()
