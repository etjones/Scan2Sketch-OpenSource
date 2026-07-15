# Entscheidungstor: reale Bildanalyse

Stand: 2026-07-14

Die reale Bildanalyse ist eine blockierende Grundlage. GUI-Komfort und weitere FreeCAD-Funktionen dürfen nicht darüber hinwegtäuschen, wenn die Bildkontur unzuverlässig ist.

## Negativbefund des naiven Verfahrens

18 einfache Varianten aus Farbsättigung, Farbabstand zum Hintergrund und Grauwertdifferenz wurden am Mutter-Scan verglichen. Niedrige Schwellen nahmen großflächige Schatten als Bauteil auf.

| Naive Stabilitätsmessung | Ergebnis |
|---|---:|
| Kandidaten | 18 |
| RMS-Spannweite der Außenkante | 2,880 mm |
| 95-%-Spannweite | 3,979 mm |
| maximale Spannweite | 4,572 mm |
| strittige Pixel in der ROI | 12.709 |

Dieses Ergebnis ist unbrauchbar und darf keine Skizze erzeugen.

## Verfeinerte Metall-/Hintergrundtrennung

Die Zielregion wird lokal betrachtet. Mehrere GrabCut-Läufe verwenden unterschiedlich strenge Startmasken aus Farbsättigung und lokalem Lab-Farbabstand. Flächenmäßige Ausreißer werden über einen robusten Mediancluster verworfen. Übrig bleiben vier eng übereinstimmende Metallkonturen.

| Verfeinerte Stabilitätsmessung | Ergebnis |
|---|---:|
| akzeptierte Varianten | 4 |
| Kandidatenflächen | 7.431–7.579 px |
| RMS-Spannweite der Außenkante | 0,069 mm |
| 95-%-Spannweite | 0,169 mm |
| maximale Spannweite | 0,169 mm |
| strittige Pixel in der ROI | 152 |
| stabile Kernfläche | 7.431 px |

Das Ergebnis erfüllt den vorläufigen Status **stabil genug zur visuellen Prüfung**:

- RMS-Spannweite höchstens 0,10 mm,
- 95-%-Spannweite höchstens 0,20 mm,
- maximale Spannweite höchstens 0,30 mm,
- mindestens drei übereinstimmende verfeinerte Kandidaten.

Diese Kriterien messen Reproduzierbarkeit zwischen Segmentierungen, nicht absolute Bauteilgenauigkeit. Reflexionen oder eine systematisch falsch gewählte sichtbare Kante könnten in mehreren Varianten gleich sein. Deshalb bleibt die Overlay-Bestätigung verpflichtend.

## Diagnoseartefakte

- `build/opencv-real/nut_segmentation_comparison.png`: naiver Schattenrand gegenüber verfeinertem Metallrand.
- `build/opencv-real/nut_segmentation_stability_zoom.png`: vergrößerte Zielregion mit Konsenskontur, Unsicherheitsband, Sechskant- und Lochkandidat.
- `build/opencv-real/segmentation_stability.json`: vollständige Messwerte und verwendete Kandidaten.

## Nächste Anforderungen

1. Erledigt: GrabCut-Konsens als bevorzugte Außenmaske in das normale Analyseergebnis übernehmen.
2. Innenöffnung separat analysieren; Außen- und Lochsegmentierung dürfen unterschiedliche Strategien verwenden.
3. Unsicherheitswerte pro Konturabschnitt ausgeben, nicht nur global.
4. Mit andersfarbigen und kontrastarmen Teilen testen; die Messing-spezifische Farbsättigung darf kein universelles Erfordernis werden.
5. Bei nicht bestandenem Stabilitätstor keine automatische Skizzenerzeugung anbieten.

## Integrierter Stand

Der GrabCut-Konsens ist inzwischen die bevorzugte Außenmaske des normalen OpenCV-Analysewegs. Dadurch änderte sich der Sechskantfit gegenüber der alten Schattenkontur deutlich:

| Sechskantfit | alte Maske | verfeinerte Maske |
|---|---:|---:|
| geschätzte Schlüsselweite | 8,2136 mm | 7,8167 mm |
| RMS-Abweichung | 0,1478 mm | 0,0517 mm |
| 95-%-Abweichung | 0,3443 mm | 0,0985 mm |
| maximale Abweichung | 0,4221 mm | 0,2034 mm |

Der neue Kandidat wurde erneut als sechs Sketcher-Linien plus Kreis in FreeCAD geprüft. Außen- und Innenwire, Fläche mit Loch und echter `PartDesign::Pad` sind gültig. Die absolute Maßhaltigkeit muss weiterhin an weiteren realen Teilen bestätigt werden.

## Loch-Stabilität und verbindliches Freigabetor

Die Innenöffnung wird nicht mehr aus nur einer Hough-/Canny-Messung übernommen.
Sechs unterschiedlich geglättete und geschwellte Kantenbilder werden erzeugt.
Pro Winkel wird nur die zur Startkante nächste Probe verwendet, damit mehrere
konzentrische Metall- oder Gewindekanten nicht in denselben Kreisfit geraten.
Mindestens drei Fits müssen einen gemeinsamen Cluster bilden und wenigstens
70 Prozent des Umfangs beobachten.

Messung am realen Mutterscan vom 13.07.2026:

- vier stabile Kreisvarianten,
- Mittelpunkt-Spannweite: 0,0862 mm,
- Radius-Spannweite: 0,0066 mm,
- RMS-Spannweite der vorhergesagten Kreisgrenze: 0,0619 mm,
- maximale Spannweite: 0,0905 mm,
- minimale Winkelabdeckung: 83,3 Prozent,
- ausgewählter Kreisdurchmesser: 5,4029 mm,
- Kreisfit RMS: 0,0914 mm; maximale Einzelabweichung: 0,2604 mm.

`analysis_gate.ready_for_sketch` wird nur wahr, wenn die äußere Segmentierung
stabil, eine erkannte Innenöffnung stabil und ausreichend kreisförmig sowie die
neutrale Topologie gültig ist. Ein Bauteil ohne erkannte Innenöffnung wird nicht
künstlich durch eine Lochpflicht blockiert. Eine mathematische Primitive wird
trotz bestandenem Tor nicht still übernommen; die spätere Korrekturansicht muss
die Ersetzung bestätigen lassen.

Der anschließende Lauf in FreeCAD 1.1.1 ergab 6 Geraden plus 1 Kreis, zwei
geschlossene Wires, eine gültige Fläche mit Loch und ein gültiges reales
`PartDesign::Pad` mit 3,6 mm Testhöhe. Dies belegt den technischen Durchstich,
aber noch keine allgemeine Genauigkeitsgarantie für andere Scans.
