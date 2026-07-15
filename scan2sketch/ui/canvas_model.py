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
                tooltip=tr("canvas.outer", index=index + 1),
            )
        )
    for index, loop in enumerate(geometry.inner_loops):
        overlays.append(
            OverlayPath(
                "hole",
                tuple(_pixel(point, image_height, scale) for point in loop.normalized_points()),
                True,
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
                tooltip=tr("canvas.circle_hole" if circle.is_hole else "canvas.outer_circle", index=index + 1),
            )
        )
    for proposal in geometry.metadata.get("primitive_proposals", []):
        if proposal.get("status") != "pending":
            continue
        if proposal.get("kind") == "outer_circle":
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
            tooltip = tr("canvas.circle_proposal", diameter=2.0 * radius, rms=rms, maximum=maximum)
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
        else:
            continue
        overlays.append(
            OverlayPath(
                "proposal",
                tuple(points),
                closed,
                section_id=f"proposal:{proposal['id']}",
                tooltip=tooltip,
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
