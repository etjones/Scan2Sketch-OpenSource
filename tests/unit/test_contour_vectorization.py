import unittest
import math

from scan2sketch.core.contour_vectorization import vectorize_contour_loop
from scan2sketch.core.models import (
    BSplineSegmentMM,
    ContourLoop,
    LineSegmentMM,
    PointMM,
)


class ContourVectorizationTests(unittest.TestCase):
    def test_rectangle_becomes_four_lines(self):
        loop = ContourLoop(
            [PointMM(0, 0), PointMM(20, 0), PointMM(20, 10), PointMM(0, 10)]
        )
        result, details = vectorize_contour_loop(loop)
        self.assertEqual(details["line_segments"], 4)
        self.assertEqual(details["bspline_segments"], 0)
        self.assertTrue(all(isinstance(item, LineSegmentMM) for item in result.segments))

    def test_smooth_organic_loop_becomes_periodic_bspline(self):
        loop = ContourLoop(
            [
                PointMM(10 * math.cos(index * math.pi / 8), 7 * math.sin(index * math.pi / 8))
                for index in range(16)
            ]
        )
        result, details = vectorize_contour_loop(loop)
        self.assertEqual(details["bspline_segments"], 1)
        self.assertEqual(len(result.segments), 1)
        self.assertIsInstance(result.segments[0], BSplineSegmentMM)
        self.assertTrue(result.segments[0].periodic)

    def test_mixed_shape_uses_lines_and_bspline(self):
        loop = ContourLoop(
            [
                PointMM(0, 0),
                PointMM(20, 0),
                PointMM(20, 8),
                PointMM(19, 12),
                PointMM(16, 15),
                PointMM(12, 16),
                PointMM(8, 15),
                PointMM(5, 12),
                PointMM(4, 8),
                PointMM(4, 0),
            ]
        )
        result, details = vectorize_contour_loop(loop)
        self.assertGreater(details["line_segments"], 0)
        self.assertGreater(details["bspline_segments"], 0)
        self.assertTrue(any(isinstance(item, LineSegmentMM) for item in result.segments))
        self.assertTrue(any(isinstance(item, BSplineSegmentMM) for item in result.segments))


if __name__ == "__main__":
    unittest.main()
