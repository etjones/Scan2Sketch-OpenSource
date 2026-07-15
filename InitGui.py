"""FreeCAD GUI entry point for the minimal Scan2Sketch workbench."""

import FreeCADGui as Gui
from scan2sketch.i18n import tr


class Scan2SketchWorkbench(Gui.Workbench):
    MenuText = "Scan2Sketch"
    ToolTip = tr("workbench.tip")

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


Gui.addWorkbench(Scan2SketchWorkbench())
