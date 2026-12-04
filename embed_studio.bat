@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 tools/init_workflow.py --page embed-studio %*
) else (
    python tools/init_workflow.py --page embed-studio %*
)
if errorlevel 1 pause
endlocal
