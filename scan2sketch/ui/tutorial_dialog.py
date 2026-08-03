"""Small first-run tutorial for the progressive Scan2Sketch workflow."""

from __future__ import annotations

from ..i18n import tr
from .icons import apply_named_icons

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        QtCore = QtWidgets = None


if QtWidgets is not None:

    class TutorialDialog(QtWidgets.QDialog):
        SETTINGS_KEY = "onboarding/tutorial_completed_v1"

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle(tr("tutorial.title"))
            self.setModal(True)
            self.resize(650, 430)
            self.setMinimumSize(520, 360)
            root = QtWidgets.QVBoxLayout(self)
            self.progress = QtWidgets.QLabel()
            self.progress.setObjectName("assistantStep")
            root.addWidget(self.progress)
            self.pages = QtWidgets.QStackedWidget()
            root.addWidget(self.pages, 1)
            for number in range(1, 4):
                page = QtWidgets.QWidget()
                layout = QtWidgets.QVBoxLayout(page)
                title = QtWidgets.QLabel(tr(f"tutorial.page_{number}_title"))
                title.setObjectName("qualityHeadline")
                title.setWordWrap(True)
                body = QtWidgets.QLabel(tr(f"tutorial.page_{number}_body"))
                body.setWordWrap(True)
                body.setTextFormat(QtCore.Qt.RichText)
                body.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
                layout.addWidget(title)
                layout.addSpacing(12)
                layout.addWidget(body, 1)
                self.pages.addWidget(page)
            self.show_again = QtWidgets.QCheckBox(tr("tutorial.show_again"))
            root.addWidget(self.show_again)
            buttons = QtWidgets.QHBoxLayout()
            self.skip = QtWidgets.QPushButton(tr("tutorial.skip"))
            self.back = QtWidgets.QPushButton(tr("tutorial.back"))
            self.next = QtWidgets.QPushButton(tr("tutorial.next"))
            apply_named_icons(self, {"skip": "redo", "back": "undo", "next": "check"})
            self.next.setObjectName("primaryButton")
            buttons.addWidget(self.skip)
            buttons.addStretch(1)
            buttons.addWidget(self.back)
            buttons.addWidget(self.next)
            root.addLayout(buttons)
            self.skip.clicked.connect(self._finish)
            self.back.clicked.connect(lambda: self._move(-1))
            self.next.clicked.connect(self._next)
            self._refresh()

        @classmethod
        def should_show(cls):
            settings = QtCore.QSettings("Scan2Sketch", "Scan2Sketch")
            return not bool(settings.value(cls.SETTINGS_KEY, False, type=bool))

        @classmethod
        def reset_first_run(cls):
            QtCore.QSettings("Scan2Sketch", "Scan2Sketch").remove(cls.SETTINGS_KEY)

        def _move(self, delta):
            self.pages.setCurrentIndex(max(
                0, min(self.pages.count() - 1, self.pages.currentIndex() + delta)
            ))
            self._refresh()

        def _next(self):
            if self.pages.currentIndex() + 1 < self.pages.count():
                self._move(1)
            else:
                self._finish()

        def _finish(self):
            QtCore.QSettings("Scan2Sketch", "Scan2Sketch").setValue(
                self.SETTINGS_KEY, not self.show_again.isChecked()
            )
            self.accept()

        def _refresh(self):
            current = self.pages.currentIndex() + 1
            total = self.pages.count()
            self.progress.setText(tr(
                "tutorial.progress", current=current, total=total
            ))
            self.back.setEnabled(current > 1)
            self.next.setText(
                tr("tutorial.finish") if current == total else tr("tutorial.next")
            )

else:

    class TutorialDialog:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("TutorialDialog requires FreeCAD's PySide runtime.")
