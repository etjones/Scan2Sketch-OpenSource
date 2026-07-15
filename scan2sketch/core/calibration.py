"""Physical scale calculations. Public values use millimetres."""

from __future__ import annotations

from dataclasses import dataclass
import math
from collections.abc import Sequence


@dataclass(frozen=True)
class Calibration:
    mm_per_pixel: float
    source: str

    @classmethod
    def from_two_points(
        cls,
        first_px: tuple[float, float],
        second_px: tuple[float, float],
        distance_mm: float,
    ) -> "Calibration":
        pixel_distance = math.dist(first_px, second_px)
        if pixel_distance <= 0:
            raise ValueError("Die Kalibrierpunkte müssen verschieden sein.")
        if distance_mm <= 0:
            raise ValueError("Die reale Distanz muss größer als 0 mm sein.")
        return cls(distance_mm / pixel_distance, "two-point")

    @classmethod
    def from_dpi(cls, dpi: float) -> "Calibration":
        if not 30 <= dpi <= 9600:
            raise ValueError("Die DPI-Angabe ist unplausibel.")
        return cls(25.4 / dpi, "dpi-metadata")

    def pixels_to_mm(self, value_px: float) -> float:
        return value_px * self.mm_per_pixel


@dataclass(frozen=True)
class CalibrationFit:
    """Least-squares scale fit from several marks along one image axis."""

    calibration: Calibration
    intercept_px: float
    rms_residual_mm: float
    max_residual_mm: float
    point_count: int


def fit_axis_marks(
    pixel_positions: Sequence[float],
    real_positions_mm: Sequence[float],
) -> CalibrationFit:
    """Fit ``pixel = slope * millimetres + intercept`` to known marks."""
    if len(pixel_positions) != len(real_positions_mm):
        raise ValueError("Pixel- und Millimeterpositionen müssen gleich viele Werte enthalten.")
    if len(pixel_positions) < 2:
        raise ValueError("Mindestens zwei Kalibriermarken sind erforderlich.")
    pixels = [float(value) for value in pixel_positions]
    millimetres = [float(value) for value in real_positions_mm]
    mean_px = sum(pixels) / len(pixels)
    mean_mm = sum(millimetres) / len(millimetres)
    denominator = sum((value - mean_mm) ** 2 for value in millimetres)
    if denominator == 0:
        raise ValueError("Die realen Kalibriermarken müssen verschiedene Positionen haben.")
    pixels_per_mm = sum(
        (mm - mean_mm) * (px - mean_px)
        for px, mm in zip(pixels, millimetres)
    ) / denominator
    if pixels_per_mm <= 0:
        raise ValueError("Die Reihenfolge der Kalibriermarken ist inkonsistent.")
    intercept_px = mean_px - pixels_per_mm * mean_mm
    mm_per_pixel = 1.0 / pixels_per_mm
    residuals_mm = [
        (px - (pixels_per_mm * mm + intercept_px)) * mm_per_pixel
        for px, mm in zip(pixels, millimetres)
    ]
    return CalibrationFit(
        calibration=Calibration(mm_per_pixel, "multi-point-axis-fit"),
        intercept_px=intercept_px,
        rms_residual_mm=math.sqrt(sum(value * value for value in residuals_mm) / len(residuals_mm)),
        max_residual_mm=max(abs(value) for value in residuals_mm),
        point_count=len(pixels),
    )
