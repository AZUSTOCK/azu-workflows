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


def handle_vls_post(engine: VersionLogEngine, sub_path: str, body: dict, *, wf_root: Path = _ROOT) -> tuple[int, dict]:
    """Shared POST route dispatcher for Version Log Studio (used by both studio_server and init_workflow)."""
    if sub_path == '/config':
        cfg = engine.save_config(body)
        return HTTPStatus.OK, {'ok': True, 'config': cfg}
    if sub_path == '/items/batch-upsert':
        for it in (body.get('items') or []):
            engine.upsert_item(it)
        return HTTPStatus.OK, {'ok': True, 'config': engine.load_config()}
    if sub_path == '/items/upsert':
        cfg = engine.upsert_item(body)
        return HTTPStatus.OK, {'ok': True, 'config': cfg}
    if sub_path == '/items/delete':
        cfg = engine.delete_item(str(body.get('id') or ''))
        return HTTPStatus.OK, {'ok': True, 'config': cfg}
    if sub_path == '/logs/save':
        res = engine.save_log(str(body.get('version') or ''), str(body.get('markdown') or ''), body.get('detail'))
        return HTTPStatus.OK, {'ok': True, 'log': res}
    if sub_path == '/logs/archive-series':
        res = engine.set_series_archived(str(body.get('series') or ''), bool(body.get('archived', True)), archive_dir=str(body.get('archive_dir') or ''))
        return HTTPStatus.OK, {'ok': True, 'result': res, 'state': _full_state(engine)}
    if sub_path == '/logs/rename':
        res = engine.rename_log(str(body.get('old_version') or ''), str(body.get('new_version') or ''))
        return HTTPStatus.OK, {'ok': True, 'log': res}
    if sub_path == '/logs/preview':
        cfg = engine.load_config()
        detail = body.get('detail') if isinstance(body.get('detail'), dict) else None
        if detail is None and body.get('version'):
            try:
                detail = engine.read_log(str(body.get('version') or '')).get('detail')
            except Exception:
                detail = None
        embed = preview_discord_embed(
            str(body.get('markdown') or ''),
            version=str(body.get('version') or ''),
            repo_name=cfg.get('project_name') or engine.root.name,
            detail=detail,
        )
        return HTTPStatus.OK, {'ok': True, 'discord_preview': embed}
    if sub_path == '/install-bat':
        return HTTPStatus.OK, {'ok': True, **install_to_project(engine.root, wf_root=wf_root)}
    if sub_path == '/logs/draft':
        res = engine.generate_log_draft(
            since_tag=str(body.get('since_tag') or ''),
            version=str(body.get('version') or ''),
        )
        return HTTPStatus.OK, {'ok': True, **res}
    if sub_path == '/open-folder':
        opened = tool_runtime.open_folder_in_os(engine.root)
        return HTTPStatus.OK, {'ok': opened, 'path': str(engine.root)}
    if sub_path == '/snapshot':
        res = engine.write_snapshot(release_tag=str(body.get('release_tag') or ''))
        return HTTPStatus.OK, {'ok': True, **res, 'preflight': engine.preflight_check()}
    if sub_path == '/preflight/unhide':
        return HTTPStatus.OK, engine.unhide_latest_log(version=str(body.get('version') or ''))
    if sub_path == '/preflight/sync-version':
        return HTTPStatus.OK, engine.sync_site_version(version=str(body.get('version') or ''))
    if sub_path == '/preflight/prune-missing':
        raw_ids = body.get('item_ids')
        ids = raw_ids if isinstance(raw_ids, list) else None
        return HTTPStatus.OK, engine.prune_missing_items(item_ids=ids)
    if sub_path == '/preflight/apply-file-text':
        res = engine.git_apply_file_text(
            str(body.get('path') or ''),
            str(body.get('content') if body.get('content') is not None else ''),
        )
        return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res
    if sub_path == '/preflight/discard':
        raw_paths = body.get('paths')
        if isinstance(raw_paths, list):
            paths = [str(p or '') for p in raw_paths]
        elif body.get('path'):
            paths = [str(body.get('path'))]
        else:
            paths = []
        res = engine.git_discard_files(paths)
        return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res
    if sub_path == '/preflight/stage':
        res = engine.git_stage_file(
            str(body.get('path') or ''),
            unstage=bool(body.get('unstage', False)),
        )
        return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res
    if sub_path == '/preflight/commit':
        raw_paths = body.get('paths')
        paths = raw_paths if isinstance(raw_paths, list) else None
        res = engine.git_commit_all(
            str(body.get('message') or ''),
            paths=paths,
            run_guard=bool(body.get('run_guard', True)),
            staged_only=bool(body.get('staged_only', False)),
        )
        return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res
    if sub_path == '/preflight/push':
        res = engine.git_push_current()
        return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res
    if sub_path == '/preflight/tag/create':
        res = engine.git_tag_create(
            str(body.get('tag') or ''),
            str(body.get('message') or ''),
            push=bool(body.get('push', False)),
        )
        return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res
    if sub_path == '/preflight/tag/delete':
        res = engine.git_tag_delete(
            str(body.get('tag') or ''),
            remote=bool(body.get('remote', False)),
        )
        return (HTTPStatus.OK if res.get('ok') else HTTPStatus.BAD_REQUEST), res
    if sub_path == '/preflight/changelog':
        res = engine.generate_changelog()
        return HTTPStatus.OK, res
    if sub_path == '/run-action':
        if body.get('async'):
            res = engine.start_build_action(
                str(body.get('action_id') or ''),
                mode=str(body.get('mode') or ''),
            )
            return HTTPStatus.OK, res
        res = engine.run_build_action(
            str(body.get('action_id') or ''),
            mode=str(body.get('mode') or ''),
        )
        return HTTPStatus.OK, res
    if sub_path == '/action-cancel':
        return HTTPStatus.OK, cancel_build_job(str(body.get('job_id') or ''))
    return HTTPStatus.NOT_FOUND, {'error': 'Not Found'}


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
                        tool_runtime.inject_shared_ui(html.encode('utf-8'), _ROOT),
                        'text/html; charset=utf-8',
                        nosniff=True,
                    )
                elif path == '/api/media':
                    send_vls_media(self, engine, qs)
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
                    import embed_studio as _es
                    ctx_body = body if (body or {}).get('target_dir') else {**(body or {}), 'target_dir': str(engine.root)}
                    _es.handle_embed_post(self, '/api/repo-context', ctx_body)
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
    proc = subprocess.run([sys.executable, '-u', '-m', 'tests.run_tests'], cwd=str(root))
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
