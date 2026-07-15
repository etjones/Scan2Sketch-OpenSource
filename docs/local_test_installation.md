# Lokale Testinstallation unter FreeCAD 1.1.1

Stand: 2026-07-14

Die lokale Entwicklungsversion wird als Windows-Verzeichnislink im
FreeCAD-Benutzerordner installiert:

`%APPDATA%\FreeCAD\v1-1\Mod\Scan2Sketch`

Der Link zeigt auf dieses Repository. Der FreeCAD-Programmordner und globale
Python-Pakete werden nicht verändert. Dadurch sind Änderungen im Repository
nach einem FreeCAD-Neustart sofort verfügbar.

## Installieren

Für die Entwicklungsinstallation `scripts\install_user_addon.cmd` doppelt
anklicken oder im Projektordner starten. Das erzeugt weiterhin einen
Benutzer-Link auf das Repository.

Das veröffentlichte ZIP wird stattdessen über `Install_Scan2Sketch.cmd`
installiert. Es kopiert das Add-on in den Benutzer-Mod-Ordner und erstellt dort
automatisch die isolierte OpenCV-Umgebung.
Die CMD-Datei verwendet `ExecutionPolicy Bypass` nur für diesen einen Prozess;
die Windows- beziehungsweise PowerShell-Systemeinstellung bleibt unverändert.

## Entfernen

`scripts\uninstall_user_addon.cmd` starten. Das Skript entfernt ausschließlich
einen Junction-Link, der nachweislich auf dieses Repository zeigt. Ein echter
Ordner oder ein Link auf ein anderes Ziel löst einen Sicherheitsstopp aus.

## Erster Start

FreeCAD muss nach der ersten Installation vollständig neu gestartet werden.
Anschließend erscheint **Scan2Sketch** in der Workbench-Auswahl. Der interne
FreeCAD-Name lautet `Scan2SketchWorkbench`.

## Geprüfter Stand

- Benutzer-Link installiert und zweimal auf Idempotenz geprüft.
- Installation und Entfernung in isoliertem Testpfad vollständig geprüft.
- FreeCAD 1.1.1 entdeckt und aktiviert die installierte Workbench.
- Befehl `Scan2Sketch_Start` ist registriert.
- Start- und Korrekturdialog öffnen in der echten FreeCAD-GUI.
- Isolierte Laufzeit: Python 3.11.14, OpenCV 5.0.0, NumPy 2.4.6, Pillow 12.0.0.
- Reale Unterlegscheibe im Negativmodus: 24 Sketch-Geometrien, gültiges Pad,
  genau ein Solid.

Der maschinenlesbare Bericht liegt unter
`build/installed-gui-validation.json`.
