import unittest

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry


class DynamicMeasurementUncertaintyTests(unittest.TestCase):
    def geometry(self):
        return ScanGeometry(25.4 / 1200.0, outer_loops=[ContourLoop([
            PointMM(0, 0), PointMM(10, 0), PointMM(10, 10), PointMM(0, 10),
        ])], metadata={
            "calibration_source": "dpi-metadata",
            "measurement_uncertainty": {
                "edge_localization_mm": 0.02,
                "model_selection_mm": 0.0,
                "repeatability_mm": 0.0,
                "expanded_uncertainty_95_mm": 0.083,
            },
        })

    def test_recalibration_recomputes_value_and_revision(self):
        session = CorrectionSession(self.geometry())
        initial = session.geometry.metadata["measurement_uncertainty"]
        session.recalibrate(25.4 / 300.0)
        updated = session.geometry.metadata["measurement_uncertainty"]
        self.assertNotEqual(
            initial["expanded_uncertainty_95_mm"],
            updated["expanded_uncertainty_95_mm"],
        )
        self.assertEqual(updated["calculation_revision"], 1)
        self.assertEqual(updated["basis"], "analysis-baseline")

    def test_every_committed_review_state_updates_revision(self):
        session = CorrectionSession(self.geometry())
        session.resolve_section("checked")
        uncertainty = session.geometry.metadata["measurement_uncertainty"]
        self.assertEqual(uncertainty["calculation_revision"], 1)


if __name__ == "__main__":
    unittest.main()
