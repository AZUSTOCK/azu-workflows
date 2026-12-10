"""Cross-repository EXIF, XMP, SVG & copyright signature inspector with safe strip (stdlib-first)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
import json
from pathlib import Path
import re
import shutil
import struct
import sys
import xml.etree.ElementTree as ET

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tool_runtime  # noqa: E402

RASTER_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_EXTS = RASTER_EXTS | {".svg"}
SKIP_DIRS = tool_runtime.DEFAULT_SKIP_DIRS
XP_EXIF_TAGS = frozenset(range(40091, 40096))
COPYRIGHT_EXIF_TAGS = (40093, 40092, 315, 33432)
PNG_COPYRIGHT_KEYS = frozenset(("author", "artist", "creator", "copyright", "rights"))
TEXT_INFO_KEYS = frozenset((
    "author", "artist", "creator", "copyright", "rights",
    "description", "title", "comment", "software",
))
MAX_SVG_BYTES = 10 * 1024 * 1024
MAX_XMP_BYTES = 1 * 1024 * 1024
MAX_PREVIEW_BYTES = 15 * 1024 * 1024

try:
    from PIL import ExifTags, Image, ImageOps, PngImagePlugin  # type: ignore
    HAS_PIL = True
except Exception:
    ExifTags = None  # type: ignore
    Image = None  # type: ignore
    ImageOps = None  # type: ignore
    PngImagePlugin = None  # type: ignore
    HAS_PIL = False


def decode_exif_text(value, *, utf16: bool = False) -> str:
    """Decode EXIF / PNG text / XMP values (including Windows XP UTF-16LE tags)."""
    if isinstance(value, (tuple, list)) and all(isinstance(v, int) and 0 <= v <= 255 for v in value):
        value = bytes(value)
    if isinstance(value, bytes):
        if value.startswith((b"\xff\xfe", b"\xfe\xff")):
            enc = "utf-16"
        elif utf16:
            enc = "utf-16le"
        else:
            enc = "utf-8"
        value = value.decode(enc, errors="replace")
    if value is None:
        return ""
    return str(value).rstrip("\x00").replace("\x00", " / ").strip()[:8192]


def _read_dc_fields(tree: ET.Element, result: dict, source: str) -> None:
    ns = {"dc": "http://purl.org/dc/elements/1.1/"}
    for field, dc_name in (("author", "creator"), ("copyright", "rights")):
        el = tree.find(f".//dc:{dc_name}", ns)
        if el is not None and not result[field]:
            text = " / ".join(t.strip() for t in el.itertext() if t.strip())[:8192]
            if text:
                result[field] = text
                result[f"{field}_source"] = f"{source} dc:{dc_name}"


def _probe_stdlib_metadata(path: Path, *, raw_svg: bytes | None = None) -> dict:
    """Fast pure-stdlib binary scan for EXIF/XMP/IPTC/PNG-text/SVG-metadata chunks."""
    ext = path.suffix.lower()
    flags: list[str] = []
    try:
        if ext == ".svg":
            if raw_svg is not None:
                raw = raw_svg
            elif path.stat().st_size <= MAX_SVG_BYTES:
                raw = path.read_bytes()
            else:
                raw = b""
            if raw and (b"<metadata" in raw.lower() or b"dc:creator" in raw or b"dc:rights" in raw):
                flags.append("SVG-DC")
            return {"chunks": flags}
        with path.open("rb") as fh:
            if ext in (".jpg", ".jpeg"):
                if fh.read(2) == b"\xff\xd8":
                    while True:
                        b = fh.read(1)
                        if not b or b[0] != 0xFF:
                            break
                        # Skip JPEG fill 0xFF padding bytes before marker code
                        while b == b"\xff":
                            b = fh.read(1)
                        if not b:
                            break
                        marker = b[0]
                        if marker in (0xDA, 0xD9):
                            break
                        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
                            continue
                        len_b = fh.read(2)
                        if len(len_b) < 2:
                            break
                        length = struct.unpack(">H", len_b)[0]
                        payload_len = max(0, length - 2)
                        if marker == 0xE1:
                            peek_n = min(64, payload_len)
                            head = fh.read(peek_n)
                            if head.startswith(b"Exif\x00\x00"):
                                flags.append("EXIF")
                            elif b"http://ns.adobe.com/xap/1.0/" in head:
                                flags.append("XMP")
                            rem = payload_len - len(head)
                            if rem > 0:
                                fh.seek(rem, os.SEEK_CUR)
                        else:
                            if marker == 0xED:
                                flags.append("IPTC")
                            if payload_len > 0:
                                fh.seek(payload_len, os.SEEK_CUR)
            elif ext == ".png":
                if fh.read(8) == b"\x89PNG\r\n\x1a\n":
                    while True:
                        hdr = fh.read(8)
                        if len(hdr) < 8:
                            break
                        length = struct.unpack(">I", hdr[0:4])[0]
                        ctype = hdr[4:8]
                        if ctype in (b"eXIf", b"tEXt", b"iTXt", b"zTXt"):
                            flags.append(ctype.decode("ascii", errors="ignore"))
                        if ctype == b"IEND":
                            break
                        fh.seek(length + 4, os.SEEK_CUR)
            elif ext == ".webp":
                sig = fh.read(12)
                if len(sig) == 12 and sig[:4] == b"RIFF" and sig[8:12] == b"WEBP":
                    while True:
                        hdr = fh.read(8)
                        if len(hdr) < 8:
                            break
                        ctype = hdr[0:4]
                        length = struct.unpack("<I", hdr[4:8])[0]
                        if ctype in (b"EXIF", b"XMP "):
                            flags.append(ctype.decode("ascii", errors="ignore").strip())
                        fh.seek(length + (length % 2), os.SEEK_CUR)
    except OSError:
        return {"chunks": []}
    return {"chunks": sorted(set(flags))}


def read_image_metadata(path: Path | str, *, _raw_svg: bytes | None = None) -> dict:
    """Read structured image metadata (EXIF, XP UTF-16LE, PNG text, XMP, SVG DC) without modifying the file."""
    p = Path(path)
    ext = p.suffix.lower()
    result: dict = {
        "author": "",
        "copyright": "",
        "author_source": "",
        "copyright_source": "",
        "width": None,
        "height": None,
        "format": ext.lstrip(".").upper(),
        "exif": [],
        "text_fields": [],
        "has_gps": False,
        "error": "",
    }
    try:
        if ext == ".svg":
            if _raw_svg is None and p.stat().st_size > MAX_SVG_BYTES:
                raise ValueError("SVG exceeds 10 MiB limit")
            svg = ET.fromstring(_raw_svg if _raw_svg is not None else p.read_bytes())
            if svg.tag.split("}")[-1] != "svg":
                raise ValueError("File root element is not <svg>")
            viewbox = re.split(r"[\s,]+", (svg.get("viewBox") or "").strip())
            for key, idx in (("width", 2), ("height", 3)):
                raw_dim = (svg.get(key) or "").strip()
                m = re.fullmatch(r"([\d.]+)(?:px)?", raw_dim)
                if m:
                    val = float(m.group(1))
                    result[key] = int(val) if val.is_integer() else val
                elif len(viewbox) == 4:
                    try:
                        val = float(viewbox[idx])
                        result[key] = int(val) if val.is_integer() else val
                    except ValueError:
                        pass
            result["format"] = "SVG"
            _read_dc_fields(svg, result, "SVG metadata")
            return result

        if not HAS_PIL or Image is None:
            return result

        tag_names = (ExifTags.TAGS or {}) if ExifTags is not None else {}
        with Image.open(p) as img:
            result["width"] = img.width
            result["height"] = img.height
            result["format"] = img.format or result["format"]
            info = img.info or {}
            exif = img.getexif()
            if exif:
                for tag_id, value in exif.items():
                    t_name = str(tag_names.get(tag_id, tag_id))
                    if tag_id == 34853 or "GPS" in t_name.upper():
                        result["has_gps"] = True
                    if isinstance(value, bytes) and tag_id not in XP_EXIF_TAGS:
                        text = f"binary ({len(value)} bytes)"
                    else:
                        text = decode_exif_text(value, utf16=(tag_id in XP_EXIF_TAGS))
                    result["exif"].append({"tag": int(tag_id), "name": t_name, "value": text})
                for field, tag_ids in (("author", (40093, 315)), ("copyright", (33432, 40092))):
                    for tid in tag_ids:
                        text = decode_exif_text(exif.get(tid), utf16=(tid in XP_EXIF_TAGS))
                        if text:
                            result[field] = text
                            result[f"{field}_source"] = f"EXIF {tag_names.get(tid, tid)} ({tid})"
                            break

            for key, value in info.items():
                norm_k = str(key).strip().lower()
                if norm_k not in TEXT_INFO_KEYS:
                    continue
                text = decode_exif_text(value)
                result["text_fields"].append({"name": str(key), "value": text})
                field = (
                    "author" if norm_k in ("author", "artist", "creator")
                    else ("copyright" if norm_k in ("copyright", "rights") else None)
                )
                if field and text and not result[field]:
                    result[field] = text
                    result[f"{field}_source"] = f"Info {key}"

            xmp = info.get("xmp") or info.get("XML:com.adobe.xmp")
            if isinstance(xmp, (str, bytes)) and len(xmp) <= MAX_XMP_BYTES:
                try:
                    tree = ET.fromstring(xmp)
                    _read_dc_fields(tree, result, "XMP")
                except ET.ParseError:
                    pass
    except Exception as exc:
        result["error"] = str(exc)
    return result


def inspect_image(path: Path, root: Path) -> dict:
    """Inspect a single image file for EXIF/GPS/XMP/SVG metadata and copyright signatures."""
    rel = path.relative_to(root).as_posix()
    size = path.stat().st_size
    ext = path.suffix.lower()
    raw_svg = None
    if ext == ".svg" and size <= MAX_SVG_BYTES:
        try:
            raw_svg = path.read_bytes()
        except OSError:
            raw_svg = None
    probe = _probe_stdlib_metadata(path, raw_svg=raw_svg)
    deep = read_image_metadata(path, _raw_svg=raw_svg)
    tags: dict[str, str] = {}
    for entry in deep["exif"]:
        val = str(entry["value"]).strip()
        if val and len(val) <= 160:
            tags[str(entry["name"])] = val
    has_gps = bool(deep["has_gps"])
    has_copyright = bool(deep["author"] or deep["copyright"])
    has_meta = bool(probe["chunks"] or tags or has_gps or has_copyright or deep["text_fields"])
    return {
        "rel_path": rel,
        "name": path.name,
        "ext": ext,
        "format": deep["format"],
        "size_kb": round(size / 1024.0, 1),
        "width": deep["width"] or 0,
        "height": deep["height"] or 0,
        "chunks": probe["chunks"],
        "tags": tags,
        "exif_entries": deep["exif"][:60],
        "text_fields": deep["text_fields"][:30],
        "author": deep["author"],
        "copyright": deep["copyright"],
        "author_source": deep["author_source"],
        "copyright_source": deep["copyright_source"],
        "has_copyright": has_copyright,
        "has_gps": has_gps,
        "has_metadata": has_meta,
        "strippable": ext in RASTER_EXTS,
        "error": deep["error"],
    }


def scan_directory(target_dir: Path | str, *, max_files: int = 1000, exclude_prefix: str = "") -> dict:
    """Scan a target repository or folder for images and report EXIF/metadata & copyright status."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    limit = max(1, int(max_files))
    all_paths = tool_runtime.iter_repo_files(
        root,
        skip_dirs=SKIP_DIRS,
        skip_hidden_dirs=True,
        exts=IMAGE_EXTS,
        exclude_prefixes=(exclude_prefix,) if exclude_prefix else None,
    )
    truncated = len(all_paths) > limit
    paths = all_paths[:limit]
    if len(paths) >= 12:
        workers = min(16, (os.cpu_count() or 4) + 2)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            items = list(pool.map(lambda p: inspect_image(p, root), paths))
    else:
        items = [inspect_image(p, root) for p in paths]
    with_meta = sum(1 for x in items if x["has_metadata"])
    with_gps = sum(1 for x in items if x["has_gps"])
    with_copy = sum(1 for x in items if x["has_copyright"])
    return {
        "ok": True,
        "target_dir": str(root),
        "has_pil": HAS_PIL,
        "total": len(items),
        "with_metadata": with_meta,
        "with_gps": with_gps,
        "with_copyright": with_copy,
        "without_copyright": len(items) - with_copy,
        "clean": len(items) - with_meta,
        "truncated": truncated,
        "items": items,
    }


