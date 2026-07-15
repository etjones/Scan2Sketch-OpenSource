import unittest

from scan2sketch.core.correction_session import CorrectionRejected, CorrectionSession
from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry


class CorrectionSessionTests(unittest.TestCase):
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
        self.assertEqual(
            session.geometry.metadata["primitive_proposals"][0]["status"], "rejected"
        )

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
        self.assertEqual(smoothed.outer_loops[0].points[-2], PointMM(8, 8))
        self.assertEqual(smoothed.outer_loops[0].points[-1], PointMM(0, 8))
        self.assertNotEqual(smoothed.to_json(), original.to_json())
        self.assertTrue(session.undo())
        self.assertEqual(session.geometry.to_json(), original.to_json())


if __name__ == "__main__":
    unittest.main()
