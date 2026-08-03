"""Offscreen interaction smoke test for the composed correction dialog."""

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtGui, QtTest, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from scan2sketch.core.models import (
    CircleMM,
    ContourLoop,
    PointMM,
    ScanGeometry,
    rescale_scan_geometry,
)
from scan2sketch.ui.correction_dialog import CorrectionDialog
from scan2sketch.ui.tutorial_dialog import TutorialDialog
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
    "ambiguity_group": "outer-circle-review",
    "circle": {
        "center": {"x_mm": 30.0, "y_mm": 24.0},
        "radius_mm": 20.0,
        "is_hole": False,
        "rms_residual_mm": 0.08,
        "max_residual_mm": 0.22,
    },
}
proposal_alternative = {
    **proposal,
    "id": "outer-circle-1",
    "circle": {
        **proposal["circle"],
        "center": dict(proposal["circle"]["center"]),
        "radius_mm": 19.4,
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
    metadata={"primitive_proposals": [proposal, proposal_alternative]},
)
result = SimpleNamespace(geometry=geometry, diagnostics={})
mask_calls = []
local_segment_calls = []


def reanalyze(edits, mm_per_pixel, selection_point_px):
    mask_calls.append((list(edits), mm_per_pixel, selection_point_px))
    updated = rescale_scan_geometry(geometry, mm_per_pixel)
    updated.metadata["selection_point_px"] = selection_point_px
    return SimpleNamespace(geometry=updated, diagnostics={})


def local_segment_analyze(points_mm, quality, mm_per_pixel, guide_points_mm=None):
    local_segment_calls.append((points_mm, quality, mm_per_pixel, guide_points_mm))
    return {
        "quality": quality,
        "candidates": [{
            "id_suffix": "image-edge-test",
            "kind": "image_edge",
            "points_mm": points_mm,
            "maximum_displacement_mm": 0.04,
            "rms_residual_mm": 0.01,
            "uncertainty_mm": 0.02,
            "element_count": len(points_mm) - 1,
            "provenance": "smoke-original-scan-edge",
            "guided_by_user": bool(guide_points_mm),
        }],
    }


application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
dialog = CorrectionDialog(
    image_path,
    result,
    reanalyze=reanalyze,
    local_segment_analyze=local_segment_analyze,
    xy_allowance_mm=0.20,
)
dialog.resize(1000, 600)
accepted = []
dialog.geometryAccepted.connect(accepted.append)
dialog.show()
application.processEvents()
assert dialog.create_button.geometry().bottom() <= dialog.height()
assert dialog.create_button.isVisible()
assert dialog.quick_tools_group.isVisible()
assert dialog.quick_trace_button.isVisible()
assert dialog.quick_trace_button.toolTip()
assert dialog.select_outer_button.toolTip()
assert dialog.create_button.toolTip()
assert dialog.segment_review.guide_button.toolTip()
initial_scale = dialog.canvas.transform().m11()
dialog.canvas.scale(1.35, 1.35)
zoomed_scale = dialog.canvas.transform().m11()
dialog._refresh()
assert abs(dialog.canvas.transform().m11() - zoomed_scale) < 1e-9
assert zoomed_scale > initial_scale

canvas_colors = {}
for mode in ("dark", "light"):
    dialog.theme.setCurrentIndex(dialog.theme.findData(mode))
    application.processEvents()
    canvas_colors[mode] = dialog.canvas.backgroundBrush().color().name()
    assert dialog.grab().save(str(output / f"correction-{mode}.png"))
assert canvas_colors["dark"] != canvas_colors["light"]
dialog.workflow_tabs.setCurrentIndex(2)
dialog.tools_toolbox.setCurrentIndex(0)
application.processEvents()
assert dialog.grab().save(str(output / "correction-tools-organized.png"))
dialog.workflow_tabs.setCurrentIndex(0)

# Selection tools are mutually exclusive. Activating a later tool must not
# leave an earlier lasso/rectangle/point tool active in the background.
dialog.rectangle_segment_button.setChecked(True)
assert dialog.rectangle_segment_button.isChecked()
dialog.region_segment_button.setChecked(True)
assert dialog.region_segment_button.isChecked()
assert not dialog.rectangle_segment_button.isChecked()
dialog.lasso_segment_button.setChecked(True)
assert dialog.lasso_segment_button.isChecked()
assert not dialog.region_segment_button.isChecked()
dialog.remove_button.setChecked(True)
assert dialog.remove_button.isChecked()
assert not dialog.lasso_segment_button.isChecked()
dialog.line_button.setChecked(True)
assert dialog.line_button.isChecked()
assert not dialog.remove_button.isChecked()
dialog.select_outer_button.setChecked(True)
assert dialog.select_outer_button.isChecked()
assert not dialog.line_button.isChecked()
dialog.select_outer_button.setChecked(False)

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

# The tape measure is a read-only overlay: two scan points produce a labelled
# physical distance without changing geometry, calibration or undo history.
history_before_measurement = dialog.session.history_position
scale_before_measurement = dialog.geometry.mm_per_pixel
dialog.measure_button.setChecked(True)
dialog._measurement_point_picked(100, 100)
dialog._measurement_point_picked(130, 140)
assert "10.000 mm" in dialog.status.text()
assert "6.000 mm" in dialog.status.text()
assert "8.000 mm" in dialog.status.text()
assert len(dialog.canvas._measurement_items) == 4
assert dialog.session.history_position == history_before_measurement
assert dialog.geometry.mm_per_pixel == scale_before_measurement
dialog.clear_measure_button.click()
assert not dialog.canvas._measurement_items
dialog.measure_button.setChecked(False)

# A known real dimension uses the same two-point gesture and becomes an
# undoable correction-session action. Check-only must preserve geometry.
history_before_reference = dialog.session.history_position
outer_before_reference = deepcopy(dialog.geometry.outer_loops)
dialog.reference_measure_button.setChecked(True)
dialog._reference_measurement_points = [(100.0, 100.0), (130.0, 140.0)]
reference = dialog._apply_reference_measurement("check", 10.1, 0.02)
assert reference is not None and reference["valid"]
assert dialog.session.history_position == history_before_reference + 1
assert dialog.geometry.outer_loops == outer_before_reference
assert dialog.session.undo()
dialog._refresh()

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

assert dialog.error_list.count() == 3
proposal_items = [
    item for item in dialog.canvas._overlay_items
    if (getattr(item, "_section_id", None) or "").startswith("proposal:")
    and getattr(item, "_is_candidate_overlay", False)
]
assert len(proposal_items) == 3
assert sum(item.isVisible() for item in proposal_items) == 1
assert dialog._candidate_reference == "proposal:hole-circle-edit-0"
dialog.show_all_candidates.setChecked(True)
application.processEvents()
assert all(item.isVisible() for item in proposal_items)
assert len({item.pen().color().name() for item in proposal_items}) >= 3
assert dialog.grab().save(str(output / "correction-candidates-all.png"))
dialog.show_all_candidates.setChecked(False)
dialog._activate_reference("proposal:outer-circle-1")
application.processEvents()
assert dialog._candidate_reference == "proposal:outer-circle-1"
assert dialog.primitive_review.circle_editor.isVisible()
assert len(dialog.canvas._circle_editor_items) == 2
assert sum(item.isVisible() for item in proposal_items) == 1
assert next(
    item for item in proposal_items
    if getattr(item, "_section_id", "") == "proposal:outer-circle-1"
).isVisible()
# Exercise the real mouse path rather than calling the editor methods.  This
# catches scene refreshes that invalidate a graphics item halfway through a
# drag, a common source of freezes in FreeCAD's Qt wrapper.
editable_circle = next(
    item for item in dialog.canvas._overlay_items
    if getattr(item, "_section_id", "") == "proposal:outer-circle-1"
    and getattr(item, "_is_candidate_overlay", False)
)
dialog.canvas.centerOn(editable_circle)
application.processEvents()
circle_before_drag = next(
    item for item in dialog.geometry.metadata["primitive_proposals"]
    if item["id"] == "outer-circle-1"
)["circle"]
center_before_drag = dict(circle_before_drag["center"])
center_view = next(
    view_point
    for percentage in (0.1, 0.25, 0.4, 0.55, 0.7, 0.85)
    for view_point in [dialog.canvas.mapFromScene(editable_circle.mapToScene(
        editable_circle.path().pointAtPercent(percentage)
    ))]
    if dialog.canvas.viewport().rect().contains(view_point)
    and dialog.canvas.itemAt(view_point) is editable_circle
)
QtTest.QTest.mousePress(
    dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
    center_view,
)
QtTest.QTest.mouseMove(
    dialog.canvas.viewport(), center_view + QtCore.QPoint(24, 10), 25
)
QtTest.QTest.mouseRelease(
    dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
    center_view + QtCore.QPoint(24, 10),
)
application.processEvents()
circle_after_drag = next(
    item for item in dialog.geometry.metadata["primitive_proposals"]
    if item["id"] == "outer-circle-1"
)["circle"]
assert circle_after_drag["center"] != center_before_drag

radius_handle = dialog.canvas._circle_editor_items[0]
diameter_before_drag = 2.0 * float(circle_after_drag["radius_mm"])
handle_view = dialog.canvas.mapFromScene(radius_handle.scenePos())
QtTest.QTest.mousePress(
    dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
    handle_view,
)
QtTest.QTest.mouseMove(
    dialog.canvas.viewport(), handle_view + QtCore.QPoint(28, 0), 25
)
QtTest.QTest.mouseRelease(
    dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
    handle_view + QtCore.QPoint(28, 0),
)
application.processEvents()
diameter_after_drag = 2.0 * float(next(
    item for item in dialog.geometry.metadata["primitive_proposals"]
    if item["id"] == "outer-circle-1"
)["circle"]["radius_mm"])
assert abs(diameter_after_drag - diameter_before_drag) > 0.01
assert dialog.grab().save(str(output / "correction-candidate-selected.png"))
dialog.hybrid_start_button.click()
application.processEvents()
active_plan = dialog.geometry.metadata.get("active_segment_hybrid")
assert active_plan and len(active_plan["sections"]) >= 2
outer_circle_contour = next(
    item for item in dialog.canvas._overlay_items
    if (item._section_id or "").startswith("proposal:outer-circle-")
    and not getattr(item, "_is_candidate_overlay", False)
)
selected_outer_reference = outer_circle_contour._section_id
selected_outer_id = selected_outer_reference.split(":", 1)[1]
outer_circle_item = next(
    item for item in dialog.canvas._overlay_items
    if item._section_id == selected_outer_reference
    and getattr(item, "_is_candidate_overlay", False)
)
visible_segments = [
    item for item in dialog.canvas._overlay_items
    if (item._section_id or "").startswith("segment:") and item.isVisible()
]
assert visible_segments
# Unselected radial hypotheses must not cover the object.  The detected outer
# contour remains clickable and reveals exactly its associated proposal.
assert not outer_circle_item.isVisible()
assert outer_circle_contour.isVisible()
dialog.canvas.sectionActivated.emit(selected_outer_reference)
application.processEvents()
assert dialog._candidate_reference == selected_outer_reference
assert outer_circle_item.isVisible()
assert outer_circle_item.zValue() > max(item.zValue() for item in visible_segments)
circle_panel = (
    dialog.guided_primitive_review
    if dialog._guided_mode else dialog.primitive_review
)
assert circle_panel.circle_editor.isVisible()
assert len(dialog.canvas._circle_editor_items) == 2
radius_handle = dialog.canvas._circle_editor_items[0]
assert radius_handle.flags() & QtWidgets.QGraphicsItem.ItemIgnoresTransformations
selected_circle = next(
    item for item in dialog.geometry.metadata["primitive_proposals"]
    if item["id"] == selected_outer_id
)
original_diameter = 2.0 * float(selected_circle["circle"]["radius_mm"])
circle_panel.diameter_spin.setValue(original_diameter + 1.0)
assert circle_panel._apply_circle_editor()
resized_circle = next(
    item for item in dialog.geometry.metadata["primitive_proposals"]
    if item["id"] == selected_outer_id
)
assert abs(
    2.0 * float(resized_circle["circle"]["radius_mm"])
    - (original_diameter + 1.0)
) < 1e-9
# Browsing many visual variants must stay responsive and must not create one
# full undo snapshot per click.
history_before_browsing = len(dialog.session._history)
browse_references = [
    f"segment:{section['id']}:{candidate['id']}"
    for section in active_plan["sections"]
    for candidate in section["candidates"][:2]
]
for _round in range(4):
    for reference in browse_references:
        dialog.canvas.sectionActivated.emit(reference)
        application.processEvents()
assert len(dialog.session._history) == history_before_browsing
assert dialog.canvas._boundary_items == []
dialog.quick_trace_button.click()
application.processEvents()
assert dialog._guide_line_section_id in {
    section["id"] for section in active_plan["sections"]
}
assert dialog.canvas._guide_stroke_enabled
active_section = next(
    section for section in active_plan["sections"]
    if section["id"] == dialog._guide_line_section_id
)
active_candidate = next(
    item for item in active_section["candidates"]
    if item["id"] == active_section["selected_candidate_id"]
)
stroke_points = active_candidate["points_mm"]
scale = dialog.geometry.mm_per_pixel
height = dialog.canvas.image_height_px
start_px = QtCore.QPointF(
    stroke_points[0][0] / scale,
    height - 1 - stroke_points[0][1] / scale,
)
end_px = QtCore.QPointF(
    stroke_points[-1][0] / scale,
    height - 1 - stroke_points[-1][1] / scale,
)
start_view = dialog.canvas.mapFromScene(start_px)
end_view = dialog.canvas.mapFromScene(end_px)
QtTest.QTest.mousePress(
    dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
    start_view,
)
QtTest.QTest.mouseMove(dialog.canvas.viewport(), end_view, 20)
QtTest.QTest.mouseRelease(
    dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
    end_view,
)
application.processEvents()
assert not dialog.canvas._guide_stroke_enabled
assert dialog._guide_line_section_id is None
assert "active_segment_hybrid" in dialog.geometry.metadata
assert dialog.create_button.isEnabled()
assert dialog.segment_review.isVisible()
reviewed_section_id = active_plan["sections"][0]["id"]
dialog.segment_review.select_reference(
    f"segment:{reviewed_section_id}:"
    f"{active_plan['sections'][0]['selected_candidate_id']}"
)
# Navigation, hold-to-preview and every quality mode are real button paths.
first_reviewed = dialog.segment_review.current_section_id
dialog.segment_review.next_button.click()
application.processEvents()
assert dialog.segment_review.current_section_id != first_reviewed
dialog.segment_review.previous_button.click()
application.processEvents()
assert dialog.segment_review.current_section_id == first_reviewed
dialog.segment_review.before_button.pressed.emit()
application.processEvents()
dialog.segment_review.before_button.released.emit()
application.processEvents()
dialog.segment_review.recommended_button.click()
application.processEvents()
for quality in ("fast", "precise", "maximum"):
    dialog.segment_review.quality.setCurrentIndex(
        dialog.segment_review.quality.findData(quality)
    )
    dialog.segment_review.recompute_button.click()
    application.processEvents()
    recomputed = next(
        section
        for section in dialog.geometry.metadata["active_segment_hybrid"]["sections"]
        if section["id"] == reviewed_section_id
    )
    assert recomputed["local_recalculation"]["quality"] == quality
    assert local_segment_calls[-1][1] == quality
recomputed = next(
    section
    for section in dialog.geometry.metadata["active_segment_hybrid"]["sections"]
    if section["id"] == reviewed_section_id
)
assert recomputed["local_recalculation"]["quality"] == "maximum"
assert recomputed["local_recalculation"]["original_scan"]
assert any(
    candidate["kind"] == "image_edge"
    for candidate in recomputed["candidates"]
)
assert local_segment_calls[-1][1] == "maximum"
assert dialog.segment_review.variants.count() == len(recomputed["candidates"])
assert not dialog.segment_review.variants.item(0).icon().isNull()

# Split and merge must remain inverse, valid actions from the visible buttons.
section_count_before = len(
    dialog.geometry.metadata["active_segment_hybrid"]["sections"]
)
assert dialog.segment_review.split_button.isEnabled()
dialog.segment_review.split_button.click()
application.processEvents()
assert len(dialog.geometry.metadata["active_segment_hybrid"]["sections"]) == (
    section_count_before + 1
)
assert dialog.segment_review.merge_button.isEnabled()
dialog.segment_review.merge_button.click()
application.processEvents()
assert len(dialog.geometry.metadata["active_segment_hybrid"]["sections"]) == (
    section_count_before
)
active_plan = dialog.geometry.metadata["active_segment_hybrid"]
line_reference = next(
    f"segment:{section['id']}:{candidate['id']}"
    for section in active_plan["sections"]
    for candidate in section["candidates"]
    if candidate["kind"] != "source"
)
dialog._activate_reference(line_reference)
application.processEvents()
_prefix, selected_section, selected_candidate = line_reference.split(":", 2)
active_plan = dialog.geometry.metadata["active_segment_hybrid"]
section = next(item for item in active_plan["sections"] if item["id"] == selected_section)
assert section["selected_candidate_id"] == selected_candidate
assert dialog.grab().save(str(output / "correction-segment-hybrid.png"))
dialog.hybrid_cancel_button.click()
application.processEvents()
assert "active_segment_hybrid" not in dialog.geometry.metadata
assert dialog.create_button.isEnabled()
assert dialog.create_button.isEnabled()
dialog.validate_button.click()
assert dialog.create_button.isEnabled()
before_smoothing = dialog.geometry.to_json()
dialog.smooth_limit.setValue(0.15)
dialog.smooth_button.click()
assert dialog.geometry.to_json() != before_smoothing
assert dialog.geometry.metadata["smoothing_history"][-1]["maximum_displacement_mm"] <= 0.150001
assert "Kontur neu abgetastet und geglättet" in dialog.status.text()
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
dialog.primitive_review.accept_button.click()
application.processEvents()
assert "erfolgreich übernommen" in dialog.status.text()
assert len(dialog.geometry.outer_loops) == 0
assert len(dialog.geometry.circles) == 2
assert dialog.error_list.count() == 1  # Optional directly editable hole remains.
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
inner_review_geometry = ScanGeometry(
    0.1,
    outer_loops=[ContourLoop([
        PointMM(5, 5), PointMM(55, 5), PointMM(55, 43), PointMM(5, 43),
    ])],
    inner_loops=[ContourLoop([
        PointMM(28, 20), PointMM(28, 28), PointMM(36, 28), PointMM(36, 20),
    ], is_hole=True)],
    metadata={"primitive_proposals": [{
        "id": "inner-contour-0", "kind": "inner_contour", "status": "pending",
        "target_inner_loop_index": 0,
        "circle": {
            "center": {"x_mm": 32.0, "y_mm": 24.0}, "radius_mm": 4.0,
            "is_hole": True, "rms_residual_mm": 0.2, "max_residual_mm": 0.4,
        },
        "contour_points_mm": [[28, 20], [28, 28], [36, 28], [36, 20]],
    }]},
)
inner_dialog = CorrectionDialog(
    image_path, SimpleNamespace(geometry=inner_review_geometry, diagnostics={})
)
inner_dialog.show()
application.processEvents()
assert inner_dialog.primitive_review.select_reference("proposal:inner-contour-0")
application.processEvents()
assert inner_dialog.primitive_review.ignore_button.isVisible()
assert inner_dialog.primitive_review.circle_editor.isVisible()
assert len(inner_dialog.canvas._circle_editor_items) == 2
selected_hole_item = next(
    item for item in inner_dialog.canvas._overlay_items
    if getattr(item, "_section_id", None) == "proposal:inner-contour-0"
)
assert selected_hole_item.brush().color().alpha() > 0
inner_dialog._start_segment_hybrid()
application.processEvents()
inner_section = next(
    section for section in inner_dialog.geometry.metadata[
        "active_segment_hybrid"
    ]["sections"]
    if section.get("loop_role") == "inner"
)
inner_reference = (
    f"segment:{inner_section['id']}:"
    f"{inner_section['selected_candidate_id']}"
)
inner_dialog._activate_reference(inner_reference)
application.processEvents()
assert inner_dialog.segment_review.remove_inner_button.isVisible()
original_question = QtWidgets.QMessageBox.question
QtWidgets.QMessageBox.question = staticmethod(
    lambda *_args, **_kwargs: QtWidgets.QMessageBox.Yes
)
try:
    inner_dialog.segment_review.remove_inner_button.click()
    application.processEvents()
finally:
    QtWidgets.QMessageBox.question = original_question
assert len(inner_dialog.geometry.inner_loops) == 0
assert inner_dialog.session.undo()
inner_dialog._refresh()
assert len(inner_dialog.geometry.inner_loops) == 1
selected_hole_item = next(
    item for item in inner_dialog.canvas._overlay_items
    if getattr(item, "_section_id", None) == "proposal:inner-contour-0"
)
assert selected_hole_item.isVisible(), "Lochvorschlag verschwand im Segmentmodus"
inner_dialog._cancel_segment_hybrid()
inner_dialog.primitive_review.select_reference("proposal:inner-contour-0")
assert inner_dialog.grab().save(str(output / "correction-hole-editor.png"))
inner_dialog.primitive_review.diameter_spin.setValue(9.0)
assert inner_dialog.primitive_review._apply_circle_editor()
adjusted_inner = inner_dialog.geometry.metadata["primitive_proposals"][0]
assert abs(adjusted_inner["circle"]["radius_mm"] - 4.5) < 1e-9
inner_dialog._circle_proposal_moved("proposal:inner-contour-0", 330, 235)
adjusted_inner = inner_dialog.geometry.metadata["primitive_proposals"][0]
assert adjusted_inner["manually_adjusted"]
inner_dialog._circle_proposal_resized("proposal:inner-contour-0", 50.0)
adjusted_inner = inner_dialog.geometry.metadata["primitive_proposals"][0]
assert abs(adjusted_inner["circle"]["radius_mm"] - 5.0) < 1e-9
assert inner_dialog.primitive_review.ignore_selected()
assert len(inner_dialog.geometry.inner_loops) == 0
inner_dialog.close()
guided_inner_dialog = CorrectionDialog(
    image_path,
    SimpleNamespace(geometry=inner_review_geometry, diagnostics={}),
    guided_mode=True,
)
guided_inner_dialog.show()
application.processEvents()
clickable_inner = next(
    item for item in guided_inner_dialog.canvas._overlay_items
    if item._section_id == "proposal:inner-contour-0"
    and not getattr(item, "_is_candidate_overlay", False)
)
assert clickable_inner.isVisible()
guided_inner_dialog.canvas.sectionActivated.emit(clickable_inner._section_id)
application.processEvents()
assert guided_inner_dialog.guided_primitive_review.isVisible()
assert not guided_inner_dialog.segment_review.isVisible()
assert guided_inner_dialog.guided_primitive_review.ignore_button.isVisible()
assert guided_inner_dialog.guided_primitive_review.ignore_selected()
application.processEvents()
assert len(guided_inner_dialog.geometry.inner_loops) == 0
assert guided_inner_dialog.guided_overview.isVisible()
assert guided_inner_dialog.guided_primitive_review.undo()
application.processEvents()
assert len(guided_inner_dialog.geometry.inner_loops) == 1
guided_inner_dialog.close()
# Regression: clicking and dragging a detected circular hole must not refresh
# the QGraphicsScene from inside the active mouse event (native Qt crash).
movable_hole_geometry = ScanGeometry(
    0.1,
    outer_loops=[ContourLoop([
        PointMM(5, 5), PointMM(55, 5), PointMM(55, 43), PointMM(5, 43),
    ])],
    circles=[CircleMM(PointMM(30, 24), 6, is_hole=True)],
    metadata={"primitive_proposals": [{
        "id": "hole-circle-movable", "kind": "hole_circle",
        "status": "pending", "target_circle_index": 0,
        "circle": {
            "center": {"x_mm": 30.0, "y_mm": 24.0},
            "radius_mm": 6.0, "is_hole": True,
            "rms_residual_mm": 0.02, "max_residual_mm": 0.06,
        },
    }]},
)
movable_hole_dialog = CorrectionDialog(
    image_path,
    SimpleNamespace(geometry=movable_hole_geometry, diagnostics={}),
    guided_mode=True,
)
movable_hole_dialog.show()
application.processEvents()
hole_item = next(
    item for item in movable_hole_dialog.canvas._overlay_items
    if item._section_id == "proposal:hole-circle-movable"
    and not getattr(item, "_is_candidate_overlay", False)
)
hole_center_scene = hole_item.mapToScene(hole_item.path().boundingRect().center())
hole_center_view = movable_hole_dialog.canvas.mapFromScene(hole_center_scene)
QtTest.QTest.mouseClick(
    movable_hole_dialog.canvas.viewport(), QtCore.Qt.LeftButton,
    QtCore.Qt.NoModifier, hole_center_view,
)
application.processEvents()
assert movable_hole_dialog._candidate_reference == "proposal:hole-circle-movable"
editable_hole = next(
    item for item in movable_hole_dialog.canvas._overlay_items
    if item._section_id == "proposal:hole-circle-movable"
    and getattr(item, "_is_candidate_overlay", False)
)
assert editable_hole._move_callback is not None
start_view = movable_hole_dialog.canvas.mapFromScene(
    editable_hole.mapToScene(editable_hole.path().boundingRect().center())
)
end_view = start_view + QtCore.QPoint(12, 8)
QtTest.QTest.mousePress(
    movable_hole_dialog.canvas.viewport(), QtCore.Qt.LeftButton,
    QtCore.Qt.NoModifier, start_view,
)
QtTest.QTest.mouseMove(movable_hole_dialog.canvas.viewport(), end_view, 20)
QtTest.QTest.mouseRelease(
    movable_hole_dialog.canvas.viewport(), QtCore.Qt.LeftButton,
    QtCore.Qt.NoModifier, end_view,
)
application.processEvents()
moved_proposal = movable_hole_dialog.geometry.metadata["primitive_proposals"][0]
assert moved_proposal["circle"]["center"] != {"x_mm": 30.0, "y_mm": 24.0}
movable_hole_dialog.close()
rounded_hole = ContourLoop([
    PointMM(18, 20), PointMM(22, 16), PointMM(34, 15),
    PointMM(43, 22), PointMM(34, 29), PointMM(22, 28),
], is_hole=True)
rounded_geometry = ScanGeometry(
    0.1,
    outer_loops=[ContourLoop([
        PointMM(5, 5), PointMM(55, 5), PointMM(55, 43), PointMM(5, 43),
    ])],
    inner_loops=[rounded_hole],
    metadata={"primitive_proposals": [{
        "id": "inner-contour-rounded", "kind": "inner_contour",
        "status": "pending", "target_inner_loop_index": 0,
        "circle_plausible": False, "shape_kind": "rounded_polygon",
        "circle": {
            "center": {"x_mm": 30.0, "y_mm": 22.0}, "radius_mm": 8.0,
            "is_hole": True, "rms_residual_mm": 2.1,
            "max_residual_mm": 4.2,
        },
        "contour_points_mm": [[p.x_mm, p.y_mm] for p in rounded_hole.points],
    }]},
)
rounded_dialog = CorrectionDialog(
    image_path, SimpleNamespace(geometry=rounded_geometry, diagnostics={})
)
rounded_dialog.show()
application.processEvents()
assert rounded_dialog.primitive_review.select_reference(
    "proposal:inner-contour-rounded"
)
application.processEvents()
assert rounded_dialog.workflow_tabs.currentIndex() == 1
assert not rounded_dialog.primitive_review.accept_button.isEnabled()
assert rounded_dialog.primitive_review.reject_button.isEnabled()
assert "abgerundete technische Kontur" in rounded_dialog.primitive_review.details.text()
assert rounded_dialog.grab().save(str(output / "correction-rounded-hole.png"))
rounded_dialog.primitive_review.diameter_spin.setValue(15.5)
assert rounded_dialog.primitive_review._apply_circle_editor()
application.processEvents()
assert rounded_dialog.primitive_review.accept_button.isEnabled()
assert rounded_dialog.primitive_review.accept_selected()
application.processEvents()
assert len(rounded_dialog.geometry.inner_loops) == 0
assert len(rounded_dialog.geometry.circles) == 1
rounded_dialog.close()
guided_dialog = CorrectionDialog(
    image_path, result, guided_mode=True,
    local_segment_analyze=local_segment_analyze,
)
guided_dialog.resize(1180, 760)
guided_accepted = []
guided_dialog.geometryAccepted.connect(guided_accepted.append)
guided_dialog.show()
application.processEvents()
assert "active_segment_hybrid" not in guided_dialog.geometry.metadata
assert guided_dialog.guided_overview.isVisible()
assert guided_dialog.quick_accept_button.isVisible()
assert not guided_dialog.workflow_tabs.isVisible()
assert not guided_dialog.segment_legend.isVisible()
assert guided_dialog.grab().save(str(output / "correction-guided-overview.png"))
guided_dialog.guided_correct_button.click()
application.processEvents()
guided_plan = guided_dialog.geometry.metadata["active_segment_hybrid"]
assert not guided_plan["require_review"]
assert not guided_dialog.workflow_tabs.isVisible()
assert not guided_dialog.guided_overview.isVisible()
assert not guided_dialog.assistant_group.isVisible()
assert guided_dialog.segment_legend.isVisible()
assert guided_dialog.hybrid_apply_button.isEnabled()
assert guided_dialog.guided_finish_button.isEnabled()
selected_visible = [
    item for item in guided_dialog.canvas._overlay_items
    if (getattr(item, "_section_id", "") or "").startswith("segment:")
    and item.isVisible()
]
assert len(selected_visible) == len(guided_plan["sections"])
assert len({item.pen().color().name() for item in selected_visible}) >= 2
first_section = next(
    section for section in guided_plan["sections"]
    if any(item["kind"] == "line" for item in section["candidates"])
)
source = next(item for item in first_section["candidates"] if item["kind"] == "source")
line_hint = next(item for item in first_section["candidates"] if item["kind"] == "line")
scale = guided_dialog.geometry.mm_per_pixel
height = guided_dialog.canvas.image_height_px
start, end = line_hint["points_mm"][0], line_hint["points_mm"][-1]
guided_dialog._start_guide_line(first_section["id"])
guided_dialog._guide_stroke_completed([
    (start[0] / scale, height - 1 - start[1] / scale),
    ((start[0] + end[0]) * 0.5 / scale, height - 1 - ((start[1] + end[1]) * 0.5 + 0.10) / scale),
    (end[0] / scale, height - 1 - end[1] / scale),
])
application.processEvents()
updated_first = next(
    section
    for section in guided_dialog.geometry.metadata["active_segment_hybrid"]["sections"]
    if section["id"] == first_section["id"]
)
assert any(item.get("user_guide") for item in updated_first["candidates"])
assert any(item.get("guided_by_user") for item in updated_first["candidates"]), (
    guided_dialog.status.text(), local_segment_calls, updated_first["candidates"]
)
assert local_segment_calls[-1][3]
manual_candidate = next(
    item for item in updated_first["candidates"] if item.get("exact_user_path")
)
assert updated_first["selected_candidate_id"] == manual_candidate["id"]
assert local_segment_calls[-1][0] == manual_candidate["guide_subpath_mm"]
assert guided_dialog.guided_undo_button.isVisible()
assert guided_dialog.guided_undo_button.isEnabled()
guided_dialog.guided_undo_button.click()
application.processEvents()
undone_section = next(
    section
    for section in guided_dialog.geometry.metadata["active_segment_hybrid"]["sections"]
    if section["id"] == first_section["id"]
)
assert not any(item.get("exact_user_path") for item in undone_section["candidates"])
assert guided_dialog.guided_redo_button.isEnabled()
guided_dialog.guided_redo_button.click()
application.processEvents()
redone_section = next(
    section
    for section in guided_dialog.geometry.metadata["active_segment_hybrid"]["sections"]
    if section["id"] == first_section["id"]
)
assert any(item.get("exact_user_path") for item in redone_section["candidates"])
assert guided_dialog.grab().save(str(output / "correction-guided-segments.png"))
guided_dialog.guided_finish_button.click()
application.processEvents()
assert "active_segment_hybrid" not in guided_dialog.geometry.metadata
assert len(guided_accepted) == 1
quick_dialog = CorrectionDialog(image_path, result, guided_mode=True)
quick_accepted = []
quick_dialog.geometryAccepted.connect(quick_accepted.append)
quick_dialog.show()
application.processEvents()
quick_dialog.quick_accept_button.click()
application.processEvents()
assert quick_dialog.result() == QtWidgets.QDialog.Accepted
assert len(quick_accepted) == 1
tutorial = TutorialDialog()
tutorial.show()
application.processEvents()
assert tutorial.pages.count() == 3
assert tutorial.back.isEnabled() is False
tutorial.next.click()
tutorial.next.click()
assert tutorial.pages.currentIndex() == 2
assert tutorial.grab().save(str(output / "tutorial-final-page.png"))
tutorial.show_again.setChecked(True)
tutorial.next.click()
TutorialDialog.reset_first_run()
set_language_override("en_US")
english_dialog = CorrectionDialog(image_path, result)
english_dialog.show()
application.processEvents()
assert english_dialog.windowTitle() == "Scan2Sketch – review contour"
assert english_dialog.smooth_button.text() == "Smooth outer contour"
assert english_dialog.create_button.text() == "Create sketch"
assert english_dialog.help_button.text() == "Help"
assert english_dialog.grab().save(str(output / "correction-en.png"))
english_dialog.close()
set_language_override(None)
print(
    "Korrekturdialog erfolgreich: Vorschlag bestätigt, Undo/Redo geprüft, "
    "gültige Zwei-Kreis-Geometrie übergeben"
)
