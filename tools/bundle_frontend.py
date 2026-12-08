"""Bundle ordered frontend JS source modules (src/js/*.js) into a single file (stdlib only)."""
from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .json_utils import atomic_write_text
except ImportError:
    from json_utils import atomic_write_text  # type: ignore

DEFAULT_SRC_REL = Path("src") / "js"
DEFAULT_OUT_REL = Path("main.js")


def list_js_modules(root: Path | str, *, src_rel: Path | str = DEFAULT_SRC_REL) -> list[Path]:
    """Return sorted .js files under <root>/<src_rel>, or empty list if missing."""
    src_dir = Path(root) / src_rel
    if not src_dir.is_dir():
        return []
    return sorted(p for p in src_dir.iterdir() if p.is_file() and p.suffix == ".js")


def has_js_modules(root: Path | str, *, src_rel: Path | str = DEFAULT_SRC_REL, marker: str = "") -> bool:
    """Return True when <root>/<src_rel> contains JS modules (and optional marker filename)."""
    src_dir = Path(root) / src_rel
    if marker:
        return (src_dir / marker).is_file()
    return bool(list_js_modules(root, src_rel=src_rel))


def assemble_js(
    root: Path | str,
    *,
    src_rel: Path | str = DEFAULT_SRC_REL,
    overrides: dict[str, str] | None = None,
    add_headers: bool = True,
    _modules: list[Path] | None = None,
) -> str:
    """Concatenate ordered JS modules with section headers; optional in-memory overrides by filename."""
    modules = list_js_modules(root, src_rel=src_rel) if _modules is None else _modules
    if not modules:
        raise FileNotFoundError(f"No JS modules found in {Path(root) / src_rel}")
    ov = overrides or {}
    chunks: list[str] = []
    for mod in modules:
        body = ov[mod.name] if mod.name in ov else mod.read_text(encoding="utf-8")
        if add_headers:
            chunks.append(f"// === {mod.name} ===\n" + body.rstrip() + "\n")
        else:
            chunks.append(body)
    return "\n".join(chunks) if add_headers else "".join(chunks)


def bundle_frontend(
    root: Path | str,
    *,
    src_rel: Path | str = DEFAULT_SRC_REL,
    out_rel: Path | str = DEFAULT_OUT_REL,
    check_only: bool = False,
    add_headers: bool = True,
) -> dict:
    """Assemble modules and atomically write <root>/<out_rel> (or check sync when check_only=True)."""
    root_p = Path(root).resolve()
    out_path = root_p / out_rel
    modules = list_js_modules(root_p, src_rel=src_rel)
    assembled = assemble_js(root_p, src_rel=src_rel, add_headers=add_headers, _modules=modules)
    existing = out_path.read_text(encoding="utf-8") if out_path.is_file() else None
    in_sync = existing == assembled
    written = False
    if not check_only and not in_sync:
        written = atomic_write_text(out_path, assembled)
    return {
        "ok": True,
        "output": out_path.relative_to(root_p).as_posix(),
        "module_count": len(modules),
        "in_sync": in_sync,
        "written": written,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Bundle ordered src/js/*.js modules into a single JS file.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root directory")
    parser.add_argument("--src", default=str(DEFAULT_SRC_REL), help="Relative source JS directory")
    parser.add_argument("--out", default=str(DEFAULT_OUT_REL), help="Relative output JS file path")
    parser.add_argument("--check", action="store_true", help="Exit non-zero if output is out of sync")
    args = parser.parse_args(argv)
    res = bundle_frontend(args.root, src_rel=args.src, out_rel=args.out, check_only=args.check)
    if args.check and not res["in_sync"]:
        print(f"[OUT OF SYNC] {res['output']} needs rebuild ({res['module_count']} modules).")
        return 1
    status = "UPDATED" if res["written"] else "UP TO DATE"
    print(f"[{status}] {res['output']} ({res['module_count']} modules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
