"""External dead-link checker for Markdown, JSON, and optional HTML files (pure stdlib)."""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.markdown_code import mask_markdown_code  # noqa: E402
from tools.tool_runtime import (
    DEFAULT_AUDIT_SKIP_DIRS,
    append_step_summary,
    is_test_rel_path,
    iter_repo_files,
    matches_any_glob,
    parallel_map,
    split_list_tokens,
)  # noqa: E402

INLINE_IGNORE_MARKER = "link-check: ignore"
USER_AGENT = "AzustockLinkChecker/1.0 (+https://github.com/AZUSTOCK/azu-workflows)"

DEFAULT_IGNORE_DOMAINS: frozenset[str] = frozenset({
    "localhost", "127.0.0.1", "0.0.0.0", "::1",
    "example.com", "example.org", "example.net",
})

_URL_RE = re.compile(r"""https?://[^\s<>"\'\)\]`]+""", re.IGNORECASE)
_HTML_ATTR_URL_RE = re.compile(r"""(?:href|src)\s*=\s*["'](https?://[^"'\s<>]+)["']""", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?)]}'\""


def _normalize_url(raw: str) -> str:
    url = raw.strip()
    while url and url[-1] in _TRAILING_PUNCT:
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        url = url[:-1]
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def _is_ignored_domain(url: str, extra_domains: frozenset[str], *, allow_local: bool = False) -> bool:
    host = (urllib.parse.urlsplit(url).hostname or "").lower().strip(".")
    if not host:
        return True
    base = frozenset() if allow_local else DEFAULT_IGNORE_DOMAINS
    all_doms = base | extra_domains
    if host in all_doms or (not allow_local and host.endswith(".local")):
        return True
    return any(host.endswith("." + d) for d in all_doms if "." in d)


def _matches_any_url(url: str, globs: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(url, pat) for pat in globs if pat)


def _extract_from_markdown(text: str) -> list[tuple[int, str]]:
    masked = mask_markdown_code(text)
    raw_lines = text.splitlines()
    hits: list[tuple[int, str]] = []
    for idx, line in enumerate(masked.splitlines(), 1):
        orig = raw_lines[idx - 1] if idx - 1 < len(raw_lines) else line
        if INLINE_IGNORE_MARKER in orig:
            continue
        for m in _URL_RE.finditer(line):
            norm = _normalize_url(m.group(0))
            if norm:
                hits.append((idx, norm))
    return hits


def _walk_json_strings(obj: object, out: list[str]) -> None:
    if isinstance(obj, str):
        for m in _URL_RE.finditer(obj):
            norm = _normalize_url(m.group(0))
            if norm:
                out.append(norm)
    elif isinstance(obj, list):
        for item in obj:
            _walk_json_strings(item, out)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).startswith("$"):
                continue
            _walk_json_strings(v, out)


def _extract_from_json(text: str) -> list[tuple[int, str]]:
    try:
        data = json.loads(text)
    except ValueError:
        return []
    urls: list[str] = []
    _walk_json_strings(data, urls)
    return [(0, u) for u in urls]


def _extract_from_html(text: str) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    for idx, line in enumerate(text.splitlines(), 1):
        if INLINE_IGNORE_MARKER in line:
            continue
        for m in _HTML_ATTR_URL_RE.finditer(line):
            norm = _normalize_url(m.group(1))
            if norm:
                hits.append((idx, norm))
    return hits


