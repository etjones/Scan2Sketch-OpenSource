"""Measure first analysis versus repeated prompts on the same SAM crop."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.sam_backend import SAMBackend


backend = SAMBackend(ROOT / "build" / "models" / "sam_vit_b_01ec64.pth")
arguments = (
    Path.home() / "Downloads" / "Scan_20260714 (2).png",
    Calibration.from_dpi(300.0),
    [499, 768, 417, 421],
    AnalysisSettings(simplify_tolerance_mm=0.20),
)
prompts = {
    "positive_points_px": [(697, 870), (697, 1080), (590, 976), (805, 976)],
    "negative_points_px": [(697, 976)],
}
first, _first_mask = backend.analyze_box(*arguments, **prompts)
second, _second_mask = backend.analyze_box(*arguments, **prompts)
report = {
    "first": {
        "embedding_seconds": first.diagnostics["embedding_seconds"],
        "prediction_seconds": first.diagnostics["prediction_seconds"],
        "total_seconds": first.diagnostics["inference_seconds"],
        "cache_hit": first.diagnostics["embedding_cache_hit"],
    },
    "repeated_prompt": {
        "embedding_seconds": second.diagnostics["embedding_seconds"],
        "prediction_seconds": second.diagnostics["prediction_seconds"],
        "total_seconds": second.diagnostics["inference_seconds"],
        "cache_hit": second.diagnostics["embedding_cache_hit"],
    },
}
target = ROOT / "build" / "sam-benchmark" / "prompt_cache.json"
target.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
