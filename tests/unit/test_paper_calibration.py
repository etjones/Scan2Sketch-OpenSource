import unittest

from scan2sketch.ui.paper_calibration_wizard import fit_resolution_measurements


class PaperCalibrationTests(unittest.TestCase):
    def test_multi_distance_fit_recovers_effective_dpi(self):
        pixels_per_mm = 614.13 / 25.4
        result = fit_resolution_measurements(
            [(1, pixels_per_mm), (5, 5 * pixels_per_mm),
             (10, 10 * pixels_per_mm), (20, 20 * pixels_per_mm),
             (50, 50 * pixels_per_mm)],
            600,
        )
        self.assertAlmostEqual(result["effective_dpi"], 614.13, places=5)
        self.assertAlmostEqual(result["scale_factor"], 614.13 / 600, places=7)

    def test_short_only_series_is_rejected(self):
        with self.assertRaises(ValueError):
            fit_resolution_measurements([(1, 24), (5, 120), (10, 240)], 600)

    def test_inconsistent_series_is_rejected(self):
        with self.assertRaises(ValueError):
            fit_resolution_measurements([(5, 120), (20, 480), (50, 1600)], 600)


if __name__ == "__main__":
    unittest.main()
