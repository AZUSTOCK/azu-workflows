"""Unit tests for promoted image_tool and webp_converter tools."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from tools.tool_runtime import read_html_bundle as _read_html_bundle

WF_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = WF_ROOT / "tools"
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tool_scaffolder  # noqa: E402
import webp_converter  # noqa: E402


class WebpAndImageToolTests(unittest.TestCase):
    def test_scan_images_classifies_pending_exists_and_ori_ignored(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.png").write_bytes(b"fake-png")
            (root / "b.jpg").write_bytes(b"fake-jpg")
            (root / "b.webp").write_bytes(b"fake-webp")
            (root / "c_ori.png").write_bytes(b"fake-ori")
            (root / ".azu-backups").mkdir()
            (root / ".azu-backups" / "ignored_bk.png").write_bytes(b"bk")

            res = webp_converter.scan_images(str(root))
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["total"], 3)
            self.assertEqual(res["summary"]["pending"], 1)
            self.assertEqual(res["summary"]["exists"], 1)
            self.assertEqual(res["summary"]["ignored"], 1)
            by_rel = {it["rel_path"]: it["status"] for it in res["items"]}
            self.assertEqual(by_rel, {"a.png": "pending", "b.jpg": "exists", "c_ori.png": "ignored"})


            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = webp_converter.main([str(root), "--scan-only", "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(parsed["summary"]["total"], 3)

            # Ancestor directory containing "_ori" must NOT skip images inside target root;
            # "_ori" matching uses path_utils.is_ori_stem (protects _ORI, avoids false positives on origin/original)
            ori_parent = root / "my_origin_project"
            (ori_parent / "sub_ori").mkdir(parents=True)
            (ori_parent / "art_origin").mkdir(parents=True)
            (ori_parent / "ok.png").write_bytes(b"png")
            (ori_parent / "sketch_original.png").write_bytes(b"png")
            (ori_parent / "upper_ORI.png").write_bytes(b"png")
            (ori_parent / "art_origin" / "cover.png").write_bytes(b"png")
            (ori_parent / "sub_ori" / "protected.png").write_bytes(b"png")
            res_anc = webp_converter.scan_images(str(ori_parent))
            anc_map = {it["rel_path"]: it["status"] for it in res_anc["items"]}
            self.assertEqual(
                anc_map,
                {
                    "ok.png": "pending",
                    "sketch_original.png": "pending",
                    "upper_ORI.png": "ignored",
                    "art_origin/cover.png": "pending",
                    "sub_ori/protected.png": "ignored",
                },
            )

    def test_convert_directory_and_thumbnail_with_pillow_or_graceful_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".git").mkdir()
            if not webp_converter.HAS_PIL:
                (root / "x.png").write_bytes(b"x")
                res = webp_converter.convert_directory(str(root))
                self.assertFalse(res["ok"])
                self.assertIn("Pillow", res["error"])
                return

            from PIL import Image
            img = Image.new("RGBA", (400, 400), (56, 189, 248, 255))
            img.save(root / "sample.png", "PNG")
            img.save(root / "sample_ori.png", "PNG")

            # First conversion creates sample.webp, ignores sample_ori.png
            r1 = webp_converter.convert_directory(
                str(root), quality=85, ratio=0.5, author="Azustock Test", artist="Azustock"
            )
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["counts"]["converted"], 1)
            self.assertEqual(r1["counts"]["ignored"], 1)
            self.assertTrue((root / "sample.webp").is_file())
            self.assertFalse((root / "sample_ori.webp").exists())
            with Image.open(root / "sample.webp") as out_img:
                self.assertEqual(out_img.size, (200, 200))

            # Second conversion without overwrite skips
            r2 = webp_converter.convert_directory(str(root), force_overwrite=False)
            self.assertEqual(r2["counts"]["skipped"], 1)
            self.assertEqual(r2["backup_dir"], "")

            # Overwrite with backup creates .azu-backups/webp_conv_* and updates .gitignore
            r3 = webp_converter.convert_directory(str(root), force_overwrite=True, backup_overwritten=True)
            self.assertEqual(r3["counts"]["overwritten"], 1)
            self.assertTrue(r3["backup_dir"].startswith(".azu-backups/webp_conv_"))
            self.assertTrue((root / r3["backup_dir"] / "sample.webp").is_file())
            self.assertIn(".azu-backups/", (root / ".gitignore").read_text(encoding="utf-8"))

            # Thumbnail generation
            thumb = root / "thumbs" / "cover.webp"
            ok, err = webp_converter.generate_thumbnail(root / "sample.png", thumb, max_width=120)
            self.assertTrue(ok, err)
            with Image.open(thumb) as ti:
                self.assertEqual(ti.width, 120)

    def test_promoted_htmls_zero_emoji_zero_inline_svg_and_registered(self):
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for rel in ("tools/image_tool.html", "tools/webp_converter.html"):
            html = (WF_ROOT / rel).read_text(encoding="utf-8")
            self.assertEqual(emoji_re.findall(html), [], f"Emoji found in {rel}")
            self.assertNotIn("<svg", html.lower(), f"Inline SVG found in {rel}")
        self.assertIn("image_tool", tool_scaffolder.OPTIONAL_PACKS)
        self.assertIn("webp_converter", tool_scaffolder.OPTIONAL_PACKS)
        hc = json.loads((TOOLS_DIR / "hub_config.json").read_text(encoding="utf-8"))
        ids = {t["id"] for t in hc["tools"]}
        self.assertIn("image-tool", ids)
        self.assertIn("webp-converter", ids)


    def test_exif_inspector_copyright_utf16_svg_preserve_strip_and_preview_guard(self):
        import exif_inspector
        with tempfile.TemporaryDirectory() as outer:
            outer_p = Path(outer)
            root = outer_p / "repo"
            root.mkdir()
            (outer_p / "outside.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            svg_p = root / "art.svg"
            svg_p.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" xmlns:dc="http://purl.org/dc/elements/1.1/" viewBox="0 0 120 80">'
                '<metadata><dc:creator>Azustock</dc:creator><dc:rights>Copyright 2026 Azustock</dc:rights></metadata>'
                '</svg>',
                encoding="utf-8",
            )
            svg_info = exif_inspector.inspect_image(svg_p, root)
            self.assertEqual(svg_info["width"], 120)
            self.assertEqual(svg_info["height"], 80)
            self.assertEqual(svg_info["author"], "Azustock")
            self.assertEqual(svg_info["copyright"], "Copyright 2026 Azustock")
            self.assertTrue(svg_info["has_copyright"])
            self.assertFalse(svg_info["strippable"])

            # Preview guard
            _, ctype, is_svg = exif_inspector.resolve_preview_bytes(str(root), "art.svg")
            self.assertEqual(ctype, "image/svg+xml")
            self.assertTrue(is_svg)
            with self.assertRaises(ValueError):
                exif_inspector.resolve_preview_bytes(str(root), "../outside.png")

            # Backup prune regex matches microsecond suffix
            self.assertRegex("exif_strip_20261205_153300_12", r"^exif_strip_\d{8}_\d{6}(?:_\d+)?$")

            if exif_inspector.HAS_PIL:
                from PIL import Image
                wp = root / "signed.webp"
                img = Image.new("RGBA", (64, 64), (10, 20, 30, 255))
                ex = img.getexif()
                ex[40093] = ("Azustock Artist" + "\x00").encode("utf-16le")
                ex[40092] = ("Copyright (c) 2026 Azustock" + "\x00").encode("utf-16le")
                ex[305] = "SecretCameraApp 1.0"
                img.save(wp, "WEBP", quality=90, exif=ex.tobytes())

                scan = exif_inspector.scan_directory(root)
                self.assertEqual(scan["total"], 2)
                self.assertEqual(scan["with_copyright"], 2)
                wp_it = next(x for x in scan["items"] if x["rel_path"] == "signed.webp")
                self.assertEqual(wp_it["author"], "Azustock Artist")
                self.assertEqual(wp_it["copyright"], "Copyright (c) 2026 Azustock")
                self.assertIn("Software", wp_it["tags"])

                # Strip WITH preserve_copyright=True drops Software (305) but keeps author/copyright
                sr = exif_inspector.strip_image_metadata(root, ["signed.webp", "art.svg"], preserve_copyright=True)
                self.assertEqual(sr["count"], 1)
                self.assertEqual(sr["skipped_readonly"], ["art.svg"])
                after_keep = exif_inspector.inspect_image(wp, root)
                self.assertEqual(after_keep["author"], "Azustock Artist")
                self.assertEqual(after_keep["copyright"], "Copyright (c) 2026 Azustock")
                self.assertNotIn("Software", after_keep["tags"])

                # Strip WITH preserve_copyright=False removes author/copyright too
                exif_inspector.strip_image_metadata(root, ["signed.webp"], preserve_copyright=False)
                after_full = exif_inspector.inspect_image(wp, root)
                self.assertFalse(after_full["has_copyright"])

                # P-mode indexed PNG must preserve its palette (not turn solid black)
                pal_p = root / "indexed.png"
                pal_img = Image.new("P", (12, 12))
                pal_img.putpalette([255, 10, 20] * 256)
                pal_img.save(pal_p, "PNG")
                exif_inspector.strip_image_metadata(root, ["indexed.png"], preserve_copyright=False)
                with Image.open(pal_p) as pal_out:
                    self.assertEqual((pal_out.getpalette() or [])[:3], [255, 10, 20])

                # JPEG with EXIF Orientation=6 (40x20) must be transposed upright (20x40)
                rot_p = root / "portrait.jpg"
                rot_img = Image.new("RGB", (40, 20), (100, 150, 200))
                rot_ex = rot_img.getexif()
                rot_ex[274] = 6
                rot_ex[305] = "PhoneCam"
                rot_img.save(rot_p, "JPEG", exif=rot_ex.tobytes())
                exif_inspector.strip_image_metadata(root, ["portrait.jpg"], preserve_copyright=False)
                with Image.open(rot_p) as rot_out:
                    self.assertEqual(rot_out.size, (20, 40))
                    self.assertIsNone(rot_out.getexif().get(274))

                # PNG with ONLY tEXt Author/Copyright must retain them when preserve_copyright=True
                from PIL import PngImagePlugin
                pt_p = root / "png_text.png"
                pt_img = Image.new("RGB", (12, 12), (5, 6, 7))
                pi = PngImagePlugin.PngInfo()
                pi.add_text("Author", "AzustockPNG")
                pi.add_text("Copyright", "Copy 2026")
                pi.add_text("Software", "DropTool")
                pt_img.save(pt_p, "PNG", pnginfo=pi)
                exif_inspector.strip_image_metadata(root, ["png_text.png"], preserve_copyright=True)
                pt_after = exif_inspector.inspect_image(pt_p, root)
                self.assertEqual(pt_after["author"], "AzustockPNG")
                self.assertEqual(pt_after["copyright"], "Copy 2026")
                self.assertFalse(any(f["name"] == "Software" for f in pt_after["text_fields"]))

                # CLI single-file --strip --preserve-copyright mode
                single_p = root / "cli_single.webp"
                img.save(single_p, "WEBP", quality=90, exif=ex.tobytes())
                buf_s = io.StringIO()
                with contextlib.redirect_stdout(buf_s):
                    rc_s = exif_inspector.main([str(single_p), "--strip", "--preserve-copyright", "--json"])
                self.assertEqual(rc_s, 0)
                parsed_s = json.loads(buf_s.getvalue())
                self.assertEqual(parsed_s["author"], "Azustock Artist")
                self.assertNotIn("Software", parsed_s["tags"])
                self.assertEqual(parsed_s["strip_result"]["count"], 1)

                # CLI single-file JSON mode
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = exif_inspector.main([str(svg_p), "--json"])
                self.assertEqual(rc, 0)
                self.assertEqual(json.loads(buf.getvalue())["author"], "Azustock")

            # Verify exif_inspector.html zero emoji & zero inline SVG
            eh = (TOOLS_DIR / "exif_inspector.html").read_text(encoding="utf-8")
            emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
            self.assertEqual(emoji_re.findall(eh), [])
            self.assertNotIn("<svg", eh.lower())

    def test_exif_parallel_scan_and_strip_preserves_order_and_streaming_probe(self):
        import exif_inspector
        if not exif_inspector.HAS_PIL:
            return
        from PIL import Image, PngImagePlugin
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for i in range(14):
                p = root / f"batch_{i:02d}.png"
                im = Image.new("RGBA", (32, 32), (i * 10, 50, 100, 255))
                pi = PngImagePlugin.PngInfo()
                pi.add_text("Author", f"Auth{i}")
                pi.add_text("Software", "DropMe")
                im.save(p, "PNG", pnginfo=pi)
            res = exif_inspector.scan_directory(root)
            self.assertEqual(res["total"], 14)
            self.assertEqual([x["rel_path"] for x in res["items"]], [f"batch_{i:02d}.png" for i in range(14)])
            self.assertEqual(res["with_copyright"], 14)
            self.assertIn("tEXt", res["items"][0]["chunks"])
            sr = exif_inspector.strip_image_metadata(root, [f"batch_{i:02d}.png" for i in range(6)], preserve_copyright=True)
            self.assertEqual(sr["count"], 6)
            # Duplicate rel_paths must be deduplicated before parallel stripping
            sr_dup = exif_inspector.strip_image_metadata(root, ["batch_00.png"] * 4, preserve_copyright=True)
            self.assertEqual(sr_dup["count"], 1)
            # JPEG padded 0xFF 0xFF 0xE1 EXIF marker probe
            import struct
            seg = b"Exif\x00\x00MM\x00*"
            pad_jpg = root / "padded.jpg"
            pad_jpg.write_bytes(b"\xff\xd8\xff\xff\xe1" + struct.pack(">H", len(seg) + 2) + seg + b"\xff\xd9")
            self.assertIn("EXIF", exif_inspector._probe_stdlib_metadata(pad_jpg)["chunks"])
            after0 = exif_inspector.inspect_image(root / "batch_00.png", root)
            self.assertEqual(after0["author"], "Auth0")
            self.assertFalse(any(f["name"] == "Software" for f in after0["text_fields"]))
            # Equivalent and absolute in-root paths must deduplicate & back up cleanly (no SameFileError)
            sub_p = root / "nested" / "pic.png"
            sub_p.parent.mkdir(parents=True)
            Image.new("RGB", (12, 8), (1, 2, 3)).save(sub_p, "PNG")
            sr_abs = exif_inspector.strip_image_metadata(root, [str(sub_p), "./nested/pic.png", "nested\\pic.png"])
            self.assertEqual(sr_abs["count"], 1)
            self.assertEqual(sr_abs["stripped"], ["nested/pic.png"])
            self.assertEqual(sr_abs["backup_dir"], exif_inspector.META_BACKUP_REL)
            self.assertTrue((root / exif_inspector.META_BACKUP_REL).is_file())
            self.assertIn("nested/pic.png", {b["rel_path"] for b in exif_inspector.list_metadata_backups(root)["items"]})

    def test_webp_exif_transpose_equiv_dedup_and_empty_ratio(self):
        res_bad = webp_converter.handle_webp_post("/api/webp/convert", {"target_dir": "/nonexistent_azu_dir", "ratio": ""})
        self.assertIsNotNone(res_bad)
        self.assertFalse(res_bad["ok"])
        if not webp_converter.HAS_PIL:
            return
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            jpg = root / "rot.jpg"
            im = Image.new("RGB", (40, 20), (200, 100, 50))
            ex = im.getexif()
            ex[274] = 6  # Rotate 90 CW -> expected transposed size 20x40
            im.save(jpg, "JPEG", exif=ex.tobytes())
            res = webp_converter.convert_directory(
                str(root), rel_paths=["rot.jpg", "./rot.jpg", str(jpg)], ratio=1.0
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["converted"], ["rot.jpg"])
            with Image.open(root / "rot.webp") as out:
                self.assertEqual(out.size, (20, 40))
            thumb = root / "thumb.webp"
            ok, err = webp_converter.generate_thumbnail(jpg, thumb, max_width=20)
            self.assertTrue(ok, err)
            with Image.open(thumb) as tout:
                self.assertEqual(tout.size, (20, 40))



    def test_exif_sign_svg_raster_and_third_party_ownership_guard(self):
        from tools import exif_inspector
        self.assertEqual(exif_inspector.classify_ownership("", "", owner_author="Me"), "unclaimed")
        self.assertEqual(exif_inspector.classify_ownership("Me", "", owner_author="me"), "mine")
        self.assertEqual(exif_inspector.classify_ownership("OldAlias", "", owner_author="Me", owner_aliases="oldalias, Other"), "mine")
        self.assertEqual(exif_inspector.classify_ownership("SomeoneElse", "", owner_author="Me"), "third_party")
        self.assertEqual(exif_inspector.classify_ownership("SomeoneElse", "", owner_author=""), "third_party")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            unclaimed_svg = root / "unclaimed.svg"
            unclaimed_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64"/></svg>\n', encoding="utf-8")
            third_svg = root / "third_party.svg"
            third_svg.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" xmlns:dc="http://purl.org/dc/elements/1.1/" width="32" height="32">'
                '<metadata><dc:creator>OtherArtist</dc:creator><dc:rights>Other Rights</dc:rights></metadata></svg>\n',
                encoding="utf-8",
            )
            mine_svg = root / "mine_old.svg"
            mine_svg.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" xmlns:dc="http://purl.org/dc/elements/1.1/" width="32" height="32">'
                '<metadata><dc:creator>MyOldName</dc:creator></metadata></svg>\n',
                encoding="utf-8",
            )

            res = exif_inspector.sign_image_metadata(
                root,
                ["unclaimed.svg", "third_party.svg", "mine_old.svg"],
                author="MyBrand",
                copyright_text="© {year} {author}",
                aliases="MyOldName",
            )
            self.assertTrue(res["ok"])
            self.assertEqual(sorted(res["signed"]), ["mine_old.svg", "unclaimed.svg"])
            self.assertEqual(res["skipped_third_party"], ["third_party.svg"])
            self.assertEqual(res["backup_dir"], exif_inspector.META_BACKUP_REL)
            self.assertTrue((root / exif_inspector.META_BACKUP_REL).is_file())
            self.assertFalse((root / ".azu-backups" / "unclaimed.svg").exists())

            u_meta = exif_inspector.read_image_metadata(unclaimed_svg)
            self.assertEqual(u_meta["author"], "MyBrand")
            self.assertIn("MyBrand", u_meta["copyright"])

            t_meta = exif_inspector.read_image_metadata(third_svg)
            self.assertEqual(t_meta["author"], "OtherArtist")
            self.assertEqual(t_meta["copyright"], "Other Rights")

            m_meta = exif_inspector.read_image_metadata(mine_svg)
            self.assertEqual(m_meta["author"], "MyBrand")

            if exif_inspector.HAS_PIL and exif_inspector.Image is not None:
                from PIL import PngImagePlugin
                img = exif_inspector.Image.new("RGB", (16, 16), (20, 40, 60))
                jpg_p = root / "photo.jpg"
                img.save(jpg_p, format="JPEG")
                png_p = root / "art.png"
                img.save(png_p, format="PNG")
                other_png = root / "other.png"
                pi = PngImagePlugin.PngInfo()
                pi.add_text("Author", "ExternalCreator")
                img.save(other_png, format="PNG", pnginfo=pi)

                r2 = exif_inspector.sign_image_metadata(
                    root,
                    ["photo.jpg", "art.png", "other.png"],
                    author="MyBrand",
                    copyright_text="© 2026 {author}",
                )
                self.assertEqual(sorted(r2["signed"]), ["art.png", "photo.jpg"])
                self.assertEqual(r2["skipped_third_party"], ["other.png"])
                self.assertEqual(exif_inspector.read_image_metadata(jpg_p)["author"], "MyBrand")
                self.assertEqual(exif_inspector.read_image_metadata(png_p)["author"], "MyBrand")
                self.assertEqual(exif_inspector.read_image_metadata(other_png)["author"], "ExternalCreator")

                # Non-ASCII CJK + © symbol must round-trip losslessly (no '???' replacement) in WebP/JPEG/PNG
                cjk_webp = root / "cjk_sig.webp"
                img.save(cjk_webp, format="WEBP")
                cjk_author = "風川梓 (Azustock)"
                cjk_copy = "Copyright © 2026 風川梓 (Azustock). All rights reserved."
                r_cjk = exif_inspector.sign_image_metadata(
                    root,
                    ["cjk_sig.webp"],
                    author=cjk_author,
                    copyright_text=cjk_copy,
                )
                self.assertEqual(r_cjk["count"], 1)
                cjk_meta = exif_inspector.read_image_metadata(cjk_webp)
                self.assertEqual(cjk_meta["author"], cjk_author)
                self.assertEqual(cjk_meta["copyright"], cjk_copy)
                exif_by_name = {e["name"]: e["value"] for e in cjk_meta["exif"]}
                self.assertEqual(exif_by_name.get("Artist"), cjk_author)
                self.assertEqual(exif_by_name.get("Copyright"), cjk_copy)
                # Backup comparison must include EXIF tag diffs (Artist/Copyright), not just top-level fields
                cjk_cmp = exif_inspector.compare_metadata_backup(root, "cjk_sig.webp")
                cmp_fields = {d["field"] for d in cjk_cmp["diffs"]}
                self.assertIn("exif:Artist", cmp_fields)
                self.assertIn("exif:Copyright", cmp_fields)
                # preserve_copyright=True strip on WebP must also keep UTF-8 Artist/Copyright without '???'
                r_cjk_strip = exif_inspector.strip_image_metadata(root, ["cjk_sig.webp"], preserve_copyright=True)
                self.assertEqual(r_cjk_strip["count"], 1)
                cjk_after_strip = exif_inspector.read_image_metadata(cjk_webp)
                self.assertEqual(cjk_after_strip["author"], cjk_author)
                self.assertEqual(cjk_after_strip["copyright"], cjk_copy)
                exif_after = {e["name"]: e["value"] for e in cjk_after_strip["exif"]}
                self.assertEqual(exif_after.get("Artist"), cjk_author)
                self.assertEqual(exif_after.get("Copyright"), cjk_copy)

                # PNG with CJK Author/Copyright must survive both strip(preserve_copyright=True) and backup restore
                cjk_png = root / "cjk_sig.png"
                img.save(cjk_png, format="PNG")
                exif_inspector.sign_image_metadata(root, ["cjk_sig.png"], author=cjk_author, copyright_text=cjk_copy)
                exif_inspector.strip_image_metadata(root, ["cjk_sig.png"], preserve_copyright=True)
                self.assertEqual(exif_inspector.read_image_metadata(cjk_png)["author"], cjk_author)
                rst_png = exif_inspector.restore_metadata_backups(root, ["cjk_sig.png"])
                self.assertEqual(rst_png["count"], 1)
                self.assertEqual(exif_inspector.read_image_metadata(cjk_png)["copyright"], cjk_copy)

                s_res = exif_inspector.strip_image_metadata(
                    root,
                    ["other.png", "photo.jpg"],
                    owner_author="MyBrand",
                    protect_third_party=True,
                )
                self.assertEqual(s_res["stripped"], ["photo.jpg"])
                self.assertEqual(s_res["skipped_third_party"], ["other.png"])

            # Unresolved {author} placeholder with empty author must raise ValueError
            with self.assertRaises(ValueError):
                exif_inspector.sign_image_metadata(
                    root,
                    ["unclaimed.svg"],
                    author="",
                    copyright_text="Copyright (c) {year} {author}. All rights reserved.",
                )

            # Custom copyright template with suffix resolves cleanly
            res_suf = exif_inspector.sign_image_metadata(
                root,
                ["unclaimed.svg"],
                author="MyBrand",
                copyright_text="Copyright (c) {year} {author}. All rights reserved.",
                allow_update_mine=True,
            )
            self.assertEqual(res_suf["count"], 1)
            svg_suf = exif_inspector.read_image_metadata(root / "unclaimed.svg")
            self.assertTrue(
                svg_suf["copyright"].startswith("Copyright (c) ")
                and svg_suf["copyright"].endswith("MyBrand. All rights reserved.")
            )

            # Per-image 1-entry metadata-only backup: list, compare, restore (adopt), and delete
            bk_list = exif_inspector.list_metadata_backups(root)
            self.assertEqual(bk_list["backup_file"], exif_inspector.META_BACKUP_REL)
            self.assertIn("unclaimed.svg", {x["rel_path"] for x in bk_list["items"]})
            # Re-signing same image keeps strictly 1 backup entry per image (no duplicates)
            count_before = bk_list["count"]
            exif_inspector.sign_image_metadata(
                root,
                ["unclaimed.svg"],
                author="MyBrand",
                copyright_text="© 2026 MyBrand Updated",
                allow_update_mine=True,
            )
            self.assertEqual(exif_inspector.list_metadata_backups(root)["count"], count_before)

            cmp_res = exif_inspector.compare_metadata_backup(root, "unclaimed.svg")
            self.assertTrue(cmp_res["exists"])
            self.assertTrue(cmp_res["has_diff"])
            copy_diff = next(d for d in cmp_res["diffs"] if d["field"] == "copyright")
            self.assertEqual(copy_diff["status"], "changed")
            self.assertIn("All rights reserved.", copy_diff["backup"])
            self.assertEqual(copy_diff["current"], "© 2026 MyBrand Updated")

            # Adopt (restore) backup and verify metadata matches backup again
            rst_res = exif_inspector.restore_metadata_backups(root, ["unclaimed.svg"])
            self.assertEqual(rst_res["count"], 1)
            after_rst = exif_inspector.read_image_metadata(root / "unclaimed.svg")
            self.assertIn("All rights reserved.", after_rst["copyright"])
            self.assertFalse(exif_inspector.compare_metadata_backup(root, "unclaimed.svg")["has_diff"])

            # Delete single backup and delete_all clears manifest file
            del_one = exif_inspector.delete_metadata_backups(root, ["unclaimed.svg"])
            self.assertEqual(del_one["deleted"], 1)
            del_all = exif_inspector.delete_metadata_backups(root, delete_all=True)
            self.assertEqual(del_all["remaining"], 0)
            self.assertFalse((root / exif_inspector.META_BACKUP_REL).exists())


    def test_image_tool_favicon_packer_ico_zip_svg_and_snippets(self):
        import shutil
        import struct
        import subprocess
        import zipfile

        html = (TOOLS_DIR / "image_tool.html").read_text(encoding="utf-8")
        self.assertIn('/assets/image/favicon_packer.js', html)
        self.assertIn('data-tab="favicon"', html)
        self.assertIn('id="pane-favicon"', html)
        self.assertIn('image/svg+xml', html)
        self.assertIn(',.svg,', html)
        self.assertIn('id="btn-fav-zip"', html)
        self.assertIn('id="fav-head-snippet"', html)

        packer_js = TOOLS_DIR / "image_tool_assets" / "favicon_packer.js"
        self.assertTrue(packer_js.is_file())

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")

        # Syntax-check both image_tool JS assets
        for js_file in (packer_js, TOOLS_DIR / "image_tool_assets" / "image_tool.js"):
            chk = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, f"node --check failed for {js_file}: {chk.stderr}")

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            ico_path = out_dir / "favicon.ico"
            zip_path = out_dir / "favicon-bundle.zip"
            meta_path = out_dir / "meta.json"
            script = r"""
