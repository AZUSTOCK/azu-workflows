"""AZUSTOCK SVG 圖示工作台 (SVG Auditor GUI & Registry Editor).

Auto-detects tools/svgs.json, tools/config/svgs.json, or any *svgs*.json in a target
repository, visualizes all SVG keys (including array variants) with usage references
across code and Markdown articles, supports in-place key renaming, selective unused-key
management, and atomic SVG optimization/writing.
"""
from __future__ import annotations

import json
import re
import sys
from http import HTTPStatus
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
for _p in (str(REPO_ROOT), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tools import atomic_io, svg_auditor, tool_runtime  # noqa: E402

SVG_STUDIO_HTML = TOOLS_DIR / "svg_studio.html"
# Match JS identifier / camelCase convention used by site_config.py (no hyphens)
_SVG_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_SVG_SCRIPT_RE = re.compile(r"<\s*script\b", re.IGNORECASE)


def find_svgs_json(root: Path) -> Path | None:
    """Locate the primary svgs.json registry in a repository."""
    return svg_auditor.find_svgs_file(root)


def optimize_svg_markup(raw: str, *, to_current_color: bool = True) -> str:
    """Clean and normalize raw SVG markup for compact registry storage."""
    s = str(raw or "").strip()
    if not s:
        return ""
    s = re.sub(r"<\?xml[\s\S]*?\?>", "", s, flags=re.I)
    s = re.sub(r"<!DOCTYPE[\s\S]*?>", "", s, flags=re.I)
    s = re.sub(r"<!--[\s\S]*?-->", "", s)
    # Strip editor-specific namespaces & attributes
    s = re.sub(r'\s+(?:xmlns:(?:inkscape|sodipodi|xlink)|inkscape:[a-z0-9_-]+|sodipodi:[a-z0-9_-]+|data-name)="[^"]*"', "", s, flags=re.I)
    s = re.sub(r'\s+xmlns="http://www\.w3\.org/2000/svg"', "", s, flags=re.I)
    if to_current_color:
        s = re.sub(
            r'\b(fill|stroke)="(#[0-9a-fA-F]{3,8}|black|white|rgb\([^)]*\))"',
            r'\1="currentColor"',
            s,
            flags=re.I,
        )
    s = re.sub(r">\s+<", "><", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _validate_single_svg(raw: str, *, optimize: bool, to_current_color: bool) -> tuple[str | None, str]:
    cleaned = optimize_svg_markup(raw, to_current_color=to_current_color) if optimize else str(raw or "").strip()
    low = cleaned.lower()
    if not low.startswith("<svg") or "</svg>" not in low:
        return None, "SVG 內容必須包含完整的 SVG 根標籤"
    if _SVG_SCRIPT_RE.search(cleaned):
        return None, "SVG 內容不可包含 script 標籤"
    return cleaned, ""


def scan_svg_workspace(target_dir: str, registry_rel: str = "") -> dict:
    """Scan a repository's SVG registry and return visual items + audit metrics."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return {"ok": False, "error": f"目錄不存在：{root}"}
    reg_path = (root / registry_rel).resolve() if str(registry_rel or "").strip() else find_svgs_json(root)
    if reg_path is None or not reg_path.is_file():
        return {
            "ok": True,
            "target_dir": str(root),
            "registry_rel": "",
            "found": False,
            "items": [],
            "summary": {"total": 0, "used": 0, "unused": 0, "missing_refs": 0, "inline_svgs": 0},
            "missing_refs": [],
            "inline_svgs": [],
        }
    try:
        reg_rel = reg_path.relative_to(root).as_posix()
    except ValueError:
        return {"ok": False, "error": "svgs.json 路徑超出目標專案目錄"}
    try:
        raw_map = json.loads(reg_path.read_text(encoding="utf-8"))
        if not isinstance(raw_map, dict):
            raise ValueError("svgs.json 根節點必須是 JSON 物件")
    except Exception as exc:
        return {"ok": False, "error": f"解析 {reg_rel} 失敗：{exc}"}

    refs_map: dict[str, list[str]] = {str(k): [] for k in raw_map.keys()}
    missing_refs: list[dict] = []
    inline_svgs: list[dict] = []
    try:
        rep = svg_auditor.audit_svgs(root, svgs_file=reg_path)
        if rep.get("ok"):
            for k, flist in (rep.get("key_refs") or {}).items():
                refs_map[str(k)] = list(flist)
            missing_refs = list(rep.get("missing_refs") or [])[:50]
            inline_svgs = list(rep.get("inline_svgs") or [])[:50]
    except (OSError, ValueError):
        missing_refs = []

    items: list[dict] = []
    used_cnt = 0
    for k in sorted(raw_map.keys(), key=lambda x: str(x).lower()):
        raw_val = raw_map[k]
        if isinstance(raw_val, list):
            variants = [str(v or "") for v in raw_val if isinstance(v, str)]
            is_array = True
            svg_str = variants[0] if variants else ""
            byte_len = len(json.dumps(variants, ensure_ascii=False).encode("utf-8"))
        else:
            svg_str = str(raw_val or "")
            variants = [svg_str] if svg_str else []
            is_array = False
            byte_len = len(svg_str.encode("utf-8"))
        files = refs_map.get(str(k), [])
        used = len(files) > 0
        if used:
            used_cnt += 1
        items.append({
            "key": str(k),
            "svg": svg_str,
            "is_array": is_array,
            "variants": variants,
            "bytes": byte_len,
            "used": used,
            "ref_count": len(files),
            "refs": files[:15],
        })
    return {
        "ok": True,
        "target_dir": str(root),
        "registry_rel": reg_rel,
        "found": True,
        "items": items,
        "summary": {
            "total": len(items),
            "used": used_cnt,
            "unused": len(items) - used_cnt,
            "missing_refs": len(missing_refs),
            "inline_svgs": len(inline_svgs),
        },
        "missing_refs": missing_refs,
        "inline_svgs": inline_svgs,
    }


def upsert_svg_key(
    target_dir: str,
    key: str,
    svg_markup: str | list[str],
    *,
    optimize: bool = True,
    to_current_color: bool = True,
    registry_rel: str = "",
    old_key: str = "",
) -> dict:
    """Insert, update, or rename a single/array SVG key in svgs.json atomically."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return {"ok": False, "error": f"目錄不存在：{root}"}
    k = str(key or "").strip()
    if not _SVG_KEY_RE.match(k):
        return {"ok": False, "error": "Key 名稱僅限英數字與底線（建議駝峰式，不可含連字號），且以字母或底線開頭"}

    if isinstance(svg_markup, list):
        cleaned_list: list[str] = []
        for idx, item in enumerate(svg_markup, 1):
            c_item, err = _validate_single_svg(str(item or ""), optimize=optimize, to_current_color=to_current_color)
            if err:
                return {"ok": False, "error": f"變體 #{idx}：{err}"}
            cleaned_list.append(c_item or "")
        if not cleaned_list:
            return {"ok": False, "error": "多圖示組至少需要 1 個有效的 SVG 變體"}
        stored_val: str | list[str] = cleaned_list
    else:
        c_one, err = _validate_single_svg(str(svg_markup or ""), optimize=optimize, to_current_color=to_current_color)
        if err:
            return {"ok": False, "error": err}
        stored_val = c_one or ""

    reg_path = (root / registry_rel).resolve() if str(registry_rel or "").strip() else (find_svgs_json(root) or (root / "tools" / "svgs.json"))
    try:
        reg_path.relative_to(root)
    except ValueError:
        return {"ok": False, "error": "svgs.json 路徑超出目標專案目錄"}
    data: dict = {}
    if reg_path.is_file():
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"ok": False, "error": "svgs.json 格式錯誤"}

    old_k = str(old_key or "").strip()
    renamed_from = ""
    if old_k and old_k != k:
        if old_k not in data:
            return {"ok": False, "error": f"找不到原 Key：{old_k}"}
        if k in data:
            return {"ok": False, "error": f"目標 Key「{k}」已存在，請改用其他名稱"}
        new_data: dict = {}
        for cur_k, cur_v in data.items():
            if cur_k == old_k:
                new_data[k] = stored_val
            else:
                new_data[cur_k] = cur_v
        data = new_data
        existed = True
        renamed_from = old_k
    else:
        existed = k in data
        data[k] = stored_val

    reg_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_io.atomic_write_text(reg_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    is_arr = isinstance(stored_val, list)
    return {
        "ok": True,
        "key": k,
        "renamed_from": renamed_from,
        "updated": existed,
        "is_array": is_arr,
        "svg": stored_val[0] if is_arr else stored_val,
        "variants": stored_val if is_arr else [stored_val],
        "registry_rel": reg_path.relative_to(root).as_posix(),
    }


def delete_svg_keys(target_dir: str, keys: list[str], *, registry_rel: str = "") -> dict:
    """Remove one or more keys from the repository's svgs.json atomically."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    reg_path = (root / registry_rel).resolve() if str(registry_rel or "").strip() else find_svgs_json(root)
    if reg_path is None or not reg_path.is_file():
        return {"ok": False, "error": "找不到 svgs.json"}
    try:
        reg_path.relative_to(root)
    except ValueError:
        return {"ok": False, "error": "svgs.json 路徑超出目標專案目錄"}
    data = json.loads(reg_path.read_text(encoding="utf-8"))
    removed: list[str] = []
    for k in (keys or []):
        ks = str(k).strip()
        if ks in data:
            del data[ks]
            removed.append(ks)
    if removed:
        atomic_io.atomic_write_text(reg_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return {"ok": True, "removed": removed, "count": len(removed)}


def handle_svg_studio_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    """Dispatch /api/svg-studio/* POST endpoints for standalone & Hub servers."""
    tgt = str(data.get("target_dir") or (default_root or REPO_ROOT)).strip()
    reg_rel = str(data.get("registry_rel") or "").strip()
    if req_path == "/api/svg-studio/scan":
        tool_runtime.send_json(handler, scan_svg_workspace(tgt, registry_rel=reg_rel))
        return True
    if req_path == "/api/svg-studio/optimize":
        cc = bool(data.get("to_current_color", True))
        if isinstance(data.get("variants"), list):
            opt_list = [optimize_svg_markup(str(v or ""), to_current_color=cc) for v in data["variants"]]
            total_bytes = len(json.dumps(opt_list, ensure_ascii=False).encode("utf-8"))
            tool_runtime.send_json(handler, {"ok": True, "variants": opt_list, "bytes": total_bytes})
            return True
        raw = str(data.get("svg") or "")
        opt = optimize_svg_markup(raw, to_current_color=cc)
        tool_runtime.send_json(handler, {"ok": True, "svg": opt, "bytes": len(opt.encode("utf-8"))})
        return True
    if req_path == "/api/svg-studio/save":
        is_array = bool(data.get("is_array"))
        payload_svg: str | list[str] = (
            [str(v or "") for v in (data.get("variants") or [])]
            if is_array
            else str(data.get("svg") or "")
        )
        res = upsert_svg_key(
            tgt,
            str(data.get("key") or ""),
            payload_svg,
            optimize=bool(data.get("optimize", True)),
            to_current_color=bool(data.get("to_current_color", True)),
            registry_rel=reg_rel,
            old_key=str(data.get("old_key") or "").strip(),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/svg-studio/delete":
        res = delete_svg_keys(tgt, list(data.get("keys") or []), registry_rel=reg_rel)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    return False


def create_handler(default_root: Path):
    return tool_runtime.make_tool_handler(
        SVG_STUDIO_HTML,
        root_dir=REPO_ROOT,
        title="SVG Icon Studio",
        extra_html_paths=("/svg-studio",),
        on_get=lambda p, _qs: (HTTPStatus.OK, {"ok": True, "root": str(default_root)}) if p == "/api/svg-studio/default-root" else None,
        on_post_direct=lambda h, p, d: handle_svg_studio_post(h, p, d, default_root=default_root),
    )


def main(argv=None) -> int:
    return tool_runtime.run_audit_tool_cli(
        argv,
        description="AZUSTOCK SVG Icon Studio",
        label="SVG Studio",
        default_root=REPO_ROOT,
        scan_fn=scan_svg_workspace,
        format_summary=lambda rep: (
            f"SVG Studio ({rep.get('registry_rel') or 'not found'}): "
            f"total={(rep.get('summary') or {}).get('total', 0)} "
            f"used={(rep.get('summary') or {}).get('used', 0)} "
            f"unused={(rep.get('summary') or {}).get('unused', 0)} "
            f"missing={(rep.get('summary') or {}).get('missing_refs', 0)}"
        ),
        has_failure=lambda rep: (
            not rep.get("ok")
            or (rep.get("summary") or {}).get("unused", 0) > 0
            or (rep.get("summary") or {}).get("missing_refs", 0) > 0
        ),
        create_handler_fn=create_handler,
        check_help="Run CLI audit and exit non-zero on unused/missing SVG refs",
    )


if __name__ == "__main__":
    raise SystemExit(main())
