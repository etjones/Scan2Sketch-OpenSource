"""Machine-readable runtime probe executed by the isolated helper Python."""

from pathlib import Path
import importlib.util
import json
import platform
import sys

ROOT = Path(__file__).resolve().parents[1]
modules = {}
for name in ("cv2", "numpy", "PIL"):
    module = __import__(name)
    modules[name] = getattr(module, "__version__", "available")

analysis_script = ROOT / "scripts" / "analyze_external.py"
hybrid_script = ROOT / "scripts" / "analyze_hybrid_external.py"
sam_model = ROOT / "build" / "models" / "sam_vit_b_01ec64.pth"
hq_model = ROOT / "build" / "models" / "sam_hq_vit_tiny.pth"
sam_available = (
    importlib.util.find_spec("torch") is not None
    and importlib.util.find_spec("segment_anything") is not None
)
light_hq_sam_available = (
    importlib.util.find_spec("segment_anything_hq") is not None
    and importlib.util.find_spec("timm") is not None
)
payload = {
    "ok": all(importlib.util.find_spec(name) is not None for name in modules),
    "python_executable": sys.executable,
    "python_version": platform.python_version(),
    "modules": modules,
    "analysis_script": str(analysis_script),
    "analysis_script_exists": analysis_script.is_file(),
    "hybrid_script": str(hybrid_script),
    "hybrid_script_exists": hybrid_script.is_file(),
    "sam_available": sam_available,
    "sam_model_exists": sam_model.is_file(),
    "light_hq_sam_available": light_hq_sam_available,
    "hq_model_exists": hq_model.is_file(),
}
print(json.dumps(payload, ensure_ascii=False))
