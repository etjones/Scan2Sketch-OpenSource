"""Dependency-free SVG icon system shared by all Scan2Sketch dialogs."""
from pathlib import Path

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        QtCore = QtGui = QtWidgets = None


ICON_ROOT = Path(__file__).resolve().parents[1] / "resources" / "icons"


def icon(name):
    if QtGui is None:
        return None
    path = ICON_ROOT / f"{name}.svg"
    return QtGui.QIcon(str(path)) if path.is_file() else QtGui.QIcon()


def set_button_icon(button, name, size=20):
    button.setIcon(icon(name))
    button.setIconSize(QtCore.QSize(size, size))
    return button


def apply_named_icons(owner, mapping, size=20):
    for attribute, name in mapping.items():
        button = getattr(owner, attribute, None)
        if button is not None:
            set_button_icon(button, name, size)


if QtWidgets is not None:
    class WorkflowSteps(QtWidgets.QFrame):
        """Compact, unmistakable setup/analyse/create progress banner."""
        stepActivated = QtCore.Signal(int)

        def __init__(self, labels, active=0, parent=None, enabled_steps=None):
            super().__init__(parent)
            self.setObjectName("workflowSteps")
            row = QtWidgets.QHBoxLayout(self); row.setContentsMargins(14, 10, 14, 10)
            names = ("calibrate", "scan", "sketch")
            enabled = set(range(len(labels))) if enabled_steps is None else set(enabled_steps)
            self.buttons = []
            for index, label in enumerate(labels):
                button = QtWidgets.QToolButton()
                button.setObjectName("workflowStep")
                button.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
                button.setIcon(icon(names[index]))
                button.setIconSize(QtCore.QSize(28, 28))
                button.setText(f"{index + 1} - {label}")
                button.setProperty("active", index == active)
                button.setProperty("completed", index < active)
                button.setEnabled(index in enabled)
                button.setCursor(QtCore.Qt.PointingHandCursor)
                button.clicked.connect(
                    lambda _checked=False, step=index: self.stepActivated.emit(step)
                )
                row.addWidget(button, 1)
                self.buttons.append(button)
                if index < len(labels) - 1:
                    arrow = QtWidgets.QLabel(">")
                    arrow.setObjectName("workflowArrow")
                    row.addWidget(arrow)