def collect_external_links(
    target_dir: str | Path,
    *,
    include_html: bool = False,
    include_tests: bool = False,
    ignore_paths: tuple[str, ...] | list[str] = (),
    ignore_domains: tuple[str, ...] | list[str] = (),
    ignore_urls: tuple[str, ...] | list[str] = (),
    allow_local: bool = False,
) -> dict:
    """Collect deduplicated external HTTP(S) URLs and their source locations."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}

    exts = {".md", ".json"}
    if include_html:
        exts.update({".html", ".htm"})
    path_globs = tuple(str(g).strip() for g in ignore_paths if str(g).strip())
    url_globs = tuple(str(g).strip() for g in ignore_urls if str(g).strip())
    dom_set = frozenset(str(d).strip().lower().lstrip(".") for d in ignore_domains if str(d).strip())

    url_map: dict[str, list[dict]] = {}
    scanned_files = 0
    for fp in iter_repo_files(root, skip_dirs=DEFAULT_AUDIT_SKIP_DIRS):
        if not fp.is_file() or fp.suffix.lower() not in exts:
            continue
        rel = fp.relative_to(root).as_posix()
        if matches_any_glob(rel, path_globs):
            continue
        if not include_tests and is_test_rel_path(rel):
            continue
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned_files += 1
        ext = fp.suffix.lower()
        if ext == ".md":
            raw_hits = _extract_from_markdown(text)
        elif ext == ".json":
            raw_hits = _extract_from_json(text)
        else:
            raw_hits = _extract_from_html(text)

        for lineno, url in raw_hits:
            if _is_ignored_domain(url, dom_set, allow_local=allow_local):
                continue
            if _matches_any_url(url, url_globs):
                continue
            locs = url_map.setdefault(url, [])
            loc = {"rel_path": rel, "line": lineno}
            if loc not in locs:
                locs.append(loc)

    return {
        "ok": True,
        "target_dir": str(root),
        "scanned_files": scanned_files,
        "url_map": dict(sorted(url_map.items())),
    }


def _single_http_probe(url: str, method: str, timeout: float) -> tuple[int | None, str]:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(getattr(resp, "status", 200) or 200), ""
    except urllib.error.HTTPError as exc:
        return int(exc.code), str(exc.reason or f"HTTP {exc.code}")
    except ssl.SSLError as exc:
        return None, f"SSL error: {exc}"
    except urllib.error.URLError as exc:
        return None, f"URL error: {exc.reason}"
    except TimeoutError:
        return None, "Request timed out"
    except OSError as exc:
        return None, f"Network error: {exc}"


def check_url(url: str, *, timeout: float = 10.0, retries: int = 1) -> dict:
    """Probe a single URL using HEAD with GET fallback and transient retries."""
    attempts = max(1, int(retries) + 1)
    status_code: int | None = None
    error_msg = ""
    for attempt in range(attempts):
        status_code, error_msg = _single_http_probe(url, "HEAD", timeout)
        if status_code in (400, 403, 405, 501):
            status_code, error_msg = _single_http_probe(url, "GET", timeout)
        if status_code is not None and 200 <= status_code < 400:
            return {"url": url, "state": "ok", "status": status_code, "error": ""}
        transient = (status_code is None) or (status_code == 429) or (status_code >= 500)
        if transient and attempt + 1 < attempts:
            time.sleep(min(1.5, 0.3 * (attempt + 1)))
            continue
        break

    if status_code in (403, 429):
        return {"url": url, "state": "warn", "status": status_code, "error": error_msg or f"HTTP {status_code}"}
    return {"url": url, "state": "broken", "status": status_code, "error": error_msg or f"HTTP {status_code}"}


def check_repository_links(
    target_dir: str | Path,
    *,
    include_html: bool = False,
    include_tests: bool = False,
    ignore_paths: tuple[str, ...] | list[str] = (),
    ignore_domains: tuple[str, ...] | list[str] = (),
    ignore_urls: tuple[str, ...] | list[str] = (),
    timeout: float = 10.0,
    retries: int = 1,
    workers: int = 8,
    dry_run: bool = False,
    allow_local: bool = False,
) -> dict:
    """Scan a repository for external URLs and verify them concurrently."""
    collected = collect_external_links(
        target_dir,
        include_html=include_html,
        include_tests=include_tests,
        ignore_paths=ignore_paths,
        ignore_domains=ignore_domains,
        ignore_urls=ignore_urls,
        allow_local=allow_local,
    )
    if not collected.get("ok"):
        return collected

    url_map: dict[str, list[dict]] = collected["url_map"]
    urls = list(url_map.keys())
    if dry_run or not urls:
        results = [{"url": u, "state": "skipped", "status": None, "error": "", "locations": url_map[u]} for u in urls]
    else:
        max_w = max(1, min(int(workers), len(urls), 24))
        probed = parallel_map(lambda u: check_url(u, timeout=timeout, retries=retries), urls, threshold=2, max_workers=max_w)
        results = [{**rec, "locations": url_map[rec["url"]]} for rec in probed]

    ok_cnt = sum(1 for r in results if r["state"] == "ok")
    warn_cnt = sum(1 for r in results if r["state"] == "warn")
    broken_cnt = sum(1 for r in results if r["state"] == "broken")
    return {
        "ok": True,
        "target_dir": collected["target_dir"],
        "scanned_files": collected["scanned_files"],
        "dry_run": bool(dry_run),
        "summary": {
            "total_urls": len(urls),
            "ok": ok_cnt,
            "warn": warn_cnt,
            "broken": broken_cnt,
        },
        "results": results,
    }


def format_summary_md(report: dict) -> str:
    """Render a compact Markdown summary suitable for terminal or GITHUB_STEP_SUMMARY."""
    if not report.get("ok"):
        return f"### External Link Check\n- Status: **Error** ({report.get('error')})\n"
    s = report["summary"]
    lines = ["### External Link Check"]
    if report.get("dry_run"):
        lines.append(f"- Mode: **Dry-run** (scanned {report['scanned_files']} file(s), found **{s['total_urls']}** unique URL(s))")
        return "\n".join(lines) + "\n"
    lines.append(
        f"- Scanned **{report['scanned_files']}** file(s), **{s['total_urls']}** unique URL(s): "
        f"**{s['ok']}** OK, **{s['warn']}** warn (403/429), **{s['broken']}** broken"
    )
    for rec in [r for r in report["results"] if r["state"] == "broken"][:25]:
        loc = rec["locations"][0] if rec.get("locations") else {}
        where = f"{loc.get('rel_path', '')}:{loc.get('line', 0)}" if loc.get("line") else str(loc.get("rel_path", ""))
        lines.append(f"- **[BROKEN]** `{rec['url']}` ({rec['error']}) — `{where}`")
    for rec in [r for r in report["results"] if r["state"] == "warn"][:15]:
        loc = rec["locations"][0] if rec.get("locations") else {}
        where = f"{loc.get('rel_path', '')}:{loc.get('line', 0)}" if loc.get("line") else str(loc.get("rel_path", ""))
        lines.append(f"- **[WARN]** `{rec['url']}` ({rec['error']}) — `{where}`")
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check external HTTP(S) links in Markdown, JSON, and HTML files.")
    parser.add_argument("target_dir", nargs="?", default=".", help="Repository root to scan (default: .)")
    parser.add_argument("--include-html", action="store_true", help="Also scan .html/.htm href/src URLs")
    parser.add_argument("--include-tests", action="store_true", help="Include tests/ files")
    parser.add_argument("--ignore-path", action="append", default=[], help="Ignore file path glob (repeatable or comma-separated)")
    parser.add_argument("--ignore-domain", action="append", default=[], help="Ignore hostname/domain (repeatable or comma-separated)")
    parser.add_argument("--ignore-url", action="append", default=[], help="Ignore URL glob (repeatable or comma-separated)")
    parser.add_argument("--timeout", type=float, default=10.0, help="Per-request timeout in seconds (default: 10)")
    parser.add_argument("--retries", type=int, default=1, help="Retries on transient 429/5xx/network errors (default: 1)")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent HTTP workers (default: 8)")
    parser.add_argument("--dry-run", action="store_true", help="List unique URLs without sending HTTP requests")
    parser.add_argument("--allow-local", action="store_true", help="Allow localhost/127.0.0.1 URLs (for testing)")
    parser.add_argument("--strict", action="store_true", help="Exit 1 when broken links are found")
    parser.add_argument("--strict-warn", action="store_true", help="Exit 1 when 403/429 warnings are found")
    parser.add_argument("--json", action="store_true", help="Print JSON report to stdout")
    parser.add_argument("--serve", action="store_true", help="Launch local web GUI for link checking")
    parser.add_argument("--port", type=int, default=0, help="Port for --serve web GUI (default: auto)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically with --serve")
    return parser


LINK_CHECKER_HTML = Path(__file__).resolve().parent / "link_checker.html"


def handle_link_checker_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    from http import HTTPStatus
    from tools import tool_runtime

    if req_path == "/api/link-checker/scan":
        tgt = str(data.get("target_dir") or (default_root or _REPO_ROOT)).strip()
        ig_doms = split_list_tokens(str(data.get("ignore_domains") or ""))
        ig_paths = split_list_tokens(str(data.get("ignore_paths") or ""))
        res = check_repository_links(
            tgt,
            include_html=bool(data.get("include_html", True)),
            include_tests=bool(data.get("include_tests", False)),
            ignore_paths=ig_paths,
            ignore_domains=ig_doms,
            timeout=float(data.get("timeout") or 10.0),
            retries=int(data.get("retries") if data.get("retries") is not None else 1),
            workers=int(data.get("workers") or 8),
            dry_run=bool(data.get("dry_run", False)),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/link-checker/recheck":
        url = str(data.get("url") or "").strip()
        norm = _normalize_url(url)
        if not norm:
            tool_runtime.send_json(handler, {"ok": False, "error": "Invalid HTTP(S) URL"}, HTTPStatus.BAD_REQUEST)
            return True
        res = check_url(norm, timeout=float(data.get("timeout") or 10.0), retries=1)
        tool_runtime.send_json(handler, {"ok": True, **res})
        return True
    return False


def create_handler(default_root: Path):
    from http import HTTPStatus
    from tools import tool_runtime

    return tool_runtime.make_tool_handler(
        LINK_CHECKER_HTML,
        root_dir=_REPO_ROOT,
        title="External Link Checker",
        extra_html_paths=("/link-checker",),
        on_get=lambda p, _qs: (HTTPStatus.OK, {"ok": True, "root": str(default_root)}) if p == "/api/link-checker/default-root" else None,
        on_post_direct=lambda h, p, d: handle_link_checker_post(h, p, d, default_root=default_root),
    )


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.serve:
        from tools import tool_runtime

        return tool_runtime.run_tool_server(
            create_handler(Path(args.target_dir).expanduser().resolve()),
            port=args.port,
            open_browser=not args.no_browser,
            label="External Link Checker",
        )
    if not args.dry_run and (os.environ.get("AZU_LINK_CHECK_MODE") or "").strip().lower() == "dry_run":
        args.dry_run = True
    ig_paths = [tok for raw in args.ignore_path for tok in split_list_tokens(raw)]
    ig_doms = [tok for raw in args.ignore_domain for tok in split_list_tokens(raw)]
    ig_urls = [tok for raw in args.ignore_url for tok in split_list_tokens(raw)]
    rep = check_repository_links(
        args.target_dir,
        include_html=args.include_html,
        include_tests=args.include_tests,
        ignore_paths=ig_paths,
        ignore_domains=ig_doms,
        ignore_urls=ig_urls,
        timeout=args.timeout,
        retries=args.retries,
        workers=args.workers,
        dry_run=args.dry_run,
        allow_local=args.allow_local,
    )
    md = format_summary_md(rep)
    append_step_summary(md)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(md)
    if not rep.get("ok"):
        return 1
    s = rep["summary"]
    if args.strict and s["broken"] > 0:
        return 1
    if args.strict_warn and (s["broken"] > 0 or s["warn"] > 0):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
