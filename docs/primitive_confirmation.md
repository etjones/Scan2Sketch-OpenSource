# Bestätigung geometrischer Primitive

Stand: 2026-07-14

Erkannte Kreise ersetzen die gemessene Polygonkontur nicht stillschweigend.
Der Bildkern speichert einen neutralen, serialisierbaren Vorschlag mit:

- Zielkontur,
- Mittelpunkt und Radius in Millimetern,
- RMS-Abweichung,
- maximaler Abweichung,
- Status `pending`, `accepted` oder `rejected`.

Im Korrektur-Canvas bleibt das Original grün sichtbar. Der vorgeschlagene Kreis
wird gelb darübergelegt. Das Review-Panel zeigt Durchmesser und Abweichungen und
bietet „Übernehmen“, „Ablehnen“, „Rückgängig“ und „Wiederholen“.

„Übernehmen“ ist eine validierte Änderung der neutralen Geometrie: Erst dann
wird die Polygon-Außenkontur entfernt und durch `CircleMM(is_hole=False)`
ersetzt. Die FreeCAD-Schreibschicht erzeugt daraus `Part.Circle` innerhalb des
echten `Sketcher::SketchObject`. Ablehnen lässt das Polygon unverändert.

## Verifikation

- Unterlegscheibe vor Bestätigung: 26 Außenkanten, ein Kreisloch und ein gelber
  Außenkreisvorschlag.
- Nach Bestätigung: genau zwei echte Kreise.
- FreeCAD 1.1.1: gültige Fläche, gültiges 3,6-mm-Pad, ein Solid.
- Undo/Redo stellt Polygon- und Kreiszustand exakt wieder her.
- Qt-Offscreen-Test bestätigt Canvas, anklickbare Aufgaben und alle vier
  Review-Schaltflächen.
- Gesamter Teststand: 28 bestandene automatisierte Kern-/OpenCV-Tests.

Das Panel ist inzwischen in den ersten vollständigen, noch
dokumentunabhängigen `CorrectionDialog` eingebunden. Canvas, Aufgabenliste,
Primitive-Review, Validierungsstatus sowie „Abbrechen“ und „Skizze erstellen“
arbeiten zusammen. Erst „Skizze erstellen“ gibt eine gültige neutrale Geometrie
an die spätere FreeCAD-Kommandoschicht weiter; Abbrechen verändert kein
FreeCAD-Dokument.

Mehrere negative Klickpunkte werden getrennt als Lochaufträge ausgewertet.
Zwei Klicks können zwei unterschiedlich große Kreisöffnungen auswählen;
doppelte Treffer werden zusammengeführt. Ein synthetischer FreeCAD-Test mit
einem Außenkreis und zwei Lochkreisen erzeugt drei Sketch-Geometrien, eine
gültige Fläche und ein gültiges Pad mit einem Solid.

Aktueller Teststand: 30 bestandene automatisierte Kern-/OpenCV-Tests sowie zwei
erfolgreiche Qt-Offscreen-Interaktionstests. Die nächste Ausbaustufe erweitert
das Vorschlagsmodell auf Geraden und Bögen und verbindet danach den akzeptierten
Dialogausgang mit der transaktionssicheren FreeCAD-Kommandoschicht.

## Markierten Abschnitt als Gerade interpretieren

Der Korrekturdialog besitzt einen Fadenkreuzmodus „Abschnitt als Gerade“.
Zwei Klicks werden auf die nächstliegenden Konturpunkte abgebildet; von den zwei
möglichen Wegen entlang einer geschlossenen Kontur wird der kürzere Abschnitt
gewählt. Eine orthogonale Geradenanpassung verwendet sämtliche ausgewählten
Randpunkte und zeigt RMS- sowie maximale Abweichung in Millimetern.

Überschreitet der Abschnitt 0,25 mm RMS oder 0,60 mm maximale Abweichung, wird
kein Vorschlag erzeugt. Ein zulässiger Vorschlag erscheint gelb und ersetzt die
Originalpunkte erst nach „Übernehmen“. Ablehnen und Undo/Redo erhalten den
ursprünglichen Verlauf.

Der FreeCAD-Durchstich reduzierte eine leicht wellige Seite von sechs
Konturpunkten auf eine mathematische Gerade. Das gesamte Rechteck sank von acht
auf vier Sketch-Geometrien (RMS 0,031 mm, Maximum 0,047 mm); Fläche und
3,6-mm-Pad waren gültig und enthielten genau einen Solid.

Aktualisierter Teststand: 32 bestandene automatisierte Tests sowie erfolgreiche
Qt- und FreeCAD-Integrationstests. Als Nächstes folgen Kreisbögen und eine
sichtbare Markierung der beiden gewählten Endpunkte.
