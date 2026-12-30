"""Local Git Workbench & Optional GitHub CLI Helpers (pure stdlib).

Provides Stash management, branch creation/switching/merged cleanup,
commit history & diff preview, backup-protected file discard,
unpushed-only soft undo, safe revert, ignore+untrack, and optional gh rerun/draft release.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from urllib.parse import quote
import sys
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import os
import shlex
import threading
from datetime import datetime
from http import HTTPStatus
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
GIT_WORKBENCH_HTML = TOOLS_DIR / "git_workbench.html"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import diff_utils, release_bundle, tool_runtime  # noqa: E402

_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")

def _is_valid_branch_name(name: str) -> bool:
    """Validate a Git branch/ref name against allowed characters and reserved suffixes."""
    return bool(name and _BRANCH_RE.match(name) and ".." not in name and not name.endswith(".lock"))
_SECRET_NAME_RE = re.compile(r"^[A-Z_][A-Z0-9_]{0,127}$")
_RELEASE_TAG_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_REMOTE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_HASH_RE = re.compile(r"^[0-9a-fA-F]{6,40}$")
_STASH_RE = re.compile(r"^stash@\{\d+\}$")
_PROTECTED_BRANCHES = frozenset({"main", "master", "develop", "gh-pages"})
_CFG_PROTECTED_KEY = "azu-wb.protectedBranches"
_CFG_UNPROTECTED_KEY = "azu-wb.unprotectedBranches"


_CMD_LOCK = threading.Lock()
_CMD_LOG: deque[dict] = deque(maxlen=160)
_CMD_SEQ = 0
_READONLY_GIT_SUBS = frozenset({"status", "rev-parse", "log", "cat-file", "rev-list", "diff", "ls-files"})


def _is_background_probe(exe: str, args: list[str]) -> bool:
    i = 0
    while exe == "git" and i + 1 < len(args) and args[i] == "-c":
        i += 2
    if i >= len(args):
        return True
    sub = args[i]
    args = args[i:]
    if exe == "git":
        if sub in _READONLY_GIT_SUBS:
            return True
        if sub == "branch" and any(a.startswith("--format=") or a == "--merged" for a in args[1:]):
            return True
        if sub == "stash" and len(args) > 1 and args[1] == "list":
            return True
        if sub == "tag" and any(a.startswith("--sort=") or a.startswith("--format=") for a in args[1:]):
            return True
        if sub == "config" and any(a in ("--get", "--get-all", "--get-regexp", "--list") for a in args[1:]):
            return True
        if sub == "symbolic-ref" and "--short" in args[1:]:
            return True
        return False
    if exe == "gh":
        if sub == "auth" and len(args) > 1 and args[1] == "status":
            return True
        if sub in ("pr", "run", "release", "secret") and len(args) > 1 and args[1] == "list":
            return True
    return False


def _record_cmd(root: Path, exe: str, args: list[str], rc: int, out: str, stderr: str, *, source: str = "ui") -> dict:
    global _CMD_SEQ
    cmd_str = tool_runtime.mask_url_credentials(" ".join([exe] + [shlex.quote(a) if (" " in a or not a) else a for a in args]))[0]
    safe_out = tool_runtime.mask_url_credentials(out or "")[0][:4000]
    safe_err = tool_runtime.mask_url_credentials(stderr or "")[0][:4000]
    with _CMD_LOCK:
        _CMD_SEQ += 1
        entry = {
            "seq": _CMD_SEQ,
            "ts": datetime.now().strftime("%H:%M:%S"),
            "source": source,
            "cwd": str(root),
            "cmd": cmd_str,
            "rc": int(rc),
            "stdout": safe_out,
            "stderr": safe_err,
        }
        _CMD_LOG.append(entry)
        return entry


def _run_git(
    root: Path,
    args: list[str],
    *,
    timeout: int = 15,
    log_source: str = "ui",
    env_extra: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    rc, out, err = tool_runtime.run_git(root, args, timeout=timeout, env_extra=env_extra)
    if log_source == "term" or not _is_background_probe("git", args):
        _record_cmd(root, "git", args, rc, out, err, source=log_source)
    return rc, out, err


def _resolve_git_root(target_dir: str | Path) -> tuple[Path | None, str]:
    root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not root.is_dir():
        return None, f"Folder not found: {root}"
    rc, out, _ = _run_git(root, ["rev-parse", "--show-toplevel"])
    if rc != 0 or not out.strip():
        return None, f"Not a Git repository: {root}"
    return Path(out.strip()).resolve(), ""


_CONFLICT_CODES = frozenset({"DD", "AU", "UD", "UA", "DU", "AA", "UU"})


def _detect_git_op_state(root: Path, files: list[dict] | None = None) -> dict:
    """Detect in-progress merge/rebase/cherry-pick state and conflicted file paths."""
    git_dir = root / ".git"
    if git_dir.is_file():
        try:
            first = git_dir.read_text(encoding="utf-8", errors="ignore").strip()
            if first.lower().startswith("gitdir:"):
                cand = Path(first.split(":", 1)[1].strip())
                git_dir = cand if cand.is_absolute() else (root / cand).resolve()
        except OSError:
            pass
    in_progress = ""
    if git_dir.is_dir():
        if (git_dir / "MERGE_HEAD").exists():
            in_progress = "merge"
        elif (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists():
            in_progress = "rebase"
        elif (git_dir / "CHERRY_PICK_HEAD").exists():
            in_progress = "cherry-pick"
        elif (git_dir / "BISECT_LOG").exists():
            in_progress = "bisect"
    conflicts = [
        f["path"] for f in (files or [])
        if str(f.get("code") or "") in _CONFLICT_CODES
    ]
    return {"in_progress": in_progress, "conflict_files": conflicts}


def _parse_status(root: Path) -> dict:
    rc, out, err = _run_git(root, ["-c", "core.quotepath=false", "status", "--porcelain=v1", "-b", "-uall"])
    if rc != 0:
        return {"ok": False, "error": err.strip() or "git status failed"}
    lines = out.splitlines()
    branch, upstream, ahead, behind = "-", "", 0, 0
    if lines and lines[0].startswith("## "):
        hdr = lines[0][3:].strip()
        if hdr.startswith("No commits yet on "):
            branch = hdr[len("No commits yet on "):].split(" ", 1)[0].strip()
        elif hdr.startswith("Initial commit on "):
            branch = hdr[len("Initial commit on "):].split(" ", 1)[0].strip()
        elif "..." in hdr:
            b_part, rest = hdr.split("...", 1)
            branch = b_part.strip()
            upstream = rest.split(" ", 1)[0].strip()
        else:
            branch = hdr.split(" ", 1)[0].strip()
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
        if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
            path = path[1:-1]
        files.append({
            "path": path.replace("\\", "/"),
            "code": code.strip() or "?",
            "staged": code[0] not in (" ", "?"),
            "unstaged": code[1] != " ",
            "untracked": code == "??",
        })
    return {"ok": True, "branch": branch, "upstream": upstream, "ahead": ahead, "behind": behind, "files": files}


def _parse_branches_output(
    out_local: str,
    out_merged: str,
    current_branch: str,
    *,
    protected_names: set[str] | frozenset[str] | None = None,
) -> dict:
    local = []
    for ln in (out_local or "").splitlines():
        parts = ln.split("\t", 7)
        if not parts or not parts[0].strip():
            continue
        name = parts[0].strip()
        local.append({
            "name": name,
            "current": (len(parts) > 1 and parts[1].strip() == "*") or name == current_branch,
            "upstream": parts[2].strip() if len(parts) > 2 else "",
            "track": parts[3].strip() if len(parts) > 3 else "",
            "short_hash": parts[4].strip() if len(parts) > 4 else "",
            "date": parts[5].strip() if len(parts) > 5 else "",
            "author": parts[6].strip() if len(parts) > 6 else "",
            "subject": parts[7].strip() if len(parts) > 7 else "",
        })
    prot = _PROTECTED_BRANCHES if protected_names is None else protected_names
    return {"local": local, "merged_cleanable": _filter_merged_cleanable(out_merged, current_branch, prot)}


def _filter_merged_cleanable(
    out_merged: str,
    current_branch: str,
    protected_names: set[str] | frozenset[str] = _PROTECTED_BRANCHES,
) -> list[str]:
    merged: list[str] = []
    for ln in (out_merged or "").splitlines():
        b = ln.lstrip("* ").strip()
        if b and b != current_branch and b not in protected_names:
            merged.append(b)
    return merged


_BRANCH_LIST_FMT = "%(refname:short)\t%(HEAD)\t%(upstream:short)\t%(upstream:track,nobracket)\t%(objectname:short)\t%(committerdate:format:%Y-%m-%d %H:%M)\t%(authorname)\t%(subject)"
_REMOTE_BRANCH_LIST_FMT = "%(refname:short)\t%(objectname:short)\t%(committerdate:format:%Y-%m-%d %H:%M)\t%(authorname)\t%(subject)\t%(symref:short)"


def _parse_csv_branch_set(raw: str) -> set[str]:
    return {tok.strip() for tok in str(raw or "").split(",") if tok.strip()}


def _read_branch_protection_overrides(root: Path) -> tuple[set[str], set[str]]:
    """Read per-repo branch protection overrides from local .git/config."""
    custom_protected: set[str] = set()
    custom_unprotected: set[str] = set()
    rc, out, _ = _run_git(
        root,
        ["config", "--local", "--get-regexp", r"^azu-wb\.(protected|unprotected)branches$"],
        timeout=5,
    )
    if rc != 0 or not out:
        return custom_protected, custom_unprotected
    for line in out.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) < 2:
            continue
        key, val = parts[0].lower(), parts[1]
        if key == _CFG_PROTECTED_KEY.lower():
            custom_protected |= _parse_csv_branch_set(val)
        elif key == _CFG_UNPROTECTED_KEY.lower():
            custom_unprotected |= _parse_csv_branch_set(val)
    return custom_protected, custom_unprotected


def _write_branch_protection_overrides(
    root: Path,
    custom_protected: set[str],
    custom_unprotected: set[str],
) -> tuple[bool, str]:
    """Persist per-repo branch protection overrides into local .git/config."""
    for key, values in (
        (_CFG_PROTECTED_KEY, custom_protected),
        (_CFG_UNPROTECTED_KEY, custom_unprotected),
    ):
        cleaned = sorted(v for v in values if v)
        if cleaned:
            rc, out, stderr = _run_git(root, ["config", "--local", key, ",".join(cleaned)], timeout=5)
            if rc != 0:
                return False, (stderr or out or f"Failed to write git config {key}").strip()
        else:
            rc, out, stderr = _run_git(root, ["config", "--local", "--unset-all", key], timeout=5)
            if rc not in (0, 5):
                return False, (stderr or out or f"Failed to unset git config {key}").strip()
    return True, ""


def _remote_default_branch(root: Path, remote: str = "origin") -> str:
    rem = str(remote or "origin").strip() or "origin"
    if not _REMOTE_NAME_RE.match(rem):
        return ""
    rc, out, _ = _run_git(root, ["symbolic-ref", "--short", f"refs/remotes/{rem}/HEAD"], timeout=5)
    if rc == 0:
        target = (out or "").strip()
        if target.startswith(f"{rem}/"):
            return target[len(rem) + 1:]
    return ""


def _effective_protected_branches(
    root: Path,
    *,
    remote_defaults: set[str] | None = None,
    overrides: tuple[set[str], set[str]] | None = None,
    remote: str = "origin",
) -> set[str]:
    """Compute effective protected branch names: (defaults - unprotected) | custom_protected."""
    defaults = set(_PROTECTED_BRANCHES)
    if remote_defaults is not None:
        defaults |= remote_defaults
    else:
        rdef = _remote_default_branch(root, remote=remote)
        if rdef:
            defaults.add(rdef)
    custom_protected, custom_unprotected = (
        overrides if overrides is not None else _read_branch_protection_overrides(root)
    )
    return (defaults - custom_unprotected) | custom_protected


def _is_protected_branch(root: Path, branch: str, remote: str = "origin") -> bool:
    """Return True if branch is effectively protected in this repository."""
    bname = str(branch or "").strip()
    if not bname:
        return False
    return bname in _effective_protected_branches(root, remote=remote)


def _parse_remote_branches_output(
    raw: str,
    local_names: set[str],
    *,
    return_defaults: bool = False,
) -> list[dict] | tuple[list[dict], set[str]]:
    items: list[dict] = []
    defaults: set[str] = set()
    for line in (raw or "").splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        full = parts[0].strip()
        symref = parts[5].strip() if len(parts) > 5 else ""
        if full.endswith("/HEAD") and symref and "/" in symref:
            defaults.add(symref.split("/", 1)[1])
            continue
        if not full or "/" not in full or symref or full.endswith("/HEAD"):
            continue
        rem, short_br = full.split("/", 1)
        if not rem or not short_br or short_br == "HEAD":
            continue
        items.append({
            "full_name": full,
            "remote": rem,
            "branch": short_br,
            "short_hash": parts[1].strip() if len(parts) > 1 else "",
            "date": parts[2].strip() if len(parts) > 2 else "",
            "author": parts[3].strip() if len(parts) > 3 else "",
            "subject": parts[4].strip() if len(parts) > 4 else "",
            "has_local": short_br in local_names,
        })
    if return_defaults:
        return items, defaults
    return items


def _collect_branches(root: Path, current_branch: str, *, include_remote: bool = False) -> dict:
    rc, out, _ = _run_git(root, ["branch", f"--format={_BRANCH_LIST_FMT}"])
    local_out = out if rc == 0 else ""
    protected_names = _effective_protected_branches(root)
    parsed = _parse_branches_output(local_out, "", current_branch, protected_names=protected_names)
    # Fast-path: skip `git branch --merged` when no non-current, non-protected branch exists.
    has_cleanable_candidate = any(
        b["name"] and b["name"] != current_branch and b["name"] not in protected_names
        for b in parsed["local"]
    )
    if has_cleanable_candidate:
        rc_m, out_m, _ = _run_git(root, ["branch", "--merged"])
        parsed = _parse_branches_output(
            local_out, out_m if rc_m == 0 else "", current_branch, protected_names=protected_names
        )
    if include_remote:
        rc_r, out_r, _ = _run_git(root, ["branch", "-r", f"--format={_REMOTE_BRANCH_LIST_FMT}"])
        local_names = {b["name"] for b in parsed["local"] if b.get("name")}
        rem_items = _parse_remote_branches_output(out_r if rc_r == 0 else "", local_names)
        for item in rem_items:
            item["protected"] = item.get("branch", "") in protected_names
        parsed["remote"] = rem_items
    return parsed


def _parse_ref_badges(raw_refs: str) -> list[dict]:
    badges: list[dict] = []
    for item in (raw_refs or "").split(","):
        tok = item.strip()
        if not tok:
            continue
        if tok.startswith("HEAD -> "):
            badges.append({"label": tok[len("HEAD -> "):].strip(), "kind": "head"})
        elif tok == "HEAD":
            badges.append({"label": "HEAD", "kind": "head"})
        elif tok.startswith("tag: "):
            badges.append({"label": tok[len("tag: "):].strip(), "kind": "tag"})
        elif "/" in tok:
            badges.append({"label": tok, "kind": "remote"})
        else:
            badges.append({"label": tok, "kind": "branch"})
    return badges


def _parse_unified_diff_files(raw_diff: str) -> list[dict]:
    """Split a git unified diff into per-file objects compatible with AzuDiffUI.renderFileDiffs."""
    text = str(raw_diff or "")
    if not text.strip():
        return []
    matches = list(re.finditer(r"(?m)^diff --git a/(.+?) b/(.+)$", text))
    if not matches:
        return []
    items: list[dict] = []
    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        block = text[start:end]
        a_path = m.group(1).strip().strip('"')
        b_path = m.group(2).strip().strip('"')
        status = "modified"
        if "\nnew file mode " in block or "\n--- /dev/null" in block:
            status = "added"
        elif "\ndeleted file mode " in block or "\n+++ /dev/null" in block:
            status = "deleted"
        elif "\nrename from " in block and "\nrename to " in block:
            status = "renamed"
        hdr_pos = block.find("\n--- ")
        diff_body = block[hdr_pos + 1:] if hdr_pos != -1 else block
        added, removed = 0, 0
        for ln in diff_body.splitlines():
            if ln.startswith("+") and not ln.startswith("+++ "):
                added += 1
            elif ln.startswith("-") and not ln.startswith("--- "):
                removed += 1
        items.append({
            "rel_path": b_path or a_path,
            "status": status,
            "added": added,
            "removed": removed,
            "has_changes": True,
            "diff_text": diff_body.rstrip("\n"),
        })
    return items


def _collect_stashes(root: Path) -> list[dict]:
    stashes = []
    rc_s, out_s, _ = _run_git(root, ["stash", "list", "--format=%gd\t%ci\t%gs"])
    if rc_s == 0:
        for ln in out_s.splitlines():
            parts = ln.split("\t", 2)
            if len(parts) >= 3:
                stashes.append({"ref": parts[0].strip(), "date": parts[1].strip()[:19], "message": parts[2].strip()})
    return stashes


def _collect_commits(
    root: Path,
    *,
    limit: int = 60,
    skip: int = 0,
    branch: str = "",
    query: str = "",
    author: str = "",
    path: str = "",
) -> tuple[list[dict], bool]:
    eff_limit = max(1, min(int(limit or 60), 200))
    eff_skip = max(0, int(skip or 0))
    cmd = ["log"]
    b_ref = str(branch or "").strip()
    if not b_ref or b_ref == "--all":
        cmd.append("--all")
    else:
        cmd.append(b_ref)
    cmd.extend(["--topo-order", f"--skip={eff_skip}", f"-n{eff_limit + 1}"])
    q_txt = str(query or "").strip()
    if q_txt:
        cmd.extend(["--regexp-ignore-case", "--fixed-strings", f"--grep={q_txt}"])
    a_txt = str(author or "").strip()
    if a_txt:
        cmd.append(f"--author={a_txt}")
    cmd.append("--format=%H\t%h\t%P\t%ci\t%an\t%D\t%s")
    p_rel = str(path or "").strip().replace("\\", "/").lstrip("/")
    if p_rel:
        cmd.extend(["--", p_rel])
    commits = []
    rc_c, out_c, _ = _run_git(root, cmd)
    if rc_c == 0:
        for ln in out_c.splitlines():
            parts = ln.split("\t", 6)
            if len(parts) >= 7:
                badges = _parse_ref_badges(parts[5])
                commits.append({
                    "hash": parts[0],
                    "short": parts[1],
                    "parents": [p for p in parts[2].split() if p],
                    "date": parts[3][:19],
                    "author": parts[4],
                    "refs": parts[5],
                    "ref_badges": badges,
                    "subject": parts[6],
                    "is_head": any(b.get("kind") == "head" for b in badges),
                })
    has_more = len(commits) > eff_limit
    return commits[:eff_limit], has_more



_TAG_RE = re.compile(r"^[A-Za-z0-9._/@+-]{1,80}$")


def _collect_tags(root: Path, *, limit: int = 40) -> list[dict]:
    rc, out, _ = _run_git(
        root,
        ["tag", "--sort=-creatordate", "--format=%(refname:short)%09%(creatordate:short)%09%(if)%(*objectname)%(then)%(*objectname)%(else)%(objectname)%(end)%09%(subject)"],
    )
    if rc != 0:
        return []
    tags: list[dict] = []
    for line in out.splitlines()[:limit]:
        parts = line.split("	", 3)
        if not parts or not parts[0].strip():
            continue
        sha = parts[2].strip() if len(parts) > 2 else ""
        tags.append({
            "name": parts[0].strip(),
            "date": parts[1].strip() if len(parts) > 1 else "",
            "sha": sha,
            "short_sha": sha[:7] if sha else "",
            "subject": parts[3].strip() if len(parts) > 3 else "",
        })
    return tags


def inspect_git_workbench(target_dir: str | Path) -> dict:
    """Return full Git workbench snapshot (status, branches, stashes, commits, gh status)."""
    raw_root = Path(target_dir).expanduser().resolve() if str(target_dir or "").strip() else REPO_ROOT
    if not raw_root.is_dir():
        return {"ok": False, "error": f"Folder not found: {raw_root}"}
    root, _err = _resolve_git_root(raw_root)
    if root is None:
        return {
            "ok": True,
            "is_git_repo": False,
            "target_dir": str(raw_root),
            "branch": "",
            "upstream": "",
            "ahead": 0,
            "behind": 0,
            "files": [],
            "branches": [],
            "remote_branches": [],
            "merged_cleanable": [],
            "stashes": [],
            "commits": [],
            "tags": [],
            "gh_available": bool(tool_runtime.find_gh_bin()),
        "github_url": "",
            "summary": {
                "dirty_files": 0,
                "branch_count": 0,
                "merged_cleanable": 0,
                "stash_count": 0,
                "commit_count": 0,
                "tag_count": 0,
                "ahead": 0,
                "behind": 0,
            },
        }
    with ThreadPoolExecutor(max_workers=8) as pool:
        f_st = pool.submit(_parse_status, root)
        f_br = pool.submit(_run_git, root, ["branch", f"--format={_BRANCH_LIST_FMT}"])
        f_rb = pool.submit(_run_git, root, ["branch", "-r", f"--format={_REMOTE_BRANCH_LIST_FMT}"])
        f_bm = pool.submit(_run_git, root, ["branch", "--merged"])
        f_po = pool.submit(_read_branch_protection_overrides, root)
        f_sh = pool.submit(_collect_stashes, root)
        f_cm = pool.submit(_collect_commits, root, limit=60)
        f_tg = pool.submit(_collect_tags, root)
        st = f_st.result()
        if not st.get("ok"):
            return st
        rc_br, out_br, _ = f_br.result()
        rc_rb, out_rb, _ = f_rb.result()
        rc_bm, out_bm, _ = f_bm.result()
        prot_overrides = f_po.result()
        branches = _parse_branches_output(out_br if rc_br == 0 else "", "", st["branch"])
        local_names = {b["name"] for b in branches["local"] if b.get("name")}
        rem_items, rem_defaults = _parse_remote_branches_output(
            out_rb if rc_rb == 0 else "", local_names, return_defaults=True
        )
        protected_names = _effective_protected_branches(
            root, remote_defaults=rem_defaults, overrides=prot_overrides
        )
        branches["merged_cleanable"] = _filter_merged_cleanable(
            out_bm if rc_bm == 0 else "", st["branch"], protected_names
        )
        for b in branches["local"]:
            b["protected"] = b.get("name", "") in protected_names
        for rb in rem_items:
            rb["protected"] = rb.get("branch", "") in protected_names
        branches["remote"] = rem_items
        stashes = f_sh.result()
        commits, commits_has_more = f_cm.result()
        tags = f_tg.result()
    return {
        "ok": True,
        "is_git_repo": True,
        "target_dir": str(root),
        "branch": st["branch"],
        "upstream": st["upstream"],
        "ahead": st["ahead"],
        "behind": st["behind"],
        "files": st["files"],
        "branches": branches["local"],
        "remote_branches": branches.get("remote", []),
        "merged_cleanable": branches["merged_cleanable"],
        "stashes": stashes,
        "commits": commits,
        "commits_has_more": commits_has_more,
        "tags": tags,
        "op_state": _detect_git_op_state(root, st["files"]),
        "gh_available": bool(tool_runtime.find_gh_bin()),
        "github_url": _resolve_github_repo_url(root),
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


def git_status_only(target_dir: str | Path) -> dict:
    """Fast partial refresh returning only working-tree status and branch ahead/behind counts."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    st = _parse_status(root)
    if not st.get("ok"):
        return st
    files = st["files"]
    staged_cnt = sum(1 for f in files if f.get("staged"))
    unstaged_cnt = sum(1 for f in files if f.get("unstaged") or f.get("untracked") or not f.get("staged"))
    return {
        "ok": True,
        "is_git_repo": True,
        "target_dir": str(root),
        "branch": st["branch"],
        "upstream": st["upstream"],
        "ahead": st["ahead"],
        "behind": st["behind"],
        "files": files,
        "op_state": _detect_git_op_state(root, files),
        "summary": {
            "dirty_files": len(files),
            "staged_files": staged_cnt,
            "unstaged_files": unstaged_cnt,
            "ahead": st["ahead"],
            "behind": st["behind"],
        },
    }


