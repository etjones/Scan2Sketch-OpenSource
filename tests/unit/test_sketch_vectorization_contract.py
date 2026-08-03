import unittest

from scan2sketch.core.contour_vectorization import vectorize_geometry_for_sketch
from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry


class SketchVectorizationContractTests(unittest.TestCase):
    def test_unreviewed_preview_polygon_is_not_silently_refitted(self):
        loop = ContourLoop([
            PointMM(0.0, 0.0),
            PointMM(20.0, 0.1),
            PointMM(20.0, 10.0),
            PointMM(0.0, 10.0),
        ])
        source = ScanGeometry(0.1, outer_loops=[loop])

        result = vectorize_geometry_for_sketch(source)

        self.assertEqual(result.outer_loops, [loop])
        self.assertEqual(result.segment_loops, [])
        self.assertEqual(
            result.metadata["sketch_vectorization"][0]["strategy"],
            "confirmed-preview-polygon",
        )
        self.assertEqual(source.metadata, {})

    def test_review_metadata_cannot_change_the_applied_preview_polygon(self):
        loop = ContourLoop([
            PointMM(0.0, 0.0), PointMM(10.0, 0.0),
            PointMM(10.0, 6.0), PointMM(0.0, 6.0),
        ])
        source = ScanGeometry(0.1, outer_loops=[loop], metadata={
            "cad_segment_plans": [{
                "loop_role": "outer", "loop_index": 0,
                "applied_loop_points_mm": [[p.x_mm, p.y_mm] for p in loop.points],
                "sections": [],
            }],
        })

        result = vectorize_geometry_for_sketch(source)

        self.assertEqual(result.outer_loops, [loop])
        self.assertEqual(result.segment_loops, [])
        self.assertEqual(
            result.metadata["sketch_vectorization"][0]["strategy"],
            "confirmed-preview-polygon",
        )


if __name__ == "__main__":
    unittest.main()
