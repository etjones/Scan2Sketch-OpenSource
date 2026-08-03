"""Early full-scan ROI detection and exact coordinate restoration."""

from __future__ import annotations

from copy import deepcopy
import math

from .calibration import Calibration
from .models import (
    ArcSegmentMM,
    BSplineSegmentMM,
    CircleMM,
    LineSegmentMM,
    PointMM,
)


def locate_analysis_roi(
    cv2,
    image,
    calibration,
    settings,
    segmenter,
    *,
    selection_point_px=None,
    maximum_preview_dimension=2200,
    margin_mm=8.0,
):
    """Locate an object cheaply, returning a full-resolution padded ROI."""
    height, width = image.shape[:2]
    preview_scale = min(
        1.0, float(maximum_preview_dimension) / max(width, height)
    )
    preview = (
        image
        if preview_scale >= 1.0
        else cv2.resize(
            image,
            (
                max(1, int(round(width * preview_scale))),
                max(1, int(round(height * preview_scale))),
            ),
            interpolation=cv2.INTER_AREA,
        )
    )
    preview_calibration = Calibration(
        calibration.mm_per_pixel / preview_scale,
        "roi-preview",
    )
    preview_selection = (
        (
            float(selection_point_px[0]) * preview_scale,
            float(selection_point_px[1]) * preview_scale,
        )
        if selection_point_px is not None
        else None
    )
    _mask, selected, candidates = segmenter(
        preview,
        settings,
        preview_calibration,
        selection_point_px=preview_selection,
    )
    x, y, box_width, box_height = selected["bbox_px"]
    preview_area = float(preview.shape[0] * preview.shape[1])
    # A dark/metal object can be fragmented by saturation while a
    # local-contrast component describes its complete silhouette but touches
    # the scanner-frame side. For ROI localization only, allow a moderate
    # component containing the verified seed; reject background-sized regions.
    # The segmenter's selected component is the minimum trusted ROI. Extra
    # candidates may expand it around fragmented metal, but must never replace
    # it with a smaller unrelated speck merely because a conservative area
    # filter excluded the actual (large) part.
    selected_x, selected_y, selected_w, selected_h = selected["bbox_px"]
    selected_is_page_band = (
        selected.get("touches_border")
        or selected_w > preview.shape[1] * 0.92
        or selected_h > preview.shape[0] * 0.92
        or (
            selection_point_px is None
            and float(selected_w * selected_h) > preview_area * 0.32
        )
    )
    envelopes = [] if selected_is_page_band else [selected]
    for candidate in candidates:
        candidate_x, candidate_y, candidate_w, candidate_h = candidate[
            "bbox_px"
        ]
        if candidate.get("touches_border"):
            continue
        if selection_point_px is not None:
            contains_seed = (
                candidate_x <= preview_selection[0] < candidate_x + candidate_w
                and candidate_y <= preview_selection[1] < candidate_y + candidate_h
            )
            if not contains_seed:
                continue
        if float(candidate["area_px"]) > preview_area * 0.20:
            continue
        if float(candidate_w * candidate_h) > preview_area * 0.32:
            continue
        # Scanner illumination bands typically span almost the complete page
        # in one direction. A scan target may be long, but it still needs a
        # margin in the preview so that its physical contour is measurable.
        if (
            candidate_w > preview.shape[1] * 0.92
            or candidate_h > preview.shape[0] * 0.92
        ):
            continue
        envelopes.append(candidate)
    envelope = max(
        envelopes,
        key=lambda item: (
            item["bbox_px"][2] * item["bbox_px"][3],
            item["area_px"],
        ),
        default=selected,
    )
    x, y, box_width, box_height = envelope["bbox_px"]
    left = int(math.floor(x / preview_scale))
    top = int(math.floor(y / preview_scale))
    right = int(math.ceil((x + box_width) / preview_scale))
    bottom = int(math.ceil((y + box_height) / preview_scale))
    margin_px = max(
        int(math.ceil(margin_mm / calibration.mm_per_pixel)),
        int(math.ceil(max(right - left, bottom - top) * 0.12)),
    )
    roi = (
        max(0, left - margin_px),
        max(0, top - margin_px),
        min(width, right + margin_px),
        min(height, bottom + margin_px),
    )
    return roi, {
        "preview_scale": preview_scale,
        "selected_preview": selected,
        "envelope_preview": envelope,
        "candidate_count": len(candidates),
        "base_bbox_px": [left, top, right - left, bottom - top],
        "margin_px": margin_px,
    }


def expand_roi(roi, image_shape, factor=1.8):
    left, top, right, bottom = map(int, roi)
    height, width = image_shape[:2]
    center_x = (left + right) * 0.5
    center_y = (top + bottom) * 0.5
    half_width = (right - left) * 0.5 * factor
    half_height = (bottom - top) * 0.5 * factor
    return (
        max(0, int(math.floor(center_x - half_width))),
        max(0, int(math.floor(center_y - half_height))),
        min(width, int(math.ceil(center_x + half_width))),
        min(height, int(math.ceil(center_y + half_height))),
    )


def geometry_touches_roi_border(geometry, roi_width, roi_height, margin_px):
    points = [
        point
        for loop in geometry.outer_loops + geometry.inner_loops
        for point in loop.normalized_points()
    ]
    if not points:
        return True
    scale = geometry.mm_per_pixel
    for point in points:
        x_px = point.x_mm / scale
        y_px = roi_height - 1 - point.y_mm / scale
        if (
            x_px <= margin_px
            or y_px <= margin_px
            or x_px >= roi_width - 1 - margin_px
            or y_px >= roi_height - 1 - margin_px
        ):
            return True
    return False


