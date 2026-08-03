"""Evaluate predicted masks against the immutable CAD-derived pilot masks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.benchmark.metrics import compare_masks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=ROOT / "build" / "benchmark-pilot")
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.dataset / "manifest.json").read_text(encoding="utf-8"))
    cases = []
    for part in manifest["parts"]:
        for view in part["views"]:
            relative = Path("parts") / part["part_id"] / "views" / view["view"]
            reference_path = args.dataset / relative / "ideal_binary_mask.png"
            prediction_path = args.predictions / relative / "mask.png"
            if not prediction_path.is_file():
                cases.append({"part_id": part["part_id"], "view": view["view"], "status": "missing"})
                continue
            reference = cv2.imread(str(reference_path), cv2.IMREAD_GRAYSCALE)
            prediction = cv2.imread(str(prediction_path), cv2.IMREAD_GRAYSCALE)
            metrics = compare_masks(
                reference, prediction, mm_per_pixel=25.4 / view["dpi"], cv2=cv2, np=np
            )
            cases.append({
                "part_id": part["part_id"], "view": view["view"], "status": "evaluated",
                "dpi": view["dpi"], "metrics": metrics.to_dict(),
            })
    evaluated = [item for item in cases if item["status"] == "evaluated"]
    metric_names = list(evaluated[0]["metrics"]) if evaluated else []
    summary = {
        name: float(np.mean([item["metrics"][name] for item in evaluated]))
        for name in metric_names
    }
    payload = {"schema_version": "1.0", "evaluated": len(evaluated), "summary_mean": summary, "cases": cases}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"evaluated": len(evaluated), "missing": len(cases) - len(evaluated)}))


if __name__ == "__main__":
    main()
