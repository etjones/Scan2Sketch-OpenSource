import unittest


class RulerLatticeTests(unittest.TestCase):
    def test_regular_ticks_recover_subpixel_pitch(self):
        import numpy as np
        from scan2sketch.core.ruler_calibration import fit_tick_lattice

        pitch = 24.176
        x = np.arange(5400, dtype=float)
        signal = np.zeros_like(x)
        for index in range(215):
            center = 31.4 + index * pitch
            signal += np.exp(-0.5 * ((x - center) / 0.8) ** 2)
        fit = fit_tick_lattice(np, signal, 600 / 25.4)
        self.assertIsNotNone(fit)
        self.assertEqual(fit["tick_count"], 215)
        self.assertAlmostEqual(fit["pitch_source_px"], pitch, places=3)

    def test_irregular_marks_are_rejected(self):
        import numpy as np
        from scan2sketch.core.ruler_calibration import fit_tick_lattice

        rng = np.random.default_rng(42)
        signal = rng.normal(0, 1, 2000)
        self.assertIsNone(fit_tick_lattice(np, signal, 24.0))


if __name__ == "__main__":
    unittest.main()
