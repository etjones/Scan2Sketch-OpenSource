"""Run inside a genuine FreeCAD GUI process and close it after reporting."""

from pathlib import Path
import json
import os
import sys
import traceback
import runpy

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App
import FreeCADGui as Gui

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtWidgets


REPORT_PATH = ROOT / "build" / "installed-gui-validation.json"


def finish():
    report = {
        "success": False,
        "freecad_version": ".".join(App.Version()[:3]),
        "user_app_data_dir": App.getUserAppDataDir(),
        "project_root": str(ROOT),
    }
    try:
        user_addon = Path(App.getUserAppDataDir()) / "Mod" / "Scan2Sketch"
        report["user_addon_path"] = str(user_addon)
        report["user_addon_exists"] = user_addon.exists()
        report["user_addon_resolved"] = str(user_addon.resolve())
        report["resolves_to_project"] = user_addon.resolve() == ROOT.resolve()
        workbenches = Gui.listWorkbenches()
        report["available_workbenches"] = sorted(workbenches.keys())
        workbench_name = next(
            (
                name
                for name in ("Scan2Sketch", "Scan2SketchWorkbench")
                if name in workbenches
            ),
            None,
        )
        report["workbench_internal_name"] = workbench_name
        report["workbench_auto_discovered_in_script_mode"] = workbench_name is not None
        if workbench_name is None:
            # FreeCAD launched with a Python file does not always autoload user
            # workbenches. Load the same installed entry point for this GUI test.
            runpy.run_path(str(user_addon / "InitGui.py"))
            workbenches = Gui.listWorkbenches()
            workbench_name = next(
                (name for name in ("Scan2Sketch", "Scan2SketchWorkbench") if name in workbenches),
                None,
            )
        report["workbench_internal_name"] = workbench_name
        report["workbench_discovered"] = workbench_name is not None
        if workbench_name is None:
            raise RuntimeError("Scan2Sketch wurde nicht als Workbench entdeckt.")
        Gui.activateWorkbench(workbench_name)
        QtWidgets.QApplication.processEvents()
        report["active_workbench"] = Gui.activeWorkbench().name()
        report["command_registered"] = "Scan2Sketch_Start" in Gui.listCommands()
        if not report["command_registered"]:
            raise RuntimeError("Scan2Sketch_Start wurde nicht registriert.")

        from scan2sketch.core.external_backend import ExternalOpenCVBackend
        from scan2sketch.core.calibration import Calibration
        from scan2sketch.freecad.document import create_body
        from scan2sketch.freecad.pad_writer import create_pad
        from scan2sketch.freecad.sketch_writer import create_scan_sketch
        from scan2sketch.ui.background_analysis import run_with_progress
        from scan2sketch.ui.correction_dialog import CorrectionDialog
        from scan2sketch.ui.start_dialog import StartDialog
        from scan2sketch.ui.start_dialog import StartOptions
        from scan2sketch.ui.welcome import show_welcome_page
        from scan2sketch.workflow import analyze_start_options, analyze_with_calibration

        backend = ExternalOpenCVBackend(ROOT)
        runtime = backend.validate_runtime()
        report["helper_runtime"] = runtime
        welcome = show_welcome_page()
        QtWidgets.QApplication.processEvents()
        report["central_welcome_visible"] = welcome.isVisible()
        report["central_welcome_action"] = welcome.start_button.text()
        dialog = StartDialog(Gui.getMainWindow())
        dialog.show()
        QtWidgets.QApplication.processEvents()
        report["start_dialog_visible"] = dialog.isVisible()
        report["start_dialog_title"] = dialog.windowTitle()
        report["start_dialog_dark_light_modes"] = [
            dialog.theme.itemData(index) for index in range(dialog.theme.count())
        ]
        dialog.close()

        options = StartOptions(
            image_path=Path.home() / "Downloads" / "Scan_20260714 (2).png",
            mode="negative",
            dpi=300.0,
            xy_allowance_mm=0.20,
            inner_contours="ignore",
            create_pad=True,
            pad_height_mm=4.0,
            theme_mode="dark",
        )
        workflow = run_with_progress(
            Gui.getMainWindow(),
            lambda: analyze_start_options(options, backend),
            backend.cancel,
        )
        correction = CorrectionDialog(
            options.image_path,
            workflow.analysis,
            Gui.getMainWindow(),
            theme_mode=options.theme_mode,
            reanalyze=lambda edits, mm_per_pixel, selection_point_px: analyze_with_calibration(
                options,
                backend,
                Calibration(mm_per_pixel, "installed-gui-test"),
                edits,
                selection_point_px,
            ).analysis,
            cancel_reanalysis=backend.cancel,
            xy_allowance_mm=options.xy_allowance_mm,
        )
        correction.show()
        QtWidgets.QApplication.processEvents()
        report["correction_dialog_visible"] = correction.isVisible()
        report["correction_geometry_valid"] = correction.validate_geometry().valid
        report["correction_create_enabled"] = correction.create_button.isEnabled()
        geometry = correction.output_geometry
        correction.close()

        document = App.newDocument("Scan2SketchInstalledGuiTest")
        body = create_body(document)
        sketch = create_scan_sketch(
            document, body, geometry, "ScanSketch_NEGATIV_XY0.20"
        )
        pad = create_pad(
            document, body, sketch, options.pad_height_mm, "ScanPad_NEGATIV_XY0.20"
        )
        document.recompute()
        report["real_scan_outer_loops"] = len(geometry.outer_loops)
        report["real_scan_hole_count"] = len(geometry.inner_loops) + sum(
            circle.is_hole for circle in geometry.circles
        )
        report["real_scan_sketch_geometries"] = sketch.GeometryCount
        report["real_scan_sketch_valid"] = sketch.Shape.isValid()
        report["real_scan_pad_succeeded"] = pad.succeeded
        report["real_scan_pad_valid"] = bool(pad.pad and pad.pad.Shape.isValid())
        report["real_scan_solid_count"] = len(pad.pad.Shape.Solids) if pad.pad else 0
        App.closeDocument(document.Name)
        report["success"] = all(
            (
                report["user_addon_exists"],
                report["resolves_to_project"],
                report["workbench_discovered"],
                report["command_registered"],
                report["start_dialog_visible"],
                report["central_welcome_visible"],
                runtime.get("ok"),
                report["correction_dialog_visible"],
                report["correction_geometry_valid"],
                report["correction_create_enabled"],
                report["real_scan_sketch_valid"],
                report["real_scan_pad_succeeded"],
                report["real_scan_pad_valid"],
                report["real_scan_solid_count"] == 1,
            )
        )
    except Exception as exc:
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    QtWidgets.QApplication.quit()


QtCore.QTimer.singleShot(1000, finish)