def localize_inputs(mask_edits, selection_point_px, origin_px):
    origin_x, origin_y = origin_px
    edits = []
    for edit in mask_edits or []:
        item = dict(edit)
        item["x_px"] = float(item["x_px"]) - origin_x
        item["y_px"] = float(item["y_px"]) - origin_y
        edits.append(item)
    selection = (
        (
            float(selection_point_px[0]) - origin_x,
            float(selection_point_px[1]) - origin_y,
        )
        if selection_point_px is not None
        else None
    )
    return edits, selection


def translate_roi_result(
    geometry,
    diagnostics,
    *,
    origin_px,
    full_image_height_px,
    roi_width_px,
    roi_height_px,
    full_image_size_px,
):
    """Translate local bottom-left millimetre geometry to full-image space."""
    result = deepcopy(geometry)
    translated_diagnostics = deepcopy(diagnostics)
    origin_x, origin_y = map(float, origin_px)
    scale = result.mm_per_pixel
    dx = origin_x * scale
    dy = (full_image_height_px - origin_y - roi_height_px) * scale

    def point(value):
        return PointMM(value.x_mm + dx, value.y_mm + dy)

    for loop in result.outer_loops + result.inner_loops:
        loop.points = [point(value) for value in loop.points]
    result.circles = [
        CircleMM(
            point(circle.center),
            circle.radius_mm,
            circle.is_hole,
            circle.rms_residual_mm,
            circle.max_residual_mm,
        )
        for circle in result.circles
    ]
    for loop in result.segment_loops:
        translated = []
        for segment in loop.segments:
            if isinstance(segment, LineSegmentMM):
                translated.append(
                    LineSegmentMM(point(segment.start), point(segment.end))
                )
            elif isinstance(segment, ArcSegmentMM):
                translated.append(
                    ArcSegmentMM(
                        point(segment.start),
                        point(segment.midpoint),
                        point(segment.end),
                    )
                )
            elif isinstance(segment, BSplineSegmentMM):
                translated.append(
                    BSplineSegmentMM(
                        tuple(point(value) for value in segment.interpolation_points),
                        segment.periodic,
                        segment.initial_tangent,
                        segment.final_tangent,
                    )
                )
        loop.segments = translated

    metadata = result.metadata
    for key in ("source_outer_loops_mm",):
        if key in metadata:
            metadata[key] = [
                [[float(x) + dx, float(y) + dy] for x, y in loop]
                for loop in metadata[key]
            ]
    for circle in metadata.get("source_outer_circles", []):
        if "center" in circle:
            circle["center"][0] += dx
            circle["center"][1] += dy
    for proposal in metadata.get("primitive_proposals", []):
        if proposal.get("kind") == "outer_regular_polygon":
            polygon = proposal["polygon"]
            for vertex in polygon.get("vertices", []):
                vertex["x_mm"] += dx
                vertex["y_mm"] += dy
            polygon["center"]["x_mm"] += dx
            polygon["center"]["y_mm"] += dy
            continue
        primitive = proposal.get("circle") or proposal.get("line")
        if not primitive:
            continue
        for key in ("center", "start", "end", "midpoint"):
            if key in primitive:
                primitive[key]["x_mm"] += dx
                primitive[key]["y_mm"] += dy
    hybrid = metadata.get("active_segment_hybrid", {})
    for section in hybrid.get("sections", []):
        for candidate in section.get("candidates", []):
            candidate["points_mm"] = [
                [float(x) + dx, float(y) + dy]
                for x, y in candidate.get("points_mm", [])
            ]
    if metadata.get("selection_point_px") is not None:
        metadata["selection_point_px"][0] += origin_x
        metadata["selection_point_px"][1] += origin_y
    metadata["analysis_roi"] = {
        "origin_px": [int(origin_x), int(origin_y)],
        "size_px": [
            int(roi_width_px),
            int(roi_height_px),
        ],
        "full_image_size_px": [
            int(full_image_size_px[0]), int(full_image_size_px[1])
        ],
        "translation_mm": [dx, dy],
    }

    correction = translated_diagnostics.get("correction_review", {})
    for section in correction.get("sections", []):
        section["polyline_mm"] = [
            [float(x) + dx, float(y) + dy]
            for x, y in section.get("polyline_mm", [])
        ]
    if translated_diagnostics.get("sam_positive_point_px") is not None:
        translated_diagnostics["sam_positive_point_px"][0] += origin_x
        translated_diagnostics["sam_positive_point_px"][1] += origin_y
    selected_component = translated_diagnostics.get("selected_component")
    if selected_component:
        if selected_component.get("bbox_px") is not None:
            selected_component["bbox_px"][0] += origin_x
            selected_component["bbox_px"][1] += origin_y
        if selected_component.get("centroid_px") is not None:
            selected_component["centroid_px"][0] += origin_x
            selected_component["centroid_px"][1] += origin_y
        if selected_component.get("selection_point_px") is not None:
            selected_component["selection_point_px"][0] += origin_x
            selected_component["selection_point_px"][1] += origin_y
    return result, translated_diagnostics
