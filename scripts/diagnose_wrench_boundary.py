"""Render OpenCV wrench candidates for boundary-refinement development."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.opencv_backend import OpenCVBackend
from scan2sketch.core.opencv_stability import analyze_grabcut_stability, analyze_stability


backend = OpenCVBackend()
cv2 = backend.cv2
np = backend.np
image_path = Path.home() / "Downloads" / "Scan_20260714 (4).png"
image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
calibration = Calibration.from_dpi(300.0)
settings = AnalysisSettings()
bootstrap, selected, _ = backend._segment_saturated_object(
    image, settings, calibration, selection_point_px=(1040, 1700)
)
initial = analyze_stability(
    cv2, np, image, selected["bbox_px"], selected["centroid_px"], selected["area_px"]
)
refined = analyze_grabcut_stability(cv2, np, initial)
output = ROOT / "build" / "wrench-boundary"
output.mkdir(parents=True, exist_ok=True)
left, top = refined.roi_origin_px
roi = refined.roi_bgr.copy()
cv2.imwrite(str(output / "roi.png"), roi)
cv2.imwrite(str(output / "initial-consensus.png"), initial.consensus_mask)
cv2.imwrite(str(output / "consensus.png"), refined.consensus_mask)
for index, candidate in enumerate(refined.candidates):
    cv2.imwrite(str(output / f"candidate-{index}.png"), candidate.mask)
gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
gradient_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
gradient_y = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
gradient = cv2.magnitude(gradient_x, gradient_y)
gradient_view = np.clip(gradient / max(1.0, np.percentile(gradient, 99)) * 255, 0, 255)
cv2.imwrite(str(output / "gradient.png"), gradient_view.astype("uint8"))
result = backend.analyze(
    image_path,
    calibration,
    settings,
    selection_point_px=(1040, 1700),
)
backend.render_overlay(image_path, result, output / "current-overlay.png")
print(output)
