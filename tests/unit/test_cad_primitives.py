import math
import unittest

from scan2sketch.core.cad_primitives import (
    decompose_loop_to_lines_and_arcs,
    deserialize_segment_loop,
    serialize_segment_loop,
)
from scan2sketch.core.models import ArcSegmentMM, ContourLoop, PointMM


class CadPrimitiveTests(unittest.TestCase):
    def test_semicircular_recess_becomes_true_arc(self):
        points = [PointMM(0, 0), PointMM(20, 0), PointMM(20, 10)]
        center = PointMM(16, 10)
        points.extend([
            PointMM(
                center.x_mm + 4 * math.cos(angle),
                center.y_mm + 4 * math.sin(angle),
            )
            for angle in [0, math.pi / 10, 2 * math.pi / 10, 3 * math.pi / 10,
                          4 * math.pi / 10, 5 * math.pi / 10, 6 * math.pi / 10,
                          7 * math.pi / 10, 8 * math.pi / 10, 9 * math.pi / 10,
                          math.pi]
        ])
        points.extend([PointMM(12, 20), PointMM(0, 20)])

        result = decompose_loop_to_lines_and_arcs(ContourLoop(points))

        self.assertIsNotNone(result)
        segment_loop, preview, diagnostics = result
        self.assertGreaterEqual(diagnostics["arc_count"], 1)
        self.assertTrue(any(isinstance(item, ArcSegmentMM) for item in segment_loop.segments))
        self.assertGreater(len(preview.normalized_points()), 3)
        restored = deserialize_segment_loop(serialize_segment_loop(segment_loop))
        self.assertEqual(len(restored.segments), len(segment_loop.segments))


if __name__ == "__main__":
    unittest.main()
