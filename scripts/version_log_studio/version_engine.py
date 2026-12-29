"""Universal version tracking and release log engine (Python 3.9+ stdlib only).

Configuration defaults to `tools/.azu_versions.json` in the target repository
(with legacy root `.azu_versions.json` fallback).
Supports:
1. Nested `logs/vX.Y/vX.Y.Z/` (`detail.json` + `update.md`), flat `logs/U1.7.6/`, and single-file `logs/v1.0.0.md`.
2. Single-pass `git log` batch computation of dynamic versions (`released` / `-dev` / `+dev` / `snapshot` / `fallback`).
3. Static version snapshot export (`tools/tool_versions.json`) for non-git ZIP distributions.
4. Real Discord Release Embed color/preview parsing using `scripts/discord_embed_config.json`.
"""
from __future__ import annotations

from collections import deque
import fnmatch
import hashlib
from datetime import datetime, timezone
import json
import os
import re
import shutil
import subprocess
import sys
import secrets
import threading
import time
from datetime import date
from pathlib import Path

DEFAULT_CONFIG_REL = 'tools/.azu_versions.json'
LEGACY_CONFIG_REL = '.azu_versions.json'
DEFAULT_SNAPSHOT_REL = 'tools/tool_versions.json'
WF_ROOT = Path(__file__).resolve().parents[2]
DISCORD_CFG_PATH = WF_ROOT / 'scripts' / 'discord_embed_config.json'

_RE_VERSION_PREFIX = re.compile(r'^[A-Za-z0-9._-]{0,32}$')
_RE_SEMVER = re.compile(
    r'^(?P<pre>(?:[A-Za-z][A-Za-z0-9_-]*[-_][A-Za-z]*|[A-Za-z]+)?)'
    r'(?P<maj>\d+)\.(?P<min>\d+)\.(?P<pat>\d+)(?:\.(?P<rev>\d+))?'
    r'(?P<suffix>(?:[-._]?(?:[A-Za-z][A-Za-z0-9._-]*|\d+))?(?:\+[A-Za-z0-9._-]+)?)?$'
)
_RE_MINOR_SERIES = re.compile(r'^(?:[A-Za-z][A-Za-z0-9_-]*[-_][A-Za-z]*|[A-Za-z]+)?\d+\.\d+$')
_RE_PRERELEASE_SUFFIX = re.compile(
    r'(?:^|[-._])(?:alpha|beta|preview|pre|rc|dev)(?:[-._0-9]*)$'
    r'|^(?:a|b|c|rc)\d+$',
    re.IGNORECASE,
)
_RE_POST_SUFFIX = re.compile(r'^(?:[-._]?(?:post|rev|r)[-_.]?\d*|-(?P<n>\d+))$', re.IGNORECASE)
COMMON_ARCHIVE_DIRS = ('_archive', '_archived', 'archive', 'archived', 'old', 'history', 'legacy')
_RE_TAG_HEADING = re.compile(r'^#{1,3}\s+\[([A-Za-z0-9_/-]+)\]\s*(.+)$')
VALID_VERSION_SCHEMES = ('auto', 'pep440', 'general')


def _load_log_utils_module():
    scripts_dir = str(WF_ROOT / 'scripts')
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        import log_utils  # type: ignore
        return log_utils
    except Exception:
        return None


def _load_discord_release_module():
    scripts_dir = str(WF_ROOT / 'scripts')
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        import discord_release  # type: ignore
        return discord_release
    except Exception:
        return None


def load_discord_tag_palette() -> dict[str, str]:
    dr = _load_discord_release_module()
    if dr is not None:
        cfg = dr.load_config(DISCORD_CFG_PATH)
        palette = dict(cfg.get('colors') or {})
        palette.setdefault('FIX', palette.get('HOTFIX', '#FF5722'))
        palette.setdefault('RELEASE', cfg.get('default_color', '#44D4BE'))
        return palette
    return {'RELEASE': '#44D4BE', 'FEATURE': '#10B981', 'FIX': '#FF5722'}


def semver_tuple(ver: str) -> tuple[int, int, int, int] | None:
    m = _RE_SEMVER.match(str(ver or '').strip())
    if not m:
        return None
    return (
        int(m.group('maj')),
        int(m.group('min')),
        int(m.group('pat')),
        int(m.group('rev') or 0),
    )


def minor_group_name(ver: str) -> str:
    m = _RE_SEMVER.match(str(ver or '').strip())
    if not m:
        return ''
    return f"{m.group('pre')}{m.group('maj')}.{m.group('min')}"


def is_prerelease_version(ver: str) -> bool:
    """Return True if version carries a prerelease/dev suffix (e.g. -rc.1, a1, .dev0)."""
    m = _RE_SEMVER.match(str(ver or '').strip())
    if not m:
        return False
    suf = (m.group('suffix') or '').split('+', 1)[0].strip()
    if not suf:
        return False
    if _RE_POST_SUFFIX.match(suf):
        return False
    return bool(_RE_PRERELEASE_SUFFIX.search(suf))


def version_sort_key(ver: str) -> tuple:
    """Sortable key where prereleases < stable < post-releases of the same core."""
    raw = str(ver or '').strip()
    m = _RE_SEMVER.match(raw)
    if not m:
        return ((0, 0, 0, 0), 1, 0, ())
    core = (
        int(m.group('maj')),
        int(m.group('min')),
        int(m.group('pat')),
        int(m.group('rev') or 0),
    )
    suf = (m.group('suffix') or '').split('+', 1)[0].strip()
    if not suf:
        return (core, 1, 0, ())
    if _RE_POST_SUFFIX.match(suf):
        nums = tuple(int(x) for x in re.findall(r'\d+', suf))
        return (core, 2, nums[0] if nums else 0, nums)
    lu = _load_log_utils_module()
    if lu is not None and hasattr(lu, '_PRE_STAGE_RANK'):
        pre_tokens = re.findall(r'[A-Za-z]+|\d+', suf.lower())
        stage = pre_tokens[0] if pre_tokens and pre_tokens[0].isalpha() else ''
        rank = lu._PRE_STAGE_RANK.get(stage, 0)
        pre_key = tuple((0, int(tok)) if tok.isdigit() else (1, tok) for tok in pre_tokens)
        return (core, 0, rank, pre_key)
    pre_tokens = re.findall(r'[A-Za-z]+|\d+', suf.lower())
    pre_key = tuple((0, int(tok)) if tok.isdigit() else (1, tok) for tok in pre_tokens)
    return (core, 0, 0, pre_key)


def inspect_version_pep440(version: str, *, tag_prefix: str = '') -> dict:
    """Inspect a version string against PEP 440 PyPI normalization rules."""
    raw = str(version or '').strip()
    out = {
        'raw': raw,
        'valid_pep440': False,
        'pep440': '',
        'is_prerelease': is_prerelease_version(raw),
        'is_local': '+' in raw,
        'error': '',
    }
    if not raw:
        out['error'] = 'Empty version string'
        return out
    lu = _load_log_utils_module()
    if lu is None or not hasattr(lu, 'normalize_pep440_version'):
        out['error'] = 'log_utils.normalize_pep440_version unavailable'
        return out
    try:
        norm = lu.normalize_pep440_version(raw, tag_prefix=tag_prefix, allow_local=False)
        out['valid_pep440'] = True
        out['pep440'] = norm
    except ValueError as exc:
        out['error'] = str(exc)
    return out


_BUILD_JOBS_LOCK = threading.Lock()
_BUILD_JOBS: dict[str, dict] = {}


def get_build_job_status(job_id: str) -> dict:
    jid = str(job_id or '').strip()
    with _BUILD_JOBS_LOCK:
        job = _BUILD_JOBS.get(jid)
        if job is None:
            raise FileNotFoundError(f'Build job not found: {jid}')
        elapsed = job['duration_sec'] if job['done'] else round(time.monotonic() - job['t0'], 2)
        return {
            'job_id': jid,
            'done': job['done'],
            'ok': job['ok'],
            'action_id': job['action_id'],
            'label': job['label'],
            'mode': job['mode'],
            'returncode': job['returncode'],
            'cancelled': bool(job.get('cancelled')),
            'duration_sec': elapsed,
            'command': job['command'],
            'output': ''.join(job['chunks'])[-48000:],
        }


def cancel_build_job(job_id: str) -> dict:
    jid = str(job_id or '').strip()
    proc = None
    with _BUILD_JOBS_LOCK:
        job = _BUILD_JOBS.get(jid)
        if job is None:
            raise FileNotFoundError(f'Build job not found: {jid}')
        if job.get('done'):
            return {'ok': True, 'job_id': jid, 'already_done': True, 'cancelled': bool(job.get('cancelled'))}
        job['cancelled'] = True
        proc = job.get('proc')
        job['chunks'].append('\n[CANCELLED] Build stopped by user.\n')
    if proc is not None:
        try:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
        except OSError:
            pass
    return {'ok': True, 'job_id': jid, 'cancelled': True}


def _prune_build_jobs() -> None:
    if len(_BUILD_JOBS) <= 20:
        return
    done_ids = [k for k, v in _BUILD_JOBS.items() if v.get('done')]
    for k in done_ids[:-10]:
        _BUILD_JOBS.pop(k, None)


def _validate_build_cmd(raw_cmd, root: Path) -> list[str]:
    if isinstance(raw_cmd, str):
        raw_cmd = [raw_cmd]
    if not isinstance(raw_cmd, list) or not raw_cmd:
        return []
    cmd = [str(x).strip() for x in raw_cmd if str(x).strip()]
    if not cmd:
        return []
    root_res = root.resolve()
    expect_mod = False
    for arg in cmd:
        if expect_mod:
            if not re.match(r'^[A-Za-z_][A-Za-z0-9_.]*$', arg):
                return []
            expect_mod = False
            continue
        if arg in ('-c', '--command') or arg.startswith('-c'):
            return []
        if arg == '-m':
            expect_mod = True
            continue
        if arg.startswith('-'):
            continue
        if arg.endswith('.py'):
            cand = (root_res / arg).resolve()
            if not cand.is_relative_to(root_res) or not cand.is_file():
                return []
    return [] if expect_mod else cmd


def _normalize_build_action(raw: dict, root: Path, source: str) -> dict | None:
    if not isinstance(raw, dict):
        return None
    aid = str(raw.get('id') or '').strip()
    cmd = _validate_build_cmd(raw.get('cmd'), root)
    if not aid or not cmd:
        return None
    label = str(raw.get('label') or raw.get('name') or aid).strip()
    desc = str(raw.get('desc') or '').strip()
    opt = raw.get('option_select') if isinstance(raw.get('option_select'), dict) else {}
    env_key = str(raw.get('env_key') or opt.get('env') or '').strip()
    if env_key and not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', env_key):
        env_key = ''
    raw_modes = raw.get('modes') if isinstance(raw.get('modes'), list) else (
        opt.get('options') if isinstance(opt.get('options'), list) else []
    )
    modes = []
    for m in raw_modes:
        if isinstance(m, dict):
            val = str(m.get('value') or '').strip()
            mlbl = str(m.get('label') or val).strip()
            if val:
                modes.append({'value': val, 'label': mlbl})
    default_mode = str(raw.get('default_mode') or opt.get('default') or '').strip()
    if not default_mode and modes:
        default_mode = modes[0]['value']
    return {
        'id': aid,
        'label': label,
        'desc': desc,
        'cmd': cmd,
        'env_key': env_key,
        'default_mode': default_mode,
        'modes': modes,
        'source': source,
    }


def _norm_rel_path(path_str: str) -> str:
    p = str(path_str or '').strip().replace('\\', '/')
    while p.startswith('./'):
        p = p[2:]
    return p.lstrip('/')


def _collapse_watch_paths(paths: list[str] | tuple[str, ...]) -> list[str]:
    """Deduplicate and drop child paths already covered by a tracked ancestor directory."""
    cleaned = sorted({_norm_rel_path(p).rstrip('/') for p in paths if _norm_rel_path(p)})
    out: list[str] = []
    for p in cleaned:
        if any(p == prev or p.startswith(prev + '/') for prev in out):
            continue
        out.append(p)
    return out



def _build_commit_earliest_tag_map(root_dir: Path) -> dict[str, str]:
    """Compute commit -> earliest semver tag in ONE git call via shared tool_runtime helper."""
    from tools import tool_runtime as _tr
    return _tr.build_commit_earliest_tag_map(root_dir)[0]


def _run_git_full(root_dir: Path, args: list[str], *, timeout: int = 30) -> tuple[int, str, str]:
    try:
        from tools import tool_runtime as _tr
        return _tr.run_git(root_dir, args, timeout=timeout)
    except ImportError:
        pass
    try:
        env = dict(os.environ)
        env['GIT_TERMINAL_PROMPT'] = '0'
        res = subprocess.run(
            ['git', '-c', 'core.quotepath=false', *args],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            env=env,
        )
        return int(res.returncode), (res.stdout or ''), (res.stderr or '')
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, '', str(exc)


