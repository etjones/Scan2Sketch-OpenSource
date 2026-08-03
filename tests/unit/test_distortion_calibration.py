import unittest

from scan2sketch.core.distortion_calibration import (
    DistortionMap,
    build_distortion_map,
)


class DistortionCalibrationTests(unittest.TestCase):
    def test_known_grid_corrections_are_reproduced_exactly(self):
        distortion = build_distortion_map(
            [(0, 0), (1000, 0), (0, 1000), (1000, 1000)],
            [(0.0, 0.0), (100.1, 0.0), (0.0, 99.9), (100.1, 99.9)],
            mm_per_pixel=0.1,
            image_size_px=(1001, 1001),
        )
        self.assertAlmostEqual(distortion.corrected_mm(1000, 1000, 0.1)[0], 100.1)
        self.assertAlmostEqual(distortion.corrected_mm(1000, 1000, 0.1)[1], 99.9)

    def test_map_round_trips_through_serializable_dictionary(self):
        original = build_distortion_map(
            [(0, 0), (10, 0), (0, 10), (10, 10)],
            [(0, 0), (1.01, 0), (0, 0.99), (1.01, 0.99)],
            mm_per_pixel=0.1,
            image_size_px=(11, 11),
        )
        restored = DistortionMap.from_dict(original.to_dict())
        self.assertEqual(restored.to_dict(), original.to_dict())


if __name__ == "__main__":
    unittest.main()
