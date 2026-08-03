# Scan2Sketch installieren (Windows)

## Voraussetzungen

- Windows 10 oder 11
- FreeCAD 1.1.1
- Internetzugang während der Einrichtung
- mehrere Gigabyte freier Speicherplatz für den optionalen KI-Modus

Scan2Sketch verändert keine Dateien im FreeCAD-Programmordner. Add-on und
Abhängigkeiten werden ausschließlich für den aktuellen Benutzer eingerichtet.

## Empfohlene Installation aus dem Quellcode

1. Auf GitHub **Code → Download ZIP** wählen und die ZIP-Datei vollständig in
   einen normalen Ordner entpacken.
2. FreeCAD vollständig schließen.
3. Im entpackten Ordner PowerShell öffnen.
4. Für die vollständige CPU-Version ausführen:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install_user_addon.ps1 -Copy -Force -FullVision -VisionAccelerator cpu
   ```

   Für eine NVIDIA-GPU mit kompatiblem CUDA-Treiber stattdessen:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install_user_addon.ps1 -Copy -Force -FullVision -VisionAccelerator cuda
   ```

5. Die Einrichtung abwarten. Modelle werden aus ihren offiziellen Quellen
   geladen und per SHA-256 geprüft.
6. FreeCAD starten und den Arbeitsbereich **Scan2Sketch** auswählen.
7. Beim ersten Start die Scannerkalibrierung abschließen.

Das verwendete Skript ist normaler, einsehbarer Quelltext. Es erstellt lokale
Umgebungen im installierten Add-on und installiert keine globalen Pakete.

## Leichter OpenCV-Modus

Ohne SAM/HQ-SAM ist die Installation kleiner:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install_user_addon.ps1 -Copy -Force
```

Dieser Modus eignet sich als Rückfalllösung, kann bei schwierigen Scans aber
weniger robust auswählen.

## Empfohlene Scan-Einstellungen

- NAPS2 mit WIA- oder TWAIN-Treiber
- Ausgabe: PNG (verlustfrei), kein JPEG
- 600 dpi für normale Teile, 1200 dpi für kleine kritische Details
- automatische Schärfung und Bildverbesserung nach Möglichkeit deaktivieren
- für jede DPI-Stufe ein eigenes Scan2Sketch-Kalibrierprofil anlegen

## Update

FreeCAD schließen, die neue Quellversion entpacken und denselben Befehl erneut
mit `-Copy -Force` ausführen. Lokale Kalibrierprofile bleiben im Benutzerprofil
erhalten.

## Fehlerdiagnose

In FreeCAD **Scan2Sketch → Diagnosebericht exportieren** verwenden. Der Bericht
enthält keine Scans oder CAD-Dateien. Bei Problemen zusammen mit den genauen
Schritten als GitHub-Issue einreichen.