def _run_git(root_dir: Path, args: list[str]) -> str | None:
    rc, out, _ = _run_git_full(root_dir, args, timeout=5)
    return out if rc == 0 else None


def preview_discord_embed(markdown: str, version: str = '', repo_name: str = '', detail: dict | None = None) -> dict:
    palette = load_discord_tag_palette()
    tag = str((detail or {}).get('status') or '').strip().upper()
    summary = str((detail or {}).get('discord_description') or (detail or {}).get('description') or '').strip()
    dr = _load_discord_release_module()
    fallback_title = f'[{tag}] {summary}'.strip() if tag else summary
    if dr is not None:
        parsed_tag, parsed_summary = dr.resolve_summary(str(markdown or ''), fallback_title, version, detail=detail, prefer_detail=True)
        if parsed_tag:
            tag = parsed_tag.upper()
            m_tag = dr.STATUS.match(parsed_summary)
            summary = m_tag.group(2).strip() if m_tag else parsed_summary
        elif parsed_summary and not summary:
            summary = parsed_summary
    else:
        fence_mark = ''
        for raw in str(markdown or '').replace('\r\n', '\n').splitlines():
            fm = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', raw)
            if fm:
                mk, rest = fm.group(1), fm.group(2)
                if not fence_mark:
                    fence_mark = mk
                    continue
                if mk[0] == fence_mark[0] and len(mk) >= len(fence_mark) and not rest.strip():
                    fence_mark = ''
                    continue
            if fence_mark:
                continue
            s = raw.strip()
            if not s:
                continue
            m = _RE_TAG_HEADING.match(s)
            if m:
                tag = m.group(1).upper()
                summary = m.group(2).strip()
                break
    tag = tag or 'RELEASE'
    color = palette.get(tag, palette.get('RELEASE', '#44D4BE'))
    mode = 'flat'
    if dr is not None and hasattr(dr, 'parse_changelog_markdown'):
        try:
            mode = dr.parse_changelog_markdown(str(markdown or ''))['mode']
        except Exception:
            mode = 'flat'
    return {
        'tag': tag,
        'summary': summary or f'{version or "New Version"} Release',
        'color': color,
        'title': f'{repo_name or "Project"} {version}'.strip(),
        'mode': mode,
    }




