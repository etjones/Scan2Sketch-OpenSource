"""Small dependency-free UI localization layer with English fallback."""

from __future__ import annotations

import locale
import os


_LANGUAGE_OVERRIDE = None


DE = {
    "theme.freecad": "FreeCAD-Design übernehmen", "theme.dark": "Dunkel", "theme.light": "Hell",
    "common.cancel": "Abbrechen", "common.undo": "Rückgängig", "common.redo": "Wiederholen",
    "start.title": "Scan2Sketch starten", "start.appearance": "Darstellung:",
    "start.workflow": "Arbeitsablauf:", "start.single": "Ein Scan → 2D-Skizze / Pad",
    "start.multi": "Drei Scans XY/XZ/YZ → geprüftes 3D-Modell (in Entwicklung)",
    "start.multi_tip": "Die Plausibilitätsprüfung ist vorhanden; der vollständige Drei-Scan-Assistent wird noch verbunden.",
    "start.scan_group": "1. Scan auswählen", "start.browse": "Durchsuchen …",
    "start.purpose": "2. Verwendungszweck", "start.original": "Originalgetreue Kontur",
    "start.negative": "Späterer Negativkörper im Slicer", "start.mode": "Modus:",
    "start.allowance": "XY-Spiel:", "start.per_side": " mm pro Seite",
    "start.inner": "Innenkonturen:", "start.inner_keep": "Innenkonturen übernehmen",
    "start.inner_ignore": "Innenkonturen ignorieren", "start.inner_select": "Später einzeln auswählen",
    "start.scale": "3. Maßstab", "start.dpi": "Scanauflösung:",
    "start.scale_hint": "DPI ist zunächst ein Vorschlag. Zwei-Punkt-Kalibrierung folgt im Korrekturfenster.",
    "start.pad": "4. Optionale Aufpolsterung", "start.pad_enable": "Nach Erstellung automatisch aufpolstern",
    "start.height": "Höhe:", "start.analyze": "Analysieren", "start.choose": "Scan auswählen",
    "start.file_missing": "Bitte eine vorhandene Bilddatei auswählen.",
    "start.file_type": "Unterstützt werden PNG, JPEG und TIFF.",
    "ortho.accessible": "Erklärung der Scanebenen XY, XZ und YZ",
    "ortho.tooltip": "XY = Draufsicht, XZ = Vorderansicht, YZ = Seitenansicht",
    "ortho.group": "NEU: XY + XZ + YZ für einfache 3D-Körper", "ortho.title": "Welcher Scan gehört wohin?",
    "ortho.xy": "XY – Draufsicht: Breite und Länge", "ortho.xz": "XZ – Vorderansicht: Breite und Höhe",
    "ortho.yz": "YZ – Seitenansicht: Länge und Höhe",
    "ortho.warning": "Jede Abmessung wird in zwei Scans geprüft. Widersprüche werden markiert; Scan2Sketch klebt Ansichten nicht ungeprüft zusammen.",
    "ortho.status": "Mehransichts-Rekonstruktion: in Entwicklung – derzeit noch nicht auswählbar.",
    "welcome.title": "Scan2Sketch", "welcome.headline": "Vom maßstäblichen Scan zur sauberen FreeCAD-Skizze",
    "welcome.body": "Scan auswählen, Maßstab prüfen, Kontur visuell korrigieren und als geschlossene Sketcher-Geometrie erzeugen.",
    "welcome.action": "Scan analysieren", "welcome.note": "Alpha-Version · 2D-Flatbed-Scans · keine erfundene 3D-Geometrie",
    "command.menu": "Scan2Sketch starten …", "command.tip": "Kalibrierten Scan analysieren und als geprüfte Skizze erzeugen",
    "command.analysis_failed": "Scan2Sketch – Analyse fehlgeschlagen", "command.sketch_failed": "Scan2Sketch – Skizze fehlgeschlagen",
    "command.body_title": "PartDesign Body erzeugen?",
    "command.body_question": "Kein eindeutiger PartDesign Body ist aktiv. Soll Scan2Sketch einen neuen Body erzeugen?",
    "command.pad_failed": "Skizze erstellt, Pad fehlgeschlagen", "command.success": "Scan2Sketch erfolgreich",
    "command.sketch_count": "Skizze mit {count} Geometrien wurde erstellt.", "command.pad_height": "\nPad-Höhe: {height:.2f} mm",
    "correction.title": "Scan2Sketch – Kontur prüfen", "correction.checks": "Prüfungen und Vorschläge",
    "correction.appearance_tip": "Darstellung nur für Scan2Sketch ändern", "correction.validate": "Kontur prüfen",
    "correction.calibrate": "Maßstab kalibrieren", "correction.line": "Abschnitt als Gerade",
    "correction.smooth": "Außenkontur glätten", "correction.smooth_tip": "Größte erlaubte Verschiebung gegenüber der erkannten Kontur",
    "correction.select_outer": "Außenkontur auswählen", "correction.remove": "Bereich entfernen",
    "correction.add": "Bereich hinzufügen", "correction.brush": "Werkzeugradius:",
    "correction.brush_tip": "Radius des Maskenwerkzeugs", "correction.mask_undo": "Maskenschritt zurück",
    "correction.tools": "Korrekturwerkzeuge", "correction.create": "Skizze erstellen",
    "correction.no_smooth": "Es ist keine polygonale Außenkontur zum Glätten vorhanden.",
    "correction.smooth_rejected": "Glättung abgelehnt: {error}",
    "correction.smoothed": "Kontur geglättet: RMS {rms:.3f} mm, Maximum {maximum:.3f} mm; markante Ecken wurden geschützt.",
    "correction.first_line": "Ersten Endpunkt des geraden Abschnitts anklicken",
    "correction.second_line": "Zweiten Endpunkt des geraden Abschnitts anklicken",
    "correction.first_cal": "Ersten Kalibrierpunkt anklicken", "correction.second_cal": "Zweiten Kalibrierpunkt anklicken",
    "correction.real_distance": "Reale Distanz", "correction.distance_prompt": "Abstand zwischen den Punkten:",
    "correction.cal_cancel": "Kalibrierung abgebrochen", "correction.calibrated": "Kalibriert: {scale:.6f} mm/Pixel ({dpi:.2f} dpi)",
    "correction.mask_instruction": "In den zu ändernden Bildbereich klicken – Werkzeugradius {radius:.2f} mm",
    "correction.select_instruction": "Auf das gewünschte Bauteil klicken", "correction.outer_selected": "Außenkontur anhand des Klickpunkts ausgewählt",
    "correction.reanalysis_missing": "Masken-Neuanalyse ist nicht verfügbar.", "correction.reanalysis_applied": "Maskenkorrektur angewendet ({count} Schritt(e))",
    "correction.reanalysis_rejected": "Maskenkorrektur abgelehnt: {error}", "correction.choose_two": "Bitte zwei verschiedene Endpunkte wählen",
    "correction.valid": "Gültig: {outer} Außenkontur(en), {inner} Innenkontur(en){suffix}",
    "correction.allowance": ", XY-Spiel {value:.2f} mm pro Seite", "correction.invalid": "Ungültig: {message}",
    "correction.invalid_generic": "Ungültige Kontur", "analysis.progress": "Scan wird analysiert …",
    "analysis.title": "Scan2Sketch – Bildanalyse",
    "primitive.none": "Kein Primitivvorschlag ausgewählt", "primitive.accept": "Übernehmen", "primitive.reject": "Ablehnen",
    "primitive.pending": "Bitte prüfen", "primitive.accepted": "Übernommen", "primitive.rejected": "Abgelehnt",
    "primitive.outer_circle": "Außenkreis: Ø {diameter:.2f} mm – {status}", "primitive.line": "Gerade – {status}",
    "primitive.details": "RMS-Abweichung: {rms:.3f} mm\nMaximale Abweichung: {maximum:.3f} mm",
    "errors.review": "[!] Kontur prüfen – {length:.2f} mm, Abweichung {deviation:.2f} mm",
    "errors.circle": "[?] Als Außenkreis übernehmen – Ø {diameter:.2f} mm",
    "errors.line": "[?] Markierten Abschnitt als Gerade übernehmen",
    "errors.residual": "RMS-Abweichung {rms:.3f} mm, maximale Abweichung {maximum:.3f} mm",
    "analysis.cancelling": "Analyse wird sicher abgebrochen …", "analysis.cancelled": "Bildanalyse wurde abgebrochen.",
    "canvas.original": "Originalkontur {index}", "canvas.original_circle": "Originalkreis {index}",
    "canvas.outer": "Außenkontur {index}", "canvas.inner": "Innenkontur {index}",
    "canvas.circle_hole": "Kreisloch {index}", "canvas.outer_circle": "Außenkreis {index}",
    "canvas.circle_proposal": "Vorschlag Außenkreis: Ø {diameter:.2f} mm, RMS {rms:.3f} mm, max. {maximum:.3f} mm",
    "canvas.line_proposal": "Vorschlag Gerade: RMS {rms:.3f} mm, max. {maximum:.3f} mm",
    "canvas.uncertain": "Unsicherer Abschnitt: {length:.2f} mm lang, max. Abweichung {deviation:.2f} mm",
    "workbench.tip": "Maßstäbliche Scans in saubere Skizzen umwandeln",
}

