# Neutrale Geometrie → FreeCAD Sketcher

Stand: 2026-07-14

Die Bildanalyse erzeugt keine FreeCAD-Objekte. Sie liefert ausschließlich serialisierbare Geometrie in Millimetern. Der FreeCAD-Schreiber läuft getrennt und kennt OpenCV nicht.

## Verbindliche Zuordnung

| Neutrales Modell | FreeCAD-Geometrie | Topologie |
|---|---|---|
| `LineSegmentMM` | `Part.LineSegment` | Endpunkte werden mit Folgesegment koinzident gesetzt |
| `ArcSegmentMM` | `Part.Arc` / Sketcher `ArcOfCircle` | Start- und Endpunkt werden verbunden |
| `CircleMM` | `Part.Circle` | in sich geschlossen; bei `is_hole=True` Innenwire |
| `BSplineSegmentMM(periodic=False)` | `Part.BSplineCurve` | offene Endpunkte können verbunden werden |
| `BSplineSegmentMM(periodic=True)` | periodische `Part.BSplineCurve` | eine einzelne geschlossene organische Kontur |
| `ContourLoop` | Folge von `Part.LineSegment` | explizite Koinzidenzen einschließlich Abschlusskante |

Ein Geometrietyp wird nur gewählt, wenn sein gemessener Fit innerhalb der konfigurierten Toleranz liegt oder der Benutzer die Ersetzung bestätigt. Ansonsten bleibt die feinere Kontur erhalten.

## Nachgewiesene Integration

1. Reale Mutter: sechs Linien plus ein Kreis, beide Wires geschlossen, gültige Fläche mit Loch.
2. Synthetische Kapsel: zwei Linien plus zwei Kreisbögen, geschlossener Wire und gültige Fläche.
3. Organische Testform: eine periodische B-Spline, geschlossener Wire und gültige Fläche.
4. Echter `PartDesign::Pad`: Profil ist die erzeugte Skizze, Höhe explizit 3,60 mm, gültiger einzelner Solid.
5. Fehlerfall: ungültige Pad-Höhe erzeugt keinen Pad; die zuvor festgeschriebene Skizze bleibt erhalten.

## Transaktionsgrenze

Skizze und optionaler Pad verwenden getrennte FreeCAD-Transaktionen:

1. Skizze erzeugen, neu berechnen, validieren und festschreiben.
2. Erst danach Pad-Transaktion öffnen.
3. Bei Pad-Fehler nur die zweite Transaktion abbrechen.

Damit kann ein optionaler Pad-Fehler niemals die bereits gültige Scan-Skizze entfernen.

## Noch offen

- Zuordnung mehrerer Innenkonturen zu ihrer Außenkontur.
- Gemischte B-Spline-/Linien-Loops mit gezielter Tangentialität.
- Sparsame Horizontal-, Vertikal- und Tangential-Constraints.
- Konkrete Validierungsmarker für Selbstschnitt, Doppelkante und Verzweigung.
- Übernahme in den Hauptthread der späteren FreeCAD-GUI.
