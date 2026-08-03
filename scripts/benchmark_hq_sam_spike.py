"""Compare original SAM ViT-B and Light HQ-SAM with identical point prompts.

This is a development benchmark, not a production backend. Model files remain in
the ignored build/models directory and no FreeCAD installation is modified.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.benchmark.metrics import compare_masks


CASES = (
    ("nut", "Scan_20260713 (2).png", (96.0, 705.0)),
    ("washer", "Scan_20260714 (2).png", (590.0, 976.0)),
    ("square", "Scan_20260714 (3).png", (820.0, 1780.0)),
    ("wrench", "Scan_20260714 (4).png", (1040.0, 1700.0)),
    ("box-upper", "Scan_20260715 (3).png", (1300.0, 1050.0)),
    ("box-lower", "Scan_20260715 (3).png", (1300.0, 2550.0)),
)


def _predict(predictor, image_rgb, point):
    started = time.perf_counter()
    predictor.set_image(image_rgb)
    embedding_seconds = time.perf_counter() - started
    started = time.perf_counter()
    masks, scores, _logits = predictor.predict(
        point_coords=np.asarray([point], dtype="float32"),
        point_labels=np.asarray([1], dtype="int32"),
        multimask_output=True,
    )
    prediction_seconds = time.perf_counter() - started
    index = int(np.argmax(scores))
    return masks[index].astype("uint8"), float(scores[index]), {
        "embedding_seconds": embedding_seconds,
        "prediction_seconds": prediction_seconds,
        "total_seconds": embedding_seconds + prediction_seconds,
    }


def _overlay(image_bgr, mask, colour):
    result = image_bgr.copy()
    contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(result, contours, -1, colour, 4, cv2.LINE_AA)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "hq-sam-spike")
    parser.add_argument("--mm-per-pixel", type=float, default=25.4 / 300.0)
    args = parser.parse_args()

    from segment_anything import SamPredictor as BaselinePredictor
    from segment_anything import sam_model_registry as baseline_registry
    import torch
    from segment_anything_hq import SamPredictor as HQPredictor
    from segment_anything_hq import sam_model_registry as hq_registry

    baseline_path = ROOT / "build" / "models" / "sam_vit_b_01ec64.pth"
    hq_path = ROOT / "build" / "models" / "sam_hq_vit_tiny.pth"
    baseline = BaselinePredictor(baseline_registry["vit_b"](checkpoint=str(baseline_path)))
    # The official Tiny checkpoint contains CUDA storage tags and the published
    # builder does not pass map_location. Load explicitly so the CPU spike works.
    hq_model = hq_registry["vit_tiny"](checkpoint=None)
    hq_model.load_state_dict(torch.load(str(hq_path), map_location="cpu"))
    hq = HQPredictor(hq_model)
    args.output.mkdir(parents=True, exist_ok=True)

    report = {
        "purpose": "feasibility spike; original SAM is a comparator, not ground truth",
        "mm_per_pixel": args.mm_per_pixel,
        "models": {
            "baseline": {"type": "sam-vit-b", "bytes": baseline_path.stat().st_size},
            "challenger": {"type": "light-hq-sam-vit-tiny", "bytes": hq_path.stat().st_size},
        },
        "cases": [],
    }
    for name, filename, point in CASES:
        image_path = args.downloads / filename
        if not image_path.is_file():
            report["cases"].append({"name": name, "skipped": "image missing"})
            continue
        image_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        baseline_mask, baseline_score, baseline_timing = _predict(
            baseline, image_rgb, point
        )
        hq_mask, hq_score, hq_timing = _predict(hq, image_rgb, point)
        disagreement = compare_masks(
            baseline_mask,
            hq_mask,
            mm_per_pixel=args.mm_per_pixel,
            cv2=cv2,
            np=np,
        )
        case_dir = args.output / name
        case_dir.mkdir(exist_ok=True)
        cv2.imwrite(str(case_dir / "baseline-mask.png"), baseline_mask * 255)
        cv2.imwrite(str(case_dir / "hq-mask.png"), hq_mask * 255)
        cv2.imwrite(
            str(case_dir / "baseline-overlay.png"),
            _overlay(image_bgr, baseline_mask, (0, 255, 0)),
        )
        cv2.imwrite(
            str(case_dir / "hq-overlay.png"),
            _overlay(image_bgr, hq_mask, (255, 255, 0)),
        )
        item = {
            "name": name,
            "image": filename,
            "point_px": point,
            "baseline_score": baseline_score,
            "hq_score": hq_score,
            "baseline_timing": baseline_timing,
            "hq_timing": hq_timing,
            "mask_disagreement": disagreement.to_dict(),
        }
        report["cases"].append(item)
        print(json.dumps(item), flush=True)
    (args.output / "summary.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
