"""Drive real production fixtures through the correction UI with Qt mouse events."""

from pathlib import Path
from types import SimpleNamespace
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtTest, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtTest, QtWidgets

from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.ui.correction_dialog import CorrectionDialog


def click_path(dialog, item, percentage=0.18):
    point = item.mapToScene(item.path().pointAtPercent(percentage))
    view_point = dialog.canvas.mapFromScene(point)
    QtTest.QTest.mouseClick(
        dialog.canvas.viewport(), QtCore.Qt.LeftButton,
        QtCore.Qt.NoModifier, view_point,
    )
    application.processEvents()


def drag_item(dialog, item, delta):
    point = dialog.canvas.mapFromScene(item.scenePos())
    target = point + delta
    QtTest.QTest.mousePress(
        dialog.canvas.viewport(), QtCore.Qt.LeftButton,
        QtCore.Qt.NoModifier, point,
    )
    QtTest.QTest.mouseMove(dialog.canvas.viewport(), target, 20)
    QtTest.QTest.mouseRelease(
        dialog.canvas.viewport(), QtCore.Qt.LeftButton,
        QtCore.Qt.NoModifier, target,
    )
    application.processEvents()


application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
summaries = []
for case_name in ("nut", "washer", "wrench"):
    source = ROOT / "build" / "production-suite" / f"{case_name}-source-geometry.json"
    geometry = scan_geometry_from_dict(json.loads(source.read_text(encoding="utf-8")))
    image_path = Path(geometry.metadata["display_image_path"])
    assert image_path.is_file(), image_path
    analysis = SimpleNamespace(geometry=geometry, diagnostics={})
    dialog = CorrectionDialog(image_path, analysis, theme_mode="dark")
    dialog.resize(1500, 900)
    dialog.show()
    application.processEvents()

    guided_index = dialog.ui_mode.findData("guided")
    assert guided_index >= 0
    dialog.ui_mode.setCurrentIndex(guided_index)
    application.processEvents()
    dialog.hybrid_start_button.click()
    application.processEvents()
    plan = dialog.geometry.metadata.get("active_segment_hybrid", {})
    assert plan.get("sections")

    # Rapidly click real visible segment paths in alternating order.  This
    # reproduces the formerly crashing smart-segment switching pattern.
    for _round in range(3):
        segment_items = [
            item for item in dialog.canvas._overlay_items
            if (getattr(item, "_section_id", "") or "").startswith("segment:")
            and item.isVisible()
        ]
        assert segment_items
        for item in segment_items[: min(8, len(segment_items))]:
            click_path(dialog, item, 0.5)

    circle_edits = 0
    # Click the actual detected contour, not a hidden radial hypothesis.  A
    # single selected proposal and its diameter control must then appear.
    contour_references = list(dict.fromkeys(
        item._section_id for item in dialog.canvas._overlay_items
        if (getattr(item, "_section_id", "") or "").startswith("proposal:")
        and not getattr(item, "_is_candidate_overlay", False)
    ))
    for reference in contour_references:
        # A geometry edit rebuilds the QGraphicsScene, so always acquire the
        # current Qt wrapper rather than retaining a deleted C++ item.
        contour = next(
            item for item in dialog.canvas._overlay_items
            if getattr(item, "_section_id", None) == reference
            and not getattr(item, "_is_candidate_overlay", False)
        )
        click_path(dialog, contour)
        assert dialog._candidate_reference == reference
        proposal_id = reference.split(":", 1)[1]
        proposal = next(
            item for item in dialog.geometry.metadata["primitive_proposals"]
            if item["id"] == proposal_id
        )
        if not proposal.get("circle"):
            continue
        panel = dialog.guided_primitive_review
        assert panel.isVisible()
        assert panel.circle_editor.isVisible()
        assert len(dialog.canvas._circle_editor_items) == 2
        before = 2.0 * float(proposal["circle"]["radius_mm"])
        handle = dialog.canvas._circle_editor_items[0]
        drag_item(dialog, handle, QtCore.QPoint(18, 0))
        after_proposal = next(
            item for item in dialog.geometry.metadata["primitive_proposals"]
            if item["id"] == proposal_id
        )
        after = 2.0 * float(after_proposal["circle"]["radius_mm"])
        assert abs(after - before) > 0.001
        assert dialog.session.undo()
        assert dialog.session.redo()
        dialog._refresh()
        application.processEvents()
        circle_edits += 1

    # Relationship optimization and paired parallel-line selection use the
    # actual wrench/nut segment graph rather than a synthetic signal stub.
    relationship_optimized = False
    if dialog.segment_review.relationships_button.isEnabled():
        dialog.segment_review.relationships_button.click()
        application.processEvents()
        assert dialog.session.validate().valid
        relationship_optimized = True
    parallel_selected = False
    current_plan = dialog.geometry.metadata.get("active_segment_hybrid", {})
    for section in current_plan.get("sections", []):
        reference = f"segment:{section['id']}:{section['selected_candidate_id']}"
        dialog.segment_review.select_reference(reference)
        application.processEvents()
        if dialog.segment_review.parallel_button.isEnabled():
            dialog.segment_review.parallel_button.click()
            application.processEvents()
            assert dialog.session.validate().valid
            parallel_selected = True
            break

    assert dialog.session.validate().valid
    summaries.append({
        "case": case_name,
        "segments": len(plan["sections"]),
        "clickable_circle_contours": len(contour_references),
        "mouse_resizes": circle_edits,
        "relationship_optimized": relationship_optimized,
        "parallel_selected": parallel_selected,
        "valid": True,
    })
    dialog.close()
    application.processEvents()

print(json.dumps(summaries, ensure_ascii=False))
