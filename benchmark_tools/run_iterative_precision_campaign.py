"""Auditable accept/reject campaign for deterministic contour precision."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmark_geometry_precision import run_once


ERROR_KEYS = (
    "boundary_mean_mm",
    "boundary_rms_mm",
    "boundary_p95_mm",
    "boundary_max_mm",
    "area_error_percent",
)


def dominates(candidate, incumbent):
    """Require a real Pareto improvement, not a weighted-score trade-off."""
    c, i = candidate["summary"], incumbent["summary"]
    if c["topology_failures"] != 0:
        return False, "topology_failure"
    if c["mean_points"] > i["mean_points"] * 1.05:
        return False, "complexity_regression"
    regressions = [key for key in ERROR_KEYS if c[key] > i[key] + 1e-12]
    improvements = [key for key in ERROR_KEYS if c[key] < i[key] - 1e-12]
    if regressions:
        return False, "metric_regression:" + ",".join(regressions)
    if not improvements:
        return False, "no_measurable_improvement"
    return True, "improved:" + ",".join(improvements)


def repeat(dataset, tolerance):
    runs = [run_once(dataset, 0.20, tolerance) for _ in range(3)]
    return {
        "tolerance_mm": tolerance,
        "reproducible": len({run["sha256"] for run in runs}) == 1,
        "summary": runs[0]["summary"],
        "hashes": [run["sha256"] for run in runs],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=ROOT / "build" / "benchmark-pilot")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Alternate around the deployed 0.060 mm value so a failed direction is
    # immediately retried with a materially different candidate.
    candidates = [
        0.058, 0.062, 0.056, 0.064, 0.054, 0.066, 0.052, 0.068, 0.050,
        0.070, 0.0475, 0.0725, 0.045, 0.075, 0.0425, 0.0775, 0.040,
        0.080, 0.0375, 0.085, 0.035, 0.090, 0.030, 0.100, 0.025,
    ]
    baseline = repeat(args.dataset, 0.060)
    incumbent = baseline
    accepted_count = 0
    attempts = []
    for attempt_number, tolerance in enumerate(candidates, 1):
        candidate = repeat(args.dataset, tolerance)
        if not candidate["reproducible"]:
            accepted, reason = False, "not_reproducible"
        else:
            accepted, reason = dominates(candidate, incumbent)
        if accepted:
            accepted_count += 1
            incumbent = candidate
        attempts.append({
            "attempt": attempt_number,
            "accepted_pass": accepted_count if accepted else None,
            "accepted": accepted,
            "reason": reason,
            **candidate,
        })
    report = {
        "policy": "three identical repeats; Pareto error improvement; <=5% point growth; zero topology failures",
        "baseline": baseline,
        "attempt_count": len(attempts),
        "accepted_count": accepted_count,
        "incumbent": incumbent,
        "attempts": attempts,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "attempt_count": len(attempts),
        "accepted_count": accepted_count,
        "incumbent": incumbent["summary"],
    }, indent=2))


if __name__ == "__main__":
    main()
