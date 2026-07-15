# OpenCV-Spike

Stand: 2026-07-14

## Isolierung

- Umgebung: `.venv-opencv` innerhalb des Repositorys
- Python-Basis: 3.11.14 aus der FreeCAD-Distribution
- OpenCV: `opencv-python-headless 5.0.0.93`
- NumPy in der isolierten Umgebung: 2.4.6
- Keine Änderung an FreeCADs Programmordner oder dessen globalen Paketen
- Headless-Paket vermeidet eine zweite Qt-Laufzeit und damit unnötige Konflikte mit FreeCAD/PySide

Diese Umgebung dient nur dem technischen Vergleich. Sie ist nicht die endgültige Installationsstrategie des Add-ons.

## Reale Mutternerkennung

Quelldatei: lokaler Referenzscan `Scan_20260713 (2).png`, 300 DPI beziehungsweise 0,0846667 mm/px.

| Messwert | Ergebnis |
|---|---:|
| erkannte Komponenten nach Filterung | 18 |
| gewählte Komponentenbox | x=83, y=652, 107 × 107 px |
| Fläche der Sättigungsmaske | 8.291 px |
| rohe Außenkontur | 298 Punkte |
| konvexe Hülle | 30 Punkte |
| vereinfachte Außenkontur | 12 Punkte |
| Kreiskandidaten | 1 |
| nachoptimierter Kreisradius | 2,7084 mm |
| nachoptimierter Kreisdurchmesser | 5,4167 mm |
| RMS-Kreisresiduum | 0,1040 mm |
| maximales Kreisresiduum | 0,2368 mm |

OpenCV lokalisiert die Messingmutter zuverlässig über Farbsättigung und verwirft randberührende Scannerflächen. Ein globaler Grauschwellwert war bei diesem Scan ungeeignet, weil der ungleichmäßige Hintergrund eine sehr große, mit dem Bildrand verbundene Region erzeugte.

Die grüne Außenkontur im Overlay ist derzeit eine vereinfachte konvexe Hülle, keine endgültige Sechskant-Interpretation. Der blaue Kreis ist ein Kandidat für die Innenöffnung. Wegen des maximalen Residuums von etwa 0,21 mm muss eine spätere Qualitätsregel beziehungsweise Benutzerbestätigung entscheiden, ob er als mathematischer Kreis übernommen wird.

## Primitive Fitting und FreeCAD-Prüfung

Ein robuster Fit eines regulären Sechskants wurde als nicht automatisch akzeptierter Kandidat ergänzt. Die Originalkontur bleibt parallel erhalten.

| Messwert | Ergebnis |
|---|---:|
| Sechskant-Geometrien | 6 Geraden |
| geschätzte Schlüsselweite nach GrabCut-Verfeinerung | 7,8167 mm |
| RMS-Abweichung zur verfeinerten Scanaußenkante | 0,0517 mm |
| 95-%-Abweichung | 0,0985 mm |
| maximale lokale Abweichung | 0,2034 mm |
| Lochgeometrie | 1 echter Kreis |

Der neutrale Kandidat wurde ohne OpenCV in FreeCAD 1.1.1 eingelesen und geprüft:

| FreeCAD-Prüfung | Ergebnis |
|---|---:|
| Sketcher-Geometrien | 7 |
| Außenwire geschlossen | ja |
| Innenwire geschlossen | ja |
| Außenfläche gültig | ja |
| Fläche mit Loch gültig | ja |
| Flächeninhalt | 29,8699 mm² |
| 3,60-mm-Testvolumen gültig | ja |
| Solid-Anzahl | 1 |

Zusätzlich zur direkten OpenCascade-Prüfung wurde ein echter parametrischer `PartDesign::Pad` mit 3,60 mm Höhe erzeugt. `Profile` verweist auf die generierte Skizze; das Ergebnis enthält genau einen gültigen Solid. Ein absichtlich ungültiger Pad-Test bestätigt, dass die Skizze bei einem Pad-Fehler erhalten bleibt.

Artefakte:

- `build/opencv-real/nut_analysis.json`
- `build/opencv-real/nut_overlay.png`
- `build/opencv-real/freecad_primitive_validation.json`

## Nächste technische Schritte

1. Außenkontur ohne pauschale konvexe Hülle extrahieren, damit konkave Bauteile erhalten bleiben.
2. Robuste Liniensegmente fitten und den Sechskant als sechs Geraden vorschlagen.
3. Kreise mittels Kantenpunkten nachoptimieren und Residuen winkelabhängig prüfen.
4. Segmentierungsstrategien (Farbe, global, adaptiv, Hintergrundmodell) hinter derselben Backend-Schnittstelle auswählbar machen.
5. Erst danach die akzeptierte neutrale Geometrie an den FreeCAD-Schreiber übergeben.
