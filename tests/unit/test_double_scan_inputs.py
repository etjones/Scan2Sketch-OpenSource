import tempfile
import unittest
from pathlib import Path


class DoubleScanInputTests(unittest.TestCase):
    def test_different_pixel_sizes_are_rejected_before_analysis(self):
        try:
            from PIL import Image
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))
        from scan2sketch.core.double_scan import validate_double_scan_files

        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.png"
            second = Path(directory) / "second.png"
            Image.new("RGB", (100, 80)).save(first, dpi=(1200, 1200))
            Image.new("RGB", (101, 80)).save(second, dpi=(1200, 1200))
            valid, reason = validate_double_scan_files(first, second)
            self.assertFalse(valid)
            self.assertEqual(reason, "pixel-size-mismatch")


if __name__ == "__main__":
    unittest.main()
