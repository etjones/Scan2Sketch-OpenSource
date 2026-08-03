"""Compact confirmation controls for measured primitive proposals."""

from __future__ import annotations
from ..i18n import tr
from .icons import apply_named_icons

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        QtCore = QtWidgets = None


if QtWidgets is not None:

    class PrimitiveReviewPanel(QtWidgets.QWidget):
        geometryChanged = QtCore.Signal(object)
        selectionChanged = QtCore.Signal(str)
        actionSucceeded = QtCore.Signal(str)
        actionFailed = QtCore.Signal(str)

        def __init__(self, parent=None):
            super().__init__(parent)
            self._session = None
            self._proposal_id = None
            layout = QtWidgets.QVBoxLayout(self)
            self.title = QtWidgets.QLabel(tr("primitive.none"))
            self.details = QtWidgets.QLabel("")
            self.details.setWordWrap(True)
            self.progress = QtWidgets.QLabel("")
            self.progress.setObjectName("reviewProgress")
            layout.addWidget(self.title)
            layout.addWidget(self.progress)
            layout.addWidget(self.details)
            self.circle_editor = QtWidgets.QGroupBox(tr("primitive.adjust_hole"))
            circle_layout = QtWidgets.QVBoxLayout(self.circle_editor)
            self.diameter_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            self.diameter_slider.setRange(1, 20000)
            self.diameter_spin = QtWidgets.QDoubleSpinBox()
            self.diameter_spin.setRange(0.01, 200.0)
            self.diameter_spin.setDecimals(2)
            self.diameter_spin.setSuffix(" mm")
            circle_layout.addWidget(QtWidgets.QLabel(tr("primitive.diameter")))
            circle_layout.addWidget(self.diameter_slider)
            circle_layout.addWidget(self.diameter_spin)
            self.center_x = QtWidgets.QDoubleSpinBox()
            self.center_y = QtWidgets.QDoubleSpinBox()
            for control in (self.center_x, self.center_y):
                control.setRange(-1000.0, 1000.0)
                control.setDecimals(2)
                control.setSuffix(" mm")
            circle_layout.addWidget(QtWidgets.QLabel(tr("primitive.position")))
            center_x_row = QtWidgets.QHBoxLayout()
            center_x_row.addWidget(QtWidgets.QLabel("X"))
            center_x_row.addWidget(self.center_x, 1)
            circle_layout.addLayout(center_x_row)
            center_y_row = QtWidgets.QHBoxLayout()
            center_y_row.addWidget(QtWidgets.QLabel("Y"))
            center_y_row.addWidget(self.center_y, 1)
            circle_layout.addLayout(center_y_row)
            self.circle_drag_hint = QtWidgets.QLabel(tr("primitive.drag_hint"))
            self.circle_drag_hint.setWordWrap(True)
            circle_layout.addWidget(self.circle_drag_hint)
            layout.addWidget(self.circle_editor)
            action_row = QtWidgets.QGridLayout()
            self.accept_button = QtWidgets.QPushButton(tr("primitive.accept"))
            self.accept_button.setObjectName("primaryButton")
            self.reject_button = QtWidgets.QPushButton(
                tr("primitive.keep_original")
            )
            self.ignore_button = QtWidgets.QPushButton(tr("primitive.ignore_hole"))
            action_row.addWidget(self.accept_button, 0, 0)
            action_row.addWidget(self.reject_button, 0, 1)
            action_row.addWidget(self.ignore_button, 1, 0, 1, 2)
            layout.addLayout(action_row)
            navigation_row = QtWidgets.QHBoxLayout()
            self.previous_button = QtWidgets.QPushButton(
                tr("primitive.previous")
            )
            self.later_button = QtWidgets.QPushButton(tr("primitive.later"))
            self.next_button = QtWidgets.QPushButton(tr("primitive.next"))
            navigation_row.addWidget(self.previous_button)
            navigation_row.addWidget(self.later_button)
            navigation_row.addWidget(self.next_button)
            layout.addLayout(navigation_row)
            history_row = QtWidgets.QHBoxLayout()
            self.undo_button = QtWidgets.QPushButton(tr("common.undo"))
            self.redo_button = QtWidgets.QPushButton(tr("common.redo"))
            apply_named_icons(self, {
                "accept_button": "check", "reject_button": "cancel",
                "ignore_button": "remove", "previous_button": "undo",
                "later_button": "redo", "next_button": "redo",
                "undo_button": "undo", "redo_button": "redo",
            })
            history_row.addWidget(self.undo_button)
            history_row.addWidget(self.redo_button)
            layout.addLayout(history_row)
            self.accept_button.clicked.connect(self.accept_selected)
            self.reject_button.clicked.connect(self.reject_selected)
            self.ignore_button.clicked.connect(self.ignore_selected)
            self.previous_button.clicked.connect(
                lambda: self.navigate_pending(-1)
            )
            self.later_button.clicked.connect(
                lambda: self.navigate_pending(1)
            )
            self.next_button.clicked.connect(
                lambda: self.navigate_pending(1)
            )
            self.undo_button.clicked.connect(self.undo)
            self.redo_button.clicked.connect(self.redo)
            self.diameter_slider.valueChanged.connect(self._slider_changed)
            self.diameter_slider.sliderReleased.connect(self._apply_circle_editor)
            self.diameter_spin.editingFinished.connect(self._apply_circle_editor)
            self.center_x.editingFinished.connect(self._apply_circle_editor)
            self.center_y.editingFinished.connect(self._apply_circle_editor)
            self._updating_circle_editor = False
            self._refresh()

        def set_session(self, session):
            self._session = session
            self._proposal_id = None
            proposals = session.geometry.metadata.get("primitive_proposals", [])
            pending = [item for item in proposals if item.get("status") == "pending"]
            if pending:
                recommended = next(
                    (item for item in pending if item.get("recommended")), None
                )
                self._proposal_id = (recommended or pending[0])["id"]
            self._refresh()

        @property
        def selected_reference(self):
            return (
                f"proposal:{self._proposal_id}"
                if self._proposal_id is not None
                else None
            )

        def select_reference(self, reference: str):
            if not reference.startswith("proposal:"):
                return False
            proposal_id = reference.split(":", 1)[1]
            if self._session is None:
                return False
            proposals = self._session.geometry.metadata.get("primitive_proposals", [])
            if not any(item.get("id") == proposal_id for item in proposals):
                return False
            self._proposal_id = proposal_id
            self._refresh()
            self.selectionChanged.emit(reference)
            return True

        def _selected(self):
            if self._session is None or self._proposal_id is None:
                return None
            return next(
                (
                    item
                    for item in self._session.geometry.metadata.get("primitive_proposals", [])
                    if item.get("id") == self._proposal_id
                ),
                None,
            )

        def _pending(self):
            if self._session is None:
                return []
            return [
                item
                for item in self._session.geometry.metadata.get(
                    "primitive_proposals", []
                )
                if item.get("status") == "pending"
            ]

        def navigate_pending(self, direction=1):
            pending = self._pending()
            if not pending:
                return False
            ids = [item["id"] for item in pending]
            try:
                current = ids.index(self._proposal_id)
            except ValueError:
                current = -1 if direction > 0 else 0
            self._proposal_id = ids[(current + direction) % len(ids)]
            self._refresh()
            self.selectionChanged.emit(self.selected_reference)
            return True

        def _select_next_pending(self, previous_id=None):
            pending = self._pending()
            if not pending:
                self._proposal_id = None
                return
            ids = [item["id"] for item in pending]
            if previous_id in ids:
                self._proposal_id = previous_id
            else:
                recommended = next(
                    (item for item in pending if item.get("recommended")),
                    None,
                )
                self._proposal_id = (recommended or pending[0])["id"]

        def _refresh(self):
            proposal = self._selected()
            pending = proposal is not None and proposal.get("status") == "pending"
            self.accept_button.setEnabled(pending)
            self.reject_button.setEnabled(pending)
            inner_review = bool(proposal and proposal.get("kind") == "inner_contour")
            adjustable_circle = bool(
                proposal and proposal.get("circle") and proposal.get("kind")
                in {"outer_circle", "hole_circle", "inner_contour"}
            )
            self.circle_editor.setVisible(adjustable_circle)
            self.ignore_button.setVisible(inner_review)
            self.ignore_button.setEnabled(pending and inner_review)
            self.accept_button.setText(
                tr("primitive.as_circle") if inner_review else tr("primitive.accept")
            )
            self.reject_button.setText(
                tr("primitive.keep_contour")
                if inner_review else tr("primitive.keep_original")
            )
            if inner_review and (
                not proposal.get("circle")
                or (
                    not proposal.get("circle_plausible", True)
                    and not proposal.get("manually_adjusted", False)
                )
            ):
                self.accept_button.setEnabled(False)
            self.undo_button.setEnabled(bool(self._session and self._session.can_undo))
            self.redo_button.setEnabled(bool(self._session and self._session.can_redo))
            pending_items = self._pending()
            navigation_enabled = len(pending_items) > 1
            self.previous_button.setEnabled(navigation_enabled)
            self.next_button.setEnabled(navigation_enabled)
            self.later_button.setEnabled(navigation_enabled)
            if proposal is None:
                self.title.setText(tr("primitive.none"))
                self.progress.setText(tr("primitive.review_complete"))
                self.details.setText("")
                return
            if adjustable_circle:
                circle = proposal["circle"]
                center = circle["center"]
                diameter = 2.0 * float(circle["radius_mm"])
                self._updating_circle_editor = True
                self.diameter_slider.setValue(max(1, int(round(diameter * 100))))
                self.diameter_spin.setValue(diameter)
                self.center_x.setValue(float(center["x_mm"]))
                self.center_y.setValue(float(center["y_mm"]))
                self._updating_circle_editor = False
            all_items = [
                item
                for item in self._session.geometry.metadata.get(
                    "primitive_proposals", []
                )
                if item.get("kind") in {
                    "outer_circle",
                    "hole_circle",
                    "outer_line",
                    "outer_regular_polygon",
                    "inner_contour",
                }
            ]
            position = next(
                (
                    index + 1
                    for index, item in enumerate(all_items)
                    if item.get("id") == self._proposal_id
                ),
                1,
            )
            self.progress.setText(
                tr(
                    "primitive.progress",
                    current=position,
                    total=max(1, len(all_items)),
                )
            )
            status = {
                "pending": tr("primitive.pending"),
                "accepted": tr("primitive.accepted"),
                "rejected": tr("primitive.rejected"),
                "ignored": tr("primitive.ignored"),
            }.get(proposal.get("status"), proposal.get("status", ""))
            if proposal.get("kind") in {"outer_circle", "hole_circle"}:
                primitive = proposal["circle"]
                diameter = 2.0 * float(primitive["radius_mm"])
                title = tr(
                    "primitive.hole_circle" if proposal.get("kind") == "hole_circle" else "primitive.outer_circle",
                    diameter=diameter, status=status,
                )
            elif proposal.get("kind") == "outer_line":
                primitive = proposal["line"]
                title = tr("primitive.line", status=status)
            elif proposal.get("kind") == "outer_regular_polygon":
                primitive = proposal["polygon"]
                title = tr(
                    "primitive.regular_polygon",
                    sides=int(primitive["sides"]),
                    status=status,
                )
            elif proposal.get("kind") == "inner_contour":
                primitive = proposal.get("circle") or {}
                title = tr(
                    "primitive.inner_contour",
                    index=int(proposal.get("target_inner_loop_index", 0)) + 1,
                    status=status,
                )
            else:
                return
            rms = float(primitive.get("rms_residual_mm", 0.0))
            maximum = float(primitive.get("max_residual_mm", 0.0))
            self.title.setText(title)
            details = tr("primitive.details", rms=rms, maximum=maximum)
            if proposal.get("kind") == "inner_contour":
                details += "\n" + tr(
                    "primitive.inner_shape",
                    shape=tr(
                        "primitive.shape_" + proposal.get(
                            "shape_kind", "freeform"
                        )
                    ),
                )
            if proposal.get("candidate_rank") is not None:
                details += "\n" + tr(
                    "primitive.rank",
                    rank=int(proposal["candidate_rank"]),
                    recommended=(
                        tr("primitive.recommended")
                        if proposal.get("recommended")
                        else tr("primitive.alternative")
                    ),
                )
            if proposal.get("uncertainty_mm") is not None:
                details += "\n" + tr(
                    "primitive.uncertainty",
                    uncertainty=float(proposal["uncertainty_mm"]),
                )
            if proposal.get("material_edge_likelihood") is not None:
                details += "\n" + tr(
                    "primitive.material_likelihood",
                    likelihood=float(
                        proposal["material_edge_likelihood"]
                    ),
                )
            if proposal.get("original_circle") and proposal.get("manually_adjusted"):
                original = proposal["original_circle"]
                current = proposal["circle"]
                old_center = original["center"]
                new_center = current["center"]
                shift = (
                    (float(new_center["x_mm"]) - float(old_center["x_mm"])) ** 2
                    + (float(new_center["y_mm"]) - float(old_center["y_mm"])) ** 2
                ) ** 0.5
                details += "\n" + tr(
                    "primitive.manual_delta",
                    old=2.0 * float(original["radius_mm"]),
                    new=2.0 * float(current["radius_mm"]),
                    shift=shift,
                )
            self.details.setText(details)

        def _slider_changed(self, value):
            if self._updating_circle_editor:
                return
            self._updating_circle_editor = True
            self.diameter_spin.setValue(float(value) / 100.0)
            self._updating_circle_editor = False

        def _apply_circle_editor(self):
            proposal = self._selected()
            if self._updating_circle_editor or not proposal or not proposal.get("circle"):
                return False
            try:
                self._session.adjust_circle_proposal(
                    proposal["id"], self.center_x.value(), self.center_y.value(),
                    self.diameter_spin.value() * 0.5,
                )
            except Exception as exc:
                self.actionFailed.emit(str(exc))
                return False
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
            self.actionSucceeded.emit(tr("primitive.adjust_success"))
            return True

        def move_selected_circle(self, center_x_mm, center_y_mm):
            """Called by the canvas after dragging the selected hole."""
            self.center_x.setValue(float(center_x_mm))
            self.center_y.setValue(float(center_y_mm))
            return self._apply_circle_editor()

        def resize_selected_circle(self, radius_mm):
            self.diameter_spin.setValue(float(radius_mm) * 2.0)
            return self._apply_circle_editor()

        def accept_selected(self):
            if self._session is None or self._proposal_id is None:
                self.actionFailed.emit(tr("primitive.no_selection"))
                return False
            proposal_id = self._proposal_id
            try:
                self._session.accept_primitive_proposal(proposal_id)
            except Exception as exc:
                self.actionFailed.emit(str(exc))
                return False
            self._select_next_pending(proposal_id)
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
            self.actionSucceeded.emit(tr("primitive.accept_success"))
            return True

        def reject_selected(self):
            if self._session is None or self._proposal_id is None:
                self.actionFailed.emit(tr("primitive.no_selection"))
                return False
            try:
                self._session.reject_primitive_proposal(self._proposal_id)
            except Exception as exc:
                self.actionFailed.emit(str(exc))
                return False
            self._select_next_pending(self._proposal_id)
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
            self.actionSucceeded.emit(tr("primitive.reject_success"))
            return True

        def ignore_selected(self):
            proposal = self._selected()
            if self._session is None or proposal is None:
                self.actionFailed.emit(tr("primitive.no_selection"))
                return False
            try:
                self._session.ignore_inner_contour_proposal(proposal["id"])
            except Exception as exc:
                self.actionFailed.emit(str(exc))
                return False
            self._select_next_pending(proposal["id"])
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
            self.actionSucceeded.emit(tr("primitive.ignore_success"))
            return True

        def undo(self):
            if self._session is None or not self._session.undo():
                return False
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
            return True

        def redo(self):
            if self._session is None or not self._session.redo():
                return False
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
            return True

else:

    class PrimitiveReviewPanel:
        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "PrimitiveReviewPanel benötigt die von FreeCAD bereitgestellte PySide-Umgebung."
            )
