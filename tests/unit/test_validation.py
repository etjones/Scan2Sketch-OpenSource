import unittest

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.core.validation import validate_scan_geometry


def loop(*pairs, hole=False):
    return ContourLoop([PointMM(x, y) for x, y in pairs], is_hole=hole)


class GeometryValidationTests(unittest.TestCase):
    def test_valid_outer_with_two_holes(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[loop((0, 0), (20, 0), (20, 20), (0, 20))],
            inner_loops=[
                loop((3, 3), (3, 7), (7, 7), (7, 3), hole=True),
                loop((12, 12), (12, 16), (16, 16), (16, 12), hole=True),
            ],
        )
        report = validate_scan_geometry(geometry)
        self.assertTrue(report.valid, report.issues)

    def test_self_intersection_has_location(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[loop((0, 0), (10, 10), (0, 10), (10, 0))],
        )
        report = validate_scan_geometry(geometry)
        issue = next(item for item in report.issues if item.code == "self_intersection")
        self.assertFalse(report.valid)
        self.assertAlmostEqual(issue.location.x_mm, 5.0)
        self.assertAlmostEqual(issue.location.y_mm, 5.0)

    def test_duplicate_and_zero_edges_are_rejected(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[loop((0, 0), (10, 0), (10, 0), (10, 10), (0, 10), (10, 10))],
        )
        codes = {item.code for item in validate_scan_geometry(geometry).issues}
        self.assertIn("zero_edge", codes)
        self.assertIn("duplicate_edge", codes)

    def test_hole_outside_outer_is_rejected(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[loop((0, 0), (10, 0), (10, 10), (0, 10))],
            inner_loops=[loop((8, 8), (8, 12), (12, 12), (12, 8), hole=True)],
        )
        codes = {item.code for item in validate_scan_geometry(geometry).issues}
        self.assertIn("hole_not_in_one_outer", codes)

    def test_overlapping_circle_holes_are_rejected(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[loop((0, 0), (20, 0), (20, 20), (0, 20))],
            circles=[
                CircleMM(PointMM(8, 10), 3),
                CircleMM(PointMM(12, 10), 3),
            ],
        )
        codes = {item.code for item in validate_scan_geometry(geometry).issues}
        self.assertIn("intersecting_circle_holes", codes)

    def test_outer_circle_with_circle_hole_is_valid(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[],
            circles=[
                CircleMM(PointMM(10, 10), 8, is_hole=False),
                CircleMM(PointMM(10, 10), 3, is_hole=True),
            ],
        )
        report = validate_scan_geometry(geometry)
        self.assertTrue(report.valid, report.issues)
        self.assertEqual(report.outer_loop_count, 1)
        self.assertEqual(report.inner_loop_count, 1)

    def test_outer_circle_with_two_separate_circle_holes_is_valid(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[],
            circles=[
                CircleMM(PointMM(25, 25), 20, is_hole=False),
                CircleMM(PointMM(18, 25), 3, is_hole=True),
                CircleMM(PointMM(32, 25), 3, is_hole=True),
            ],
        )
        report = validate_scan_geometry(geometry)
        self.assertTrue(report.valid, report.issues)
        self.assertEqual(report.inner_loop_count, 2)

    def test_hole_circle_without_outer_geometry_is_rejected(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[],
            circles=[CircleMM(PointMM(10, 10), 3, is_hole=True)],
        )
        report = validate_scan_geometry(geometry)
        self.assertFalse(report.valid)
        self.assertIn("missing_outer_loop", {item.code for item in report.issues})

    def test_open_loop_is_rejected(self):
        open_contour = loop((0, 0), (10, 0), (10, 10), (0, 10))
        open_contour.closed = False
        report = validate_scan_geometry(ScanGeometry(0.1, outer_loops=[open_contour]))
        self.assertIn("open_loop", {item.code for item in report.issues})
        self.assertFalse(report.valid)

    def test_revisited_vertex_is_reported_as_branch(self):
        geometry = ScanGeometry(
            0.1,
            outer_loops=[
                loop((0, 0), (10, 0), (5, 5), (10, 10), (0, 10), (5, 5))
            ],
        )
        report = validate_scan_geometry(geometry)
        issue = next(item for item in report.issues if item.code == "branch_vertex")
        self.assertFalse(report.valid)
        self.assertEqual(issue.location, PointMM(5, 5))


if __name__ == "__main__":
    unittest.main()
