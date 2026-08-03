import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scan2sketch.core.image_metadata import read_image_scale


class ImageMetadataTests(unittest.TestCase):
    def test_png_1200_dpi_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scan.png"
            Image.new("RGB", (20, 30), "white").save(path, dpi=(1200, 1200))
            metadata = read_image_scale(path)
            self.assertAlmostEqual(metadata.suggested_dpi, 1200, delta=0.1)
            self.assertIsNone(metadata.warning_code)

    def test_missing_dpi_requires_manual_scale(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scan.png"
            Image.new("RGB", (20, 30), "white").save(path)
            metadata = read_image_scale(path)
            self.assertIsNone(metadata.suggested_dpi)
            self.assertEqual(metadata.warning_code, "dpi_missing")


if __name__ == "__main__":
    unittest.main()