const fs = require('fs');
const packer = require(process.argv[1]);
const icoPath = process.argv[2];
const zipPath = process.argv[3];
const metaPath = process.argv[4];

function fakePng(tag) {
  const sig = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  return new Uint8Array(Buffer.concat([sig, Buffer.from(tag, 'utf8')]));
}

const p16 = fakePng('PNG16');
const p32 = fakePng('PNG32');
const p48 = fakePng('PNG48');
const ico = packer.encodeIcoFromPngs([
  { size: 16, png: p16 },
  { size: 32, png: p32 },
  { size: 48, png: p48 },
]);
fs.writeFileSync(icoPath, Buffer.from(ico));

const manifest = packer.buildWebManifest({
  appName: 'Azu Site',
  shortName: 'Azu',
  themeColor: '#0f172a',
  bgColor: '#0f172a',
  basePath: '/static/icons',
  includePwa: true,
});
const snippet = packer.buildFaviconHeadSnippet({
  basePath: '/static/icons',
  includeIco: true,
  includeSvg: true,
  includePng32: true,
  includeApple: true,
  includeManifest: true,
  themeColor: '#0f172a',
});
const svgText = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32"/></svg>';
const zip = packer.buildStoreZip([
  { name: 'favicon.ico', data: ico },
  { name: 'favicon.svg', data: svgText },
  { name: 'favicon-32x32.png', data: p32 },
  { name: 'site.webmanifest', data: manifest },
  { name: 'head-snippet.html', data: snippet },
]);
fs.writeFileSync(zipPath, Buffer.from(zip));

