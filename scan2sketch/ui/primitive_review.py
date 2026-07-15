"""Compact confirmation controls for measured primitive proposals."""

from __future__ import annotations
from ..i18n import tr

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

        def __init__(self, parent=None):
            super().__init__(parent)
            self._session = None
            self._proposal_id = None
            layout = QtWidgets.QVBoxLayout(self)
            self.title = QtWidgets.QLabel(tr("primitive.none"))
            self.details = QtWidgets.QLabel("")
            self.details.setWordWrap(True)
            layout.addWidget(self.title)
            layout.addWidget(self.details)
            action_row = QtWidgets.QHBoxLayout()
            self.accept_button = QtWidgets.QPushButton(tr("primitive.accept"))
            self.reject_button = QtWidgets.QPushButton(tr("primitive.reject"))
            action_row.addWidget(self.accept_button)
            action_row.addWidget(self.reject_button)
            layout.addLayout(action_row)
            history_row = QtWidgets.QHBoxLayout()
            self.undo_button = QtWidgets.QPushButton(tr("common.undo"))
            self.redo_button = QtWidgets.QPushButton(tr("common.redo"))
            history_row.addWidget(self.undo_button)
            history_row.addWidget(self.redo_button)
            layout.addLayout(history_row)
            self.accept_button.clicked.connect(self.accept_selected)
            self.reject_button.clicked.connect(self.reject_selected)
            self.undo_button.clicked.connect(self.undo)
            self.redo_button.clicked.connect(self.redo)
            self._refresh()

        def set_session(self, session):
            self._session = session
            self._proposal_id = None
            proposals = session.geometry.metadata.get("primitive_proposals", [])
            pending = [item for item in proposals if item.get("status") == "pending"]
            if pending:
                self._proposal_id = pending[0]["id"]
            self._refresh()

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

        def _refresh(self):
            proposal = self._selected()
            pending = proposal is not None and proposal.get("status") == "pending"
            self.accept_button.setEnabled(pending)
            self.reject_button.setEnabled(pending)
            self.undo_button.setEnabled(bool(self._session and self._session.can_undo))
            self.redo_button.setEnabled(bool(self._session and self._session.can_redo))
            if proposal is None:
                self.title.setText(tr("primitive.none"))
                self.details.setText("")
                return
            status = {
                "pending": tr("primitive.pending"),
                "accepted": tr("primitive.accepted"),
                "rejected": tr("primitive.rejected"),
            }.get(proposal.get("status"), proposal.get("status", ""))
            if proposal.get("kind") == "outer_circle":
                primitive = proposal["circle"]
                diameter = 2.0 * float(primitive["radius_mm"])
                title = tr("primitive.outer_circle", diameter=diameter, status=status)
            elif proposal.get("kind") == "outer_line":
                primitive = proposal["line"]
                title = tr("primitive.line", status=status)
            else:
                return
            rms = float(primitive.get("rms_residual_mm", 0.0))
            maximum = float(primitive.get("max_residual_mm", 0.0))
            self.title.setText(title)
            self.details.setText(tr("primitive.details", rms=rms, maximum=maximum))

        def accept_selected(self):
            if self._session is None or self._proposal_id is None:
                return False
            self._session.accept_primitive_proposal(self._proposal_id)
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
            return True

        def reject_selected(self):
            if self._session is None or self._proposal_id is None:
                return False
            self._session.reject_primitive_proposal(self._proposal_id)
            self._refresh()
            self.geometryChanged.emit(self._session.geometry)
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
