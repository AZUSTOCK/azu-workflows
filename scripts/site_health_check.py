"""Static site health check, EXIF gate, and large un-converted image gate for Pages CI."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.tool_runtime import format_bytes  # noqa: E402

STANDARD_SITE_FILES: tuple[str, ...] = (
    "index.html",
    "404.html",
    "CNAME",
    "robots.txt",
    "sitemap.xml",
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


def _split_list(raw: str) -> list[str]:
    return [x.strip() for x in re.split(r"[\r\n,]+", str(raw or "")) if x.strip()]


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
        }
    total_bytes = 0
    files: list[tuple[int, str]] = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for name in names:
            fp = Path(folder) / name
            if not fp.is_file():
                continue
            sz = fp.stat().st_size
            total_bytes += sz
            files.append((sz, fp.relative_to(root).as_posix()))
    files.sort(key=lambda pair: (-pair[0], pair[1]))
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
    }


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

    res = exif_inspector.scan_directory(str(Path(target_dir).resolve()))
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
    res = webp_converter.scan_images(str(Path(target_dir).resolve()))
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
    if exif is not None:
        lines.append(
            f"- EXIF scan: {exif['total']} image(s), {exif['sensitive_count']} sensitive ({exif['with_gps']} GPS), {exif['copyright_only_count']} copyright-only"
        )
    if webp is not None:
        lines.append(
            f"- WebP scan: {webp['pending']} pending / {webp['total']} total, {webp['large_count']} >= {webp['warn_kb']} KiB"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static site health, EXIF, and WebP CI checks.")
    parser.add_argument("--repo-root", default=".", help="Repository root for EXIF/WebP scans")
    parser.add_argument("--publish-dir", default="", help="Built Pages output directory to check")
    parser.add_argument("--site-health", action="store_true", help="Inspect publish-dir health and file counts")
    parser.add_argument("--required-files", default="", help="Comma/newline-separated required files in publish-dir")
    parser.add_argument("--check-exif", action="store_true", help="Scan images for EXIF/GPS metadata")
    parser.add_argument("--strict-exif", action="store_true", help="Fail if any image contains sensitive EXIF/GPS metadata")
    parser.add_argument("--include-copyright", action="store_true", help="Also treat copyright-only metadata as failures under --strict-exif")
    parser.add_argument("--check-webp", action="store_true", help="Scan for large un-converted PNG/JPG images")
    parser.add_argument("--webp-warn-kb", type=int, default=500, help="Size threshold in KiB (default: 500)")
    parser.add_argument("--strict-webp", action="store_true", help="Fail if un-converted images meet threshold")
    parser.add_argument("--dry-run", action="store_true", help="Annotate summary as dry-run")
    parser.add_argument("--should-deploy", default="true", help="Whether deployment step will run")
    parser.add_argument("--json", action="store_true", help="Print JSON output to stdout")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    failures: list[str] = []
    health = None
    exif = None
    webp = None

    if (args.site_health or str(args.required_files).strip()) and args.publish_dir:
        health = check_publish_dir(Path(args.publish_dir), _split_list(args.required_files))
        if not health["exists"]:
            failures.append(f"publish_dir does not exist: {args.publish_dir}")
        elif health["missing_required"]:
            failures.append("Missing required site files: " + ", ".join(health["missing_required"]))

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
        health,
        exif=exif,
        webp=webp,
        dry_run=args.dry_run,
        should_deploy=str(args.should_deploy).lower() == "true",
    )
    gh_sum = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if gh_sum:
        with open(gh_sum, "a", encoding="utf-8") as fh:
            fh.write("\n" + md)
    gh_out = os.environ.get("GITHUB_OUTPUT", "").strip()
    if gh_out and health and health["exists"]:
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"file_count={health['file_count']}\n")
            fh.write(f"total_size={format_bytes(health['total_bytes'])}\n")

    if args.json:
        print(json.dumps({"health": health, "exif": exif, "webp": webp, "failures": failures}, ensure_ascii=False, indent=2))
    else:
        print(md)
    if failures:
        for msg in failures:
            print(f"[ERROR] {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
