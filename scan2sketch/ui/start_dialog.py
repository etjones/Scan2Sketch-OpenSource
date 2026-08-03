"""Start options for the first integrated Scan2Sketch workflow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .theme import theme_labels, apply_theme, current_theme_mode
from .orthographic_guide import OrthographicScanGuide
from .grid_calibration_dialog import GridCalibrationDialog
from .ruler_calibration_dialog import RulerCalibrationDialog
from .paper_calibration_wizard import PaperCalibrationWizard
from ..i18n import tr
from ..core.image_metadata import read_image_scale
from ..core.calibration_profile import load_calibration_profile, has_usable_calibration
from .icons import WorkflowSteps, apply_named_icons, set_button_icon

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        QtCore = QtWidgets = None


@dataclass(frozen=True)
class StartOptions:
    image_path: Path
    mode: str
    dpi: float
    xy_allowance_mm: float
    inner_contours: str
    create_pad: bool
    pad_height_mm: float
    theme_mode: str = "freecad"
    dpi_source: str = "manual"
    dpi_warning_code: str | None = None
    use_scanner_calibration: bool = False
    secondary_image_path: Path | None = None
    correction_mode: str = "guided"


if QtWidgets is not None:

    class StartDialog(QtWidgets.QDialog):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle(tr("start.title"))
            self.resize(760, 720)
            self.setMinimumSize(620, 480)
            root = QtWidgets.QVBoxLayout(self)
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
            scroll_content = QtWidgets.QWidget()
            content_layout = QtWidgets.QVBoxLayout(scroll_content)
            scroll.setWidget(scroll_content)
            root.addWidget(scroll, 1)
            self.workflow_steps = WorkflowSteps((
                tr("setup.step_calibrate"), tr("setup.step_analyze"),
                tr("setup.step_create")
            ), active=1)
            content_layout.addWidget(self.workflow_steps)

            appearance = QtWidgets.QHBoxLayout()
            appearance.addWidget(QtWidgets.QLabel(tr("start.appearance")))
            self.theme = QtWidgets.QComboBox()
            for label, value in theme_labels():
                self.theme.addItem(label, value)
            selected_theme = self.theme.findData(current_theme_mode())
            self.theme.setCurrentIndex(max(0, selected_theme))
            appearance.addWidget(self.theme)
            appearance.addStretch(1)
            content_layout.addLayout(appearance)

            workflow_row = QtWidgets.QHBoxLayout()
            workflow_row.addWidget(QtWidgets.QLabel(tr("start.workflow")))
            self.capture_mode = QtWidgets.QComboBox()
            self.capture_mode.addItem(tr("start.single"), "single")
            self.capture_mode.addItem(
                tr("start.multi"),
                "orthographic",
            )
            orthographic_item = self.capture_mode.model().item(1)
            if orthographic_item is not None:
                orthographic_item.setEnabled(False)
                orthographic_item.setToolTip(
                    tr("start.multi_tip")
                )
            workflow_row.addWidget(self.capture_mode, 1)
            content_layout.addLayout(workflow_row)

            correction_group = QtWidgets.QGroupBox(tr("start.correction_mode"))
            correction_layout = QtWidgets.QVBoxLayout(correction_group)
            self.guided_correction = QtWidgets.QRadioButton(
                tr("start.correction_guided")
            )
            self.guided_correction.setToolTip(
                tr("start.correction_guided_tip")
            )
            self.advanced_correction = QtWidgets.QRadioButton(
                tr("start.correction_advanced")
            )
            self.advanced_correction.setToolTip(
                tr("start.correction_advanced_tip")
            )
            self.guided_correction.setChecked(True)
            correction_layout.addWidget(self.guided_correction)
            correction_layout.addWidget(self.advanced_correction)
            content_layout.addWidget(correction_group)

            self.file_group = QtWidgets.QGroupBox(tr("start.scan_group"))
            file_layout = QtWidgets.QHBoxLayout(self.file_group)
            self.image_path = QtWidgets.QLineEdit()
            self.browse_button = QtWidgets.QPushButton(tr("start.browse"))
            file_layout.addWidget(self.image_path, 1)
            file_layout.addWidget(self.browse_button)
            content_layout.addWidget(self.file_group)
            self.double_scan = QtWidgets.QCheckBox(tr("double.enable"))
            self.double_scan.setToolTip(tr("double.tip"))
            content_layout.addWidget(self.double_scan)
            self.secondary_group = QtWidgets.QGroupBox(tr("double.secondary"))
            secondary_layout = QtWidgets.QHBoxLayout(self.secondary_group)
            self.secondary_image_path = QtWidgets.QLineEdit()
            self.secondary_browse = QtWidgets.QPushButton(tr("start.browse"))
            secondary_layout.addWidget(self.secondary_image_path, 1)
            secondary_layout.addWidget(self.secondary_browse)
            content_layout.addWidget(self.secondary_group)
            self.secondary_group.setVisible(False)

            purpose_group = QtWidgets.QGroupBox(tr("start.purpose"))
            purpose_layout = QtWidgets.QFormLayout(purpose_group)
            self.mode = QtWidgets.QComboBox()
            self.mode.addItem(tr("start.original"), "original")
            self.mode.addItem(tr("start.negative"), "negative")
            self.xy_allowance = QtWidgets.QDoubleSpinBox()
            self.xy_allowance.setRange(0.0, 10.0)
            self.xy_allowance.setDecimals(2)
            self.xy_allowance.setSingleStep(0.05)
            self.xy_allowance.setValue(0.20)
            self.xy_allowance.setSuffix(tr("start.per_side"))
            self.inner_contours = QtWidgets.QComboBox()
            self.inner_contours.addItem(tr("start.inner_keep"), "keep")
            self.inner_contours.addItem(tr("start.inner_ignore"), "ignore")
            self.inner_contours.addItem(tr("start.inner_select"), "select")
            purpose_layout.addRow(tr("start.mode"), self.mode)
            purpose_layout.addRow(tr("start.allowance"), self.xy_allowance)
            purpose_layout.addRow(tr("start.inner"), self.inner_contours)
            content_layout.addWidget(purpose_group)

            self.orthographic_guide = OrthographicScanGuide()
            content_layout.addWidget(self.orthographic_guide)

            self.scale_group = QtWidgets.QGroupBox(tr("start.scale"))
            scale_layout = QtWidgets.QFormLayout(self.scale_group)
            self.dpi = QtWidgets.QDoubleSpinBox()
            self.dpi.setRange(30.0, 9600.0)
            self.dpi.setDecimals(2)
            self.dpi.setValue(300.0)
            self.dpi.setSuffix(" dpi")
            self.scale_hint = QtWidgets.QLabel(
                tr("start.scale_hint")
            )
            self.scale_hint.setWordWrap(True)
            self._dpi_source = "manual"
            self._dpi_warning_code = None
            self._setting_detected_dpi = False
            self._scanner_profile = load_calibration_profile()
            scale_layout.addRow(tr("start.dpi"), self.dpi)
            scale_layout.addRow(self.scale_hint)
            self.use_scanner_calibration = QtWidgets.QCheckBox(
                tr("grid.use_profile")
            )
            self.use_scanner_calibration.setEnabled(
                False
            )
            self.use_scanner_calibration.setChecked(self._scanner_profile is not None)
            self.use_scanner_calibration.setToolTip(
                tr(
                    "grid.profile_available"
                    if self._scanner_profile is not None
                    else "grid.profile_missing"
                )
            )
            scale_layout.addRow(self.use_scanner_calibration)
            self.grid_calibration = QtWidgets.QPushButton(tr("grid.open"))
            scale_layout.addRow(self.grid_calibration)
            self.paper_wizard = QtWidgets.QPushButton(tr("paper.open"))
            self.paper_wizard.setToolTip(tr("paper.open_tip"))
            scale_layout.addRow(self.paper_wizard)
            self.ruler_calibration = QtWidgets.QPushButton(tr("ruler.open"))
            self.ruler_calibration.setToolTip(tr("ruler.open_tip"))
            scale_layout.addRow(self.ruler_calibration)
            content_layout.addWidget(self.scale_group)

            self.pad_group = QtWidgets.QGroupBox(tr("start.pad"))
            pad_layout = QtWidgets.QFormLayout(self.pad_group)
            self.create_pad = QtWidgets.QCheckBox(tr("start.pad_enable"))
            self.pad_height = QtWidgets.QDoubleSpinBox()
            self.pad_height.setRange(0.01, 10000.0)
            self.pad_height.setDecimals(2)
            self.pad_height.setValue(6.50)
            self.pad_height.setSuffix(" mm")
            pad_layout.addRow(self.create_pad)
            pad_layout.addRow(tr("start.height"), self.pad_height)
            content_layout.addWidget(self.pad_group)
            content_layout.addStretch(1)

            self.message = QtWidgets.QLabel("")
            self.message.setWordWrap(True)
            root.addWidget(self.message)
            buttons = QtWidgets.QDialogButtonBox(
                QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Ok
            )
            self.buttons = buttons
            analyze_button = buttons.button(QtWidgets.QDialogButtonBox.Ok)
            analyze_button.setText(tr("start.analyze"))
            analyze_button.setObjectName("primaryButton")
            self.measure_only_button = buttons.addButton(
                tr("measure.open_only"), QtWidgets.QDialogButtonBox.ActionRole
            )
            self.measure_only_button.setToolTip(tr("tip.measure_open_only"))
            set_button_icon(analyze_button, "scan", 22)
            set_button_icon(self.measure_only_button, "measure", 22)
            set_button_icon(
                buttons.button(QtWidgets.QDialogButtonBox.Cancel), "cancel", 20
            )
            root.addWidget(buttons)

            self.browse_button.clicked.connect(self._browse)
            self.secondary_browse.clicked.connect(self._browse_secondary)
            self.double_scan.toggled.connect(self.secondary_group.setVisible)
            self.image_path.editingFinished.connect(self._read_image_dpi)
            self.dpi.valueChanged.connect(self._dpi_edited)
            self.mode.currentIndexChanged.connect(self._update_mode)
            self.create_pad.toggled.connect(self.pad_height.setEnabled)
            self.theme.currentIndexChanged.connect(self._theme_changed)
            self.grid_calibration.clicked.connect(self._open_grid_calibration)
            self.paper_wizard.clicked.connect(self._open_paper_wizard)
            self.ruler_calibration.clicked.connect(self._open_ruler_calibration)
            buttons.rejected.connect(self.reject)
            buttons.accepted.connect(self._validate_and_accept)
            self.measure_only_button.clicked.connect(self._validate_measure_only)
            self.workflow_steps.stepActivated.connect(self._workflow_step_clicked)
            self._requested_action = "analyze"
            apply_named_icons(self, {
                "browse_button": "folder", "secondary_browse": "folder",
                "grid_calibration": "calibrate", "paper_wizard": "grid",
                "ruler_calibration": "ruler",
            })
            self.pad_height.setEnabled(False)
            self._update_mode()
            self._theme_changed()

        def _workflow_step_clicked(self, step):
            target = (self.scale_group, self.file_group, self.pad_group)[int(step)]
            scroll = self.findChild(QtWidgets.QScrollArea)
            if scroll is not None:
                scroll.ensureWidgetVisible(target, 20, 20)
            target.setFocus(QtCore.Qt.OtherFocusReason)
            if int(step) == 2:
                self.message.setText(tr("setup.create_hint"))

        def _theme_changed(self):
            mode = str(self.theme.currentData())
            apply_theme(self, mode)
            self.orthographic_guide.set_theme(mode)

        def _browse(self):
            path, _selected_filter = QtWidgets.QFileDialog.getOpenFileName(
                self,
                tr("start.choose"),
                "",
                "Bilder (*.png *.jpg *.jpeg *.tif *.tiff)",
            )
            if path:
                self.image_path.setText(path)
                self._read_image_dpi()

        def _open_grid_calibration(self):
            dialog = GridCalibrationDialog(Path(__file__).resolve().parents[2], self)
            dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()

        def _open_paper_wizard(self):
            dialog = PaperCalibrationWizard(Path(__file__).resolve().parents[2], self)
            dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()
            self._scanner_profile = load_calibration_profile()
            self.use_scanner_calibration.setEnabled(False)
            self.use_scanner_calibration.setChecked(self._scanner_profile is not None)

        def _open_ruler_calibration(self):
            dialog = RulerCalibrationDialog(Path(__file__).resolve().parents[2], self)
            dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()
            self._scanner_profile = load_calibration_profile()
            self.use_scanner_calibration.setEnabled(False)
            self.use_scanner_calibration.setChecked(self._scanner_profile is not None)

        def _browse_secondary(self):
            path, _selected_filter = QtWidgets.QFileDialog.getOpenFileName(
                self, tr("double.choose"), "", "Bilder (*.png *.tif *.tiff)"
            )
            if path:
                self.secondary_image_path.setText(path)

        def _dpi_edited(self):
            if not self._setting_detected_dpi:
                self._dpi_source = "manual"

        def _read_image_dpi(self):
            path = Path(self.image_path.text().strip())
            if not path.is_file():
                return
            metadata = read_image_scale(path)
            self._dpi_warning_code = metadata.warning_code
            if metadata.suggested_dpi is not None:
                self._setting_detected_dpi = True
                try:
                    self.dpi.setValue(metadata.suggested_dpi)
                finally:
                    self._setting_detected_dpi = False
                self._dpi_source = metadata.source
                self.scale_hint.setText(tr("start.dpi_detected", dpi=metadata.suggested_dpi))
            else:
                self._dpi_source = "manual"
                self.scale_hint.setText(tr("start.dpi_warning_" + str(metadata.warning_code)))

        def _update_mode(self):
            negative = self.mode.currentData() == "negative"
            self.xy_allowance.setEnabled(negative)
            if negative:
                self.inner_contours.setCurrentIndex(1)
            elif self.inner_contours.currentData() == "ignore":
                self.inner_contours.setCurrentIndex(0)

        def _validate_and_accept(self):
            if not has_usable_calibration(load_calibration_profile()):
                self.message.setText(tr("setup.required_body"))
                return
            path = Path(self.image_path.text().strip())
            if not path.is_file():
                self.message.setText(tr("start.file_missing"))
                return
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
                self.message.setText(tr("start.file_type"))
                return
            if self.double_scan.isChecked():
                secondary = Path(self.secondary_image_path.text().strip())
                if not secondary.is_file():
                    self.message.setText(tr("double.missing"))
                    return
            self.message.setText("")
            self._requested_action = "analyze"
            self.accept()

        def _validate_measure_only(self):
            if not has_usable_calibration(load_calibration_profile()):
                self.message.setText(tr("setup.required_body"))
                return
            path = Path(self.image_path.text().strip())
            if not path.is_file():
                self.message.setText(tr("start.file_missing"))
                return
            self.message.setText("")
            self._requested_action = "measure"
            self.accept()

        @property
        def requested_action(self):
            return self._requested_action

        def options(self) -> StartOptions:
            return StartOptions(
                image_path=Path(self.image_path.text().strip()),
                mode=str(self.mode.currentData()),
                dpi=float(self.dpi.value()),
                xy_allowance_mm=(
                    float(self.xy_allowance.value())
                    if self.mode.currentData() == "negative"
                    else 0.0
                ),
                inner_contours=str(self.inner_contours.currentData()),
                create_pad=bool(self.create_pad.isChecked()),
                pad_height_mm=float(self.pad_height.value()),
                theme_mode=str(self.theme.currentData()),
                dpi_source=self._dpi_source,
                dpi_warning_code=self._dpi_warning_code,
                use_scanner_calibration=bool(
                    self.use_scanner_calibration.isChecked()
                ),
                secondary_image_path=(
                    Path(self.secondary_image_path.text().strip())
                    if self.double_scan.isChecked()
                    else None
                ),
                correction_mode=(
                    "guided" if self.guided_correction.isChecked()
                    else "advanced"
                ),
            )

else:

    class StartDialog:
        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "StartDialog benötigt die von FreeCAD bereitgestellte PySide-Umgebung."
            )
