"""Exercise two-point, lasso and rectangle segment selection via real mouse input."""

from pathlib import Path
from types import SimpleNamespace
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtGui, QtTest, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry
from scan2sketch.ui.correction_dialog import CorrectionDialog


output = ROOT / "build" / "ui-smoke"
output.mkdir(parents=True, exist_ok=True)
image_path = output / "selection-tools.png"
image = QtGui.QImage(800, 600, QtGui.QImage.Format_RGB32)
image.fill(QtGui.QColor(240, 240, 238))
assert image.save(str(image_path))

points = []
for x in range(100, 701, 30):
    points.append(PointMM(x * 0.1, 10.0))
for y in range(130, 501, 30):
    points.append(PointMM(70.0, y * 0.1))
for x in range(670, 99, -30):
    points.append(PointMM(x * 0.1, 50.0))
for y in range(470, 129, -30):
    points.append(PointMM(10.0, y * 0.1))
geometry = ScanGeometry(0.1, [ContourLoop(points)])
analysis = SimpleNamespace(geometry=geometry, diagnostics={})
application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def make_dialog():
    dialog = CorrectionDialog(image_path, analysis, theme_mode="dark")
    dialog.resize(1300, 820)
    dialog.show()
    application.processEvents()
    advanced = dialog.ui_mode.findData("advanced")
    dialog.ui_mode.setCurrentIndex(advanced)
    dialog.workflow_tabs.setCurrentIndex(2)
    application.processEvents()
    dialog.canvas.fit_image()
    application.processEvents()
    return dialog


def view_point(dialog, x, y):
    return dialog.canvas.mapFromScene(QtCore.QPointF(float(x), float(y)))


completed = []

# Rectangle drag around the right edge only.
dialog = make_dialog()
dialog.rectangle_segment_button.setChecked(True)
start, end = view_point(dialog, 650, 70), view_point(dialog, 750, 540)
QtTest.QTest.mousePress(dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, start)
QtTest.QTest.mouseMove(dialog.canvas.viewport(), end, 25)
QtTest.QTest.mouseRelease(dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, end)
application.processEvents()
assert dialog.geometry.metadata.get("active_segment_hybrid", {}).get("sections")
assert not dialog.rectangle_segment_button.isChecked()
completed.append("rectangle")
dialog.close()

# Free lasso around the left edge only.
dialog = make_dialog()
dialog.lasso_segment_button.setChecked(True)
lasso = [(40, 60), (150, 60), (150, 550), (40, 550), (40, 60)]
mapped = [view_point(dialog, x, y) for x, y in lasso]
QtTest.QTest.mousePress(dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, mapped[0])
for point in mapped[1:]:
    QtTest.QTest.mouseMove(dialog.canvas.viewport(), point, 12)
QtTest.QTest.mouseRelease(dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, mapped[-1])
application.processEvents()
assert dialog.geometry.metadata.get("active_segment_hybrid", {}).get("sections")
assert not dialog.lasso_segment_button.isChecked()
completed.append("lasso")
dialog.close()

# Two ordinary point clicks choose a contour interval.
dialog = make_dialog()
dialog.region_segment_button.setChecked(True)
first, second = view_point(dialog, 310, 499), view_point(dialog, 610, 499)
QtTest.QTest.mouseClick(dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, first)
QtTest.QTest.mouseClick(dialog.canvas.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, second)
application.processEvents()
assert dialog.geometry.metadata.get("active_segment_hybrid", {}).get("sections")
assert not dialog.region_segment_button.isChecked()
completed.append("two-point")
dialog.close()

print("Selection drags successful: " + ", ".join(completed))