EN = {
    "theme.freecad": "Use FreeCAD theme", "theme.dark": "Dark", "theme.light": "Light",
    "common.cancel": "Cancel", "common.undo": "Undo", "common.redo": "Redo",
    "start.title": "Start Scan2Sketch", "start.appearance": "Appearance:",
    "start.workflow": "Workflow:", "start.single": "One scan → 2D sketch / pad",
    "start.multi": "Three scans XY/XZ/YZ → validated 3D model (in development)",
    "start.multi_tip": "The plausibility checks exist; the complete three-scan assistant is still being connected.",
    "start.scan_group": "1. Select scan", "start.browse": "Browse…",
    "start.purpose": "2. Intended use", "start.original": "True-to-size contour",
    "start.negative": "Later negative volume in a slicer", "start.mode": "Mode:",
    "start.allowance": "XY clearance:", "start.per_side": " mm per side",
    "start.inner": "Inner contours:", "start.inner_keep": "Keep inner contours",
    "start.inner_ignore": "Ignore inner contours", "start.inner_select": "Select individually later",
    "start.scale": "3. Scale", "start.dpi": "Scan resolution:",
    "start.scale_hint": "DPI is an initial suggestion. Two-point calibration follows in the correction window.",
    "start.pad": "4. Optional pad", "start.pad_enable": "Automatically pad after creation",
    "start.height": "Height:", "start.analyze": "Analyze", "start.choose": "Select scan",
    "start.file_missing": "Please select an existing image file.",
    "start.file_type": "PNG, JPEG and TIFF are supported.",
    "ortho.accessible": "Explanation of the XY, XZ and YZ scan planes",
    "ortho.tooltip": "XY = top view, XZ = front view, YZ = side view",
    "ortho.group": "NEW: XY + XZ + YZ for simple 3D bodies", "ortho.title": "Which scan belongs where?",
    "ortho.xy": "XY – top view: width and length", "ortho.xz": "XZ – front view: width and height",
    "ortho.yz": "YZ – side view: length and height",
    "ortho.warning": "Every dimension is checked in two scans. Conflicts are flagged; Scan2Sketch never joins views without validation.",
    "ortho.status": "Multi-view reconstruction is in development and cannot be selected yet.",
    "welcome.title": "Scan2Sketch", "welcome.headline": "From a calibrated scan to a clean FreeCAD sketch",
    "welcome.body": "Select a scan, verify its scale, correct the contour visually and create closed Sketcher geometry.",
    "welcome.action": "Analyze scan", "welcome.note": "Alpha version · 2D flatbed scans · no invented 3D geometry",
    "command.menu": "Start Scan2Sketch…", "command.tip": "Analyze a calibrated scan and create a validated sketch",
    "command.analysis_failed": "Scan2Sketch – analysis failed", "command.sketch_failed": "Scan2Sketch – sketch failed",
    "command.body_title": "Create a Part Design Body?",
    "command.body_question": "No unambiguous Part Design Body is active. Should Scan2Sketch create a new Body?",
    "command.pad_failed": "Sketch created, pad failed", "command.success": "Scan2Sketch completed",
    "command.sketch_count": "A sketch with {count} geometries was created.", "command.pad_height": "\nPad height: {height:.2f} mm",
    "correction.title": "Scan2Sketch – review contour", "correction.checks": "Checks and suggestions",
    "correction.appearance_tip": "Change appearance only for Scan2Sketch", "correction.validate": "Validate contour",
    "correction.calibrate": "Calibrate scale", "correction.line": "Interpret section as line",
    "correction.smooth": "Smooth outer contour", "correction.smooth_tip": "Maximum permitted displacement from the detected contour",
    "correction.select_outer": "Select outer contour", "correction.remove": "Remove region",
    "correction.add": "Add region", "correction.brush": "Tool radius:",
    "correction.brush_tip": "Radius of the mask tool", "correction.mask_undo": "Undo mask step",
    "correction.tools": "Correction tools", "correction.create": "Create sketch",
    "correction.no_smooth": "There is no polygonal outer contour to smooth.",
    "correction.smooth_rejected": "Smoothing rejected: {error}",
    "correction.smoothed": "Contour smoothed: RMS {rms:.3f} mm, maximum {maximum:.3f} mm; distinct corners were protected.",
    "correction.first_line": "Click the first endpoint of the straight section",
    "correction.second_line": "Click the second endpoint of the straight section",
    "correction.first_cal": "Click the first calibration point", "correction.second_cal": "Click the second calibration point",
    "correction.real_distance": "Real distance", "correction.distance_prompt": "Distance between the points:",
    "correction.cal_cancel": "Calibration cancelled", "correction.calibrated": "Calibrated: {scale:.6f} mm/pixel ({dpi:.2f} dpi)",
    "correction.mask_instruction": "Click the image region to change – tool radius {radius:.2f} mm",
    "correction.select_instruction": "Click the desired part", "correction.outer_selected": "Outer contour selected from the clicked point",
    "correction.reanalysis_missing": "Mask reanalysis is unavailable.", "correction.reanalysis_applied": "Mask correction applied ({count} step(s))",
    "correction.reanalysis_rejected": "Mask correction rejected: {error}", "correction.choose_two": "Please select two different endpoints",
    "correction.valid": "Valid: {outer} outer contour(s), {inner} inner contour(s){suffix}",
    "correction.allowance": ", XY clearance {value:.2f} mm per side", "correction.invalid": "Invalid: {message}",
    "correction.invalid_generic": "Invalid contour", "analysis.progress": "Analyzing scan…",
    "analysis.title": "Scan2Sketch – image analysis",
    "primitive.none": "No primitive suggestion selected", "primitive.accept": "Accept", "primitive.reject": "Reject",
    "primitive.pending": "Review required", "primitive.accepted": "Accepted", "primitive.rejected": "Rejected",
    "primitive.outer_circle": "Outer circle: Ø {diameter:.2f} mm – {status}", "primitive.line": "Line – {status}",
    "primitive.details": "RMS deviation: {rms:.3f} mm\nMaximum deviation: {maximum:.3f} mm",
    "errors.review": "[!] Review contour – {length:.2f} mm, deviation {deviation:.2f} mm",
    "errors.circle": "[?] Accept as outer circle – Ø {diameter:.2f} mm",
    "errors.line": "[?] Accept selected section as a line",
    "errors.residual": "RMS deviation {rms:.3f} mm, maximum deviation {maximum:.3f} mm",
    "analysis.cancelling": "Cancelling analysis safely…", "analysis.cancelled": "Image analysis was cancelled.",
    "canvas.original": "Original contour {index}", "canvas.original_circle": "Original circle {index}",
    "canvas.outer": "Outer contour {index}", "canvas.inner": "Inner contour {index}",
    "canvas.circle_hole": "Circular hole {index}", "canvas.outer_circle": "Outer circle {index}",
    "canvas.circle_proposal": "Suggested outer circle: Ø {diameter:.2f} mm, RMS {rms:.3f} mm, max. {maximum:.3f} mm",
    "canvas.line_proposal": "Suggested line: RMS {rms:.3f} mm, max. {maximum:.3f} mm",
    "canvas.uncertain": "Uncertain section: {length:.2f} mm long, max. deviation {deviation:.2f} mm",
    "workbench.tip": "Convert calibrated scans into clean sketches",
}


