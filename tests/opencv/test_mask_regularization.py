import unittest

import cv2
import numpy as np

from scan2sketch.core.mask_regularization import regularize_mask_boundary


class MaskRegularizationTests(unittest.TestCase):
    def test_small_sawteeth_are_simplified_with_bounded_movement(self):
        mask = np.zeros((220, 320), dtype="uint8")
        points = [[40, 40], [280, 40], [280, 180], [40, 180]]
        for x in range(260, 60, -8):
            points.extend(([x, 180], [x - 4, 184], [x - 8, 180]))
        cv2.fillPoly(mask, [np.asarray(points, dtype="int32")], 255)

        result, diagnostics = regularize_mask_boundary(
            cv2, np, mask, mm_per_pixel=0.1, maximum_movement_mm=0.5
        )

        raw = next(item for item in diagnostics["candidates"] if item["name"] == "raw")
        selected = diagnostics["selected"]
        self.assertLess(selected["complexity"], raw["complexity"])
        self.assertLessEqual(selected["p95_movement_mm"], 0.5)
        self.assertLessEqual(selected["maximum_movement_mm"], 0.875)
        count, _labels = cv2.connectedComponents((result > 0).astype("uint8"))
        self.assertEqual(count, 2)

    def test_regularization_never_splits_a_thin_connection(self):
        mask = np.zeros((160, 240), dtype="uint8")
        cv2.rectangle(mask, (20, 20), (100, 140), 255, -1)
        cv2.rectangle(mask, (140, 20), (220, 140), 255, -1)
        cv2.rectangle(mask, (100, 78), (140, 82), 255, -1)

        result, diagnostics = regularize_mask_boundary(
            cv2, np, mask, mm_per_pixel=0.1, maximum_movement_mm=0.5
        )

        count, _labels = cv2.connectedComponents((result > 0).astype("uint8"))
        self.assertEqual(count, 2)
        self.assertEqual(diagnostics["selected"]["component_count"], 1)

    def test_clean_rectangle_is_not_materially_changed(self):
        mask = np.zeros((120, 160), dtype="uint8")
        cv2.rectangle(mask, (20, 20), (140, 100), 255, -1)
        _result, diagnostics = regularize_mask_boundary(
            cv2, np, mask, mm_per_pixel=0.1, maximum_movement_mm=0.35
        )
        self.assertLessEqual(diagnostics["selected"]["p95_movement_mm"], 0.1)
        self.assertLessEqual(diagnostics["selected"]["area_change_fraction"], 0.015)


if __name__ == "__main__":
    unittest.main()
