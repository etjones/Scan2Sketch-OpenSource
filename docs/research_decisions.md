# Recherche- und Wiederverwendungsentscheidungen

Stand: 2026-07-13. Geprüft wurden die jeweiligen Projektseiten, README-/Lizenzangaben und die aktuellen offiziellen FreeCAD-Addon-Quellen. Vor einer späteren Codeübernahme ist zusätzlich eine dateigenaue Lizenzprüfung erforderlich.

| Projekt / Ansatz | Entscheidung | Begründung und Lizenzhinweis |
|---|---|---|
| FCBmpImport | Ideen adaptieren, keinen Code übernehmen | LGPL-2.1. Nützliche Bedienideen: Vorschau, Maßstab, Undo/Redo und Wire-Bearbeitung. Die 1-Bit-BMP-Beschränkung und potenziell Tausende FreeCAD-Objekte widersprechen den Produktzielen. Der dokumentierte „Cheat Factor“ verändert Geometrie zur Reparatur von Mehrfachknoten; Scan2Sketch soll solche Fälle stattdessen explizit erkennen und kontrolliert auflösen. |
| SvgWorkbench | Packaging-/Pfadideen beobachten; Rasterkern neu implementieren | LGPL-2.1-or-later oder LGPL-3.0-or-later. Aktives, aber ausdrücklich frühes WIP. SVG-Parsing ist nicht unsere Rasteranalyse; die moderne Struktur mit `package.xml` und getrenntem Python-Paket ist als Referenz interessant. Keine Abhängigkeit für den MVP. |
| toSketch | API-Ideen für Face→Sketch prüfen; vorerst keinen Code übernehmen | GPL-2.0-or-later. Arbeitet mit vorhandenen planaren Flächen/STEP-Geometrien, nicht mit Rasterbildern. Face-to-Sketch und geordnete Geometrie sind konzeptionell relevant; direkte Codeübernahme würde GPL-Kompatibilitäts- und Attributionsthemen auslösen und ist für den Spike unnötig. |
| Inkscape / Potrace | Vergleichsbasis und späterer Fallback | Gute Qualitätsreferenz für Vektorisierung, aber externer Prozess und zusätzliche Installation widersprechen dem integrierten MVP. Kein Kernbestandteil. |
| FreeCAD Addon Template / Addon Academy | Struktur adaptieren | Offizielle Referenz für `package.xml`, Workbench-Einstieg und Benutzer-Add-on-Struktur. Das Template weist ausdrücklich darauf hin, für das eigene Add-on eine Lizenz zu wählen. |
| OpenCascade / FreeCAD Part | CAD-Validierung und Offset evaluieren | Bereits Teil von FreeCAD. Für endgültige Face-/Wire-Prüfung und möglicherweise 2D-Offset bevorzugt, weil keine zusätzliche Benutzerinstallation nötig ist. Sonderfälle müssen mit echten Geometrien getestet werden. |

## Entscheidung zum Bildverarbeitungs-Backend

Für den ersten Spike wird **Pillow + NumPy + SciPy** verwendet:

- alle drei Module sind in der konkret geprüften FreeCAD-1.1.1-Installation vorhanden;
- der Spike benötigt keine Installation und verändert FreeCAD nicht;
- der Bildkern bleibt FreeCAD-unabhängig;
- die aktuelle Implementierung ist deutlich als begrenzter konvexer Spike markiert und nicht als Produktionssegmentierung ausgegeben.

Für den Produktionskern ist **scikit-image** der bevorzugte nächste Kandidat. Es steht aktuell auf der offiziellen Liste erlaubter Python-Pakete und bietet Segmentierung, Morphologie, Konturen und Messfunktionen. Es ist auf diesem Rechner noch nicht installiert; eine Installation wird nicht ungefragt vorgenommen. Zuerst wird geprüft, ob Addon Manager die Abhängigkeit benutzerfreundlich bereitstellen kann.

OpenCV wurde inzwischen in einer isolierten Projektumgebung als klassisches
Backend umgesetzt und an synthetischen sowie realen Scans geprüft. Es bleibt
vom FreeCAD-Start entkoppelt; eine spätere Installationsstrategie muss vor einer
Veröffentlichung noch geklärt werden.

Ein zusätzlicher offizieller Segment-Anything-/PyTorch-Spike zeigt deutliche
Vorteile bei schwierigen Außensilhouetten, aber keine verlässliche technische
Lochgeometrie. Deshalb wird kein neuronales Netz alleiniger Geometrieerzeuger.
Vorgesehen ist eine hybride Architektur: optionaler neuronaler Maskenvorschlag,
klassische Kontur- und Primitive-Erkennung sowie deterministische
Topologie-/FreeCAD-Prüfung. Details und Messwerte stehen in `docs/sam_spike.md`.

## Quellen

- FCBmpImport: https://github.com/mwganson/fcbmpimport
- SvgWorkbench: https://github.com/mnesarco/SvgWorkbench
- toSketch: https://github.com/KeithSloan/toSketch
- FreeCAD Addon Template: https://github.com/FreeCAD/Addon-Template
- Erlaubte Python-Pakete: https://github.com/FreeCAD/FreeCAD-addons/blob/master/ALLOWED_PYTHON_PACKAGES.txt
- Addon Academy: https://freecad.github.io/Addon-Academy/
