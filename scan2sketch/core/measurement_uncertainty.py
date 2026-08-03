"""Conservative uncertainty bookkeeping for scan-derived dimensions."""

from __future__ import annotations

import math


def combine_measurement_uncertainty(
    *,
    mm_per_pixel,
    calibration_source,
    localization_uncertainty_mm,
    model_spread_mm=0.0,
    repeatability_mm=0.0,
):
    """Return independently visible and quadratically combined components."""
    pixel_term = 0.35 * float(mm_per_pixel)
    calibration_term = (
        0.018 if calibration_source == "multi-point-axis-fit"
        else 0.030 if calibration_source == "two-point"
        else max(0.035, 0.75 * float(mm_per_pixel))
    )
    components = {
        "pixel_localization_mm": pixel_term,
        "edge_localization_mm": max(float(localization_uncertainty_mm), pixel_term),
        "scanner_calibration_mm": calibration_term,
        "model_selection_mm": max(0.0, float(model_spread_mm) * 0.5),
        "repeatability_mm": max(0.0, float(repeatability_mm)),
    }
    combined = math.sqrt(sum(value * value for value in components.values()))
    return {
        **components,
        "combined_standard_uncertainty_mm": combined,
        "expanded_uncertainty_95_mm": 2.0 * combined,
    }


def refresh_geometry_measurement_uncertainty(geometry, *, revision=None):
    """Recalculate the displayed uncertainty from the current review state."""
    metadata = geometry.metadata
    previous = metadata.get("measurement_uncertainty", {})
    baseline = metadata.setdefault("measurement_uncertainty_baseline", {
        key: float(previous.get(key, 0.0))
        for key in (
            "edge_localization_mm", "model_selection_mm", "repeatability_mm",
            "scanner_distortion_residual_mm",
        )
    })
    accepted = [
        float(item["uncertainty_mm"])
        for item in metadata.get("primitive_proposals", [])
        if item.get("status") == "accepted"
        and item.get("uncertainty_mm") is not None
    ]
    active = metadata.get("active_segment_hybrid", {})
    selected = []
    for section in active.get("sections", []):
        candidate = next((
            item for item in section.get("candidates", [])
            if item.get("id") == section.get("selected_candidate_id")
        ), None)
        if candidate is not None and candidate.get("uncertainty_mm") is not None:
            selected.append(float(candidate["uncertainty_mm"]))
    localization = (
        max(accepted + selected)
        if accepted or selected
        else float(baseline.get("edge_localization_mm", geometry.mm_per_pixel))
    )
    result = combine_measurement_uncertainty(
        mm_per_pixel=geometry.mm_per_pixel,
        calibration_source=str(metadata.get("calibration_source", "unknown")),
        localization_uncertainty_mm=localization,
        model_spread_mm=2.0 * float(baseline.get("model_selection_mm", 0.0)),
        repeatability_mm=float(baseline.get("repeatability_mm", 0.0)),
    )
    distortion = float(baseline.get("scanner_distortion_residual_mm", 0.0))
    if distortion:
        result["scanner_distortion_residual_mm"] = distortion
        combined = math.sqrt(
            result["combined_standard_uncertainty_mm"] ** 2 + distortion ** 2
        )
        result["combined_standard_uncertainty_mm"] = combined
        result["expanded_uncertainty_95_mm"] = 2.0 * combined
    references = metadata.get("reference_measurements", [])
    constrained = next((
        item for item in reversed(references)
        if item.get("mode") in {"adjust", "calibrate"}
    ), None)
    if constrained is not None:
        reference_term = max(0.0, float(
            constrained.get("measurement_uncertainty_mm", 0.0)
        ))
        result["reference_measurement_mm"] = reference_term
        combined = math.sqrt(
            result["combined_standard_uncertainty_mm"] ** 2
            + reference_term ** 2
        )
        result["combined_standard_uncertainty_mm"] = combined
        result["expanded_uncertainty_95_mm"] = 2.0 * combined
    result["calculation_revision"] = int(
        previous.get("calculation_revision", 0) + 1
        if revision is None else revision
    )
    result["basis"] = (
        "selected-candidates" if accepted or selected else "analysis-baseline"
    )
    metadata["measurement_uncertainty"] = result
    return result
