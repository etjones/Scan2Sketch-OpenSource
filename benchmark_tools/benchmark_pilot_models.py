"""Run original SAM and Light HQ-SAM against CAD-derived pilot ground truth."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.benchmark.metrics import compare_masks


def predictor_pair():
    from segment_anything import SamPredictor as SamPredictor
    from segment_anything import sam_model_registry
    from segment_anything_hq import SamPredictor as HQPredictor
    from segment_anything_hq import sam_model_registry as hq_registry

    baseline_path = ROOT / "build" / "models" / "sam_vit_b_01ec64.pth"
    hq_path = ROOT / "build" / "models" / "sam_hq_vit_tiny.pth"
    baseline = SamPredictor(sam_model_registry["vit_b"](checkpoint=str(baseline_path)))
    hq_model = hq_registry["vit_tiny"](checkpoint=None)
    hq_model.load_state_dict(torch.load(str(hq_path), map_location="cpu"))
    return baseline, HQPredictor(hq_model)


def prompt_from_mask(mask):
    distance = cv2.distanceTransform((mask > 0).astype("uint8"), cv2.DIST_L2, 5)
    _minimum, _maximum, _min_location, max_location = cv2.minMaxLoc(distance)
    return [float(max_location[0]), float(max_location[1])]


def predict(predictor, image_rgb, prompt):
    started = time.perf_counter()
    predictor.set_image(image_rgb)
    masks, scores, _ = predictor.predict(
        point_coords=np.asarray([prompt], dtype="float32"),
        point_labels=np.asarray([1], dtype="int32"),
        multimask_output=True,
    )
    elapsed = time.perf_counter() - started
    index = int(np.argmax(scores))
    return masks[index].astype("uint8") * 255, float(scores[index]), elapsed


def main():
    dataset = ROOT / "build" / "benchmark-pilot"
    output = ROOT / "build" / "benchmark-pilot-results"
    output.mkdir(parents=True, exist_ok=True)
    baseline, hq = predictor_pair()
    report = {"schema_version": "1.0", "cases": []}
    for part_dir in sorted((dataset / "parts").glob("part_*")):
        view = part_dir / "views" / "view_000"
        image_bgr = cv2.imread(str(view / "scanner_shadow.png"), cv2.IMREAD_COLOR)
        reference = cv2.imread(str(view / "ideal_binary_mask.png"), cv2.IMREAD_GRAYSCALE)
        prompt = prompt_from_mask(reference)
        case = {"part_id": part_dir.name, "view": "view_000", "prompt_px": prompt, "models": {}}
        for name, predictor in (("sam-vit-b", baseline), ("light-hq-sam", hq)):
            prediction, score, seconds = predict(
                predictor, cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB), prompt
            )
            model_dir = output / name / "parts" / part_dir.name / "views" / "view_000"
            model_dir.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(model_dir / "mask.png"), prediction)
            metrics = compare_masks(
                reference, prediction, mm_per_pixel=25.4 / 300.0, cv2=cv2, np=np
            )
            case["models"][name] = {
                "predicted_score": score, "seconds": seconds, "metrics": metrics.to_dict()
            }
        report["cases"].append(case)
        print(json.dumps(case), flush=True)
    for model_name in ("sam-vit-b", "light-hq-sam"):
        values = [case["models"][model_name] for case in report["cases"]]
        report.setdefault("summary", {})[model_name] = {
            "mean_seconds": float(np.mean([item["seconds"] for item in values])),
            "mean_iou": float(np.mean([item["metrics"]["intersection_over_union"] for item in values])),
            "mean_boundary_p95_mm": float(np.mean([item["metrics"]["boundary_p95_mm"] for item in values])),
            "topology_failures": sum(
                item["metrics"]["component_delta"] != 0 or item["metrics"]["hole_delta"] != 0
                for item in values
            ),
        }
    (output / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
