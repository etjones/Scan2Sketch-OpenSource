"""Undo/redo correction session operating only on neutral millimetre geometry."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field

from .models import CircleMM, PointMM, ScanGeometry, rescale_scan_geometry
from .primitive_fitting import fit_line_segment
from .smoothing import smooth_closed_contour
from .validation import ValidationIssue, ValidationReport, validate_scan_geometry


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
        report = validate_scan_geometry(geometry)
        if not report.valid:
            raise CorrectionRejected("Ausgangsgeometrie ist ungültig.", report.issues)
        self._history = [CorrectionState(deepcopy(geometry))]
        self._cursor = 0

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

    def validate(self) -> ValidationReport:
        return validate_scan_geometry(self._history[self._cursor].geometry)

    def _commit(self, state: CorrectionState) -> ValidationReport:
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

    def smooth_outer_loop(
        self,
        loop_index: int,
        maximum_displacement_mm: float = 0.25,
        strength: float = 0.35,
        iterations: int = 2,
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
        proposal["status"] = "accepted"
        state.description = "Außenkontur als Kreis übernommen"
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

    def reject_primitive_proposal(self, proposal_id: str) -> ValidationReport:
        state = deepcopy(self._history[self._cursor])
        proposals = state.geometry.metadata.get("primitive_proposals", [])
        proposal = next((item for item in proposals if item.get("id") == proposal_id), None)
        if proposal is None:
            raise KeyError(f"Primitivvorschlag existiert nicht: {proposal_id}")
        if proposal.get("status") == "accepted":
            raise ValueError("Ein übernommener Vorschlag muss zuerst rückgängig gemacht werden.")
        proposal["status"] = "rejected"
        state.description = "Primitivvorschlag abgelehnt"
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
