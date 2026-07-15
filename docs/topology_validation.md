# Topologie- und Hierarchieprüfung

Stand: 2026-07-14

Die Prüfung läuft vollständig unabhängig von FreeCAD und OpenCV auf dem neutralen Millimetermodell. Jeder Fehler besitzt einen stabilen Code, eine verständliche Meldung und – soweit geometrisch möglich – eine Position in Millimetern für das spätere Korrekturfenster.

## Aktuell erkannte Fehler

| Code | Bedeutung |
|---|---|
| `missing_outer_loop` | keine Außenkontur vorhanden |
| `open_loop` | Kontur ausdrücklich nicht geschlossen |
| `too_few_points` | weniger als drei verschiedene Konturpunkte |
| `zero_edge` | Nullkante oder unmittelbar doppelter Punkt |
| `short_edge` | sehr kurze, verdächtige Restkante |
| `duplicate_edge` | geometrisch gleiche Kante mehrfach vorhanden |
| `branch_vertex` | mehr als zwei ankommende Segmente an einem Punkt |
| `self_intersection` | Kontur schneidet sich selbst |
| `zero_area` | Kontur schließt keine messbare Fläche ein |
| `hole_not_in_one_outer` | Loch liegt nicht eindeutig in einer Außenkontur |
| `intersecting_holes` | polygonale Innenkonturen schneiden sich |
| `circle_hole_not_in_one_outer` | Kreisloch liegt nicht vollständig in einer Außenkontur |
| `intersecting_circle_holes` | zwei Kreisöffnungen überlappen oder berühren sich |
| `outer_orientation` / `hole_orientation` | inkonsistente Loop-Orientierung; derzeit Warnung |

## OpenCV-Hierarchie

Konturen werden mit vollständiger Baumhierarchie extrahiert. Gerade Verschachtelungstiefen werden als Außenkonturen, ungerade Tiefen als Innenkonturen interpretiert. Die Orientierung wird im Millimeter-Koordinatensystem normalisiert:

- Außenkonturen gegen den Uhrzeigersinn,
- Innenkonturen im Uhrzeigersinn.

Die bisherige konvexe Hülle wird nicht mehr als allgemeine Zielkontur verwendet. Sie bleibt nur ein Hilfsmittel für ausdrücklich angebotene reguläre Primitive wie den Sechskant. Eine synthetische konkave Kontur mit zwei Löchern bleibt nach Vereinfachung konkav und besteht die Hierarchieprüfung.

## Teststand

Die automatisierte Suite umfasst derzeit unter anderem:

- gültige Außenkontur mit zwei Löchern,
- offene Kontur,
- Nullkante und Doppelkante,
- Selbstüberschneidung mit exakter Schnittposition,
- wiederholter Punkt mit Verzweigungsgrad vier,
- Loch teilweise außerhalb der Außenkontur,
- überlappende Kreisöffnungen,
- konkave OpenCV-Maske mit zwei Innenkonturen,
- reale Mutter mit Außenkontur und Kreisloch.

Die OpenCV-Ausgabe enthält den Validierungsbericht direkt unter `diagnostics.validation`. Ungültige Geometrie darf später nicht an den FreeCAD-Schreiber weitergereicht werden.
