# Qt-Korrekturcanvas

Stand: 14.07.2026

Der erste Canvas ist als normale PySide-Komponente umgesetzt und verändert
keine FreeCAD-Dokumentobjekte. Er verwendet bevorzugt FreeCADs `PySide`-Alias.
Für isolierte Tests mit FreeCADs gebündeltem Python wird auf das mitgelieferte
PySide6 zurückgegriffen; eine externe PySide-Installation ist nicht nötig.

Implementiert sind:

- Scanbild als Hintergrund,
- grüne Außenkonturen,
- blaue Innenkonturen und Kreisöffnungen,
- rote lokale Korrekturabschnitte,
- anklickbare rote Abschnitte mit stabiler Abschnitts-ID,
- Zoom mit dem Mausrad,
- Verschieben mit der mittleren Maustaste,
- Ansicht auf das Bild einpassen,
- Fokus auf einen Abschnitt aus der Fehlerliste,
- kompakte anklickbare Korrekturliste.

Die Umrechnung vom neutralen Millimetermodell in Bildpixel liegt in
`ui/canvas_model.py` und ist ohne Qt testbar. Der Offscreen-Smoke-Test
`scripts/smoke_test_qt_canvas.py` instanziiert die echten Widgets mit FreeCADs
gebündeltem PySide6, prüft Szenenobjekte und Fehlerliste und schreibt ein
Kontrollbild nach `build/ui-smoke/correction_canvas.png`.

FreeCADs reiner Kommandozeilenprozess (`freecadcmd`) besitzt nur eine
`QCoreApplication` und ist daher kein zulässiger Host für Widgets. Der
Widget-Smoke-Test läuft stattdessen mit dem gebündelten Python und Qt im
Offscreen-Modus. Die eigentliche Add-on-Oberfläche wird später von FreeCADs
bereits existierender GUI-Anwendung gehostet.
