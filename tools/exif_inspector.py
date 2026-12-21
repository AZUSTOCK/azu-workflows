"""Cross-repository EXIF, XMP, SVG & copyright signature inspector with safe strip (stdlib-first)."""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
import json
from pathlib import Path
import re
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
META_BACKUP_REL = ".azu-backups/exif_meta_backups.json"
PNG_NON_TEXT_INFO_KEYS = frozenset(("exif", "icc_profile", "transparency", "gamma", "chromaticity", "dpi", "aspect", "srgb", "jfif", "jfif_version", "jfif_unit", "jfif_density", "photoshop", "adobe", "adobe_transform", "progression", "progressive", "loop", "duration", "background", "compression"))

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
    text = str(value).rstrip("\x00").replace("\x00", " / ").strip()
    if any(0x80 <= ord(ch) <= 0xFF for ch in text):
        try:
            recovered = text.encode("latin-1").decode("utf-8")
            if recovered != text:
                text = recovered
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return text[:8192]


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
                    candidates = []
                    for tid in tag_ids:
                        text = decode_exif_text(exif.get(tid), utf16=(tid in XP_EXIF_TAGS))
                        if text:
                            candidates.append((tid, text))
                    if candidates:
                        chosen_tid, chosen_text = candidates[0]
                        if (
                            field == "copyright"
                            and len(candidates) > 1
                            and ("??" in chosen_text or " ? " in chosen_text)
                            and "??" not in candidates[1][1]
                        ):
                            chosen_tid, chosen_text = candidates[1]
                        result[field] = chosen_text
                        result[f"{field}_source"] = f"EXIF {tag_names.get(chosen_tid, chosen_tid)} ({chosen_tid})"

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
    backup_entries = _load_meta_backups(root)
    for it in items:
        it["has_backup"] = it["rel_path"] in backup_entries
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
        "backup_count": len(backup_entries),
        "truncated": truncated,
        "items": items,
    }



SVG_NS = "http://www.w3.org/2000/svg"
RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
DC_NS = "http://purl.org/dc/elements/1.1/"
CC_NS = "http://creativecommons.org/ns#"


def _normalize_owner_tokens(author: str, aliases: list[str] | str | None = None) -> list[str]:
    """Normalize configured owner author name and aliases for case-insensitive matching."""
    raw: list[str] = []
    if author and str(author).strip():
        raw.append(str(author).strip())
    if isinstance(aliases, str):
        raw.extend(part.strip() for part in re.split(r"[,;\n]+", aliases) if part.strip())
    elif isinstance(aliases, (list, tuple)):
        raw.extend(str(part).strip() for part in aliases if str(part).strip())
    seen: set[str] = set()
    out: list[str] = []
    for tok in raw:
        norm = re.sub(r"\s+", " ", tok).casefold()
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def classify_ownership(
    existing_author: str,
    existing_copyright: str,
    *,
    owner_author: str = "",
    owner_aliases: list[str] | str | None = None,
) -> str:
    """Classify image ownership as 'unclaimed', 'mine', or 'third_party'."""
    ex_a = re.sub(r"\s+", " ", str(existing_author or "")).strip().casefold()
    ex_c = re.sub(r"\s+", " ", str(existing_copyright or "")).strip().casefold()
    if not ex_a and not ex_c:
        return "unclaimed"
    tokens = _normalize_owner_tokens(owner_author, owner_aliases)
    if not tokens:
        return "third_party"
    haystack = f"{ex_a} {ex_c}".strip()
    for tok in tokens:
        if tok == ex_a or tok == ex_c:
            return "mine"
        esc = re.escape(tok)
        left = r"(?<![0-9a-z_])" if tok[0].isascii() and (tok[0].isalnum() or tok[0] == "_") else ""
        right = r"(?![0-9a-z_])" if tok[-1].isascii() and (tok[-1].isalnum() or tok[-1] == "_") else ""
        if re.search(f"{left}{esc}{right}", haystack):
            return "mine"
    return "third_party"


def _resolve_copyright_text(template: str, author: str) -> str:
    text = str(template or "").strip()
    if not text:
        return ""
    year = str(datetime.now().year)
    return text.replace("{year}", year).replace("{author}", author).strip()


