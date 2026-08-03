"""Offscreen smoke test for the analysis-free scan measurement dialog."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from PySide import QtGui, QtWidgets
except ImportError:
    from PySide6 import QtGui, QtWidgets

from scan2sketch.ui.measurement_dialog import MeasurementDialog

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
output = ROOT / "build" / "ui-smoke"
output.mkdir(parents=True, exist_ok=True)
image_path = output / "measurement_background.png"
image = QtGui.QImage(1200, 800, QtGui.QImage.Format_RGB32)
image.fill(QtGui.QColor(245, 245, 245))
assert image.save(str(image_path))

dialog = MeasurementDialog(image_path, 1200.0)
dialog._point_picked(100, 100)
dialog._point_picked(1100, 100)
assert "21.167 mm" in dialog.status.text(), dialog.status.text()
assert len(dialog.canvas._measurement_items) == 4
dialog._clear()
assert not dialog.canvas._measurement_items
print("Direkter Messdialog erfolgreich: keine Bildanalyse gestartet")
