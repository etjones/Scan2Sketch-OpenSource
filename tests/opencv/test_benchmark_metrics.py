import cv2
import numpy as np
import unittest

from scan2sketch.benchmark.metrics import compare_masks


class BenchmarkMetricTests(unittest.TestCase):
    def test_identical_masks_have_zero_physical_error(self):
        mask = np.zeros((120, 160), dtype="uint8")
        cv2.rectangle(mask, (20, 30), (130, 90), 255, -1)
        metrics = compare_masks(mask, mask, mm_per_pixel=0.1, cv2=cv2, np=np)
        self.assertEqual(metrics.intersection_over_union, 1.0)
        self.assertEqual(metrics.boundary_max_mm, 0.0)
        self.assertEqual(metrics.component_delta, 0)
        self.assertEqual(metrics.hole_delta, 0)

    def test_one_pixel_shift_is_reported_in_millimetres(self):
        reference = np.zeros((120, 160), dtype="uint8")
        prediction = np.zeros_like(reference)
        cv2.rectangle(reference, (20, 30), (130, 90), 255, -1)
        cv2.rectangle(prediction, (21, 30), (131, 90), 255, -1)
        metrics = compare_masks(reference, prediction, mm_per_pixel=0.2, cv2=cv2, np=np)
        self.assertGreater(metrics.boundary_mean_mm, 0.0)
        self.assertLessEqual(metrics.boundary_mean_mm, 0.2)
        self.assertAlmostEqual(metrics.boundary_p95_mm, 0.2)
        self.assertAlmostEqual(metrics.boundary_max_mm, 0.2)

    def test_lost_hole_is_a_topology_regression(self):
        reference = np.zeros((120, 160), dtype="uint8")
        prediction = np.zeros_like(reference)
        cv2.rectangle(reference, (20, 20), (140, 100), 255, -1)
        cv2.circle(reference, (80, 60), 15, 0, -1)
        cv2.rectangle(prediction, (20, 20), (140, 100), 255, -1)
        metrics = compare_masks(reference, prediction, mm_per_pixel=0.1, cv2=cv2, np=np)
        self.assertEqual(metrics.hole_delta, -1)
