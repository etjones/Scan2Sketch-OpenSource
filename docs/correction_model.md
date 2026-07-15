# Lokales Korrekturmodell

Stand: 14.07.2026

Die Segmentierungsvarianten werden nicht nur zu einem globalen Stabilitätswert
zusammengefasst. Für jeden Punkt der erkannten Außenkontur wird der größte
Abstand zu den Kandidatenkonturen in Millimetern bestimmt. Zusammenhängende
Punkte oberhalb von 0,25 mm werden zu einem `CorrectionSection` gruppiert.

Jeder Abschnitt enthält:

- Start- und Endindex auf der hochauflösenden Kontur,
- Länge in Millimetern,
- 95-%- und maximale Abweichung,
- Begrenzungsrahmen in Millimeterkoordinaten,
- die darzustellende Polylinie,
- eine empfohlene Benutzeraktion.

Kurze Lücken von höchstens acht Konturpunkten werden geschlossen, damit ein
zusammenhängender Schattenbereich nicht als viele einzelne Fehler erscheint.
Abschnitte unter 0,5 mm werden verworfen. Im Overlay bleiben alle relevanten
Abschnitte rot sichtbar. Die priorisierte `review_queue` enthält nur Abschnitte
ab 2,0 mm Länge oder 0,75 mm maximaler Abweichung.

Damit existieren nun zwei getrennte Freigaben:

- `ready_for_sketch`: automatische Übernahme ist geometrisch und messtechnisch
  ausreichend stabil.
- `ready_for_correction_review`: die Topologie ist gültig und das Ergebnis kann
  gefahrlos im Korrekturfenster bearbeitet werden, obwohl einzelne Randbereiche
  noch nicht automatisch freigegeben sind.

Beim schwarzen Quadrat werden die Schattenseiten lokal markiert. Beim
Maulschlüssel konzentrieren sich die Marker auf reflektierende Außenkanten und
die beiden Maulöffnungen. Stabile Konturteile bleiben grün.

## Korrektursitzung und Undo/Redo

`core/correction_session.py` verwaltet ausschließlich Kopien des neutralen
Millimetermodells. Es werden in dieser Phase keine FreeCAD-Objekte verändert.
Jede bestätigte Aktion erzeugt einen validierten Sitzungszustand. Undo und Redo
verschieben nur den Verlaufscursor und stellen Geometrie sowie bestätigte
Fehlerabschnitte exakt wieder her.

Derzeit unterstützte Kernaktionen:

- lokalen Außenkonturabschnitt ersetzen,
- vollständige Außenkontur ersetzen,
- erkannte Kreis-/Lochkontur deaktivieren oder wieder aktivieren,
- einen Prüfabschnitt ausdrücklich bestätigen,
- Undo und Redo.

Eine Änderung wird vor dem Commit mit derselben Topologieprüfung wie das finale
Ergebnis geprüft. Selbstüberschneidungen und andere ungültige Profile lösen
`CorrectionRejected` mit den konkreten Validierungsfehlern aus. Der vorherige
Sitzungszustand bleibt dabei unverändert. Abschnitte, die den Speicheranfang der
geschlossenen Kontur überschreiten, werden ausdrücklich unterstützt.

Die realen Korrekturabschnitte enthalten nun Zielanker auf der vereinfachten
neutralen Kontur (`loop_index`, `start_vertex`, `end_vertex`). Damit kann die
spätere Oberfläche von einem roten Bildabschnitt deterministisch zur
betroffenen Geometrie springen.