_SECRET_REF_RE = re.compile(r"\$\{\{\s*secrets\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def audit_workflow_secrets(root_dir: Path, *, check_gh: bool = True, stale_days: int = 300) -> dict:
    """Scan .github/workflows/*.yml for secret refs and optionally verify them via gh CLI."""
    wf_dir = Path(root_dir) / ".github" / "workflows"
    required_set: set[str] = set()
    if wf_dir.is_dir():
        for wf in sorted(wf_dir.glob("*.yml")):
            if wf.name.startswith("reusable-"):
                continue
            try:
                txt = wf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for name in _SECRET_REF_RE.findall(txt):
                if name != "GITHUB_TOKEN":
                    required_set.add(name)
    required = sorted(required_set)
    result = {
        "required": required,
        "configured": [],
        "missing": [],
        "stale": [],
        "gh_available": False,
    }
    if not required or not check_gh or not shutil.which("gh"):
        return result
    try:
        proc = subprocess.run(
            ["gh", "secret", "list", "--json", "name,updatedAt"],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            check=False,
        )
        if proc.returncode != 0:
            return result
        items = json.loads(proc.stdout or "[]")
        if not isinstance(items, list):
            return result
    except (OSError, subprocess.SubprocessError, ValueError):
        return result

    result["gh_available"] = True
    by_name = {str(it.get("name") or ""): str(it.get("updatedAt") or "") for it in items if isinstance(it, dict)}
    now_dt = datetime.now(timezone.utc)
    for name in required:
        if name not in by_name:
            result["missing"].append(name)
            continue
        result["configured"].append(name)
        raw_ts = by_name[name]
        if raw_ts:
            try:
                upd_dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                age_days = (now_dt - upd_dt).days
                if age_days >= stale_days:
                    result["stale"].append({"name": name, "age_days": age_days})
            except ValueError:
                pass
    return result


def project_config_slug(root_dir: Path) -> str:
    raw = re.sub(r'[^A-Za-z0-9._-]+', '_', root_dir.name.strip()).strip('._-')
    return raw or 'project'


class VersionLogEngine:
    def __init__(self, root_dir: Path | str, *, config_store_dir: Path | str | None = None):
        self.root = Path(root_dir).expanduser().resolve()
        if config_store_dir:
            self.config_store_dir = Path(config_store_dir).resolve()
        else:
            try:
                from tools import paths as _azu_paths
                self.config_store_dir = _azu_paths.get_project_configs_dir(WF_ROOT).resolve()
            except Exception:
                self.config_store_dir = (WF_ROOT / 'config' / 'projects').resolve()
        self.config_path = self._resolve_config_path()
        self.legacy_config_paths = (
            self.root / '.azuworkflows' / '.azu_versions.json',
            self.root / DEFAULT_CONFIG_REL,
            self.root / LEGACY_CONFIG_REL,
        )

    def _resolve_config_path(self) -> Path:
        slug = project_config_slug(self.root)
        primary = self.config_store_dir / f'{slug}.json'
        if primary.is_file():
            try:
                raw = json.loads(primary.read_text(encoding='utf-8-sig'))
                stored = str(raw.get('target_dir') or '').strip() if isinstance(raw, dict) else ''
                if stored and os.path.normcase(str(Path(stored).expanduser().resolve())) != os.path.normcase(str(self.root)):
                    digest = hashlib.sha1(os.path.normcase(str(self.root)).encode('utf-8')).hexdigest()[:6]
                    return self.config_store_dir / f'{slug}_{digest}.json'
            except (OSError, ValueError):
                pass
        return primary

    # ---------------- Config ----------------
    def default_config(self) -> dict:
        logs_dir = 'logs'
        for cand in ('logs', 'log', 'changelogs', 'changelog'):
            if (self.root / cand).is_dir():
                logs_dir = cand
                break
        layout = 'nested'  # nested (logs/vX.Y/vX.Y.Z/) | folder (logs/U1.7.6/) | file (logs/v1.0.0.md)
        prefix = 'U' if (self.root / 'version.json').is_file() else 'v'
        ldir = self.root / logs_dir
        if ldir.is_dir():
            has_direct_ver = any(p.is_dir() and semver_tuple(p.name) is not None for p in ldir.iterdir())
            has_flat_md = any(p.is_file() and p.suffix.lower() == '.md' and semver_tuple(p.stem) is not None for p in ldir.iterdir())
            if has_direct_ver:
                layout = 'folder'
            elif has_flat_md:
                layout = 'file'
        return {
            'schema_version': 1,
            'project_name': self.root.name,
            'version_prefix': prefix,
            'version_scheme': 'auto',
            'logs_dir': logs_dir,
            'log_layout': layout,
            'log_filename': 'update.md',
            'archive_dir': '',
            'snapshot_file': DEFAULT_SNAPSHOT_REL,
            'items': [],
        }

    def load_config(self) -> dict:
        cfg = self.default_config()
        src_path = self.config_path if self.config_path.is_file() else next(
            (p for p in self.legacy_config_paths if p.is_file()), None
        )
        if src_path is not None:
            try:
                raw = json.loads(src_path.read_text(encoding='utf-8-sig'))
                if isinstance(raw, dict):
                    if isinstance(raw.get('version_tracking'), dict):
                        cfg.update(raw['version_tracking'])
                        if raw.get('project_name'):
                            cfg['project_name'] = raw['project_name']
                        if isinstance(raw.get('extensions'), dict):
                            cfg['extensions'] = raw['extensions']
                    else:
                        cfg.update(raw)
            except (OSError, ValueError):
                pass
        if not isinstance(cfg.get('items'), list):
            cfg['items'] = []
        if not isinstance(cfg.get('extensions'), dict):
            cfg['extensions'] = {}
        if cfg.get('sync_hub_tools', True) is not False:
            self._merge_hub_config_tools(cfg)
        return cfg

    def _merge_hub_config_tools(self, cfg: dict) -> None:
        """Prevent hub_config.json / .azu_versions.json drift by auto-registering missing Hub tools and paths."""
        hub_cfg_path = next(
            (p for p in (self.root / '.azuworkflows' / 'hub_config.json', self.root / 'tools' / 'hub_config.json') if p.is_file()),
            None,
        )
        if hub_cfg_path is None:
            return
        try:
            hub_raw = json.loads(hub_cfg_path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            return
        hub_tools = hub_raw.get('tools') if isinstance(hub_raw, dict) else None
        if not isinstance(hub_tools, list) or not hub_tools:
            return
        items = cfg.get('items') or []
        by_id: dict[str, dict] = {}
        all_tracked_paths: set[str] = set()
        for it in items:
            if not isinstance(it, dict):
                continue
            iid = str(it.get('id') or '').strip().replace('-', '_')
            if iid:
                by_id[iid] = it
            for p in (it.get('paths') or []):
                np = _norm_rel_path(p)
                if np:
                    all_tracked_paths.add(np)
        for tool in hub_tools:
            if not isinstance(tool, dict):
                continue
            raw_id = str(tool.get('id') or '').strip()
            if not raw_id:
                continue
            norm_id = raw_id.replace('-', '_')
            t_paths = [_norm_rel_path(p) for p in (tool.get('paths') or []) if _norm_rel_path(p)]
            if not t_paths:
                continue
            matched = by_id.get(norm_id)
            if matched is None:
                # Match by overlapping primary .py / .html path (e.g. release-bundle <-> release_bundle_studio)
                primary = {p for p in t_paths if p.endswith(('.py', '.html'))}
                for it in items:
                    it_paths = {_norm_rel_path(p) for p in (it.get('paths') or []) if _norm_rel_path(p)}
                    if primary & it_paths:
                        matched = it
                        break
            if matched is None:
                entry = {
                    'id': norm_id,
                    'name': str(tool.get('name') or norm_id).strip(),
                    'category': 'tool',
                    'paths': list(t_paths),
                }
                items.append(entry)
                by_id[norm_id] = entry
                all_tracked_paths.update(t_paths)
            else:
                cur_paths = list(matched.get('paths') or [])
                for tp in t_paths:
                    if tp not in all_tracked_paths:
                        cur_paths.append(tp)
                        all_tracked_paths.add(tp)
                matched['paths'] = cur_paths
        cfg['items'] = items

    def save_config(self, cfg: dict) -> dict:
        merged = self.default_config()
        merged.update(cfg)
        clean_items = []
        seen = set()
        for it in merged.get('items') or []:
            if not isinstance(it, dict):
                continue
            iid = str(it.get('id') or '').strip()
            if not iid or iid in seen:
                continue
            seen.add(iid)
            paths = [_norm_rel_path(p) for p in (it.get('paths') or []) if _norm_rel_path(p)]
            raw_ex = it.get('exclude_paths') or []
            if isinstance(raw_ex, str):
                raw_ex = [p.strip() for p in re.split(r'[\r\n,]+', raw_ex) if p.strip()]
            excludes = [_norm_rel_path(p) for p in raw_ex if _norm_rel_path(p)]
            entry_clean = {
                'id': iid,
                'name': str(it.get('name') or iid).strip(),
                'category': str(it.get('category') or 'tool').strip(),
                'paths': paths,
            }
            if excludes:
                entry_clean['exclude_paths'] = excludes
            clean_items.append(entry_clean)
        raw_pfx = merged.get('version_prefix')
        clean_prefix = '' if raw_pfx is None else str(raw_pfx).strip()
        if '/' in clean_prefix or '\\' in clean_prefix or '..' in clean_prefix or not _RE_VERSION_PREFIX.match(clean_prefix):
            raise ValueError(f'Invalid version_prefix: {clean_prefix!r} (only A-Z, a-z, 0-9, ., _, - allowed)')
        clean_scheme = str(merged.get('version_scheme') or 'auto').strip().lower()
        if clean_scheme not in VALID_VERSION_SCHEMES:
            clean_scheme = 'auto'
        merged['version_prefix'] = clean_prefix
        merged['version_scheme'] = clean_scheme
        merged['items'] = clean_items
        envelope = {
            'schema_version': 1,
            'managed_by': 'azu-workflows',
            'project_name': merged.get('project_name') or self.root.name,
            'target_dir': str(self.root),
            'version_tracking': {
                'version_prefix': clean_prefix,
                'version_scheme': clean_scheme,
                'logs_dir': merged.get('logs_dir', 'logs'),
                'log_layout': merged.get('log_layout', 'nested'),
                'log_filename': merged.get('log_filename', 'update.md'),
                'archive_dir': str(merged.get('archive_dir') or '').strip().strip('/\\'),
                'snapshot_file': merged.get('snapshot_file', DEFAULT_SNAPSHOT_REL),
                'items': clean_items,
            },
            'extensions': merged.get('extensions') if isinstance(merged.get('extensions'), dict) else {},
        }
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return merged

    def upsert_item(self, item: dict) -> dict:
        iid = str(item.get('id') or '').strip()
        if not iid or not re.match(r'^[A-Za-z0-9_.:-]+$', iid):
            raise ValueError('Item ID may only contain alphanumeric characters and _ . : -')
        paths = item.get('paths') or []
        if isinstance(paths, str):
            paths = [p.strip() for p in re.split(r'[\r\n,]+', paths) if p.strip()]
        if not paths:
            raise ValueError('Specify at least one tracked file or directory path')
        cfg = self.load_config()
        raw_ex = item.get('exclude_paths') or []
        if isinstance(raw_ex, str):
            raw_ex = [p.strip() for p in re.split(r'[\r\n,]+', raw_ex) if p.strip()]
        excludes = [_norm_rel_path(p) for p in raw_ex if _norm_rel_path(p)]
        new_entry = {
            'id': iid,
            'name': str(item.get('name') or iid).strip(),
            'category': str(item.get('category') or 'tool').strip(),
            'paths': [_norm_rel_path(p) for p in paths if _norm_rel_path(p)],
        }
        if excludes:
            new_entry['exclude_paths'] = excludes
        items = [x for x in cfg['items'] if x.get('id') != iid]
        items.append(new_entry)
        cfg['items'] = items
        return self.save_config(cfg)

    def delete_item(self, item_id: str) -> dict:
        cfg = self.load_config()
        cfg['items'] = [x for x in cfg['items'] if x.get('id') != item_id]
        return self.save_config(cfg)

    @staticmethod
    def _missing_item_ids(st: dict) -> list[str]:
        return [
            it['id']
            for it in (st.get('items') or [])
            if (it.get('version_info') or {}).get('status') == 'missing'
        ]

    def prune_missing_items(self, item_ids: list[str] | None = None) -> dict:
        st = self.resolve_all()
        missing_ids = self._missing_item_ids(st)
        if item_ids is not None:
            wanted = {str(x).strip() for x in item_ids if str(x).strip()}
            missing_ids = [iid for iid in missing_ids if iid in wanted]
        if missing_ids:
            cfg = self.load_config()
            drop = set(missing_ids)
            cfg['items'] = [x for x in cfg['items'] if x.get('id') not in drop]
            self.save_config(cfg)
        return {'ok': True, 'removed': missing_ids, 'preflight': self.preflight_check()}

    # ---------------- Git + Version Resolution ----------------
    @staticmethod
    def _parse_path_commits(log_out: str) -> dict[str, str]:
        path_commits: dict[str, str] = {}
        cur_c = ''
        for raw in (log_out or '').splitlines():
            ln = raw.strip()
            if not ln:
                continue
            if ln.startswith('__AZU_C__'):
                cur_c = ln[len('__AZU_C__'):].strip()
            elif cur_c:
                norm_ln = _norm_rel_path(ln.strip('"'))
                if norm_ln and norm_ln not in path_commits:
                    path_commits[norm_ln] = cur_c
        return path_commits

    def _ensure_full_path_commits(self, meta: dict) -> dict[str, str]:
        if meta.get('_full_log_loaded'):
            return meta['path_commits']
        meta['_full_log_loaded'] = True
        watch = meta.get('_tracked_paths') or []
        if meta.get('in_git') and watch:
            rc, out, _ = _run_git_full(
                self.root,
                ['log', '--no-renames', '--format=__AZU_C__%H', '--name-only', '--', *watch],
                timeout=15,
            )
            if rc == 0 and out:
                meta['path_commits'] = self._parse_path_commits(out)
        return meta['path_commits']

    def _collect_git_meta(self, cfg: dict, *, use_snapshot_fastpath: bool = False, _pre_tags: list[str] | None = None) -> dict:
        if _pre_tags is not None:
            in_git = True
            all_tags = list(_pre_tags)
        else:
            in_git = bool(_run_git(self.root, ['rev-parse', '--is-inside-work-tree']))
            all_tags = []
            if in_git:
                tags_out = _run_git(self.root, ['tag', '--sort=-version:refname']) or ''
                for ln in tags_out.splitlines():
                    t = ln.strip()
                    if semver_tuple(t) is not None:
                        all_tags.append(t)

        latest_tag = all_tags[0] if all_tags else ''
        dirty_files: set[str] = set()
        path_commits: dict[str, str] = {}
        tracked_paths = _collapse_watch_paths([
            p
            for it in (cfg.get('items') or [])
            for p in (it.get('paths') or [])
        ])

        snap_path = self.root / str(cfg.get('snapshot_file') or DEFAULT_SNAPSHOT_REL)
        snap = {}
        if snap_path.is_file():
            try:
                snap = json.loads(snap_path.read_text(encoding='utf-8-sig'))
            except (OSError, ValueError):
                snap = {}

        snap_rel_tup = semver_tuple(str(snap.get('release_tag') or '')) if isinstance(snap, dict) else None
        latest_tup = semver_tuple(latest_tag) if latest_tag else None
        can_incremental = bool(
            use_snapshot_fastpath
            and in_git
            and tracked_paths
            and latest_tag
            and latest_tup is not None
            and snap_rel_tup is not None
            and snap_rel_tup >= latest_tup
            and isinstance(snap.get('versions'), dict)
        )
        full_log_loaded = False

        if in_git and tracked_paths:
            # Scope git status strictly to tracked paths (avoid -uall scanning media/build trees)
            rc_st, st, _ = _run_git_full(self.root, ['status', '--porcelain', '--', *tracked_paths], timeout=10)
            if rc_st == 0 and st:
                for line in st.splitlines():
                    if len(line) > 3:
                        p = line[3:].strip()
                        if ' -> ' in p:
                            p = p.split(' -> ', 1)[1].strip()
                        dirty_files.add(_norm_rel_path(p.strip('"')))
            if can_incremental:
                rc_log, log_out, _ = _run_git_full(
                    self.root,
                    ['log', '--no-renames', '--format=__AZU_C__%H', '--name-only', f'{latest_tag}..HEAD', '--', *tracked_paths],
                    timeout=10,
                )
                if rc_log == 0:
                    path_commits = self._parse_path_commits(log_out)
                else:
                    can_incremental = False
            if not can_incremental:
                rc_log, log_out, _ = _run_git_full(
                    self.root,
                    ['log', '--no-renames', '--format=__AZU_C__%H', '--name-only', '--', *tracked_paths],
                    timeout=15,
                )
                if rc_log == 0 and log_out:
                    path_commits = self._parse_path_commits(log_out)
                full_log_loaded = True
        else:
            full_log_loaded = True

        log_ver = self.latest_log_version(cfg)
        site_ver = self.read_site_version(cfg) or log_ver or latest_tag
        return {
            'in_git': in_git,
            'dirty_files': dirty_files,
            'latest_tag': latest_tag,
            'all_tags': all_tags,
            'all_tags_set': set(all_tags),
            'archive_dir': self._archive_dir_name(self._logs_root(cfg), cfg),
            'path_commits': path_commits,
            'tags_by_commit': {},
            'snapshot': snap,
            'log_ver': log_ver,
            'site_ver': site_ver,
            '_tracked_paths': tracked_paths,
            '_incremental': can_incremental,
            '_full_log_loaded': full_log_loaded,
        }

    def read_site_version(self, cfg: dict | None = None) -> str:
        vf = self.root / 'version.json'
        if vf.is_file():
            try:
                d = json.loads(vf.read_text(encoding='utf-8-sig'))
                if isinstance(d, dict) and d.get('version'):
                    return str(d['version']).strip()
            except (OSError, ValueError):
                pass
        return ''

    def is_python_project(self) -> bool:
        return (self.root / 'pyproject.toml').is_file() or (self.root / 'setup.py').is_file()

    def effective_version_scheme(self, cfg: dict | None = None) -> str:
        c = cfg or self.load_config()
        scheme = str(c.get('version_scheme') or 'auto').strip().lower()
        if scheme in ('pep440', 'general'):
            return scheme
        return 'pep440' if self.is_python_project() else 'general'

    def read_pyproject_version(self) -> str:
        pp = self.root / 'pyproject.toml'
        if not pp.is_file():
            return ''
        try:
            raw = pp.read_text(encoding='utf-8-sig')
        except OSError:
            return ''
        try:
            import tomllib  # type: ignore
            data = tomllib.loads(raw)
            proj = data.get('project') if isinstance(data, dict) else None
            if isinstance(proj, dict) and isinstance(proj.get('version'), str):
                return proj['version'].strip()
            return ''
        except Exception:
            in_proj = False
            for ln in raw.splitlines():
                s = ln.strip()
                if s.startswith('['):
                    in_proj = (s == '[project]')
                    continue
                if in_proj:
                    m = re.match(r'^version\s*=\s*["\']([^"\']+)["\']', s)
                    if m:
                        return m.group(1).strip()
            return ''

    @staticmethod
    def _is_excluded(rel_path: str, excludes: list[str]) -> bool:
        if not excludes:
            return False
        rp = _norm_rel_path(rel_path)
        name = rp.rsplit('/', 1)[-1]
        for pat in excludes:
            p = _norm_rel_path(pat).rstrip('/')
            if not p:
                continue
            if rp == p or rp.startswith(p + '/') or fnmatch.fnmatch(rp, p) or fnmatch.fnmatch(name, p):
                return True
        return False

    @staticmethod
    def _lookup_snapshot_version(meta: dict, item_id: str) -> str:
        snap_vers = meta['snapshot'].get('versions') if isinstance(meta['snapshot'], dict) else None
        if not isinstance(snap_vers, dict) or item_id not in snap_vers:
            return ''
        sv = snap_vers[item_id]
        return str(sv.get('version') if isinstance(sv, dict) else sv or '').strip()

    def _is_any_path_dirty(self, norm: list[str], excludes: list[str], dirty_files: list[str]) -> bool:
        return any(
            (df == np or df.startswith(np + '/') or (df.endswith('/') and (np + '/').startswith(df)))
            and not self._is_excluded(df, excludes)
            for df in dirty_files
            for np in norm
        )

    def _find_matching_commit(self, norm: list[str], excludes: list[str], path_commits: dict[str, str]) -> str:
        for fp, ch in path_commits.items():
            if any(fp == np or fp.startswith(np + '/') for np in norm) and not self._is_excluded(fp, excludes):
                return ch
        return ''

    def _resolve_incremental_fast_path(self, item_id: str, norm: list[str], excludes: list[str], meta: dict) -> dict | None:
        if self._find_matching_commit(norm, excludes, meta['path_commits']):
            return self._pending_or_dev_result(item_id, meta)
        latest_tag = meta['latest_tag']
        vstr = self._lookup_snapshot_version(meta, item_id)
        sv_tup, lt_tup = semver_tuple(vstr), semver_tuple(latest_tag)
        if vstr and vstr in meta.get('all_tags_set', ()) and sv_tup and lt_tup and sv_tup <= lt_tup:
            return {'id': item_id, 'version': vstr, 'status': 'released', 'latest_tag': latest_tag}
        self._ensure_full_path_commits(meta)
        return None

    def _resolve_one(self, item_id: str, paths: list[str], meta: dict, exclude_paths: list[str] | None = None) -> dict:
        site_ver = meta['site_ver']
        latest_tag = meta['latest_tag']
        if not meta['in_git'] or not paths or not latest_tag:
            vstr = self._lookup_snapshot_version(meta, item_id)
            if vstr:
                return {'id': item_id, 'version': vstr, 'status': 'snapshot', 'latest_tag': latest_tag}
            if not meta['in_git'] or not paths:
                return {'id': item_id, 'version': site_ver or '-', 'status': 'fallback', 'latest_tag': ''}

        norm = [_norm_rel_path(p).rstrip('/') for p in paths if _norm_rel_path(p)]
        if norm and not any((self.root / np).exists() for np in norm):
            return {'id': item_id, 'version': '-', 'status': 'missing', 'latest_tag': latest_tag}
        excludes = exclude_paths or []
        is_dirty = self._is_any_path_dirty(norm, excludes, meta['dirty_files'])

        if not is_dirty and meta.get('_incremental') and not meta.get('_full_log_loaded'):
            fast = self._resolve_incremental_fast_path(item_id, norm, excludes, meta)
            if fast is not None:
                return fast

        last_commit = '' if is_dirty else self._find_matching_commit(norm, excludes, meta['path_commits'])
        if last_commit:
            tcache = meta['tags_by_commit']
            if not meta.get('_tags_map_built'):
                tcache.update(_build_commit_earliest_tag_map(self.root))
                meta['_tags_map_built'] = True
            tcache.setdefault(last_commit, '')
            if tcache[last_commit]:
                return {'id': item_id, 'version': tcache[last_commit], 'status': 'released', 'latest_tag': latest_tag}

        return self._pending_or_dev_result(item_id, meta)

    @staticmethod
    def _pending_or_dev_result(item_id: str, meta: dict) -> dict:
        log_ver = meta['log_ver']
        latest_tag = meta['latest_tag']
        site_ver = meta['site_ver']
        lt = semver_tuple(log_ver)
        tt = semver_tuple(latest_tag)
        if lt and (tt is None or lt > tt):
            return {'id': item_id, 'version': log_ver, 'status': 'pending_release', 'latest_tag': latest_tag}
        base = latest_tag or log_ver or site_ver or '0.0.0'
        return {'id': item_id, 'version': f'{base}-dev', 'status': 'dev', 'latest_tag': latest_tag}

    def resolve_all(self, *, lightweight: bool = False, _pre_tags: list[str] | None = None) -> dict:
        cfg = self.load_config()
        meta = self._collect_git_meta(cfg, use_snapshot_fastpath=True, _pre_tags=_pre_tags)
        items_out = []
        for it in cfg['items']:
            vinfo = self._resolve_one(it['id'], it['paths'], meta, it.get('exclude_paths'))
            missing = [p for p in it['paths'] if not (self.root / p).exists()]
            items_out.append({**it, 'version_info': vinfo, 'missing_paths': missing})
        return {
            'root': str(self.root),
            'config_rel': f'azu-workflows/config/projects/{self.config_path.name}',
            'config': cfg,
            'palette': {} if lightweight else load_discord_tag_palette(),
            'in_git': meta['in_git'],
            'archive_dir': meta['archive_dir'],
            'latest_tag': meta['latest_tag'],
            'all_tags': meta['all_tags'],
            'latest_log_version': meta['log_ver'],
            'site_version': meta['site_ver'],
            'is_python_project': self.is_python_project(),
            'effective_version_scheme': self.effective_version_scheme(cfg),
            'next_versions': {} if lightweight else self.suggest_next_versions(cfg, meta),
            'archive_suggestion': None if lightweight else self._archive_suggestion(cfg),
            'items': items_out,
        }

    def suggest_next_versions(self, cfg: dict | None = None, meta: dict | None = None) -> dict:
        c = cfg or self.load_config()
        has_cfg_pfx = 'version_prefix' in c and c.get('version_prefix') is not None
        pref = str(c.get('version_prefix')) if has_cfg_pfx else 'v'
        cur = (meta or {}).get('log_ver') or (meta or {}).get('latest_tag') or self.latest_log_version(c) or ''
        m = _RE_SEMVER.match(cur.strip()) if cur else None
        if not m:
            return {'current': cur, 'patch': f'{pref}0.0.1', 'minor': f'{pref}0.1.0', 'major': f'{pref}1.0.0'}
        p = pref if has_cfg_pfx else (m.group('pre') or pref)
        maj, mn, pat = int(m.group('maj')), int(m.group('min')), int(m.group('pat'))
        return {
            'current': cur,
            'patch': f'{p}{maj}.{mn}.{pat + 1}',
            'minor': f'{p}{maj}.{mn + 1}.0',
            'major': f'{p}{maj + 1}.0.0',
        }

    def _archive_suggestion(self, cfg: dict | None = None, max_active_series: int = 3) -> dict | None:
        logs = self.list_logs(cfg)
        active_series: list[str] = []
        for l in logs:
            if not l.get('archived'):
                s = l.get('series') or l.get('version')
                if s and s not in active_series:
                    active_series.append(s)
        if len(active_series) > max_active_series:
            return {
                'active_count': len(active_series),
                'suggested_series': active_series[-1],
            }
        return None

    _CONVENTIONAL_RE = re.compile(r'^(?P<ctype>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?\s*:\s*(?P<msg>.+)$')
    _SECTION_ORDER = ('add', 'fix', 'change / update', 'refactor', 'adjust', 'remove', 'notice')
    _TYPE_TO_SECTION = {
        'feat': 'add',
        'feature': 'add',
        'add': 'add',
        'fix': 'fix',
        'bugfix': 'fix',
        'hotfix': 'fix',
        'change': 'change / update',
        'update': 'change / update',
        'mod': 'change / update',
        'refactor': 'refactor',
        'perf': 'adjust',
        'style': 'adjust',
        'adjust': 'adjust',
        'ui': 'adjust',
        'ux': 'adjust',
        'remove': 'remove',
        'revert': 'remove',
        'deprecate': 'remove',
        'delete': 'remove',
        'docs': 'notice',
        'doc': 'notice',
        'chore': 'notice',
        'build': 'notice',
        'ci': 'notice',
        'test': 'notice',
        'tests': 'notice',
        'notice': 'notice',
    }

    @classmethod
    def classify_commit(cls, subject: str) -> tuple[str, str, bool]:
        """Classify a single git commit subject into (section, formatted_item, is_breaking)."""
        raw = str(subject or '').strip()
        m = cls._CONVENTIONAL_RE.match(raw)
        if not m:
            return 'change / update', raw, False
        ctype = m.group('ctype').lower()
        section = cls._TYPE_TO_SECTION.get(ctype)
        if not section:
            return 'change / update', raw, bool(m.group('breaking'))
        scope = (m.group('scope') or '').strip()
        breaking = bool(m.group('breaking'))
        msg = m.group('msg').strip()
        prefix = '[BREAKING] ' if breaking else ''
        if scope:
            return section, f'{prefix}**({scope})** {msg}', breaking
        return section, f'{prefix}{msg}', breaking

    def generate_log_draft(self, *, since_tag: str = '', version: str = '') -> dict:
        st = self.resolve_all()
        base_tag = str(since_tag or st.get('latest_tag') or '').strip()
        commits: list[str] = []
        if st.get('in_git'):
            args = ['log', '--no-merges', '--format=%s', '-n', '50']
            if base_tag:
                args.insert(2, f'{base_tag}..HEAD')
            out = _run_git(self.root, args) or ''
            commits = [ln.strip() for ln in out.splitlines() if ln.strip()]
        changed_items = [
            f"{it['name']} (`{it['id']}`)"
            for it in st.get('items') or []
            if (it.get('version_info') or {}).get('status') in ('dev', 'pending_release')
        ]
        target_ver = version or (st.get('next_versions') or {}).get('patch') or 'v0.0.1'

        grouped: dict[str, list[str]] = {sec: [] for sec in self._SECTION_ORDER}
        has_breaking = False
        for c_msg in commits:
            sec, text, is_brk = self.classify_commit(c_msg)
            if is_brk:
                has_breaking = True
            grouped[sec].append(text)
        if changed_items:
            grouped['notice'].append('Changed modules: ' + ', '.join(changed_items))

        if has_breaking:
            tag = 'MAJOR'
        elif grouped['add']:
            tag = 'NEW'
        elif grouped['fix'] and not any(grouped[s] for s in ('change / update', 'refactor', 'remove')):
            tag = 'FIX'
        else:
            tag = 'UPDATED'

        lines = [f'# [{tag}] {target_ver}']
        active_groups: dict[str, int] = {}
        for sec in self._SECTION_ORDER:
            entries = grouped[sec]
            if not entries:
                continue
            active_groups[sec] = len(entries)
            lines.extend(['', f'## {sec}', ''])
            for i, entry in enumerate(entries, 1):
                lines.append(f'{i}. {entry}')

        if not active_groups:
            lines.extend(['', '## add', '', '1. (No new commits detected; describe your changes here)'])

        return {
            'since_tag': base_tag,
            'commit_count': len(commits),
            'changed_items': changed_items,
            'groups': active_groups,
            'markdown': '\n'.join(lines) + '\n',
        }

    def list_build_actions(self, cfg: dict | None = None) -> list[dict]:
        """Discover repo build hooks from `.azu_versions.json` (`extensions.build_actions`) or `tools/hub_config.json`."""
        cfg = cfg if isinstance(cfg, dict) else self.load_config()
        ext = cfg.get('extensions') if isinstance(cfg.get('extensions'), dict) else {}
        raw_actions = ext.get('build_actions') if isinstance(ext.get('build_actions'), list) else []
        out: list[dict] = []
        seen: set[str] = set()

        def _add(entry, source: str) -> None:
            norm = _normalize_build_action(entry, self.root, source)
            if norm and norm['id'] not in seen:
                seen.add(norm['id'])
                out.append(norm)

        for entry in raw_actions:
            _add(entry, 'extensions')
        hub_cfg_path = next((p for p in (self.root / '.azuworkflows' / 'hub_config.json', self.root / 'tools' / 'hub_config.json') if p.is_file()), self.root / 'tools' / 'hub_config.json')
        if not out and hub_cfg_path.is_file():
            try:
                hub_raw = json.loads(hub_cfg_path.read_text(encoding='utf-8-sig'))
            except (OSError, ValueError):
                hub_raw = {}
            for task in (hub_raw.get('tasks') or []):
                if isinstance(task, dict) and (task.get('vls_expose') is True or str(task.get('id') or '').strip() == 'build'):
                    _add(task, 'hub_config')
        ci_script = Path(__file__).resolve().parents[1] / 'local_ci_check.py'
        if 'local_ci_dry_run' not in seen and ci_script.is_file():
            out.append({
                'id': 'local_ci_dry_run',
                'label': '本機預跑 CI 檢查',
                'description': '依序執行文字編碼檢查、倉庫安全守衛與專案測試套件（即時輸出）',
                'cmd': [str(ci_script), str(self.root)],
                'source': 'builtin',
                'env_key': '',
                'default_mode': '',
                'modes': [],
            })
        return out

    def _prepare_build_action(self, action_id: str, mode: str) -> tuple[dict, str, list[str], dict]:
        aid = str(action_id or '').strip()
        actions = {a['id']: a for a in self.list_build_actions()}
        action = actions.get(aid)
        if action is None:
            raise ValueError(f'Unknown or unavailable build action: {aid}')
        chosen_mode = str(mode or '').strip() or action.get('default_mode', '')
        allowed_modes = {m['value'] for m in (action.get('modes') or [])}
        if allowed_modes and chosen_mode and chosen_mode not in allowed_modes:
            raise ValueError(f'Invalid build mode: {chosen_mode}')
        env = os.environ.copy()
        env['PYTHONUTF8'] = '1'
        env['PYTHONIOENCODING'] = 'utf-8'
        if action.get('env_key') and chosen_mode:
            env[action['env_key']] = chosen_mode
        full_cmd = [sys.executable, '-u', *action['cmd']]
        return action, chosen_mode, full_cmd, env

    def start_build_action(self, action_id: str, *, mode: str = '', timeout: int = 300) -> dict:
        """Start a whitelisted build hook asynchronously and stream combined stdout/stderr into a pollable job."""
        action, chosen_mode, full_cmd, env = self._prepare_build_action(action_id, mode)
        jid = secrets.token_hex(8)
        cmd_str = ' '.join([Path(sys.executable).name, *action['cmd']])
        job = {
            't0': time.monotonic(),
            'done': False,
            'ok': False,
            'action_id': action['id'],
            'label': action['label'],
            'mode': chosen_mode,
            'returncode': None,
            'duration_sec': 0.0,
            'command': cmd_str,
            'chunks': deque(maxlen=600),
            'cancelled': False,
            'proc': None,
        }
        with _BUILD_JOBS_LOCK:
            _prune_build_jobs()
            _BUILD_JOBS[jid] = job

        def _worker() -> None:
            rc = 1
            timed_out = threading.Event()
            timer = None
            proc = None
            try:
                proc = subprocess.Popen(
                    full_cmd,
                    cwd=str(self.root),
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    bufsize=1,
                )
                with _BUILD_JOBS_LOCK:
                    job['proc'] = proc
                def _on_timeout() -> None:
                    timed_out.set()
                    try:
                        proc.kill()
                    except OSError:
                        pass
                timer = threading.Timer(max(10, int(timeout)), _on_timeout)
                timer.daemon = True
                timer.start()
                assert proc.stdout is not None
                for line in proc.stdout:
                    with _BUILD_JOBS_LOCK:
                        job['chunks'].append(line)
                rc = int(proc.wait())
                if timed_out.is_set():
                    with _BUILD_JOBS_LOCK:
                        job['chunks'].append(f'\n[TIMEOUT] Build timed out after {timeout}s.\n')
                    rc = 124
            except Exception as exc:
                with _BUILD_JOBS_LOCK:
                    job['chunks'].append(f'\n[ERROR] {exc}\n')
                rc = 1
            finally:
                if timer is not None:
                    timer.cancel()
                if proc is not None and proc.stdout is not None:
                    try:
                        proc.stdout.close()
                    except OSError:
                        pass
                clear_version_cache()
                with _BUILD_JOBS_LOCK:
                    if job.get('cancelled') and rc == 0:
                        rc = 130
                    job['proc'] = None
                    job['returncode'] = rc
                    job['ok'] = (rc == 0) and (not job.get('cancelled'))
                    job['duration_sec'] = round(time.monotonic() - job['t0'], 2)
                    job['done'] = True

        threading.Thread(target=_worker, daemon=True).start()
        return {
            'ok': True,
            'job_id': jid,
            'action_id': action['id'],
            'label': action['label'],
            'mode': chosen_mode,
            'command': cmd_str,
        }

    def run_build_action(self, action_id: str, *, mode: str = '', timeout: int = 300) -> dict:
        """Execute a whitelisted build hook declared by the target repository."""
        action, chosen_mode, full_cmd, env = self._prepare_build_action(action_id, mode)
        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                full_cmd,
                cwd=str(self.root),
                env=env,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=max(10, int(timeout)),
            )
            rc = int(proc.returncode)
            stdout_s = (proc.stdout or '')[-32000:]
            stderr_s = (proc.stderr or '')[-16000:]
        except subprocess.TimeoutExpired as exc:
            rc = 124
            stdout_s = (exc.stdout.decode('utf-8', 'replace') if isinstance(exc.stdout, bytes) else (exc.stdout or ''))[-32000:]
            stderr_s = f'Build timed out after {timeout}s.'
        elapsed = round(time.monotonic() - t0, 2)
        clear_version_cache()
        return {
            'ok': rc == 0,
            'action_id': action['id'],
            'label': action['label'],
            'mode': chosen_mode,
            'returncode': rc,
            'duration_sec': elapsed,
            'command': ' '.join([Path(sys.executable).name, *action['cmd']]),
            'stdout': stdout_s,
            'stderr': stderr_s,
        }


    def _detect_draft_release_hint(self) -> bool | None:
        wf_dir = self.root / '.github' / 'workflows'
        if not wf_dir.is_dir():
            return None
        for p in sorted(wf_dir.glob('*.yml')) + sorted(wf_dir.glob('*.yaml')):
            try:
                txt = p.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            if 'reusable-log-release' in txt:
                if re.search(r'^\s*draft:\s*true\b', txt, re.M):
                    return True
                if re.search(r'^\s*draft:\s*false\b', txt, re.M):
                    return False
        return None

    def _build_preflight_summary(
        self,
        st: dict,
        cfg: dict,
        latest_log: str,
        site_ver: str,
        snap_tag: str,
        snap_synced: bool,
        dirty_lines: list[str],
        latest_detail: dict,
        duplicate_release: bool = False,
        duplicate_release_tag: str = '',
    ) -> dict:
        branch = (_run_git(self.root, ['rev-parse', '--abbrev-ref', 'HEAD']) or '').strip() if st['in_git'] else ''
        upstream = (_run_git(self.root, ['rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}']) or '').strip() if st['in_git'] else ''
        ahead_count = 0
        if st['in_git'] and upstream:
            cnt_txt = (_run_git(self.root, ['rev-list', '--count', f'{upstream}..HEAD']) or '').strip()
            ahead_count = int(cnt_txt) if cnt_txt.isdigit() else 0
        dirty_files = [
            {
                'status': (ln[:2].strip() or 'M'),
                'path': ln[3:].strip(),
                'staged': bool(len(ln) >= 2 and ln[0] not in (' ', '?')),
                'untracked': bool(ln[:2] == '??'),
            }
            for ln in dirty_lines[:200]
        ]
        desc = str(latest_detail.get('description') or '').strip()
        suggested_msg = f'chore(release): {latest_log}' if latest_log else 'chore: update release logs'
        if desc and latest_log:
            suggested_msg = f'{suggested_msg} - {desc}'
        has_vjson = (self.root / 'version.json').is_file()
        ver_synced = (not latest_log or not site_ver) or (latest_log.lstrip('vVuU') == site_ver.lstrip('vVuU'))
        local_tags: list[str] = []
        if st['in_git']:
            t_raw = _run_git(self.root, ['tag', '--sort=-v:refname']) or ''
            local_tags = [t.strip() for t in t_raw.splitlines() if t.strip()][:15]
        return {
            'latest_log': latest_log,
            'latest_local_tag': local_tags[0] if local_tags else '',
            'local_tags': local_tags,
            'changelog_exists': (self.root / 'CHANGELOG.md').is_file(),
            'site_version': site_ver,
            'has_version_json': has_vjson,
            'version_synced': ver_synced,
            'duplicate_release': bool(duplicate_release),
            'duplicate_release_tag': duplicate_release_tag,
            'latest_hidden': bool(latest_detail.get('hidden')),
            'latest_description': desc,
            'snapshot_file': str(cfg.get('snapshot_file') or DEFAULT_SNAPSHOT_REL),
            'snapshot_tag': snap_tag,
            'snapshot_synced': snap_synced,
            'has_items': bool(st.get('items')),
            'in_git': bool(st['in_git']),
            'branch': branch,
            'upstream': upstream,
            'ahead_count': ahead_count,
            'dirty_count': len(dirty_lines),
            'dirty_files': dirty_files,
            'suggested_commit_msg': suggested_msg,
            'build_actions': [
                {'id': a.get('id'), 'label': a.get('label'), 'modes': a.get('modes') or []}
                for a in self.list_build_actions(cfg)
            ],
            'draft_release_hint': self._detect_draft_release_hint(),
        }

    def _preflight_check_snapshot(self, cfg: dict, has_items: bool, latest_log: str) -> tuple[dict | None, str, bool]:
        if not has_items:
            return None, '', True
        snap_path = self.root / str(cfg.get('snapshot_file') or DEFAULT_SNAPSHOT_REL)
        if not snap_path.is_file():
            return (
                {'level': 'warn', 'title': 'Version snapshot not generated yet', 'detail': f'Generate {snap_path.relative_to(self.root).as_posix()} before release'},
                '',
                False,
            )
        try:
            snap_data = json.loads(snap_path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            return {'level': 'error', 'title': 'Version snapshot JSON is invalid', 'detail': str(snap_path.name)}, '', False
        snap_tag = str(snap_data.get('release_tag') or snap_data.get('site_version') or '')
        if latest_log and snap_tag != latest_log:
            return (
                {'level': 'warn', 'title': 'Version snapshot behind latest log', 'detail': f'snapshot={snap_tag or "-"}, latest_log={latest_log}'},
                snap_tag,
                False,
            )
        return {'level': 'ok', 'title': 'Version snapshot in sync', 'detail': snap_tag or 'OK'}, snap_tag, True

    def _preflight_check_latest_log_tag(self, latest_log: str) -> tuple[dict | None, dict]:
        latest_detail: dict = {}
        if not latest_log:
            return None, latest_detail
        try:
            log_data = self.read_log(latest_log)
            latest_detail = dict(log_data.get('detail') or {})
            tag = (log_data.get('discord_preview') or {}).get('tag') or ''
            palette = load_discord_tag_palette()
            if tag in palette:
                return {'level': 'ok', 'title': f'Latest log tag [{tag}] valid', 'detail': f'{latest_log} color {palette[tag]}'}, latest_detail
            return {'level': 'warn', 'title': f'Latest log tag [{tag}] not in palette', 'detail': 'Default accent color will be used'}, latest_detail
        except (OSError, ValueError, KeyError, TypeError):
            return None, latest_detail

    def _preflight_check_secrets(self) -> tuple[dict | None, dict]:
        sec_audit = audit_workflow_secrets(self.root)
        if not sec_audit['required']:
            return None, sec_audit
        if not sec_audit['gh_available']:
            return {'level': 'ok', 'title': 'Required workflow secrets detected', 'detail': ', '.join(sec_audit['required'])}, sec_audit
        if sec_audit['missing']:
            return {'level': 'warn', 'title': 'Missing GitHub Actions secret(s)', 'detail': ', '.join(sec_audit['missing'])}, sec_audit
        if sec_audit['stale']:
            stale_txt = ', '.join(f"{s['name']} ({s['age_days']}d)" for s in sec_audit['stale'])
            return {'level': 'warn', 'title': 'GitHub secret(s) nearing PAT expiry (>300d)', 'detail': stale_txt}, sec_audit
        return {'level': 'ok', 'title': 'GitHub Actions secrets verified', 'detail': ', '.join(sec_audit['configured'])}, sec_audit

    def _preflight_check_duplicate_tag(self, in_git: bool, latest_log: str) -> tuple[dict | None, bool, str]:
        if not (in_git and latest_log):
            return None, False, ''
        tag_candidates = [latest_log]
        if not latest_log.startswith(('v', 'V')):
            tag_candidates.append('v' + latest_log)
        existing_tags = [t.strip() for t in (_run_git(self.root, ['tag', '-l', *tag_candidates]) or '').splitlines() if t.strip()]
        if existing_tags:
            dup_tag = existing_tags[0]
            return (
                {
                    'level': 'warn',
                    'title': 'Duplicate release tag detected',
                    'detail': f'Tag {dup_tag} already exists; create a new version log before releasing again',
                },
                True,
                dup_tag,
            )
        return {'level': 'ok', 'title': 'No duplicate release tag', 'detail': f'{latest_log} is not tagged yet'}, False, ''

    def _preflight_check_pep440(self, cfg: dict, latest_log: str) -> dict | None:
        if not latest_log or self.effective_version_scheme(cfg) != 'pep440':
            return None
        pfx = str(cfg.get('version_prefix') or '')
        info = inspect_version_pep440(latest_log, tag_prefix=pfx)
        if not info['valid_pep440']:
            return {
                'level': 'warn',
                'title': 'Latest log version is not PyPI PEP 440 compatible',
                'detail': info['error'] or f'{latest_log} cannot normalize to PEP 440',
            }
        pyproj_ver = self.read_pyproject_version()
        if pyproj_ver:
            pyproj_info = inspect_version_pep440(pyproj_ver, tag_prefix=pfx)
            if pyproj_info['valid_pep440'] and pyproj_info['pep440'] != info['pep440']:
                return {
                    'level': 'warn',
                    'title': 'pyproject.toml version out of sync with latest log',
                    'detail': f"pyproject.toml={pyproj_ver}, latest_log={latest_log} (PEP 440: {info['pep440']})",
                }
            return {
                'level': 'ok',
                'title': 'PyPI PEP 440 & pyproject.toml in sync',
                'detail': f"{latest_log} -> {info['pep440']}",
            }
        return {
            'level': 'ok',
            'title': 'Latest log version is PyPI PEP 440 compatible',
            'detail': f"{latest_log} -> {info['pep440']}",
        }

    def preflight_check(self) -> dict:
        st = self.resolve_all()
        cfg = st['config']
        checks: list[dict] = []
        dirty_lines: list[str] = []

        # 1. Working tree cleanliness
        if st['in_git']:
            dirty = _run_git(self.root, ['status', '--porcelain']) or ''
            dirty_lines = [ln for ln in dirty.splitlines() if ln.strip()]
            checks.append(
                {'level': 'warn', 'title': 'Uncommitted working tree changes', 'detail': f'{len(dirty_lines)} file(s) not committed'}
                if dirty_lines
                else {'level': 'ok', 'title': 'Git working tree clean', 'detail': 'No uncommitted changes'}
            )

        # 2. Version sync check (latest log vs version.json / pyproject.toml)
        latest_log = st.get('latest_log_version') or ''
        site_ver = self.read_site_version(cfg)
        if latest_log and site_ver:
            checks.append(
                {'level': 'ok', 'title': 'version.json matches latest log', 'detail': site_ver}
                if latest_log.lstrip('vVuU') == site_ver.lstrip('vVuU')
                else {'level': 'warn', 'title': 'version.json out of sync with latest log', 'detail': f'version.json={site_ver}, latest_log={latest_log}'}
            )

        # 3–8. PEP 440 / PyPI check, snapshot, log tag, tracked paths, workflow secrets & duplicate tag guard
        pep440_chk = self._preflight_check_pep440(cfg, latest_log)
        snap_chk, snap_tag, snap_synced = self._preflight_check_snapshot(cfg, bool(st.get('items')), latest_log)
        tag_chk, latest_detail = self._preflight_check_latest_log_tag(latest_log)
        missing_items = self._missing_item_ids(st)
        missing_chk = {'level': 'error', 'title': 'Tracked item path missing', 'detail': ', '.join(missing_items)} if missing_items else None
        sec_chk, sec_audit = self._preflight_check_secrets()
        dup_chk, duplicate_release, duplicate_release_tag = self._preflight_check_duplicate_tag(bool(st['in_git']), latest_log)
        for chk in (pep440_chk, snap_chk, tag_chk, missing_chk, sec_chk, dup_chk):
            if chk is not None:
                checks.append(chk)

        has_err = any(c['level'] == 'error' for c in checks)
        has_warn = any(c['level'] == 'warn' for c in checks)
        summary = self._build_preflight_summary(
            st, cfg, latest_log, site_ver, snap_tag, snap_synced, dirty_lines, latest_detail,
            duplicate_release=duplicate_release,
            duplicate_release_tag=duplicate_release_tag,
        )
        return {
            'ok': not has_err,
            'status': 'error' if has_err else ('warn' if has_warn else 'ok'),
            'checks': checks,
            'summary': summary,
            'secrets_audit': sec_audit,
        }

    def unhide_latest_log(self, version: str = '') -> dict:
        st = self.resolve_all()
        target = str(version or st.get('latest_log_version') or '').strip()
        if not target:
            raise ValueError('No release log found')
        log_data = self.read_log(target)
        detail = dict(log_data.get('detail') or {})
        detail['hidden'] = False
        self.save_log(target, str(log_data.get('markdown') or ''), detail)
        return {'ok': True, 'version': target, 'preflight': self.preflight_check()}

    def sync_site_version(self, version: str = '') -> dict:
        st = self.resolve_all()
        target = str(version or st.get('latest_log_version') or '').strip()
        if not target:
            raise ValueError('No target version available')
        vf = self.root / 'version.json'
        if not vf.is_file():
            raise FileNotFoundError('version.json not found')
        data = json.loads(vf.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError('version.json must be a JSON object')
        data['version'] = target
        vf.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return {'ok': True, 'version': target, 'preflight': self.preflight_check()}

    def _resolve_repo_rel_path(self, rel_path: str) -> tuple[str, Path]:
        clean = re.sub(r'^(?:\./)+', '', str(rel_path or '').strip().replace('\\', '/'))
        if not clean:
            raise ValueError('File path is required')
        full = (self.root / clean).resolve()
        try:
            full.relative_to(self.root.resolve())
        except ValueError as exc:
            raise ValueError(f'Path escapes repository root: {clean}') from exc
        return clean, full

    def git_file_diff(self, rel_path: str) -> dict:
        clean, full = self._resolve_repo_rel_path(rel_path)
        try:
            from tools import git_workbench as _gwb
            res = _gwb.git_working_file_diff(self.root, clean)
            if isinstance(res, dict) and res.get('ok'):
                return {
                    'ok': True,
                    'path': clean,
                    'diff': str(res.get('diff') or '')[:32000],
                    'file_diffs': res.get('file_diffs') or [],
                }
        except (ImportError, OSError):
            res = None
        _, out, _ = _run_git_full(self.root, ['diff', '--', clean], timeout=15)
        diff_txt = out
        if not diff_txt.strip():
            rc_c, out_c, _ = _run_git_full(self.root, ['diff', '--cached', '--', clean], timeout=15)
            if rc_c == 0 and out_c.strip():
                diff_txt = out_c
        if not diff_txt.strip() and full.is_file():
            try:
                raw = full.read_bytes()[:16384]
                if b'\x00' in raw:
                    diff_txt = '[Binary file]'
                else:
                    diff_txt = raw.decode('utf-8', errors='replace')
            except OSError as exc:
                diff_txt = f'[Unable to read file: {exc}]'
        return {'ok': True, 'path': clean, 'diff': diff_txt[:32000]}

    def git_stage_file(self, rel_path: str, unstage: bool = False) -> dict:
        """Stage or unstage a single file inside the repository."""
        try:
            clean, _ = self._resolve_repo_rel_path(rel_path)
        except ValueError as exc:
            return {'ok': False, 'error': str(exc)}
        if unstage:
            rc, out, err = _run_git_full(self.root, ['restore', '--staged', '--', clean], timeout=15)
            if rc != 0:
                rc, out, err = _run_git_full(self.root, ['reset', 'HEAD', '--', clean], timeout=15)
        else:
            rc, out, err = _run_git_full(self.root, ['add', '--', clean], timeout=15)
        if rc != 0:
            return {'ok': False, 'error': (err or out or 'git stage/unstage failed').strip()}
        return {
            'ok': True,
            'path': clean,
            'staged': not unstage,
            'preflight': self.preflight_check(),
        }

    def _finalize_vls_discard_backup(self, *, keep: int = 20) -> None:
        """Ensure .azu-backups/ is gitignored and prune old vls_discard snapshots."""
        try:
            tools_dir = str(WF_ROOT / 'tools')
            if tools_dir not in sys.path:
                sys.path.insert(0, tools_dir)
            import tool_runtime as _tr  # type: ignore
            _tr.finalize_azu_backup(self.root, r'^\d{8}_\d{6}(?:_\d+)?$', keep=keep, subdir='vls_discard')
            return
        except ImportError:
            pass
        if (self.root / '.git').exists():
            gi = self.root / '.gitignore'
            try:
                existing = gi.read_text(encoding='utf-8', errors='ignore') if gi.is_file() else ''
                if '.azu-backups/' not in {ln.strip() for ln in existing.splitlines()}:
                    sep = '' if (not existing or existing.endswith('\n')) else '\n'
                    gi.write_text(existing + sep + '.azu-backups/\n', encoding='utf-8')
            except OSError:
                pass
        discard_root = self.root / '.azu-backups' / 'vls_discard'
        if discard_root.is_dir():
            pat = re.compile(r'^\d{8}_\d{6}(?:_\d+)?$')
            snaps = sorted((p for p in discard_root.iterdir() if p.is_dir() and pat.match(p.name)), key=lambda p: p.name, reverse=True)
            for stale in snaps[max(1, int(keep)):]:
                shutil.rmtree(stale, ignore_errors=True)

    def git_apply_file_text(self, rel_path: str, content: str) -> dict:
        """Apply partially reverted text to a working-tree file after backing up to .azu-backups/vls_discard/."""
        try:
            clean, full = self._resolve_repo_rel_path(rel_path)
        except ValueError as exc:
            return {'ok': False, 'error': str(exc)}
        backup_rel = ''
        if full.is_file():
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            b_dest = self.root / '.azu-backups' / 'vls_discard' / stamp / clean
            b_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(full, b_dest)
            backup_rel = str(b_dest.relative_to(self.root)).replace('\\', '/')
            self._finalize_vls_discard_backup()
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(str(content if content is not None else ''), encoding='utf-8', newline='')
        return {
            'ok': True,
            'path': clean,
            'backup_rel': backup_rel,
            'preflight': self.preflight_check(),
        }

    def git_discard_files(self, paths: list[str]) -> dict:
        """Safely discard uncommitted changes for one or more files after backing up to .azu-backups/vls_discard/."""
        clean_list = []
        for raw_p in (paths or []):
            p = re.sub(r'^(?:\./)+', '', str(raw_p or '').strip().replace('\\', '/'))
            if p and p not in clean_list:
                clean_list.append(p)
        if not clean_list:
            return {'ok': False, 'error': 'No file paths provided.'}
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        done: list[str] = []
        backups: list[str] = []
        for raw_rel in clean_list:
            try:
                rel, full = self._resolve_repo_rel_path(raw_rel)
            except ValueError as exc:
                return {'ok': False, 'error': str(exc), 'paths': done, 'backups': backups}
            if full.is_file():
                b_dest = self.root / '.azu-backups' / 'vls_discard' / stamp / rel
                b_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(full, b_dest)
                backups.append(str(b_dest.relative_to(self.root)).replace('\\', '/'))
            rc_head, _, _ = _run_git_full(self.root, ['cat-file', '-e', f'HEAD:{rel}'], timeout=15)
            if rc_head == 0:
                rc, out, err = _run_git_full(self.root, ['checkout', 'HEAD', '--', rel], timeout=15)
                if rc != 0:
                    return {
                        'ok': False,
                        'error': (err or out or f'git checkout HEAD failed: {rel}').strip(),
                        'paths': done,
                        'backups': backups,
                    }
            else:
                _run_git_full(self.root, ['rm', '--cached', '--ignore-unmatch', '--', rel], timeout=15)
                if full.is_file():
                    full.unlink()
            done.append(rel)
        if backups:
            self._finalize_vls_discard_backup()
        return {
            'ok': True,
            'count': len(done),
            'paths': done,
            'backups': backups,
            'preflight': self.preflight_check(),
        }

    def _list_dirty_paths_for_guard(self) -> list[str]:
        raw = _run_git(self.root, ['status', '--porcelain=v1', '-uall', '-z'])
        if not raw:
            return []
        paths: list[str] = []
        tokens = raw.split('\x00')
        idx = 0
        while idx < len(tokens):
            entry = tokens[idx]
            idx += 1
            if len(entry) < 4:
                continue
            code = entry[:2]
            rel = entry[3:].replace('\\', '/')
            if code[0] in ('R', 'C') or code[1] in ('R', 'C'):
                idx += 1
            if code.strip() == 'D':
                continue
            if rel and (self.root / rel).is_file():
                paths.append(rel)
        return sorted(set(paths))

    def _run_commit_guard(self, paths: list[str]) -> dict | None:
        if not paths:
            return None
        try:
            wf_tools = str(Path(__file__).resolve().parents[2] / 'tools')
            if wf_tools not in sys.path:
                sys.path.insert(0, wf_tools)
            import repo_guard  # noqa: E402
        except ImportError:
            return None
        return repo_guard.scan_repository(self.root, only_paths=paths, use_config=True)

    def git_commit_all(
        self,
        message: str,
        *,
        paths: list[str] | None = None,
        run_guard: bool = True,
        staged_only: bool = False,
    ) -> dict:
        msg = str(message or '').strip()
        if not msg:
            raise ValueError('Commit message is required')
        clean_paths = [
            str(x).strip().replace('\\', '/')
            for x in (paths or [])
            if str(x).strip()
        ]
        if paths is not None and not clean_paths:
            raise ValueError('Select at least one file to commit')
        if run_guard:
            guard_targets = clean_paths if clean_paths else self._list_dirty_paths_for_guard()
            g_rep = self._run_commit_guard(guard_targets)
            if g_rep and g_rep.get('ok') and int((g_rep.get('summary') or {}).get('error') or 0) > 0:
                errs = [f for f in (g_rep.get('findings') or []) if f.get('severity') == 'error']
                lines = [f"[{f.get('code')}] {f.get('rel_path')}: {f.get('detail')}" for f in errs[:12]]
                return {
                    'ok': False,
                    'blocked_by_guard': True,
                    'guard_findings': errs[:20],
                    'stdout': '',
                    'stderr': 'Blocked by Repo Guard:\n' + '\n'.join(lines),
                    'preflight': self.preflight_check(),
                }
        if not staged_only:
            add_cmd = ['add', '--', *clean_paths] if clean_paths else ['add', '-A']
            rc_add, out_add, err_add = _run_git_full(self.root, add_cmd, timeout=30)
            if rc_add != 0:
                return {'ok': False, 'stdout': out_add, 'stderr': err_add or 'git add failed', 'preflight': self.preflight_check()}
        commit_cmd = ['commit', '--only', '-m', msg, '--', *clean_paths] if (clean_paths and not staged_only) else ['commit', '-m', msg]
        rc, out, err = _run_git_full(self.root, commit_cmd, timeout=30)
        commit_hash = (_run_git(self.root, ['rev-parse', '--short', 'HEAD']) or '').strip() if rc == 0 else ''
        return {
            'ok': rc == 0,
            'commit_hash': commit_hash,
            'stdout': out.strip(),
            'stderr': err.strip(),
            'preflight': self.preflight_check(),
        }

    def git_tag_create(self, tag: str, message: str = '', *, push: bool = False) -> dict:
        t = str(tag or '').strip()
        if not t or any(ch.isspace() for ch in t):
            raise ValueError('Invalid tag name')
        rc_chk, _, _ = _run_git_full(self.root, ['check-ref-format', f'refs/tags/{t}'], timeout=10)
        if rc_chk != 0:
            raise ValueError(f'Invalid Git tag format: {t}')
        msg = str(message or '').strip() or f'Release {t}'
        rc, out, err = _run_git_full(self.root, ['tag', '-a', t, '-m', msg], timeout=15)
        if rc != 0:
            return {'ok': False, 'tag': t, 'stdout': out.strip(), 'stderr': err.strip(), 'preflight': self.preflight_check()}
        pushed = False
        if push:
            rc_p, out_p, err_p = _run_git_full(self.root, ['push', 'origin', t], timeout=60)
            pushed = rc_p == 0
            out = (out + '\n' + out_p).strip()
            err = (err + '\n' + err_p).strip()
            if rc_p != 0:
                return {'ok': False, 'tag': t, 'pushed': False, 'stdout': out, 'stderr': err, 'preflight': self.preflight_check()}
        return {'ok': True, 'tag': t, 'pushed': pushed, 'stdout': out.strip(), 'stderr': err.strip(), 'preflight': self.preflight_check()}

    def git_tag_delete(self, tag: str, *, remote: bool = False) -> dict:
        t = str(tag or '').strip()
        if not t or any(ch.isspace() for ch in t):
            raise ValueError('Invalid tag name')
        rc, out, err = _run_git_full(self.root, ['tag', '-d', t], timeout=15)
        remote_deleted = False
        if remote:
            rc_r, out_r, err_r = _run_git_full(self.root, ['push', 'origin', f':refs/tags/{t}'], timeout=60)
            remote_deleted = rc_r == 0
            out = (out + '\n' + out_r).strip()
            err = (err + '\n' + err_r).strip()
            ok = (rc == 0 or remote_deleted) and rc_r == 0
        else:
            ok = rc == 0
        return {
            'ok': ok,
            'tag': t,
            'remote_deleted': remote_deleted,
            'stdout': out.strip(),
            'stderr': err.strip(),
            'preflight': self.preflight_check(),
        }

    def generate_changelog(self) -> dict:
        scripts_dir = str(Path(__file__).resolve().parents[1])
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import build_changelog  # noqa: E402
        cfg = self.load_config()
        ldir = self._logs_root(cfg)
        res = build_changelog.write_changelog(self.root, logs_dir=str(ldir), output='CHANGELOG.md')
        return {**res, 'preflight': self.preflight_check()}

    def git_push_current(self) -> dict:
        branch = (_run_git(self.root, ['rev-parse', '--abbrev-ref', 'HEAD']) or '').strip()
        if not branch or branch == 'HEAD':
            raise ValueError('Cannot push from detached HEAD')
        upstream = (_run_git(self.root, ['rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}']) or '').strip()
        args = ['push'] if upstream else ['push', '-u', 'origin', branch]
        rc, out, err = _run_git_full(self.root, args, timeout=60)
        return {
            'ok': rc == 0,
            'branch': branch,
            'upstream': upstream or f'origin/{branch}',
            'stdout': out.strip(),
            'stderr': err.strip(),
            'preflight': self.preflight_check(),
        }

    def git_fetch_remote(self) -> dict:
        """Silently fetch remote refs/tags (prune) for fresh git status on load/reload."""
        in_git = bool(_run_git(self.root, ['rev-parse', '--is-inside-work-tree']))
        if not in_git:
            return {'ok': True, 'fetched': False, 'changed': False, 'reason': 'not_git'}
        remotes = [r.strip() for r in (_run_git(self.root, ['remote']) or '').splitlines() if r.strip()]
        if not remotes:
            return {'ok': True, 'fetched': False, 'changed': False, 'reason': 'no_remote'}
        before_refs = _run_git(self.root, ['for-each-ref', '--format=%(refname) %(objectname)', 'refs/remotes', 'refs/tags']) or ''
        rc, _out, err = _run_git_full(self.root, ['fetch', '--prune', '--tags'], timeout=15)
        if rc != 0:
            return {'ok': False, 'fetched': False, 'changed': False, 'stderr': err.strip()[:300]}
        after_refs = _run_git(self.root, ['for-each-ref', '--format=%(refname) %(objectname)', 'refs/remotes', 'refs/tags']) or ''
        return {
            'ok': True,
            'fetched': True,
            'changed': after_refs != before_refs,
        }

    def write_snapshot(self, *, release_tag: str = '', _state: dict | None = None) -> dict:
        state = _state if _state is not None else self.resolve_all()
        cfg = state['config']
        rel_tag = str(release_tag or '').strip()
        versions = {}
        for it in state['items']:
            vi = it['version_info']
            if rel_tag and vi['status'] in ('dev', 'pending_release', 'fallback'):
                versions[it['id']] = rel_tag
            else:
                versions[it['id']] = vi['version']
        out_rel = str(cfg.get('snapshot_file') or DEFAULT_SNAPSHOT_REL)
        out_path = self.root / out_rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            'schema_version': 1,
            'site_version': rel_tag or state['site_version'],
            'release_tag': rel_tag or state['latest_tag'] or state['site_version'],
            'versions': versions,
        }
        rendered = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
        if not (out_path.is_file() and out_path.read_text(encoding='utf-8') == rendered):
            out_path.write_text(rendered, encoding='utf-8')
        return {'path': out_rel, 'count': len(versions), 'payload': payload}

    # ---------------- Release Logs (nested / folder / file) ----------------
    def _logs_root(self, cfg: dict | None = None) -> Path:
        c = cfg or self.load_config()
        return self.root / str(c.get('logs_dir') or 'logs')

    def _is_archive_container(self, p: Path, configured_name: str = '') -> bool:
        """Check whether a directory is an archive container (configured, common name, or non-version dir holding version dirs)."""
        if not p.is_dir() or p.name.startswith('.') or p.name == '_template':
            return False
        if semver_tuple(p.name) is not None or _RE_MINOR_SERIES.match(p.name):
            return False
        if configured_name and p.name == configured_name:
            return True
        if p.name.lower() in COMMON_ARCHIVE_DIRS:
            return True
        # Auto-detect arbitrary custom archive container names (e.g. legacy_logs/, 2025/)
        for child in p.iterdir():
            if child.name.startswith('.') or child.name == '_template':
                continue
            if child.is_dir():
                if semver_tuple(child.name) is not None:
                    return True
                if any(g.is_dir() and semver_tuple(g.name) is not None for g in child.iterdir()):
                    return True
            elif child.is_file() and child.suffix.lower() == '.md' and semver_tuple(child.stem) is not None:
                return True
        return False

    def _discover_archive_dirs(self, ldir: Path, cfg: dict | None = None) -> list[str]:
        configured = str((cfg or {}).get('archive_dir') or '').strip().strip('/\\')
        found: list[str] = []
        if ldir.is_dir():
            for p in sorted(ldir.iterdir(), key=lambda x: x.name.lower()):
                if self._is_archive_container(p, configured):
                    found.append(p.name)
        return found

    def _archive_dir_name(self, ldir: Path, cfg: dict | None = None) -> str:
        """Resolve archive directory name: configured value first, then existing on-disk archive dir, otherwise _archive."""
        configured = str((cfg or {}).get('archive_dir') or '').strip().strip('/\\')
        if configured and '/' not in configured and '\\' not in configured and '..' not in configured:
            return configured
        if ldir.is_dir():
            for cand in COMMON_ARCHIVE_DIRS:
                if (ldir / cand).is_dir():
                    return cand
            discovered = self._discover_archive_dirs(ldir, cfg)
            if discovered:
                return discovered[0]
        return '_archive'

    def list_logs(self, cfg: dict | None = None) -> list[dict]:
        c = cfg or self.load_config()
        ldir = self._logs_root(c)
        if not ldir.is_dir():
            return []
        entries = []
        seen_vers = set()
        default_fname = str(c.get('log_filename') or 'update.md')
        archive_dirs = self._discover_archive_dirs(ldir, c)
        archive_set = set(archive_dirs)

        def _add_dir(ver_dir: Path, layout: str, *, archived: bool = False, archive_dir: str = '', series_override: str = ''):
            ver = ver_dir.name
            if ver in seen_vers or semver_tuple(ver) is None:
                return
            seen_vers.add(ver)
            md_file = ver_dir / default_fname
            if not md_file.is_file():
                mds = sorted(ver_dir.glob('*.md'))
                md_file = mds[0] if mds else md_file
            series = series_override or minor_group_name(ver) or ver
            entries.append({
                'version': ver,
                'series': series,
                'layout': layout,
                'archived': archived,
                'archive_dir': archive_dir,
                'rel_path': md_file.relative_to(self.root).as_posix(),
                'dir_rel': ver_dir.relative_to(self.root).as_posix(),
                'has_detail': (ver_dir / 'detail.json').is_file(),
                '_sort': version_sort_key(ver),
            })

        def _scan_root(scan_dir: Path, *, archived: bool = False, archive_dir: str = ''):
            for p in scan_dir.iterdir():
                if p.name.startswith('.') or p.name == '_template':
                    continue
                if not archived and p.name in archive_set:
                    continue
                if p.is_dir():
                    if semver_tuple(p.name) is not None:
                        _add_dir(p, 'folder', archived=archived, archive_dir=archive_dir)
                    else:
                        for sub in p.iterdir():
                            if sub.is_dir() and not sub.name.startswith(('.', '_')) and semver_tuple(sub.name) is not None:
                                _add_dir(sub, 'nested', archived=archived, archive_dir=archive_dir, series_override=p.name)
                elif p.is_file() and p.suffix.lower() == '.md' and semver_tuple(p.stem) is not None:
                    if p.stem not in seen_vers:
                        seen_vers.add(p.stem)
                        entries.append({
                            'version': p.stem,
                            'series': minor_group_name(p.stem) or p.stem,
                            'layout': 'file',
                            'archived': archived,
                            'archive_dir': archive_dir,
                            'rel_path': p.relative_to(self.root).as_posix(),
                            'dir_rel': '',
                            'has_detail': False,
                            '_sort': version_sort_key(p.stem),
                        })

        _scan_root(ldir, archived=False, archive_dir='')
        for arch_name in archive_dirs:
            arch_dir = ldir / arch_name
            if arch_dir.is_dir():
                _scan_root(arch_dir, archived=True, archive_dir=arch_name)

        entries.sort(key=lambda x: x['_sort'], reverse=True)
        for e in entries:
            e.pop('_sort', None)
        return entries

    def set_series_archived(self, series: str, archived: bool, *, archive_dir: str = '') -> dict:
        """Move a minor version series (nested folder, flat version dir, or single file) into or out of the archive directory."""
        ser = str(series or '').strip()
        if not ser or '/' in ser or '\\' in ser or '..' in ser or ser.startswith(('.', '_')):
            raise ValueError(f'Invalid minor series name: {ser!r}')
        cfg = self.load_config()
        ldir = self._logs_root(cfg)
        custom_arch = str(archive_dir or '').strip().strip('/\\')
        if custom_arch:
            if '/' in custom_arch or '\\' in custom_arch or '..' in custom_arch or custom_arch.startswith('.') or custom_arch == '_template':
                raise ValueError(f'Invalid archive directory name: {custom_arch!r}')
            arch_name = custom_arch
        else:
            arch_name = self._archive_dir_name(ldir, cfg)

        moved: list[str] = []
        if archived:
            dst_root = ldir / arch_name
            src_series_dir = ldir / ser
            if src_series_dir.is_dir() and semver_tuple(ser) is None:
                dst_root.mkdir(parents=True, exist_ok=True)
                dst = dst_root / ser
                if dst.exists():
                    raise FileExistsError(f'Archive destination already exists: {dst.relative_to(self.root).as_posix()}')
                shutil.move(str(src_series_dir), str(dst))
                moved.append(dst.relative_to(self.root).as_posix())
            else:
                # Support folder (logs/U1.6.1/) and file (logs/v1.6.1.md) layouts belonging to this minor series
                targets = [
                    item for item in self.list_logs(cfg)
                    if not item.get('archived') and item.get('series') == ser
                ]
                if not targets:
                    raise FileNotFoundError(f'Minor series not found to archive: {ser}')
                dst_root.mkdir(parents=True, exist_ok=True)
                for item in targets:
                    src = self.root / (item['dir_rel'] or item['rel_path'])
                    dst = dst_root / src.name
                    if dst.exists():
                        raise FileExistsError(f'Archive destination already exists: {dst.relative_to(self.root).as_posix()}')
                    shutil.move(str(src), str(dst))
                    moved.append(dst.relative_to(self.root).as_posix())
        else:
            cand_dirs = [custom_arch] if custom_arch else self._discover_archive_dirs(ldir, cfg)
            src_series_dir = None
            for cand in cand_dirs:
                p = ldir / cand / ser
                if p.is_dir() and semver_tuple(ser) is None:
                    src_series_dir = p
                    arch_name = cand
                    break
            if src_series_dir is not None:
                dst = ldir / ser
                if dst.exists():
                    raise FileExistsError(f'Target minor series directory already exists: {dst.relative_to(self.root).as_posix()}')
                shutil.move(str(src_series_dir), str(dst))
                moved.append(dst.relative_to(self.root).as_posix())
            else:
                targets = [
                    item for item in self.list_logs(cfg)
                    if item.get('archived') and item.get('series') == ser
                    and (not custom_arch or item.get('archive_dir') == custom_arch)
                ]
                if not targets:
                    raise FileNotFoundError(f'Minor series not found in archive: {ser}')
                arch_name = targets[0].get('archive_dir') or arch_name
                for item in targets:
                    src = self.root / (item['dir_rel'] or item['rel_path'])
                    dst = ldir / src.name
                    if dst.exists():
                        raise FileExistsError(f'Destination already exists: {dst.relative_to(self.root).as_posix()}')
                    shutil.move(str(src), str(dst))
                    moved.append(dst.relative_to(self.root).as_posix())

        return {
            'series': ser,
            'archived': archived,
            'archive_dir': arch_name,
            'dest_rel': moved[0] if moved else '',
            'moved': moved,
        }

    def latest_log_version(self, cfg: dict | None = None) -> str:
        logs = self.list_logs(cfg)
        active = [l for l in logs if not l.get('archived')]
        if active:
            return active[0]['version']
        return logs[0]['version'] if logs else ''

    def _resolve_log_target(self, version: str, cfg: dict | None = None) -> tuple[Path, Path | None, str]:
        ver = str(version or '').strip()
        if not ver or semver_tuple(ver) is None or '/' in ver or '\\' in ver or '..' in ver:
            raise ValueError(f'Invalid version format: {ver!r} (examples: U1.7.6, v1.2.0, U1.7.5.1)')
        c = cfg or self.load_config()
        ldir = self._logs_root(c)
        fname = str(c.get('log_filename') or 'update.md')
        # 1. Existing match in list_logs
        for item in self.list_logs(c):
            if item['version'] == ver:
                md_p = self.root / item['rel_path']
                det_p = (self.root / item['dir_rel'] / 'detail.json') if item['dir_rel'] else None
                return md_p, det_p, item['layout']
        # 2. New log according to configured layout
        layout = str(c.get('log_layout') or 'nested')
        if layout == 'file':
            return ldir / f'{ver}.md', None, 'file'
        if layout == 'folder':
            d = ldir / ver
            return d / fname, d / 'detail.json', 'folder'
        grp = minor_group_name(ver) or ver
        d = ldir / grp / ver
        return d / fname, d / 'detail.json', 'nested'

    def read_log(self, version: str) -> dict:
        cfg = self.load_config()
        md_p, det_p, layout = self._resolve_log_target(version, cfg)
        content = md_p.read_text(encoding='utf-8') if md_p.is_file() else ''
        detail = {}
        if det_p and det_p.is_file():
            try:
                detail = json.loads(det_p.read_text(encoding='utf-8-sig'))
            except (OSError, ValueError):
                detail = {}
        embed = preview_discord_embed(content, version=version, repo_name=cfg.get('project_name') or self.root.name, detail=detail)
        return {
            'version': version,
            'layout': layout,
            'rel_path': md_p.relative_to(self.root).as_posix(),
            'markdown': content,
            'detail': detail,
            'discord_preview': embed,
            'pep440': inspect_version_pep440(version, tag_prefix=str(cfg.get('version_prefix') or '')),
        }

    def save_log(self, version: str, markdown: str, detail: dict | None = None) -> dict:
        cfg = self.load_config()
        md_p, det_p, layout = self._resolve_log_target(version, cfg)
        md_p.parent.mkdir(parents=True, exist_ok=True)
        text = str(markdown or '').replace('\r\n', '\n')
        if text and not text.endswith('\n'):
            text += '\n'
        md_p.write_text(text, encoding='utf-8')
        if det_p is not None and (detail is not None or det_p.is_file() or layout == 'nested'):
            cur = {}
            if det_p.is_file():
                try:
                    cur = json.loads(det_p.read_text(encoding='utf-8-sig'))
                except (OSError, ValueError):
                    cur = {}
            if isinstance(detail, dict):
                replace_extra = bool(detail.get('__replace_extra__'))
                if replace_extra:
                    cur = {}
                for k, v in detail.items():
                    if k == '__replace_extra__':
                        continue
                    if v is None:
                        cur.pop(k, None)
                    else:
                        cur[k] = v
            cur.setdefault('version', version)
            cur.setdefault('date', date.today().isoformat())
            cur.setdefault('status', 'FEATURE')
            cur.setdefault('description', '')
            if 'discord_description' in cur and not str(cur.get('discord_description') or '').strip():
                cur.pop('discord_description', None)
            if not str(cur.get('version') or '').strip():
                cur['version'] = version
            det_p.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        clear_version_cache()
        return self.read_log(version)

    def rename_log(self, old_version: str, new_version: str) -> dict:
        cfg = self.load_config()
        old_md, _, old_layout = self._resolve_log_target(old_version, cfg)
        if old_version == new_version:
            return self.read_log(new_version)
        new_md, _, _ = self._resolve_log_target(new_version, cfg)
        if old_layout in ('nested', 'folder'):
            src_dir = old_md.parent
            dst_dir = new_md.parent
            if not src_dir.is_dir():
                raise FileNotFoundError(f'Source version directory not found: {src_dir}')
            if dst_dir.exists():
                raise FileExistsError(f'Target version already exists: {new_version}')
            dst_dir.parent.mkdir(parents=True, exist_ok=True)
            src_dir.rename(dst_dir)
            # Update detail.json version field if present
            moved_det = dst_dir / 'detail.json'
            if moved_det.is_file():
                try:
                    d = json.loads(moved_det.read_text(encoding='utf-8-sig'))
                    if isinstance(d, dict):
                        d['version'] = new_version
                        moved_det.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                except (OSError, ValueError):
                    pass
        else:
            if not old_md.is_file():
                raise FileNotFoundError(f'Source version log file not found: {old_md}')
            if new_md.exists():
                raise FileExistsError(f'Target version already exists: {new_version}')
            old_md.rename(new_md)
        clear_version_cache()
        return self.read_log(new_version)

    def list_repo_paths(self, prefix: str = '', limit: int = 80) -> list[str]:
        skip = {'.git', '__pycache__', 'node_modules', '.gh-pages-temp', '.venv', 'venv', '.azu-backups'}
        out: list[str] = []
        pref = prefix.strip().replace('\\', '/').lower()
        base_str = str(self.root)
        base_sep = base_str.rstrip(os.sep).count(os.sep)
        for dirpath, dirnames, filenames in os.walk(base_str):
            depth = dirpath.rstrip(os.sep).count(os.sep) - base_sep
            dirnames[:] = sorted(d for d in dirnames if d not in skip and not d.startswith('.'))
            filenames.sort()
            rel_dir = Path(dirpath).relative_to(self.root).as_posix()
            rel_prefix = '' if rel_dir == '.' else (rel_dir + '/')
            for d in dirnames:
                rel = f'{rel_prefix}{d}/'
                if not pref or pref in rel.lower():
                    out.append(rel)
                    if len(out) >= limit:
                        return out
            for fn in filenames:
                if fn.startswith('.'):
                    continue
                rel = f'{rel_prefix}{fn}'
                if not pref or pref in rel.lower():
                    out.append(rel)
                    if len(out) >= limit:
                        return out
            if depth + 1 >= 3:
                dirnames[:] = []
        return out

    def discover_recommended_items(self) -> list[dict]:
        """Scan tools/, scripts/, guide/, and root .bat launchers to suggest version-tracking candidates."""
        cfg = self.load_config()
        existing_ids = {str(it.get('id') or '') for it in cfg.get('items') or []}
        candidates: list[dict] = []
        seen: set[str] = set()
        ignore_dirs = {'__pycache__', 'tests', 'test', '.backups', '.cache', 'node_modules', 'common', 'assets'}

        def _add(iid: str, name: str, cat: str, paths: list[str]):
            clean_id = re.sub(r'[^A-Za-z0-9_.:-]+', '_', iid).strip('_')
            if not clean_id or clean_id in seen:
                return
            seen.add(clean_id)
            candidates.append({
                'id': clean_id,
                'name': name,
                'category': cat,
                'paths': paths,
                'already_tracked': clean_id in existing_ids,
            })

        # 1. tools/* subdirectories
        tools_dir = self.root / 'tools'
        if tools_dir.is_dir():
            for p in sorted(tools_dir.iterdir(), key=lambda x: x.name.lower()):
                if p.is_dir() and not p.name.startswith('.') and p.name not in ignore_dirs:
                    _add(p.name, p.name.replace('_', ' ').title(), 'tool', [f'tools/{p.name}'])

        # 2. scripts/* subdirectories or top-level scripts
        scripts_dir = self.root / 'scripts'
        if scripts_dir.is_dir():
            for p in sorted(scripts_dir.iterdir(), key=lambda x: x.name.lower()):
                if p.name.startswith('.') or p.name in ignore_dirs:
                    continue
                if p.is_dir():
                    _add(p.name, p.name.replace('_', ' ').title(), 'script', [f'scripts/{p.name}'])
                elif p.is_file() and p.suffix == '.py' and p.name != '__init__.py':
                    _add(p.stem, p.stem.replace('_', ' ').title(), 'script', [f'scripts/{p.name}'])

        # 3. guide/ markdown docs
        guide_dir = self.root / 'guide'
        if guide_dir.is_dir():
            for p in sorted(guide_dir.glob('*.md'), key=lambda x: x.name.lower()):
                _add(f'guide:{p.name}', f'Guide: {p.stem}', 'guide', [f'guide/{p.name}'])

        # 4. Root .bat launchers (excluding azu_log_manager.bat)
        for p in sorted(self.root.glob('*.bat'), key=lambda x: x.name.lower()):
            if p.name.lower() == 'azu_log_manager.bat':
                continue
            _add(f'bat:{p.stem}', f'Launcher: {p.name}', 'launcher', [p.name])

        return candidates


_PROJECT_VER_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
_PROJECT_VER_TTL = 60.0


def clear_version_cache() -> None:
    """Clear the 60-second in-memory cache used by resolve_project_versions()."""
    _PROJECT_VER_CACHE.clear()


def resolve_project_versions(
    root_dir: Path | str,
    *,
    config_store_dir: Path | str | None = None,
    use_cache: bool = False,
) -> dict:
    """Cross-repository standardized version resolver contract (schema_version: 1, including by_category grouping)."""
    resolved_root = str(Path(root_dir).expanduser().resolve())
    resolved_cfg = str(Path(config_store_dir).resolve()) if config_store_dir else ''
    ckey = (resolved_root, resolved_cfg)
    now = time.monotonic()
    if use_cache:
        hit = _PROJECT_VER_CACHE.get(ckey)
        if hit and (now - hit[0]) < _PROJECT_VER_TTL:
            return json.loads(json.dumps(hit[1]))

    eng = VersionLogEngine(root_dir, config_store_dir=config_store_dir)
    st = eng.resolve_all()
    site_ver = st['site_version']
    items_map = {}
    by_category: dict[str, dict] = {'tool': {}, 'task': {}, 'guide': {}, 'script': {}, 'launcher': {}}
    for it in st['items']:
        vi = it['version_info']
        cat = str(it.get('category') or 'tool')
        rec = {
            'name': it['name'],
            'category': cat,
            'version': vi.get('version', '-'),
            'site_version': site_ver,
            'status': vi.get('status', 'fallback'),
            'latest_tag': vi.get('latest_tag', ''),
            'paths': it.get('paths', []),
        }
        items_map[it['id']] = rec
        by_category.setdefault(cat, {})[it['id']] = rec
    out = {
        'schema_version': 1,
        'project_name': st['config'].get('project_name') or eng.root.name,
        'site_version': site_ver,
        'latest_tag': st['latest_tag'],
        'in_git': st['in_git'],
        'items': items_map,
        'by_category': by_category,
    }
    if len(_PROJECT_VER_CACHE) > 64:
        _PROJECT_VER_CACHE.clear()
    _PROJECT_VER_CACHE[ckey] = (now, out)
    return out


def sync_version_snapshot_for_build(
    root_dir: Path | str,
    *,
    target_version: str = '',
    config_store_dir: Path | str | None = None,
) -> tuple[bool, Path | None]:
    """Build-time snapshot sync: writes tools/tool_versions.json only when target/latest version exceeds the latest Git tag."""
    eng = VersionLogEngine(root_dir, config_store_dir=config_store_dir)
    # Fast pre-check before any heavy git log / log-directory scanning
    rc_tag, tags_out, _ = _run_git_full(eng.root, ['tag', '--sort=-version:refname'], timeout=5)
    if rc_tag != 0:
        return False, None
    all_tags = [ln.strip() for ln in tags_out.splitlines() if semver_tuple(ln.strip()) is not None]
    latest_tag = all_tags[0] if all_tags else ''
    cfg = eng.load_config()
    ver = str(target_version or eng.latest_log_version(cfg) or '').strip()
    if not ver:
        return False, None
    vt = semver_tuple(ver)
    tt = semver_tuple(latest_tag)
    if vt is None or (tt is not None and vt <= tt):
        return False, None
    out_rel = str(cfg.get('snapshot_file') or DEFAULT_SNAPSHOT_REL)
    out_path = eng.root / out_rel
    before = out_path.read_text(encoding='utf-8') if out_path.is_file() else ''
    st = eng.resolve_all(lightweight=True, _pre_tags=all_tags)
    res = eng.write_snapshot(release_tag=ver, _state=st)
    clear_version_cache()
    written_path = eng.root / res['path']
    after = written_path.read_text(encoding='utf-8') if written_path.is_file() else ''
    return (after != before), written_path


def render_standard_bat(target_cmd: str, *, chdir_self: bool = True, chdir_rel: str = '') -> str:
    """Generate a standardized AZUSTOCK .bat launcher (supports nested chdir_rel such as '..\\..')."""
    lines = [
        '@echo off',
        'chcp 65001 >nul',
        'setlocal',
        'set "PYTHONUTF8=1"',
    ]
    if chdir_self:
        rel_clean = str(chdir_rel or '').strip().replace('/', '\\').lstrip('\\')
        lines.append(f'cd /d "%~dp0{rel_clean}"' if rel_clean else 'cd /d "%~dp0"')
    lines.extend([
        'where py >nul 2>nul',
        'if %ERRORLEVEL%==0 (',
        f'    py -3 {target_cmd} %*',
        ') else (',
        f'    python {target_cmd} %*',
        ')',
        'if errorlevel 1 pause',
        'endlocal',
        '',
    ])
    return '\r\n'.join(lines)
