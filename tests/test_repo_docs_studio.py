#!/usr/bin/env python3
"""Unit tests for Repo Docs Studio (README & LICENSE generator)."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

from tools import repo_docs_studio as rds


class TestRepoDocsStudio(unittest.TestCase):
    def test_builtin_licenses_and_render_placeholders(self) -> None:
        items = rds.load_builtin_licenses()
        keys = {x["key"] for x in items}
        self.assertIn("mit", keys)
        self.assertIn("apache-2.0", keys)
        self.assertIn("gpl-3.0", keys)

        mit = rds.get_license_detail("mit", allow_remote=False)
        rendered = rds.render_license_text(mit["body"], year="2025-2026", fullname="AZUSTOCK")
        self.assertIn("Copyright (c) 2025-2026 AZUSTOCK", rendered)
        self.assertNotIn("[year]", rendered)
        self.assertNotIn("[fullname]", rendered)

    def test_detect_and_readiness_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo-pkg"\ndescription = "Demo tool"\n',
                encoding="utf-8",
            )
            st, msg, details = rds.check_repo_docs_readiness(root)
            self.assertEqual(st, "warn")
            self.assertIn("Missing README.md", details)
            self.assertIn("Missing LICENSE", details)

            ctx = rds.detect_repo_docs_context(root)
            self.assertEqual(ctx["project_name"], "demo-pkg")
            self.assertEqual(ctx["stack"], "python")
            self.assertFalse(ctx["existing_license"]["exists"])

    def test_readme_generation_partial_marker_merge_and_backup_write(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "src").mkdir()
            (root / "src" / "main.py").write_text("print('hi')\n", encoding="utf-8")

            payload = {
                "targets": ["readme", "license"],
                "project_name": "demo-app",
                "repo_slug": "AZUSTOCK/demo-app",
                "description": "Fast local helper.",
                "badges": ["license", "release"],
                "sections": ["header", "badges", "features", "tree", "license"],
                "license_key": "mit",
                "license_spdx": "MIT",
                "year": "2026",
                "author": "AZUSTOCK",
                "bilingual": True,
                "allow_remote": False,
            }
            w1 = rds.write_docs(root, payload)
            self.assertTrue(w1["ok"])
            self.assertIn("README.md", w1["written"])
            self.assertIn("README.zh-Hant.md", w1["written"])
            self.assertIn("LICENSE", w1["written"])
            self.assertEqual(w1["backed_up"], [])

            # Readiness should now pass
            st, _msg, details = rds.check_repo_docs_readiness(root)
            self.assertEqual(st, "pass")
            self.assertEqual(details, [])

            # Handwritten prose outside markers must survive partial_update
            rm_path = root / "README.md"
            orig = rm_path.read_text(encoding="utf-8")
            custom_text = orig + "\n## Custom Notes\n\nHandwritten paragraph.\n"
            rm_path.write_text(custom_text, encoding="utf-8")

            payload2 = dict(payload, targets=["readme"], partial_update=True, badges=["license", "release", "pypi"])
            w2 = rds.write_docs(root, payload2)
            self.assertIn("README.md", w2["written"])
            self.assertIn("README.md", w2["backed_up"])
            updated = rm_path.read_text(encoding="utf-8")
            self.assertIn("Handwritten paragraph.", updated)
            self.assertIn("img.shields.io/pypi/v/demo-app", updated)

    def test_html_exists_and_uses_base_ui_without_inline_svg(self) -> None:
        html = rds.REPO_DOCS_HTML.read_text(encoding="utf-8")
        self.assertIn('name="azu-base-ui"', html)
        self.assertNotIn("<svg", html.lower())
        self.assertIn("/assets/repo_docs_studio/repo_docs_studio.js", html)


    def test_existing_license_holder_fallback_and_outdated_year_warning(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "LICENSE").write_text(
                "MIT License\n\nCopyright (c) 2023 AZUSTOCK Studio\n\nPermission is hereby granted, free of charge\n",
                encoding="utf-8",
            )
            ctx = rds.detect_repo_docs_context(root)
            self.assertEqual(ctx["existing_license"]["spdx_id"], "MIT")
            self.assertEqual(ctx["existing_license"]["holder"], "AZUSTOCK Studio")
            self.assertTrue(ctx["existing_license"]["year_outdated"])
            self.assertTrue(ctx["existing_license"]["suggested_year"].startswith("2023-"))
            # Without .git remote, author should fall back to git config or existing LICENSE holder
            self.assertTrue(ctx["author"] and ctx["author"] != "Author")

            st, _msg, details = rds.check_repo_docs_readiness(root)
            self.assertEqual(st, "warn")
            self.assertTrue(any("2023" in d and "LICENSE year" in d for d in details))

    def test_handle_repo_docs_post_endpoints(self) -> None:
        class _DummyHandler:
            def __init__(self) -> None:
                self.status = 0
                self.wfile = io.BytesIO()
                self.headers_sent = []

            def send_response(self, status: int) -> None:
                self.status = status
                self.wfile = io.BytesIO()

            def send_header(self, k: str, v: str) -> None:
                self.headers_sent.append((k, v))

            def end_headers(self) -> None:
                pass

            @property
            def payload(self) -> dict:
                return json.loads(self.wfile.getvalue().decode("utf-8"))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            h = _DummyHandler()
            self.assertTrue(rds.handle_repo_docs_post(h, "/api/docs/licenses", {"include_remote": False}, default_root=root))
            self.assertEqual(h.status, 200)
            self.assertTrue(h.payload["ok"])
            self.assertTrue(any(x["key"] == "mit" for x in h.payload["licenses"]))

            self.assertTrue(rds.handle_repo_docs_post(h, "/api/docs/detect", {"target_dir": str(root)}, default_root=root))
            self.assertEqual(h.status, 200)
            self.assertTrue(h.payload["ok"])

            self.assertTrue(
                rds.handle_repo_docs_post(
                    h,
                    "/api/docs/preview",
                    {"target_dir": str(root), "targets": ["readme", "license"], "license_key": "mit", "allow_remote": False},
                    default_root=root,
                )
            )
            self.assertEqual(h.status, 200)
            self.assertIn("README.md", h.payload["files"])
            self.assertIn("LICENSE", h.payload["files"])

            self.assertTrue(rds.handle_repo_docs_post(h, "/api/docs/licenses", {"key": "nonexistent-xyz", "allow_remote": False}, default_root=root))
            self.assertEqual(h.status, 400)
            self.assertFalse(h.payload["ok"])
            self.assertFalse(rds.handle_repo_docs_post(h, "/api/other/route", {}, default_root=root))

    def test_guides_project_hub_launcher_and_diff_ui_integration(self) -> None:
        from tools import launcher_builder, project_hub, tool_runtime

        en_guide = tool_runtime.resolve_tool_guide_path(rds.REPO_DOCS_HTML.parent.parent, "repo-docs-studio")
        self.assertIsNotNone(en_guide)
        self.assertEqual(en_guide.name, "repo_docs_studio.md")
        self.assertTrue(en_guide.is_file())
        zh_guide = tool_runtime.resolve_localized_guide(en_guide, "zh-Hant")
        self.assertIsNotNone(zh_guide)
        self.assertEqual(zh_guide.name, "repo_docs_studio.zh-Hant.md")
        self.assertTrue(zh_guide.is_file())

        self.assertIn("/repo-docs-studio", project_hub._PROJECT_HUB_STATIC_PAGES)
        self.assertTrue(any(t.get("id") == "azu_repo_docs" for t in project_hub._BUILTIN_UTILITY_TOOLS))

        with tempfile.TemporaryDirectory() as td:
            parsed = launcher_builder.parse_azu_protocol_url(f"azu://repo-docs-studio?repo={td}")
            self.assertTrue(parsed["ok"])
            self.assertEqual(parsed["tool_id"], "repo-docs-studio")
            self.assertIn("--root", parsed["cmd"])

        injected = tool_runtime.inject_shared_ui(
            rds.REPO_DOCS_HTML.read_bytes(),
            include_base_css=True,
        ).decode("utf-8", errors="replace")
        self.assertIn("AzuDiffUI", injected)

    def test_standalone_http_handler_routes_and_guide(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from tools import tool_runtime

        def _on_get(handler, req_path: str, _qs: dict) -> bool:
            if req_path == "/api/docs/default-root":
                tool_runtime.send_json(handler, {"ok": True, "root": str(rds.ROOT_DIR), "locked": False})
                return True
            return False

        def _on_post(handler, req_path: str, data: dict) -> bool:
            return rds.handle_repo_docs_post(handler, req_path, data, default_root=rds.ROOT_DIR)

        handler_cls = tool_runtime.make_tool_handler(
            rds.REPO_DOCS_HTML,
            root_dir=rds.ROOT_DIR,
            title="AZUSTOCK Repo Docs Studio",
            include_base_css=True,
            on_get_direct=_on_get,
            on_post_direct=_on_post,
            guide_path=rds.TOOLS_DIR / "guides" / "repo_docs_studio.md",
            extra_html_paths=("/repo-docs-studio",),
        )
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{port}"
            with urllib.request.urlopen(f"{base}/") as r:
                body = r.read().decode("utf-8")
                self.assertEqual(r.status, 200)
                self.assertIn("openGuideBtn", body)
                self.assertIn("/assets/shared/diff_ui.js", body)
            with urllib.request.urlopen(f"{base}/assets/shared/diff_ui.js") as r:
                self.assertEqual(r.status, 200)
                self.assertIn("AzuDiffUI", r.read().decode("utf-8"))
            with urllib.request.urlopen(f"{base}/api/guide?lang=zh-Hant") as r:
                gd = json.loads(r.read().decode("utf-8"))
                self.assertTrue(gd.get("ok"))
                self.assertIn("repo_docs_studio.zh-Hant.md", gd.get("path", ""))
            with urllib.request.urlopen(f"{base}/api/docs/default-root") as r:
                dr = json.loads(r.read().decode("utf-8"))
                self.assertTrue(dr.get("ok"))
            for ep, payload in [
                ("/api/docs/licenses", {}),
                ("/api/docs/detect", {"target_dir": str(rds.ROOT_DIR)}),
                ("/api/docs/preview", {"target_dir": str(rds.ROOT_DIR), "mode": "readme"}),
                ("/api/docs/tree", {"target_dir": str(rds.ROOT_DIR), "max_depth": 2}),
            ]:
                req = urllib.request.Request(
                    f"{base}{ep}",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Origin": base},
                    method="POST",
                )
                with urllib.request.urlopen(req) as r:
                    res = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(res.get("ok"), f"{ep} failed: {res}")
        finally:
            srv.shutdown()
            srv.server_close()


    def test_extra_preset_and_custom_blocks(self):
        cfg = {
            "project_name": "demo-app",
            "repo_slug": "AZUSTOCK/demo-app",
            "stack": "python",
            "has_contributing": True,
            "sections": ["header", "usage", "config", "contributing", "changelog", "roadmap", "faq", "custom_1"],
            "roadmap_text": "Support plugins\nAdd dark mode",
            "custom_blocks": {
                "custom_1": {
                    "title": "Architecture",
                    "title_zh": "架構設計",
                    "body": "Core -> Plugins -> UI",
                }
            },
        }
        en_md = rds.build_readme_markdown(cfg, lang="en")
        zh_md = rds.build_readme_markdown(cfg, lang="zh-Hant")
        for heading in ("## Usage & Examples", "## Configuration", "## Contributing", "## Changelog", "## Roadmap", "## FAQ", "## Architecture"):
            self.assertIn(heading, en_md)
        self.assertIn("- [ ] Support plugins", en_md)
        self.assertIn("<!-- azu:custom_1:start -->", en_md)
        self.assertIn("Core -> Plugins -> UI", en_md)
        self.assertIn("## 架構設計", zh_md)
        self.assertIn("CONTRIBUTING.md", en_md)

        # Partial marker update preserves manual prose while updating custom_1
        existing = "Manual intro\n\n<!-- azu:custom_1:start -->\nOld\n<!-- azu:custom_1:end -->\n\nManual footer"
        merged, replaced = rds.merge_readme_markers(existing, en_md)
        self.assertIn("custom_1", replaced)
        self.assertIn("Core -> Plugins -> UI", merged)
        self.assertIn("Manual intro", merged)
        self.assertIn("Manual footer", merged)



    def test_extensible_multi_language_readme_and_detect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "README.ja.md").write_text("# Demo JP\n", encoding="utf-8")
            det = rds.detect_repo_docs_context(root)
            self.assertIn("ja", det["existing_readme"]["detected_langs"])

            prev = rds.preview_docs(root, {
                "targets": ["readme"],
                "project_name": "demo",
                "languages": ["en", "zh-Hant", "ja", "fr"],
            })
            files = prev["files"]
            self.assertEqual(set(files.keys()), {"README.md", "README.zh-Hant.md", "README.ja.md", "README.fr.md"})
            self.assertIn("[日本語](README.ja.md)", files["README.md"]["content"])
            self.assertIn("[fr](README.fr.md)", files["README.md"]["content"])
            self.assertIn("## 主な機能", files["README.ja.md"]["content"])
            self.assertTrue(files["README.ja.md"]["diff_text"])

            res = rds.write_docs(root, {
                "targets": ["readme"],
                "project_name": "demo",
                "languages": ["en", "zh-Hant", "ja", "fr"],
            })
            self.assertEqual(set(res["written"]), {"README.md", "README.zh-Hant.md", "README.ja.md", "README.fr.md"})
            self.assertEqual(set(res["backed_up"]), {"README.md", "README.ja.md"})
            self.assertTrue((root / "README.ja.md").is_file())
            self.assertTrue((root / "README.fr.md").is_file())
            self.assertFalse(rds._is_allowed_doc_filename("../README.ja.md"))
            self.assertFalse(rds._is_allowed_doc_filename("README..md"))



    def test_per_language_content_unified_markers_and_reverse_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = {
                "targets": ["readme"],
                "project_name": "demo-app",
                "repo_slug": "AZUSTOCK/demo-app",
                "languages": ["en", "zh-Hant", "ja"],
                "sections": ["header", "features", "install", "dev", "faq", "custom_1"],
                "description": "English intro.",
                "features": "Fast core\nZero deps",
                "install_cmd": "pip install demo-app",
                "dev_cmd": "pytest",
                "faq_text": "**Q: Help?**\n\nOpen an issue.",
                "custom_blocks": {"custom_1": {"title": "Architecture", "body": "Layered design"}},
                "lang_content": {
                    "zh-Hant": {
                        "description": "繁體中文簡介。",
                        "features": "極速核心\n零相依",
                        "faq_text": "**Q: 如何回報？**\n\n請開 Issue。",
                        "custom_blocks": {"custom_1": {"title": "系統架構", "body": "分層架構設計"}},
                    },
                    "ja": {
                        "description": "日本語の概要です。",
                        "features": "高速コア\n依存なし",
                        "custom_blocks": {"custom_1": {"title": "アーキテクチャ", "body": "レイヤー設計"}},
                    },
                },
            }
            w = rds.write_docs(root, cfg)
            self.assertEqual(set(w["written"]), {"README.md", "README.zh-Hant.md", "README.ja.md"})

            en_txt = (root / "README.md").read_text(encoding="utf-8")
            zh_txt = (root / "README.zh-Hant.md").read_text(encoding="utf-8")
            ja_txt = (root / "README.ja.md").read_text(encoding="utf-8")
            for marker in ("description", "features", "install", "dev", "faq", "custom_1"):
                self.assertIn(f"<!-- azu:{marker}:start -->", en_txt)
            self.assertIn("繁體中文簡介。", zh_txt)
            self.assertIn("## 系統架構", zh_txt)
            self.assertIn("日本語の概要です。", ja_txt)
            self.assertIn("## アーキテクチャ", ja_txt)
            # Empty ja install_cmd falls back to primary
            self.assertIn("pip install demo-app", ja_txt)

            # Reverse-import round-trip from written multi-lang READMEs
            det = rds.detect_repo_docs_context(root)
            imp = det["imported_readme"]
            self.assertEqual(imp["en"]["description"], "English intro.")
            self.assertEqual(imp["en"]["install_cmd"], "pip install demo-app")
            self.assertEqual(imp["zh-Hant"]["description"], "繁體中文簡介。")
            self.assertEqual(imp["zh-Hant"]["custom_blocks"]["custom_1"]["title"], "系統架構")
            self.assertEqual(imp["ja"]["description"], "日本語の概要です。")
            self.assertIn("faq", imp["en"]["extra_sections"])

            # Reverse-import from a handwritten legacy README (no azu markers)
            legacy_md = (
                "# LegacyTool\n\n"
                "Handwritten summary line.\n\n"
                "## Features\n\n- Alpha\n- Beta\n\n"
                "## Installation\n\n```bash\nnpm i legacy\n```\n\n"
                "## Roadmap\n\n- [ ] Ship v2\n"
            )
            parsed = rds.parse_existing_readme(legacy_md)
            self.assertEqual(parsed["description"], "Handwritten summary line.")
            self.assertEqual(parsed["features"], "Alpha\nBeta")
            self.assertEqual(parsed["install_cmd"], "npm i legacy")
            self.assertEqual(parsed["roadmap_text"], "Ship v2")
            self.assertIn("roadmap", parsed["extra_sections"])


if __name__ == "__main__":
    unittest.main()
