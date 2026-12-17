"""AZUSTOCK Media Publish Pipeline: Batch Crop/Resize -> Format Convert -> Strip GPS & Inject Copyright EXIF."""
from __future__ import annotations

import io
import os
from pathlib import Path

try:
    from tools import backup_store, tool_runtime
except ImportError:
    import backup_store  # type: ignore
    import tool_runtime  # type: ignore

try:
    from PIL import Image, ImageOps  # type: ignore
    HAS_PILLOW = True
except ImportError:
    Image = None  # type: ignore
    ImageOps = None  # type: ignore
    HAS_PILLOW = False

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
MEDIA_PIPELINE_HTML = TOOLS_DIR / "media_pipeline.html"

IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"})
SKIP_DIRS = frozenset({".git", ".azu-backups", ".backups", "node_modules", "__pycache__", ".venv", "venv"})

PRESETS: dict[str, dict] = {
    "sns_art": {
        "max_dim": 2048,
        "crop_aspect": "none",
        "output_format": "webp",
        "quality": 88,
        "lossless": False,
        "strip_exif": True,
        "copyright": "",
        "artist": "",
        "output_subdir": "_publish",
        "skip_token": "_ori",
        "overwrite": False,
    },
    "web_opt": {
        "max_dim": 1600,
        "crop_aspect": "none",
        "output_format": "webp",
        "quality": 82,
        "lossless": False,
        "strip_exif": True,
        "copyright": "",
        "artist": "",
        "output_subdir": "_web",
        "skip_token": "_ori",
        "overwrite": False,
    },
    "thumb_sq": {
        "max_dim": 640,
        "crop_aspect": "1:1",
        "output_format": "webp",
        "quality": 80,
        "lossless": False,
        "strip_exif": True,
        "copyright": "",
        "artist": "",
        "output_subdir": "_thumbs",
        "skip_token": "_ori",
        "overwrite": False,
    },
}

ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "1:1": (1, 1),
    "16:9": (16, 9),
    "4:3": (4, 3),
    "3:2": (3, 2),
    "4:5": (4, 5),
}


def _normalize_options(raw: dict | None) -> dict:
    opts = dict(PRESETS["sns_art"])
    if isinstance(raw, dict):
        preset = str(raw.get("preset") or "").strip().lower()
        if preset in PRESETS:
            opts.update(PRESETS[preset])
        for key in opts:
            if key in raw and raw[key] is not None:
                opts[key] = raw[key]
    opts["max_dim"] = max(64, min(8192, int(opts.get("max_dim") or 2048)))
    opts["quality"] = max(1, min(100, int(opts.get("quality") or 88)))
    opts["lossless"] = bool(opts.get("lossless", False))
    opts["strip_exif"] = bool(opts.get("strip_exif", True))
    opts["overwrite"] = bool(opts.get("overwrite", False))
    aspect = str(opts.get("crop_aspect") or "none").strip()
    opts["crop_aspect"] = aspect if aspect in ASPECT_RATIOS else "none"
    fmt = str(opts.get("output_format") or "webp").strip().lower()
    opts["output_format"] = fmt if fmt in ("webp", "png", "jpeg", "keep") else "webp"
    opts["copyright"] = str(opts.get("copyright") or "").strip()
    opts["artist"] = str(opts.get("artist") or "").strip()
    opts["skip_token"] = str(opts.get("skip_token") or "").strip()
    sub = str(opts.get("output_subdir") or "").strip().replace("\\", "/").strip("/")
    if ".." in sub.split("/"):
        sub = "_publish"
    opts["output_subdir"] = sub
    return opts


def _resolve_output_path(base: Path, src_path: Path, opts: dict) -> Path:
    rel = src_path.relative_to(base)
    fmt = opts["output_format"]
    ext = src_path.suffix.lower() if fmt == "keep" else (".jpg" if fmt == "jpeg" else f".{fmt}")
    out_name = src_path.stem + ext
    subdir = opts["output_subdir"]
    if subdir:
        return base / subdir / rel.parent / out_name
    return src_path.with_name(out_name)


def _compute_target_dims(w: int, h: int, opts: dict) -> tuple[int, int]:
    tw, th = w, h
    aspect = opts["crop_aspect"]
    if aspect in ASPECT_RATIOS and tw > 0 and th > 0:
        aw, ah = ASPECT_RATIOS[aspect]
        cur_ratio = tw / th
        tgt_ratio = aw / ah
        if cur_ratio > tgt_ratio:
            tw = max(1, int(round(th * tgt_ratio)))
        elif cur_ratio < tgt_ratio:
            th = max(1, int(round(tw / tgt_ratio)))
    max_dim = opts["max_dim"]
    if max(tw, th) > max_dim and max(tw, th) > 0:
        scale = max_dim / float(max(tw, th))
        tw = max(1, int(round(tw * scale)))
        th = max(1, int(round(th * scale)))
    return tw, th


