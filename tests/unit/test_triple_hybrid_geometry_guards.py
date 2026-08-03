import unittest

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM
from scan2sketch.core.triple_hybrid_backend import TripleHybridBackend


class TripleHybridGeometryGuardTests(unittest.TestCase):
    def test_circle_must_fit_completely_inside_outer_loop(self):
        loop = ContourLoop([
            PointMM(0, 0), PointMM(10, 0),
            PointMM(10, 10), PointMM(0, 10),
        ])
        self.assertTrue(
            TripleHybridBackend._circle_fully_inside_loop(
                CircleMM(PointMM(5, 5), 2, is_hole=True), loop
            )
        )
        self.assertFalse(
            TripleHybridBackend._circle_fully_inside_loop(
                CircleMM(PointMM(9, 5), 2, is_hole=True), loop
            )
        )
        self.assertFalse(
            TripleHybridBackend._circle_fully_inside_loop(
                CircleMM(PointMM(12, 5), 1, is_hole=True), loop
            )
        )

    def test_stable_radial_circle_can_rescue_shadow_distorted_bore_mask(self):
        distorted = ContourLoop([
            PointMM(-3.4, 0.0), PointMM(-2.0, -1.5),
            PointMM(0.0, -2.0), PointMM(2.0, -1.5),
            PointMM(3.4, 0.0), PointMM(2.0, 1.5),
            PointMM(0.0, 2.0), PointMM(-2.0, 1.5),
        ], is_hole=True)
        measured = CircleMM(
            PointMM(0, 0), 3.2, is_hole=True,
            rms_residual_mm=0.047, max_residual_mm=0.106,
        )
        self.assertTrue(
            TripleHybridBackend._circle_can_replace_inner_loop(
                measured, distorted
            )
        )

    def test_elongated_opening_is_never_replaced_by_circle(self):
        elongated = ContourLoop([
            PointMM(-5, 0), PointMM(-4, -1.5), PointMM(0, -2),
            PointMM(4, -1.5), PointMM(5, 0), PointMM(4, 1.5),
            PointMM(0, 2), PointMM(-4, 1.5),
        ], is_hole=True)
        coincidental = CircleMM(
            PointMM(0, 0), 2, is_hole=True,
            rms_residual_mm=0.01, max_residual_mm=0.02,
        )
        self.assertFalse(
            TripleHybridBackend._circle_can_replace_inner_loop(
                coincidental, elongated
            )
        )

    def test_rounded_polygon_with_poor_circle_fit_stays_polygonal(self):
        rounded_triangle = ContourLoop([
            PointMM(0, 4), PointMM(-3.5, -2), PointMM(-2.5, -3),
            PointMM(2.5, -3), PointMM(3.5, -2),
        ], is_hole=True)
        poor_fit = CircleMM(
            PointMM(0, 0), 3, is_hole=True,
            rms_residual_mm=0.45, max_residual_mm=0.9,
        )
        self.assertFalse(
            TripleHybridBackend._circle_can_replace_inner_loop(
                poor_fit, rounded_triangle
            )
        )
