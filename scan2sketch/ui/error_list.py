"""Clickable, compact correction queue for the correction dialog."""

from __future__ import annotations
from ..i18n import tr

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        QtCore = QtGui = QtWidgets = None


if QtWidgets is not None:

    class CorrectionErrorList(QtWidgets.QListWidget):
        sectionActivated = QtCore.Signal(str)
        CANDIDATE_COLORS = (
            (255, 196, 35),
            (0, 220, 210),
            (255, 92, 155),
            (145, 110, 255),
            (110, 220, 75),
            (255, 135, 55),
            (70, 155, 255),
        )

        def __init__(self, parent=None):
            super().__init__(parent)
            self.itemActivated.connect(self._activate_item)
            self.itemClicked.connect(self._activate_item)

        def set_diagnostics(self, diagnostics):
            self.clear()
            queue = diagnostics.get("correction_review", {}).get("review_queue", [])
            for section in queue:
                section_id = (
                    f"outer-0-{section['start_index']}-{section['end_index']}"
                )
                item = QtWidgets.QListWidgetItem(tr("errors.review", length=section["length_mm"], deviation=section["max_disagreement_mm"]))
                item.setData(QtCore.Qt.UserRole, section_id)
                item.setToolTip(section.get("recommended_action", tr("correction.validate")))
                self.addItem(item)
            for warning in diagnostics.get("ambiguity_warnings", []):
                if warning.get("code") != "multiple_concentric_hole_edges":
                    continue
                item = QtWidgets.QListWidgetItem(tr(
                    "errors.multiple_hole_edges",
                    count=warning["candidate_count"],
                    minimum=warning["minimum_diameter_mm"],
                    maximum=warning["maximum_diameter_mm"],
                ))
                item.setToolTip(tr("errors.multiple_hole_edges_tip"))
                self.addItem(item)

        def add_primitive_proposals(self, geometry, candidate_index=0):
            for proposal in geometry.metadata.get("primitive_proposals", []):
                if proposal.get("status") != "pending":
                    continue
                if proposal.get("kind") in {"outer_circle", "hole_circle", "inner_contour"}:
                    primitive = proposal.get("circle", {})
                    radius = float(primitive.get("radius_mm", 0.0))
                    if proposal.get("kind") == "inner_contour":
                        label = tr(
                            "errors.inner_contour",
                            index=int(proposal.get("target_inner_loop_index", 0)) + 1,
                        )
                    else:
                        label = tr(
                            "errors.hole_circle" if proposal.get("kind") == "hole_circle" else "errors.circle",
                            diameter=2.0 * radius,
                        )
                elif proposal.get("kind") == "outer_line":
                    primitive = proposal.get("line", {})
                    label = tr("errors.line")
                elif proposal.get("kind") == "outer_regular_polygon":
                    primitive = proposal.get("polygon", {})
                    label = tr(
                        "errors.regular_polygon",
                        sides=int(primitive.get("sides", 0)),
                    )
                else:
                    continue
                rms = float(primitive.get("rms_residual_mm", 0.0))
                maximum = float(primitive.get("max_residual_mm", 0.0))
                item = QtWidgets.QListWidgetItem(label)
                item.setData(QtCore.Qt.UserRole, f"proposal:{proposal['id']}")
                color = self.CANDIDATE_COLORS[
                    candidate_index % len(self.CANDIDATE_COLORS)
                ]
                item.setText(f"● {candidate_index + 1} · {label}")
                item.setForeground(QtGui.QColor(*color))
                item.setData(QtCore.Qt.UserRole + 1, candidate_index)
                candidate_index += 1
                item.setToolTip(tr("errors.residual", rms=rms, maximum=maximum))
                self.addItem(item)
            return candidate_index

        def add_segment_hybrid_candidates(self, geometry, candidate_index=0):
            plan = geometry.metadata.get("active_segment_hybrid", {})
            for section_position, section in enumerate(plan.get("sections", [])):
                selected_id = section.get("selected_candidate_id")
                for candidate in section.get("candidates", []):
                    reference = (
                        f"segment:{section['id']}:{candidate['id']}"
                    )
                    if candidate.get("exact_user_path"):
                        kind = tr("segment.kind_user_path")
                    elif candidate.get("guided_by_user"):
                        kind = tr("segment.kind_guided_edge")
                    else:
                        kind = tr(f"segment.kind_{candidate['kind']}")
                    marker = "✓" if candidate["id"] == selected_id else "○"
                    label = tr(
                        "segment.list_item",
                        marker=marker,
                        section=section_position + 1,
                        kind=kind,
                    )
                    item = QtWidgets.QListWidgetItem(label)
                    item.setData(QtCore.Qt.UserRole, reference)
                    color = self.CANDIDATE_COLORS[
                        candidate_index % len(self.CANDIDATE_COLORS)
                    ]
                    item.setText(f"● {candidate_index + 1} · {label}")
                    item.setForeground(QtGui.QColor(*color))
                    item.setData(QtCore.Qt.UserRole + 1, candidate_index)
                    item.setToolTip(tr(
                        "segment.tooltip",
                        displacement=float(
                            candidate.get("maximum_displacement_mm", 0.0)
                        ),
                        provenance=candidate.get("provenance", ""),
                    ))
                    if candidate.get("kind") == "line":
                        item.setToolTip(
                            item.toolTip()
                            + "\n"
                            + tr(
                                "segment.line_metrics",
                                length=float(
                                    candidate.get("section_length_mm", 0.0)
                                ),
                                rms=float(
                                    candidate.get("rms_residual_mm", 0.0)
                                ),
                                maximum=float(
                                    candidate.get(
                                        "maximum_displacement_mm", 0.0
                                    )
                                ),
                            )
                        )
                    self.addItem(item)
                    candidate_index += 1
            return candidate_index

        def _activate_item(self, item):
            section_id = item.data(QtCore.Qt.UserRole)
            if section_id:
                self.sectionActivated.emit(section_id)

        def select_reference(self, reference):
            for index in range(self.count()):
                item = self.item(index)
                if item.data(QtCore.Qt.UserRole) == reference:
                    self.setCurrentItem(item)
                    return True
            return False

else:

    class CorrectionErrorList:
        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "CorrectionErrorList benötigt die von FreeCAD bereitgestellte PySide-Umgebung."
            )