def git_commits_page(
    target_dir: str | Path,
    *,
    skip: int = 0,
    limit: int = 60,
    branch: str = "",
    query: str = "",
    author: str = "",
    path: str = "",
) -> dict:
    """Return a paginated, optionally filtered slice of Git commit history."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    b_ref = str(branch or "").strip()
    if b_ref and b_ref != "--all":
        if b_ref.startswith("-") or any(c.isspace() for c in b_ref) or ".." in b_ref:
            return {"ok": False, "error": f"Invalid branch reference: {b_ref}"}
    p_rel = str(path or "").strip().replace("\\", "/").lstrip("/")
    if p_rel and (p_rel.startswith("-") or ".." in p_rel.split("/")):
        return {"ok": False, "error": f"Invalid file path: {path}"}
    eff_skip = max(0, int(skip or 0))
    eff_limit = max(1, min(int(limit or 60), 200))
    commits, has_more = _collect_commits(
        root,
        limit=eff_limit,
        skip=eff_skip,
        branch=b_ref,
        query=str(query or "").strip(),
        author=str(author or "").strip(),
        path=p_rel,
    )
    return {
        "ok": True,
        "commits": commits,
        "skip": eff_skip,
        "limit": eff_limit,
        "has_more": has_more,
        "branch": b_ref,
        "query": str(query or "").strip(),
        "author": str(author or "").strip(),
        "path": p_rel,
    }


def _safe_rel_path(root: Path, rel_path: str) -> tuple[str, Path | None, str]:
    clean = str(rel_path or "").strip().replace("\\", "/").lstrip("/")
    if not clean or ".." in Path(clean).parts:
        return "", None, f"Invalid file path: {rel_path}"
    full = (root / clean).resolve()
    try:
        full.relative_to(root)
    except ValueError:
        return "", None, f"Path escapes repository root: {rel_path}"
    return clean, full, ""


def _norm_lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _read_text_if_small(path: Path, max_bytes: int = 200000) -> str | None:
    if not path.is_file():
        return ""
    try:
        if path.stat().st_size > max_bytes:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if len(raw) > max_bytes or b"\x00" in raw[:4096]:
        return None
    return _norm_lf(raw.decode("utf-8", errors="replace"))


def _read_git_blob_text(root: Path, spec: str, max_bytes: int = 200000) -> str | None:
    """Read a git object (e.g. HEAD:path or :path) as normalized text if small and non-binary."""
    rc_show, raw_txt, _ = _run_git(root, ["show", spec])
    if rc_show != 0:
        return ""
    if len(raw_txt) > max_bytes or "\x00" in raw_txt[:4096]:
        return None
    return _norm_lf(raw_txt)


def git_working_file_diff(target_dir: str | Path, rel_path: str, ignore_ws: bool = False, scope: str = "auto") -> dict:
    """Return unified diff, parsed file_diffs, scope, and old/new text for block-level revert, staging, and editing."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    clean, full, perr = _safe_rel_path(root, rel_path)
    if full is None:
        return {"ok": False, "error": perr}

    rc_ls, _, _ = _run_git(root, ["ls-files", "--error-unmatch", "--", clean])
    if rc_ls != 0 and full.is_file():
        new_txt = _read_text_if_small(full, 150000)
        if new_txt is None:
            return {"ok": True, "path": clean, "diff": "", "file_diffs": [], "scope": "untracked", "untracked": True}
        lines = new_txt.splitlines()
        body = [f"diff --git a/{clean} b/{clean}", "new file mode 100644", "--- /dev/null", f"+++ b/{clean}"]
        if lines:
            body.append(f"@@ -0,0 +1,{len(lines)} @@")
            body.extend("+" + ln for ln in lines)
        clipped = "\n".join(body)[:200000]
        fdiffs = _parse_unified_diff_files(clipped)
        if not fdiffs:
            fdiffs = [{
                "rel_path": clean,
                "status": "added",
                "added": len(lines),
                "removed": 0,
                "has_changes": True,
                "diff_text": clipped,
            }]
        fdiffs[0]["old_text"] = ""
        fdiffs[0]["new_text"] = new_txt
        fdiffs[0]["untracked"] = True
        fdiffs[0]["scope"] = "untracked"
        return {"ok": True, "path": clean, "diff": clipped, "file_diffs": fdiffs, "scope": "untracked", "untracked": True}

    ws_flags = ["-w"] if ignore_ws else []
    req_scope = str(scope or "auto").strip().lower()
    if req_scope not in ("auto", "unstaged", "staged"):
        req_scope = "auto"

    resolved_scope = req_scope
    out = ""
    if req_scope == "staged":
        _, out, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", *ws_flags, "--cached", "--", clean])
    elif req_scope == "unstaged":
        _, out, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", *ws_flags, "--", clean])
    else:
        _, out_wt, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", *ws_flags, "--", clean])
        if (out_wt or "").strip():
            out = out_wt
            resolved_scope = "unstaged"
        else:
            _, out_idx, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", *ws_flags, "--cached", "--", clean])
            if (out_idx or "").strip():
                out = out_idx
                resolved_scope = "staged"
            else:
                _, out, _ = _run_git(root, ["-c", "core.quotepath=false", "diff", *ws_flags, "HEAD", "--", clean])
                resolved_scope = "unstaged"

    clipped = (out or "")[:200000]
    fdiffs = _parse_unified_diff_files(clipped)
    if fdiffs:
        if resolved_scope == "staged":
            old_txt = _read_git_blob_text(root, f"HEAD:{clean}")
            new_txt = _read_git_blob_text(root, f":{clean}")
        else:
            old_txt = _read_git_blob_text(root, f":{clean}")
            new_txt = _read_text_if_small(full)
        if old_txt is not None and new_txt is not None:
            fdiffs[0]["old_text"] = old_txt
            fdiffs[0]["new_text"] = new_txt
        fdiffs[0]["scope"] = resolved_scope
        fdiffs[0]["untracked"] = False
    return {"ok": True, "path": clean, "diff": clipped, "file_diffs": fdiffs, "scope": resolved_scope, "untracked": False}


def _backup_discard_file(root: Path, clean: str, full: Path) -> str:
    if not full.is_file():
        return ""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    discard_root = root / ".azu-backups" / "git_discard"
    bpath = discard_root / stamp / clean
    bpath.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(full, bpath)
    tool_runtime.finalize_azu_backup(root, r"^\d{8}_\d{6}(?:_\d+)?$", keep=20, subdir="git_discard")
    return bpath.relative_to(root).as_posix()


def git_apply_file_text(target_dir: str | Path, rel_path: str, content: str) -> dict:
    """Apply partially reverted text to a working-tree file after backing up to .azu-backups/."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    clean, full, perr = _safe_rel_path(root, rel_path)
    if full is None:
        return {"ok": False, "error": perr}
    backup_rel = _backup_discard_file(root, clean, full)
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(str(content), encoding="utf-8", newline="")
    return {"ok": True, "path": clean, "backup_rel": backup_rel}


def _run_git_chunked(
    root: Path,
    prefix_args: list[str],
    paths: list[str],
    *,
    chunk_size: int = 60,
    timeout: int = 30,
) -> tuple[int, str, str]:
    """Run a git command over path arguments in safe command-line chunks."""
    outs: list[str] = []
    for i in range(0, len(paths), max(1, chunk_size)):
        chunk = paths[i : i + max(1, chunk_size)]
        rc, out, stderr = _run_git(root, [*prefix_args, *chunk], timeout=timeout)
        if rc != 0:
            return rc, out, stderr
        if out:
            outs.append(out)
    return 0, "\n".join(outs), ""


def git_stage_files(target_dir: str | Path, paths: list[str] | None = None, *, unstage: bool = False, stage_all: bool = False) -> dict:
    """Stage or unstage specific files/folders or all working-tree changes."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    if stage_all:
        args = ["reset", "HEAD"] if unstage else ["add", "-A"]
        rc, out, stderr = _run_git(root, args)
        if rc != 0:
            return {"ok": False, "error": (stderr or out or "git stage failed").strip()}
        return {"ok": True, "unstage": unstage, "stage_all": True}
    clean_paths: list[str] = []
    for raw in (paths or []):
        clean, full, perr = _safe_rel_path(root, raw)
        if full is None:
            return {"ok": False, "error": perr}
        clean_paths.append(clean)
    if not clean_paths:
        return {"ok": False, "error": "No file paths provided"}
    prefix = ["reset", "HEAD", "--"] if unstage else ["add", "--"]
    rc, out, stderr = _run_git_chunked(root, prefix, clean_paths)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git stage failed").strip()}
    return {"ok": True, "paths": clean_paths, "unstage": unstage}


def git_commit(
    target_dir: str | Path,
    message: str,
    *,
    stage_all: bool = False,
    amend: bool = False,
    paths: list[str] | None = None,
    signoff: bool = False,
    no_verify: bool = False,
) -> dict:
    """Create a Git commit (optionally staging all changes, specific paths, or amending an unpushed commit)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    msg = str(message or "").strip()
    if not msg:
        return {"ok": False, "error": "Commit message is required"}
    clean_paths: list[str] = []
    if paths is not None:
        for raw_p in paths:
            rel, abs_p, perr = _safe_rel_path(root, str(raw_p or ""))
            if abs_p is None:
                return {"ok": False, "error": perr}
            if rel not in clean_paths:
                clean_paths.append(rel)
        if not clean_paths:
            return {"ok": False, "error": "Select at least one file to commit"}
        rc_add, out_add, err_add = _run_git_chunked(root, ["add", "--"], clean_paths)
        if rc_add != 0:
            return {"ok": False, "error": (err_add or out_add or "git add failed").strip()}
    elif stage_all:
        rc_add, out_add, err_add = _run_git(root, ["add", "-A"])
        if rc_add != 0:
            return {"ok": False, "error": (err_add or out_add or "git add -A failed").strip()}
    args = ["commit"]
    if signoff:
        args.append("-s")
    if no_verify:
        args.append("--no-verify")
    if amend:
        st = _parse_status(root)
        if st.get("upstream") and int(st.get("ahead") or 0) <= 0:
            return {"ok": False, "error": "Refusing to amend an already pushed commit"}
        args.append("--amend")
    if clean_paths:
        args.extend(["--only", "-m", msg, "--", *clean_paths])
    else:
        args.extend(["-m", msg])
    rc, out, stderr = _run_git(root, args, timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git commit failed").strip()}
    return {"ok": True, "output": (out or stderr).strip()}


def _git_remote_sync(
    target_dir: str | Path,
    action: str,
    remote: str = "origin",
    *,
    force_with_lease: bool = False,
    rebase: bool = False,
) -> dict:
    """Shared push/pull helper for current branch with detached-HEAD guard."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    st = _parse_status(root)
    branch = st.get("branch") or ""
    if not branch or branch == "-":
        return {"ok": False, "error": f"Cannot {action} on detached HEAD"}
    rem = str(remote or "origin").strip() or "origin"
    if action == "push":
        args = ["push"]
        if force_with_lease:
            args.append("--force-with-lease")
        if not st.get("upstream"):
            args.extend(["-u", rem, branch])
    else:
        flag = "--rebase" if rebase else "--ff-only"
        args = ["pull", flag] if st.get("upstream") else ["pull", flag, rem, branch]
    rc, out, stderr = _run_git(root, args, timeout=60)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or f"git {action} failed").strip()}
    return {
        "ok": True,
        "branch": branch,
        "force_with_lease": bool(force_with_lease) if action == "push" else False,
        "rebase": bool(rebase) if action == "pull" else False,
        "output": (out or stderr).strip(),
    }


def git_push(target_dir: str | Path, remote: str = "origin", *, force_with_lease: bool = False) -> dict:
    """Push current branch to remote (auto-setting upstream if missing; optional --force-with-lease)."""
    return _git_remote_sync(target_dir, "push", remote, force_with_lease=force_with_lease)


def git_pull(target_dir: str | Path, remote: str = "origin", *, rebase: bool = False) -> dict:
    """Pull current branch from remote (--ff-only by default, or --rebase)."""
    return _git_remote_sync(target_dir, "pull", remote, rebase=rebase)


def git_lfs_status(target_dir: str | Path) -> dict:
    """Inspect Git LFS installation, tracked patterns, and LFS-managed files."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rc_v, out_v, err_v = _run_git(root, ["lfs", "version"], timeout=10)
    installed = rc_v == 0
    version = (out_v or err_v).strip().splitlines()[0] if installed and (out_v or err_v).strip() else ""
    patterns: list[str] = []
    files: list[dict] = []
    if installed:
        rc_t, out_t, _ = _run_git(root, ["lfs", "track"], timeout=10)
        if rc_t == 0:
            for ln in out_t.splitlines():
                s = ln.strip()
                if not s or s.lower().startswith("listing tracked patterns"):
                    continue
                pat = s.split(" (", 1)[0].strip()
                if pat and pat not in patterns:
                    patterns.append(pat)
        rc_f, out_f, _ = _run_git(root, ["lfs", "ls-files", "-l"], timeout=15)
        if rc_f == 0:
            for ln in out_f.splitlines():
                s = ln.strip()
                if not s:
                    continue
                parts = s.split(None, 2)
                if len(parts) == 3:
                    files.append({"oid": parts[0][:12], "downloaded": parts[1] == "*", "path": parts[2]})
                else:
                    files.append({"oid": "", "downloaded": False, "path": s})
    return {
        "ok": True,
        "installed": installed,
        "version": version,
        "patterns": patterns,
        "files": files,
    }


def git_lfs_action(target_dir: str | Path, action: str, pattern: str = "") -> dict:
    """Run a Git LFS management action (install, track, untrack, pull, fetch)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    act = str(action or "").strip().lower()
    if act not in ("install", "track", "untrack", "pull", "fetch"):
        return {"ok": False, "error": f"Unsupported LFS action: {act}"}
    pat = str(pattern or "").strip()
    if act in ("track", "untrack"):
        if not pat or pat.startswith("-") or any(ch in pat for ch in ("\n", "\r")):
            return {"ok": False, "error": "Valid file pattern is required (e.g. *.psd or assets/*.wav)"}
        args = ["lfs", act, pat]
    else:
        args = ["lfs", act]
    rc, out, stderr = _run_git(root, args, timeout=60)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or f"git lfs {act} failed").strip()}
    status = git_lfs_status(root)
    return {
        "ok": True,
        "action": act,
        "pattern": pat,
        "output": (out or stderr).strip(),
        "status": status if status.get("ok") else None,
    }


