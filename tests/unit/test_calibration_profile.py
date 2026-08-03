import json
from pathlib import Path
import tempfile
import unittest

from scan2sketch.core.calibration_profile import (
    apply_profile_to_geometry,
    load_calibration_profile,
    profile_scale_factor,
    has_usable_calibration,
    save_calibration_profile,
)
from scan2sketch.core.distortion_calibration import (
    DistortionMap,
    DistortionSample,
)
from scan2sketch.core.models import (
    ArcSegmentMM,
    ContourLoop,
    PointMM,
    ScanGeometry,
    SegmentLoop,
)


class CalibrationProfileTests(unittest.TestCase):
    def test_corrupt_profile_relocks_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            path.write_text("{", encoding="utf-8")
            self.assertIsNone(load_calibration_profile(path))

    def test_atomic_save_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            payload = {"schema_version": 2, "accepted": True,
                       "acquisition_scale_factor": 1.01}
            self.assertEqual(save_calibration_profile(payload, path), path)
            self.assertEqual(load_calibration_profile(path)["accepted"], True)
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_scale_only_profile_is_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            path.write_text(json.dumps({
                "schema_version": 2,
                "accepted": True,
                "acquisition_scale_factor": 1.0233,
            }), encoding="utf-8")
            profile = load_calibration_profile(path)
            self.assertIsNotNone(profile)
            self.assertAlmostEqual(profile_scale_factor(profile), 1.0233)
            self.assertNotIn("map", profile)

    def test_dpi_curve_is_interpolated_and_clamped(self):
        profile = {"dpi_scale_curve": [
            {"nominal_dpi": 300, "scale_factor": 1.01},
            {"nominal_dpi": 600, "scale_factor": 1.02},
            {"nominal_dpi": 1200, "scale_factor": 1.03},
        ]}
        self.assertAlmostEqual(profile_scale_factor(profile, 450), 1.015)
        self.assertAlmostEqual(profile_scale_factor(profile, 150), 1.01)
        self.assertAlmostEqual(profile_scale_factor(profile, 2400), 1.03)

    def test_distortion_without_physical_scale_does_not_unlock_product(self):
        self.assertFalse(has_usable_calibration({"distortion_map": {}}))
        self.assertTrue(has_usable_calibration({"acquisition_scale_factor": 1.01}))
        self.assertTrue(has_usable_calibration({
            "requested_dpi": 600, "effective_dpi": 612
        }))

    def test_constant_scanner_correction_moves_geometry_predictably(self):
        distortion = DistortionMap(
            tuple(
                DistortionSample(x, y, 0.10, -0.20)
                for x, y in ((0, 0), (100, 0), (0, 100), (100, 100))
            ),
            101,
            101,
        )
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([PointMM(1, 1), PointMM(2, 1), PointMM(2, 2)])],
            segment_loops=[
                SegmentLoop([
                    ArcSegmentMM(PointMM(1, 1), PointMM(1.5, 1.5), PointMM(2, 1))
                ])
            ],
            metadata={
                "primitive_proposals": [{
                    "kind": "outer_line",
                    "line": {
                        "start": {"x_mm": 1.0, "y_mm": 1.0},
                        "end": {"x_mm": 2.0, "y_mm": 1.0},
                    },
                }]
            },
        )
        corrected = apply_profile_to_geometry(
            geometry, {"map": distortion}, image_height_px=101
        )
        self.assertAlmostEqual(corrected.outer_loops[0].points[0].x_mm, 1.10)
        self.assertAlmostEqual(corrected.outer_loops[0].points[0].y_mm, 1.20)
        arc = corrected.segment_loops[0].segments[0]
        self.assertAlmostEqual(arc.midpoint.x_mm, 1.60)
        self.assertAlmostEqual(
            corrected.metadata["primitive_proposals"][0]["line"]["start"]["y_mm"],
            1.20,
        )

    def test_cropped_roi_uses_global_scanner_coordinates(self):
        distortion = DistortionMap(
            (
                DistortionSample(100, 200, 0.10, -0.20),
                DistortionSample(200, 200, 0.10, -0.20),
                DistortionSample(100, 300, 0.10, -0.20),
                DistortionSample(200, 300, 0.10, -0.20),
            ),
            1000,
            1000,
        )
        geometry = ScanGeometry(
            0.1,
            [ContourLoop([PointMM(1, 1), PointMM(2, 1), PointMM(2, 2)])],
        )
        corrected = apply_profile_to_geometry(
            geometry,
            {"map": distortion},
            image_height_px=101,
            image_origin_px=(100, 200),
        )
        self.assertAlmostEqual(corrected.outer_loops[0].points[0].x_mm, 1.10)
        self.assertAlmostEqual(corrected.outer_loops[0].points[0].y_mm, 1.20)


if __name__ == "__main__":
    unittest.main()
