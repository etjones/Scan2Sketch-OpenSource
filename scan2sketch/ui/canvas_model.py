"""Qt-independent conversion of neutral millimetre geometry to canvas overlays."""

from __future__ import annotations

from dataclasses import dataclass
import math

from ..core.models import ScanGeometry
from ..i18n import tr


@dataclass(frozen=True)
class OverlayPath:
    kind: str
    points_px: tuple[tuple[float, float], ...]
    closed: bool
    section_id: str | None = None
    tooltip: str = ""
    uncertainty_mm: float | None = None


def candidate_display_state(reference, selected_reference, show_all):
    """Qt-independent visibility contract for visual candidate review."""
    selected = bool(reference and reference == selected_reference)
    return {
        "visible": selected or bool(show_all),
        "selected": selected,
        "opacity": 1.0 if selected else 0.42,
        "line_width": 4.5 if selected else 2.0,
        "dashed": not selected,
    }


def _pixel(point, image_height: int, mm_per_pixel: float):
    return (
        point.x_mm / mm_per_pixel,
        image_height - 1 - point.y_mm / mm_per_pixel,
    )


def build_canvas_overlays(
    geometry: ScanGeometry,
    diagnostics: dict[str, object],
    image_height: int,
) -> list[OverlayPath]:
    scale = geometry.mm_per_pixel
    overlays = []
    inner_references = {
        int(proposal["target_inner_loop_index"]): f"proposal:{proposal['id']}"
        for proposal in geometry.metadata.get("primitive_proposals", [])
        if proposal.get("kind") == "inner_contour"
        and proposal.get("status") == "pending"
        and proposal.get("target_inner_loop_index") is not None
    }
    circle_references = {}
    outer_references = {}
    for proposal in geometry.metadata.get("primitive_proposals", []):
        if (
            proposal.get("kind") == "hole_circle"
            and proposal.get("status") == "pending"
            and proposal.get("target_circle_index") is not None
        ):
            index = int(proposal["target_circle_index"])
            current = circle_references.get(index)
            if current is None or proposal.get("recommended"):
                circle_references[index] = f"proposal:{proposal['id']}"
        if (
            proposal.get("kind") == "outer_circle"
            and proposal.get("status") == "pending"
            and proposal.get("target_loop_index") is not None
        ):
            index = int(proposal["target_loop_index"])
            current = outer_references.get(index)
            if current is None or proposal.get("recommended"):
                outer_references[index] = f"proposal:{proposal['id']}"
    offset_active = float(geometry.metadata.get("xy_offset_mm", 0.0)) > 0
    for index, points in enumerate(geometry.metadata.get("source_outer_loops_mm", [])):
        overlays.append(
            OverlayPath(
                "outer",
                tuple(
                    (x_mm / scale, image_height - 1 - y_mm / scale)
                    for x_mm, y_mm in points
                ),
                True,
                tooltip=tr("canvas.original", index=index + 1),
            )
        )
    for index, circle in enumerate(geometry.metadata.get("source_outer_circles", [])):
        center_x, center_y = circle["center"]
        radius = float(circle["radius_mm"])
        points = tuple(
            (
                (center_x + radius * math.cos(2 * math.pi * step / 96)) / scale,
                image_height - 1 - (center_y + radius * math.sin(2 * math.pi * step / 96)) / scale,
            )
            for step in range(96)
        )
        overlays.append(OverlayPath("outer", points, True, tooltip=tr("canvas.original_circle", index=index + 1)))
    for index, loop in enumerate(geometry.outer_loops):
        overlays.append(
            OverlayPath(
                "target" if offset_active else "outer",
                tuple(_pixel(point, image_height, scale) for point in loop.normalized_points()),
                True,
                section_id=outer_references.get(index),
                tooltip=tr("canvas.outer", index=index + 1),
            )
        )
    for index, loop in enumerate(geometry.inner_loops):
        overlays.append(
            OverlayPath(
                "hole",
                tuple(_pixel(point, image_height, scale) for point in loop.normalized_points()),
                True,
                section_id=inner_references.get(index),
                tooltip=tr("canvas.inner", index=index + 1),
            )
        )
    for index, circle in enumerate(geometry.circles):
        points = []
        for step in range(96):
            angle = 2.0 * math.pi * step / 96
            x_mm = circle.center.x_mm + circle.radius_mm * math.cos(angle)
            y_mm = circle.center.y_mm + circle.radius_mm * math.sin(angle)
            points.append((x_mm / scale, image_height - 1 - y_mm / scale))
        overlays.append(
            OverlayPath(
                "hole" if circle.is_hole else ("target" if offset_active else "outer"),
                tuple(points),
                True,
                section_id=circle_references.get(index) if circle.is_hole else None,
                tooltip=tr("canvas.circle_hole" if circle.is_hole else "canvas.outer_circle", index=index + 1),
            )
        )
    for proposal in geometry.metadata.get("primitive_proposals", []):
        if proposal.get("status") != "pending":
            continue
        if (
            proposal.get("kind") in {"outer_circle", "hole_circle", "inner_contour"}
            and proposal.get("circle")
        ):
            circle = proposal["circle"]
            center = circle["center"]
            radius = float(circle["radius_mm"])
            points = []
            for step in range(96):
                angle = 2.0 * math.pi * step / 96
                x_mm = float(center["x_mm"]) + radius * math.cos(angle)
                y_mm = float(center["y_mm"]) + radius * math.sin(angle)
                points.append((x_mm / scale, image_height - 1 - y_mm / scale))
            rms = float(circle["rms_residual_mm"])
            maximum = float(circle["max_residual_mm"])
            tooltip = tr(
                "canvas.hole_circle_proposal"
                if proposal.get("kind") in {"hole_circle", "inner_contour"}
                else "canvas.circle_proposal",
                diameter=2.0 * radius, rms=rms, maximum=maximum,
            )
            closed = True
        elif proposal.get("kind") == "inner_contour":
            points = [
                (
                    float(x_mm) / scale,
                    image_height - 1 - float(y_mm) / scale,
                )
                for x_mm, y_mm in proposal.get("contour_points_mm", [])
            ]
            rms = maximum = 0.0
            tooltip = tr("canvas.inner_review")
            closed = True
        elif proposal.get("kind") == "outer_line":
            line = proposal["line"]
            points = [
                (
                    float(line[key]["x_mm"]) / scale,
                    image_height - 1 - float(line[key]["y_mm"]) / scale,
                )
                for key in ("start", "end")
            ]
            rms = float(line["rms_residual_mm"])
            maximum = float(line["max_residual_mm"])
            tooltip = tr("canvas.line_proposal", rms=rms, maximum=maximum)
            closed = False
        elif proposal.get("kind") == "outer_regular_polygon":
            polygon = proposal["polygon"]
            points = [
                (
                    float(vertex["x_mm"]) / scale,
                    image_height - 1 - float(vertex["y_mm"]) / scale,
                )
                for vertex in polygon["vertices"]
            ]
            rms = float(polygon["rms_residual_mm"])
            maximum = float(polygon["max_residual_mm"])
            tooltip = tr(
                "canvas.regular_polygon_proposal",
                sides=int(polygon["sides"]),
                rms=rms,
                maximum=maximum,
            )
            closed = True
        else:
            continue
        overlays.append(
            OverlayPath(
                "proposal",
                tuple(points),
                closed,
                section_id=f"proposal:{proposal['id']}",
                tooltip=tooltip,
                uncertainty_mm=float(
                    proposal.get("uncertainty_mm", maximum)
                ),
            )
        )
    hybrid = geometry.metadata.get("active_segment_hybrid", {})
    for section_index, section in enumerate(hybrid.get("sections", [])):
        for candidate in section.get("candidates", []):
            points = tuple(
                (
                    float(x_mm) / scale,
                    image_height - 1 - float(y_mm) / scale,
                )
                for x_mm, y_mm in candidate.get("points_mm", [])
            )
            if len(points) < 2:
                continue
            overlays.append(
                OverlayPath(
                    "proposal",
                    points,
                    False,
                    section_id=(
                        f"segment:{section['id']}:{candidate['id']}"
                    ),
                    tooltip=tr(
                        "canvas.segment_candidate",
                        section=section_index + 1,
                        kind=(
                            tr("segment.kind_user_path")
                            if candidate.get("exact_user_path")
                            else tr("segment.kind_guided_edge")
                            if candidate.get("guided_by_user")
                            else tr(f"segment.kind_{candidate['kind']}")
                        ),
                        displacement=float(
                            candidate.get("maximum_displacement_mm", 0.0)
                        ),
                    ),
                    uncertainty_mm=float(candidate.get(
                        "uncertainty_mm",
                        candidate.get("maximum_displacement_mm", 0.0),
                    )),
                )
            )
    correction = diagnostics.get("correction_review", {})
    for index, section in enumerate(correction.get("sections", [])):
        section_id = f"outer-0-{section['start_index']}-{section['end_index']}"
        points = tuple(
            (x_mm / scale, image_height - 1 - y_mm / scale)
            for x_mm, y_mm in section["polyline_mm"]
        )
        overlays.append(
            OverlayPath(
                "error",
                points,
                False,
                section_id,
                tr("canvas.uncertain", length=section["length_mm"], deviation=section["max_disagreement_mm"]),
            )
        )
    return overlays
