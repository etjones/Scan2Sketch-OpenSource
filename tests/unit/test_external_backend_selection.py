import unittest
from pathlib import Path
import tempfile

from scan2sketch.core.external_backend import ExternalOpenCVBackend


class ExternalBackendSelectionTests(unittest.TestCase):
    def _touch(self, root, relative):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()

    def test_hybrid_runtime_is_preferred_when_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in (
                ".venv-sam/Scripts/python.exe",
                "scripts/analyze_hybrid_external.py",
                "build/models/sam_vit_b_01ec64.pth",
                "build/models/sam_hq_vit_tiny.pth",
                "scripts/analyze_external.py",
            ):
                self._touch(root, relative)
            backend = ExternalOpenCVBackend(root)
            self.assertTrue(backend.hybrid_enabled)
            self.assertTrue(backend.triple_hybrid_enabled)
            self.assertEqual(backend.python, root / ".venv-sam/Scripts/python.exe")
            self.assertEqual(backend.script, root / "scripts/analyze_hybrid_external.py")

    def test_incomplete_hybrid_runtime_uses_opencv_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in (
                ".venv-opencv/Scripts/python.exe",
                "scripts/analyze_external.py",
            ):
                self._touch(root, relative)
            backend = ExternalOpenCVBackend(root)
            self.assertFalse(backend.hybrid_enabled)
            self.assertEqual(backend.python, root / ".venv-opencv/Scripts/python.exe")

    def test_mojibaked_unicode_filename_is_recovered(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = root / "maulschlüssel.png"
            expected.touch()
            mojibaked = str(expected).encode("utf-8").decode("latin-1")
            repaired = ExternalOpenCVBackend._repair_existing_path(mojibaked)
            self.assertEqual(repaired, expected)


if __name__ == "__main__":
    unittest.main()
