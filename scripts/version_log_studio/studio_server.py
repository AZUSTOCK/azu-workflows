"""Universal Version & Release Log Studio local HTTP server (Python stdlib only)."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import threading
import webbrowser
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    from .install_to_project import install_to_project
    from .version_engine import VersionLogEngine, cancel_build_job, get_build_job_status, preview_discord_embed, resolve_project_versions, sync_version_snapshot_for_build
except ImportError:
    from scripts.version_log_studio.install_to_project import install_to_project
    from scripts.version_log_studio.version_engine import VersionLogEngine, cancel_build_job, get_build_job_status, preview_discord_embed, resolve_project_versions, sync_version_snapshot_for_build

from tools import tool_runtime  # noqa: E402

HERE = Path(__file__).resolve().parent
HTML_PATH = HERE / 'studio.html'


def _full_state(engine: VersionLogEngine) -> dict:
    st = engine.resolve_all()
    st['logs'] = engine.list_logs(st['config'])
    st['build_actions'] = engine.list_build_actions(st['config'])
    return st



_MEDIA_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.svg', '.ico'}
_MAX_MEDIA_BYTES = 15 * 1024 * 1024


def resolve_media_file(engine: VersionLogEngine, raw_rel: str, *, version: str = '') -> tuple[bytes, str, bool]:
    """Safely read a log-relative or repo-relative image for Log Studio live thumbnail preview.

    Returns (data_bytes, content_type, is_svg). Rejects path traversal and non-image files.
    """
    raw_s = str(raw_rel or '').strip()
    if raw_s.startswith('<'):
        end_gt = raw_s.find('>')
        if end_gt != -1:
            raw_s = raw_s[1:end_gt].strip()
    else:
        m_title = re.match(r'^(\S+)(?:\s+(?:"[^"]*"|\'[^\']*\'|\([^)]*\)))?$', raw_s)
        if m_title:
            raw_s = m_title.group(1)
    clean = raw_s.replace('\\', '/').split('#', 1)[0].split('?', 1)[0].strip()
    if not clean or clean.startswith(('/', 'http://', 'https://', 'data:')):
        raise ValueError('Invalid relative media path')
    rel_variants = [clean]
    unquoted = unquote(clean)
    if unquoted != clean and not unquoted.startswith('/'):
        rel_variants.append(unquoted)

    root_res = engine.root.resolve()
    base_dirs: list[Path] = []
    if version:
        try:
            md_p, _, _ = engine._resolve_log_target(version, engine.load_config())
            base_dirs.append(md_p.parent)
        except (OSError, ValueError, KeyError):
            pass
    base_dirs.append(root_res)

    chosen: Path | None = None
    saw_escape = False
    for base in base_dirs:
        for rel_v in rel_variants:
            try:
                res = (base / rel_v).resolve()
            except OSError:
                continue
            if not res.is_relative_to(root_res):
                saw_escape = True
                continue
            if res.is_file():
                chosen = res
                break
        if chosen is not None:
            break
    if chosen is None:
        if saw_escape:
            raise ValueError('Media path escapes repository root')
        raise FileNotFoundError('Media file not found')

    return tool_runtime.read_safe_image(
        chosen, root_res, allowed_exts=_MEDIA_EXTS, max_bytes=_MAX_MEDIA_BYTES
    )


def send_vls_media(handler, engine: VersionLogEngine, qs: dict) -> None:
    """Write a safe media preview HTTP response (adds sandbox CSP for SVG)."""
    raw_rel = (qs.get('rel') or [''])[0]
    version = (qs.get('version') or [''])[0]
    data, ctype, is_svg = resolve_media_file(engine, raw_rel, version=version)
    tool_runtime.send_safe_image(handler, data, ctype, is_svg=is_svg)


def handle_vls_get(engine: VersionLogEngine, sub_path: str, qs: dict) -> tuple[int, dict]:
    """Shared GET route dispatcher for Version Log Studio (used by both studio_server and init_workflow)."""
    if sub_path == '/state':
        return HTTPStatus.OK, _full_state(engine)
    if sub_path == '/log':
        ver = (qs.get('version') or [''])[0]
        return HTTPStatus.OK, engine.read_log(ver)
    if sub_path == '/discover':
        return HTTPStatus.OK, {'candidates': engine.discover_recommended_items()}
    if sub_path == '/paths':
        q = (qs.get('q') or [''])[0]
        return HTTPStatus.OK, {'paths': engine.list_repo_paths(prefix=q)}
    if sub_path == '/preflight':
        return HTTPStatus.OK, engine.preflight_check()
    if sub_path == '/preflight/gh-runs':
        from tools import init_workflow as _iw
        lim = int((qs.get('limit') or ['5'])[0] or 5)
        return HTTPStatus.OK, _iw.fetch_gh_runs(str(engine.root), limit=lim)
    if sub_path == '/preflight/gh-run-log':
        from tools import init_workflow as _iw
        rid = str((qs.get('run_id') or [''])[0]).strip()
        return HTTPStatus.OK, _iw.fetch_gh_run_failed_log(str(engine.root), rid)
    if sub_path == '/preflight/diff':
        rel_p = (qs.get('path') or [''])[0]
        return HTTPStatus.OK, engine.git_file_diff(rel_p)
    if sub_path == '/action-status':
        jid = (qs.get('job_id') or [''])[0]
        return HTTPStatus.OK, get_build_job_status(jid)
    return HTTPStatus.NOT_FOUND, {'error': 'Not Found'}


def _vls_status(res: dict) -> tuple[int, dict]:
    return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res


_vls_str = tool_runtime.json_str


def _vls_post_batch_upsert(engine: VersionLogEngine, body: dict, _wf: Path) -> tuple[int, dict]:
    for it in (body.get('items') or []):
        engine.upsert_item(it)
    return HTTPStatus.OK, {'ok': True, 'config': engine.load_config()}


def _vls_post_logs_preview(engine: VersionLogEngine, body: dict, _wf: Path) -> tuple[int, dict]:
    cfg = engine.load_config()
    detail = body.get('detail') if isinstance(body.get('detail'), dict) else None
    if detail is None and body.get('version'):
        try:
            detail = engine.read_log(_vls_str(body, 'version')).get('detail')
        except Exception:
            detail = None
    embed = preview_discord_embed(
        _vls_str(body, 'markdown'),
        version=_vls_str(body, 'version'),
        repo_name=cfg.get('project_name') or engine.root.name,
        detail=detail,
    )
    return HTTPStatus.OK, {'ok': True, 'discord_preview': embed}


def _vls_post_discard(engine: VersionLogEngine, body: dict, _wf: Path) -> tuple[int, dict]:
    raw_paths = body.get('paths')
    if isinstance(raw_paths, list):
        paths = [str(p or '') for p in raw_paths]
    elif body.get('path'):
        paths = [str(body.get('path'))]
    else:
        paths = []
    return _vls_status(engine.git_discard_files(paths))


def _vls_post_run_action(engine: VersionLogEngine, body: dict, _wf: Path) -> tuple[int, dict]:
    action_id = _vls_str(body, 'action_id')
    mode = _vls_str(body, 'mode')
    runner = engine.start_build_action if body.get('async') else engine.run_build_action
    return HTTPStatus.OK, runner(action_id, mode=mode)


_VLS_POST_ROUTES = {
    '/config': lambda e, b, _w: (HTTPStatus.OK, {'ok': True, 'config': e.save_config(b)}),
    '/items/batch-upsert': _vls_post_batch_upsert,
    '/items/upsert': lambda e, b, _w: (HTTPStatus.OK, {'ok': True, 'config': e.upsert_item(b)}),
    '/items/delete': lambda e, b, _w: (HTTPStatus.OK, {'ok': True, 'config': e.delete_item(_vls_str(b, 'id'))}),
    '/logs/save': lambda e, b, _w: (HTTPStatus.OK, {'ok': True, 'log': e.save_log(_vls_str(b, 'version'), _vls_str(b, 'markdown'), b.get('detail'))}),
    '/logs/archive-series': lambda e, b, _w: (
        HTTPStatus.OK,
        {
            'ok': True,
            'result': e.set_series_archived(_vls_str(b, 'series'), bool(b.get('archived', True)), archive_dir=_vls_str(b, 'archive_dir')),
            'state': _full_state(e),
        },
    ),
    '/logs/rename': lambda e, b, _w: (HTTPStatus.OK, {'ok': True, 'log': e.rename_log(_vls_str(b, 'old_version'), _vls_str(b, 'new_version'))}),
    '/logs/preview': _vls_post_logs_preview,
    '/install-bat': lambda e, b, w: (HTTPStatus.OK, {'ok': True, **install_to_project(e.root, wf_root=w)}),
    '/logs/draft': lambda e, b, _w: (HTTPStatus.OK, {'ok': True, **e.generate_log_draft(since_tag=_vls_str(b, 'since_tag'), version=_vls_str(b, 'version'))}),
    '/open-folder': lambda e, b, _w: (HTTPStatus.OK, {'ok': tool_runtime.open_folder_in_os(e.root), 'path': str(e.root)}),
    '/snapshot': lambda e, b, _w: (HTTPStatus.OK, {'ok': True, **e.write_snapshot(release_tag=_vls_str(b, 'release_tag')), 'preflight': e.preflight_check()}),
    '/preflight/unhide': lambda e, b, _w: (HTTPStatus.OK, e.unhide_latest_log(version=_vls_str(b, 'version'))),
    '/preflight/sync-version': lambda e, b, _w: (HTTPStatus.OK, e.sync_site_version(version=_vls_str(b, 'version'))),
    '/preflight/prune-missing': lambda e, b, _w: (HTTPStatus.OK, e.prune_missing_items(item_ids=b.get('item_ids') if isinstance(b.get('item_ids'), list) else None)),
    '/preflight/apply-file-text': lambda e, b, _w: _vls_status(e.git_apply_file_text(_vls_str(b, 'path'), '' if b.get('content') is None else str(b.get('content')))),
    '/preflight/discard': _vls_post_discard,
    '/preflight/stage': lambda e, b, _w: _vls_status(e.git_stage_file(_vls_str(b, 'path'), unstage=bool(b.get('unstage', False)))),
    '/preflight/commit': lambda e, b, _w: _vls_status(
        e.git_commit_all(
            _vls_str(b, 'message'),
            paths=b.get('paths') if isinstance(b.get('paths'), list) else None,
            run_guard=bool(b.get('run_guard', True)),
            staged_only=bool(b.get('staged_only', False)),
        )
    ),
    '/preflight/push': lambda e, b, _w: _vls_status(e.git_push_current()),
    '/preflight/fetch': lambda e, b, _w: (HTTPStatus.OK, e.git_fetch_remote()),
    '/preflight/tag/create': lambda e, b, _w: _vls_status(e.git_tag_create(_vls_str(b, 'tag'), _vls_str(b, 'message'), push=bool(b.get('push', False)))),
    '/preflight/tag/delete': lambda e, b, _w: _vls_status(e.git_tag_delete(_vls_str(b, 'tag'), remote=bool(b.get('remote', False)))),
    '/preflight/changelog': lambda e, b, _w: (HTTPStatus.OK, e.generate_changelog()),
    '/run-action': _vls_post_run_action,
    '/action-cancel': lambda e, b, _w: (HTTPStatus.OK, cancel_build_job(_vls_str(b, 'job_id'))),
}


def handle_vls_post(engine: VersionLogEngine, sub_path: str, body: dict, *, wf_root: Path = _ROOT) -> tuple[int, dict]:
    """Shared POST route dispatcher for Version Log Studio (used by both studio_server and init_workflow)."""
    fn = _VLS_POST_ROUTES.get(sub_path)
    if fn is None:
        return HTTPStatus.NOT_FOUND, {'error': 'Not Found'}
    return fn(engine, body, wf_root)


def create_handler(engine: VersionLogEngine, token: str):
    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _read_json(self) -> dict:
            if self.headers.get('X-Studio-Token') != token:
                raise PermissionError('Invalid session token')
            data = tool_runtime.read_json(self, max_bytes=5 * 1024 * 1024, require_non_empty=True)
            if not isinstance(data, dict):
                raise ValueError('JSON body must be an object')
            return data

        def do_GET(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            state = getattr(self.server, '_auto_close_state', None)
            if state is not None:
                tool_runtime.record_heartbeat(state)
            try:
                if tool_runtime.serve_ui_asset(self, path, _ROOT):
                    return
                if path in ('/', '/index.html'):
                    html = HTML_PATH.read_text(encoding='utf-8').replace('__STUDIO_TOKEN__', token).replace('__VLS_API_PREFIX__', '/api')
                    tool_runtime.send_bytes(
                        self,
                        tool_runtime.inject_shared_ui(html.encode('utf-8'), _ROOT, external_assets=True),
                        'text/html; charset=utf-8',
                        nosniff=True,
                    )
                elif path == '/api/media':
                    send_vls_media(self, engine, qs)
                elif path == '/api/config':
                    try:
                        from tools import embed_studio as _es
                    except ImportError:
                        import embed_studio as _es
                    tool_runtime.send_json(self, _es.build_config_payload(_ROOT), nosniff=True)
                elif path == '/api/versions':
                    tool_runtime.send_json(
                        self,
                        tool_runtime.resolve_repo_versions(_ROOT, {'tool': ['scripts/version_log_studio'], 'guide': ['scripts/version_log_studio/GUIDE.md', 'scripts/version_log_studio/GUIDE.zh-Hant.md']}),
                        nosniff=True,
                    )
                elif tool_runtime.dispatch_common_tool_get(
                    self, path, qs, guide_path=Path(__file__).resolve().with_name('GUIDE.md'), guide_path_prefix='scripts/version_log_studio/', registry_root=engine.root
                ):
                    pass
                elif path.startswith('/api/'):
                    code, payload = handle_vls_get(engine, path[len('/api'):], qs)
                    tool_runtime.send_json(self, payload, status=code, nosniff=True)
                else:
                    tool_runtime.send_json(self, {'error': 'Not Found'}, status=HTTPStatus.NOT_FOUND, nosniff=True)
            except FileNotFoundError as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.NOT_FOUND, nosniff=True)
            except ValueError as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.BAD_REQUEST, nosniff=True)
            except Exception as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR, nosniff=True)

        def do_POST(self):
            if not tool_runtime.guard_local_post(self):
                return
            path = urlsplit(self.path).path
            state = getattr(self.server, '_auto_close_state', None)
            if tool_runtime.handle_auto_close_post(self, path, state):
                return
            if state is not None:
                tool_runtime.record_heartbeat(state)
            try:
                body = self._read_json()
                if path == '/api/browse-folder':
                    init_dir = str((body or {}).get('initial_dir') or engine.root)
                    tool_runtime.send_json(self, tool_runtime.pick_folder_dialog(init_dir, title='Version & Log Studio - Select folder'), nosniff=True)
                elif path == '/api/repo-context':
                    try:
                        from tools import embed_studio as _es
                    except ImportError:
                        import embed_studio as _es
                    ctx_body = body if (body or {}).get('target_dir') else {**(body or {}), 'target_dir': str(engine.root)}
                    _es.handle_embed_post(self, '/api/repo-context', ctx_body)
                elif path == '/api/preview':
                    try:
                        from tools import embed_studio as _es
                    except ImportError:
                        import embed_studio as _es
                    _es.handle_embed_post(self, '/api/preview', body)
                elif path.startswith('/api/'):
                    code, payload = handle_vls_post(engine, path[len('/api'):], body, wf_root=_ROOT)
                    tool_runtime.send_json(self, payload, status=code, nosniff=True)
                else:
                    tool_runtime.send_json(self, {'error': 'Not Found'}, status=HTTPStatus.NOT_FOUND, nosniff=True)
            except PermissionError as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.FORBIDDEN, nosniff=True)
            except (FileNotFoundError, FileExistsError, ValueError) as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.BAD_REQUEST, nosniff=True)
            except Exception as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR, nosniff=True)

    return StudioHandler


def _run_pre_release_cli(root: Path) -> int:
    import subprocess
    mode = (os.environ.get('AZU_BUILD_MODE') or 'full').strip().lower()
    updated, snap_path = sync_version_snapshot_for_build(root)
    if updated and snap_path is not None:
        print(f'[OK] Version snapshot synced: {snap_path.relative_to(root)}', flush=True)
    else:
        print('[SKIP] Version snapshot already up to date (or latest log <= latest tag).', flush=True)
    if mode == 'snapshot':
        return 0
    proc = subprocess.run([sys.executable, '-u', '-m', 'tests.run_tests'], cwd=str(root), timeout=600)
    return int(proc.returncode)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Azu Version & Release Log Studio')
    parser.add_argument('--root', type=Path, default=Path.cwd(), help='Target repository root directory')
    parser.add_argument('--port', type=int, default=0, help='Port to bind (0 for automatic)')
    parser.add_argument('--no-open', '--no-browser', dest='no_open', action='store_true', help='Do not open a browser automatically')
    parser.add_argument('--write-snapshot', action='store_true', help='Write version snapshot via CLI and exit')
    parser.add_argument('--versions-json', action='store_true', help='Print standardized version JSON contract (schema_version: 1) and exit')
    parser.add_argument('--release-tag', default='', help='Target release tag used with --write-snapshot')
    parser.add_argument('--pre-release', action='store_true', help='Sync version snapshot if ahead of git tag and run checks/tests')
    args = parser.parse_args(argv)

    engine = VersionLogEngine(args.root)
    if args.versions_json:
        print(json.dumps(resolve_project_versions(args.root), ensure_ascii=False, indent=2))
        return 0
    if args.write_snapshot:
        out = engine.write_snapshot(release_tag=args.release_tag)
        print(f"[OK] Version snapshot written: {out['path']} ({out['count']} items)")
        return 0
    if args.pre_release:
        return _run_pre_release_cli(args.root.expanduser().resolve())

    token = secrets.token_hex(16)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), create_handler(engine, token))
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    print('==================================================')
    print('  Azu Version & Release Log Studio')
    print(f'  Project Root: {engine.root}')
    print(f'  Local URL   : {url}')
    print('==================================================', flush=True)

    if not args.no_open and os.environ.get('AZUSTOCK_NO_BROWSER') != '1':
        state = tool_runtime.make_auto_close_state()
        server._auto_close_state = state
        tool_runtime.start_auto_close_watchdog(server, state, 'Version Log Studio')
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nServer stopped.')
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
