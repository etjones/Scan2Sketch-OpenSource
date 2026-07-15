# Erster integrierter FreeCAD-Ablauf

Stand: 2026-07-14

Die Workbench registriert jetzt den Befehl `Scan2Sketch starten …` in Menü und
Werkzeugleiste. Der integrierte Ablauf besteht aus:

1. Bilddatei, Verwendungszweck, DPI, Innenkonturregel und optionales Pad wählen.
2. Scan über den isolierten OpenCV-Entwicklungsprozess analysieren.
3. Ausschließlich neutrale JSON-Geometrie an FreeCAD zurückgeben.
4. Kontur im Korrekturdialog prüfen, per zwei Bildpunkten kalibrieren und
   Primitive bestätigen oder ablehnen.
5. Erst nach „Skizze erstellen“ ein FreeCAD-Dokument verändern.
6. Eindeutigen Body verwenden oder nach Bestätigung einen neuen Body erzeugen.
7. Sketch in einer Transaktion erzeugen; optionales Pad folgt in einer eigenen
   Transaktion, damit die Skizze bei Pad-Fehler erhalten bleibt.

FreeCAD importiert kein OpenCV und keine SAM-/PyTorch-Pakete. Der aktuelle
Entwicklungsbefehl startet `.venv-opencv` als getrennten Prozess im Repository.
Das ist eine sichere Entwicklungsbrücke, aber noch nicht die endgültige
Installationsstrategie für eine veröffentlichte Version.

## Nachgewiesener Realbild-Durchstich

Der reale Mutterscan wurde mit 300 dpi verarbeitet:

- Maßstab: 0,0846667 mm/Pixel,
- gültige Analyse mit einer Außenkontur und einem Kreisloch,
- gültiger Sketch mit 12 Geometrien,
- gültiges `PartDesign::Pad` mit 3,6 mm Höhe,
- genau ein Solid.

Startdialog, Korrekturdialog und Workbench-Registrierung besitzen getrennte
Offscreen-Smoke-Tests. Der gesamte Kernstand umfasst 40 bestandene
automatisierte Tests.

Die Zwei-Punkt-Kalibrierung ist im Korrekturfenster klickbar. Nach Auswahl von
zwei Bildpunkten gibt der Benutzer deren reale Distanz in Millimetern ein. Die
neutrale Geometrie einschließlich Kreisen, Segmenten und gemessenen
Primitivabweichungen wird konsistent neu skaliert. Der Vorgang ist als eigener
Undo-/Redo-Schritt gespeichert.

Das Korrekturfenster besitzt außerdem die Werkzeuge „Bereich entfernen“ und
„Bereich hinzufügen“. Der Werkzeugradius wird in Millimetern eingestellt. Die
UI speichert nur explizite Kreisaktionen in Bildkoordinaten; die eigentliche
Maske wird im isolierten OpenCV-Prozess geändert und anschließend erneut als
neutrale Konturgeometrie geprüft. Ein fehlgeschlagener Schritt wird verworfen,
und der letzte Maskenschritt kann durch reproduzierbare Neuanalyse entfernt
werden.

Die aktive Maskenfunktion zeigt vor dem Klick einen gestrichelten Kreis direkt
auf dem Scan. Rot steht für Entfernen, Türkis für Hinzufügen; der Kreisdurchmesser
wird aus Werkzeugradius und aktuellem Millimetermaßstab berechnet.

Ein realer End-to-End-Test auf `Scan_20260714 (2).png` hat einen 1,50-mm-
Entfernungsschritt auf den Außenrand der Unterlegscheibe angewendet. Die
Außenkontur änderte sich messbar von 24 auf 25 vereinfachte Punkte, während
Topologie, Kreisloch und Gesamtgeometrie gültig blieben. Bericht und
Vorher-/Nachher-Nahansichten liegen unter `build/real-mask-edit/`.

## Bewusste Außenkontur-Auswahl

Das Korrekturfenster besitzt das Werkzeug „Außenkontur auswählen“. Ein Klick
auf das gewünschte Bauteil wird über die neutrale Prozessgrenze an OpenCV
übergeben. Nur Kandidaten, deren erkannte Region den Klickpunkt tatsächlich
enthält, kommen infrage; ein Klick auf Hintergrund wird verständlich abgelehnt,
statt das nächstgelegene Objekt zu erraten. Die Auswahl bleibt bei späterer
Kalibrierung und Maskenkorrektur erhalten.

Der externe Integrationstest verwendet ein großes und ein kleines Objekt. Ohne
Klick wird `[40, 80, 260, 260]` vorgeschlagen, mit Klick korrekt das kleinere
Objekt `[410, 150, 120, 120]`. Damit ist die frühere Abhängigkeit vom größten
Bildbereich im interaktiven Ablauf aufgehoben.

## Negativmodus und XY-Spiel

Der Negativmodus ist nicht mehr grundsätzlich gesperrt. Das XY-Spiel wird als
echter geometrischer Offset in Millimetern auf die Außenkonturen angewendet.
Kreise bleiben Kreise, Polygonkanten bleiben Geraden. Grün zeigt im
Korrekturfenster die erkannte Originalkontur, Türkis die Zielkontur. Erst die
erneut validierte Zielkontur wird an FreeCAD übergeben. Innenkonturen werden bei
der Standardauswahl „ignorieren“ vor dem Offset entfernt.

Nachgewiesene Integrationsfälle:

- 13,00-mm-Sechskant plus 0,20 mm pro Seite ergibt 13,400000 mm, sechs echte
  Sketcher-Linien, ein gültiges Pad und genau ein Solid.
- Der reale Unterlegscheiben-Scan wächst bei 0,20 mm pro Seite um 0,400916 mm.
  Das Loch ist im Negativmodus gefüllt; 24 Sketch-Geometrien ergeben ein
  gültiges Pad mit genau einem Solid.

Berichte: `build/negative-offset-freecad.json` und
`build/real-negative-freecad.json`.

## Bewusst noch gesperrt oder offen

- Segment-Loops aus gemischten Linien/Bögen/Splines sind für den Offset noch
  gesperrt. Polygonkonturen und echte Außenkreise sind unterstützt; kritische
  konkave Sonderfälle werden abgewiesen, wenn die Zieltopologie ungültig wird.
- Die erste Scan-Analyse läuft in einem Qt-Worker und startet weiterhin nur den
  isolierten OpenCV-Hilfsprozess. FreeCADs Oberfläche bleibt responsiv; Erfolg,
  Fehler und Benutzerabbruch sind getrennt getestet. Ein realer OpenCV-Lauf
  wurde nach 0,313 Sekunden beendet, ohne FreeCAD-Dokumentzustand anzufassen.
- Auch erneute Maskenanalysen im Korrekturfenster verwenden denselben
  Worker-Mechanismus. Bei Abbruch bleiben letzte gültige Geometrie und
  Korrekturhistorie unverändert. Selbst ein Sofortabbruch während des
  Prozessanlaufs wurde nach 0,016 Sekunden erkannt; derselbe Backend-Kanal war
  anschließend für einen vollständigen realen Scan wiederverwendbar.
- Maskenkorrekturen besitzen bereits einen eigenen Rückschritt. Die gemeinsame
  Undo-/Redo-Historie mit Primitivkorrekturen und eine sichtbare Pinselvorschau
  folgen im nächsten UI-Ausbau.
- Ein normaler manueller Workbench-Ladetest in der FreeCAD-Oberfläche steht aus.
- Icons, endgültige Abhängigkeitsinstallation und Addon-Manager-Paketierung
  folgen nach dem manuellen Integrationslauf.
