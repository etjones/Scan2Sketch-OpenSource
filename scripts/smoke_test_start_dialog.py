"""Offscreen smoke test for start options and validation."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtGui, QtWidgets
except ImportError:
    from PySide6 import QtGui, QtWidgets

from scan2sketch.ui.start_dialog import StartDialog
from scan2sketch.i18n import set_language_override


output = ROOT / "build" / "ui-smoke"
output.mkdir(parents=True, exist_ok=True)
image_path = output / "start_scan.png"
image = QtGui.QImage(200, 160, QtGui.QImage.Format_RGB32)
image.fill(QtGui.QColor(240, 240, 240))
assert image.save(str(image_path))

application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
set_language_override("en_US")
english_dialog = StartDialog()
english_dialog.show()
application.processEvents()
assert english_dialog.windowTitle() == "Start Scan2Sketch"
assert english_dialog.browse_button.text() == "Browse…"
assert english_dialog.orthographic_guide.title().startswith("NEW:")
assert english_dialog.grab().save(str(output / "start-en.png"))
english_dialog.close()
set_language_override("de_DE")
dialog = StartDialog()
dialog.show()
application.processEvents()
assert dialog.orthographic_guide.isChecked()
assert dialog.orthographic_guide.diagram.isVisible()
assert dialog.orthographic_guide.explanation_panel.isVisible()
assert dialog.capture_mode.count() == 2
assert not dialog.capture_mode.model().item(1).isEnabled()
for mode in ("dark", "light"):
    dialog.theme.setCurrentIndex(dialog.theme.findData(mode))
    application.processEvents()
    assert dialog.property("scan2sketchWindow")
    assert dialog.grab().save(str(output / f"start-{mode}.png"))
assert dialog.orthographic_guide.diagram.isVisible()
assert dialog.orthographic_guide.diagram.accessibleName()
assert dialog.grab().save(str(output / "start-orthographic-guide.png"))
dialog.image_path.setText(str(image_path))
dialog.dpi.setValue(300.0)
dialog.create_pad.setChecked(True)
dialog.pad_height.setValue(6.5)
dialog.mode.setCurrentIndex(1)
dialog.xy_allowance.setValue(0.2)
dialog._validate_and_accept()
options = dialog.options()
assert options.image_path == image_path
assert options.mode == "negative"
assert options.inner_contours == "ignore"
assert options.xy_allowance_mm == 0.2
assert options.create_pad
assert options.pad_height_mm == 6.5
assert options.theme_mode == "light"
print("Startdialog erfolgreich: Datei, Modus, Maßstab, Innenkonturen und Pad validiert")
