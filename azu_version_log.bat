@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
if exist "%~dp0runtime\python\python.exe" (
    "%~dp0runtime\python\python.exe" tools/init_workflow.py --page version-log %*
) else (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 tools/init_workflow.py --page version-log %*
    ) else (
        python tools/init_workflow.py --page version-log %*
    )
)
if errorlevel 1 pause
endlocal
