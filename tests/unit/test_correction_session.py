import math
import unittest

from scan2sketch.core.correction_session import CorrectionRejected, CorrectionSession
from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.core.contour_vectorization import vectorize_geometry_for_sketch


class CorrectionSessionTests(unittest.TestCase):
    def test_plain_detected_circle_gets_direct_edit_proposal(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[ContourLoop([
                PointMM(0, 0), PointMM(10, 0),
                PointMM(10, 10), PointMM(0, 10),
            ])],
            circles=[CircleMM(PointMM(5, 5), 2, is_hole=True)],
        )
        session = CorrectionSession(geometry)
        proposal = next(
            item for item in session.geometry.metadata["primitive_proposals"]
            if item["kind"] == "hole_circle"
        )
        self.assertEqual(proposal["target_circle_index"], 0)
        session.adjust_circle_proposal(proposal["id"], 5.2, 4.8, 2.1)
        adjusted = next(
            item for item in session.geometry.metadata["primitive_proposals"]
            if item["id"] == proposal["id"]
        )
        self.assertEqual(adjusted["circle"]["center"], {
            "x_mm": 5.2, "y_mm": 4.8,
        })

    def test_inner_contours_are_included_as_smart_segments_and_applied(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[ContourLoop([
                PointMM(0, 0), PointMM(20, 0),
                PointMM(20, 20), PointMM(0, 20),
            ])],
            inner_loops=[ContourLoop([
                PointMM(6, 6), PointMM(14, 6),
                PointMM(14, 14), PointMM(6, 14),
            ], is_hole=True)],
        )
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid()
        roles = {section["loop_role"] for section in plan["sections"]}
        self.assertEqual(roles, {"outer", "inner"})
        inner_sections = [
            section for section in plan["sections"]
            if section["loop_role"] == "inner"
        ]
        self.assertTrue(inner_sections)
        chosen = inner_sections[0]
        session.preview_segment_hybrid_candidate(
            chosen["id"], chosen["recommended_candidate_id"]
        )
        details = session.apply_segment_hybrid()
        self.assertEqual(details["loop_group_count"], 2)
        self.assertEqual(len(session.geometry.inner_loops), 1)
        self.assertTrue(session.geometry.inner_loops[0].is_hole)
        vectorized = vectorize_geometry_for_sketch(session.geometry)
        self.assertEqual(vectorized.segment_loops, [])
        self.assertEqual(len(vectorized.outer_loops), 1)
        self.assertEqual(len(vectorized.inner_loops), 1)
        self.assertTrue(all(
            item["strategy"] == "confirmed-preview-polygon"
            for item in vectorized.metadata["sketch_vectorization"]
        ))

    def test_false_inner_contour_removes_its_complete_smart_segment_group(self):
        outer = ContourLoop([
            PointMM(0, 0), PointMM(30, 0),
            PointMM(30, 30), PointMM(0, 30),
        ])
        holes = [
            ContourLoop([
                PointMM(4, 4), PointMM(10, 4),
                PointMM(10, 10), PointMM(4, 10),
            ], is_hole=True),
            ContourLoop([
                PointMM(18, 18), PointMM(25, 18),
                PointMM(25, 25), PointMM(18, 25),
            ], is_hole=True),
        ]
        session = CorrectionSession(ScanGeometry(
            0.1, outer_loops=[outer], inner_loops=holes,
        ))
        plan = session.start_segment_hybrid()
        target = next(
            section for section in plan["sections"]
            if section["loop_role"] == "inner"
            and section["loop_index"] == 0
        )
        session.remove_inner_contour_from_segment_hybrid(target["id"])
        self.assertEqual(len(session.geometry.inner_loops), 1)
        remaining = session.geometry.metadata["active_segment_hybrid"]["sections"]
        self.assertFalse(any(
            item["loop_role"] == "inner" and item["loop_index"] > 0
            for item in remaining
        ))
        self.assertTrue(session.can_undo)
        session.undo()
        self.assertEqual(len(session.geometry.inner_loops), 2)

    def test_manually_adjusted_inner_contour_becomes_real_circle_during_smart_review(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[ContourLoop([
                PointMM(0, 0), PointMM(20, 0),
                PointMM(20, 20), PointMM(0, 20),
            ])],
            inner_loops=[ContourLoop([
                PointMM(6, 7), PointMM(13, 6),
                PointMM(14, 13), PointMM(7, 14),
            ], is_hole=True)],
            metadata={"primitive_proposals": [{
                "id": "inner-manual-circle", "kind": "inner_contour",
                "status": "pending", "target_inner_loop_index": 0,
                "circle_plausible": False,
                "circle": {
                    "center": {"x_mm": 10, "y_mm": 10},
                    "radius_mm": 3.5, "is_hole": True,
                    "rms_residual_mm": 1.0, "max_residual_mm": 2.0,
                },
            }]},
        )
        session = CorrectionSession(geometry)
        session.start_segment_hybrid()
        session.adjust_circle_proposal(
            "inner-manual-circle", 10.2, 9.8, 3.2
        )
        session.accept_primitive_proposal("inner-manual-circle")
        self.assertEqual(len(session.geometry.inner_loops), 0)
        self.assertEqual(len(session.geometry.circles), 1)
        self.assertAlmostEqual(session.geometry.circles[0].center.x_mm, 10.2)
        self.assertAlmostEqual(session.geometry.circles[0].radius_mm, 3.2)
        plan = session.geometry.metadata["active_segment_hybrid"]
        self.assertFalse(any(
            item.get("loop_role") == "inner" for item in plan["sections"]
        ))

    def test_unannotated_inner_contour_becomes_deletable_review_segment(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(20, 0),
                PointMM(20, 15), PointMM(0, 15),
            ])],
            inner_loops=[ContourLoop([
                PointMM(4, 5), PointMM(9, 4),
                PointMM(10, 7), PointMM(5, 8),
            ], is_hole=True)],
        )
        session = CorrectionSession(geometry)
        proposal = next(
            item for item in session.geometry.metadata["primitive_proposals"]
            if item["kind"] == "inner_contour"
        )
        self.assertEqual(proposal["status"], "pending")

        session.ignore_inner_contour_proposal(proposal["id"])

        self.assertEqual(session.geometry.inner_loops, [])
        self.assertTrue(session.undo())
        self.assertEqual(len(session.geometry.inner_loops), 1)

    def test_user_can_skip_all_optional_reviews_and_keep_base_geometry(self):
        geometry = ScanGeometry(0.1, [ContourLoop([
            PointMM(0, 0), PointMM(30, 0),
            PointMM(30, 20), PointMM(0, 20),
        ])])
        geometry.metadata["primitive_proposals"] = [{
            "id": "optional-line",
            "kind": "outer_line",
            "status": "pending",
        }]
        session = CorrectionSession(geometry)
        original = session.geometry.outer_loops
        report = session.keep_all_original_proposals()
        self.assertTrue(report.valid)
        self.assertEqual(session.geometry.outer_loops, original)
        self.assertEqual(
            session.geometry.metadata["primitive_proposals"][0]["status"],
            "rejected",
        )

    def test_original_scan_candidates_can_be_added_to_one_segment_only(self):
        geometry = self.make_geometry()
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid(boundaries=[0, 1, 2, 3])
        section_id = plan["sections"][0]["id"]
        section = session.add_external_segment_candidates(
            section_id,
            [{
                "id_suffix": "edge-a",
                "kind": "image_edge",
                "points_mm": [[0.0, 0.0], [10.0, 0.0]],
                "maximum_displacement_mm": 0.05,
                "uncertainty_mm": 0.02,
            }],
            "maximum",
        )
        self.assertTrue(section["local_recalculation"]["original_scan"])
        self.assertEqual(
            sum(item["kind"] == "image_edge" for item in section["candidates"]),
            1,
        )
        section = session.add_external_segment_candidates(
            section_id,
            [{
                "id_suffix": "edge-a",
                "kind": "image_edge",
                "points_mm": [[0.0, 0.0], [10.0, 0.03]],
                "maximum_displacement_mm": 0.03,
                "uncertainty_mm": 0.01,
            }],
            "maximum",
        )
        self.assertEqual(
            sum(item["kind"] == "image_edge" for item in section["candidates"]),
            1,
            "Repeated local analysis must replace a preview, not duplicate it.",
        )
    def test_regular_polygon_proposal_requires_confirmation(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(4, -0.1),
                PointMM(8, 0), PointMM(8, 6),
                PointMM(4, 6.1), PointMM(0, 6),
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
                        {"x_mm": 8.0, "y_mm": 0.0},
                        {"x_mm": 8.0, "y_mm": 6.0},
                        {"x_mm": 0.0, "y_mm": 6.0},
                    ],
                    "center": {"x_mm": 4.0, "y_mm": 3.0},
                    "rms_residual_mm": 0.04,
                    "max_residual_mm": 0.10,
                },
            }]},
        )
        session = CorrectionSession(geometry)
        self.assertEqual(
            len(session.geometry.outer_loops[0].normalized_points()), 6
        )
        report = session.accept_primitive_proposal(
            "outer-regular-polygon-0"
        )
        self.assertTrue(report.valid)
        self.assertEqual(
            len(session.geometry.outer_loops[0].normalized_points()), 4
        )
        self.assertTrue(session.undo())
        self.assertEqual(
            len(session.geometry.outer_loops[0].normalized_points()), 6
        )

    def make_geometry(self):
        return ScanGeometry(
            0.1,
            [
                ContourLoop(
                    [PointMM(0, 0), PointMM(10, 0), PointMM(10, 10), PointMM(0, 10)]
                )
            ],
            circles=[CircleMM(PointMM(5, 5), 2, is_hole=True)],
        )

    def test_valid_edit_undo_and_redo_are_exact(self):
        session = CorrectionSession(self.make_geometry())
        original = session.geometry.to_json()
        report = session.replace_outer_section(
            0,
            1,
            2,
            [PointMM(11, 0), PointMM(11, 10)],
            resolved_section_id="shadow-right",
        )
        edited = session.geometry.to_json()
        self.assertTrue(report.valid)
        self.assertNotEqual(edited, original)
        self.assertIn("shadow-right", session.resolved_section_ids)
        self.assertTrue(session.undo())
        self.assertEqual(session.geometry.to_json(), original)
        self.assertNotIn("shadow-right", session.resolved_section_ids)
        self.assertTrue(session.redo())
        self.assertEqual(session.geometry.to_json(), edited)

    def test_grouped_user_gesture_is_one_undo_step(self):
        session = CorrectionSession(self.make_geometry())
        original = session.geometry.to_json()
        marker = session.history_position
        session.replace_outer_section(
            0, 1, 2, [PointMM(10.2, 0), PointMM(10.2, 10)]
        )
        session.resolve_section("manual-stroke")
        final = session.geometry.to_json()

        session.squash_history_since(marker, "Manuelle Kante")

        self.assertTrue(session.undo())
        self.assertEqual(session.geometry.to_json(), original)
        self.assertTrue(session.redo())
        self.assertEqual(session.geometry.to_json(), final)

    def test_invalid_self_intersection_is_not_committed(self):
        session = CorrectionSession(self.make_geometry())
        original = session.geometry.to_json()
        with self.assertRaises(CorrectionRejected) as caught:
            session.replace_outer_loop(
                0,
                [PointMM(0, 0), PointMM(10, 10), PointMM(0, 10), PointMM(10, 0)],
            )
        self.assertIn("self_intersection", {issue.code for issue in caught.exception.issues})
        self.assertEqual(session.geometry.to_json(), original)
        self.assertFalse(session.can_undo)

    def test_circle_toggle_and_section_confirmation_are_undoable(self):
        session = CorrectionSession(self.make_geometry())
        session.set_circle_enabled(0, False)
        self.assertEqual(session.geometry.circles, [])
        session.resolve_section("edge-1")
        self.assertIn("edge-1", session.resolved_section_ids)
        self.assertTrue(session.undo())
        self.assertNotIn("edge-1", session.resolved_section_ids)
        self.assertTrue(session.undo())
        self.assertEqual(len(session.geometry.circles), 1)

    def test_two_point_recalibration_scales_all_geometry_and_is_undoable(self):
        session = CorrectionSession(self.make_geometry())
        report = session.recalibrate(0.2)
        self.assertTrue(report.valid)
        self.assertAlmostEqual(session.geometry.outer_loops[0].points[1].x_mm, 20.0)
        self.assertAlmostEqual(session.geometry.circles[0].radius_mm, 4.0)
        self.assertEqual(session.geometry.metadata["calibration_source"], "two-point")
        self.assertTrue(session.undo())
        self.assertAlmostEqual(session.geometry.mm_per_pixel, 0.1)
        self.assertAlmostEqual(session.geometry.circles[0].radius_mm, 2.0)

    def test_section_crossing_storage_origin_can_be_replaced(self):
        session = CorrectionSession(self.make_geometry())
        report = session.replace_outer_section(
            0,
            3,
            0,
            [PointMM(-1, 10), PointMM(-1, 0)],
        )
        self.assertTrue(report.valid)
        points = session.geometry.outer_loops[0].points
        self.assertIn(PointMM(-1, 10), points)
        self.assertIn(PointMM(-1, 0), points)

    def test_outer_circle_proposal_requires_confirmation_and_is_undoable(self):
        geometry = self.make_geometry()
        # Simulate an earlier accepted Smart-Segment review.  The later,
        # explicit circle decision must take precedence all the way into the
        # FreeCAD writer and may not be replaced by this stale plan.
        geometry.metadata["active_segment_hybrid"] = {"sections": []}
        geometry.metadata["cad_segment_plans"] = [{
            "loop_role": "outer",
            "loop_index": 0,
            "sections": [],
            "applied_loop_points_mm": [
                [point.x_mm, point.y_mm]
                for point in geometry.outer_loops[0].normalized_points()
            ],
        }]
        geometry.metadata["primitive_proposals"] = [
            {
                "id": "outer-circle-0",
                "kind": "outer_circle",
                "status": "pending",
                "target_loop_index": 0,
                "circle": {
                    "center": {"x_mm": 5.0, "y_mm": 5.0},
                    "radius_mm": 7.0,
                    "is_hole": False,
                    "rms_residual_mm": 0.08,
                    "max_residual_mm": 0.22,
                },
            }
        ]
        session = CorrectionSession(geometry)
        self.assertEqual(len(session.geometry.outer_loops), 1)
        self.assertFalse(any(not circle.is_hole for circle in session.geometry.circles))
        report = session.accept_circle_proposal("outer-circle-0")
        self.assertTrue(report.valid, report.issues)
        self.assertEqual(session.geometry.outer_loops, [])
        self.assertEqual(sum(not circle.is_hole for circle in session.geometry.circles), 1)
        self.assertNotIn("active_segment_hybrid", session.geometry.metadata)
        self.assertNotIn("cad_segment_plans", session.geometry.metadata)
        vectorized = vectorize_geometry_for_sketch(session.geometry)
        self.assertEqual(vectorized.segment_loops, [])
        self.assertEqual(sum(not circle.is_hole for circle in vectorized.circles), 1)
        self.assertTrue(session.undo())
        self.assertEqual(len(session.geometry.outer_loops), 1)
        self.assertTrue(session.redo())
        self.assertEqual(session.current_description, "Außenkontur als Kreis übernommen")

    def test_rejected_circle_proposal_keeps_polygon(self):
        geometry = self.make_geometry()
        geometry.metadata["primitive_proposals"] = [
            {
                "id": "outer-circle-0",
                "kind": "outer_circle",
                "status": "pending",
                "target_loop_index": 0,
                "circle": {
                    "center": {"x_mm": 5.0, "y_mm": 5.0},
                    "radius_mm": 7.0,
                },
            }
        ]
        session = CorrectionSession(geometry)
        session.reject_primitive_proposal("outer-circle-0")
        self.assertEqual(len(session.geometry.outer_loops), 1)

    def test_keep_original_rejects_all_alternatives_in_same_group(self):
        geometry = self.make_geometry()
        geometry.metadata["primitive_proposals"] = [
            {
                "id": f"hole-circle-0-{index}",
                "kind": "hole_circle",
                "status": "pending",
                "target_circle_index": 0,
                "ambiguity_group": "hole-circle-0",
                "circle": {
                    "center": {"x_mm": 5.0, "y_mm": 5.0},
                    "radius_mm": radius,
                },
            }
            for index, radius in enumerate((1.8, 2.2, 2.6))
        ]
        session = CorrectionSession(geometry)
        original_radius = session.geometry.circles[0].radius_mm
        report = session.reject_primitive_proposal("hole-circle-0-1")
        self.assertTrue(report.valid)
        self.assertEqual(
            [
                item["status"]
                for item in session.geometry.metadata["primitive_proposals"]
            ],
            ["rejected", "rejected", "rejected"],
        )
        self.assertEqual(session.geometry.circles[0].radius_mm, original_radius)

    def test_selecting_outer_circle_rejects_sibling_edge_bands(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(10, 0),
                PointMM(10, 10), PointMM(0, 10),
            ])],
            metadata={"primitive_proposals": [
                {
                    "id": f"outer-circle-radial-{index}",
                    "kind": "outer_circle",
                    "status": "pending",
                    "target_loop_index": 0,
                    "ambiguity_group": "outer-circle-radial",
                    "circle": {
                        "center": {"x_mm": 5.0, "y_mm": 5.0},
                        "radius_mm": radius,
                        "is_hole": False,
                        "rms_residual_mm": 0.05,
                        "max_residual_mm": 0.08,
                    },
                }
                for index, radius in enumerate((4.8, 5.0, 5.2))
            ]},
        )
        session = CorrectionSession(geometry)
        session.accept_primitive_proposal("outer-circle-radial-1")
        proposals = session.geometry.metadata["primitive_proposals"]
        self.assertEqual(
            [item["status"] for item in proposals],
            ["rejected", "accepted", "rejected"],
        )
        self.assertEqual(
            session.geometry.metadata["primitive_proposals"][0]["status"], "rejected"
        )

    def test_selecting_one_hole_edge_rejects_siblings_and_is_undoable(self):
        geometry = self.make_geometry()
        geometry.metadata["primitive_proposals"] = [
            {
                "id": f"hole-circle-0-{index}", "kind": "hole_circle",
                "status": "pending", "target_circle_index": 0,
                "ambiguity_group": "hole-circle-0",
                "circle": {
                    "center": {"x_mm": 5.0, "y_mm": 5.0},
                    "radius_mm": radius, "is_hole": True,
                    "rms_residual_mm": 0.03, "max_residual_mm": 0.08,
                },
            }
            for index, radius in enumerate((1.8, 2.2, 2.6))
        ]
        session = CorrectionSession(geometry)
        session.accept_primitive_proposal("hole-circle-0-1")
        self.assertAlmostEqual(session.geometry.circles[0].radius_mm, 2.2)
        statuses = [item["status"] for item in session.geometry.metadata["primitive_proposals"]]
        self.assertEqual(statuses, ["rejected", "accepted", "rejected"])
        self.assertTrue(session.undo())
        self.assertAlmostEqual(session.geometry.circles[0].radius_mm, 2.0)

    def test_circle_proposal_can_be_resized_and_moved_before_acceptance(self):
        geometry = self.make_geometry()
        geometry.metadata["primitive_proposals"] = [{
            "id": "hole-circle-adjust", "kind": "hole_circle",
            "status": "pending", "target_circle_index": 0,
            "circle": {
                "center": {"x_mm": 5.0, "y_mm": 5.0},
                "radius_mm": 2.0, "is_hole": True,
            },
        }]
        session = CorrectionSession(geometry)
        report = session.adjust_circle_proposal(
            "hole-circle-adjust", 5.25, 4.75, 2.20
        )
        self.assertTrue(report.valid)
        adjusted = session.geometry.metadata["primitive_proposals"][0]
        self.assertEqual(adjusted["circle"]["center"], {
            "x_mm": 5.25, "y_mm": 4.75,
        })
        self.assertAlmostEqual(adjusted["circle"]["radius_mm"], 2.20)
        self.assertTrue(adjusted["manually_adjusted"])
        self.assertTrue(session.undo())
        original = session.geometry.metadata["primitive_proposals"][0]
        self.assertAlmostEqual(original["circle"]["radius_mm"], 2.0)

    def test_selected_wavy_side_can_be_confirmed_as_one_line(self):
        geometry = ScanGeometry(
            0.1,
            [
                ContourLoop(
                    [
                        PointMM(0, 0),
                        PointMM(10, 0),
                        PointMM(10.05, 2),
                        PointMM(9.96, 4),
                        PointMM(10.04, 6),
                        PointMM(9.98, 8),
                        PointMM(10, 10),
                        PointMM(0, 10),
                    ]
                )
            ],
        )
        session = CorrectionSession(geometry)
        proposal = session.add_outer_line_proposal(0, 1, 6)
        self.assertEqual(proposal["kind"], "outer_line")
        self.assertLess(proposal["line"]["rms_residual_mm"], 0.05)
        session.accept_primitive_proposal(proposal["id"])
        self.assertEqual(len(session.geometry.outer_loops[0].points), 4)
        self.assertEqual(
            session.current_description, "Konturabschnitt als Gerade übernommen"
        )
        self.assertTrue(session.undo())
        self.assertEqual(len(session.geometry.outer_loops[0].points), 8)

    def test_smoothing_is_bounded_preserves_corners_and_is_undoable(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(2, -0.2), PointMM(4, 0.15),
                PointMM(6, -0.1), PointMM(8, 0), PointMM(8, 8),
                PointMM(0, 8),
            ])],
        )
        session = CorrectionSession(geometry)
        original = session.geometry
        details = session.smooth_outer_loop(0, maximum_displacement_mm=0.12)
        smoothed = session.geometry
        self.assertLessEqual(details["maximum_displacement_mm"], 0.1200001)
        self.assertGreater(details["protected_corner_count"], 0)
        self.assertIn(PointMM(8, 8), smoothed.outer_loops[0].points)
        self.assertIn(PointMM(0, 8), smoothed.outer_loops[0].points)
        self.assertNotEqual(smoothed.to_json(), original.to_json())
        self.assertTrue(session.undo())
        self.assertEqual(session.geometry.to_json(), original.to_json())

    def test_smoothing_does_not_systematically_shrink_organic_loop(self):
        from scan2sketch.core.smoothing import smooth_closed_contour

        points = [
            PointMM(0.0, 0.0), PointMM(1.0, -0.08), PointMM(2.0, 0.06),
            PointMM(3.0, -0.05), PointMM(4.0, 0.0), PointMM(4.08, 1.0),
            PointMM(3.95, 2.0), PointMM(4.05, 3.0), PointMM(4.0, 4.0),
            PointMM(3.0, 4.06), PointMM(2.0, 3.94), PointMM(1.0, 4.05),
            PointMM(0.0, 4.0), PointMM(-0.07, 3.0), PointMM(0.06, 2.0),
            PointMM(-0.05, 1.0),
        ]
        smoothed, details = smooth_closed_contour(
            points, strength=0.35, iterations=3, maximum_displacement_mm=0.20
        )
        self.assertEqual(len(smoothed), len(points))
        self.assertLess(details["area_change_fraction"], 0.01)
        self.assertLessEqual(details["maximum_displacement_mm"], 0.20 + 1e-9)

    def test_segment_hybrid_selection_and_apply_are_undoable(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(5, 0.1), PointMM(10, 0),
                PointMM(10, 5), PointMM(10, 10), PointMM(5, 9.9),
                PointMM(0, 10), PointMM(0, 5),
            ])],
        )
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid(boundaries=[0, 2, 4, 6])
        for section in plan["sections"]:
            line = next(
                item for item in section["candidates"] if item["kind"] == "line"
            )
            session.select_segment_hybrid_candidate(section["id"], line["id"])
        details = session.apply_segment_hybrid()
        self.assertEqual(len(session.geometry.outer_loops[0].points), 4)
        self.assertEqual(len(details["provenance"]), 4)
        self.assertTrue(session.undo())
        self.assertIn("active_segment_hybrid", session.geometry.metadata)

    def test_segment_boundary_can_be_dragged_to_nearest_source_point(self):
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([
                PointMM(0, 0), PointMM(2, 0), PointMM(4, 0),
                PointMM(6, 0), PointMM(6, 3), PointMM(6, 6),
                PointMM(3, 6), PointMM(0, 6), PointMM(0, 3),
            ])],
        )
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid(boundaries=[0, 3, 5, 7])
        section_id = plan["sections"][0]["id"]
        updated = session.move_segment_boundary(
            section_id, "end", PointMM(4.0, 0.0)
        )
        self.assertIn(2, updated["boundaries"])
        self.assertEqual(session.current_description, "Segmentgrenze verschoben")
        self.assertTrue(session.undo())
        self.assertEqual(
            session.geometry.metadata["active_segment_hybrid"]["boundaries"],
            [0, 3, 5, 7],
        )

    def test_equal_radius_circles_are_jointly_optimized(self):
        geometry = ScanGeometry(0.1, [ContourLoop([
            PointMM(0, 0), PointMM(30, 0),
            PointMM(30, 20), PointMM(0, 20),
        ])])
        geometry.circles = [
            CircleMM(PointMM(5.00, 5.00), 2.00),
            CircleMM(PointMM(20.0, 5.0), 2.04),
        ]
        session = CorrectionSession(geometry)
        details = session.optimize_detected_relationships()
        circles = session.geometry.circles
        self.assertAlmostEqual(circles[0].radius_mm, circles[1].radius_mm)
        kinds = {item["kind"] for item in details["circle_relationships"]}
        self.assertIn("equal_radius", kinds)

    def test_guided_hybrid_uses_recommended_defaults_without_forced_review(self):
        geometry = ScanGeometry(0.1, [ContourLoop([
            PointMM(0, 0), PointMM(5, 0), PointMM(10, 0),
            PointMM(10, 5), PointMM(10, 10), PointMM(5, 10),
            PointMM(0, 10), PointMM(0, 5),
        ])])
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid(
            boundaries=[0, 2, 4, 6], require_review=True
        )
        details = session.apply_segment_hybrid()
        self.assertEqual(len(details["provenance"]), 4)

    def test_drawn_guide_line_becomes_reviewable_segment_candidate(self):
        geometry = ScanGeometry(0.1, [ContourLoop([
            PointMM(0, 0), PointMM(3, 0.12), PointMM(7, -0.08),
            PointMM(10, 0), PointMM(10, 5), PointMM(0, 5),
        ])])
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid(boundaries=[0, 3, 4, 5])
        section_id = plan["sections"][0]["id"]
        candidate = session.add_manual_guide_line_candidate(
            section_id, PointMM(0, 0), PointMM(10, 0)
        )
        self.assertTrue(candidate["user_guide"])
        self.assertEqual(candidate["kind"], "line")
        updated = session.geometry.metadata["active_segment_hybrid"]
        section = next(item for item in updated["sections"] if item["id"] == section_id)
        self.assertEqual(section["recommended_candidate_id"], candidate["id"])

    def test_freehand_material_edge_becomes_spline_candidate(self):
        geometry = ScanGeometry(0.05, [ContourLoop([
            PointMM(0, 0), PointMM(2, 0.2), PointMM(4, 0.4),
            PointMM(6, 0.35), PointMM(8, 0.15),
            PointMM(10, 0), PointMM(10, 5), PointMM(0, 5),
        ])])
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid(boundaries=[0, 5, 6, 7])
        section_id = plan["sections"][0]["id"]
        candidate = session.add_manual_guide_path_candidate(section_id, [
            PointMM(2, 0.2), PointMM(3, -0.1), PointMM(5, -0.2),
            PointMM(7, -0.1), PointMM(8, 0.15),
        ])
        self.assertEqual(candidate["kind"], "spline")
        self.assertTrue(candidate["user_guide"])
        self.assertGreater(len(candidate["guide_points_mm"]), 2)
        self.assertEqual(candidate["points_mm"][0], [0, 0])
        self.assertEqual(candidate["points_mm"][-1], [10, 0])
        self.assertEqual(candidate["points_mm"][1], [2, 0.2])
        self.assertIn([5, -0.2], candidate["points_mm"])
        self.assertEqual(candidate["points_mm"][-2], [8, 0.15])
        self.assertTrue(candidate["exact_user_path"])
        self.assertEqual(candidate["splice_prefix_mm"], [[0, 0]])
        self.assertEqual(candidate["splice_suffix_mm"], [[8, 0.15], [10, 0]])
        section = next(
            item for item in session.geometry.metadata["active_segment_hybrid"]["sections"]
            if item["id"] == section_id
        )
        self.assertEqual(section["recommended_candidate_id"], candidate["id"])

    def test_freehand_partial_replacement_accepts_reverse_drawing_direction(self):
        geometry = ScanGeometry(0.05, [ContourLoop([
            PointMM(0, 0), PointMM(2, 0), PointMM(4, 0),
            PointMM(6, 0), PointMM(8, 0), PointMM(10, 0),
            PointMM(10, 5), PointMM(0, 5),
        ])])
        session = CorrectionSession(geometry)
        plan = session.start_segment_hybrid(boundaries=[0, 5, 6, 7])
        section_id = plan["sections"][0]["id"]
        candidate = session.add_manual_guide_path_candidate(section_id, [
            PointMM(8, 0), PointMM(6, -0.4), PointMM(4, -0.3), PointMM(2, 0),
        ])
        self.assertEqual(candidate["points_mm"][0], [0, 0])
        self.assertEqual(candidate["points_mm"][-1], [10, 0])
        self.assertLess(candidate["guide_subpath_mm"][1][0], 8)

    def test_inner_contour_can_be_converted_to_circle_or_ignored(self):
        outer = ContourLoop([
            PointMM(0, 0), PointMM(20, 0), PointMM(20, 20), PointMM(0, 20),
        ])
        holes = [
            ContourLoop([
                PointMM(7 + 2 * math.cos(step * math.pi / 4),
                        10 + 2 * math.sin(step * math.pi / 4))
                for step in range(8)
            ], is_hole=True),
            ContourLoop([
                PointMM(13 + math.cos(step * math.pi / 4),
                        10 + math.sin(step * math.pi / 4))
                for step in range(8)
            ], is_hole=True),
        ]
        proposals = [
            {
                "id": "inner-contour-0", "kind": "inner_contour",
                "status": "pending", "target_inner_loop_index": 0,
                "circle": {"center": {"x_mm": 7, "y_mm": 10},
                           "radius_mm": 2, "is_hole": True,
                           "rms_residual_mm": 0, "max_residual_mm": 0},
            },
            {
                "id": "inner-contour-1", "kind": "inner_contour",
                "status": "pending", "target_inner_loop_index": 1,
                "circle": {"center": {"x_mm": 13, "y_mm": 10},
                           "radius_mm": 1, "is_hole": True,
                           "rms_residual_mm": 0, "max_residual_mm": 0},
            },
        ]
        session = CorrectionSession(ScanGeometry(
            0.05, [outer], holes, metadata={"primitive_proposals": proposals}
        ))
        session.ignore_inner_contour_proposal("inner-contour-0")
        self.assertEqual(len(session.geometry.inner_loops), 1)
        remaining = next(
            item for item in session.geometry.metadata["primitive_proposals"]
            if item["id"] == "inner-contour-1"
        )
        self.assertEqual(remaining["target_inner_loop_index"], 0)
        session.accept_primitive_proposal("inner-contour-1")
        self.assertEqual(len(session.geometry.inner_loops), 0)
        self.assertEqual(sum(circle.is_hole for circle in session.geometry.circles), 1)

    def test_ignored_inner_contour_is_pruned_from_active_segment_plan(self):
        outer = ContourLoop([
            PointMM(0, 0), PointMM(30, 0), PointMM(30, 20), PointMM(0, 20),
        ])
        holes = [
            ContourLoop([
                PointMM(8 + 2 * math.cos(step * math.pi / 4),
                        10 + 2 * math.sin(step * math.pi / 4))
                for step in range(8)
            ], is_hole=True),
            ContourLoop([
                PointMM(21 + 2 * math.cos(step * math.pi / 4),
                        10 + 2 * math.sin(step * math.pi / 4))
                for step in range(8)
            ], is_hole=True),
        ]
        session = CorrectionSession(ScanGeometry(
            0.05, [outer], holes, metadata={"primitive_proposals": [{
                "id": "inner-contour-0", "kind": "inner_contour",
                "status": "pending", "target_inner_loop_index": 0,
                "circle": None,
            }, {
                "id": "inner-contour-0-alternative", "kind": "inner_contour",
                "status": "pending", "target_inner_loop_index": 0,
                "circle": None,
            }, {
                "id": "inner-contour-1", "kind": "inner_contour",
                "status": "pending", "target_inner_loop_index": 1,
                "circle": None,
            }]}
        ))
        session.start_segment_hybrid()

        session.ignore_inner_contour_proposal("inner-contour-0")
        geometry = session.geometry
        self.assertEqual(len(geometry.inner_loops), 1)
        ignored = [
            item for item in geometry.metadata["primitive_proposals"]
            if item["id"].startswith("inner-contour-0")
        ]
        self.assertTrue(all(item["status"] == "ignored" for item in ignored))
        remaining = next(
            item for item in geometry.metadata["primitive_proposals"]
            if item["id"] == "inner-contour-1"
        )
        self.assertEqual(remaining["target_inner_loop_index"], 0)
        plan = geometry.metadata["active_segment_hybrid"]
        self.assertFalse(any(
            item.get("loop_role") == "inner"
            and int(item.get("loop_index", -1)) > 0
            for item in plan["sections"]
        ))

        # Most importantly, applying the remaining guided choices must no
        # longer fail because the deleted hole left stale source references.
        session.apply_segment_hybrid()
        self.assertEqual(len(session.geometry.inner_loops), 1)


if __name__ == "__main__":
    unittest.main()
