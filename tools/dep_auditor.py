"""AZUSTOCK Workflow Action 與依賴版本稽核器 (Dependency & Workflow Auditor).

Scans .github/workflows/*.yml (both third-party GitHub Actions and internal reusable
workflows), pyproject.toml, requirements*.txt, and package.json, highlighting outdated
or unpinned action refs with one-click atomic major-version upgrades.
"""
from __future__ import annotations

import difflib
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

from tools import atomic_io, tool_runtime  # noqa: E402

DEP_AUDITOR_HTML = TOOLS_DIR / "dep_auditor.html"

RECOMMENDED_ACTIONS: dict[str, str] = {
    "actions/checkout": "v4",
    "actions/setup-python": "v5",
    "actions/setup-node": "v4",
    "actions/cache": "v4",
    "actions/upload-artifact": "v4",
    "actions/download-artifact": "v4",
    "actions/upload-pages-artifact": "v3",
    "actions/deploy-pages": "v4",
    "actions/configure-pages": "v5",
    "softprops/action-gh-release": "v2",
    "pypa/gh-action-pypi-publish": "release/v1",
}

_USES_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^'\"#\s]+)['\"]?")
_MAJOR_RE = re.compile(r"^v(\d+)(?:\.\d+)*$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$", re.I)


def _audit_workflows(root: Path) -> list[dict]:
    wf_dir = root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    items: list[dict] = []
    for yml in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
        rel = yml.relative_to(root).as_posix()
        lines = yml.read_text(encoding="utf-8", errors="ignore").splitlines()
        for ln_no, line in enumerate(lines, 1):
            m = _USES_RE.match(line)
            if not m:
                continue
            raw_ref = m.group(1).strip()
            if raw_ref.startswith("./") or raw_ref.startswith("docker://"):
                continue
            if "@" in raw_ref:
                action_name, ref = raw_ref.rsplit("@", 1)
            else:
                action_name, ref = raw_ref, ""
            is_reusable = ".github/workflows/" in action_name
            kind = "reusable_workflow" if is_reusable else "third_party_action"
            recommended = RECOMMENDED_ACTIONS.get(action_name, "")
            status = "ok"
            note = "版本為最新建議值"
            upgrade_to = ""

            if is_reusable:
                if ref in ("main", "master"):
                    status = "info"
                    note = f"追蹤內部 Reusable Workflow ({ref} 分支)"
                else:
                    status = "ok"
                    note = f"已鎖定 Reusable Workflow ({ref})"
            else:
                if not ref:
                    status = "warn"
                    note = "未指定版本標籤或 SHA"
                elif ref in ("main", "master"):
                    status = "warn"
                    note = f"第三方 Action 使用浮動分支 @{ref}，建議改用穩定版本"
                    if recommended:
                        upgrade_to = f"{action_name}@{recommended}"
                elif _SHA_RE.match(ref):
                    status = "ok"
                    note = "已鎖定 40 碼 Commit SHA"
                elif recommended:
                    m_cur = _MAJOR_RE.match(ref)
                    m_rec = _MAJOR_RE.match(recommended)
                    if m_cur and m_rec:
                        if int(m_cur.group(1)) < int(m_rec.group(1)):
                            status = "outdated"
                            note = f"可升級至建議主版本 @{recommended}"
                            upgrade_to = f"{action_name}@{recommended}"
                        else:
                            status = "ok"
                            note = f"符合建議主版本 @{recommended}"
                    elif ref != recommended:
                        status = "info"
                        note = f"參考建議版本 @{recommended}"
                else:
                    status = "ok"
                    note = f"使用版本 @{ref}"

            items.append({
                "file": rel,
                "line": ln_no,
                "kind": kind,
                "action": action_name,
                "ref": ref,
                "raw_ref": raw_ref,
                "recommended": recommended,
                "upgrade_to": upgrade_to,
                "status": status,
                "note": note,
            })
    return items


