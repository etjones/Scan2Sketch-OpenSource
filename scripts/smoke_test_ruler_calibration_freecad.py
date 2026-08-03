import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scan2sketch.core.calibration_profile import load_calibration_profile, profile_scale_factor
from scan2sketch.ui.start_dialog import StartDialog
from scan2sketch.ui.paper_calibration_wizard import PaperCalibrationWizard
from scan2sketch.ui.calibration_setup_dialog import CalibrationSetupDialog, ensure_calibration_setup
try:
    from PySide import QtWidgets
except ImportError:
    from PySide6 import QtWidgets

profile = load_calibration_profile()
assert profile is not None
assert abs(profile_scale_factor(profile) - 1.023350422690922) < 1e-10
assert "map" in profile
application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
dialog = StartDialog()
assert dialog.ruler_calibration.text()
assert dialog.paper_wizard.text()
assert dialog.use_scanner_calibration.isChecked()
assert not dialog.use_scanner_calibration.isEnabled()
dialog.close()
assert ensure_calibration_setup() is True
setup = CalibrationSetupDialog(ROOT)
assert setup.isModal()
setup.close()
wizard = PaperCalibrationWizard(ROOT)
assert wizard.file_edits[300] is not None and wizard.file_edits[600] is not None
assert not wizard._instruction_pixmap(20).isNull()
wizard.show()
application.processEvents()
(ROOT / "build").mkdir(exist_ok=True)
assert wizard.grab().save(str(ROOT / "build" / "paper-calibration-wizard-smoke.png"))
wizard.close()
print("RULER_PROFILE_AND_UI_IMPORT_OK")
