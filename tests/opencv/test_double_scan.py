import unittest


class DoubleScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import cv2
            import numpy as np
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))
        cls.cv2, cls.np = cv2, np

    def test_rotated_translated_part_is_registered(self):
        from scan2sketch.core.double_scan import compare_rotated_scans

        mask = self.np.zeros((240, 300), dtype="uint8")
        self.cv2.rectangle(mask, (70, 60), (230, 180), 255, -1)
        secondary = self.cv2.rotate(mask, self.cv2.ROTATE_180)
        secondary = self.cv2.warpAffine(
            secondary,
            self.np.asarray([[1, 0, 3], [0, 1, -2]], dtype="float32"),
            (300, 240),
        )
        result = compare_rotated_scans(
            self.cv2, self.np, mask, secondary, mm_per_pixel=0.02
        )
        self.assertTrue(result.accepted)
        self.assertLess(result.disagreement_fraction, 0.02)
        self.assertLess(result.boundary_p95_disagreement_mm, 0.05)


if __name__ == "__main__":
    unittest.main()
