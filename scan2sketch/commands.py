"""FreeCAD GUI commands; image processing remains behind a neutral boundary."""

from __future__ import annotations

from pathlib import Path
from .i18n import localize_error, tr


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _dialog_exec(dialog):
    return dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()


class StartScan2SketchCommand:
    def GetResources(self):
        return {
            "MenuText": tr("command.menu"),
            "ToolTip": tr("command.tip"),
            "Pixmap": str(
                PROJECT_ROOT / "scan2sketch" / "resources" / "icons" / "scan.svg"
            ),
        }

    def IsActive(self):
        return True

    def Activated(self):
        import FreeCADGui as Gui

        try:
            from PySide import QtCore, QtWidgets
        except ImportError:
            from PySide6 import QtCore, QtWidgets

        from .core.external_backend import ExternalOpenCVBackend
        from .freecad.document import (
            active_or_new_document,
            create_body,
            selected_or_single_body,
        )
        from .freecad.pad_writer import create_pad
        from .freecad.sketch_writer import create_scan_sketch
        from .ui.correction_dialog import CorrectionDialog
        from .ui.background_analysis import run_with_progress
        from .ui.start_dialog import StartDialog
        from .core.calibration import Calibration
        from .workflow import analyze_start_options, analyze_with_calibration

        parent = Gui.getMainWindow()
        from .ui.calibration_setup_dialog import ensure_calibration_setup
        if not ensure_calibration_setup(parent, PROJECT_ROOT):
            QtWidgets.QMessageBox.information(
                parent, tr("setup.required_title"), tr("setup.required_body")
            )
            return
        start = StartDialog(parent)
        if not _dialog_exec(start):
            return
        options = start.options()
        if start.requested_action == "measure":
            from .ui.measurement_dialog import MeasurementDialog
            from .core.image_metadata import read_image_size
            backend = ExternalOpenCVBackend(PROJECT_ROOT)
            try:
                preview = backend.prepare_measurement_preview(options.image_path)
            except Exception as exc:
                QtWidgets.QMessageBox.critical(
                    parent, tr("command.analysis_failed"), localize_error(exc)
                )
                return
            _dialog_exec(MeasurementDialog(
                preview, options.dpi, parent,
                theme_mode=options.theme_mode,
                use_profile=options.use_scanner_calibration,
                original_size=read_image_size(options.image_path),
            ))
            return
        try:
            backend = ExternalOpenCVBackend(PROJECT_ROOT)
            backend.validate_runtime()
            workflow = run_with_progress(
                parent,
                lambda: analyze_start_options(options, backend),
                backend.cancel,
            )
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                parent, tr("command.analysis_failed"), localize_error(exc)
            )
            return
        correction = CorrectionDialog(
            Path(
                workflow.analysis.geometry.metadata.get(
                    "double_scan_overlay_path",
                    workflow.analysis.geometry.metadata.get(
                        "display_image_path", options.image_path
                    ),
                )
            ),
            workflow.analysis,
            parent,
            theme_mode=options.theme_mode,
            reanalyze=lambda edits, mm_per_pixel, selection_point_px: analyze_with_calibration(
                options,
                backend,
                Calibration(mm_per_pixel, "correction-window"),
                edits,
                selection_point_px,
            ).analysis,
            cancel_reanalysis=backend.cancel,
            local_segment_analyze=lambda points_mm, quality, mm_per_pixel, guide_points_mm=None: backend.analyze_local_segment(
                options.image_path,
                points_mm,
                mm_per_pixel,
                quality,
                guide_points_mm=guide_points_mm,
            ),
            xy_allowance_mm=options.xy_allowance_mm,
            guided_mode=(options.correction_mode == "guided"),
            show_tutorial=None,
        )
        if not _dialog_exec(correction):
            return
        geometry = correction.output_geometry

        document = active_or_new_document()
        body = selected_or_single_body(document)
        if body is None:
            answer = QtWidgets.QMessageBox.question(
                parent,
                tr("command.body_title"),
                tr("command.body_question"),
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.Yes,
            )
            if answer != QtWidgets.QMessageBox.Yes:
                return
            body = create_body(document)

        suffix = (
            f"_NEGATIV_XY{options.xy_allowance_mm:.2f}"
            if options.mode == "negative"
            else ""
        )
        try:
            sketch = create_scan_sketch(
                document, body, geometry, f"ScanSketch{suffix}"
            )
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                parent, tr("command.sketch_failed"), localize_error(exc)
            )
            return

        pad_result = None
        if options.create_pad:
            pad_result = create_pad(
                document, body, sketch, options.pad_height_mm, f"ScanPad{suffix}"
            )
        document.recompute()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(pad_result.pad if pad_result and pad_result.succeeded else sketch)
        # Show the exact XY silhouette first.  An oblique camera makes the
        # vertical side walls of concave recesses look like dark triangular
        # contour errors even when the pad is geometrically correct.
        try:
            Gui.activeDocument().activeView().viewTop()
            Gui.activeDocument().activeView().fitAll()
        except Exception:
            pass
        if pad_result is not None and not pad_result.succeeded:
            QtWidgets.QMessageBox.warning(
                parent, tr("command.pad_failed"), localize_error(pad_result.message)
            )
        else:
            message = (
                tr("command.sketch_count", count=sketch.GeometryCount)
                + (
                    tr("command.pad_height", height=options.pad_height_mm)
                    if pad_result and pad_result.succeeded
                    else ""
                )
            )
            uncertainty = geometry.metadata.get(
                "measurement_uncertainty", {}
            ).get("expanded_uncertainty_95_mm")
            if uncertainty is not None:
                message += tr(
                    "command.uncertainty",
                    uncertainty=float(uncertainty),
                )
            QtWidgets.QMessageBox.information(
                parent, tr("command.success"), message
            )


class ExportDiagnosticsCommand:
    def GetResources(self):
        return {"MenuText": tr("diagnostics.menu"), "ToolTip": tr("diagnostics.tip")}

    def IsActive(self):
        return True

    def Activated(self):
        import FreeCADGui as Gui
        try:
            from PySide import QtWidgets
        except ImportError:
            from PySide6 import QtWidgets
        from .diagnostics import export_diagnostic_report, log_exception
        parent = Gui.getMainWindow()
        destination, _selected = QtWidgets.QFileDialog.getSaveFileName(
            parent, tr("diagnostics.title"), "Scan2Sketch-Diagnose.zip", "ZIP (*.zip)"
        )
        if not destination:
            return
        try:
            target = export_diagnostic_report(destination)
        except Exception as exc:
            log_exception("diagnostic-export", exc)
            QtWidgets.QMessageBox.critical(parent, tr("diagnostics.title"), str(exc))
            return
        QtWidgets.QMessageBox.information(
            parent, tr("diagnostics.title"), tr("diagnostics.saved", path=str(target))
        )


def register_commands():
    import FreeCADGui as Gui

    Gui.addCommand("Scan2Sketch_Start", StartScan2SketchCommand())
    Gui.addCommand("Scan2Sketch_Diagnostics", ExportDiagnosticsCommand())
