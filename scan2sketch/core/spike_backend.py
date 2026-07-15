"""Dependency-light outer-contour spike; intentionally limited to convex silhouettes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage
from scipy.spatial import ConvexHull

from .calibration import Calibration
from .models import ContourLoop, PointMM, ScanGeometry
from .simplify import simplify_closed


def extract_largest_convex_outer_contour(
    image_path: str | Path,
    calibration: Calibration,
    threshold: int = 128,
    simplify_tolerance_mm: float = 0.12,
) -> ScanGeometry:
    """Prove pixel→mm→polygon flow; not the production contour backend."""
    image = ImageOps.exif_transpose(Image.open(image_path)).convert("L")
    pixels = np.asarray(image)
    foreground = pixels < threshold
    labels, count = ndimage.label(foreground)
    if count == 0:
        raise ValueError("Kein dunkler zusammenhängender Bereich erkannt.")
    sizes = ndimage.sum(foreground, labels, range(1, count + 1))
    component = labels == (int(np.argmax(sizes)) + 1)
    boundary = component & ~ndimage.binary_erosion(component)
    rows, cols = np.nonzero(boundary)
    if len(cols) < 3:
        raise ValueError("Die erkannte Region hat keine brauchbare Außenkontur.")
    hull = ConvexHull(np.column_stack((cols, rows)))
    vertices_px = np.column_stack((cols, rows))[hull.vertices]
    height = pixels.shape[0]
    points_mm = [
        PointMM(float(x) * calibration.mm_per_pixel, float(height - 1 - y) * calibration.mm_per_pixel)
        for x, y in vertices_px
    ]
    simplified = simplify_closed(points_mm, simplify_tolerance_mm)
    return ScanGeometry(
        mm_per_pixel=calibration.mm_per_pixel,
        outer_loops=[ContourLoop(simplified)],
        metadata={
            "backend": "pillow-numpy-scipy-convex-spike",
            "source_pixels": [int(pixels.shape[1]), int(pixels.shape[0])],
            "boundary_points": int(len(cols)),
            "hull_points": int(len(points_mm)),
            "simplify_tolerance_mm": simplify_tolerance_mm,
        },
    )
