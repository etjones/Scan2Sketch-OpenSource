import unittest


class GridCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import cv2
            import numpy as np
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))
        cls.cv2, cls.np = cv2, np

    def test_regular_grid_is_detected_with_subpixel_mean_spacing(self):
        from scan2sketch.core.grid_calibration import detect_millimetre_grid

        image = self.np.full((700, 900, 3), 250, dtype="uint8")
        spacing = 300 / 25.4
        for x in self.np.arange(30, 870, spacing):
            self.cv2.line(image, (round(x), 10), (round(x), 690), (80, 80, 80), 1)
        for y in self.np.arange(30, 670, spacing):
            self.cv2.line(image, (10, round(y)), (890, round(y)), (80, 80, 80), 1)
        result = detect_millimetre_grid(
            self.cv2, self.np, image, expected_dpi=300
        )
        self.assertTrue(result.accepted)
        self.assertAlmostEqual(result.spacing_x_px, spacing, delta=0.25)
        self.assertAlmostEqual(result.spacing_y_px, spacing, delta=0.25)

    def test_1200_dpi_grid_survives_blur_and_brightness_gradient(self):
        from scan2sketch.core.grid_calibration import detect_millimetre_grid

        image = self.np.full((1600, 1200, 3), 245, dtype="uint8")
        spacing = 1200 / 25.4
        for x in self.np.arange(60, 1140, spacing):
            self.cv2.line(image, (round(x), 20), (round(x), 1580), (90,) * 3, 2)
        for y in self.np.arange(60, 1540, spacing):
            self.cv2.line(image, (20, round(y)), (1180, round(y)), (90,) * 3, 2)
        image = self.cv2.GaussianBlur(image, (0, 0), 1.1)
        gradient = self.np.linspace(
            0.88, 1.05, image.shape[1], dtype="float32"
        )[None, :, None]
        image = self.np.clip(image.astype("float32") * gradient, 0, 255).astype(
            "uint8"
        )
        result = detect_millimetre_grid(
            self.cv2, self.np, image, expected_dpi=1200
        )
        self.assertTrue(result.accepted)
        self.assertAlmostEqual(result.spacing_x_px, spacing, delta=0.30)

    def test_tilted_grid_is_rejected_instead_of_creating_bad_map(self):
        from scan2sketch.core.grid_calibration import detect_millimetre_grid

        image = self.np.full((700, 900, 3), 250, dtype="uint8")
        spacing = 300 / 25.4
        for x in self.np.arange(30, 870, spacing):
            self.cv2.line(image, (round(x), 10), (round(x), 690), (80,) * 3, 1)
        for y in self.np.arange(30, 670, spacing):
            self.cv2.line(image, (10, round(y)), (890, round(y)), (80,) * 3, 1)
        matrix = self.cv2.getRotationMatrix2D((450, 350), 0.35, 1.0)
        tilted = self.cv2.warpAffine(
            image, matrix, (900, 700), borderValue=(250, 250, 250)
        )
        result = detect_millimetre_grid(
            self.cv2, self.np, tilted, expected_dpi=300
        )
        self.assertFalse(result.accepted)


if __name__ == "__main__":
    unittest.main()