def _probe_image_dims(path: Path) -> tuple[int, int]:
    if not HAS_PILLOW or Image is None:
        return 0, 0
    try:
        with Image.open(path) as im:
            return int(im.width), int(im.height)
    except Exception:
        return 0, 0


def scan_media_pipeline(target_dir: str | Path, options: dict | None = None) -> dict:
    """Scan images under target_dir and build a dry-run pipeline execution plan."""
    base = Path(target_dir).expanduser().resolve()
    if not base.is_dir():
        return {"ok": False, "error": f"Directory not found: {base}"}
    opts = _normalize_options(options)
    skip_tok = opts["skip_token"].lower()
    out_sub = opts["output_subdir"]
    items: list[dict] = []

    for cur_root, dirs, files in os.walk(base, topdown=True, followlinks=False):
        cur_p = Path(cur_root)
        rel_dir = cur_p.relative_to(base).as_posix() if cur_p != base else ""
        dirs[:] = [
            d for d in sorted(dirs)
            if d not in SKIP_DIRS
            and not d.startswith(".")
            and (not out_sub or (f"{rel_dir}/{d}".lstrip("/") != out_sub))
        ]
        for fname in sorted(files):
            fp = cur_p / fname
            if fp.suffix.lower() not in IMAGE_EXTS or fp.is_symlink():
                continue
            rel = fp.relative_to(base).as_posix()
            try:
                size_b = fp.stat().st_size
            except OSError:
                size_b = 0
            ignored = bool(skip_tok and skip_tok in fname.lower())
            out_path = _resolve_output_path(base, fp, opts)
            out_rel = out_path.relative_to(base).as_posix()
            exists_out = out_path.is_file()
            w, h = _probe_image_dims(fp)
            tw, th = _compute_target_dims(w, h, opts) if (w and h) else (0, 0)
            status = "ignored" if ignored else ("exists" if (exists_out and not opts["overwrite"]) else "ready")
            items.append({
                "rel_path": rel,
                "out_rel_path": out_rel,
                "size": size_b,
                "width": w,
                "height": h,
                "target_width": tw,
                "target_height": th,
                "status": status,
                "exists_out": exists_out,
            })

    summary = {
        "total": len(items),
        "ready": sum(1 for it in items if it["status"] == "ready"),
        "exists": sum(1 for it in items if it["status"] == "exists"),
        "ignored": sum(1 for it in items if it["status"] == "ignored"),
        "total_bytes": sum(it["size"] for it in items),
    }
    return {
        "ok": True,
        "pillow_available": HAS_PILLOW,
        "target_dir": str(base),
        "options": opts,
        "summary": summary,
        "items": items,
    }


def _build_exif_bytes(opts: dict) -> bytes | None:
    if not HAS_PILLOW or Image is None:
        return None
    if not opts["copyright"] and not opts["artist"]:
        return None
    exif = Image.Exif()
    if opts["artist"]:
        exif[315] = opts["artist"]  # Artist
    if opts["copyright"]:
        exif[33432] = opts["copyright"]  # Copyright
    return exif.tobytes()


