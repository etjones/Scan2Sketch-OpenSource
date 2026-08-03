import unittest

import cv2
import numpy as np

from scan2sketch.core.opencv_stability import (
    MaskCandidate,
    _boundary_disagreement,
    analyze_stability,
)


class EmptyStabilityCandidateTests(unittest.TestCase):
    def test_empty_candidate_is_ignored(self):
        empty = np.zeros((80, 80), dtype="uint8")
        first = empty.copy()
        second = empty.copy()
        cv2.rectangle(first, (10, 10), (50, 50), 255, -1)
        cv2.rectangle(second, (11, 10), (51, 50), 255, -1)
        result = _boundary_disagreement(
            cv2,
            np,
            [
                MaskCandidate("empty", "test", empty, 0),
                MaskCandidate("first", "test", first, 1600),
                MaskCandidate("second", "test", second, 1600),
            ],
        )
        self.assertEqual(len(result), 3)
        self.assertGreater(result[2], 0.0)

    def test_only_empty_candidates_report_zero_disagreement(self):
        empty = np.zeros((40, 40), dtype="uint8")
        self.assertEqual(
            _boundary_disagreement(
                cv2, np, [MaskCandidate("empty", "test", empty, 0)]
            ),
            (0.0, 0.0, 0.0),
        )

    def test_large_ruler_like_candidates_use_bounded_working_grid(self):
        first = np.zeros((5000, 900), dtype="uint8")
        second = first.copy()
        cv2.rectangle(first, (300, 100), (600, 4900), 255, -1)
        cv2.rectangle(second, (304, 100), (604, 4900), 255, -1)
        result = _boundary_disagreement(
            cv2, np, [
                MaskCandidate("first", "test", first, int(np.count_nonzero(first))),
                MaskCandidate("second", "test", second, int(np.count_nonzero(second))),
            ],
        )
        self.assertGreater(result[0], 0.0)
        self.assertLess(result[2], 10.0)

    def test_long_component_does_not_create_percentage_based_giant_roi(self):
        image = np.full((6000, 1800, 3), 245, dtype="uint8")
        cv2.rectangle(image, (700, 100), (1000, 5900), (25, 35, 45), -1)
        result = analyze_stability(
            cv2, np, image, (700, 100, 301, 5801), (850, 3000),
            301 * 5801,
        )
        self.assertLessEqual(result.roi_bgr.shape[1], 301 + 2 * 256)


if __name__ == "__main__":
    unittest.main()
