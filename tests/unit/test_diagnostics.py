from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from scan2sketch.diagnostics import configure_logging, export_diagnostic_report, shutdown_logging


class DiagnosticTests(unittest.TestCase):
    def test_export_excludes_scans_and_contains_support_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"LOCALAPPDATA": directory}):
                try:
                    configure_logging().info("diagnostic-test")
                    target = export_diagnostic_report(Path(directory) / "report.zip")
                    with zipfile.ZipFile(target) as archive:
                        names = set(archive.namelist())
                    self.assertIn("environment.json", names)
                    self.assertIn("PRIVACY.txt", names)
                    self.assertFalse(any(name.lower().endswith((".png", ".jpg", ".fcstd")) for name in names))
                finally:
                    shutdown_logging()


if __name__ == "__main__":
    unittest.main()
