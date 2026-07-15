@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_user_addon.ps1" %*
exit /b %errorlevel%
