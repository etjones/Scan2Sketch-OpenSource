"""Bounded, preview-visible polygon regularization for robust OCC edges."""

from __future__ import annotations

from copy import deepcopy

from .models import ContourLoop, ScanGeometry
from .simplify import simplify_closed
from .validation import validate_scan_geometry
from .cad_primitives import decompose_loop_to_lines_and_arcs, serialize_segment_loop


def regularize_geometry_for_cad(
    geometry: ScanGeometry,
    *,
    maximum_displacement_mm: float = 0.08,
) -> ScanGeometry:
    """Collapse scan-scale zig-zags before the correction canvas is shown.

    The returned loops are the ones shown to the user and later written to the
    sketch.  This is deliberately *not* an export-time transformation.  RDP's
    maximum point-to-segment deviation is bounded in millimetres, and the
    complete result is topology-validated before it is accepted.
    """
    if maximum_displacement_mm <= 0:
        return deepcopy(geometry)
    result = deepcopy(geometry)
    diagnostics = []
    primitive_plans = []
    for role, loops in (("outer", result.outer_loops), ("inner", result.inner_loops)):
        for index, loop in enumerate(loops):
            before = loop.normalized_points()
            if len(before) < 4:
                continue
            simplified = simplify_closed(before, maximum_displacement_mm)
            loops[index] = ContourLoop(
                simplified,
                is_hole=loop.is_hole,
                closed=loop.closed,
            )
            diagnostics.append({
                "role": role,
                "index": index,
                "source_points": len(before),
                "result_points": len(simplified),
                "maximum_displacement_mm": float(maximum_displacement_mm),
            })
            primitive = decompose_loop_to_lines_and_arcs(
                loops[index], maximum_arc_error_mm=maximum_displacement_mm
            )
            if primitive is not None:
                segment_loop, preview_loop, primitive_details = primitive
                loops[index] = preview_loop
                primitive_plans.append({
                    "role": role,
                    "index": index,
                    "applied_loop_points_mm": [
                        [point.x_mm, point.y_mm]
                        for point in preview_loop.normalized_points()
                    ],
                    "segment_loop": serialize_segment_loop(segment_loop),
                    "diagnostics": primitive_details,
                    "previewed_exact_primitives": True,
                })
    report = validate_scan_geometry(result)
    if not report.valid:
        fallback = deepcopy(geometry)
        fallback.metadata["cad_regularization"] = {
            "applied": False,
            "reason": "topology-validation-failed",
            "maximum_displacement_mm": float(maximum_displacement_mm),
        }
        return fallback
    result.metadata["cad_regularization"] = {
        "applied": True,
        "preview_is_canonical": True,
        "maximum_displacement_mm": float(maximum_displacement_mm),
        "loops": diagnostics,
    }
    if primitive_plans:
        result.metadata["cad_primitive_plans"] = primitive_plans
    return result
