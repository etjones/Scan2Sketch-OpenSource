"""Fresh-profile GUI validation intended for a real FreeCAD process."""

from pathlib import Path
import json
import os
import runpy
import sys
import time

ROOT = Path(os.environ.get(
    "SCAN2SKETCH_TEST_ROOT", Path(__file__).resolve().parents[1]
))
# FreeCAD may have discovered another installed Scan2Sketch workbench before
# executing this validation script.  The audit must exercise ROOT exclusively,
# otherwise a stale user installation can make a candidate appear broken (or
# accidentally hide a packaging defect).
for name in tuple(sys.modules):
    if name == "scan2sketch" or name.startswith("scan2sketch."):
        del sys.modules[name]
sys.path[:] = [entry for entry in sys.path if Path(entry or ".").resolve() != ROOT.resolve()]
sys.path.insert(0, str(ROOT))
ARTIFACT_ROOT = Path(os.environ.get(
    "SCAN2SKETCH_TEST_ARTIFACT_ROOT",
    Path(__file__).resolve().parents[1] / "build" / "first-run-audit",
))
PROFILE = ARTIFACT_ROOT / "gui-profile.json"
REPORT = ARTIFACT_ROOT / "gui-report.json"
os.environ["SCAN2SKETCH_CALIBRATION_PROFILE"] = str(PROFILE)
PROFILE.unlink(missing_ok=True)

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets


report = {"success": False}


def fail(exc):
    report["error"] = repr(exc)
    package = sys.modules.get("scan2sketch")
    report["scan2sketch_file"] = getattr(package, "__file__", None)
    report["scan2sketch_path"] = list(getattr(package, "__path__", [])) if package else []
    report["sys_path_head"] = list(sys.path[:5])
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    QtWidgets.QApplication.quit()


def inspect():
    try:
        from scan2sketch.ui.calibration_setup_dialog import (
            CalibrationSetupDialog, show_calibration_setup,
        )
        dialogs = [widget for widget in QtWidgets.QApplication.topLevelWidgets()
                   if isinstance(widget, CalibrationSetupDialog) and widget.isVisible()]
        report["setup_dialog_count"] = len(dialogs)
        report["setup_enabled"] = bool(dialogs and dialogs[0].isEnabled())
        report["override_cursor_after_workbench_load"] = bool(QtWidgets.QApplication.overrideCursor())
        report["choice_button_count"] = len(dialogs[0].findChildren(QtWidgets.QPushButton)) if dialogs else 0
        duplicate = show_calibration_setup(Gui.getMainWindow(), ROOT)
        report["duplicate_reused"] = bool(dialogs and duplicate is dialogs[0])
        if dialogs:
            cancel = dialogs[0].findChild(QtWidgets.QDialogButtonBox)
            cancel.rejected.emit()
            QtWidgets.QApplication.processEvents()
            report["cancel_closed"] = not dialogs[0].isVisible()

        # Corrupt data must reopen setup rather than breaking first-run setup.
        PROFILE.parent.mkdir(parents=True, exist_ok=True)
        PROFILE.write_text("{", encoding="utf-8")
        corrupt_dialog = show_calibration_setup(Gui.getMainWindow(), ROOT)
        report["corrupt_profile_relocked"] = isinstance(corrupt_dialog, CalibrationSetupDialog)
        corrupt_dialog.reject()

        # A valid saved profile unlocks the welcome page without another modal.
        PROFILE.write_text(json.dumps({"schema_version": 2, "accepted": True,
                                       "acquisition_scale_factor": 1.01}), encoding="utf-8")
        page = show_calibration_setup(Gui.getMainWindow(), ROOT)
        report["valid_profile_skips_setup"] = page is None
        report["diagnostic_command_registered"] = "Scan2Sketch_Diagnostics" in Gui.listCommands()
        report["success"] = all([
            report["setup_dialog_count"] == 1,
            report["setup_enabled"],
            report["choice_button_count"] == 4,
            report["duplicate_reused"],
            report["cancel_closed"],
            report["corrupt_profile_relocked"],
            report["valid_profile_skips_setup"],
            report["diagnostic_command_registered"],
        ])
        REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        QtCore.QTimer.singleShot(100, QtWidgets.QApplication.quit)
    except Exception as exc:
        fail(exc)


def activate():
    try:
        # Importing FreeCADGui discovers user workbenches and can repopulate
        # these modules after the initial cleanup above.  Purge once more at
        # the last possible moment so this workbench load cannot reuse them.
        for name in tuple(sys.modules):
            if name == "scan2sketch" or name.startswith("scan2sketch."):
                del sys.modules[name]
        sys.path[:] = [entry for entry in sys.path
                       if Path(entry or ".").resolve() != ROOT.resolve()]
        sys.path.insert(0, str(ROOT))
        runpy.run_path(str(ROOT / "InitGui.py"))
        started = time.perf_counter()
        Gui.activateWorkbench("Scan2SketchWorkbench")
        report["workbench_load_seconds"] = time.perf_counter() - started
        QtCore.QTimer.singleShot(500, inspect)
    except Exception as exc:
        fail(exc)


QtCore.QTimer.singleShot(500, activate)