def _audit_packages(root: Path) -> list[dict]:
    deps: list[dict] = []
    # 1. pyproject.toml (zero-dep lightweight parser)
    pp = root / "pyproject.toml"
    if pp.is_file():
        txt = pp.read_text(encoding="utf-8", errors="ignore")
        m_py = re.search(r'requires-python\s*=\s*["\']([^"\']+)["\']', txt)
        if m_py:
            deps.append({"source": "pyproject.toml", "ecosystem": "python", "name": "requires-python", "spec": m_py.group(1), "group": "runtime"})
        m_deps = re.search(r"dependencies\s*=\s*\[([\s\S]*?)\]", txt)
        if m_deps:
            for item in re.findall(r'["\']([^"\']+)["\']', m_deps.group(1)):
                m_nm = re.match(r"^([A-Za-z0-9_.-]+)(.*)$", item.strip())
                if m_nm:
                    deps.append({"source": "pyproject.toml", "ecosystem": "python", "name": m_nm.group(1), "spec": m_nm.group(2).strip() or "*", "group": "dependencies"})

    # 2. requirements*.txt
    for req in sorted(root.glob("requirements*.txt")):
        for line in req.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.split("#", 1)[0].strip()
            if not s or s.startswith("-"):
                continue
            m_nm = re.match(r"^([A-Za-z0-9_.-]+)(.*)$", s)
            if m_nm:
                deps.append({"source": req.name, "ecosystem": "python", "name": m_nm.group(1), "spec": m_nm.group(2).strip() or "*", "group": "requirements"})

    # 3. package.json
    pj = root / "package.json"
    if pj.is_file():
        try:
            pdata = json.loads(pj.read_text(encoding="utf-8"))
            for grp in ("dependencies", "devDependencies"):
                block = pdata.get(grp)
                if isinstance(block, dict):
                    for nm, spec in sorted(block.items()):
                        deps.append({"source": "package.json", "ecosystem": "node", "name": str(nm), "spec": str(spec), "group": grp})
        except (OSError, ValueError):
            return deps
    return deps


def audit_dependencies_and_workflows(target_dir: str) -> dict:
    """Scan workflows and dependency manifests for a target repository."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return {"ok": False, "error": f"目錄不存在：{root}"}
    wf_items = _audit_workflows(root)
    pkg_items = _audit_packages(root)
    outdated = sum(1 for x in wf_items if x["status"] in ("outdated", "warn"))
    reusable = sum(1 for x in wf_items if x["kind"] == "reusable_workflow")
    return {
        "ok": True,
        "target_dir": str(root),
        "summary": {
            "workflow_uses": len(wf_items),
            "outdated_or_warn": outdated,
            "reusable_workflows": reusable,
            "packages": len(pkg_items),
        },
        "workflows": wf_items,
        "packages": pkg_items,
    }


def upgrade_workflow_action(target_dir: str, rel_file: str, old_ref: str, new_ref: str) -> dict:
    """Atomically replace a specific Action uses: reference in a workflow YAML file."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    wf_path = (root / rel_file).resolve()
    try:
        wf_path.relative_to(root / ".github" / "workflows")
    except ValueError:
        return {"ok": False, "error": "僅允許修改 .github/workflows/ 內的檔案"}
    if not wf_path.is_file():
        return {"ok": False, "error": f"找不到檔案：{rel_file}"}
    old_s = str(old_ref or "").strip()
    new_s = str(new_ref or "").strip()
    if not old_s or not new_s or old_s == new_s:
        return {"ok": False, "error": "無效的升級目標"}
    txt = wf_path.read_text(encoding="utf-8")
    if old_s not in txt:
        return {"ok": False, "error": f"檔案中找不到 {old_s}"}
    updated = txt.replace(old_s, new_s)
    count = txt.count(old_s)
    atomic_io.atomic_write_text(wf_path, updated)
    return {"ok": True, "file": rel_file, "replaced": count, "old_ref": old_s, "new_ref": new_s}


