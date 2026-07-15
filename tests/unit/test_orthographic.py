import unittest

from scan2sketch.core.orthographic import (
    OrthographicViewSizeMM,
    reconstruct_axis_aligned_cuboid,
    validate_orthographic_extents,
)


class OrthographicReconstructionTests(unittest.TestCase):
    def test_three_consistent_views_reconstruct_cuboid(self):
        result = reconstruct_axis_aligned_cuboid(
            OrthographicViewSizeMM(20.0, 10.0),
            OrthographicViewSizeMM(20.1, 5.0),
            OrthographicViewSizeMM(9.9, 5.1),
            maximum_disagreement_mm=0.20,
        )
        self.assertAlmostEqual(result.x_mm, 20.05)
        self.assertAlmostEqual(result.y_mm, 9.95)
        self.assertAlmostEqual(result.z_mm, 5.05)
        self.assertAlmostEqual(result.maximum_view_disagreement_mm, 0.1)

    def test_inconsistent_views_are_rejected_instead_of_inventing_geometry(self):
        with self.assertRaisesRegex(ValueError, "nicht konsistent"):
            reconstruct_axis_aligned_cuboid(
                OrthographicViewSizeMM(20, 10),
                OrthographicViewSizeMM(22, 5),
                OrthographicViewSizeMM(10, 5),
            )

    def test_irregular_top_silhouette_can_still_pass_extent_consistency(self):
        result = validate_orthographic_extents(
            OrthographicViewSizeMM(24.0, 180.0),  # wrench top silhouette
            OrthographicViewSizeMM(24.1, 5.0),   # short end view
            OrthographicViewSizeMM(179.9, 5.1),  # long side view
            maximum_disagreement_mm=0.20,
        )
        self.assertAlmostEqual(result.x_mm, 24.05)
        self.assertAlmostEqual(result.y_mm, 179.95)
        self.assertAlmostEqual(result.z_mm, 5.05)


if __name__ == "__main__":
    unittest.main()
