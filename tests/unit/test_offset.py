import math
import unittest

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.core.offset import offset_scan_geometry
from scan2sketch.core.validation import validate_scan_geometry


class OffsetTests(unittest.TestCase):
    def test_hexagon_grows_by_twice_allowance_across_flats(self):
        radius = 13.0 / math.sqrt(3.0)
        points = [
            PointMM(
                radius * math.cos(math.radians(30 + index * 60)),
                radius * math.sin(math.radians(30 + index * 60)),
            )
            for index in range(6)
        ]
        source = ScanGeometry(0.05, [ContourLoop(points)])
        target = offset_scan_geometry(source, 0.20)
        width = max(point.x_mm for point in target.outer_loops[0].points) - min(
            point.x_mm for point in target.outer_loops[0].points
        )
        self.assertAlmostEqual(width, 13.40, places=6)
        self.assertTrue(validate_scan_geometry(target).valid)
        self.assertEqual(source.metadata, {}, "source geometry must not be mutated")

    def test_outer_circle_grows_but_hole_is_unchanged(self):
        source = ScanGeometry(
            0.05,
            [],
            circles=[
                CircleMM(PointMM(0, 0), 6.5, is_hole=False),
                CircleMM(PointMM(0, 0), 2.0, is_hole=True),
            ],
        )
        target = offset_scan_geometry(source, 0.20)
        self.assertAlmostEqual(target.circles[0].radius_mm, 6.70)
        self.assertAlmostEqual(target.circles[1].radius_mm, 2.0)
        self.assertTrue(validate_scan_geometry(target).valid)

    def test_negative_allowance_is_rejected(self):
        source = ScanGeometry(
            0.1,
            [ContourLoop([PointMM(0, 0), PointMM(2, 0), PointMM(0, 2)])],
        )
        with self.assertRaises(ValueError):
            offset_scan_geometry(source, -0.1)

    def test_concave_scan_contour_uses_robust_offset_when_miters_cross(self):
        # Regression fixture reduced from the real wrench failure: the source
        # is valid, while independent offset-line intersections cross.
        source = ScanGeometry(
            0.05,
            [ContourLoop([
                PointMM(1.760, 10.919),
                PointMM(-9.378, 2.285),
                PointMM(-4.373, 2.888),
                PointMM(-8.845, 1.458),
                PointMM(-9.243, -4.821),
                PointMM(-5.288, -4.789),
            ])],
        )
        self.assertTrue(validate_scan_geometry(source).valid)
        target = offset_scan_geometry(source, 0.80)
        self.assertTrue(validate_scan_geometry(target).valid)
        self.assertEqual(target.metadata["xy_offset_backend"], "geos-buffer")
        self.assertGreater(
            abs(sum(
                point.x_mm * target.outer_loops[0].points[(index + 1) % len(target.outer_loops[0].points)].y_mm
                - target.outer_loops[0].points[(index + 1) % len(target.outer_loops[0].points)].x_mm * point.y_mm
                for index, point in enumerate(target.outer_loops[0].points)
            )),
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