def strip_image_metadata(
    target_dir: Path | str,
    rel_paths: list[str],
    *,
    preserve_copyright: bool = False,
) -> dict:
    """Safely strip EXIF/XMP metadata from selected raster images with automatic backup."""
    if not HAS_PIL or Image is None:
        raise RuntimeError("Pillow (PIL) is required to strip image metadata. Install with: pip install Pillow")
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
    backup_rel = f".azu-backups/exif_strip_{ts}"
    def _strip_one(pair: tuple[Path, str]) -> tuple[str, str]:
        src, canon_rel = pair
        ext = src.suffix.lower()
        if ext not in RASTER_EXTS:
            return ("readonly", canon_rel) if ext in IMAGE_EXTS else ("ignore", canon_rel)
        with Image.open(src) as img:
            if getattr(img, "is_animated", False) and int(getattr(img, "n_frames", 1) or 1) > 1:
                return ("readonly", canon_rel)

            orig_info = dict(img.info or {})
            fmt = (img.format or ("JPEG" if ext in (".jpg", ".jpeg") else ext.lstrip(".").upper())).upper()
            kept_exif_bytes = b""
            kept_pnginfo = None
            if preserve_copyright:
                orig_exif = img.getexif()
                kept = Image.Exif()
                for tid in COPYRIGHT_EXIF_TAGS:
                    if tid in orig_exif and orig_exif.get(tid) is not None:
                        kept[tid] = orig_exif[tid]
                if len(kept):
                    kept_exif_bytes = kept.tobytes()
                if fmt == "PNG" and PngImagePlugin is not None:
                    pi = PngImagePlugin.PngInfo()
                    has_pi = False
                    for k, v in orig_info.items():
                        if str(k).strip().lower() in PNG_COPYRIGHT_KEYS:
                            txt = decode_exif_text(v)
                            if txt:
                                pi.add_text(str(k), txt)
                                has_pi = True
                    if has_pi:
                        kept_pnginfo = pi

            # Bake EXIF Orientation into pixels before dropping EXIF tag 274
            transposed = ImageOps.exif_transpose(img) if ImageOps is not None else img
            if fmt == "JPEG":
                work = transposed.convert("RGB")
            elif transposed.mode == "P" and "transparency" in orig_info:
                work = transposed.convert("RGBA")
            else:
                work = transposed

            # Fast C-level buffer copy (~50x faster than putdata(list(getdata())))
            clean = Image.frombytes(work.mode, work.size, work.tobytes())
            if work.mode == "P":
                pal = work.getpalette()
                if pal:
                    clean.putpalette(pal)

        b_dst = root / backup_rel / canon_rel
        b_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, b_dst)

        save_kwargs: dict = {"quality": 95} if fmt in ("JPEG", "WEBP") else {}
        if kept_exif_bytes and fmt in ("JPEG", "WEBP", "PNG"):
            save_kwargs["exif"] = kept_exif_bytes
        if kept_pnginfo is not None and fmt == "PNG":
            save_kwargs["pnginfo"] = kept_pnginfo
        clean.save(src, format=fmt, **save_kwargs)
        return ("stripped", canon_rel)

    seen_canon: set[str] = set()
    targets: list[tuple[Path, str]] = []
    for raw_rel in rel_paths:
        src = (root / str(raw_rel).replace("\\", "/")).resolve()
        if not src.is_relative_to(root) or not src.is_file():
            continue
        canon_rel = src.relative_to(root).as_posix()
        if canon_rel in seen_canon:
            continue
        seen_canon.add(canon_rel)
        targets.append((src, canon_rel))
    if len(targets) >= 4:
        workers = min(8, os.cpu_count() or 4)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = list(pool.map(_strip_one, targets))
    else:
        outcomes = [_strip_one(pair) for pair in targets]

    stripped = [r for kind, r in outcomes if kind == "stripped"]
    skipped_readonly = [r for kind, r in outcomes if kind == "readonly"]

    if stripped:
        tool_runtime.finalize_azu_backup(root, r"^exif_strip_\d{8}_\d{6}(?:_\d+)?$", keep=10)

    return {
        "ok": True,
        "stripped": stripped,
        "skipped_readonly": skipped_readonly,
        "preserve_copyright": preserve_copyright,
        "count": len(stripped),
        "backup_dir": backup_rel if stripped else "",
    }


