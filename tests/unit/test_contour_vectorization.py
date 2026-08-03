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

    def test_scanner_wiggles_do_not_become_dozen_false_corners(self):
        noise = (0.00, 0.16, -0.11, 0.20, -0.18, 0.08, -0.15, 0.12, -0.05, 0.17)
        points = []
        points.extend(PointMM(index * 4.0, noise[index]) for index in range(10))
        points.extend(PointMM(40.0 + noise[index], index * 3.0) for index in range(10))
        points.extend(PointMM(40.0 - index * 4.0, 30.0 + noise[index]) for index in range(10))
        points.extend(PointMM(noise[index], 30.0 - index * 3.0) for index in range(10))

        result, details = vectorize_contour_loop(ContourLoop(points))

        self.assertEqual(details["strategy"], "millimetre-scale-line-support")
        self.assertGreaterEqual(details["line_support_runs"], 4)
        self.assertLessEqual(details["result_segments"], 10)
        self.assertGreaterEqual(
            sum(isinstance(item, LineSegmentMM) for item in result.segments), 4
        )

    def test_smooth_line_spline_junctions_receive_matching_tangents(self):
        points = [PointMM(index * 2.0, 0.0) for index in range(11)]
        points.extend(
            PointMM(
                20.0 + 5.0 * math.cos(-math.pi / 2 + index * math.pi / 10),
                5.0 + 5.0 * math.sin(-math.pi / 2 + index * math.pi / 10),
            )
            for index in range(1, 10)
        )
        points.extend(PointMM(20.0 - index * 2.0, 10.0) for index in range(11))
        points.extend(
            PointMM(
                5.0 * math.cos(math.pi / 2 + index * math.pi / 10),
                5.0 + 5.0 * math.sin(math.pi / 2 + index * math.pi / 10),
            )
            for index in range(1, 10)
        )

        result, details = vectorize_contour_loop(ContourLoop(points))
        splines = [
            segment for segment in result.segments
            if isinstance(segment, BSplineSegmentMM)
        ]

        self.assertEqual(details["expected_junction_continuity"], "C1")
        self.assertEqual(details["smooth_junctions"], 4)
        self.assertTrue(all(item.initial_tangent is not None for item in splines))
        self.assertTrue(all(item.final_tangent is not None for item in splines))


if __name__ == "__main__":
    unittest.main()
