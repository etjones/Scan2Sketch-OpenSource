"""Small orchestration layer shared by the FreeCAD command and tests."""

from __future__ import annotations

from dataclasses import dataclass

from .core.backends import AnalysisSettings
from .core.calibration import Calibration


@dataclass(frozen=True)
class WorkflowResult:
    analysis: object
    calibration: Calibration


def analyze_start_options(options, backend) -> WorkflowResult:
    calibration = Calibration.from_dpi(options.dpi)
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
    if options.inner_contours == "ignore":
        analysis.geometry.inner_loops = []
        analysis.geometry.circles = [
            circle for circle in analysis.geometry.circles if not circle.is_hole
        ]
        analysis.geometry.metadata["inner_contours_ignored"] = True
    analysis.geometry.metadata.update(
        {
            "workflow_mode": options.mode,
            "xy_allowance_mm": options.xy_allowance_mm,
            "calibration_source": calibration.source,
        }
    )
    return WorkflowResult(analysis, calibration)
