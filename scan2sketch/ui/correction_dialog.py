"""First complete, document-independent correction dialog composition."""

from __future__ import annotations

from types import SimpleNamespace
import math

from ..core.calibration import Calibration
from ..core.calibration_profile import calibrated_image_point_mm, load_calibration_profile
from ..core.correction_session import CorrectionSession
from ..core.offset import offset_scan_geometry
from ..core.contour_selection import point_in_polygon, largest_cyclic_selection
from ..core.models import PointMM
from .canvas import CorrectionCanvas
from .error_list import CorrectionErrorList
from .primitive_review import PrimitiveReviewPanel
from .segment_review import SegmentReviewPanel
from .tutorial_dialog import TutorialDialog
from .theme import THEME_LABELS, apply_theme, current_theme_mode
from .background_analysis import run_with_progress
from .icons import apply_named_icons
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
            local_segment_analyze=None,
            xy_allowance_mm=0.0,
            guided_mode=False,
            show_tutorial=False,
        ):
            super().__init__(parent)
            self.setWindowTitle(tr("correction.title"))
            screen = QtWidgets.QApplication.primaryScreen()
            available = screen.availableGeometry() if screen is not None else None
            if available is not None:
                self.resize(
                    max(1000, int(available.width() * 0.92)),
                    max(680, int(available.height() * 0.92)),
                )
            else:
                self.resize(1180, 760)
            self.setMinimumSize(760, 500)
            self._image_path = image_path
            self._diagnostics = result.diagnostics
            self._reanalyze = reanalyze
            self._cancel_reanalysis = cancel_reanalysis
            self._local_segment_analyze = local_segment_analyze
            self._mask_edits = []
            self._selection_point_px = result.geometry.metadata.get(
                "selection_point_px"
            )
            self._xy_allowance_mm = float(xy_allowance_mm)
            self._candidate_reference = None
            self._activating_reference = False
            self._guided_mode = bool(guided_mode)
            self._guide_line_section_id = None
            self._guide_line_points = []
            self._show_tutorial = show_tutorial
            self._settings = QtCore.QSettings("Scan2Sketch", "Scan2Sketch")
            self.session = CorrectionSession(result.geometry)

            root = QtWidgets.QVBoxLayout(self)
            self.assistant_group = QtWidgets.QGroupBox(tr("assistant.title"))
            assistant_layout = QtWidgets.QHBoxLayout(self.assistant_group)
            self.assistant_step = QtWidgets.QLabel()
            self.assistant_step.setObjectName("assistantStep")
            self.assistant_question = QtWidgets.QLabel()
            self.assistant_question.setObjectName("assistantQuestion")
            self.assistant_question.setWordWrap(True)
            self.assistant_progress = QtWidgets.QProgressBar()
            self.assistant_progress.setObjectName("assistantProgress")
            self.assistant_progress.setRange(1, 5)
            self.assistant_progress.setTextVisible(True)
            self.assistant_progress.setFixedWidth(150)
            self.skip_to_sketch_button = QtWidgets.QPushButton(
                tr("assistant.skip_to_sketch")
            )
            self.assistant_yes_button = QtWidgets.QPushButton(
                tr("assistant.yes")
            )
            self.assistant_yes_button.setObjectName("primaryButton")
            self.assistant_no_button = QtWidgets.QPushButton(
                tr("assistant.no")
            )
            self.assistant_later_button = QtWidgets.QPushButton(
                tr("assistant.later")
            )
            assistant_layout.addWidget(self.assistant_step)
            assistant_layout.addWidget(self.assistant_question, 1)
            assistant_layout.addWidget(self.assistant_progress)
            assistant_actions = QtWidgets.QGridLayout()
            assistant_actions.setContentsMargins(0, 0, 0, 0)
            assistant_actions.addWidget(self.assistant_yes_button, 0, 0)
            assistant_actions.addWidget(self.assistant_no_button, 0, 1)
            assistant_actions.addWidget(self.assistant_later_button, 1, 0)
            assistant_actions.addWidget(self.skip_to_sketch_button, 1, 1)
            assistant_layout.addLayout(assistant_actions)
            self.assistant_group.setMaximumHeight(112)
            root.addWidget(self.assistant_group)
            content = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
            self.canvas = CorrectionCanvas()
            content.addWidget(self.canvas)
            sidebar = QtWidgets.QWidget()
            sidebar.setObjectName("scan2sketchSidebar")
            sidebar_layout = QtWidgets.QVBoxLayout(sidebar)
            self.quality_group = QtWidgets.QGroupBox(tr("quality.title"))
            quality_layout = QtWidgets.QVBoxLayout(self.quality_group)
            self.quality_headline = QtWidgets.QLabel()
            self.quality_headline.setObjectName("qualityHeadline")
            self.quality_headline.setWordWrap(True)
            self.quality_details = QtWidgets.QLabel()
            self.quality_details.setWordWrap(True)
            quality_layout.addWidget(self.quality_headline)
            quality_layout.addWidget(self.quality_details)
            self.checks_label = QtWidgets.QLabel(tr("correction.checks"))
            self.error_list = CorrectionErrorList()
            self.show_all_candidates = QtWidgets.QCheckBox(
                tr("correction.show_all_candidates")
            )
            self.show_all_candidates.setToolTip(
                tr("correction.show_all_candidates_tip")
            )
            self.primitive_review = PrimitiveReviewPanel()
            self.guided_primitive_review = PrimitiveReviewPanel()
            self.segment_review = SegmentReviewPanel()
            sidebar_scroll = QtWidgets.QScrollArea()
            sidebar_scroll.setWidgetResizable(True)
            sidebar_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
            sidebar_scroll.setHorizontalScrollBarPolicy(
                QtCore.Qt.ScrollBarAlwaysOff
            )
            sidebar_scroll.setWidget(sidebar)
            sidebar_scroll.setMinimumWidth(440)
            content.addWidget(sidebar_scroll)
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
            self.measure_button = QtWidgets.QPushButton(tr("measure.tool"))
            self.measure_button.setCheckable(True)
            self.reference_measure_button = QtWidgets.QPushButton(
                tr("reference.tool")
            )
            self.reference_measure_button.setCheckable(True)
            self.clear_measure_button = QtWidgets.QPushButton(
                tr("measure.clear")
            )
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
            self.hybrid_start_button = QtWidgets.QPushButton(
                tr("segment.start")
            )
            self.hybrid_apply_button = QtWidgets.QPushButton(
                tr("segment.apply")
            )
            self.hybrid_cancel_button = QtWidgets.QPushButton(
                tr("segment.cancel")
            )
            self.focus_object_button = QtWidgets.QPushButton(
                tr("correction.focus_object")
            )
            self.region_segment_button = QtWidgets.QPushButton(
                tr("smart.mark_region")
            )
            self.region_segment_button.setCheckable(True)
            self.lasso_segment_button = QtWidgets.QPushButton(
                tr("smart.lasso_region")
            )
            self.lasso_segment_button.setCheckable(True)
            self.rectangle_segment_button = QtWidgets.QPushButton(
                tr("smart.rectangle_region")
            )
            self.rectangle_segment_button.setCheckable(True)
            # Keep the most important correction actions visible in Advanced
            # mode.  They intentionally mirror deeper controls: a new user
            # should not have to know which tab owns a tool before using it.
            self.quick_focus_button = QtWidgets.QPushButton(
                tr("correction.focus_object")
            )
            self.quick_outer_button = QtWidgets.QPushButton(
                tr("correction.select_outer")
            )
            self.quick_trace_button = QtWidgets.QPushButton(
                tr("smart.draw_guide_line")
            )
            self.smart_min_extent = QtWidgets.QDoubleSpinBox()
            self.smart_min_extent.setRange(1.0, 500.0)
            self.smart_min_extent.setValue(float(
                self._settings.value("smart/minimum_extent_mm", 20.0)
            ))
            self.smart_min_extent.setSuffix(" mm")
            self.smart_min_perimeter = QtWidgets.QDoubleSpinBox()
            self.smart_min_perimeter.setRange(5.0, 5000.0)
            self.smart_min_perimeter.setValue(float(
                self._settings.value("smart/minimum_perimeter_mm", 55.0)
            ))
            self.smart_min_perimeter.setSuffix(" mm")
            smart_settings = QtWidgets.QGroupBox(tr("smart.thresholds"))
            smart_settings.setCheckable(True)
            smart_settings.setChecked(False)
            smart_settings_layout = QtWidgets.QFormLayout(smart_settings)
            smart_settings_layout.addRow(
                tr("smart.minimum_extent"), self.smart_min_extent
            )
            smart_settings_layout.addRow(
                tr("smart.minimum_perimeter"), self.smart_min_perimeter
            )
            self.tools_toolbox = QtWidgets.QToolBox()
            contour_tools = QtWidgets.QWidget()
            contour_tools.setObjectName("scan2sketchPage")
            contour_layout = QtWidgets.QGridLayout(contour_tools)
            contour_layout.addWidget(self.select_outer_button, 0, 0, 1, 2)
            contour_layout.addWidget(self.calibrate_button, 1, 0, 1, 2)
            contour_layout.addWidget(self.line_button, 2, 0, 1, 2)
            contour_layout.addWidget(self.smooth_button, 3, 0)
            contour_layout.addWidget(self.smooth_limit, 3, 1)
            contour_layout.addWidget(self.focus_object_button, 4, 0, 1, 2)
            contour_layout.setRowStretch(5, 1)
            mask_tools = QtWidgets.QWidget()
            mask_tools.setObjectName("scan2sketchPage")
            mask_layout = QtWidgets.QGridLayout(mask_tools)
            mask_layout.addWidget(self.remove_button, 0, 0)
            mask_layout.addWidget(self.add_button, 0, 1)
            mask_layout.addWidget(QtWidgets.QLabel(tr("correction.brush")), 1, 0)
            mask_layout.addWidget(self.brush_radius, 1, 1)
            mask_layout.addWidget(self.mask_undo_button, 2, 0, 1, 2)
            mask_layout.setRowStretch(3, 1)
            segment_tools = QtWidgets.QWidget()
            segment_tools.setObjectName("scan2sketchPage")
            segment_tools_layout = QtWidgets.QGridLayout(segment_tools)
            segment_tools_layout.addWidget(self.hybrid_start_button, 0, 0, 1, 2)
            segment_tools_layout.addWidget(self.hybrid_apply_button, 1, 0)
            segment_tools_layout.addWidget(self.hybrid_cancel_button, 1, 1)
            segment_tools_layout.addWidget(self.region_segment_button, 2, 0, 1, 2)
            segment_tools_layout.addWidget(self.lasso_segment_button, 3, 0, 1, 2)
            segment_tools_layout.addWidget(
                self.rectangle_segment_button, 4, 0, 1, 2
            )
            segment_tools_layout.addWidget(smart_settings, 5, 0, 1, 2)
            segment_tools_layout.setRowStretch(6, 1)
            self.tools_toolbox.addItem(
                contour_tools, tr("correction.tools_contour")
            )
            self.tools_toolbox.addItem(mask_tools, tr("correction.tools_mask"))
            self.tools_toolbox.addItem(
                segment_tools, tr("correction.tools_segments")
            )
            self.workflow_tabs = QtWidgets.QTabWidget()
            geometry_page = QtWidgets.QScrollArea()
            geometry_page.setWidgetResizable(True)
            geometry_page.setFrameShape(QtWidgets.QFrame.NoFrame)
            geometry_content = QtWidgets.QWidget()
            geometry_content.setObjectName("scan2sketchPage")
            geometry_layout = QtWidgets.QVBoxLayout(geometry_content)
            geometry_layout.addWidget(self.checks_label)
            geometry_layout.addWidget(self.error_list, 1)
            geometry_layout.addWidget(self.show_all_candidates)
            self.show_confidence = QtWidgets.QCheckBox(
                tr("correction.show_confidence")
            )
            self.show_confidence.setToolTip(tr("tip.show_confidence"))
            geometry_layout.addWidget(self.show_confidence)
            geometry_layout.addStretch(1)
            geometry_page.setWidget(geometry_content)
            segment_page = QtWidgets.QWidget()
            segment_page.setObjectName("scan2sketchPage")
            segment_layout = QtWidgets.QVBoxLayout(segment_page)
            segment_layout.addWidget(QtWidgets.QLabel(tr("smart.advanced_hint")))
            segment_layout.addWidget(self.primitive_review)
            segment_layout.addStretch(1)
            tools_page = QtWidgets.QScrollArea()
            tools_page.setWidgetResizable(True)
            tools_page.setFrameShape(QtWidgets.QFrame.NoFrame)
            tools_content = QtWidgets.QWidget()
            tools_content.setObjectName("scan2sketchPage")
            tools_page_layout = QtWidgets.QVBoxLayout(tools_content)
            tools_page_layout.addWidget(self.tools_toolbox)
            tools_page_layout.addStretch(1)
            tools_page.setWidget(tools_content)
            quality_page = QtWidgets.QWidget()
            quality_page.setObjectName("scan2sketchPage")
            quality_page_layout = QtWidgets.QVBoxLayout(quality_page)
            quality_page_layout.addWidget(self.quality_group)
            quality_page_layout.addStretch(1)
            help_page = QtWidgets.QWidget()
            help_page.setObjectName("scan2sketchPage")
            help_page_layout = QtWidgets.QVBoxLayout(help_page)
            help_title = QtWidgets.QLabel(tr("help.title"))
            help_title.setObjectName("qualityHeadline")
            help_body = QtWidgets.QLabel(tr("help.body"))
            help_body.setWordWrap(True)
            self.restart_tutorial_button = QtWidgets.QPushButton(
                tr("help.restart_tutorial")
            )
            help_page_layout.addWidget(help_title)
            help_page_layout.addWidget(help_body)
            help_page_layout.addWidget(self.restart_tutorial_button)
            help_page_layout.addStretch(1)
            self.workflow_tabs.addTab(geometry_page, tr("assistant.tab_geometry"))
            self.workflow_tabs.addTab(segment_page, tr("assistant.tab_segments"))
            self.workflow_tabs.addTab(tools_page, tr("assistant.tab_tools"))
            self.workflow_tabs.addTab(quality_page, tr("assistant.tab_quality"))
            self.workflow_tabs.addTab(help_page, tr("help.tab"))
            mode_row = QtWidgets.QHBoxLayout()
            mode_row.addWidget(QtWidgets.QLabel(tr("correction.ui_mode")))
            self.ui_mode = QtWidgets.QComboBox()
            self.ui_mode.addItem(tr("correction.guided_mode"), "guided")
            self.ui_mode.addItem(tr("correction.advanced_mode"), "advanced")
            self.ui_mode.setCurrentIndex(0 if self._guided_mode else 1)
            mode_row.addWidget(self.ui_mode, 1)
            sidebar_layout.addLayout(mode_row)
            measurement_row = QtWidgets.QHBoxLayout()
            measurement_row.addWidget(self.measure_button, 1)
            measurement_row.addWidget(self.reference_measure_button, 1)
            measurement_row.addWidget(self.clear_measure_button)
            sidebar_layout.addLayout(measurement_row)
            self.quick_tools_group = QtWidgets.QGroupBox(
                tr("correction.quick_actions")
            )
            quick_tools_layout = QtWidgets.QVBoxLayout(self.quick_tools_group)
            quick_tools_hint = QtWidgets.QLabel(tr("correction.quick_actions_hint"))
            quick_tools_hint.setWordWrap(True)
            quick_tools_layout.addWidget(quick_tools_hint)
            quick_tools_layout.addWidget(self.quick_focus_button)
            quick_tools_layout.addWidget(self.quick_outer_button)
            quick_tools_layout.addWidget(self.quick_trace_button)
            sidebar_layout.addWidget(self.quick_tools_group)
            self.guided_overview = QtWidgets.QGroupBox(tr("guided.result_title"))
            self.guided_overview.setMaximumHeight(310)
            self.guided_overview.setSizePolicy(
                QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Maximum
            )
            overview_layout = QtWidgets.QVBoxLayout(self.guided_overview)
            self.guided_overview_text = QtWidgets.QLabel(tr("guided.result_body"))
            self.guided_overview_text.setWordWrap(True)
            overview_layout.addWidget(self.guided_overview_text)
            self.quick_accept_button = QtWidgets.QPushButton(tr("guided.accept_result"))
            self.quick_accept_button.setObjectName("primaryButton")
            self.guided_correct_button = QtWidgets.QPushButton(tr("guided.correct_result"))
            self.guided_advanced_button = QtWidgets.QPushButton(tr("guided.open_advanced"))
            overview_layout.addWidget(self.quick_accept_button)
            overview_layout.addWidget(self.guided_correct_button)
            overview_layout.addWidget(self.guided_advanced_button)
            sidebar_layout.addWidget(self.guided_overview)
            self.segment_legend = QtWidgets.QLabel()
            self.segment_legend.setWordWrap(True)
            sidebar_layout.addWidget(self.segment_legend)
            sidebar_layout.addWidget(self.segment_review, 1)
            sidebar_layout.addWidget(self.guided_primitive_review, 1)
            self.guided_history_widget = QtWidgets.QWidget()
            guided_history_layout = QtWidgets.QHBoxLayout(
                self.guided_history_widget
            )
            guided_history_layout.setContentsMargins(0, 0, 0, 0)
            self.guided_undo_button = QtWidgets.QPushButton(tr("common.undo"))
            self.guided_redo_button = QtWidgets.QPushButton(tr("common.redo"))
            guided_history_layout.addWidget(self.guided_undo_button)
            guided_history_layout.addWidget(self.guided_redo_button)
            sidebar_layout.addWidget(self.guided_history_widget)
            self.guided_finish_button = QtWidgets.QPushButton(
                tr("correction.create")
            )
            self.guided_finish_button.setObjectName("primaryButton")
            sidebar_layout.addWidget(self.workflow_tabs, 1)
            self.cancel_button = QtWidgets.QPushButton(tr("common.cancel"))
            self.help_button = QtWidgets.QPushButton(tr("help.button"))
            self.create_button = QtWidgets.QPushButton(tr("correction.create"))
            self.create_button.setObjectName("primaryButton")
            footer.addWidget(self.guided_finish_button)
            footer.addWidget(self.help_button)
            footer.addWidget(self.validate_button)
            footer.addWidget(self.cancel_button)
            footer.addWidget(self.create_button)
            root.addLayout(footer)

            apply_named_icons(self, {
                "validate_button": "check", "calibrate_button": "calibrate",
                "measure_button": "measure", "reference_measure_button": "ruler",
                "line_button": "line", "smooth_button": "smooth",
                "select_outer_button": "select", "remove_button": "remove",
                "add_button": "add", "mask_undo_button": "undo",
                "hybrid_start_button": "segments", "hybrid_apply_button": "check",
                "hybrid_cancel_button": "cancel", "focus_object_button": "focus",
                "region_segment_button": "segments", "lasso_segment_button": "select",
                "rectangle_segment_button": "select", "quick_focus_button": "focus",
                "quick_outer_button": "select", "quick_trace_button": "trace",
                "quick_accept_button": "check", "guided_correct_button": "segments",
                "guided_advanced_button": "segments", "guided_undo_button": "undo",
                "guided_redo_button": "redo", "guided_finish_button": "sketch",
                "help_button": "help", "cancel_button": "cancel",
                "create_button": "sketch", "restart_tutorial_button": "help",
                "skip_to_sketch_button": "sketch",
            })

            self.error_list.sectionActivated.connect(self._activate_reference)
            self.canvas.sectionActivated.connect(self._activate_reference)
            self.primitive_review.selectionChanged.connect(
                self._candidate_selection_changed
            )
            self.primitive_review.geometryChanged.connect(self._geometry_changed)
            self.primitive_review.actionSucceeded.connect(
                self._primitive_action_succeeded
            )
            self.primitive_review.actionFailed.connect(
                self._primitive_action_failed
            )
            self.guided_primitive_review.selectionChanged.connect(
                self._candidate_selection_changed
            )
            self.guided_primitive_review.geometryChanged.connect(
                self._guided_primitive_geometry_changed
            )
            self.guided_primitive_review.actionSucceeded.connect(
                self._primitive_action_succeeded
            )
            self.guided_primitive_review.actionFailed.connect(
                self._primitive_action_failed
            )
            self.segment_review.candidateSelected.connect(
                self._activate_reference
            )
            self.segment_review.recomputeRequested.connect(
                self._recompute_segment
            )
            self.segment_review.splitRequested.connect(self._split_segment)
            self.segment_review.mergeRequested.connect(self._merge_segment)
            self.segment_review.parallelRequested.connect(
                self._select_parallel_segments
            )
            self.segment_review.relationshipsRequested.connect(
                self._optimize_relationships
            )
            self.segment_review.guideLineRequested.connect(
                self._start_guide_line
            )
            self.segment_review.previewReferenceRequested.connect(
                self._preview_segment_reference
            )
            self.segment_review.boundariesRequested.connect(
                self._adjust_segment_boundaries
            )
            self.segment_review.removeInnerContourRequested.connect(
                self._remove_inner_smart_contour
            )
            self.show_all_candidates.toggled.connect(
                self._candidate_visibility_changed
            )
            self.show_confidence.toggled.connect(
                self.canvas.set_confidence_display
            )
            self.validate_button.clicked.connect(self.validate_geometry)
            self.calibrate_button.toggled.connect(self._set_calibration_selection)
            self.measure_button.toggled.connect(self._set_measurement_selection)
            self.reference_measure_button.toggled.connect(
                self._set_reference_measurement_selection
            )
            self.clear_measure_button.clicked.connect(self._clear_measurement)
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
            self.hybrid_start_button.clicked.connect(self._start_segment_hybrid)
            self.hybrid_apply_button.clicked.connect(self._apply_segment_hybrid)
            self.guided_finish_button.clicked.connect(self._create_clicked)
            self.guided_undo_button.clicked.connect(self._undo_guided_action)
            self.guided_redo_button.clicked.connect(self._redo_guided_action)
            self.help_button.clicked.connect(self._open_tutorial)
            self.restart_tutorial_button.clicked.connect(self._open_tutorial)
            self.quick_accept_button.clicked.connect(self._quick_accept_result)
            self.guided_correct_button.clicked.connect(self._start_segment_hybrid)
            self.guided_advanced_button.clicked.connect(self._open_advanced_mode)
            self.hybrid_cancel_button.clicked.connect(self._cancel_segment_hybrid)
            self.focus_object_button.clicked.connect(self.canvas.fit_object)
            self.region_segment_button.toggled.connect(
                self._set_region_segment_selection
            )
            self.lasso_segment_button.toggled.connect(
                self._set_lasso_segment_selection
            )
            self.rectangle_segment_button.toggled.connect(
                self._set_rectangle_segment_selection
            )
            self.quick_focus_button.clicked.connect(self.canvas.fit_object)
            self.quick_outer_button.clicked.connect(
                lambda: self.select_outer_button.setChecked(True)
            )
            self.quick_trace_button.clicked.connect(self._start_quick_guide_line)
            self.skip_to_sketch_button.clicked.connect(self._skip_to_sketch)
            self.assistant_yes_button.clicked.connect(self._assistant_yes)
            self.assistant_no_button.clicked.connect(self._assistant_no)
            self.assistant_later_button.clicked.connect(self._assistant_later)
            self.smart_min_extent.valueChanged.connect(self._refresh_assistant)
            self.smart_min_perimeter.valueChanged.connect(self._refresh_assistant)
            self.smart_min_extent.valueChanged.connect(
                lambda value: self._settings.setValue(
                    "smart/minimum_extent_mm", float(value)
                )
            )
            self.smart_min_perimeter.valueChanged.connect(
                lambda value: self._settings.setValue(
                    "smart/minimum_perimeter_mm", float(value)
                )
            )
            self.brush_radius.valueChanged.connect(self._update_brush_preview)
            self.canvas.imagePointPicked.connect(self._line_point_picked)
            self.canvas.imagePointPicked.connect(self._calibration_point_picked)
            self.canvas.imagePointPicked.connect(self._measurement_point_picked)
            self.canvas.imagePointPicked.connect(
                self._reference_measurement_point_picked
            )
            self.canvas.imagePointPicked.connect(self._mask_point_picked)
            self.canvas.imagePointPicked.connect(self._outer_selection_point_picked)
            self.canvas.imagePointPicked.connect(self._region_segment_point_picked)
            self.canvas.imagePointPicked.connect(self._guide_line_point_picked)
            self.canvas.lassoCompleted.connect(self._lasso_segment_completed)
            self.canvas.guideStrokeCompleted.connect(self._guide_stroke_completed)
            self.canvas.guideStrokeCancelled.connect(self._guide_stroke_cancelled)
            self.canvas.boundaryMoved.connect(self._segment_boundary_moved)
            self.canvas.contextMenuRequested.connect(
                self._show_contour_context_menu
            )
            self.cancel_button.clicked.connect(self.reject)
            self.create_button.clicked.connect(self._create_clicked)
            self.theme.currentIndexChanged.connect(self._theme_changed)
            self.ui_mode.currentIndexChanged.connect(self._ui_mode_changed)
            self._install_tooltips()
            self.primitive_review.set_session(self.session)
            self.guided_primitive_review.set_session(self.session)
            self.guided_primitive_review.setVisible(False)
            self._candidate_reference = (
                None if self._guided_mode
                else self.primitive_review.selected_reference
            )
            self._line_points = []
            self._calibration_points = []
            self._measurement_points = []
            self._reference_measurement_points = []
            self._region_segment_points = []
            self._last_assistant_step = None
            self._theme_changed()
            self._refresh()
            if self._show_tutorial is None and TutorialDialog.should_show():
                QtCore.QTimer.singleShot(0, self._open_tutorial)

        def _install_tooltips(self):
            """Explain every primary action without adding more permanent text."""
            tooltips = {
                self.quick_focus_button: "tip.focus_object",
                self.focus_object_button: "tip.focus_object",
                self.quick_outer_button: "tip.select_outer",
                self.select_outer_button: "tip.select_outer",
                self.quick_trace_button: "tip.trace_edge",
                self.calibrate_button: "tip.calibrate",
                self.measure_button: "tip.measure",
                self.reference_measure_button: "tip.reference_measure",
                self.clear_measure_button: "tip.measure_clear",
                self.line_button: "tip.line",
                self.smooth_button: "tip.smooth",
                self.remove_button: "tip.remove",
                self.add_button: "tip.add",
                self.mask_undo_button: "tip.mask_undo",
                self.hybrid_start_button: "tip.hybrid_start",
                self.hybrid_apply_button: "tip.hybrid_apply",
                self.hybrid_cancel_button: "tip.hybrid_cancel",
                self.region_segment_button: "tip.mark_region",
                self.lasso_segment_button: "tip.lasso_region",
                self.rectangle_segment_button: "tip.rectangle_region",
                self.validate_button: "tip.validate",
                self.create_button: "tip.create",
                self.cancel_button: "tip.cancel",
                self.help_button: "tip.help",
                self.restart_tutorial_button: "tip.tutorial",
                self.quick_accept_button: "tip.quick_accept",
                self.guided_correct_button: "tip.guided_correct",
                self.guided_advanced_button: "tip.open_advanced",
                self.guided_finish_button: "tip.guided_finish",
                self.guided_undo_button: "tip.undo",
                self.guided_redo_button: "tip.redo",
            }
            for control, key in tooltips.items():
                control.setToolTip(tr(key))
            self.ui_mode.setToolTip(tr("tip.ui_mode"))
            self.workflow_tabs.setToolTip(tr("tip.workflow_tabs"))

        def _start_quick_guide_line(self):
            """Open material-edge tracing without making users hunt for it."""
            plan = self.session.geometry.metadata.get("active_segment_hybrid", {})
            if not plan.get("sections"):
                self._start_segment_hybrid()
                plan = self.session.geometry.metadata.get(
                    "active_segment_hybrid", {}
                )
            if not plan.get("sections"):
                return
            section_id = self.segment_review.current_section_id
            if not section_id:
                section_id = plan["sections"][0]["id"]
            self._start_guide_line(section_id)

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
            if self._measurement_points:
                self._render_measurement()
            self.canvas.set_candidate_display(
                self._candidate_reference,
                self.show_all_candidates.isChecked(),
            )
            self._refresh_circle_editor()
            self._rebuild_candidate_list()
            self._refresh_quality_summary()
            self.segment_review.set_session(
                self.session, self._candidate_reference
            )
            self._apply_ui_mode()
            self._refresh_assistant()
            self.validate_geometry()

        def _ui_mode_changed(self):
            self._guided_mode = self.ui_mode.currentData() == "guided"
            plan = self.session.geometry.metadata.get("active_segment_hybrid")
            if plan:
                self.session.set_segment_review_required(False)
            self._refresh()

        def _apply_ui_mode(self):
            plan = self.session.geometry.metadata.get("active_segment_hybrid", {})
            self.canvas.set_proposals_persistent(bool(plan.get("sections")))
            guided_segments = self._guided_mode and bool(plan.get("sections"))
            guided_inner = self._guided_mode and self._selected_inner_reference()
            guided_overview = (
                self._guided_mode and not guided_segments and not guided_inner
            )
            self.guided_overview.setVisible(guided_overview)
            # The guided result card and the segment editor already present
            # one clear decision at a time. The older assistant banner merely
            # duplicated those buttons and consumed valuable vertical space.
            self.assistant_group.setVisible(not self._guided_mode)
            self.workflow_tabs.setVisible(not self._guided_mode)
            self.quick_tools_group.setVisible(not self._guided_mode)
            self.show_all_candidates.setVisible(not self._guided_mode)
            self.segment_legend.setVisible(guided_segments)
            self.segment_review.setVisible(
                bool(plan.get("sections")) and not guided_inner
            )
            self.guided_primitive_review.setVisible(bool(guided_inner))
            self.guided_history_widget.setVisible(guided_segments)
            self.guided_finish_button.setVisible(guided_segments)
            self.guided_undo_button.setEnabled(self.session.can_undo)
            self.guided_redo_button.setEnabled(self.session.can_redo)
            self.validate_button.setVisible(not self._guided_mode)
            self.create_button.setVisible(not self._guided_mode)
            self.segment_review.set_guided_mode(guided_segments)
            if not guided_segments:
                self.canvas.set_guided_segments(None, None)
                self.segment_legend.setText("")
                self.hybrid_apply_button.setEnabled(True)
                return
            sections = plan["sections"]
            selected = {
                section["id"]: section["selected_candidate_id"]
                for section in sections
            }
            active = self.segment_review.current_section_id or sections[0]["id"]
            self.canvas.set_guided_segments(selected, active)
            colors = self.canvas.CANDIDATE_COLORS
            legend = []
            for index, section in enumerate(sections):
                color = colors[index % len(colors)]
                legend.append(
                    f'<span style="color:{color.name()}; font-weight:700">'
                    f'{index + 1}</span>'
                )
            self.segment_legend.setText(
                tr("smart.color_legend") + "  " + "  ".join(legend)
            )
            # Recommended candidates are valid defaults. Reviewing segments is
            # optional: users only click the coloured range they want to alter.
            self.hybrid_apply_button.setEnabled(True)
            self.guided_finish_button.setEnabled(True)
            self.guided_finish_button.setToolTip(
                tr("tip.create_selected_segments")
            )

        def _selected_inner_reference(self):
            """Return true for any selected editable circle/inner contour.

            The historic name is retained for compatibility with the guided
            layout, but outer and detected hole circles need the same editor.
            """
            reference = self._candidate_reference
            if not reference or not reference.startswith("proposal:"):
                return False
            proposal_id = reference.split(":", 1)[1]
            return any(
                item.get("id") == proposal_id
                and item.get("kind") in {
                    "outer_circle", "hole_circle", "inner_contour"
                }
                and item.get("circle")
                and item.get("status") == "pending"
                for item in self.session.geometry.metadata.get(
                    "primitive_proposals", []
                )
            )

        def _open_tutorial(self):
            dialog = TutorialDialog(self)
            dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()

        def _undo_guided_action(self):
            if not self.session.undo():
                return False
            self._candidate_reference = None
            self._guide_line_section_id = None
            self.canvas.set_guide_stroke_enabled(False)
            self._refresh()
            self.status.setText(tr("correction.undo_done"))
            return True

        def _redo_guided_action(self):
            if not self.session.redo():
                return False
            self._candidate_reference = None
            self._guide_line_section_id = None
            self.canvas.set_guide_stroke_enabled(False)
            self._refresh()
            self.status.setText(tr("correction.redo_done"))
            return True

        def _open_advanced_mode(self):
            index = self.ui_mode.findData("advanced")
            if index >= 0:
                self.ui_mode.setCurrentIndex(index)

        def _quick_accept_result(self):
            """Take the detected base contour without forcing optional reviews."""
            try:
                self.session.keep_all_original_proposals()
                self._candidate_reference = None
                self._reset_review_session()
                self._refresh()
                if not self.accept_geometry():
                    QtWidgets.QMessageBox.warning(
                        self,
                        tr("guided.accept_failed_title"),
                        tr("guided.accept_failed", reason=self.status.text()),
                    )
            except (ValueError, IndexError) as exc:
                message = localize_error(exc)
                self.status.setText(message)
                QtWidgets.QMessageBox.warning(
                    self, tr("guided.accept_failed_title"), message
                )

        def _create_clicked(self):
            """Give explicit feedback instead of leaving a click unanswered."""
            if self.session.geometry.metadata.get("active_segment_hybrid"):
                if not self._apply_segment_hybrid():
                    return
            if not self.accept_geometry():
                QtWidgets.QMessageBox.warning(
                    self,
                    tr("guided.accept_failed_title"),
                    tr("guided.accept_failed", reason=self.status.text()),
                )

        def _refresh_assistant(self):
            geometry = self.session.geometry
            pending = [
                item for item in geometry.metadata.get("primitive_proposals", [])
                if item.get("status") == "pending"
            ]
            hybrid = geometry.metadata.get("active_segment_hybrid")
            if hybrid:
                step, question = 4, tr("assistant.review_segments")
            elif pending:
                step, question = 3, tr("assistant.review_geometry")
            else:
                step, question = 5, tr("assistant.ready")
            self.assistant_progress.setValue(step)
            self.assistant_progress.setFormat(tr(
                "assistant.progress", current=step, total=5
            ))
            self.assistant_step.setText(tr(f"assistant.step_{step}"))
            self.assistant_question.setText(question)
            self.skip_to_sketch_button.setVisible(bool(pending or hybrid))
            self.assistant_yes_button.setVisible(bool(pending or hybrid))
            self.assistant_no_button.setVisible(bool(pending or hybrid))
            self.assistant_later_button.setVisible(bool(pending or hybrid))
            if step != self._last_assistant_step:
                self.workflow_tabs.setCurrentIndex({3: 0, 4: 1, 5: 3}[step])
                self._last_assistant_step = step
            if geometry.outer_loops:
                assessment = self.session.smart_segment_assessment(
                    0,
                    float(self.smart_min_extent.value()),
                    float(self.smart_min_perimeter.value()),
                )
                self.hybrid_start_button.setText(
                    tr(
                        "smart.start_recommended"
                        if assessment["eligible"]
                        else "segment.start"
                    )
                )
                self.hybrid_start_button.setToolTip(tr(
                    "smart.assessment",
                    extent=assessment["extent_mm"],
                    perimeter=assessment["perimeter_mm"],
                ))

        def _refresh_quality_summary(self):
            uncertainty = self.session.geometry.metadata.get(
                "measurement_uncertainty", {}
            )
            expanded = uncertainty.get("expanded_uncertainty_95_mm")
            warnings = self.session.geometry.metadata.get("ambiguity_warnings", [])
            pending = sum(
                item.get("status") == "pending"
                for item in self.session.geometry.metadata.get(
                    "primitive_proposals", []
                )
            )
            if expanded is None:
                self.quality_headline.setText(tr("quality.unknown"))
                self.quality_details.setText(tr("quality.no_uncertainty"))
                return
            if warnings or pending:
                headline = tr("quality.review")
            elif expanded <= 0.09:
                headline = tr("quality.high")
            else:
                headline = tr("quality.medium")
            self.quality_headline.setText(headline)
            self.quality_details.setText(
                tr(
                    "quality.details",
                    uncertainty=float(expanded),
                    pixel=float(uncertainty.get("pixel_localization_mm", 0.0)),
                    edge=float(uncertainty.get("edge_localization_mm", 0.0)),
                    revision=int(uncertainty.get("calculation_revision", 0)),
                    candidates=int(pending),
                    warnings=len(warnings),
                )
            )

        def _rebuild_candidate_list(self):
            self.error_list.set_diagnostics(self._diagnostics)
            next_index = self.error_list.add_primitive_proposals(
                self.session.geometry
            )
            self.error_list.add_segment_hybrid_candidates(
                self.session.geometry, next_index
            )
            if self._candidate_reference:
                self.error_list.select_reference(self._candidate_reference)

        def _geometry_changed(self, _geometry):
            selected = self.primitive_review.selected_reference
            self._candidate_reference = selected
            self._refresh()

        def _guided_primitive_geometry_changed(self, _geometry):
            selected = self.guided_primitive_review.selected_reference
            self._candidate_reference = selected
            if not self._selected_inner_reference():
                self._candidate_reference = None
            self._refresh()

        def _primitive_action_succeeded(self, message):
            self.status.setText(message)

        def _primitive_action_failed(self, message):
            self.status.setText(
                tr("primitive.action_failed", error=localize_error(message))
            )

        def _reset_review_session(self):
            self.primitive_review.set_session(self.session)
            self.guided_primitive_review.set_session(self.session)
            self._candidate_reference = (
                None if self._guided_mode
                else self.primitive_review.selected_reference
            )

        def _skip_to_sketch(self):
            try:
                self.session.keep_all_original_proposals()
            except ValueError as exc:
                self.status.setText(localize_error(exc))
                return
            self._candidate_reference = None
            self._reset_review_session()
            self._refresh()
            self.status.setText(tr("assistant.skipped"))

        def _assistant_yes(self):
            if self.session.geometry.metadata.get("active_segment_hybrid"):
                if self.segment_review.select_recommended():
                    self.status.setText(tr("assistant.recommended_selected"))
                return
            self.primitive_review.accept_selected()

        def _assistant_no(self):
            plan = self.session.geometry.metadata.get("active_segment_hybrid")
            if plan:
                section = self.segment_review._section()
                if section is not None:
                    source = next(
                        item for item in section["candidates"]
                        if item["kind"] == "source"
                    )
                    self._activate_reference(
                        f"segment:{section['id']}:{source['id']}"
                    )
                return
            self.primitive_review.reject_selected()

        def _assistant_later(self):
            if self.session.geometry.metadata.get("active_segment_hybrid"):
                self.segment_review.navigate(1)
            else:
                self.primitive_review.navigate_pending(1)

        def _activate_reference(self, reference):
            if self._activating_reference:
                return
            if not isinstance(reference, str) or not reference:
                return
            self._activating_reference = True
            try:
                self._activate_reference_impl(reference)
            except Exception as exc:
                self.status.setText(tr(
                    "correction.selection_failed",
                    error=localize_error(exc),
                ))
            finally:
                self._activating_reference = False

        def _activate_reference_impl(self, reference):
            if reference.startswith("segment:"):
                _prefix, section_id, candidate_id = reference.split(":", 2)
                try:
                    self.session.preview_segment_hybrid_candidate(
                        section_id, candidate_id
                    )
                except (ValueError, KeyError) as exc:
                    self.status.setText(localize_error(exc))
                    return
                self._candidate_reference = reference
                self.segment_review.select_reference(reference)
                self._rebuild_candidate_list()
                self.canvas.set_candidate_display(
                    reference, self.show_all_candidates.isChecked()
                )
                self.canvas.focus_section(reference)
                self.status.setText(tr("segment.selected"))
                self.segment_review.set_session(self.session, reference)
                self._apply_ui_mode()
                return
            if reference.startswith("proposal:"):
                panel = (
                    self.guided_primitive_review
                    if self._guided_mode else self.primitive_review
                )
                if panel.select_reference(reference):
                    return
            self.canvas.focus_section(reference)

        def _candidate_selection_changed(self, reference):
            self._candidate_reference = reference
            if (
                reference
                and reference.startswith("proposal:")
                and not self._guided_mode
            ):
                self.workflow_tabs.setCurrentIndex(1)
            self.error_list.select_reference(reference)
            self.canvas.set_candidate_display(
                reference, self.show_all_candidates.isChecked()
            )
            self.canvas.focus_section(reference)
            self._refresh_circle_editor()
            self._apply_ui_mode()

        def _refresh_circle_editor(self):
            reference = self._candidate_reference
            proposal = None
            if reference and reference.startswith("proposal:"):
                proposal_id = reference.split(":", 1)[1]
                proposal = next(
                    (item for item in self.session.geometry.metadata.get(
                        "primitive_proposals", []
                    ) if item.get("id") == proposal_id),
                    None,
                )
            draggable = bool(
                proposal and proposal.get("circle") and proposal.get("kind")
                in {"outer_circle", "hole_circle", "inner_contour"}
            )
            self.canvas.set_circle_editor(
                reference if draggable else None,
                self._circle_proposal_moved if draggable else None,
                self._circle_proposal_resized if draggable else None,
                (2.0 * float(proposal["circle"]["radius_mm"]))
                if draggable else None,
            )

        def _circle_proposal_moved(self, reference, center_x_px, center_y_px):
            try:
                scale = self.session.geometry.mm_per_pixel
                center_x_mm = float(center_x_px) * scale
                center_y_mm = (
                    self.canvas.image_height_px - 1 - float(center_y_px)
                ) * scale
                panel = (
                    self.guided_primitive_review
                    if self._guided_mode else self.primitive_review
                )
                if panel.select_reference(reference):
                    panel.move_selected_circle(center_x_mm, center_y_mm)
            except Exception as exc:
                self.status.setText(localize_error(exc))

        def _circle_proposal_resized(self, reference, radius_px):
            try:
                panel = (
                    self.guided_primitive_review
                    if self._guided_mode else self.primitive_review
                )
                if panel.select_reference(reference):
                    panel.resize_selected_circle(
                        float(radius_px) * self.session.geometry.mm_per_pixel
                    )
            except Exception as exc:
                self.status.setText(localize_error(exc))

        def _candidate_visibility_changed(self, show_all):
            self.canvas.set_candidate_display(
                self._candidate_reference, bool(show_all)
            )

        def _preview_segment_reference(self, reference):
            self.canvas.set_candidate_display(reference, False)
            self.canvas.focus_section(reference)

        def _start_segment_hybrid(self):
            if not self.session.geometry.outer_loops:
                self.status.setText(tr("segment.no_outer"))
                return
            try:
                plan = self.session.start_segment_hybrid(
                    0, require_review=False
                )
            except (ValueError, IndexError) as exc:
                self.status.setText(localize_error(exc))
                return
            first = plan["sections"][0]
            self._candidate_reference = (
                f"segment:{first['id']}:{first['selected_candidate_id']}"
            )
            self._refresh()
            self.status.setText(
                tr("segment.started", count=len(plan["sections"]))
            )

        def _recompute_segment(self, section_id, quality):
            try:
                section = self.session.recompute_segment_hybrid_section(
                    section_id, quality
                )
            except (ValueError, KeyError) as exc:
                self.status.setText(localize_error(exc))
                return
            if self._local_segment_analyze is not None:
                source = next(
                    candidate for candidate in section["candidates"]
                    if candidate["kind"] == "source"
                )
                try:
                    external = run_with_progress(
                        self,
                        lambda: self._local_segment_analyze(
                            source["points_mm"],
                            quality,
                            self.session.geometry.mm_per_pixel,
                        ),
                        self._cancel_reanalysis,
                    )
                    section = self.session.add_external_segment_candidates(
                        section_id,
                        external.get("candidates", []),
                        quality,
                    )
                except Exception as exc:
                    self.status.setText(tr(
                        "smart.image_recompute_failed",
                        error=localize_error(exc),
                    ))
                    return
            reference = (
                f"segment:{section_id}:"
                f"{section['selected_candidate_id']}"
            )
            self._candidate_reference = reference
            self._refresh()
            self.segment_review.select_reference(reference)
            self.status.setText(tr(
                "smart.recomputed",
                count=len(section["candidates"]),
                quality=tr(f"smart.{quality}"),
            ))

        def _remove_inner_smart_contour(self, section_id):
            if not section_id:
                return
            answer = QtWidgets.QMessageBox.question(
                self,
                tr("smart.remove_inner_contour"),
                tr("smart.remove_inner_confirm"),
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No,
            )
            if answer != QtWidgets.QMessageBox.Yes:
                return
            try:
                self.session.remove_inner_contour_from_segment_hybrid(
                    section_id
                )
            except (ValueError, KeyError, IndexError) as exc:
                self.status.setText(localize_error(exc))
                return
            plan = self.session.geometry.metadata.get(
                "active_segment_hybrid", {}
            )
            self._candidate_reference = None
            if plan.get("sections"):
                first = plan["sections"][0]
                self._candidate_reference = (
                    f"segment:{first['id']}:"
                    f"{first['selected_candidate_id']}"
                )
            self._refresh()
            self.status.setText(tr("smart.remove_inner_done"))

        def _split_segment(self, section_id, quality):
            try:
                plan = self.session.split_segment_hybrid_section(
                    section_id, quality
                )
            except (ValueError, KeyError) as exc:
                self.status.setText(localize_error(exc))
                return
            section = next(
                item for item in plan["sections"]
                if item["id"].startswith(section_id + "-a")
            )
            self._candidate_reference = (
                f"segment:{section['id']}:{section['selected_candidate_id']}"
            )
            self._refresh()
            self.status.setText(tr("smart.split_done"))

        def _merge_segment(self, section_id, quality):
            try:
                plan = self.session.merge_segment_hybrid_section(
                    section_id, quality
                )
            except (ValueError, KeyError) as exc:
                self.status.setText(localize_error(exc))
                return
            section = next(
                item for item in plan["sections"]
                if item["id"].startswith(section_id + "-merged")
            )
            self._candidate_reference = (
                f"segment:{section['id']}:{section['selected_candidate_id']}"
            )
            self._refresh()
            self.status.setText(tr("smart.merge_done"))

        def _select_parallel_segments(self, section_id):
            try:
                plan = self.session.select_parallel_segment_lines(section_id)
            except (ValueError, KeyError) as exc:
                self.status.setText(localize_error(exc))
                return
            section = next(
                item for item in plan["sections"] if item["id"] == section_id
            )
            self._candidate_reference = (
                f"segment:{section_id}:{section['selected_candidate_id']}"
            )
            self._refresh()
            self.status.setText(tr("smart.parallel_done"))

        def _adjust_segment_boundaries(self):
            try:
                self.session.cancel_segment_hybrid()
            except ValueError as exc:
                self.status.setText(localize_error(exc))
                return
            self._candidate_reference = None
            self._refresh()
            self.workflow_tabs.setCurrentIndex(2)
            self.region_segment_button.setChecked(True)
            self.status.setText(tr("smart.adjust_boundaries_instruction"))

        def _segment_boundary_moved(
            self, reference, endpoint, x_px, y_px
        ):
            if not reference.startswith("segment:"):
                return
            section_id = reference.split(":", 2)[1]
            scale = self.session.geometry.mm_per_pixel
            point = PointMM(
                float(x_px) * scale,
                (self.canvas.image_height_px - 1 - float(y_px)) * scale,
            )
            try:
                plan = self.session.move_segment_boundary(
                    section_id, endpoint, point
                )
            except (ValueError, KeyError) as exc:
                self.status.setText(localize_error(exc))
                self._refresh()
                return
            section = min(
                plan["sections"],
                key=lambda item: abs(
                    int(item.get("start_index", 0))
                    - min(
                        range(len(self.session.geometry.outer_loops[0].points)),
                        key=lambda index: (
                            (self.session.geometry.outer_loops[0].points[index].x_mm - point.x_mm) ** 2
                            + (self.session.geometry.outer_loops[0].points[index].y_mm - point.y_mm) ** 2
                        ),
                    )
                ),
            )
            self._candidate_reference = (
                f"segment:{section['id']}:{section['selected_candidate_id']}"
            )
            self._refresh()
            self.status.setText(tr("smart.boundary_moved"))

        def _optimize_relationships(self):
            try:
                self.session.optimize_detected_relationships()
            except (ValueError, KeyError) as exc:
                self.status.setText(localize_error(exc))
                return
            self._refresh()
            self.status.setText(tr("smart.relationships_optimized"))

        def _show_contour_context_menu(self, reference, screen_position):
            if reference.startswith("proposal:"):
                proposal_id = reference.split(":", 1)[1]
                proposal = next(
                    (item for item in self.session.geometry.metadata.get(
                        "primitive_proposals", []
                    ) if item.get("id") == proposal_id),
                    None,
                )
                if (
                    proposal is None
                    or proposal.get("kind") != "inner_contour"
                    or proposal.get("status") != "pending"
                ):
                    return
                menu = QtWidgets.QMenu(self)
                delete_action = menu.addAction(tr("primitive.ignore_hole"))
                selected = (
                    menu.exec(screen_position)
                    if hasattr(menu, "exec") else menu.exec_(screen_position)
                )
                if selected is delete_action:
                    panel = (
                        self.guided_primitive_review
                        if self._guided_mode else self.primitive_review
                    )
                    if panel.select_reference(reference):
                        panel.ignore_selected()
                return
            if not reference.startswith("segment:"):
                return
            _prefix, section_id, _candidate_id = reference.split(":", 2)
            plan = self.session.geometry.metadata.get("active_segment_hybrid", {})
            section = next(
                (item for item in plan.get("sections", []) if item["id"] == section_id),
                None,
            )
            if section is None:
                return
            menu = QtWidgets.QMenu(self)
            original_action = menu.addAction(tr("smart.context_original"))
            recommended_action = menu.addAction(tr("smart.context_recommended"))
            menu.addSeparator()
            precise_action = menu.addAction(tr("smart.context_precise"))
            maximum_action = menu.addAction(tr("smart.context_maximum"))
            menu.addSeparator()
            split_action = menu.addAction(tr("smart.split"))
            merge_action = menu.addAction(tr("smart.merge"))
            selected = (
                menu.exec(screen_position)
                if hasattr(menu, "exec")
                else menu.exec_(screen_position)
            )
            if selected is original_action:
                source = next(
                    item for item in section["candidates"] if item["kind"] == "source"
                )
                self._activate_reference(
                    f"segment:{section_id}:{source['id']}"
                )
            elif selected is recommended_action:
                self._activate_reference(
                    f"segment:{section_id}:{section['recommended_candidate_id']}"
                )
            elif selected is precise_action:
                self._recompute_segment(section_id, "precise")
            elif selected is maximum_action:
                self._recompute_segment(section_id, "maximum")
            elif selected is split_action:
                self._split_segment(section_id, "precise")
            elif selected is merge_action:
                self._merge_segment(section_id, "precise")

        def _set_region_segment_selection(self, enabled):
            if enabled:
                self.lasso_segment_button.setChecked(False)
                self.rectangle_segment_button.setChecked(False)
                for button in (
                    self.line_button, self.calibrate_button, self.measure_button,
                    self.reference_measure_button,
                    self.remove_button, self.add_button,
                    self.select_outer_button,
                ):
                    button.setChecked(False)
                self._region_segment_points = []
                self.canvas.set_point_selection_enabled(True)
                self.status.setText(tr("smart.mark_first"))
            elif not any(
                button.isChecked() for button in (
                    self.line_button, self.calibrate_button, self.measure_button,
                    self.reference_measure_button,
                    self.remove_button, self.add_button,
                    self.select_outer_button,
                )
            ):
                self.canvas.set_point_selection_enabled(False)

        def _set_lasso_segment_selection(self, enabled):
            if enabled:
                self.region_segment_button.setChecked(False)
                self.rectangle_segment_button.setChecked(False)
                for button in (
                    self.line_button, self.calibrate_button, self.measure_button,
                    self.reference_measure_button,
                    self.remove_button, self.add_button,
                    self.select_outer_button,
                ):
                    button.setChecked(False)
                self.canvas.set_point_selection_enabled(False)
                self.canvas.set_selection_shape("lasso")
                self.canvas.set_lasso_enabled(True)
                self.status.setText(tr("smart.lasso_instruction"))
            else:
                self.canvas.set_lasso_enabled(False)

        def _set_rectangle_segment_selection(self, enabled):
            if enabled:
                self.region_segment_button.setChecked(False)
                self.lasso_segment_button.setChecked(False)
                for button in (
                    self.line_button, self.calibrate_button, self.measure_button,
                    self.reference_measure_button,
                    self.remove_button, self.add_button,
                    self.select_outer_button,
                ):
                    button.setChecked(False)
                self.canvas.set_point_selection_enabled(False)
                self.canvas.set_selection_shape("rectangle")
                self.canvas.set_lasso_enabled(True)
                self.status.setText(tr("smart.rectangle_instruction"))
            else:
                self.canvas.set_lasso_enabled(False)

        def _lasso_segment_completed(self, polygon):
            geometry = self.session.geometry
            if not geometry.outer_loops:
                return
            scale = geometry.mm_per_pixel
            height = self.canvas.image_height_px
            points = geometry.outer_loops[0].normalized_points()
            selected = [
                index for index, point in enumerate(points)
                if point_in_polygon(
                    (point.x_mm / scale, height - 1 - point.y_mm / scale),
                    polygon,
                )
            ]
            run = largest_cyclic_selection(selected, len(points))
            if len(run) < 2 or len(run) >= len(points) - 1:
                self.status.setText(tr("smart.lasso_invalid"))
                return
            try:
                plan = self.session.start_segment_hybrid(
                    0, boundaries=[run[0], run[-1]]
                )
            except (ValueError, IndexError) as exc:
                self.status.setText(localize_error(exc))
                return
            self.lasso_segment_button.setChecked(False)
            self.rectangle_segment_button.setChecked(False)
            section = plan["sections"][0]
            self._candidate_reference = (
                f"segment:{section['id']}:{section['selected_candidate_id']}"
            )
            self._refresh()
            self.status.setText(tr(
                "smart.lasso_ready", count=len(run)
            ))

        def _region_segment_point_picked(self, x_px, y_px):
            if (
                not self.region_segment_button.isChecked()
                or not self.session.geometry.outer_loops
            ):
                return
            geometry = self.session.geometry
            scale = geometry.mm_per_pixel
            image_height = self.canvas.image_height_px
            target = (
                float(x_px) * scale,
                (image_height - 1 - float(y_px)) * scale,
            )
            points = geometry.outer_loops[0].normalized_points()
            index = min(
                range(len(points)),
                key=lambda position: (
                    (points[position].x_mm - target[0]) ** 2
                    + (points[position].y_mm - target[1]) ** 2
                ),
            )
            self._region_segment_points.append(index)
            if len(self._region_segment_points) == 1:
                self.status.setText(tr("smart.mark_second"))
                return
            first, second = self._region_segment_points[:2]
            self._region_segment_points = []
            if first == second:
                self.status.setText(tr("correction.choose_two"))
                return
            try:
                plan = self.session.start_segment_hybrid(
                    0, boundaries=[first, second],
                    require_review=False,
                )
            except (ValueError, IndexError) as exc:
                self.status.setText(localize_error(exc))
                return
            self.region_segment_button.setChecked(False)
            section = plan["sections"][0]
            self._candidate_reference = (
                f"segment:{section['id']}:"
                f"{section['selected_candidate_id']}"
            )
            self._refresh()
            self.status.setText(tr("smart.region_ready"))

        def _apply_segment_hybrid(self):
            try:
                details = self.session.apply_segment_hybrid()
            except (ValueError, IndexError) as exc:
                message = localize_error(exc)
                self.status.setText(message)
                if self._guided_mode:
                    QtWidgets.QMessageBox.warning(
                        self, tr("guided.accept_failed_title"), message
                    )
                return False
            self._candidate_reference = None
            self._reset_review_session()
            self._refresh()
            self.status.setText(
                tr(
                    "segment.applied",
                    count=len(details.get("provenance", [])),
                )
            )
            return True

        def _cancel_segment_hybrid(self):
            self.session.cancel_segment_hybrid()
            self._candidate_reference = None
            self._refresh()
            self.status.setText(tr("segment.cancelled"))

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
            self._reset_review_session()
            self._refresh()
            self.status.setText(tr(
                "correction.smoothed_effective",
                rms=details["rms_displacement_mm"],
                maximum=details["maximum_displacement_mm"],
                reduction=100.0 * details[
                    "roughness_reduction_fraction"
                ],
            ))

        def _set_line_selection(self, enabled):
            if enabled and self.calibrate_button.isChecked():
                self.calibrate_button.setChecked(False)
            if enabled and self.measure_button.isChecked():
                self.measure_button.setChecked(False)
            if enabled and self.reference_measure_button.isChecked():
                self.reference_measure_button.setChecked(False)
            if enabled:
                self.region_segment_button.setChecked(False)
                self.lasso_segment_button.setChecked(False)
                self.rectangle_segment_button.setChecked(False)
                self.canvas.set_lasso_enabled(False)
                self.remove_button.setChecked(False)
                self.add_button.setChecked(False)
                self.select_outer_button.setChecked(False)
            self._line_points = []
            self.canvas.set_point_selection_enabled(enabled)
            if enabled:
                self.status.setText(tr("correction.first_line"))
            else:
                self.validate_geometry()

        def _start_guide_line(self, section_id):
            plan = self.session.geometry.metadata.get("active_segment_hybrid", {})
            if section_id not in {
                item.get("id") for item in plan.get("sections", [])
            }:
                self.status.setText(tr("segment.no_outer"))
                return
            self._guide_line_section_id = section_id
            self._guide_line_points = []
            self.region_segment_button.setChecked(False)
            self.lasso_segment_button.setChecked(False)
            self.rectangle_segment_button.setChecked(False)
            self.canvas.set_lasso_enabled(False)
            self.calibrate_button.setChecked(False)
            self.measure_button.setChecked(False)
            self.reference_measure_button.setChecked(False)
            self.line_button.setChecked(False)
            self.select_outer_button.setChecked(False)
            self.remove_button.setChecked(False)
            self.add_button.setChecked(False)
            self.canvas.set_measurement_points([])
            self.canvas.set_point_selection_enabled(False)
            self.canvas.set_guide_stroke_enabled(True)
            self.status.setText(tr("smart.guide_draw"))

        def _guide_stroke_completed(self, points_px):
            if self._guide_line_section_id is None:
                return
            history_marker = self.session.history_position
            geometry = self.session.geometry
            scale = geometry.mm_per_pixel
            height = self.canvas.image_height_px
            converted = [
                PointMM(float(x) * scale, (height - 1 - float(y)) * scale)
                for x, y in points_px
            ]
            section_id = self._guide_line_section_id
            self._guide_line_section_id = None
            try:
                candidate = self.session.add_manual_guide_path_candidate(
                    section_id, converted
                )
                if self._local_segment_analyze is not None:
                    external = run_with_progress(
                        self,
                        lambda: self._local_segment_analyze(
                            candidate["guide_subpath_mm"],
                            "precise",
                            self.session.geometry.mm_per_pixel,
                            candidate["guide_subpath_mm"],
                        ),
                        self._cancel_reanalysis,
                    )
                    refined = []
                    prefix = candidate["splice_prefix_mm"]
                    suffix = candidate["splice_suffix_mm"]
                    for position, item in enumerate(external.get("candidates", [])):
                        local_points = item.get("points_mm", [])
                        if len(local_points) < 2:
                            continue
                        points = []
                        for point in prefix + local_points + suffix:
                            normalized_point = [float(point[0]), float(point[1])]
                            if points and points[-1] == normalized_point:
                                continue
                            points.append(normalized_point)
                        normalized = dict(item)
                        normalized["points_mm"] = points
                        normalized["id_suffix"] = f"guided-edge-{position}"
                        normalized["guided_by_user"] = True
                        normalized["exact_user_path"] = False
                        refined.append(normalized)
                    if refined:
                        self.session.add_external_segment_candidates(
                            section_id, refined, "precise"
                        )
                    self.session.select_segment_hybrid_candidate(
                        section_id, candidate["id"]
                    )
                self.session.squash_history_since(
                    history_marker,
                    "Manuell nachgezeichnete Materialkante",
                )
            except Exception as exc:
                self.session.rollback_history_to(history_marker)
                self.canvas.set_guide_stroke_enabled(False)
                self.status.setText(tr(
                    "smart.image_recompute_failed", error=localize_error(exc)
                ))
                return
            self._candidate_reference = f"segment:{section_id}:{candidate['id']}"
            self._refresh()
            self.segment_review.select_reference(self._candidate_reference)
            self.status.setText(tr("smart.guide_ready_path"))

        def _guide_stroke_cancelled(self):
            self._guide_line_section_id = None
            self._guide_line_points = []
            self.status.setText(tr("smart.guide_cancelled"))

        def _guide_line_point_picked(self, x_px, y_px):
            # Compatibility path for scripted two-click tests and straight
            # guides created by older sessions. Interactive use is freehand.
            if self._guide_line_section_id is None:
                return
            self._guide_line_points.append((float(x_px), float(y_px)))
            self.canvas.set_measurement_points(self._guide_line_points)
            if len(self._guide_line_points) == 1:
                self.status.setText(tr("smart.guide_second"))
                return
            geometry = self.session.geometry
            scale = geometry.mm_per_pixel
            height = self.canvas.image_height_px
            converted = [
                PointMM(x * scale, (height - 1 - y) * scale)
                for x, y in self._guide_line_points[:2]
            ]
            section_id = self._guide_line_section_id
            self._guide_line_section_id = None
            self._guide_line_points = []
            self.canvas.set_measurement_points([])
            self.canvas.set_point_selection_enabled(False)
            self.canvas.set_guide_stroke_enabled(False)
            try:
                candidate = self.session.add_manual_guide_line_candidate(
                    section_id, converted[0], converted[1]
                )
            except (ValueError, KeyError) as exc:
                self.status.setText(localize_error(exc))
                return
            self._candidate_reference = (
                f"segment:{section_id}:{candidate['id']}"
            )
            self._refresh()
            self.status.setText(tr("smart.guide_ready"))

        def _set_calibration_selection(self, enabled):
            if enabled and self.line_button.isChecked():
                self.line_button.setChecked(False)
            if enabled and self.measure_button.isChecked():
                self.measure_button.setChecked(False)
            if enabled and self.reference_measure_button.isChecked():
                self.reference_measure_button.setChecked(False)
            if enabled:
                self.region_segment_button.setChecked(False)
                self.lasso_segment_button.setChecked(False)
                self.rectangle_segment_button.setChecked(False)
                self.canvas.set_lasso_enabled(False)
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

        def _set_measurement_selection(self, enabled):
            """Measure in scan coordinates without changing the calibration."""
            if enabled:
                for button in (
                    self.line_button, self.calibrate_button,
                    self.reference_measure_button,
                    self.region_segment_button, self.lasso_segment_button,
                    self.rectangle_segment_button, self.remove_button,
                    self.add_button, self.select_outer_button,
                ):
                    button.setChecked(False)
                self.canvas.set_lasso_enabled(False)
                self._measurement_points = []
                self.canvas.set_measurement_points([])
                self.canvas.set_point_selection_enabled(True)
                self.status.setText(tr("measure.first"))
            elif not any(button.isChecked() for button in (
                self.line_button, self.calibrate_button,
                self.region_segment_button, self.remove_button,
                self.add_button, self.select_outer_button,
            )):
                self.canvas.set_point_selection_enabled(False)

        def _set_reference_measurement_selection(self, enabled):
            """Collect two scan points for a known real-world dimension."""
            if enabled:
                for button in (
                    self.line_button, self.calibrate_button, self.measure_button,
                    self.region_segment_button, self.lasso_segment_button,
                    self.rectangle_segment_button, self.remove_button,
                    self.add_button, self.select_outer_button,
                ):
                    button.setChecked(False)
                self.canvas.set_lasso_enabled(False)
                self._reference_measurement_points = []
                self.canvas.set_measurement_points([])
                self.canvas.set_point_selection_enabled(True)
                self.status.setText(tr("reference.first"))
            elif not any(button.isChecked() for button in (
                self.line_button, self.calibrate_button, self.measure_button,
                self.region_segment_button, self.remove_button,
                self.add_button, self.select_outer_button,
            )):
                self.canvas.set_point_selection_enabled(False)

        def _reference_measurement_point_picked(self, x_px, y_px):
            if not self.reference_measure_button.isChecked():
                return
            if len(self._reference_measurement_points) >= 2:
                self._reference_measurement_points = []
            self._reference_measurement_points.append((float(x_px), float(y_px)))
            self.canvas.set_measurement_points(self._reference_measurement_points)
            if len(self._reference_measurement_points) == 1:
                self.status.setText(tr("reference.second"))
                return
            self._prompt_reference_measurement()

        def _prompt_reference_measurement(self):
            first, second = self._reference_measurement_points
            first_mm = self._image_point_mm(*first)
            second_mm = self._image_point_mm(*second)
            current = math.hypot(
                second_mm.x_mm - first_mm.x_mm,
                second_mm.y_mm - first_mm.y_mm,
            )
            labels = [
                tr("reference.mode_check"),
                tr("reference.mode_adjust"),
                tr("reference.mode_calibrate"),
            ]
            selected, accepted = QtWidgets.QInputDialog.getItem(
                self, tr("reference.title"), tr("reference.choose_mode"),
                labels, 0, False,
            )
            if not accepted:
                self._cancel_reference_measurement()
                return
            mode = ("check", "adjust", "calibrate")[labels.index(selected)]
            target, accepted = QtWidgets.QInputDialog.getDouble(
                self, tr("reference.title"), tr("reference.target_prompt"),
                current, 0.001, 100000.0, 3,
            )
            if not accepted:
                self._cancel_reference_measurement()
                return
            uncertainty, accepted = QtWidgets.QInputDialog.getDouble(
                self, tr("reference.title"), tr("reference.uncertainty_prompt"),
                0.02, 0.0, 100.0, 3,
            )
            if not accepted:
                self._cancel_reference_measurement()
                return
            movement = abs(float(target) - current) * 0.5 if mode == "adjust" else 0.0
            answer = QtWidgets.QMessageBox.question(
                self, tr("reference.confirm_title"),
                tr("reference.confirm", current=current, target=target,
                   difference=float(target) - current, movement=movement),
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.Yes,
            )
            if answer != QtWidgets.QMessageBox.Yes:
                self._cancel_reference_measurement()
                return
            self._apply_reference_measurement(mode, float(target), float(uncertainty))

        def _apply_reference_measurement(self, mode, target_mm, uncertainty_mm):
            if len(self._reference_measurement_points) != 2:
                raise ValueError(tr("reference.need_two"))
            converted = [
                self._image_point_mm(x, y)
                for x, y in self._reference_measurement_points
            ]
            try:
                result = self.session.add_reference_measurement(
                    converted[0], converted[1], target_mm,
                    mode=mode, measurement_uncertainty_mm=uncertainty_mm,
                )
            except (ValueError, IndexError) as exc:
                self.status.setText(localize_error(exc))
                return None
            self.reference_measure_button.setChecked(False)
            self._reset_review_session()
            self._refresh()
            self.status.setText(tr(
                "reference.applied", description=result["description"],
                movement=result["maximum_geometry_movement_mm"],
            ))
            return result

        def _cancel_reference_measurement(self):
            self._reference_measurement_points = []
            self.canvas.set_measurement_points([])
            self.reference_measure_button.setChecked(False)
            self.status.setText(tr("reference.cancelled"))

        def _measurement_point_picked(self, x_px, y_px):
            if not self.measure_button.isChecked():
                return
            point = (float(x_px), float(y_px))
            if len(self._measurement_points) >= 2:
                self._measurement_points = []
            self._measurement_points.append(point)
            self.canvas.set_measurement_points(self._measurement_points)
            if len(self._measurement_points) == 1:
                self.status.setText(tr("measure.second"))
                return
            label = self._render_measurement()
            self.status.setText(label)

        def _render_measurement(self):
            """Draw the current read-only measurement after any canvas refresh."""
            if len(self._measurement_points) < 2:
                self.canvas.set_measurement_points(self._measurement_points)
                return ""
            first, second = self._measurement_points
            first_mm = self._image_point_mm(*first)
            second_mm = self._image_point_mm(*second)
            dx_mm = abs(second_mm.x_mm - first_mm.x_mm)
            dy_mm = abs(second_mm.y_mm - first_mm.y_mm)
            distance_mm = math.hypot(dx_mm, dy_mm)
            label = tr(
                "measure.result",
                distance=distance_mm,
                dx=dx_mm,
                dy=dy_mm,
            )
            self.canvas.set_measurement_points(
                self._measurement_points, label
            )
            return label

        def _image_point_mm(self, x_px, y_px):
            geometry = self.session.geometry
            calibration = geometry.metadata.get(
                "scanner_distortion_calibration", {}
            )
            profile = None
            if calibration.get("applied"):
                try:
                    profile = load_calibration_profile(
                        calibration.get("profile_path")
                    )
                except (OSError, ValueError, KeyError):
                    profile = None
            return calibrated_image_point_mm(
                x_px, y_px, geometry.mm_per_pixel,
                self.canvas.image_height_px, profile=profile,
            )

        def _clear_measurement(self):
            self._measurement_points = []
            self.canvas.set_measurement_points([])
            if self.measure_button.isChecked():
                self.status.setText(tr("measure.first"))
            else:
                self.status.setText(tr("measure.cleared"))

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
            self._reset_review_session()
            self._refresh()
            self.status.setText(tr("correction.calibrated", scale=calibration.mm_per_pixel, dpi=25.4 / calibration.mm_per_pixel))

        def _set_mask_tool(self, operation, enabled):
            button = self.remove_button if operation == "remove" else self.add_button
            if enabled:
                self.region_segment_button.setChecked(False)
                self.lasso_segment_button.setChecked(False)
                self.rectangle_segment_button.setChecked(False)
                self.canvas.set_lasso_enabled(False)
                other = self.add_button if operation == "remove" else self.remove_button
                other.setChecked(False)
                self.line_button.setChecked(False)
                self.calibrate_button.setChecked(False)
                self.measure_button.setChecked(False)
                self.reference_measure_button.setChecked(False)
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
                self.region_segment_button.setChecked(False)
                self.lasso_segment_button.setChecked(False)
                self.rectangle_segment_button.setChecked(False)
                self.canvas.set_lasso_enabled(False)
                self.line_button.setChecked(False)
                self.calibrate_button.setChecked(False)
                self.measure_button.setChecked(False)
                self.reference_measure_button.setChecked(False)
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
                        self.measure_button,
                        self.reference_measure_button,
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
                self._reset_review_session()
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
            image_height = self.canvas.image_height_px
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
            self._reset_review_session()
            self.primitive_review.select_reference(f"proposal:{proposal['id']}")
            self._refresh()

        def validate_geometry(self):
            report = self.session.validate()
            hybrid_active = bool(
                self.session.geometry.metadata.get("active_segment_hybrid")
            )
            self.hybrid_start_button.setEnabled(
                bool(self.session.geometry.outer_loops) and not hybrid_active
            )
            self.hybrid_apply_button.setEnabled(hybrid_active)
            self.hybrid_cancel_button.setEnabled(hybrid_active)
            for control in (
                self.calibrate_button,
                self.select_outer_button,
                self.line_button,
                self.smooth_button,
                self.remove_button,
                self.add_button,
                self.brush_radius,
                self.mask_undo_button,
                self.region_segment_button,
                self.lasso_segment_button,
                self.rectangle_segment_button,
            ):
                control.setEnabled(not hybrid_active)
            unresolved_edges = [
                item for item in self.session.geometry.metadata.get("primitive_proposals", [])
                if item.get("kind") == "hole_circle" and item.get("status") == "pending"
                and not item.get("generated_for_review")
            ]
            offset_error = None
            if report.valid:
                try:
                    offset_scan_geometry(
                        self.session.geometry, self._xy_allowance_mm
                    )
                except ValueError as exc:
                    offset_error = localize_error(exc)
            if report.valid:
                if hybrid_active:
                    self.status.setText(tr("segment.ready_to_create"))
                    self.create_button.setEnabled(True)
                    return report
                if offset_error:
                    self.status.setText(offset_error)
                    self.create_button.setEnabled(False)
                else:
                    suffix = (
                        tr("correction.allowance", value=self._xy_allowance_mm)
                        if self._xy_allowance_mm > 0
                        else ""
                    )
                    if unresolved_edges:
                        self.status.setText(tr("correction.choose_hole_edge"))
                        self.create_button.setEnabled(False)
                    else:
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
