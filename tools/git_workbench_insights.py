"""Git Workbench Insights, File History, Signing, Large-Object Maintenance & PR Review/Branch Protection."""
from __future__ import annotations

import heapq
import json
import re
import shutil
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from tools import tool_runtime

_SHA_RE = re.compile(r"^[0-9a-fA-F]{6,40}$")
_PR_NUM_RE = re.compile(r"^\d{1,8}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/\-]{1,120}$")


def _run_gh(root: Path, args: list[str], *, timeout: int = 20) -> tuple[int, str, str]:
    from tools import git_workbench as _gw
    return _gw._run_gh(root, args, timeout=timeout)


def _safe_rel(root: Path, rel_path: str) -> tuple[str, Path | None, str]:
    from tools import git_workbench as _gw
    return _gw._safe_rel_path(root, rel_path)


# ── 1. File History & Single-File Version Restore ────────────────────────────

def git_file_history(target_dir: str | Path, rel_path: str, *, limit: int = 30) -> dict[str, Any]:
    """Return commit history for a single file using `git log --follow`."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel, _, perr = _safe_rel(root, rel_path)
    if perr or not rel:
        return {"ok": False, "error": perr or "Invalid file path"}
    cap = max(1, min(int(limit or 30), 100))
    rc, out, stderr = tool_runtime.run_git(
        root,
        ["log", "--follow", f"-n{cap}", "--pretty=format:%H%x1f%h%x1f%an%x1f%ad%x1f%s", "--date=short", "--", rel],
        timeout=15,
    )
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git log failed").strip()}
    commits: list[dict[str, str]] = []
    for ln in out.splitlines():
        parts = ln.split("\x1f")
        if len(parts) >= 5:
            commits.append({
                "sha": parts[0],
                "short": parts[1],
                "author": parts[2],
                "date": parts[3],
                "subject": parts[4],
            })
    return {"ok": True, "rel_path": rel, "commits": commits}


def git_restore_file_version(target_dir: str | Path, rel_path: str, commit_sha: str) -> dict[str, Any]:
    """Restore a single file in working tree from a specific historical commit."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    rel, _, perr = _safe_rel(root, rel_path)
    if perr or not rel:
        return {"ok": False, "error": perr or "Invalid file path"}
    sha = str(commit_sha or "").strip()
    if not _SHA_RE.match(sha):
        return {"ok": False, "error": "Invalid commit SHA"}
    rc, out, stderr = tool_runtime.run_git(root, ["checkout", sha, "--", rel], timeout=15)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "git checkout file failed").strip()}
    return {"ok": True, "rel_path": rel, "sha": sha, "message": f"Restored {rel} from {sha[:7]}"}


# ── 2. SSH / GPG Commit Signing Config ───────────────────────────────────────

def git_signing_status(target_dir: str | Path) -> dict[str, Any]:
    """Read local/effective commit signing config and discover local ~/.ssh/*.pub keys."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    cfg: dict[str, str] = {}
    for k in ("commit.gpgsign", "gpg.format", "user.signingkey"):
        rc, out, _ = tool_runtime.run_git(root, ["config", "--get", k], timeout=5)
        cfg[k] = out.strip() if rc == 0 else ""
    ssh_dir = Path.home() / ".ssh"
    pub_keys: list[str] = []
    if ssh_dir.is_dir():
        pub_keys = sorted(str(p) for p in ssh_dir.glob("*.pub") if p.is_file())[:12]
    return {
        "ok": True,
        "enabled": cfg["commit.gpgsign"].lower() == "true",
        "format": cfg["gpg.format"] or "openpgp",
        "signing_key": cfg["user.signingkey"],
        "ssh_pub_keys": pub_keys,
    }


def git_signing_set(
    target_dir: str | Path,
    *,
    enabled: bool,
    fmt: str = "ssh",
    signing_key: str = "",
) -> dict[str, Any]:
    """Configure repository-local commit signing (SSH or GPG)."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    fmt_clean = "ssh" if str(fmt or "").strip().lower() == "ssh" else "openpgp"
    key_clean = str(signing_key or "").strip()
    tool_runtime.run_git(root, ["config", "--local", "commit.gpgsign", "true" if enabled else "false"], timeout=5)
    if enabled:
        tool_runtime.run_git(root, ["config", "--local", "gpg.format", fmt_clean], timeout=5)
        if key_clean:
            tool_runtime.run_git(root, ["config", "--local", "user.signingkey", key_clean], timeout=5)
    return git_signing_status(root)


# ── 3. Streaming Large Object Scanner (O(K) memory) & Maintenance ────────────

