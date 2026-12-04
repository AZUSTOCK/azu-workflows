"""Cross-repository text encoding, null-byte, mojibake & Markdown integrity inspector (pure Python stdlib)."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import sys

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import tool_runtime  # noqa: E402

TEXT_EXTS = {
    ".md", ".markdown", ".txt", ".json", ".jsonc", ".yml", ".yaml", ".toml",
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".html", ".htm", ".css", ".scss", ".less", ".xml", ".svg",
    ".csv", ".tsv", ".ini", ".cfg", ".conf", ".env", ".bat", ".cmd", ".sh", ".ps1",
}
TEXT_NAMES = {
    "LICENSE", "README", "CHANGELOG", "Makefile", "Dockerfile",
    ".gitignore", ".gitattributes", ".editorconfig", ".npmignore",
}
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    ".azu-backups", "backups", ".backups", "dist", "build", ".pytest_cache",
}
MAX_FILE_BYTES = 5 * 1024 * 1024

RE_CTRL = re.compile(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]")
RE_ZERO_WIDTH = re.compile(r"[\u200b-\u200d\u202a-\u202e\u2066-\u2069\ufeff]")
RE_TRAILING_UTF16LE = re.compile(rb"(?:\xff\xfe|\xfe\xff)?(?:[\x20-\x7e\r\n\t]\x00){3,}$")


def _is_text_candidate(path: Path) -> bool:
    if path.name in TEXT_NAMES:
        return True
    return path.suffix.lower() in TEXT_EXTS


def _line_number_at(text: str, index: int) -> int:
    return text.count("\n", 0, max(0, index)) + 1


def _detect_full_utf16(raw: bytes) -> str | None:
    if raw.startswith(b"\xff\xfe"):
        return "utf-16-le"
    if raw.startswith(b"\xfe\xff"):
        return "utf-16-be"
    if len(raw) >= 8 and len(raw) % 2 == 0:
        even_zeros = sum(1 for i in range(0, min(len(raw), 200), 2) if raw[i] == 0)
        odd_zeros = sum(1 for i in range(1, min(len(raw), 200), 2) if raw[i] == 0)
        sample_pairs = min(len(raw), 200) // 2
        if sample_pairs >= 4:
            if odd_zeros >= sample_pairs * 0.7 and even_zeros <= sample_pairs * 0.1:
                return "utf-16-le"
            if even_zeros >= sample_pairs * 0.7 and odd_zeros <= sample_pairs * 0.1:
                return "utf-16-be"
    return None


def inspect_file(path: Path, rel_path: str = "") -> dict:
    """Inspect a single text/code/Markdown file for encoding, NUL bytes, mojibake, and syntax issues."""
    raw = path.read_bytes()
    size = len(raw)
    issues: list[dict] = []
    auto_fixable = False

    def _add(code: str, severity: str, detail: str, fixable: bool = False) -> None:
        nonlocal auto_fixable
        if fixable:
            auto_fixable = True
        issues.append({"code": code, "severity": severity, "detail": detail, "fixable": fixable})

    full_utf16 = _detect_full_utf16(raw)
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    if has_bom:
        _add("UTF8_BOM", "warn", "UTF-8 BOM (EF BB BF) at start of file", fixable=True)

    nul_count = raw.count(b"\x00")
    trailing_utf16 = bool(not full_utf16 and nul_count > 0 and RE_TRAILING_UTF16LE.search(raw))
    if full_utf16:
        _add("INVALID_UTF8", "error", f"Encoded as {full_utf16.upper()} instead of UTF-8", fixable=True)
    elif nul_count > 0:
        if trailing_utf16:
            _add("NULL_BYTES", "error", f"{nul_count} NUL bytes (trailing UTF-16LE fragment appended)", fixable=True)
        else:
            _add("NULL_BYTES", "error", f"{nul_count} NUL (0x00) bytes found", fixable=True)

    text: str | None = None
    if full_utf16:
        try:
            text = raw.decode(full_utf16).lstrip("\ufeff")
        except UnicodeDecodeError as exc:
            _add("INVALID_UTF8", "error", f"UTF-16 decode error: {exc}", fixable=False)
    else:
        body = raw[3:] if has_bom else raw
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError as exc:
            _add("INVALID_UTF8", "error", f"Invalid UTF-8 at byte {exc.start}: {exc.reason}", fixable=False)

    if text is not None:
        fffd_idx = text.find("\ufffd")
        if fffd_idx != -1:
            cnt = text.count("\ufffd")
            ln = _line_number_at(text, fffd_idx)
            _add("MOJIBAKE_FFFD", "error", f"{cnt} replacement char(s) U+FFFD (first at line {ln})", fixable=False)

        ctrl_matches = list(RE_CTRL.finditer(text))
        if ctrl_matches:
            ln = _line_number_at(text, ctrl_matches[0].start())
            _add("CONTROL_CHARS", "warn", f"{len(ctrl_matches)} control char(s) (first at line {ln})", fixable=True)

        zw_matches = list(RE_ZERO_WIDTH.finditer(text))
        if zw_matches:
            ln = _line_number_at(text, zw_matches[0].start())
            _add("ZERO_WIDTH", "warn", f"{len(zw_matches)} invisible/zero-width char(s) (first at line {ln})", fixable=True)

        crlf_cnt = text.count("\r\n")
        lf_only_cnt = text.count("\n") - crlf_cnt
        if crlf_cnt > 0 and lf_only_cnt > 0:
            _add("MIXED_EOL", "info", f"Mixed line endings ({crlf_cnt} CRLF / {lf_only_cnt} LF)", fixable=True)

        if path.suffix.lower() == ".json":
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                _add("JSON_SYNTAX", "error", f"JSON error at L{exc.lineno}:C{exc.colno} ({exc.msg})", fixable=False)

        if path.suffix.lower() in (".md", ".markdown"):
            fence_open = False
            open_line = 0
            for idx, line in enumerate(text.splitlines(), 1):
                stripped = line.lstrip()
                if stripped.startswith("```"):
                    if not fence_open:
                        fence_open = True
                        open_line = idx
                    else:
                        fence_open = False
            if fence_open:
                _add("MD_FENCE_UNCLOSED", "warn", f"Unclosed code fence starting at line {open_line}", fixable=False)

    severities = {it["severity"] for it in issues}
    status = "error" if "error" in severities else ("warn" if "warn" in severities else ("info" if "info" in severities else "clean"))
    return {
        "rel_path": rel_path or path.name,
        "size": size,
        "status": status,
        "auto_fixable": auto_fixable,
        "issues": issues,
    }


def scan_directory(target_dir: str) -> dict:
    """Scan a target folder for text encoding, null-byte, mojibake, and Markdown/JSON issues."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    items: list[dict] = []
    skipped_large = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
            continue
        if not _is_text_candidate(path):
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                skipped_large += 1
                continue
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        items.append(inspect_file(path, rel))

    summary = {
        "total": len(items),
        "error": sum(1 for x in items if x["status"] == "error"),
        "warn": sum(1 for x in items if x["status"] == "warn"),
        "info": sum(1 for x in items if x["status"] == "info"),
        "clean": sum(1 for x in items if x["status"] == "clean"),
        "fixable": sum(1 for x in items if x["auto_fixable"]),
        "skipped_large": skipped_large,
    }
    return {"ok": True, "target_dir": str(root), "items": items, "summary": summary}


