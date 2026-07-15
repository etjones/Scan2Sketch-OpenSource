"""Offscreen success, error and cancellation test for responsive analysis."""

from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtWidgets

from scan2sketch.ui.background_analysis import run_with_progress


application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
ticks = []
timer = QtCore.QTimer()
timer.timeout.connect(lambda: ticks.append(1))
timer.start(10)
result = run_with_progress(None, lambda: (time.sleep(0.15), "fertig")[1])
timer.stop()
assert result == "fertig"
assert len(ticks) >= 3, "GUI event loop must remain responsive"

try:
    run_with_progress(None, lambda: (_ for _ in ()).throw(ValueError("Testfehler")))
except RuntimeError as exc:
    assert "Testfehler" in str(exc)
else:
    raise AssertionError("worker error was not propagated")

cancelled = threading.Event()


def slow_operation():
    while not cancelled.is_set():
        time.sleep(0.01)
    return "should not be returned"


def cancel_dialog():
    for widget in application.topLevelWidgets():
        if isinstance(widget, QtWidgets.QProgressDialog) and widget.isVisible():
            widget.canceled.emit()
            return
    QtCore.QTimer.singleShot(10, cancel_dialog)


QtCore.QTimer.singleShot(50, cancel_dialog)
try:
    run_with_progress(None, slow_operation, cancelled.set)
except RuntimeError as exc:
    assert "abgebrochen" in str(exc)
else:
    raise AssertionError("cancelled job returned normally")

print("Hintergrundanalyse erfolgreich: UI responsiv, Fehler propagiert, Abbruch sauber")
