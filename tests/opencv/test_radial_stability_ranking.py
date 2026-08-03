import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("cv2"), "OpenCV required")
class RadialStabilityRankingTests(unittest.TestCase):
    def test_stable_material_ring_survives_center_perturbations(self):
        import cv2
        import numpy as np
        from scan2sketch.core.material_edge_optimizer import (
            rank_radial_edges_by_center_stability,
        )

        mpp = 25.4 / 1200.0
        image = np.full((760, 760, 3), 40, dtype="uint8")
        center = (380, 380)
        radius = 145
        cv2.circle(image, center, radius, (240, 240, 240), -1)
        cv2.circle(image, center, radius + 16, (120, 120, 120), 4)
        candidates = rank_radial_edges_by_center_stability(
            cv2,
            np,
            image,
            center_px=center,
            radius_px=radius + 12,
            mm_per_pixel=mpp,
            is_hole=True,
            search_outside_mm=1.0,
        )
        self.assertTrue(candidates)
        self.assertLess(
            min(abs(item["radius_mm"] / mpp - radius) for item in candidates),
            2.0,
        )
        self.assertTrue(all(item["detection_count"] >= 3 for item in candidates))