def set_language_override(language: str | None):
    global _LANGUAGE_OVERRIDE
    _LANGUAGE_OVERRIDE = language


def language() -> str:
    requested = _LANGUAGE_OVERRIDE or os.environ.get("SCAN2SKETCH_LANGUAGE")
    if not requested:
        try:
            from PySide import QtCore
        except ImportError:
            try:
                from PySide6 import QtCore
            except ImportError:
                QtCore = None
        if QtCore is not None:
            requested = QtCore.QLocale.system().name()
        if not requested:
            requested = locale.getlocale()[0]
    return "de" if str(requested or "").lower().startswith("de") else "en"


def tr(key: str, **values) -> str:
    catalog = DE if language() == "de" else EN
    template = catalog.get(key, EN.get(key, key))
    return template.format(**values) if values else template


_ERROR_TRANSLATIONS = {
    "Die Kalibrierpunkte müssen verschieden sein.": "The calibration points must be different.",
    "Die reale Distanz muss größer als 0 mm sein.": "The real distance must be greater than 0 mm.",
    "Ausgangsgeometrie ist ungültig.": "The initial geometry is invalid.",
    "Korrektur würde eine ungültige Kontur erzeugen.": "The correction would create an invalid contour.",
    "Außenkontur existiert nicht.": "The outer contour does not exist.",
    "Konturabschnitt liegt außerhalb der Punktliste.": "The contour section lies outside the point list.",
    "Ein Ersatzabschnitt benötigt mindestens zwei Punkte.": "A replacement section needs at least two points.",
    "Kreis existiert nicht.": "The circle does not exist.",
    "Der markierte Abschnitt weicht zu stark von einer Geraden ab": "The selected section deviates too much from a straight line",
    "Die Scan2Sketch-Laufzeitprüfung fehlt.": "The Scan2Sketch runtime check is missing.",
    "OpenCV-Hilfsumgebung ist unvollständig.": "The OpenCV helper environment is incomplete.",
    "Externe Bildanalyse hat das Zeitlimit überschritten.": "External image analysis exceeded the time limit.",
    "Bildanalyse wurde abgebrochen.": "Image analysis was cancelled.",
    "Kontur ist nicht geschlossen.": "The contour is not closed.",
    "Kontur benötigt mindestens drei verschiedene Punkte.": "The contour needs at least three distinct points.",
    "Kontur überschneidet sich selbst.": "The contour intersects itself.",
    "Kontur schließt keine messbare Fläche ein.": "The contour does not enclose a measurable area.",
    "Keine Außenkontur vorhanden.": "No outer contour is present.",
    "Innenkontur liegt nicht eindeutig in genau einer Außenkontur.": "The inner contour is not unambiguously inside exactly one outer contour.",
    "Zwei Innenkonturen schneiden sich.": "Two inner contours intersect.",
    "Kreisradius ist null oder negativ.": "The circle radius is zero or negative.",
    "Kreisloch liegt nicht vollständig in genau einer Außenkontur.": "The circular hole is not fully inside exactly one outer contour.",
    "Zwei Kreisöffnungen überlappen oder berühren sich.": "Two circular openings overlap or touch.",
    "Die Pad-Höhe muss größer als 0 mm sein.": "The pad height must be greater than 0 mm.",
    "FreeCAD hat für den Pad keine Form erzeugt.": "FreeCAD did not create a shape for the pad.",
    "Die von FreeCAD erzeugte Pad-Form ist ungültig.": "The pad shape created by FreeCAD is invalid.",
}


def localize_error(error) -> str:
    """Translate user-facing core errors while keeping English as fallback."""
    message = str(error)
    if language() == "de":
        return message
    if message in _ERROR_TRANSLATIONS:
        return _ERROR_TRANSLATIONS[message]
    for german, english in _ERROR_TRANSLATIONS.items():
        if message.startswith(german):
            return english + message[len(german):]
    return message
