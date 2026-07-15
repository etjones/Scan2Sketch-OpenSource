# Experimenteller X/Y/Z-Mehransichtsmodus

## Ehrliche Produktgrenze

Drei flache Scans sind keine allgemeine 3D-Rekonstruktion. Verdeckte Flächen,
Hinterschneidungen, Fasen, Rundungen in Tiefenrichtung und innere Hohlräume sind
aus drei Silhouetten nicht eindeutig bestimmbar. Scan2Sketch darf diese
Informationen nicht erfinden.

## Erste unterstützte Formklasse

Der erste sichere Anwendungsfall ist ein achsenparallel gescannter Quader:

- XY-Ansicht liefert X und Y.
- XZ-Ansicht liefert X und Z.
- YZ-Ansicht liefert Y und Z.
- Jede Dimension wird dadurch zweimal gemessen.
- Stimmen die beiden Messwerte nicht innerhalb einer sichtbaren Toleranz
  überein, wird die Rekonstruktion abgelehnt.

Für eine überall gleich dicke, aber in XY unregelmäßige Form (beispielsweise
einen flach liegenden Maulschlüssel) gilt dieselbe Ausdehnungsprüfung: XY darf
die komplexe Kontur liefern, während XZ und YZ die Dicke Z und die gemeinsamen
X-/Y-Ausdehnungen bestätigen. Erst wenn diese Werte zusammenpassen, darf die
XY-Kontur mit der bestätigten Dicke extrudiert werden. Das beweist keine Fasen,
Prägungen oder Vertiefungen; diese bleiben ausdrücklich unrekonstruiert.

Die neutrale und FreeCAD-unabhängige Konsistenzprüfung liegt in
`scan2sketch/core/orthographic.py`. Sie erzeugt noch kein Dokumentobjekt.

## Nächste Integrationsschritte

1. Startdialog erhält getrennte Dateifelder für XY, XZ und YZ sowie den klaren
   Hinweis „Experimentell – nur einfache orthogonale Körper“.
2. Jede Ansicht wird einzeln kalibriert, segmentiert und im Korrekturfenster
   bestätigt.
3. Orientierung und gemeinsame Achsen werden vom Benutzer bestätigt.
4. Der Quader-Konsistenztest muss bestehen.
5. Erst danach erzeugt der Hauptthread einen parametrischen FreeCAD-Quader.

Spätere Extrusionen aus übereinstimmenden Silhouetten sind denkbar, benötigen
aber boolesche Schnittmengen und deutlich strengere Ambiguitätsprüfungen. Sie
gehören nicht in den ersten sicheren Mehransichts-MVP.
