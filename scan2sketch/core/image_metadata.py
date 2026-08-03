"""Read physical image metadata without importing FreeCAD or OpenCV."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import warnings


@dataclass(frozen=True)
class ImageScaleMetadata:
    dpi_x: float | None
    dpi_y: float | None
    suggested_dpi: float | None
    source: str
    warning_code: str | None = None


def read_image_size(path: str | Path):
    try:
        from PIL import Image
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                return int(image.width), int(image.height)
    except Exception:
        return None


def read_image_scale(path: str | Path) -> ImageScaleMetadata:
    """Return a conservative DPI suggestion from PNG/JPEG/TIFF metadata."""
    try:
        from PIL import Image
    except ImportError:
        return ImageScaleMetadata(None, None, None, "unavailable", "metadata_unavailable")
    try:
        # Only the file header is opened here; pixel data is not decoded. A
        # legitimate 1200 dpi A4 scan exceeds Pillow's generic web-image bomb
        # threshold, so suppress that warning for this metadata-only read.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                value = image.info.get("dpi") or image.info.get("resolution")
            if not value:
                return ImageScaleMetadata(None, None, None, "missing", "dpi_missing")
            if isinstance(value, (int, float)):
                x = y = float(value)
            else:
                x, y = float(value[0]), float(value[1])
    except Exception:
        return ImageScaleMetadata(None, None, None, "invalid", "dpi_invalid")
    if not (30.0 <= x <= 9600.0 and 30.0 <= y <= 9600.0):
        return ImageScaleMetadata(x, y, None, "image-metadata", "dpi_implausible")
    if abs(x - y) / max(x, y) > 0.005:
        return ImageScaleMetadata(x, y, None, "image-metadata", "dpi_anisotropic")
    return ImageScaleMetadata(x, y, (x + y) * 0.5, "image-metadata")
