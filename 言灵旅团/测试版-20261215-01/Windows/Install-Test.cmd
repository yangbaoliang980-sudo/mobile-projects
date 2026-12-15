@echo off
setlocal
chcp 65001 >nul
set "BASE=%~f1"
if "%~1"=="" set "BASE=%~dp0..\正式版-20261213-03"
if not exist "%BASE%\Runtime\Python\python.exe" (
 echo Drag the extracted 正式版-20261213-03 folder onto Install-Test.cmd.
 if not defined YL_INSTALL_NO_PAUSE pause
 exit /b 1
)
"%BASE%\Runtime\Python\python.exe" -I -B -X utf8 "%~dp0install.py" "%BASE%"
if errorlevel 1 (
 echo Install failed. Check the version and free disk space.
 if not defined YL_INSTALL_NO_PAUSE pause
 exit /b 1
)
echo Done. Use Start-Yanling.cmd in the NEW test folder.
if not defined YL_INSTALL_NO_PAUSE pause
exit /b 0
