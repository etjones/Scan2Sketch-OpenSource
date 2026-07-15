import unittest

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.ui.canvas_model import build_canvas_overlays


class CanvasModelTests(unittest.TestCase):
    def test_mm_coordinates_and_correction_sections_map_to_pixels(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([PointMM(1, 2), PointMM(3, 2), PointMM(3, 4)])],
            circles=[CircleMM(PointMM(2, 3), 0.5, is_hole=True)],
        )
        diagnostics = {
            "correction_review": {
                "sections": [
                    {
                        "start_index": 4,
                        "end_index": 8,
                        "length_mm": 1.2,
                        "max_disagreement_mm": 0.4,
                        "polyline_mm": [[1.0, 2.0], [1.5, 2.5]],
                    }
                ]
            }
        }
        overlays = build_canvas_overlays(geometry, diagnostics, image_height=100)
        outer = next(item for item in overlays if item.kind == "outer")
        error = next(item for item in overlays if item.kind == "error")
        self.assertEqual(outer.points_px[0], (10.0, 79.0))
        self.assertEqual(error.section_id, "outer-0-4-8")
        self.assertEqual(error.points_px[1], (15.0, 74.0))
        self.assertEqual(len([item for item in overlays if item.kind == "hole"]), 1)

    def test_pending_outer_circle_is_a_yellow_clickable_proposal(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([PointMM(0, 0), PointMM(10, 0), PointMM(10, 10)])],
            metadata={
                "primitive_proposals": [
                    {
                        "id": "outer-circle-0",
                        "kind": "outer_circle",
                        "status": "pending",
                        "target_loop_index": 0,
                        "circle": {
                            "center": {"x_mm": 5.0, "y_mm": 5.0},
                            "radius_mm": 4.0,
                            "rms_residual_mm": 0.08,
                            "max_residual_mm": 0.20,
                        },
                    }
                ]
            },
        )
        overlays = build_canvas_overlays(geometry, {}, image_height=100)
        proposal = next(item for item in overlays if item.kind == "proposal")
        self.assertEqual(proposal.section_id, "proposal:outer-circle-0")
        self.assertIn("Ø 8.00 mm", proposal.tooltip)


if __name__ == "__main__":
    unittest.main()