_EXPLORER_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".azu-backups", ".pytest_cache", ".mypy_cache"}


def git_list_repo_tree(target_dir: str | Path, *, max_files: int = 1500) -> dict:
    """List repository files with VS Code-style tracked and ignored status overlays."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rc_ls, out_ls, _ = _run_git(root, ["ls-files"])
    tracked = sorted({ln.strip() for ln in out_ls.splitlines() if ln.strip()}) if rc_ls == 0 else []

    rc_ig, out_ig, _ = _run_git(root, ["status", "--porcelain=v1", "--ignored"])
    ignored_dirs_set: set[str] = set()
    ignored_files_set: set[str] = set()
    if rc_ig == 0:
        for ln in out_ig.splitlines():
            if not ln.startswith("!! "):
                continue
            raw_p = ln[3:].strip().strip('"')
            if raw_p.endswith("/"):
                ignored_dirs_set.add(raw_p.rstrip("/"))
            elif raw_p:
                ignored_files_set.add(raw_p)

    items: list[str] = []
    truncated = False
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d == ".git":
                continue
            d_rel = (rel_dir / d).as_posix() if rel_dir != Path(".") else d
            if d_rel in ignored_dirs_set or d in _EXPLORER_SKIP_DIRS:
                ignored_dirs_set.add(d_rel)
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for fn in sorted(filenames):
            rel = (rel_dir / fn).as_posix() if rel_dir != Path(".") else fn
            items.append(rel)
            if len(items) >= max_files:
                truncated = True
                break
        if truncated:
            break
    return {
        "ok": True,
        "files": items,
        "tracked": tracked,
        "ignored_files": sorted(ignored_files_set),
        "ignored_dirs": sorted(ignored_dirs_set),
        "truncated": truncated,
    }


def git_read_file_preview(target_dir: str | Path, rel_path: str) -> dict:
    """Read a UTF-8 repository file for read-only Explorer preview."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    clean, full, perr = _safe_rel_path(root, rel_path)
    if full is None:
        return {"ok": False, "error": perr}
    if not full.is_file():
        return {"ok": False, "error": f"File not found: {clean}"}
    try:
        raw = full.read_bytes()
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    if b"\x00" in raw[:4096]:
        return {"ok": True, "path": clean, "binary": True, "size": len(raw), "content": ""}
    truncated = len(raw) > 150000
    text = raw[:150000].decode("utf-8", errors="replace")
    return {"ok": True, "path": clean, "binary": False, "size": len(raw), "truncated": truncated, "content": text}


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
    rc, out, stderr = _run_git(root, ["-c", "core.quotepath=false", "stash", "show", "-p", "--stat", ref])
    if rc != 0:
        return {"ok": False, "error": (stderr or "git stash show failed").strip()}
    clipped = out[:200000]
    return {"ok": True, "ref": ref, "diff": clipped, "file_diffs": _parse_unified_diff_files(clipped)}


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


def git_branch_create(
    target_dir: str | Path,
    name: str,
    *,
    checkout: bool = True,
    start_point: str = "",
) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    bname = str(name or "").strip()
    if not _is_valid_branch_name(bname):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    sp = str(start_point or "").strip()
    if sp and (sp.startswith("-") or any(c.isspace() for c in sp) or ".." in sp):
        return {"ok": False, "error": f"Invalid start point: {sp}"}
    args = ["checkout", "-b", bname] if checkout else ["branch", bname]
    if sp:
        args.append(sp)
    rc, out, stderr = _run_git(root, args)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "Failed to create branch").strip()}
    return {"ok": True, "branch": bname, "start_point": sp, "output": (out or stderr).strip()}


def _delete_remote_branch(
    root: Path,
    branch: str,
    remote: str = "origin",
    *,
    check_remote_exists: bool = True,
) -> dict:
    """Delete a single branch on the specified remote via git push <remote> --delete <branch>."""
    rem = str(remote or "origin").strip() or "origin"
    if not _REMOTE_NAME_RE.match(rem):
        return {"remote_deleted": False, "remote_skipped": False, "remote_error": f"Invalid remote name: {rem}"}
    if check_remote_exists:
        rc_url, _, _ = _run_git(root, ["remote", "get-url", rem], timeout=10)
        if rc_url != 0:
            return {"remote_deleted": False, "remote_skipped": True, "remote_error": ""}
    rc, out, stderr = _run_git(root, ["push", rem, "--delete", branch], timeout=30)
    if rc == 0:
        _run_git(root, ["branch", "-dr", f"{rem}/{branch}"], timeout=10)
        return {"remote_deleted": True, "remote_skipped": False, "remote_error": ""}
    msg = (stderr or out or "Failed to delete remote branch").strip()
    if "remote ref does not exist" in msg.lower():
        _run_git(root, ["branch", "-dr", f"{rem}/{branch}"], timeout=10)
        return {"remote_deleted": False, "remote_skipped": True, "remote_error": ""}
    return {"remote_deleted": False, "remote_skipped": False, "remote_error": msg}


def git_branch_delete(
    target_dir: str | Path,
    name: str,
    *,
    force: bool = False,
    delete_remote: bool = False,
    remote: str = "origin",
) -> dict:
    """Delete a single local branch (-d by default, -D when force=True), optionally deleting the remote branch."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    bname = str(name or "").strip()
    if not _is_valid_branch_name(bname):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    st = _parse_status(root)
    if st.get("ok") and st.get("branch") == bname:
        return {"ok": False, "error": f"Cannot delete the currently checked-out branch: {bname}"}
    if _is_protected_branch(root, bname, remote=remote):
        return {"ok": False, "error": f"Protected branch cannot be deleted: {bname}"}
    flag = "-D" if force else "-d"
    rc, out, stderr = _run_git(root, ["branch", flag, bname])
    if rc != 0:
        msg = (stderr or out or "Failed to delete branch").strip()
        not_merged = "not fully merged" in msg.lower()
        return {"ok": False, "error": msg, "code": "NOT_MERGED" if not_merged else ""}
    res = {"ok": True, "branch": bname, "forced": bool(force), "output": (out or stderr).strip()}
    if delete_remote:
        res.update(_delete_remote_branch(root, bname, remote=remote))
    return res


def git_remote_branch_checkout(
    target_dir: str | Path,
    remote_ref: str,
    *,
    local_name: str = "",
) -> dict:
    """Create and check out a local tracking branch from a remote branch (e.g. origin/feat)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    ref = str(remote_ref or "").strip()
    if not ref or "/" not in ref or ref.startswith("-") or any(c.isspace() for c in ref) or ".." in ref:
        return {"ok": False, "error": f"Invalid remote branch reference: {ref}"}
    rem, rem_branch = ref.split("/", 1)
    if not _REMOTE_NAME_RE.match(rem) or not _is_valid_branch_name(rem_branch):
        return {"ok": False, "error": f"Invalid remote branch reference: {ref}"}
    bname = str(local_name or rem_branch).strip()
    if not _is_valid_branch_name(bname):
        return {"ok": False, "error": f"Invalid local branch name: {bname}"}
    rc, out, stderr = _run_git(root, ["checkout", "--track", "-b", bname, ref])
    if rc != 0:
        msg = (stderr or out or "Failed to check out remote branch").strip()
        dirty = "would be overwritten by checkout" in msg.lower() or "please commit your changes or stash them" in msg.lower()
        return {"ok": False, "error": msg, "code": "DIRTY_OVERWRITE" if dirty else ""}
    return {"ok": True, "branch": bname, "remote_ref": ref, "output": (out or stderr).strip()}


def git_remote_branch_delete(
    target_dir: str | Path,
    remote: str = "origin",
    branch: str = "",
) -> dict:
    """Delete a remote branch directly via git push <remote> --delete <branch> and prune local tracking ref."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rem = str(remote or "origin").strip() or "origin"
    bname = str(branch or "").strip()
    if not _REMOTE_NAME_RE.match(rem):
        return {"ok": False, "error": f"Invalid remote name: {rem}"}
    if not _is_valid_branch_name(bname):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    if _is_protected_branch(root, bname, remote=rem):
        return {"ok": False, "error": f"Protected remote branch cannot be deleted: {rem}/{bname}"}
    info = _delete_remote_branch(root, bname, remote=rem)
    if info.get("remote_error"):
        return {"ok": False, "error": info["remote_error"], "remote": rem, "branch": bname}
    return {
        "ok": True,
        "remote": rem,
        "branch": bname,
        "remote_deleted": bool(info.get("remote_deleted")),
        "remote_skipped": bool(info.get("remote_skipped")),
    }


def git_branch_set_protected(
    target_dir: str | Path,
    name: str,
    protected: bool = True,
    *,
    remote: str = "origin",
) -> dict:
    """Enable or disable per-repo branch protection in local .git/config."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    bname = str(name or "").strip()
    if not _is_valid_branch_name(bname):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    custom_protected, custom_unprotected = _read_branch_protection_overrides(root)
    is_default = bname in _PROTECTED_BRANCHES or bname == _remote_default_branch(root, remote=remote)
    if protected:
        custom_unprotected.discard(bname)
        if is_default:
            custom_protected.discard(bname)
        else:
            custom_protected.add(bname)
    else:
        custom_protected.discard(bname)
        if is_default:
            custom_unprotected.add(bname)
        else:
            custom_unprotected.discard(bname)
    ok, werr = _write_branch_protection_overrides(root, custom_protected, custom_unprotected)
    if not ok:
        return {"ok": False, "error": werr}
    return {"ok": True, "branch": bname, "protected": bool(protected)}


def git_branch_rename(target_dir: str | Path, old_name: str, new_name: str) -> dict:
    """Rename a local Git branch via git branch -m."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    src = str(old_name or "").strip()
    dst = str(new_name or "").strip()
    if not _is_valid_branch_name(src):
        return {"ok": False, "error": f"Invalid source branch name: {src}"}
    if not _is_valid_branch_name(dst):
        return {"ok": False, "error": f"Invalid new branch name: {dst}"}
    if src == dst:
        return {"ok": False, "error": "New branch name is identical to the current name"}
    rc, out, stderr = _run_git(root, ["branch", "-m", src, dst])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "Failed to rename branch").strip()}
    return {"ok": True, "old_name": src, "new_name": dst, "output": (out or stderr).strip()}


def git_fetch_prune(target_dir: str | Path, remote: str = "origin") -> dict:
    """Fetch from remote with --prune to refresh tracking refs."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rem = str(remote or "origin").strip()
    if not re.match(r"^[A-Za-z0-9._-]{1,40}$", rem):
        return {"ok": False, "error": f"Invalid remote name: {rem}"}
    rc, out, stderr = _run_git(root, ["fetch", "--prune", "--tags", rem], timeout=45)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git fetch failed").strip()}
    st = _parse_status(root)
    return {
        "ok": True,
        "remote": rem,
        "branch": st.get("branch", ""),
        "upstream": st.get("upstream", ""),
        "ahead": st.get("ahead", 0),
        "behind": st.get("behind", 0),
        "output": (out or stderr or "Fetch completed.").strip(),
    }


def git_resolve_conflict(
    target_dir: str | Path,
    rel_path: str,
    *,
    strategy: str = "ours",
) -> dict:
    """Resolve a conflicted file using --ours, --theirs, or mark resolved (git add)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    strat = str(strategy or "ours").strip().lower()
    if strat not in ("ours", "theirs", "mark"):
        return {"ok": False, "error": f"Invalid conflict strategy: {strat}"}
    clean_rel = str(rel_path or "").replace("\\", "/").strip().lstrip("/")
    if not clean_rel or ".." in clean_rel.split("/"):
        return {"ok": False, "error": "Invalid relative path"}
    try:
        target_p = (root / clean_rel).resolve()
        target_p.relative_to(root)
    except (OSError, ValueError):
        return {"ok": False, "error": "Path escapes repository root"}

    outputs: list[str] = []
    if strat in ("ours", "theirs"):
        rc, out, stderr = _run_git(root, ["checkout", f"--{strat}", "--", clean_rel])
        if rc != 0:
            return {"ok": False, "error": (stderr or out or f"git checkout --{strat} failed").strip()}
        if (out or stderr).strip():
            outputs.append((out or stderr).strip())
    rc2, out2, stderr2 = _run_git(root, ["add", "--", clean_rel])
    if rc2 != 0:
        return {"ok": False, "error": (stderr2 or out2 or "git add failed").strip()}
    if (out2 or stderr2).strip():
        outputs.append((out2 or stderr2).strip())
    return {
        "ok": True,
        "path": clean_rel,
        "strategy": strat,
        "output": "\n".join(outputs),
    }


def git_abort_op(target_dir: str | Path) -> dict:
    """Abort an in-progress merge, rebase, or cherry-pick operation."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    op = _detect_git_op_state(root).get("in_progress", "")
    if not op:
        return {"ok": False, "error": "No merge, rebase, or cherry-pick operation is currently in progress."}
    rc, out, stderr = _run_git(root, [op, "--abort"])
    if rc != 0:
        return {"ok": False, "error": (stderr or out or f"git {op} --abort failed").strip()}
    return {"ok": True, "aborted": op, "output": (out or stderr or f"Aborted {op}.").strip()}


def git_sync_preview(target_dir: str | Path, source_branch: str = "") -> dict:
    """Preview incoming commits from upstream or a specified branch before pull/merge."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    st = _parse_status(root)
    if not st.get("ok"):
        return st
    ref = str(source_branch or "").strip() or str(st.get("upstream") or "").strip()
    incoming: list[dict] = []
    if ref and not ref.startswith("-") and not any(c.isspace() for c in ref) and ".." not in ref:
        rc, out, _ = _run_git(root, ["log", f"HEAD..{ref}", "-n", "40", "--format=%H%x1f%h%x1f%an%x1f%ad%x1f%s", "--date=short"])
        if rc == 0 and out.strip():
            for ln in out.splitlines():
                parts = ln.split("\x1f")
                if len(parts) >= 5:
                    incoming.append({
                        "hash": parts[0],
                        "short": parts[1],
                        "author": parts[2],
                        "date": parts[3],
                        "subject": parts[4],
                    })
    return {
        "ok": True,
        "branch": st["branch"],
        "upstream": st["upstream"],
        "target_ref": ref,
        "ahead": st["ahead"],
        "behind": st["behind"],
        "dirty_count": len(st["files"]),
        "incoming": incoming,
    }


def _parse_overwrite_files(stderr_text: str) -> list[str]:
    files: list[str] = []
    capture = False
    for raw in str(stderr_text or "").splitlines():
        ln = raw.strip()
        if "would be overwritten by" in ln:
            capture = True
            continue
        if capture:
            if not ln or ln.startswith(("Please ", "Aborting", "error:", "hint:")):
                if files:
                    break
                continue
            files.append(ln)
    return files


def git_branch_switch(target_dir: str | Path, name: str, *, auto_stash: bool = False) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    bname = str(name or "").strip()
    if not _is_valid_branch_name(bname):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    stashed = False
    if auto_stash:
        rc_s, out_s, err_s = _run_git(root, ["stash", "push", "-u", "-m", f"auto-stash before switching to {bname}"])
        if rc_s != 0:
            return {"ok": False, "error": (err_s or out_s or "Auto-stash failed").strip()}
        stashed = "No local changes to save" not in (out_s + err_s)
    rc, out, stderr = _run_git(root, ["checkout", bname])
    if rc != 0:
        detail = (stderr or out or "Failed to switch branch").strip()
        if ("would be overwritten by checkout" in detail) or ("Please commit your changes or stash them" in detail):
            return {
                "ok": False,
                "code": "DIRTY_OVERWRITE",
                "conflict_files": _parse_overwrite_files(detail),
                "error": detail,
            }
        return {"ok": False, "error": detail}
    return {"ok": True, "branch": bname, "auto_stashed": stashed, "output": (out or stderr).strip()}


def git_branch_merge(target_dir: str | Path, name: str, *, into_target: bool = False) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    bname = str(name or "").strip()
    if not _is_valid_branch_name(bname):
        return {"ok": False, "error": f"Invalid branch name: {bname}"}
    if not into_target:
        rc, out, stderr = _run_git(root, ["merge", "--no-edit", bname], timeout=30)
        if rc != 0:
            _run_git(root, ["merge", "--abort"])
            return {"ok": False, "error": (stderr or out or "git merge failed (aborted cleanly)").strip()}
        return {"ok": True, "branch": bname, "into_target": False, "output": (out or stderr).strip()}

    st = _parse_status(root)
    if not st.get("ok"):
        return st
    orig_branch = str(st.get("branch") or "").strip()
    if not orig_branch or orig_branch == "HEAD" or orig_branch.startswith("("):
        return {"ok": False, "error": "Cannot merge from detached HEAD into target branch"}
    if orig_branch == bname:
        return {"ok": False, "error": f"Already on branch {bname}"}
    if st.get("files"):
        return {"ok": False, "error": "Working tree has uncommitted changes; commit or stash before merging into another branch"}
    rc_co, out_co, err_co = _run_git(root, ["checkout", bname], timeout=20)
    if rc_co != 0:
        return {"ok": False, "error": (err_co or out_co or f"Failed to checkout {bname}").strip()}
    rc, out, stderr = _run_git(root, ["merge", "--no-edit", orig_branch], timeout=30)
    if rc != 0:
        _run_git(root, ["merge", "--abort"])
        _run_git(root, ["checkout", orig_branch], timeout=20)
        return {"ok": False, "error": (stderr or out or "git merge failed (aborted and restored original branch)").strip()}
    return {"ok": True, "branch": bname, "source": orig_branch, "target": bname, "into_target": True, "output": (out or stderr).strip()}


def git_branch_delete_merged(
    target_dir: str | Path,
    names: list[str] | None = None,
    *,
    delete_remote: bool = False,
    remote: str = "origin",
) -> dict:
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
    remote_deleted, remote_failed = [], []
    if delete_remote and deleted:
        rem = str(remote or "origin").strip() or "origin"
        if not _REMOTE_NAME_RE.match(rem):
            remote_failed.append({"branch": deleted[0], "error": f"Invalid remote name: {rem}"})
        else:
            rc_url, _, _ = _run_git(root, ["remote", "get-url", rem], timeout=10)
            if rc_url == 0:
                for b in deleted:
                    rinfo = _delete_remote_branch(root, b, remote=rem, check_remote_exists=False)
                    if rinfo["remote_deleted"]:
                        remote_deleted.append(b)
                    elif rinfo["remote_error"]:
                        remote_failed.append({"branch": b, "error": rinfo["remote_error"]})
    return {
        "ok": True,
        "deleted": deleted,
        "failed": failed,
        "remote_deleted": remote_deleted,
        "remote_failed": remote_failed,
    }


def git_commit_diff(target_dir: str | Path, commit_hash: str, ignore_ws: bool = False) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    h = str(commit_hash or "").strip()
    if not _HASH_RE.match(h):
        return {"ok": False, "error": f"Invalid commit hash: {h}"}
    ws_flags = ["-w"] if ignore_ws else []
    rc, out, stderr = _run_git(root, ["-c", "core.quotepath=false", "show", "--stat", "--patch", *ws_flags, h])
    if rc != 0:
        return {"ok": False, "error": (stderr or "git show failed").strip()}
    clipped = out[:200000]
    return {"ok": True, "hash": h, "diff": clipped, "file_diffs": _parse_unified_diff_files(clipped)}


def _discard_one(root: Path, rel_path: str) -> tuple[dict | None, str]:
    rel, abs_p, perr = _safe_rel_path(root, rel_path)
    if abs_p is None:
        return None, perr
    backup_rel = _backup_discard_file(root, rel, abs_p)
    rc_head, _, _ = _run_git(root, ["cat-file", "-e", f"HEAD:{rel}"])
    if rc_head == 0:
        rc, out, stderr = _run_git(root, ["checkout", "HEAD", "--", rel])
        if rc != 0:
            return None, (stderr or out or "git checkout HEAD failed").strip()
    else:
        _run_git(root, ["rm", "--cached", "--ignore-unmatch", "--", rel])
        if abs_p.is_file():
            abs_p.unlink()
    return {"path": rel, "backup_rel": backup_rel}, ""


def git_discard_file(target_dir: str | Path, rel_path: str) -> dict:
    """Safely discard uncommitted changes in a single file after backing up to .azu-backups/."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    res, derr = _discard_one(root, rel_path)
    if res is None:
        return {"ok": False, "error": derr}
    return {"ok": True, **res}


