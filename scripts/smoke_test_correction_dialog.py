"""Offscreen interaction smoke test for the composed correction dialog."""

from pathlib import Path
from types import SimpleNamespace
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtGui, QtWidgets
except ImportError:
    from PySide6 import QtGui, QtWidgets

from scan2sketch.core.models import (
    CircleMM,
    ContourLoop,
    PointMM,
    ScanGeometry,
    rescale_scan_geometry,
)
from scan2sketch.ui.correction_dialog import CorrectionDialog
from scan2sketch.i18n import set_language_override


output = ROOT / "build" / "ui-smoke"
output.mkdir(parents=True, exist_ok=True)
image_path = output / "dialog_background.png"
image = QtGui.QImage(640, 480, QtGui.QImage.Format_RGB32)
image.fill(QtGui.QColor(238, 238, 235))
assert image.save(str(image_path))

proposal = {
    "id": "outer-circle-0",
    "kind": "outer_circle",
    "status": "pending",
    "target_loop_index": 0,
    "circle": {
        "center": {"x_mm": 30.0, "y_mm": 24.0},
        "radius_mm": 20.0,
        "is_hole": False,
        "rms_residual_mm": 0.08,
        "max_residual_mm": 0.22,
    },
}
geometry = ScanGeometry(
    0.1,
    outer_loops=[
        ContourLoop(
            [
                PointMM(10, 4),
                PointMM(50, 4),
                PointMM(50.05, 12),
                PointMM(49.96, 20),
                PointMM(50.04, 28),
                PointMM(49.98, 36),
                PointMM(50, 44),
                PointMM(10, 44),
            ]
        )
    ],
    circles=[CircleMM(PointMM(30, 24), 6, is_hole=True)],
    metadata={"primitive_proposals": [proposal]},
)
result = SimpleNamespace(geometry=geometry, diagnostics={})
mask_calls = []


def reanalyze(edits, mm_per_pixel, selection_point_px):
    mask_calls.append((list(edits), mm_per_pixel, selection_point_px))
    updated = rescale_scan_geometry(geometry, mm_per_pixel)
    updated.metadata["selection_point_px"] = selection_point_px
    return SimpleNamespace(geometry=updated, diagnostics={})


application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
dialog = CorrectionDialog(
    image_path, result, reanalyze=reanalyze, xy_allowance_mm=0.20
)
accepted = []
dialog.geometryAccepted.connect(accepted.append)
dialog.show()
application.processEvents()

canvas_colors = {}
for mode in ("dark", "light"):
    dialog.theme.setCurrentIndex(dialog.theme.findData(mode))
    application.processEvents()
    canvas_colors[mode] = dialog.canvas.backgroundBrush().color().name()
    assert dialog.grab().save(str(output / f"correction-{mode}.png"))
assert canvas_colors["dark"] != canvas_colors["light"]

original_get_double = QtWidgets.QInputDialog.getDouble
QtWidgets.QInputDialog.getDouble = staticmethod(
    lambda *_args, **_kwargs: (20.0, True)
)
try:
    dialog.calibrate_button.setChecked(True)
    dialog._calibration_point_picked(0, 0)
    dialog._calibration_point_picked(100, 0)
finally:
    QtWidgets.QInputDialog.getDouble = original_get_double
assert abs(dialog.geometry.mm_per_pixel - 0.2) < 1e-12
assert dialog.session.can_undo

dialog.remove_button.setChecked(True)
assert dialog.canvas._brush_item is not None
assert dialog.canvas._brush_operation == "remove"
assert abs(dialog.canvas._brush_item.rect().width() - 10.0) < 1e-9
dialog._mask_point_picked(120, 100)
assert len(mask_calls[-1][0]) == 1
assert mask_calls[-1][0][0]["operation"] == "remove"
assert dialog.mask_undo_button.isEnabled()
assert dialog._undo_mask_edit(), dialog.status.text()
assert mask_calls[-1][0] == []
dialog.remove_button.setChecked(False)

dialog.add_button.setChecked(True)
dialog._mask_point_picked(121, 101)
assert mask_calls[-1][0][-1]["operation"] == "add"
assert dialog._undo_mask_edit(), dialog.status.text()
assert mask_calls[-1][0] == []
dialog.add_button.setChecked(False)

dialog.select_outer_button.setChecked(True)
dialog._outer_selection_point_picked(320, 220)
assert mask_calls[-1][2] == [320.0, 220.0]
assert dialog.geometry.metadata["selection_point_px"] == [320.0, 220.0]
assert not dialog.select_outer_button.isChecked()

assert dialog.error_list.count() == 1
assert dialog.create_button.isEnabled()
dialog.validate_button.click()
assert dialog.create_button.isEnabled()
before_smoothing = dialog.geometry.to_json()
dialog.smooth_limit.setValue(0.15)
dialog.smooth_button.click()
assert dialog.geometry.to_json() != before_smoothing
assert dialog.geometry.metadata["smoothing_history"][-1]["maximum_displacement_mm"] <= 0.150001
assert "Kontur geglättet" in dialog.status.text()
assert dialog.session.undo()
dialog.primitive_review.set_session(dialog.session)
dialog._refresh()
assert dialog.geometry.to_json() == before_smoothing
source_width = max(p.x_mm for p in dialog.geometry.outer_loops[0].points) - min(
    p.x_mm for p in dialog.geometry.outer_loops[0].points
)
target_width = max(p.x_mm for p in dialog.output_geometry.outer_loops[0].points) - min(
    p.x_mm for p in dialog.output_geometry.outer_loops[0].points
)
assert abs(target_width - source_width - 0.40) < 1e-4, (source_width, target_width)
dialog.line_button.setChecked(True)
dialog._line_point_picked(500, 439)
dialog._line_point_picked(500, 39)
line_proposals = [
    item
    for item in dialog.geometry.metadata["primitive_proposals"]
    if item["kind"] == "outer_line"
]
assert len(line_proposals) == 1
assert dialog.primitive_review.accept_selected()
assert len(dialog.geometry.outer_loops[0].points) == 4
assert dialog.primitive_review.undo()
assert len(dialog.geometry.outer_loops[0].points) == 8
assert dialog.primitive_review.undo()
dialog.primitive_review.set_session(dialog.session)
assert dialog.primitive_review.select_reference("proposal:outer-circle-0")
assert dialog.primitive_review.accept_selected()
application.processEvents()
assert len(dialog.geometry.outer_loops) == 0
assert len(dialog.geometry.circles) == 2
assert dialog.error_list.count() == 0
assert dialog.primitive_review.undo()
assert len(dialog.geometry.outer_loops) == 1
assert dialog.primitive_review.redo()
assert len(dialog.geometry.outer_loops) == 0
assert dialog.accept_geometry()
assert len(accepted) == 1
assert len(accepted[0].circles) == 2
cancel_dialog = CorrectionDialog(image_path, result)
cancel_dialog.show()
application.processEvents()
cancel_dialog.cancel_button.click()
assert cancel_dialog.result() == QtWidgets.QDialog.Rejected
set_language_override("en_US")
english_dialog = CorrectionDialog(image_path, result)
english_dialog.show()
application.processEvents()
assert english_dialog.windowTitle() == "Scan2Sketch – review contour"
assert english_dialog.smooth_button.text() == "Smooth outer contour"
assert english_dialog.create_button.text() == "Create sketch"
assert english_dialog.grab().save(str(output / "correction-en.png"))
english_dialog.close()
set_language_override(None)
print(
    "Korrekturdialog erfolgreich: Vorschlag bestätigt, Undo/Redo geprüft, "
    "gültige Zwei-Kreis-Geometrie übergeben"
)
