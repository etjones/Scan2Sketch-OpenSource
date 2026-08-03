"""Small interface shared by optional image-processing implementations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .calibration import Calibration
from .models import ScanGeometry


@dataclass(frozen=True)
class AnalysisSettings:
    simplify_tolerance_mm: float = 0.20
    # At 1200 dpi 0.03 mm is about 1.4 pixels.  The adaptive extractor uses
    # this fine value only for holes and almost-convex technical outlines;
    # long concave/organic parts retain the normal simplification tolerance.
    precision_simplify_tolerance_mm: float = 0.03
    saturation_threshold: int = 35
    minimum_component_area_mm2: float = 0.25
    border_margin_px: int = 3


@dataclass
class AnalysisResult:
    geometry: ScanGeometry
    diagnostics: dict[str, object]


class ImageBackend(Protocol):
    name: str

    def analyze(
        self,
        image_path: str | Path,
        calibration: Calibration,
        settings: AnalysisSettings,
    ) -> AnalysisResult: ...
