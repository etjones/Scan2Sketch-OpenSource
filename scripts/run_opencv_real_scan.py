"""Analyze the provided real nut scan in the isolated OpenCV environment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.opencv_backend import OpenCVBackend


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "image",
        nargs="?",
        type=Path,
        default=Path.home() / "Downloads" / "Scan_20260713 (2).png",
    )
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build" / "opencv-real")
    args = parser.parse_args()
    calibration = Calibration.from_dpi(300.0)
    backend = OpenCVBackend()
    result = backend.analyze(args.image, calibration, AnalysisSettings())
    args.output_dir.mkdir(parents=True, exist_ok=True)
    overlay = args.output_dir / "nut_overlay.png"
    report = args.output_dir / "nut_analysis.json"
    backend.render_overlay(args.image, result, overlay)
    payload = {
        "geometry": json.loads(result.geometry.to_json()),
        "diagnostics": result.diagnostics,
        "overlay": str(overlay),
    }
    report.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
