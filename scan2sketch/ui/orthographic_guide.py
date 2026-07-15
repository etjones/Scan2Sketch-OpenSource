"""Accessible visual explanation of the three orthographic scan planes."""

from __future__ import annotations

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        QtCore = QtGui = QtWidgets = None

from .theme import theme_colors
from ..i18n import tr


if QtWidgets is not None:

    class OrthographicCubeGuide(QtWidgets.QWidget):
        """Theme-aware cube diagram; no SVG or external runtime dependency."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self._theme_mode = "freecad"
            self.setMinimumSize(280, 205)
            self.setAccessibleName(tr("ortho.accessible"))
            self.setToolTip(tr("ortho.tooltip"))

        def set_theme(self, mode):
            self._theme_mode = str(mode)
            self.update()

        @staticmethod
        def _polygon(*points):
            return QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points])

        def paintEvent(self, _event):
            colors = theme_colors(self._theme_mode)
            painter = QtGui.QPainter(self)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            sx = self.width() / 280.0
            sy = self.height() / 205.0
            painter.scale(sx, sy)
            edge = QtGui.QColor(colors.text)
            edge.setAlpha(210)
            faces = {
                "xy": QtGui.QColor("#38bdf8"),
                "xz": QtGui.QColor("#a78bfa"),
                "yz": QtGui.QColor("#34d399"),
            }
            for color in faces.values():
                color.setAlpha(105)
            top = self._polygon((75, 63), (145, 35), (211, 70), (140, 100))
            front = self._polygon((75, 63), (140, 100), (140, 167), (75, 127))
            side = self._polygon((140, 100), (211, 70), (211, 137), (140, 167))
            painter.setPen(QtGui.QPen(edge, 2.0))
            for polygon, color in ((top, faces["xy"]), (front, faces["xz"]), (side, faces["yz"])):
                painter.setBrush(color)
                painter.drawPolygon(polygon)
            font = painter.font()
            font.setBold(True)
            font.setPointSizeF(10)
            painter.setFont(font)
            painter.setPen(edge)
            painter.drawText(QtCore.QPointF(137, 69), "XY")
            painter.drawText(QtCore.QPointF(99, 125), "XZ")
            painter.drawText(QtCore.QPointF(171, 123), "YZ")
            origin = QtCore.QPointF(75, 167)
            axes = ((QtCore.QPointF(137, 181), "X", "#38bdf8"),
                    (QtCore.QPointF(38, 184), "Y", "#34d399"),
                    (QtCore.QPointF(75, 105), "Z", "#a78bfa"))
            for end, label, color in axes:
                pen = QtGui.QPen(QtGui.QColor(color), 3.0)
                painter.setPen(pen)
                painter.drawLine(origin, end)
                direction = end - origin
                length = max(1.0, (direction.x() ** 2 + direction.y() ** 2) ** 0.5)
                ux, uy = direction.x() / length, direction.y() / length
                left = QtCore.QPointF(end.x() - 8 * ux + 4 * uy, end.y() - 8 * uy - 4 * ux)
                right = QtCore.QPointF(end.x() - 8 * ux - 4 * uy, end.y() - 8 * uy + 4 * ux)
                painter.setBrush(QtGui.QColor(color))
                painter.drawPolygon(QtGui.QPolygonF([end, left, right]))
                painter.setPen(edge)
                painter.drawText(end + QtCore.QPointF(4, -3), label)
            painter.end()


    class OrthographicScanGuide(QtWidgets.QGroupBox):
        def __init__(self, parent=None):
            super().__init__(tr("ortho.group"), parent)
            self.setCheckable(True)
            self.setChecked(True)
            root = QtWidgets.QHBoxLayout(self)
            self.diagram = OrthographicCubeGuide()
            root.addWidget(self.diagram, 1)
            self.explanation_panel = QtWidgets.QWidget()
            self.explanation_panel.setMinimumWidth(380)
            explanation = QtWidgets.QVBoxLayout(self.explanation_panel)
            self._text_labels = []
            title = QtWidgets.QLabel(tr("ortho.title"))
            title.setStyleSheet("font-weight: 600;")
            explanation.addWidget(title)
            self._text_labels.append(title)
            for text in (
                tr("ortho.xy"), tr("ortho.xz"), tr("ortho.yz"),
            ):
                label = QtWidgets.QLabel(text)
                label.setWordWrap(True)
                explanation.addWidget(label)
                self._text_labels.append(label)
            warning = QtWidgets.QLabel(
                tr("ortho.warning")
            )
            warning.setWordWrap(True)
            warning.setObjectName("orthographicWarning")
            explanation.addWidget(warning)
            self._text_labels.append(warning)
            status = QtWidgets.QLabel(
                tr("ortho.status")
            )
            status.setWordWrap(True)
            status.setStyleSheet("font-style: italic;")
            explanation.addWidget(status)
            self._text_labels.append(status)
            explanation.addStretch(1)
            root.addWidget(self.explanation_panel, 2)
            self.toggled.connect(self._update_content)
            self._update_content(True)

        def _update_content(self, visible):
            self.diagram.setVisible(bool(visible))
            self.explanation_panel.setVisible(bool(visible))
            self.setMaximumHeight(16777215 if visible else 34)

        def set_theme(self, mode):
            self.diagram.set_theme(mode)
            colors = theme_colors(str(mode))
            for label in self._text_labels:
                label.setStyleSheet(
                    label.styleSheet()
                    + f"; color: {colors.text}; background: transparent;"
                )

else:

    class OrthographicCubeGuide:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("Die Ebenengrafik benötigt Qt.")

    class OrthographicScanGuide(OrthographicCubeGuide):
        pass
