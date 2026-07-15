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

        def add_primitive_proposals(self, geometry):
            for proposal in geometry.metadata.get("primitive_proposals", []):
                if proposal.get("status") != "pending":
                    continue
                if proposal.get("kind") == "outer_circle":
                    primitive = proposal.get("circle", {})
                    radius = float(primitive.get("radius_mm", 0.0))
                    label = tr("errors.circle", diameter=2.0 * radius)
                elif proposal.get("kind") == "outer_line":
                    primitive = proposal.get("line", {})
                    label = tr("errors.line")
                else:
                    continue
                rms = float(primitive.get("rms_residual_mm", 0.0))
                maximum = float(primitive.get("max_residual_mm", 0.0))
                item = QtWidgets.QListWidgetItem(label)
                item.setData(QtCore.Qt.UserRole, f"proposal:{proposal['id']}")
                item.setToolTip(tr("errors.residual", rms=rms, maximum=maximum))
                self.addItem(item)

        def _activate_item(self, item):
            section_id = item.data(QtCore.Qt.UserRole)
            if section_id:
                self.sectionActivated.emit(section_id)

else:

    class CorrectionErrorList:
        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "CorrectionErrorList benötigt die von FreeCAD bereitgestellte PySide-Umgebung."
            )
