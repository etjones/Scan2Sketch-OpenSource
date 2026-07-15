"""Standard-library bridge to the repo-local isolated OpenCV environment."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import threading

from .backends import AnalysisResult
from .models import scan_geometry_from_dict


def _hidden_process_options():
    """Keep helper consoles out of the foreground on Windows."""
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return {"creationflags": creation_flags} if creation_flags else {}


class ExternalOpenCVBackend:
    name = "external-hybrid-sam-opencv"

    def __init__(self, project_root):
        self.project_root = Path(project_root)
        sam_python = self.project_root / ".venv-sam" / "Scripts" / "python.exe"
        sam_script = self.project_root / "scripts" / "analyze_hybrid_external.py"
        sam_model = self.project_root / "build" / "models" / "sam_vit_b_01ec64.pth"
        self.hybrid_enabled = sam_python.is_file() and sam_script.is_file() and sam_model.is_file()
        self.python = (
            sam_python
            if self.hybrid_enabled
            else self.project_root / ".venv-opencv" / "Scripts" / "python.exe"
        )
        self.script = (
            sam_script
            if self.hybrid_enabled
            else self.project_root / "scripts" / "analyze_external.py"
        )
        if not self.python.is_file() or not self.script.is_file():
            raise RuntimeError(
                "Die isolierte OpenCV-Entwicklungsumgebung wurde nicht gefunden. "
                "FreeCAD selbst wurde nicht verändert."
            )
        self._process = None
        self._process_lock = threading.Lock()
        self._cancel_requested = threading.Event()
        self._runtime_report = None

    def validate_runtime(self):
        if self._runtime_report is not None:
            return dict(self._runtime_report)
        probe = self.project_root / "scripts" / "probe_helper_environment.py"
        if not probe.is_file():
            raise RuntimeError("Die Scan2Sketch-Laufzeitprüfung fehlt.")
        completed = subprocess.run(
            [str(self.python), str(probe)],
            cwd=str(self.project_root),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            **_hidden_process_options(),
        )
        if completed.returncode != 0:
            details = (completed.stderr or completed.stdout).strip()
            raise RuntimeError("OpenCV-Hilfsumgebung ist nicht startbereit: " + details)
        try:
            report = json.loads(completed.stdout.strip())
        except json.JSONDecodeError as exc:
            raise RuntimeError("Laufzeitprüfung lieferte keine gültigen Diagnosedaten.") from exc
        if not report.get("ok") or not report.get("analysis_script_exists"):
            raise RuntimeError("OpenCV-Hilfsumgebung ist unvollständig.")
        if self.hybrid_enabled and not (
            report.get("sam_available")
            and report.get("sam_model_exists")
            and report.get("hybrid_script_exists")
        ):
            raise RuntimeError("SAM/OpenCV hybrid runtime is incomplete.")
        report["analysis_mode"] = "hybrid-sam-opencv" if self.hybrid_enabled else "opencv-fallback"
        report["selected_analysis_script"] = str(self.script)
        self._runtime_report = report
        return dict(report)

    def cancel(self):
        """Terminate only the helper process owned by this backend instance."""
        self._cancel_requested.set()
        with self._process_lock:
            process = self._process
        if process is not None and process.poll() is None:
            process.terminate()

    def analyze(
        self,
        image_path,
        calibration,
        settings,
        mask_edits=None,
        selection_point_px=None,
    ):
        if self._cancel_requested.is_set():
            self._cancel_requested.clear()
            raise RuntimeError("Bildanalyse wurde abgebrochen.")
        with tempfile.TemporaryDirectory(prefix="scan2sketch-") as directory:
            output = Path(directory) / "analysis.json"
            edits_path = Path(directory) / "mask-edits.json"
            edits_path.write_text(json.dumps(mask_edits or []), encoding="utf-8")
            command = [
                    str(self.python),
                    str(self.script),
                    "--image",
                    str(image_path),
                    "--mm-per-pixel",
                    str(calibration.mm_per_pixel),
                    "--simplify-mm",
                    str(settings.simplify_tolerance_mm),
                    "--output",
                    str(output),
                    "--mask-edits",
                    str(edits_path),
                ]
            if selection_point_px is not None:
                command.extend(
                    [
                        "--selection-x",
                        str(float(selection_point_px[0])),
                        "--selection-y",
                        str(float(selection_point_px[1])),
                    ]
                )
            process = subprocess.Popen(
                command,
                cwd=str(self.project_root),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                **_hidden_process_options(),
            )
            with self._process_lock:
                self._process = process
            if self._cancel_requested.is_set() and process.poll() is None:
                process.terminate()
            try:
                stdout, stderr = process.communicate(timeout=180)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise RuntimeError("Externe Bildanalyse hat das Zeitlimit überschritten.")
            finally:
                with self._process_lock:
                    self._process = None
                self._cancel_requested.clear()
            if process.returncode != 0:
                details = (stderr or stdout).strip()
                if not details:
                    raise RuntimeError("Bildanalyse wurde abgebrochen.")
                raise RuntimeError("Externe Bildanalyse fehlgeschlagen: " + details)
            payload = json.loads(output.read_text(encoding="utf-8"))
        return AnalysisResult(
            scan_geometry_from_dict(payload["geometry"]), payload["diagnostics"]
        )
