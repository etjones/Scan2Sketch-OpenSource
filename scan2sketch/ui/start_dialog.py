"""Start options for the first integrated Scan2Sketch workflow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .theme import theme_labels, apply_theme, current_theme_mode
from .orthographic_guide import OrthographicScanGuide
from ..i18n import tr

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


if QtWidgets is not None:

    class StartDialog(QtWidgets.QDialog):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle(tr("start.title"))
            self.resize(760, 760)
            root = QtWidgets.QVBoxLayout(self)

            appearance = QtWidgets.QHBoxLayout()
            appearance.addWidget(QtWidgets.QLabel(tr("start.appearance")))
            self.theme = QtWidgets.QComboBox()
            for label, value in theme_labels():
                self.theme.addItem(label, value)
            selected_theme = self.theme.findData(current_theme_mode())
            self.theme.setCurrentIndex(max(0, selected_theme))
            appearance.addWidget(self.theme)
            appearance.addStretch(1)
            root.addLayout(appearance)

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
            root.addLayout(workflow_row)

            file_group = QtWidgets.QGroupBox(tr("start.scan_group"))
            file_layout = QtWidgets.QHBoxLayout(file_group)
            self.image_path = QtWidgets.QLineEdit()
            self.browse_button = QtWidgets.QPushButton(tr("start.browse"))
            file_layout.addWidget(self.image_path, 1)
            file_layout.addWidget(self.browse_button)
            root.addWidget(file_group)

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
            root.addWidget(purpose_group)

            self.orthographic_guide = OrthographicScanGuide()
            root.addWidget(self.orthographic_guide)

            scale_group = QtWidgets.QGroupBox(tr("start.scale"))
            scale_layout = QtWidgets.QFormLayout(scale_group)
            self.dpi = QtWidgets.QDoubleSpinBox()
            self.dpi.setRange(30.0, 9600.0)
            self.dpi.setDecimals(2)
            self.dpi.setValue(300.0)
            self.dpi.setSuffix(" dpi")
            self.scale_hint = QtWidgets.QLabel(
                tr("start.scale_hint")
            )
            self.scale_hint.setWordWrap(True)
            scale_layout.addRow(tr("start.dpi"), self.dpi)
            scale_layout.addRow(self.scale_hint)
            root.addWidget(scale_group)

            pad_group = QtWidgets.QGroupBox(tr("start.pad"))
            pad_layout = QtWidgets.QFormLayout(pad_group)
            self.create_pad = QtWidgets.QCheckBox(tr("start.pad_enable"))
            self.pad_height = QtWidgets.QDoubleSpinBox()
            self.pad_height.setRange(0.01, 10000.0)
            self.pad_height.setDecimals(2)
            self.pad_height.setValue(6.50)
            self.pad_height.setSuffix(" mm")
            pad_layout.addRow(self.create_pad)
            pad_layout.addRow(tr("start.height"), self.pad_height)
            root.addWidget(pad_group)

            self.message = QtWidgets.QLabel("")
            self.message.setWordWrap(True)
            root.addWidget(self.message)
            buttons = QtWidgets.QDialogButtonBox(
                QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Ok
            )
            analyze_button = buttons.button(QtWidgets.QDialogButtonBox.Ok)
            analyze_button.setText(tr("start.analyze"))
            analyze_button.setObjectName("primaryButton")
            root.addWidget(buttons)

            self.browse_button.clicked.connect(self._browse)
            self.mode.currentIndexChanged.connect(self._update_mode)
            self.create_pad.toggled.connect(self.pad_height.setEnabled)
            self.theme.currentIndexChanged.connect(self._theme_changed)
            buttons.rejected.connect(self.reject)
            buttons.accepted.connect(self._validate_and_accept)
            self.pad_height.setEnabled(False)
            self._update_mode()
            self._theme_changed()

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

        def _update_mode(self):
            negative = self.mode.currentData() == "negative"
            self.xy_allowance.setEnabled(negative)
            if negative:
                self.inner_contours.setCurrentIndex(1)
            elif self.inner_contours.currentData() == "ignore":
                self.inner_contours.setCurrentIndex(0)

        def _validate_and_accept(self):
            path = Path(self.image_path.text().strip())
            if not path.is_file():
                self.message.setText(tr("start.file_missing"))
                return
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
                self.message.setText(tr("start.file_type"))
                return
            self.message.setText("")
            self.accept()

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
            )

else:

    class StartDialog:
        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "StartDialog benötigt die von FreeCAD bereitgestellte PySide-Umgebung."
            )
