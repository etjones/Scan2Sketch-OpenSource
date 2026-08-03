import unittest

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry


class ReferenceMeasurementTests(unittest.TestCase):
    def geometry(self):
        return ScanGeometry(0.1, outer_loops=[ContourLoop([
            PointMM(0, 0), PointMM(10, 0), PointMM(10, 10), PointMM(0, 10),
        ])], circles=[CircleMM(PointMM(5, 5), 2, True)])

    def test_check_records_value_without_changing_geometry(self):
        session = CorrectionSession(self.geometry())
        before = session.geometry
        result = session.add_reference_measurement(
            PointMM(0, 0), PointMM(10, 0), 10.2, mode="check"
        )
        self.assertTrue(result["valid"])
        self.assertEqual(session.geometry.outer_loops, before.outer_loops)
        self.assertEqual(session.geometry.metadata["reference_measurements"][-1]["target_mm"], 10.2)

    def test_calibration_changes_global_scale(self):
        session = CorrectionSession(self.geometry())
        session.add_reference_measurement(
            PointMM(0, 0), PointMM(10, 0), 20.0, mode="calibrate"
        )
        self.assertAlmostEqual(session.geometry.mm_per_pixel, 0.2)
        self.assertAlmostEqual(session.geometry.outer_loops[0].points[1].x_mm, 20.0)

    def test_opposite_circle_points_set_true_diameter_and_center(self):
        session = CorrectionSession(self.geometry())
        result = session.add_reference_measurement(
            PointMM(3, 5), PointMM(7, 5), 5.0, mode="adjust"
        )
        circle = session.geometry.circles[0]
        self.assertAlmostEqual(circle.radius_mm, 2.5)
        self.assertEqual(circle.center, PointMM(5, 5))
        self.assertEqual(result["description"], "Kreisdurchmesser lokal angepasst")
        self.assertAlmostEqual(
            session.geometry.metadata["measurement_uncertainty"]["reference_measurement_mm"],
            0.02,
        )

    def test_polygon_points_move_symmetrically(self):
        session = CorrectionSession(self.geometry())
        session.add_reference_measurement(
            PointMM(0, 0), PointMM(10, 0), 12.0, mode="adjust"
        )
        points = session.geometry.outer_loops[0].points
        self.assertEqual(points[0], PointMM(-1, 0))
        self.assertEqual(points[1], PointMM(11, 0))


if __name__ == "__main__":
    unittest.main()
