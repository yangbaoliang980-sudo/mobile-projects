@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if exist "%~dp0Runtime\node.exe" (
    "%~dp0Runtime\node.exe" "%~dp0src\sync\server.cjs" --open-desktop
) else (
    where node.exe >nul 2>&1
    if errorlevel 1 (
        echo Node.js is required. Install Node.js LTS or use the Windows ZIP with Runtime.
        start "" "%~dp0README.md"
        pause
        exit /b 1
    )
    node.exe "%~dp0src\sync\server.cjs" --open-desktop
)
if errorlevel 1 pause
