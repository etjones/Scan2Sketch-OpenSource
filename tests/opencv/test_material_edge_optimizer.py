import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("cv2"), "OpenCV required")
class MaterialEdgeOptimizerTests(unittest.TestCase):
    def _case(self, mm_per_pixel):
        import cv2
        import numpy as np
        from scan2sketch.core.material_edge_optimizer import refine_rectangular_material_edge

        width_mm, height_mm = 25.7, 25.85
        scale = 1.0 / mm_per_pixel
        canvas = int(round(45 * scale))
        image = np.full((canvas, canvas, 3), 242, dtype="uint8")
        center = np.array([canvas / 2, canvas / 2])
        half = np.array([width_mm, height_mm]) * scale / 2
        lo, hi = np.rint(center - half).astype(int), np.rint(center + half).astype(int)
        # A broad asymmetric scanner halo surrounds the true material edge.
        shadow = np.zeros((canvas, canvas), dtype="uint8")
        halo = int(round(0.75 * scale))
        cv2.rectangle(shadow, tuple(lo - halo), tuple(hi + halo), 45, -1)
        blur = max(3, int(round(0.45 * scale)) | 1)
        shadow = cv2.GaussianBlur(shadow, (blur, blur), 0)
        image = np.clip(image.astype("int16") - shadow[:, :, None], 0, 255).astype("uint8")
        cv2.rectangle(image, tuple(lo), tuple(hi), (45, 50, 55), -1)
        cv2.line(image, tuple(lo + [4, int(half[1])]), tuple(hi - [4, int(half[1])]), (180, 180, 180), max(1, int(scale * 0.08)))
        coarse = np.zeros((canvas, canvas), dtype="uint8")
        coarse_lo, coarse_hi = lo - int(round(0.45 * scale)), hi + int(round(0.45 * scale))
        cv2.rectangle(coarse, tuple(coarse_lo), tuple(coarse_hi), 255, -1)
        result = refine_rectangular_material_edge(cv2, np, image, coarse, mm_per_pixel=mm_per_pixel)
        self.assertTrue(result.accepted, result.reason)
        contour = max(cv2.findContours(result.mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea)
        (_center, dimensions, _angle) = cv2.minAreaRect(contour)
        measured = sorted(value * mm_per_pixel for value in dimensions)
        expected = sorted((width_mm, height_mm))
        # The preview mask is integer-rasterized. At 300 dpi two pixels are
        # already 0.169 mm; continuous corners retain the subpixel result.
        tolerance = max(0.09, mm_per_pixel * 2.0)
        self.assertAlmostEqual(measured[0], expected[0], delta=tolerance)
        self.assertAlmostEqual(measured[1], expected[1], delta=tolerance)
        self.assertEqual(len(result.selected), 4)

    def test_shadowed_rectangle_at_300_dpi(self):
        self._case(25.4 / 300.0)

    def test_shadowed_rectangle_at_1200_dpi(self):
        self._case(25.4 / 1200.0)

    def test_non_rectangular_mask_is_not_silently_changed(self):
        import cv2
        import numpy as np
        from scan2sketch.core.material_edge_optimizer import refine_rectangular_material_edge
        image = np.full((300, 300, 3), 240, dtype="uint8")
        mask = np.zeros((300, 300), dtype="uint8")
        cv2.circle(mask, (150, 150), 80, 255, -1)
        result = refine_rectangular_material_edge(cv2, np, image, mask, mm_per_pixel=0.05)
        self.assertFalse(result.accepted)
        self.assertEqual(result.reason, "not-rectangle-like")
