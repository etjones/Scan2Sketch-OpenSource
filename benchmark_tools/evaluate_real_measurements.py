"""Compare current Scan2Sketch geometry with manually measured real parts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]


def _geometry(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))["geometry"]


def _outer_points(geometry):
    return np.asarray(
        [[point["x_mm"], point["y_mm"]] for point in geometry["outer_loops"][0]["points"]],
        dtype="float32",
    )


def _oriented_dimensions(geometry):
    return sorted(float(value) for value in cv2.minAreaRect(_outer_points(geometry))[1])


def _hole_diameter(geometry):
    holes = [circle for circle in geometry["circles"] if circle["is_hole"]]
    return 2.0 * holes[0]["radius_mm"] if holes else None


def _outer_circle_diameter(geometry):
    proposals = geometry.get("metadata", {}).get("primitive_proposals", [])
    circles = [item["circle"] for item in proposals if item["kind"] == "outer_circle"]
    return 2.0 * circles[0]["radius_mm"] if circles else None


def _comparison(label, measured, predicted, uncertainty, *, comparable=True):
    return {
        "label": label,
        "measured_mm": measured,
        "measurement_uncertainty_mm": uncertainty,
        "predicted_mm": predicted,
        "signed_error_mm": None if predicted is None else predicted - measured,
        "absolute_error_mm": None if predicted is None else abs(predicted - measured),
        "directly_comparable": comparable,
    }


def evaluate(measurements_path: Path, results_dir: Path):
    reference = json.loads(measurements_path.read_text(encoding="utf-8"))["parts"]
    nut = _geometry(results_dir / "nut.json")
    washer = _geometry(results_dir / "washer.json")
    square = _geometry(results_dir / "square.json")
    nut_dims = _oriented_dimensions(nut)
    square_dims = _oriented_dimensions(square)
    values = {
        "nut": [
            _comparison("width_across_flats", 7.8, nut_dims[0], 0.1),
            _comparison(
                "minimum_internal_diameter",
                4.3,
                _hole_diameter(nut),
                0.2,
                comparable=False,
            ),
        ],
        "washer": [
            _comparison("outer_diameter", 24.0, _outer_circle_diameter(washer), 0.1),
            _comparison("inner_diameter", 13.2, _hole_diameter(washer), 0.1),
        ],
        "square": [
            _comparison("short_side", 25.7, square_dims[0], 0.1),
            _comparison("long_side", 25.85, square_dims[1], 0.1),
        ],
    }
    comparable = [item for group in values.values() for item in group if item["directly_comparable"]]
    return {
        "comparisons": values,
        "summary": {
            "directly_comparable_measurements": len(comparable),
            "mean_absolute_error_mm": float(np.mean([item["absolute_error_mm"] for item in comparable])),
            "maximum_absolute_error_mm": float(np.max([item["absolute_error_mm"] for item in comparable])),
        },
        "interpretation": {
            "nut_hole": "Not scored: the scan sees the upper chamfer/thread entrance, while the caliper value is the minimum functional opening.",
            "calibration": "The source PNG scale of 0.0846667 mm/px (300 dpi) was used without fitting it to these measurements.",
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--measurements",
        type=Path,
        default=ROOT / "benchmark_tools" / "real_reference_measurements.json",
    )
    parser.add_argument("--results-dir", type=Path, default=ROOT / "build" / "real-reference")
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "real-reference" / "comparison.json")
    args = parser.parse_args()
    report = evaluate(args.measurements, args.results_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
