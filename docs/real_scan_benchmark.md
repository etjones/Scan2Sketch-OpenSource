# Reale Scanner-Kalibrierung

Stand: 2026-07-14

## Quelldateien

- Bauteilscan: lokaler Referenzscan `Scan_20260713 (2).png`
- Unterlegscheibe: lokaler Referenzscan `Scan_20260714 (2).png`
- dunkles quadratisches Teil: lokaler Referenzscan `Scan_20260714 (3).png`
- Maulschlüssel: lokaler Referenzscan `Scan_20260714 (4).png`
- Maßstabscan: lokaler Referenzscan `Scan_20260714.png`
- Scanner: HP DeskJet 2540

Die Quelldateien bleiben außerhalb des Repositorys unverändert. Es werden keine FreeCAD-Dateien oder Einstellungen verändert.

## PNG-Metadaten

Beide Bilder besitzen 2550 × 3508 Pixel und melden 299,9994 DPI. Daraus folgen 215,9004 × 297,0113 mm. Diese Werte stimmen mit den von FreeCAD am Bildflächen-Objekt angezeigten 215,90 × 297,01 mm überein.

## Mehrpunktprüfung am Holzmaßstab

Im Maßstabscan wurden 21 aufeinanderfolgende Zentimetermarken von 10 bis 210 mm ausgewertet. Eine lineare Ausgleichsrechnung über alle Marken ergab:

| Wert | Ergebnis |
|---|---:|
| Pixel pro Zentimeter | 118,1481 px/cm |
| Aus Marken bestimmter Maßstab | 300,0961 DPI |
| PNG-Metadaten | 299,9994 DPI |
| relative Differenz | 0,0322 % |
| RMS-Restfehler der Marken | 0,0984 mm |
| maximaler Restfehler einer Marke | 0,1698 mm |

Die Restfehler umfassen nicht nur den Scanner, sondern auch Strichbreite, automatische Wahl der Strichmitte, Auflage und Fertigungstoleranz des Holzmaßstabs. Sie sind daher keine direkte Aussage über die spätere Konturerkennungsgenauigkeit.

## Entscheidung

Für Scans mit denselben Einstellungen wird 300 DPI beziehungsweise `25,4 / 300 = 0,0846667 mm/px` als plausibler Ausgangsmaßstab akzeptiert. Die Mehrpunktmessung bestätigt die Metadaten. Zwei-Punkt- oder Mehrpunktkalibrierung bleibt als manuelle Kontrollmöglichkeit erhalten, insbesondere wenn Metadaten fehlen oder Bilder nachträglich skaliert wurden.
## Benchmarkstand 14.07.2026

Alle vier Bilder besitzen 2550 x 3508 Pixel und rund 300 DPI. Die automatische
Regionensuche kombiniert inzwischen Sättigung, globalen Farbabstand und lokalen
Kontrast. Der lokale Kontrast ist entscheidend bei dem ungleichmäßig hellen
Scannerhintergrund. GrabCut arbeitet für große Objekte auf einer verkleinerten
Arbeitskopie; die finale Kontur wird weiterhin in Originalauflösung gewonnen.

| Scan | Region vollständig | Topologie gültig | Analysefreigabe | Grund bei Blockade |
|---|---:|---:|---:|---|
| Messingmutter | ja | ja | ja | - |
| Unterlegscheibe | ja | ja | ja | - |
| schwarzes Quadrat | ja | ja | nein | Schattenkante: P95 0,323 mm |
| Maulschlüssel | ja | ja | nein | reflektierende Kante: P95 0,728 mm |

Die zuvor fälschlich als Loch erkannte runde Prägung des Schlüssels wird jetzt
verworfen, weil sie nicht vollständig als Loch innerhalb der Außenkontur liegt.
Der Randvergleich verwendet symmetrische Konturabstände und funktioniert damit
auch für lange oder konkave Formen; die alte sternförmige Radialmessung bleibt
nur als Zusatzdiagnose erhalten.

Eine blockierte Analyse ist hier beabsichtigt: Sie liefert eine gültige
Korrekturvorlage, darf aber ohne Benutzerbestätigung noch keine endgültige
Skizze erzeugen. Reale Kontrollmaße fehlen weiterhin und sind für eine Aussage
zur absoluten Maßgenauigkeit erforderlich.
