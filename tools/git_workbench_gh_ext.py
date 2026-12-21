"""Extended GitHub CLI operations for Git Workbench: Issues, Variables, Repo Meta, Pages & Token Scopes."""
from __future__ import annotations

import json
import re
from http import HTTPStatus
from pathlib import Path
from typing import Any

from tools import tool_runtime

_VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_TOPIC_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,49}$")
_ISSUE_NUM_RE = re.compile(r"^\d{1,8}$")


def _resolve_repo(target_dir: str | Path) -> tuple[Path | None, str]:
    return tool_runtime.resolve_git_repo(target_dir)


def _run_gh(root: Path, args: list[str], *, timeout: int = 20) -> tuple[int, str, str]:
    from tools import git_workbench as _gw
    return _gw._run_gh(root, args, timeout=timeout)


def parse_gh_token_scopes(auth_output: str) -> list[str]:
    """Extract active account token scopes from `gh auth status` output."""
    blocks: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw in str(auth_output or "").splitlines():
        ln = raw.strip()
        if re.search(r"Logged in to\s+\S+\s+(?:account|as)\s+", ln, re.IGNORECASE):
            cur = {"active": False, "scopes": []}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        if "Active account:" in ln:
            cur["active"] = "true" in ln.lower()
        elif "Token scopes:" in ln:
            raw_sc = ln.split("Token scopes:", 1)[1]
            cur["scopes"] = [s.strip().strip("'\"") for s in raw_sc.split(",") if s.strip().strip("'\"")]
    for blk in blocks:
        if blk["active"]:
            return list(blk["scopes"])
    return list(blocks[0]["scopes"]) if blocks else []


def gh_issues_list(target_dir: str | Path, *, state: str = "open", limit: int = 20) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    st = state if state in ("open", "closed", "all") else "open"
    cap = str(max(1, min(int(limit or 20), 50)))
    rc, out, ferr = _run_gh(
        root,
        ["issue", "list", "--state", st, "--limit", cap, "--json", "number,title,state,labels,author,url,createdAt"],
    )
    if rc != 0:
        return {"ok": False, "error": (ferr or out or "gh issue list failed").strip()}
    try:
        items = json.loads(out or "[]")
    except json.JSONDecodeError:
        items = []
    return {"ok": True, "issues": items if isinstance(items, list) else []}


def gh_issue_create(target_dir: str | Path, title: str, body: str = "", labels: str = "") -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    t = str(title or "").strip()
    if not t:
        return {"ok": False, "error": "Issue title is required"}
    args = ["issue", "create", "--title", t, "--body", str(body or "")]
    lbls = [x.strip() for x in str(labels or "").split(",") if x.strip()]
    for lb in lbls[:5]:
        args.extend(["--label", lb])
    rc, out, ferr = _run_gh(root, args, timeout=25)
    if rc != 0:
        return {"ok": False, "error": (ferr or out or "gh issue create failed").strip()}
    return {"ok": True, "url": out.strip(), "output": (out or ferr).strip()}


def gh_issue_toggle(target_dir: str | Path, number: Any, *, reopen: bool = False) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    num = str(number or "").strip()
    if not _ISSUE_NUM_RE.match(num):
        return {"ok": False, "error": f"Invalid issue number: {number}"}
    sub = "reopen" if reopen else "close"
    rc, out, ferr = _run_gh(root, ["issue", sub, num], timeout=20)
    if rc != 0:
        return {"ok": False, "error": (ferr or out or f"gh issue {sub} failed").strip()}
    return {"ok": True, "number": int(num), "state": "OPEN" if reopen else "CLOSED", "output": (out or ferr).strip()}


def gh_variables_list(target_dir: str | Path) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rc, out, ferr = _run_gh(root, ["variable", "list", "--json", "name,value,updatedAt"])
    if rc != 0:
        return {"ok": False, "error": (ferr or out or "gh variable list failed").strip()}
    try:
        items = json.loads(out or "[]")
    except json.JSONDecodeError:
        items = []
    return {"ok": True, "variables": items if isinstance(items, list) else []}


def gh_variable_set(target_dir: str | Path, name: str, value: str) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    vname = str(name or "").strip()
    if not _VAR_NAME_RE.match(vname):
        return {"ok": False, "error": f"Invalid variable name: {name}"}
    rc, out, ferr = _run_gh(root, ["variable", "set", vname, "--body", str(value or "")], timeout=20)
    if rc != 0:
        return {"ok": False, "error": (ferr or out or "gh variable set failed").strip()}
    return {"ok": True, "name": vname, "output": (out or ferr).strip()}


def gh_variable_delete(target_dir: str | Path, name: str) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    vname = str(name or "").strip()
    if not _VAR_NAME_RE.match(vname):
        return {"ok": False, "error": f"Invalid variable name: {name}"}
    rc, out, ferr = _run_gh(root, ["variable", "delete", vname], timeout=20)
    if rc != 0:
        return {"ok": False, "error": (ferr or out or "gh variable delete failed").strip()}
    return {"ok": True, "name": vname, "output": (out or ferr).strip()}


