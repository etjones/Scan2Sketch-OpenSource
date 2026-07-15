"""FreeCAD GUI entry point for the minimal Scan2Sketch workbench."""

import FreeCADGui as Gui
from scan2sketch.i18n import tr


class Scan2SketchWorkbench(Gui.Workbench):
    MenuText = "Scan2Sketch"
    # FreeCAD executes InitGui.py with separate global and local namespaces.
    # Imported names are therefore not visible while a class body is evaluated.
    ToolTip = "Scan2Sketch"

    def Initialize(self):
        from scan2sketch.commands import register_commands

        register_commands()
        self.appendToolbar("Scan2Sketch", ["Scan2Sketch_Start"])
        self.appendMenu("Scan2Sketch", ["Scan2Sketch_Start"])

    def GetClassName(self):
        return "Gui::PythonWorkbench"

    def Activated(self):
        from scan2sketch.ui.welcome import show_welcome_page

        show_welcome_page()


_workbench = Scan2SketchWorkbench()
_workbench.ToolTip = tr("workbench.tip")
Gui.addWorkbench(_workbench)
