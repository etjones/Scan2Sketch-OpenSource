"""Small orchestration layer shared by the FreeCAD command and tests."""

from __future__ import annotations

from dataclasses import dataclass
import math

from .core.backends import AnalysisSettings
from .core.calibration import Calibration
from .core.calibration_profile import (
    apply_profile_to_geometry,
    load_calibration_profile,
    profile_scale_factor,
)
from .core.image_metadata import read_image_size
from .core.double_scan import validate_double_scan_files
from .core.cad_regularization import regularize_geometry_for_cad


@dataclass(frozen=True)
class WorkflowResult:
    analysis: object
    calibration: Calibration


def analyze_start_options(options, backend) -> WorkflowResult:
    profile = (
        load_calibration_profile()
        if getattr(options, "use_scanner_calibration", False)
        else None
    )
    factor = profile_scale_factor(profile, options.dpi)
    calibration = Calibration(
        25.4 / (float(options.dpi) * factor),
        "scanner-profile" if factor != 1.0 else "dpi-metadata",
    )
    if getattr(options, "secondary_image_path", None) is not None:
        compatible, reason = validate_double_scan_files(
            options.image_path, options.secondary_image_path
        )
        if not compatible:
            raise ValueError(f"Doppelscan nicht kompatibel: {reason}")
        analysis, overlay_path = backend.analyze_double_scan(
            options.image_path,
            options.secondary_image_path,
            calibration,
            AnalysisSettings(simplify_tolerance_mm=0.20),
        )
        analysis.geometry.metadata["double_scan_overlay_path"] = str(overlay_path)
        return _finish_analysis(options, analysis, calibration)
    return analyze_with_calibration(options, backend, calibration)


def analyze_with_calibration(
    options, backend, calibration, mask_edits=None, selection_point_px=None
) -> WorkflowResult:
    settings = AnalysisSettings(simplify_tolerance_mm=0.20)
    analysis = (
        backend.analyze(options.image_path, calibration, settings)
        if mask_edits is None and selection_point_px is None
        else backend.analyze(
            options.image_path,
            calibration,
            settings,
            mask_edits=mask_edits,
            selection_point_px=selection_point_px,
        )
    )
    return _finish_analysis(options, analysis, calibration)


def _finish_analysis(options, analysis, calibration):
    if options.inner_contours == "ignore":
        analysis.geometry.inner_loops = []
        analysis.geometry.circles = [
            circle for circle in analysis.geometry.circles if not circle.is_hole
        ]
        analysis.geometry.metadata["inner_contours_ignored"] = True
    if getattr(options, "use_scanner_calibration", False):
        profile = load_calibration_profile()
        image_size = read_image_size(options.image_path)
        if profile is not None and image_size is not None and "map" in profile:
            distortion = profile["map"]
            if image_size == (
                distortion.reference_width_px,
                distortion.reference_height_px,
            ):
                analysis.geometry = apply_profile_to_geometry(
                    analysis.geometry,
                    profile,
                    image_height_px=image_size[1],
                )
                uncertainty = analysis.geometry.metadata.get(
                    "measurement_uncertainty"
                )
                if uncertainty is not None:
                    uncertainty["scanner_distortion_residual_mm"] = float(
                        profile.get("distortion_rms_mm", 0.0)
                    )
                    components = [
                        float(value)
                        for key, value in uncertainty.items()
                        if key.endswith("_mm")
                        and key not in {
                            "combined_standard_uncertainty_mm",
                            "expanded_uncertainty_95_mm",
                        }
                    ]
                    combined = math.sqrt(
                        sum(value * value for value in components)
                    )
                    uncertainty["combined_standard_uncertainty_mm"] = combined
                    uncertainty["expanded_uncertainty_95_mm"] = 2.0 * combined
            else:
                analysis.geometry.metadata["scanner_distortion_calibration"] = {
                    "applied": False,
                    "reason": "image-size-mismatch",
                    "profile_size_px": [
                        distortion.reference_width_px,
                        distortion.reference_height_px,
                    ],
                    "image_size_px": list(image_size),
                }
        if profile is not None:
            analysis.geometry.metadata["scanner_scale_calibration"] = {
                "applied": profile_scale_factor(profile, options.dpi) != 1.0,
                "scale_factor": profile_scale_factor(profile, options.dpi),
                "nominal_dpi": float(options.dpi),
                "effective_dpi": float(options.dpi) * profile_scale_factor(profile, options.dpi),
                "profile_path": profile.get("path"),
            }
    # Make scan-scale zig-zags CAD-safe before the correction canvas is built.
    # The user therefore reviews exactly the geometry that reaches Sketcher.
    analysis.geometry = regularize_geometry_for_cad(
        analysis.geometry,
        maximum_displacement_mm=0.08,
    )
    analysis.geometry.metadata.update(
        {
            "workflow_mode": options.mode,
            "xy_allowance_mm": options.xy_allowance_mm,
            "calibration_source": calibration.source,
            "dpi_source": getattr(options, "dpi_source", "manual"),
            "dpi_warning_code": getattr(options, "dpi_warning_code", None),
        }
    )
    return WorkflowResult(analysis, calibration)
