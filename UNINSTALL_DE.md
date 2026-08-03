# Scan2Sketch deinstallieren

1. FreeCAD vollständig schließen.
2. PowerShell im heruntergeladenen Scan2Sketch-Quellordner öffnen.
3. Ausführen:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\uninstall_user_addon.ps1
   ```

Das Skript entfernt ausschließlich einen anhand seiner `package.xml` geprüften
Scan2Sketch-Add-on-Ordner im FreeCAD-Benutzerverzeichnis. FreeCAD selbst und
globale Python-Pakete bleiben unberührt.
