"""Run real 1200-dpi scans through the production workflow inside FreeCAD."""

from pathlib import Path
from types import SimpleNamespace
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

try:
    from PySide import QtWidgets
except ImportError:
    from PySide6 import QtWidgets

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch
from scan2sketch.ui.correction_dialog import CorrectionDialog
from scan2sketch.workflow import analyze_start_options


def options(image_path):
    return SimpleNamespace(
        image_path=image_path,
        secondary_image_path=None,
        dpi=1200.0,
        dpi_source="image-metadata",
        dpi_warning_code=None,
        mode="original",
        inner_contours="include",
        xy_allowance_mm=0.0,
        create_pad=True,
        pad_height_mm=4.0,
        theme_mode="dark",
        use_scanner_calibration=False,
    )


downloads = Path.home() / "Downloads"
cases = {
    "nut": downloads / "mutter1200dpi.png",
    "wrench": next(downloads.glob("maul*1200dpi.png")),
}
application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
report = {}
for name, image_path in cases.items():
    backend = ExternalOpenCVBackend(ROOT)
    started = time.perf_counter()
    workflow = analyze_start_options(options(image_path), backend)
    analysis_seconds = time.perf_counter() - started

    preview_path = Path(
        workflow.analysis.geometry.metadata["display_image_path"]
    )
    ui_started = time.perf_counter()
    dialog = CorrectionDialog(
        preview_path,
        workflow.analysis,
        theme_mode="dark",
        xy_allowance_mm=0.0,
    )
    dialog.show()
    application.processEvents()
    dialog.validate_geometry()
    application.processEvents()
    validation_seconds = time.perf_counter() - ui_started
    create_enabled = dialog.create_button.isEnabled()
    if not create_enabled and dialog.session.validate().valid:
        # The production UI intentionally requires ambiguous optional
        # primitive candidates to be accepted or rejected. Exercise the
        # explicit "use basic contour" path in this unattended smoke test.
        dialog.session.keep_all_original_proposals()
        dialog._refresh()
        create_enabled = dialog.create_button.isEnabled()
    overlay_count = len(dialog.canvas._overlay_items)
    dialog.close()

    document = App.newDocument(f"ROI_E2E_{name}")
    cad_started = time.perf_counter()
    try:
        body = create_body(document)
        sketch = create_scan_sketch(
            document,
            body,
            workflow.analysis.geometry,
            f"ROI_E2E_{name}_Sketch",
        )
        document.recompute()
        pad = create_pad(
            document,
            body,
            sketch,
            4.0,
            f"ROI_E2E_{name}_Pad",
        )
        document.recompute()
        cad_seconds = time.perf_counter() - cad_started
        if not create_enabled:
            validation = dialog.session.validate()
            raise AssertionError({
                "case": name,
                "status": dialog.status.text(),
                "issues": [
                    {"code": issue.code, "message": issue.message}
                    for issue in validation.issues
                ],
            })
        assert sketch.Shape.isValid()
        assert pad.succeeded and pad.pad.Shape.isValid()
        assert len(pad.pad.Shape.Solids) == 1
        report[name] = {
            "analysis_seconds": analysis_seconds,
            "correction_ui_seconds": validation_seconds,
            "cad_seconds": cad_seconds,
            "total_seconds": (
                analysis_seconds + validation_seconds + cad_seconds
            ),
            "roi": workflow.analysis.geometry.metadata.get("analysis_roi"),
            "overlay_count": overlay_count,
            "geometry_count": sketch.GeometryCount,
            "create_enabled": create_enabled,
            "sketch_valid": True,
            "pad_valid": True,
            "solid_count": 1,
        }
    finally:
        App.closeDocument(document.Name)

output = ROOT / "build" / "roi-production" / "freecad-e2e-report.json"
output.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps({"success": True, "cases": report}))
