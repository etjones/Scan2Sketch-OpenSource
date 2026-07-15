"""Run with FreeCADCmd to report the exact embedded environment."""

import importlib.util
import json
import platform
import sys

import FreeCAD as App


def module_available(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


report = {
    "freecad_version": ".".join(App.Version()[:3]),
    "freecad_version_details": App.Version(),
    "python_version": sys.version,
    "python_executable": sys.executable,
    "platform": platform.platform(),
    "user_app_data_dir": App.getUserAppDataDir(),
    "user_mod_dir": App.getUserAppDataDir() + "Mod/Scan2Sketch",
    "modules": {name: module_available(name) for name in ["FreeCAD", "Part", "Sketcher", "PySide", "numpy", "PIL", "scipy", "skimage", "cv2"]},
}
try:
    from PySide import QtCore
    report["qt_version"] = QtCore.qVersion()
    report["pyside_version"] = getattr(sys.modules["PySide"], "__version__", "FreeCAD abstraction/no version")
except Exception as exc:
    report["qt_probe_error"] = repr(exc)

print(json.dumps(report, indent=2, default=str))
