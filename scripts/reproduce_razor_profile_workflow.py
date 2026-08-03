from pathlib import Path
from types import SimpleNamespace
import json
from dataclasses import asdict
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.workflow import analyze_start_options

options = SimpleNamespace(
    image_path=Path.home() / "Downloads" / "razor1200dpi.png",
    secondary_image_path=None, dpi=1200.0, dpi_source="image-metadata",
    dpi_warning_code=None, mode="original", inner_contours="keep",
    xy_allowance_mm=0.0, create_pad=True, pad_height_mm=3.0,
    theme_mode="dark", use_scanner_calibration=True,
)
started = time.perf_counter()
workflow = analyze_start_options(options, ExternalOpenCVBackend(ROOT))
target = ROOT / "build" / "razor-current-profile.json"
target.write_text(json.dumps({"geometry": asdict(workflow.analysis.geometry)}, indent=2), encoding="utf-8")
print(json.dumps({"elapsed_seconds": time.perf_counter() - started,
                  "output": str(target),
                  "scale": workflow.calibration.mm_per_pixel,
                  "points": len(workflow.analysis.geometry.outer_loops[0].normalized_points())}))
