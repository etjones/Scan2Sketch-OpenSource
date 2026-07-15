from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


class _Workbench:
    pass


class FreeCADInitGuiLoaderTests(unittest.TestCase):
    def test_initgui_loads_with_freecads_separate_namespaces(self):
        gui = types.ModuleType("FreeCADGui")
        gui.Workbench = _Workbench
        gui.workbenches = []
        gui.addWorkbench = gui.workbenches.append

        source = (ROOT / "InitGui.py").read_text(encoding="utf-8")
        globals_namespace = {
            "__builtins__": __builtins__,
            "__file__": str(ROOT / "InitGui.py"),
            "__name__": "__freecad_init_gui__",
        }
        locals_namespace = {}
        with patch.dict(sys.modules, {"FreeCADGui": gui}):
            exec(
                compile(source, str(ROOT / "InitGui.py"), "exec"),
                globals_namespace,
                locals_namespace,
            )

        self.assertEqual(len(gui.workbenches), 1)
        self.assertTrue(gui.workbenches[0].ToolTip)


if __name__ == "__main__":
    unittest.main()
