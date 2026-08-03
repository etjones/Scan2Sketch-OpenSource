import unittest

from scan2sketch.core.contour_selection import (
    largest_cyclic_selection,
    point_in_polygon,
)


class ContourSelectionTests(unittest.TestCase):
    def test_lasso_selects_only_existing_points_inside_drawn_region(self):
        polygon = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertTrue(point_in_polygon((5, 5), polygon))
        self.assertFalse(point_in_polygon((12, 5), polygon))

    def test_largest_contiguous_run_is_selected_across_cycle_boundary(self):
        self.assertEqual(
            largest_cyclic_selection([8, 9, 0, 1, 4], 10),
            [8, 9, 0, 1],
        )


if __name__ == "__main__":
    unittest.main()
