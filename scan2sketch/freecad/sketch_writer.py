"""Write neutral polygon loops as deliberately connected Sketcher geometry."""

from __future__ import annotations

from scan2sketch.core.models import (
    ArcSegmentMM,
    BSplineSegmentMM,
    ContourLoop,
    LineSegmentMM,
    ScanGeometry,
)
from scan2sketch.core.contour_vectorization import vectorize_geometry_for_sketch


def _endpoint_distance(first, second):
    return ((first.x - second.x) ** 2 + (first.y - second.y) ** 2) ** 0.5


def _add_coincident_only_if_separate(sketch, first_index, second_index, Sketcher):
    """Avoid invoking Sketcher's solver for already identical endpoints.

    FreeCAD 1.1 can move under-constrained arcs when redundant Coincident
    constraints are added to endpoints that already share the exact numeric
    coordinate.  This used to change the accepted preview during export.
    """
    first = sketch.Geometry[first_index].EndPoint
    second = sketch.Geometry[second_index].StartPoint
    if _endpoint_distance(first, second) > 1e-7:
        sketch.addConstraint(
            Sketcher.Constraint("Coincident", first_index, 2, second_index, 1)
        )


def create_polygon_sketch(document, body, loop: ContourLoop, name: str = "ScanSketch"):
    import FreeCAD as App
    import Part
    import Sketcher

    points = loop.normalized_points()
    if len(points) < 3 or not loop.closed:
        raise ValueError("Nur geschlossene Konturen mit mindestens drei Punkten sind zulässig.")
    document.openTransaction("Scan2Sketch: Skizze erzeugen")
    try:
        sketch = document.addObject("Sketcher::SketchObject", name)
        body.addObject(sketch)
        for index, start in enumerate(points):
            end = points[(index + 1) % len(points)]
            sketch.addGeometry(
                Part.LineSegment(App.Vector(start.x_mm, start.y_mm, 0), App.Vector(end.x_mm, end.y_mm, 0)),
                False,
            )
        # Endpoints already share identical numeric coordinates. Explicit constraints
        # preserve topology when users later edit the sketch.
        for index in range(len(points)):
            _add_coincident_only_if_separate(
                sketch, index, (index + 1) % len(points), Sketcher
            )
        document.recompute()
        document.commitTransaction()
        return sketch
    except Exception:
        document.abortTransaction()
        raise