def _write_svg_metadata(path: Path, author: str, copyright_text: str) -> None:
    """Inject or update Dublin Core dc:creator and dc:rights inside an SVG <metadata> block."""
    if path.stat().st_size > MAX_SVG_BYTES:
        raise ValueError("SVG exceeds 10 MiB limit")
    raw_bytes = path.read_bytes()
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("rdf", RDF_NS)
    ET.register_namespace("dc", DC_NS)
    ET.register_namespace("cc", CC_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")

    root = ET.fromstring(raw_bytes)
    if root.tag.split("}")[-1] != "svg":
        raise ValueError("File root element is not <svg>")

    ns_prefix = f"{{{SVG_NS}}}" if root.tag.startswith(f"{{{SVG_NS}}}") else ""
    meta_tag = f"{ns_prefix}metadata"
    meta_el = root.find(meta_tag)
    if meta_el is None:
        meta_el = root.find("metadata")
    if meta_el is None:
        meta_el = ET.Element(meta_tag)
        root.insert(0, meta_el)

    rdf_tag = f"{{{RDF_NS}}}RDF"
    rdf_el = meta_el.find(rdf_tag)
    if rdf_el is None:
        rdf_el = ET.SubElement(meta_el, rdf_tag)

    work_tag = f"{{{CC_NS}}}Work"
    work_el = rdf_el.find(work_tag)
    if work_el is None:
        work_el = ET.SubElement(rdf_el, work_tag, {f"{{{RDF_NS}}}about": ""})

    def _set_dc_agent(dc_local: str, value: str) -> None:
        if not value:
            return
        dc_tag = f"{{{DC_NS}}}{dc_local}"
        # Remove any legacy flat <dc:creator>/<dc:rights> directly under <metadata>
        for stale in list(meta_el.findall(dc_tag)):
            meta_el.remove(stale)
        el = work_el.find(dc_tag)
        if el is None:
            el = ET.SubElement(work_el, dc_tag)
        else:
            el.clear()
        agent = ET.SubElement(el, f"{{{CC_NS}}}Agent")
        title = ET.SubElement(agent, f"{{{DC_NS}}}title")
        title.text = value

    _set_dc_agent("creator", author)
    _set_dc_agent("rights", copyright_text)

    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=raw_bytes.lstrip().startswith(b"<?xml"))
    if not xml_bytes.endswith(b"\n"):
        xml_bytes += b"\n"
    path.write_bytes(xml_bytes)


def _add_png_text(pi, key: str, value: str) -> None:
    """Add a PNG text chunk using tEXt for ASCII and iTXt for Unicode values."""
    k = str(key)
    v = str(value)
    if v.isascii():
        pi.add_text(k, v)
    else:
        pi.add_itxt(k, v)


def _write_raster_metadata(src: Path, author: str, copyright_text: str) -> bool:
    """Write author/copyright metadata into JPEG, WebP, or PNG via Pillow. Returns False if skipped."""
    if not HAS_PIL or Image is None:
        return False
    ext = src.suffix.lower()
    with Image.open(src) as img:
        if getattr(img, "is_animated", False) and int(getattr(img, "n_frames", 1) or 1) > 1:
            return False
        orig_info = dict(img.info or {})
        fmt = (img.format or ("JPEG" if ext in (".jpg", ".jpeg") else ext.lstrip(".").upper())).upper()
        exif = img.getexif()
        if author:
            exif[315] = author.encode("utf-8")
            exif[40093] = (author + "\x00").encode("utf-16le")
        if copyright_text:
            exif[33432] = copyright_text.encode("utf-8")
            exif[40092] = (copyright_text + "\x00").encode("utf-16le")
        exif_bytes = exif.tobytes()

        pnginfo = None
        if fmt == "PNG" and PngImagePlugin is not None:
            pi = PngImagePlugin.PngInfo()
            for k, v in orig_info.items():
                norm_k = str(k).strip().lower()
                if norm_k in ("author", "copyright"):
                    continue
                if isinstance(v, str):
                    _add_png_text(pi, str(k), v)
            if author:
                _add_png_text(pi, "Author", author)
            if copyright_text:
                _add_png_text(pi, "Copyright", copyright_text)
            pnginfo = pi

        work = img.copy()

    save_kwargs: dict = {}
    if fmt in ("JPEG", "WEBP"):
        save_kwargs["quality"] = 95
        if fmt == "JPEG" and work.mode not in ("RGB", "L", "CMYK"):
            work = work.convert("RGB")
    if orig_info.get("icc_profile"):
        save_kwargs["icc_profile"] = orig_info["icc_profile"]
    if exif_bytes and fmt in ("JPEG", "WEBP", "PNG"):
        save_kwargs["exif"] = exif_bytes
    if pnginfo is not None and fmt == "PNG":
        save_kwargs["pnginfo"] = pnginfo
    work.save(src, format=fmt, **save_kwargs)
    return True


