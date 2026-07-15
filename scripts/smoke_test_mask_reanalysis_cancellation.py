"""A cancelled mask reanalysis must preserve the last valid correction state."""

from pathlib import Path
from types import SimpleNamespace
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtGui, QtWidgets

from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry
from scan2sketch.ui.correction_dialog import CorrectionDialog


application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
output = ROOT / "build" / "ui-smoke"
output.mkdir(parents=True, exist_ok=True)
image_path = output / "mask-cancel-background.png"
image = QtGui.QImage(240, 180, QtGui.QImage.Format_RGB32)
image.fill(QtGui.QColor(238, 238, 235))
assert image.save(str(image_path))

geometry = ScanGeometry(
    0.1,
    [
        ContourLoop(
            [PointMM(2, 2), PointMM(20, 2), PointMM(20, 14), PointMM(2, 14)]
        )
    ],
)
cancelled = threading.Event()


def slow_reanalysis(_edits, _scale, _selection_point):
    while not cancelled.is_set():
        time.sleep(0.01)
    raise RuntimeError("helper stopped")


dialog = CorrectionDialog(
    image_path,
    SimpleNamespace(geometry=geometry, diagnostics={}),
    reanalyze=slow_reanalysis,
    cancel_reanalysis=cancelled.set,
)
dialog.show()
application.processEvents()
original = dialog.geometry.to_json()


def cancel_progress():
    for widget in application.topLevelWidgets():
        if isinstance(widget, QtWidgets.QProgressDialog) and widget.isVisible():
            widget.canceled.emit()
            return
    QtCore.QTimer.singleShot(10, cancel_progress)


dialog.remove_button.setChecked(True)
QtCore.QTimer.singleShot(50, cancel_progress)
dialog._mask_point_picked(100, 80)
assert cancelled.is_set()
assert dialog._mask_edits == []
assert dialog.geometry.to_json() == original
assert "abgebrochen" in dialog.status.text()
print("Masken-Neuanalyse abgebrochen: gültige Geometrie unverändert erhalten")
