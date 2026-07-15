@echo off
title Scan2Sketch Uninstaller
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\uninstall_user_addon.ps1"
if errorlevel 1 (
  echo.
  echo Uninstallation stopped for safety. Read the message above.
  pause
  exit /b 1
)
echo.
pause
