import unittest

import cv2
import numpy as np

from scan2sketch.core.mask_fusion import (
    fill_spurious_holes,
    fuse_masks,
    restore_background_matched_holes,
    restore_enclosed_holes,
)


class MaskFusionTests(unittest.TestCase):
    def test_hard_edge_candidate_beats_shadow_halo(self):
        image = np.full((240, 280, 3), 235, dtype="uint8")
        cv2.rectangle(image, (70, 60), (210, 180), (45, 45, 45), -1)
        exact = np.zeros(image.shape[:2], dtype="uint8")
        halo = np.zeros_like(exact)
        cv2.rectangle(exact, (70, 60), (210, 180), 255, -1)
        cv2.rectangle(halo, (62, 52), (218, 188), 255, -1)
        winner, report = fuse_masks(
            cv2, np, image, {"exact": exact, "halo": halo},
            seed_px=(140, 120), expected_area_px=np.count_nonzero(exact),
        )
        self.assertEqual(report["winner"], "exact")
        self.assertTrue(np.array_equal(winner, exact))

    def test_seed_discards_unrelated_component(self):
        image = np.full((200, 240, 3), 240, dtype="uint8")
        first = np.zeros(image.shape[:2], dtype="uint8")
        second = np.zeros_like(first)
        cv2.rectangle(image, (40, 40), (140, 150), (30, 30, 30), -1)
        cv2.rectangle(first, (40, 40), (140, 150), 255, -1)
        cv2.rectangle(first, (180, 10), (220, 50), 255, -1)
        cv2.rectangle(second, (40, 40), (140, 150), 255, -1)
        winner, _ = fuse_masks(cv2, np, image, {"first": first, "second": second}, seed_px=(80, 80))
        self.assertEqual(cv2.connectedComponents((winner > 0).astype("uint8"))[0] - 1, 1)

    def test_restores_hole_without_moving_outer_boundary(self):
        target = np.zeros((180, 220), dtype="uint8")
        source = np.zeros_like(target)
        cv2.rectangle(target, (40, 30), (180, 150), 255, -1)
        cv2.rectangle(source, (35, 25), (185, 155), 255, -1)
        cv2.circle(source, (110, 90), 22, 0, -1)
        restored, report = restore_enclosed_holes(
            cv2, np, target, source, min_area_px=20,
        )
        self.assertEqual(restored[90, 110], 0)
        self.assertEqual(restored[30, 40], 255)
        self.assertEqual(len(report), 1)

    def test_fills_thin_engraving_but_keeps_real_hole(self):
        mask = np.zeros((240, 280), dtype="uint8")
        cv2.rectangle(mask, (30, 30), (250, 210), 255, -1)
        cv2.circle(mask, (90, 120), 24, 0, -1)
        cv2.rectangle(mask, (150, 116), (220, 120), 0, -1)
        cleaned, report = fill_spurious_holes(
            cv2, np, mask, min_area_px=80, min_core_radius_px=5,
        )
        self.assertEqual(cleaned[120, 90], 0)
        self.assertEqual(cleaned[118, 180], 255)
        self.assertEqual(len(report), 1)

    def test_restores_scanner_background_visible_through_hole(self):
        image = np.full((220, 240, 3), 238, dtype="uint8")
        cv2.circle(image, (120, 110), 75, (35, 40, 45), -1)
        cv2.circle(image, (120, 110), 28, (238, 238, 238), -1)
        mask = np.zeros(image.shape[:2], dtype="uint8")
        cv2.circle(mask, (120, 110), 75, 255, -1)
        restored, report = restore_background_matched_holes(
            cv2, np, image, mask, min_area_px=20, ring_radius_px=8,
        )
        self.assertEqual(restored[110, 120], 0)
        self.assertEqual(restored[110, 170], 255)
        self.assertEqual(len(report), 1)


if __name__ == "__main__":
    unittest.main()
