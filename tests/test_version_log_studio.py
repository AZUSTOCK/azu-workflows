import json
import os
import re
import shutil
import stat
import sys
import subprocess
import tempfile
import threading
import unittest
from tools.tool_runtime import read_html_bundle as _read_html_bundle
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from scripts.version_log_studio.install_to_project import install_to_project
from scripts.version_log_studio.studio_server import create_handler
from scripts.version_log_studio.version_engine import VersionLogEngine, preview_discord_embed
from tools import init_workflow, tool_runtime, workflow_generator

WF_ROOT = Path(__file__).resolve().parents[1]


class TestVersionLogStudio(unittest.TestCase):
    def test_all_tool_htmls_have_zero_emojis_and_use_universal_svgs(self):
        emoji_re = re.compile(r'[\U0001F300-\U0001FAFF\u2600-\u27BF]')
        svgs = json.loads((WF_ROOT / 'tools' / 'svgs.json').read_text(encoding='utf-8'))
        self.assertIn('book', svgs)
        self.assertIn('palette', svgs)
        self.assertIn('doc', svgs)

        for rel in ('scripts/version_log_studio/studio.html', 'tools/init_workflow.html', 'tools/embed_studio.html', 'tools/hub.html', 'tools/tool_scaffolder.html'):
            html = (WF_ROOT / rel).read_text(encoding='utf-8')
            self.assertEqual(emoji_re.findall(html), [], f'Emoji found in {rel}')
            self.assertIn('data-svg=', html, f'Missing data-svg in {rel}')

        studio_html = _read_html_bundle((WF_ROOT / 'scripts/version_log_studio/studio.html'))
        self.assertNotIn('<svg', studio_html, 'studio.html should load all SVGs from tools/svgs.json')
        self.assertIn('archive-dir-input', studio_html)

        injected = tool_runtime.inject_shared_ui(studio_html.encode('utf-8'), WF_ROOT).decode('utf-8')
        self.assertIn('window.AZU_WF_SVGS=', injected)
        self.assertIn('bindGuideModal', injected)

    def test_auto_detects_singular_log_directory_and_central_config_store(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / 'my_app'
            cfg_store = Path(td) / 'wf_config_projects'
            (proj / 'log' / 'v1.0' / 'v1.0.1').mkdir(parents=True)
            (proj / 'log' / 'v1.0' / 'v1.0.1' / 'update.md').write_text('## [FEATURE] Init\n', encoding='utf-8')

            eng = VersionLogEngine(proj, config_store_dir=cfg_store)
            cfg = eng.load_config()
            self.assertEqual(cfg['logs_dir'], 'log')
            logs = eng.list_logs(cfg)
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0]['version'], 'v1.0.1')

            eng.upsert_item({'id': 'core', 'name': 'Core', 'paths': ['log']})
            self.assertTrue((cfg_store / 'my_app.json').is_file())
            self.assertFalse((proj / 'tools' / '.azu_versions.json').exists())
            saved = json.loads((cfg_store / 'my_app.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['managed_by'], 'azu-workflows')
            self.assertIn('version_tracking', saved)
            self.assertIn('extensions', saved)

    def test_workflow_generator_places_guide_in_template_and_gitignores(self):
        files, gi, _ = workflow_generator.build_log_scaffold({'scaffold_logs': True, 'logs_dir': 'logs'})
        self.assertIn('logs/_template/LOG_CONVENTION.md', files)
        self.assertNotIn('logs/LOG_CONVENTION.md', files)
        self.assertIn('logs/_template/', gi)
        self.assertIn('azu_log_manager.bat', gi)

    def test_engine_lifecycle_gitignore_rename_and_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td) / 'demo_proj'
            wf_mock = Path(td) / 'wf_mock'
            r.mkdir()
            def git(*args):
                subprocess.run(['git', *args], cwd=r, check=True, capture_output=True)

            git('init')
            git('config', 'user.email', 'test@example.com')
            git('config', 'user.name', 'Tester')
            (r / 'mod_a').mkdir()
            (r / 'mod_b').mkdir()
            (r / 'mod_a' / 'a.py').write_text('x = 1\n', encoding='utf-8')
            (r / 'mod_b' / 'b.py').write_text('y = 1\n', encoding='utf-8')
            (r / 'version.json').write_text('{"version": "U1.7.5"}', encoding='utf-8')
            git('add', '.')
            git('commit', '-m', 'init')
            git('tag', 'U1.7.5')

            install_to_project(r, wf_root=wf_mock)
            self.assertTrue((wf_mock / 'config' / 'projects' / 'demo_proj.json').is_file())
            self.assertTrue((r / 'logs' / '_template' / 'LOG_CONVENTION.md').is_file())
            self.assertTrue((r / 'azu_log_manager.bat').is_file())
            gi_text = (r / '.gitignore').read_text(encoding='utf-8')
            self.assertIn('logs/_template/', gi_text)
            self.assertIn('azu_log_manager.bat', gi_text)

            eng = VersionLogEngine(r, config_store_dir=wf_mock / 'config' / 'projects')
            eng.upsert_item({'id': 'a', 'name': 'Mod A', 'paths': ['mod_a']})
            eng.upsert_item({'id': 'b', 'name': 'Mod B', 'paths': ['mod_b']})
            (r / 'mod_b' / 'b.py').write_text('y = 2\n', encoding='utf-8')

            eng.save_log('U1.7.6', '# U1.7.6\n\n## [FEATURE] 新增通用日誌管理\n- test\n', {'status': 'FEATURE', 'description': '測試'})
            renamed = eng.rename_log('U1.7.6', 'U1.8.0')
            self.assertEqual(renamed['version'], 'U1.8.0')
            self.assertEqual(renamed['detail']['version'], 'U1.8.0')

            eng.write_snapshot(release_tag='U1.8.0')
            def _rm_ro(func, path, _exc):
                try:
                    os.chmod(path, stat.S_IWRITE)
                except OSError:
                    pass
                func(path)
            if sys.version_info >= (3, 12):
                shutil.rmtree(r / '.git', onexc=_rm_ro)
            else:
                shutil.rmtree(r / '.git', onerror=_rm_ro)
            vers_ng = {i['id']: i['version_info'] for i in eng.resolve_all()['items']}
            self.assertEqual(vers_ng['a']['version'], 'U1.7.5')
            self.assertEqual(vers_ng['b']['version'], 'U1.8.0')
            self.assertEqual(vers_ng['b']['status'], 'snapshot')

    def test_studio_http_server_and_guide_injection(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            eng = VersionLogEngine(r, config_store_dir=r / '_cfg')
            token = 'tok123'
            srv = ThreadingHTTPServer(('127.0.0.1', 0), create_handler(eng, token))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
            t.start()
            try:
                with urlopen(f'http://127.0.0.1:{port}/') as resp:
                    html = resp.read().decode('utf-8')
                self.assertIn('window.AZU_WF_SVGS=', html)
                req = Request(
                    f'http://127.0.0.1:{port}/api/logs/save',
                    data=json.dumps({'version': 'v1.0.0', 'markdown': '## [FIX] 修正測試\n'}).encode('utf-8'),
                    headers={'Content-Type': 'application/json', 'X-Studio-Token': token},
                    method='POST',
                )
                with urlopen(req) as resp:
                    res = json.loads(resp.read().decode('utf-8'))
                self.assertTrue(res['ok'])
                self.assertEqual(res['log']['discord_preview']['tag'], 'FIX')
            finally:
                srv.shutdown()
                srv.server_close()

    def test_discord_embed_preview_ignores_code_blocks(self):
        md = '```\n## [BREAKING] fake\n```\n\n## [PERF] Real speedup\n'
        p = preview_discord_embed(md, version='U1.8.0', repo_name='azustock')
        self.assertEqual(p['tag'], 'PERF')
        self.assertEqual(p['summary'], 'Real speedup')



    def test_all_tags_discover_and_standard_version_contract(self):
        from scripts.version_log_studio.version_engine import (
            resolve_project_versions,
            render_standard_bat,
        )
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            subprocess.run(['git', 'init'], cwd=r, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(['git', 'config', 'user.email', 't@example.com'], cwd=r, check=True)
            subprocess.run(['git', 'config', 'user.name', 'Tester'], cwd=r, check=True)

            (r / 'tools' / 'demo_tool').mkdir(parents=True)
            (r / 'tools' / 'demo_tool' / 'app.py').write_text('print(1)\n', encoding='utf-8')
            (r / 'scripts').mkdir()
            (r / 'scripts' / 'helper.py').write_text('x = 1\n', encoding='utf-8')
            (r / 'guide').mkdir()
            (r / 'guide' / 'manual.md').write_text('# Manual\n', encoding='utf-8')
            (r / 'launch_demo.bat').write_text('@echo off\r\n', encoding='utf-8')
            (r / 'azu_log_manager.bat').write_text('@echo off\r\n', encoding='utf-8')

            subprocess.run(['git', 'add', '.'], cwd=r, check=True)
            subprocess.run(['git', 'commit', '-m', 'init'], cwd=r, check=True, stdout=subprocess.DEVNULL)
            subprocess.run(['git', 'tag', 'U1.7.0'], cwd=r, check=True)
            (r / 'scripts' / 'helper.py').write_text('x = 2\n', encoding='utf-8')
            subprocess.run(['git', 'add', '.'], cwd=r, check=True)
            subprocess.run(['git', 'commit', '-m', 'bump'], cwd=r, check=True, stdout=subprocess.DEVNULL)
            subprocess.run(['git', 'tag', 'U1.7.5'], cwd=r, check=True)

            cfg_dir = r / '_cfg'
            eng = VersionLogEngine(r, config_store_dir=cfg_dir)
            st = eng.resolve_all()
            self.assertIn('U1.7.0', st['all_tags'])
            self.assertIn('U1.7.5', st['all_tags'])
            self.assertEqual(st['latest_tag'], 'U1.7.5')

            cands = eng.discover_recommended_items()
            cand_ids = {c['id'] for c in cands}
            self.assertIn('demo_tool', cand_ids)
            self.assertIn('helper', cand_ids)
            self.assertIn('guide:manual.md', cand_ids)
            self.assertIn('bat:launch_demo', cand_ids)
            self.assertNotIn('bat:azu_log_manager', cand_ids)

            eng.upsert_item({'id': 'demo_tool', 'name': 'Demo Tool', 'category': 'tool', 'paths': ['tools/demo_tool']})
            contract = resolve_project_versions(r, config_store_dir=cfg_dir)
            self.assertEqual(contract['schema_version'], 1)
            self.assertEqual(contract['latest_tag'], 'U1.7.5')
            self.assertEqual(contract['items']['demo_tool']['version'], 'U1.7.0')

            bat = render_standard_bat('tools/init_workflow.py')
            self.assertIn('chcp 65001 >nul', bat)
            self.assertIn('PYTHONUTF8=1', bat)
            self.assertIn('py -3 tools/init_workflow.py %*', bat)
            self.assertIn('if errorlevel 1 pause', bat)



    def test_universal_diff_utils_and_embed_tracked_repos(self):
        from tools.diff_utils import build_unified_diff, diff_file_map
        from tools.tool_runtime import inject_shared_ui

        d = build_unified_diff('line1\nline2\n', 'line1\nline2_mod\nline3\n', 'demo.yml')
        self.assertTrue(d['has_changes'])
        self.assertEqual(d['status'], 'modified')
        self.assertEqual(d['added'], 2)
        self.assertEqual(d['removed'], 1)
        self.assertIn('+line2_mod', d['diff_text'])

        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            (r / 'a.yml').write_text('old: 1\n', encoding='utf-8')
            rep = diff_file_map(r, {'a.yml': 'old: 2\n', 'b.yml': 'new: true\n'})
            self.assertTrue(rep['has_changes'])
            self.assertEqual(rep['changed_count'], 2)
            self.assertEqual(rep['added_total'], 2)
            self.assertEqual(rep['removed_total'], 1)

        injected = inject_shared_ui(b'<html><head></head><body></body></html>', Path(__file__).resolve().parents[1])
        self.assertIn(b'AzuDiffUI', injected)



    def test_archive_and_unarchive_minor_series_both_names(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            (r / 'logs' / 'U1.7' / 'U1.7.5').mkdir(parents=True)
            (r / 'logs' / 'U1.7' / 'U1.7.5' / 'update.md').write_text('## [FEATURE] Active\n', encoding='utf-8')
            (r / 'logs' / '_archived' / 'U1.6' / 'U1.6.2').mkdir(parents=True)
            (r / 'logs' / '_archived' / 'U1.6' / 'U1.6.2' / 'update.md').write_text('## [FIX] Old\n', encoding='utf-8')

            eng = VersionLogEngine(r, config_store_dir=r / '_cfg')
            logs = eng.list_logs()
            by_ver = {l['version']: l for l in logs}
            self.assertIn('U1.7.5', by_ver)
            self.assertIn('U1.6.2', by_ver)
            self.assertEqual(by_ver['U1.7.5']['series'], 'U1.7')
            self.assertFalse(by_ver['U1.7.5']['archived'])
            self.assertEqual(by_ver['U1.6.2']['series'], 'U1.6')
            self.assertTrue(by_ver['U1.6.2']['archived'])
            self.assertEqual(eng.latest_log_version(), 'U1.7.5')

            res_out = eng.set_series_archived('U1.6', False)
            self.assertFalse(res_out['archived'])
            self.assertTrue((r / 'logs' / 'U1.6' / 'U1.6.2' / 'update.md').is_file())

            res_in = eng.set_series_archived('U1.6', True)
            self.assertTrue(res_in['archived'])
            self.assertEqual(res_in['archive_dir'], '_archived')
            self.assertTrue((r / 'logs' / '_archived' / 'U1.6' / 'U1.6.2' / 'update.md').is_file())



    def test_embed_studio_http_get_root_and_shared_ui(self):
        from tools import embed_studio
        srv = ThreadingHTTPServer(('127.0.0.1', 0), embed_studio.make_handler())
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        t.start()
        try:
            with urlopen(f'http://127.0.0.1:{port}/') as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode('utf-8')
            self.assertIn('window.AZU_WF_SVGS=', html)
            self.assertIn('/assets/shared/shared_ui.js', html)
            self.assertNotIn('startHeartbeat', html)
            with urlopen(f'http://127.0.0.1:{port}/assets/shared/shared_ui.js') as r_ui:
                ui_js = r_ui.read().decode('utf-8')
            self.assertIn('visibilitychange', ui_js)
            self.assertIn('v.targets', ui_js)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_studio_server_archive_series_returns_logs_and_no_double_response(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            (r / 'logs' / 'U1.6' / 'U1.6.1').mkdir(parents=True)
            (r / 'logs' / 'U1.6' / 'U1.6.1' / 'update.md').write_text('## [FIX] Old\n', encoding='utf-8')
            eng = VersionLogEngine(r, config_store_dir=r / '_cfg')
            token = 'tok_arch'
            srv = ThreadingHTTPServer(('127.0.0.1', 0), create_handler(eng, token))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
            t.start()
            try:
                req = Request(
                    f'http://127.0.0.1:{port}/api/logs/archive-series',
                    data=json.dumps({'series': 'U1.6', 'archived': True}).encode('utf-8'),
                    headers={'Content-Type': 'application/json', 'X-Studio-Token': token},
                    method='POST',
                )
                with urlopen(req) as resp:
                    self.assertEqual(resp.status, 200)
                    res = json.loads(resp.read().decode('utf-8'))
                self.assertTrue(res['ok'])
                self.assertIn('logs', res['state'])
                self.assertEqual(res['state']['logs'][0]['version'], 'U1.6.1')
                self.assertTrue(res['state']['logs'][0]['archived'])
            finally:
                srv.shutdown()
                srv.server_close()

    def test_install_bat_avoids_trailing_backslash_escape(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / 'sample_proj'
            wf_mock = Path(td) / 'wf_mock'
            proj.mkdir()
            res = install_to_project(proj, wf_root=wf_mock)
            bat = Path(res['bat_path']).read_text(encoding='utf-8')
            self.assertIn('for %%I in ("%~dp0.") do set "PROJECT_ROOT=%%~fI"', bat)
            self.assertNotIn('set "PROJECT_ROOT=%~dp0"', bat)


    def test_tracking_unicode_dot_prefix_missing_and_config_collision(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            cfg_store = base / '_cfg'
            r1 = base / 'work' / 'same_name'
            r2 = base / 'personal' / 'same_name'
            r1.mkdir(parents=True)
            r2.mkdir(parents=True)

            def git(cwd, *args):
                subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True)

            git(r1, 'init')
            git(r1, 'config', 'user.email', 't@e.com')
            git(r1, 'config', 'user.name', 'T')
            (r1 / 'tools').mkdir()
            (r1 / 'tools' / '說明.md').write_text('v1\n', encoding='utf-8')
            (r1 / 'mod.py').write_text('x = 1\n', encoding='utf-8')
            git(r1, 'add', '.')
            git(r1, 'commit', '-m', 'init')
            git(r1, 'tag', 'v1.0.0')

            eng1 = VersionLogEngine(r1, config_store_dir=cfg_store)
            eng1.upsert_item({'id': 'zh', 'name': '中文文件', 'paths': ['tools/說明.md']})
            eng1.upsert_item({'id': 'dot', 'name': 'Dot Path', 'paths': ['./mod.py']})
            eng1.upsert_item({'id': 'gone', 'name': 'Missing', 'paths': ['does/not/exist.py']})

            st = {i['id']: i['version_info'] for i in eng1.resolve_all()['items']}
            self.assertEqual(st['zh']['status'], 'released')
            self.assertEqual(st['zh']['version'], 'v1.0.0')
            self.assertEqual(st['dot']['status'], 'released')
            self.assertEqual(st['dot']['version'], 'v1.0.0')
            self.assertEqual(st['gone']['status'], 'missing')

            # Modify Chinese file -> becomes dev
            (r1 / 'tools' / '說明.md').write_text('v2\n', encoding='utf-8')
            st2 = {i['id']: i['version_info'] for i in eng1.resolve_all()['items']}
            self.assertEqual(st2['zh']['status'], 'dev')

            # Second repo with same folder name gets its own config file without overwriting r1
            eng2 = VersionLogEngine(r2, config_store_dir=cfg_store)
            self.assertNotEqual(eng1.config_path, eng2.config_path)

    def test_backup_lookup_ignores_sibling_prefix(self):
        with tempfile.TemporaryDirectory() as td:
            orig_root = init_workflow.BACKUP_ROOT
            init_workflow.BACKUP_ROOT = Path(td)
            try:
                (Path(td) / 'azu_20261201_100000').mkdir()
                (Path(td) / 'azu_web_20261202_235959').mkdir()
                found = init_workflow.find_latest_repo_backup('azu')
                self.assertIsNotNone(found)
                self.assertEqual(found.name, 'azu_20261201_100000')
            finally:
                init_workflow.BACKUP_ROOT = orig_root


    def test_custom_archive_folder_names_and_folder_layout_move(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            (r / 'logs' / 'U1.7.0').mkdir(parents=True)
            (r / 'logs' / 'U1.7.0' / 'update.md').write_text('## [FEATURE] Active\n', encoding='utf-8')
            (r / 'logs' / 'U1.6.1').mkdir(parents=True)
            (r / 'logs' / 'U1.6.1' / 'update.md').write_text('## [FIX] Old 1\n', encoding='utf-8')
            (r / 'logs' / 'legacy_logs' / 'U1.5' / 'U1.5.0').mkdir(parents=True)
            (r / 'logs' / 'legacy_logs' / 'U1.5' / 'U1.5.0' / 'update.md').write_text('## [FIX] Legacy\n', encoding='utf-8')

            eng = VersionLogEngine(r, config_store_dir=r / '_cfg')
            st = eng.resolve_all()
            self.assertEqual(st['archive_dir'], 'legacy_logs')
            by_ver = {l['version']: l for l in eng.list_logs()}
            self.assertIn('U1.5.0', by_ver)
            self.assertTrue(by_ver['U1.5.0']['archived'])
            self.assertEqual(by_ver['U1.5.0']['archive_dir'], 'legacy_logs')

            # Move folder-layout series U1.6 into custom archive folder 'old'
            res_in = eng.set_series_archived('U1.6', True, archive_dir='old')
            self.assertEqual(res_in['archive_dir'], 'old')
            self.assertTrue((r / 'logs' / 'old' / 'U1.6.1' / 'update.md').is_file())
            # Move it back out
            res_out = eng.set_series_archived('U1.6', False)
            self.assertEqual(res_out['archive_dir'], 'old')
            self.assertTrue((r / 'logs' / 'U1.6.1' / 'update.md').is_file())


    def test_exclude_paths_next_versions_draft_and_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td) / 'feat_proj'
            r.mkdir()
            def git(*args):
                subprocess.run(['git', *args], cwd=r, check=True, capture_output=True)
            git('init')
            git('config', 'user.email', 't@e.com')
            git('config', 'user.name', 'T')
            (r / 'tools' / 'app').mkdir(parents=True)
            (r / 'tools' / 'app' / 'main.py').write_text('x = 1\n', encoding='utf-8')
            (r / 'tools' / 'app' / 'README.md').write_text('# doc\n', encoding='utf-8')
            (r / 'logs' / 'v1.0' / 'v1.0.0').mkdir(parents=True)
            (r / 'logs' / 'v1.0' / 'v1.0.0' / 'update.md').write_text('## [FEATURE] Init\n', encoding='utf-8')
            git('add', '.')
            git('commit', '-m', 'init')
            git('tag', 'v1.0.0')

            eng = VersionLogEngine(r, config_store_dir=r / '_cfg')
            eng.upsert_item({
                'id': 'app',
                'name': 'App',
                'paths': ['tools/app'],
                'exclude_paths': ['*.md'],
            })
            # Modifying README.md should NOT mark app as dev because *.md is excluded
            (r / 'tools' / 'app' / 'README.md').write_text('# doc updated\n', encoding='utf-8')
            st = eng.resolve_all()
            self.assertEqual(st['items'][0]['version_info']['status'], 'released')
            self.assertEqual(st['next_versions']['patch'], 'v1.0.1')
            self.assertEqual(st['next_versions']['minor'], 'v1.1.0')
            self.assertEqual(st['next_versions']['major'], 'v2.0.0')

            # Draft & preflight work cleanly
            draft = eng.generate_log_draft()
            self.assertIn('## add', draft['markdown'])
            pf = eng.preflight_check()
            self.assertIn('checks', pf)
            self.assertTrue(len(pf['checks']) >= 2)


    def test_hub_http_routes_and_zero_inline_svg(self):
        hub_html = _read_html_bundle((WF_ROOT / 'tools/hub.html'))
        self.assertNotIn('<svg', hub_html, 'hub.html should load all SVGs from tools/svgs.json')
        state = tool_runtime.make_auto_close_state()
        srv = ThreadingHTTPServer(('127.0.0.1', 0), init_workflow.make_handler(state))
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        try:
            with urlopen(f'http://127.0.0.1:{port}/') as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode('utf-8')
            self.assertIn('tool-frames', body)
            self.assertIn('window.AZU_WF_SVGS=', body)
            with urlopen(f'http://127.0.0.1:{port}/wizard') as resp:
                self.assertEqual(resp.status, 200)
            with urlopen(f'http://127.0.0.1:{port}/api/hub/status') as resp:
                st = json.loads(resp.read().decode('utf-8'))
            self.assertEqual(len(st['tools']), 21)
            self.assertGreaterEqual(len(st['guides']), 3)
            with urlopen(f'http://127.0.0.1:{port}/api/hub/versions') as resp:
                vers = json.loads(resp.read().decode('utf-8'))
            self.assertIn('hub', vers['targets'])
            with urlopen(f'http://127.0.0.1:{port}/api/hub/guide?file=tools/INTEGRATION_GUIDE.md') as resp:
                g = json.loads(resp.read().decode('utf-8'))
            self.assertTrue(g['ok'])
            self.assertIn('Smart Auto-Close', g['content'])
        finally:
            srv.shutdown()
            srv.server_close()


    def test_bat_chdir_rel_and_build_snapshot_sync_and_by_category(self):
        from scripts.version_log_studio.version_engine import (
            clear_version_cache,
            render_standard_bat,
            resolve_project_versions,
            sync_version_snapshot_for_build,
        )
        bat = render_standard_bat('-m tools.ui_studio.ui_studio', chdir_rel='..\\..')
        self.assertIn('cd /d "%~dp0..\\.."', bat)
        self.assertIn('py -3 -m tools.ui_studio.ui_studio %*', bat)

        with tempfile.TemporaryDirectory() as td:
            r = Path(td) / 'site_demo'
            r.mkdir()
            def git(*args):
                subprocess.run(['git', *args], cwd=r, check=True, capture_output=True)
            git('init')
            git('config', 'user.email', 't@e.com')
            git('config', 'user.name', 'T')
            (r / 'tools' / 'ui').mkdir(parents=True)
            (r / 'tools' / 'ui' / 'app.py').write_text('x=1\n', encoding='utf-8')
            (r / 'logs' / 'U1.0.0').mkdir(parents=True)
            (r / 'logs' / 'U1.0.0' / 'update.md').write_text('## [FEATURE] v1\n', encoding='utf-8')
            git('add', '.')
            git('commit', '-m', 'init')
            git('tag', 'U1.0.0')

            cfg_dir = r / '_cfg'
            eng = VersionLogEngine(r, config_store_dir=cfg_dir)
            eng.upsert_item({'id': 'ui', 'name': 'UI', 'category': 'tool', 'paths': ['tools/ui']})

            # Same version as latest tag -> should NOT write snapshot
            wrote, _ = sync_version_snapshot_for_build(r, config_store_dir=cfg_dir)
            self.assertFalse(wrote)

            # New log U1.1.0 > U1.0.0 -> SHOULD write snapshot
            eng.save_log('U1.1.0', '## [FEATURE] next\n')
            wrote2, sp = sync_version_snapshot_for_build(r, config_store_dir=cfg_dir)
            self.assertTrue(wrote2)
            self.assertTrue(sp.is_file())

            clear_version_cache()
            c = resolve_project_versions(r, config_store_dir=cfg_dir, use_cache=True)
            self.assertIn('by_category', c)
            self.assertIn('ui', c['by_category']['tool'])
            self.assertEqual(c['items']['ui']['site_version'], 'U1.1.0')


    def test_tool_scaffolder_serve_tool_and_azu_base_sync_detection(self):
        from tools import tool_scaffolder
        cfg_store = WF_ROOT / 'config' / 'projects'
        before_cfgs = set(cfg_store.glob('*.json')) if cfg_store.is_dir() else set()
        try:
            self._run_tool_scaffolder_test(tool_scaffolder)
        finally:
            if cfg_store.is_dir():
                for fp in set(cfg_store.glob('*.json')) - before_cfgs:
                    fp.unlink(missing_ok=True)

    def _run_tool_scaffolder_test(self, tool_scaffolder):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / 'new_repo'
            proj.mkdir()
            res = tool_scaffolder.scaffold_tool_to_project(
                proj, 'demo_tool', 'Demo Tool', desc='Test tool', port=8791, wf_root=WF_ROOT
            )
            self.assertTrue(res['ok'])
            self.assertTrue((proj / 'tools' / '_azu_base' / 'base_ui.css').is_file())
            self.assertTrue((proj / 'tools' / '_azu_base' / 'tool_runtime.py').is_file())
            self.assertTrue((proj / 'tools' / 'demo_tool' / 'demo_tool.py').is_file())
            self.assertTrue((proj / 'tools' / 'demo_tool' / 'start_demo_tool.bat').is_file())

            # Generated Python compiles and HTML has zero emojis / zero inline <svg>
            py_src = (proj / 'tools' / 'demo_tool' / 'demo_tool.py').read_text(encoding='utf-8')
            compile(py_src, 'demo_tool.py', 'exec')
            html_src = (proj / 'tools' / 'demo_tool' / 'demo_tool.html').read_text(encoding='utf-8')
            self.assertNotIn('<svg', html_src)
            self.assertIn('azu-base-ui', html_src)

            # Live test make_tool_handler with base_ui.css injection + custom POST
            handler_cls = tool_runtime.make_tool_handler(
                proj / 'tools' / 'demo_tool' / 'demo_tool.html',
                root_dir=proj,
                on_post=lambda p, d: (200, {'ok': True, 'echo': d.get('text')}) if p == '/api/action' else None,
            )
            srv = ThreadingHTTPServer(('127.0.0.1', 0), handler_cls)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                with urlopen(f'http://127.0.0.1:{port}/') as resp:
                    page = resp.read().decode('utf-8')
                self.assertIn('data-azu-wf-shared="css"', page)
                self.assertIn('window.AZU_WF_SVGS=', page)
                req = Request(
                    f'http://127.0.0.1:{port}/api/action',
                    data=json.dumps({'text': 'hello'}).encode('utf-8'),
                    headers={'Content-Type': 'application/json'},
                    method='POST',
                )
                with urlopen(req) as resp:
                    out = json.loads(resp.read().decode('utf-8'))
                self.assertEqual(out['echo'], 'hello')
            finally:
                srv.shutdown()
                srv.server_close()

            # Modify _azu_base/base_ui.css in target -> check_repo_sync_status detects outdated!
            (proj / 'tools' / '_azu_base' / 'base_ui.css').write_text('/* stale */\n', encoding='utf-8')
            st = init_workflow.check_repo_sync_status({
                'target_dir': str(proj),
                'repo_name': 'new_repo',
                'options': {'workflows': []},
            })
            self.assertEqual(st['sync_state'], 'outdated')
            self.assertIn('tools/_azu_base/base_ui.css', st['changed_files'])
            listed = tool_scaffolder.list_project_tools(proj, wf_root=WF_ROOT)
            self.assertTrue(listed['has_azu_base'])
            self.assertTrue(listed['base_outdated'])
            self.assertEqual([t['id'] for t in listed['tools']], ['demo_tool'])
            self.assertTrue(listed['tools'][0]['uses_azu_base'])
            self.assertTrue(listed['tools'][0]['is_tracked'])
            self.assertTrue(listed['current_base_version'])
            self.assertTrue(listed['latest_base_version'])
            self.assertGreaterEqual(listed['base_changed_count'], 1)
            self.assertTrue((proj / 'tools' / '_azu_base' / 'manifest.json').is_file())

            # Preview base sync -> diff includes base_ui.css and marks it for backup
            base_diff = tool_scaffolder.preview_sync_azu_base(proj, wf_root=WF_ROOT)
            self.assertTrue(base_diff['has_changes'])
            self.assertIn('tools/_azu_base/base_ui.css', base_diff['will_backup'])

            # Apply base sync -> creates backup & clears outdated status
            sync_res = tool_scaffolder.sync_azu_base_to_project(proj, wf_root=WF_ROOT)
            self.assertTrue(sync_res['ok'])
            self.assertTrue(sync_res['backup_dir'])
            self.assertTrue((proj / sync_res['backup_dir'] / 'tools' / '_azu_base' / 'base_ui.css').is_file())
            listed_after = tool_scaffolder.list_project_tools(proj, wf_root=WF_ROOT)
            self.assertFalse(listed_after['base_outdated'])

            # Preview scaffold for a second tool -> shows added files cleanly
            prev2 = tool_scaffolder.preview_scaffold_tool(proj, 'second_tool', 'Second Tool', wf_root=WF_ROOT)
            self.assertTrue(prev2['has_changes'])
            self.assertIn('tools/second_tool/second_tool.py', prev2['changed_files'])

            # Register an existing untracked legacy tool & generate missing .bat
            legacy_dir = proj / 'tools' / 'legacy_tool'
            legacy_dir.mkdir(parents=True, exist_ok=True)
            (legacy_dir / 'legacy_tool.py').write_text('print("legacy")\n', encoding='utf-8')
            reg = tool_scaffolder.register_tool_tracking(proj, 'legacy_tool', 'Legacy Tool', include_bat=True, wf_root=WF_ROOT)
            self.assertTrue(reg['version_registered'])
            self.assertEqual(reg['bat_written'], 'tools/legacy_tool/start_legacy_tool.bat')
            self.assertTrue((proj / 'tools' / 'legacy_tool' / 'start_legacy_tool.bat').is_file())

            # Port conflict avoidance + hub_config.json preview/backup + backup restore + cross-project check
            (proj / 'tools' / 'hub_config.json').write_text('{"tools": []}\n', encoding='utf-8')
            prev_hub = tool_scaffolder.preview_scaffold_tool(proj, 'third_tool', 'Third Tool', port=8790, wf_root=WF_ROOT)
            self.assertIn('tools/hub_config.json', prev_hub['changed_files'])
            self.assertIn('tools/hub_config.json', prev_hub['will_backup'])

            listed_ports = tool_scaffolder.list_project_tools(proj, wf_root=WF_ROOT)
            self.assertIn(8791, listed_ports['used_ports'])
            self.assertNotIn(listed_ports['next_suggested_port'], listed_ports['used_ports'])
            self.assertGreaterEqual(len(listed_ports['backups']), 1)

            bid = listed_ports['backups'][0]['id']
            rest_prev = tool_scaffolder.preview_restore_backup(proj, bid)
            self.assertTrue(rest_prev['ok'])
            self.assertTrue(rest_prev['has_changes'])
            rest_res = tool_scaffolder.restore_scaffolder_backup(proj, bid)
            self.assertTrue(rest_res['ok'])
            self.assertIn('tools/_azu_base/base_ui.css', rest_res['restored'])

            batch = tool_scaffolder.check_all_tracked_bases([{'repo_name': 'new_repo', 'target_dir': str(proj)}], wf_root=WF_ROOT)
            self.assertTrue(batch['ok'])
            self.assertEqual(batch['outdated_count'], 1)

            # Pure library folder without HTML/.bat/web_server is skipped by list_project_tools
            lib_dir = proj / 'tools' / 'build'
            lib_dir.mkdir(parents=True, exist_ok=True)
            (lib_dir / 'helper.py').write_text('X = 1\n', encoding='utf-8')
            listed_lib = tool_scaffolder.list_project_tools(proj, wf_root=WF_ROOT)
            self.assertNotIn('build', [t['id'] for t in listed_lib['tools']])

            # .bat launch parser extracts -m module and flags cleanly
            bat_dir = proj / 'tools' / 'tracker_demo'
            bat_dir.mkdir(parents=True, exist_ok=True)
            (bat_dir / 'start_tracker_demo.bat').write_text(
                '@echo off\npython -m tools.tracker_demo.tracker --web %*\n', encoding='utf-8'
            )
            self.assertEqual(
                tool_scaffolder._parse_bat_launch_args(bat_dir),
                ['-m', 'tools.tracker_demo.tracker', '--web'],
            )

            # Batch preview & sync across tracked repos
            prev_all = tool_scaffolder.preview_sync_all_bases([{'repo_name': 'new_repo', 'target_dir': str(proj)}], wf_root=WF_ROOT)
            self.assertTrue(prev_all['has_changes'])
            self.assertEqual(prev_all['target_count'], 1)
            sync_all = tool_scaffolder.sync_all_tracked_bases([{'repo_name': 'new_repo', 'target_dir': str(proj)}], wf_root=WF_ROOT)
            self.assertEqual(sync_all['updated_count'], 1)

            # Staged batch tracking preview/apply (remove demo_tool, then re-add) + bat preview/create
            prev_untrack = tool_scaffolder.preview_tracking_changes(
                proj, [{'id': 'demo_tool', 'name': 'Demo Tool', 'tracked': False}], wf_root=WF_ROOT
            )
            self.assertTrue(prev_untrack['has_changes'])
            self.assertEqual(prev_untrack['removed_ids'], ['demo_tool'])
            app_untrack = tool_scaffolder.apply_tracking_changes(
                proj, [{'id': 'demo_tool', 'name': 'Demo Tool', 'tracked': False}], wf_root=WF_ROOT
            )
            self.assertEqual(app_untrack['removed_ids'], ['demo_tool'])
            listed_un = tool_scaffolder.list_project_tools(proj, wf_root=WF_ROOT)
            demo_after = next(t for t in listed_un['tools'] if t['id'] == 'demo_tool')
            self.assertFalse(demo_after['is_tracked'])

            # Preview & create missing .bat for tracker_demo (remove existing first)
            (bat_dir / 'start_tracker_demo.bat').unlink()
            (bat_dir / 'tracker_demo.py').write_text('print("ok")\n', encoding='utf-8')
            bat_prev = tool_scaffolder.preview_create_tool_bat(proj, 'tracker_demo')
            self.assertTrue(bat_prev['has_changes'])
            bat_res = tool_scaffolder.create_tool_bat(proj, 'tracker_demo')
            self.assertEqual(bat_res['bat_written'], 'tools/tracker_demo/start_tracker_demo.bat')
            self.assertTrue((proj / bat_res['bat_written']).is_file())

    def test_self_release_workflow_wires_log_and_discord_reusables(self):
        rel_yml = WF_ROOT / '.github' / 'workflows' / 'release.yml'
        self.assertTrue(rel_yml.is_file())
        txt = rel_yml.read_text(encoding='utf-8')
        self.assertIn('./.github/workflows/reusable-log-release.yml', txt)
        self.assertIn('./.github/workflows/reusable-discord-release.yml', txt)
        self.assertIn('DISCORD_WEBHOOK', txt)
        self.assertIn('logs/**', txt)
        self.assertIn("inputs.draft == true", txt)
        hub_html = _read_html_bundle((WF_ROOT / 'tools' / 'hub.html'))
        self.assertIn('function renderAnsiHtml(', hub_html)
        self.assertIn('concurrency:', txt)
        studio_html = _read_html_bundle((WF_ROOT / 'scripts' / 'version_log_studio' / 'studio.html'))
        self.assertIn('id="preview-toc"', studio_html)
        self.assertIn('class="toc-dropdown"', studio_html)
        self.assertIn('concurrency:', (WF_ROOT / '.github' / 'workflows' / 'reusable-pages-deploy.yml').read_text(encoding='utf-8'))
        self.assertIn('function jumpEditorToLine(', studio_html)
        self.assertIn("document.getElementById('preview-col')", studio_html)
        gi_txt = (WF_ROOT / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('.azu-backups/', gi_txt)
        diff_js = (WF_ROOT / 'tools' / 'diff_ui.js').read_text(encoding='utf-8')
        self.assertIn('window.AzuSaveGuard', diff_js)
        self.assertIn('buildLocalDiff', diff_js)
        for rel_html in ('tools/embed_studio.html', 'scripts/version_log_studio/studio.html', 'tools/tool_scaffolder.html', 'tools/init_workflow.html'):
            self.assertIn('AzuSaveGuard', _read_html_bundle(WF_ROOT / rel_html))
        self.assertIn('AzuSaveGuard', (WF_ROOT / 'tools' / 'INTEGRATION_GUIDE.md').read_text(encoding='utf-8'))
        shared_js = (WF_ROOT / 'tools' / 'shared_ui.js').read_text(encoding='utf-8')
        self.assertIn('global.azuPageLoading', shared_js)
        self.assertIn('global.azuFetch', shared_js)
        self.assertNotIn("document.getElementById('save-log-btn').click()", studio_html)
        self.assertIn('data-azu-expand="overflow"', studio_html)
        self.assertIn('function syncPreviewScrollToLine(', studio_html)
        self.assertIn('function _computeBlockLineMap(', studio_html)
        self.assertIn("getAttribute('data-azu-expand') === 'overflow'", shared_js)
        self.assertTrue((WF_ROOT / 'scripts' / 'version_log_studio' / 'GUIDE.md').is_file())
        self.assertTrue((WF_ROOT / 'scripts' / 'version_log_studio' / 'GUIDE.zh-Hant.md').is_file())
        self.assertIn('id="p_log_draft" checked', _read_html_bundle((WF_ROOT / 'tools' / 'init_workflow.html')))
        for _g in ('init_workflow', 'embed_studio', 'exif_inspector', 'text_inspector', 'image_tool', 'webp_converter', 'repo_guard'):
            self.assertTrue((WF_ROOT / 'tools' / 'guides' / f'{_g}.md').is_file())
            self.assertTrue((WF_ROOT / 'tools' / 'guides' / f'{_g}.zh-Hant.md').is_file())
        self.assertIn('id="toolIdHint"', (WF_ROOT / 'tools' / 'tool_scaffolder.html').read_text(encoding='utf-8'))
        self.assertIn('.hidden { display: none !important; }', _read_html_bundle((WF_ROOT / 'tools' / 'init_workflow.html')))
        hub_txt = _read_html_bundle((WF_ROOT / 'tools' / 'hub.html'))
        self.assertIn('id="hub-guide-btn"', hub_txt)
        self.assertIn('關閉此工具', hub_txt)
        self.assertIn('關閉其他工具', hub_txt)
        self.assertNotIn('<span>關閉此分頁</span>', hub_txt)
        self.assertNotIn('<span>關閉其他分頁</span>', hub_txt)
        self.assertIn('id="cmd-palette-close"', hub_txt)
        self.assertIn('id="nav-menu-dropdown"', hub_txt)
        self.assertIn('function enterNavBarFocus(', hub_txt)
        from tools import init_workflow
        parsed_self = init_workflow.parse_existing_workflows(str(WF_ROOT))
        self.assertNotIn('description:', parsed_self.get('options', {}).get('logs_dir', ''))

    def test_backup_pruning_hub_autodiscover_and_test_output_modes(self):
        from tools import tool_runtime, hub_server
        with tempfile.TemporaryDirectory() as td:
            broot = Path(td) / 'backups'
            broot.mkdir()
            for i in range(8):
                (broot / f'proj_2026120{i}_120000').mkdir()
            removed = tool_runtime.prune_old_backups(broot, r'^proj_\d{8}_\d{6}$', keep=5)
            self.assertEqual(len(removed), 3)
            remaining = sorted(p.name for p in broot.iterdir())
            self.assertEqual(len(remaining), 5)
            self.assertIn('proj_20261207_120000', remaining)

            troot = Path(td) / 'tools'
            (troot / 'extra_tool').mkdir(parents=True)
            (troot / 'extra_tool' / 'extra_tool.py').write_text('serve_tool()\n', encoding='utf-8')
            (troot / 'extra_tool' / 'extra_tool.html').write_text('<html></html>', encoding='utf-8')
            cfg_path = troot / 'hub_config.json'
            cfg_path.write_text('{"tools": [], "tasks": [], "guides": []}\n', encoding='utf-8')
            loaded = hub_server.load_hub_config(cfg_path)
            self.assertEqual([t['id'] for t in loaded['tools']], ['extra_tool'])
            self.assertTrue(loaded['tools'][0]['auto_discovered'])

            from tools import init_workflow
            orig_bk_root = init_workflow.BACKUP_ROOT
            try:
                init_workflow.BACKUP_ROOT = Path(td) / 'wf_bk'
                proj_dir = Path(td) / 'demo_repo'
                (proj_dir / '.github' / 'workflows').mkdir(parents=True)
                (proj_dir / '.github' / 'workflows' / 'ci.yml').write_text('name: CI\n', encoding='utf-8')
                bk_path = Path(init_workflow.backup_existing_workflows(proj_dir, ['.github/workflows/ci.yml']))
                self.assertTrue(bk_path.parent.name.startswith('demo_repo_'))
                self.assertEqual(init_workflow.find_latest_repo_backup('demo_repo'), bk_path)
            finally:
                init_workflow.BACKUP_ROOT = orig_bk_root

    def test_version_state_machine_release_dev_and_log_rename(self):
        from scripts.version_log_studio.version_engine import VersionLogEngine
        with tempfile.TemporaryDirectory() as td:
            r = Path(td) / 'ver_proj'
            r.mkdir()
            subprocess.run(['git', 'init'], cwd=r, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(['git', 'config', 'user.email', 't@t.com'], cwd=r, check=True)
            subprocess.run(['git', 'config', 'user.name', 't'], cwd=r, check=True)
            (r / 'app.py').write_text('x = 1\n', encoding='utf-8')
            subprocess.run(['git', 'add', '.'], cwd=r, check=True)
            subprocess.run(['git', 'commit', '-m', 'init'], cwd=r, check=True, stdout=subprocess.DEVNULL)
            subprocess.run(['git', 'tag', 'U1.2.0'], cwd=r, check=True)

            eng = VersionLogEngine(r, config_store_dir=Path(td) / 'cfg')
            eng.upsert_item({'id': 'app', 'name': 'App', 'paths': ['app.py']})
            self.assertEqual(eng.resolve_all()['items'][0]['version_info']['version'], 'U1.2.0')

            (r / 'app.py').write_text('x = 2\n', encoding='utf-8')
            self.assertEqual(eng.resolve_all()['items'][0]['version_info']['version'], 'U1.2.0-dev')

            eng.save_log('U1.3.0', '## [FEATURE] next\n', {'version': 'U1.3.0', 'status': 'FEATURE'})
            self.assertEqual(eng.resolve_all()['items'][0]['version_info']['version'], 'U1.3.0')

            eng.rename_log('U1.3.0', 'U1.2.1')
            self.assertEqual(eng.resolve_all()['items'][0]['version_info']['version'], 'U1.2.1')

    def test_save_log_preserves_manual_detail_version(self):
        from scripts.version_log_studio import version_engine
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            eng = version_engine.VersionLogEngine(root)
            eng.save_log("U1.7.6", "## add\n- Draft item\n", detail={
                "version": "U1.7.5.1",
                "status": "FEATURE",
                "date": "2026-12-03",
                "description": "Draft",
                "__replace_extra__": True,
            })
            read = eng.read_log("U1.7.6")
            self.assertEqual(read["detail"]["version"], "U1.7.5.1")

    def test_generate_log_draft_conventional_commits_grouping(self):
        from unittest import mock
        from scripts.version_log_studio import version_engine
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            eng = version_engine.VersionLogEngine(root)
            sample_commits = "\n".join([
                "feat(ui): add theme palette modal",
                "fix: prevent double snapshot",
                "refactor(core)!: drop legacy v0 parser",
                "perf: cache scanned regex",
                "docs: update GUIDE.md",
                "revert: old experimental button",
                "misc tweaks without prefix",
            ])
            with mock.patch.object(eng, "resolve_all", return_value={
                "in_git": True,
                "latest_tag": "v1.0.0",
                "items": [],
                "next_versions": {"patch": "v1.0.1"},
            }), mock.patch.object(version_engine, "_run_git", return_value=sample_commits):
                res = eng.generate_log_draft(version="v2.0.0")
            md = res["markdown"]
            self.assertTrue(md.startswith("# [MAJOR] v2.0.0\n"))
            self.assertEqual(res["commit_count"], 7)
            self.assertEqual(list(res["groups"].keys()), [
                "add", "fix", "change / update", "refactor", "adjust", "remove", "notice"
            ])
            self.assertIn("## add\n\n1. **(ui)** add theme palette modal", md)
            self.assertIn("## fix\n\n1. prevent double snapshot", md)
            self.assertIn("## refactor\n\n1. [BREAKING] **(core)** drop legacy v0 parser", md)
            self.assertIn("## adjust\n\n1. cache scanned regex", md)
            self.assertIn("## remove\n\n1. old experimental button", md)
            self.assertIn("## notice\n\n1. update GUIDE.md", md)

            # Pure fix commits infer [FIX]
            with mock.patch.object(eng, "resolve_all", return_value={
                "in_git": True, "latest_tag": "", "items": [], "next_versions": {"patch": "v1.0.1"},
            }), mock.patch.object(version_engine, "_run_git", return_value="fix: tiny bug"):
                res_fix = eng.generate_log_draft()
            self.assertTrue(res_fix["markdown"].startswith("# [FIX] v1.0.1\n"))

    def test_resolve_media_file_and_traversal_rejection(self):
        from scripts.version_log_studio import studio_server, version_engine
        with tempfile.TemporaryDirectory() as outer:
            outer_p = Path(outer)
            root = outer_p / "repo"
            root.mkdir()
            (outer_p / "secret.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (root / "assets").mkdir()
            png_bytes = b"\x89PNG\r\n\x1a\nTEST"
            (root / "assets" / "demo.png").write_bytes(png_bytes)
            (root / "assets" / "icon.svg").write_text("<svg></svg>", encoding="utf-8")
            (root / "notes.txt").write_text("hello", encoding="utf-8")
            eng = version_engine.VersionLogEngine(root)
            (root / "assets" / "my pic.png").write_bytes(png_bytes)
            eng.save_log("v1.0.0", "# v1.0.0\n", detail={"status": "NEW"})
            md_p, _, _ = eng._resolve_log_target("v1.0.0", eng.load_config())
            log_shot = md_p.parent / "shot.png"
            log_shot.write_bytes(png_bytes)
            data, ctype, is_svg = studio_server.resolve_media_file(eng, "assets/demo.png")
            self.assertEqual(data, png_bytes)
            data_sp, _, _ = studio_server.resolve_media_file(eng, "assets/my%20pic.png")
            self.assertEqual(data_sp, png_bytes)
            data_log, _, _ = studio_server.resolve_media_file(eng, "shot.png", version="v1.0.0")
            self.assertEqual(data_log, png_bytes)
            data_title, _, _ = studio_server.resolve_media_file(eng, 'assets/demo.png "caption"')
            self.assertEqual(data_title, png_bytes)
            data_angle, _, _ = studio_server.resolve_media_file(eng, '<assets/my pic.png> "title"')
            self.assertEqual(data_angle, png_bytes)
            self.assertEqual(ctype, "image/png")
            self.assertFalse(is_svg)
            _, svg_ctype, is_svg2 = studio_server.resolve_media_file(eng, "assets/icon.svg")
            self.assertEqual(svg_ctype, "image/svg+xml")
            self.assertTrue(is_svg2)
            with self.assertRaises(ValueError):
                studio_server.resolve_media_file(eng, "../secret.png")
            with self.assertRaises(ValueError):
                studio_server.resolve_media_file(eng, "notes.txt")
            with self.assertRaises(FileNotFoundError):
                studio_server.resolve_media_file(eng, "assets/missing.png")

    def test_vls_layout_tabs_and_embed_target_sync_contracts(self):
        import io
        from tools import embed_studio as _es

        # 1. _extract_repo_workflow_context exposes resolved target_dir & _ep_load_local_log defaults empty target_dir
        ctx = _es._extract_repo_workflow_context(WF_ROOT)
        self.assertEqual(Path(ctx['target_dir']).resolve(), WF_ROOT.resolve())

        class _DummyHandler:
            def __init__(self):
                self.status = None
                self.headers = {}
                self.wfile = io.BytesIO()
            def send_response(self, code): self.status = code
            def send_header(self, k, v): self.headers[k] = v
            def end_headers(self): pass

        h = _DummyHandler()
        _es._ep_load_local_log(h, {'target_dir': '', 'version': ''})
        self.assertEqual(h.status, 200)
        payload = json.loads(h.wfile.getvalue().decode('utf-8'))
        self.assertTrue(payload.get('ok'))
        self.assertTrue(payload.get('release', {}).get('folder_version'))

        # 2. studio.html 3-tab structure, sidebar sub-tabs, collapsible meta-strip, dropdown tag-bar, scroll chain
        studio_html = _read_html_bundle((WF_ROOT / 'scripts' / 'version_log_studio' / 'studio.html'))
        for token in (
            'data-tab="workspace"',
            'data-tab="embed"',
            'data-tab="workflow"',
            'data-side-tab="logs"',
            'data-side-tab="items"',
            'id="side-collapse-btn"',
            'id="side-expand-inline-btn"',
            'id="meta-strip-box"',
            'id="sec-menu-wrap"',
            'id="tag-menu-wrap"',
            'azu-set-target',
            'syncEmbedTabTarget(',
            'grid-template-rows: minmax(0, 1fr)',
            'azu-block-card lb-card',
            'detail: _currentDetailObj()',
            'getLogSectionPresets().map',
        ):
            self.assertIn(token, studio_html, f'studio.html missing {token}')
        self.assertNotIn('renderPaletteUI()', studio_html)

        # 3. embed_studio.html target sync & trilingual archived/empty labels
        es_html = _read_html_bundle((WF_ROOT / 'tools' / 'embed_studio.html'))
        for token in (
            'azu-set-target',
            'renderVersionSelectOptions',
            'tag_archived',
            'no_local_logs',
            'btn_goto_workflow',
            'btn_hide_preview',
            'btn_show_preview',
            'id="backWizardLink"',
        ):
            self.assertIn(token, es_html, f'embed_studio.html missing {token}')
        for _lc in ('zh-Hant', 'en', 'ja'):
            _ed = json.loads((WF_ROOT / 'tools' / 'locales' / f'{_lc}.json').read_text(encoding='utf-8'))['embed']['dict']
            self.assertTrue(_ed.get('tag_archived') and _ed.get('no_local_logs'), _lc)

        # 4. shared_ui.js relays azu-lang to nested child iframes even when fromParent is true
        shared_js = (WF_ROOT / 'tools' / 'shared_ui.js').read_text(encoding='utf-8')
        self.assertIn('_ignoreSource', shared_js)
        self.assertIn('_lastBroadcastLang', shared_js)

        # 5. Round-2 UI polish contracts (compact header, repo badge & scope hint, searchable grouped version picker,
        #    block view batch collapse + section drag + empty drop, shortcuts, ed-more, standalone guard)
        for token in (
            'id="snap-card"',
            'id="goto-snap-btn"',
            'id="ed-more-wrap"',
            'id="standalone-hub-hint"',
            'id="lb-expand-all-btn"',
            'id="lb-collapse-all-btn"',
            'lb-sec-handle',
            'lb-empty-drop',
            '_revealTrackingSidebar',
        ):
            self.assertIn(token, studio_html, f'studio.html missing round-2 {token}')
        for token in (
            'id="embPreviewRepoPill"',
            'id="embScopeHintBtn"',
            'id="embVerPickerWrap"',
            'id="embVerSearchInput"',
            'syncPreviewScopeHint',
            'azuBindSearchPicker',
            'grp_active_vers',
            'scope_hint_override',
        ):
            self.assertIn(token, es_html, f'embed_studio.html missing round-2 {token}')
        for _lc in ('zh-Hant', 'en', 'ja'):
            _ed = json.loads((WF_ROOT / 'tools' / 'locales' / f'{_lc}.json').read_text(encoding='utf-8'))['embed']['dict']
            self.assertTrue(_ed.get('grp_active_vers') and _ed.get('scope_hint_override'), _lc)


    def test_preflight_wizard_and_guide_section_jump(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            subprocess.run(['git', 'init'], cwd=r, check=True, capture_output=True)
            subprocess.run(['git', 'config', 'user.email', 'test@example.com'], cwd=r, check=True, capture_output=True)
            subprocess.run(['git', 'config', 'user.name', 'Tester'], cwd=r, check=True, capture_output=True)
            (r / 'version.json').write_text('{"version": "U0.0.3"}\n', encoding='utf-8')
            (r / 'logs' / 'U0.0' / 'U0.0.4').mkdir(parents=True)
            (r / 'logs' / 'U0.0' / 'U0.0.4' / 'update.md').write_text('# [FEATURE] Test\n\n## add\n1. Item\n', encoding='utf-8')
            (r / 'logs' / 'U0.0' / 'U0.0.4' / 'detail.json').write_text(
                '{"version": "U0.0.4", "status": "feature", "hidden": true, "description": "Demo"}\n',
                encoding='utf-8',
            )
            eng = VersionLogEngine(r, config_store_dir=r / '.cfg')
            eng.save_config({'items': [{'id': 'app', 'label': 'App', 'paths': ['version.json']}]})
            pf1 = eng.preflight_check()
            self.assertTrue(pf1['summary']['latest_hidden'])
            self.assertFalse(pf1['summary']['version_synced'])
            self.assertFalse(pf1['summary']['snapshot_synced'])
            self.assertGreater(pf1['summary']['dirty_count'], 0)

            res_unhide = eng.unhide_latest_log()
            self.assertFalse(res_unhide['preflight']['summary']['latest_hidden'])
            res_sync = eng.sync_site_version()
            self.assertTrue(res_sync['preflight']['summary']['version_synced'])
            eng.write_snapshot(release_tag='U0.0.4')
            pf2 = eng.preflight_check()
            self.assertTrue(pf2['summary']['snapshot_synced'])

            res_commit = eng.git_commit_all('chore(release): U0.0.4')
            self.assertTrue(res_commit['ok'])
            self.assertEqual(res_commit['preflight']['summary']['dirty_count'], 0)

        repo_root = Path(__file__).resolve().parent.parent
        studio_html = _read_html_bundle((repo_root / 'scripts' / 'version_log_studio' / 'studio.html'))
        for token in (
            'data-guide-tool="version-log"',
            'data-guide-section="1."',
            'id="preflightModal"',
            'id="pf-prepare-btn"',
            '/preflight/commit',
            '/preflight/push',
        ):
            self.assertIn(token, studio_html)

        shared_js = (repo_root / 'tools' / 'shared_ui.js').read_text(encoding='utf-8')
        self.assertIn('jumpToGuideSection', shared_js)
        self.assertIn('guideTool', shared_js)
        import shutil
        if shutil.which('node'):
            for idx, blk in enumerate(re.findall(r'<script\b[^>]*>([\s\S]*?)</script>', studio_html)):
                if not blk.strip():
                    continue
                with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=True) as tf:
                    tf.write(blk)
                    tf.flush()
                    chk = subprocess.run(['node', '--check', tf.name], capture_output=True, text=True)
                    self.assertEqual(chk.returncode, 0, f'studio.html script {idx} JS syntax error: {chk.stderr}')
        self.assertIn('id="preflight-btn" class="azu-btn primary pf-hero-btn"', studio_html)
        self.assertIn('id="pf-live-term"', studio_html)
        self.assertIn("d.type === 'azu-vls-switch-tab'", studio_html)
        for tok in ('id="pf-busy-pill"', 'id="pf-term-toggle"', 'id="pf-term-stop"', '/action-cancel', 'window.azuApplyI18n(pfDlgEl)'):
            self.assertIn(tok, studio_html)
        i18n_html = _read_html_bundle((repo_root / 'tools' / 'i18n_studio.html'))
        self.assertIn('class="guide-modal"', i18n_html)
        self.assertIn('data-guide-tool="i18n-studio"', i18n_html)
        en_i18n_g = tool_runtime.resolve_localized_guide(repo_root / 'tools' / 'I18N_GUIDE.md', 'en')
        zh_i18n_g = tool_runtime.resolve_localized_guide(repo_root / 'tools' / 'I18N_GUIDE.md', 'zh-TW')
        self.assertEqual(en_i18n_g.name, 'I18N_GUIDE.md')
        self.assertEqual(zh_i18n_g.name, 'I18N_GUIDE.zh-Hant.md')
        self.assertIn('Localization Dictionary', en_i18n_g.read_text(encoding='utf-8'))
        self.assertIn('多語系對照與擴充指南', zh_i18n_g.read_text(encoding='utf-8'))
        iw_html = _read_html_bundle((repo_root / 'tools' / 'init_workflow.html'))
        for token in ('id="embBackBtn"', 'id="embUndoBtn"', 'class="azu-ta-toggle-btn" id="codeExpandBtn"', 'data-i18n="init.dict.btn_write"'):
            self.assertIn(token, iw_html)
        en_loc = json.loads((repo_root / 'tools' / 'locales' / 'en.json').read_text(encoding='utf-8'))
        self.assertEqual(en_loc['init']['dict']['btn_write'], 'Write & Sync .github/workflows/')
        if shutil.which('node'):
            for idx, blk in enumerate(re.findall(r'<script\b[^>]*>([\s\S]*?)</script>', iw_html)):
                if not blk.strip():
                    continue
                with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=True) as tf:
                    tf.write(blk)
                    tf.flush()
                    chk2 = subprocess.run(['node', '--check', tf.name], capture_output=True, text=True)
                    self.assertEqual(chk2.returncode, 0, f'init_workflow.html script {idx} JS syntax error: {chk2.stderr}')


    def test_preflight_syncs_unsaved_editor_state_and_unhide_bidirectionally(self):
        html = _read_html_bundle((WF_ROOT / 'scripts' / 'version_log_studio' / 'studio.html'))
        self.assertNotIn('lb-add-inp', html)
        self.assertIn('const addBlockAndFocus = (blk, focusSel) =>', html)
        self.assertIn('window.azuBindPointerDrag(wrap', html)
        for token in (
            'function getEditorStagedPreflightInfo(s)',
            'pf-unsaved-banner',
            'pf-save-recheck-btn',
            'pf-unsaved-inline',
            'delete origObj.hidden;',
            'syncLogDirty();',
            'onSaved: () => openPreflightWizard()',
        ):
            self.assertIn(token, html)
        self.assertNotIn('await saveActiveLogWithDiff();\n    await openPreflightWizard();', html)

    def test_prune_missing_items_removes_only_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init"], cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=root, check=True)
            (root / "keep.py").write_text("x = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "keep.py"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            eng = VersionLogEngine(root, config_store_dir=root / "_cfg")
            eng.upsert_item({"id": "keeper", "name": "Keeper", "paths": ["keep.py"]})
            eng.upsert_item({"id": "ghost", "name": "Ghost", "paths": ["gone.py"]})
            pf1 = eng.preflight_check()
            self.assertFalse(pf1["ok"])
            self.assertTrue(any(c["title"] == "Tracked item path missing" for c in pf1["checks"]))
            res = eng.prune_missing_items()
            self.assertTrue(res["ok"])
            self.assertEqual(res["removed"], ["ghost"])
            cfg = eng.load_config()
            self.assertEqual([it["id"] for it in cfg["items"]], ["keeper"])
            self.assertFalse(any(c["title"] == "Tracked item path missing" for c in res["preflight"]["checks"]))

    def test_preflight_discard_files_backs_up_and_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init"], cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=root, check=True)
            (root / "tracked.txt").write_text("orig\n", encoding="utf-8")
            subprocess.run(["git", "add", "tracked.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            (root / "tracked.txt").write_text("modified\n", encoding="utf-8")
            eng = VersionLogEngine(root, config_store_dir=root / "_cfg")
            dres = eng.git_file_diff("tracked.txt")
            self.assertTrue(dres["ok"])
            self.assertTrue(dres.get("file_diffs"))
            ares = eng.git_apply_file_text("tracked.txt", "partial\n")
            self.assertTrue(ares["ok"], ares)
            self.assertEqual((root / "tracked.txt").read_text(encoding="utf-8"), "partial\n")
            self.assertTrue((root / ares["backup_rel"]).is_file())
            s1 = eng.git_stage_file("tracked.txt", unstage=False)
            self.assertTrue(s1["ok"] and s1["staged"])
            self.assertTrue(any(f["path"] == "tracked.txt" and f.get("staged") for f in s1["preflight"]["summary"]["dirty_files"]))
            s2 = eng.git_stage_file("tracked.txt", unstage=True)
            self.assertTrue(s2["ok"] and not s2["staged"])
            (root / "untracked.txt").write_text("temp\n", encoding="utf-8")
            bad = eng.git_discard_files(["../escape.txt"])
            self.assertFalse(bad["ok"])
            res = eng.git_discard_files(["tracked.txt", "untracked.txt"])
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["count"], 2)
            self.assertEqual((root / "tracked.txt").read_text(encoding="utf-8"), "orig\n")
            self.assertFalse((root / "untracked.txt").exists())
            self.assertEqual(len(res["backups"]), 2)
            for b_rel in res["backups"]:
                self.assertTrue((root / b_rel).is_file())

    def test_git_fetch_remote_and_preflight_fetch_route(self):
        from scripts.version_log_studio.studio_server import handle_vls_post

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # 1. Non-git directory returns safely without error
            plain = tmp_path / "plain"
            plain.mkdir()
            eng_plain = VersionLogEngine(plain, config_store_dir=tmp_path / "_cfg_plain")
            r_plain = eng_plain.git_fetch_remote()
            self.assertTrue(r_plain["ok"])
            self.assertFalse(r_plain["fetched"])
            self.assertEqual(r_plain.get("reason"), "not_git")

            # 2. Real bare remote + two clones: detects remote commit/tag update
            bare = tmp_path / "remote.git"
            subprocess.run(["git", "init", "--bare", str(bare)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            c1 = tmp_path / "clone1"
            subprocess.run(["git", "clone", str(bare), str(c1)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=c1, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=c1, check=True)
            (c1 / "a.txt").write_text("v1\n", encoding="utf-8")
            subprocess.run(["git", "add", "a.txt"], cwd=c1, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=c1, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "push", "origin", "HEAD"], cwd=c1, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            c2 = tmp_path / "clone2"
            subprocess.run(["git", "clone", str(bare), str(c2)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=c2, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=c2, check=True)
            (c2 / "a.txt").write_text("v2\n", encoding="utf-8")
            subprocess.run(["git", "add", "a.txt"], cwd=c2, check=True)
            subprocess.run(["git", "commit", "-m", "remote update"], cwd=c2, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "push", "origin", "HEAD"], cwd=c2, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            eng_c1 = VersionLogEngine(c1, config_store_dir=tmp_path / "_cfg_c1")
            code, payload = handle_vls_post(eng_c1, "/preflight/fetch", {})
            self.assertEqual(int(code), 200)
            self.assertTrue(payload["ok"] and payload["fetched"] and payload["changed"], payload)

            # Second fetch with no new remote refs reports changed=False
            code2, payload2 = handle_vls_post(eng_c1, "/preflight/fetch", {})
            self.assertEqual(int(code2), 200)
            self.assertTrue(payload2["ok"] and payload2["fetched"] and not payload2["changed"], payload2)

        repo_root = Path(__file__).resolve().parents[1]
        preflight_js = (repo_root / "scripts" / "version_log_studio" / "assets" / "studio_preflight.js").read_text(encoding="utf-8")
        self.assertIn("function _vlsScheduleBgGitFetch(", preflight_js)
        self.assertIn("/preflight/fetch", preflight_js)
        ws_js = (repo_root / "scripts" / "version_log_studio" / "assets" / "studio_workspace.js").read_text(encoding="utf-8")
        self.assertIn("_vlsScheduleBgGitFetch", ws_js)

    def test_sticky_aware_scroll_jump_helper_and_vls_blocks(self):
        """azuScrollCardIntoView must auto-clear sticky toolbars and VLS block jump must use it."""
        repo_root = Path(__file__).resolve().parents[1]
        layout_js = (repo_root / "tools" / "shared_ui_layout.js").read_text(encoding="utf-8")
        self.assertIn("function azuMeasureStickyTop(", layout_js)
        self.assertIn("global.azuMeasureStickyTop = azuMeasureStickyTop", layout_js)
        self.assertIn("align === 'start'", layout_js)
        self.assertIn("cfg.stickyOffset", layout_js)

        base_css = (repo_root / "tools" / "base_ui.css").read_text(encoding="utf-8")
        self.assertIn("scroll-padding-top: 56px;", base_css)

        core_js = (repo_root / "scripts" / "version_log_studio" / "assets" / "studio_core.js").read_text(encoding="utf-8")
        self.assertIn("window.azuScrollCardIntoView(wrap, target, { align: 'start', padTop: 12, sync: true })", core_js)
        self.assertIn("window.azuScrollCardIntoView(blocksWrap, nextRow || field, { align: 'nearest', padTop: 12, padBottom: 20, sync: true })", core_js)

        # Functional Node.js verification against real shared_ui_modals.js
        node_bin = shutil.which("node")
        if node_bin:
            script = r"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync('tools/shared_ui_layout.js', 'utf8');
const ctx = {
  window: {},
  document: {},
  getComputedStyle: (el) => ({ position: el._pos || 'static' }),
};
ctx.window = ctx;
vm.runInNewContext(code, ctx);

let scrolledTo = null;
const toolbar = {
  _pos: 'sticky',
  hidden: false,
  offsetParent: {},
  getBoundingClientRect: () => ({ top: 100, bottom: 146, height: 46 }),
  contains: () => false,
};
const target = {
  _pos: 'static',
  hidden: false,
  offsetParent: {},
  getBoundingClientRect: () => ({ top: 420, bottom: 520, height: 100 }),
};
const container = {
  clientHeight: 400,
  scrollTop: 0,
  children: [toolbar, target],
  querySelectorAll: () => [toolbar],
  getBoundingClientRect: () => ({ top: 100, bottom: 500, height: 400 }),
  scrollTo: (arg) => { scrolledTo = arg; },
};

const measured = ctx.azuMeasureStickyTop(container, null, target);
if (measured !== 46) throw new Error('expected stickyTop=46, got ' + measured);

ctx.azuScrollCardIntoView(container, target, { align: 'start', padTop: 12, sync: true });
// target cardTop = (420 - 100) + 0 = 320; effTop = 46 + 12 = 58; destTop = 262
if (!scrolledTo || scrolledTo.top !== 262) {
  throw new Error('expected destTop=262, got ' + JSON.stringify(scrolledTo));
}

// Explicit stickyOffset override
scrolledTo = null;
ctx.azuScrollCardIntoView(container, target, { align: 'start', padTop: 10, stickyOffset: 80, sync: true });
if (!scrolledTo || scrolledTo.top !== 230) {
  throw new Error('expected override destTop=230, got ' + JSON.stringify(scrolledTo));
}
console.log('OK');
"""
            res = subprocess.run([node_bin, "-e", script], cwd=repo_root, capture_output=True, text=True, check=True)
            self.assertEqual(res.stdout.strip(), "OK")

            # Verify stacked sticky bars + auto scroll parent + horizontal azuScrollItemIfClipped padLeft/padRight
            script2 = r"""
const fs = require('fs');
const vm = require('vm');
const modCode = fs.readFileSync('tools/shared_ui_layout.js', 'utf8');
const ctx = {
  window: {},
  document: { scrollingElement: null, documentElement: null, body: null },
  innerHeight: 600,
  scrollY: 0,
  getComputedStyle: (el) => ({ position: el._pos || 'static', overflowY: el._ovY || 'visible' }),
};
ctx.window = ctx;
vm.runInNewContext(modCode, ctx);

const topbar = { _pos: 'sticky', hidden: false, offsetParent: {}, getBoundingClientRect: () => ({ top: 0, bottom: 48, height: 48 }), contains: () => false };
const subbar = { _pos: 'sticky', hidden: false, offsetParent: {}, getBoundingClientRect: () => ({ top: 48, bottom: 88, height: 40 }), contains: () => false };
const midSticky = { _pos: 'sticky', hidden: false, offsetParent: {}, getBoundingClientRect: () => ({ top: 360, bottom: 390, height: 30 }), contains: () => false };
let scrolled = null;
const pane = {
  _ovY: 'auto',
  clientHeight: 500,
  scrollHeight: 1500,
  scrollTop: 0,
  children: [topbar, subbar, midSticky],
  querySelectorAll: () => [topbar, subbar, midSticky],
  getBoundingClientRect: () => ({ top: 0, bottom: 500, height: 500 }),
  scrollTo: (a) => { scrolled = a; },
};
const row = {
  parentElement: pane,
  getBoundingClientRect: () => ({ top: 400, bottom: 440, height: 40 }),
};
const stacked = ctx.azuMeasureStickyTop(pane, null, row);
if (stacked !== 88) throw new Error('expected stacked=88, got ' + stacked);
ctx.azuScrollCardIntoView(null, row, { align: 'start', padTop: 12, sync: true });
if (!scrolled || scrolled.top !== 300) throw new Error('expected auto-parent destTop=300, got ' + JSON.stringify(scrolled));

// Unpinned sticky toolbar under a preamble (at scrollTop=0) must still be accounted for on first jump to a lower target
const vlsCtx = {
  window: {},
  document: { scrollingElement: null, documentElement: null, body: null },
  innerHeight: 650,
  scrollY: 0,
  getComputedStyle: (el) => ({ position: el._pos || 'static', top: el._top || 'auto', overflowY: el._ovY || 'visible' }),
};
vlsCtx.window = vlsCtx;
vm.runInNewContext(modCode, vlsCtx);
let vlsScrolled = null;
const vlsWrap = {
  _ovY: 'auto',
  clientHeight: 600,
  scrollHeight: 2400,
  scrollTop: 0,
  getBoundingClientRect: () => ({ top: 100, bottom: 700, height: 600 }),
  scrollTo: (a) => { vlsScrolled = a; },
};
const vlsToolbar = {
  _pos: 'sticky',
  _top: '0px',
  hidden: false,
  offsetParent: {},
  parentElement: vlsWrap,
  getBoundingClientRect: () => ({ top: 240, bottom: 278, height: 38 }),
  contains: () => false,
};
const vlsPreamble = {
  parentElement: vlsWrap,
  getBoundingClientRect: () => ({ top: 112, bottom: 230, height: 118 }),
  compareDocumentPosition: (other) => (other === vlsToolbar ? 4 : 0),
};
const vlsItem1 = {
  parentElement: vlsWrap,
  getBoundingClientRect: () => ({ top: 340, bottom: 520, height: 180 }),
  compareDocumentPosition: (other) => (other === vlsToolbar ? 2 : 0),
};
vlsWrap.children = [vlsPreamble, vlsToolbar, vlsItem1];
vlsWrap.querySelectorAll = () => [vlsToolbar];
const predictedSticky = vlsCtx.azuMeasureStickyTop(vlsWrap, null, vlsItem1);
if (predictedSticky !== 38) throw new Error('expected predictedSticky=38, got ' + predictedSticky);
vlsCtx.azuScrollCardIntoView(vlsWrap, vlsItem1, { align: 'start', padTop: 12, sync: true });
// cardTop = (340 - 100) + 0 = 240; effTop = 38 + 12 = 50; destTop = 190
if (!vlsScrolled || vlsScrolled.top !== 190) throw new Error('expected first-jump destTop=190, got ' + JSON.stringify(vlsScrolled));
// Target above the sticky toolbar must NOT reserve space for it
const aboveSticky = vlsCtx.azuMeasureStickyTop(vlsWrap, null, vlsPreamble);
if (aboveSticky !== 0) throw new Error('expected aboveSticky=0, got ' + aboveSticky);
console.log('OK2');
"""
            res2 = subprocess.run([node_bin, "-e", script2], cwd=repo_root, capture_output=True, text=True, check=True)
            self.assertEqual(res2.stdout.strip(), "OK2")

        shared_js = (repo_root / "tools" / "shared_ui.js").read_text(encoding="utf-8")
        self.assertIn("global.azuMountGuideToc = function (tocListEl, contentEl, headings, opts)", shared_js)
        self.assertIn("const topInset = typeof cfg.topInset === 'number'", shared_js)
        self.assertIn("const padLeft = (typeof cfg.padLeft === 'number')", shared_js)

        diff_js = (repo_root / "tools" / "diff_ui.js").read_text(encoding="utf-8")
        self.assertIn('window.azuScrollCardIntoView(scroller, target', diff_js)

        self.assertIn("body:has(.azu-float-bar.is-open) :is(.azu-block-wrap, .azu-list, .tbl-wrap, .gw-list)", base_css)
        for rel in (
            "tools/repo_docs_studio_assets/repo_docs_studio.js",
            "tools/git_workbench_assets/gw_core.js",
            "tools/i18n_studio_assets/i18n_studio.js",
            "tools/exif_inspector_assets/exif_inspector.js",
            "tools/hub_assets/hub_core.js",
            "tools/hub_assets/hub_tasks.js",
            "tools/embed_studio_assets/embed_studio.js",
            "tools/svg_studio_assets/svg_studio.js",
        ):
            self.assertIn("window.azuScrollCardIntoView(", (repo_root / rel).read_text(encoding="utf-8"), rel)

        wiz_js = (repo_root / "tools" / "init_workflow_assets" / "wizard_core.js").read_text(encoding="utf-8")
        self.assertIn("window.azuScrollCardIntoView(null, card, { align: 'start'", wiz_js)

        if node_bin:
            script3 = r"""
const fs = require('fs');
const vm = require('vm');
const core = fs.readFileSync('scripts/version_log_studio/assets/studio_core.js', 'utf8');
const mdJs = fs.readFileSync('tools/markdown.js', 'utf8');
const ctx = { window: {}, document: { getElementById: () => null } };
ctx.window = ctx;
vm.runInNewContext(mdJs, ctx);
const mStart = core.indexOf('function _matchFenceLine(');
const mEnd = core.indexOf('function _isFenceClose(');
const f1 = core.slice(mStart, core.indexOf('function mapScopeTabLabel('));
const f2 = core.slice(core.indexOf('function _parseSectionBlocks('), core.indexOf('function applyMdFromBlocks('));
vm.runInNewContext(f1 + '\n' + f2, ctx);

const sample = [
  '## add',
  '',
  '1. First item',
  '2. Second item',
  '',
  '## adjust',
  '',
  '1. Third item',
  '2. Fourth item',
  '',
  '## fix',
  '',
  '1. Fifth item',
].join('\n');

const doc = ctx.parseLogMdToDoc(sample);
const lm = doc._parsedLineMap;
if (lm.get('sec:flat:0') !== 1) throw new Error('sec 0 expected 1, got ' + lm.get('sec:flat:0'));
if (lm.get('blk:flat:0:0') !== 3) throw new Error('blk 0:0 expected 3, got ' + lm.get('blk:flat:0:0'));
if (lm.get('blk:flat:0:1') !== 4) throw new Error('blk 0:1 expected 4, got ' + lm.get('blk:flat:0:1'));
if (lm.get('sec:flat:1') !== 6) throw new Error('sec 1 expected 6, got ' + lm.get('sec:flat:1'));
if (lm.get('blk:flat:1:0') !== 8) throw new Error('blk 1:0 expected 8, got ' + lm.get('blk:flat:1:0'));
if (lm.get('blk:flat:1:1') !== 9) throw new Error('blk 1:1 expected 9, got ' + lm.get('blk:flat:1:1'));
if (lm.get('sec:flat:2') !== 11) throw new Error('sec 2 expected 11, got ' + lm.get('sec:flat:2'));
if (lm.get('blk:flat:2:0') !== 13) throw new Error('blk 2:0 expected 13, got ' + lm.get('blk:flat:2:0'));
console.log('OK3');
"""
            res3 = subprocess.run([node_bin, "-e", script3], cwd=repo_root, capture_output=True, text=True, check=True)
            self.assertEqual(res3.stdout.strip(), "OK3")

    def test_prefix_suffix_pep440_sorting_config_and_preflight(self):
        from scripts.version_log_studio.version_engine import (
            inspect_version_pep440,
            is_prerelease_version,
            version_sort_key,
        )

        # Sorting: prerelease < stable < post-release
        ordered = sorted(
            ['U0.2.0.post1', 'U0.2.0-rc.1', 'U0.2.0', 'U0.2.0-alpha.1', 'U0.2.0-beta.2'],
            key=version_sort_key,
        )
        self.assertEqual(ordered, ['U0.2.0-alpha.1', 'U0.2.0-beta.2', 'U0.2.0-rc.1', 'U0.2.0', 'U0.2.0.post1'])
        self.assertTrue(is_prerelease_version('U0.2.0-rc.1'))
        self.assertTrue(is_prerelease_version('0.2.0a1'))
        self.assertTrue(is_prerelease_version('0.2.0.dev0'))
        self.assertFalse(is_prerelease_version('U0.2.0'))
        self.assertFalse(is_prerelease_version('U0.2.0.post1'))

        # PEP 440 inspector
        ok_info = inspect_version_pep440('tool2-v1.2.0-rc.1', tag_prefix='tool2-v')
        self.assertTrue(ok_info['valid_pep440'])
        self.assertEqual(ok_info['pep440'], '1.2.0rc1')
        self.assertTrue(ok_info['is_prerelease'])
        bad_info = inspect_version_pep440('U0.2.0-hotfix', tag_prefix='U')
        self.assertFalse(bad_info['valid_pep440'])

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / 'py_pkg'
            cfg_store = Path(td) / 'cfg'
            proj.mkdir()
            (proj / 'pyproject.toml').write_text('[project]\nname = "demo"\nversion = "0.2.0rc1"\n', encoding='utf-8')
            eng = VersionLogEngine(proj, config_store_dir=cfg_store)

            # Empty prefix and custom multi-char prefix config persistence + validation
            eng.save_config({'version_prefix': '', 'version_scheme': 'auto'})
            self.assertEqual(eng.load_config()['version_prefix'], '')
            self.assertEqual(eng.suggest_next_versions()['patch'], '0.0.1')
            self.assertEqual(eng.effective_version_scheme(), 'pep440')

            with self.assertRaises(ValueError):
                eng.save_config({'version_prefix': '../bad'})

            eng.save_config({'version_prefix': 'release-', 'version_scheme': 'pep440'})
            eng.save_log('release-0.2.0-rc.1', '## add\n1. RC1\n', {'status': 'FEATURE', 'prerelease': True})
            logs = eng.list_logs()
            self.assertEqual([l['version'] for l in logs], ['release-0.2.0-rc.1'])
            log_data = eng.read_log('release-0.2.0-rc.1')
            self.assertTrue(log_data['pep440']['valid_pep440'])
            self.assertEqual(log_data['pep440']['pep440'], '0.2.0rc1')

            # Preflight matches pyproject.toml 0.2.0rc1
            pf = eng.preflight_check()
            self.assertTrue(any('PyPI PEP 440 & pyproject.toml in sync' in c['title'] for c in pf['checks']))

            # Non-PEP 440 suffix triggers preflight warning
            eng.save_log('release-0.2.1-hotfix', '## fix\n1. Hotfix\n', {'status': 'FIX'})
            pf2 = eng.preflight_check()
            self.assertTrue(any('not PyPI PEP 440 compatible' in c['title'] for c in pf2['checks']))

        # Frontend controls & handoff contract
        studio_bundle = _read_html_bundle(WF_ROOT / 'scripts/version_log_studio/studio.html')
        for token in ('new-log-suffix', 'new-log-ver-preview', 'ver-prefix-preset', 'ver-scheme-select', 'rename-ver-preview', '_vlsNormalizePep440Preview'):
            self.assertIn(token, studio_bundle)
        gw_gh = (WF_ROOT / 'tools/git_workbench_assets/gw_github.js').read_text(encoding='utf-8')
        self.assertIn('initPrerelease', gw_gh)

if __name__ == '__main__':
    unittest.main()
