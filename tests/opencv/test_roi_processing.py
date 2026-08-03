import importlib.util
import unittest

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.models import (
    CircleMM,
    ContourLoop,
    PointMM,
    ScanGeometry,
)
from scan2sketch.core.roi_processing import (
    geometry_touches_roi_border,
    locate_analysis_roi,
    translate_roi_result,
)


@unittest.skipUnless(importlib.util.find_spec("cv2"), "OpenCV required")
class RoiProcessingTests(unittest.TestCase):
    def test_preview_bbox_is_restored_to_full_resolution(self):
        import cv2
        import numpy as np

        image = np.zeros((4000, 3000, 3), dtype="uint8")

        def segmenter(preview, settings, calibration, selection_point_px=None):
            self.assertLessEqual(max(preview.shape[:2]), 1000)
            selected = {
                "bbox_px": [250, 300, 100, 200],
                "centroid_px": [300.0, 400.0],
                "area_px": 20000,
            }
            return np.zeros(preview.shape[:2], dtype="uint8"), selected, [selected]

        roi, report = locate_analysis_roi(
            cv2,
            image,
            Calibration.from_dpi(1200),
            AnalysisSettings(),
            segmenter,
            maximum_preview_dimension=1000,
            margin_mm=1.0,
        )
        self.assertEqual(report["base_bbox_px"], [1000, 1200, 400, 800])
        self.assertLess(roi[0], 1000)
        self.assertGreater(roi[2], 1400)

    def test_page_high_illumination_band_loses_to_compact_part(self):
        import cv2
        import numpy as np

        image = np.zeros((2200, 1556, 3), dtype="uint8")
        giant = {
            "bbox_px": [9, 9, 847, 2182],
            "centroid_px": [377.0, 1050.0],
            "area_px": 1575749,
            "touches_border": False,
        }
        part = {
            "bbox_px": [9, 533, 229, 1123],
            "centroid_px": [112.0, 1086.0],
            "area_px": 211077,
            "touches_border": False,
        }

        def segmenter(preview, settings, calibration, selection_point_px=None):
            return np.zeros(preview.shape[:2], dtype="uint8"), giant, [giant, part]

        _roi, report = locate_analysis_roi(
            cv2, image, Calibration.from_dpi(1200), AnalysisSettings(),
            segmenter, maximum_preview_dimension=2200, margin_mm=1.0,
        )
        self.assertEqual(report["envelope_preview"], part)
        self.assertEqual(report["base_bbox_px"], part["bbox_px"])

    def test_large_selected_part_is_not_replaced_by_smaller_candidate(self):
        import cv2
        import numpy as np

        image = np.zeros((420, 600, 3), dtype="uint8")
        large = {"bbox_px": [40, 80, 260, 260], "centroid_px": [170, 210],
                 "area_px": 67596, "touches_border": False}
        small = {"bbox_px": [410, 150, 120, 120], "centroid_px": [470, 210],
                 "area_px": 14396, "touches_border": False}

        def segmenter(preview, settings, calibration, selection_point_px=None):
            return np.zeros(preview.shape[:2], dtype="uint8"), large, [large, small]

        _roi, report = locate_analysis_roi(
            cv2, image, Calibration(0.1, "test"), AnalysisSettings(), segmenter,
            maximum_preview_dimension=2200, margin_mm=1.0,
        )
        self.assertEqual(report["envelope_preview"], large)
        self.assertEqual(report["base_bbox_px"], large["bbox_px"])

    def test_local_geometry_translates_to_full_scan_coordinates(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(1, 2), PointMM(3, 2),
                PointMM(3, 4), PointMM(1, 4),
            ])],
            circles=[CircleMM(PointMM(2, 3), 0.5)],
            metadata={
                "selection_point_px": [20.0, 30.0],
                "primitive_proposals": [{
                    "circle": {
                        "center": {"x_mm": 2.0, "y_mm": 3.0},
                        "radius_mm": 0.5,
                    }
                }],
            },
        )
        translated, diagnostics = translate_roi_result(
            geometry,
            {"sam_positive_point_px": [20.0, 30.0]},
            origin_px=(100, 200),
            full_image_height_px=1000,
            roi_width_px=300,
            roi_height_px=400,
            full_image_size_px=(800, 1000),
        )
        # dx=10 mm; dy=(1000-200-400)*0.1=40 mm.
        self.assertEqual(
            translated.outer_loops[0].points[0],
            PointMM(11.0, 42.0),
        )
        self.assertEqual(
            translated.circles[0].center,
            PointMM(12.0, 43.0),
        )
        self.assertEqual(
            translated.metadata["selection_point_px"],
            [120.0, 230.0],
        )
        self.assertEqual(
            diagnostics["sam_positive_point_px"],
            [120.0, 230.0],
        )
        self.assertEqual(
            translated.metadata["analysis_roi"]["size_px"],
            [300, 400],
        )

    def test_border_guard_detects_truncated_contour(self):
        near_border = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0.2, 1.0), PointMM(5.0, 1.0),
                PointMM(5.0, 5.0), PointMM(0.2, 5.0),
            ])],
        )
        self.assertTrue(
            geometry_touches_roi_border(
                near_border, 100, 100, margin_px=3
            )
        )


if __name__ == "__main__":
    unittest.main()
