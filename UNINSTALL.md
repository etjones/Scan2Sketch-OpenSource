# Uninstall Scan2Sketch

1. Close FreeCAD completely.
2. Open PowerShell in the downloaded Scan2Sketch source folder.
3. Run:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\uninstall_user_addon.ps1
   ```

The script removes only a verified Scan2Sketch add-on directory from the
current user's FreeCAD data folder. It does not modify FreeCAD itself or global
Python packages.