def fix_files(target_dir: str, rel_paths: list[str]) -> dict:
    """Safely fix auto-fixable encoding/NUL/BOM/EOL issues with automatic backup."""
    root = Path(target_dir).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_rel = f".azu-backups/text_fix_{ts}"
    backup_root = root / backup_rel
    fixed: list[str] = []
    skipped: list[str] = []

    for rel in rel_paths:
        target = (root / rel).resolve()
        if not target.is_file() or not target.is_relative_to(root):
            continue
        raw = target.read_bytes()
        full_utf16 = _detect_full_utf16(raw)
        if full_utf16:
            try:
                text = raw.decode(full_utf16).lstrip("\ufeff")
            except UnicodeDecodeError:
                skipped.append(rel)
                continue
        else:
            body = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
            if b"\x00" in body:
                m = RE_TRAILING_UTF16LE.search(body)
                if m:
                    body = body[:m.start()]
                body = body.replace(b"\x00", b"")
            try:
                text = body.decode("utf-8")
            except UnicodeDecodeError:
                skipped.append(rel)
                continue

        text = RE_CTRL.sub("", text)
        text = RE_ZERO_WIDTH.sub("", text)
        eol = "\r\n" if target.suffix.lower() in (".bat", ".cmd") else "\n"
        if ("\r\n" in text and "\n" in text.replace("\r\n", "")) or (eol == "\r\n" and "\r\n" not in text and "\n" in text):
            text = text.replace("\r\n", "\n").replace("\n", eol)

        new_bytes = text.encode("utf-8")
        if new_bytes == raw:
            skipped.append(rel)
            continue

        bk = backup_root / rel
        bk.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, bk)
        target.write_bytes(new_bytes)
        fixed.append(rel)

    return {
        "ok": True,
        "fixed": fixed,
        "skipped": skipped,
        "count": len(fixed),
        "backup_dir": backup_rel if fixed else "",
    }


