@echo off
setlocal
set "APP_DIR=%~dp0"
if not exist "%APP_DIR%AddLogo.exe" goto missing_exe
if not exist "%APP_DIR%_internal" goto missing_internal
start "" "%APP_DIR%AddLogo.exe"
exit /b 0
:missing_exe
echo AddLogo.exe was not found. Keep this launcher next to AddLogo.exe.
pause
exit /b 1
:missing_internal
echo The _internal resource folder is missing. Keep the application folder intact.
pause
exit /b 1
