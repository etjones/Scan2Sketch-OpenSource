import unittest

from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry
from scan2sketch.core.segment_hybrid import (
    apply_segment_hybrid_plan,
    assemble_segment_hybrid,
    build_segment_hybrid_plan,
    enforce_detected_relationships,
    select_segment_candidate,
    merge_segment_with_next,
    recompute_segment_candidates,
    select_parallel_partner_lines,
    split_segment,
    smart_segment_assessment,
)
from scan2sketch.core.validation import validate_scan_geometry


class SegmentHybridTests(unittest.TestCase):
    def test_smart_segments_are_recommended_only_for_large_complex_objects(self):
        small = ContourLoop([
            PointMM(0, 0), PointMM(5, 0), PointMM(5, 5), PointMM(0, 5),
        ])
        self.assertFalse(smart_segment_assessment(small)["eligible"])
        large_complex = ContourLoop([
            PointMM(0, 0), PointMM(15, 0), PointMM(30, 0),
            PointMM(34, 5), PointMM(30, 10), PointMM(15, 10),
            PointMM(0, 10), PointMM(-4, 5),
        ])
        self.assertTrue(smart_segment_assessment(large_complex)["eligible"])

    def test_elongated_part_is_grouped_into_two_sides_and_two_end_profiles(self):
        points = []
        # Deliberately detailed head regions around two long sides.
        points.extend([
            PointMM(0, 0), PointMM(20, 0.05), PointMM(40, -0.04), PointMM(60, 0),
            PointMM(64, 2), PointMM(66, 5), PointMM(64, 8), PointMM(60, 10),
            PointMM(40, 10.04), PointMM(20, 9.96), PointMM(0, 10),
            PointMM(-4, 8), PointMM(-6, 5), PointMM(-4, 2),
        ])
        plan = build_segment_hybrid_plan(ContourLoop(points))
        self.assertLessEqual(len(plan["sections"]), 4)
        kinds = [section["semantic_kind"] for section in plan["sections"]]
        self.assertEqual(kinds.count("shaft_side"), 2)
        self.assertEqual(kinds.count("end_profile"), 2)

    def test_one_segment_can_be_recomputed_without_changing_neighbors(self):
        loop = ContourLoop([
            PointMM(0, 0), PointMM(3, 0.04), PointMM(7, -0.03), PointMM(10, 0),
            PointMM(10, 3), PointMM(10.03, 7), PointMM(10, 10),
            PointMM(7, 10.04), PointMM(3, 9.97), PointMM(0, 10),
            PointMM(0, 7), PointMM(-0.03, 3),
        ])
        plan = build_segment_hybrid_plan(loop, boundaries=[0, 3, 6, 9])
        untouched = plan["sections"][1]
        updated = recompute_segment_candidates(
            plan, plan["sections"][0]["id"], "maximum"
        )
        self.assertEqual(updated["sections"][1], untouched)
        first = updated["sections"][0]
        self.assertEqual(first["local_recalculation"]["quality"], "maximum")
        self.assertGreaterEqual(len(first["candidates"]), 3)
        self.assertEqual(first["candidates"][0]["kind"], "source")
        self.assertIn(
            first["recommended_candidate_id"],
            [candidate["id"] for candidate in first["candidates"]],
        )

    def test_segments_can_be_split_merged_and_parallel_lines_selected(self):
        loop = ContourLoop([
            PointMM(0, 0), PointMM(3, 0.04), PointMM(7, -0.03), PointMM(10, 0),
            PointMM(10, 3), PointMM(10.03, 7), PointMM(10, 10),
            PointMM(7, 10.04), PointMM(3, 9.97), PointMM(0, 10),
            PointMM(0, 7), PointMM(-0.03, 3),
        ])
        plan = build_segment_hybrid_plan(loop, boundaries=[0, 3, 6, 9])
        first_id = plan["sections"][0]["id"]
        parallel = select_parallel_partner_lines(plan, first_id)
        relation = next(
            item for item in parallel["relationships"]
            if first_id in item["section_ids"]
        )
        for section_id in relation["section_ids"]:
            section = next(
                item for item in parallel["sections"] if item["id"] == section_id
            )
            self.assertIn("-line", section["selected_candidate_id"])
            selected = next(
                candidate for candidate in section["candidates"]
                if candidate["id"] == section["selected_candidate_id"]
            )
            self.assertTrue(selected["relation_enforced"])
            self.assertEqual(selected["locks_endpoints"], True)
        assembled, diagnostics = assemble_segment_hybrid(parallel)
        selected_sections = [
            next(
                candidate for candidate in section["candidates"]
                if candidate["id"] == section["selected_candidate_id"]
            )
            for section in parallel["sections"]
            if section["id"] in relation["section_ids"]
        ]
        vectors = []
        for candidate in selected_sections:
            start, end = candidate["points_mm"]
            vectors.append((end[0] - start[0], end[1] - start[1]))
        cross = vectors[0][0] * vectors[1][1] - vectors[0][1] * vectors[1][0]
        self.assertAlmostEqual(cross, 0.0, delta=1e-8)
        self.assertGreaterEqual(len(assembled.normalized_points()), 4)
        self.assertEqual(diagnostics["junction_count"], 4)
        split = split_segment(plan, first_id, "precise")
        self.assertEqual(len(split["sections"]), 5)
        split_id = split["sections"][0]["id"]
        merged = merge_segment_with_next(split, split_id, "precise")
        self.assertEqual(len(merged["sections"]), 4)
    def test_short_physically_straight_run_is_offered_as_line(self):
        loop = ContourLoop([
            PointMM(0.0, 0.0),
            PointMM(0.4, 0.02),
            PointMM(0.8, -0.01),
            PointMM(1.2, 0.01),
            PointMM(1.6, 0.0),
            PointMM(1.6, 1.0),
            PointMM(0.0, 1.0),
        ])
        plan = build_segment_hybrid_plan(
            loop, boundaries=[0, 4, 5, 6]
        )
        line = next(
            item for item in plan["sections"][0]["candidates"]
            if item["kind"] == "line"
        )
        self.assertAlmostEqual(line["section_length_mm"], 1.6, delta=0.01)
        self.assertLess(line["maximum_displacement_mm"], 0.05)

    def test_short_curved_run_is_not_offered_as_line(self):
        loop = ContourLoop([
            PointMM(0.0, 0.0),
            PointMM(0.4, 0.18),
            PointMM(0.8, 0.28),
            PointMM(1.2, 0.18),
            PointMM(1.6, 0.0),
            PointMM(1.6, 1.0),
            PointMM(0.0, 1.0),
        ])
        plan = build_segment_hybrid_plan(
            loop, boundaries=[0, 4, 5, 6]
        )
        self.assertFalse(any(
            item["kind"] == "line"
            for item in plan["sections"][0]["candidates"]
        ))

    def test_clear_line_recommendation_is_the_guided_default(self):
        loop = ContourLoop(
            [
                PointMM(0, 0), PointMM(2, 0.01), PointMM(4, -0.01),
                PointMM(6, 0), PointMM(6, 4), PointMM(0, 4),
            ]
        )
        plan = build_segment_hybrid_plan(loop, boundaries=[0, 3, 4, 5])
        first = plan["sections"][0]
        self.assertTrue(first["recommended_candidate_id"].endswith("-line"))
        self.assertEqual(
            first["selected_candidate_id"], first["recommended_candidate_id"]
        )
    def test_rectangle_can_select_four_line_sections(self):
        points = [
            PointMM(0, 0), PointMM(5, 0.08), PointMM(10, 0),
            PointMM(10.05, 5), PointMM(10, 10),
            PointMM(5, 9.94), PointMM(0, 10),
            PointMM(-0.04, 5),
        ]
        geometry = ScanGeometry(0.1, [ContourLoop(points)])
        plan = build_segment_hybrid_plan(
            geometry.outer_loops[0], boundaries=[0, 2, 4, 6]
        )
        parallel_pairs = [
            relation for relation in plan["relationships"]
            if relation["kind"] == "parallel"
        ]
        self.assertGreaterEqual(len(parallel_pairs), 2)
        for section in plan["sections"]:
            line = next(item for item in section["candidates"] if item["kind"] == "line")
            plan = select_segment_candidate(plan, section["id"], line["id"])
        result, diagnostics = apply_segment_hybrid_plan(geometry, plan)
        self.assertTrue(validate_scan_geometry(result).valid)
        self.assertEqual(len(result.outer_loops[0].normalized_points()), 4)
        self.assertEqual(len(diagnostics["provenance"]), 4)
        self.assertTrue(all(item["kind"] == "line" for item in diagnostics["provenance"]))

    def test_all_detected_line_relationships_can_be_coupled(self):
        loop = ContourLoop([
            PointMM(0, 0), PointMM(5, 0.05), PointMM(10, 0),
            PointMM(10.03, 5), PointMM(10, 10),
            PointMM(5, 9.95), PointMM(0, 10), PointMM(-0.03, 5),
        ])
        plan = build_segment_hybrid_plan(loop, boundaries=[0, 2, 4, 6])
        optimized = enforce_detected_relationships(plan)
        self.assertTrue(optimized["relationships_optimized"])
        self.assertTrue(any(
            relation.get("enforced")
            for relation in optimized["relationships"]
            if relation["kind"] in {"parallel", "equal_length", "symmetric_pair"}
        ))
        result, diagnostics = assemble_segment_hybrid(optimized)
        self.assertTrue(result.closed)
        self.assertEqual(diagnostics["junction_count"], 4)

    def test_mixed_source_line_and_spline_preserve_provenance(self):
        points = [
            PointMM(0, 0), PointMM(4, 0.05), PointMM(8, 0),
            PointMM(10, 2), PointMM(11, 5), PointMM(10, 8),
            PointMM(8, 10), PointMM(4, 10.08), PointMM(0, 10),
            PointMM(-1, 7), PointMM(-1.2, 4), PointMM(-0.8, 2),
        ]
        geometry = ScanGeometry(0.1, [ContourLoop(points)])
        plan = build_segment_hybrid_plan(
            geometry.outer_loops[0], boundaries=[0, 2, 6, 8]
        )
        kinds = ("line", "spline", "line", "source")
        for section, kind in zip(plan["sections"], kinds):
            candidate = next(
                item for item in section["candidates"] if item["kind"] == kind
            )
            plan = select_segment_candidate(plan, section["id"], candidate["id"])
        result, diagnostics = apply_segment_hybrid_plan(geometry, plan)
        self.assertTrue(validate_scan_geometry(result).valid)
        self.assertEqual(
            [item["kind"] for item in diagnostics["provenance"]],
            list(kinds),
        )

    def test_gap_beyond_tolerance_is_rejected(self):
        loop = ContourLoop([
            PointMM(0, 0), PointMM(10, 0),
            PointMM(10, 10), PointMM(0, 10),
        ])
        plan = build_segment_hybrid_plan(loop, boundaries=[0, 1, 2, 3])
        selected_id = plan["sections"][1]["selected_candidate_id"]
        selected = next(
            item for item in plan["sections"][1]["candidates"]
            if item["id"] == selected_id
        )
        selected["points_mm"][0][0] += 1.0
        with self.assertRaisesRegex(ValueError, "junction gap"):
            assemble_segment_hybrid(plan)

    def test_plan_is_rejected_after_source_contour_changes(self):
        geometry = ScanGeometry(0.1, [ContourLoop([
            PointMM(0, 0), PointMM(10, 0),
            PointMM(10, 10), PointMM(0, 10),
        ])])
        plan = build_segment_hybrid_plan(
            geometry.outer_loops[0], boundaries=[0, 1, 2, 3]
        )
        geometry.outer_loops[0].points[1] = PointMM(11, 0)
        with self.assertRaisesRegex(ValueError, "source contour changed"):
            apply_segment_hybrid_plan(geometry, plan)


if __name__ == "__main__":
    unittest.main()
