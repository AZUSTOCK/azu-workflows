"""Unit tests for the 6 Hub & Tool enhancements (Storage Cleanup, Readiness, Multi-Repo Health, Visual Test Runner, Media Pipeline, External Project i18n Studio)."""
from __future__ import annotations

import http.server
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from tools import hub_server, media_pipeline, project_hub


class TestHubEnhancements(unittest.TestCase):
    def test_storage_scan_and_clean_preserves_backups(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            py_dir = root / "pkg" / "__pycache__"
            py_dir.mkdir(parents=True)
            (py_dir / "mod.cpython-311.pyc").write_bytes(b"x" * 256)
            dist_dir = root / "dist"
            dist_dir.mkdir()
            (dist_dir / "out.whl").write_bytes(b"y" * 512)
            bk_dir = root / ".azu-backups"
            bk_dir.mkdir()
            (bk_dir / "keep.bak").write_bytes(b"z" * 128)

            scan = hub_server.scan_repo_storage(root)
            self.assertTrue(scan["ok"])
            self.assertEqual(scan["total_reclaimable_bytes"], 768)
            self.assertEqual(scan["total_backup_bytes"], 128)

            dry = hub_server.clean_repo_storage(root, ["pycache", "build_artifacts"], dry_run=True)
            self.assertTrue(dry["ok"])
            self.assertTrue(py_dir.is_dir())
            self.assertTrue(dist_dir.is_dir())

            cleaned = hub_server.clean_repo_storage(root, ["pycache", "build_artifacts"], dry_run=False)
            self.assertTrue(cleaned["ok"])
            self.assertFalse(py_dir.exists())
            self.assertFalse(dist_dir.exists())
            self.assertTrue((bk_dir / "keep.bak").is_file())
            self.assertEqual(cleaned["scan"]["total_reclaimable_bytes"], 0)
            self.assertEqual(cleaned["scan"]["total_backup_bytes"], 128)

    def test_multi_repo_health_includes_summary_and_backup_fields(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bk = root / ".azu-backups"
            bk.mkdir()
            (bk / "a.bak").write_bytes(b"12345")
            rep = hub_server._probe_single_repo_health(root, "tmp_repo")
            self.assertEqual(rep["backup_count"], 1)
            self.assertEqual(rep["backup_bytes"], 5)
            self.assertIn("wf_sync_status", rep)

            health = hub_server.inspect_tracked_repos_health(root)
            self.assertTrue(health["ok"])
            self.assertIn("summary", health)
            self.assertGreaterEqual(health["summary"]["total"], 1)

    def test_release_readiness_runs_core_checks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "README.md").write_text("# Hello\n", encoding="utf-8")
            rd = hub_server.run_release_readiness(root, include_tests=False, include_links=False)
            self.assertTrue(rd["ok"])
            self.assertIn(rd["status"], ("pass", "warn", "fail"))
            ids = {c["id"] for c in rd["checks"]}
            self.assertTrue({"git_clean", "repo_guard", "text_inspector", "svg_auditor", "i18n_audit", "dep_auditor"}.issubset(ids))

    def test_visual_test_runner_json_report(self):
        res = hub_server.run_visual_test_runner(ROOT, keyword="test_storage_scan_and_clean_preserves_backups", jobs=1)
        self.assertTrue(res.get("ok"), msg=str(res))
        self.assertGreaterEqual(res.get("passed", 0), 1)
        self.assertTrue(isinstance(res.get("modules"), list))

    def test_media_pipeline_scan_and_presets(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "hero.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            (root / "hero_ori.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            rep = media_pipeline.scan_media_pipeline(root, {"preset": "thumb_sq"})
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["options"]["crop_aspect"], "1:1")
            self.assertEqual(rep["options"]["max_dim"], 640)
            by_rel = {it["rel_path"]: it for it in rep["items"]}
            self.assertEqual(by_rel["hero.png"]["status"], "ready")
            self.assertEqual(by_rel["hero_ori.png"]["status"], "ignored")
            self.assertEqual(by_rel["hero.png"]["out_rel_path"], "_thumbs/hero.webp")

    def test_project_hub_mounts_media_pipeline_and_i18n_studio(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            (proj / "tools").mkdir()
            (proj / "tools" / "i18n_packs.json").write_text(
                json.dumps({"zh_to_en": {"測試": "Test"}, "en_to_ja": {"Test": "テスト"}}),
                encoding="utf-8",
            )
            handler_cls = project_hub.create_project_hub_handler(proj)
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                for route in ("/media-pipeline", "/i18n-studio"):
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{route}", timeout=5) as r:
                        self.assertEqual(r.status, 200)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/i18n-studio/state", timeout=5) as r:
                    data = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(data["ok"])
                    self.assertEqual(data["packs"]["zh_to_en"]["測試"], "Test")
            finally:
                srv.shutdown()
                srv.server_close()




class TestThreeWaySync(unittest.TestCase):
    def _with_temp_registry(self, td: str):
        from tools import init_workflow
        orig_reg = init_workflow.REGISTRY_PATH
        orig_bk = init_workflow.BACKUP_ROOT
        init_workflow.REGISTRY_PATH = Path(td) / "registry.json"
        init_workflow.BACKUP_ROOT = Path(td) / "backups"
        return init_workflow, orig_reg, orig_bk

    def test_three_way_local_custom_conflict_pin_ignore_and_custom_block(self):
        with tempfile.TemporaryDirectory() as td:
            init_workflow, orig_reg, orig_bk = self._with_temp_registry(td)
            try:
                repo = Path(td) / "demo_repo"
                repo.mkdir()
                opts = {"workflows": ["link_check"]}
                gen = init_workflow.generate_workflows(opts)
                rel = ".github/workflows/link-check.yml"
                self.assertIn(rel, gen["files"])
                init_workflow.write_workflows(str(repo), gen["files"], overwrite=True)
                tpl_hashes = {rel: init_workflow._sha256_text(gen["files"][rel])}
                init_workflow.upsert_registry_entry(str(repo), opts, [rel], template_hashes=tpl_hashes)

                # 1. Clean synced state
                entry = init_workflow._find_registry_entry(str(repo))
                st = init_workflow.check_repo_sync_status(entry)
                self.assertEqual(st["sync_state"], "up_to_date")
                self.assertEqual(st["sync_detail"], "synced")

                # 2. Local edit only (template unchanged vs baseline) -> local_custom, NOT outdated
                wf_path = repo / rel
                custom_disk = wf_path.read_text(encoding="utf-8").replace("name: Link Check", "name: External Link Check")
                wf_path.write_text(custom_disk, encoding="utf-8")
                st2 = init_workflow.check_repo_sync_status(entry)
                self.assertEqual(st2["sync_state"], "up_to_date")
                self.assertEqual(st2["sync_detail"], "customized")
                self.assertIn(rel, st2["local_custom_files"])
                self.assertEqual(st2["changed_files"], [])

                # 3. Simulated template update while disk also customized -> conflict
                entries = init_workflow.load_registry()
                entries[0]["template_hashes"][rel] = "0" * 64
                init_workflow.save_registry(entries)
                st3 = init_workflow.check_repo_sync_status(entries[0])
                self.assertEqual(st3["sync_state"], "outdated")
                self.assertEqual(st3["sync_detail"], "conflict")
                self.assertIn(rel, st3["conflict_files"])

                # 4. Accept baseline clears conflict while preserving disk edits
                acc = init_workflow.accept_registered_repo_baseline(str(repo))
                self.assertTrue(acc["ok"])
                st4 = init_workflow.check_repo_sync_status(init_workflow._find_registry_entry(str(repo)))
                self.assertEqual(st4["sync_state"], "up_to_date")
                self.assertEqual(st4["sync_detail"], "customized")
                self.assertIn("External Link Check", wf_path.read_text(encoding="utf-8"))

                # 5. Pin & unpin file
                entries = init_workflow.load_registry()
                entries[0]["template_hashes"][rel] = "1" * 64
                init_workflow.save_registry(entries)
                pin_res = init_workflow.pin_registered_repo_file(str(repo), rel, pinned=True)
                self.assertTrue(pin_res["ok"])
                st5 = init_workflow.check_repo_sync_status(init_workflow._find_registry_entry(str(repo)))
                self.assertEqual(st5["sync_state"], "up_to_date")
                self.assertIn(rel, st5["pinned_files"])
                unpin_res = init_workflow.pin_registered_repo_file(str(repo), rel, pinned=False)
                self.assertTrue(unpin_res["ok"])
                st6 = init_workflow.check_repo_sync_status(init_workflow._find_registry_entry(str(repo)))
                self.assertEqual(st6["sync_state"], "outdated")

                # 6. Inline `# azu-workflows: ignore` header skips file via header_ignored_files (not pinned_files)
                wf_path.write_text("# azu-workflows: ignore\n" + custom_disk, encoding="utf-8")
                st7 = init_workflow.check_repo_sync_status(init_workflow._find_registry_entry(str(repo)))
                self.assertEqual(st7["sync_state"], "up_to_date")
                self.assertEqual(st7["sync_detail"], "customized")
                self.assertIn(rel, st7["header_ignored_files"])
                self.assertNotIn(rel, st7["pinned_files"])

                # 6b. Empty target_dir and nonexistent file count edge cases
                self.assertFalse(init_workflow.pin_registered_repo_file("", rel)["ok"])
                self.assertFalse(init_workflow.accept_registered_repo_baseline("")["ok"])
                acc_miss = init_workflow.accept_registered_repo_baseline(str(repo), files=["not-a-template.yml"])
                self.assertTrue(acc_miss["ok"])
                self.assertEqual(acc_miss["accepted_count"], 0)

                # 6c. sync_registered_repo(update_registry=False) exposes _template_hashes for sync-all
                sync_res = init_workflow.sync_registered_repo(init_workflow._find_registry_entry(str(repo)), update_registry=False)
                self.assertTrue(sync_res["ok"])
                self.assertIn(rel, sync_res.get("_template_hashes") or {})

                # 7. `# azu:custom-start ... # azu:custom-end` block preservation
                block = "# azu:custom-start\n# keep my custom rule\n# azu:custom-end"
                merged = init_workflow._preserve_custom_blocks(block + "\n" + gen["files"][rel], gen["files"][rel])
                self.assertIn("# keep my custom rule", merged)
            finally:
                init_workflow.REGISTRY_PATH = orig_reg
                init_workflow.BACKUP_ROOT = orig_bk


    def test_vls_discard_snapshot_listing_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snap = root / ".azu-backups" / "vls_discard" / "20261217_112026"
            (snap / "sub").mkdir(parents=True)
            (snap / "README.ja.md").write_text("old-readme\n", encoding="utf-8")
            (snap / "sub" / "note.txt").write_text("old-note\n", encoding="utf-8")
            # Current working files have newer/discarded content
            (root / "README.ja.md").write_text("head-readme\n", encoding="utf-8")

            listed = hub_server.list_repo_backups(root)
            self.assertTrue(listed["ok"])
            self.assertEqual(listed["count"], 1)
            item = listed["items"][0]
            self.assertEqual(item["rel_path"], ".azu-backups/vls_discard/20261217_112026")
            self.assertTrue(item["restorable"])
            self.assertIn("README.ja.md", item["sample_files"])

            # Path traversal must be rejected
            bad = hub_server.restore_repo_backup(root, "../outside")
            self.assertFalse(bad["ok"])

            # Restore snapshot cleanly overwrites working files & preserves backup
            res = hub_server.restore_repo_backup(root, item["rel_path"])
            self.assertTrue(res["ok"])
            self.assertEqual(res["count"], 2)
            self.assertEqual((root / "README.ja.md").read_text(encoding="utf-8"), "old-readme\n")
            self.assertEqual((root / "sub" / "note.txt").read_text(encoding="utf-8"), "old-note\n")
            self.assertTrue(snap.is_dir())


    def test_visual_test_runner_json_progress_stream(self):
        import json as _json
        import subprocess as _sp
        import sys as _sys

        proc = _sp.run(
            [_sys.executable, "-m", "tests.run_tests", "--json-report", "--json-progress", "-k", "test_clean_pycache"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        events = [_json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
        self.assertTrue(any(ev.get("event") == "start" for ev in events), events)
        self.assertTrue(any(ev.get("event") == "progress" for ev in events), events)
        done_evs = [ev for ev in events if ev.get("event") == "done"]
        self.assertEqual(len(done_evs), 1)
        self.assertTrue(done_evs[0].get("ok"))
        self.assertGreaterEqual(done_evs[0].get("tests_run", 0), 1)
        mods = done_evs[0].get("modules") or []
        self.assertTrue(mods and isinstance(mods[0].get("tests"), list) and len(mods[0]["tests"]) >= 1)
        self.assertIn("status", mods[0]["tests"][0])


    def test_hub_config_and_azu_versions_stay_in_sync(self):
        import json
        from scripts.version_log_studio.version_engine import VersionLogEngine

        repo_root = Path(__file__).resolve().parent.parent
        hub = json.loads((repo_root / "tools" / "hub_config.json").read_text(encoding="utf-8"))
        ver = json.loads((repo_root / "tools" / ".azu_versions.json").read_text(encoding="utf-8-sig"))
        ver_items = ver.get("items", [])
        ver_ids = {str(it.get("id", "")).replace("-", "_") for it in ver_items}
        all_ver_paths = {p.strip("/") for it in ver_items for p in (it.get("paths") or [])}

        for tool in hub.get("tools", []):
            norm_id = str(tool.get("id", "")).replace("-", "_")
            t_paths = [p.strip("/") for p in (tool.get("paths") or [])]
            has_id_or_primary = norm_id in ver_ids or any(
                p in all_ver_paths for p in t_paths if p.endswith((".py", ".html"))
            )
            self.assertTrue(has_id_or_primary, f"Hub tool {norm_id!r} missing from tools/.azu_versions.json")
            for tp in t_paths:
                self.assertIn(tp, all_ver_paths, f"Hub tool {norm_id!r} path {tp!r} not tracked in tools/.azu_versions.json")

        # Also verify VersionEngine runtime auto-merge rescues a missing Hub tool without drift
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / "tools").mkdir()
            (troot / "tools" / "hub_config.json").write_text(
                json.dumps({"tools": [{"id": "new-tool", "name": "New Tool", "paths": ["tools/new_tool.py"]}]}),
                encoding="utf-8",
            )
            (troot / "tools" / ".azu_versions.json").write_text(
                json.dumps({"items": [{"id": "existing", "name": "Existing", "paths": ["tools/existing.py"]}]}),
                encoding="utf-8",
            )
            cfg = VersionLogEngine(troot).load_config()
            ids = [it["id"] for it in cfg["items"]]
            self.assertIn("new_tool", ids)



    def test_audit_stage1_and_stage2_regressions(self):
        # 1. release.yml must not use the broken `&& inputs.draft || true` expression
        rel_yml = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("github.event_name != 'workflow_dispatch' || inputs.draft", rel_yml)
        self.assertNotIn("&& inputs.draft || true", rel_yml)

        # 2. wiki_sync skips fenced code blocks when rewriting relative images
        from scripts import wiki_sync
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            (docs / "guide.md").write_text(
                "# Guide\n\n![real](img/a.png)\n\n```markdown\n![example](img/b.png)\n```\n",
                encoding="utf-8",
            )
            (docs / "_Sidebar.md").write_text("manual sidebar\n", encoding="utf-8")
            res = wiki_sync.build_wiki_pages(root, docs_dir="docs", sync_readme=False, generate_sidebar=True, repo_slug="o/r", branch="main")
            self.assertTrue(res["ok"])
            page = res["pages"]["guide.md"]
            self.assertIn("![real](https://raw.githubusercontent.com/o/r/main/docs/img/a.png)", page)
            self.assertIn("![example](img/b.png)", page)
            self.assertNotIn("[[_Sidebar]]", res["pages"]["_Sidebar.md"])

        # 3. update_major_tag uses extraheader instead of plaintext token in URL
        umt_src = (ROOT / "scripts" / "update_major_tag.py").read_text(encoding="utf-8")
        self.assertIn("extraheader=AUTHORIZATION: basic", umt_src)
        self.assertIn("GIT_TERMINAL_PROMPT", umt_src)
        self.assertNotIn("x-access-token:{token}@github.com", umt_src)

        # 4. exif_inspector.send_exif_preview returns 404 JSON instead of raising
        from tools import exif_inspector
        sent = {}
        orig_send_json = exif_inspector.tool_runtime.send_json
        try:
            exif_inspector.tool_runtime.send_json = lambda h, payload, status=200, **kw: sent.update({"payload": payload, "status": status})
            exif_inspector.send_exif_preview(object(), {"root": [str(ROOT)], "rel": ["nonexistent_xyz.png"]})
            self.assertEqual(sent.get("status"), 404)
            self.assertFalse(sent.get("payload", {}).get("ok", True))
        finally:
            exif_inspector.tool_runtime.send_json = orig_send_json

        # 5. git_workbench_ext._run_git delegates to git_workbench._run_git via git_workbench_common
        ext_src = (ROOT / "tools" / "git_workbench_ext.py").read_text(encoding="utf-8")
        common_src = (ROOT / "tools" / "git_workbench_common.py").read_text(encoding="utf-8")
        self.assertIn("from tools.git_workbench_common import", ext_src)
        self.assertIn("return _gw._run_git(", common_src)
        self.assertNotIn("subprocess.run", ext_src)


    def test_audit_runtime_bugfixes_run_tool_server_backup_file_and_wiki_delegate(self):
        import tempfile
        from tools import backup_store, init_workflow, tool_runtime

        # 1. tool_runtime.run_tool_server exists and is callable
        self.assertTrue(callable(getattr(tool_runtime, "run_tool_server", None)))
        self.assertTrue(callable(getattr(tool_runtime, "json_str", None)))

        # 2. backup_store.backup_file creates a timestamped copy under .azu-backups
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = root / "sample.png"
            img.write_bytes(b"PNGDATA")
            backed = backup_store.backup_file(img, root)
            self.assertIsNotNone(backed)
            self.assertTrue(backed.is_file())
            self.assertEqual(backed.read_bytes(), b"PNGDATA")
            self.assertEqual(backed.parent, root / ".azu-backups")

        # 3. _wiz_wiki_delegate falls back to ROOT_DIR without NameError
        captured = []
        init_workflow._wiz_wiki_delegate(
            lambda payload, *_a, **_kw: captured.append(payload),
            lambda: "",
            {"docs_dir": "docs"},
            "preview",
        )
        self.assertEqual(len(captured), 1)
        self.assertIsInstance(captured[0], dict)


    def test_git_archive_preview_and_published_release_source_archives(self):
        import json as _json
        import subprocess as _sp
        import tempfile
        from unittest import mock
        from tools import init_workflow
        from tools import git_workbench, release_bundle

        # 1. Real git archive preview respects .gitattributes export-ignore & writes test-release.zip
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _sp.run(["git", "init", "-b", "main"], cwd=str(repo), check=True, capture_output=True)
            _sp.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True, capture_output=True)
            _sp.run(["git", "config", "user.name", "Tester"], cwd=str(repo), check=True, capture_output=True)
            (repo / "app.py").write_text("print('ok')\n", encoding="utf-8")
            (repo / "secret_notes.txt").write_text("ignore me\n", encoding="utf-8")
            (repo / ".gitattributes").write_text("secret_notes.txt export-ignore\n.gitattributes export-ignore\n", encoding="utf-8")
            _sp.run(["git", "add", "."], cwd=str(repo), check=True, capture_output=True)
            _sp.run(["git", "commit", "-m", "init"], cwd=str(repo), check=True, capture_output=True)

            res_zip = release_bundle.preview_git_archive(repo, ref="HEAD", fmt="zip", write_output=True, out_dir="dist")
            self.assertTrue(res_zip["ok"], res_zip)
            self.assertEqual(res_zip["command"], "git archive --format=zip --output=test-release.zip HEAD")
            inc_paths = [f["path"] for f in res_zip["files_sample"]]
            self.assertIn("app.py", inc_paths)
            self.assertNotIn("secret_notes.txt", inc_paths)
            self.assertIn("secret_notes.txt", res_zip["excluded_sample"])
            self.assertEqual(res_zip["output_rel_path"], "dist/test-release.zip")
            self.assertTrue((repo / "dist" / "test-release.zip").is_file())

            res_tar = release_bundle.preview_git_archive(repo, ref="HEAD", fmt="tar.gz", write_output=True, out_dir="dist")
            self.assertTrue(res_tar["ok"], res_tar)
            self.assertIn("app.py", [f["path"] for f in res_tar["files_sample"]])
            self.assertTrue((repo / "dist" / "test-release.tar.gz").is_file())

            # 1b. handle_release_bundle_get resolves relative dist/*.zip & *.tar.gz against target_dir and rejects traversal
            import io as _io
            class _FakeHandler:
                def __init__(self):
                    self.status = None
                    self.headers = {}
                    self.wfile = _io.BytesIO()
                def send_response(self, code):
                    self.status = code
                def send_header(self, k, v):
                    self.headers[k] = v
                def end_headers(self):
                    pass

            for rel_name, exp_ct in (("dist/test-release.zip", "application/zip"), ("dist/test-release.tar.gz", "application/gzip")):
                h = _FakeHandler()
                handled = release_bundle.handle_release_bundle_get(
                    h, "/api/release-bundle/download",
                    {"target_dir": [str(repo)], "file": [rel_name]},
                    default_root=Path.cwd(),
                )
                self.assertTrue(handled)
                self.assertEqual(h.status, 200)
                self.assertEqual(h.headers.get("Content-Type"), exp_ct)
                self.assertGreater(len(h.wfile.getvalue()), 0)

            outside = repo.parent / "outside_test_escape.zip"
            outside.write_bytes(b"PK")
            try:
                h_esc = _FakeHandler()
                release_bundle.handle_release_bundle_get(
                    h_esc, "/api/release-bundle/download",
                    {"target_dir": [str(repo)], "file": [f"../{outside.name}"]},
                    default_root=Path.cwd(),
                )
                self.assertIn(h_esc.status, (403, 404))
            finally:
                outside.unlink(missing_ok=True)

            # 2. Published release includes auto-generated GitHub Source code (zip / tar.gz); Draft does not
            pub_json = _json.dumps({
                "tagName": "U1.8.1",
                "name": "Release U1.8.1",
                "body": "notes",
                "isDraft": False,
                "isPrerelease": False,
                "url": "https://github.com/AZUSTOCK/demo/releases/tag/U1.8.1",
                "assets": [],
            })
            with mock.patch.object(git_workbench, "_run_gh", return_value=(0, pub_json, "")):
                det = git_workbench.gh_item_detail(repo, "release", "U1.8.1")
            self.assertTrue(det["ok"])
            arcs = det["data"].get("source_archives") or []
            self.assertEqual([a["name"] for a in arcs], ["Source code (zip)", "Source code (tar.gz)"])
            self.assertEqual(arcs[0]["url"], "https://github.com/AZUSTOCK/demo/archive/refs/tags/U1.8.1.zip")

            draft_json = _json.dumps({
                "tagName": "U1.8.2",
                "name": "Draft",
                "body": "",
                "isDraft": True,
                "isPrerelease": False,
                "url": "https://github.com/AZUSTOCK/demo/releases/tag/U1.8.2",
                "assets": [],
            })
            with mock.patch.object(git_workbench, "_run_gh", return_value=(0, draft_json, "")):
                det_d = git_workbench.gh_item_detail(repo, "release", "U1.8.2")
            self.assertTrue(det_d["ok"])
            self.assertFalse(det_d["data"].get("source_archives"))

            # 3. gh_delete_draft_release deletes draft releases and refuses published releases
            with mock.patch.object(git_workbench, "_run_gh", side_effect=[
                (0, _json.dumps({"isDraft": True}), ""),
                (0, "Deleted release U1.8.2", ""),
            ]) as m_gh:
                res_del = git_workbench.gh_delete_draft_release(repo, "U1.8.2")
            self.assertTrue(res_del["ok"], res_del)
            self.assertEqual(m_gh.call_args_list[1][0][1], ["release", "delete", "U1.8.2", "--yes"])

            with mock.patch.object(git_workbench, "_run_gh", return_value=(0, _json.dumps({"isDraft": False}), "")):
                res_pub_del = git_workbench.gh_delete_draft_release(repo, "U1.8.1")
            self.assertFalse(res_pub_del["ok"])
            self.assertIn("published", res_pub_del["error"].lower())

            res_bad_tag = git_workbench.gh_delete_draft_release(repo, "bad tag!")
            self.assertFalse(res_bad_tag["ok"])

            # 3b. gh_delete_release with allow_published=True deletes published release + remote/local tags
            import subprocess as _sp
            _sp.run(["git", "tag", "U1.8.1"], cwd=repo, check=True, capture_output=True)
            with mock.patch.object(git_workbench, "_run_gh", side_effect=[
                (0, _json.dumps({"isDraft": False}), ""),
                (0, "Deleted release U1.8.1", ""),
            ]) as m_gh_pub:
                res_pub_ok = git_workbench.gh_delete_release(
                    repo, "U1.8.1", allow_published=True, cleanup_tag=True, delete_local_tag=True
                )
            self.assertTrue(res_pub_ok["ok"], res_pub_ok)
            self.assertTrue(res_pub_ok["cleanup_tag"])
            self.assertTrue(res_pub_ok["local_tag_deleted"])
            self.assertEqual(m_gh_pub.call_args_list[1][0][1], ["release", "delete", "U1.8.1", "--yes", "--cleanup-tag"])
            tag_chk = _sp.run(["git", "tag", "-l", "U1.8.1"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(tag_chk.stdout.strip(), "")

            # 4. workflow_generator update_draft defaults to true (omits false) and round-trips false
            from tools import init_workflow, workflow_generator
            yml_default = workflow_generator.generate_workflows({"workflows": ["log_release"], "logs_dir": "logs", "tag_prefix": "U", "draft": True})["files"][".github/workflows/release-from-logs.yml"]
            self.assertNotIn("update_draft: false", yml_default)
            yml_no_upd = workflow_generator.generate_workflows({"workflows": ["log_release"], "logs_dir": "logs", "tag_prefix": "U", "draft": True, "update_draft": False})["files"][".github/workflows/release-from-logs.yml"]
            self.assertIn("update_draft: false", yml_no_upd)
            parsed_opts = {}
            init_workflow._parse_log_release_yml(yml_no_upd, "release-from-logs.yml", False, [], parsed_opts)
            self.assertFalse(parsed_opts["update_draft"])
            parsed_def = {}
            init_workflow._parse_log_release_yml(yml_default, "release-from-logs.yml", False, [], parsed_def)
            self.assertTrue(parsed_def["update_draft"])

    def test_three_way_merge_preserves_local_edits_and_marks_overlapping_conflicts(self):
        from unittest import mock
        from tools import init_workflow
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            repo = td_path / "merge_repo"
            repo.mkdir()
            reg_path = td_path / "managed_repos.json"
            bak_root = td_path / "backups"
            rel = ".github/workflows/demo.yml"

            base_tpl = "\n".join([
                "name: Demo CI",
                "on: [push]",
                "jobs:",
                "  build:",
                "    runs-on: ubuntu-latest",
                "    steps:",
                "      - uses: actions/checkout@v4",
                "      - run: echo step1",
                "      - run: echo step2",
                "      - run: echo v1",
                "",
            ])
            new_tpl = base_tpl.replace("echo v1", "echo v2")

            # Case A: non-overlapping local edit (line 2) + template update (line 10) -> clean auto-merge
            local_non_overlap = base_tpl.replace("on: [push]", "on: [push, pull_request]")
            dest = repo / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(local_non_overlap, encoding="utf-8")

            with mock.patch.object(init_workflow, "REGISTRY_PATH", reg_path),                  mock.patch.object(init_workflow, "BACKUP_ROOT", bak_root),                  mock.patch.object(
                     init_workflow,
                     "_plan_repo_sync",
                     return_value=({"workflows": ["discord"]}, {rel: new_tpl}, []),
                 ):
                init_workflow.upsert_registry_entry(
                    str(repo),
                    {"workflows": ["discord"]},
                    [rel],
                    template_hashes={rel: init_workflow._sha256_text(base_tpl)},
                    template_texts={rel: base_tpl},
                )
                entry = init_workflow.load_registry()[0]
                _, sync_expected, _, meta = init_workflow._plan_effective_expected(str(repo), entry)
                self.assertIn(rel, meta["auto_merged_files"])
                self.assertEqual(meta["conflict_files"], [])
                merged = sync_expected[rel]
                self.assertIn("on: [push, pull_request]", merged)
                self.assertIn("echo v2", merged)
                self.assertNotIn("<<<<<<<", merged)
                st = init_workflow.check_repo_sync_status(entry)
                self.assertEqual(st["sync_detail"], "auto_merge")

                # Case B: overlapping edit on the exact same line -> conflict markers, never silent overwrite
                local_overlap = base_tpl.replace("echo v1", "echo custom_local")
                dest.write_text(local_overlap, encoding="utf-8")
                _, sync_expected2, _, meta2 = init_workflow._plan_effective_expected(str(repo), entry)
                self.assertIn(rel, meta2["conflict_files"])
                self.assertEqual(meta2["auto_merged_files"], [])
                self.assertIn("<<<<<<< Local (Disk)", sync_expected2[rel])
                self.assertIn("echo custom_local", sync_expected2[rel])
                self.assertIn("echo v2", sync_expected2[rel])
                st2 = init_workflow.check_repo_sync_status(entry)
                self.assertEqual(st2["sync_detail"], "conflict")

    def test_performance_optimizations_lazy_assets_myers_aho_corasick_and_etag(self):
        """Verify external cached shared assets, per-lang i18n slicing, gzip/304, Aho-Corasick, and CM6 lazy load."""
        import gzip as _gzip
        import io as _io
        import tempfile as _tf
        from tools import tool_runtime, i18n_studio, repo_guard

        # 1. External shared assets shrink HTML & emit lazy i18n bootstrap
        sample = b"<html><head></head><body><script>AzuDiffUI</script></body></html>"
        inline_out = tool_runtime.inject_shared_ui(sample, ROOT, include_base_css=True, include_diff_ui=None)
        ext_out = tool_runtime.inject_shared_ui(sample, ROOT, include_base_css=True, include_diff_ui=None, external_assets=True)
        self.assertGreater(len(inline_out), 900_000)
        self.assertLess(len(ext_out), 60_000)
        ext_str = ext_out.decode("utf-8")
        self.assertIn('"_lazy":true', ext_str)
        self.assertIn('/assets/shared/i18n_packs.json?v=', ext_str)
        self.assertIn('/assets/shared/shared_ui.js?v=', ext_str)
        self.assertIn('/assets/shared/diff_ui.js?v=', ext_str)

        # 2. send_bytes gzip + ETag / 304 Not Modified
        class _DummyHandler:
            def __init__(self, path="", headers=None):
                self.path = path
                self.headers = headers or {}
                self.status = None
                self.resp_headers = {}
                self.wfile = _io.BytesIO()
            def send_response(self, status):
                self.status = int(status)
            def send_header(self, k, v):
                self.resp_headers[k] = v
            def end_headers(self):
                pass

        h_en = _DummyHandler("/assets/shared/i18n_packs.json?lang=en&v=1", {"Accept-Encoding": "gzip"})
        self.assertTrue(tool_runtime.serve_ui_asset(h_en, "/assets/shared/i18n_packs.json", ROOT))
        self.assertEqual(h_en.status, 200)
        self.assertEqual(h_en.resp_headers.get("Content-Encoding"), "gzip")
        self.assertTrue(h_en.resp_headers.get("ETag"))
        en_payload = json.loads(_gzip.decompress(h_en.wfile.getvalue()).decode("utf-8"))
        self.assertIn("zh_to_en", en_payload)
        self.assertNotIn("en_to_ja", en_payload)

        h_304 = _DummyHandler("/assets/shared/i18n_packs.json?lang=en&v=1", {"If-None-Match": h_en.resp_headers["ETag"]})
        self.assertTrue(tool_runtime.serve_ui_asset(h_304, "/assets/shared/i18n_packs.json", ROOT))
        self.assertEqual(h_304.status, 304)
        self.assertEqual(h_304.wfile.getvalue(), b"")

        # Allowlist blocks Python source under /assets/shared/
        h_bad = _DummyHandler("/assets/shared/tool_runtime.py")
        self.assertFalse(tool_runtime.serve_ui_asset(h_bad, "/assets/shared/tool_runtime.py", ROOT))

        # 3. Aho-Corasick multi-pattern matcher
        found = i18n_studio._aho_corasick_find_present(
            "alpha beta gamma delta", ["beta", "gamma", "missing_key", "alp"]
        )
        self.assertEqual(found, {"beta", "gamma", "alp"})

        # 4. repo_guard 8 KB header pre-read skips binary files with NUL byte
        with _tf.TemporaryDirectory() as td:
            bin_p = Path(td) / "blob.dat"
            bin_p.write_bytes(b"\x89PNG\r\n\x1a\n\x00" + b"ghp_" + b"A" * 40)
            self.assertEqual(repo_guard._scan_text_secrets(bin_p), [])

        # 5. VLS lazy-loads cm6_md_editor.min.js instead of blocking initial HTML parse
        studio_html = (ROOT / "scripts" / "version_log_studio" / "studio.html").read_text(encoding="utf-8")
        studio_core = (ROOT / "scripts" / "version_log_studio" / "assets" / "studio_core.js").read_text(encoding="utf-8")
        self.assertNotIn('<script src="/assets/vls/cm6_md_editor.min.js"></script>', studio_html)
        self.assertIn("azuEnsureCm6MdEditor", studio_core)

if __name__ == "__main__":
    unittest.main()


class TestCommitTrackingHelpers(unittest.TestCase):
    def test_build_commit_target_local_and_missing(self):
        from unittest import mock
        import git_workbench as gw
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(gw, "_resolve_local_commit", return_value={
                "sha": "1507b1105280f0d863b9fb23fce408992a080241",
                "short": "1507b11",
                "subject": "log",
                "date": "2026-12-21",
                "local_exists": True,
            }):
                tc = gw._build_commit_target(
                    root,
                    "1507b11",
                    ref="1507b11",
                    is_branch=False,
                    repo_base="https://github.com/AZUSTOCK/demo",
                )
            self.assertTrue(tc["local_exists"])
            self.assertEqual(tc["short"], "1507b11")
            self.assertEqual(tc["url"], "https://github.com/AZUSTOCK/demo/commit/1507b1105280f0d863b9fb23fce408992a080241")

            with mock.patch.object(gw, "_resolve_local_commit", return_value=None):
                missing = gw._build_commit_target(
                    root,
                    "deadbeef1234",
                    ref="deadbeef1234",
                    is_branch=False,
                    repo_base="https://github.com/AZUSTOCK/demo",
                )
            self.assertFalse(missing["local_exists"])
            self.assertEqual(missing["short"], "deadbee")
            self.assertEqual(missing["url"], "https://github.com/AZUSTOCK/demo/commit/deadbeef1234")

    def test_resolve_release_target_commit_draft_uses_api(self):
        from unittest import mock
        import git_workbench as gw
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(gw, "_fetch_gh_release_target_commitish", return_value="1507b1105280f0d863b9fb23fce408992a080241") as m_api, \
                 mock.patch.object(gw, "_resolve_local_commit", return_value={
                     "sha": "1507b1105280f0d863b9fb23fce408992a080241",
                     "short": "1507b11",
                     "subject": "log",
                     "date": "2026-12-21",
                     "local_exists": True,
                 }):
                tc = gw._resolve_release_target_commit(root, "U1.8.1", is_draft=True, repo_base="https://github.com/AZUSTOCK/demo")
            m_api.assert_called_once()
            self.assertIsNotNone(tc)
            self.assertTrue(tc["local_exists"])
            self.assertFalse(tc["is_branch"])
            self.assertEqual(tc["short"], "1507b11")

    def test_enrich_gh_overview_releases_resolves_published_and_draft_sha(self):
        from unittest import mock
        import git_workbench as gw
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            releases = [
                {"tagName": "U1.8.0", "name": "U1.8.0", "isDraft": False},
                {"tagName": "U1.8.1", "name": "U1.8.1", "isDraft": True},
            ]
            api_releases = [
                {"tag_name": "U1.8.0", "target_commitish": "main", "html_url": "https://github.com/AZUSTOCK/demo/releases/tag/U1.8.0"},
                {"tag_name": "U1.8.1", "target_commitish": "1507b1105280f0d863b9fb23fce408992a080241", "html_url": "https://github.com/AZUSTOCK/demo/releases/tag/untagged-abc"},
            ]
            def fake_resolve(_root, ref):
                if ref == "refs/tags/U1.8.0":
                    return {"sha": "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111", "short": "aaaa111", "subject": "rel", "date": "2026-12-20", "local_exists": True}
                if ref == "1507b1105280f0d863b9fb23fce408992a080241":
                    return {"sha": "1507b1105280f0d863b9fb23fce408992a080241", "short": "1507b11", "subject": "log", "date": "2026-12-21", "local_exists": True}
                return None
            with mock.patch.object(gw, "_resolve_local_commit", side_effect=fake_resolve):
                gw._enrich_gh_overview_releases(root, releases, api_releases, "https://github.com/AZUSTOCK/demo")
            self.assertEqual(releases[0]["target_sha"], "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111")
            self.assertEqual(releases[1]["target_sha"], "1507b1105280f0d863b9fb23fce408992a080241")
            self.assertEqual(releases[1]["target_commitish"], "1507b1105280f0d863b9fb23fce408992a080241")
            self.assertEqual(releases[1]["url"], "https://github.com/AZUSTOCK/demo/releases/tag/untagged-abc")

    def test_detect_log_release_draft_sync(self):
        import git_workbench as gw
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wf_dir = root / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            # No caller workflows -> False
            self.assertFalse(gw._detect_log_release_draft_sync(root))
            # Reusable definition file itself must not trigger True
            (wf_dir / "reusable-log-release.yml").write_text("name: Reusable\non:\n  workflow_call:\n", encoding="utf-8")
            self.assertFalse(gw._detect_log_release_draft_sync(root))
            # Caller workflow with update_draft: false -> False
            rel_wf = wf_dir / "release.yml"
            rel_wf.write_text(
                "jobs:\n  log-release:\n    uses: AZUSTOCK/azu-workflows/.github/workflows/reusable-log-release.yml@v1\n    with:\n      update_draft: false\n",
                encoding="utf-8",
            )
            self.assertFalse(gw._detect_log_release_draft_sync(root))
            # Caller workflow omitting update_draft (default true) -> True
            rel_wf.write_text(
                "jobs:\n  log-release:\n    uses: ./.github/workflows/reusable-log-release.yml\n    with:\n      logs_dir: logs\n",
                encoding="utf-8",
            )
            self.assertTrue(gw._detect_log_release_draft_sync(root))

    def test_gh_edit_release_notes_stdin_and_validation(self):
        from unittest import mock
        import git_workbench as gw
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(gw, "_resolve_git_root", return_value=(root, None)):
                bad = gw.gh_edit_release_notes(root, "--bad-tag", "hello")
                self.assertFalse(bad["ok"])
                with mock.patch.object(gw, "_run_gh", return_value=(0, "https://github.com/AZUSTOCK/demo/releases/tag/U1.8.1", "")) as m_gh:
                    ok = gw.gh_edit_release_notes(root, "U1.8.1", "# Title\n\n- item `code`\n")
            self.assertTrue(ok["ok"])
            self.assertEqual(ok["tag"], "U1.8.1")
            m_gh.assert_called_once_with(
                root,
                ["release", "edit", "U1.8.1", "--notes-file", "-"],
                timeout=30,
                stdin_text="# Title\n\n- item `code`\n",
            )

    def test_enrich_gh_overview_releases_uses_single_show_ref_batch(self):
        from unittest import mock
        import git_workbench as gw
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            show_ref_out = (
                "1111111111111111111111111111111111111111 refs/heads/main\n"
                "2222222222222222222222222222222222222222 refs/tags/U1.8.0\n"
                "3333333333333333333333333333333333333333 refs/tags/U1.8.0^{}\n"
            )
            releases = [
                {"tagName": "U1.8.0", "isDraft": False},
                {"tagName": "U1.8.1", "isDraft": True},
                {"tagName": "U1.8.2", "isDraft": True},
            ]
            api_releases = [
                {"tag_name": "U1.8.0", "target_commitish": "main"},
                {"tag_name": "U1.8.1", "target_commitish": "main"},
                {"tag_name": "U1.8.2", "target_commitish": "4444444444444444444444444444444444444444"},
            ]
            with mock.patch.object(gw, "_run_git", return_value=(0, show_ref_out, "")) as m_git, \
                 mock.patch.object(gw, "_resolve_local_commit") as m_slow:
                gw._enrich_gh_overview_releases(root, releases, api_releases, "https://github.com/AZUSTOCK/demo")
            m_git.assert_called_once_with(root, ["show-ref", "--dereference"])
            m_slow.assert_not_called()
            self.assertEqual(releases[0]["target_sha"], "3333333333333333333333333333333333333333")
            self.assertEqual(releases[1]["target_sha"], "1111111111111111111111111111111111111111")
            self.assertEqual(releases[2]["target_sha"], "4444444444444444444444444444444444444444")

    def test_hub_tasks_follow_target_repo_and_isolate_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root_a = Path(tmp) / "repo_a"
            (root_a / "tools" / "tests").mkdir(parents=True)
            (root_a / "tools" / "tests" / "run_tests.py").write_text("print('ok')\n", encoding="utf-8")
            (root_a / "logs" / "U1.0").mkdir(parents=True)

            tasks_a = hub_server.list_hub_tasks_for_repo(root_a)
            by_id_a = {t["id"]: t for t in tasks_a}
            self.assertIn("unittest", by_id_a)
            self.assertEqual(by_id_a["unittest"]["cmd"], ["-m", "tools.tests.run_tests"])
            self.assertIn("log_check", by_id_a)
            self.assertIn("U", by_id_a["log_check"]["cmd"])
            self.assertIn("clean_pycache", by_id_a)

            root_b = Path(tmp) / "repo_b"
            (root_b / ".azuworkflows").mkdir(parents=True)
            (root_b / ".azuworkflows" / "hub_config.json").write_text(
                json.dumps({"tasks": [{"id": "custom_ping", "name": "Ping", "cmd": ["-c", "print('pong')"]}]}),
                encoding="utf-8",
            )
            tasks_b = hub_server.list_hub_tasks_for_repo(root_b)
            by_id_b = {t["id"]: t for t in tasks_b}
            self.assertIn("custom_ping", by_id_b)
            self.assertNotIn("unittest", by_id_b)
            self.assertIn("clean_pycache", by_id_b)

            # Verify per-repo state isolation in _HUB_TASKS_STATE
            k_a = hub_server._task_state_key(root_a, "clean_pycache")
            k_b = hub_server._task_state_key(root_b, "clean_pycache")
            self.assertNotEqual(k_a, k_b)
            with hub_server._HUB_LOCK:
                hub_server._HUB_TASKS_STATE[k_a] = {"status": "ok", "output": "from_a", "elapsed": 1.2, "returncode": 0}
                hub_server._HUB_TASKS_STATE[k_b] = {"status": "failed", "output": "from_b", "elapsed": 0.4, "returncode": 1}
            try:
                snap_a = hub_server.hub_task_snapshot(by_id_a["clean_pycache"], root_dir=root_a)
                snap_b = hub_server.hub_task_snapshot(by_id_b["clean_pycache"], root_dir=root_b)
                self.assertEqual(snap_a["status"], "ok")
                self.assertEqual(snap_a["output"], "from_a")
                self.assertEqual(snap_b["status"], "failed")
                self.assertEqual(snap_b["output"], "from_b")
                cleared_a = hub_server.clear_hub_task("clean_pycache", root_dir=root_a)
                self.assertEqual(cleared_a["status"], "idle")
                self.assertEqual(hub_server.hub_task_snapshot(by_id_b["clean_pycache"], root_dir=root_b)["status"], "failed")
            finally:
                with hub_server._HUB_LOCK:
                    hub_server._HUB_TASKS_STATE.pop(k_a, None)
                    hub_server._HUB_TASKS_STATE.pop(k_b, None)

        # Frontend wiring contracts
        proj_js = (ROOT / "tools" / "hub_assets" / "hub_projects.js").read_text(encoding="utf-8")
        core_js = (ROOT / "tools" / "hub_assets" / "hub_core.js").read_text(encoding="utf-8")
        tasks_js = (ROOT / "tools" / "hub_assets" / "hub_tasks.js").read_text(encoding="utf-8")
        self.assertIn("refreshHubTasksForActiveRepo", proj_js)
        self.assertIn("getHubActiveTargetDir", core_js)
        self.assertIn("target_dir", core_js)
        self.assertIn("target_dir", tasks_js)

    def test_p1_onboarding_core_filter_and_pyproject_cli(self):
        raw_pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        try:
            import tomllib  # Python 3.11+
            scripts = tomllib.loads(raw_pyproject).get("project", {}).get("scripts", {})
        except ModuleNotFoundError:
            import re as _re
            m_sec = _re.search(r"(?ms)^\[project\.scripts\]\s*\n(.*?)(?:^\[|\Z)", raw_pyproject)
            scripts = dict(_re.findall(r'(?m)^([\w-]+)\s*=\s*"([^"]+)"', m_sec.group(1))) if m_sec else {}
        self.assertEqual(scripts.get("azu"), "azu_workflows.tools.cli:main")
        self.assertEqual(scripts.get("azu-workflows"), "azu_workflows.tools.cli:main")
        self.assertNotIn("azu-hub", scripts)
        self.assertNotIn("azu-project-hub", scripts)
        self.assertNotIn("azu-import-changelog", scripts)
        self.assertTrue((ROOT / "tools" / "__init__.py").is_file())

        hub_cfg = json.loads((ROOT / "tools" / "hub_config.json").read_text(encoding="utf-8"))
        self.assertNotIn("number keys select", hub_cfg.get("subtitle", ""))
        self.assertIn("Ctrl+K", hub_cfg.get("subtitle", ""))

        hub_html = (ROOT / "tools" / "hub.html").read_text(encoding="utf-8")
        core_js = (ROOT / "tools" / "hub_assets" / "hub_core.js").read_text(encoding="utf-8")
        proj_js = (ROOT / "tools" / "hub_assets" / "hub_projects.js").read_text(encoding="utf-8")
        self.assertIn('id="hub-onboarding-card"', hub_html)
        self.assertIn("HUB_CORE_TOOL_IDS", core_js)
        self.assertIn("showHubOnboardingCard", core_js)
        self.assertIn("showHubOnboardingCard", proj_js)
        self.assertIn("HUB_MAX_LIVE_FRAMES", core_js)
        self.assertIn("pruneIdleToolFrames", core_js)

    def test_hub_open_user_data_and_browser_memory_controls(self):
        """POST /api/hub/open-user-data opens AZU_HOME and Hub exposes manual state/memory buttons."""
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as td:
            user_home = Path(td) / "azu_home_test"
            captured = {}

            class _FakeHandler:
                pass

            def _fake_send_json(_handler, payload, status=200):
                captured["payload"] = payload
                captured["status"] = status

            with mock.patch.dict(os.environ, {"AZU_HOME": str(user_home)}, clear=False),                  mock.patch.object(hub_server.tool_runtime, "open_folder_in_os", return_value=True) as mock_open,                  mock.patch.object(hub_server.tool_runtime, "send_json", side_effect=_fake_send_json):
                handled = hub_server.dispatch_common_hub_post(
                    _FakeHandler(), "/api/hub/open-user-data", {}, root_dir=ROOT, config_path=None
                )
            self.assertTrue(handled)
            self.assertTrue(user_home.is_dir())
            mock_open.assert_called_once_with(user_home.resolve())
            self.assertEqual(captured["payload"], {"ok": True, "path": str(user_home.resolve())})

        hub_html = (ROOT / "tools" / "hub.html").read_text(encoding="utf-8")
        modals_js = (ROOT / "tools" / "hub_assets" / "hub_modals.js").read_text(encoding="utf-8")
        self.assertIn('id="st-open-userdata-btn"', hub_html)
        self.assertIn('id="st-clear-browser-mem-btn"', hub_html)
        self.assertIn("/api/hub/open-user-data", modals_js)
        self.assertIn("st-clear-browser-mem-btn", modals_js)
        self.assertIn("azuClearBrowserMemory", modals_js)
        self.assertIn("window.azuConfirm", modals_js)
        layout_js = (ROOT / "tools" / "shared_ui_layout.js").read_text(encoding="utf-8")
        self.assertIn("global.azuClearBrowserMemory", layout_js)
        self.assertNotIn('id="bk-trash-cb"', hub_html)
        self.assertIn("confirmBackupDelete", modals_js)
        shared_js = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("cfg.checkbox", shared_js)

    def test_generalized_ui_has_no_azucout_residuals(self):
        """User-facing UI options and placeholders stay generalized with no azucout leftovers."""
        for rel in (
            "tools/hub.html",
            "tools/hub_config.json",
            "tools/hub_assets/hub_core.js",
            "tools/init_workflow.html",
            "tools/init_workflow_assets/wizard_core.js",
        ):
            content = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("azucout", content.lower(), f"Unexpected azucout leftover in {rel}")
        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            (troot / "tests").mkdir()
            (troot / "tests" / "run_tests.py").write_text("# runner\n", encoding="utf-8")
            tasks = hub_server.list_hub_tasks_for_repo(troot)
            ut = next(t for t in tasks if t.get("id") == "unittest")
            self.assertNotIn("azucout", ut["desc"].lower())
            opt_vals = [o["value"] for o in ut["option_select"]["options"]]
            self.assertEqual(opt_vals, ["table", "unittest"])

    def test_detect_repo_log_prefix_custom_and_config(self):
        """_detect_repo_log_prefix supports custom hyphenated prefixes and .azu_versions.json override."""
        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            logs_dir = troot / "logs"
            (logs_dir / "release-1.0").mkdir(parents=True)
            self.assertEqual(hub_server._detect_repo_log_prefix(logs_dir), "release-")
            (troot / "tools").mkdir()
            (troot / "tools" / ".azu_versions.json").write_text(
                json.dumps({"version_prefix": "pkg-v"}), encoding="utf-8"
            )
            self.assertEqual(hub_server._detect_repo_log_prefix(logs_dir), "pkg-v")
            (troot / "tools" / ".azu_versions.json").write_text(
                json.dumps({"version_prefix": ""}), encoding="utf-8"
            )
            self.assertEqual(hub_server._detect_repo_log_prefix(logs_dir), "")

    def test_i18n_studio_lazy_render_and_audit_drawer_unused_scan(self):
        """i18n_studio supports unused/orphan scanning, chunked rendering, color-coded rows, and slide-over audit drawer."""
        from tools import i18n_studio

        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            (troot / "tools").mkdir()
            (troot / "tools" / "demo.html").write_text("<div>已使用文字</div>", encoding="utf-8")
            packs = {
                "zh_to_en": {
                    "已使用文字": "Used Text",
                    "未使用的舊條目": "Unused Legacy Entry",
                    "前綴：": "Prefix: ",
                },
                "en_to_ja": {
                    "Used Text": "使用済み",
                    "Orphan English Key": "孤児英語キー",
                },
            }
            unused = i18n_studio.scan_unused(packs, troot)
            by_key = {(u["section"], u["key"]): u for u in unused}
            self.assertNotIn(("zh_to_en", "已使用文字"), by_key)
            self.assertIn(("zh_to_en", "未使用的舊條目"), by_key)
            self.assertFalse(by_key[("zh_to_en", "未使用的舊條目")]["dynamic_risk"])
            self.assertIn(("zh_to_en", "前綴："), by_key)
            self.assertTrue(by_key[("zh_to_en", "前綴：")]["dynamic_risk"])
            self.assertIn(("en_to_ja", "Orphan English Key"), by_key)

        html = (ROOT / "tools" / "i18n_studio.html").read_text(encoding="utf-8")
        css = (ROOT / "tools" / "i18n_studio_assets" / "i18n_studio.css").read_text(encoding="utf-8")
        js = (ROOT / "tools" / "i18n_studio_assets" / "i18n_studio.js").read_text(encoding="utf-8")
        self.assertIn('id="auditDrawer"', html)
        self.assertIn('id="auditStrip"', html)
        self.assertIn('id="lazyRenderBar"', html)
        self.assertNotIn('id="missPanel"', html)
        self.assertIn("tr.row-missing", css)
        self.assertIn("tr.row-unused", css)
        self.assertIn("appendNextRowsChunk", js)
        self.assertIn("locateUnusedItem", js)
        self.assertIn("state.onlyEmpty = false;", js)
        self.assertNotIn("state.query = item.key;", js)
        self.assertNotIn("state.query = resInfo.query;", js)
        self.assertIn(".azu_versions.json", (ROOT / "tools" / "i18n_studio.py").read_text(encoding="utf-8"))
        self.assertNotIn("audit-drawer-foot", html)
        self.assertIn("azu_wf_hub_active_tool", (ROOT / "tools" / "hub_assets" / "hub_core.js").read_text(encoding="utf-8"))
        shared_js = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        base_css = (ROOT / "tools" / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn("azuFormatPathTail", shared_js)
        self.assertIn("azuBuildTrackedRepoItems", shared_js)
        self.assertIn(".azu-picker-inline-sub", base_css)
        self.assertIn("direction: rtl;", base_css)
        self.assertIn("azu-registry-changed", shared_js)
        hub_srv = (ROOT / "tools" / "hub_server.py").read_text(encoding="utf-8")
        self.assertIn("/api/hub/registry/add", hub_srv)
        self.assertIn("/api/hub/registry/delete", hub_srv)
        self.assertIn("/api/hub/registry/prune-missing", hub_srv)
        from tools import init_workflow as _iw
        with tempfile.TemporaryDirectory() as td:
            reg_file = Path(td) / "managed_repos.json"
            reg_file.write_text("[]", encoding="utf-8")
            proj_a = Path(td) / "demo_proj_a"
            proj_a.mkdir()
            orig_fn = _iw._active_registry_path
            _iw._active_registry_path = lambda: reg_file
            try:
                r1 = _iw.add_tracked_repo_entry(str(proj_a))
                self.assertTrue(r1["ok"] and not r1["already_tracked"])
                r2 = _iw.add_tracked_repo_entry(str(proj_a))
                self.assertTrue(r2["ok"] and r2["already_tracked"])
                rem = _iw.remove_registry_entry(str(proj_a))
                self.assertEqual(len(rem), 0)
            finally:
                _iw._active_registry_path = orig_fn

    def test_unified_corner_actions_and_hub_tr_lf_filter_slot(self):
        """All textareas and terminal <pre> outputs get Copy + Expand corner actions; #hub-tr-lf-btn lives in .hub-tr-detail-filters with mute-on-0-fail."""
        shared_js = (ROOT / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        base_css = (ROOT / "tools" / "base_ui.css").read_text(encoding="utf-8")
        hub_html = (ROOT / "tools" / "hub.html").read_text(encoding="utf-8")
        hub_css = (ROOT / "tools" / "hub_assets" / "hub.css").read_text(encoding="utf-8")
        hub_js = (ROOT / "tools" / "hub_assets" / "hub_core.js").read_text(encoding="utf-8")

        for token in (
            "azuGetTaCopySvg",
            "azuSyncTaCopyBtn",
            "_makeCornerCopyBtn",
            "_attachPreActions",
            "azu-code-corner-actions",
            "azu-ta-copy-btn",
            "global.azuEnhanceOutputBoxes = azuEnhanceTextareas",
        ):
            self.assertIn(token, shared_js)

        self.assertIn(".azu-ta-wrap.is-azu-ta-expanded > pre", base_css)
        self.assertIn("overflow-y: visible !important;", base_css)
        self.assertIn(".azu-ta-copy-btn.is-copied", base_css)

        self.assertNotIn('id="hub-tr-lf-btn"', hub_html)
        self.assertIn('id="hub-tr-lf-btn"', hub_js)
        self.assertIn("hub-tr-lf-btn ${totFail ? 'danger' : 'is-muted'}", hub_js)
        self.assertIn("僅跑失敗 (--lf)", hub_js)
        self.assertIn('disabled aria-disabled="true"', hub_js)
        self.assertIn(".hub-tr-lf-btn.is-muted", hub_css)
        fchip_active_line = [ln for ln in hub_css.splitlines() if ".hub-tr-fchip.active" in ln][0]
        self.assertNotIn("font-weight", fchip_active_line)
        # zh-Hant must lazily fetch en_to_zh rather than skipping azuEnsureI18nPacks
        self.assertNotIn("if (norm === 'zh-Hant' && !_hasPackChoiceOverrides(packs))", shared_js)
        self.assertNotIn("if (initLang !== 'zh-Hant' && global.AZU_I18N_PACKS && global.AZU_I18N_PACKS._lazy)", shared_js)
        # Task card Plan A: dedicated option row above status/run footer
        self.assertIn("card-task-mode-row", hub_js)
        self.assertIn("card-foot-wrap", hub_css)
        self.assertIn(".card-task-opt-btn", hub_css)
        # Shared corner-box helper + low-priority style injection + no duplicate CI copy button
        self.assertIn("function _wrapCornerBox(targetNode, getTextFn, cfg)", shared_js)
        self.assertIn("host.insertBefore(st, host.firstChild)", shared_js)
        self.assertNotIn('id="hub-ci-copy-btn"', hub_html)
        # Dynamic shared_ui_* preservation for arbitrary added languages
        from tools import tool_runtime
        with tempfile.TemporaryDirectory() as td_lang:
            fake_i18n = Path(td_lang) / "i18n_packs.json"
            fake_i18n.write_text(json.dumps({"shared_ui_zh": {}, "shared_ui_ko": {"ok": "확인"}, "en_to_zh": {"Hi": "嗨"}}), encoding="utf-8")
            boot = json.loads(tool_runtime._build_lazy_i18n_bootstrap(fake_i18n))
            self.assertIn("shared_ui_ko", boot)
            sliced = json.loads(tool_runtime._slice_i18n_packs_for_lang(fake_i18n, "zh-Hant").decode("utf-8"))
            self.assertIn("shared_ui_ko", sliced)
            self.assertIn("en_to_zh", sliced)
        self.assertNotIn("resize: vertical;", [ln for ln in hub_css.splitlines() if ".hub-tr-tc-tb" in ln][0])

    def test_repo_readiness_and_quick_init(self):
        from tools import init_workflow as iw
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "sample-proj"
            root.mkdir()
            rd0 = iw.check_repo_readiness(str(root))
            self.assertTrue(rd0["exists"])
            self.assertEqual(rd0["done_count"], 0)
            self.assertEqual(rd0["total_count"], 5)
            self.assertEqual(rd0["missing_count"], 5)

            # Quick-init .gitignore (atomic write, idempotent without overwriting)
            r_gi = iw.quick_init_repo_item(str(root), "gitignore")
            self.assertTrue(r_gi["ok"])
            self.assertFalse(r_gi["already_exists"])
            self.assertTrue((root / ".gitignore").is_file())
            (root / ".gitignore").write_text("custom-keep\n", encoding="utf-8")
            r_gi2 = iw.quick_init_repo_item(str(root), "gitignore")
            self.assertTrue(r_gi2["already_exists"])
            self.assertEqual((root / ".gitignore").read_text(encoding="utf-8"), "custom-keep\n")

            # Quick-init .git
            r_git = iw.quick_init_repo_item(str(root), "git")
            self.assertTrue(r_git["ok"])
            self.assertTrue((root / ".git").exists())
            self.assertEqual(r_git["readiness"]["done_count"], 2)

            # Unsupported items (e.g., license must go to Repo Docs Studio)
            with self.assertRaises(ValueError):
                iw.quick_init_repo_item(str(root), "license")

            # Complete remaining 3 items -> 5/5 ready
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "LICENSE").write_text("MIT\n", encoding="utf-8")
            rd_full = iw.check_repo_readiness(str(root))
            self.assertEqual(rd_full["done_count"], 5)
            self.assertEqual(rd_full["missing_count"], 0)

            # Missing folder check
            rd_miss = iw.check_repo_readiness(str(Path(td) / "does-not-exist"))
            self.assertFalse(rd_miss["exists"])
            self.assertEqual(rd_miss["missing_count"], 5)