def handle_text_post(sub_path: str, body: dict) -> dict | None:
    if sub_path == "/api/text-inspector/scan":
        return scan_directory(body.get("target_dir") or str(WF_ROOT))
    if sub_path == "/api/text-inspector/fix":
        return fix_files(body.get("target_dir") or "", list(body.get("rel_paths") or []))
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Cross-repository Text Encoding, NUL-Byte & Markdown Inspector")
    parser.add_argument("target", nargs="?", default="", help="Optional folder path for CLI scan mode")
    parser.add_argument("--fix", action="store_true", help="Auto-fix safe issues (with backup) in CLI mode")
    parser.add_argument("--json", action="store_true", help="Output JSON report in CLI mode")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Default folder for GUI mode")
    parser.add_argument("--port", type=int, default=8779, help="Port to bind in GUI mode")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)

    if args.target:
        res = scan_directory(args.target)
        if not res.get("ok"):
            print(res.get("error"), file=sys.stderr)
            return 2
        if args.fix:
            fixable_paths = [it["rel_path"] for it in res["items"] if it["auto_fixable"]]
            fix_res = fix_files(args.target, fixable_paths) if fixable_paths else {"ok": True, "fixed": [], "count": 0, "backup_dir": ""}
            res = scan_directory(args.target)
            res["fix_result"] = fix_res
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            s = res["summary"]
            print(f"Scanned {s['total']} files in {res['target_dir']} | error={s['error']} warn={s['warn']} info={s['info']} clean={s['clean']}")
            for it in res["items"]:
                if it["status"] == "clean":
                    continue
                tags = "; ".join(f"[{x['severity'].upper()}:{x['code']}] {x['detail']}" for x in it["issues"])
                print(f"  {it['rel_path']}: {tags}")
            if "fix_result" in res:
                fr = res["fix_result"]
                if fr["count"]:
                    print(f"Auto-fixed {fr['count']} file(s): {', '.join(fr['fixed'])} (Backup: {fr['backup_dir']})")
                elif fr.get("skipped"):
                    print(f"Skipped {len(fr['skipped'])} file(s): {', '.join(fr['skipped'])}")
                else:
                    print("No auto-fixable issues found.")
        return 1 if res["summary"]["error"] > 0 else 0

    def _on_get(path, _qs):
        if path == "/api/text-inspector/default-root":
            return (200, {"ok": True, "target_dir": str(args.root.expanduser().resolve())})
        return None

    def _on_post(path, body):
        res = handle_text_post(path, body)
        return (200, res) if res is not None else None

    return tool_runtime.serve_tool(
        TOOLS_DIR / "text_inspector.html",
        root_dir=WF_ROOT,
        title="Text & Encoding Inspector",
        default_port=args.port,
        argv=["--no-open"] if args.no_open else [],
        on_get=_on_get,
        on_post=_on_post,
        guide_path=TOOLS_DIR / "GUIDE.md",
        version_targets={"tool": ["tools/text_inspector.py", "tools/text_inspector.html"]},
    )


if __name__ == "__main__":
    raise SystemExit(main())