def git_large_objects_scan(target_dir: str | Path, *, top_n: int = 20) -> dict[str, Any]:
    """Stream all Git objects via rev-list | cat-file --batch-check and retain Top-K using a min-heap."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    k = max(1, min(int(top_n or 20), 50))
    git_bin = shutil.which("git") or "git"
    p_rev: subprocess.Popen | None = None
    p_cat: subprocess.Popen | None = None
    try:
        p_rev = subprocess.Popen(
            [git_bin, "rev-list", "--objects", "--all"],
            cwd=str(root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        p_cat = subprocess.Popen(
            [git_bin, "cat-file", "--batch-check=%(objecttype) %(objectsize) %(objectname) %(rest)"],
            cwd=str(root),
            stdin=p_rev.stdout,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if p_rev.stdout:
            p_rev.stdout.close()
        heap: list[tuple[int, str, str]] = []
        total_blobs = 0
        total_bytes = 0
        assert p_cat.stdout is not None
        for line in p_cat.stdout:
            parts = line.rstrip("\r\n").split(" ", 3)
            if len(parts) < 3 or parts[0] != "blob":
                continue
            try:
                sz = int(parts[1])
            except ValueError:
                continue
            sha = parts[2]
            path = parts[3].strip() if len(parts) > 3 else ""
            total_blobs += 1
            total_bytes += sz
            item = (sz, sha, path)
            if len(heap) < k:
                heapq.heappush(heap, item)
            elif sz > heap[0][0]:
                heapq.heapreplace(heap, item)
        p_cat.wait(timeout=25)
        p_rev.wait(timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        for proc_i in (p_cat, p_rev):
            if proc_i is None:
                continue
            for stream in (proc_i.stdin, proc_i.stdout, proc_i.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            if proc_i.poll() is None:
                proc_i.kill()
                proc_i.wait(timeout=3)

    top_items = [
        {"size": sz, "sha": sha[:10], "path": path or "(unnamed blob)"}
        for sz, sha, path in sorted(heap, key=lambda x: x[0], reverse=True)
    ]
    return {
        "ok": True,
        "total_blobs": total_blobs,
        "total_bytes": total_bytes,
        "items": top_items,
    }


def git_repo_maintain(target_dir: str | Path, action: str) -> dict[str, Any]:
    """Run safe Git repository maintenance commands (`gc` or `fsck`)."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    act = str(action or "").strip().lower()
    if act == "gc":
        args = ["gc", "--prune=now"]
    elif act == "fsck":
        args = ["fsck", "--no-dangling"]
    else:
        return {"ok": False, "error": f"Unsupported maintenance action: {action}"}
    rc, out, stderr = tool_runtime.run_git(root, args, timeout=60)
    return {
        "ok": rc == 0,
        "action": act,
        "output": (out or stderr or "Completed cleanly.").strip(),
        "error": "" if rc == 0 else (stderr or out or f"git {act} failed").strip(),
    }


# ── 4. Single-Pass Streaming Repo Insights (Cadence, Authors, Churn) ─────────

