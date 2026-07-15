# Ausführbarer Arbeitsplan

Jede Phase endet mit einem dokumentierten Verifikationspunkt. Eine Phase gilt nicht durch vorhandenen Code, sondern erst durch bestandene Tests und nachvollziehbare Ergebnisse als abgeschlossen.

## Phase 0 – Umgebung und Grundgerüst

- FreeCAD-, Python-, Qt- und Modulversionen reproduzierbar ermitteln.
- Repository als alleinigen Quellort verwenden.
- Minimalen Workbench-Einstieg und `package.xml` laden lassen.
- Kern-, FreeCAD- und spätere UI-Schichten getrennt halten.

Verifikation: Headless-Probe erfolgreich; Unit-Testbefehl dokumentiert; manueller Workbench-Ladetest in normalem FreeCAD steht noch aus.

## Phase 1 – Technischer Durchstich

- Synthetisches 13,00-mm-Sechskantbild mit festem Maßstab erzeugen.
- Dunkle Hauptkomponente erkennen, Außenrand bestimmen, in mm umrechnen und vereinfachen.
- Neutrales Ergebnis serialisieren.
- Sketcher-Polygon mit expliziten Koinzidenzen erzeugen.
- Wire, Fläche und 6,50-mm-Testvolumen mit OpenCascade validieren.
- Tatsächlichen PartDesign-Pad-Workflow und 0,20-mm-Offset separat nachweisen.

Verifikation: Breitenfehler, Elementzahl, Wire-/Face-/Solid-Status im JSON-Bericht. Entscheidungstor bleibt teilweise offen, bis echter Pad und Offset bewiesen sind.

## Phase 2 – Produktionsfähiger Bildkern

- Backend-Protokoll definieren und scikit-image gegen reale/scannähere Fixtures evaluieren.
- Zwei-Punkt-Kalibrierung, DPI-Plausibilität und EXIF-Ausrichtung testen.
- Segmentierung, Morphologie, Komponentenwahl und Konturhierarchie implementieren.
- Konkave Außenkonturen und Innenlöcher unterstützen.
- Bereinigung, RDP-Abweichungsmessung und konkrete Validierungsfehler liefern.

Verifikation: synthetische Suite für Rechteck, Sechseck, Kreis, Löcher, Lücke, Staub, Selbstschnitt, Doppelkante und Verzweigung. Keine stillen Pixel/mm-Konvertierungen.

## Phase 3 – FreeCAD-Geometrieschreiber

- Aktiven Body bestimmen oder kontrolliert neu erzeugen.
- Linien/Kreise/Bögen aus neutralem Modell schreiben.
- Wires und Faces durch OpenCascade validieren.
- Transaktionen und Rollback testen.
- Echten PartDesign-Pad mit expliziter Höhe implementieren; Sketch bei Pad-Fehler erhalten.

Verifikation: Headless-Integrationstests einschließlich absichtlich fehlgeschlagenem Pad und Dokument-Neuladen.

## Phase 4 – Negativmodus und Offset

- „Spiel pro Seite“ als mm-Wert modellieren und eindeutig benennen.
- Außenloop robust nach außen versetzen; Innenloops standardmäßig deaktivieren.
- Kollabierende Details und Selbstüberschneidungen ablehnen.

Verifikation: 13,00 mm werden bei 0,20 mm pro Seite ungefähr 13,40 mm; Original- und Zielkontur bleiben vergleichbar.

## Phase 5 – Korrekturfenster

- Erst nach stabilem Kern: Canvas, Overlay, Komponentenwahl, Maske hinzufügen/entfernen, Lücke schließen, Innenloop umschalten, Undo/Redo und Fehlernavigation.
- Bildarbeit in sicheren Workern; FreeCAD-Dokumentänderungen ausschließlich im Hauptthread.

Verifikation: manueller UI-Katalog, Abbrechen ohne Dokumentänderung, reproduzierbares Undo/Redo und interaktive Vorschau ohne dauerhafte Blockade.

## Phase 6 – Primitive, Packaging und Stabilisierung

- Linien-, Kreis- und Bogen-Fitting mit sichtbaren Residuen und Bestätigung.
- `package.xml`, Abhängigkeitshinweise, Übersetzungen, Lizenz und Attribution vervollständigen.
- Fünf reale Scans benchmarken; Grenzen und gemessene Genauigkeit dokumentieren.

Verifikation: sämtliche MVP-Abnahmekriterien, FreeCAD 1.1.1 unter Windows und verständliche Installations-/Fehlerhilfe.

## Hauptrisiken und Gegenmaßnahmen

| Risiko | Frühe Gegenmaßnahme |
|---|---|
| Rasterzacken erzeugen zu viele Sketcher-Elemente | Abweichungsgebundene Vereinfachung vor FreeCAD; Elementzahl ausgeben |
| Optisch geschlossene, topologisch offene Skizze | Gemeinsame Endkoordinaten plus kontrollierte Koinzidenzen; Wire/Face real erzeugen |
| Löcher oder Fremdobjekte falsch klassifiziert | Hierarchie und Komponentenwahl im neutralen Modell; Benutzer entscheidet vor Sketch-Erzeugung |
| Offset zerstört enge Details | OpenCascade-Versuch plus Validierung; fehlerhafte Zielkontur nicht übernehmen |
| Abhängigkeiten sind schwer installierbar | Vorhandenen Stack nutzen; nur offiziell erlaubte Pakete erwägen; keine globale Installation |
| Scannermaßstab ist unzuverlässig | DPI nur als Vorschlag; Zwei-Punkt-Kalibrierung als verlässliche Methode |
| GUI friert ein | Vorschau herunterskalieren; Bildkern workerfähig; Dokumentänderungen im Hauptthread |