def gh_repo_meta_get(target_dir: str | Path) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    from concurrent.futures import ThreadPoolExecutor
    slug_guess = tool_runtime.detect_github_slug(root, fallback_name="")
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_v = pool.submit(
            _run_gh,
            root,
            [
                "repo", "view", "--json",
                "nameWithOwner,description,homepageUrl,repositoryTopics,hasIssuesEnabled,hasWikiEnabled,isPrivate,url",
            ],
        )
        f_a = pool.submit(_run_gh, root, ["auth", "status"], timeout=10)
        f_p = pool.submit(_run_gh, root, ["api", f"repos/{slug_guess}/pages"], timeout=12) if (slug_guess and "/" in slug_guess) else None
        rc_v, out_v, err_v = f_v.result()
        _, out_a, err_a = f_a.result()
        rc_p, out_p, _ = f_p.result() if f_p is not None else (1, "", "")
    if rc_v != 0:
        return {"ok": False, "error": (err_v or out_v or "gh repo view failed").strip()}
    try:
        meta = json.loads(out_v or "{}")
    except json.JSONDecodeError:
        meta = {}
    slug = str(meta.get("nameWithOwner") or slug_guess or "")
    raw_topics = meta.get("repositoryTopics") or []
    topics = [str(t.get("name") or "") for t in raw_topics if isinstance(t, dict) and t.get("name")]

    pages_info: dict[str, Any] = {"enabled": False, "html_url": "", "status": "", "cname": ""}
    if rc_p != 0 and slug and "/" in slug and slug != slug_guess:
        rc_p, out_p, _ = _run_gh(root, ["api", f"repos/{slug}/pages"], timeout=12)
    if rc_p == 0 and out_p.strip():
        try:
            pd = json.loads(out_p)
            if isinstance(pd, dict):
                pages_info = {
                    "enabled": True,
                    "html_url": str(pd.get("html_url") or ""),
                    "status": str(pd.get("status") or ""),
                    "cname": str(pd.get("cname") or ""),
                }
        except json.JSONDecodeError:
            pass
    scopes = parse_gh_token_scopes((out_a + "\n" + err_a).strip())
    return {
        "ok": True,
        "slug": slug,
        "url": str(meta.get("url") or ""),
        "description": str(meta.get("description") or ""),
        "homepage": str(meta.get("homepageUrl") or ""),
        "topics": topics,
        "has_issues": bool(meta.get("hasIssuesEnabled", True)),
        "has_wiki": bool(meta.get("hasWikiEnabled", False)),
        "is_private": bool(meta.get("isPrivate", False)),
        "pages": pages_info,
        "scopes": scopes,
    }


def gh_repo_meta_update(
    target_dir: str | Path,
    *,
    description: str | None = None,
    homepage: str | None = None,
    add_topic: str = "",
    remove_topic: str = "",
) -> dict[str, Any]:
    root, err = _resolve_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    args = ["repo", "edit"]
    if description is not None:
        args.extend(["--description", str(description).strip()])
    if homepage is not None:
        args.extend(["--homepage", str(homepage).strip()])
    add_t = str(add_topic or "").strip().lower()
    if add_t:
        if not _TOPIC_RE.match(add_t):
            return {"ok": False, "error": f"Invalid topic name: {add_topic}"}
        args.extend(["--add-topic", add_t])
    rem_t = str(remove_topic or "").strip().lower()
    if rem_t:
        if not _TOPIC_RE.match(rem_t):
            return {"ok": False, "error": f"Invalid topic name: {remove_topic}"}
        args.extend(["--remove-topic", rem_t])
    if len(args) == 2:
        return {"ok": False, "error": "No repository fields provided to update"}
    rc, out, ferr = _run_gh(root, args, timeout=20)
    if rc != 0:
        return {"ok": False, "error": (ferr or out or "gh repo edit failed").strip()}
    return gh_repo_meta_get(root)


def handle_gh_ext_post(handler: Any, req_path: str, data: dict[str, Any], *, default_root: Path) -> bool:
    """Dispatch extended GitHub /api/git-wb/gh-* POST endpoints."""
    tgt = str(data.get("target_dir") or default_root).strip() or str(default_root)
    routes = {
        "/api/git-wb/gh-issues": lambda: gh_issues_list(tgt, state=str(data.get("state") or "open"), limit=int(data.get("limit") or 20)),
        "/api/git-wb/gh-issue-create": lambda: gh_issue_create(tgt, str(data.get("title") or ""), str(data.get("body") or ""), str(data.get("labels") or "")),
        "/api/git-wb/gh-issue-toggle": lambda: gh_issue_toggle(tgt, data.get("number"), reopen=bool(data.get("reopen", False))),
        "/api/git-wb/gh-variables": lambda: gh_variables_list(tgt),
        "/api/git-wb/gh-variable-set": lambda: gh_variable_set(tgt, str(data.get("name") or ""), str(data.get("value") or "")),
        "/api/git-wb/gh-variable-delete": lambda: gh_variable_delete(tgt, str(data.get("name") or "")),
        "/api/git-wb/gh-repo-meta": lambda: gh_repo_meta_get(tgt),
        "/api/git-wb/gh-repo-meta-update": lambda: gh_repo_meta_update(
            tgt,
            description=data.get("description") if "description" in data else None,
            homepage=data.get("homepage") if "homepage" in data else None,
            add_topic=str(data.get("add_topic") or ""),
            remove_topic=str(data.get("remove_topic") or ""),
        ),
    }
    fn = routes.get(req_path)
    if fn is None:
        return False
    res = fn()
    tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
    return True
