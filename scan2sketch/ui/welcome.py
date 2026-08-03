"""Central Scan2Sketch landing page shown inside FreeCAD's document area."""

from __future__ import annotations

from ..i18n import tr
from .theme import apply_theme, current_theme_mode
from .icons import WorkflowSteps, set_button_icon

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        QtCore = QtGui = QtWidgets = None


_page = None
_subwindow = None


if QtWidgets is not None:

    class WelcomeIllustration(QtWidgets.QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setFixedSize(190, 150)

        def paintEvent(self, _event):
            painter = QtGui.QPainter(self)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            accent = self.palette().color(QtGui.QPalette.Highlight)
            text = self.palette().color(QtGui.QPalette.WindowText)
            painter.setPen(QtGui.QPen(text, 3))
            painter.setBrush(QtGui.QColor(accent.red(), accent.green(), accent.blue(), 45))
            painter.drawRoundedRect(20, 38, 150, 86, 12, 12)
            painter.drawLine(38, 38, 55, 17)
            painter.drawLine(55, 17, 151, 17)
            painter.drawLine(151, 17, 169, 38)
            painter.setPen(QtGui.QPen(accent, 4))
            painter.drawLine(42, 102, 147, 102)
            painter.drawEllipse(QtCore.QRectF(77, 55, 38, 38))
            painter.end()


    class Scan2SketchWelcome(QtWidgets.QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName("Scan2SketchWelcomePage")
            self.setWindowTitle(tr("welcome.title"))
            self.setProperty("scan2sketchWindow", True)
            root = QtWidgets.QVBoxLayout(self)
            root.setContentsMargins(48, 38, 48, 38)
            root.addStretch(1)
            self.workflow_steps = WorkflowSteps((
                tr("setup.step_calibrate"), tr("setup.step_analyze"),
                tr("setup.step_create")
            ), active=1)
            self.workflow_steps.stepActivated.connect(lambda _step: self._start())
            root.addWidget(self.workflow_steps)
            card = QtWidgets.QGroupBox()
            card.setMaximumWidth(820)
            card_layout = QtWidgets.QHBoxLayout(card)
            card_layout.setContentsMargins(34, 28, 34, 28)
            card_layout.addWidget(WelcomeIllustration())
            copy = QtWidgets.QVBoxLayout()
            headline = QtWidgets.QLabel(tr("welcome.headline"))
            headline.setWordWrap(True)
            headline.setStyleSheet("font-size: 22px; font-weight: 600;")
            copy.addWidget(headline)
            body = QtWidgets.QLabel(tr("welcome.body"))
            body.setWordWrap(True)
            body.setStyleSheet("font-size: 14px;")
            copy.addWidget(body)
            self.start_button = QtWidgets.QPushButton(tr("welcome.action"))
            set_button_icon(self.start_button, "scan", 24)
            self.start_button.setObjectName("primaryButton")
            self.start_button.setMinimumHeight(46)
            self.start_button.clicked.connect(self._start)
            copy.addWidget(self.start_button)
            note = QtWidgets.QLabel(tr("welcome.note"))
            note.setWordWrap(True)
            copy.addWidget(note)
            card_layout.addLayout(copy, 1)
            centered = QtWidgets.QHBoxLayout()
            centered.addStretch(1)
            centered.addWidget(card)
            centered.addStretch(1)
            root.addLayout(centered)
            root.addStretch(2)
            apply_theme(self, current_theme_mode())

        @staticmethod
        def _start():
            import FreeCADGui as Gui
            Gui.runCommand("Scan2Sketch_Start")


    def show_welcome_page():
        """Show a stable central page without modifying FreeCAD's Start module."""
        global _page, _subwindow
        import FreeCADGui as Gui

        if _page is not None and _page.isVisible():
            _page.setFocus()
            return _page
        main = Gui.getMainWindow()
        mdi = main.findChild(QtWidgets.QMdiArea)
        _page = Scan2SketchWelcome()
        if mdi is not None:
            _subwindow = mdi.addSubWindow(_page)
            _subwindow.setWindowTitle(tr("welcome.title"))
            _subwindow.showMaximized()
        else:
            _page.setParent(main)
            _page.setWindowFlags(QtCore.Qt.Dialog)
            _page.resize(900, 620)
            _page.show()
        return _page

else:

    def show_welcome_page():
        raise RuntimeError("The Scan2Sketch welcome page requires Qt.")
