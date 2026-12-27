"""Cross-repository multi-threaded WebP batch converter & thumbnail helper (stdlib-first, optional Pillow)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import fnmatch
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import time
from typing import Callable

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import path_utils  # noqa: E402
import tool_runtime  # noqa: E402

try:
    from PIL import Image, ImageOps  # type: ignore
    HAS_PIL = True
except Exception:
    Image = None  # type: ignore
    ImageOps = None  # type: ignore
    HAS_PIL = False

SOURCE_EXTS = {".png", ".jpg", ".jpeg"}
SKIP_DIRS = tool_runtime.DEFAULT_SKIP_DIRS
DEFAULT_MAX_SIZE = (1920, 1920)
DEFAULT_RATIO = 0.8
DEFAULT_QUALITY = 90
DEFAULT_MIN_SCALE_DIM = 300
DEFAULT_SKIP_TOKEN = "_ori"


def build_copyright_exif(
    img,
    *,
    author: str = "",
    artist: str = "",
    copyright_template: str = "",
) -> bytes:
    """Build clean EXIF bytes containing optional author/artist/copyright signature."""
    clean_exif = img.getexif()
    clean_exif.clear()
    author_s = str(author or "").strip()
    artist_s = str(artist or "").strip()
    year = datetime.now().year
    if copyright_template:
        c_text = (
            str(copyright_template)
            .replace("{year}", str(year))
            .replace("{author}", author_s or artist_s)
        )
    elif author_s or artist_s:
        c_text = f"Copyright (c) {year} {author_s or artist_s}. All rights reserved."
    else:
        c_text = ""
    if author_s:
        clean_exif[40093] = (author_s + "\x00").encode("utf-16le")
    if c_text:
        clean_exif[40092] = (c_text + "\x00").encode("utf-16le")
    if artist_s:
        clean_exif[315] = artist_s
    elif author_s and author_s.isascii():
        clean_exif[315] = author_s
    return clean_exif.tobytes() if (author_s or artist_s or c_text) else b""


def _iter_source_images(
    root: Path,
    *,
    exclude_prefix: str = "",
    skip_dirs: set[str] | frozenset[str] | None = None,
) -> list[Path]:
    return tool_runtime.iter_repo_files(
        root,
        skip_dirs=SKIP_DIRS if skip_dirs is None else skip_dirs,
        exts=SOURCE_EXTS,
        exclude_prefixes=(exclude_prefix,) if exclude_prefix else None,
    )


def _normalize_exclude_globs(exclude_globs: str | list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
    if not exclude_globs:
        return ()
    if isinstance(exclude_globs, str):
        raw_items = [p.strip() for chunk in exclude_globs.splitlines() for p in chunk.split(",")]
    else:
        raw_items = [str(p or "").strip() for p in exclude_globs]
    return tuple(p.replace("\\", "/") for p in raw_items if p)


def _matches_exclude_globs(path: Path, globs: tuple[str, ...], *, root: Path | None = None) -> bool:
    if not globs:
        return False
    rel_posix = ""
    if root is not None:
        try:
            rel_posix = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel_posix = ""
    name = path.name
    for pat in globs:
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatchcase(name, pat):
            return True
        if rel_posix:
            if fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatchcase(rel_posix, pat):
                return True
            try:
                if PurePosixPath(rel_posix).match(pat):
                    return True
            except ValueError:
                pass
    return False


def _should_ignore(
    path: Path,
    skip_token: str,
    *,
    root: Path | None = None,
    exclude_globs: str | list[str] | tuple[str, ...] | None = None,
) -> bool:
    norm_globs = _normalize_exclude_globs(exclude_globs)
    if _matches_exclude_globs(path, norm_globs, root=root):
        return True
    if not skip_token:
        return False
    use_ori_rule = skip_token.lower() == DEFAULT_SKIP_TOKEN
    if root is not None:
        try:
            rel = path.resolve().relative_to(root.resolve())
            if use_ori_rule:
                return any(path_utils.is_ori_stem(part) for part in rel.with_suffix("").parts)
            return skip_token in rel.with_suffix("").as_posix()
        except ValueError:
            pass
    if use_ori_rule:
        return path_utils.is_ori_stem(path.stem)
    return skip_token in path.stem


def convert_single_image(
    img_path: str | Path,
    *,
    force_overwrite: bool = False,
    quality: int = DEFAULT_QUALITY,
    max_size: tuple[int, int] = DEFAULT_MAX_SIZE,
    ratio: float = DEFAULT_RATIO,
    skip_token: str = DEFAULT_SKIP_TOKEN,
    exclude_globs: str | list[str] | tuple[str, ...] | None = None,
    author: str = "",
    artist: str = "",
    copyright_template: str = "",
    min_scale_dim: int = DEFAULT_MIN_SCALE_DIM,
    backup_dest: Path | None = None,
    root: Path | None = None,
) -> tuple[str, str, str | None, str | None]:
    """Convert a single PNG/JPG/JPEG image to WebP.

    Returns (status, src_path_str, webp_path_or_none, error_or_none) where status is one of:
    'IGNORE', 'SKIPPED', 'CONVERTED', 'OVERWRITTEN', 'ERROR'.
    """
    src_str = str(img_path)
    src = Path(img_path)
    try:
        if _should_ignore(src, skip_token, root=root, exclude_globs=exclude_globs):
            return ("IGNORE", src_str, None, None)

        webp_path = src.with_suffix(".webp")
        webp_str = str(webp_path)
        existed_before = webp_path.is_file()
        if existed_before and not force_overwrite:
            return ("SKIPPED", src_str, webp_str, None)

        if not HAS_PIL or Image is None:
            return ("ERROR", src_str, None, "Pillow (PIL) is required for WebP conversion. Run: pip install Pillow")

        q = max(1, min(100, int(quality)))
        r = max(0.05, min(1.0, float(ratio)))
        mw = max(1, int(max_size[0]))
        mh = max(1, int(max_size[1]))

        if existed_before and backup_dest is not None:
            backup_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(webp_path, backup_dest)

        with Image.open(src) as img:
            transposed = ImageOps.exif_transpose(img) if ImageOps is not None else img
            clean_img = transposed.convert("RGBA")
            clean_img.info.clear()
            orig_w, orig_h = clean_img.size
            if r < 1.0 and orig_w > min_scale_dim and orig_h > min_scale_dim:
                tw = max(1, min(int(orig_w * r), mw))
                th = max(1, min(int(orig_h * r), mh))
                clean_img.thumbnail((tw, th), Image.Resampling.LANCZOS)
            else:
                clean_img.thumbnail((mw, mh), Image.Resampling.LANCZOS)

            exif_bytes = build_copyright_exif(
                clean_img, author=author, artist=artist, copyright_template=copyright_template
            )
            save_kwargs: dict = {"quality": q}
            if exif_bytes:
                save_kwargs["exif"] = exif_bytes
            clean_img.save(webp_path, "WEBP", **save_kwargs)

        status = "OVERWRITTEN" if (existed_before and force_overwrite) else "CONVERTED"
        return (status, src_str, webp_str, None)
    except Exception as exc:
        return ("ERROR", src_str, None, str(exc))


def scan_images(
    target_dir: str,
    *,
    skip_token: str = DEFAULT_SKIP_TOKEN,
    exclude_prefix: str = "",
    exclude_globs: str | list[str] | tuple[str, ...] | None = None,
) -> dict:
    """Scan a folder for PNG/JPG/JPEG files and report WebP conversion status."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}", "has_pil": HAS_PIL}
    items: list[dict] = []
    for p in _iter_source_images(root, exclude_prefix=exclude_prefix):
        rel = p.relative_to(root).as_posix()
        try:
            src_size = p.stat().st_size
        except OSError:
            continue
        webp_p = p.with_suffix(".webp")
        ignored = _should_ignore(p, skip_token, root=root, exclude_globs=exclude_globs)
        webp_exists = webp_p.is_file()
        webp_size = webp_p.stat().st_size if webp_exists else 0
        status = "ignored" if ignored else ("exists" if webp_exists else "pending")
        items.append({
            "rel_path": rel,
            "size": src_size,
            "webp_exists": webp_exists,
            "webp_size": webp_size,
            "status": status,
        })
    summary = {
        "total": len(items),
        "pending": sum(1 for x in items if x["status"] == "pending"),
        "exists": sum(1 for x in items if x["status"] == "exists"),
        "ignored": sum(1 for x in items if x["status"] == "ignored"),
        "source_bytes": sum(x["size"] for x in items),
        "webp_bytes": sum(x["webp_size"] for x in items),
    }
    return {"ok": True, "target_dir": str(root), "has_pil": HAS_PIL, "items": items, "summary": summary}


