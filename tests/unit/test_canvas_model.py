import unittest

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.ui.canvas_model import (
    build_canvas_overlays,
    candidate_display_state,
)
from scan2sketch.ui.canvas import preview_dimensions


class CanvasModelTests(unittest.TestCase):
    def test_circle_overlay_preserves_physical_diameter_at_1200_dpi(self):
        """A typed CAD diameter must not depend on the preview resolution.

        13 mm at 1200 dpi is about 614.17 source-image pixels.  The canvas
        deliberately uses source-image coordinates even when Qt displays a
        downsampled preview, so this is a regression guard for accidental
        double scaling in the correction window.
        """
        geometry = ScanGeometry(outer_loops=[], mm_per_pixel=25.4 / 1200.0)
        geometry.metadata["primitive_proposals"] = [{
            "id": "hole-13mm",
            "kind": "hole_circle",
            "status": "pending",
            "target_circle_index": 0,
            "circle": {
                "center": {"x_mm": 30.0, "y_mm": 30.0},
                "radius_mm": 6.5,
                "rms_residual_mm": 0.0,
                "max_residual_mm": 0.0,
            },
        }]

        overlays = build_canvas_overlays(geometry, {}, 14030)
        proposal = next(
            item for item in overlays
            if item.section_id == "proposal:hole-13mm"
        )
        xs = [point[0] for point in proposal.points_px]
        diameter_px = max(xs) - min(xs)

        self.assertAlmostEqual(diameter_px, 13.0 / geometry.mm_per_pixel, places=6)
        self.assertAlmostEqual(diameter_px, 614.1732283464567, places=6)

    def test_large_scanner_image_gets_memory_safe_preview(self):
        self.assertEqual(
            preview_dimensions(9920, 14030),
            (2896, 4096),
        )
        self.assertEqual(
            preview_dimensions(2550, 3508),
            (2550, 3508),
        )

    def test_candidate_review_defaults_to_selected_only(self):
        selected = candidate_display_state(
            "proposal:circle-1", "proposal:circle-1", False
        )
        sibling = candidate_display_state(
            "proposal:circle-2", "proposal:circle-1", False
        )
        self.assertTrue(selected["visible"])
        self.assertTrue(selected["selected"])
        self.assertFalse(sibling["visible"])

    def test_show_all_keeps_selected_strong_and_siblings_dimmed(self):
        selected = candidate_display_state(
            "proposal:circle-1", "proposal:circle-1", True
        )
        sibling = candidate_display_state(
            "proposal:circle-2", "proposal:circle-1", True
        )
        self.assertEqual(selected["opacity"], 1.0)
        self.assertFalse(selected["dashed"])
        self.assertTrue(sibling["visible"])
        self.assertLess(sibling["opacity"], selected["opacity"])
        self.assertTrue(sibling["dashed"])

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


    def test_pending_hole_edge_is_a_clickable_circle_proposal(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([PointMM(0, 0), PointMM(10, 0), PointMM(10, 10), PointMM(0, 10)])],
            circles=[CircleMM(PointMM(5, 5), 2.0, is_hole=True)],
            metadata={"primitive_proposals": [{
                "id": "hole-circle-0-0", "kind": "hole_circle", "status": "pending",
                "target_circle_index": 0, "ambiguity_group": "hole-circle-0",
                "circle": {"center": {"x_mm": 5.0, "y_mm": 5.0}, "radius_mm": 1.8,
                           "rms_residual_mm": 0.02, "max_residual_mm": 0.06},
            }]},
        )
        overlays = build_canvas_overlays(geometry, {}, image_height=100)
        proposal = next(item for item in overlays if item.kind == "proposal")
        self.assertEqual(proposal.section_id, "proposal:hole-circle-0-0")
        visible_hole = next(item for item in overlays if item.kind == "hole")
        self.assertEqual(visible_hole.section_id, "proposal:hole-circle-0-0")

    def test_detected_inner_contour_itself_is_clickable(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(12, 0),
                PointMM(12, 12), PointMM(0, 12),
            ])],
            inner_loops=[ContourLoop([
                PointMM(3, 4), PointMM(8, 3),
                PointMM(9, 6), PointMM(4, 7),
            ], is_hole=True)],
            metadata={"primitive_proposals": [{
                "id": "inner-contour-0", "kind": "inner_contour",
                "status": "pending", "target_inner_loop_index": 0,
                "circle": None,
                "contour_points_mm": [[3, 4], [8, 3], [9, 6], [4, 7]],
            }]},
        )
        overlays = build_canvas_overlays(geometry, {}, image_height=200)
        base_hole = next(item for item in overlays if item.kind == "hole")
        self.assertEqual(base_hole.section_id, "proposal:inner-contour-0")

    def test_regular_polygon_is_a_clickable_closed_proposal(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(10, 0),
                PointMM(10, 10), PointMM(0, 10),
            ])],
            metadata={"primitive_proposals": [{
                "id": "outer-regular-polygon-0",
                "kind": "outer_regular_polygon",
                "status": "pending",
                "target_loop_index": 0,
                "polygon": {
                    "sides": 4,
                    "vertices": [
                        {"x_mm": 0.0, "y_mm": 0.0},
                        {"x_mm": 10.0, "y_mm": 0.0},
                        {"x_mm": 10.0, "y_mm": 10.0},
                        {"x_mm": 0.0, "y_mm": 10.0},
                    ],
                    "center": {"x_mm": 5.0, "y_mm": 5.0},
                    "rms_residual_mm": 0.03,
                    "max_residual_mm": 0.08,
                },
            }]},
        )
        overlays = build_canvas_overlays(geometry, {}, image_height=200)
        proposal = next(
            item for item in overlays
            if item.section_id == "proposal:outer-regular-polygon-0"
        )
        self.assertTrue(proposal.closed)
        self.assertEqual(len(proposal.points_px), 4)

    def test_segment_hybrid_candidates_are_clickable_overlays(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(10, 0),
                PointMM(10, 10), PointMM(0, 10),
            ])],
            metadata={"active_segment_hybrid": {
                "sections": [{
                    "id": "hybrid-0-0",
                    "selected_candidate_id": "hybrid-0-0-line",
                    "candidates": [{
                        "id": "hybrid-0-0-source",
                        "kind": "source",
                        "points_mm": [[0, 0], [5, 0.1], [10, 0]],
                        "maximum_displacement_mm": 0.0,
                    }, {
                        "id": "hybrid-0-0-line",
                        "kind": "line",
                        "points_mm": [[0, 0], [10, 0]],
                        "maximum_displacement_mm": 0.1,
                    }],
                }],
            }},
        )
        overlays = build_canvas_overlays(geometry, {}, image_height=200)
        candidates = [
            item for item in overlays
            if item.section_id and item.section_id.startswith("segment:")
        ]
        self.assertEqual(len(candidates), 2)
        self.assertEqual(candidates[1].kind, "proposal")


if __name__ == "__main__":
    unittest.main()
