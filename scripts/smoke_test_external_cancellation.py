"""Cancel a real external OpenCV analysis without touching FreeCAD state."""

from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtWidgets

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.ui.background_analysis import run_with_progress
from scan2sketch.ui.start_dialog import StartOptions
from scan2sketch.workflow import analyze_start_options


application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
backend = ExternalOpenCVBackend(ROOT)
options = StartOptions(
    image_path=Path.home() / "Downloads" / "Scan_20260714 (2).png",
    mode="original",
    dpi=300.0,
    xy_allowance_mm=0.0,
    inner_contours="keep",
    create_pad=False,
    pad_height_mm=1.0,
)


def request_cancel():
    for widget in application.topLevelWidgets():
        if isinstance(widget, QtWidgets.QProgressDialog) and widget.isVisible():
            widget.canceled.emit()
            return
    QtCore.QTimer.singleShot(20, request_cancel)


QtCore.QTimer.singleShot(0, request_cancel)
started = time.monotonic()
try:
    run_with_progress(
        None,
        lambda: analyze_start_options(options, backend),
        backend.cancel,
    )
except RuntimeError as exc:
    assert "abgebrochen" in str(exc)
else:
    raise AssertionError("real external analysis was not cancelled")
elapsed = time.monotonic() - started
assert elapsed < 5.0, elapsed
assert backend._process is None
recovered = analyze_start_options(options, backend)
assert recovered.analysis.geometry.outer_loops
assert backend._process is None
print(
    f"Externe OpenCV-Analyse in {elapsed:.3f} s sicher abgebrochen; "
    "derselbe Backend-Kanal danach erfolgreich wiederverwendet"
)
