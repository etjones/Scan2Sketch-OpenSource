"""Responsive Qt worker boundary for document-independent image analysis."""

from __future__ import annotations
from ..i18n import tr
from ..diagnostics import log_exception

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        QtCore = QtWidgets = None


if QtCore is not None:

    class _Worker(QtCore.QObject):
        succeeded = QtCore.Signal(object)
        failed = QtCore.Signal(str)
        finished = QtCore.Signal()

        def __init__(self, operation):
            super().__init__()
            self._operation = operation

        @QtCore.Slot()
        def run(self):
            try:
                self.succeeded.emit(self._operation())
            except Exception as exc:
                log_exception("background-operation", exc)
                self.failed.emit(str(exc))
            finally:
                self.finished.emit()


    def run_with_progress(parent, operation, cancel_callback=None):
        """Run work off the GUI thread; return result or raise RuntimeError."""
        dialog = QtWidgets.QProgressDialog(
            tr("analysis.progress"), tr("common.cancel"), 0, 0, parent
        )
        dialog.setWindowTitle(tr("analysis.title"))
        dialog.setWindowModality(QtCore.Qt.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)

        state = {
            "result": None,
            "error": None,
            "cancelled": False,
            "finished": False,
        }
        thread = QtCore.QThread(dialog)
        worker = _Worker(operation)
        worker.moveToThread(thread)
        loop = QtCore.QEventLoop()

        worker.succeeded.connect(lambda value: state.__setitem__("result", value))
        worker.failed.connect(lambda value: state.__setitem__("error", value))
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(lambda: state.__setitem__("finished", True))
        worker.finished.connect(thread.quit)
        worker.finished.connect(loop.quit)
        worker.finished.connect(dialog.close)
        thread.started.connect(worker.run)

        def cancel():
            if state["finished"]:
                return
            if state["cancelled"]:
                return
            state["cancelled"] = True
            dialog.setLabelText(tr("analysis.cancelling"))
            dialog.setCancelButton(None)
            if cancel_callback is not None:
                cancel_callback()

        dialog.canceled.connect(cancel)
        dialog.show()
        thread.start()
        loop.exec() if hasattr(loop, "exec") else loop.exec_()
        thread.wait(5000)
        thread.deleteLater()

        if state["cancelled"]:
            # QProgressDialog can deliver its cancelled signal once more while
            # closing, after the worker already cleared its own token. Give a
            # reusable backend a deliberate lifecycle hook so the next scan is
            # never cancelled by that stale event.
            owner = getattr(cancel_callback, "__self__", None)
            clear_cancel = getattr(owner, "clear_cancel_request", None)
            if clear_cancel is not None:
                clear_cancel()
            raise RuntimeError(tr("analysis.cancelled"))
        if state["error"] is not None:
            raise RuntimeError(state["error"])
        return state["result"]

else:

    def run_with_progress(*_args, **_kwargs):
        raise RuntimeError("Hintergrundanalyse benötigt FreeCADs PySide-Umgebung.")
