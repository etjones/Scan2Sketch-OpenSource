# Optionaler SAM-/PyTorch-Spike

Stand: 2026-07-14

## Ziel und Isolation

Geprüft wurde, ob ein vortrainiertes Segmentierungsnetz schwierige reale
Scannerbilder besser in Objektmasken trennt als klassische Schwellwert- und
Kantenverfahren. Der Test verwendet das offizielle Meta Segment Anything
ViT-B-Modell ausschließlich in `.venv-sam`. Weder die FreeCAD-Installation
noch FreeCADs globale Python-Umgebung wurden verändert.

## Testaufbau

- PyTorch 2.5.1 CPU und torchvision 0.20.1 CPU
- offizielles Segment Anything 1.0, ViT-B-Checkpoint
- Box- sowie positive und negative Punkt-Prompts
- vier reale Scans: Mutter, Unterlegscheibe, Quadrat und Maulschlüssel
- Ausgabe als dieselben neutralen Millimeter-Loops wie beim OpenCV-Backend
- anschließende unabhängige Topologieprüfung

Der Benutzer wählt mit einer Box das Bauteil. Positive Punkte markieren
Material, negative Punkte gewünschte Aussparungen. Das Modell erzeugt nur eine
Maske; Kalibrierung, Vereinfachung, Primitive Fitting, CAD-Validierung und der
FreeCAD-Sketch-Schreiber bleiben deterministische Scan2Sketch-Komponenten.

## Gemessene Ergebnisse

| Scan | CPU-Inferenz | Außenpunkte | Innenpunkte | Topologisch gültig | Bewertung |
|---|---:|---:|---:|---|---|
| Mutter | 5,31 s | 7 | 8 | ja | Außenkontur und Loch brauchbar |
| Unterlegscheibe | 5,73 s | 26 | 1 Kreis | ja | SAM-Außenmaske plus stabiler OpenCV-Kreisfit |
| Quadrat | 5,26 s | 14 | – | ja | deutlich robustere Trennung von Schatten und Hintergrund |
| Maulschlüssel | 5,09 s | 65 | – | ja | schwierige offene Enden und Außensilhouette gut erkannt |

Der neutrale Maulschlüssel wurde zusätzlich mit FreeCAD 1.1.1 in eine echte
Skizze mit 65 Geometrien übersetzt. OpenCascade erzeugte daraus eine gültige
Fläche; ein 3,6-mm-Test-Pad war gültig und enthielt genau einen Solid. Damit ist
der technische Weg SAM-Maske → neutrale Millimeterkontur → Sketch → Fläche →
Pad grundsätzlich nachgewiesen.

Die hybride Unterlegscheibe wurde ebenfalls in FreeCAD 1.1.1 geprüft: 26
Außenkanten plus ein echter Kreis ergaben zunächst 27 Sketch-Geometrien. Die
anschließende Außenkreisprüfung reduziert das endgültige Profil auf genau zwei
echte FreeCAD-Kreise. Daraus entstehen eine gültige Fläche und ein gültiges
3,6-mm-Pad mit genau einem Solid. Der innere Kreisfit misst im
Scan ungefähr 13,24 mm Lochdurchmesser (RMS-Randabweichung 0,071 mm, maximale
Randabweichung 0,272 mm). Ohne unabhängig bekanntes Sollmaß ist dies noch kein
Nachweis der absoluten Maßgenauigkeit.

Die vom Modell ausgegebene Qualitätszahl heißt in dessen API
`predicted_iou`. Sie ist kein gegen eine bekannte Sollmaske gemessener IoU und
wird daher nicht als Genauigkeitsnachweis verwendet. Eine absolute
Maßgenauigkeit kann ohne vermessene Referenzteile noch nicht angegeben werden.

## Technische Entscheidung

SAM ersetzt OpenCV nicht. Der sinnvolle Ansatz ist ein hybrider, optionaler
Segmentierungsvorschlag:

1. SAM unterstützt bei schwierigen Schatten, Reflexen und der Auswahl des
   gewünschten Objekts.
2. OpenCV beziehungsweise klassische Bildgeometrie bestimmt technische Löcher,
   Kreise, Geraden und kontrollierte Konturen.
3. Der Benutzer bestätigt Außenkontur und Aussparungen visuell.
4. Der neutrale Geometriekern validiert die Topologie.
5. Erst danach übersetzt der FreeCAD-Schreiber die Geometrie in Linien, Kreise,
   Bögen oder Splines.

Die konkrete Testinstallation einschließlich Modell belegt rund 1,78 GiB
(Umgebung 1.533.053.159 Byte, Checkpoint 375.042.383 Byte). Sie ist damit keine
geeignete verpflichtende Standardabhängigkeit für das Add-on. Der Spike bleibt
optional und darf nicht beim normalen FreeCAD-Start importiert werden. Vor einer
Produktintegration sind ein kleineres Modell oder ein sauberer externer
Hilfsprozess zu evaluieren.

## Reproduzierbarkeit

```powershell
.\.venv-sam\Scripts\python.exe scripts\run_sam_benchmark.py
```

Ergebnisse und Overlays werden unter `build/sam-benchmark/` erzeugt. Die
große virtuelle Umgebung und das Modell sind absichtlich nicht Bestandteil des
Git-Repositories.

Bei wiederholten Korrekturen derselben Bildregion wird das SAM-Bild-Embedding
zwischengespeichert. Gemessen wurden auf CPU 5,47 s für den ersten Durchlauf
(davon 5,38 s Embedding) und 0,054 s für einen weiteren Prompt auf demselben
Crop. Das ermöglicht schnelle interaktive Klickkorrekturen nach der ersten
Analyse.

## Quellen und Lizenz

- Segment Anything: https://github.com/facebookresearch/segment-anything
  (Apache-2.0)
- Torchvision-Segmentierungsmodelle:
  https://docs.pytorch.org/vision/master/models.html
