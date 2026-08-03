"""Mandatory first-run scanner calibration chooser."""
from pathlib import Path

from ..core.calibration_profile import has_usable_calibration, load_calibration_profile
from ..i18n import tr
from .grid_calibration_dialog import GridCalibrationDialog
from .paper_calibration_wizard import PaperCalibrationWizard
from .ruler_calibration_dialog import RulerCalibrationDialog
from .theme import apply_theme, current_theme_mode
from .icons import WorkflowSteps, icon, set_button_icon

try:
    from PySide import QtCore, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        QtWidgets = None


if QtWidgets is not None:
    _setup_dialog = None

    class CalibrationSetupDialog(QtWidgets.QDialog):
        def __init__(self, project_root, parent=None):
            super().__init__(parent)
            self.project_root = Path(project_root)
            self.setWindowTitle(tr("setup.title"))
            self.resize(720, 560)
            self.setModal(True)
            layout = QtWidgets.QVBoxLayout(self)
            layout.addWidget(WorkflowSteps((
                tr("setup.step_calibrate"), tr("setup.step_analyze"), tr("setup.step_create")
            ), active=0, enabled_steps=(0,)))
            title = QtWidgets.QLabel(tr("setup.headline"))
            font = title.font(); font.setPointSize(font.pointSize() + 5); font.setBold(True); title.setFont(font)
            layout.addWidget(title)
            intro = QtWidgets.QLabel(tr("setup.body")); intro.setWordWrap(True); layout.addWidget(intro)
            lock = QtWidgets.QFrame(); lock.setObjectName("calibrationLock")
            lock_row = QtWidgets.QHBoxLayout(lock)
            lock_icon = QtWidgets.QLabel(); lock_icon.setPixmap(icon("calibrate").pixmap(42, 42)); lock_row.addWidget(lock_icon)
            self.status = QtWidgets.QLabel(tr("setup.locked")); self.status.setWordWrap(True); lock_row.addWidget(self.status, 1); layout.addWidget(lock)
            self._add_choice(layout, tr("setup.paper_title"), tr("setup.paper_body"), self._paper, "grid", recommended=True)
            self._add_choice(layout, tr("setup.ruler_title"), tr("setup.ruler_body"), self._ruler, "ruler")
            self._add_choice(layout, tr("setup.auto_title"), tr("setup.auto_body"), self._automatic, "calibrate")
            layout.addStretch(1)
            buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
            buttons.rejected.connect(self.reject); layout.addWidget(buttons)
            apply_theme(self, current_theme_mode())

        def _add_choice(self, layout, title, body, callback, icon_name, recommended=False):
            group = QtWidgets.QGroupBox(
                title + (" - " + tr("setup.recommended") if recommended else "")
            )
            row = QtWidgets.QHBoxLayout(group)
            image = QtWidgets.QLabel(); image.setPixmap(icon(icon_name).pixmap(38, 38)); row.addWidget(image)
            description = QtWidgets.QLabel(body); description.setWordWrap(True); row.addWidget(description, 1)
            button = QtWidgets.QPushButton(tr("setup.choose")); set_button_icon(button, icon_name, 22); button.clicked.connect(callback); row.addWidget(button)
            layout.addWidget(group)

        def _run(self, dialog_class):
            dialog = dialog_class(self.project_root, self)
            dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()
            if has_usable_calibration(load_calibration_profile()):
                self.status.setText(tr("setup.success"))
                self.accept()
            else:
                self.status.setText(tr("setup.still_locked"))

        def _paper(self): self._run(PaperCalibrationWizard)
        def _ruler(self): self._run(RulerCalibrationDialog)
        def _automatic(self): self._run(GridCalibrationDialog)


    def ensure_calibration_setup(parent=None, project_root=None):
        if has_usable_calibration():
            return True
        root = Path(project_root) if project_root else Path(__file__).resolve().parents[2]
        dialog = CalibrationSetupDialog(root, parent)
        accepted = dialog.exec() if hasattr(dialog, "exec") else dialog.exec_()
        return bool(accepted and has_usable_calibration())


    def show_calibration_setup(parent=None, project_root=None):
        """Open first-run setup after FreeCAD finished switching workbenches."""
        global _setup_dialog
        from .welcome import show_welcome_page

        if has_usable_calibration():
            show_welcome_page()
            return None
        if _setup_dialog is not None and _setup_dialog.isVisible():
            _setup_dialog.raise_()
            _setup_dialog.activateWindow()
            return _setup_dialog
        root = Path(project_root) if project_root else Path(__file__).resolve().parents[2]
        dialog = CalibrationSetupDialog(root, parent)
        _setup_dialog = dialog

        def finished(result):
            global _setup_dialog
            _setup_dialog = None
            if result and has_usable_calibration():
                show_welcome_page()

        dialog.finished.connect(finished)
        dialog.open()
        return dialog
else:
    def ensure_calibration_setup(*_args, **_kwargs):
        return False

    def show_calibration_setup(*_args, **_kwargs):
        return None
