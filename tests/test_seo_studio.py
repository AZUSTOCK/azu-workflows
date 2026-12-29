"""Unit tests for dual-mode SEO & Sitemap Studio (tools/seo_core.py & tools/seo_studio.py)."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from tools import default_root_router
from tools import launcher_builder
from tools import project_hub
from tools import seo_core
from tools import seo_studio
from tools import tool_runtime


class _DummyHandler:
    def __init__(self) -> None:
        self.status: int | None = None
        self.body: bytes = b""
        self.headers_sent: list[tuple[str, str]] = []

    def send_response(self, code: int) -> None:
        self.status = int(code)

    def send_header(self, k: str, v: str) -> None:
        self.headers_sent.append((k, v))

    def end_headers(self) -> None:
        pass

    @property
    def wfile(self):
        return self

    def write(self, data: bytes) -> None:
        self.body += data

    def json_body(self) -> dict:
        return json.loads(self.body.decode("utf-8"))


class TestSeoStudioDualMode(unittest.TestCase):
    def _make_azustock_repo(self, root: Path) -> None:
        (root / "tools" / "config").mkdir(parents=True, exist_ok=True)
        seo_init = seo_core.normalize_seo_config()
        seo_init["sitemap"]["lock_rules"] = [
            {"type": "field_truthy", "field": "is_hidden", "label": "hidden", "enabled": True},
            {"type": "field_equals", "field": "lock_mode", "value": "hidden", "label": "lock_hidden", "enabled": True},
            {"type": "field_truthy", "field": "required_key", "label": "required_key", "enabled": True},
            {"type": "field_truthy", "field": "is_sensitive", "label": "sensitive", "enabled": True},
        ]
        cfg = {
            "site": {"url": "https://azustock.example"},
            "seo": seo_init,
        }
        (root / "tools" / "config" / "site_config.json").write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        all_projects = {
            "projects": [
                {
                    "id": "demo",
                    "title": "Demo Project",
                    "category": "code",
                    "date": "2026-12-01",
                    "description": "Demo description",
                    "articles": [
                        {"id": "pub", "title": "Public Post", "date": "2026-12-10", "summary": "Good summary"},
                        {"id": "secret", "title": "Hidden Post", "is_hidden": True, "date": "2026-12-11"},
                        {"id": "locked", "title": "Key Post", "required_key": "abc", "date": "2026-12-12"},
                    ],
                },
                {
                    "id": "wip_proj",
                    "title": "WIP Project",
                    "category": "art",
                    "is_wip": True,
                    "date": "2026-12-05",
                    "articles": [],
                },
            ]
        }
        (root / "all_projects.json").write_text(
            json.dumps(all_projects, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (root / "projects" / "demo").mkdir(parents=True, exist_ok=True)
        (root / "projects" / "demo" / "manual.pdf").write_bytes(b"%PDF-1.4")
        (root / "projects" / "demo" / "banner.png").write_bytes(b"\x89PNG")
        (root / "projects" / "demo" / "banner_ori.png").write_bytes(b"\x89PNG")

    def _make_generic_repo(self, root: Path) -> None:
        (root / "CNAME").write_text("docs.example.org\n", encoding="utf-8")
        (root / "index.html").write_text(
            "<!doctype html><html><head><title>Home</title>"
            '<meta name="description" content="Landing page"></head><body>Hi</body></html>',
            encoding="utf-8",
        )
        (root / "about.html").write_text(
            "<!doctype html><html><head><title>About</title></head><body>About</body></html>",
            encoding="utf-8",
        )
        (root / "private.html").write_text(
            "<!doctype html><html><head><title>Private</title>"
            '<meta name="robots" content="noindex, nofollow"></head><body>Secret</body></html>',
            encoding="utf-8",
        )
        (root / "assets").mkdir(parents=True, exist_ok=True)
        (root / "assets" / "guide.pdf").write_bytes(b"%PDF-1.4")
        (root / "assets" / "hero.webp").write_bytes(b"RIFF")

    def test_azustock_mode_state_save_conflict_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_azustock_repo(root)
            self.assertEqual(seo_core.detect_seo_mode(root), "azustock_site")

            eng = seo_studio.SeoStudioEngine(root)
            st = eng.get_state()
            self.assertEqual(st["mode"], "azustock_site")
            self.assertEqual(st["site_url"], "https://azustock.example")
            self.assertEqual(st["config_rel"], "tools/config/site_config.json")

            # Verify _ori image is excluded from media audit
            rel_paths = [m["rel_path"] for m in st["media_files"]]
            self.assertIn("projects/demo/manual.pdf", rel_paths)
            self.assertIn("projects/demo/banner.png", rel_paths)
            self.assertNotIn("projects/demo/banner_ori.png", rel_paths)

            # Verify stats keys match frontend app.js expectations
            stats = st["preview"]["stats"]
            self.assertGreater(stats["total_urls"], 0)
            self.assertEqual(stats["project_urls"], 1)
            self.assertEqual(stats["article_urls"], 1)
            self.assertEqual(st["tree"][0].get("category_label"), "code")
            self.assertEqual(st["tree"][0]["articles"][0].get("default_lastmod"), "2026-12-10")
            self.assertEqual(st.get("lock_rules_source"), "config")
            self.assertEqual(st.get("lock_rule_hits"), [1, 0, 1, 0])
            self.assertIn("is_hidden", st.get("available_fields", []))
            self.assertIn("required_key", st.get("available_fields", []))
            self.assertTrue(st["tree"][0]["articles"][1].get("decision_reason"))
            self.assertEqual(st["tree"][0]["articles"][1].get("matched_lock_rules"), [0])

            # Test include_articles=False (whitelist mode) & block_source_files=True
            wl_cfg = json.loads(json.dumps(st["seo"]))
            wl_cfg["sitemap"]["include_articles"] = False
            wl_cfg["robots"]["block_source_files"] = True
            prev_wl = eng.preview(wl_cfg)
            self.assertNotIn("a=pub", prev_wl["preview"]["sitemap_xml"])
            self.assertIn("?p=demo</loc>", prev_wl["preview"]["sitemap_xml"])
            self.assertIn("Disallow: /*.md$", prev_wl["preview"]["robots_txt"])
            self.assertIn("Disallow: /tools/", prev_wl["preview"]["robots_txt"])
            self.assertNotIn("all_projects.json", prev_wl["preview"]["robots_txt"])

            # Safety baseline: secret & locked must remain locked and excluded from sitemap
            xml = st["preview"]["sitemap_xml"]
            self.assertIn("https://azustock.example/?p=demo&amp;a=pub", xml)
            self.assertNotIn("a=secret", xml)
            self.assertNotIn("a=locked", xml)

            # Mutate SEO config and save
            seo_cfg = json.loads(json.dumps(st["seo"]))
            seo_cfg["sitemap"]["include_wip"] = True
            saved = eng.save(seo_cfg, expected_digest=st["digest"], generate_files=True)
            self.assertTrue(saved["ok"])
            self.assertIn("sitemap.xml", saved["written"])
            self.assertIn("robots.txt", saved["written"])
            self.assertTrue((root / "sitemap.xml").is_file())
            self.assertTrue((root / "robots.txt").is_file())
            self.assertIn("wip_proj", (root / "sitemap.xml").read_text(encoding="utf-8"))

            # Stale digest triggers conflict RuntimeError
            with self.assertRaises(RuntimeError):
                eng.save(seo_cfg, expected_digest="deadbeef00000000", generate_files=False)

            # Restore backup reverts include_wip back to False
            backup_name = saved["backup"]
            self.assertTrue(backup_name.endswith(".json"))
            restored = eng.restore(backup_name, generate_files=True)
            self.assertFalse(restored["state"]["seo"]["sitemap"]["include_wip"])
            self.assertNotIn("wip_proj", (root / "sitemap.xml").read_text(encoding="utf-8"))

    def test_generic_static_mode_inference_scanning_save_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_generic_repo(root)
            self.assertEqual(seo_core.detect_seo_mode(root), "generic_static")
            self.assertEqual(seo_core.infer_static_site_url(root), "https://docs.example.org")

            eng = seo_studio.SeoStudioEngine(root)
            st = eng.get_state()
            self.assertEqual(st["mode"], "generic_static")
            self.assertEqual(st["config_rel"], ".azu-seo.json")
            self.assertEqual(st["site_url"], "https://docs.example.org")

            # Verify noindex page is locked and excluded from sitemap
            xml = st["preview"]["sitemap_xml"]
            self.assertIn("<loc>https://docs.example.org/</loc>", xml)
            self.assertIn("<loc>https://docs.example.org/about.html</loc>", xml)
            self.assertNotIn("private.html", xml)

            # Test path evaluation when PDF policy is set to block_all
            seo_block = json.loads(json.dumps(st["seo"]))
            seo_block["robots"]["media_policies"]["pdf"] = "block_all"
            tp = eng.test_path(seo_block, "/assets/guide.pdf")
            self.assertFalse(tp["allowed"])

            # Save with updated site_url and exclude about.html
            seo_cfg = json.loads(json.dumps(st["seo"]))
            seo_cfg["sitemap"]["overrides"]["about.html"] = {"include": False}
            saved = eng.save(
                seo_cfg,
                expected_digest=st["digest"],
                generate_files=True,
                site_url_override="https://custom.example.org",
            )
            self.assertTrue(saved["ok"])
            self.assertTrue((root / ".azu-seo.json").is_file())
            xml_after = (root / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn("<loc>https://custom.example.org/</loc>", xml_after)
            self.assertNotIn("about.html", xml_after)

            # Restore reverts .azu-seo.json and re-includes about.html
            restored = eng.restore(saved["backup"], generate_files=True)
            self.assertEqual(restored["state"]["seo"]["sitemap"]["overrides"], {})
            self.assertIn("about.html", (root / "sitemap.xml").read_text(encoding="utf-8"))

    def test_http_dispatch_and_hub_registration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_generic_repo(root)

            # default_root_router dispatches /api/seo-studio/state
            h = _DummyHandler()
            handled = default_root_router.dispatch_utility_tool_post(
                h, "/api/seo-studio/state", {}, default_root=root
            )
            self.assertTrue(handled)
            self.assertEqual(h.status, 200)
            payload = h.json_body()
            self.assertEqual(payload["mode"], "generic_static")
            self.assertEqual(payload["site_url"], "https://docs.example.org")

            # Unknown endpoint returns 404
            h404 = _DummyHandler()
            seo_studio.handle_seo_studio_post(
                h404, "/api/seo-studio/unknown", {"target_dir": str(root)}
            )
            self.assertEqual(h404.status, 404)

            # Hub, runtime & launcher registrations present
            tool_ids = {t["id"] for t in project_hub._BUILTIN_UTILITY_TOOLS}
            self.assertIn("azu_seo_studio", tool_ids)
            self.assertIn("/seo-studio", project_hub._PROJECT_HUB_STATIC_PAGES)
            self.assertIn("seo_studio", tool_runtime._UI_ASSET_MOUNTS)
            self.assertIn("seo-studio", launcher_builder.BUILTIN_PRESETS)



    def test_generic_generalization_publish_root_url_style_special_html_lastmod_and_extra_sitemaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CNAME").write_text("site.example.dev\n", encoding="utf-8")
            (root / "index.html").write_text("<html><head><title>Root Home</title></head></html>", encoding="utf-8")
            dist = root / "dist"
            dist.mkdir()
            (dist / "index.html").write_text("<html><head><title>Dist Home</title><meta name='description' content='Dist home page.'></head></html>", encoding="utf-8")
            (dist / "about.html").write_text("<html><head><title>About</title><meta name='description' content='About page.'></head></html>", encoding="utf-8")
            (dist / "404.html").write_text("<html><head><title>Not Found</title></head></html>", encoding="utf-8")
            (dist / "google1a2b3c4d5e6f.html").write_text("google-site-verification", encoding="utf-8")

            roots = seo_core.detect_publish_roots(root)
            root_paths = [r["path"] for r in roots]
            self.assertIn("", root_paths)
            self.assertIn("dist", root_paths)

            eng = seo_studio.SeoStudioEngine(root)
            st = eng.get_state()
            cfg = json.loads(json.dumps(st["seo"]))
            cfg["sitemap"]["publish_root"] = "dist"
            cfg["sitemap"]["generic_url_style"] = "clean"
            cfg["sitemap"]["lastmod_source"] = "none"
            cfg["sitemap"]["exclude_special_html"] = True
            cfg["robots"]["extra_sitemaps"] = ["https://site.example.dev/blog/sitemap.xml"]

            prev = eng.preview(cfg)
            xml = prev["preview"]["sitemap_xml"]
            self.assertIn("<loc>https://site.example.dev/</loc>", xml)
            self.assertIn("<loc>https://site.example.dev/about</loc>", xml)
            self.assertNotIn("about.html", xml)
            self.assertNotIn("404.html", xml)
            self.assertNotIn("google1a2b3c4d5e6f", xml)
            self.assertNotIn("<lastmod>", xml)

            rb = prev["preview"]["robots_txt"]
            self.assertIn("Sitemap: https://site.example.dev/sitemap.xml", rb)
            self.assertIn("Sitemap: https://site.example.dev/blog/sitemap.xml", rb)

            # Test slash style
            cfg["sitemap"]["generic_url_style"] = "slash"
            prev_slash = eng.preview(cfg)
            self.assertIn("<loc>https://site.example.dev/about/</loc>", prev_slash["preview"]["sitemap_xml"])

            # Save writes sitemap.xml & robots.txt inside dist/, while .azu-seo.json stays at repo root
            saved = eng.save(cfg, expected_digest=st["digest"], generate_files=True)
            self.assertTrue(saved["ok"])
            self.assertIn("dist/sitemap.xml", saved["written"])
            self.assertIn("dist/robots.txt", saved["written"])
            self.assertTrue((root / ".azu-seo.json").is_file())
            self.assertTrue((dist / "sitemap.xml").is_file())
            self.assertTrue((dist / "robots.txt").is_file())



    def test_from_scratch_file_exists_and_unified_diff_newlines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<html><head><title>New Site</title></head></html>", encoding="utf-8")
            eng = seo_studio.SeoStudioEngine(root)
            st = eng.get_state()
            self.assertEqual(st["file_exists"], {"config": False, "sitemap": False, "robots": False})

            # Verify unified diff headers are properly newline-separated (not glued onto one line)
            for key in ("config_diff", "sitemap_diff", "robots_diff"):
                diff_text = st["preview"][key]
                lines = diff_text.splitlines()
                self.assertGreaterEqual(len(lines), 4, f"{key} should have proper multi-line unified diff")
                self.assertTrue(lines[0].startswith("--- /dev/null"), lines[0])
                self.assertTrue(lines[1].startswith("+++ "), lines[1])
                self.assertTrue(lines[2].startswith("@@ "), lines[2])
                self.assertTrue(lines[3].startswith("+"), lines[3])

            saved = eng.save(
                st["seo"],
                expected_digest=st["digest"],
                generate_files=True,
                site_url_override="https://fresh.example.org",
            )
            self.assertEqual(saved["state"]["file_exists"], {"config": True, "sitemap": True, "robots": True})
            self.assertEqual(saved["state"]["preview"]["sitemap_diff"], "")
            self.assertEqual(saved["state"]["preview"]["robots_diff"], "")
            self.assertEqual(saved["state"]["preview"]["config_diff"], "")



    def test_configurable_lock_rules_generic_and_structured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CNAME").write_text("lock.example.org\n", encoding="utf-8")
            (root / "index.html").write_text("<html><head><title>Home</title></head></html>", encoding="utf-8")
            (root / "private").mkdir()
            (root / "private" / "secret.html").write_text("<html><head><title>Secret</title></head></html>", encoding="utf-8")
            (root / "draft.html").write_text(
                "<html><head><title>Draft</title><meta name='visibility' content='internal'></head></html>",
                encoding="utf-8",
            )
            eng = seo_studio.SeoStudioEngine(root)
            st = eng.get_state()
            cfg = json.loads(json.dumps(st["seo"]))
            cfg["sitemap"]["lock_rules"] = [
                {"type": "meta_noindex", "label": "noindex", "enabled": True},
                {"type": "path_glob", "pattern": "/private/*", "label": "私密目錄", "enabled": True},
                {"type": "meta_match", "name": "visibility", "value": "internal", "label": "內部草稿", "enabled": True},
            ]
            # Even with manual include override, lock_rules must keep them locked & excluded
            cfg["sitemap"]["overrides"]["private/secret.html"] = {"include": True}
            cfg["sitemap"]["overrides"]["draft.html"] = {"include": True}
            prev = eng.preview(cfg)
            xml = prev["preview"]["sitemap_xml"]
            self.assertIn("<loc>https://lock.example.org/</loc>", xml)
            self.assertNotIn("secret.html", xml)
            self.assertNotIn("draft.html", xml)
            self.assertEqual(len(prev["effective_lock_rules"]), 3)
            self.assertEqual(prev["lock_rule_hits"], [0, 1, 1])

    def test_decoupled_structured_default_and_hub_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools" / "config").mkdir(parents=True, exist_ok=True)
            cfg = {"site": {"url": "https://other.example"}, "seo": seo_core.normalize_seo_config()}
            (root / "tools" / "config" / "site_config.json").write_text(
                json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            data = {
                "projects": [
                    {
                        "id": "alpha",
                        "title": "Alpha",
                        "category": "code",
                        "date": "2026-12-01",
                        "is_hidden": True,
                        "custom_private": True,
                        "articles": [],
                    }
                ]
            }
            (root / "all_projects.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            eng = seo_studio.SeoStudioEngine(root)
            st = eng.get_state()
            # Without explicit lock_rules in config, structured mode must NOT hardcode Azustock fields
            self.assertEqual(st["effective_lock_rules"], [])
            self.assertEqual(st["lock_rules_source"], "default")
            self.assertIn("custom_private", st["available_fields"])
            self.assertIn("?p=alpha", st["preview"]["sitemap_xml"])

            # Configuring custom field locks it cleanly
            custom_cfg = json.loads(json.dumps(st["seo"]))
            custom_cfg["sitemap"]["lock_rules"] = [
                {"type": "field_truthy", "field": "custom_private", "label": "內部專案", "enabled": True}
            ]
            prev = eng.preview(custom_cfg)
            self.assertEqual(prev["lock_rules_source"], "config")
            self.assertEqual(prev["lock_rule_hits"], [1])
            self.assertNotIn("?p=alpha", prev["preview"]["sitemap_xml"])
            self.assertIn("內部專案", prev["tree"][0]["decision_reason"])

            # Verify project_hub exposes aliases on builtin utility tools (fixes OG inspector jump)
            builtin_list = project_hub._detect_repo_builtin_tools(root, [])
            og_tool = next((t for t in builtin_list if t["id"] == "azu_seo_inspector"), None)
            self.assertIsNotNone(og_tool)
            self.assertIn("seo-inspector", og_tool.get("aliases", []))


    def test_field_catalog_and_seo_inspector_exemptions_and_groups(self) -> None:
        from tools import seo_inspector
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Field catalog categorization
            cat = seo_core.collect_structured_field_catalog([
                {
                    "id": "p1",
                    "is_hidden": True,
                    "is_wip": False,
                    "category": "code",
                    "cover_image": "a.webp",
                    "custom_flag": "x",
                    "articles": [],
                }
            ])
            by_name = {item["name"]: item for item in cat}
            self.assertEqual(by_name["is_hidden"]["category"], "visibility")
            self.assertEqual(by_name["is_hidden"]["type"], "bool")
            self.assertEqual(by_name["is_wip"]["category"], "status")
            self.assertEqual(by_name["category"]["category"], "taxonomy")
            self.assertEqual(by_name["cover_image"]["category"], "meta")
            self.assertEqual(by_name["custom_flag"]["category"], "custom")

            # SEO Inspector exemptions, grouping, and audited avg_score
            (root / "index.html").write_text(
                '<!doctype html><html><head><title>Home Page Title</title>'
                '<meta name="description" content="Home description.">'
                '<meta property="og:title" content="Home">'
                '<meta property="og:description" content="Home desc">'
                '<meta property="og:image" content="https://example.com/og.png">'
                '<meta name="twitter:card" content="summary_large_image">'
                '<link rel="canonical" href="https://example.com/">'
                '<link rel="icon" href="/favicon.ico"></head><body></body></html>',
                encoding="utf-8",
            )
            (root / "index_local.html").write_text("<html><head><title>Local</title></head></html>", encoding="utf-8")
            (root / "private").mkdir()
            (root / "private" / "tool.html").write_text("<html><head><title>Tool</title></head></html>", encoding="utf-8")
            (root / "api" / "demo").mkdir(parents=True)
            (root / "api" / "demo" / "secret.html").write_text(
                '<html><head><title>Secret</title><meta name="robots" content="noindex, nofollow"></head></html>',
                encoding="utf-8",
            )
            (root / "api" / "demo" / "share.html").write_text(
                '<html><head><title>Share</title><meta name="robots" content="noindex, follow">'
                '<meta name="description" content="Share desc"><meta property="og:title" content="Share">'
                '<meta property="og:description" content="Share desc"><meta property="og:image" content="https://example.com/og.png">'
                '<meta name="twitter:card" content="summary_large_image"><link rel="canonical" href="https://example.com/?p=demo">'
                '<link rel="icon" href="/favicon.ico"></head></html>',
                encoding="utf-8",
            )
            rep = seo_inspector.inspect_site_seo(str(root))
            self.assertEqual(rep["summary"]["page_count"], 5)
            self.assertEqual(rep["summary"]["audited_count"], 2)
            self.assertEqual(rep["summary"]["excluded_count"], 3)
            self.assertEqual(rep["summary"]["avg_score"], 100)
            pages = {p["rel_path"]: p for p in rep["pages"]}
            self.assertEqual(pages["index.html"]["group"], "根目錄")
            self.assertFalse(pages["index.html"]["excluded"])
            self.assertEqual(pages["api/demo/secret.html"]["group"], "api/")
            self.assertTrue(pages["api/demo/secret.html"]["excluded"])
            self.assertEqual(pages["api/demo/secret.html"]["exclude_reason"], "noindex")
            self.assertFalse(pages["api/demo/share.html"]["excluded"])
            self.assertTrue(pages["api/demo/share.html"]["is_share_page"])

            # Main Hub registration & bilingual guides present
            hc = json.loads((Path(__file__).resolve().parent.parent / "tools" / "hub_config.json").read_text(encoding="utf-8"))
            self.assertIn("seo-studio", {t["id"] for t in hc["tools"]})
            self.assertTrue((Path(__file__).resolve().parent.parent / "tools" / "guides" / "seo_studio.zh-Hant.md").is_file())
            self.assertTrue(pages["private/tool.html"]["excluded"])
            self.assertEqual(pages["private/tool.html"]["exclude_reason"], "私有目錄")
            self.assertTrue(pages["index_local.html"]["excluded"])
            self.assertEqual(pages["index_local.html"]["exclude_reason"], "本機開發頁")


    def test_robots_extension_rules_block_query_string_urls_without_prefix_collision(self) -> None:
        cfg = seo_core.normalize_seo_config({
            "robots": {
                "block_source_files": True,
                "media_policies": {
                    "pdf": "block_all",
                    "video": "block_all",
                    "audio": "block_paths",
                },
                "blocked_media_paths": ["/media/"],
                "blocked_extensions": [".js"],
            }
        })
        rules = seo_core.compute_robots_disallow_rules(cfg)

        for expected in (
            "/*.md$",
            "/*.md?*",
            "/*.pdf$",
            "/*.pdf?*",
            "/*.mp4$",
            "/*.mp4?*",
            "/media/*.wav$",
            "/media/*.wav?*",
            "/*.js$",
            "/*.js?*",
        ):
            self.assertIn(expected, rules)

        # Cache-busted percent-encoded PDF URL (RFC 9309 path+query matching)
        pdf_qs = seo_core.evaluate_robots_path(
            "/%E3%83%9C%E3%81%8B%E3%83%AD.pdf?v=2bec296e960eb477",
            rules,
        )
        self.assertFalse(pdf_qs["allowed"])
        self.assertEqual(pdf_qs["matched_rule"], "/*.pdf?*")

        # Case-insensitive match on uppercase extension with query string
        pdf_upper_qs = seo_core.evaluate_robots_path("/DEMO/FILE.PDF?v=1", rules)
        self.assertFalse(pdf_upper_qs["allowed"])
        self.assertEqual(pdf_upper_qs["matched_rule"], "/*.pdf?*")

        # Clean URL, video/audio/markdown with ?v= query strings are all blocked
        self.assertFalse(seo_core.evaluate_robots_path("/docs/guide.pdf", rules)["allowed"])
        self.assertFalse(seo_core.evaluate_robots_path("/clips/demo.mp4?v=abc", rules)["allowed"])
        self.assertFalse(seo_core.evaluate_robots_path("/media/track.wav?v=99", rules)["allowed"])
        self.assertFalse(seo_core.evaluate_robots_path("/README.md?v=1", rules)["allowed"])

        # Extension boundary safety: blocking .js must block .js and .js?v=... but NOT .json
        self.assertFalse(seo_core.evaluate_robots_path("/app.js", rules)["allowed"])
        self.assertFalse(seo_core.evaluate_robots_path("/app.js?v=42", rules)["allowed"])
        self.assertTrue(seo_core.evaluate_robots_path("/data.json", rules)["allowed"])
        self.assertTrue(seo_core.evaluate_robots_path("/data.json?v=42", rules)["allowed"])


    def test_frontend_split_modules_receive_required_ctx_symbols(self) -> None:
        assets = Path(__file__).resolve().parent.parent / "tools" / "seo_studio_assets"
        app_js = (assets / "app.js").read_text(encoding="utf-8")
        rules_js = (assets / "rules.js").read_text(encoding="utf-8")
        preview_js = (assets / "preview.js").read_text(encoding="utf-8")

        # rules.js requires LOCK_RULE_UI and REASON_LABELS from ctx
        self.assertIn("LOCK_RULE_UI", rules_js.splitlines()[3])
        self.assertIn("REASON_LABELS", rules_js.splitlines()[3])
        # preview.js requires updateDirtyUI from ctx
        self.assertIn("updateDirtyUI", preview_js.splitlines()[3])
        # app.js passes them and registers (does not overwrite) window.azuOnActiveRepo
        self.assertIn("LOCK_RULE_UI", app_js)
        self.assertIn("updateDirtyUI,", app_js)
        self.assertNotRegex(app_js, r"window\.azuOnActiveRepo\s*=(?!=)")


if __name__ == "__main__":
    unittest.main()
