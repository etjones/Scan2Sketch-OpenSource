"""First complete, document-independent correction dialog composition."""

from __future__ import annotations

from types import SimpleNamespace
import math

from ..core.calibration import Calibration
from ..core.correction_session import CorrectionSession
from ..core.offset import offset_scan_geometry
from .canvas import CorrectionCanvas
from .error_list import CorrectionErrorList
from .primitive_review import PrimitiveReviewPanel
from .theme import THEME_LABELS, apply_theme, current_theme_mode
from .background_analysis import run_with_progress
from ..i18n import localize_error, tr

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        QtCore = QtWidgets = None


if QtWidgets is not None:

    class CorrectionDialog(QtWidgets.QDialog):
        geometryAccepted = QtCore.Signal(object)

        def __init__(
            self,
            image_path,
            result,
            parent=None,
            theme_mode=None,
            reanalyze=None,
            cancel_reanalysis=None,
            xy_allowance_mm=0.0,
        ):
            super().__init__(parent)
            self.setWindowTitle(tr("correction.title"))
            self.resize(1180, 720)
            self._image_path = image_path
            self._diagnostics = result.diagnostics
            self._reanalyze = reanalyze
            self._cancel_reanalysis = cancel_reanalysis
            self._mask_edits = []
            self._selection_point_px = result.geometry.metadata.get(
                "selection_point_px"
            )
            self._xy_allowance_mm = float(xy_allowance_mm)
            self.session = CorrectionSession(result.geometry)

            root = QtWidgets.QVBoxLayout(self)
            content = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
            self.canvas = CorrectionCanvas()
            content.addWidget(self.canvas)
            sidebar = QtWidgets.QWidget()
            sidebar_layout = QtWidgets.QVBoxLayout(sidebar)
            sidebar_layout.addWidget(QtWidgets.QLabel(tr("correction.checks")))
            self.error_list = CorrectionErrorList()
            sidebar_layout.addWidget(self.error_list, 1)
            self.primitive_review = PrimitiveReviewPanel()
            sidebar_layout.addWidget(self.primitive_review)
            content.addWidget(sidebar)
            content.setStretchFactor(0, 4)
            content.setStretchFactor(1, 1)
            root.addWidget(content, 1)

            footer = QtWidgets.QHBoxLayout()
            footer.addWidget(QtWidgets.QLabel(tr("start.appearance")))
            self.theme = QtWidgets.QComboBox()
            for label, value in THEME_LABELS:
                self.theme.addItem(label, value)
            selected_theme = self.theme.findData(theme_mode or current_theme_mode())
            self.theme.setCurrentIndex(max(0, selected_theme))
            self.theme.setToolTip(tr("correction.appearance_tip"))
            footer.addWidget(self.theme)
            self.status = QtWidgets.QLabel("")
            footer.addWidget(self.status, 1)
            self.validate_button = QtWidgets.QPushButton(tr("correction.validate"))
            self.calibrate_button = QtWidgets.QPushButton(tr("correction.calibrate"))
            self.calibrate_button.setCheckable(True)
            self.line_button = QtWidgets.QPushButton(tr("correction.line"))
            self.line_button.setCheckable(True)
            self.smooth_button = QtWidgets.QPushButton(tr("correction.smooth"))
            self.smooth_limit = QtWidgets.QDoubleSpinBox()
            self.smooth_limit.setRange(0.02, 2.0)
            self.smooth_limit.setDecimals(2)
            self.smooth_limit.setSingleStep(0.05)
            self.smooth_limit.setValue(0.25)
            self.smooth_limit.setSuffix(" mm max.")
            self.smooth_limit.setToolTip(
                tr("correction.smooth_tip")
            )
            self.select_outer_button = QtWidgets.QPushButton(tr("correction.select_outer"))
            self.select_outer_button.setCheckable(True)
            self.remove_button = QtWidgets.QPushButton(tr("correction.remove"))
            self.remove_button.setCheckable(True)
            self.add_button = QtWidgets.QPushButton(tr("correction.add"))
            self.add_button.setCheckable(True)
            self.brush_radius = QtWidgets.QDoubleSpinBox()
            self.brush_radius.setRange(0.05, 50.0)
            self.brush_radius.setValue(1.0)
            self.brush_radius.setDecimals(2)
            self.brush_radius.setSuffix(" mm")
            self.brush_radius.setToolTip(tr("correction.brush_tip"))
            self.mask_undo_button = QtWidgets.QPushButton(tr("correction.mask_undo"))
            self.mask_undo_button.setEnabled(False)
            tools_group = QtWidgets.QGroupBox(tr("correction.tools"))
            tools_layout = QtWidgets.QGridLayout(tools_group)
            tools_layout.addWidget(self.select_outer_button, 0, 0, 1, 2)
            tools_layout.addWidget(self.calibrate_button, 1, 0, 1, 2)
            tools_layout.addWidget(self.line_button, 2, 0, 1, 2)
            tools_layout.addWidget(self.smooth_button, 3, 0)
            tools_layout.addWidget(self.smooth_limit, 3, 1)
            tools_layout.addWidget(self.remove_button, 4, 0)
            tools_layout.addWidget(self.add_button, 4, 1)
            tools_layout.addWidget(QtWidgets.QLabel(tr("correction.brush")), 5, 0)
            tools_layout.addWidget(self.brush_radius, 5, 1)
            tools_layout.addWidget(self.mask_undo_button, 6, 0, 1, 2)
            sidebar_layout.insertWidget(1, tools_group)
            self.cancel_button = QtWidgets.QPushButton(tr("common.cancel"))
            self.create_button = QtWidgets.QPushButton(tr("correction.create"))
            self.create_button.setObjectName("primaryButton")
            footer.addWidget(self.validate_button)
            footer.addWidget(self.cancel_button)
            footer.addWidget(self.create_button)
            root.addLayout(footer)

            self.error_list.sectionActivated.connect(self.canvas.focus_section)
            self.error_list.sectionActivated.connect(
                self.primitive_review.select_reference
            )
            self.primitive_review.geometryChanged.connect(self._geometry_changed)
            self.validate_button.clicked.connect(self.validate_geometry)
            self.calibrate_button.toggled.connect(self._set_calibration_selection)
            self.select_outer_button.toggled.connect(self._set_outer_selection)
            self.line_button.toggled.connect(self._set_line_selection)
            self.smooth_button.clicked.connect(self._smooth_outer_contour)
            self.remove_button.toggled.connect(
                lambda enabled: self._set_mask_tool("remove", enabled)
            )
            self.add_button.toggled.connect(
                lambda enabled: self._set_mask_tool("add", enabled)
            )
            self.mask_undo_button.clicked.connect(self._undo_mask_edit)
            self.brush_radius.valueChanged.connect(self._update_brush_preview)
            self.canvas.imagePointPicked.connect(self._line_point_picked)
            self.canvas.imagePointPicked.connect(self._calibration_point_picked)
            self.canvas.imagePointPicked.connect(self._mask_point_picked)
            self.canvas.imagePointPicked.connect(self._outer_selection_point_picked)
            self.cancel_button.clicked.connect(self.reject)
            self.create_button.clicked.connect(self.accept_geometry)
            self.theme.currentIndexChanged.connect(self._theme_changed)
            self.primitive_review.set_session(self.session)
            self._line_points = []
            self._calibration_points = []
            self._theme_changed()
            self._refresh()

        def _theme_changed(self):
            mode = str(self.theme.currentData())
            apply_theme(self, mode)
            self.canvas.set_theme(mode)

        @property
        def geometry(self):
            return self.session.geometry

        @property
        def output_geometry(self):
            return offset_scan_geometry(self.session.geometry, self._xy_allowance_mm)

        def _result(self):
            return SimpleNamespace(
                geometry=self.output_geometry, diagnostics=self._diagnostics
            )

        def _refresh(self):
            self.canvas.set_analysis(self._image_path, self._result())
            self.error_list.set_diagnostics(self._diagnostics)
            self.error_list.add_primitive_proposals(self.session.geometry)
            self.validate_geometry()

        def _geometry_changed(self, _geometry):
            self._refresh()

        def _smooth_outer_contour(self):
            if not self.session.geometry.outer_loops:
                self.status.setText(tr("correction.no_smooth"))
                return
            try:
                details = self.session.smooth_outer_loop(
                    0,
                    maximum_displacement_mm=float(self.smooth_limit.value()),
                )
            except (ValueError, IndexError) as exc:
                self.status.setText(tr("correction.smooth_rejected", error=localize_error(exc)))
                return
            self.primitive_review.set_session(self.session)
            self._refresh()
            self.status.setText(tr("correction.smoothed", rms=details["rms_displacement_mm"], maximum=details["maximum_displacement_mm"]))

        def _set_line_selection(self, enabled):
            if enabled and self.calibrate_button.isChecked():
                self.calibrate_button.setChecked(False)
            if enabled:
                self.remove_button.setChecked(False)
                self.add_button.setChecked(False)
                self.select_outer_button.setChecked(False)
            self._line_points = []
            self.canvas.set_point_selection_enabled(enabled)
            if enabled:
                self.status.setText(tr("correction.first_line"))
            else:
                self.validate_geometry()

        def _set_calibration_selection(self, enabled):
            if enabled and self.line_button.isChecked():
                self.line_button.setChecked(False)
            if enabled:
                self.remove_button.setChecked(False)
                self.add_button.setChecked(False)
                self.select_outer_button.setChecked(False)
            self._calibration_points = []
            self.canvas.set_measurement_points([])
            self.canvas.set_point_selection_enabled(enabled)
            if enabled:
                self.status.setText(tr("correction.first_cal"))
            else:
                self.validate_geometry()

        def _calibration_point_picked(self, x_px, y_px):
            if not self.calibrate_button.isChecked():
                return
            self._calibration_points.append((float(x_px), float(y_px)))
            self.canvas.set_measurement_points(self._calibration_points)
            if len(self._calibration_points) == 1:
                self.status.setText(tr("correction.second_cal"))
                return
            distance_mm, accepted = QtWidgets.QInputDialog.getDouble(
                self,
                tr("correction.real_distance"),
                tr("correction.distance_prompt"),
                50.0,
                0.001,
                100000.0,
                3,
            )
            if not accepted:
                self._calibration_points = []
                self.canvas.set_measurement_points([])
                self.status.setText(tr("correction.cal_cancel"))
                return
            try:
                calibration = Calibration.from_two_points(
                    self._calibration_points[0],
                    self._calibration_points[1],
                    float(distance_mm),
                )
                self.session.recalibrate(calibration.mm_per_pixel)
            except ValueError as exc:
                self.status.setText(localize_error(exc))
                return
            self.calibrate_button.setChecked(False)
            self.primitive_review.set_session(self.session)
            self._refresh()
            self.status.setText(tr("correction.calibrated", scale=calibration.mm_per_pixel, dpi=25.4 / calibration.mm_per_pixel))

        def _set_mask_tool(self, operation, enabled):
            button = self.remove_button if operation == "remove" else self.add_button
            if enabled:
                other = self.add_button if operation == "remove" else self.remove_button
                other.setChecked(False)
                self.line_button.setChecked(False)
                self.calibrate_button.setChecked(False)
                self.select_outer_button.setChecked(False)
                self.canvas.set_point_selection_enabled(True)
                self._update_brush_preview()
                self.status.setText(tr("correction.mask_instruction", radius=self.brush_radius.value()))
            elif not self.remove_button.isChecked() and not self.add_button.isChecked():
                self.canvas.set_point_selection_enabled(False)
                self.canvas.set_brush_preview()
                self.validate_geometry()
            button.setProperty("maskOperation", operation)

        def _set_outer_selection(self, enabled):
            if enabled:
                self.line_button.setChecked(False)
                self.calibrate_button.setChecked(False)
                self.remove_button.setChecked(False)
                self.add_button.setChecked(False)
                self.canvas.set_brush_preview()
                self.canvas.set_point_selection_enabled(True)
                self.status.setText(tr("correction.select_instruction"))
            else:
                if not any(
                    button.isChecked()
                    for button in (
                        self.line_button,
                        self.calibrate_button,
                        self.remove_button,
                        self.add_button,
                    )
                ):
                    self.canvas.set_point_selection_enabled(False)

        def _outer_selection_point_picked(self, x_px, y_px):
            if not self.select_outer_button.isChecked() or self._reanalyze is None:
                return
            previous = self._selection_point_px
            self._selection_point_px = [float(x_px), float(y_px)]
            if not self._run_mask_reanalysis():
                self._selection_point_px = previous
                return
            self.select_outer_button.setChecked(False)
            self.status.setText(tr("correction.outer_selected"))

        def _update_brush_preview(self):
            operation = (
                "remove" if self.remove_button.isChecked()
                else "add" if self.add_button.isChecked()
                else None
            )
            radius_px = (
                float(self.brush_radius.value()) / self.session.geometry.mm_per_pixel
                if operation is not None
                else 0.0
            )
            self.canvas.set_brush_preview(operation, radius_px)

        def _mask_point_picked(self, x_px, y_px):
            operation = (
                "remove" if self.remove_button.isChecked()
                else "add" if self.add_button.isChecked()
                else None
            )
            if operation is None or self._reanalyze is None:
                if operation is not None:
                    self.status.setText(tr("correction.reanalysis_missing"))
                return
            radius_mm = float(self.brush_radius.value())
            edit = {
                "operation": operation,
                "x_px": float(x_px),
                "y_px": float(y_px),
                "radius_mm": radius_mm,
                "radius_px": radius_mm / self.session.geometry.mm_per_pixel,
            }
            self._mask_edits.append(edit)
            if not self._run_mask_reanalysis():
                self._mask_edits.pop()

        def _run_mask_reanalysis(self):
            try:
                edits = list(self._mask_edits)
                mm_per_pixel = self.session.geometry.mm_per_pixel
                result = run_with_progress(
                    self,
                    lambda: self._reanalyze(
                        edits, mm_per_pixel, self._selection_point_px
                    ),
                    self._cancel_reanalysis,
                )
                self.session = CorrectionSession(result.geometry)
                self._diagnostics = result.diagnostics
                self.primitive_review.set_session(self.session)
                self.mask_undo_button.setEnabled(bool(self._mask_edits))
                self._refresh()
                self.status.setText(tr("correction.reanalysis_applied", count=len(self._mask_edits)))
                return True
            except Exception as exc:
                self.status.setText(tr("correction.reanalysis_rejected", error=localize_error(exc)))
                return False

        def _undo_mask_edit(self):
            if not self._mask_edits:
                return False
            removed = self._mask_edits.pop()
            if self._run_mask_reanalysis():
                return True
            self._mask_edits.append(removed)
            return False

        @staticmethod
        def _forward_length(points, start_index, end_index):
            length = 0.0
            index = start_index
            while index != end_index:
                following = (index + 1) % len(points)
                length += math.hypot(
                    points[following].x_mm - points[index].x_mm,
                    points[following].y_mm - points[index].y_mm,
                )
                index = following
            return length

        def _line_point_picked(self, x_px, y_px):
            if not self.line_button.isChecked() or not self.session.geometry.outer_loops:
                return
            geometry = self.session.geometry
            scale = geometry.mm_per_pixel
            image_height = self.canvas._image_item.pixmap().height()
            point_mm = (float(x_px) * scale, (image_height - 1 - float(y_px)) * scale)
            points = geometry.outer_loops[0].normalized_points()
            vertex_index = min(
                range(len(points)),
                key=lambda index: (
                    (points[index].x_mm - point_mm[0]) ** 2
                    + (points[index].y_mm - point_mm[1]) ** 2
                ),
            )
            self._line_points.append(vertex_index)
            if len(self._line_points) == 1:
                self.status.setText(tr("correction.second_line"))
                return
            first, second = self._line_points[:2]
            self._line_points = []
            if first == second:
                self.status.setText(tr("correction.choose_two"))
                return
            forward = self._forward_length(points, first, second)
            backward = self._forward_length(points, second, first)
            start_index, end_index = (first, second) if forward <= backward else (second, first)
            try:
                proposal = self.session.add_outer_line_proposal(
                    0, start_index, end_index
                )
            except (ValueError, IndexError) as exc:
                self.status.setText(localize_error(exc))
                return
            self.line_button.setChecked(False)
            self.primitive_review.set_session(self.session)
            self.primitive_review.select_reference(f"proposal:{proposal['id']}")
            self._refresh()

        def validate_geometry(self):
            report = self.session.validate()
            offset_error = None
            if report.valid:
                try:
                    offset_scan_geometry(
                        self.session.geometry, self._xy_allowance_mm
                    )
                except ValueError as exc:
                    offset_error = localize_error(exc)
            if report.valid:
                if offset_error:
                    self.status.setText(offset_error)
                    self.create_button.setEnabled(False)
                else:
                    suffix = (
                        tr("correction.allowance", value=self._xy_allowance_mm)
                        if self._xy_allowance_mm > 0
                        else ""
                    )
                    self.status.setText(tr("correction.valid", outer=report.outer_loop_count, inner=report.inner_loop_count, suffix=suffix))
                    self.create_button.setEnabled(True)
            else:
                errors = [issue for issue in report.issues if issue.severity == "error"]
                self.status.setText(tr("correction.invalid", message=localize_error(errors[0].message)) if errors else tr("correction.invalid_generic"))
                self.create_button.setEnabled(False)
            return report

        def accept_geometry(self):
            report = self.validate_geometry()
            if not report.valid:
                return False
            try:
                geometry = self.output_geometry
            except ValueError as exc:
                self.status.setText(localize_error(exc))
                return False
            self.geometryAccepted.emit(geometry)
            self.accept()
            return True

else:

    class CorrectionDialog:
        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "CorrectionDialog benötigt die von FreeCAD bereitgestellte PySide-Umgebung."
            )
