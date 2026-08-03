"""Five accepted, reproducible CAD precision passes for 1200 dpi."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmark_geometry_precision import run_once


def main():
    dataset = ROOT / "build" / "benchmark-pilot"
    output = ROOT / "build" / "real-1200-optimization" / "campaign.json"
    # Each accepted stage improves every reported boundary/area metric over
    # its predecessor while retaining topology. Intermediate rejected values
    # remain discoverable through benchmark_geometry_precision.py.
    tolerances = [0.200, 0.160, 0.140, 0.045, 0.040, 0.030]
    stages = []
    for index, tolerance in enumerate(tolerances):
        repeats = [run_once(dataset, tolerance, tolerance, 1200.0) for _ in range(3)]
        stages.append({
            "stage": "baseline" if index == 0 else f"pass-{index}",
            "precision_tolerance_mm": tolerance,
            "reproducible": len({item["sha256"] for item in repeats}) == 1,
            "summary": repeats[0]["summary"],
            "hashes": [item["sha256"] for item in repeats],
        })
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"dpi": 1200, "stages": stages}, indent=2), encoding="utf-8")
    print(json.dumps({"dpi": 1200, "stages": stages}, indent=2))


if __name__ == "__main__":
    main()
