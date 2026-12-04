"""Install Azu Version & Release Log Studio launcher (.bat), templates, and config into a target repository."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .version_engine import VersionLogEngine

AZU_WORKFLOWS_ROOT = Path(__file__).resolve().parents[2]
if str(AZU_WORKFLOWS_ROOT) not in sys.path:
    sys.path.insert(0, str(AZU_WORKFLOWS_ROOT))

from tools.tool_runtime import ensure_gitignore_entries  # noqa: E402

BAT_TEMPLATE = """@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
for %%I in ("%~dp0.") do set "PROJECT_ROOT=%%~fI"
set "AZU_WF_DIR=%AZU_WORKFLOWS_DIR%"

if not defined AZU_WF_DIR (
    if exist "{wf_abs}\\tools\\init_workflow.py" (
        set "AZU_WF_DIR={wf_abs}"
    ) else if exist "%~dp0..\\azu-workflows\\tools\\init_workflow.py" (
        set "AZU_WF_DIR=%~dp0..\\azu-workflows"
    ) else if exist "%~dp0..\\azu-workflow\\tools\\init_workflow.py" (
        set "AZU_WF_DIR=%~dp0..\\azu-workflow"
    )
)

if not exist "%AZU_WF_DIR%\\tools\\init_workflow.py" (
    echo [ERROR] azu-workflows directory not found. Set AZU_WORKFLOWS_DIR or place azu-workflows in the parent directory.
    pause
    exit /b 1
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 "%AZU_WF_DIR%\\tools\\init_workflow.py" --page version-log --root "%PROJECT_ROOT%" %*
) else (
    python "%AZU_WF_DIR%\\tools\\init_workflow.py" --page version-log --root "%PROJECT_ROOT%" %*
)
if errorlevel 1 pause
endlocal
"""

TEMPLATE_DETAIL = {
    "version": "v0.0.0",
    "date": "YYYY-MM-DD",
    "status": "FEATURE",
    "description": "Short summary of this release (shown on site)",
    "discord_description": "",
    "no_track": True,
    "hidden": True,
}

TEMPLATE_UPDATE_MD = """# v0.0.0

## refactor
1. Structural refactors or architecture cleanup.

## add
1. New features or capabilities added.

## change / update
1. Behavior changes or dependency/content updates.

## adjust
1. UI, styling, or minor configuration adjustments.

## fix
1. Bug fixes and regressions resolved.

## remove
1. Deprecated or removed items.

## notice
1. Breaking changes, migration notes, or important notices.
"""

TEMPLATE_GUIDE_MD = """# Version Log Convention (`logs/`)

This file and starter templates live in `logs/_template/` (ignored by `.gitignore` for local reference only).

## Directory Layouts
- Nested minor series (Python packages / general repos): `logs/vX.Y/vX.Y.Z/detail.json` + `update.md`
- Flat version folder (static sites): `logs/UX.Y.Z/update.md`
- Single file per release: `logs/vX.Y.Z.md`

## Standard Section Order (`update.md`)
Keep sections in the following order (omit unused sections):
1. `## refactor`
2. `## add`
3. `## change / update`
4. `## adjust`
5. `## fix`
6. `## remove`
7. `## notice`

## Authoring Rules
1. Use `azu_log_manager.bat` to create and edit release logs with live Markdown and Discord Release Embed previews.
2. `detail.json` sets `status` (e.g. `REFACTOR`, `FEATURE`, `FIX`) and `description` (site summary). Optionally set `discord_description` for an English GitHub Release title and Discord embed summary while keeping `description` in your site's primary language.
3. If the final release version changes (e.g., `U1.7.6` -> `U1.8.0`), use Rename Version in the studio to rename the folder and update `detail.json` together.
"""


def install_to_project(target_dir: Path | str, *, wf_root: Path = AZU_WORKFLOWS_ROOT, overwrite_bat: bool = True) -> dict:
    target = Path(target_dir).expanduser().resolve()
    if not target.is_dir():
        raise FileNotFoundError(f'Target repository directory not found: {target}')
    engine = VersionLogEngine(target, config_store_dir=wf_root / 'config' / 'projects')
    created_cfg = False
    if not engine.config_path.is_file():
        engine.save_config(engine.load_config())
        created_cfg = True

    cfg = engine.load_config()
    logs_dir = str(cfg.get('logs_dir') or 'logs').strip('/')
    tpl_dir = target / logs_dir / '_template'
    tpl_dir.mkdir(parents=True, exist_ok=True)
    if not (tpl_dir / 'detail.json').is_file():
        (tpl_dir / 'detail.json').write_text(json.dumps(TEMPLATE_DETAIL, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if not (tpl_dir / 'update.md').is_file():
        (tpl_dir / 'update.md').write_text(TEMPLATE_UPDATE_MD, encoding='utf-8')
    if not (tpl_dir / 'LOG_CONVENTION.md').is_file():
        (tpl_dir / 'LOG_CONVENTION.md').write_text(TEMPLATE_GUIDE_MD, encoding='utf-8')

    bat_path = target / 'azu_log_manager.bat'
    if overwrite_bat or not bat_path.is_file():
        content = BAT_TEMPLATE.format(wf_abs=str(wf_root.resolve())).replace('\r\n', '\n').replace('\n', '\r\n')
        bat_path.write_bytes(content.encode('utf-8'))

    # Ignore only the local launcher and template directory; keep tools/.azu_versions.json and tools/tool_versions.json tracked in Git.
    gi_added = ensure_gitignore_entries(
        target,
        [f'{logs_dir}/_template/', 'azu_log_manager.bat'],
        comment='# Azu Version & Log Manager (local only)',
    )

    return {
        'target': str(target),
        'bat_path': str(bat_path),
        'config_path': str(engine.config_path),
        'template_dir': str(tpl_dir),
        'created_config': created_cfg,
        'gitignore_added': gi_added,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Install Azu Version & Log Manager into a target repository')
    parser.add_argument('target', type=Path, help='Target repository root directory')
    args = parser.parse_args(argv)
    res = install_to_project(args.target)
    print(f"[OK] Installed into: {res['target']}")
    print(f"  - Launcher : {res['bat_path']}")
    print(f"  - Config   : {res['config_path']} ({'created' if res['created_config'] else 'kept existing'})")
    print(f"  - Templates: {res['template_dir']}")
    if res['gitignore_added']:
        print(f"  - Added to .gitignore: {', '.join(res['gitignore_added'])}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
