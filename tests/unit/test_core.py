from pathlib import Path
import tempfile
import unittest

from scan2sketch.core.calibration import Calibration, fit_axis_marks
from scripts.run_spike import make_hexagon
from scan2sketch.core.spike_backend import extract_largest_convex_outer_contour
from scan2sketch.core.models import (
    CircleMM,
    ContourLoop,
    PointMM,
    ScanGeometry,
    scan_geometry_from_dict,
)
from scan2sketch.core.primitive_fitting import (
    fit_circle_candidate,
    fit_line_segment,
    fit_regular_polygon,
    refine_circle,
)


class CoreSpikeTests(unittest.TestCase):
    def test_partial_circle_is_fitted_as_arc(self):
        import math
        from scan2sketch.core.primitive_fitting import fit_arc_segment

        points = [
            PointMM(3.0 * math.cos(angle), 3.0 * math.sin(angle))
            for angle in [index * math.pi / 20 for index in range(11)]
        ]
        fit = fit_arc_segment(points)
        self.assertAlmostEqual(fit.radius_mm, 3.0, places=5)
        self.assertAlmostEqual(fit.angular_coverage_deg, 90.0, places=4)
    def test_two_point_calibration(self):
        calibration = Calibration.from_two_points((0, 0), (500, 0), 50.0)
        self.assertAlmostEqual(calibration.mm_per_pixel, 0.1)

    def test_multi_point_ruler_fit(self):
        rows_px = [119, 236, 353, 471, 589, 707, 827, 943, 1063, 1182,
                   1298, 1416, 1537, 1652, 1771, 1891, 2007, 2127, 2246,
                   2361, 2479]
        marks_mm = list(range(10, 211, 10))
        fit = fit_axis_marks(rows_px, marks_mm)
        self.assertEqual(fit.point_count, 21)
        self.assertAlmostEqual(25.4 / fit.calibration.mm_per_pixel, 300.0961, places=3)
        self.assertLess(fit.max_residual_mm, 0.18)

    def test_synthetic_hexagon_is_simplified_and_scaled(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "hex.png"
            make_hexagon(image)
            result = extract_largest_convex_outer_contour(image, Calibration(0.02, "test"))
            points = result.outer_loops[0].points
            width = max(p.x_mm for p in points) - min(p.x_mm for p in points)
            self.assertLessEqual(abs(width - 13.0), 0.08)
            self.assertGreaterEqual(len(points), 6)
            self.assertLessEqual(len(points), 12)

    def test_regular_hexagon_fit_reports_small_error(self):
        points = []
        radius = 6.0
        for edge in range(6):
            first_angle = edge * 3.141592653589793 / 3
            second_angle = (edge + 1) * 3.141592653589793 / 3
            start = PointMM(radius * __import__("math").cos(first_angle), radius * __import__("math").sin(first_angle))
            end = PointMM(radius * __import__("math").cos(second_angle), radius * __import__("math").sin(second_angle))
            for step in range(8):
                fraction = step / 8
                points.append(PointMM(start.x_mm + fraction * (end.x_mm - start.x_mm), start.y_mm + fraction * (end.y_mm - start.y_mm)))
        fit = fit_regular_polygon(points, 6)
        self.assertEqual(len(fit.vertices), 6)
        self.assertAlmostEqual(fit.circumradius_mm, 6.0, places=5)
        self.assertLess(fit.max_residual_mm, 1e-4)

    def test_circle_refinement(self):
        import math

        expected = CircleMM(PointMM(2.0, -1.0), 4.0)
        points = [
            PointMM(2.0 + 4.0 * math.cos(index * math.pi / 18), -1.0 + 4.0 * math.sin(index * math.pi / 18))
            for index in range(36)
        ]
        fitted = refine_circle(points, CircleMM(PointMM(1.8, -0.8), 3.8))
        self.assertAlmostEqual(fitted.center.x_mm, expected.center.x_mm, places=5)
        self.assertAlmostEqual(fitted.center.y_mm, expected.center.y_mm, places=5)
        self.assertAlmostEqual(fitted.radius_mm, expected.radius_mm, places=5)

    def test_full_hexagon_boundary_is_not_accepted_as_circle(self):
        import math

        vertices = [
            PointMM(3.0 * math.cos(index * math.pi / 3), 3.0 * math.sin(index * math.pi / 3))
            for index in range(6)
        ]
        points = []
        for index, start in enumerate(vertices):
            end = vertices[(index + 1) % len(vertices)]
            for step in range(10):
                fraction = step / 10
                points.append(
                    PointMM(
                        start.x_mm + fraction * (end.x_mm - start.x_mm),
                        start.y_mm + fraction * (end.y_mm - start.y_mm),
                    )
                )
        fitted = fit_circle_candidate(points, is_hole=False)
        self.assertGreater(fitted.rms_residual_mm, 0.12)

    def test_noisy_straight_run_fits_a_measured_line(self):
        points = [
            PointMM(10.00, 0.0),
            PointMM(10.05, 2.0),
            PointMM(9.96, 4.0),
            PointMM(10.04, 6.0),
            PointMM(9.98, 8.0),
            PointMM(10.00, 10.0),
        ]
        fitted = fit_line_segment(points)
        self.assertLess(fitted.rms_residual_mm, 0.05)
        self.assertLess(fitted.max_residual_mm, 0.07)
        self.assertAlmostEqual(fitted.start.x_mm, 10.0, delta=0.03)
        self.assertAlmostEqual(fitted.end.x_mm, 10.0, delta=0.03)

    def test_neutral_geometry_survives_external_json_boundary(self):
        import json

        original = ScanGeometry(
            0.1,
            [ContourLoop([PointMM(0, 0), PointMM(10, 0), PointMM(0, 10)])],
            circles=[CircleMM(PointMM(3, 3), 1, is_hole=True)],
            metadata={"source": "external-test"},
        )
        restored = scan_geometry_from_dict(json.loads(original.to_json()))
        self.assertEqual(json.loads(restored.to_json()), json.loads(original.to_json()))


if __name__ == "__main__":
    unittest.main()
