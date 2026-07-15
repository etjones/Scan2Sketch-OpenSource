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
            sketch.addConstraint(Sketcher.Constraint("Coincident", index, 2, (index + 1) % len(points), 1))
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
        for loop in geometry.outer_loops + geometry.inner_loops:
            points = loop.normalized_points()
            if len(points) < 3 or not loop.closed:
                raise ValueError("Nur geschlossene Konturen mit mindestens drei Punkten sind zulässig.")
            first_index = sketch.GeometryCount
            for index, start in enumerate(points):
                end = points[(index + 1) % len(points)]
                sketch.addGeometry(
                    Part.LineSegment(
                        App.Vector(start.x_mm, start.y_mm, 0),
                        App.Vector(end.x_mm, end.y_mm, 0),
                    ),
                    False,
                )
            for index in range(len(points)):
                sketch.addConstraint(
                    Sketcher.Constraint(
                        "Coincident",
                        first_index + index,
                        2,
                        first_index + (index + 1) % len(points),
                        1,
                    )
                )
        for circle in geometry.circles:
            if circle.radius_mm <= 0:
                raise ValueError("Ein Kreisradius muss größer als 0 mm sein.")
            sketch.addGeometry(
                Part.Circle(
                    App.Vector(circle.center.x_mm, circle.center.y_mm, 0),
                    App.Vector(0, 0, 1),
                    circle.radius_mm,
                ),
                False,
            )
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
                elif isinstance(segment, BSplineSegmentMM):
                    if len(segment.interpolation_points) < 3:
                        raise ValueError("Eine B-Spline benötigt mindestens drei Stützpunkte.")
                    curve = Part.BSplineCurve()
                    curve.interpolate(
                        [
                            App.Vector(point.x_mm, point.y_mm, 0)
                            for point in segment.interpolation_points
                        ],
                        PeriodicFlag=segment.periodic,
                    )
                    index = sketch.addGeometry(curve, False)
                    endpoint_capable.append(not segment.periodic)
                else:
                    raise TypeError(f"Nicht unterstützter Segmenttyp: {type(segment).__name__}")
                geometry_indices.append(index)
            if len(geometry_indices) > 1:
                for position, current in enumerate(geometry_indices):
                    next_position = (position + 1) % len(geometry_indices)
                    if endpoint_capable[position] and endpoint_capable[next_position]:
                        sketch.addConstraint(
                            Sketcher.Constraint(
                                "Coincident", current, 2, geometry_indices[next_position], 1
                            )
                        )
        document.recompute()
        document.commitTransaction()
        return sketch
    except Exception:
        document.abortTransaction()
        raise