def preview_workflow_upgrades(target_dir: str, items: list[dict] | None = None) -> dict:
    """Preview unified YAML diffs for one or more workflow Action upgrades without writing."""
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return {"ok": False, "error": f"目錄不存在：{root}"}
    if items is None:
        rep = audit_dependencies_and_workflows(str(root))
        if not rep.get("ok"):
            return rep
        items = [
            {"file": w["file"], "old_ref": w["raw_ref"], "new_ref": w["upgrade_to"]}
            for w in (rep.get("workflows") or [])
            if w.get("upgrade_to")
        ]
    grouped: dict[str, list[tuple[str, str]]] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        rel = str(it.get("file") or "").strip()
        old_s = str(it.get("old_ref") or "").strip()
        new_s = str(it.get("new_ref") or "").strip()
        if rel and old_s and new_s and old_s != new_s:
            grouped.setdefault(rel, []).append((old_s, new_s))

    diffs: list[dict] = []
    total_rep = 0
    wf_base = (root / ".github" / "workflows").resolve()
    for rel, pairs in sorted(grouped.items()):
        wf_path = (root / rel).resolve()
        try:
            wf_path.relative_to(wf_base)
        except ValueError:
            continue
        if not wf_path.is_file():
            continue
        before = wf_path.read_text(encoding="utf-8")
        after = before
        rep_cnt = 0
        for old_s, new_s in pairs:
            if old_s in after:
                rep_cnt += after.count(old_s)
                after = after.replace(old_s, new_s)
        if rep_cnt > 0 and after != before:
            udiff = "".join(
                difflib.unified_diff(
                    before.splitlines(keepends=True),
                    after.splitlines(keepends=True),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                    n=2,
                )
            )
            diffs.append({
                "file": rel,
                "replacements": rep_cnt,
                "diff": udiff,
            })
            total_rep += rep_cnt
    return {
        "ok": True,
        "target_dir": str(root),
        "total_files": len(diffs),
        "total_replacements": total_rep,
        "diffs": diffs,
    }


def handle_dep_auditor_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    tgt = str(data.get("target_dir") or (default_root or REPO_ROOT)).strip()
    if req_path == "/api/dep-auditor/scan":
        tool_runtime.send_json(handler, audit_dependencies_and_workflows(tgt))
        return True
    if req_path == "/api/dep-auditor/preview-upgrade":
        items = data.get("items") if isinstance(data.get("items"), list) else None
        res = preview_workflow_upgrades(tgt, items=items)
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    if req_path == "/api/dep-auditor/upgrade":
        res = upgrade_workflow_action(
            tgt,
            str(data.get("file") or ""),
            str(data.get("old_ref") or ""),
            str(data.get("new_ref") or ""),
        )
        tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
        return True
    return False


def create_handler(default_root: Path):
    return tool_runtime.make_tool_handler(
        DEP_AUDITOR_HTML,
        root_dir=REPO_ROOT,
        title="Workflow & Dependency Auditor",
        extra_html_paths=("/dep-auditor",),
        on_get=lambda p, _qs: (HTTPStatus.OK, {"ok": True, "root": str(default_root)}) if p == "/api/dep-auditor/default-root" else None,
        on_post_direct=lambda h, p, d: handle_dep_auditor_post(h, p, d, default_root=default_root),
    )


def main(argv=None) -> int:
    return tool_runtime.run_audit_tool_cli(
        argv,
        description="AZUSTOCK Workflow Action & Dependency Auditor",
        label="Dep Auditor",
        default_root=REPO_ROOT,
        scan_fn=audit_dependencies_and_workflows,
        format_summary=lambda rep: (
            f"Dep Auditor: workflow_uses={(rep.get('summary') or {}).get('workflow_uses', 0)} "
            f"outdated_or_warn={(rep.get('summary') or {}).get('outdated_or_warn', 0)} "
            f"reusable={(rep.get('summary') or {}).get('reusable_workflows', 0)} "
            f"packages={(rep.get('summary') or {}).get('packages', 0)}"
        ),
        has_failure=lambda rep: (
            not rep.get("ok")
            or (rep.get("summary") or {}).get("outdated_or_warn", 0) > 0
        ),
        create_handler_fn=create_handler,
        check_help="Run CLI audit and exit non-zero if outdated/warn Actions exist",
    )


if __name__ == "__main__":
    raise SystemExit(main())
