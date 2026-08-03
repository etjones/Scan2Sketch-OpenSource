"""Safe PartDesign Pad creation that never discards an existing valid sketch."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PadResult:
    pad: object | None
    succeeded: bool
    message: str


def create_pad(document, body, sketch, height_mm: float, name: str = "ScanPad") -> PadResult:
    """Create a real parametric ``PartDesign::Pad`` in its own transaction.

    The sketch must already belong to a committed transaction. On any failure
    only this transaction is aborted, so the valid sketch remains in the model.
    """
    if height_mm <= 0:
        return PadResult(None, False, "Die Pad-Höhe muss größer als 0 mm sein.")
    document.openTransaction("Scan2Sketch: Aufpolstern")
    try:
        pad = document.addObject("PartDesign::Pad", name)
        pad.Profile = sketch
        pad.Length = float(height_mm)
        pad.Length2 = float(height_mm)
        pad.Type = 0
        pad.Reversed = False
        if "Refine" in pad.PropertiesList:
            pad.Refine = True
        body.addObject(pad)
        document.recompute()
        if pad.Shape.isNull():
            raise RuntimeError("FreeCAD hat für den Pad keine Form erzeugt.")
        if not pad.Shape.isValid():
            raise RuntimeError("Die von FreeCAD erzeugte Pad-Form ist ungültig.")
        if len(pad.Shape.Solids) != 1:
            raise RuntimeError(
                f"Erwartet wurde ein Solid, erzeugt wurden {len(pad.Shape.Solids)}."
            )
        document.commitTransaction()
        return PadResult(pad, True, f"Pad mit {height_mm:.3f} mm Höhe erfolgreich erzeugt.")
    except Exception as exc:
        document.abortTransaction()
        document.recompute()
        return PadResult(
            None,
            False,
            "Die Skizze bleibt erhalten; automatisches Aufpolstern ist fehlgeschlagen: "
            + str(exc),
        )
