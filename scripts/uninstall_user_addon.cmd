@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall_user_addon.ps1" %*
exit /b %errorlevel%
