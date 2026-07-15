"""CLI boundary for the isolated OpenCV development backend."""

from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.opencv_backend import OpenCVBackend


parser = argparse.ArgumentParser()
parser.add_argument("--image", required=True)
parser.add_argument("--mm-per-pixel", required=True, type=float)
parser.add_argument("--simplify-mm", required=True, type=float)
parser.add_argument("--output", required=True)
parser.add_argument("--mask-edits")
parser.add_argument("--selection-x", type=float)
parser.add_argument("--selection-y", type=float)
arguments = parser.parse_args()
mask_edits = (
    json.loads(Path(arguments.mask_edits).read_text(encoding="utf-8"))
    if arguments.mask_edits
    else []
)
result = OpenCVBackend().analyze(
    arguments.image,
    Calibration(arguments.mm_per_pixel, "external-workflow"),
    AnalysisSettings(simplify_tolerance_mm=arguments.simplify_mm),
    mask_edits=mask_edits,
    selection_point_px=(arguments.selection_x, arguments.selection_y)
    if arguments.selection_x is not None and arguments.selection_y is not None
    else None,
)
Path(arguments.output).write_text(
    json.dumps(
        {
            "geometry": json.loads(result.geometry.to_json()),
            "diagnostics": result.diagnostics,
        },
        indent=2,
    ),
    encoding="utf-8",
)
