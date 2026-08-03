"""Validate that every calibration dialog fits and exposes usable controls."""

from pathlib import Path
import json
import os
import sys

ROOT = Path(os.environ["SCAN2SKETCH_TEST_ROOT"])
REPORT = Path(os.environ["SCAN2SKETCH_TEST_LAYOUT_REPORT"])
os.environ["SCAN2SKETCH_CALIBRATION_PROFILE"] = str(REPORT.with_suffix(".profile.json"))
sys.path.insert(0, str(ROOT))

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets


def rect_inside(inner, outer):
    return (outer.left() <= inner.left() and outer.top() <= inner.top()
            and inner.right() <= outer.right() and inner.bottom() <= outer.bottom())


def inspect_dialog(dialog):
    dialog.show()
    QtWidgets.QApplication.processEvents()
    available = QtWidgets.QApplication.primaryScreen().availableGeometry()
    visible_buttons = [button for button in dialog.findChildren(QtWidgets.QPushButton)
                       if button.isVisible()]
    global_rects = []
    for button in visible_buttons:
        top_left = button.mapToGlobal(QtCore.QPoint(0, 0))
        global_rects.append(QtCore.QRect(top_left, button.size()))
    overlaps = []
    for first in range(len(global_rects)):
        for second in range(first + 1, len(global_rects)):
            intersection = global_rects[first].intersected(global_rects[second])
            if intersection.width() > 2 and intersection.height() > 2:
                overlaps.append([first, second])
    result = {
        "class": type(dialog).__name__,
        "enabled": dialog.isEnabled(),
        "fits_screen": rect_inside(dialog.frameGeometry(), available),
        "visible_button_count": len(visible_buttons),
        "enabled_button_count": sum(button.isEnabled() for button in visible_buttons),
        "button_overlaps": overlaps,
        "size": [dialog.width(), dialog.height()],
        "available": [available.width(), available.height()],
    }
    dialog.reject()
    QtWidgets.QApplication.processEvents()
    return result


def run():
    try:
        from scan2sketch.ui.calibration_setup_dialog import CalibrationSetupDialog
        from scan2sketch.ui.grid_calibration_dialog import GridCalibrationDialog
        from scan2sketch.ui.paper_calibration_wizard import PaperCalibrationWizard
        from scan2sketch.ui.ruler_calibration_dialog import RulerCalibrationDialog

        parent = Gui.getMainWindow()
        dialogs = [
            CalibrationSetupDialog(ROOT, parent),
            PaperCalibrationWizard(ROOT, parent),
            RulerCalibrationDialog(ROOT, parent),
            GridCalibrationDialog(ROOT, parent),
        ]
        results = [inspect_dialog(dialog) for dialog in dialogs]
        success = all(item["enabled"] and item["fits_screen"]
                      and item["enabled_button_count"] > 0
                      and not item["button_overlaps"] for item in results)
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps({"success": success, "dialogs": results}, indent=2), encoding="utf-8")
    except Exception as exc:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps({"success": False, "error": repr(exc)}, indent=2), encoding="utf-8")
    QtWidgets.QApplication.quit()


QtCore.QTimer.singleShot(500, run)
