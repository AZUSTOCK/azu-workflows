"""Universal Version & Release Log Studio local HTTP server (Python stdlib only)."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    from .install_to_project import install_to_project
    from .version_engine import VersionLogEngine, preview_discord_embed, resolve_project_versions
except ImportError:
    from scripts.version_log_studio.install_to_project import install_to_project
    from scripts.version_log_studio.version_engine import VersionLogEngine, preview_discord_embed, resolve_project_versions

from tools import tool_runtime  # noqa: E402

HERE = Path(__file__).resolve().parent
HTML_PATH = HERE / 'studio.html'


def _full_state(engine: VersionLogEngine) -> dict:
    st = engine.resolve_all()
    st['logs'] = engine.list_logs(st['config'])
    return st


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
        return HTTPStatus.OK, {'ok': True, **res}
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
                if path in ('/', '/index.html'):
                    html = HTML_PATH.read_text(encoding='utf-8').replace('__STUDIO_TOKEN__', token).replace('__VLS_API_PREFIX__', '/api')
                    tool_runtime.send_bytes(
                        self,
                        tool_runtime.inject_shared_ui(html.encode('utf-8'), _ROOT),
                        'text/html; charset=utf-8',
                        nosniff=True,
                    )
                elif path.startswith('/api/'):
                    code, payload = handle_vls_get(engine, path[len('/api'):], qs)
                    tool_runtime.send_json(self, payload, status=code, nosniff=True)
                elif path == '/favicon.ico':
                    self.send_response(204)
                    self.end_headers()
                else:
                    tool_runtime.send_json(self, {'error': 'Not Found'}, status=HTTPStatus.NOT_FOUND, nosniff=True)
            except FileNotFoundError as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.NOT_FOUND, nosniff=True)
            except ValueError as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.BAD_REQUEST, nosniff=True)
            except Exception as exc:
                tool_runtime.send_json(self, {'error': str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR, nosniff=True)

        def do_POST(self):
            path = urlsplit(self.path).path
            state = getattr(self.server, '_auto_close_state', None)
            if tool_runtime.handle_auto_close_post(self, path, state):
                return
            if state is not None:
                tool_runtime.record_heartbeat(state)
            try:
                body = self._read_json()
                if path.startswith('/api/'):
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Azu Version & Release Log Studio')
    parser.add_argument('--root', type=Path, default=Path.cwd(), help='Target repository root directory')
    parser.add_argument('--port', type=int, default=0, help='Port to bind (0 for automatic)')
    parser.add_argument('--no-open', action='store_true', help='Do not open a browser automatically')
    parser.add_argument('--write-snapshot', action='store_true', help='Write version snapshot via CLI and exit')
    parser.add_argument('--versions-json', action='store_true', help='Print standardized version JSON contract (schema_version: 1) and exit')
    parser.add_argument('--release-tag', default='', help='Target release tag used with --write-snapshot')
    args = parser.parse_args(argv)

    engine = VersionLogEngine(args.root)
    if args.versions_json:
        print(json.dumps(resolve_project_versions(args.root), ensure_ascii=False, indent=2))
        return 0
    if args.write_snapshot:
        out = engine.write_snapshot(release_tag=args.release_tag)
        print(f"[OK] Version snapshot written: {out['path']} ({out['count']} items)")
        return 0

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
