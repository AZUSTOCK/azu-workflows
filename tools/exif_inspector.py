"""Cross-repository EXIF & image metadata inspector with optional Pillow deep-read & safe strip (stdlib-first)."""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import shutil
import struct
import sys

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
for _p in (str(WF_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tool_runtime  # noqa: E402

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
SKIP_DIRS = {".git", ".azu-backups", ".backups", ".cache", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}

try:
    from PIL import ExifTags, Image  # type: ignore
    HAS_PIL = True
except Exception:
    ExifTags = None  # type: ignore
    Image = None  # type: ignore
    HAS_PIL = False


def _probe_stdlib_metadata(path: Path) -> dict:
    """Fast pure-stdlib binary scan for EXIF/XMP/text metadata chunks."""
    data = path.read_bytes()
    ext = path.suffix.lower()
    flags: list[str] = []
    if ext in (".jpg", ".jpeg") and data.startswith(b"\xff\xd8"):
        pos = 2
        while pos + 4 <= len(data) and data[pos] == 0xFF:
            marker = data[pos + 1]
            if marker in (0xDA, 0xD9):
                break
            length = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
            seg = data[pos + 4 : pos + 2 + length]
            if marker == 0xE1:
                if seg.startswith(b"Exif\x00\x00"):
                    flags.append("EXIF")
                elif b"http://ns.adobe.com/xap/1.0/" in seg[:64]:
                    flags.append("XMP")
            elif marker == 0xED:
                flags.append("IPTC")
            pos += 2 + max(2, length)
    elif ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        pos = 8
        while pos + 8 <= len(data):
            length = struct.unpack(">I", data[pos : pos + 4])[0]
            ctype = data[pos + 4 : pos + 8]
            if ctype in (b"eXIf", b"tEXt", b"iTXt", b"zTXt"):
                flags.append(ctype.decode("ascii", errors="ignore"))
            if ctype == b"IEND":
                break
            pos += 12 + length
    elif ext == ".webp" and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        pos = 12
        while pos + 8 <= len(data):
            ctype = data[pos : pos + 4]
            length = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
            if ctype in (b"EXIF", b"XMP "):
                flags.append(ctype.decode("ascii", errors="ignore").strip())
            pos += 8 + length + (length % 2)
    return {"chunks": sorted(set(flags))}


def inspect_image(path: Path, root: Path) -> dict:
    """Inspect a single image file for EXIF/GPS/XMP metadata."""
    rel = path.relative_to(root).as_posix()
    size = path.stat().st_size
    probe = _probe_stdlib_metadata(path)
    tags: dict[str, str] = {}
    has_gps = False
    width = 0
    height = 0
    if HAS_PIL and Image is not None:
        try:
            with Image.open(path) as img:
                width, height = img.size
                exif = img.getexif()
                if exif:
                    for tag_id, val in exif.items():
                        name = str((ExifTags.TAGS or {}).get(tag_id, tag_id))
                        if "GPS" in name.upper():
                            has_gps = True
                        text = str(val).strip()
                        if text and len(text) <= 160:
                            tags[name] = text
                    if 34853 in exif:
                        has_gps = True
        except Exception:
            pass
    has_meta = bool(probe["chunks"] or tags or has_gps)
    return {
        "rel_path": rel,
        "name": path.name,
        "ext": path.suffix.lower(),
        "size_kb": round(size / 1024.0, 1),
        "width": width,
        "height": height,
        "chunks": probe["chunks"],
        "tags": tags,
        "has_gps": has_gps,
        "has_metadata": has_meta,
    }


def scan_directory(target_dir: Path | str, *, max_files: int = 500) -> dict:
    """Scan a target repository or folder for images and report EXIF/metadata status."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    items: list[dict] = []
    truncated = False
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
            continue
        if any(part in SKIP_DIRS or part.startswith(".") for part in p.relative_to(root).parts[:-1]):
            continue
        if len(items) >= max_files:
            truncated = True
            break
        items.append(inspect_image(p, root))
    with_meta = sum(1 for x in items if x["has_metadata"])
    with_gps = sum(1 for x in items if x["has_gps"])
    return {
        "ok": True,
        "target_dir": str(root),
        "has_pil": HAS_PIL,
        "total": len(items),
        "with_metadata": with_meta,
        "with_gps": with_gps,
        "clean": len(items) - with_meta,
        "truncated": truncated,
        "items": items,
    }


def strip_image_metadata(target_dir: Path | str, rel_paths: list[str]) -> dict:
    """Safely strip EXIF/XMP metadata from selected images using Pillow with automatic backup."""
    if not HAS_PIL or Image is None:
        raise RuntimeError("Pillow (PIL) is required to strip image metadata. Install with: pip install Pillow")
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
    backup_rel = f".azu-backups/exif_strip_{ts}"
    stripped: list[str] = []
    for rel in rel_paths:
        src = (root / rel).resolve()
        if root not in src.parents or not src.is_file() or src.suffix.lower() not in IMAGE_EXTS:
            continue
        b_dst = root / backup_rel / rel
        b_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, b_dst)
        with Image.open(src) as img:
            clean = Image.new(img.mode, img.size)
            clean.putdata(list(img.getdata()))
            fmt = img.format or ("JPEG" if src.suffix.lower() in (".jpg", ".jpeg") else src.suffix.lstrip(".").upper())
            save_kwargs = {"quality": 95} if fmt.upper() in ("JPEG", "WEBP") else {}
            clean.save(src, format=fmt, **save_kwargs)
        stripped.append(rel)
    return {
        "ok": True,
        "stripped": stripped,
        "count": len(stripped),
        "backup_dir": backup_rel if stripped else "",
    }


def handle_exif_post(sub_path: str, body: dict) -> dict | None:
    if sub_path == "/api/exif/scan":
        return scan_directory(body.get("target_dir") or str(WF_ROOT))
    if sub_path == "/api/exif/strip":
        return strip_image_metadata(body.get("target_dir") or "", list(body.get("rel_paths") or []))
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Cross-repository EXIF & Image Metadata Inspector")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Default folder to scan")
    parser.add_argument("--port", type=int, default=8778, help="Port to bind")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)

    def _on_get(path, _qs):
        if path == "/api/exif/default-root":
            return (200, {"ok": True, "target_dir": str(args.root.expanduser().resolve()), "has_pil": HAS_PIL})
        return None

    def _on_post(path, body):
        res = handle_exif_post(path, body)
        return (200, res) if res is not None else None

    return tool_runtime.serve_tool(
        TOOLS_DIR / "exif_inspector.html",
        root_dir=WF_ROOT,
        title="EXIF Inspector",
        default_port=args.port,
        argv=["--no-open"] if args.no_open else [],
        on_get=_on_get,
        on_post=_on_post,
        guide_path=TOOLS_DIR / "GUIDE.md",
        version_targets={"tool": ["tools/exif_inspector.py", "tools/exif_inspector.html"]},
    )


if __name__ == "__main__":
    raise SystemExit(main())
