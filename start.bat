@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv || goto failed
    ) else (
        py -3 -m venv .venv || goto failed
    )
)
if not exist ".venv\.installed" (
    ".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt || goto failed
    type nul > ".venv\.installed"
)
if not exist "frontend\dist\index.html" (
    call npm --prefix frontend ci --no-fund --no-audit || goto failed
    call npm --prefix frontend run build || goto failed
)
".venv\Scripts\python.exe" backend\run.py
if errorlevel 1 goto failed
exit /b 0

:failed
echo MiniBI failed to start. Check the message above.
pause
exit /b 1
