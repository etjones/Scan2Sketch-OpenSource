"""Document and Body selection kept separate from image processing and Qt."""

from __future__ import annotations


def active_or_new_document():
    import FreeCAD as App

    return App.ActiveDocument or App.newDocument("Scan2Sketch")


def selected_or_single_body(document):
    """Return a selected Body, or the document's only Body, without guessing."""
    try:
        import FreeCADGui as Gui

        for selected in Gui.Selection.getSelection():
            if getattr(selected, "TypeId", "") == "PartDesign::Body":
                return selected
    except ImportError:
        pass
    bodies = document.findObjects("PartDesign::Body")
    return bodies[0] if len(bodies) == 1 else None


def create_body(document, name: str = "ScanBody"):
    document.openTransaction("Scan2Sketch: Body erzeugen")
    try:
        body = document.addObject("PartDesign::Body", name)
        document.recompute()
        document.commitTransaction()
        return body
    except Exception:
        document.abortTransaction()
        raise
