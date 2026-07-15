"""Verify clicked object selection across the FreeCAD/OpenCV JSON boundary."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtGui
except ImportError:
    from PySide6 import QtCore, QtGui

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.external_backend import ExternalOpenCVBackend


output = ROOT / "build" / "object-selection"
output.mkdir(parents=True, exist_ok=True)
image_path = output / "two-objects.png"
image = QtGui.QImage(600, 420, QtGui.QImage.Format_RGB32)
image.fill(QtGui.QColor(245, 245, 245))
painter = QtGui.QPainter(image)
painter.fillRect(QtCore.QRect(40, 80, 260, 260), QtGui.QColor(180, 80, 40))
painter.fillRect(QtCore.QRect(410, 150, 120, 120), QtGui.QColor(180, 80, 40))
painter.end()
assert image.save(str(image_path))

backend = ExternalOpenCVBackend(ROOT)
calibration = Calibration(0.1, "synthetic")
settings = AnalysisSettings(simplify_tolerance_mm=0.20)
largest = backend.analyze(image_path, calibration, settings)
clicked = backend.analyze(
    image_path,
    calibration,
    settings,
    selection_point_px=(470, 210),
)
largest_bbox = largest.diagnostics["selected_component"]["bbox_px"]
clicked_component = clicked.diagnostics["selected_component"]
clicked_bbox = clicked_component["bbox_px"]
assert clicked_bbox[2] < largest_bbox[2]
assert clicked_component["selected_by_click"]
assert clicked_component["selection_point_px"] == [470.0, 210.0]
assert clicked.geometry.metadata["selection_point_px"] == [470.0, 210.0]
print(
    "Externe Objektauswahl erfolgreich: "
    f"größtes Objekt {largest_bbox}, angeklicktes Objekt {clicked_bbox}"
)
