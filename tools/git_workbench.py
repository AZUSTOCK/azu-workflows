"""Local Git Workbench & Optional GitHub CLI Helpers (pure stdlib).

Provides Stash management, branch creation/switching/merged cleanup,
commit history & diff preview, backup-protected file discard,
unpushed-only soft undo, safe revert, ignore+untrack, and optional gh rerun/draft release.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from datetime import datetime
from http import HTTPStatus
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
GIT_WORKBENCH_HTML = TOOLS_DIR / "git_workbench.html"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import tool_runtime  # noqa: E402

_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")
_HASH_RE = re.compile(r"^[0-9a-fA-F]{6,40}$")
_STASH_RE = re.compile(r"^stash@\{\d+\}$")
_PROTECTED_BRANCHES = frozenset({"main", "master", "develop", "gh-pages"})


def _run_git(root: Path, args: list[str], *, timeout: int = 15) -> tuple[int, str, str]:
    return tool_runtime.run_git(root, args, timeout=timeout)


def _resolve_git_root(target_dir: str | Path) -> tuple[Path | None, str]:
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return None, f"Folder not found: {root}"
    rc, out, _ = _run_git(root, ["rev-parse", "--show-toplevel"])
    if rc != 0 or not out.strip():
        return None, f"Not a Git repository: {root}"
    return Path(out.strip()).resolve(), ""


def _parse_status(root: Path) -> dict:
    rc, out, err = _run_git(root, ["status", "--porcelain=v1", "-b"])
    if rc != 0:
        return {"ok": False, "error": err.strip() or "git status failed"}
    lines = out.splitlines()
    branch, upstream, ahead, behind = "-", "", 0, 0
    if lines and lines[0].startswith("## "):
        hdr = lines[0][3:]
        if "..." in hdr:
            b_part, rest = hdr.split("...", 1)
            branch = b_part.strip()
            upstream = rest.split(" ", 1)[0].strip()
        else:
            branch = hdr.split(" ", 1)[0].strip()
        if branch.startswith("No commits yet on "):
            branch = branch[len("No commits yet on "):]
        ma = re.search(r"ahead\s+(\d+)", hdr)
        mb = re.search(r"behind\s+(\d+)", hdr)
        ahead = int(ma.group(1)) if ma else 0
        behind = int(mb.group(1)) if mb else 0
    files = []
    for ln in lines[1:]:
        if len(ln) < 4:
            continue
        code = ln[:2]
        path = ln[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1].strip()
        files.append({
            "path": path.replace("\\", "/"),
            "code": code.strip() or "?",
            "staged": code[0] not in (" ", "?"),
            "unstaged": code[1] != " ",
            "untracked": code == "??",
        })
    return {"ok": True, "branch": branch, "upstream": upstream, "ahead": ahead, "behind": behind, "files": files}


def _collect_branches(root: Path, current_branch: str) -> dict:
    rc, out, _ = _run_git(root, ["branch", "--format=%(refname:short)\t%(HEAD)\t%(upstream:short)"])
    local = []
    if rc == 0:
        for ln in out.splitlines():
            parts = ln.split("\t")
            if not parts or not parts[0].strip():
                continue
            name = parts[0].strip()
            local.append({
                "name": name,
                "current": (len(parts) > 1 and parts[1].strip() == "*") or name == current_branch,
                "upstream": parts[2].strip() if len(parts) > 2 else "",
            })
    rc_m, out_m, _ = _run_git(root, ["branch", "--merged"])
    merged = []
    if rc_m == 0:
        for ln in out_m.splitlines():
            b = ln.lstrip("* ").strip()
            if b and b != current_branch and b not in _PROTECTED_BRANCHES:
                merged.append(b)
    return {"local": local, "merged_cleanable": merged}


def _collect_stashes_and_commits(root: Path, *, limit: int = 35) -> tuple[list[dict], list[dict]]:
    stashes = []
    rc_s, out_s, _ = _run_git(root, ["stash", "list", "--format=%gd\t%ci\t%gs"])
    if rc_s == 0:
        for ln in out_s.splitlines():
            parts = ln.split("\t", 2)
            if len(parts) >= 3:
                stashes.append({"ref": parts[0].strip(), "date": parts[1].strip()[:19], "message": parts[2].strip()})
    commits = []
    rc_c, out_c, _ = _run_git(root, ["log", f"-n{int(limit)}", "--format=%H\t%h\t%ci\t%an\t%D\t%s"])
    if rc_c == 0:
        for ln in out_c.splitlines():
            parts = ln.split("\t", 5)
            if len(parts) >= 6:
                commits.append({
                    "hash": parts[0],
                    "short": parts[1],
                    "date": parts[2][:19],
                    "author": parts[3],
                    "refs": parts[4],
                    "subject": parts[5],
                })
    return stashes, commits


_TAG_RE = re.compile(r"^[A-Za-z0-9._/@+-]{1,80}$")


def _collect_tags(root: Path, *, limit: int = 40) -> list[dict]:
    rc, out, _ = _run_git(
        root,
        ["tag", "--sort=-creatordate", "--format=%(refname:short)%09%(creatordate:short)%09%(subject)"],
    )
    if rc != 0:
        return []
    tags: list[dict] = []
    for line in out.splitlines()[:limit]:
        parts = line.split("	", 2)
        if not parts or not parts[0].strip():
            continue
        tags.append({
            "name": parts[0].strip(),
            "date": parts[1].strip() if len(parts) > 1 else "",
            "subject": parts[2].strip() if len(parts) > 2 else "",
        })
    return tags


def inspect_git_workbench(target_dir: str | Path) -> dict:
    """Return full Git workbench snapshot (status, branches, stashes, commits, gh status)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    st = _parse_status(root)
    if not st.get("ok"):
        return st
    branches = _collect_branches(root, st["branch"])
    stashes, commits = _collect_stashes_and_commits(root)
    tags = _collect_tags(root)
    return {
        "ok": True,
        "target_dir": str(root),
        "branch": st["branch"],
        "upstream": st["upstream"],
        "ahead": st["ahead"],
        "behind": st["behind"],
        "files": st["files"],
        "branches": branches["local"],
        "merged_cleanable": branches["merged_cleanable"],
        "stashes": stashes,
        "commits": commits,
        "tags": tags,
        "gh_available": bool(shutil.which("gh")),
        "summary": {
            "dirty_files": len(st["files"]),
            "branch_count": len(branches["local"]),
            "merged_cleanable": len(branches["merged_cleanable"]),
            "stash_count": len(stashes),
            "commit_count": len(commits),
            "tag_count": len(tags),
            "ahead": st["ahead"],
            "behind": st["behind"],
        },
    }


