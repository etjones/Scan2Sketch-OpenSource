@echo off
title Scan2Sketch Installer
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install_user_addon.ps1" -Copy -Force
if errorlevel 1 (
  echo.
  echo Installation failed. Please copy the complete message above into a GitHub issue.
  pause
  exit /b 1
)
echo.
echo Installation completed successfully. Restart FreeCAD now.
pause