def git_repo_insights(target_dir: str | Path, *, days: int = 90) -> dict[str, Any]:
    """Single-pass streaming git log analysis for daily cadence, authors, and churn hotspots."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    span = max(7, min(int(days or 90), 365))
    git_bin = shutil.which("git") or "git"
    daily: Counter[str] = Counter()
    authors: Counter[str] = Counter()
    hotspots: Counter[str] = Counter()
    total_commits = 0
    proc: subprocess.Popen | None = None
    try:
        proc = subprocess.Popen(
            [git_bin, "log", f"--since={span} days ago", "--pretty=format:@@@%ad|%an", "--date=short", "--name-only"],
            cwd=str(root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert proc.stdout is not None
        for raw in proc.stdout:
            ln = raw.strip()
            if not ln:
                continue
            if ln.startswith("@@@"):
                total_commits += 1
                body = ln[3:]
                day, _, author = body.partition("|")
                if day:
                    daily[day] += 1
                if author:
                    authors[author] += 1
            else:
                hotspots[ln] += 1
        proc.wait(timeout=20)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        if proc is not None:
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)

    return {
        "ok": True,
        "days": span,
        "total_commits": total_commits,
        "authors": [{"name": n, "commits": c} for n, c in authors.most_common(12)],
        "hotspots": [{"path": p, "touches": c} for p, c in hotspots.most_common(15)],
        "daily": [{"date": d, "commits": daily[d]} for d in sorted(daily.keys())[-30:]],
    }


# ── 5. PR Diff / Checks / Review & Branch Protection ─────────────────────────

def gh_pr_inspect(target_dir: str | Path, number: Any) -> dict[str, Any]:
    """Fetch PR diff and status checks in parallel via gh CLI."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    num = str(number or "").strip()
    if not _PR_NUM_RE.match(num):
        return {"ok": False, "error": "Invalid PR number"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_diff = pool.submit(_run_gh, root, ["pr", "diff", num, "--color=never"], timeout=25)
        f_chk = pool.submit(_run_gh, root, ["pr", "checks", num], timeout=20)
        rc_d, out_d, err_d = f_diff.result()
        rc_c, out_c, err_c = f_chk.result()
    if rc_d != 0:
        return {"ok": False, "error": (err_d or out_d or "Failed to load PR diff").strip()}
    diff_text = out_d
    truncated = False
    if len(diff_text) > 120_000:
        diff_text = diff_text[:120_000]
        truncated = True
    return {
        "ok": True,
        "number": int(num),
        "diff": diff_text,
        "truncated": truncated,
        "checks_text": (out_c if rc_c == 0 else err_c or out_c).strip(),
    }


def gh_pr_review(target_dir: str | Path, number: Any, event: str, body: str = "") -> dict[str, Any]:
    """Submit a GitHub PR review (comment, approve, or request-changes)."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    num = str(number or "").strip()
    if not _PR_NUM_RE.match(num):
        return {"ok": False, "error": "Invalid PR number"}
    ev = str(event or "comment").strip().lower()
    flag_map = {"comment": "--comment", "approve": "--approve", "request-changes": "--request-changes"}
    flag = flag_map.get(ev)
    if not flag:
        return {"ok": False, "error": f"Unsupported review event: {event}"}
    msg = str(body or "").strip()
    if ev in ("comment", "request-changes") and not msg:
        return {"ok": False, "error": "Review comment body is required for comment or request-changes."}
    args = ["pr", "review", num, flag]
    if msg:
        args.extend(["--body", msg])
    rc, out, stderr = _run_gh(root, args, timeout=20)
    if rc != 0:
        return {"ok": False, "error": (stderr or out or "gh pr review failed").strip()}
    return {"ok": True, "number": int(num), "event": ev, "output": (out or stderr).strip()}


def gh_branch_protection_get(target_dir: str | Path, branch: str = "main") -> dict[str, Any]:
    """Inspect GitHub branch protection rules for a branch."""
    root, err = tool_runtime.resolve_git_repo(target_dir)
    if root is None:
        return {"ok": False, "error": err}
    br = str(branch or "main").strip()
    if not _BRANCH_RE.match(br):
        return {"ok": False, "error": "Invalid branch name"}
    slug = tool_runtime.detect_github_slug(root, fallback_name="")
    if not slug or "/" not in slug:
        return {"ok": False, "error": "Unable to detect GitHub owner/repo slug."}
    rc, out, stderr = _run_gh(root, ["api", f"repos/{slug}/branches/{br}/protection"], timeout=15)
    if rc != 0:
        low = (stderr + out).lower()
        if "404" in low or "branch not protected" in low:
            return {"ok": True, "branch": br, "protected": False, "rules": {}}
        return {"ok": False, "error": (stderr or out or "Failed to query branch protection").strip()}
    try:
        data = json.loads(out or "{}")
    except ValueError:
        data = {}
    checks = (data.get("required_status_checks") or {}).get("contexts") or []
    pr_rev = data.get("required_pull_request_reviews") or {}
    return {
        "ok": True,
        "branch": br,
        "protected": True,
        "rules": {
            "require_pr": bool(pr_rev),
            "approvals": int(pr_rev.get("required_approving_review_count") or 0),
            "status_checks": list(checks),
            "allow_force_pushes": bool((data.get("allow_force_pushes") or {}).get("enabled")),
            "enforce_admins": bool((data.get("enforce_admins") or {}).get("enabled")),
        },
    }


def handle_insights_post(handler: Any, req_path: str, data: dict[str, Any], *, default_root: Path) -> bool:
    """Dispatch Git Workbench insights, file history, signing, maintenance & PR review POST routes."""
    tgt = str(data.get("target_dir") or default_root)
    if req_path == "/api/git-wb/file-history":
        res = git_file_history(tgt, str(data.get("rel_path") or ""), limit=int(data.get("limit") or 30))
    elif req_path == "/api/git-wb/file-restore":
        res = git_restore_file_version(tgt, str(data.get("rel_path") or ""), str(data.get("sha") or ""))
    elif req_path == "/api/git-wb/signing-status":
        res = git_signing_status(tgt)
    elif req_path == "/api/git-wb/signing-set":
        res = git_signing_set(
            tgt,
            enabled=bool(data.get("enabled")),
            fmt=str(data.get("format") or "ssh"),
            signing_key=str(data.get("signing_key") or ""),
        )
    elif req_path == "/api/git-wb/large-objects":
        res = git_large_objects_scan(tgt, top_n=int(data.get("top_n") or 20))
    elif req_path == "/api/git-wb/maintain":
        res = git_repo_maintain(tgt, str(data.get("action") or ""))
    elif req_path == "/api/git-wb/insights":
        res = git_repo_insights(tgt, days=int(data.get("days") or 90))
    elif req_path == "/api/git-wb/gh/pr-inspect":
        res = gh_pr_inspect(tgt, data.get("number"))
    elif req_path == "/api/git-wb/gh/pr-review":
        res = gh_pr_review(tgt, data.get("number"), str(data.get("event") or "comment"), str(data.get("body") or ""))
    elif req_path == "/api/git-wb/gh/branch-protection":
        res = gh_branch_protection_get(tgt, str(data.get("branch") or "main"))
    else:
        return False
    tool_runtime.send_json(handler, res, status=200 if res.get("ok") else 400)
    return True
