"""Two-dimensional scanner distortion correction in physical units."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class DistortionSample:
    x_px: float
    y_px: float
    correction_x_mm: float
    correction_y_mm: float


@dataclass(frozen=True)
class DistortionMap:
    """Inverse-distance interpolation of measured scanner correction vectors."""

    samples: tuple[DistortionSample, ...]
    reference_width_px: int
    reference_height_px: int
    rms_residual_mm: float = 0.0

    def __post_init__(self):
        if self.reference_width_px <= 0 or self.reference_height_px <= 0:
            raise ValueError("Die Referenzbildgröße muss positiv sein.")
        if len(self.samples) < 4:
            raise ValueError("Mindestens vier Kalibrierpunkte sind erforderlich.")

    def correction_at(self, x_px, y_px):
        distances = []
        for sample in self.samples:
            distance = math.hypot(float(x_px) - sample.x_px, float(y_px) - sample.y_px)
            if distance <= 1e-9:
                return sample.correction_x_mm, sample.correction_y_mm
            distances.append((distance, sample))
        nearest = sorted(distances, key=lambda item: item[0])[: min(8, len(distances))]
        weights = [1.0 / (distance * distance) for distance, _sample in nearest]
        total = sum(weights)
        return (
            sum(
                weight * sample.correction_x_mm
                for weight, (_distance, sample) in zip(weights, nearest)
            )
            / total,
            sum(
                weight * sample.correction_y_mm
                for weight, (_distance, sample) in zip(weights, nearest)
            )
            / total,
        )

    def corrected_mm(self, x_px, y_px, mm_per_pixel):
        correction_x, correction_y = self.correction_at(x_px, y_px)
        return (
            float(x_px) * float(mm_per_pixel) + correction_x,
            float(y_px) * float(mm_per_pixel) + correction_y,
        )

    def to_dict(self):
        return {
            "reference_width_px": self.reference_width_px,
            "reference_height_px": self.reference_height_px,
            "rms_residual_mm": self.rms_residual_mm,
            "samples": [
                {
                    "x_px": item.x_px,
                    "y_px": item.y_px,
                    "correction_x_mm": item.correction_x_mm,
                    "correction_y_mm": item.correction_y_mm,
                }
                for item in self.samples
            ],
        }

    @classmethod
    def from_dict(cls, value):
        return cls(
            tuple(DistortionSample(**item) for item in value["samples"]),
            int(value["reference_width_px"]),
            int(value["reference_height_px"]),
            float(value.get("rms_residual_mm", 0.0)),
        )


def build_distortion_map(
    measured_points_px,
    reference_points_mm,
    *,
    mm_per_pixel,
    image_size_px,
):
    if len(measured_points_px) != len(reference_points_mm):
        raise ValueError("Mess- und Referenzpunkte müssen gleich lang sein.")
    samples = []
    residuals = []
    for measured, reference in zip(measured_points_px, reference_points_mm):
        nominal_x = float(measured[0]) * mm_per_pixel
        nominal_y = float(measured[1]) * mm_per_pixel
        correction_x = float(reference[0]) - nominal_x
        correction_y = float(reference[1]) - nominal_y
        samples.append(
            DistortionSample(
                float(measured[0]),
                float(measured[1]),
                correction_x,
                correction_y,
            )
        )
        residuals.append(math.hypot(correction_x, correction_y))
    rms = math.sqrt(sum(value * value for value in residuals) / len(residuals))
    return DistortionMap(
        tuple(samples), int(image_size_px[0]), int(image_size_px[1]), rms
    )