def resolve_preview_bytes(target_dir: str, rel_path: str) -> tuple[bytes, str, bool]:
    """Read image bytes safely for inline GUI preview (returns bytes, mime, is_svg)."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError("Target directory not found")
    clean = str(rel_path or "").replace("\\", "/").strip()
    if not clean or clean.startswith("/"):
        raise ValueError("Invalid relative image path")
    return tool_runtime.read_safe_image(root / clean, root, allowed_exts=IMAGE_EXTS, max_bytes=MAX_PREVIEW_BYTES)


def send_exif_preview(handler, qs: dict) -> None:
    """Send image preview HTTP response using shared tool_runtime.send_safe_image."""
    root_str = (qs.get("root") or [""])[0]
    rel_str = (qs.get("rel") or [""])[0]
    data, ctype, is_svg = resolve_preview_bytes(root_str, rel_str)
    tool_runtime.send_safe_image(handler, data, ctype, is_svg=is_svg)


def handle_exif_post(sub_path: str, body: dict) -> dict | None:
    if sub_path == "/api/exif/scan":
        raw_max = body.get("max_files")
        max_files = 1000 if raw_max is None or raw_max == "" else int(raw_max)
        return scan_directory(body.get("target_dir") or str(WF_ROOT), max_files=max_files)
    if sub_path == "/api/exif/strip":
        return strip_image_metadata(
            body.get("target_dir") or "",
            list(body.get("rel_paths") or []),
            preserve_copyright=bool(body.get("preserve_copyright", False)),
        )
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Cross-repository EXIF, XMP, SVG & Copyright Inspector")
    parser.add_argument("target", nargs="?", default="", help="Optional image file or folder for CLI inspection")
    parser.add_argument("--strip", action="store_true", help="Strip metadata from images with metadata in CLI mode")
    parser.add_argument("--preserve-copyright", action="store_true", help="Keep author/copyright EXIF tags when stripping")
    parser.add_argument("--json", action="store_true", help="Output JSON report in CLI mode")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Default folder to scan in GUI mode")
    parser.add_argument("--port", type=int, default=8778, help="Port to bind in GUI mode")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)

    if args.target:
        t_path = Path(args.target).expanduser().resolve()
        if t_path.is_file():
            strip_res = None
            if args.strip:
                try:
                    strip_res = strip_image_metadata(
                        t_path.parent, [t_path.name], preserve_copyright=args.preserve_copyright
                    )
                except RuntimeError as exc:
                    print(str(exc), file=sys.stderr)
                    return 2
            info = inspect_image(t_path, t_path.parent)
            if strip_res is not None:
                info["strip_result"] = strip_res
            if args.json:
                print(json.dumps(info, ensure_ascii=False, indent=2))
            else:
                print(f"{info['name']} ({info['format']} {info['width']}x{info['height']}, {info['size_kb']} KB)")
                print(f"  Author:    {info['author'] or '(none)'}" + (f" [{info['author_source']}]" if info["author_source"] else ""))
                print(f"  Copyright: {info['copyright'] or '(none)'}" + (f" [{info['copyright_source']}]" if info["copyright_source"] else ""))
                if info["has_gps"]:
                    print("  GPS:       PRESENT")
                if strip_res is not None and strip_res["count"]:
                    print(f"  Stripped:  yes (Backup: {strip_res['backup_dir']})")
            return 0
        if not t_path.is_dir():
            print(f"Path not found: {t_path}", file=sys.stderr)
            return 2
        res = scan_directory(t_path)
        if args.strip:
            targets = [x["rel_path"] for x in res["items"] if x["has_metadata"] and x["strippable"]]
            if targets:
                try:
                    res["strip_result"] = strip_image_metadata(
                        t_path, targets, preserve_copyright=args.preserve_copyright
                    )
                except RuntimeError as exc:
                    print(str(exc), file=sys.stderr)
                    return 2
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(
                f"Scanned {res['total']} image(s) in {res['target_dir']} | "
                f"meta={res['with_metadata']} signed={res['with_copyright']} gps={res['with_gps']} clean={res['clean']}"
            )
            if "strip_result" in res:
                sr = res["strip_result"]
                print(f"Stripped {sr['count']} image(s) (Backup: {sr['backup_dir']})")
        return 0

    def _on_get(path, qs):
        if path == "/api/exif/default-root":
            return (200, {"ok": True, "target_dir": str(args.root.expanduser().resolve()), "has_pil": HAS_PIL})
        if path == "/api/exif/preview":
            try:
                data, ctype, is_svg = resolve_preview_bytes((qs.get("root") or [""])[0], (qs.get("rel") or [""])[0])
                extra = {"Content-Security-Policy": "default-src 'none'; sandbox"} if is_svg else None
                return (200, data, ctype, extra)
            except FileNotFoundError as exc:
                return (404, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return (400, {"ok": False, "error": str(exc)})
        return None

    def _on_post(path, body):
        res = handle_exif_post(path, body)
        return (200, res) if res is not None else None

    return tool_runtime.serve_tool(
        TOOLS_DIR / "exif_inspector.html",
        root_dir=WF_ROOT,
        title="EXIF & Copyright Inspector",
        default_port=args.port,
        argv=["--no-open"] if args.no_open else [],
        on_get=_on_get,
        on_post=_on_post,
        guide_path=TOOLS_DIR / "guides" / "exif_inspector.md",
        version_targets={"tool": ["tools/exif_inspector.py", "tools/exif_inspector.html"]},
    )


if __name__ == "__main__":
    raise SystemExit(main())
