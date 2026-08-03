"""Verify that every bundled SVG icon is usable by FreeCAD's Qt build."""

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from PySide import QtWidgets
except ImportError:
    from PySide6 import QtWidgets

from scan2sketch.ui.icons import ICON_ROOT, icon


app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
files = sorted(ICON_ROOT.glob("*.svg"))
assert len(files) >= 20, f"Too few icons found: {len(files)}"

for path in files:
    loaded = icon(path.stem)
    assert not loaded.isNull(), f"FreeCAD could not load {path.name}"
    assert not loaded.pixmap(24, 24).isNull(), f"No pixmap rendered for {path.name}"

print(f"ICON_SYSTEM_OK: {len(files)} SVG icons rendered")
