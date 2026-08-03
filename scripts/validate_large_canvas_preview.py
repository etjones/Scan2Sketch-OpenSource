"""Offscreen proof that the correction canvas can display a 1200-dpi scan."""

from pathlib import Path
from types import SimpleNamespace
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtWidgets
except ImportError:
    from PySide6 import QtWidgets

from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry
from scan2sketch.ui.canvas import CorrectionCanvas


preview_root = (
    Path.home() / "AppData" / "Local" / "Scan2Sketch" / "previews"
)
previews = sorted(
    preview_root.glob("*.jpg"),
    key=lambda item: item.stat().st_mtime,
    reverse=True,
)
if not previews:
    raise FileNotFoundError("No generated Scan2Sketch preview was found.")
image_path = previews[0]

application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
canvas = CorrectionCanvas()
geometry = ScanGeometry(
    25.4 / 1200.0,
    outer_loops=[
        ContourLoop([
            PointMM(4.0, 4.0),
            PointMM(12.0, 4.0),
            PointMM(12.0, 12.0),
            PointMM(4.0, 12.0),
        ])
    ],
)
geometry.metadata["display_original_size_px"] = [9920, 14030]
canvas.set_analysis(
    image_path,
    SimpleNamespace(geometry=geometry, diagnostics={}),
)
application.processEvents()
image_item = canvas._image_item
print({
    "success": True,
    "preview_size": [
        image_item.pixmap().width(),
        image_item.pixmap().height(),
    ],
    "scene_size": [
        canvas.sceneRect().width(),
        canvas.sceneRect().height(),
    ],
})
