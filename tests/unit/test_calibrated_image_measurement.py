import unittest

from scan2sketch.core.calibration_profile import calibrated_image_point_mm


class FakeMap:
    def corrected_mm(self, x_px, y_px, scale):
        return x_px * scale * 2.0, y_px * scale * 3.0


class CalibratedImageMeasurementTests(unittest.TestCase):
    def test_nominal_top_origin_conversion(self):
        point = calibrated_image_point_mm(10, 20, 0.1, 100)
        self.assertEqual((point.x_mm, point.y_mm), (1.0, 7.9))

    def test_distortion_map_is_used_for_measurements(self):
        point = calibrated_image_point_mm(
            10, 20, 0.1, 100, profile={"map": FakeMap()}
        )
        self.assertAlmostEqual(point.x_mm, 2.0)
        self.assertAlmostEqual(point.y_mm, 3.9)


if __name__ == "__main__":
    unittest.main()
