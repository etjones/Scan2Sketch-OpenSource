from pathlib import Path
import tempfile
import unittest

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
                "scripts/analyze_external.py",
            ):
                self._touch(root, relative)
            backend = ExternalOpenCVBackend(root)
            self.assertTrue(backend.hybrid_enabled)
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


if __name__ == "__main__":
    unittest.main()