def _process_single_image(src: Path, dst: Path, opts: dict, backup_root: Path) -> dict:
    orig_size = src.stat().st_size
    if dst.is_file():
        if not opts["overwrite"]:
            return {"status": "skipped", "reason": "output exists", "before": orig_size, "after": dst.stat().st_size}
        backup_store.backup_file(dst, backup_root)

    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as raw_im:
        im = ImageOps.exif_transpose(raw_im)
        aspect = opts["crop_aspect"]
        if aspect in ASPECT_RATIOS:
            aw, ah = ASPECT_RATIOS[aspect]
            w, h = im.size
            cur_ratio = w / h
            tgt_ratio = aw / ah
            if cur_ratio > tgt_ratio:
                new_w = max(1, int(round(h * tgt_ratio)))
                left = (w - new_w) // 2
                im = im.crop((left, 0, left + new_w, h))
            elif cur_ratio < tgt_ratio:
                new_h = max(1, int(round(w / tgt_ratio)))
                top = (h - new_h) // 2
                im = im.crop((0, top, w, top + new_h))

        max_dim = opts["max_dim"]
        if max(im.size) > max_dim:
            im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

        fmt = opts["output_format"]
        if fmt == "keep":
            ext = src.suffix.lower()
            fmt = "jpeg" if ext in (".jpg", ".jpeg") else ("png" if ext == ".png" else "webp")

        save_kwargs: dict = {}
        exif_bytes = _build_exif_bytes(opts) if opts["strip_exif"] else raw_im.info.get("exif")
        if fmt == "jpeg":
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            save_kwargs["quality"] = opts["quality"]
            save_kwargs["optimize"] = True
            if exif_bytes:
                save_kwargs["exif"] = exif_bytes
            pil_fmt = "JPEG"
        elif fmt == "png":
            save_kwargs["optimize"] = True
            pil_fmt = "PNG"
        else:
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
            save_kwargs["quality"] = opts["quality"]
            save_kwargs["lossless"] = opts["lossless"]
            save_kwargs["method"] = 4
            if exif_bytes:
                save_kwargs["exif"] = exif_bytes
            pil_fmt = "WEBP"

        buf = io.BytesIO()
        im.save(buf, format=pil_fmt, **save_kwargs)
        out_bytes = buf.getvalue()
        dst.write_bytes(out_bytes)
        return {
            "status": "ok",
            "before": orig_size,
            "after": len(out_bytes),
            "width": im.width,
            "height": im.height,
        }


def run_media_pipeline(target_dir: str | Path, rel_paths: list[str], options: dict | None = None) -> dict:
    """Execute the crop/resize -> format convert -> EXIF strip/copyright pipeline for selected files."""
    if not HAS_PILLOW:
        return {"ok": False, "error": "Pillow is not installed. Run: pip install Pillow"}
    base = Path(target_dir).expanduser().resolve()
    if not base.is_dir():
        return {"ok": False, "error": f"Directory not found: {base}"}
    opts = _normalize_options(options)
    results: list[dict] = []
    before_total = 0
    after_total = 0
    ok_n = 0
    skip_n = 0
    err_n = 0

    for rel in (rel_paths or []):
        rel_str = str(rel or "").strip().lstrip("/")
        if not rel_str:
            continue
        src = (base / rel_str).resolve()
        if base not in src.parents or not src.is_file():
            err_n += 1
            results.append({"rel_path": rel_str, "status": "error", "error": "Invalid or missing file"})
            continue
        dst = _resolve_output_path(base, src, opts)
        try:
            r = _process_single_image(src, dst, opts, base)
            r["rel_path"] = rel_str
            r["out_rel_path"] = dst.relative_to(base).as_posix()
            results.append(r)
            if r["status"] == "ok":
                ok_n += 1
                before_total += r["before"]
                after_total += r["after"]
            else:
                skip_n += 1
        except Exception as exc:
            err_n += 1
            results.append({"rel_path": rel_str, "status": "error", "error": str(exc)})

    saved_bytes = before_total - after_total
    saved_pct = round((saved_bytes / before_total) * 100, 1) if before_total > 0 else 0.0
    return {
        "ok": err_n == 0,
        "processed": ok_n,
        "skipped": skip_n,
        "errors": err_n,
        "before_bytes": before_total,
        "after_bytes": after_total,
        "saved_bytes": saved_bytes,
        "saved_pct": saved_pct,
        "results": results,
    }


def handle_media_pipeline_post(req_path: str, body: dict, *, default_root: Path = REPO_ROOT) -> tuple[int, dict] | None:
    tgt = str(body.get("target_dir") or "").strip() or str(default_root)
    opts = body.get("options") if isinstance(body.get("options"), dict) else body
    if req_path == "/api/media-pipeline/scan":
        res = scan_media_pipeline(tgt, opts)
        return (200 if res.get("ok") else 400), res
    if req_path == "/api/media-pipeline/run":
        rels = body.get("rel_paths") if isinstance(body.get("rel_paths"), list) else []
        res = run_media_pipeline(tgt, rels, opts)
        return (200 if res.get("ok") else 400), res
    return None


def main(argv: list[str] | None = None) -> int:
    return tool_runtime.run_audit_tool_cli(
        argv,
        description="AZUSTOCK Media Publish Pipeline (Crop/Resize -> WebP -> EXIF)",
        label="Media Pipeline",
        default_root=REPO_ROOT,
        scan_fn=scan_media_pipeline,
        format_summary=lambda rep: (
            f"Total: {rep.get('summary', {}).get('total', 0)} image(s) | "
            f"Ready: {rep.get('summary', {}).get('ready', 0)} | "
            f"Pillow: {'OK' if rep.get('pillow_available') else 'Missing'}"
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