const meta = {
  manifest: JSON.parse(manifest),
  snippet,
  svgSquare: packer.parseSvgDimensions(svgText, 1024, 4096),
  svgWide: packer.parseSvgDimensions('<svg viewBox="0 0 64 32"></svg>', 1024, 4096),
  normRoot: packer.normalizeBasePath(''),
  normSub: packer.normalizeBasePath('/assets/img'),
};
fs.writeFileSync(metaPath, JSON.stringify(meta));
"""
            res = subprocess.run(
                [node, "-e", script, str(packer_js), str(ico_path), str(zip_path), str(meta_path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

            # Verify binary ICO structure (ICONDIR + 3 ICONDIRENTRY + embedded PNG signatures)
            ico_bytes = ico_path.read_bytes()
            reserved, ico_type, count = struct.unpack_from("<HHH", ico_bytes, 0)
            self.assertEqual((reserved, ico_type, count), (0, 1, 3))
            sizes_seen = []
            for i in range(count):
                w, h, _cc, _res, planes, bpp, byte_len, offset = struct.unpack_from("<BBBBHHII", ico_bytes, 6 + i * 16)
                sizes_seen.append((w, h, planes, bpp))
                self.assertEqual(ico_bytes[offset:offset + 8], b"\x89PNG\r\n\x1a\n")
                self.assertGreater(byte_len, 8)
            self.assertEqual(sizes_seen, [(16, 16, 1, 32), (32, 32, 1, 32), (48, 48, 1, 32)])

            # Verify ZIP integrity via Python stdlib zipfile (CRC-32 + EOCD + UTF-8 entries)
            with zipfile.ZipFile(zip_path, "r") as zf:
                self.assertIsNone(zf.testzip())
                self.assertEqual(
                    zf.namelist(),
                    ["favicon.ico", "favicon.svg", "favicon-32x32.png", "site.webmanifest", "head-snippet.html"],
                )
                self.assertEqual(zf.read("favicon.ico"), ico_bytes)
                self.assertIn('viewBox="0 0 32 32"', zf.read("favicon.svg").decode("utf-8"))
                self.assertIn('/static/icons/apple-touch-icon.png', zf.read("head-snippet.html").decode("utf-8"))

            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(meta["svgSquare"], {"width": 1024, "height": 1024})
            self.assertEqual(meta["svgWide"], {"width": 1024, "height": 512})
            self.assertEqual(meta["normRoot"], "/")
            self.assertEqual(meta["normSub"], "/assets/img/")
            self.assertEqual(meta["manifest"]["short_name"], "Azu")
            self.assertEqual(meta["manifest"]["icons"][0]["src"], "/static/icons/icon-192.png")
            self.assertIn('<link rel="icon" href="/static/icons/favicon.svg" type="image/svg+xml">', meta["snippet"])

if __name__ == "__main__":
    unittest.main()
