"""Exercise candidate selection and the real Accept button on the nut scan."""

from pathlib import Path
from types import SimpleNamespace
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from PySide import QtWidgets
except ImportError:
    from PySide6 import QtWidgets

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.ui.correction_dialog import CorrectionDialog
from scan2sketch.workflow import analyze_start_options


image_path = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path.home() / "Downloads" / "mutter1200dpi.png"
)
options = SimpleNamespace(
    image_path=image_path,
    secondary_image_path=None,
    dpi=1200.0,
    dpi_source="image-metadata",
    dpi_warning_code=None,
    mode="original",
    inner_contours="include",
    xy_allowance_mm=0.0,
    create_pad=False,
    pad_height_mm=4.0,
    theme_mode="dark",
    use_scanner_calibration=False,
)

application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
workflow = analyze_start_options(options, ExternalOpenCVBackend(ROOT))
preview = workflow.analysis.geometry.metadata["display_image_path"]
dialog = CorrectionDialog(preview, workflow.analysis, theme_mode="dark")
dialog.show()
application.processEvents()

pending = [
    proposal
    for proposal in dialog.geometry.metadata.get("primitive_proposals", [])
    if proposal.get("status") == "pending"
]
results = []
for proposal in pending:
    if proposal.get("kind") not in {
        "hole_circle", "outer_circle", "outer_regular_polygon"
    }:
        continue
    reference = f"proposal:{proposal['id']}"
    selected = dialog.primitive_review.select_reference(reference)
    enabled_before = dialog.primitive_review.accept_button.isEnabled()
    dialog.primitive_review.accept_button.click()
    application.processEvents()
    current = next(
        item
        for item in dialog.geometry.metadata.get("primitive_proposals", [])
        if item.get("id") == proposal["id"]
    )
    results.append({
        "id": proposal["id"],
        "kind": proposal["kind"],
        "selected": selected,
        "enabled_before": enabled_before,
        "status_after": current.get("status"),
        "circle_count": len(dialog.geometry.circles),
        "outer_loop_count": len(dialog.geometry.outer_loops),
    })
    dialog.primitive_review.undo_button.click()
    application.processEvents()

dialog.close()
print(json.dumps(results))
