"""Transparent ranking of mutually exclusive geometry candidates."""

from __future__ import annotations


def annotate_candidate_groups(proposals):
    groups = {}
    for proposal in proposals:
        group = proposal.get("ambiguity_group")
        if group and proposal.get("status") == "pending":
            groups.setdefault(group, []).append(proposal)
    for _group, candidates in groups.items():
        maximum_edge_score = max(
            float(item.get("edge_score", 0.0)) for item in candidates
        )
        radii = [
            float(item.get("circle", {}).get("radius_mm", 0.0))
            for item in candidates
        ]
        radius_span = max(radii) - min(radii) if radii else 0.0

        def material_likelihood(item):
            """Estimate whether a band is the physical material transition."""
            feature_names = (
                "profile_width_mm",
                "outside_uniformity",
                "inside_uniformity",
                "polarity_confidence",
            )
            if not any(name in item for name in feature_names):
                return None
            width = float(item.get("profile_width_mm", 0.12))
            outside = float(item.get("outside_uniformity", 0.0))
            inside = float(item.get("inside_uniformity", 0.0))
            polarity = float(item.get("polarity_confidence", 0.0))
            sustained = max(
                0.0, float(item.get("sustained_contrast", 0.0))
            )
            width_penalty = min(0.8, abs(width - 0.12) * 2.0)
            normalized_edge = (
                float(item.get("edge_score", 0.0))
                / max(maximum_edge_score, 1e-9)
            )
            return (
                1.8 * outside
                + 1.6 * inside
                + 0.5 * polarity
                + 0.12 * min(1.0, sustained / 0.08)
                + 0.12 * normalized_edge
                - width_penalty
            )

        def quality(item):
            uncertainty = float(item.get("uncertainty_mm", 0.25))
            support = float(item.get("scale_support", 0))
            score = float(item.get("edge_score", 0.0))
            semantic = material_likelihood(item)
            if semantic is not None:
                item["material_edge_likelihood"] = float(semantic)
                result = semantic + 0.04 * support - 0.25 * uncertainty
                # If two hole bands are otherwise virtually equivalent, the
                # first background-to-material transition is the conservative
                # functional opening. Strong semantic evidence can still pick
                # a wider top edge, as on a chamfered washer.
                if (
                    item.get("kind") == "hole_circle"
                    and radius_span > 1e-9
                ):
                    radius = float(
                        item.get("circle", {}).get("radius_mm", min(radii))
                    )
                    result -= 0.02 * (radius - min(radii)) / radius_span
                return result
            return score + 0.08 * support - 0.6 * uncertainty

        ordered = sorted(candidates, key=quality, reverse=True)
        for rank, proposal in enumerate(ordered, 1):
            proposal["candidate_rank"] = rank
            proposal["recommended"] = rank == 1
            proposal["recommendation_score"] = float(quality(proposal))
    return proposals
