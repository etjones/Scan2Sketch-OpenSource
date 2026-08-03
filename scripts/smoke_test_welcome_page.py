"""Offscreen validation of the central FreeCAD landing page."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCADGui as Gui
try:
    from PySide import QtWidgets
except ImportError:
    from PySide6 import QtWidgets

from scan2sketch.i18n import set_language_override
from scan2sketch.ui.welcome import show_welcome_page

output = ROOT / "build" / "ui-smoke"
output.mkdir(parents=True, exist_ok=True)
application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
set_language_override("en_US")
main = QtWidgets.QMainWindow()
mdi = QtWidgets.QMdiArea()
main.setCentralWidget(mdi)
main.show()
Gui.getMainWindow = lambda: main
page = show_welcome_page()
application.processEvents()
assert page.isVisible()
assert page.windowTitle() == "Scan2Sketch Beta"
assert page.start_button.text() == "Analyze scan"
assert mdi.subWindowList()
assert mdi.subWindowList()[0].widget() is page
assert page.grab().save(str(output / "welcome-en.png"))
print("Central English Scan2Sketch welcome page validated")
