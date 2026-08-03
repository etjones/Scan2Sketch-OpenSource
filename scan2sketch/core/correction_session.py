"""Undo/redo correction session operating only on neutral millimetre geometry."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import math

from .models import CircleMM, PointMM, ScanGeometry, rescale_scan_geometry
from .primitive_fitting import fit_line_segment
from .smoothing import smooth_closed_contour
from .simplify import rdp_open
from .segment_hybrid import (
    apply_segment_hybrid_plan,
    build_segment_hybrid_plan,
    recompute_segment_candidates,
    merge_segment_with_next,
    select_segment_candidate,
    select_parallel_partner_lines,
    enforce_detected_relationships,
    split_segment,
    smart_segment_assessment,
)
from .validation import ValidationIssue, ValidationReport, validate_scan_geometry
from .measurement_uncertainty import refresh_geometry_measurement_uncertainty


class CorrectionRejected(ValueError):
    def __init__(self, message: str, issues: list[ValidationIssue]):
        super().__init__(message)
        self.issues = issues


@dataclass
class CorrectionState:
    geometry: ScanGeometry
    resolved_section_ids: set[str] = field(default_factory=set)
    description: str = "Ausgangszustand"


class CorrectionSession:
    """Validated command history without any FreeCAD document side effects."""

    def __init__(self, geometry: ScanGeometry):
        geometry = deepcopy(geometry)
        self._ensure_inner_contour_proposals(geometry)
        self._ensure_hole_circle_proposals(geometry)
        refresh_geometry_measurement_uncertainty(geometry, revision=0)
        report = validate_scan_geometry(geometry)
        if not report.valid:
            raise CorrectionRejected("Ausgangsgeometrie ist ungültig.", report.issues)
        self._history = [CorrectionState(deepcopy(geometry))]
        self._cursor = 0

    @staticmethod
    def _ensure_inner_contour_proposals(geometry: ScanGeometry) -> None:
        """Make every detected non-circular hole directly reviewable."""
        proposals = geometry.metadata.setdefault("primitive_proposals", [])
        represented = {
            int(item["target_inner_loop_index"])
            for item in proposals
            if item.get("kind") == "inner_contour"
            and item.get("target_inner_loop_index") is not None
            and item.get("status", "pending") != "ignored"
        }
        existing_ids = {str(item.get("id")) for item in proposals}
        for index, loop in enumerate(geometry.inner_loops):
            if index in represented:
                continue
            proposal_id = f"inner-contour-auto-{index}"
            suffix = 1
            while proposal_id in existing_ids:
                proposal_id = f"inner-contour-auto-{index}-{suffix}"
                suffix += 1
            existing_ids.add(proposal_id)
            proposals.append({
                "id": proposal_id,
                "kind": "inner_contour",
                "status": "pending",
                "target_inner_loop_index": index,
                "circle": None,
                "circle_plausible": False,
                "shape_kind": "freeform",
                "generated_for_review": True,
                "contour_points_mm": [
                    [point.x_mm, point.y_mm]
                    for point in loop.normalized_points()
                ],
            })

    @staticmethod
    def _ensure_hole_circle_proposals(geometry: ScanGeometry) -> None:
        """Make the visible blue circle itself directly selectable/editable."""
        proposals = geometry.metadata.setdefault("primitive_proposals", [])
        represented = {
            int(item["target_circle_index"])
            for item in proposals
            if item.get("kind") == "hole_circle"
            and item.get("target_circle_index") is not None
            and item.get("status", "pending") not in {"ignored"}
        }
        existing_ids = {str(item.get("id")) for item in proposals}
        for index, circle in enumerate(geometry.circles):
            if not circle.is_hole or index in represented:
                continue
            proposal_id = f"hole-circle-edit-{index}"
            suffix = 1
            while proposal_id in existing_ids:
                proposal_id = f"hole-circle-edit-{index}-{suffix}"
                suffix += 1
            existing_ids.add(proposal_id)
            proposals.append({
                "id": proposal_id,
                "kind": "hole_circle",
                "status": "pending",
                "target_circle_index": index,
                "ambiguity_group": f"hole-circle-edit-{index}",
                "generated_for_review": True,
                "recommended": True,
                "circle": {
                    "center": {
                        "x_mm": circle.center.x_mm,
                        "y_mm": circle.center.y_mm,
                    },
                    "radius_mm": circle.radius_mm,
                    "is_hole": True,
                    "rms_residual_mm": float(circle.rms_residual_mm or 0.0),
                    "max_residual_mm": float(circle.max_residual_mm or 0.0),
                },
            })

    @staticmethod
    def _prune_removed_inner_loop_references(
        geometry: ScanGeometry, loop_index: int
    ) -> None:
        """Remove every stale reference after deleting one polygonal hole.

        Inner contours are represented in three places while guided review is
        active: neutral geometry, primitive proposals and the smart-segment
        plan.  Updating only the geometry leaves a plan that later fails with
        ``source contour changed`` or, worse, addresses the next hole after
        indices shift.
        """
        plan = geometry.metadata.get("active_segment_hybrid")
        if plan:
            removed_ids = {
                item["id"] for item in plan.get("sections", [])
                if item.get("loop_role") == "inner"
                and int(item.get("loop_index", -1)) == loop_index
            }
            plan["sections"] = [
                item for item in plan.get("sections", [])
                if item.get("id") not in removed_ids
            ]
            for item in plan["sections"]:
                if (
                    item.get("loop_role") == "inner"
                    and int(item.get("loop_index", -1)) > loop_index
                ):
                    item["loop_index"] = int(item["loop_index"]) - 1
            plan["relationships"] = [
                relation for relation in plan.get("relationships", [])
                if not any(
                    section_id in removed_ids
                    for section_id in relation.get("section_ids", [])
                )
            ]
            groups = []
            for group in plan.get("loop_groups", []):
                if (
                    group.get("loop_role") == "inner"
                    and int(group.get("loop_index", -1)) == loop_index
                ):
                    continue
                if (
                    group.get("loop_role") == "inner"
                    and int(group.get("loop_index", -1)) > loop_index
                ):
                    group["loop_index"] = int(group["loop_index"]) - 1
                groups.append(group)
            plan["loop_groups"] = groups
            if not plan["sections"]:
                geometry.metadata.pop("active_segment_hybrid", None)

        # Several visual proposals can describe the same detected hole.  All
        # of them must be retired together before following indices shift.
        for proposal in geometry.metadata.get("primitive_proposals", []):
            target = proposal.get("target_inner_loop_index")
            if target is None:
                continue
            target = int(target)
            if target == loop_index:
                proposal["status"] = "ignored"
            elif target > loop_index:
                proposal["target_inner_loop_index"] = target - 1

    @property
    def geometry(self) -> ScanGeometry:
        return deepcopy(self._history[self._cursor].geometry)

    @property
    def resolved_section_ids(self) -> frozenset[str]:
        return frozenset(self._history[self._cursor].resolved_section_ids)

    @property
    def can_undo(self) -> bool:
        return self._cursor > 0

    @property
    def can_redo(self) -> bool:
        return self._cursor + 1 < len(self._history)

    @property
    def current_description(self) -> str:
        return self._history[self._cursor].description

    @property
    def history_position(self) -> int:
        """Opaque marker used by the UI to group one user gesture."""
        return self._cursor

    def squash_history_since(self, marker: int, description: str) -> None:
        """Make several implementation commits behave as one undo action."""
        marker = int(marker)
        if marker < 0 or marker >= len(self._history):
            raise ValueError("Ungültige Position im Korrekturverlauf.")
        if self._cursor <= marker:
            return
        final = deepcopy(self._history[self._cursor])
        final.description = str(description)
        self._history = self._history[: marker + 1] + [final]
        self._cursor = marker + 1

    def rollback_history_to(self, marker: int) -> None:
        """Discard partial commits after a failed grouped UI gesture."""
        marker = int(marker)
        if marker < 0 or marker >= len(self._history):
            raise ValueError("Ungültige Position im Korrekturverlauf.")
        self._history = self._history[: marker + 1]
        self._cursor = marker

    def validate(self) -> ValidationReport:
        return validate_scan_geometry(self._history[self._cursor].geometry)

    def _commit(self, state: CorrectionState) -> ValidationReport:
        refresh_geometry_measurement_uncertainty(
            state.geometry, revision=self._cursor + 1
        )
        report = validate_scan_geometry(state.geometry)
        if not report.valid:
            raise CorrectionRejected(
                "Korrektur würde eine ungültige Kontur erzeugen.", report.issues
            )
        del self._history[self._cursor + 1 :]
        self._history.append(deepcopy(state))
        self._cursor += 1
        return report

    def replace_outer_section(
        self,
        loop_index: int,
        start_index: int,
        end_index: int,
        replacement: list[PointMM],
        description: str = "Konturabschnitt ersetzt",
        resolved_section_id: str | None = None,
    ) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        if not 0 <= loop_index < len(state.geometry.outer_loops):
            raise IndexError("Außenkontur existiert nicht.")
        points = state.geometry.outer_loops[loop_index].normalized_points()
        if not 0 <= start_index < len(points) or not 0 <= end_index < len(points):
            raise IndexError("Konturabschnitt liegt außerhalb der Punktliste.")
        if len(replacement) < 2:
            raise ValueError("Ein Ersatzabschnitt benötigt mindestens zwei Punkte.")
        if start_index <= end_index:
            updated = points[:start_index] + list(replacement) + points[end_index + 1 :]
        else:
            # The selected forward run crosses the loop's storage origin. Rotate
            # the unaffected part to the front; loop geometry is origin-independent.
            updated = points[end_index + 1 : start_index] + list(replacement)
        state.geometry.outer_loops[loop_index].points = updated
        state.description = description
        if resolved_section_id is not None:
            state.resolved_section_ids.add(resolved_section_id)
        return self._commit(state)

    def replace_outer_loop(
        self,
        loop_index: int,
        points: list[PointMM],
        description: str = "Außenkontur ersetzt",
    ) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        if not 0 <= loop_index < len(state.geometry.outer_loops):
            raise IndexError("Außenkontur existiert nicht.")
        state.geometry.outer_loops[loop_index].points = list(points)
        state.description = description
        return self._commit(state)

    def set_circle_enabled(
        self,
        circle_index: int,
        enabled: bool,
        description: str | None = None,
    ) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        disabled = list(state.geometry.metadata.get("disabled_circles", []))
        if enabled:
            matching = [item for item in disabled if item[0] == circle_index]
            if not matching:
                return self.validate()
            _index, circle = matching[0]
            disabled.remove(matching[0])
            state.geometry.circles.insert(min(circle_index, len(state.geometry.circles)), circle)
        else:
            if not 0 <= circle_index < len(state.geometry.circles):
                raise IndexError("Kreis existiert nicht.")
            circle = state.geometry.circles.pop(circle_index)
            disabled.append((circle_index, circle))
        state.geometry.metadata["disabled_circles"] = disabled
        state.description = description or (
            "Innenkontur aktiviert" if enabled else "Innenkontur deaktiviert"
        )
        return self._commit(state)

    def resolve_section(self, section_id: str) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        state.resolved_section_ids.add(section_id)
        state.description = f"Korrekturabschnitt {section_id} bestätigt"
        return self._commit(state)

    def recalibrate(self, mm_per_pixel: float) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        previous = state.geometry.mm_per_pixel
        state.geometry = rescale_scan_geometry(state.geometry, mm_per_pixel)
        state.geometry.metadata["calibration_source"] = "two-point"
        state.geometry.metadata["previous_mm_per_pixel"] = previous
        state.description = "Maßstab per Zwei-Punkt-Kalibrierung geändert"
        return self._commit(state)

    def add_reference_measurement(
        self,
        first: PointMM,
        second: PointMM,
        real_distance_mm: float,
        *,
        mode: str = "check",
        measurement_uncertainty_mm: float = 0.02,
    ) -> dict[str, object]:
        """Apply a caliper measurement as check, scale or local point constraint."""
        if mode not in {"check", "calibrate", "adjust"}:
            raise ValueError("Unbekannter Referenzmaß-Modus.")
        if real_distance_mm <= 0 or measurement_uncertainty_mm < 0:
            raise ValueError("Referenzmaß und Messunsicherheit sind ungültig.")
        measured = math.hypot(
            second.x_mm - first.x_mm, second.y_mm - first.y_mm
        )
        if measured <= 1e-9:
            raise ValueError("Die Referenzpunkte müssen verschieden sein.")
        state = deepcopy(self._history[self._cursor])
        actual_mode = mode
        moved = 0.0
        target_description = "Nur geprüft"
        if mode == "calibrate":
            new_scale = state.geometry.mm_per_pixel * real_distance_mm / measured
            state.geometry = rescale_scan_geometry(state.geometry, new_scale)
            state.geometry.metadata["calibration_source"] = "two-point"
            target_description = "Gesamtmaßstab kalibriert"
        elif mode == "adjust":
            # Prefer a real circle when both clicks lie on opposite sides of it.
            circle_candidates = []
            for index, circle in enumerate(state.geometry.circles):
                errors = [
                    abs(math.hypot(point.x_mm - circle.center.x_mm, point.y_mm - circle.center.y_mm) - circle.radius_mm)
                    for point in (first, second)
                ]
                vectors = [
                    (point.x_mm - circle.center.x_mm, point.y_mm - circle.center.y_mm)
                    for point in (first, second)
                ]
                radii = [math.hypot(x, y) for x, y in vectors]
                opposite = (
                    (vectors[0][0] * vectors[1][0] + vectors[0][1] * vectors[1][1])
                    / max(radii[0] * radii[1], 1e-12)
                )
                if (
                    max(errors) <= max(1.0, 4.0 * state.geometry.mm_per_pixel)
                    and opposite <= -0.25
                ):
                    circle_candidates.append((max(errors), index))
            circle_match = min(circle_candidates)[1] if circle_candidates else None
            if circle_match is not None:
                circle = state.geometry.circles[circle_match]
                center = PointMM(
                    (first.x_mm + second.x_mm) * 0.5,
                    (first.y_mm + second.y_mm) * 0.5,
                )
                moved = max(
                    math.hypot(center.x_mm - circle.center.x_mm, center.y_mm - circle.center.y_mm),
                    abs(real_distance_mm * 0.5 - circle.radius_mm),
                )
                state.geometry.circles[circle_match] = CircleMM(
                    center, real_distance_mm * 0.5, circle.is_hole,
                    circle.rms_residual_mm, circle.max_residual_mm,
                )
                target_description = "Kreisdurchmesser lokal angepasst"
            else:
                choices = []
                for role, loops in (("outer", state.geometry.outer_loops), ("inner", state.geometry.inner_loops)):
                    for loop_index, loop in enumerate(loops):
                        for point_index, point in enumerate(loop.normalized_points()):
                            choices.append((point, role, loop_index, point_index))
                if len(choices) < 2:
                    raise ValueError("Keine anpassbare Kontur gefunden.")
                selected = []
                for picked in (first, second):
                    candidate = min(
                        choices,
                        key=lambda item: math.hypot(
                            item[0].x_mm - picked.x_mm,
                            item[0].y_mm - picked.y_mm,
                        ),
                    )
                    selected.append(candidate)
                if selected[0][1:] == selected[1][1:]:
                    raise ValueError("Bitte zwei verschiedene Konturpunkte auswählen.")
                a, b = selected[0][0], selected[1][0]
                dx, dy = b.x_mm - a.x_mm, b.y_mm - a.y_mm
                length = max(math.hypot(dx, dy), 1e-12)
                ux, uy = dx / length, dy / length
                center = PointMM((a.x_mm + b.x_mm) * 0.5, (a.y_mm + b.y_mm) * 0.5)
                replacements = [
                    PointMM(center.x_mm - ux * real_distance_mm * 0.5, center.y_mm - uy * real_distance_mm * 0.5),
                    PointMM(center.x_mm + ux * real_distance_mm * 0.5, center.y_mm + uy * real_distance_mm * 0.5),
                ]
                moved = max(
                    math.hypot(a.x_mm - replacements[0].x_mm, a.y_mm - replacements[0].y_mm),
                    math.hypot(b.x_mm - replacements[1].x_mm, b.y_mm - replacements[1].y_mm),
                )
                for selected_item, replacement in zip(selected, replacements):
                    _point, role, loop_index, point_index = selected_item
                    loops = state.geometry.inner_loops if role == "inner" else state.geometry.outer_loops
                    loops[loop_index].points[point_index] = replacement
                target_description = "Konturpunkte symmetrisch angepasst"
        record = {
            "id": f"reference-{self._cursor + 1}",
            "mode": actual_mode,
            "measured_before_mm": measured,
            "target_mm": float(real_distance_mm),
            "measurement_uncertainty_mm": float(measurement_uncertainty_mm),
            "difference_mm": float(real_distance_mm - measured),
            "maximum_geometry_movement_mm": float(moved),
            "description": target_description,
        }
        state.geometry.metadata.setdefault("reference_measurements", []).append(record)
        if mode == "adjust":
            state.geometry.metadata.pop("cad_primitive_plans", None)
        state.description = f"Referenzmaß: {target_description}"
        report = self._commit(state)
        return {**record, "valid": report.valid}

    def smooth_outer_loop(
        self,
        loop_index: int,
        maximum_displacement_mm: float = 0.25,
        strength: float = 0.65,
        iterations: int = 2,
        preserve_area: bool = True,
    ) -> dict[str, float | int]:
        """Apply a bounded, corner-preserving and undoable smoothing step."""
        state = deepcopy(self._history[self._cursor])
        if not 0 <= loop_index < len(state.geometry.outer_loops):
            raise IndexError("Außenkontur existiert nicht.")
        loop = state.geometry.outer_loops[loop_index]
        smoothed, diagnostics = smooth_closed_contour(
            loop.normalized_points(),
            strength=strength,
            iterations=iterations,
            maximum_displacement_mm=maximum_displacement_mm,
            preserve_area=preserve_area,
        )
        loop.points = smoothed
        history = state.geometry.metadata.setdefault("smoothing_history", [])
        history.append(dict(diagnostics))
        state.description = (
            "Außenkontur geglättet "
            f"(maximal {diagnostics['maximum_displacement_mm']:.3f} mm)"
        )
        self._commit(state)
        return diagnostics

    def start_segment_hybrid(
        self,
        loop_index: int = 0,
        boundaries=None,
        require_review: bool = False,
    ) -> dict[str, object]:
        state = deepcopy(self._history[self._cursor])
        if not 0 <= loop_index < len(state.geometry.outer_loops):
            raise IndexError("Außenkontur existiert nicht.")
        plan = build_segment_hybrid_plan(
            state.geometry.outer_loops[loop_index],
            loop_index=loop_index,
            loop_role="outer",
            boundaries=boundaries,
        )
        groups = [deepcopy(plan)]
        for inner_index, inner_loop in enumerate(state.geometry.inner_loops):
            if len(inner_loop.normalized_points()) < 4:
                continue
            groups.append(build_segment_hybrid_plan(
                inner_loop,
                loop_index=inner_index,
                loop_role="inner",
            ))
        if len(groups) > 1:
            plan["sections"] = [
                section for group in groups for section in group["sections"]
            ]
            plan["relationships"] = [
                relation for group in groups
                for relation in group.get("relationships", [])
            ]
            plan["loop_groups"] = [{
                key: deepcopy(value)
                for key, value in group.items()
                if key not in {"sections", "relationships"}
            } for group in groups]
        plan["require_review"] = bool(require_review)
        state.geometry.metadata["active_segment_hybrid"] = plan
        state.description = "Segment-Hybrid vorbereitet"
        self._commit(state)
        return deepcopy(plan)

    def set_segment_review_required(self, required: bool) -> dict[str, object]:
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        plan["require_review"] = bool(required)
        state.description = "Geführte Segmentprüfung aktiviert" if required else "Erweiterte Segmentprüfung aktiviert"
        self._commit(state)
        return deepcopy(plan)

    def smart_segment_assessment(
        self,
        loop_index: int = 0,
        minimum_extent_mm: float = 20.0,
        minimum_perimeter_mm: float = 55.0,
    ) -> dict[str, object]:
        geometry = self._history[self._cursor].geometry
        if not 0 <= loop_index < len(geometry.outer_loops):
            raise IndexError("Außenkontur existiert nicht.")
        return smart_segment_assessment(
            geometry.outer_loops[loop_index],
            minimum_extent_mm=minimum_extent_mm,
            minimum_perimeter_mm=minimum_perimeter_mm,
        )

    def recompute_segment_hybrid_section(
        self,
        section_id: str,
        quality: str = "precise",
    ) -> dict[str, object]:
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        updated = recompute_segment_candidates(plan, section_id, quality)
        state.geometry.metadata["active_segment_hybrid"] = updated
        state.description = f"Segment lokal neu berechnet ({quality})"
        self._commit(state)
        return deepcopy(next(
            item for item in updated["sections"] if item["id"] == section_id
        ))

    def add_external_segment_candidates(
        self, section_id: str, candidates: list[dict], quality="precise"
    ) -> dict[str, object]:
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        section = next(
            (item for item in plan["sections"] if item["id"] == section_id),
            None,
        )
        if section is None:
            raise KeyError(f"Unbekanntes Segment: {section_id}")
        for position, candidate in enumerate(candidates):
            points = candidate.get("points_mm", [])
            if len(points) < 2:
                continue
            normalized = dict(candidate)
            normalized["id"] = (
                f"{section_id}-"
                f"{candidate.get('id_suffix', f'image-edge-{position}')}"
            )
            normalized.pop("id_suffix", None)
            normalized.setdefault("kind", "image_edge")
            normalized.setdefault("maximum_displacement_mm", 0.0)
            normalized.setdefault("provenance", "original-scan-local-edge")
            section["candidates"] = [
                item for item in section["candidates"]
                if item.get("id") != normalized["id"]
            ] + [normalized]
        image_candidates = [
            item for item in section["candidates"]
            if item.get("kind") == "image_edge"
        ]
        if image_candidates:
            best = min(
                image_candidates,
                key=lambda item: (
                    float(item.get("uncertainty_mm", 1.0)),
                    float(item.get("rms_residual_mm", 1.0)),
                ),
            )
            section["recommended_candidate_id"] = best["id"]
        section.setdefault("local_recalculation", {})["original_scan"] = True
        section["local_recalculation"]["quality"] = quality
        state.description = "Segment aus Originalscan neu analysiert"
        self._commit(state)
        return deepcopy(section)

    def add_manual_guide_line_candidate(
        self, section_id: str, first: PointMM, second: PointMM
    ) -> dict[str, object]:
        """Turn a user-drawn direction into a reviewable line candidate."""
        dx, dy = second.x_mm - first.x_mm, second.y_mm - first.y_mm
        guide_length = (dx * dx + dy * dy) ** 0.5
        if guide_length < 0.25:
            raise ValueError("Die gezeichnete Führungslinie ist zu kurz.")
        ux, uy = dx / guide_length, dy / guide_length
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        section = next(
            (item for item in plan["sections"] if item["id"] == section_id), None
        )
        if section is None:
            raise KeyError(f"Unbekanntes Segment: {section_id}")
        source = next(
            item for item in section["candidates"] if item["kind"] == "source"
        )
        points = [PointMM(float(x), float(y)) for x, y in source["points_mm"]]

        def project(point):
            along = (point.x_mm - first.x_mm) * ux + (point.y_mm - first.y_mm) * uy
            return PointMM(first.x_mm + along * ux, first.y_mm + along * uy)

        projected = [project(points[0]), project(points[-1])]
        maximum = max(
            ((point.x_mm - project(point).x_mm) ** 2 + (point.y_mm - project(point).y_mm) ** 2) ** 0.5
            for point in points
        )
        if maximum > 5.0:
            raise ValueError(
                f"Die Führungslinie liegt mit {maximum:.2f} mm zu weit vom Segment entfernt."
            )
        candidate = {
            "id": f"{section_id}-manual-guide-line",
            "kind": "line",
            "points_mm": [[point.x_mm, point.y_mm] for point in projected],
            "maximum_displacement_mm": maximum,
            "uncertainty_mm": max(state.geometry.mm_per_pixel * 0.5, maximum * 0.15),
            "element_count": 1,
            "provenance": "user-drawn-cv-guide-line",
            "user_guide": True,
        }
        section["candidates"] = [
            item for item in section["candidates"] if item["id"] != candidate["id"]
        ] + [candidate]
        section["recommended_candidate_id"] = candidate["id"]
        state.geometry.metadata["active_segment_hybrid"] = plan
        state.description = "Gezeichnete Führungslinie als Vorschlag hinzugefügt"
        self._commit(state)
        return deepcopy(candidate)

    def add_manual_guide_path_candidate(
        self, section_id: str, guide_points: list[PointMM]
    ) -> dict[str, object]:
        """Splice a user-drawn material edge into only the touched source range."""
        if len(guide_points) < 2:
            raise ValueError("Die gezeichnete Kantenführung ist zu kurz.")
        guide_length = sum(
            math.hypot(end.x_mm - start.x_mm, end.y_mm - start.y_mm)
            for start, end in zip(guide_points, guide_points[1:])
        )
        if guide_length < 0.25:
            raise ValueError("Die gezeichnete Kantenführung ist zu kurz.")
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        section = next(
            (item for item in plan["sections"] if item["id"] == section_id), None
        )
        if section is None:
            raise KeyError(f"Unbekanntes Segment: {section_id}")
        source_item = next(
            item for item in section["candidates"] if item["kind"] == "source"
        )
        source = [PointMM(float(x), float(y)) for x, y in source_item["points_mm"]]
        guide = [guide_points[0]]
        for point in guide_points[1:]:
            if math.hypot(point.x_mm - guide[-1].x_mm, point.y_mm - guide[-1].y_mm) > 1e-9:
                guide.append(point)

        def project_to_source(point):
            best = None
            for index, (start, end) in enumerate(zip(source, source[1:])):
                dx = end.x_mm - start.x_mm
                dy = end.y_mm - start.y_mm
                length_squared = dx * dx + dy * dy
                if length_squared <= 1e-18:
                    continue
                t = max(0.0, min(1.0, (
                    (point.x_mm - start.x_mm) * dx
                    + (point.y_mm - start.y_mm) * dy
                ) / length_squared))
                projected = PointMM(start.x_mm + t * dx, start.y_mm + t * dy)
                distance = math.hypot(
                    point.x_mm - projected.x_mm, point.y_mm - projected.y_mm
                )
                item = (distance, index + t, index, t, projected)
                if best is None or item[:2] < best[:2]:
                    best = item
            if best is None:
                raise ValueError("Das ausgewählte Segment besitzt keine gültige Kante.")
            return best

        first_contact = project_to_source(guide[0])
        last_contact = project_to_source(guide[-1])
        if first_contact[1] > last_contact[1]:
            guide.reverse()
            first_contact, last_contact = last_contact, first_contact
        maximum_contact = max(first_contact[0], last_contact[0])
        if maximum_contact > 2.0:
            raise ValueError(
                "Anfang und Ende der gezeichneten Kante müssen die bestehende "
                f"Kontur treffen (Abstand {maximum_contact:.2f} mm)."
            )
        if last_contact[1] - first_contact[1] < 0.05:
            raise ValueError("Die gezeichnete Kante trifft keinen eindeutigen Teilabschnitt.")

        start_index = first_contact[2]
        end_index = last_contact[2]
        start_point = first_contact[4]
        end_point = last_contact[4]
        prefix = list(source[: start_index + 1])
        suffix = list(source[end_index + 1 :])

        def append_unique(target, point):
            if not target or math.hypot(
                point.x_mm - target[-1].x_mm, point.y_mm - target[-1].y_mm
            ) > 1e-9:
                target.append(point)

        replacement = []
        append_unique(replacement, start_point)
        for point in guide[1:-1]:
            append_unique(replacement, point)
        append_unique(replacement, end_point)
        guided = list(prefix)
        for point in replacement:
            append_unique(guided, point)
        for point in suffix:
            append_unique(guided, point)
        maximum = max(project_to_source(point)[0] for point in guide)
        if maximum > 5.0:
            raise ValueError(
                f"Die Kantenführung liegt mit {maximum:.2f} mm zu weit vom Segment entfernt."
            )
        candidate = {
            "id": f"{section_id}-manual-guide-path",
            "kind": "spline",
            "points_mm": [[point.x_mm, point.y_mm] for point in guided],
            "maximum_displacement_mm": maximum,
            "uncertainty_mm": max(state.geometry.mm_per_pixel * 0.5, 0.03),
            "element_count": 1,
            "provenance": "user-drawn-material-edge-guide",
            "user_guide": True,
            "guide_points_mm": [[point.x_mm, point.y_mm] for point in replacement],
            "guide_subpath_mm": [[point.x_mm, point.y_mm] for point in replacement],
            "splice_prefix_mm": [[point.x_mm, point.y_mm] for point in prefix],
            "splice_suffix_mm": [[point.x_mm, point.y_mm] for point in suffix],
            "contact_distances_mm": [first_contact[0], last_contact[0]],
            "exact_user_path": True,
        }
        section["candidates"] = [
            item for item in section["candidates"] if item["id"] != candidate["id"]
        ] + [candidate]
        section["recommended_candidate_id"] = candidate["id"]
        state.geometry.metadata["active_segment_hybrid"] = plan
        state.description = "Gezeichnete Materialkante als Vorschlag hinzugefügt"
        self._commit(state)
        return deepcopy(candidate)

    def split_segment_hybrid_section(self, section_id, quality="precise"):
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        updated = split_segment(plan, section_id, quality)
        state.geometry.metadata["active_segment_hybrid"] = updated
        state.description = "Smartes Segment geteilt"
        self._commit(state)
        return deepcopy(updated)

    def merge_segment_hybrid_section(self, section_id, quality="precise"):
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        updated = merge_segment_with_next(plan, section_id, quality)
        state.geometry.metadata["active_segment_hybrid"] = updated
        state.description = "Smarte Segmente verbunden"
        self._commit(state)
        return deepcopy(updated)

    def select_parallel_segment_lines(self, section_id):
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        updated = select_parallel_partner_lines(plan, section_id)
        state.geometry.metadata["active_segment_hybrid"] = updated
        state.description = "Parallele Segmentseiten gemeinsam ausgewählt"
        self._commit(state)
        return deepcopy(updated)

    def optimize_detected_relationships(self):
        """Apply reviewable coupled segment and circle relationships."""
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if plan:
            state.geometry.metadata["active_segment_hybrid"] = (
                enforce_detected_relationships(plan)
            )
        circles = list(state.geometry.circles)
        optimized = list(circles)
        relations = []
        # Concentric candidates: scanner noise may place nominally common
        # centres a fraction of a millimetre apart. Preserve every radius.
        consumed = set()
        for index, circle in enumerate(circles):
            if index in consumed:
                continue
            group = [index]
            for other_index in range(index + 1, len(circles)):
                other = circles[other_index]
                distance = ((circle.center.x_mm - other.center.x_mm) ** 2 + (circle.center.y_mm - other.center.y_mm) ** 2) ** 0.5
                if distance <= 0.25:
                    group.append(other_index)
            if len(group) < 2:
                continue
            center = PointMM(
                sum(circles[value].center.x_mm for value in group) / len(group),
                sum(circles[value].center.y_mm for value in group) / len(group),
            )
            for value in group:
                old = optimized[value]
                optimized[value] = CircleMM(center, old.radius_mm, old.is_hole, old.rms_residual_mm, old.max_residual_mm)
                consumed.add(value)
            relations.append({"kind": "concentric", "circle_indices": group, "center": [center.x_mm, center.y_mm]})
        # Equal-radius candidates remain independent in position.
        for index, circle in enumerate(optimized):
            for other_index in range(index + 1, len(optimized)):
                other = optimized[other_index]
                relative = abs(circle.radius_mm - other.radius_mm) / max(circle.radius_mm, other.radius_mm, 1e-9)
                center_distance = ((circle.center.x_mm - other.center.x_mm) ** 2 + (circle.center.y_mm - other.center.y_mm) ** 2) ** 0.5
                if relative <= 0.03 and center_distance > 0.25:
                    radius = (circle.radius_mm + other.radius_mm) * 0.5
                    optimized[index] = CircleMM(circle.center, radius, circle.is_hole, circle.rms_residual_mm, circle.max_residual_mm)
                    optimized[other_index] = CircleMM(other.center, radius, other.is_hole, other.rms_residual_mm, other.max_residual_mm)
                    relations.append({"kind": "equal_radius", "circle_indices": [index, other_index], "radius_mm": radius})
        state.geometry.circles = optimized
        state.geometry.metadata["optimized_geometric_relationships"] = relations
        state.description = "Geometrische Beziehungen gemeinsam optimiert"
        self._commit(state)
        return {
            "segment_relationship_count": len(
                state.geometry.metadata.get("active_segment_hybrid", {}).get("relationships", [])
            ),
            "circle_relationships": deepcopy(relations),
        }

    def move_segment_boundary(
        self, section_id: str, endpoint: str, point_mm: PointMM
    ) -> dict[str, object]:
        if endpoint not in {"start", "end"}:
            raise ValueError("Unbekannte Segmentgrenze.")
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        sections = plan["sections"]
        position = next(
            (index for index, item in enumerate(sections) if item["id"] == section_id),
            None,
        )
        if position is None:
            raise KeyError(f"Unbekanntes Segment: {section_id}")
        loop_index = int(plan["loop_index"])
        points = state.geometry.outer_loops[loop_index].normalized_points()
        nearest_candidates = sorted(
            range(len(points)),
            key=lambda index: (
                (points[index].x_mm - point_mm.x_mm) ** 2
                + (points[index].y_mm - point_mm.y_mm) ** 2
            ),
        )
        boundaries = [
            int(section["start_index"])
            for section in sections
            if section.get("start_index") is not None
        ]
        target_position = position if endpoint == "start" else (position + 1) % len(sections)
        old_boundary = int(sections[target_position].get("start_index", boundaries[target_position]))
        chosen = None
        for nearest in nearest_candidates:
            proposed = sorted(set(
                nearest if value == old_boundary else value
                for value in boundaries
            ))
            if len(proposed) != len(boundaries):
                continue
            cyclic_gaps = [
                (proposed[(index + 1) % len(proposed)] - value) % len(points)
                for index, value in enumerate(proposed)
            ]
            if min(cyclic_gaps) >= 2:
                chosen = proposed
                break
        boundaries = chosen or []
        if len(boundaries) < 2:
            raise ValueError("Die Segmentgrenzen würden zusammenfallen.")
        updated = build_segment_hybrid_plan(
            state.geometry.outer_loops[loop_index],
            loop_index=loop_index,
            boundaries=boundaries,
        )
        state.geometry.metadata["active_segment_hybrid"] = updated
        state.description = "Segmentgrenze verschoben"
        self._commit(state)
        return deepcopy(updated)

    def keep_all_original_proposals(self) -> ValidationReport:
        """Resolve optional suggestions without changing the detected geometry."""
        state = deepcopy(self._history[self._cursor])
        for proposal in state.geometry.metadata.get("primitive_proposals", []):
            if proposal.get("status") == "pending":
                proposal["status"] = "rejected"
        state.geometry.metadata.pop("active_segment_hybrid", None)
        state.description = "Direkt mit der erkannten Grundkontur fortgefahren"
        return self._commit(state)

    def select_segment_hybrid_candidate(
        self,
        section_id: str,
        candidate_id: str,
    ) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        state.geometry.metadata["active_segment_hybrid"] = select_segment_candidate(
            plan, section_id, candidate_id
        )
        state.description = f"Hybrid-Kandidat gewählt: {candidate_id}"
        return self._commit(state)

    def preview_segment_hybrid_candidate(
        self,
        section_id: str,
        candidate_id: str,
    ) -> ValidationReport:
        """Select a preview candidate without growing the undo history.

        Candidate browsing is intentionally transient. Applying the complete
        hybrid remains a normal committed operation and can be undone.
        """
        state = self._history[self._cursor]
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        section = next(
            (item for item in plan.get("sections", []) if item["id"] == section_id),
            None,
        )
        if section is None:
            raise KeyError(f"Unknown hybrid section: {section_id}")
        if not any(
            item["id"] == candidate_id for item in section.get("candidates", [])
        ):
            raise KeyError(f"Unknown section candidate: {candidate_id}")
        section["selected_candidate_id"] = candidate_id
        section["reviewed"] = True
        section["review_decision"] = candidate_id
        return self.validate()

    def apply_segment_hybrid(self) -> dict[str, object]:
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        # Every section already has a ranked default candidate. Manual review
        # is optional and only changes sections the user explicitly selects.
        if plan.get("loop_groups"):
            geometry = state.geometry
            group_diagnostics = []
            cad_segment_plans = []
            for group in plan["loop_groups"]:
                role = group.get("loop_role", "outer")
                index = int(group["loop_index"])
                sections = [
                    deepcopy(section) for section in plan["sections"]
                    if section.get("loop_role", "outer") == role
                    and int(section.get("loop_index", 0)) == index
                ]
                subplan = {
                    **deepcopy(group),
                    "sections": sections,
                    "relationships": [
                        deepcopy(relation)
                        for relation in plan.get("relationships", [])
                        if all(any(
                            section["id"] == section_id
                            for section in sections
                        ) for section_id in relation.get("section_ids", []))
                    ],
                }
                geometry, details = apply_segment_hybrid_plan(geometry, subplan)
                cad_segment_plans.append(deepcopy(subplan))
                group_diagnostics.append({
                    "loop_role": role, "loop_index": index, **details,
                })
            diagnostics = {
                "loop_group_count": len(group_diagnostics),
                "loop_groups": group_diagnostics,
            }
            for cad_plan in cad_segment_plans:
                role = cad_plan.get("loop_role", "outer")
                index = int(cad_plan.get("loop_index", 0))
                loops = geometry.inner_loops if role == "inner" else geometry.outer_loops
                if 0 <= index < len(loops):
                    cad_plan["applied_loop_points_mm"] = [
                        [point.x_mm, point.y_mm]
                        for point in loops[index].normalized_points()
                    ]
            geometry.metadata["cad_segment_plans"] = cad_segment_plans
        else:
            geometry, diagnostics = apply_segment_hybrid_plan(state.geometry, plan)
            cad_plan = deepcopy(plan)
            role = cad_plan.get("loop_role", "outer")
            index = int(cad_plan.get("loop_index", 0))
            loops = geometry.inner_loops if role == "inner" else geometry.outer_loops
            cad_plan["applied_loop_points_mm"] = [
                [point.x_mm, point.y_mm]
                for point in loops[index].normalized_points()
            ]
            geometry.metadata["cad_segment_plans"] = [cad_plan]
        geometry.metadata.pop("active_segment_hybrid", None)
        state.geometry = geometry
        state.description = "Segment-Hybrid angewendet"
        self._commit(state)
        return diagnostics

    def cancel_segment_hybrid(self) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        if "active_segment_hybrid" not in state.geometry.metadata:
            return self.validate()
        state.geometry.metadata.pop("active_segment_hybrid", None)
        state.description = "Segment-Hybrid verworfen"
        return self._commit(state)

    def remove_inner_contour_from_segment_hybrid(
        self, section_id: str
    ) -> ValidationReport:
        """Remove the complete closed inner loop owning a smart segment."""
        state = deepcopy(self._history[self._cursor])
        plan = state.geometry.metadata.get("active_segment_hybrid")
        if not plan:
            raise ValueError("Es ist kein Segment-Hybrid aktiv.")
        section = next(
            (item for item in plan.get("sections", [])
             if item.get("id") == section_id),
            None,
        )
        if section is None or section.get("loop_role") != "inner":
            raise ValueError("Bitte ein Segment einer Innenkontur auswählen.")
        loop_index = int(section.get("loop_index", -1))
        if not 0 <= loop_index < len(state.geometry.inner_loops):
            raise IndexError("Innenkontur existiert nicht.")
        state.geometry.inner_loops.pop(loop_index)

        removed_ids = {
            item["id"] for item in plan.get("sections", [])
            if item.get("loop_role") == "inner"
            and int(item.get("loop_index", -1)) == loop_index
        }
        plan["sections"] = [
            item for item in plan.get("sections", [])
            if item.get("id") not in removed_ids
        ]
        for item in plan["sections"]:
            if (
                item.get("loop_role") == "inner"
                and int(item.get("loop_index", -1)) > loop_index
            ):
                item["loop_index"] = int(item["loop_index"]) - 1
        plan["relationships"] = [
            relation for relation in plan.get("relationships", [])
            if not any(
                section_value in removed_ids
                for section_value in relation.get("section_ids", [])
            )
        ]
        groups = []
        for group in plan.get("loop_groups", []):
            if (
                group.get("loop_role") == "inner"
                and int(group.get("loop_index", -1)) == loop_index
            ):
                continue
            if (
                group.get("loop_role") == "inner"
                and int(group.get("loop_index", -1)) > loop_index
            ):
                group["loop_index"] = int(group["loop_index"]) - 1
            groups.append(group)
        plan["loop_groups"] = groups

        for proposal in state.geometry.metadata.get("primitive_proposals", []):
            target = proposal.get("target_inner_loop_index")
            if target is None:
                continue
            target = int(target)
            if target == loop_index:
                proposal["status"] = "ignored"
            elif target > loop_index:
                proposal["target_inner_loop_index"] = target - 1
        if not plan["sections"]:
            state.geometry.metadata.pop("active_segment_hybrid", None)
        state.description = "Falsche Innenkontur vollständig entfernt"
        return self._commit(state)

    def accept_circle_proposal(self, proposal_id: str) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        proposals = state.geometry.metadata.get("primitive_proposals", [])
        proposal = next((item for item in proposals if item.get("id") == proposal_id), None)
        if proposal is None:
            raise KeyError(f"Primitivvorschlag existiert nicht: {proposal_id}")
        if proposal.get("status") == "accepted":
            return self.validate()
        if proposal.get("kind") != "outer_circle":
            raise ValueError("Nur Außenkreis-Vorschläge werden derzeit unterstützt.")
        loop_index = int(proposal["target_loop_index"])
        if not 0 <= loop_index < len(state.geometry.outer_loops):
            raise IndexError("Ziel-Außenkontur existiert nicht.")
        circle_data = proposal["circle"]
        center_data = circle_data["center"]
        circle = CircleMM(
            PointMM(float(center_data["x_mm"]), float(center_data["y_mm"])),
            float(circle_data["radius_mm"]),
            is_hole=False,
            rms_residual_mm=circle_data.get("rms_residual_mm"),
            max_residual_mm=circle_data.get("max_residual_mm"),
        )
        state.geometry.outer_loops.pop(loop_index)
        state.geometry.circles.append(circle)
        state.geometry.metadata.pop("active_segment_hybrid", None)
        state.geometry.metadata.pop("cad_segment_plans", None)
        group = proposal.get("ambiguity_group")
        for item in proposals:
            if group and item.get("ambiguity_group") == group:
                item["status"] = (
                    "accepted" if item.get("id") == proposal_id else "rejected"
                )
        proposal["status"] = "accepted"
        state.description = "Außenkontur als Kreis übernommen"
        return self._commit(state)

    def adjust_circle_proposal(
        self, proposal_id: str, center_x_mm: float,
        center_y_mm: float, radius_mm: float,
    ) -> ValidationReport:
        """Move/resize a reviewable circle without silently accepting it."""
        if float(radius_mm) <= 0:
            raise ValueError("Kreisradius ist null oder negativ.")
        state = deepcopy(self._history[self._cursor])
        proposal = next(
            (item for item in state.geometry.metadata.get("primitive_proposals", [])
             if item.get("id") == proposal_id),
            None,
        )
        if proposal is None or not proposal.get("circle"):
            raise ValueError("Kreisvorschlag existiert nicht.")
        proposal.setdefault("original_circle", deepcopy(proposal["circle"]))
        proposal["circle"]["center"] = {
            "x_mm": float(center_x_mm), "y_mm": float(center_y_mm),
        }
        proposal["circle"]["radius_mm"] = float(radius_mm)
        proposal["manually_adjusted"] = True
        proposal["recommended"] = True
        state.description = f"Kreisvorschlag angepasst: {proposal_id}"
        return self._commit(state)

    def add_outer_line_proposal(
        self,
        loop_index: int,
        start_index: int,
        end_index: int,
        maximum_rms_mm: float = 0.25,
        maximum_deviation_mm: float = 0.60,
    ) -> dict[str, object]:
        state = deepcopy(self._history[self._cursor])
        if not 0 <= loop_index < len(state.geometry.outer_loops):
            raise IndexError("Außenkontur existiert nicht.")
        points = state.geometry.outer_loops[loop_index].normalized_points()
        if not 0 <= start_index < len(points) or not 0 <= end_index < len(points):
            raise IndexError("Konturabschnitt liegt außerhalb der Punktliste.")
        selected = (
            points[start_index : end_index + 1]
            if start_index <= end_index
            else points[start_index:] + points[: end_index + 1]
        )
        fit = fit_line_segment(selected)
        if (
            fit.rms_residual_mm > maximum_rms_mm
            or fit.max_residual_mm > maximum_deviation_mm
        ):
            raise ValueError(
                "Der markierte Abschnitt weicht zu stark von einer Geraden ab: "
                f"RMS {fit.rms_residual_mm:.3f} mm, "
                f"Maximum {fit.max_residual_mm:.3f} mm."
            )
        proposal_id = f"outer-line-{loop_index}-{start_index}-{end_index}"
        proposal = {
            "id": proposal_id,
            "kind": "outer_line",
            "status": "pending",
            "target_loop_index": loop_index,
            "start_index": start_index,
            "end_index": end_index,
            "line": {
                "start": {"x_mm": fit.start.x_mm, "y_mm": fit.start.y_mm},
                "end": {"x_mm": fit.end.x_mm, "y_mm": fit.end.y_mm},
                "rms_residual_mm": fit.rms_residual_mm,
                "max_residual_mm": fit.max_residual_mm,
                "sample_count": fit.sample_count,
            },
        }
        proposals = state.geometry.metadata.setdefault("primitive_proposals", [])
        proposals[:] = [item for item in proposals if item.get("id") != proposal_id]
        proposals.append(proposal)
        state.description = "Geradenvorschlag erzeugt"
        self._commit(state)
        return deepcopy(proposal)

    def accept_primitive_proposal(self, proposal_id: str) -> ValidationReport:
        proposal = next(
            (
                item
                for item in self._history[self._cursor].geometry.metadata.get(
                    "primitive_proposals", []
                )
                if item.get("id") == proposal_id
            ),
            None,
        )
        if proposal is None:
            raise KeyError(f"Primitivvorschlag existiert nicht: {proposal_id}")
        if proposal.get("kind") == "outer_circle":
            return self.accept_circle_proposal(proposal_id)
        if proposal.get("kind") == "hole_circle":
            state = deepcopy(self._history[self._cursor])
            proposals = state.geometry.metadata.get("primitive_proposals", [])
            selected = next(item for item in proposals if item.get("id") == proposal_id)
            circle_index = int(selected["target_circle_index"])
            if not 0 <= circle_index < len(state.geometry.circles):
                raise IndexError("Kreis existiert nicht.")
            data = selected["circle"]
            center = data["center"]
            state.geometry.circles[circle_index] = CircleMM(
                PointMM(float(center["x_mm"]), float(center["y_mm"])),
                float(data["radius_mm"]),
                is_hole=True,
                rms_residual_mm=data.get("rms_residual_mm"),
                max_residual_mm=data.get("max_residual_mm"),
            )
            group = selected.get("ambiguity_group")
            for item in proposals:
                if item.get("ambiguity_group") == group:
                    item["status"] = "accepted" if item.get("id") == proposal_id else "rejected"
            state.description = "Alternative Lochkante als Kreis uebernommen"
            return self._commit(state)
        if proposal.get("kind") == "inner_contour":
            state = deepcopy(self._history[self._cursor])
            proposals = state.geometry.metadata.get("primitive_proposals", [])
            selected = next(item for item in proposals if item.get("id") == proposal_id)
            circle_data = selected.get("circle")
            if not circle_data:
                raise ValueError("Diese Innenkontur ist keinem Kreis ausreichend ähnlich.")
            loop_index = int(selected["target_inner_loop_index"])
            if not 0 <= loop_index < len(state.geometry.inner_loops):
                raise IndexError("Innenkontur existiert nicht.")
            center = circle_data["center"]
            state.geometry.inner_loops.pop(loop_index)
            state.geometry.circles.append(CircleMM(
                PointMM(float(center["x_mm"]), float(center["y_mm"])),
                float(circle_data["radius_mm"]),
                is_hole=True,
                rms_residual_mm=circle_data.get("rms_residual_mm"),
                max_residual_mm=circle_data.get("max_residual_mm"),
            ))
            # If smart-segment review is active, the converted contour no
            # longer exists as a polygon loop. Remove its complete segment
            # group and reindex later inner-loop groups atomically.
            active_plan = state.geometry.metadata.get("active_segment_hybrid")
            if active_plan:
                removed_ids = {
                    item["id"] for item in active_plan.get("sections", [])
                    if item.get("loop_role") == "inner"
                    and int(item.get("loop_index", -1)) == loop_index
                }
                active_plan["sections"] = [
                    item for item in active_plan.get("sections", [])
                    if item.get("id") not in removed_ids
                ]
                for item in active_plan["sections"]:
                    if (
                        item.get("loop_role") == "inner"
                        and int(item.get("loop_index", -1)) > loop_index
                    ):
                        item["loop_index"] = int(item["loop_index"]) - 1
                active_plan["relationships"] = [
                    relation
                    for relation in active_plan.get("relationships", [])
                    if not any(
                        value in removed_ids
                        for value in relation.get("section_ids", [])
                    )
                ]
                groups = []
                for group in active_plan.get("loop_groups", []):
                    if (
                        group.get("loop_role") == "inner"
                        and int(group.get("loop_index", -1)) == loop_index
                    ):
                        continue
                    if (
                        group.get("loop_role") == "inner"
                        and int(group.get("loop_index", -1)) > loop_index
                    ):
                        group["loop_index"] = int(group["loop_index"]) - 1
                    groups.append(group)
                active_plan["loop_groups"] = groups
            selected["status"] = "accepted"
            for item in proposals:
                target = item.get("target_inner_loop_index")
                if item is not selected and target is not None and int(target) > loop_index:
                    item["target_inner_loop_index"] = int(target) - 1
            state.description = "Innenkontur als Kreis übernommen"
            return self._commit(state)
        if proposal.get("kind") == "outer_regular_polygon":
            state = deepcopy(self._history[self._cursor])
            selected = next(
                item
                for item in state.geometry.metadata.get(
                    "primitive_proposals", []
                )
                if item.get("id") == proposal_id
            )
            loop_index = int(selected["target_loop_index"])
            polygon = selected["polygon"]
            state.geometry.outer_loops[loop_index].points = [
                PointMM(
                    float(vertex["x_mm"]),
                    float(vertex["y_mm"]),
                )
                for vertex in polygon["vertices"]
            ]
            state.geometry.metadata.pop("active_segment_hybrid", None)
            state.geometry.metadata.pop("cad_segment_plans", None)
            selected["status"] = "accepted"
            state.description = (
                f"Regelmaessiges {int(polygon['sides'])}-Eck uebernommen"
            )
            return self._commit(state)
        if proposal.get("kind") != "outer_line":
            raise ValueError("Nicht unterstützter Primitivvorschlag.")
        state = deepcopy(self._history[self._cursor])
        proposal = next(
            item
            for item in state.geometry.metadata.get("primitive_proposals", [])
            if item.get("id") == proposal_id
        )
        loop_index = int(proposal["target_loop_index"])
        points = state.geometry.outer_loops[loop_index].normalized_points()
        start_index = int(proposal["start_index"])
        end_index = int(proposal["end_index"])
        line = proposal["line"]
        replacement = [
            PointMM(float(line["start"]["x_mm"]), float(line["start"]["y_mm"])),
            PointMM(float(line["end"]["x_mm"]), float(line["end"]["y_mm"])),
        ]
        if start_index <= end_index:
            updated = points[:start_index] + replacement + points[end_index + 1 :]
        else:
            updated = points[end_index + 1 : start_index] + replacement
        state.geometry.outer_loops[loop_index].points = updated
        proposal["status"] = "accepted"
        state.description = "Konturabschnitt als Gerade übernommen"
        return self._commit(state)

    def ignore_inner_contour_proposal(self, proposal_id: str) -> ValidationReport:
        """Remove one detected inner contour while keeping the outer mask intact."""
        state = deepcopy(self._history[self._cursor])
        proposals = state.geometry.metadata.get("primitive_proposals", [])
        selected = next(
            (item for item in proposals if item.get("id") == proposal_id), None
        )
        if selected is None or selected.get("kind") != "inner_contour":
            raise ValueError("Bitte eine erkannte Innenkontur auswählen.")
        if selected.get("status") != "pending":
            raise ValueError("Diese Innenkontur wurde bereits entschieden.")
        loop_index = int(selected["target_inner_loop_index"])
        if not 0 <= loop_index < len(state.geometry.inner_loops):
            raise IndexError("Innenkontur existiert nicht.")
        state.geometry.inner_loops.pop(loop_index)
        self._prune_removed_inner_loop_references(
            state.geometry, loop_index
        )
        state.description = "Falsch erkannte Innenkontur ignoriert"
        return self._commit(state)

    def reject_primitive_proposal(self, proposal_id: str) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        proposals = state.geometry.metadata.get("primitive_proposals", [])
        proposal = next((item for item in proposals if item.get("id") == proposal_id), None)
        if proposal is None:
            raise KeyError(f"Primitivvorschlag existiert nicht: {proposal_id}")
        if proposal.get("status") == "accepted":
            raise ValueError("Ein übernommener Vorschlag muss zuerst rückgängig gemacht werden.")
        group = proposal.get("ambiguity_group")
        for item in proposals:
            if item.get("id") == proposal_id or (
                group and item.get("ambiguity_group") == group
            ):
                if item.get("status") != "accepted":
                    item["status"] = "rejected"
        state.description = "Originalkontur beibehalten"
        return self._commit(state)

    def undo(self) -> bool:
        if not self.can_undo:
            return False
        self._cursor -= 1
        return True

    def redo(self) -> bool:
        if not self.can_redo:
            return False
        self._cursor += 1
        return True