def _meta_backup_path(root: Path) -> Path:
    return root / META_BACKUP_REL


def _load_meta_backups(root: Path) -> dict[str, dict]:
    """Load per-image metadata-only backup entries from .azu-backups/exif_meta_backups.json."""
    bp = _meta_backup_path(root)
    if not bp.is_file():
        return {}
    try:
        data = json.loads(bp.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {}
    entries = data.get("entries") if isinstance(data, dict) else None
    if isinstance(entries, dict):
        return {str(k): v for k, v in entries.items() if isinstance(v, dict)}
    return {}


def _save_meta_backups(root: Path, entries: dict[str, dict]) -> str:
    """Atomically persist per-image metadata-only backups (removes file when empty)."""
    bp = _meta_backup_path(root)
    if not entries:
        try:
            if bp.is_file():
                bp.unlink()
        except OSError:
            pass
        return ""
    tool_runtime.atomic_write_json(bp, {"version": 1, "entries": entries})
    tool_runtime.finalize_azu_backup(root)
    return META_BACKUP_REL


def _merge_meta_backups(root: Path, captured: dict[str, dict]) -> str:
    """Merge newly captured metadata snapshots into .azu-backups/exif_meta_backups.json."""
    if not captured:
        return ""
    existing = _load_meta_backups(root)
    existing.update(captured)
    return _save_meta_backups(root, existing)


def _resolve_unique_targets(root: Path, rel_paths: list[str]) -> list[tuple[Path, str]]:
    """Resolve safe, existing, deduplicated (abs_path, canon_rel) pairs under root."""
    seen: set[str] = set()
    targets: list[tuple[Path, str]] = []
    for raw_rel in rel_paths:
        src = (root / str(raw_rel).replace("\\", "/")).resolve()
        if not src.is_relative_to(root) or not src.is_file():
            continue
        canon_rel = src.relative_to(root).as_posix()
        if canon_rel in seen:
            continue
        seen.add(canon_rel)
        targets.append((src, canon_rel))
    return targets


def _capture_metadata_backup(src: Path, canon_rel: str, op: str) -> dict:
    """Capture EXIF/PNG-text/SVG-metadata only (no pixel copy) for a single image."""
    meta = read_image_metadata(src)
    ext = src.suffix.lower()
    raw_exif_b64 = ""
    raw_png_text: dict[str, str] = {}
    raw_svg_metadata = ""

    if ext == ".svg":
        try:
            if src.stat().st_size <= MAX_SVG_BYTES:
                svg_txt = src.read_text(encoding="utf-8", errors="replace")
                m = re.search(r"<metadata\b[^>]*>.*?</metadata>", svg_txt, flags=re.IGNORECASE | re.DOTALL)
                if m:
                    raw_svg_metadata = m.group(0)
        except OSError:
            raw_svg_metadata = ""
    elif HAS_PIL and Image is not None and ext in RASTER_EXTS:
        try:
            with Image.open(src) as img:
                orig_info = dict(img.info or {})
                raw_exif = orig_info.get("exif")
                if not isinstance(raw_exif, (bytes, bytearray)) or not raw_exif:
                    ex = img.getexif()
                    if len(ex):
                        raw_exif = ex.tobytes()
                if isinstance(raw_exif, (bytes, bytearray)) and raw_exif:
                    raw_exif_b64 = base64.b64encode(bytes(raw_exif)).decode("ascii")
                if ext == ".png":
                    for k, v in orig_info.items():
                        kl = str(k).strip().lower()
                        if kl in PNG_NON_TEXT_INFO_KEYS:
                            continue
                        if isinstance(v, (str, bytes)):
                            val = decode_exif_text(v)
                            if val:
                                raw_png_text[str(k)] = val
        except (OSError, ValueError):
            raw_exif_b64 = ""

    exif_list = list(meta.get("exif") or [])
    text_list = list(meta.get("text_fields") or [])
    has_meta = bool(exif_list or text_list or meta.get("author") or meta.get("copyright") or meta.get("has_gps"))
    return {
        "rel_path": canon_rel,
        "ext": ext,
        "op": op,
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "author": meta.get("author", ""),
        "copyright": meta.get("copyright", ""),
        "has_gps": bool(meta.get("has_gps", False)),
        "has_metadata": has_meta,
        "tags": [str(x.get("name") or x.get("tag")) for x in exif_list],
        "exif_entries": exif_list,
        "text_fields": text_list,
        "raw_exif_b64": raw_exif_b64,
        "raw_png_text": raw_png_text,
        "raw_svg_metadata": raw_svg_metadata,
    }


def _restore_metadata_from_backup(src: Path, entry: dict) -> bool:
    """Restore backed-up EXIF / PNG text / SVG metadata onto an existing image file."""
    ext = src.suffix.lower()
    if ext == ".svg":
        if src.stat().st_size > MAX_SVG_BYTES:
            raise ValueError("SVG exceeds 10 MiB limit")
        svg_txt = src.read_text(encoding="utf-8", errors="replace")
        cleaned = re.sub(r"\s*<metadata\b[^>]*>.*?</metadata>\s*", "\n", svg_txt, count=1, flags=re.IGNORECASE | re.DOTALL)
        raw_meta = str(entry.get("raw_svg_metadata") or "").strip()
        if raw_meta:
            m = re.search(r"<svg\b[^>]*>", cleaned, flags=re.IGNORECASE)
            if m:
                pos = m.end()
                cleaned = cleaned[:pos] + "\n" + raw_meta + cleaned[pos:]
            else:
                cleaned = raw_meta + "\n" + cleaned
        src.write_text(cleaned, encoding="utf-8")
        return True

    if not HAS_PIL or Image is None or ext not in RASTER_EXTS:
        return False

    raw_exif_b64 = str(entry.get("raw_exif_b64") or "").strip()
    raw_exif_bytes = base64.b64decode(raw_exif_b64) if raw_exif_b64 else b""
    raw_png_text = entry.get("raw_png_text") if isinstance(entry.get("raw_png_text"), dict) else {}

    with Image.open(src) as img:
        if getattr(img, "is_animated", False) and int(getattr(img, "n_frames", 1) or 1) > 1:
            return False
        fmt = (img.format or ("JPEG" if ext in (".jpg", ".jpeg") else ext.lstrip(".").upper())).upper()
        orig_info = dict(img.info or {})
        img.load()
        if fmt == "JPEG":
            work = img.convert("RGB")
        elif img.mode == "P" and "transparency" in orig_info:
            work = img.convert("RGBA")
        else:
            work = img.copy()

    save_kwargs: dict = {"quality": 95} if fmt in ("JPEG", "WEBP") else {}
    if orig_info.get("icc_profile"):
        save_kwargs["icc_profile"] = orig_info["icc_profile"]
    if raw_exif_bytes and fmt in ("JPEG", "WEBP", "PNG"):
        save_kwargs["exif"] = raw_exif_bytes
    if fmt == "PNG" and PngImagePlugin is not None and raw_png_text:
        pi = PngImagePlugin.PngInfo()
        for k, v in raw_png_text.items():
            _add_png_text(pi, str(k), str(v))
        save_kwargs["pnginfo"] = pi
    work.save(src, format=fmt, **save_kwargs)
    return True


def list_metadata_backups(target_dir: Path | str) -> dict:
    """List all per-image metadata-only backups stored in target_dir."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    entries = _load_meta_backups(root)
    items: list[dict] = []
    for rel in sorted(entries.keys()):
        e = entries[rel]
        src = (root / rel).resolve()
        exists = src.is_relative_to(root) and src.is_file()
        items.append({
            "rel_path": rel,
            "ext": str(e.get("ext") or Path(rel).suffix.lower()),
            "op": str(e.get("op") or ""),
            "saved_at": str(e.get("saved_at") or ""),
            "author": str(e.get("author") or ""),
            "copyright": str(e.get("copyright") or ""),
            "has_gps": bool(e.get("has_gps", False)),
            "has_metadata": bool(e.get("has_metadata", False)),
            "tag_count": len(e.get("exif_entries") or []),
            "text_count": len(e.get("text_fields") or []),
            "exists": exists,
        })
    return {
        "ok": True,
        "backup_file": META_BACKUP_REL if items else "",
        "count": len(items),
        "items": items,
    }


def compare_metadata_backup(target_dir: Path | str, rel_path: str) -> dict:
    """Compare a stored metadata backup against the current image file's live metadata."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    clean_rel = str(rel_path or "").replace("\\", "/").strip().lstrip("/")
    entries = _load_meta_backups(root)
    entry = entries.get(clean_rel)
    if not entry:
        raise FileNotFoundError(f"No metadata backup found for: {clean_rel}")

    src = (root / clean_rel).resolve()
    exists = src.is_relative_to(root) and src.is_file()
    cur = read_image_metadata(src) if exists else {
        "author": "", "copyright": "", "has_gps": False,
        "exif": [], "text_fields": [],
    }

    diffs: list[dict] = []
    def _push_diff(field: str, label: str, b_val: str, c_val: str) -> None:
        b_s = str(b_val or "").strip()
        c_s = str(c_val or "").strip()
        if b_s == c_s:
            st = "same"
        elif b_s and not c_s:
            st = "removed"
        elif not b_s and c_s:
            st = "added"
        else:
            st = "changed"
        diffs.append({"field": field, "label": label, "backup": b_s, "current": c_s, "status": st})

    _push_diff("author", "Author", entry.get("author", ""), cur.get("author", ""))
    _push_diff("copyright", "Copyright", entry.get("copyright", ""), cur.get("copyright", ""))
    _push_diff("gps", "GPS", "Yes" if entry.get("has_gps") else "", "Yes" if cur.get("has_gps") else "")

    b_exif = {str(x.get("name") or x.get("tag") or x.get("id")): str(x.get("value") or "") for x in (entry.get("exif_entries") or [])}
    c_exif = {str(x.get("name") or x.get("tag")): str(x.get("value") or "") for x in (cur.get("exif") or [])}
    for k in sorted(set(b_exif.keys()) | set(c_exif.keys())):
        _push_diff(f"exif:{k}", f"EXIF · {k}", b_exif.get(k, ""), c_exif.get(k, ""))

    b_txt = {str(x.get("name") or ""): str(x.get("value") or "") for x in (entry.get("text_fields") or [])}
    c_txt = {str(x.get("name") or ""): str(x.get("value") or "") for x in (cur.get("text_fields") or [])}
    for k in sorted(set(b_txt.keys()) | set(c_txt.keys())):
        if not k:
            continue
        _push_diff(f"text:{k}", f"Text · {k}", b_txt.get(k, ""), c_txt.get(k, ""))

    has_diff = any(d["status"] != "same" for d in diffs)
    return {
        "ok": True,
        "rel_path": clean_rel,
        "exists": exists,
        "has_diff": has_diff,
        "backup": {
            "saved_at": str(entry.get("saved_at") or ""),
            "op": str(entry.get("op") or ""),
            "author": str(entry.get("author") or ""),
            "copyright": str(entry.get("copyright") or ""),
            "has_gps": bool(entry.get("has_gps", False)),
            "tag_count": len(b_exif),
            "text_count": len(b_txt),
        },
        "current": {
            "author": str(cur.get("author") or ""),
            "copyright": str(cur.get("copyright") or ""),
            "has_gps": bool(cur.get("has_gps", False)),
            "tag_count": len(c_exif),
            "text_count": len(c_txt),
        },
        "diffs": diffs,
    }


def restore_metadata_backups(target_dir: Path | str, rel_paths: list[str]) -> dict:
    """Apply (adopt) stored metadata backups back onto the corresponding image files."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    entries = _load_meta_backups(root)
    restored: list[str] = []
    missing: list[str] = []
    failed: list[str] = []
    seen: set[str] = set()
    for raw_rel in rel_paths:
        clean_rel = str(raw_rel or "").replace("\\", "/").strip().lstrip("/")
        if not clean_rel or clean_rel in seen:
            continue
        seen.add(clean_rel)
        entry = entries.get(clean_rel)
        src = (root / clean_rel).resolve()
        if not entry or not src.is_relative_to(root) or not src.is_file():
            missing.append(clean_rel)
            continue
        try:
            ok = _restore_metadata_from_backup(src, entry)
            if ok:
                restored.append(clean_rel)
            else:
                failed.append(clean_rel)
        except Exception:
            failed.append(clean_rel)
    return {
        "ok": True,
        "restored": restored,
        "missing": missing,
        "failed": failed,
        "count": len(restored),
    }


def delete_metadata_backups(
    target_dir: Path | str,
    rel_paths: list[str] | None = None,
    *,
    delete_all: bool = False,
) -> dict:
    """Delete selected or all per-image metadata-only backups."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    entries = _load_meta_backups(root)
    before = len(entries)
    if delete_all:
        entries = {}
    else:
        for raw_rel in (rel_paths or []):
            clean_rel = str(raw_rel or "").replace("\\", "/").strip().lstrip("/")
            entries.pop(clean_rel, None)
    _save_meta_backups(root, entries)
    return {
        "ok": True,
        "deleted": before - len(entries),
        "remaining": len(entries),
    }


def sign_image_metadata(
    target_dir: Path | str,
    rel_paths: list[str],
    *,
    author: str = "",
    copyright_text: str = "",
    aliases: list[str] | str | None = None,
    allow_update_mine: bool = True,
) -> dict:
    """Safely write author/copyright metadata to unclaimed or owner-matched images (1 metadata-only backup per image)."""
    clean_author = str(author or "").strip()
    raw_copy_tpl = str(copyright_text or "").strip()
    if "{author}" in raw_copy_tpl and not clean_author:
        raise ValueError("Copyright template contains {author}; please provide an author name.")
    resolved_copy = _resolve_copyright_text(raw_copy_tpl, clean_author)
    if not clean_author and not resolved_copy:
        raise ValueError("Author or copyright text is required before signing images.")
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")

    signed: list[str] = []
    skipped_third_party: list[str] = []
    skipped_readonly: list[str] = []
    captured_backups: dict[str, dict] = {}
    for src, canon_rel in _resolve_unique_targets(root, rel_paths):
        ext = src.suffix.lower()
        if ext not in IMAGE_EXTS:
            continue
        meta = read_image_metadata(src)
        ownership = classify_ownership(
            meta.get("author", ""),
            meta.get("copyright", ""),
            owner_author=clean_author,
            owner_aliases=aliases,
        )
        if ownership == "third_party":
            skipped_third_party.append(canon_rel)
            continue
        if ownership == "mine" and not allow_update_mine:
            continue
        if ext != ".svg" and not HAS_PIL:
            skipped_readonly.append(canon_rel)
            continue

        snap = _capture_metadata_backup(src, canon_rel, "sign")
        if ext == ".svg":
            _write_svg_metadata(src, clean_author, resolved_copy)
            captured_backups[canon_rel] = snap
            signed.append(canon_rel)
        else:
            ok = _write_raster_metadata(src, clean_author, resolved_copy)
            if ok:
                captured_backups[canon_rel] = snap
                signed.append(canon_rel)
            else:
                skipped_readonly.append(canon_rel)

    backup_ref = _merge_meta_backups(root, captured_backups)

    return {
        "ok": True,
        "signed": signed,
        "skipped_third_party": skipped_third_party,
        "skipped_readonly": skipped_readonly,
        "count": len(signed),
        "backup_dir": backup_ref,
        "resolved_author": clean_author,
        "resolved_copyright": resolved_copy,
    }


def strip_image_metadata(
    target_dir: Path | str,
    rel_paths: list[str],
    *,
    preserve_copyright: bool = False,
    owner_author: str = "",
    owner_aliases: list[str] | str | None = None,
    protect_third_party: bool = False,
) -> dict:
    """Safely strip EXIF/XMP metadata from selected raster images (1 metadata-only backup per image)."""
    if not HAS_PIL or Image is None:
        raise RuntimeError("Pillow (PIL) is required to strip image metadata. Install with: pip install Pillow")
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")

    def _strip_one(pair: tuple[Path, str]) -> tuple[str, str, dict | None]:
        src, canon_rel = pair
        ext = src.suffix.lower()
        if ext not in RASTER_EXTS:
            return ("readonly", canon_rel, None) if ext in IMAGE_EXTS else ("ignore", canon_rel, None)
        if protect_third_party:
            meta = read_image_metadata(src)
            if classify_ownership(
                meta.get("author", ""),
                meta.get("copyright", ""),
                owner_author=owner_author,
                owner_aliases=owner_aliases,
            ) == "third_party":
                return ("third_party", canon_rel, None)
        snap = _capture_metadata_backup(src, canon_rel, "strip")
        with Image.open(src) as img:
            if getattr(img, "is_animated", False) and int(getattr(img, "n_frames", 1) or 1) > 1:
                return ("readonly", canon_rel, None)

            orig_info = dict(img.info or {})
            fmt = (img.format or ("JPEG" if ext in (".jpg", ".jpeg") else ext.lstrip(".").upper())).upper()
            kept_exif_bytes = b""
            kept_pnginfo = None
            if preserve_copyright:
                orig_exif = img.getexif()
                kept = Image.Exif()
                for tid in COPYRIGHT_EXIF_TAGS:
                    if tid in orig_exif and orig_exif.get(tid) is not None:
                        raw_v = orig_exif[tid]
                        if tid in (315, 33432) and isinstance(raw_v, str):
                            kept[tid] = decode_exif_text(raw_v).encode("utf-8")
                        else:
                            kept[tid] = raw_v
                if len(kept):
                    kept_exif_bytes = kept.tobytes()
                if fmt == "PNG" and PngImagePlugin is not None:
                    pi = PngImagePlugin.PngInfo()
                    has_pi = False
                    for k, v in orig_info.items():
                        if str(k).strip().lower() in PNG_COPYRIGHT_KEYS:
                            txt = decode_exif_text(v)
                            if txt:
                                _add_png_text(pi, str(k), txt)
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

        save_kwargs: dict = {"quality": 95} if fmt in ("JPEG", "WEBP") else {}
        if kept_exif_bytes and fmt in ("JPEG", "WEBP", "PNG"):
            save_kwargs["exif"] = kept_exif_bytes
        if kept_pnginfo is not None and fmt == "PNG":
            save_kwargs["pnginfo"] = kept_pnginfo
        clean.save(src, format=fmt, **save_kwargs)
        return ("stripped", canon_rel, snap)

    targets = _resolve_unique_targets(root, rel_paths)
    if len(targets) >= 4:
        workers = min(8, os.cpu_count() or 4)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = list(pool.map(_strip_one, targets))
    else:
        outcomes = [_strip_one(pair) for pair in targets]

    stripped = [r for kind, r, _ in outcomes if kind == "stripped"]
    skipped_readonly = [r for kind, r, _ in outcomes if kind == "readonly"]
    skipped_third_party = [r for kind, r, _ in outcomes if kind == "third_party"]
    captured_backups = {r: snap for kind, r, snap in outcomes if kind == "stripped" and snap is not None}

    backup_ref = _merge_meta_backups(root, captured_backups)

    return {
        "ok": True,
        "stripped": stripped,
        "skipped_readonly": skipped_readonly,
        "skipped_third_party": skipped_third_party,
        "preserve_copyright": preserve_copyright,
        "count": len(stripped),
        "backup_dir": backup_ref,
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
    try:
        data, ctype, is_svg = resolve_preview_bytes(root_str, rel_str)
    except FileNotFoundError as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=404)
        return
    except ValueError as exc:
        tool_runtime.send_json(handler, {"ok": False, "error": str(exc)}, status=400)
        return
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
            owner_author=str(body.get("owner_author") or ""),
            owner_aliases=body.get("owner_aliases") or "",
            protect_third_party=bool(body.get("protect_third_party", False)),
        )
    if sub_path == "/api/exif/sign":
        return sign_image_metadata(
            body.get("target_dir") or "",
            list(body.get("rel_paths") or []),
            author=str(body.get("author") or ""),
            copyright_text=str(body.get("copyright_text") or ""),
            aliases=body.get("aliases") or "",
            allow_update_mine=bool(body.get("allow_update_mine", True)),
        )
    if sub_path == "/api/exif/backups/list":
        return list_metadata_backups(body.get("target_dir") or str(WF_ROOT))
    if sub_path == "/api/exif/backups/compare":
        return compare_metadata_backup(
            body.get("target_dir") or str(WF_ROOT),
            str(body.get("rel_path") or ""),
        )
    if sub_path == "/api/exif/backups/restore":
        return restore_metadata_backups(
            body.get("target_dir") or str(WF_ROOT),
            list(body.get("rel_paths") or []),
        )
    if sub_path == "/api/exif/backups/delete":
        return delete_metadata_backups(
            body.get("target_dir") or str(WF_ROOT),
            list(body.get("rel_paths") or []),
            delete_all=bool(body.get("delete_all", False)),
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
