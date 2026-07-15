"""Conservative reconstruction primitives for calibrated orthographic views.

This module deliberately supports only cases whose 3-D dimensions are uniquely
determined by aligned silhouettes.  It must not be presented as a general 3-D
scanner.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OrthographicViewSizeMM:
    horizontal_mm: float
    vertical_mm: float

    def __post_init__(self):
        if self.horizontal_mm <= 0 or self.vertical_mm <= 0:
            raise ValueError("Ansichtsmaße müssen größer als 0 mm sein.")


@dataclass(frozen=True)
class CuboidReconstructionMM:
    x_mm: float
    y_mm: float
    z_mm: float
    maximum_view_disagreement_mm: float


@dataclass(frozen=True)
class OrthographicConsistencyMM:
    x_mm: float
    y_mm: float
    z_mm: float
    disagreements_mm: dict[str, float]


def validate_orthographic_extents(
    xy: OrthographicViewSizeMM,
    xz: OrthographicViewSizeMM,
    yz: OrthographicViewSizeMM,
    maximum_disagreement_mm: float = 0.30,
) -> OrthographicConsistencyMM:
    """Validate shared X/Y/Z extents without assuming a rectangular outline."""
    if maximum_disagreement_mm <= 0:
        raise ValueError("Die Konsistenztoleranz muss größer als 0 mm sein.")
    pairs = {
        "X": (xy.horizontal_mm, xz.horizontal_mm),
        "Y": (xy.vertical_mm, yz.horizontal_mm),
        "Z": (xz.vertical_mm, yz.vertical_mm),
    }
    disagreements = {axis: abs(first - second) for axis, (first, second) in pairs.items()}
    invalid = [axis for axis, difference in disagreements.items() if difference > maximum_disagreement_mm]
    if invalid:
        details = ", ".join(f"{axis}: {disagreements[axis]:.3f} mm" for axis in invalid)
        raise ValueError("Die Ansichten widersprechen sich bei " + details + ".")
    return OrthographicConsistencyMM(
        *(sum(pairs[axis]) * 0.5 for axis in ("X", "Y", "Z")),
        disagreements,
    )


def reconstruct_axis_aligned_cuboid(
    xy: OrthographicViewSizeMM,
    xz: OrthographicViewSizeMM,
    yz: OrthographicViewSizeMM,
    maximum_disagreement_mm: float = 0.30,
) -> CuboidReconstructionMM:
    """Fuse three calibrated silhouettes into one axis-aligned cuboid.

    XY contains X/Y, XZ contains X/Z and YZ contains Y/Z.  Each dimension is
    independently observed twice.  Reconstruction is rejected when those two
    observations disagree beyond the explicit tolerance.
    """
    try:
        consistency = validate_orthographic_extents(
            xy, xz, yz, maximum_disagreement_mm
        )
    except ValueError as exc:
        raise ValueError(
            "Die drei Ansichten sind nicht konsistent genug für einen Quader: "
            + str(exc)
        ) from exc
    return CuboidReconstructionMM(
        x_mm=consistency.x_mm,
        y_mm=consistency.y_mm,
        z_mm=consistency.z_mm,
        maximum_view_disagreement_mm=max(consistency.disagreements_mm.values()),
    )
