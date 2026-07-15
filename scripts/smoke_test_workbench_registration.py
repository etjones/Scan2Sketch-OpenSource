"""Isolated test of InitGui command/menu registration without installing it."""

from pathlib import Path
import runpy
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class WorkbenchBase:
    def __init__(self):
        self.toolbars = []
        self.menus = []

    def appendToolbar(self, name, commands):
        self.toolbars.append((name, list(commands)))

    def appendMenu(self, name, commands):
        self.menus.append((name, list(commands)))


gui = types.ModuleType("FreeCADGui")
gui.Workbench = WorkbenchBase
gui.workbenches = []
gui.commands = {}
gui.addWorkbench = gui.workbenches.append
gui.addCommand = lambda name, command: gui.commands.__setitem__(name, command)
sys.modules["FreeCADGui"] = gui

runpy.run_path(str(ROOT / "InitGui.py"))
assert len(gui.workbenches) == 1
workbench = gui.workbenches[0]
workbench.Initialize()
assert "Scan2Sketch_Start" in gui.commands
assert workbench.toolbars == [("Scan2Sketch", ["Scan2Sketch_Start"])]
assert workbench.menus == [("Scan2Sketch", ["Scan2Sketch_Start"])]
resources = gui.commands["Scan2Sketch_Start"].GetResources()
assert resources["MenuText"]
print("Workbench erfolgreich: Befehl, Menü und Werkzeugleiste registriert")
