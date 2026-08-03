import unittest

from scan2sketch.core.cad_regularization import regularize_geometry_for_cad
from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry


class CadRegularizationTests(unittest.TestCase):
    def test_collapses_scan_zigzags_but_keeps_sharp_corners(self):
        loop = ContourLoop([
            PointMM(0.0, 0.0), PointMM(3.0, 0.02), PointMM(6.0, -0.01),
            PointMM(10.0, 0.0), PointMM(10.0, 5.0),
            PointMM(0.0, 5.0),
        ])
        source = ScanGeometry(0.02, outer_loops=[loop])

        result = regularize_geometry_for_cad(source, maximum_displacement_mm=0.04)

        self.assertEqual(len(result.outer_loops[0].normalized_points()), 4)
        self.assertEqual(result.outer_loops[0].normalized_points()[0], PointMM(0, 0))
        self.assertTrue(result.metadata["cad_regularization"]["applied"])
        self.assertTrue(result.metadata["cad_regularization"]["preview_is_canonical"])
        self.assertEqual(len(source.outer_loops[0].normalized_points()), 6)

    def test_zero_tolerance_returns_an_independent_unchanged_copy(self):
        source = ScanGeometry(0.02, outer_loops=[ContourLoop([
            PointMM(0, 0), PointMM(2, 0), PointMM(2, 2), PointMM(0, 2),
        ])])
        result = regularize_geometry_for_cad(source, maximum_displacement_mm=0)
        self.assertEqual(result.outer_loops, source.outer_loops)
        self.assertIsNot(result, source)


if __name__ == "__main__":
    unittest.main()
