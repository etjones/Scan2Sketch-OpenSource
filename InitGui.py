"""FreeCAD GUI entry point for the minimal Scan2Sketch workbench."""

import FreeCADGui as Gui
from scan2sketch.i18n import tr
from scan2sketch.diagnostics import configure_logging

configure_logging()


class Scan2SketchWorkbench(Gui.Workbench):
    MenuText = "Scan2Sketch"
    # FreeCAD executes InitGui.py with separate global and local namespaces.
    # Imported names are therefore not visible while a class body is evaluated.
    ToolTip = "Scan2Sketch"

    def Initialize(self):
        from scan2sketch.commands import register_commands

        register_commands()
        self.appendToolbar("Scan2Sketch", ["Scan2Sketch_Start"])
        self.appendMenu("Scan2Sketch", ["Scan2Sketch_Start", "Scan2Sketch_Diagnostics"])

    def GetClassName(self):
        return "Gui::PythonWorkbench"

    def Activated(self):
        # FreeCAD keeps the application in a guarded workbench-switch state
        # until this callback returns.  Opening a modal event loop here makes
        # a first-run dialog visible but unable to receive real mouse input.
        from PySide import QtCore
        from scan2sketch.ui.calibration_setup_dialog import show_calibration_setup

        QtCore.QTimer.singleShot(
            0,
            lambda: show_calibration_setup(Gui.getMainWindow()),
        )


_workbench = Scan2SketchWorkbench()
_workbench.ToolTip = tr("workbench.tip")
Gui.addWorkbench(_workbench)