def create_scan_sketch(document, body, geometry: ScanGeometry, name: str = "ScanSketch"):
    """Create one sketch containing outer polygon loops and true circles."""
    import FreeCAD as App
    import Part
    import Sketcher

    geometry = vectorize_geometry_for_sketch(geometry)
    if (
        not geometry.outer_loops
        and not geometry.segment_loops
        and not any(not circle.is_hole for circle in geometry.circles)
    ):
        raise ValueError("Mindestens eine Außen- oder Segmentkontur ist erforderlich.")
    document.openTransaction("Scan2Sketch: Geometrie erzeugen")
    try:
        sketch = document.addObject("Sketcher::SketchObject", name)
        body.addObject(sketch)
        export_checks = []
        for loop in geometry.outer_loops + geometry.inner_loops:
            points = loop.normalized_points()
            if len(points) < 3 or not loop.closed:
                raise ValueError("Nur geschlossene Konturen mit mindestens drei Punkten sind zulässig.")
            first_index = sketch.GeometryCount
            for index, start in enumerate(points):
                end = points[(index + 1) % len(points)]
                geometry_index = sketch.addGeometry(
                    Part.LineSegment(
                        App.Vector(start.x_mm, start.y_mm, 0),
                        App.Vector(end.x_mm, end.y_mm, 0),
                    ),
                    False,
                )
                export_checks.append((geometry_index, (start, end)))
            for index in range(len(points)):
                _add_coincident_only_if_separate(
                    sketch,
                    first_index + index,
                    first_index + (index + 1) % len(points),
                    Sketcher,
                )
        for circle in geometry.circles:
            if circle.radius_mm <= 0:
                raise ValueError("Ein Kreisradius muss größer als 0 mm sein.")
            geometry_index = sketch.addGeometry(
                Part.Circle(
                    App.Vector(circle.center.x_mm, circle.center.y_mm, 0),
                    App.Vector(0, 0, 1),
                    circle.radius_mm,
                ),
                False,
            )
            export_checks.append((geometry_index, (
                type(circle.center)(circle.center.x_mm + circle.radius_mm,
                                    circle.center.y_mm),
                type(circle.center)(circle.center.x_mm,
                                    circle.center.y_mm + circle.radius_mm),
            )))
        for loop in geometry.segment_loops:
            if not loop.segments or not loop.closed:
                raise ValueError("Segment-Loops müssen geschlossen und nicht leer sein.")
            geometry_indices = []
            endpoint_capable = []
            for segment in loop.segments:
                if isinstance(segment, LineSegmentMM):
                    index = sketch.addGeometry(
                        Part.LineSegment(
                            App.Vector(segment.start.x_mm, segment.start.y_mm, 0),
                            App.Vector(segment.end.x_mm, segment.end.y_mm, 0),
                        ),
                        False,
                    )
                    endpoint_capable.append(True)
                    check_points = (segment.start, segment.end)
                elif isinstance(segment, ArcSegmentMM):
                    index = sketch.addGeometry(
                        Part.Arc(
                            App.Vector(segment.start.x_mm, segment.start.y_mm, 0),
                            App.Vector(segment.midpoint.x_mm, segment.midpoint.y_mm, 0),
                            App.Vector(segment.end.x_mm, segment.end.y_mm, 0),
                        ),
                        False,
                    )
                    endpoint_capable.append(True)
                    check_points = (segment.start, segment.midpoint, segment.end)
                elif isinstance(segment, BSplineSegmentMM):
                    if len(segment.interpolation_points) < 3:
                        raise ValueError("Eine B-Spline benötigt mindestens drei Stützpunkte.")
                    spline_points = list(segment.interpolation_points)
                    curve = Part.BSplineCurve()
                    interpolation = {
                        "Points": [
                            App.Vector(point.x_mm, point.y_mm, 0)
                            for point in spline_points
                        ],
                        "PeriodicFlag": segment.periodic,
                    }
                    # Forced endpoint derivatives can create tiny curvature
                    # extrema on long scan contours.  They are visually hard
                    # to spot, but make later OCC fillets fail.
                    if (
                        len(spline_points) <= 6
                        and not segment.periodic
                        and segment.initial_tangent is not None
                        and segment.final_tangent is not None
                    ):
                        interpolation.update({
                            "InitialTangent": App.Vector(
                                segment.initial_tangent.x_mm,
                                segment.initial_tangent.y_mm,
                                0,
                            ),
                            "FinalTangent": App.Vector(
                                segment.final_tangent.x_mm,
                                segment.final_tangent.y_mm,
                                0,
                            ),
                        })
                    curve.interpolate(**interpolation)
                    index = sketch.addGeometry(curve, False)
                    endpoint_capable.append(not segment.periodic)
                    check_points = tuple(segment.interpolation_points)
                else:
                    raise TypeError(f"Nicht unterstützter Segmenttyp: {type(segment).__name__}")
                geometry_indices.append(index)
                export_checks.append((index, check_points))
            if len(geometry_indices) > 1:
                for position, current in enumerate(geometry_indices):
                    next_position = (position + 1) % len(geometry_indices)
                    if endpoint_capable[position] and endpoint_capable[next_position]:
                        _add_coincident_only_if_separate(
                            sketch, current, geometry_indices[next_position], Sketcher
                        )
        document.recompute()
        # Hard export gate: the Sketcher solver must not silently alter the
        # exact contour that was shown in green and accepted by the user.
        for geometry_index, expected_points in export_checks:
            shape = sketch.Geometry[geometry_index].toShape()
            for expected in expected_points:
                distance = Part.Vertex(App.Vector(
                    expected.x_mm, expected.y_mm, 0
                )).distToShape(shape)[0]
                if distance > 1e-5:
                    raise RuntimeError(
                        "FreeCAD hat die bestätigte Kontur beim Schreiben verändert "
                        f"(Geometrie {geometry_index}, Abweichung {distance:.6f} mm)."
                    )
        expected_wire_count = (
            len(geometry.outer_loops) + len(geometry.inner_loops)
            + len(geometry.circles) + len(geometry.segment_loops)
        )
        if len(sketch.Shape.Wires) != expected_wire_count:
            raise RuntimeError(
                "Die erzeugte Skizze besitzt nicht die erwartete Anzahl "
                f"geschlossener Konturen ({len(sketch.Shape.Wires)} statt {expected_wire_count})."
            )
        if any(not wire.isClosed() for wire in sketch.Shape.Wires):
            raise RuntimeError("FreeCAD hat mindestens eine offene Kontur erzeugt.")
        document.commitTransaction()
        return sketch
    except Exception:
        document.abortTransaction()
        raise
