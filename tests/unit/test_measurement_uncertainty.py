import unittest

from scan2sketch.core.measurement_uncertainty import (
    combine_measurement_uncertainty,
)


class MeasurementUncertaintyTests(unittest.TestCase):
    def test_1200_dpi_multi_point_fit_reports_below_tenth_mm_expanded(self):
        result = combine_measurement_uncertainty(
            mm_per_pixel=25.4 / 1200.0,
            calibration_source="multi-point-axis-fit",
            localization_uncertainty_mm=0.020,
            model_spread_mm=0.020,
            repeatability_mm=0.010,
        )
        self.assertLess(result["expanded_uncertainty_95_mm"], 0.08)

    def test_dpi_only_is_more_conservative_than_multi_point_fit(self):
        precise = combine_measurement_uncertainty(
            mm_per_pixel=25.4 / 1200.0,
            calibration_source="multi-point-axis-fit",
            localization_uncertainty_mm=0.020,
        )
        nominal = combine_measurement_uncertainty(
            mm_per_pixel=25.4 / 1200.0,
            calibration_source="dpi-metadata",
            localization_uncertainty_mm=0.020,
        )
        self.assertGreater(
            nominal["expanded_uncertainty_95_mm"],
            precise["expanded_uncertainty_95_mm"],
        )


if __name__ == "__main__":
    unittest.main()
