"""Build and validate user-selectable hybrid contours section by section."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

from .models import ContourLoop, PointMM, ScanGeometry
from .primitive_fitting import fit_arc_segment, fit_line_segment
from .validation import validate_scan_geometry
from .contour_vectorization import _cyclic_true_runs, _line_support_flags


def _distance(first, second):
    return math.hypot(first.x_mm - second.x_mm, first.y_mm - second.y_mm)


def _interior_angle(previous, point, following):
    first = (previous.x_mm - point.x_mm, previous.y_mm - point.y_mm)
    second = (following.x_mm - point.x_mm, following.y_mm - point.y_mm)
    denominator = math.hypot(*first) * math.hypot(*second)
    if denominator <= 1e-12:
        return 180.0
    cosine = max(
        -1.0,
        min(1.0, (first[0] * second[0] + first[1] * second[1]) / denominator),
    )
    return math.degrees(math.acos(cosine))


def _cyclic_points(points, start, end):
    result = [points[start]]
    index = start
    while index != end:
        index = (index + 1) % len(points)
        result.append(points[index])
    return result


def _length(points):
    return sum(_distance(start, end) for start, end in zip(points, points[1:]))


def _pairs(points):
    return [[point.x_mm, point.y_mm] for point in points]


def _points(pairs):
    return [PointMM(float(x), float(y)) for x, y in pairs]


def _source_hash(points):
    payload = json.dumps(_pairs(points), separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def smart_segment_assessment(
    loop,
    *,
    minimum_extent_mm=20.0,
    minimum_perimeter_mm=55.0,
):
    """Decide whether automatic segment review adds value for this object."""
    points = loop.normalized_points()
    if len(points) < 8:
        return {
            "eligible": False,
            "reason": "too_simple",
            "extent_mm": 0.0,
            "perimeter_mm": _length(points + points[:1]),
        }
    width = max(point.x_mm for point in points) - min(point.x_mm for point in points)
    height = max(point.y_mm for point in points) - min(point.y_mm for point in points)
    extent = max(width, height)
    perimeter = _length(points + points[:1])
    boundaries = _automatic_boundaries(points)
    eligible = (
        extent >= minimum_extent_mm
        and perimeter >= minimum_perimeter_mm
        and len(boundaries) >= 3
    )
    return {
        "eligible": eligible,
        "reason": "complex_large" if eligible else "small_or_simple",
        "extent_mm": extent,
        "perimeter_mm": perimeter,
        "suggested_segment_count": len(boundaries),
        "minimum_extent_mm": minimum_extent_mm,
        "minimum_perimeter_mm": minimum_perimeter_mm,
    }


def recompute_segment_candidates(plan, section_id, quality="precise"):
    """Rebuild only one section with selectable local quality variants."""
    if quality not in {"fast", "precise", "maximum"}:
        raise ValueError(f"Unknown local segment quality: {quality}")
    result = deepcopy(plan)
    section = next(
        (item for item in result["sections"] if item["id"] == section_id),
        None,
    )
    if section is None:
        raise KeyError(f"Unknown hybrid section: {section_id}")
    source_candidate = next(
        item for item in section["candidates"] if item["kind"] == "source"
    )
    source = _points(source_candidate["points_mm"])
    length = _length(source)
    candidates = [deepcopy(source_candidate)]
    displacement_limits = {
        "fast": (0.12,),
        "precise": (0.08, 0.18),
        "maximum": (0.06, 0.14, 0.28),
    }[quality]
    if len(source) >= 2 and length >= 1.5:
        fit = fit_line_segment(source)
        rms_limit = min(0.16, 0.055 + 0.010 * length)
        maximum_limit = min(0.35, 0.12 + 0.020 * length)
        if fit.rms_residual_mm <= rms_limit and fit.max_residual_mm <= maximum_limit:
            candidates.append({
                "id": f"{section_id}-line-{quality}",
                "kind": "line",
                "points_mm": _pairs([source[0], source[-1]]),
                "rms_residual_mm": fit.rms_residual_mm,
                "maximum_displacement_mm": fit.max_residual_mm,
                "section_length_mm": length,
                "provenance": f"local-{quality}-robust-line-fit",
            })
    for index, limit in enumerate(displacement_limits):
        if len(source) < 4:
            break
        smoothed, maximum = _bounded_open_smoothing(
            source,
            maximum_displacement_mm=limit,
            iterations={"fast": 2, "precise": 4, "maximum": 6}[quality],
        )
        candidates.append({
            "id": f"{section_id}-spline-{quality}-{index}",
            "kind": "spline",
            "points_mm": _pairs(smoothed),
            "maximum_displacement_mm": maximum,
            "provenance": f"local-{quality}-bounded-smoothing-{limit:.2f}mm",
        })
    if len(source) >= 6 and length >= 3.0:
        try:
            arc = fit_arc_segment(source)
        except (ValueError, RuntimeError):
            arc = None
        arc_limit = {"fast": 0.20, "precise": 0.14, "maximum": 0.10}[quality]
        if arc is not None and arc.rms_residual_mm <= arc_limit and arc.max_residual_mm <= 0.35:
            candidates.append({
                "id": f"{section_id}-arc-{quality}",
                "kind": "arc",
                "points_mm": _pairs([arc.start, arc.midpoint, arc.end]),
                "radius_mm": arc.radius_mm,
                "angular_coverage_deg": arc.angular_coverage_deg,
                "rms_residual_mm": arc.rms_residual_mm,
                "maximum_displacement_mm": arc.max_residual_mm,
                "provenance": f"local-{quality}-robust-arc-fit",
            })
    section["candidates"] = candidates
    recommended = source_candidate["id"]
    line = next((item for item in candidates if item["kind"] == "line"), None)
    arc = next((item for item in candidates if item["kind"] == "arc"), None)
    spline = next((item for item in candidates if item["kind"] == "spline"), None)
    if line is not None and line.get("maximum_displacement_mm", 1.0) <= 0.16:
        recommended = line["id"]
    elif arc is not None and arc.get("maximum_displacement_mm", 1.0) <= 0.20:
        recommended = arc["id"]
    elif spline is not None:
        recommended = spline["id"]
    section["recommended_candidate_id"] = recommended
    # The UI promises that the ranked recommendation is the working default.
    # Keeping the raw source selected here silently discarded straight-line
    # and arc fits during final Sketch export unless users reviewed every
    # single section by hand.
    section["selected_candidate_id"] = recommended
    section["local_recalculation"] = {
        "quality": quality,
        "candidate_count": len(candidates),
    }
    return result


def split_segment(plan, section_id, quality="precise"):
    """Split one smart segment at its arc-length midpoint."""
    result = deepcopy(plan)
    sections = result["sections"]
    position = next(
        (index for index, item in enumerate(sections) if item["id"] == section_id),
        None,
    )
    if position is None:
        raise KeyError(f"Unknown hybrid section: {section_id}")
    section = sections[position]
    source = _points(next(
        item for item in section["candidates"] if item["kind"] == "source"
    )["points_mm"])
    if len(source) < 4:
        raise ValueError("The segment is too short to split safely.")
    middle = len(source) // 2
    parts = (source[:middle + 1], source[middle:])
    replacements = []
    for suffix, points in zip(("a", "b"), parts):
        identifier = f"{section_id}-{suffix}"
        replacements.append({
            "id": identifier,
            "start_index": section.get("start_index"),
            "end_index": section.get("end_index"),
            "selected_candidate_id": f"{identifier}-source",
            "recommended_candidate_id": f"{identifier}-source",
            "candidates": [{
                "id": f"{identifier}-source",
                "kind": "source",
                "points_mm": _pairs(points),
                "maximum_displacement_mm": 0.0,
                "provenance": "user-split-detected-contour",
            }],
            "semantic_kind": "freeform",
            "length_mm": _length(points),
        })
    sections[position:position + 1] = replacements
    result["relationships"] = []
    for replacement in replacements:
        result = recompute_segment_candidates(result, replacement["id"], quality)
    return result


def merge_segment_with_next(plan, section_id, quality="precise"):
    """Merge a smart segment with its following neighbor."""
    result = deepcopy(plan)
    sections = result["sections"]
    if len(sections) <= 2:
        raise ValueError("At least two separate contour segments must remain.")
    position = next(
        (index for index, item in enumerate(sections) if item["id"] == section_id),
        None,
    )
    if position is None:
        raise KeyError(f"Unknown hybrid section: {section_id}")
    next_position = (position + 1) % len(sections)
    if next_position == 0:
        raise ValueError("Merge the preceding segment from its own card.")
    first, second = sections[position], sections[next_position]
    first_points = _points(next(
        item for item in first["candidates"] if item["kind"] == "source"
    )["points_mm"])
    second_points = _points(next(
        item for item in second["candidates"] if item["kind"] == "source"
    )["points_mm"])
    combined = first_points + second_points[1:]
    identifier = f"{first['id']}-merged"
    merged = {
        "id": identifier,
        "start_index": first.get("start_index"),
        "end_index": second.get("end_index"),
        "selected_candidate_id": f"{identifier}-source",
        "recommended_candidate_id": f"{identifier}-source",
        "candidates": [{
            "id": f"{identifier}-source",
            "kind": "source",
            "points_mm": _pairs(combined),
            "maximum_displacement_mm": 0.0,
            "provenance": "user-merged-detected-contour",
        }],
        "semantic_kind": "freeform",
        "length_mm": _length(combined),
    }
    sections[position:next_position + 1] = [merged]
    result["relationships"] = []
    return recompute_segment_candidates(result, identifier, quality)


def select_parallel_partner_lines(plan, section_id):
    """Create and select a shared-direction fit for two parallel segments."""
    result = deepcopy(plan)
    relation = next(
        (
            item for item in result.get("relationships", [])
            if item.get("kind") == "parallel"
            and section_id in item.get("section_ids", [])
        ),
        None,
    )
    if relation is None:
        raise ValueError("No parallel partner was detected for this segment.")
    related = []
    directions = []
    for related_id in relation["section_ids"]:
        section = next(
            item for item in result["sections"] if item["id"] == related_id
        )
        line = next(
            (item for item in section["candidates"] if item["kind"] == "line"),
            None,
        )
        if line is None:
            raise ValueError("A related segment has no safe line candidate.")
        points = _points(line["points_mm"])
        vector = (
            points[-1].x_mm - points[0].x_mm,
            points[-1].y_mm - points[0].y_mm,
        )
        length = math.hypot(*vector)
        direction = (vector[0] / length, vector[1] / length)
        if directions and (
            direction[0] * directions[0][0]
            + direction[1] * directions[0][1]
        ) < 0:
            direction = (-direction[0], -direction[1])
        directions.append(direction)
        related.append((section, points, length))
    common = (
        sum(direction[0] for direction in directions),
        sum(direction[1] for direction in directions),
    )
    common_length = math.hypot(*common)
    common = (common[0] / common_length, common[1] / common_length)
    for section, points, length in related:
        center = PointMM(
            (points[0].x_mm + points[-1].x_mm) * 0.5,
            (points[0].y_mm + points[-1].y_mm) * 0.5,
        )
        start = PointMM(
            center.x_mm - common[0] * length * 0.5,
            center.y_mm - common[1] * length * 0.5,
        )
        end = PointMM(
            center.x_mm + common[0] * length * 0.5,
            center.y_mm + common[1] * length * 0.5,
        )
        if _distance(start, points[0]) > _distance(end, points[0]):
            start, end = end, start
        maximum = max(_distance(start, points[0]), _distance(end, points[-1]))
        if maximum > 0.40:
            raise ValueError(
                f"Coupled parallel fit would move a junction by {maximum:.3f} mm."
            )
        candidate = {
            "id": f"{section['id']}-coupled-parallel-line",
            "kind": "line",
            "points_mm": _pairs([start, end]),
            "maximum_displacement_mm": maximum,
            "uncertainty_mm": max(0.01, maximum * 0.35),
            "element_count": 1,
            "locks_endpoints": True,
            "relation_enforced": True,
            "provenance": "coupled-common-direction-parallel-fit",
        }
        section["candidates"] = [
            item for item in section["candidates"]
            if item["id"] != candidate["id"]
        ] + [candidate]
        section["selected_candidate_id"] = candidate["id"]
    relation["enforced"] = True
    relation["common_direction"] = list(common)
    return result


def enforce_detected_relationships(plan):
    """Apply all safely detected geometric relationships as one operation.

    The result remains a reviewable plan: every coupled result is an explicit
    candidate with provenance instead of silently replacing source points.
    """
    result = deepcopy(plan)
    handled_parallel = set()
    for relation in list(result.get("relationships", [])):
        ids = tuple(relation.get("section_ids", []))
        if relation.get("kind") != "parallel" or len(ids) != 2:
            continue
        key = tuple(sorted(ids))
        if key in handled_parallel:
            continue
        result = select_parallel_partner_lines(result, ids[0])
        handled_parallel.add(key)

    for relation in result.get("relationships", []):
        kind = relation.get("kind")
        ids = relation.get("section_ids", [])
        if len(ids) != 2 or kind not in {"equal_length", "symmetric_pair"}:
            continue
        sections = [next(item for item in result["sections"] if item["id"] == value) for value in ids]
        selected = []
        for section in sections:
            candidate = next(
                item for item in section["candidates"]
                if item["id"] == section["selected_candidate_id"]
            )
            if candidate.get("kind") != "line":
                break
            selected.append(candidate)
        if len(selected) != 2:
            continue
        lengths = []
        for candidate in selected:
            start, end = _points(candidate["points_mm"])
            lengths.append(_distance(start, end))
        target = sum(lengths) * 0.5
        for section, candidate in zip(sections, selected):
            start, end = _points(candidate["points_mm"])
            dx, dy = end.x_mm - start.x_mm, end.y_mm - start.y_mm
            length = max(math.hypot(dx, dy), 1e-12)
            center = PointMM((start.x_mm + end.x_mm) / 2, (start.y_mm + end.y_mm) / 2)
            half_x, half_y = dx / length * target / 2, dy / length * target / 2
            points = [
                PointMM(center.x_mm - half_x, center.y_mm - half_y),
                PointMM(center.x_mm + half_x, center.y_mm + half_y),
            ]
            coupled = {
                **candidate,
                "id": f"{section['id']}-coupled-{kind}",
                "points_mm": _pairs(points),
                "relation_enforced": True,
                "provenance": f"coupled-{kind}-fit",
            }
            section["candidates"] = [
                item for item in section["candidates"] if item["id"] != coupled["id"]
            ] + [coupled]
            section["selected_candidate_id"] = coupled["id"]
        relation["enforced"] = True
        relation["target_length_mm"] = target

    # Enforce line/arc tangency by replacing the arc with the unique circle
    # through its far endpoint whose centre lies on the line-normal at the
    # shared junction.  Implausible solutions are left untouched.
    for relation in result.get("relationships", []):
        if relation.get("kind") != "tangent_transition":
            continue
        ids = relation.get("section_ids", [])
        if len(ids) != 2:
            continue
        left, right = [next(item for item in result["sections"] if item["id"] == value) for value in ids]
        pairs = ((left, right, True), (right, left, False))
        line_section = arc_section = None
        line_first = False
        for possible_line, possible_arc, first in pairs:
            line_candidate = next((item for item in possible_line["candidates"] if item["kind"] == "line"), None)
            arc_candidate = next((item for item in possible_arc["candidates"] if item["kind"] == "arc"), None)
            if line_candidate and arc_candidate:
                line_section, arc_section, line_first = possible_line, possible_arc, first
                break
        if line_section is None:
            continue
        line_candidate = next(item for item in line_section["candidates"] if item["kind"] == "line")
        arc_candidate = next(item for item in arc_section["candidates"] if item["kind"] == "arc")
        line_points = _points(line_candidate["points_mm"])
        arc_points = _points(arc_candidate["points_mm"])
        junction = line_points[-1] if line_first else line_points[0]
        far = arc_points[-1] if line_first else arc_points[0]
        dx = line_points[-1].x_mm - line_points[0].x_mm
        dy = line_points[-1].y_mm - line_points[0].y_mm
        line_length = max(math.hypot(dx, dy), 1e-12)
        nx, ny = -dy / line_length, dx / line_length
        qx, qy = far.x_mm - junction.x_mm, far.y_mm - junction.y_mm
        denominator = 2.0 * (nx * qx + ny * qy)
        if abs(denominator) <= 1e-8:
            continue
        signed_radius = (qx * qx + qy * qy) / denominator
        radius = abs(signed_radius)
        if not 0.1 <= radius <= 10000.0:
            continue
        center = PointMM(junction.x_mm + nx * signed_radius, junction.y_mm + ny * signed_radius)
        angle_a = math.atan2(junction.y_mm - center.y_mm, junction.x_mm - center.x_mm)
        angle_b = math.atan2(far.y_mm - center.y_mm, far.x_mm - center.x_mm)
        delta = (angle_b - angle_a + math.pi) % (2 * math.pi) - math.pi
        middle_angle = angle_a + delta * 0.5
        middle = PointMM(center.x_mm + radius * math.cos(middle_angle), center.y_mm + radius * math.sin(middle_angle))
        points = [junction, middle, far] if line_first else [far, middle, junction]
        coupled = {
            **arc_candidate,
            "id": f"{arc_section['id']}-coupled-tangent-arc",
            "points_mm": _pairs(points),
            "radius_mm": radius,
            "relation_enforced": True,
            "provenance": "coupled-exact-line-arc-tangency",
        }
        arc_section["candidates"] = [item for item in arc_section["candidates"] if item["id"] != coupled["id"]] + [coupled]
        arc_section["selected_candidate_id"] = coupled["id"]
        relation["enforced"] = True
        relation["radius_mm"] = radius
    result["relationships_optimized"] = True
    return result


def _bounded_open_smoothing(points, maximum_displacement_mm=0.18, iterations=3):
    if len(points) < 3:
        return list(points), 0.0
    original = list(points)
    current = list(points)
    def laplacian_pass(values, factor):
        updated = [values[0]]
        for index in range(1, len(values) - 1):
            previous, point, following = values[index - 1:index + 2]
            target_x = (previous.x_mm + following.x_mm) * 0.5
            target_y = (previous.y_mm + following.y_mm) * 0.5
            updated.append(PointMM(
                point.x_mm + factor * (target_x - point.x_mm),
                point.y_mm + factor * (target_y - point.y_mm),
            ))
        updated.append(values[-1])
        return updated

    for _iteration in range(iterations):
        # Taubin-style positive/negative pair: remove pixel-scale zig-zags
        # without the systematic inward pull of plain Laplacian smoothing.
        proposed = laplacian_pass(current, 0.34)
        proposed = laplacian_pass(proposed, -0.36)
        bounded = [proposed[0]]
        for index in range(1, len(proposed) - 1):
            candidate = proposed[index]
            displacement = _distance(original[index], candidate)
            if displacement > maximum_displacement_mm:
                ratio = maximum_displacement_mm / displacement
                candidate = PointMM(
                    original[index].x_mm
                    + (candidate.x_mm - original[index].x_mm) * ratio,
                    original[index].y_mm
                    + (candidate.y_mm - original[index].y_mm) * ratio,
                )
            bounded.append(candidate)
        bounded.append(proposed[-1])
        current = bounded
    maximum = max(_distance(before, after) for before, after in zip(original, current))
    return current, maximum


def _automatic_boundaries(points, protected_corner_angle_deg=142.0):
    boundaries = [
        index
        for index, point in enumerate(points)
        if _interior_angle(points[index - 1], point, points[(index + 1) % len(points)])
        < protected_corner_angle_deg
    ]
    # Suppress adjacent pixel corners, keeping the sharper representative.
    filtered = []
    for index in boundaries:
        if filtered and (index - filtered[-1]) % len(points) <= 2:
            previous = filtered[-1]
            previous_angle = _interior_angle(
                points[previous - 1], points[previous], points[(previous + 1) % len(points)]
            )
            current_angle = _interior_angle(
                points[index - 1], points[index], points[(index + 1) % len(points)]
            )
            if current_angle < previous_angle:
                filtered[-1] = index
        else:
            filtered.append(index)
    line_flags = _line_support_flags(
        points, window_mm=1.5, tolerance_mm=0.12
    )
    straight_runs = []
    for start, end in _cyclic_true_runs(line_flags):
        selected = _cyclic_points(points, start, end)
        run_length = _length(selected)
        if run_length < 1.5:
            continue
        fit = fit_line_segment(selected)
        rms_limit = min(0.14, 0.045 + 0.008 * run_length)
        maximum_limit = min(0.28, 0.10 + 0.015 * run_length)
        if (
            fit.rms_residual_mm <= rms_limit
            and fit.max_residual_mm <= maximum_limit
        ):
            straight_runs.append((start, end))
    # Pixel-scale corners inside a measured straight run must not split that
    # run into tiny sections. Preserve only its endpoints.
    for start, end in straight_runs:
        def inside(index):
            if start <= end:
                return start < index < end
            return index > start or index < end
        filtered = [index for index in filtered if not inside(index)]
        filtered.extend((start, end))
    filtered = sorted(set(filtered))
    if len(filtered) < 2:
        count = len(points)
        filtered = sorted({0, count // 4, count // 2, (3 * count) // 4})
    return filtered


def build_segment_hybrid_plan(
    loop,
    *,
    loop_index=0,
    loop_role="outer",
    boundaries=None,
    maximum_spline_displacement_mm=0.18,
):
    """Create source/line/spline alternatives without changing geometry."""
    points = loop.normalized_points()
    if len(points) < 4:
        raise ValueError("A segment hybrid needs at least four contour points.")
    boundaries = sorted(set(
        _automatic_boundaries(points) if boundaries is None else boundaries
    ))
    if len(boundaries) < 2 or any(not 0 <= index < len(points) for index in boundaries):
        raise ValueError("At least two valid section boundaries are required.")
    sections = []
    for position, start in enumerate(boundaries):
        end = boundaries[(position + 1) % len(boundaries)]
        source = _cyclic_points(points, start, end)
        section_id = f"hybrid-{loop_role}-{loop_index}-{position}"
        candidates = [{
            "id": f"{section_id}-source",
            "kind": "source",
            "points_mm": _pairs(source),
            "maximum_displacement_mm": 0.0,
            "provenance": "detected-contour",
        }]
        source_length = _length(source)
        if len(source) >= 2 and source_length >= 1.5:
            fit = fit_line_segment(source)
            rms_limit = min(0.16, 0.055 + 0.010 * source_length)
            maximum_limit = min(0.35, 0.12 + 0.020 * source_length)
            if (
                fit.rms_residual_mm <= rms_limit
                and fit.max_residual_mm <= maximum_limit
            ):
                candidates.append({
                    "id": f"{section_id}-line",
                    "kind": "line",
                    # Retain exact shared anchors. The line candidate is only
                    # valid when the fitted run is close enough that joining
                    # those anchors remains a truthful finite segment.
                    "points_mm": _pairs([source[0], source[-1]]),
                    "rms_residual_mm": fit.rms_residual_mm,
                    "maximum_displacement_mm": fit.max_residual_mm,
                    "section_length_mm": source_length,
                    "rms_limit_mm": rms_limit,
                    "maximum_limit_mm": maximum_limit,
                    "provenance": "robust-line-fit",
                })
        if len(source) >= 4:
            smoothed, maximum = _bounded_open_smoothing(
                source,
                maximum_displacement_mm=maximum_spline_displacement_mm,
            )
            candidates.append({
                "id": f"{section_id}-spline",
                "kind": "spline",
                "points_mm": _pairs(smoothed),
                "maximum_displacement_mm": maximum,
                "provenance": "bounded-area-neutral-smoothing",
            })
        if len(source) >= 6 and _length(source) >= 3.0:
            try:
                arc = fit_arc_segment(source)
            except (ValueError, RuntimeError):
                arc = None
            if (
                arc is not None
                and arc.rms_residual_mm <= 0.12
                and arc.max_residual_mm <= 0.30
            ):
                candidates.append({
                    "id": f"{section_id}-arc",
                    "kind": "arc",
                    "points_mm": _pairs([arc.start, arc.midpoint, arc.end]),
                    "radius_mm": arc.radius_mm,
                    "angular_coverage_deg": arc.angular_coverage_deg,
                    "rms_residual_mm": arc.rms_residual_mm,
                    "maximum_displacement_mm": arc.max_residual_mm,
                    "provenance": "robust-circular-arc-fit",
                })
        recommended = candidates[0]["id"]
        line = next((item for item in candidates if item["kind"] == "line"), None)
        if (
            line is not None
            and line["rms_residual_mm"] <= 0.07
            and line["maximum_displacement_mm"] <= 0.16
            and source_length >= 1.5
        ):
            recommended = line["id"]
        else:
            arc = next(
                (item for item in candidates if item["kind"] == "arc"), None
            )
            if (
                arc is not None
                and arc["rms_residual_mm"] <= 0.08
                and arc["maximum_displacement_mm"] <= 0.20
            ):
                recommended = arc["id"]
        if recommended == candidates[0]["id"] and len(source) >= 6:
            spline = next(
                (item for item in candidates if item["kind"] == "spline"), None
            )
            if spline is not None and spline["maximum_displacement_mm"] <= 0.12:
                recommended = spline["id"]
        semantic_kind = (
            "straight"
            if any(item["kind"] == "line" for item in candidates)
            else "rounded"
            if any(item["kind"] == "arc" for item in candidates)
            else "freeform"
        )
        sections.append({
            "id": section_id,
            "loop_role": str(loop_role),
            "loop_index": int(loop_index),
            "start_index": start,
            "end_index": end,
            "selected_candidate_id": recommended,
            "recommended_candidate_id": recommended,
            "candidates": candidates,
            "semantic_kind": semantic_kind,
            "length_mm": source_length,
        })
    # Elongated technical parts (wrenches, handles, brackets) are easier to
    # understand as two dominant side segments plus two complete end profiles
    # than as dozens of tiny curvature fragments.
    total_length = sum(section["length_mm"] for section in sections)
    if len(sections) > 4 and total_length > 0:
        dominant = sorted(
            range(len(sections)),
            key=lambda index: sections[index]["length_mm"],
            reverse=True,
        )[:2]
        first_index, second_index = sorted(dominant)
        first_length = sections[first_index]["length_mm"]
        second_length = sections[second_index]["length_mm"]
        xs = [point.x_mm for point in points]
        ys = [point.y_mm for point in points]
        width = max(xs) - min(xs)
        height = max(ys) - min(ys)
        aspect = max(width, height) / max(min(width, height), 1e-9)
        if (
            aspect >= 2.2
            and first_length >= total_length * 0.18
            and second_length >= total_length * 0.12
        ):
            def merged_section(group, identifier, semantic_kind):
                combined = []
                for item in group:
                    source_candidate = next(
                        candidate for candidate in item["candidates"]
                        if candidate["kind"] == "source"
                    )
                    selected = _points(source_candidate["points_mm"])
                    if combined and _distance(combined[-1], selected[0]) <= 1e-9:
                        selected = selected[1:]
                    combined.extend(selected)
                merged = {
                    "id": identifier,
                    "start_index": group[0].get("start_index"),
                    "end_index": group[-1].get("end_index"),
                    "selected_candidate_id": f"{identifier}-source",
                    "recommended_candidate_id": f"{identifier}-source",
                    "candidates": [{
                        "id": f"{identifier}-source",
                        "kind": "source",
                        "points_mm": _pairs(combined),
                        "maximum_displacement_mm": 0.0,
                        "provenance": "semantic-grouped-detected-contour",
                    }],
                    "semantic_kind": semantic_kind,
                    "length_mm": _length(combined),
                }
                temporary = {"sections": [merged]}
                temporary = recompute_segment_candidates(
                    temporary, identifier, "precise"
                )
                return temporary["sections"][0]

            between = sections[first_index + 1:second_index]
            around = sections[second_index + 1:] + sections[:first_index]
            first_side = deepcopy(sections[first_index])
            second_side = deepcopy(sections[second_index])
            first_side["semantic_kind"] = "shaft_side"
            second_side["semantic_kind"] = "shaft_side"
            grouped = [first_side]
            if between:
                grouped.append(merged_section(
                    between, f"hybrid-{loop_role}-{loop_index}-end-a", "end_profile"
                ))
            grouped.append(second_side)
            if around:
                grouped.append(merged_section(
                    around, f"hybrid-{loop_role}-{loop_index}-end-b", "end_profile"
                ))
            if len(grouped) >= 3:
                sections = grouped
    for section in sections:
        section["loop_role"] = str(loop_role)
        section["loop_index"] = int(loop_index)
    relationships = []
    line_sections = []
    for section in sections:
        line = next(
            (item for item in section["candidates"] if item["kind"] == "line"),
            None,
        )
        if line is None:
            continue
        start, end = _points(line["points_mm"])
        angle = math.atan2(end.y_mm - start.y_mm, end.x_mm - start.x_mm) % math.pi
        line_sections.append((section, angle))
    for left_index, (left, left_angle) in enumerate(line_sections):
        for right, right_angle in line_sections[left_index + 1:]:
            delta = abs(left_angle - right_angle)
            delta = min(delta, math.pi - delta)
            if math.degrees(delta) <= 5.0:
                relationship = {
                    "kind": "parallel",
                    "section_ids": [left["id"], right["id"]],
                    "angle_difference_deg": math.degrees(delta),
                }
                relationships.append(relationship)
                length_delta = abs(left["length_mm"] - right["length_mm"])
                relative = length_delta / max(
                    left["length_mm"], right["length_mm"], 1e-9
                )
                if relative <= 0.08:
                    relationships.append({
                        "kind": "symmetric_pair",
                        "section_ids": [left["id"], right["id"]],
                        "relative_length_difference": relative,
                    })
    for left_index, left in enumerate(sections):
        for right in sections[left_index + 1:]:
            relative = abs(left["length_mm"] - right["length_mm"]) / max(
                left["length_mm"], right["length_mm"], 1e-9
            )
            if relative <= 0.03:
                relationships.append({
                    "kind": "equal_length",
                    "section_ids": [left["id"], right["id"]],
                    "relative_difference": relative,
                })
    for index, left in enumerate(sections):
        right = sections[(index + 1) % len(sections)]
        left_line = next(
            (item for item in left["candidates"] if item["kind"] == "line"), None
        )
        right_line = next(
            (item for item in right["candidates"] if item["kind"] == "line"), None
        )
        left_arc = next(
            (item for item in left["candidates"] if item["kind"] == "arc"), None
        )
        right_arc = next(
            (item for item in right["candidates"] if item["kind"] == "arc"), None
        )
        line, arc, line_first = (
            (left_line, right_arc, True) if left_line and right_arc
            else (right_line, left_arc, False) if right_line and left_arc
            else (None, None, False)
        )
        if line is None:
            continue
        line_points = _points(line["points_mm"])
        arc_points = _points(arc["points_mm"])
        line_vector = (
            line_points[-1].x_mm - line_points[0].x_mm,
            line_points[-1].y_mm - line_points[0].y_mm,
        )
        arc_vector = (
            (arc_points[1].x_mm - arc_points[0].x_mm,
             arc_points[1].y_mm - arc_points[0].y_mm)
            if line_first
            else (arc_points[-1].x_mm - arc_points[-2].x_mm,
                  arc_points[-1].y_mm - arc_points[-2].y_mm)
        )
        denominator = math.hypot(*line_vector) * math.hypot(*arc_vector)
        if denominator <= 1e-9:
            continue
        cosine = abs(
            (line_vector[0] * arc_vector[0] + line_vector[1] * arc_vector[1])
            / denominator
        )
        angle = math.degrees(math.acos(max(-1.0, min(1.0, cosine))))
        if angle <= 10.0:
            relationships.append({
                "kind": "tangent_transition",
                "section_ids": [left["id"], right["id"]],
                "angle_difference_deg": angle,
            })
    return {
        "id": f"segment-hybrid-{loop_role}-{loop_index}",
        "loop_role": str(loop_role),
        "loop_index": int(loop_index),
        "source_hash": _source_hash(points),
        "junction_tolerance_mm": 0.15,
        "boundaries": list(boundaries),
        "sections": sections,
        "relationships": relationships,
        "status": "editing",
    }


def select_segment_candidate(plan, section_id, candidate_id):
    result = deepcopy(plan)
    section = next(
        (item for item in result["sections"] if item["id"] == section_id), None
    )
    if section is None:
        raise KeyError(f"Unknown hybrid section: {section_id}")
    if not any(item["id"] == candidate_id for item in section["candidates"]):
        raise KeyError(f"Unknown section candidate: {candidate_id}")
    section["selected_candidate_id"] = candidate_id
    section["reviewed"] = True
    section["review_decision"] = candidate_id
    return result


def _selected_points(section):
    selected_id = section["selected_candidate_id"]
    candidate = next(
        (item for item in section["candidates"] if item["id"] == selected_id), None
    )
    if candidate is None:
        raise ValueError(f"Section has no selected candidate: {section['id']}")
    return _points(candidate["points_mm"]), candidate


def assemble_segment_hybrid(plan, *, junction_tolerance_mm=None):
    """Assemble selected sections and reject gaps before topology validation."""
    tolerance = float(
        plan.get("junction_tolerance_mm", 0.15)
        if junction_tolerance_mm is None
        else junction_tolerance_mm
    )
    selected = [_selected_points(section) for section in plan["sections"]]
    if any(len(points) < 2 for points, _candidate in selected):
        raise ValueError("Every selected hybrid section needs at least two points.")
    junctions = []
    for index, (points, _candidate) in enumerate(selected):
        following_points, following_candidate = selected[(index + 1) % len(selected)]
        following = following_points
        distance = _distance(points[-1], following[0])
        locked_end = bool(_candidate.get("locks_endpoints"))
        locked_start = bool(following_candidate.get("locks_endpoints"))
        if distance > tolerance and not (locked_end or locked_start):
            raise ValueError(
                f"Hybrid junction gap {distance:.3f} mm exceeds {tolerance:.3f} mm."
            )
        if locked_end and locked_start and distance > tolerance:
            raise ValueError("Conflicting locked smart-segment junctions.")
        if locked_end:
            junctions.append(points[-1])
        elif locked_start:
            junctions.append(following[0])
        else:
            junctions.append(PointMM(
                (points[-1].x_mm + following[0].x_mm) * 0.5,
                (points[-1].y_mm + following[0].y_mm) * 0.5,
            ))
    combined = []
    for index, (points, _candidate) in enumerate(selected):
        start = junctions[index - 1]
        end = junctions[index]
        section_points = [start, *points[1:-1], end]
        if combined and _distance(combined[-1], section_points[0]) <= 1e-12:
            section_points = section_points[1:]
        combined.extend(section_points)
    if len(combined) > 1 and _distance(combined[0], combined[-1]) <= 1e-12:
        combined.pop()
    provenance = [
        {
            "section_id": section["id"],
            "candidate_id": candidate["id"],
            "kind": candidate["kind"],
            "provenance": candidate["provenance"],
        }
        for section, (_points_value, candidate) in zip(plan["sections"], selected)
    ]
    return ContourLoop(combined), {
        "junction_count": len(junctions),
        "maximum_junction_tolerance_mm": tolerance,
        "provenance": provenance,
    }


def apply_segment_hybrid_plan(geometry, plan):
    result = deepcopy(geometry)
    loop_index = int(plan["loop_index"])
    loop_role = str(plan.get("loop_role", "outer"))
    target_loops = (
        result.inner_loops if loop_role == "inner" else result.outer_loops
    )
    if not 0 <= loop_index < len(target_loops):
        raise IndexError(f"Hybrid target {loop_role} loop does not exist.")
    current = target_loops[loop_index].normalized_points()
    if _source_hash(current) != plan["source_hash"]:
        raise ValueError("The source contour changed after this hybrid plan was created.")
    assembled, diagnostics = assemble_segment_hybrid(plan)
    assembled.is_hole = loop_role == "inner"
    target_loops[loop_index] = assembled
    report = validate_scan_geometry(result)
    if not report.valid:
        codes = ", ".join(issue.code for issue in report.issues if issue.severity == "error")
        raise ValueError(f"Hybrid contour is topologically invalid: {codes}")
    history = result.metadata.setdefault("segment_hybrid_history", [])
    history.append({
        "plan_id": plan["id"],
        "status": "applied",
        **diagnostics,
    })
    return result, diagnostics