def git_stash_push(target_dir: str | Path, message: str = "", *, include_untracked: bool = True) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    args = ["stash", "push"]
    if include_untracked:
        args.append("-u")
    msg = str(message or "").strip()
    if msg:
        args.extend(["-m", msg])
    rc, out, stderr = _run_git(root, args)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git stash push failed").strip()}
    return {"ok": True, "output": (out or stderr).strip()}


def git_stash_show(target_dir: str | Path, ref: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    if not _STASH_RE.match(str(ref or "").strip()):
        return {"ok": False, "error": f"Invalid stash ref: {ref}"}
    rc, out, stderr = _run_git(root, ["stash", "show", "-p", "--stat", ref])
    if rc != 0:
        return {"ok": False, "error": (stderr or "git stash show failed").strip()}
    return {"ok": True, "ref": ref, "diff": out[:200000]}


def git_stash_action(target_dir: str | Path, ref: str, action: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    act = str(action or "").strip().lower()
    if act not in ("apply", "pop", "drop") or not _STASH_RE.match(str(ref or "").strip()):
        return {"ok": False, "error": "Invalid stash action or ref"}
    rc, out, stderr = _run_git(root, ["stash", act, ref])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or f"git stash {act} failed").strip()}
    return {"ok": True, "action": act, "ref": ref, "output": (out or stderr).strip()}


def git_branch_create(target_dir: str | Path, name: str, *, checkout: bool = True) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    bname = str(name or "").strip()
    if not _BRANCH_RE.match(bname) or ".." in bname or bname.endswith(".lock"):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    args = ["checkout", "-b", bname] if checkout else ["branch", bname]
    rc, out, stderr = _run_git(root, args)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "Failed to create branch").strip()}
    return {"ok": True, "branch": bname, "output": (out or stderr).strip()}


