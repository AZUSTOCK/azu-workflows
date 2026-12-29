"""Unit tests for tools/shared_lib.py, unified interfaces, and zero-dependency shared modules."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import unittest
from tools.tool_runtime import read_html_bundle as _read_html_bundle
from unittest import mock
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
for _p in (str(ROOT), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tools import atomic_io, azu_bridge_template, build_cache, json_utils, markdown_code, path_utils, shared_lib, tool_runtime  # noqa: E402


class TestPureSharedModules(unittest.TestCase):
    def test_atomic_io_and_decoupled_json_utils(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sub" / "data.json"
            self.assertTrue(json_utils.atomic_write_json(p, {"a": 1, "zh": "\u7e41\u9ad4"}))
            self.assertFalse(json_utils.atomic_write_json(p, {"a": 1, "zh": "\u7e41\u9ad4"}))
            self.assertEqual(json_utils.read_strict_json(p, dict), {"a": 1, "zh": "\u7e41\u9ad4"})
            self.assertTrue(json_utils.format_json_pretty({"x": 1}).endswith("\n"))
            with self.assertRaises(ValueError):
                json_utils.strict_json('{"n": NaN}')
            bp = Path(td) / "bin.dat"
            self.assertTrue(atomic_io.atomic_write_bytes(bp, b"\x00\x01\x02"))
            self.assertFalse(atomic_io.atomic_write_bytes(bp, b"\x00\x01\x02"))
        ju_src = (TOOLS / "json_utils.py").read_text(encoding="utf-8")
        self.assertNotIn("tool_runtime", ju_src)
        # Verify restored object_pairs_hook, encoding, and OSError -> ValueError contract
        pairs = json_utils.strict_json('{"b": 1, "a": 2}', object_pairs_hook=list)
        self.assertEqual(pairs, [("b", 1), ("a", 2)])
        with self.assertRaises(ValueError):
            json_utils.read_strict_json(Path("/nonexistent_azu_json_xyz.json"), encoding="utf-8")

    def test_build_cache_signature_lock_and_disk_hash_cache(self):
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            f1 = tp / "a.txt"
            f2 = tp / "b.txt"
            cache_file = tp / ".cache" / "hashes.json"
            memo = {}
            self.assertTrue(build_cache.atomic_write(f1, "hello", memo))
            self.assertTrue(build_cache.atomic_write(f2, b"bytes-ok"))
            memo[(os.path.abspath(f1), "k")] = 123
            memo[str(f1)] = 456
            build_cache.invalidate(f1, memo)
            self.assertEqual(memo, {})

            sig1 = build_cache.signature(f1, [f2], {"q": 90}, "v1")
            self.assertEqual(len(sig1), 16)
            with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}):
                h1 = build_cache.file_hash(f1, cache_path=cache_file)
                self.assertEqual(h1, build_cache.sha256_file(f1))
                build_cache.flush_hash_cache()
                self.assertTrue(cache_file.is_file())
            build_cache.configure_hash_cache(None)

            lock_p = tp / ".cache" / "run.lock"
            with build_cache.file_lock(lock_p, label="Test"):
                self.assertTrue(lock_p.is_file())
            self.assertFalse(lock_p.is_file())

    def test_markdown_code_and_path_utils(self):
        sample = "before `code_here` after\n```py\nx = 1\n```\nend <!-- comment -->"
        masked = markdown_code.mask_markdown_code(sample)
        self.assertEqual(len(masked), len(sample))
        self.assertNotIn("code_here", masked)
        self.assertNotIn("x = 1", masked)
        stripped = markdown_code.strip_markdown_code(sample)
        self.assertNotIn("comment", stripped)
        self.assertNotIn("code_here", stripped)

        self.assertTrue(path_utils.is_ori_stem("photo_ori"))
        self.assertTrue(path_utils.is_ori_stem("photo_ori-v2"))
        self.assertFalse(path_utils.is_ori_stem("original"))
        self.assertEqual(path_utils.parse_folder_meta("01_demo"), (1, "demo"))
        self.assertEqual(path_utils.parse_folder_id("-2_pin"), "pin")
        terms = path_utils.folder_lookup_terms("[01_demo] Sample")
        self.assertTrue({"01_demo", "1", "demo"}.issubset(terms))

    def test_azu_bridge_unified_contract_caching_and_sparse_checkout(self):
        # Canonical + backward-compatible aliases must point to identical callables
        self.assertIs(azu_bridge_template.load_azu_workflows_tool, azu_bridge_template.load_azu_tool)
        self.assertIs(azu_bridge_template.run_azu_workflows_tool, azu_bridge_template.run_azu_tool)

        azu_bridge_template.clear_bridge_cache()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fake_home = tmp / "home"
            fake_home.mkdir()
            (fake_home / ".azu_workflows_path").write_text(str(ROOT) + "\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"AZU_WORKFLOWS_DIR": ""}):
                with mock.patch.object(Path, "home", return_value=fake_home):
                    found1 = azu_bridge_template.find_azu_workflows_root(tmp / "proj")
                    self.assertEqual(found1, ROOT.resolve())
                    # Cached lookup must avoid re-reading ~/.azu_workflows_path
                    with mock.patch.object(azu_bridge_template, "_read_home_workflows_marker", side_effect=AssertionError("should be cached")):
                        self.assertEqual(azu_bridge_template.find_azu_workflows_root(tmp / "proj"), ROOT.resolve())
                    mod = azu_bridge_template.load_azu_workflows_tool(tmp / "proj", "markdown_code")
                    self.assertIsNotNone(mod)
                    self.assertTrue(hasattr(mod, "mask_markdown_code"))

            # Sparse-checkout tree containing ONLY tools/tool_runtime.py (no scripts/) must be detected
            sparse = tmp / "sparse_wf"
            (sparse / "tools").mkdir(parents=True)
            (sparse / "tools" / "tool_runtime.py").write_text("# stub\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"AZU_WORKFLOWS_DIR": str(sparse)}):
                self.assertEqual(azu_bridge_template.find_azu_workflows_root(tmp / "proj"), sparse.resolve())
        azu_bridge_template.clear_bridge_cache()
        self.assertFalse(azu_bridge_template._ENGINE_PROBED)


class TestSharedLibEngine(unittest.TestCase):
    def test_fallback_version_and_new_diff_status(self):
        # Even without .git, logs/U0.0/U0.0.1/update.md yields non-0.0.0 version
        ver = shared_lib.get_latest_library_version(ROOT)
        self.assertNotEqual(ver, "0.0.0")
        with tempfile.TemporaryDirectory() as td:
            rep = shared_lib._fallback_diff_file_map(Path(td), {"hello.txt": "hi\n"})
            self.assertEqual(rep["files"][0]["status"], "new")

    def test_catalog_and_download_formats(self):
        cat = shared_lib.list_catalog(ROOT, include_symbols=True)
        self.assertTrue(cat["ok"])
        ids = {it["id"] for it in cat["items"]}
        for required in ("atomic_io", "json_utils", "build_cache", "markdown_code", "path_utils", "azu_bridge", "markdown_ui"):
            self.assertIn(required, ids)

        raw, ctype, fname = shared_lib.build_download_payload(["markdown_code"], fmt="file", include_deps=False, wf_root=ROOT)
        self.assertEqual(fname, "markdown_code.py")
        self.assertIn("python", ctype)
        self.assertIn(b"mask_markdown_code", raw)

        zbytes, zctype, zname = shared_lib.build_download_payload(["json_utils"], fmt="zip", include_deps=True, wf_root=ROOT)
        self.assertEqual(zctype, "application/zip")
        self.assertTrue(zname.endswith(".zip"))
        with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
            names = set(zf.namelist())
            self.assertTrue({"json_utils.py", "atomic_io.py", "manifest.json", "README_USAGE.md"}.issubset(names))
            m = json.loads(zf.read("manifest.json").decode("utf-8"))
            self.assertEqual(m["schema"], 2)
            self.assertIn("preserve_bridge", m)

        bbytes, _bct, bname = shared_lib.build_download_payload(["markdown_code"], fmt="bridge", wf_root=ROOT)
        self.assertEqual(bname, "azu_bridge.py")
        self.assertIn(b"load_azu_module", bbytes)
        self.assertIn(b"load_azu_workflows_tool", bbytes)

    def test_preserve_bridge_does_not_leak_template_hash_or_false_outdated(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "custom_bridge_repo"
            (proj / "tools" / "common").mkdir(parents=True)
            custom_src = "# custom hand-maintained bridge\n"
            (proj / "tools/common/version_bridge.py").write_text(custom_src, encoding="utf-8")

            res = shared_lib.apply_project_sync(
                proj,
                mode="hybrid",
                modules=["json_utils"],
                vendor_dir="tools/common",
                bridge_path="tools/common/version_bridge.py",
                preserve_bridge=True,
                wf_root=ROOT,
            )
            self.assertTrue(res["ok"])
            self.assertEqual((proj / "tools/common/version_bridge.py").read_text(encoding="utf-8"), custom_src)
            m = json.loads((proj / "tools/.azu_lib_manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(m["preserve_bridge"])
            self.assertNotIn("version_bridge.py", m["files"])

            ins = shared_lib.inspect_project(proj, wf_root=ROOT)
            self.assertFalse(ins["outdated"], ins)
            self.assertEqual(ins["changed_count"], 0)
            self.assertEqual(ins["locally_modified"], [])

    def test_attach_path_map_local_mod_and_backup_restore(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo_site"
            proj.mkdir()
            pmap = {"markdown.js": "tools/common/assets/markdown.js"}
            prev = shared_lib.preview_project_apply(
                proj,
                mode="hybrid",
                modules=["json_utils", "markdown_ui"],
                vendor_dir="tools/common",
                bridge_path="tools/common/azu_bridge.py",
                path_map=pmap,
                wf_root=ROOT,
            )
            self.assertTrue(prev["has_changes"])
            self.assertIn("tools/common/assets/markdown.js", prev["changed_files"])
            self.assertIn("tools/common/azu_bridge.py", prev["changed_files"])
            self.assertIn("tools/.azu_lib_manifest.json", prev["changed_files"])

            res = shared_lib.apply_project_sync(
                proj,
                mode="hybrid",
                modules=["json_utils", "markdown_ui"],
                vendor_dir="tools/common",
                bridge_path="tools/common/azu_bridge.py",
                path_map=pmap,
                wf_root=ROOT,
            )
            self.assertTrue(res["ok"])
            self.assertFalse(shared_lib.inspect_project(proj, wf_root=ROOT)["outdated"])

            ju_p = proj / "tools/common/json_utils.py"
            ju_p.write_text(ju_p.read_text(encoding="utf-8") + "\n# local tweak\n", encoding="utf-8")
            ins_dirty = shared_lib.inspect_project(proj, wf_root=ROOT)
            self.assertTrue(ins_dirty["outdated"])
            self.assertIn("tools/common/json_utils.py", ins_dirty["locally_modified"])

            upd = shared_lib.apply_project_sync(proj, wf_root=ROOT)
            self.assertTrue(upd["backup_dir"])
            bid = Path(upd["backup_dir"]).name
            rest = shared_lib.restore_backup(proj, bid)
            self.assertIn("tools/common/json_utils.py", rest["restored"])
            self.assertIn("# local tweak", ju_p.read_text(encoding="utf-8"))

    def test_batch_sync_skips_bridge_repos_and_preserves_packs(self):
        with tempfile.TemporaryDirectory() as td:
            root_tmp = Path(td)
            bridge_repo = root_tmp / "bridge_only"
            (bridge_repo / "tools" / "common").mkdir(parents=True)
            (bridge_repo / "tools/common/version_bridge.py").write_text("# custom bridge\n", encoding="utf-8")

            vendor_repo = root_tmp / "vendor_proj"
            vendor_repo.mkdir()
            shared_lib.apply_project_sync(
                vendor_repo,
                mode="vendor",
                modules=["json_utils", "markdown_code"],
                vendor_dir="tools/_azu_base",
                wf_root=ROOT,
            )
            (vendor_repo / "tools/_azu_base/markdown_code.py").write_text("# stale\n", encoding="utf-8")

            repos = [
                {"repo_name": "bridge_only", "target_dir": str(bridge_repo)},
                {"repo_name": "vendor_proj", "target_dir": str(vendor_repo)},
            ]
            chk = shared_lib.check_all_projects(repos, wf_root=ROOT)
            self.assertEqual(chk["outdated_count"], 1)
            by_name = {r["repo_name"]: r for r in chk["repos"]}
            self.assertEqual(by_name["bridge_only"]["mode"], "bridge")
            self.assertFalse(by_name["bridge_only"]["outdated"])

            prev_all = shared_lib.preview_sync_all_projects(repos, wf_root=ROOT)
            self.assertIn("bridge_only", prev_all["skipped_bridge"])
            self.assertEqual(prev_all["target_count"], 1)

            sync_all = shared_lib.sync_all_projects(repos, wf_root=ROOT)
            self.assertEqual(sync_all["updated_count"], 1)
            self.assertFalse((bridge_repo / "tools" / "_azu_base").exists())
            self.assertIn("mask_markdown_code", (vendor_repo / "tools/_azu_base/markdown_code.py").read_text(encoding="utf-8"))

    def test_shared_lib_html_conventions_and_ui_contracts(self):
        html = _read_html_bundle(TOOLS / "shared_lib.html")
        self.assertNotRegex(html, re.compile(r"<svg\b", re.IGNORECASE))
        self.assertIsNone(re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]").search(html))
        allowed = {
            "arrowLeft", "book", "check", "chevronRight", "copy", "doc", "download",
            "externalLink", "folder", "globe", "info", "palette", "plus", "refresh",
            "save", "sparkle", "sun", "tag", "trash", "undo", "warn", "x",
        }
        used = set(re.findall(r'data-svg="([^"]+)"', html))
        self.assertEqual(used - allowed, set())
        # Regression guards for shared_ui.js & diff_ui.js call contracts
        self.assertNotIn("await window.AzuDiffUI.openDiffModal", html)
        self.assertIn("onConfirm:", html)
        self.assertIn("azuPopulateRepoSelect($('repoSelect'), $('targetDir'), inspectProject)", html)
        self.assertIn("azuBindBrowseFolder($('btnBrowseDir'), $('targetDir'), inspectProject)", html)
        self.assertNotIn("btnPreviewAll", html)
        self.assertIn("azu:langchange", html)
        hub_html = _read_html_bundle((TOOLS / "hub.html"))
        self.assertIn("st.has_shared_lib === true", hub_html)

        # 0-CJK check across all pure code/config files in azu-workflows
        cjk_re = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")
        for rel in (
            "tools/atomic_io.py",
            "tools/json_utils.py",
            "tools/build_cache.py",
            "tools/markdown_code.py",
            "tools/path_utils.py",
            "tools/azu_bridge_template.py",
            "tools/shared_lib.py",
            "tools/shared_lib.html",
            "tools/shared_ui.js",
            "tools/markdown.js",
            "tools/tool_runtime.py",
            "tools/tool_scaffolder.py",
            "tools/project_hub.py",
            "tools/init_workflow.py",
            "tools/embed_studio.py",
            "tools/i18n_studio.py",
            "tools/hub_config.json",
        ):
            fp = ROOT / rel
            if fp.is_file():
                m = cjk_re.search(fp.read_text(encoding="utf-8"))
                self.assertIsNone(m, f"Unexpected CJK in {rel}: {m.group(0) if m else ''}")

        # Verify trilingual [zh-Hant, en, ja] coverage in i18n_packs.json
        packs = json.loads((TOOLS / "i18n_packs.json").read_text(encoding="utf-8"))
        rows = packs.get("shared_lib_messages") or []
        self.assertGreater(len(rows), 80)
        en_keys = set()
        for row in rows:
            self.assertEqual(len(row), 3, f"Expected [zh, en, ja]: {row}")
            self.assertTrue(all(isinstance(x, str) and x.strip() for x in row), f"Empty locale cell: {row}")
            self.assertEqual(row[1], row[1].strip(), f"Trailing whitespace in i18n key: {row[1]!r}")
            en_keys.add(row[1])
        # Every catalog summary & category label must exist in shared_lib_messages
        for entry in shared_lib.SHARED_CATALOG:
            self.assertIn(entry["summary"], en_keys, f"Missing summary i18n: {entry['id']}")
        for cat in shared_lib.CATEGORIES:
            self.assertIn(cat["label"], en_keys, f"Missing category i18n: {cat['id']}")
        # Every t('...') key in shared_lib.html script must exist in shared_lib_messages
        script_part = "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script>", html, re.S))
        for lit in re.findall(r"\bt\('([^'\\]+)'", script_part):
            self.assertIn(lit, en_keys, f"Missing t() i18n key: {lit!r}")
        # Template ordering: specific templates must precede generic '{0} file(s)'
        en_list = [r[1] for r in rows]
        self.assertLess(
            en_list.index("Updated {0} file(s), removed {1} legacy file(s)"),
            en_list.index("{0} file(s)"),
        )
        self.assertLess(
            en_list.index("{0} file(s) to update ({1} -> {2}, {3} locally modified)"),
            en_list.index("{0} file(s) to update ({1} -> {2})"),
        )
        # wizard_messages must contain zh-TW & ja tables
        wm = packs.get("wizard_messages") or {}
        self.assertIn("zh-TW", wm)
        self.assertIn("ja", wm)
        self.assertEqual(len(wm["zh-TW"]), 19)
        self.assertEqual(len(wm["ja"]), 19)

    def test_standalone_and_project_hub_http_routes(self):
        from http.server import ThreadingHTTPServer
        from tools import project_hub

        handler_cls = tool_runtime.make_tool_handler(
            TOOLS / "shared_lib.html",
            root_dir=ROOT,
            title="Shared Library Test",
            include_base_css=True,
            on_get=lambda p, qs: shared_lib.resolve_shared_lib_get(p, qs, wf_root=ROOT),
            on_post=lambda p, d: shared_lib.handle_shared_lib_post(p, d, wf_root=ROOT),
        )
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/lib/default-root") as r:
                dr = json.loads(r.read().decode("utf-8"))
                self.assertTrue(dr["ok"])
                self.assertFalse(dr["locked"])
            with urlopen(f"http://127.0.0.1:{port}/api/lib/catalog") as r:
                self.assertTrue(json.loads(r.read().decode("utf-8"))["ok"])
            with urlopen(f"http://127.0.0.1:{port}/api/lib/download?ids=atomic_io&format=file") as r:
                self.assertIn(b"atomic_write_bytes", r.read())
        finally:
            srv.shutdown()
            srv.server_close()

        # Verify project_hub mounts /shared-library and /api/lib/default-root (locked to proj)
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td).resolve()
            ph_srv = ThreadingHTTPServer(("127.0.0.1", 0), project_hub.create_project_hub_handler(proj))
            ph_port = ph_srv.server_address[1]
            threading.Thread(target=ph_srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                with urlopen(f"http://127.0.0.1:{ph_port}/api/hub/status") as r:
                    st = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(st["has_shared_lib"])
                    self.assertIn("azu_shared_library", {t["id"] for t in st["tools"]})
                with urlopen(f"http://127.0.0.1:{ph_port}/shared-library") as r:
                    self.assertEqual(r.status, 200)
                with urlopen(f"http://127.0.0.1:{ph_port}/api/lib/default-root") as r:
                    dr = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(dr["locked"])
                    self.assertEqual(Path(dr["target_dir"]).resolve(), proj)
                req = Request(
                    f"http://127.0.0.1:{ph_port}/api/lib/project/inspect",
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req) as r:
                    ins = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(Path(ins["target_dir"]).resolve(), proj)
            finally:
                ph_srv.shutdown()
                ph_srv.server_close()


    def test_orphan_detection_backup_removal_and_dynamic_i18n_patterns(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "orphan_repo"
            proj.mkdir()
            shared_lib.apply_project_sync(
                proj,
                mode="vendor",
                modules=["json_utils", "markdown_code"],
                vendor_dir="tools/_azu_base",
                wf_root=ROOT,
            )
            mc_path = proj / "tools/_azu_base/markdown_code.py"
            self.assertTrue(mc_path.is_file())

            # Deselect markdown_code without remove_orphans: reported but preserved on disk
            prev_keep = shared_lib.preview_project_apply(
                proj,
                mode="vendor",
                modules=["json_utils"],
                vendor_dir="tools/_azu_base",
                remove_orphans=False,
                wf_root=ROOT,
            )
            self.assertIn("tools/_azu_base/markdown_code.py", prev_keep["orphaned_files"])
            self.assertNotIn("deleted", {f["status"] for f in prev_keep["files"]})

            # With remove_orphans=True: shown as deleted, backed up before unlink, restorable
            prev_rm = shared_lib.preview_project_apply(
                proj,
                mode="vendor",
                modules=["json_utils"],
                vendor_dir="tools/_azu_base",
                remove_orphans=True,
                wf_root=ROOT,
            )
            self.assertIn("deleted", {f["status"] for f in prev_rm["files"] if f["rel_path"] == "tools/_azu_base/markdown_code.py"})
            res_rm = shared_lib.apply_project_sync(
                proj,
                mode="vendor",
                modules=["json_utils"],
                vendor_dir="tools/_azu_base",
                remove_orphans=True,
                wf_root=ROOT,
            )
            self.assertIn("tools/_azu_base/markdown_code.py", res_rm["removed"])
            self.assertFalse(mc_path.is_file())
            self.assertTrue(res_rm["backup_dir"])

            # Restore backup brings back the removed orphan file
            bid = Path(res_rm["backup_dir"]).name
            rest = shared_lib.restore_backup(proj, bid)
            self.assertIn("tools/_azu_base/markdown_code.py", rest["restored"])
            self.assertTrue(mc_path.is_file())

        # Verify en_to_zh & en_to_ja cover every tool name/desc in hub_config.json
        ip = json.loads((TOOLS / "i18n_packs.json").read_text(encoding="utf-8"))
        e2z = ip.get("en_to_zh") or {}
        e2j = ip.get("en_to_ja") or {}
        hc = json.loads((TOOLS / "hub_config.json").read_text(encoding="utf-8"))
        for entry in hc.get("tools") or []:
            if entry["name"] != "Discord Embed Studio":
                self.assertIn(entry["name"], e2z, entry["id"])
                self.assertIn(entry["name"], e2j, entry["id"])
            self.assertIn(entry["desc"], e2z, entry["id"])
            self.assertIn(entry["desc"], e2j, entry["id"])

    def test_check_remote_release_update_signature(self):
        from unittest import mock
        fake_res = {"ok": True, "current": "U0.0.4", "latest": "U0.0.4", "update_available": False}
        with mock.patch.object(shared_lib._hub_server, "check_github_latest_release", return_value=fake_res) as mocked:
            out = shared_lib.check_remote_release_update(ROOT, force=True)
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(out.get("latest"), "U0.0.4")
        mocked.assert_called_once()


    def test_azuworkflows_dir_resolution_across_hub_shared_lib_and_versions(self):
        from tools import hub_server, tool_runtime
        from scripts.version_log_studio import version_engine
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp).resolve()
            azu = proj / ".azuworkflows"
            azu.mkdir()
            (azu / "hub_config.json").write_text('{"brand": "AZU TEST", "tools": []}\n', encoding="utf-8")
            (azu / ".azu_versions.json").write_text('{"project": "test", "items": []}\n', encoding="utf-8")
            (azu / ".azu_lib_manifest.json").write_text('{"schema": 2, "mode": "bridge", "packs": ["core"], "files": {}}\n', encoding="utf-8")

            self.assertEqual(hub_server.resolve_target_hub_config(proj), azu / "hub_config.json")
            self.assertEqual(hub_server.resolve_target_hub_config(proj, for_write=True), azu / "hub_config.json")
            self.assertEqual(tool_runtime.resolve_azu_write_path(proj, ".azu_python"), azu / ".azu_python")

            manifest, m_rel = shared_lib.read_project_manifest(proj)
            self.assertEqual(m_rel, ".azuworkflows/.azu_lib_manifest.json")
            self.assertEqual(manifest["mode"], "bridge")

            eng = version_engine.VersionLogEngine(proj)
            self.assertEqual(eng.legacy_config_paths[0], azu / ".azu_versions.json")
            self.assertEqual(eng.load_config().get("project"), "test")

    def test_start_hub_subproc_tool_supports_script_path(self):
        from tools import hub_server
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            azu = proj / ".azuworkflows"
            azu.mkdir()
            dummy_script = azu / "dummy_srv.py"
            dummy_script.write_text(
                "import argparse\n"
                "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
                "ap = argparse.ArgumentParser()\n"
                "ap.add_argument('--port', type=int, default=0)\n"
                "ap.add_argument('--no-open', action='store_true')\n"
                "args = ap.parse_args()\n"
                "class H(BaseHTTPRequestHandler):\n"
                "    def do_GET(self):\n"
                "        self.send_response(200); self.end_headers(); self.wfile.write(b'ok')\n"
                "    def log_message(self, *a): pass\n"
                "class S(HTTPServer):\n"
                "    def server_bind(self):\n"
                "        super(HTTPServer, self).server_bind()\n"
                "        self.server_name = '127.0.0.1'\n"
                "        self.server_port = self.server_address[1]\n"
                "S(('127.0.0.1', args.port), H).serve_forever()\n",
                encoding="utf-8",
            )
            (azu / "hub_config.json").write_text(
                json.dumps({
                    "brand": "AZU TEST",
                    "tools": [{
                        "id": "dummy_preview",
                        "name": "Dummy Preview",
                        "mode": "subprocess",
                        "script": ".azuworkflows/dummy_srv.py",
                        "port": 0,
                        "paths": [".azuworkflows/dummy_srv.py"],
                    }],
                }),
                encoding="utf-8",
            )
            try:
                res = hub_server.start_hub_subproc_tool("dummy_preview", root_dir=proj)
                self.assertTrue(res.get("ok"), res)
                self.assertTrue(str(res.get("url", "")).startswith("http://127.0.0.1:"))
            finally:
                hub_server.stop_all_hub_subprocs()


if __name__ == "__main__":
    unittest.main()
