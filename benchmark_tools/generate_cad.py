"""Generate exact pilot STEP solids and vector references inside FreeCADCmd."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path

import FreeCAD as App
import Part


ROOT = Path(__file__).resolve().parents[1]


def regular_polygon(sides, radius, rotation_deg):
    rotation = math.radians(rotation_deg)
    return [
        (radius * math.cos(rotation + index * 2 * math.pi / sides),
         radius * math.sin(rotation + index * 2 * math.pi / sides))
        for index in range(sides)
    ]


def polygon_face(points):
    vectors = [App.Vector(x, y, 0) for x, y in points]
    vectors.append(vectors[0])
    return Part.Face(Part.makePolygon(vectors))


def rounded_rectangle(width, height, radius, depth):
    x0, y0 = -width / 2, -height / 2
    horizontal = Part.makeBox(width - 2 * radius, height, depth, App.Vector(x0 + radius, y0, 0))
    vertical = Part.makeBox(width, height - 2 * radius, depth, App.Vector(x0, y0 + radius, 0))
    shape = horizontal.fuse(vertical)
    for x in (x0 + radius, x0 + width - radius):
        for y in (y0 + radius, y0 + height - radius):
            shape = shape.fuse(Part.makeCylinder(radius, depth, App.Vector(x, y, 0)))
    return shape.removeSplitter()


def slot_solid(center, length, width, angle_deg, depth):
    radius = width / 2
    straight = max(0.0, length - width)
    shape = Part.makeBox(straight, width, depth, App.Vector(-straight / 2, -radius, 0))
    shape = shape.fuse(Part.makeCylinder(radius, depth, App.Vector(-straight / 2, 0, 0)))
    shape = shape.fuse(Part.makeCylinder(radius, depth, App.Vector(straight / 2, 0, 0)))
    shape.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), angle_deg)
    shape.translate(App.Vector(center[0], center[1], 0))
    return shape.removeSplitter()


def build_shape(spec):
    depth = float(spec["height_mm"])
    recipe = spec["recipe"]
    if recipe == "polygon":
        shape = polygon_face(spec["outer"]).extrude(App.Vector(0, 0, depth))
    elif recipe == "regular_polygon":
        points = regular_polygon(spec["sides"], spec["radius_mm"], spec["rotation_deg"])
        shape = polygon_face(points).extrude(App.Vector(0, 0, depth))
    elif recipe == "annulus":
        shape = Part.makeCylinder(spec["outer_radius_mm"], depth)
        shape = shape.cut(Part.makeCylinder(spec["inner_radius_mm"], depth))
    elif recipe == "rounded_rectangle":
        shape = rounded_rectangle(
            spec["width_mm"], spec["height_profile_mm"], spec["corner_radius_mm"], depth
        )
    elif recipe == "wrench":
        length = spec["length_mm"]
        shaft = spec["shaft_width_mm"]
        radius = spec["head_radius_mm"]
        shape = Part.makeBox(length - 2 * radius, shaft, depth, App.Vector(-length / 2 + radius, -shaft / 2, 0))
        for x in (-length / 2 + radius, length / 2 - radius):
            shape = shape.fuse(Part.makeCylinder(radius, depth, App.Vector(x, 0, 0)))
        jaw_width = spec["jaw_width_mm"]
        left_cut = Part.makeBox(radius * 2, jaw_width, depth + 2, App.Vector(-length / 2 - radius, -jaw_width / 2, -1))
        right_cut = Part.makeBox(radius * 2, jaw_width, depth + 2, App.Vector(length / 2 - radius, -jaw_width / 2, -1))
        shape = shape.cut(left_cut.fuse(right_cut))
    else:
        raise ValueError("Unsupported recipe: " + recipe)

    for hole in spec.get("holes", []):
        if hole["type"] == "circle":
            x, y = hole["center_mm"]
            cutter = Part.makeCylinder(hole["radius_mm"], depth + 2, App.Vector(x, y, -1))
        elif hole["type"] == "slot":
            cutter = slot_solid(
                hole["center_mm"], hole["length_mm"], hole["width_mm"],
                hole.get("angle_deg", 0.0), depth + 2,
            )
            cutter.translate(App.Vector(0, 0, -1))
        else:
            raise ValueError("Unsupported hole type: " + hole["type"])
        shape = shape.cut(cutter)
    shape = shape.removeSplitter()
    if not shape.isValid() or len(shape.Solids) != 1:
        raise RuntimeError(f"{spec['id']} did not produce one valid solid")
    return shape


def top_face(shape):
    horizontal = []
    for face in shape.Faces:
        center = face.CenterOfMass
        normal = face.normalAt(0, 0)
        if normal.z > 0.99:
            horizontal.append((center.z, face.Area, face))
    return max(horizontal, key=lambda item: (item[0], item[1]))[2]


def point(value):
    return [round(float(value.x), 12), round(float(value.y), 12)]


def edge_reference(edge):
    curve = edge.Curve
    first, last = edge.ParameterRange
    if edge.Orientation == "Reversed":
        first, last = last, first
    start, end = edge.valueAt(first), edge.valueAt(last)
    middle = edge.valueAt((first + last) / 2)
    name = type(curve).__name__
    base = {"start_mm": point(start), "end_mm": point(end)}
    if "Line" in name:
        return dict(base, type="line")
    if "Circle" in name:
        center = curve.Center
        span = abs(last - first)
        if edge.isClosed() or abs(span - 2 * math.pi) < 1e-7:
            return {
                "type": "circle", "center_mm": point(center),
                "radius_mm": round(float(curve.Radius), 12),
            }
        return dict(
            base, type="arc", center_mm=point(center),
            radius_mm=round(float(curve.Radius), 12), midpoint_mm=point(middle),
        )
    samples = [point(edge.valueAt(first + (last - first) * index / 32)) for index in range(33)]
    return dict(base, type="curve", curve_type=name, samples_mm=samples)


def wire_points(wire):
    points = []
    for edge in wire.OrderedEdges:
        segment = edge.discretize(Deflection=0.01)
        if edge.Orientation == "Reversed":
            segment.reverse()
        points.extend(point(item) for item in segment[:-1])
    return points


def signed_area(points):
    return 0.5 * sum(
        points[index][0] * points[(index + 1) % len(points)][1]
        - points[(index + 1) % len(points)][0] * points[index][1]
        for index in range(len(points))
    )


def reference_for(shape, spec):
    face = top_face(shape)
    loops = []
    for wire in face.Wires:
        samples = wire_points(wire)
        area = signed_area(samples)
        loops.append({
            "role": "outer" if abs(area) == max(abs(signed_area(wire_points(w))) for w in face.Wires) else "hole",
            "orientation": "ccw" if area > 0 else "cw",
            "signed_area_mm2": area,
            "primitives": [edge_reference(edge) for edge in wire.OrderedEdges],
        })
    bbox = shape.BoundBox
    symmetry_by_part = {
        "part_0001": ["mirror_x", "mirror_y", "rotation_180"],
        "part_0002": ["dihedral_3"], "part_0003": ["dihedral_6"],
        "part_0004": ["dihedral_8"], "part_0005": ["continuous_rotation"],
        "part_0006": ["mirror_x"], "part_0007": ["mirror_x", "mirror_y"],
        "part_0008": ["mirror_x", "mirror_y"],
        "part_0009": ["mirror_x", "mirror_y"], "part_0010": [],
    }
    return {
        "schema_version": "1.0",
        "units": "mm",
        "part_id": spec["id"],
        "projection_plane": "XY",
        "outer_loops": [item for item in loops if item["role"] == "outer"],
        "inner_loops": [item for item in loops if item["role"] == "hole"],
        "bounding_box_mm": {"min": [bbox.XMin, bbox.YMin], "max": [bbox.XMax, bbox.YMax]},
        "area_mm2": float(face.Area),
        "perimeter_mm": sum(float(wire.Length) for wire in face.Wires),
        "expected_topology": {"components": 1, "holes": len(face.Wires) - 1},
        "known_symmetries": symmetry_by_part.get(spec["id"], []),
        "recipe": spec,
    }


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(os.environ.get("SCAN2SKETCH_BENCHMARK_OUTPUT", ROOT / "build" / "benchmark-pilot")),
    )
    args, _unknown = parser.parse_known_args()
    specs_path = ROOT / "benchmark_tools" / "pilot_parts.json"
    collection = json.loads(specs_path.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    generated = []
    for spec in collection["parts"]:
        directory = args.output / "parts" / spec["id"]
        directory.mkdir(parents=True, exist_ok=True)
        shape = build_shape(spec)
        document = App.newDocument(spec["id"])
        feature = document.addObject("PartDesign::Feature", "SourcePart")
        feature.Label = spec["name"]
        feature.Shape = shape
        document.recompute()
        step_path = directory / "source.step"
        fcstd_path = directory / "source.FCStd"
        Part.export([feature], str(step_path))
        document.saveAs(str(fcstd_path))
        App.closeDocument(document.Name)
        reference = reference_for(shape, spec)
        reference["source_sha256"] = sha256(step_path)
        (directory / "reference_contour.json").write_text(
            json.dumps(reference, indent=2), encoding="utf-8"
        )
        ground_truth = {
            "part_id": spec["id"], "source_step": "source.step",
            "source_fcstd": "source.FCStd", "source_sha256": reference["source_sha256"],
            "height_mm": spec["height_mm"], "reference": "reference_contour.json",
            "cad_validation": {"is_valid": bool(shape.isValid()), "solid_count": len(shape.Solids)},
        }
        (directory / "ground_truth.json").write_text(
            json.dumps(ground_truth, indent=2), encoding="utf-8"
        )
        generated.append({"part_id": spec["id"], "name": spec["name"]})
    (args.output / "cad_manifest.json").write_text(
        json.dumps({"schema_version": "1.0", "parts": generated}, indent=2), encoding="utf-8"
    )
    print(json.dumps({"generated_parts": len(generated), "output": str(args.output)}))


if __name__ == "__main__":
    main()
