"""Offscreen smoke test using FreeCAD's bundled PySide/Qt runtime."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtGui, QtWidgets

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.ui.canvas import CorrectionCanvas
from scan2sketch.ui.error_list import CorrectionErrorList
from scan2sketch.ui.primitive_review import PrimitiveReviewPanel


output = ROOT / "build" / "ui-smoke"
output.mkdir(parents=True, exist_ok=True)
background_path = output / "background.png"
background = QtGui.QImage(640, 480, QtGui.QImage.Format_RGB32)
background.fill(QtGui.QColor(235, 235, 230))
background.save(str(background_path))

geometry = ScanGeometry(
    0.1,
    [
        ContourLoop(
            [
                PointMM(10, 10),
                PointMM(50, 10),
                PointMM(50, 35),
                PointMM(10, 35),
            ]
        )
    ],
    circles=[CircleMM(PointMM(30, 22), 6, is_hole=True)],
    metadata={
        "primitive_proposals": [
            {
                "id": "outer-circle-0",
                "kind": "outer_circle",
                "status": "pending",
                "target_loop_index": 0,
                "circle": {
                    "center": {"x_mm": 30.0, "y_mm": 22.0},
                    "radius_mm": 22.0,
                    "rms_residual_mm": 0.08,
                    "max_residual_mm": 0.22,
                },
            }
        ]
    },
)
diagnostics = {
    "correction_review": {
        "sections": [
            {
                "start_index": 0,
                "end_index": 20,
                "length_mm": 12.0,
                "max_disagreement_mm": 0.55,
                "polyline_mm": [[10, 10], [10, 22], [10, 35]],
            }
        ],
        "review_queue": [
            {
                "start_index": 0,
                "end_index": 20,
                "length_mm": 12.0,
                "max_disagreement_mm": 0.55,
                "recommended_action": "Kontur lokal bestätigen",
            }
        ],
    }
}
result = SimpleNamespace(geometry=geometry, diagnostics=diagnostics)

application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
window = QtWidgets.QWidget()
layout = QtWidgets.QHBoxLayout(window)
canvas = CorrectionCanvas()
errors = CorrectionErrorList()
review = PrimitiveReviewPanel()
layout.addWidget(canvas, 1)
layout.addWidget(errors)
layout.addWidget(review)
canvas.set_analysis(background_path, result)
errors.set_diagnostics(diagnostics)
errors.add_primitive_proposals(geometry)
errors.sectionActivated.connect(canvas.focus_section)
errors.sectionActivated.connect(review.select_reference)
session = CorrectionSession(geometry)
review.set_session(session)
window.resize(1100, 560)
window.show()
application.processEvents()

assert len(canvas.scene().items()) >= 4
assert errors.count() == 2
assert canvas.focus_section("outer-0-0-20")
assert review.select_reference("proposal:outer-circle-0")
assert review.accept_selected()
assert len(session.geometry.outer_loops) == 0
assert sum(not circle.is_hole for circle in session.geometry.circles) == 1
assert review.undo()
assert len(session.geometry.outer_loops) == 1
assert review.redo()
assert len(session.geometry.outer_loops) == 0

rendered = QtGui.QImage(canvas.size(), QtGui.QImage.Format_ARGB32)
rendered.fill(QtGui.QColor(30, 30, 30))
painter = QtGui.QPainter(rendered)
canvas.render(painter, QtCore.QRectF(rendered.rect()), canvas.rect())
painter.end()
render_path = output / "correction_canvas.png"
assert rendered.save(str(render_path))
print(
    f"Qt-Canvas erfolgreich: {len(canvas.scene().items())} Szenenobjekte, "
    f"{errors.count()} Korrekturaufgabe, Render={render_path}"
)
window.close()
