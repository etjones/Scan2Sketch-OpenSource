import unittest

from scan2sketch.core.candidate_ranking import annotate_candidate_groups


class CandidateRankingTests(unittest.TestCase):
    def test_group_has_exactly_one_non_authoritative_recommendation(self):
        proposals = [
            {
                "id": "a", "status": "pending", "ambiguity_group": "ring",
                "edge_score": 0.5, "scale_support": 4, "uncertainty_mm": 0.03,
            },
            {
                "id": "b", "status": "pending", "ambiguity_group": "ring",
                "edge_score": 0.4, "scale_support": 2, "uncertainty_mm": 0.09,
            },
        ]
        annotate_candidate_groups(proposals)
        self.assertEqual(sum(item["recommended"] for item in proposals), 1)
        self.assertEqual(proposals[0]["candidate_rank"], 1)
        self.assertEqual(proposals[0]["status"], "pending")

    def test_material_profile_can_beat_stronger_chamfer(self):
        proposals = [
            {
                "id": "chamfer", "ambiguity_group": "hole",
                "status": "pending", "edge_score": 30.0,
                "scale_support": 4, "uncertainty_mm": 0.03,
                "profile_width_mm": 0.08,
                "outside_uniformity": 0.54,
                "inside_uniformity": 0.61,
                "polarity_confidence": 0.57,
                "sustained_contrast": 0.12,
            },
            {
                "id": "material", "ambiguity_group": "hole",
                "status": "pending", "edge_score": 15.0,
                "scale_support": 4, "uncertainty_mm": 0.03,
                "profile_width_mm": 0.10,
                "outside_uniformity": 0.82,
                "inside_uniformity": 0.76,
                "polarity_confidence": 1.0,
                "sustained_contrast": 0.05,
            },
        ]
        annotate_candidate_groups(proposals)
        self.assertFalse(proposals[0]["recommended"])
        self.assertTrue(proposals[1]["recommended"])
        self.assertGreater(
            proposals[1]["material_edge_likelihood"],
            proposals[0]["material_edge_likelihood"],
        )


if __name__ == "__main__":
    unittest.main()