def git_branch_switch(target_dir: str | Path, name: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    bname = str(name or "").strip()
    if not _BRANCH_RE.match(bname):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    rc, out, stderr = _run_git(root, ["checkout", bname])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "Failed to switch branch").strip()}
    return {"ok": True, "branch": bname, "output": (out or stderr).strip()}


def git_branch_delete_merged(target_dir: str | Path, names: list[str] | None = None) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    st = _parse_status(root)
    if not st.get("ok"):
        return st
    allowed = set(_collect_branches(root, st["branch"])["merged_cleanable"])
    targets = [b for b in (names if names is not None else sorted(allowed)) if b in allowed]
    deleted, failed = [], []
    for b in targets:
        rc, _, stderr = _run_git(root, ["branch", "-d", b])
        if rc == 0:
            deleted.append(b)
        else:
            failed.append({"branch": b, "error": stderr.strip()})
    return {"ok": True, "deleted": deleted, "failed": failed}


def git_commit_diff(target_dir: str | Path, commit_hash: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    h = str(commit_hash or "").strip()
    if not _HASH_RE.match(h):
        return {"ok": False, "error": f"Invalid commit hash: {h}"}
    rc, out, stderr = _run_git(root, ["show", "--stat", "--patch", h])
    if rc != 0:
        return {"ok": False, "error": (stderr or "git show failed").strip()}
    return {"ok": True, "hash": h, "diff": out[:200000]}


def git_discard_file(target_dir: str | Path, rel_path: str) -> dict:
    """Safely discard uncommitted changes in a single file after backing up to .azu-backups/."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel = str(rel_path or "").replace("\\", "/").lstrip("/")
    if not rel or ".." in Path(rel).parts:
        return {"ok": False, "error": "Invalid relative file path"}
    abs_p = (root / rel).resolve()
    try:
        abs_p.relative_to(root)
    except ValueError:
        return {"ok": False, "error": "Path escapes repository root"}

    backup_rel = ""
    if abs_p.is_file():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        bdir = root / ".azu-backups" / "git_discard" / stamp
        bpath = bdir / rel
        bpath.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(abs_p, bpath)
        backup_rel = bpath.relative_to(root).as_posix()

    rc_head, _, _ = _run_git(root, ["cat-file", "-e", f"HEAD:{rel}"])
    if rc_head == 0:
        rc, out, stderr = _run_git(root, ["checkout", "HEAD", "--", rel])
        if rc != 0:
            return {"ok": False, "error": (stderr or out or "git checkout HEAD failed").strip()}
    else:
        _run_git(root, ["rm", "--cached", "--ignore-unmatch", "--", rel])
        if abs_p.is_file():
            abs_p.unlink()
    return {"ok": True, "path": rel, "backup_rel": backup_rel}


def git_undo_last_commit(target_dir: str | Path) -> dict:
    """Soft-reset HEAD~1 only when the last commit has not been pushed to upstream."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    st = _parse_status(root)
    if not st.get("ok"):
        return st
    if st.get("upstream") and st.get("ahead", 0) <= 0:
        return {"ok": False, "error": "Latest commit is already pushed to upstream; use git revert instead."}
    rc_cnt, out_cnt, _ = _run_git(root, ["rev-list", "--count", "HEAD"])
    if rc_cnt != 0 or int(out_cnt.strip() or "0") < 2:
        return {"ok": False, "error": "Cannot soft-undo the initial commit."}
    rc, out, stderr = _run_git(root, ["reset", "--soft", "HEAD~1"])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git reset --soft failed").strip()}
    return {"ok": True, "output": "Soft-reset HEAD~1 completed (changes kept staged)."}


def git_revert_commit(target_dir: str | Path, commit_hash: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    h = str(commit_hash or "").strip()
    if not _HASH_RE.match(h):
        return {"ok": False, "error": f"Invalid commit hash: {h}"}
    rc, out, stderr = _run_git(root, ["revert", "--no-edit", h])
    if rc != 0:
        _run_git(root, ["revert", "--abort"])
        return {"ok": False, "error": (stderr or out or "git revert failed (aborted cleanly)").strip()}
    return {"ok": True, "hash": h, "output": (out or stderr).strip()}


def git_ignore_and_untrack(target_dir: str | Path, rel_path: str) -> dict:
    """Append rel_path to .gitignore and untrack via git rm --cached without deleting local file."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel = str(rel_path or "").replace("\\", "/").lstrip("/")
    if not rel or ".." in Path(rel).parts:
        return {"ok": False, "error": "Invalid relative path"}
    gi = root / ".gitignore"
    existing = gi.read_text(encoding="utf-8", errors="ignore") if gi.is_file() else ""
    lines = [ln.strip() for ln in existing.splitlines()]
    added = False
    if rel not in lines:
        sep = "" if (not existing or existing.endswith("\n")) else "\n"
        tool_runtime.atomic_write_text(gi, existing + sep + rel + "\n")
        added = True
    rc, out, stderr = _run_git(root, ["rm", "--cached", "--ignore-unmatch", "--", rel])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git rm --cached failed").strip()}
    return {"ok": True, "path": rel, "added_to_gitignore": added, "output": (out or stderr).strip()}


def git_tag_create(target_dir: str | Path, name: str, message: str = "") -> dict:
    """Create a local annotated Git tag."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    tname = str(name or "").strip()
    if not tname or not _TAG_RE.match(tname) or tname.startswith("-"):
        return {"ok": False, "error": f"Invalid tag name: {name}"}
    msg = str(message or "").strip()
    rc, out, stderr = _run_git(root, ["tag", "-a", tname, "-m", msg or f"Release {tname}"])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git tag failed").strip()}
    return {"ok": True, "tag": tname, "output": (out or stderr).strip()}


def git_tag_push(target_dir: str | Path, name: str, remote: str = "origin") -> dict:
    """Push a single local tag to the specified remote."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    tname = str(name or "").strip()
    rem = str(remote or "origin").strip()
    if not tname or not _TAG_RE.match(tname) or not re.match(r"^[A-Za-z0-9._-]{1,40}$", rem):
        return {"ok": False, "error": "Invalid tag or remote name"}
    rc, out, stderr = _run_git(root, ["push", rem, tname], timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git push tag failed").strip()}
    return {"ok": True, "tag": tname, "remote": rem, "output": (out or stderr).strip()}


def git_tag_delete(target_dir: str | Path, name: str) -> dict:
    """Delete a local Git tag (local-only; does not delete remote tags)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    tname = str(name or "").strip()
    if not tname or not _TAG_RE.match(tname):
        return {"ok": False, "error": f"Invalid tag name: {name}"}
    rc, out, stderr = _run_git(root, ["tag", "-d", tname])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git tag -d failed").strip()}
    return {"ok": True, "tag": tname, "output": (out or stderr).strip()}


def _run_gh(root: Path, args: list[str], *, timeout: int = 30) -> tuple[int, str, str]:
    if not shutil.which("gh"):
        return 1, "", "GitHub CLI (gh) is not installed on PATH."
    try:
        proc = subprocess.run(
            ["gh", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)


def gh_rerun_failed_run(target_dir: str | Path, run_id: str, *, failed_only: bool = True) -> dict:
    """Re-run failed (or all) jobs of a GitHub Actions workflow run via local gh CLI."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rid = str(run_id or "").strip()
    if not rid.isdigit():
        return {"ok": False, "error": "Invalid workflow run_id (must be numeric)"}
    args = ["run", "rerun", rid] + (["--failed"] if failed_only else [])
    rc, out, stderr = _run_gh(root, args, timeout=25)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh run rerun failed").strip()}
    return {"ok": True, "run_id": rid, "failed_only": bool(failed_only), "output": (out or stderr).strip()}


def gh_create_draft_release(
    target_dir: str | Path,
    tag: str,
    title: str = "",
    notes: str = "",
    *,
    files: list[str] | None = None,
) -> dict:
    """Create a GitHub Draft Release via local gh CLI, optionally uploading asset files."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    clean_tag = str(tag or "").strip()
    if not clean_tag or not re.match(r"^[A-Za-z0-9._-]{1,64}$", clean_tag):
        return {"ok": False, "error": f"Invalid release tag: {tag}"}
    cmd = ["release", "create", clean_tag]
    attached: list[str] = []
    for raw_f in (files or []):
        fp = Path(str(raw_f)).expanduser().resolve()
        if fp.is_file():
            cmd.append(str(fp))
            attached.append(str(fp))
    cmd.extend(["--draft", "--title", str(title or clean_tag).strip()])
    if str(notes or "").strip():
        cmd.extend(["--notes", str(notes)])
    else:
        cmd.append("--generate-notes")
    rc, out, stderr = _run_gh(root, cmd, timeout=45)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh release create failed").strip()}
    return {"ok": True, "tag": clean_tag, "url": out.strip(), "files": attached}


def handle_git_workbench_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    tgt = str(data.get("target_dir") or (default_root or REPO_ROOT)).strip()
    routes = {
        "/api/git-wb/inspect": lambda: inspect_git_workbench(tgt),
        "/api/git-wb/stash-push": lambda: git_stash_push(tgt, str(data.get("message") or ""), include_untracked=bool(data.get("include_untracked", True))),
        "/api/git-wb/stash-show": lambda: git_stash_show(tgt, str(data.get("ref") or "")),
        "/api/git-wb/stash-action": lambda: git_stash_action(tgt, str(data.get("ref") or ""), str(data.get("action") or "")),
        "/api/git-wb/branch-create": lambda: git_branch_create(tgt, str(data.get("name") or ""), checkout=bool(data.get("checkout", True))),
        "/api/git-wb/branch-switch": lambda: git_branch_switch(tgt, str(data.get("name") or "")),
        "/api/git-wb/branch-clean-merged": lambda: git_branch_delete_merged(tgt, data.get("names")),
        "/api/git-wb/commit-diff": lambda: git_commit_diff(tgt, str(data.get("hash") or "")),
        "/api/git-wb/discard-file": lambda: git_discard_file(tgt, str(data.get("path") or "")),
        "/api/git-wb/undo-last-commit": lambda: git_undo_last_commit(tgt),
        "/api/git-wb/revert-commit": lambda: git_revert_commit(tgt, str(data.get("hash") or "")),
        "/api/git-wb/ignore-untrack": lambda: git_ignore_and_untrack(tgt, str(data.get("path") or "")),
        "/api/git-wb/tag-create": lambda: git_tag_create(tgt, str(data.get("name") or ""), str(data.get("message") or "")),
        "/api/git-wb/tag-push": lambda: git_tag_push(tgt, str(data.get("name") or ""), str(data.get("remote") or "origin")),
        "/api/git-wb/tag-delete": lambda: git_tag_delete(tgt, str(data.get("name") or "")),
        "/api/git-wb/gh-rerun": lambda: gh_rerun_failed_run(tgt, str(data.get("run_id") or ""), failed_only=bool(data.get("failed_only", True))),
        "/api/git-wb/gh-draft-release": lambda: gh_create_draft_release(tgt, str(data.get("tag") or ""), str(data.get("title") or ""), str(data.get("notes") or ""), files=data.get("files") if isinstance(data.get("files"), list) else None),
    }
    fn = routes.get(req_path)
    if fn is None:
        return False
    res = fn()
    tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
    return True


def create_handler(default_root: Path):
    return tool_runtime.make_tool_handler(
        GIT_WORKBENCH_HTML,
        root_dir=REPO_ROOT,
        title="Git Workbench",
        extra_html_paths=("/git-workbench",),
        on_get=lambda p, _qs: (HTTPStatus.OK, {"ok": True, "root": str(default_root)}) if p == "/api/git-wb/default-root" else None,
        on_post_direct=lambda h, p, d: handle_git_workbench_post(h, p, d, default_root=default_root),
    )


def main(argv=None) -> int:
    return tool_runtime.run_audit_tool_cli(
        argv,
        description="AZUSTOCK Git Workbench (Stash, Branches, History & Safe Undo)",
        label="Git Workbench",
        default_root=REPO_ROOT,
        scan_fn=inspect_git_workbench,
        format_summary=lambda rep: (
            f"Git Workbench ({rep.get('branch') or '-'}): "
            f"dirty={(rep.get('summary') or {}).get('dirty_files', 0)} "
            f"stashes={(rep.get('summary') or {}).get('stash_count', 0)} "
            f"branches={(rep.get('summary') or {}).get('branch_count', 0)} "
            f"merged_cleanable={(rep.get('summary') or {}).get('merged_cleanable', 0)}"
        ),
        has_failure=lambda rep: not rep.get("ok"),
        create_handler_fn=create_handler,
        check_help="Inspect Git repository status and exit non-zero if invalid",
    )


if __name__ == "__main__":
    raise SystemExit(main())