def _resolve_convert_targets(
    root: Path,
    *,
    rel_paths: list[str] | None = None,
    skip_dirs: set[str] | frozenset[str] | None = None,
) -> list[Path]:
    """Resolve deduplicated source image paths under root for batch WebP conversion."""
    if rel_paths is None:
        return _iter_source_images(root, skip_dirs=skip_dirs)
    targets: list[Path] = []
    seen_paths: set[Path] = set()
    for raw_rel in rel_paths:
        cand = (root / str(raw_rel).replace("\\", "/")).resolve()
        if cand not in seen_paths and cand.is_file() and cand.is_relative_to(root) and cand.suffix.lower() in SOURCE_EXTS:
            seen_paths.add(cand)
            targets.append(cand)
    return targets


def convert_directory(
    target_dir: str,
    *,
    quality: int = DEFAULT_QUALITY,
    force_overwrite: bool = False,
    max_size: tuple[int, int] = DEFAULT_MAX_SIZE,
    ratio: float = DEFAULT_RATIO,
    skip_token: str = DEFAULT_SKIP_TOKEN,
    exclude_globs: str | list[str] | tuple[str, ...] | None = None,
    author: str = "",
    artist: str = "",
    copyright_template: str = "",
    min_scale_dim: int = DEFAULT_MIN_SCALE_DIM,
    rel_paths: list[str] | None = None,
    backup_overwritten: bool = True,
    max_workers: int | None = None,
    on_result: Callable[[str, str, str | None, str | None], None] | None = None,
    skip_dirs: set[str] | frozenset[str] | None = None,
) -> dict:
    """Batch-convert PNG/JPG/JPEG files under target_dir to WebP using a thread pool."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}", "has_pil": HAS_PIL}
    if not HAS_PIL:
        return {
            "ok": False,
            "error": "Pillow (PIL) is required for WebP conversion. Run: pip install Pillow",
            "has_pil": False,
        }

    t0 = time.perf_counter()
    targets = _resolve_convert_targets(root, rel_paths=rel_paths, skip_dirs=skip_dirs)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
    backup_rel = f".azu-backups/webp_conv_{ts}"
    backup_root = root / backup_rel
    backed_up = False

    converted: list[str] = []
    overwritten: list[str] = []
    skipped: list[str] = []
    ignored: list[str] = []
    errors: list[dict] = []

    workers = max_workers or min(32, (os.cpu_count() or 4) + 4)
    if targets:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {}
            for tp in targets:
                rel_p = tp.relative_to(root).as_posix()
                bk_dest = (backup_root / Path(rel_p).with_suffix(".webp")) if (force_overwrite and backup_overwritten) else None
                fut = pool.submit(
                    convert_single_image,
                    tp,
                    force_overwrite=force_overwrite,
                    quality=quality,
                    max_size=max_size,
                    ratio=ratio,
                    skip_token=skip_token,
                    exclude_globs=exclude_globs,
                    author=author,
                    artist=artist,
                    copyright_template=copyright_template,
                    min_scale_dim=min_scale_dim,
                    backup_dest=bk_dest,
                    root=root,
                )
                futs[fut] = rel_p
            for fut in as_completed(futs):
                rel_p = futs[fut]
                status, src_s, webp_s, err = fut.result()
                if on_result is not None:
                    on_result(status, src_s, webp_s, err)
                if status == "CONVERTED":
                    converted.append(rel_p)
                elif status == "OVERWRITTEN":
                    overwritten.append(rel_p)
                    if backup_overwritten:
                        backed_up = True
                elif status == "SKIPPED":
                    skipped.append(rel_p)
                elif status == "IGNORE":
                    ignored.append(rel_p)
                elif status == "ERROR":
                    errors.append({"rel_path": rel_p, "error": err or "Unknown error"})

    if backed_up:
        tool_runtime.finalize_azu_backup(root, r"^webp_conv_\d{8}_\d{6}(?:_\d+)?$", keep=10)

    elapsed = round(time.perf_counter() - t0, 3)
    return {
        "ok": len(errors) == 0,
        "target_dir": str(root),
        "has_pil": HAS_PIL,
        "converted": sorted(converted),
        "overwritten": sorted(overwritten),
        "skipped": sorted(skipped),
        "ignored": sorted(ignored),
        "errors": errors,
        "counts": {
            "converted": len(converted),
            "overwritten": len(overwritten),
            "skipped": len(skipped),
            "ignored": len(ignored),
            "error": len(errors),
        },
        "backup_dir": backup_rel if backed_up else "",
        "elapsed": elapsed,
    }


def generate_thumbnail(
    src_path: str | Path,
    dest_path: str | Path,
    *,
    max_width: int = 320,
    quality: int = 80,
    author: str = "",
    artist: str = "",
    copyright_template: str = "",
) -> tuple[bool, str]:
    """Resize an image proportionally by max_width and save as WebP."""
    src = Path(src_path)
    dest = Path(dest_path)
    if not src.is_file():
        return False, f"Source image not found: {src}"
    if not HAS_PIL or Image is None:
        return False, "Pillow (PIL) is required for thumbnail generation"
    try:
        with Image.open(src) as img:
            img = ImageOps.exif_transpose(img) if ImageOps is not None else img
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGBA")
            elif img.mode != "RGB":
                img = img.convert("RGB")
            mw = max(1, int(max_width))
            if img.width > mw:
                scale = mw / img.width
                img = img.resize((mw, max(1, int(img.height * scale))), Image.Resampling.LANCZOS)
            exif_bytes = build_copyright_exif(
                img, author=author, artist=artist, copyright_template=copyright_template
            )
            dest.parent.mkdir(parents=True, exist_ok=True)
            save_kwargs: dict = {"quality": max(1, min(100, int(quality)))}
            if exif_bytes:
                save_kwargs["exif"] = exif_bytes
            img.save(dest, "WEBP", **save_kwargs)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def handle_webp_post(sub_path: str, body: dict) -> dict | None:
    if sub_path == "/api/webp/scan":
        return scan_images(
            str(body.get("target_dir") or WF_ROOT),
            skip_token=str(body.get("skip_token") if body.get("skip_token") is not None else DEFAULT_SKIP_TOKEN),
            exclude_globs=body.get("exclude_globs"),
        )
    if sub_path == "/api/webp/convert":
        raw_max = body.get("max_dim")
        raw_q = body.get("quality")
        raw_ratio = body.get("ratio")
        max_dim = max(16, int(DEFAULT_MAX_SIZE[0] if raw_max is None or raw_max == "" else raw_max))
        quality_val = int(DEFAULT_QUALITY if raw_q is None or raw_q == "" else raw_q)
        ratio_val = float(DEFAULT_RATIO if raw_ratio is None or raw_ratio == "" else raw_ratio)
        rels = body.get("rel_paths")
        return convert_directory(
            str(body.get("target_dir") or ""),
            quality=quality_val,
            force_overwrite=bool(body.get("overwrite", False)),
            max_size=(max_dim, max_dim),
            ratio=ratio_val,
            skip_token=str(body.get("skip_token") if body.get("skip_token") is not None else DEFAULT_SKIP_TOKEN),
            exclude_globs=body.get("exclude_globs"),
            author=str(body.get("author") or ""),
            artist=str(body.get("artist") or ""),
            rel_paths=list(rels) if isinstance(rels, list) else None,
            backup_overwritten=bool(body.get("backup", True)),
        )
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Cross-repository Multi-Threaded WebP Batch Converter")
    parser.add_argument("target", nargs="?", default="", help="Optional folder path for CLI mode")
    parser.add_argument("--scan-only", action="store_true", help="Scan without converting in CLI mode")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing .webp files")
    parser.add_argument("--no-backup", action="store_true", help="Do not back up overwritten .webp files")
    parser.add_argument("--quality", type=int, default=DEFAULT_QUALITY, help="WebP quality (1-100, default 90)")
    parser.add_argument("--max-size", type=int, default=DEFAULT_MAX_SIZE[0], help="Max width/height in px (default 1920)")
    parser.add_argument("--ratio", type=float, default=DEFAULT_RATIO, help="Downscale ratio (0.05-1.0, default 0.8)")
    parser.add_argument("--skip-token", default=DEFAULT_SKIP_TOKEN, help="Skip filename containing token (default _ori; pass empty string to disable)")
    parser.add_argument("--exclude-glob", action="append", default=[], help="Glob pattern to skip (repeatable, e.g. *.orig.png or raw/*)")
    parser.add_argument("--author", default="", help="Optional EXIF author / copyright owner")
    parser.add_argument("--artist", default="", help="Optional EXIF ASCII artist tag")
    parser.add_argument("--json", action="store_true", help="Output JSON report in CLI mode")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Default folder for GUI mode")
    parser.add_argument("--port", type=int, default=8788, help="Port to bind in GUI mode")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)

    if args.target:
        if args.scan_only:
            res = scan_images(args.target, skip_token=args.skip_token, exclude_globs=args.exclude_glob)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            elif not res.get("ok"):
                print(res.get("error"), file=sys.stderr)
                return 2
            else:
                s = res["summary"]
                print(
                    f"Scanned {s['total']} image(s) in {res['target_dir']} | "
                    f"pending={s['pending']} exists={s['exists']} ignored={s['ignored']}"
                )
            return 0 if res.get("ok") else 2

        res = convert_directory(
            args.target,
            quality=args.quality,
            force_overwrite=args.overwrite,
            max_size=(args.max_size, args.max_size),
            ratio=args.ratio,
            skip_token=args.skip_token,
            exclude_globs=args.exclude_glob,
            author=args.author,
            artist=args.artist,
            backup_overwritten=not args.no_backup,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif "counts" not in res:
            print(res.get("error"), file=sys.stderr)
            return 2
        else:
            c = res["counts"]
            print(
                f"WebP done in {res['elapsed']}s | converted={c['converted']} "
                f"overwritten={c['overwritten']} skipped={c['skipped']} ignored={c['ignored']} error={c['error']}"
            )
            if res.get("backup_dir"):
                print(f"Backup: {res['backup_dir']}")
            for e in res.get("errors") or []:
                print(f"  [ERROR] {e['rel_path']}: {e['error']}", file=sys.stderr)
        return 0 if res.get("ok") else 1

    def _on_get(path, _qs):
        if path == "/api/webp/default-root":
            return (200, {"ok": True, "target_dir": str(args.root.expanduser().resolve()), "has_pil": HAS_PIL})
        return None

    def _on_post(path, body):
        res = handle_webp_post(path, body)
        return (200, res) if res is not None else None

    return tool_runtime.serve_tool(
        TOOLS_DIR / "webp_converter.html",
        root_dir=WF_ROOT,
        title="WebP Batch Converter",
        default_port=args.port,
        argv=["--no-open"] if args.no_open else [],
        on_get=_on_get,
        on_post=_on_post,
        guide_path=TOOLS_DIR / "guides" / "webp_converter.md",
        version_targets={"tool": ["tools/webp_converter.py", "tools/webp_converter.html"]},
    )


if __name__ == "__main__":
    raise SystemExit(main())
