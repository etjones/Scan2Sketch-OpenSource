"""Zoomable scan canvas using the PySide abstraction shipped with FreeCAD."""

from __future__ import annotations

from pathlib import Path

from .canvas_model import build_canvas_overlays
from .theme import current_theme_mode, theme_colors

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:  # Core tests intentionally run without a system Qt install.
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        QtCore = QtGui = QtWidgets = None


if QtWidgets is not None:

    class _ClickablePathItem(QtWidgets.QGraphicsPathItem):
        def __init__(self, path, section_id, callback):
            super().__init__(path)
            self._section_id = section_id
            self._callback = callback
            self.setAcceptHoverEvents(True)

        def mousePressEvent(self, event):
            if self._section_id:
                self._callback(self._section_id)
                event.accept()
                return
            super().mousePressEvent(event)


    class CorrectionCanvas(QtWidgets.QGraphicsView):
        sectionActivated = QtCore.Signal(str)
        imagePointPicked = QtCore.Signal(float, float)

        COLORS = {
            "outer": QtGui.QColor(0, 210, 70),
            "hole": QtGui.QColor(40, 120, 255),
            "error": QtGui.QColor(235, 45, 45),
            "simplified": QtGui.QColor(245, 190, 30),
            "target": QtGui.QColor(0, 210, 210),
            "proposal": QtGui.QColor(245, 190, 30),
        }

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setScene(QtWidgets.QGraphicsScene(self))
            self.setRenderHints(
                QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform
            )
            self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
            self.setResizeAnchor(QtWidgets.QGraphicsView.AnchorViewCenter)
            self.set_theme(current_theme_mode())
            self._panning = False
            self._pan_position = None
            self._image_item = None
            self._overlay_items = []
            self._measurement_items = []
            self._point_selection_enabled = False
            self._brush_operation = None
            self._brush_radius_px = 0.0
            self._brush_item = None

        def set_theme(self, mode: str):
            self._theme_mode = mode
            self.setBackgroundBrush(QtGui.QColor(theme_colors(mode).canvas))
            self.viewport().update()

        def set_point_selection_enabled(self, enabled: bool):
            self._point_selection_enabled = bool(enabled)
            self.setCursor(QtCore.Qt.CrossCursor if enabled else QtCore.Qt.ArrowCursor)

        def set_brush_preview(self, operation=None, radius_px=0.0):
            self._brush_operation = operation if operation in {"add", "remove"} else None
            self._brush_radius_px = max(0.0, float(radius_px))
            if self._brush_item is not None:
                self.scene().removeItem(self._brush_item)
                self._brush_item = None
            if self._brush_operation is None or self._brush_radius_px <= 0:
                return
            color = (
                QtGui.QColor(0, 220, 150, 220)
                if self._brush_operation == "add"
                else QtGui.QColor(255, 75, 90, 230)
            )
            pen = QtGui.QPen(color)
            pen.setWidthF(2.0)
            pen.setCosmetic(True)
            pen.setStyle(QtCore.Qt.DashLine)
            radius = self._brush_radius_px
            self._brush_item = self.scene().addEllipse(
                -radius, -radius, 2 * radius, 2 * radius, pen
            )
            self._brush_item.setZValue(50)
            self._brush_item.setVisible(False)

        def set_measurement_points(self, points):
            for item in self._measurement_items:
                self.scene().removeItem(item)
            self._measurement_items = []
            pen = QtGui.QPen(QtGui.QColor(255, 80, 190))
            pen.setWidthF(2.5)
            pen.setCosmetic(True)
            for x_px, y_px in points:
                marker = self.scene().addEllipse(x_px - 7, y_px - 7, 14, 14, pen)
                marker.setZValue(40)
                self._measurement_items.append(marker)
            if len(points) == 2:
                line = self.scene().addLine(
                    points[0][0], points[0][1], points[1][0], points[1][1], pen
                )
                line.setZValue(39)
                self._measurement_items.append(line)

        def set_analysis(self, image_path, result):
            pixmap = QtGui.QPixmap(str(Path(image_path)))
            if pixmap.isNull():
                raise ValueError(f"Bild konnte nicht geladen werden: {image_path}")
            self.scene().clear()
            self._brush_item = None
            self._overlay_items = []
            self._measurement_items = []
            self._image_item = self.scene().addPixmap(pixmap)
            self._image_item.setZValue(0)
            overlays = build_canvas_overlays(
                result.geometry, result.diagnostics, pixmap.height()
            )
            for overlay in overlays:
                if len(overlay.points_px) < 2:
                    continue
                path = QtGui.QPainterPath()
                path.moveTo(*overlay.points_px[0])
                for point in overlay.points_px[1:]:
                    path.lineTo(*point)
                if overlay.closed:
                    path.closeSubpath()
                item = _ClickablePathItem(
                    path, overlay.section_id, self.sectionActivated.emit
                )
                pen = QtGui.QPen(self.COLORS[overlay.kind])
                pen.setWidthF(4.0 if overlay.kind == "error" else 2.5)
                pen.setCosmetic(True)
                item.setPen(pen)
                item.setZValue(20 if overlay.kind in {"error", "proposal"} else 10)
                item.setToolTip(overlay.tooltip)
                self.scene().addItem(item)
                self._overlay_items.append(item)
            self.scene().setSceneRect(pixmap.rect())
            if self._brush_operation is not None:
                self.set_brush_preview(self._brush_operation, self._brush_radius_px)
            self.fit_image()

        def fit_image(self):
            if self._image_item is not None:
                self.fitInView(self._image_item.boundingRect(), QtCore.Qt.KeepAspectRatio)

        def focus_section(self, section_id: str):
            for item in self._overlay_items:
                if getattr(item, "_section_id", None) == section_id:
                    self.centerOn(item.boundingRect().center())
                    return True
            return False

        def wheelEvent(self, event):
            factor = 1.20 if event.angleDelta().y() > 0 else 1.0 / 1.20
            self.scale(factor, factor)
            event.accept()

        def mousePressEvent(self, event):
            if event.button() == QtCore.Qt.LeftButton and self._point_selection_enabled:
                position = event.position() if hasattr(event, "position") else event.pos()
                scene_point = self.mapToScene(position.toPoint() if hasattr(position, "toPoint") else position)
                self.imagePointPicked.emit(scene_point.x(), scene_point.y())
                event.accept()
                return
            if event.button() == QtCore.Qt.MiddleButton:
                self._panning = True
                self._pan_position = event.position() if hasattr(event, "position") else event.pos()
                self.setCursor(QtCore.Qt.ClosedHandCursor)
                event.accept()
                return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if self._panning:
                position = event.position() if hasattr(event, "position") else event.pos()
                delta = position - self._pan_position
                self._pan_position = position
                self.horizontalScrollBar().setValue(
                    self.horizontalScrollBar().value() - int(delta.x())
                )
                self.verticalScrollBar().setValue(
                    self.verticalScrollBar().value() - int(delta.y())
                )
                event.accept()
                return
            if self._brush_item is not None:
                position = event.position() if hasattr(event, "position") else event.pos()
                scene_point = self.mapToScene(
                    position.toPoint() if hasattr(position, "toPoint") else position
                )
                self._brush_item.setPos(scene_point)
                self._brush_item.setVisible(
                    self.sceneRect().contains(scene_point)
                )
            super().mouseMoveEvent(event)

        def leaveEvent(self, event):
            if self._brush_item is not None:
                self._brush_item.setVisible(False)
            super().leaveEvent(event)

        def mouseReleaseEvent(self, event):
            if event.button() == QtCore.Qt.MiddleButton and self._panning:
                self._panning = False
                self._pan_position = None
                self.unsetCursor()
                event.accept()
                return
            super().mouseReleaseEvent(event)

else:

    class CorrectionCanvas:
        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "CorrectionCanvas benötigt die von FreeCAD bereitgestellte PySide-Umgebung."
            )
