"""Static site health check, EXIF gate, large image gate, and size diff check for Pages CI."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.tool_runtime import append_step_summary, atomic_write_json, format_bytes, iter_repo_files, split_list_tokens  # noqa: E402

STANDARD_SITE_FILES: tuple[str, ...] = (
    "index.html",
    "404.html",
    "CNAME",
    "robots.txt",
    "sitemap.xml",
    "feed.xml",
)

_SAFE_COPYRIGHT_EXIF_NAMES: frozenset[str] = frozenset({
    "artist",
    "copyright",
    "xpauthor",
    "xpcomment",
    "author",
    "creator",
    "rights",
})


def _collect_publish_files(root: Path) -> dict[str, int]:
    """Return {posix_rel_path: size_bytes} for all files under publish_dir."""
    file_map: dict[str, int] = {}
    for fp in iter_repo_files(root, skip_dirs=frozenset({".git"})):
        if fp.is_file():
            file_map[fp.relative_to(root).as_posix()] = fp.stat().st_size
    return file_map


def check_publish_dir(publish_dir: Path, required_files: list[str] | None = None) -> dict:
    """Count files, total bytes, standard static-site files, and missing required files."""
    root = Path(publish_dir).expanduser().resolve()
    if not root.is_dir():
        return {
            "exists": False,
            "file_count": 0,
            "total_bytes": 0,
            "standard": {name: False for name in STANDARD_SITE_FILES},
            "missing_required": list(required_files or []),
            "largest": [],
            "file_map": {},
        }
    file_map = _collect_publish_files(root)
    files = sorted(((sz, rel) for rel, sz in file_map.items()), key=lambda pair: (-pair[0], pair[1]))
    total_bytes = sum(file_map.values())
    req_list = [r.replace("\\", "/").lstrip("/") for r in (required_files or []) if r.strip()]
    missing_req = [r for r in req_list if not (root / r).exists()]
    standard = {name: (root / name).is_file() for name in STANDARD_SITE_FILES}
    return {
        "exists": True,
        "file_count": len(files),
        "total_bytes": total_bytes,
        "standard": standard,
        "missing_required": missing_req,
        "largest": [{"path": rel, "bytes": sz} for sz, rel in files[:5]],
        "file_map": file_map,
    }


def _load_baseline_map(baseline_path: Path) -> tuple[dict[str, int], int | None, int | None]:
    """Parse baseline snapshot JSON into (file_map, total_bytes_fallback, file_count_fallback)."""
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Baseline JSON must be an object")
    raw_files = data.get("files")
    file_map: dict[str, int] = {}
    if isinstance(raw_files, dict):
        for k, v in raw_files.items():
            if isinstance(v, (int, float)):
                file_map[str(k).replace("\\", "/").lstrip("/")] = int(v)
            elif isinstance(v, dict):
                sz = v.get("bytes", v.get("size"))
                if isinstance(sz, (int, float)):
                    file_map[str(k).replace("\\", "/").lstrip("/")] = int(sz)
    elif isinstance(raw_files, list):
        for item in raw_files:
            if not isinstance(item, dict):
                continue
            rel = str(item.get("path") or item.get("rel_path") or "").replace("\\", "/").lstrip("/")
            sz = item.get("bytes", item.get("size"))
            if rel and isinstance(sz, (int, float)):
                file_map[rel] = int(sz)
    fb_bytes = int(data["total_bytes"]) if isinstance(data.get("total_bytes"), (int, float)) else None
    fb_count = int(data["file_count"]) if isinstance(data.get("file_count"), (int, float)) else None
    return file_map, fb_bytes, fb_count


def _format_signed_bytes(delta: int) -> str:
    sign = "+" if delta > 0 else ("-" if delta < 0 else "")
    return f"{sign}{format_bytes(abs(delta))}"


def compare_publish_baseline(
    curr_map: dict[str, int],
    baseline_path: Path,
    *,
    warn_kb: int = 500,
    warn_pct: float = 20.0,
) -> dict:
    """Compare current publish_dir file sizes against a previous snapshot JSON."""
    bp = Path(baseline_path).expanduser().resolve()
    if not bp.is_file():
        return {"available": False, "baseline_path": str(bp), "warning": False, "reasons": []}
    prev_map, fb_bytes, fb_count = _load_baseline_map(bp)
    curr_total = sum(curr_map.values())
    curr_count = len(curr_map)
    prev_total = sum(prev_map.values()) if prev_map else (fb_bytes if fb_bytes is not None else 0)
    prev_count = len(prev_map) if prev_map else (fb_count if fb_count is not None else 0)
    delta_bytes = curr_total - prev_total
    delta_files = curr_count - prev_count
    delta_pct = round((delta_bytes / prev_total) * 100.0, 2) if prev_total > 0 else (100.0 if delta_bytes > 0 else 0.0)

    added, removed, changed = 0, 0, 0
    growth: list[dict] = []
    shrink: list[dict] = []
    if prev_map:
        for rel in set(curr_map) | set(prev_map):
            p_sz = prev_map.get(rel)
            c_sz = curr_map.get(rel)
            if p_sz is None:
                added += 1
                if c_sz:
                    growth.append({"path": rel, "prev_bytes": 0, "curr_bytes": c_sz, "delta_bytes": c_sz})
            elif c_sz is None:
                removed += 1
                if p_sz:
                    shrink.append({"path": rel, "prev_bytes": p_sz, "curr_bytes": 0, "delta_bytes": -p_sz})
            elif c_sz != p_sz:
                changed += 1
                d = c_sz - p_sz
                rec = {"path": rel, "prev_bytes": p_sz, "curr_bytes": c_sz, "delta_bytes": d}
                (growth if d > 0 else shrink).append(rec)
    growth.sort(key=lambda x: (-x["delta_bytes"], x["path"]))
    shrink.sort(key=lambda x: (x["delta_bytes"], x["path"]))

    reasons: list[str] = []
    if warn_kb > 0 and delta_bytes >= int(warn_kb) * 1024:
        reasons.append(f"growth {_format_signed_bytes(delta_bytes)} >= +{int(warn_kb)} KiB")
    if warn_pct > 0 and prev_total > 0 and delta_pct >= float(warn_pct):
        reasons.append(f"growth +{delta_pct:.1f}% >= +{float(warn_pct):.1f}%")
    return {
        "available": True,
        "baseline_path": str(bp),
        "prev_total_bytes": prev_total,
        "curr_total_bytes": curr_total,
        "delta_bytes": delta_bytes,
        "delta_pct": delta_pct,
        "prev_file_count": prev_count,
        "curr_file_count": curr_count,
        "delta_files": delta_files,
        "added_count": added,
        "removed_count": removed,
        "changed_count": changed,
        "top_growth": growth[:5],
        "top_shrink": shrink[:5],
        "warn_kb": int(warn_kb),
        "warn_pct": float(warn_pct),
        "warning": bool(reasons),
        "reasons": reasons,
    }


def write_size_snapshot(health: dict, output_path: Path) -> Path:
    """Persist publish_dir size snapshot JSON (UTF-8, LF) for future diff runs."""
    out = Path(output_path).expanduser().resolve()
    payload = {
        "file_count": int(health.get("file_count") or 0),
        "total_bytes": int(health.get("total_bytes") or 0),
        "files": dict(sorted((health.get("file_map") or {}).items())),
    }
    atomic_write_json(out, payload)
    return out


def _classify_exif_item(item: dict, *, copyright_tag_ids: frozenset[int], png_safe_keys: frozenset[str]) -> str:
    """Classify an inspect_image() record as 'clean', 'copyright_only', or 'sensitive'."""
    if item.get("has_gps"):
        return "sensitive"
    if not item.get("has_metadata"):
        return "clean"
    exif_entries = item.get("exif_entries") or []
    text_fields = item.get("text_fields") or []
    tags = item.get("tags") or {}
    chunks = item.get("chunks") or []
    has_copyright = bool(item.get("has_copyright"))

    for entry in exif_entries:
        if not isinstance(entry, dict):
            continue
        tag_id = entry.get("tag_id")
        name = str(entry.get("name") or "").strip().lower()
        if tag_id in copyright_tag_ids or name in _SAFE_COPYRIGHT_EXIF_NAMES:
            continue
        return "sensitive"
    for k in tags:
        if str(k).strip().lower() not in _SAFE_COPYRIGHT_EXIF_NAMES:
            return "sensitive"
    for tf in text_fields:
        key = str((tf.get("key") or tf.get("name") or "") if isinstance(tf, dict) else "").strip().lower()
        if key and key not in png_safe_keys:
            return "sensitive"
    if has_copyright:
        return "copyright_only"
    return "sensitive" if chunks else "clean"


def _is_under_prefix(rel_path: str, prefix: str) -> bool:
    clean_p = str(prefix or "").replace("\\", "/").strip("/")
    if not clean_p:
        return False
    norm = str(rel_path or "").replace("\\", "/").lstrip("/")
    return norm == clean_p or norm.startswith(clean_p + "/")


def _relative_publish_prefix(repo_root: Path, publish_dir: str) -> str:
    if not str(publish_dir or "").strip():
        return ""
    try:
        rel = Path(publish_dir).expanduser().resolve().relative_to(repo_root.resolve()).as_posix().strip("/")
        return "" if rel in ("", ".") else rel
    except ValueError:
        return ""


def run_exif_gate(target_dir: Path, *, exclude_prefix: str = "") -> dict:
    """Run exif_inspector.scan_directory distinguishing sensitive EXIF/GPS from copyright-only tags."""
    from tools import exif_inspector

    res = exif_inspector.scan_directory(str(Path(target_dir).resolve()), exclude_prefix=exclude_prefix) if exclude_prefix else exif_inspector.scan_directory(str(Path(target_dir).resolve()))
    safe_ids = frozenset(exif_inspector.COPYRIGHT_EXIF_TAGS)
    png_safe = frozenset(k.lower() for k in exif_inspector.PNG_COPYRIGHT_KEYS)
    items = [
        it for it in (res.get("items") or [])
        if not _is_under_prefix(it.get("rel_path") or it.get("name") or "", exclude_prefix)
    ]
    sensitive_files: list[str] = []
    copyright_only_files: list[str] = []
    gps_files: list[str] = []
    with_meta = 0
    for item in items:
        if item.get("has_metadata"):
            with_meta += 1
        label = item.get("rel_path") or item.get("name") or ""
        if item.get("has_gps"):
            gps_files.append(label)
        kind = _classify_exif_item(item, copyright_tag_ids=safe_ids, png_safe_keys=png_safe)
        if kind == "sensitive":
            sensitive_files.append(label)
        elif kind == "copyright_only":
            copyright_only_files.append(label)
    total = len(items) if exclude_prefix else int(res.get("total") or len(items))
    return {
        "total": total,
        "with_metadata": with_meta if exclude_prefix else int(res.get("with_metadata") or with_meta),
        "with_gps": len(gps_files),
        "sensitive_count": len(sensitive_files),
        "copyright_only_count": len(copyright_only_files),
        "flagged_sample": sensitive_files[:20],
        "gps_sample": gps_files[:20],
    }


def run_webp_gate(target_dir: Path, *, warn_kb: int = 500, exclude_prefix: str = "") -> dict:
    """Run webp_converter.scan_images and find pending images >= warn_kb KiB."""
    from tools import webp_converter

    threshold = max(1, int(warn_kb)) * 1024
    res = webp_converter.scan_images(str(Path(target_dir).resolve()), exclude_prefix=exclude_prefix) if exclude_prefix else webp_converter.scan_images(str(Path(target_dir).resolve()))
    items = [
        it for it in (res.get("items") or [])
        if not _is_under_prefix(it.get("rel_path") or "", exclude_prefix)
    ]
    large_pending = [
        {"rel_path": it.get("rel_path") or "", "size": int(it.get("size") or 0)}
        for it in items
        if it.get("status") == "pending" and int(it.get("size") or 0) >= threshold
    ]
    large_pending.sort(key=lambda x: (-x["size"], x["rel_path"]))
    summary = res.get("summary") or {}
    total = len(items) if exclude_prefix else int(summary.get("total") or len(items))
    pending = sum(1 for it in items if it.get("status") == "pending") if exclude_prefix else int(summary.get("pending") or 0)
    return {
        "total": total,
        "pending": pending,
        "warn_kb": int(warn_kb),
        "large_count": len(large_pending),
        "large_sample": large_pending[:20],
    }


def format_summary_md(
    health: dict | None,
    *,
    exif: dict | None = None,
    webp: dict | None = None,
    size_diff: dict | None = None,
    dry_run: bool = False,
    should_deploy: bool = True,
) -> str:
    """Render a compact Markdown report suitable for GITHUB_STEP_SUMMARY."""
    lines = ["### Pages Build & Health Summary"]
    if dry_run or not should_deploy:
        lines.append("- Mode: **Dry-run / preview check only** (deployment skipped)")
    if health is not None:
        if not health["exists"]:
            lines.append("- Status: **publish_dir not found**")
        else:
            lines.append(f"- Output: **{health['file_count']}** file(s), **{format_bytes(health['total_bytes'])}** total")
            std_badges = ", ".join(
                f"`{k}`: {'OK' if ok else 'missing'}" for k, ok in health["standard"].items()
            )
            lines.append(f"- Standard files: {std_badges}")
            if health["missing_required"]:
                lines.append("- Missing required files: " + ", ".join(f"`{r}`" for r in health["missing_required"]))
            if health["largest"]:
                top = ", ".join(f"`{x['path']}` ({format_bytes(x['bytes'])})" for x in health["largest"])
                lines.append(f"- Largest files: {top}")
    if size_diff is not None and size_diff.get("available"):
        delta_str = _format_signed_bytes(int(size_diff["delta_bytes"]))
        pct = float(size_diff["delta_pct"])
        pct_str = f"{'+' if pct > 0 else ''}{pct:.1f}%"
        flag = " **[WARNING]**" if size_diff.get("warning") else ""
        lines.append(
            f"- Size diff vs baseline: **{delta_str}** ({pct_str}), "
            f"files {size_diff['prev_file_count']} -> {size_diff['curr_file_count']} "
            f"(+{size_diff['added_count']} / -{size_diff['removed_count']} / ~{size_diff['changed_count']}){flag}"
        )
        if size_diff.get("reasons"):
            lines.append("- Size diff warning: " + "; ".join(size_diff["reasons"]))
        if size_diff.get("top_growth"):
            top_g = ", ".join(
                f"`{x['path']}` ({_format_signed_bytes(x['delta_bytes'])})" for x in size_diff["top_growth"][:3]
            )
            lines.append(f"- Top growth: {top_g}")
    if exif is not None:
        lines.append(
            f"- EXIF scan: {exif['total']} image(s), {exif['sensitive_count']} sensitive ({exif['with_gps']} GPS), {exif['copyright_only_count']} copyright-only"
        )
    if webp is not None:
        lines.append(
            f"- WebP scan: {webp['pending']} pending / {webp['total']} total, {webp['large_count']} >= {webp['warn_kb']} KiB"
        )
    return "\n".join(lines) + "\n"


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Static site health, size diff, EXIF, and WebP CI checks.")
    parser.add_argument("--repo-root", "--root", dest="repo_root", default=".", help="Repository root for EXIF/WebP scans")
    parser.add_argument("--publish-dir", default="", help="Built Pages output directory to check")
    parser.add_argument("--site-health", action="store_true", help="Inspect publish-dir health and file counts")
    parser.add_argument("--required-files", default="", help="Comma/newline-separated required files in publish-dir")
    parser.add_argument("--baseline-json", default="", help="Previous publish snapshot JSON for size diff")
    parser.add_argument("--write-snapshot", default="", help="Write current publish snapshot JSON to this path")
    parser.add_argument("--size-warn-kb", type=int, default=500, help="Warn when total growth >= KiB (0 disables)")
    parser.add_argument("--size-warn-pct", type=float, default=20.0, help="Warn when total growth >= percent (0 disables)")
    parser.add_argument("--strict-size-diff", action="store_true", help="Fail if size diff warning triggers")
    parser.add_argument("--check-exif", action="store_true", help="Scan images for EXIF/GPS metadata")
    parser.add_argument("--strict-exif", action="store_true", help="Fail if any image contains sensitive EXIF/GPS metadata")
    parser.add_argument("--include-copyright", action="store_true", help="Also treat copyright-only metadata as failures under --strict-exif")
    parser.add_argument("--check-webp", action="store_true", help="Scan for large un-converted PNG/JPG images")
    parser.add_argument("--webp-warn-kb", type=int, default=500, help="Size threshold in KiB (default: 500)")
    parser.add_argument("--strict-webp", action="store_true", help="Fail if un-converted images meet threshold")
    parser.add_argument("--dry-run", action="store_true", help="Annotate summary as dry-run")
    parser.add_argument("--should-deploy", default="true", help="Whether deployment step will run")
    parser.add_argument("--json", action="store_true", help="Print JSON output to stdout")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    repo_root = Path(args.repo_root).resolve()
    failures: list[str] = []
    health = exif = webp = size_diff = None

    need_health = args.site_health or bool(str(args.required_files).strip()) or bool(str(args.baseline_json).strip()) or bool(str(args.write_snapshot).strip())
    if need_health and args.publish_dir:
        health = check_publish_dir(Path(args.publish_dir), split_list_tokens(args.required_files))
        if not health["exists"]:
            failures.append(f"publish_dir does not exist: {args.publish_dir}")
        else:
            if health["missing_required"]:
                failures.append("Missing required site files: " + ", ".join(health["missing_required"]))
            if str(args.baseline_json).strip():
                size_diff = compare_publish_baseline(
                    health["file_map"], Path(args.baseline_json),
                    warn_kb=args.size_warn_kb, warn_pct=args.size_warn_pct,
                )
                if args.strict_size_diff and size_diff.get("warning"):
                    failures.append("Size diff gate failed: " + "; ".join(size_diff.get("reasons") or []))
            if str(args.write_snapshot).strip():
                write_size_snapshot(health, Path(args.write_snapshot))

    pub_prefix = _relative_publish_prefix(repo_root, args.publish_dir)
    if args.check_exif:
        exif = run_exif_gate(repo_root, exclude_prefix=pub_prefix)
        if args.strict_exif:
            bad_cnt = exif["with_metadata"] if args.include_copyright else exif["sensitive_count"]
            if bad_cnt > 0 or exif["with_gps"] > 0:
                failures.append(f"EXIF gate failed: {bad_cnt} file(s) flagged ({exif['with_gps']} GPS)")

    if args.check_webp:
        webp = run_webp_gate(repo_root, warn_kb=args.webp_warn_kb, exclude_prefix=pub_prefix)
        if args.strict_webp and webp["large_count"] > 0:
            failures.append(f"WebP gate failed: {webp['large_count']} pending image(s) >= {args.webp_warn_kb} KiB")

    md = format_summary_md(
        health, exif=exif, webp=webp, size_diff=size_diff,
        dry_run=args.dry_run, should_deploy=str(args.should_deploy).lower() == "true",
    )
    append_step_summary(md)
    gh_out = os.environ.get("GITHUB_OUTPUT", "").strip()
    if gh_out and health and health["exists"]:
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"file_count={health['file_count']}\n")
            fh.write(f"total_size={format_bytes(health['total_bytes'])}\n")
            if size_diff and size_diff.get("available"):
                fh.write(f"size_delta={_format_signed_bytes(int(size_diff['delta_bytes']))}\n")

    if args.json:
        health_out = {k: v for k, v in health.items() if k != "file_map"} if health else None
        print(json.dumps({"health": health_out, "size_diff": size_diff, "exif": exif, "webp": webp, "failures": failures}, ensure_ascii=False, indent=2))
    else:
        print(md)
    if failures:
        for msg in failures:
            print(f"[ERROR] {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
