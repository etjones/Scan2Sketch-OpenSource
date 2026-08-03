"""Zoomable scan canvas using the PySide abstraction shipped with FreeCAD."""

from __future__ import annotations

from pathlib import Path

from .canvas_model import build_canvas_overlays, candidate_display_state
from .theme import current_theme_mode, theme_colors
from ..i18n import tr


def preview_dimensions(width, height, maximum_dimension=4096):
    """Return a memory-safe preview size while preserving aspect ratio."""
    width, height = int(width), int(height)
    if width <= 0 or height <= 0:
        return width, height
    scale = min(1.0, float(maximum_dimension) / max(width, height))
    return (
        max(1, int(round(width * scale))),
        max(1, int(round(height * scale))),
    )

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:  # Core tests intentionally run without a system Qt install.
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        QtCore = QtGui = QtWidgets = None


if QtWidgets is not None:

    class _ClickablePathItem(QtWidgets.QGraphicsPathItem):
        def __init__(self, path, section_id, callback, context_callback=None):
            super().__init__(path)
            self._section_id = section_id
            self._callback = callback
            self._context_callback = context_callback
            self._move_callback = None
            self.setAcceptHoverEvents(True)

        def shape(self):
            """Provide a forgiving hit target without drawing a thick contour."""
            stroker = QtGui.QPainterPathStroker()
            stroker.setWidth(14.0)
            return stroker.createStroke(self.path()).united(self.path())

        def set_move_callback(self, callback):
            self._move_callback = callback
            movable = callback is not None
            self.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, movable)
            self.setCursor(
                QtCore.Qt.OpenHandCursor if movable else QtCore.Qt.ArrowCursor
            )

        def mousePressEvent(self, event):
            if self._section_id:
                section_id = self._section_id
                callback = self._callback
                movable = self._move_callback is not None
                if movable:
                    self.setCursor(QtCore.Qt.ClosedHandCursor)
                    super().mousePressEvent(event)
                    event.accept()
                    # The item is already selected. Re-emitting selection
                    # schedules a scene/editor refresh in the middle of the
                    # drag and can reset or destroy the moving Qt item.
                    return
                event.accept()
                # Selecting a proposal can refresh the scene and destroy this
                # C++ graphics item.  Run the application callback only after
                # Qt has completely returned from this mouse event.
                QtCore.QTimer.singleShot(
                    0, lambda: callback(section_id)
                )
                return
            super().mousePressEvent(event)

        def contextMenuEvent(self, event):
            if self._section_id and self._context_callback is not None:
                self._context_callback(self._section_id, event.screenPos())
                event.accept()
                return
            super().contextMenuEvent(event)

        def mouseReleaseEvent(self, event):
            if self._move_callback is not None:
                section_id = self._section_id
                callback = self._move_callback
                super().mouseReleaseEvent(event)
                center = self.mapToScene(self.path().boundingRect().center())
                x, y = center.x(), center.y()
                self.setCursor(QtCore.Qt.OpenHandCursor)
                event.accept()
                QtCore.QTimer.singleShot(
                    0, lambda: callback(section_id, x, y)
                )
                return
            super().mouseReleaseEvent(event)


    class _DraggableBoundaryHandle(QtWidgets.QGraphicsEllipseItem):
        def __init__(self, reference, endpoint, callback, preview_callback=None, parent=None):
            super().__init__(-7, -7, 14, 14, parent)
            self._reference = reference
            self._endpoint = endpoint
            self._callback = callback
            self._preview_callback = preview_callback
            self.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, True)
            self.setFlag(
                QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True
            )
            self.setFlag(QtWidgets.QGraphicsItem.ItemSendsGeometryChanges, True)
            self.setBrush(QtGui.QBrush(QtGui.QColor(255, 80, 190)))
            pen = QtGui.QPen(QtGui.QColor(255, 255, 255))
            pen.setWidthF(1.5)
            pen.setCosmetic(True)
            self.setPen(pen)
            self.setCursor(QtCore.Qt.SizeAllCursor)
            self.setZValue(90)

        def itemChange(self, change, value):
            if (
                change == QtWidgets.QGraphicsItem.ItemPositionHasChanged
                and self._preview_callback is not None
            ):
                position = self.scenePos()
                self._preview_callback(
                    self._reference, self._endpoint,
                    position.x(), position.y(),
                )
            return super().itemChange(change, value)

        def mouseReleaseEvent(self, event):
            super().mouseReleaseEvent(event)
            position = self.scenePos()
            self._callback(
                self._reference,
                self._endpoint,
                position.x(),
                position.y(),
            )


    class _CircleRadiusHandle(QtWidgets.QGraphicsEllipseItem):
        def __init__(self, reference, center, callback):
            super().__init__(-7, -7, 14, 14)
            self._reference = reference
            self._center = QtCore.QPointF(center)
            self._callback = callback
            self.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, True)
            self.setFlag(
                QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True
            )
            self.setBrush(QtGui.QBrush(QtGui.QColor(255, 255, 255)))
            pen = QtGui.QPen(QtGui.QColor(40, 120, 255))
            pen.setWidthF(2.0)
            pen.setCosmetic(True)
            self.setPen(pen)
            self.setCursor(QtCore.Qt.SizeHorCursor)
            self.setZValue(95)
            self.setToolTip(tr("primitive.resize_handle_tip"))

        def mouseReleaseEvent(self, event):
            reference = self._reference
            callback = self._callback
            super().mouseReleaseEvent(event)
            position = self.scenePos()
            radius = ((position.x() - self._center.x()) ** 2
                      + (position.y() - self._center.y()) ** 2) ** 0.5
            QtCore.QTimer.singleShot(
                0, lambda: callback(reference, radius)
            )


    class CorrectionCanvas(QtWidgets.QGraphicsView):
        sectionActivated = QtCore.Signal(str)
        imagePointPicked = QtCore.Signal(float, float)
        lassoCompleted = QtCore.Signal(object)
        guideStrokeCompleted = QtCore.Signal(object)
        guideStrokeCancelled = QtCore.Signal()
        boundaryMoved = QtCore.Signal(str, str, float, float)
        contextMenuRequested = QtCore.Signal(str, object)

        COLORS = {
            "outer": QtGui.QColor(0, 210, 70),
            "hole": QtGui.QColor(40, 120, 255),
            "error": QtGui.QColor(235, 45, 45),
            "simplified": QtGui.QColor(245, 190, 30),
            "target": QtGui.QColor(0, 210, 210),
            "proposal": QtGui.QColor(245, 190, 30),
        }
        CANDIDATE_COLORS = (
            QtGui.QColor(255, 196, 35),
            QtGui.QColor(0, 220, 210),
            QtGui.QColor(255, 92, 155),
            QtGui.QColor(145, 110, 255),
            QtGui.QColor(110, 220, 75),
            QtGui.QColor(255, 135, 55),
            QtGui.QColor(70, 155, 255),
        )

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
            # scene.clear() owns and destroys the C++ graphics objects.  Drop
            # Python wrappers immediately so a refresh never touches a stale
            # draggable handle.
            self._boundary_items = []
            self._boundary_edit_enabled = False
            self._circle_editor_items = []
            self._point_selection_enabled = False
            self._brush_operation = None
            self._brush_radius_px = 0.0
            self._brush_item = None
            self._selected_candidate_reference = None
            self._show_all_candidates = False
            self._guided_segment_candidates = None
            self._guided_active_section = None
            self._keep_proposals_visible = False
            self._recommended_circle_references = set()
            self._confidence_display = False
            self._analysis_loaded = False
            self._analysis_image_path = None
            self._original_height = 0
            self._lasso_enabled = False
            self._selection_shape = "lasso"
            self._lasso_points = []
            self._lasso_item = None
            self._guide_stroke_enabled = False
            self._guide_stroke_points = []
            self._guide_stroke_item = None
            self._boundary_items = []

        def set_theme(self, mode: str):
            self._theme_mode = mode
            self.setBackgroundBrush(QtGui.QColor(theme_colors(mode).canvas))
            self.viewport().update()

        def set_point_selection_enabled(self, enabled: bool):
            self._point_selection_enabled = bool(enabled)
            self.setCursor(QtCore.Qt.CrossCursor if enabled else QtCore.Qt.ArrowCursor)

        @property
        def image_height_px(self):
            return self._original_height

        def set_lasso_enabled(self, enabled):
            self._lasso_enabled = bool(enabled)
            if enabled:
                self._guide_stroke_enabled = False
                self._guide_stroke_points = []
            self._lasso_points = []
            if self._lasso_item is not None:
                self.scene().removeItem(self._lasso_item)
                self._lasso_item = None
            self.setCursor(
                QtCore.Qt.CrossCursor if enabled else QtCore.Qt.ArrowCursor
            )

        def set_guide_stroke_enabled(self, enabled):
            """Enable an open freehand stroke used as a material-edge prior."""
            self._guide_stroke_enabled = bool(enabled)
            if enabled:
                self._lasso_enabled = False
                self._lasso_points = []
                self._point_selection_enabled = False
                if self._lasso_item is not None:
                    self.scene().removeItem(self._lasso_item)
                    self._lasso_item = None
            self._guide_stroke_points = []
            if self._guide_stroke_item is not None:
                self.scene().removeItem(self._guide_stroke_item)
                self._guide_stroke_item = None
            self.setCursor(
                QtCore.Qt.CrossCursor if enabled else QtCore.Qt.ArrowCursor
            )

        def set_selection_shape(self, shape):
            if shape not in {"lasso", "rectangle"}:
                raise ValueError(f"Unknown selection shape: {shape}")
            self._selection_shape = shape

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

        def set_measurement_points(self, points, label_text=None):
            for item in self._measurement_items:
                self.scene().removeItem(item)
            self._measurement_items = []
            self._boundary_items = []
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
                if label_text:
                    midpoint = QtCore.QPointF(
                        (points[0][0] + points[1][0]) * 0.5,
                        (points[0][1] + points[1][1]) * 0.5,
                    )
                    label = self.scene().addSimpleText(str(label_text))
                    label.setFlag(
                        QtWidgets.QGraphicsItem.ItemIgnoresTransformations,
                        True,
                    )
                    label.setBrush(QtGui.QBrush(QtGui.QColor(255, 80, 190)))
                    label.setPos(midpoint + QtCore.QPointF(10, -28))
                    label.setZValue(41)
                    self._measurement_items.append(label)

        def set_analysis(self, image_path, result):
            preserve_view = (
                self._analysis_loaded
                and self._analysis_image_path == str(image_path)
            )
            previous_transform = self.transform() if preserve_view else None
            previous_center = (
                self.mapToScene(self.viewport().rect().center())
                if preserve_view
                else None
            )
            reader = QtGui.QImageReader(str(Path(image_path)))
            original_size = reader.size()
            if not original_size.isValid():
                raise ValueError(
                    f"Bildgröße konnte nicht gelesen werden: {image_path}"
                )
            original_width = int(original_size.width())
            original_height = int(original_size.height())
            display_original_size = result.geometry.metadata.get(
                "display_original_size_px"
            )
            if (
                display_original_size
                and len(display_original_size) == 2
            ):
                original_width = int(display_original_size[0])
                original_height = int(display_original_size[1])
            self._original_height = original_height
            preview_width, preview_height = preview_dimensions(
                int(original_size.width()), int(original_size.height())
            )
            if (
                preview_width != int(original_size.width())
                or preview_height != int(original_size.height())
            ):
                reader.setScaledSize(
                    QtCore.QSize(preview_width, preview_height)
                )
            image = reader.read()
            pixmap = QtGui.QPixmap.fromImage(image)
            if pixmap.isNull():
                details = reader.errorString()
                raise ValueError(
                    f"Bild konnte nicht geladen werden: {image_path}"
                    + (f" ({details})" if details else "")
                )
            self.scene().clear()
            self._circle_editor_items = []
            self._brush_item = None
            self._lasso_item = None
            self._lasso_points = []
            self._guide_stroke_item = None
            self._guide_stroke_points = []
            self._guide_stroke_enabled = False
            self._overlay_items = []
            self._measurement_items = []
            self._image_item = self.scene().addPixmap(pixmap)
            self._image_item.setTransform(
                QtGui.QTransform.fromScale(
                    original_width / max(1, pixmap.width()),
                    original_height / max(1, pixmap.height()),
                )
            )
            self._image_item.setZValue(0)
            overlays = build_canvas_overlays(
                result.geometry, result.diagnostics, original_height
            )
            # During guided segment review, keep only genuinely useful circle
            # proposals visible.  Previously every proposal was hidden unless
            # already selected, which made real holes look as if circle
            # detection had disappeared.  Do not include all radial edge-band
            # hypotheses: that would recreate the old cloud of dashed circles.
            self._recommended_circle_references = {
                f"proposal:{proposal['id']}"
                for proposal in result.geometry.metadata.get(
                    "primitive_proposals", []
                )
                if proposal.get("status") == "pending"
                and proposal.get("circle")
                and proposal.get("kind") == "inner_contour"
                and proposal.get("circle_plausible") is True
            }
            candidate_index = 0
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
                    path,
                    overlay.section_id,
                    self.sectionActivated.emit,
                    self.contextMenuRequested.emit,
                )
                item._is_candidate_overlay = overlay.kind == "proposal"
                if overlay.kind == "proposal":
                    item._candidate_index = candidate_index
                    candidate_index += 1
                    color = self.CANDIDATE_COLORS[
                        item._candidate_index % len(self.CANDIDATE_COLORS)
                    ]
                else:
                    item._candidate_index = None
                    color = self.COLORS[overlay.kind]
                pen = QtGui.QPen(color)
                pen.setWidthF(4.0 if overlay.kind == "error" else 2.5)
                pen.setCosmetic(True)
                item.setPen(pen)
                # A detected contour linked to a primitive proposal is the
                # user's stable click target.  Keep it above smart-segment
                # candidates; otherwise the visible hole/circle appears
                # clickable while an invisible segment intercepts the event.
                if (
                    overlay.section_id
                    and overlay.section_id.startswith("proposal:")
                    and overlay.kind != "proposal"
                ):
                    item.setZValue(65)
                else:
                    item.setZValue(
                        20 if overlay.kind in {"error", "proposal"} else 10
                    )
                item.setToolTip(overlay.tooltip)
                item._uncertainty_mm = overlay.uncertainty_mm
                self.scene().addItem(item)
                self._overlay_items.append(item)
            self._apply_candidate_display()
            self.scene().setSceneRect(
                0.0, 0.0, float(original_width), float(original_height)
            )
            if self._brush_operation is not None:
                self.set_brush_preview(self._brush_operation, self._brush_radius_px)
            self._analysis_loaded = True
            self._analysis_image_path = str(image_path)
            if preserve_view and previous_transform is not None:
                self.setTransform(previous_transform)
                self.centerOn(previous_center)
            else:
                self.fit_object()

        def set_candidate_display(self, reference=None, show_all=False):
            self._selected_candidate_reference = reference
            self._show_all_candidates = bool(show_all)
            self._apply_candidate_display()

        def set_confidence_display(self, enabled=False):
            self._confidence_display = bool(enabled)
            self._apply_candidate_display()

        @staticmethod
        def _confidence_color(uncertainty_mm):
            if uncertainty_mm is None:
                return QtGui.QColor(245, 190, 30)
            if float(uncertainty_mm) <= 0.05:
                return QtGui.QColor(35, 205, 95)
            if float(uncertainty_mm) <= 0.12:
                return QtGui.QColor(245, 190, 30)
            return QtGui.QColor(235, 65, 65)

        def set_guided_segments(self, selected_candidates=None, active_section=None):
            """Show one stable, colour-coded candidate for every segment."""
            self._guided_segment_candidates = (
                dict(selected_candidates) if selected_candidates else None
            )
            self._guided_active_section = active_section
            self._apply_candidate_display()

        def set_proposals_persistent(self, enabled=False):
            """Keep hole/primitive proposals visible during segment editing."""
            self._keep_proposals_visible = bool(enabled)
            self._apply_candidate_display()

        def set_boundary_edit_enabled(self, enabled=False):
            """Show junction handles only during an explicit boundary edit."""
            self._boundary_edit_enabled = bool(enabled)
            self._apply_candidate_display()

        def set_circle_editor(
            self, reference=None, moved_callback=None, resized_callback=None,
            diameter_mm=None,
        ):
            """Make only the selected circular proposal draggable/resizable."""
            for editor_item in self._circle_editor_items:
                try:
                    if editor_item.scene() is self.scene():
                        self.scene().removeItem(editor_item)
                except RuntimeError:
                    # scene.clear() may already have destroyed the wrapped
                    # C++ object during a preceding selection refresh.
                    pass
            self._circle_editor_items = []
            matching_items = [
                item for item in self._overlay_items
                if getattr(item, "_section_id", None) == reference
            ]
            editable_item = next(
                (
                    item for item in matching_items
                    if getattr(item, "_is_candidate_overlay", False)
                ),
                matching_items[0] if matching_items else None,
            )
            for item in self._overlay_items:
                item_reference = getattr(item, "_section_id", None)
                item.setBrush(QtGui.QBrush(QtCore.Qt.NoBrush))
                item.set_move_callback(
                    moved_callback if item is editable_item else None
                )
                if item is not editable_item:
                    continue
                fill = QtGui.QColor(40, 120, 255, 48)
                item.setBrush(QtGui.QBrush(fill))
                bounds = item.path().boundingRect()
                center = item.mapToScene(bounds.center())
                edge = item.mapToScene(QtCore.QPointF(bounds.right(), bounds.center().y()))
                if resized_callback is not None:
                    handle = _CircleRadiusHandle(reference, center, resized_callback)
                    handle.setPos(edge)
                    self.scene().addItem(handle)
                    self._circle_editor_items.append(handle)
                if diameter_mm is not None:
                    label = QtWidgets.QGraphicsSimpleTextItem(
                        tr("primitive.live_diameter", diameter=float(diameter_mm))
                    )
                    label.setFlag(
                        QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True
                    )
                    label.setBrush(QtGui.QBrush(QtGui.QColor(40, 120, 255)))
                    label.setPos(item.mapToScene(bounds.bottomLeft()))
                    label.setZValue(96)
                    self.scene().addItem(label)
                    self._circle_editor_items.append(label)

        def _apply_candidate_display(self):
            for handle in self._boundary_items:
                try:
                    if handle.scene() is self.scene():
                        self.scene().removeItem(handle)
                except RuntimeError:
                    # The scene can already have deleted the wrapped C++ item
                    # during a full image refresh.
                    pass
            self._boundary_items = []
            selected_item = None
            for item in self._overlay_items:
                reference = getattr(item, "_section_id", None)
                if (
                    not getattr(item, "_is_candidate_overlay", False)
                    or not reference
                    or not reference.startswith(("proposal:", "segment:"))
                ):
                    continue
                if (
                    reference.startswith("proposal:")
                    and self._keep_proposals_visible
                ):
                    # Never draw every radial hypothesis at once: that turns
                    # the canvas into a cloud of unrelated dashed circles.
                    # The detected contour itself remains clickable and the
                    # corresponding proposal appears only after selection.
                    selected = reference == self._selected_candidate_reference
                    item.setVisible(
                        selected
                        or reference in self._recommended_circle_references
                    )
                    pen = QtGui.QPen(self.COLORS["hole"])
                    pen.setCosmetic(True)
                    pen.setWidthF(2.5)
                    pen.setStyle(QtCore.Qt.DashLine)
                    item.setPen(pen)
                    item.setOpacity(1.0)
                    # Primitive decisions take precedence over lower-level
                    # segment editing. Keep circles clickable even when many
                    # smart-segment overlays cross the same contour.
                    item.setZValue(80 if selected else 32)
                    continue
                if (
                    reference.startswith("segment:")
                    and self._guided_segment_candidates is not None
                ):
                    _prefix, section_id, candidate_id = reference.split(":", 2)
                    visible = self._guided_segment_candidates.get(section_id) == candidate_id
                    item.setVisible(visible)
                    section_ids = list(self._guided_segment_candidates)
                    color_index = section_ids.index(section_id) if section_id in section_ids else 0
                    pen = QtGui.QPen(
                        self._confidence_color(getattr(item, "_uncertainty_mm", None))
                        if self._confidence_display else
                        self.CANDIDATE_COLORS[color_index % len(self.CANDIDATE_COLORS)]
                    )
                    pen.setCosmetic(True)
                    pen.setWidthF(5.0 if section_id == self._guided_active_section else 3.0)
                    item.setPen(pen)
                    item.setOpacity(1.0 if section_id == self._guided_active_section else 0.78)
                    item.setZValue(35 if section_id == self._guided_active_section else 24)
                    if visible and section_id == self._guided_active_section:
                        selected_item = item
                        self._selected_candidate_reference = reference
                    continue
                state = candidate_display_state(
                    reference,
                    self._selected_candidate_reference,
                    self._show_all_candidates,
                )
                selected = state["selected"]
                item.setVisible(
                    state["visible"]
                    or reference in self._recommended_circle_references
                )
                index = getattr(item, "_candidate_index", 0) or 0
                color = (
                    self._confidence_color(getattr(item, "_uncertainty_mm", None))
                    if self._confidence_display else
                    self.CANDIDATE_COLORS[index % len(self.CANDIDATE_COLORS)]
                )
                pen = QtGui.QPen(color)
                pen.setCosmetic(True)
                pen.setWidthF(state["line_width"])
                pen.setStyle(
                    QtCore.Qt.DashLine if state["dashed"] else QtCore.Qt.SolidLine
                )
                item.setPen(pen)
                item.setOpacity(state["opacity"])
                item.setZValue(
                    80 if selected and reference.startswith("proposal:")
                    else 30 if selected else 19
                )
                if selected and reference.startswith("segment:"):
                    selected_item = item
            if selected_item is not None and self._boundary_edit_enabled:
                path = selected_item.path()
                for endpoint, percentage in (("start", 0.0), ("end", 1.0)):
                    handle = _DraggableBoundaryHandle(
                        self._selected_candidate_reference,
                        endpoint,
                        self.boundaryMoved.emit,
                        self._preview_boundary_position,
                    )
                    handle.setPos(path.pointAtPercent(percentage))
                    self.scene().addItem(handle)
                    self._boundary_items.append(handle)

        def _preview_boundary_position(self, reference, endpoint, x, y):
            """Update the selected overlay continuously while a handle moves."""
            item = next(
                (
                    overlay for overlay in self._overlay_items
                    if getattr(overlay, "_section_id", None) == reference
                ),
                None,
            )
            if item is None:
                return
            path = item.path()
            index = 0 if endpoint == "start" else path.elementCount() - 1
            if index >= 0:
                path.setElementPositionAt(index, float(x), float(y))
                item.setPath(path)

        def fit_image(self):
            if self._image_item is not None:
                self.fitInView(
                    self._image_item.sceneBoundingRect(),
                    QtCore.Qt.KeepAspectRatio,
                )

        def fit_object(self):
            """Frame the detected part instead of the complete scanner bed."""
            visible_items = [
                item
                for item in self._overlay_items
                if item.isVisible()
                and not str(getattr(item, "_section_id", "")).startswith(
                    "segment:"
                )
            ]
            if not visible_items:
                self.fit_image()
                return False
            bounds = visible_items[0].sceneBoundingRect()
            for item in visible_items[1:]:
                bounds = bounds.united(item.sceneBoundingRect())
            if bounds.width() <= 0 or bounds.height() <= 0:
                self.fit_image()
                return False
            padding = max(bounds.width(), bounds.height()) * 0.12
            bounds.adjust(-padding, -padding, padding, padding)
            self.fitInView(bounds, QtCore.Qt.KeepAspectRatio)
            return True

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

        def keyPressEvent(self, event):
            if event.key() == QtCore.Qt.Key_Escape and self._guide_stroke_enabled:
                self.set_guide_stroke_enabled(False)
                self.guideStrokeCancelled.emit()
                event.accept()
                return
            super().keyPressEvent(event)

        def mousePressEvent(self, event):
            if event.button() == QtCore.Qt.LeftButton and self._guide_stroke_enabled:
                position = event.position() if hasattr(event, "position") else event.pos()
                point = self.mapToScene(
                    position.toPoint() if hasattr(position, "toPoint") else position
                )
                self._guide_stroke_points = [point]
                path = QtGui.QPainterPath(point)
                pen = QtGui.QPen(QtGui.QColor(0, 230, 220))
                pen.setWidthF(4.0)
                pen.setCosmetic(True)
                self._guide_stroke_item = self.scene().addPath(path, pen)
                self._guide_stroke_item.setZValue(95)
                event.accept()
                return
            if event.button() == QtCore.Qt.LeftButton and self._lasso_enabled:
                position = event.position() if hasattr(event, "position") else event.pos()
                point = self.mapToScene(
                    position.toPoint() if hasattr(position, "toPoint") else position
                )
                self._lasso_points = [point]
                path = QtGui.QPainterPath(point)
                pen = QtGui.QPen(QtGui.QColor(255, 90, 190))
                pen.setWidthF(2.5)
                pen.setCosmetic(True)
                pen.setStyle(QtCore.Qt.DashLine)
                self._lasso_item = self.scene().addPath(path, pen)
                self._lasso_item.setZValue(80)
                event.accept()
                return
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
            if (
                self._guide_stroke_enabled
                and self._guide_stroke_points
                and self._guide_stroke_item is not None
            ):
                position = event.position() if hasattr(event, "position") else event.pos()
                point = self.mapToScene(
                    position.toPoint() if hasattr(position, "toPoint") else position
                )
                if QtCore.QLineF(self._guide_stroke_points[-1], point).length() >= 1.5:
                    self._guide_stroke_points.append(point)
                    path = QtGui.QPainterPath(self._guide_stroke_points[0])
                    for selected in self._guide_stroke_points[1:]:
                        path.lineTo(selected)
                    self._guide_stroke_item.setPath(path)
                event.accept()
                return
            if self._lasso_enabled and self._lasso_points and self._lasso_item is not None:
                position = event.position() if hasattr(event, "position") else event.pos()
                point = self.mapToScene(
                    position.toPoint() if hasattr(position, "toPoint") else position
                )
                if self._selection_shape == "rectangle":
                    start = self._lasso_points[0]
                    self._lasso_points = [
                        start,
                        QtCore.QPointF(point.x(), start.y()),
                        point,
                        QtCore.QPointF(start.x(), point.y()),
                    ]
                    path = QtGui.QPainterPath(self._lasso_points[0])
                    for selected in self._lasso_points[1:]:
                        path.lineTo(selected)
                    path.closeSubpath()
                    self._lasso_item.setPath(path)
                elif QtCore.QLineF(self._lasso_points[-1], point).length() >= 2.0:
                    self._lasso_points.append(point)
                    path = QtGui.QPainterPath(self._lasso_points[0])
                    for selected in self._lasso_points[1:]:
                        path.lineTo(selected)
                    self._lasso_item.setPath(path)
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
            if (
                event.button() == QtCore.Qt.LeftButton
                and self._guide_stroke_enabled
                and self._guide_stroke_points
            ):
                points = [
                    (point.x(), point.y()) for point in self._guide_stroke_points
                ]
                self._guide_stroke_enabled = False
                self._guide_stroke_points = []
                self.unsetCursor()
                if len(points) >= 2:
                    self.guideStrokeCompleted.emit(points)
                else:
                    self.guideStrokeCancelled.emit()
                event.accept()
                return
            if (
                event.button() == QtCore.Qt.LeftButton
                and self._lasso_enabled
                and self._lasso_points
            ):
                if len(self._lasso_points) >= 3:
                    path = self._lasso_item.path()
                    path.closeSubpath()
                    self._lasso_item.setPath(path)
                    self.lassoCompleted.emit([
                        (point.x(), point.y()) for point in self._lasso_points
                    ])
                else:
                    self._lasso_points = []
                event.accept()
                return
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
