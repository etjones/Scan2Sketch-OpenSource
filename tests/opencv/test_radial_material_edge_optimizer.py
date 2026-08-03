import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("cv2"), "OpenCV required")
class RadialMaterialEdgeOptimizerTests(unittest.TestCase):
    def test_outer_circle_ignores_soft_shadow_and_internal_ring(self):
        import cv2
        import numpy as np
        from scan2sketch.core.material_edge_optimizer import refine_radial_material_edge

        mpp = 25.4 / 1200.0
        image = np.full((900, 900, 3), 242, dtype="uint8")
        center = (450, 450)
        true_radius = 240
        shadow = np.zeros((900, 900), dtype="uint8")
        cv2.circle(shadow, center, true_radius + 30, 42, -1)
        shadow = cv2.GaussianBlur(shadow, (61, 61), 0)
        image = np.clip(image.astype("int16") - shadow[:, :, None], 0, 255).astype("uint8")
        cv2.circle(image, center, true_radius, (48, 52, 58), -1)
        cv2.circle(image, center, true_radius - 16, (105, 108, 112), 3)
        result = refine_radial_material_edge(
            cv2, np, image, center_px=center, radius_px=true_radius + 20,
            mm_per_pixel=mpp, is_hole=False,
        )
        self.assertTrue(result.accepted, result.reason)
        self.assertAlmostEqual(result.radius_px, true_radius, delta=2.0)
        self.assertGreaterEqual(result.selected.scale_support, 3)

    def test_hole_circle_uses_background_to_material_transition(self):
        import cv2
        import numpy as np
        from scan2sketch.core.material_edge_optimizer import refine_radial_material_edge

        mpp = 25.4 / 1200.0
        image = np.full((800, 800, 3), 45, dtype="uint8")
        center = (400, 400)
        true_radius = 155
        cv2.circle(image, center, true_radius, (238, 238, 238), -1)
        cv2.circle(image, center, true_radius + 13, (115, 115, 115), 5)
        result = refine_radial_material_edge(
            cv2, np, image, center_px=center, radius_px=true_radius - 12,
            mm_per_pixel=mpp, is_hole=True,
        )
        self.assertTrue(result.accepted, result.reason)
        self.assertAlmostEqual(result.radius_px, true_radius, delta=2.0)
