"""Fast scan measurement without segmentation or neural inference."""

from types import SimpleNamespace
import math

from ..core.calibration_profile import (
    calibrated_image_point_mm,
    load_calibration_profile,
    profile_scale_factor,
)
from ..core.models import ScanGeometry
from ..i18n import tr
from .canvas import CorrectionCanvas
from .theme import apply_theme
from .icons import set_button_icon

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtWidgets


class MeasurementDialog(QtWidgets.QDialog):
    def __init__(self, image_path, dpi, parent=None, theme_mode="freecad", use_profile=False, original_size=None):
        super().__init__(parent)
        self.setWindowTitle(tr("measure.dialog_title"))
        self.resize(1180, 820)
        self._points = []
        self._profile = load_calibration_profile() if use_profile else None
        self._scale = 25.4 / (float(dpi) * profile_scale_factor(self._profile, dpi))
        layout = QtWidgets.QVBoxLayout(self)
        self.canvas = CorrectionCanvas()
        metadata = {}
        if original_size is not None:
            metadata["display_original_size_px"] = list(original_size)
        empty = SimpleNamespace(geometry=ScanGeometry(
            self._scale, outer_loops=[], metadata=metadata
        ), diagnostics={})
        self.canvas.set_analysis(image_path, empty)
        self.canvas.set_point_selection_enabled(True)
        self.canvas.imagePointPicked.connect(self._point_picked)
        layout.addWidget(self.canvas, 1)
        self.status = QtWidgets.QLabel(tr("measure.first"))
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QtWidgets.QHBoxLayout()
        clear = QtWidgets.QPushButton(tr("measure.clear"))
        close = QtWidgets.QPushButton(tr("measure.close"))
        set_button_icon(clear, "remove")
        set_button_icon(close, "check")
        clear.clicked.connect(self._clear)
        close.clicked.connect(self.accept)
        row.addWidget(clear)
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)
        apply_theme(self, theme_mode)

    def _point_mm(self, point):
        return calibrated_image_point_mm(
            point[0], point[1], self._scale, self.canvas.image_height_px,
            profile=self._profile,
        )

    def _point_picked(self, x_px, y_px):
        if len(self._points) >= 2:
            self._points = []
        self._points.append((float(x_px), float(y_px)))
        self.canvas.set_measurement_points(self._points)
        if len(self._points) == 1:
            self.status.setText(tr("measure.second"))
            return
        first, second = map(self._point_mm, self._points)
        dx = abs(second.x_mm - first.x_mm)
        dy = abs(second.y_mm - first.y_mm)
        distance = math.hypot(dx, dy)
        label = tr("measure.result", distance=distance, dx=dx, dy=dy)
        self.canvas.set_measurement_points(self._points, label)
        self.status.setText(label)

    def _clear(self):
        self._points = []
        self.canvas.set_measurement_points([])
        self.status.setText(tr("measure.first"))