def git_discard_paths(target_dir: str | Path, paths: list[str]) -> dict:
    """Safely discard uncommitted changes across multiple files (e.g. a folder) with batched git calls and backups."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    clean_list = [str(p or "").strip() for p in (paths or []) if str(p or "").strip()]
    if not clean_list:
        return {"ok": False, "error": "No file paths provided."}
    if len(clean_list) == 1:
        res, derr = _discard_one(root, clean_list[0])
        if res is None:
            return {"ok": False, "error": f"{clean_list[0]}: {derr}", "paths": [], "backups": []}
        bks = [res["backup_rel"]] if res["backup_rel"] else []
        return {"ok": True, "count": 1, "paths": [res["path"]], "backups": bks}

    validated: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for rel_p in clean_list:
        rel, abs_p, perr = _safe_rel_path(root, rel_p)
        if abs_p is None:
            return {"ok": False, "error": f"{rel_p}: {perr}", "paths": [], "backups": []}
        if rel not in seen:
            seen.add(rel)
            validated.append((rel, abs_p))

    backups: list[str] = []
    for rel, abs_p in validated:
        bk = _backup_discard_file(root, rel, abs_p)
        if bk:
            backups.append(bk)

    all_rels = [rel for rel, _ in validated]
    in_head: set[str] = set()
    rc_ls, out_ls, _ = _run_git_chunked(root, ["-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", "HEAD", "--"], all_rels)
    if rc_ls == 0 and out_ls:
        for line in out_ls.splitlines():
            p_norm = line.strip().replace("\\", "/")
            if p_norm:
                in_head.add(p_norm)

    tracked_rels = [rel for rel in all_rels if rel in in_head]
    untracked_pairs = [(rel, abs_p) for rel, abs_p in validated if rel not in in_head]

    if tracked_rels:
        rc_co, out_co, err_co = _run_git_chunked(root, ["checkout", "HEAD", "--"], tracked_rels)
        if rc_co != 0:
            return {"ok": False, "error": (err_co or out_co or "git checkout HEAD failed").strip(), "paths": [], "backups": backups}

    if untracked_pairs:
        untracked_rels = [rel for rel, _ in untracked_pairs]
        _run_git_chunked(root, ["rm", "--cached", "--ignore-unmatch", "--"], untracked_rels)
        for _, abs_p in untracked_pairs:
            if abs_p.is_file():
                abs_p.unlink()

    return {"ok": True, "count": len(all_rels), "paths": all_rels, "backups": backups}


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


def git_cherry_pick(target_dir: str | Path, commit_hash: str) -> dict:
    """Cherry-pick a single commit onto HEAD; auto-aborts cleanly on conflict."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    h = str(commit_hash or "").strip()
    if not _HASH_RE.match(h):
        return {"ok": False, "error": f"Invalid commit hash: {h}"}
    rc, out, stderr = _run_git(root, ["cherry-pick", h])
    if rc != 0:
        _run_git(root, ["cherry-pick", "--abort"])
        return {"ok": False, "error": (stderr or out or "git cherry-pick failed (aborted cleanly)").strip()}
    return {"ok": True, "hash": h, "output": (out or stderr).strip()}


def git_ignore_and_untrack(
    target_dir: str | Path,
    rel_path: str,
    *,
    is_dir: bool = False,
    untrack: bool = True,
) -> dict:
    """Append file or folder rule to .gitignore and optionally untrack via git rm --cached."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel, full_p, perr = _safe_rel_path(root, rel_path)
    if full_p is None:
        return {"ok": False, "error": perr}
    target_is_dir = bool(is_dir or full_p.is_dir())
    rule = rel.rstrip("/") + "/" if target_is_dir else rel
    gi = root / ".gitignore"
    existing = gi.read_text(encoding="utf-8", errors="ignore") if gi.is_file() else ""
    lines = [ln.strip() for ln in existing.splitlines()]
    added = False
    if rule not in lines:
        sep = "" if (not existing or existing.endswith("\n")) else "\n"
        tool_runtime.atomic_write_text(gi, existing + sep + rule + "\n")
        added = True
    out_msg = ""
    if untrack:
        rm_args = ["rm", "-r", "--cached", "--ignore-unmatch", "--", rel] if target_is_dir else ["rm", "--cached", "--ignore-unmatch", "--", rel]
        rc, out, stderr = _run_git(root, rm_args)
        if rc != 0:
            return {"ok": False, "error": (stderr or out or "git rm --cached failed").strip()}
        out_msg = (out or stderr).strip()
    return {
        "ok": True,
        "path": rel,
        "rule": rule,
        "is_dir": target_is_dir,
        "added_to_gitignore": added,
        "untracked": bool(untrack),
        "output": out_msg,
    }


def git_tag_create(target_dir: str | Path, name: str, message: str = "", target_ref: str = "") -> dict:
    """Create a local annotated Git tag (at HEAD or a specified commit hash)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    tname = str(name or "").strip()
    if not tname or not _TAG_RE.match(tname) or tname.startswith("-"):
        return {"ok": False, "error": f"Invalid tag name: {name}"}
    tref = str(target_ref or "").strip()
    if tref and not _HASH_RE.match(tref):
        return {"ok": False, "error": f"Invalid commit ref for tag: {tref}"}
    msg = str(message or "").strip()
    args = ["tag", "-a", tname, "-m", msg or f"Release {tname}"]
    if tref:
        args.append(tref)
    rc, out, stderr = _run_git(root, args)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git tag failed").strip()}
    return {"ok": True, "tag": tname, "target_ref": tref, "output": (out or stderr).strip()}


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


def _list_remote_tags(root: Path, remote: str = "origin") -> tuple[bool, set[str], str]:
    rc, out, err = _run_git(root, ["ls-remote", "--tags", "--refs", remote], timeout=10)
    if rc != 0:
        return False, set(), (err or out).strip()
    names: set[str] = set()
    for ln in out.splitlines():
        parts = ln.strip().split()
        if len(parts) >= 2 and parts[1].startswith("refs/tags/"):
            names.add(parts[1][len("refs/tags/"):])
    return True, names, ""


def git_tag_remote_status(target_dir: str | Path, remote: str = "origin") -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    local_tags = _collect_tags(root, limit=80)
    ok_rem, remote_names, rem_err = _list_remote_tags(root, remote=remote)
    seen: set[str] = set()
    merged: list[dict] = []
    for t in local_tags:
        name = str(t.get("name") or "")
        seen.add(name)
        sync = ("synced" if name in remote_names else "local_only") if ok_rem else "local"
        merged.append({**t, "sync": sync})
    if ok_rem:
        for rname in sorted(remote_names - seen, reverse=True):
            merged.append({"name": rname, "date": "", "subject": "(remote only)", "sync": "remote_only"})
    return {"ok": True, "remote_checked": ok_rem, "remote_error": rem_err, "tags": merged}


