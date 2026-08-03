"""Serializable, unit-explicit neutral geometry models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Iterable
from copy import deepcopy


@dataclass(frozen=True)
class PointMM:
    x_mm: float
    y_mm: float


@dataclass(frozen=True)
class CircleMM:
    center: PointMM
    radius_mm: float
    is_hole: bool = True
    rms_residual_mm: float | None = None
    max_residual_mm: float | None = None


@dataclass(frozen=True)
class LineSegmentMM:
    start: PointMM
    end: PointMM


@dataclass(frozen=True)
class ArcSegmentMM:
    start: PointMM
    midpoint: PointMM
    end: PointMM


@dataclass(frozen=True)
class BSplineSegmentMM:
    interpolation_points: tuple[PointMM, ...]
    periodic: bool = False
    initial_tangent: PointMM | None = None
    final_tangent: PointMM | None = None


@dataclass
class SegmentLoop:
    segments: list[LineSegmentMM | ArcSegmentMM | BSplineSegmentMM]
    is_hole: bool = False
    closed: bool = True


@dataclass
class ContourLoop:
    points: list[PointMM]
    is_hole: bool = False
    closed: bool = True

    def normalized_points(self) -> list[PointMM]:
        """Return loop vertices without a duplicated closing vertex."""
        if len(self.points) > 1 and self.points[0] == self.points[-1]:
            return self.points[:-1]
        return self.points


@dataclass
class ScanGeometry:
    mm_per_pixel: float
    outer_loops: list[ContourLoop]
    inner_loops: list[ContourLoop] = field(default_factory=list)
    circles: list[CircleMM] = field(default_factory=list)
    segment_loops: list[SegmentLoop] = field(default_factory=list)
    metadata: dict[str, object] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)


def rescale_scan_geometry(geometry: ScanGeometry, mm_per_pixel: float) -> ScanGeometry:
    """Return geometry recalibrated from the same underlying image pixels."""
    if mm_per_pixel <= 0:
        raise ValueError("Der neue Maßstab muss größer als 0 mm/Pixel sein.")
    if geometry.mm_per_pixel <= 0:
        raise ValueError("Der bisherige Maßstab ist ungültig.")
    factor = float(mm_per_pixel) / geometry.mm_per_pixel
    result = deepcopy(geometry)

    def point(value: PointMM) -> PointMM:
        return PointMM(value.x_mm * factor, value.y_mm * factor)

    def contour(value: ContourLoop) -> ContourLoop:
        return ContourLoop(
            [point(item) for item in value.points], value.is_hole, value.closed
        )

    def circle(value: CircleMM) -> CircleMM:
        return CircleMM(
            point(value.center),
            value.radius_mm * factor,
            value.is_hole,
            None if value.rms_residual_mm is None else value.rms_residual_mm * factor,
            None if value.max_residual_mm is None else value.max_residual_mm * factor,
        )

    result.outer_loops = [contour(item) for item in result.outer_loops]
    result.inner_loops = [contour(item) for item in result.inner_loops]
    result.circles = [circle(item) for item in result.circles]
    for loop in result.segment_loops:
        scaled = []
        for segment in loop.segments:
            if isinstance(segment, LineSegmentMM):
                scaled.append(LineSegmentMM(point(segment.start), point(segment.end)))
            elif isinstance(segment, ArcSegmentMM):
                scaled.append(
                    ArcSegmentMM(
                        point(segment.start), point(segment.midpoint), point(segment.end)
                    )
                )
            else:
                scaled.append(
                    BSplineSegmentMM(
                        tuple(point(item) for item in segment.interpolation_points),
                        segment.periodic,
                        None if segment.initial_tangent is None else point(
                            segment.initial_tangent
                        ),
                        None if segment.final_tangent is None else point(
                            segment.final_tangent
                        ),
                    )
                )
        loop.segments = scaled

    for proposal in result.metadata.get("primitive_proposals", []):
        if proposal.get("uncertainty_mm") is not None:
            proposal["uncertainty_mm"] *= factor
        if proposal.get("kind") == "outer_regular_polygon":
            polygon = proposal["polygon"]
            for vertex in polygon.get("vertices", []):
                vertex["x_mm"] *= factor
                vertex["y_mm"] *= factor
            polygon["center"]["x_mm"] *= factor
            polygon["center"]["y_mm"] *= factor
            for key in (
                "across_flats_mm",
                "rms_residual_mm",
                "p95_residual_mm",
                "max_residual_mm",
            ):
                if polygon.get(key) is not None:
                    polygon[key] *= factor
            continue
        primitive = proposal.get("circle") or proposal.get("line")
        if not primitive:
            continue
        for key in ("center", "start", "end"):
            if key in primitive:
                primitive[key]["x_mm"] *= factor
                primitive[key]["y_mm"] *= factor
        for key in ("radius_mm", "rms_residual_mm", "max_residual_mm"):
            if primitive.get(key) is not None:
                primitive[key] *= factor
    baseline = result.metadata.get("measurement_uncertainty_baseline")
    if baseline:
        for key in list(baseline):
            if key.endswith("_mm"):
                baseline[key] *= factor
    disabled = result.metadata.get("disabled_circles")
    if disabled:
        result.metadata["disabled_circles"] = [
            (index, circle(value)) for index, value in disabled
        ]
    result.mm_per_pixel = float(mm_per_pixel)
    return result


def points_from_pairs(pairs: Iterable[tuple[float, float]]) -> list[PointMM]:
    return [PointMM(float(x), float(y)) for x, y in pairs]


def scan_geometry_from_dict(data: dict[str, object]) -> ScanGeometry:
    """Rebuild neutral geometry received from an isolated helper process."""
    def point(value):
        return PointMM(float(value["x_mm"]), float(value["y_mm"]))

    def contour(value):
        return ContourLoop(
            [point(item) for item in value["points"]],
            bool(value.get("is_hole", False)),
            bool(value.get("closed", True)),
        )

    circles = [
        CircleMM(
            point(value["center"]),
            float(value["radius_mm"]),
            bool(value.get("is_hole", True)),
            value.get("rms_residual_mm"),
            value.get("max_residual_mm"),
        )
        for value in data.get("circles", [])
    ]
    segment_loops = []
    for loop in data.get("segment_loops", []):
        segments = []
        for value in loop.get("segments", []):
            if "interpolation_points" in value:
                segments.append(
                    BSplineSegmentMM(
                        tuple(point(item) for item in value["interpolation_points"]),
                        bool(value.get("periodic", False)),
                        point(value["initial_tangent"])
                        if value.get("initial_tangent") else None,
                        point(value["final_tangent"])
                        if value.get("final_tangent") else None,
                    )
                )
            elif "midpoint" in value:
                segments.append(
                    ArcSegmentMM(
                        point(value["start"]),
                        point(value["midpoint"]),
                        point(value["end"]),
                    )
                )
            else:
                segments.append(LineSegmentMM(point(value["start"]), point(value["end"])))
        segment_loops.append(
            SegmentLoop(
                segments,
                bool(loop.get("is_hole", False)),
                bool(loop.get("closed", True)),
            )
        )
    return ScanGeometry(
        float(data["mm_per_pixel"]),
        [contour(value) for value in data.get("outer_loops", [])],
        [contour(value) for value in data.get("inner_loops", [])],
        circles,
        segment_loops,
        dict(data.get("metadata", {})),
    )