def git_tag_sync(target_dir: str | Path, remote: str = "origin") -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rc, out, stderr = _run_git(root, ["fetch", remote, "--tags", "--prune-tags"], timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git fetch --tags failed").strip()}
    st = git_tag_remote_status(root, remote=remote)
    st["output"] = (out or stderr).strip()
    return st


def git_tag_detail(target_dir: str | Path, name: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    tname = str(name or "").strip()
    if not tname or ".." in tname or tname.startswith("-"):
        return {"ok": False, "error": "Invalid tag name."}
    rc, out, stderr = _run_git(
        root,
        ["show", "--stat", "--date=short", "--format=%H%x1f%an%x1f%ad%x1f%s%x1f%b%x1e", tname],
        timeout=15,
    )
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git show failed").strip()}
    meta_part, _, stat_part = out.partition("\x1e")
    # Annotated tags emit a header before the commit format; keep the last 5-field segment
    fields = meta_part.split("\x1f")
    if len(fields) >= 5:
        sha_raw = fields[0].splitlines()[-1].strip()
        tag_header = "\n".join(fields[0].splitlines()[:-1]).strip()
        author, date, subject, body = fields[1].strip(), fields[2].strip(), fields[3].strip(), fields[4].strip()
    else:
        sha_raw, tag_header, author, date, subject, body = "", "", "", "", tname, meta_part.strip()
    return {
        "ok": True,
        "name": tname,
        "sha": sha_raw,
        "short_sha": sha_raw[:8],
        "author": author,
        "date": date,
        "subject": subject,
        "body": body,
        "tag_header": tag_header,
        "stat": stat_part.strip(),
    }


def git_tag_delete_remote(target_dir: str | Path, name: str, remote: str = "origin") -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    tname = str(name or "").strip()
    if not tname or ".." in tname or tname.startswith("-"):
        return {"ok": False, "error": "Invalid tag name."}
    rc, out, stderr = _run_git(root, ["push", remote, f":refs/tags/{tname}"], timeout=25)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git push delete tag failed").strip()}
    return {"ok": True, "tag": tname, "output": (out or stderr).strip()}


def _run_gh(root: Path, args: list[str], *, timeout: int = 30, stdin_text: str | None = None) -> tuple[int, str, str]:
    gh_bin = tool_runtime.find_gh_bin()
    if not gh_bin:
        return 1, "", "GitHub CLI (gh) is not installed on PATH."
    try:
        proc = subprocess.run(
            [gh_bin, *args],
            cwd=str(root),
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        out_s, err_s = proc.stdout or "", proc.stderr or ""
        if not _is_background_probe("gh", args):
            _record_cmd(root, "gh", args, proc.returncode, out_s, err_s, source="ui")
        return proc.returncode, out_s, err_s
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)


def _gh_json_list(root: Path, args: list[str], *, timeout: int = 20) -> list[dict]:
    rc, out, _ = _run_gh(root, args, timeout=timeout)
    if rc != 0 or not out.strip():
        return []
    try:
        parsed = json.loads(out)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _resolve_github_repo_url(root: Path) -> str:
    """Resolve https://github.com/owner/repo from origin remote URL if available."""
    rc, out, _ = tool_runtime.run_git(root, ["remote", "get-url", "origin"], timeout=5)
    if rc != 0:
        return ""
    raw = (out or "").strip()
    m = re.match(r"^(?:https?://github\.com/|git@github\.com:)([^/]+/[^/]+?)(?:\.git)?/?$", raw)
    if not m:
        return ""
    return f"https://github.com/{m.group(1)}"


_WF_REF_RE = re.compile(r"^[A-Za-z0-9._/-]{1,128}$")
_WF_INPUT_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _validate_workflow_ref(workflow: str) -> tuple[str | None, str]:
    wf = str(workflow or "").strip()
    if not wf or wf.startswith("-") or ".." in wf or not _WF_REF_RE.match(wf):
        return None, f"Invalid workflow identifier: {workflow}"
    return wf, ""


def _normalize_dispatch_input(iname: str, idef: dict | None) -> dict:
    """Normalize a single workflow_dispatch input definition."""
    d = idef if isinstance(idef, dict) else {}
    itype = str(d.get("type") or "string").strip().lower()
    opts = [str(o) for o in (d.get("options") or [])] if isinstance(d.get("options"), list) else []
    dval = d.get("default")
    if itype == "boolean":
        dval = bool(dval) if isinstance(dval, bool) else str(dval or "").strip().lower() == "true"
    elif dval is None:
        dval = ""
    else:
        dval = str(dval)
    req = d.get("required", False)
    if not isinstance(req, bool):
        req = str(req or "").strip().lower() == "true"
    return {
        "name": str(iname),
        "description": str(d.get("description") or ""),
        "type": itype,
        "default": dval,
        "required": req,
        "options": opts,
    }


def _strip_yaml_scalar(val: str) -> str:
    """Strip inline YAML comments outside quotes and unquote scalar strings."""
    s = val.strip()
    if not s:
        return ""
    if s[0] in ('"', "'"):
        end = s.find(s[0], 1)
        if end != -1:
            return s[1:end]
    return re.sub(r"\s+#.*$", "", s).strip()


def _parse_workflow_dispatch_fallback(raw: str) -> tuple[bool, list[dict]]:
    """Zero-dependency stdlib fallback parser for GitHub Actions workflow_dispatch."""
    has_dispatch = False
    inputs_list: list[dict] = []
    lines = raw.splitlines()
    in_on = False
    on_indent = -1
    in_wd = False
    wd_indent = -1
    in_inputs = False
    inputs_indent = -1
    cur_name: str | None = None
    cur_def: dict | None = None
    cur_indent = -1
    in_options = False
    options_indent = -1

    def flush_cur() -> None:
        nonlocal cur_name, cur_def, in_options
        if cur_name is not None:
            inputs_list.append(_normalize_dispatch_input(cur_name, cur_def))
            cur_name = None
            cur_def = None
            in_options = False

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if not in_on:
            m_on = re.match(r'''^["']?on["']?\s*:(.*)$''', stripped)
            if m_on and indent == 0:
                rest = _strip_yaml_scalar(m_on.group(1))
                if rest == "workflow_dispatch":
                    return True, []
                if rest.startswith("[") and rest.endswith("]"):
                    items = [_strip_yaml_scalar(x) for x in rest[1:-1].split(",")]
                    return ("workflow_dispatch" in items), []
                in_on = True
                on_indent = indent
            continue

        if indent <= on_indent:
            flush_cur()
            break

        if in_wd and indent <= wd_indent:
            flush_cur()
            in_wd = False
            in_inputs = False

        if not in_wd:
            if stripped.startswith("- "):
                if _strip_yaml_scalar(stripped[2:]) == "workflow_dispatch":
                    has_dispatch = True
                continue
            m_wd = re.match(r"^workflow_dispatch\s*:(.*)$", stripped)
            if m_wd:
                has_dispatch = True
                in_wd = True
                wd_indent = indent
            continue

        if in_inputs and indent <= inputs_indent:
            flush_cur()
            in_inputs = False

        if not in_inputs:
            if re.match(r"^inputs\s*:(.*)$", stripped):
                in_inputs = True
                inputs_indent = indent
            continue

        # Inside workflow_dispatch.inputs
        if cur_name is None or indent <= cur_indent:
            flush_cur()
            m_key = re.match(r"^([A-Za-z0-9_.-]+)\s*:(.*)$", stripped)
            if m_key:
                cur_name = m_key.group(1)
                cur_def = {}
                cur_indent = indent
            continue

        # Inside a specific input definition
        if in_options:
            if stripped.startswith("- ") and indent >= options_indent:
                cur_def.setdefault("options", []).append(_strip_yaml_scalar(stripped[2:]))
                continue
            in_options = False

        m_prop = re.match(r"^([A-Za-z0-9_-]+)\s*:(.*)$", stripped)
        if m_prop and cur_def is not None:
            pkey = m_prop.group(1).strip()
            pval_raw = m_prop.group(2).strip()
            if pkey == "options":
                if pval_raw.startswith("[") and pval_raw.endswith("]"):
                    cur_def["options"] = [_strip_yaml_scalar(x) for x in pval_raw[1:-1].split(",") if _strip_yaml_scalar(x)]
                else:
                    cur_def["options"] = []
                    in_options = True
                    options_indent = indent
            else:
                cur_def[pkey] = _strip_yaml_scalar(pval_raw)

    flush_cur()
    return has_dispatch, inputs_list


def _parse_local_workflow_dispatch(root: Path) -> dict[str, dict]:
    """Inspect .github/workflows/*.yml for workflow_dispatch triggers and inputs."""
    wf_dir = root / ".github" / "workflows"
    out: dict[str, dict] = {}
    if not wf_dir.is_dir():
        return out
    try:
        import yaml  # type: ignore
    except Exception:
        yaml = None
    for yml_p in sorted(wf_dir.iterdir()):
        if not yml_p.is_file() or yml_p.suffix.lower() not in {".yml", ".yaml"}:
            continue
        try:
            raw = yml_p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        has_dispatch = False
        inputs_list: list[dict] = []
        if yaml is not None:
            try:
                doc = yaml.safe_load(raw)
            except Exception:
                doc = None
            if isinstance(doc, dict):
                on_blk = doc.get("on")
                if on_blk is None and True in doc:
                    on_blk = doc.get(True)
                if isinstance(on_blk, str) and on_blk == "workflow_dispatch":
                    has_dispatch = True
                elif isinstance(on_blk, list) and "workflow_dispatch" in on_blk:
                    has_dispatch = True
                elif isinstance(on_blk, dict) and "workflow_dispatch" in on_blk:
                    has_dispatch = True
                    wd = on_blk.get("workflow_dispatch")
                    raw_inputs = wd.get("inputs") if isinstance(wd, dict) else None
                    if isinstance(raw_inputs, dict):
                        for iname, idef in raw_inputs.items():
                            inputs_list.append(_normalize_dispatch_input(str(iname), idef))
        else:
            has_dispatch, inputs_list = _parse_workflow_dispatch_fallback(raw)
        out[yml_p.name] = {"has_dispatch": has_dispatch, "inputs": inputs_list}
    return out


def _gh_auth_probe(root: Path) -> tuple[bool, bool, str, list[dict], str]:
    """Return (gh_available, authenticated, active_user, accounts, auth_text)."""
    if not tool_runtime.find_gh_bin():
        return False, False, "", [], ""
    rc_a, out_a, err_a = _run_gh(root, ["auth", "status"], timeout=15)
    auth_text = (out_a + "\n" + err_a).strip()
    active_user, accounts = tool_runtime.parse_gh_auth_accounts(auth_text)
    return True, (rc_a == 0 or bool(accounts)), active_user, accounts, auth_text


def _load_local_ref_sha_map(root: Path) -> dict[str, str]:
    """Build an O(1) lookup map of local tags (peeled) and branches via a single `git show-ref --dereference` call."""
    rc, out, _ = _run_git(root, ["show-ref", "--dereference"])
    if rc != 0 or not out:
        return {}
    ref_map: dict[str, str] = {}
    for ln in out.splitlines():
        parts = ln.strip().split(None, 1)
        if len(parts) != 2:
            continue
        sha, ref = parts
        if ref.endswith("^{}"):
            base_ref = ref[:-3]
            ref_map[base_ref] = sha
            continue
        ref_map.setdefault(ref, sha)
        if ref.startswith("refs/heads/"):
            ref_map.setdefault(ref[len("refs/heads/"):], sha)
        elif ref.startswith("refs/remotes/origin/"):
            short_rem = ref[len("refs/remotes/"):]
            ref_map.setdefault(short_rem, sha)
            ref_map.setdefault(ref[len("refs/remotes/origin/"):], sha)
    return ref_map


def _enrich_gh_overview_releases(root: Path, releases: list, api_releases: list, repo_url: str) -> None:
    """Attach resolved target_sha, target_commitish, and html_url onto gh_overview release items."""
    if not releases:
        return
    api_by_tag: dict[str, dict] = {}
    for item in (api_releases or []):
        if isinstance(item, dict):
            tname = str(item.get("tag_name") or "").strip()
            if tname and tname not in api_by_tag:
                api_by_tag[tname] = item
    ref_map = _load_local_ref_sha_map(root)
    for rel in releases:
        if not isinstance(rel, dict):
            continue
        tag = str(rel.get("tagName") or "").strip()
        is_draft = bool(rel.get("isDraft"))
        api_item = api_by_tag.get(tag) or {}
        if not rel.get("url"):
            html_url = str(api_item.get("html_url") or "").strip()
            if html_url:
                rel["url"] = html_url
            elif repo_url and tag:
                rel["url"] = f"{repo_url}/releases/tag/{tag}"
        tc = str(api_item.get("target_commitish") or "").strip()
        if tc:
            rel["target_commitish"] = tc
        target_sha = ""
        if not is_draft and tag:
            target_sha = ref_map.get(f"refs/tags/{tag}", "")
            if not target_sha and not ref_map:
                local_tag = _resolve_local_commit(root, f"refs/tags/{tag}")
                if local_tag and local_tag.get("sha"):
                    target_sha = local_tag["sha"]
        if not target_sha and tc:
            if _HEX_SHA_RE.match(tc):
                target_sha = tc
            else:
                target_sha = ref_map.get(tc, "") or ref_map.get(f"refs/heads/{tc}", "")
                if not target_sha and not ref_map:
                    local_tc = _resolve_local_commit(root, tc)
                    if local_tc and local_tc.get("sha"):
                        target_sha = local_tc["sha"]
        if target_sha:
            rel["target_sha"] = target_sha


def gh_overview(target_dir: str | Path) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    repo_url = _resolve_github_repo_url(root)
    gh_avail, authenticated, active_user, accounts, auth_text = _gh_auth_probe(root)
    if not gh_avail:
        return {"ok": True, "gh_available": False, "authenticated": False, "active_user": "", "accounts": [], "repo_url": repo_url, "prs": [], "runs": [], "workflows": [], "releases": [], "secrets": []}
    if not authenticated:
        return {"ok": True, "gh_available": True, "authenticated": False, "active_user": "", "accounts": [], "repo_url": repo_url, "auth_note": auth_text, "prs": [], "runs": [], "workflows": [], "releases": [], "secrets": []}
    queries = {
        "prs": ["pr", "list", "--limit", "15", "--json", "number,title,headRefName,baseRefName,headRefOid,isDraft,url,statusCheckRollup"],
        "runs": ["run", "list", "--limit", "25", "--json", "databaseId,name,workflowName,displayTitle,status,conclusion,headBranch,headSha,createdAt,url"],
        "workflows": ["workflow", "list", "--all", "--json", "id,name,path,state"],
        "releases": ["release", "list", "--limit", "15", "--json", "tagName,name,isDraft,isPrerelease,publishedAt,createdAt"],
        "secrets": ["secret", "list", "--json", "name,updatedAt"],
    }
    slug = _repo_slug_from_url(repo_url)
    if slug:
        queries["api_releases"] = ["api", f"repos/{slug}/releases?per_page=15"]
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {k: pool.submit(_gh_json_list, root, args) for k, args in queries.items()}
        prs = futs["prs"].result()
        runs = futs["runs"].result()
        workflows = futs["workflows"].result()
        releases = futs["releases"].result()
        secrets = futs["secrets"].result()
        api_releases = futs["api_releases"].result() if "api_releases" in futs else []
    local_dispatch = _parse_local_workflow_dispatch(root)
    for wf in workflows:
        if isinstance(wf, dict):
            fname = Path(str(wf.get("path") or "")).name
            meta = local_dispatch.get(fname, {})
            wf["file"] = fname
            wf["has_dispatch"] = bool(meta.get("has_dispatch", False))
            wf["inputs"] = meta.get("inputs") or []
    _enrich_gh_overview_releases(root, releases, api_releases, repo_url)
    if repo_url:
        for sc in secrets:
            if isinstance(sc, dict) and not sc.get("url"):
                sc["url"] = f"{repo_url}/settings/secrets/actions"
    return {
        "ok": True,
        "gh_available": True,
        "authenticated": True,
        "active_user": active_user,
        "accounts": accounts,
        "repo_url": repo_url,
        "prs": prs,
        "runs": runs,
        "workflows": workflows,
        "releases": releases,
        "secrets": secrets,
    }


def _invalidate_hub_gh_cache() -> None:
    try:
        import hub_server
        hub_server.invalidate_gh_auth_user_cache()
    except ImportError:
        return


def gh_auth_switch(target_dir: str | Path, user: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    res = tool_runtime.switch_gh_account(root, user)
    if res.get("ok"):
        _invalidate_hub_gh_cache()
    return res


def gh_pr_create(
    target_dir: str | Path,
    title: str,
    body: str = "",
    base: str = "",
    *,
    head: str = "",
    draft: bool = False,
    fill: bool = False,
) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    ttl = str(title or "").strip()
    if not ttl and not fill:
        return {"ok": False, "error": "PR title is required"}
    cmd = ["pr", "create"]
    if ttl:
        cmd.extend(["--title", ttl])
    clean_body = str(body or "").strip()
    if clean_body:
        cmd.extend(["--body", clean_body])
    elif fill:
        cmd.append("--fill")
    else:
        cmd.extend(["--body", ""])
    h = str(head or "").strip()
    if h:
        if not _is_valid_branch_name(h):
            return {"ok": False, "error": f"Invalid head branch: {head}"}
        cmd.extend(["--head", h])
    b = str(base or "").strip()
    if b:
        if not _is_valid_branch_name(b):
            return {"ok": False, "error": f"Invalid base branch: {base}"}
        cmd.extend(["--base", b])
    if draft:
        cmd.append("--draft")
    rc, out, stderr = _run_gh(root, cmd, timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh pr create failed").strip()}
    return {"ok": True, "url": out.strip(), "output": (out or stderr).strip()}


def gh_pr_close(target_dir: str | Path, number: str | int) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    num = str(number or "").strip()
    if not num.isdigit():
        return {"ok": False, "error": "Invalid PR number"}
    rc, out, stderr = _run_gh(root, ["pr", "close", num], timeout=25)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh pr close failed").strip()}
    return {"ok": True, "number": int(num), "output": (out or stderr).strip()}


def gh_pr_merge(target_dir: str | Path, number: str | int, method: str = "merge", *, delete_branch: bool = False) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    num = str(number or "").strip()
    if not num.isdigit():
        return {"ok": False, "error": "Invalid PR number"}
    flag = {"merge": "--merge", "squash": "--squash", "rebase": "--rebase"}.get(str(method or "merge").lower(), "--merge")
    args = ["pr", "merge", num, flag]
    if delete_branch:
        args.append("--delete-branch")
    rc, out, stderr = _run_gh(root, args, timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh pr merge failed").strip()}
    return {"ok": True, "number": int(num), "delete_branch": bool(delete_branch), "output": (out or stderr).strip()}


def gh_secret_set(target_dir: str | Path, name: str, value: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    sname = str(name or "").strip()
    if not _SECRET_NAME_RE.match(sname):
        return {"ok": False, "error": "Invalid secret name (use UPPER_SNAKE_CASE)"}
    if not str(value or ""):
        return {"ok": False, "error": "Secret value cannot be empty"}
    rc, out, stderr = _run_gh(root, ["secret", "set", sname], timeout=25, stdin_text=str(value))
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh secret set failed").strip()}
    return {"ok": True, "name": sname}


def gh_secret_delete(target_dir: str | Path, name: str) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    sname = str(name or "").strip()
    if not _SECRET_NAME_RE.match(sname):
        return {"ok": False, "error": "Invalid secret name (use UPPER_SNAKE_CASE)"}
    rc, out, stderr = _run_gh(root, ["secret", "delete", sname], timeout=25)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh secret delete failed").strip()}
    return {"ok": True, "name": sname}


def _gh_run_action(target_dir: str | Path, run_id: str, subcmd: str, extra_args: list[str] | None = None) -> dict:
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rid = str(run_id or "").strip()
    if not rid.isdigit():
        return {"ok": False, "error": "Invalid workflow run_id (must be numeric)"}
    args = ["run", subcmd, rid] + list(extra_args or [])
    rc, out, stderr = _run_gh(root, args, timeout=25)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or f"gh run {subcmd} failed").strip()}
    return {"ok": True, "run_id": rid, "output": (out or stderr).strip()}


def gh_rerun_failed_run(target_dir: str | Path, run_id: str, *, failed_only: bool = True) -> dict:
    """Re-run failed (or all) jobs of a GitHub Actions workflow run via local gh CLI."""
    res = _gh_run_action(target_dir, run_id, "rerun", ["--failed"] if failed_only else None)
    if res.get("ok"):
        res["failed_only"] = bool(failed_only)
    return res


def gh_run_cancel(target_dir: str | Path, run_id: str) -> dict:
    """Cancel an in-progress or queued GitHub Actions workflow run via local gh CLI."""
    return _gh_run_action(target_dir, run_id, "cancel")


def gh_run_delete(target_dir: str | Path, run_id: str) -> dict:
    """Delete a GitHub Actions workflow run record via local gh CLI."""
    return _gh_run_action(target_dir, run_id, "delete")


def gh_workflow_run(
    target_dir: str | Path,
    workflow: str,
    ref: str = "",
    inputs: dict | None = None,
) -> dict:
    """Trigger a workflow_dispatch GitHub Actions workflow via local gh CLI."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    wf, werr = _validate_workflow_ref(workflow)
    if wf is None:
        return {"ok": False, "error": werr}
    cmd = ["workflow", "run", wf]
    branch = str(ref or "").strip()
    if branch:
        if not _is_valid_branch_name(branch):
            return {"ok": False, "error": f"Invalid branch ref: {ref}"}
        cmd.extend(["--ref", branch])
    if isinstance(inputs, dict):
        for k, v in inputs.items():
            key = str(k or "").strip()
            if not _WF_INPUT_KEY_RE.match(key):
                return {"ok": False, "error": f"Invalid workflow input key: {k}"}
            val = ("true" if v else "false") if isinstance(v, bool) else str(v if v is not None else "")
            cmd.extend(["-f", f"{key}={val}"])
    rc, out, stderr = _run_gh(root, cmd, timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh workflow run failed").strip()}
    return {"ok": True, "workflow": wf, "ref": branch, "output": (out or stderr).strip()}


def gh_workflow_toggle(target_dir: str | Path, workflow: str, *, enable: bool) -> dict:
    """Enable or disable a GitHub Actions workflow via local gh CLI."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    wf, werr = _validate_workflow_ref(workflow)
    if wf is None:
        return {"ok": False, "error": werr}
    action = "enable" if enable else "disable"
    rc, out, stderr = _run_gh(root, ["workflow", action, wf], timeout=25)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or f"gh workflow {action} failed").strip()}
    return {"ok": True, "workflow": wf, "enabled": bool(enable), "output": (out or stderr).strip()}


def _resolve_release_root_and_tag(target_dir: str | Path, tag: str) -> tuple[Path | None, str, str | None]:
    """Resolve git root and validate release tag against _RELEASE_TAG_RE."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return None, "", err
    clean_tag = str(tag or "").strip()
    if not clean_tag or not _RELEASE_TAG_RE.match(clean_tag):
        return None, "", f"Invalid release tag: {tag}"
    return root, clean_tag, None


def gh_create_draft_release(
    target_dir: str | Path,
    tag: str,
    title: str = "",
    notes: str = "",
    *,
    files: list[str] | None = None,
    prerelease: bool = False,
) -> dict:
    """Create a GitHub Draft Release via local gh CLI, optionally uploading asset files."""
    root, clean_tag, err = _resolve_release_root_and_tag(target_dir, tag)
    if root is None:
        return {"ok": False, "error": err}
    cmd = ["release", "create", clean_tag]
    attached: list[str] = []
    for raw_f in (files or []):
        fp = Path(str(raw_f)).expanduser().resolve()
        if fp.is_file():
            cmd.append(str(fp))
            attached.append(str(fp))
    cmd.extend(["--draft", "--title", str(title or clean_tag).strip()])
    if prerelease:
        cmd.append("--prerelease")
    if str(notes or "").strip():
        cmd.extend(["--notes", str(notes)])
    else:
        cmd.append("--generate-notes")
    rc, out, stderr = _run_gh(root, cmd, timeout=45)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh release create failed").strip()}
    return {"ok": True, "tag": clean_tag, "url": out.strip(), "files": attached}


def gh_publish_release(target_dir: str | Path, tag: str) -> dict:
    root, clean_tag, err = _resolve_release_root_and_tag(target_dir, tag)
    if root is None:
        return {"ok": False, "error": err}
    rc, out, stderr = _run_gh(root, ["release", "edit", clean_tag, "--draft=false"], timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh release edit failed").strip()}
    return {"ok": True, "tag": clean_tag, "url": out.strip(), "output": (out or stderr).strip()}


_LOG_RELEASE_USES_RE = re.compile(r"(?m)^\s*uses:\s*[^\n#]*reusable-log-release\.yml\b")
_UPDATE_DRAFT_FALSE_RE = re.compile(r"(?im)^\s*update_draft\s*:\s*['\"]?false['\"]?\s*(?:#.*)?$")


def _detect_log_release_draft_sync(root: Path) -> bool:
    """Return True when a caller workflow uses reusable-log-release.yml with update_draft enabled (default true)."""
    wf_dir = root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return False
    for yml in sorted(wf_dir.glob("*.y*ml")):
        if yml.name.lower() == "reusable-log-release.yml":
            continue
        try:
            txt = yml.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not _LOG_RELEASE_USES_RE.search(txt):
            continue
        if not _UPDATE_DRAFT_FALSE_RE.search(txt):
            return True
    return False


def gh_edit_release_notes(target_dir: str | Path, tag: str, notes: str) -> dict:
    """Update GitHub Release Notes body via local gh CLI (--notes-file - over stdin)."""
    root, clean_tag, err = _resolve_release_root_and_tag(target_dir, tag)
    if root is None:
        return {"ok": False, "error": err}
    body = str(notes or "")
    rc, out, stderr = _run_gh(
        root,
        ["release", "edit", clean_tag, "--notes-file", "-"],
        timeout=30,
        stdin_text=body,
    )
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh release edit failed").strip()}
    return {"ok": True, "tag": clean_tag, "notes": body, "url": out.strip()}


def gh_delete_release(
    target_dir: str | Path,
    tag: str,
    *,
    allow_published: bool = False,
    cleanup_tag: bool = False,
    delete_local_tag: bool = False,
) -> dict:
    """Delete a GitHub Release via local gh CLI, with optional remote & local Git tag cleanup."""
    root, clean_tag, err = _resolve_release_root_and_tag(target_dir, tag)
    if root is None:
        return {"ok": False, "error": err}
    vrc, vout, verr = _run_gh(root, ["release", "view", clean_tag, "--json", "isDraft"], timeout=20)
    if vrc != 0:
        return {"ok": False, "error": (verr or vout or "gh release view failed").strip()}
    try:
        info = json.loads(vout or "{}")
    except Exception:
        info = {}
    is_draft = bool(info.get("isDraft"))
    if not allow_published and not is_draft:
        return {"ok": False, "error": f"Release {clean_tag} is already published; only draft releases can be deleted here."}
    cmd = ["release", "delete", clean_tag, "--yes"]
    if cleanup_tag:
        cmd.append("--cleanup-tag")
    rc, out, stderr = _run_gh(root, cmd, timeout=30)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh release delete failed").strip()}
    local_tag_deleted = False
    local_tag_error = ""
    if delete_local_tag:
        chk_rc, _, _ = _run_git(root, ["rev-parse", "--verify", "--quiet", f"refs/tags/{clean_tag}"], timeout=10)
        if chk_rc == 0:
            drc, dout, derr = _run_git(root, ["tag", "-d", clean_tag], timeout=15)
            if drc == 0:
                local_tag_deleted = True
            else:
                local_tag_error = (derr or dout or "git tag -d failed").strip()
    return {
        "ok": True,
        "tag": clean_tag,
        "was_draft": is_draft,
        "cleanup_tag": bool(cleanup_tag),
        "local_tag_deleted": local_tag_deleted,
        "local_tag_error": local_tag_error,
        "output": (out or stderr).strip(),
    }


def gh_delete_draft_release(target_dir: str | Path, tag: str, *, cleanup_tag: bool = False) -> dict:
    """Delete a GitHub Draft Release via local gh CLI (refuses to delete published releases)."""
    return gh_delete_release(target_dir, tag, allow_published=False, cleanup_tag=cleanup_tag, delete_local_tag=False)


_GH_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)?$")


def _validate_remote_url(remote_url: str, *, allow_file: bool = False) -> tuple[str, str]:
    """Validate and normalize a Git remote URL."""
    clean = str(remote_url or "").strip()
    prefixes = ("https://", "http://", "git@", "ssh://", "file://") if allow_file else ("https://", "http://", "git@", "ssh://")
    if not clean or any(ch.isspace() for ch in clean) or not clean.startswith(prefixes):
        allowed = ", ".join(prefixes)
        return "", f"Invalid remote URL (must start with {allowed})"
    return clean, ""


def git_init_repo(
    target_dir: str | Path,
    *,
    default_branch: str = "main",
    remote_url: str = "",
    initial_commit: bool = False,
    commit_message: str = "Initial commit",
    create_dir: bool = False,
) -> dict:
    """Initialize a new Git repository in an existing or newly created folder."""
    raw = str(target_dir or "").strip()
    root = Path(raw).expanduser().resolve() if raw else REPO_ROOT
    created_dir = False
    if not root.exists():
        if not create_dir:
            return {"ok": False, "error": f"Folder not found: {root}"}
        try:
            root.mkdir(parents=True, exist_ok=True)
            created_dir = True
        except OSError as exc:
            return {"ok": False, "error": f"Failed to create folder {root}: {exc}"}
    elif not root.is_dir():
        return {"ok": False, "error": f"Target path is not a directory: {root}"}
    if (root / ".git").exists():
        return {"ok": False, "error": f"Already a Git repository: {root}"}
    branch = str(default_branch or "main").strip()
    if not _is_valid_branch_name(branch):
        return {"ok": False, "error": f"Invalid initial branch name: {branch}"}
    clean_remote = str(remote_url or "").strip()
    if clean_remote:
        clean_remote, rem_err = _validate_remote_url(clean_remote, allow_file=False)
        if rem_err:
            return {"ok": False, "error": rem_err}
    rc, out, stderr = _run_git(root, ["init", "-b", branch])
    if rc != 0:
        rc2, out2, stderr2 = _run_git(root, ["init"])
        if rc2 != 0:
            return {"ok": False, "error": (stderr2 or out2 or stderr or "git init failed").strip()}
        _run_git(root, ["symbolic-ref", "HEAD", f"refs/heads/{branch}"])
        out = out2 or out
    logs = [(out or stderr).strip()]
    if clean_remote:
        rc_r, out_r, err_r = _run_git(root, ["remote", "add", "origin", clean_remote])
        if rc_r != 0:
            return {"ok": False, "error": (err_r or out_r or "git remote add origin failed").strip()}
        logs.append(f"origin -> {clean_remote}")
    committed = False
    if initial_commit:
        msg = str(commit_message or "Initial commit").strip() or "Initial commit"
        _run_git(root, ["add", "-A"])
        _, st_out, _ = _run_git(root, ["status", "--porcelain"])
        c_args = ["commit", "-m", msg] if st_out.strip() else ["commit", "--allow-empty", "-m", msg]
        rc_c, out_c, err_c = _run_git(root, c_args)
        if rc_c != 0:
            return {
                "ok": True,
                "target_dir": str(root),
                "branch": branch,
                "remote_url": clean_remote,
                "initial_commit": False,
                "warning": (err_c or out_c or "Initial commit skipped (check git user.name/user.email)").strip(),
                "output": " | ".join(x for x in logs if x),
            }
        committed = True
        logs.append(f"Initial commit: {msg}")
    return {
        "ok": True,
        "target_dir": str(root),
        "created_dir": created_dir,
        "branch": branch,
        "remote_url": clean_remote,
        "initial_commit": committed,
        "output": " | ".join(x for x in logs if x),
    }


def git_clone_repo(
    remote_url: str,
    dest_dir: str | Path,
    *,
    branch: str = "",
    shallow: bool = False,
) -> dict:
    """Clone a remote Git repository into a new or empty local folder."""
    clean_remote, rem_err = _validate_remote_url(remote_url, allow_file=True)
    if rem_err:
        return {"ok": False, "error": rem_err}
    raw_dest = str(dest_dir or "").strip()
    if not raw_dest:
        return {"ok": False, "error": "Destination folder path is required."}
    dest = Path(raw_dest).expanduser().resolve()
    if dest.exists():
        if not dest.is_dir():
            return {"ok": False, "error": f"Destination path is a file: {dest}"}
        try:
            if any(dest.iterdir()):
                return {"ok": False, "error": f"Destination folder is not empty: {dest}"}
        except OSError as exc:
            return {"ok": False, "error": f"Cannot inspect destination folder: {exc}"}
    else:
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return {"ok": False, "error": f"Failed to create parent folder {dest.parent}: {exc}"}

    clean_branch = str(branch or "").strip()
    if clean_branch and (
        not _is_valid_branch_name(clean_branch)
    ):
        return {"ok": False, "error": f"Invalid branch name: {clean_branch}"}

    args = ["clone"]
    if shallow:
        args.extend(["--depth", "1"])
    if clean_branch:
        args.extend(["-b", clean_branch])
    args.extend(["--", clean_remote, str(dest)])

    rc, out, stderr = _run_git(dest.parent, args, timeout=180)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git clone failed").strip()}
    return {
        "ok": True,
        "target_dir": str(dest),
        "remote_url": clean_remote,
        "branch": clean_branch,
        "shallow": bool(shallow),
        "output": (out or stderr or f"Cloned into {dest}").strip(),
    }


def gh_repo_create(
    target_dir: str | Path,
    *,
    name: str = "",
    visibility: str = "private",
    description: str = "",
    remote: str = "origin",
    push: bool = True,
) -> dict:
    """Create a GitHub repository via gh CLI, bind remote, and optionally push."""
    root, err = _resolve_git_root(target_dir)
    if err or root is None:
        return {"ok": False, "error": err or "Not a Git repository"}

    repo_name = str(name or "").strip() or root.name
    if (
        not _GH_REPO_NAME_RE.match(repo_name)
        or ".." in repo_name
        or repo_name.startswith("-")
    ):
        return {"ok": False, "error": f"Invalid GitHub repository name: {repo_name}"}

    vis = str(visibility or "private").strip().lower()
    if vis not in ("private", "public", "internal"):
        return {"ok": False, "error": f"Invalid visibility: {vis} (use private, public, or internal)"}

    remote_name = str(remote or "origin").strip() or "origin"
    if not _REMOTE_NAME_RE.match(remote_name) or remote_name.startswith("-"):
        return {"ok": False, "error": f"Invalid remote name: {remote_name}"}

    rc_rem, out_rem, _ = _run_git(root, ["remote", "get-url", remote_name])
    if rc_rem == 0 and out_rem.strip():
        return {
            "ok": False,
            "error": f"Remote '{remote_name}' already exists ({out_rem.strip()}). Push directly or remove/rename it first.",
        }

    do_push = bool(push)
    warning = ""
    if do_push:
        rc_head, _, _ = _run_git(root, ["rev-parse", "--verify", "HEAD"])
        if rc_head != 0:
            do_push = False
            warning = "GitHub repository created and remote bound, but initial push was skipped because there are no commits yet."

    cmd = ["repo", "create", repo_name, f"--{vis}", "--source", str(root), "--remote", remote_name]
    desc = str(description or "").strip()[:350]
    if desc:
        cmd.extend(["--description", desc])
    if do_push:
        cmd.append("--push")

    rc, out, stderr = _run_gh(root, cmd, timeout=60)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh repo create failed").strip()}

    _, url_out, _ = _run_git(root, ["remote", "get-url", remote_name])
    remote_url = url_out.strip()
    if not remote_url:
        for line in (out or "").splitlines():
            if line.strip().startswith(("https://", "http://", "git@")):
                remote_url = line.strip()
                break
    return {
        "ok": True,
        "target_dir": str(root),
        "name": repo_name,
        "visibility": vis,
        "remote": remote_name,
        "remote_url": remote_url,
        "pushed": do_push,
        "warning": warning,
        "output": (out or stderr).strip(),
    }


def git_term_log(since_seq: int = 0) -> dict:
    with _CMD_LOCK:
        items = [e for e in _CMD_LOG if e["seq"] > int(since_seq or 0)]
        last_seq = _CMD_SEQ
    return {"ok": True, "entries": items, "last_seq": last_seq}


def git_term_clear() -> dict:
    with _CMD_LOCK:
        _CMD_LOG.clear()
        last_seq = _CMD_SEQ
    return {"ok": True, "last_seq": last_seq}


_GIT_BLOCKED_EXEC_FLAGS = (
    "--config-env",
    "--exec-path",
    "--upload-pack",
    "--receive-pack",
)
_WINGET_ALLOWED_BOOL_FLAGS = {
    "-e",
    "--exact",
    "--accept-source-agreements",
    "--accept-package-agreements",
    "--silent",
    "--interactive",
    "--force",
}


def _validate_git_term_args(exe: str, args: list[str]) -> str | None:
    """Validate arguments for Git Workbench terminal commands to prevent config/exec-flag bypasses."""
    if exe == "git":
        skip_next = False
        for tok in args:
            if tok == "--":
                break
            if skip_next:
                skip_next = False
                continue
            if tok in ("-m", "--message", "-F", "--file"):
                skip_next = True
                continue
            low = tok.lower()
            if tok == "-c" or (tok.startswith("-c") and "=" in tok):
                return "git -c inline config override is blocked in Git Workbench terminal."
            if any(low == flg or low.startswith(flg + "=") for flg in _GIT_BLOCKED_EXEC_FLAGS):
                return f"git flag '{tok.split('=', 1)[0]}' is blocked in Git Workbench terminal."
        return None
    if exe == "winget":
        if not args or args[0].lower() != "install":
            return "winget is restricted to installing GitHub.cli (e.g. winget install --id GitHub.cli -e)."
        i = 1
        target_id = ""
        while i < len(args):
            tok = args[i]
            low = tok.lower()
            if low in _WINGET_ALLOWED_BOOL_FLAGS:
                i += 1
            elif low in ("--id", "--source", "-s"):
                if i + 1 >= len(args):
                    return "winget flag is missing its value."
                val = args[i + 1]
                if low == "--id":
                    if target_id or val.lower() != "github.cli":
                        return "winget is restricted to installing GitHub.cli (e.g. winget install --id GitHub.cli -e)."
                    target_id = val
                elif val.lower() != "winget":
                    return "winget --source is restricted to 'winget'."
                i += 2
            elif low.startswith("--id="):
                val = tok.split("=", 1)[1]
                if target_id or val.lower() != "github.cli":
                    return "winget is restricted to installing GitHub.cli (e.g. winget install --id GitHub.cli -e)."
                target_id = val
                i += 1
            elif low.startswith("--source="):
                if tok.split("=", 1)[1].lower() != "winget":
                    return "winget --source is restricted to 'winget'."
                i += 1
            elif not tok.startswith("-") and low == "github.cli" and not target_id:
                target_id = tok
                i += 1
            else:
                return "winget is restricted to installing GitHub.cli (e.g. winget install --id GitHub.cli -e)."
        if target_id.lower() != "github.cli":
            return "winget is restricted to installing GitHub.cli (e.g. winget install --id GitHub.cli -e)."
    return None


def git_term_exec(target_dir: str | Path, command: str) -> dict:
    raw_dir = str(target_dir or "").strip()
    root = Path(raw_dir).expanduser().resolve() if raw_dir else REPO_ROOT
    if not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    raw_cmd = str(command or "").strip()
    if not raw_cmd:
        return {"ok": False, "error": "Command cannot be empty"}
    try:
        tokens = shlex.split(raw_cmd, posix=(os.name != "nt"))
    except ValueError as exc:
        return {"ok": False, "error": f"Command parse error: {exc}"}
    if not tokens:
        return {"ok": False, "error": "Command cannot be empty"}
    exe = tokens[0].lower()
    if exe.endswith(".exe"):
        exe = exe[:-4]
    args = tokens[1:]
    if exe not in ("git", "gh", "winget"):
        return {"ok": False, "error": "Only git, gh, and winget (GitHub.cli install) commands are allowed in Git Workbench terminal."}
    arg_err = _validate_git_term_args(exe, args)
    if arg_err:
        return {"ok": False, "error": arg_err}
    if not shutil.which(exe):
        entry = _record_cmd(root, exe, args, 127, "", f"{exe} is not installed or not on PATH.", source="term")
        return {"ok": True, "rc": 127, "entry": entry}
    try:
        proc = subprocess.run(
            [exe, *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90 if exe == "winget" else 30,
            check=False,
        )
        entry = _record_cmd(root, exe, args, proc.returncode, proc.stdout or "", proc.stderr or "", source="term")
        return {"ok": True, "rc": proc.returncode, "entry": entry}
    except (OSError, subprocess.SubprocessError) as exc:
        entry = _record_cmd(root, exe, args, 1, "", str(exc), source="term")
        return {"ok": True, "rc": 1, "entry": entry}


_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")


def _resolve_local_commit(root: Path, ref_or_sha: str) -> dict | None:
    """Resolve a local commit ref or SHA to basic metadata, or None if unavailable locally."""
    ref = str(ref_or_sha or "").strip()
    if not ref or ref.startswith("-") or any(ch.isspace() for ch in ref):
        return None
    rc, out, _ = _run_git(
        root,
        ["show", "--no-patch", "--date=short", "--format=%H%x1f%h%x1f%s%x1f%ad", f"{ref}^{{commit}}"],
        timeout=5,
    )
    if rc != 0 or not (out or "").strip():
        return None
    fields = out.strip().split("\x1f")
    if len(fields) < 4:
        return None
    full_sha = fields[0].strip()
    if not full_sha:
        return None
    return {
        "sha": full_sha,
        "short": fields[1].strip() or full_sha[:7],
        "subject": fields[2].strip(),
        "date": fields[3].strip(),
        "local_exists": True,
    }


def _repo_slug_from_url(repo_url: str) -> str:
    m = re.match(r"^https?://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", str(repo_url or "").strip())
    return m.group(1) if m else ""


def _build_commit_target(root: Path, sha: str, *, ref: str = "", is_branch: bool = False, repo_base: str = "") -> dict | None:
    clean_sha = str(sha or "").strip()
    clean_ref = str(ref or clean_sha).strip()
    if not clean_sha and not clean_ref:
        return None
    local = _resolve_local_commit(root, clean_sha or clean_ref)
    if local:
        resolved_sha = local["sha"]
        return {
            "ref": clean_ref or resolved_sha,
            "sha": resolved_sha,
            "short": local["short"],
            "subject": local["subject"],
            "date": local["date"],
            "is_branch": bool(is_branch),
            "local_exists": True,
            "url": f"{repo_base}/commit/{resolved_sha}" if repo_base else "",
        }
    is_hex = bool(_HEX_SHA_RE.match(clean_sha))
    return {
        "ref": clean_ref,
        "sha": clean_sha if is_hex else "",
        "short": clean_sha[:7] if is_hex else "",
        "subject": "",
        "date": "",
        "is_branch": bool(is_branch),
        "local_exists": False,
        "url": f"{repo_base}/commit/{clean_sha}" if (repo_base and is_hex) else "",
    }


def _fetch_gh_release_target_commitish(root: Path, tag: str, *, is_draft: bool, repo_base: str) -> str:
    slug = _repo_slug_from_url(repo_base)
    if not slug or not tag:
        return ""
    if not is_draft:
        rc, out, _ = _run_gh(root, ["api", f"repos/{slug}/releases/tags/{quote(tag, safe='')}", "--jq", ".target_commitish // empty"], timeout=10)
        return (out or "").strip() if rc == 0 else ""
    rc, out, _ = _run_gh(root, ["api", f"repos/{slug}/releases?per_page=30"], timeout=12)
    if rc != 0 or not (out or "").strip():
        return ""
    try:
        items = json.loads(out)
    except ValueError:
        return ""
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and str(item.get("tag_name") or "").strip() == tag:
                return str(item.get("target_commitish") or "").strip()
    return ""


def _resolve_release_target_commit(root: Path, tag: str, *, is_draft: bool, repo_base: str) -> dict | None:
    if not is_draft and tag:
        local_tc = _build_commit_target(root, f"refs/tags/{tag}", ref=tag, is_branch=False, repo_base=repo_base)
        if local_tc and local_tc.get("local_exists"):
            return local_tc
    tc = _fetch_gh_release_target_commitish(root, tag, is_draft=is_draft, repo_base=repo_base)
    if not tc:
        return None
    is_hex = bool(_HEX_SHA_RE.match(tc))
    return _build_commit_target(
        root,
        tc if is_hex else "",
        ref=tc,
        is_branch=not is_hex,
        repo_base=repo_base,
    )


def _gh_secret_detail(root: Path, secret_name: str) -> dict:
    used_in: list[str] = []
    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir():
        pat = re.compile(rf"secrets\.{re.escape(secret_name)}\b")
        for yml in sorted(wf_dir.glob("*.y*ml")):
            txt = yml.read_text(encoding="utf-8", errors="ignore")
            if pat.search(txt):
                used_in.append(f".github/workflows/{yml.name}")
    repo_url = _resolve_github_repo_url(root)
    sec_url = f"{repo_url}/settings/secrets/actions" if repo_url else ""
    return {"ok": True, "kind": "secret", "data": {"name": secret_name, "used_in": used_in, "url": sec_url}}


def _resolve_gh_item_repo_base(root: Path, data: dict) -> str:
    item_url = str(data.get("url") or "").strip()
    for sep in ("/releases/", "/actions/", "/pull/"):
        if sep in item_url:
            base = item_url.split(sep, 1)[0].rstrip("/")
            if base:
                return base
            break
    return _resolve_github_repo_url(root).rstrip("/")


def _enrich_gh_item_data(root: Path, kind: str, ref: str, data: dict) -> None:
    repo_base = _resolve_gh_item_repo_base(root, data)
    if kind == "release":
        tag = str(data.get("tagName") or ref).strip()
        is_draft_rel = bool(data.get("isDraft"))
        if not is_draft_rel:
            data["source_archives"] = (
                [
                    {"name": "Source code (zip)", "format": "zip", "url": f"{repo_base}/archive/refs/tags/{tag}.zip"},
                    {"name": "Source code (tar.gz)", "format": "tar.gz", "url": f"{repo_base}/archive/refs/tags/{tag}.tar.gz"},
                ]
                if (repo_base and tag)
                else []
            )
        data["log_release_updates_draft"] = bool(is_draft_rel and _detect_log_release_draft_sync(root))
        tc_info = _resolve_release_target_commit(root, tag, is_draft=is_draft_rel, repo_base=repo_base)
    elif kind == "run":
        head_sha = str(data.get("headSha") or "").strip()
        tc_info = _build_commit_target(root, head_sha, ref=head_sha, is_branch=False, repo_base=repo_base)
    elif kind == "pr":
        head_oid = str(data.get("headRefOid") or "").strip()
        head_br = str(data.get("headRefName") or "").strip()
        tc_info = _build_commit_target(root, head_oid, ref=head_br or head_oid, is_branch=bool(head_br), repo_base=repo_base)
    else:
        tc_info = None
    if tc_info:
        data["target_commit"] = tc_info


def gh_item_detail(target_dir: str | Path, kind: str, ref: str, *, include_log: bool = False) -> dict:
    """Fetch structured detail for a GitHub PR, Actions run, Release, or Repository Secret."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    k = str(kind or "").strip().lower()
    r = str(ref or "").strip()
    if not r or r.startswith("-"):
        return {"ok": False, "error": "Invalid item reference."}
    if k == "secret":
        return _gh_secret_detail(root, r)
    spec = {
        "run": ["run", "view", r, "--json", "databaseId,displayTitle,workflowName,status,conclusion,headBranch,headSha,event,url,createdAt,updatedAt,jobs"],
        "release": ["release", "view", r, "--json", "tagName,name,body,isDraft,isPrerelease,publishedAt,createdAt,url,assets"],
        "pr": ["pr", "view", r, "--json", "number,title,body,state,isDraft,headRefName,headRefOid,baseRefName,additions,deletions,changedFiles,url,statusCheckRollup,author"],
    }.get(k)
    if not spec:
        return {"ok": False, "error": f"Unsupported kind: {k}"}
    rc, out, err_s = _run_gh(root, spec, timeout=20)
    if rc != 0:
        return {"ok": False, "error": (err_s or out or f"gh {k} view failed").strip()}
    try:
        data = json.loads(out or "{}")
    except ValueError:
        return {"ok": False, "error": "Failed to parse gh JSON output."}
    if isinstance(data, dict):
        _enrich_gh_item_data(root, k, r, data)
    has_failed = k == "run" and str(data.get("conclusion") or "").lower() in ("failure", "timed_out", "cancelled")
    failed_log = ""
    if has_failed and include_log:
        log_res = gh_run_failed_log(root, r)
        failed_log = str(log_res.get("failed_log") or "")
    return {"ok": True, "kind": k, "data": data, "has_failed_log": has_failed, "failed_log": failed_log}


def _strip_ansi_and_truncate(text: str, limit: int, prefix: str = "...(truncated)...\n") -> str:
    clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
    if len(clean) > limit:
        return prefix + clean[-limit:]
    return clean


def gh_run_failed_log(target_dir: str | Path, run_id: str) -> dict:
    """Fetch truncated failed-step log for a GitHub Actions run separately to avoid blocking detail open."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rid = str(run_id or "").strip()
    if not rid or not rid.isdigit():
        return {"ok": False, "error": "Invalid run ID."}
    rc_l, out_l, err_l = _run_gh(root, ["run", "view", rid, "--log-failed"], timeout=25)
    if rc_l != 0:
        err_msg = (err_l or out_l or "").strip()
        return {"ok": False, "error": err_msg or "Failed to load run failed log."}
    raw_log = _strip_ansi_and_truncate((out_l or "").strip(), 8000)
    return {"ok": True, "run_id": rid, "failed_log": raw_log}


_GH_LOG_TS_RE = re.compile(r"^\ufeff?(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.\d+)?Z(?:\s(.*))?$")


def _parse_iso_epoch(ts_str: str) -> float | None:
    s = str(ts_str or "").strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


def _extract_exec_steps(steps_meta: list[dict] | None) -> list[dict]:
    exec_steps: list[dict] = []
    if not isinstance(steps_meta, list):
        return exec_steps
    for idx, st in enumerate(steps_meta):
        if not isinstance(st, dict):
            continue
        conc = str(st.get("conclusion") or "").strip().lower()
        stat = str(st.get("status") or "").strip().lower()
        started = str(st.get("startedAt") or "").strip()
        if conc == "skipped" or (not started and stat not in ("completed", "in_progress")):
            continue
        sname = str(st.get("name") or f"Step {st.get('number') or (idx + 1)}").strip()
        exec_steps.append({
            "name": sname,
            "low": sname.lower(),
            "number": int(st["number"]) if str(st.get("number") or "").isdigit() else (idx + 1),
            "start_s": _parse_iso_epoch(started),
            "end_s": _parse_iso_epoch(str(st.get("completedAt") or "")),
        })
    exec_steps.sort(key=lambda x: x["number"])
    return exec_steps


def _advance_step_idx(cur_idx: int, exec_steps: list[dict], ts: float | None, body: str) -> int:
    if body.startswith("Cleaning up orphan processes"):
        return next((k for k in range(cur_idx, len(exec_steps)) if exec_steps[k]["low"] == "complete job"), len(exec_steps) - 1)
    if cur_idx + 1 >= len(exec_steps):
        return cur_idx
    if body.startswith("Post job cleanup."):
        post_idx = next(
            (k for k in range(cur_idx + 1, len(exec_steps))
             if exec_steps[k]["low"].startswith("post ")
             and (ts is None or exec_steps[k]["start_s"] is None or ts >= exec_steps[k]["start_s"] - 2.0)),
            None,
        )
        if post_idx is not None:
            return post_idx
        if ts is not None:
            nxt = next((k for k in range(cur_idx + 1, len(exec_steps)) if exec_steps[k]["start_s"] is None or ts >= exec_steps[k]["start_s"] - 2.0), None)
            return nxt if nxt is not None else cur_idx
        return cur_idx
    if body.startswith("##[group]Run "):
        nxt_k = cur_idx + 1
        nxt_start = exec_steps[nxt_k]["start_s"]
        if ts is None or nxt_start is None or ts >= nxt_start - 1.0:
            cand = nxt_k
            while cand + 1 < len(exec_steps):
                c_end = exec_steps[cand]["end_s"]
                n_start = exec_steps[cand + 1]["start_s"]
                if ts is not None and c_end is not None and ts > c_end + 1.0 and (n_start is None or ts >= n_start - 1.0):
                    cand += 1
                else:
                    break
            return cand
        return cur_idx
    if ts is not None:
        cur_end = exec_steps[cur_idx]["end_s"]
        if cur_end is not None and ts > cur_end + 1.0:
            for k in range(cur_idx + 1, len(exec_steps)):
                k_start, k_end = exec_steps[k]["start_s"], exec_steps[k]["end_s"]
                if k_end is None or ts <= k_end + 1.0:
                    return k
                if k_start is not None and ts >= k_start - 1.0:
                    cur_idx = k
    return cur_idx


def _split_gh_job_log_by_steps(clean_log: str, steps_meta: list[dict] | None = None) -> tuple[dict[str, str], list[str]]:
    """Split a GitHub Actions job log into per-step logs.

    Handles both 3-column tab-delimited `gh run view --log` output and single-job /
    reusable-workflow logs where `gh` emits `UNKNOWN STEP` or raw timestamped lines.
    """
    steps_buckets: dict[str, list[str]] = {}
    step_order: list[str] = []
    raw_contents: list[str] = []

    def _push(name: str, text: str) -> None:
        if name not in steps_buckets:
            steps_buckets[name] = []
            step_order.append(name)
        steps_buckets[name].append(text)

    for line in clean_log.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3 and not _GH_LOG_TS_RE.match(parts[0]):
            sname, content = (parts[1].strip() or "UNKNOWN STEP"), parts[2]
        else:
            sname, content = (step_order[-1] if step_order else "General"), line
        raw_contents.append(content.lstrip("\ufeff"))
        _push(sname, content)

    real_names = [s for s in step_order if s not in ("UNKNOWN STEP", "General", "")]
    if not real_names and raw_contents:
        steps_buckets, step_order = {}, []
        exec_steps = _extract_exec_steps(steps_meta)
        if exec_steps:
            cur_idx, last_ts = 0, None
            for line in raw_contents:
                m = _GH_LOG_TS_RE.match(line)
                if m:
                    ts = _parse_iso_epoch(m.group(1) + "Z")
                    body = m.group(2) if m.group(2) is not None else ""
                    if ts is not None:
                        last_ts = ts
                else:
                    ts, body = last_ts, line
                cur_idx = _advance_step_idx(cur_idx, exec_steps, ts, body)
                _push(exec_steps[cur_idx]["name"], line)
        else:
            cur_name = "Set up job"
            for line in raw_contents:
                m = _GH_LOG_TS_RE.match(line)
                body = (m.group(2) if m.group(2) is not None else "") if m else line
                if body.startswith("Cleaning up orphan processes"):
                    cur_name = "Complete job"
                elif body.startswith("Post job cleanup."):
                    cur_name = "Post job cleanup"
                elif body.startswith("##[group]Run "):
                    cur_name = body[len("##[group]"):].strip() or cur_name
                _push(cur_name, line)

    steps_logs: dict[str, str] = {}
    for sname, slines in steps_buckets.items():
        stxt = "\n".join(slines)
        if len(stxt) > 16000:
            stxt = "... (truncated; showing last 16000 chars) ...\n" + stxt[-16000:]
        steps_logs[sname] = stxt
    return steps_logs, step_order


def gh_run_job_log(target_dir: str | Path, job_id: str, steps: list[dict] | None = None) -> dict:
    """Fetch execution log for a specific GitHub Actions job, grouped by step name."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    jid = str(job_id or "").strip()
    if not jid or not jid.isdigit():
        return {"ok": False, "error": "Invalid job ID."}

    # Prefer the per-job REST API first so completed jobs return logs immediately
    # even while sibling jobs in the same workflow run are still queued or in progress.
    slug = _repo_slug_from_url(_resolve_github_repo_url(root)) or "{owner}/{repo}"
    api_path = f"repos/{slug}/actions/jobs/{jid}/logs"
    rc_l, out_l, err_l = _run_gh(root, ["api", "--allow-escape-sequences", api_path], timeout=25)
    if rc_l != 0 and "unknown flag" in (err_l or "").lower():
        rc_l, out_l, err_l = _run_gh(root, ["api", api_path], timeout=25)
    raw_log = (out_l or "").strip() if rc_l == 0 else ""

    if not raw_log:
        rc_fb, out_fb, err_fb = _run_gh(root, ["run", "view", "--job", jid, "--log"], timeout=25)
        if rc_fb == 0 and (out_fb or "").strip():
            raw_log = (out_fb or "").strip()
        else:
            err_msg = (err_fb or err_l or out_fb or out_l or "").strip()
            return {"ok": False, "error": err_msg or "Failed to load job log."}
    clean_log = _strip_ansi_and_truncate(raw_log, len(raw_log) + 1)
    steps_logs, step_order = _split_gh_job_log_by_steps(clean_log, steps)
    full_log = _strip_ansi_and_truncate(clean_log, 30000, "... (truncated; showing last 30000 chars) ...\n")
    return {
        "ok": True,
        "job_id": jid,
        "log": full_log,
        "steps_logs": steps_logs,
        "step_order": step_order,
    }


_RULE_MODE_FILES = {
    "gitignore": ".gitignore",
    "gitattributes": ".gitattributes",
    "bundle": ".release_bundle.json",
}


def _parse_rule_draft(mode: str, eff_text: str) -> tuple[list[str], list[str], list[str], str]:
    """Parse draft rule text into (managed_entries, manual_entries, include_paths, parse_error)."""
    if mode == "gitattributes":
        parsed = release_bundle.parse_gitattributes_export_ignore(eff_text)
        managed = list(parsed.get("managed_entries") or [])
        mset = set(managed)
        return managed, [x for x in (parsed.get("manual_entries") or []) if x not in mset], [], ""
    if mode == "bundle":
        if not eff_text.strip():
            return [], [], [], ""
        try:
            obj = json.loads(eff_text)
            if not isinstance(obj, dict):
                return [], [], [], "JSON root must be an object."
        except ValueError as exc:
            return [], [], [], f"Invalid JSON: {exc}"
        excl = release_bundle.normalize_pattern_list(obj.get("exclude_globs") or [])
        incl = release_bundle.normalize_pattern_list(obj.get("include_paths") or [])
        return excl, [], incl, ""
    parsed = release_bundle.parse_gitignore_entries(eff_text)
    managed = list(parsed.get("managed_entries") or [])
    mset = set(managed)
    return managed, [x for x in (parsed.get("manual_entries") or []) if x not in mset], [], ""


def git_repo_rule_tree(
    target_dir: str | Path,
    mode: str = "gitignore",
    *,
    draft_text: str | None = None,
    max_nodes: int = 3000,
) -> dict:
    """Preview .gitignore, .gitattributes, or .release_bundle.json rule hits (supports unsaved draft preview)."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    raw_mode = str(mode or "").strip().lower()
    eff_mode = raw_mode if raw_mode in _RULE_MODE_FILES else "gitignore"
    fname = _RULE_MODE_FILES[eff_mode]
    fpath = root / fname
    exists = fpath.is_file()
    saved_text = fpath.read_text(encoding="utf-8", errors="ignore") if exists else ""
    eff_text = saved_text if draft_text is None else str(draft_text)
    managed, manual, incl, parse_err = _parse_rule_draft(eff_mode, eff_text)
    res = release_bundle.preview_repo_rule_tree(
        root,
        mode=eff_mode,
        managed_rules=managed,
        manual_rules=manual,
        include_paths=incl,
        max_nodes=max_nodes,
    )
    diff_text = ""
    if eff_text != saved_text:
        diff_text = diff_utils.build_unified_diff(saved_text, eff_text, fname)["diff_text"]
    res.update({"file_name": fname, "exists": exists, "saved_text": saved_text, "parse_error": parse_err, "diff_text": diff_text})
    return res


def git_rule_file_save(target_dir: str | Path, mode: str, content: str) -> dict:
    """Atomically save .gitignore, .gitattributes, or .release_bundle.json."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    eff_mode = str(mode or "").strip().lower()
    if eff_mode not in _RULE_MODE_FILES:
        return {"ok": False, "error": f"Unsupported rule mode: {mode}"}
    fname = _RULE_MODE_FILES[eff_mode]
    text = str(content if content is not None else "")
    if eff_mode == "bundle" and text.strip():
        try:
            obj = json.loads(text)
            if not isinstance(obj, dict):
                return {"ok": False, "error": "JSON root must be an object."}
        except ValueError as exc:
            return {"ok": False, "error": f"Invalid JSON: {exc}"}
    tool_runtime.atomic_write_text(root / fname, text)
    return {"ok": True, "mode": eff_mode, "file_name": fname}


def git_check_ignore(target_dir: str | Path, rel_path: str) -> dict:
    """Run git check-ignore -v on a relative path to show exact matching rule & source file."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel = str(rel_path or "").strip().replace("\\", "/").lstrip("/")
    if not rel or rel.startswith("-") or ".." in rel.split("/"):
        return {"ok": False, "error": "Invalid path."}
    rc, out, _ = tool_runtime.run_git(root, ["check-ignore", "-v", "--", rel], timeout=5)
    line = (out or "").strip().splitlines()[0] if (out or "").strip() else ""
    if rc != 0 or not line:
        return {"ok": True, "path": rel, "ignored": False, "source": "", "line": "", "pattern": ""}
    left, _, _ = line.partition("\t")
    parts = left.rsplit(":", 2)
    src_file = parts[0] if len(parts) == 3 else ""
    src_line = parts[1] if len(parts) == 3 else ""
    pat = parts[2] if len(parts) == 3 else left
    return {"ok": True, "path": rel, "ignored": True, "source": src_file, "line": src_line, "pattern": pat}


def gh_wiki_status(target_dir: str | Path) -> dict:
    """Check GitHub Wiki feature status and whether the .wiki.git repo is initialized."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    repo_url = _resolve_github_repo_url(root)
    gh_avail, authenticated, _, _, _ = _gh_auth_probe(root)
    if not gh_avail or not authenticated:
        return {
            "ok": True,
            "gh_available": gh_avail,
            "authenticated": False,
            "repo": "",
            "repo_url": repo_url,
            "wiki_url": f"{repo_url}/wiki" if repo_url else "",
            "wiki_new_url": f"{repo_url}/wiki/_new" if repo_url else "",
            "has_wiki": False,
            "wiki_initialized": False,
            "default_branch": "main",
        }
    rc_v, out_v, err_v = _run_gh(
        root,
        ["repo", "view", "--json", "nameWithOwner,hasWikiEnabled,url,defaultBranchRef"],
        timeout=20,
    )
    if rc_v != 0:
        return {
            "ok": False,
            "gh_available": True,
            "authenticated": True,
            "error": tool_runtime.mask_url_credentials((err_v or out_v or "Failed to query GitHub repository info").strip())[0],
        }
    try:
        info = json.loads(out_v or "{}")
    except Exception:
        info = {}
    repo_slug = str(info.get("nameWithOwner") or "").strip()
    view_url = str(info.get("url") or repo_url or "").rstrip("/")
    has_wiki = bool(info.get("hasWikiEnabled"))
    def_branch = str((info.get("defaultBranchRef") or {}).get("name") or "main").strip() or "main"
    wiki_initialized = False
    wiki_check_note = ""
    if has_wiki and repo_slug:
        wiki_git_url = f"https://github.com/{repo_slug}.wiki.git"
        try:
            env = os.environ.copy()
            env["GIT_TERMINAL_PROMPT"] = "0"
            proc = subprocess.run(
                ["git", "ls-remote", "--heads", wiki_git_url],
                cwd=str(root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=12,
                env=env,
            )
            if proc.returncode == 0:
                wiki_initialized = bool((proc.stdout or "").strip())
            else:
                wiki_check_note = tool_runtime.mask_url_credentials((proc.stderr or "").strip())[0][:200]
        except Exception as exc:
            wiki_check_note = str(exc)[:200]
    return {
        "ok": True,
        "gh_available": True,
        "authenticated": True,
        "repo": repo_slug,
        "repo_url": view_url,
        "wiki_url": f"{view_url}/wiki" if view_url else "",
        "wiki_new_url": f"{view_url}/wiki/_new" if view_url else "",
        "has_wiki": has_wiki,
        "wiki_initialized": wiki_initialized,
        "wiki_check_note": wiki_check_note,
        "default_branch": def_branch,
    }


def gh_wiki_enable(target_dir: str | Path) -> dict:
    """Enable GitHub Wiki feature on the current repository via gh CLI."""
    root, err = _resolve_git_root(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    if not tool_runtime.find_gh_bin():
        return {"ok": False, "error": "GitHub CLI (gh) is not installed."}
    rc, out, stderr = _run_gh(root, ["repo", "edit", "--enable-wiki"], timeout=25)
    if rc != 0:
        return {"ok": False, "error": tool_runtime.mask_url_credentials((stderr or out or "Failed to enable GitHub Wiki").strip())[0]}
    status = gh_wiki_status(root)
    status["enabled_now"] = True
    return status


def gh_wiki_preview(
    target_dir: str | Path,
    *,
    docs_dir: str = "docs",
    sync_readme: bool = True,
    generate_sidebar: bool = True,
    exclude_patterns: str = "",
    rewrite_images: bool = True,
    repo: str = "",
    branch: str = "main",
) -> dict:
    """Dry-run local Markdown-to-GitHub-Wiki build and return page summaries + sidebar preview."""
    root, _ = _resolve_git_root(target_dir)
    if root is None:
        cand = Path(str(target_dir or ".")).expanduser().resolve()
        if not cand.is_dir():
            return {"ok": False, "error": f"Directory not found: {cand}"}
        root = cand
    try:
        from scripts import wiki_sync
        res = wiki_sync.build_wiki_pages(
            root,
            docs_dir=docs_dir or "docs",
            sync_readme=bool(sync_readme),
            generate_sidebar=bool(generate_sidebar),
            exclude_patterns=str(exclude_patterns or ""),
            rewrite_images=bool(rewrite_images),
            repo_slug=str(repo or ""),
            branch=str(branch or "main"),
        )
        if not res.get("ok"):
            return {"ok": False, "error": str(res.get("error") or "Wiki preview failed")}
        pages = res.get("pages") or {}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    items = []
    for fname, content in pages.items():
        first_line = ""
        for ln in content.splitlines():
            s = ln.strip()
            if s:
                first_line = s[:120]
                break
        items.append({
            "filename": fname,
            "bytes": len(content.encode("utf-8")),
            "lines": len(content.splitlines()),
            "headline": first_line,
        })
    return {
        "ok": True,
        "docs_dir": docs_dir or "docs",
        "page_count": len(items),
        "pages": items,
        "sidebar": pages.get("_Sidebar.md", ""),
    }


_p_str = tool_runtime.json_str
_p_raw_str = tool_runtime.json_raw_str
_p_int = tool_runtime.json_int
_p_bool = tool_runtime.json_bool
_p_list = tool_runtime.json_list
_p_dict = tool_runtime.json_dict


def _route_stage(tgt: str, data: dict) -> dict:
    paths = _p_list(data, "paths")
    if paths is None and data.get("path"):
        paths = [str(data.get("path"))]
    return git_stage_files(tgt, paths, unstage=_p_bool(data, "unstage"), stage_all=_p_bool(data, "stage_all"))


def _route_discard(tgt: str, data: dict) -> dict:
    paths = _p_list(data, "paths")
    if paths is not None:
        return git_discard_paths(tgt, paths)
    return git_discard_file(tgt, _p_str(data, "path"))


def _route_gh_logout(tgt: str, data: dict) -> dict:
    _invalidate_hub_gh_cache()
    return tool_runtime.logout_gh_cli(tgt, _p_str(data, "user"))


def _route_gh_setup_git(_tgt: str, _data: dict) -> dict:
    res = tool_runtime.setup_gh_git_credential()
    if res.get("ok"):
        _invalidate_hub_gh_cache()
    return res


_GIT_WB_POST_ROUTES = {
    "/api/git-wb/inspect": lambda t, d: inspect_git_workbench(t),
    "/api/git-wb/status-only": lambda t, d: git_status_only(t),
    "/api/git-wb/commits": lambda t, d: git_commits_page(
        t, skip=_p_int(d, "skip"), limit=_p_int(d, "limit", 60),
        branch=_p_str(d, "branch"), query=_p_str(d, "query"),
        author=_p_str(d, "author"), path=_p_str(d, "path"),
    ),
    "/api/git-wb/init-repo": lambda t, d: git_init_repo(
        t, default_branch=_p_str(d, "default_branch", "main"), remote_url=_p_str(d, "remote_url"),
        initial_commit=_p_bool(d, "initial_commit"), commit_message=_p_str(d, "commit_message", "Initial commit"),
        create_dir=_p_bool(d, "create_dir"),
    ),
    "/api/git-wb/clone-repo": lambda t, d: git_clone_repo(
        _p_str(d, "remote_url"),
        _p_str(d, "dest_dir") or t,
        branch=_p_str(d, "branch"),
        shallow=_p_bool(d, "shallow"),
    ),
    "/api/git-wb/gh-repo-create": lambda t, d: gh_repo_create(
        t,
        name=_p_str(d, "name"),
        visibility=_p_str(d, "visibility", "private"),
        description=_p_str(d, "description"),
        remote=_p_str(d, "remote", "origin"),
        push=_p_bool(d, "push", True),
    ),
    "/api/git-wb/stash-push": lambda t, d: git_stash_push(t, _p_str(d, "message"), include_untracked=_p_bool(d, "include_untracked", True)),
    "/api/git-wb/stash-show": lambda t, d: git_stash_show(t, _p_str(d, "ref")),
    "/api/git-wb/stash-action": lambda t, d: git_stash_action(t, _p_str(d, "ref"), _p_str(d, "action")),
    "/api/git-wb/branch-create": lambda t, d: git_branch_create(t, _p_str(d, "name"), checkout=_p_bool(d, "checkout", True), start_point=_p_str(d, "start_point")),
    "/api/git-wb/branch-switch": lambda t, d: git_branch_switch(t, _p_str(d, "name"), auto_stash=_p_bool(d, "auto_stash")),
    "/api/git-wb/branch-merge": lambda t, d: git_branch_merge(t, _p_str(d, "name"), into_target=_p_bool(d, "into_target")),
    "/api/git-wb/branch-delete": lambda t, d: git_branch_delete(t, _p_str(d, "name"), force=_p_bool(d, "force"), delete_remote=_p_bool(d, "delete_remote", False), remote=_p_str(d, "remote", "origin")),
    "/api/git-wb/branch-rename": lambda t, d: git_branch_rename(t, _p_str(d, "old_name"), _p_str(d, "new_name")),
    "/api/git-wb/branch-clean-merged": lambda t, d: git_branch_delete_merged(t, d.get("names"), delete_remote=_p_bool(d, "delete_remote", False), remote=_p_str(d, "remote", "origin")),
    "/api/git-wb/remote-branch-checkout": lambda t, d: git_remote_branch_checkout(t, _p_str(d, "remote_ref"), local_name=_p_str(d, "local_name")),
    "/api/git-wb/remote-branch-delete": lambda t, d: git_remote_branch_delete(t, _p_str(d, "remote", "origin"), _p_str(d, "branch")),
    "/api/git-wb/branch-protect": lambda t, d: git_branch_set_protected(t, _p_str(d, "name"), _p_bool(d, "protected", True), remote=_p_str(d, "remote", "origin")),
    "/api/git-wb/fetch": lambda t, d: git_fetch_prune(t, _p_str(d, "remote", "origin")),
    "/api/git-wb/resolve-conflict": lambda t, d: git_resolve_conflict(t, _p_str(d, "path"), strategy=_p_str(d, "strategy", "ours")),
    "/api/git-wb/abort-op": lambda t, d: git_abort_op(t),
    "/api/git-wb/sync-preview": lambda t, d: git_sync_preview(t, _p_str(d, "source_branch")),
    "/api/git-wb/file-diff": lambda t, d: git_working_file_diff(t, _p_str(d, "path"), ignore_ws=_p_bool(d, "ignore_ws"), scope=_p_str(d, "scope", "auto")),
    "/api/git-wb/apply-file-text": lambda t, d: git_apply_file_text(t, _p_str(d, "path"), _p_raw_str(d, "content")),
    "/api/git-wb/stage": _route_stage,
    "/api/git-wb/commit": lambda t, d: git_commit(
        t, _p_str(d, "message"), stage_all=_p_bool(d, "stage_all"), amend=_p_bool(d, "amend"),
        paths=_p_list(d, "paths"), signoff=_p_bool(d, "signoff"), no_verify=_p_bool(d, "no_verify"),
    ),
    "/api/git-wb/push": lambda t, d: git_push(t, _p_str(d, "remote", "origin"), force_with_lease=_p_bool(d, "force_with_lease")),
    "/api/git-wb/pull": lambda t, d: git_pull(t, _p_str(d, "remote", "origin"), rebase=_p_bool(d, "rebase")),
    "/api/git-wb/lfs-status": lambda t, d: git_lfs_status(t),
    "/api/git-wb/lfs-action": lambda t, d: git_lfs_action(t, _p_str(d, "action"), _p_str(d, "pattern")),
    "/api/git-wb/repo-tree": lambda t, d: git_list_repo_tree(t),
    "/api/git-wb/file-preview": lambda t, d: git_read_file_preview(t, _p_str(d, "path")),
    "/api/git-wb/commit-diff": lambda t, d: git_commit_diff(t, _p_str(d, "hash"), ignore_ws=_p_bool(d, "ignore_ws")),
    "/api/git-wb/discard-file": _route_discard,
    "/api/git-wb/undo-last-commit": lambda t, d: git_undo_last_commit(t),
    "/api/git-wb/revert-commit": lambda t, d: git_revert_commit(t, _p_str(d, "hash")),
    "/api/git-wb/cherry-pick": lambda t, d: git_cherry_pick(t, _p_str(d, "hash")),
    "/api/git-wb/ignore-untrack": lambda t, d: git_ignore_and_untrack(t, _p_str(d, "path"), is_dir=_p_bool(d, "is_dir"), untrack=_p_bool(d, "untrack", True)),
    "/api/git-wb/tag-create": lambda t, d: git_tag_create(t, _p_str(d, "name"), _p_str(d, "message"), target_ref=_p_str(d, "target_ref")),
    "/api/git-wb/tag-push": lambda t, d: git_tag_push(t, _p_str(d, "name"), _p_str(d, "remote", "origin")),
    "/api/git-wb/tag-delete": lambda t, d: git_tag_delete(t, _p_str(d, "name")),
    "/api/git-wb/tag-remote-status": lambda t, d: git_tag_remote_status(t),
    "/api/git-wb/tag-sync": lambda t, d: git_tag_sync(t),
    "/api/git-wb/tag-detail": lambda t, d: git_tag_detail(t, _p_str(d, "name")),
    "/api/git-wb/tag-delete-remote": lambda t, d: git_tag_delete_remote(t, _p_str(d, "name")),
    "/api/git-wb/gh-item-detail": lambda t, d: gh_item_detail(t, _p_str(d, "kind"), _p_str(d, "ref"), include_log=_p_bool(d, "include_log")),
    "/api/git-wb/archive-preview": lambda t, d: release_bundle.preview_git_archive(
        t,
        ref=_p_str(d, "ref", "HEAD"),
        fmt=_p_str(d, "format", "zip"),
        write_output=_p_bool(d, "write_output"),
        out_dir=_p_str(d, "out_dir", "dist"),
        output_name=_p_str(d, "output_name"),
    ),
    "/api/git-wb/gh-run-failed-log": lambda t, d: gh_run_failed_log(t, _p_str(d, "run_id")),
    "/api/git-wb/gh-job-log": lambda t, d: gh_run_job_log(t, _p_str(d, "job_id"), steps=d.get("steps") if isinstance(d.get("steps"), list) else None),
    "/api/git-wb/rule-tree": lambda t, d: git_repo_rule_tree(t, _p_str(d, "mode", "gitignore"), draft_text=d.get("draft_text")),
    "/api/git-wb/rule-save": lambda t, d: git_rule_file_save(t, _p_str(d, "mode", "gitignore"), _p_raw_str(d, "content")),
    "/api/git-wb/check-ignore": lambda t, d: git_check_ignore(t, _p_str(d, "path")),
    "/api/git-wb/gh-overview": lambda t, d: gh_overview(t),
    "/api/git-wb/gh-auth-switch": lambda t, d: gh_auth_switch(t, _p_str(d, "user")),
    "/api/git-wb/gh-pr-create": lambda t, d: gh_pr_create(
        t, _p_str(d, "title"), _p_str(d, "body"), _p_str(d, "base"),
        head=_p_str(d, "head"), draft=_p_bool(d, "draft"), fill=_p_bool(d, "fill"),
    ),
    "/api/git-wb/gh-pr-merge": lambda t, d: gh_pr_merge(t, d.get("number") or "", _p_str(d, "method", "merge"), delete_branch=_p_bool(d, "delete_branch", False)),
    "/api/git-wb/gh-pr-close": lambda t, d: gh_pr_close(t, d.get("number") or ""),
    "/api/git-wb/gh-secret-set": lambda t, d: gh_secret_set(t, _p_str(d, "name"), _p_str(d, "value")),
    "/api/git-wb/gh-secret-delete": lambda t, d: gh_secret_delete(t, _p_str(d, "name")),
    "/api/git-wb/gh-rerun": lambda t, d: gh_rerun_failed_run(t, _p_str(d, "run_id"), failed_only=_p_bool(d, "failed_only", True)),
    "/api/git-wb/gh-run-cancel": lambda t, d: gh_run_cancel(t, _p_str(d, "run_id")),
    "/api/git-wb/gh-run-delete": lambda t, d: gh_run_delete(t, _p_str(d, "run_id")),
    "/api/git-wb/gh-workflow-run": lambda t, d: gh_workflow_run(t, _p_str(d, "workflow"), _p_str(d, "ref"), _p_dict(d, "inputs")),
    "/api/git-wb/gh-workflow-toggle": lambda t, d: gh_workflow_toggle(t, _p_str(d, "workflow"), enable=_p_bool(d, "enable", True)),
    "/api/git-wb/gh-draft-release": lambda t, d: gh_create_draft_release(
        t, _p_str(d, "tag"), _p_str(d, "title"), _p_str(d, "notes"),
        files=_p_list(d, "files"), prerelease=_p_bool(d, "prerelease"),
    ),
    "/api/git-wb/gh-release-publish": lambda t, d: gh_publish_release(t, _p_str(d, "tag")),
    "/api/git-wb/gh-release-edit-notes": lambda t, d: gh_edit_release_notes(t, _p_str(d, "tag"), _p_str(d, "notes")),
    "/api/git-wb/gh-release-delete-draft": lambda t, d: gh_delete_draft_release(t, _p_str(d, "tag"), cleanup_tag=_p_bool(d, "cleanup_tag")),
    "/api/git-wb/gh-release-delete": lambda t, d: gh_delete_release(
        t, _p_str(d, "tag"), allow_published=True, cleanup_tag=_p_bool(d, "cleanup_tag"), delete_local_tag=_p_bool(d, "delete_local_tag")
    ),
    "/api/git-wb/gh-status": lambda t, d: tool_runtime.get_gh_status(t),
    "/api/git-wb/gh-job-start": lambda t, d: tool_runtime.start_gh_setup_job(_p_str(d, "action"), t),
    "/api/git-wb/gh-job-poll": lambda t, d: tool_runtime.poll_gh_setup_job(_p_str(d, "job_id"), _p_int(d, "offset")),
    "/api/git-wb/gh-logout": _route_gh_logout,
    "/api/git-wb/gh-setup-git": _route_gh_setup_git,
    "/api/git-wb/git-author-set": lambda t, d: tool_runtime.set_repo_git_author(t, _p_str(d, "name"), _p_str(d, "email")),
    "/api/git-wb/term-log": lambda t, d: git_term_log(_p_int(d, "since_seq")),
    "/api/git-wb/term-clear": lambda t, d: git_term_clear(),
    "/api/git-wb/term-exec": lambda t, d: git_term_exec(t, _p_str(d, "command")),
    "/api/git-wb/wiki-status": lambda t, d: gh_wiki_status(t),
    "/api/git-wb/wiki-enable": lambda t, d: gh_wiki_enable(t),
    "/api/git-wb/wiki-preview": lambda t, d: gh_wiki_preview(
        t, docs_dir=_p_str(d, "docs_dir", "docs"),
        sync_readme=_p_bool(d, "sync_readme", True),
        generate_sidebar=_p_bool(d, "generate_sidebar", True),
        exclude_patterns=_p_str(d, "exclude_patterns"),
        rewrite_images=_p_bool(d, "rewrite_images", True),
        repo=_p_str(d, "repo"), branch=_p_str(d, "branch", "main"),
    ),
}


def handle_git_workbench_post(handler, req_path: str, data: dict, *, default_root: Path | None = None) -> bool:
    tgt = str(data.get("target_dir") or (default_root or REPO_ROOT)).strip()
    fn = _GIT_WB_POST_ROUTES.get(req_path)
    if fn is None:
        from tools import git_workbench_ext, git_workbench_gh_ext, git_workbench_deep, git_workbench_insights
        for sub_fn in (
            git_workbench_ext.handle_git_workbench_ext_post,
            git_workbench_gh_ext.handle_gh_ext_post,
            git_workbench_deep.handle_deep_git_post,
            git_workbench_insights.handle_insights_post,
        ):
            if sub_fn(handler, req_path, data, default_root=default_root):
                return True
        return False
    res = fn(tgt, data)
    tool_runtime.send_json(handler, res, HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)
    return True


def _handle_git_workbench_get(req_path: str, _qs: dict, default_root: Path):
    if req_path == "/api/git-wb/default-root":
        return HTTPStatus.OK, {"ok": True, "root": str(default_root)}
    if req_path == "/api/hub/gh-user":
        import hub_server
        if str((_qs.get("force") or [""])[0]).strip().lower() in ("1", "true", "yes"):
            hub_server.invalidate_gh_auth_user_cache()
        return HTTPStatus.OK, hub_server.get_gh_auth_user_cached()
    return None


def create_handler(default_root: Path):
    return tool_runtime.make_tool_handler(
        GIT_WORKBENCH_HTML,
        root_dir=REPO_ROOT,
        title="Git Workbench",
        extra_html_paths=("/git-workbench",),
        on_get=lambda p, qs: _handle_git_workbench_get(p, qs, default_root),
        on_post_direct=lambda h, p, d: handle_git_workbench_post(h, p, d, default_root=default_root),
    )


def main(argv=None) -> int:
    return tool_runtime.run_audit_tool_cli(
        argv,
        description="AZUSTOCK Git Workbench (Stash, Branches, History & Safe Undo)",
        label="Git Workbench",
        scan_fn=inspect_git_workbench,
        format_summary=lambda rep: (
            f"Git Workbench ({rep.get('branch') or '-'}): "
            f"dirty={(rep.get('summary') or {}).get('dirty_files', 0)} "
            f"stashes={(rep.get('summary') or {}).get('stash_count', 0)} "
            f"branches={(rep.get('summary') or {}).get('branch_count', 0)} "
            f"merged_cleanable={(rep.get('summary') or {}).get('merged_cleanable', 0)}"
        ),
        has_failure=lambda rep: (not rep.get("ok")) or (rep.get("is_git_repo") is False),
        create_handler_fn=create_handler,
        check_help="Inspect Git repository status and exit non-zero if invalid",
    )


if __name__ == "__main__":
    raise SystemExit(main())
