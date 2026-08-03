"""Rasterize exact CAD references and synthesize deterministic scanner images."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import platform

import cv2
import numpy as np
import PIL
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
GENERATOR_VERSION = "1.0"
CANVAS_MM = 100.0
INTERNAL_DPI = 2400


def sample_primitive(item):
    if item["type"] == "line":
        return [item["start_mm"], item["end_mm"]]
    if item["type"] == "circle":
        cx, cy = item["center_mm"]
        radius = item["radius_mm"]
        return [
            [cx + radius * math.cos(2 * math.pi * i / 720), cy + radius * math.sin(2 * math.pi * i / 720)]
            for i in range(720)
        ]
    if item["type"] == "arc":
        cx, cy = item["center_mm"]
        start = math.atan2(item["start_mm"][1] - cy, item["start_mm"][0] - cx)
        middle = math.atan2(item["midpoint_mm"][1] - cy, item["midpoint_mm"][0] - cx)
        end = math.atan2(item["end_mm"][1] - cy, item["end_mm"][0] - cx)
        ccw_span = (end - start) % (2 * math.pi)
        middle_span = (middle - start) % (2 * math.pi)
        span = ccw_span if middle_span <= ccw_span else ccw_span - 2 * math.pi
        steps = max(8, int(abs(span) * item["radius_mm"] * 20))
        return [
            [cx + item["radius_mm"] * math.cos(start + span * i / steps),
             cy + item["radius_mm"] * math.sin(start + span * i / steps)]
            for i in range(steps + 1)
        ]
    return item["samples_mm"]


def loop_points(loop):
    points = []
    for primitive in loop["primitives"]:
        sampled = sample_primitive(primitive)
        points.extend(sampled[:-1])
    return points


def transform_points(points, rotation_deg, translation_mm):
    angle = math.radians(rotation_deg)
    cosine, sine = math.cos(angle), math.sin(angle)
    tx, ty = translation_mm
    return [
        [x * cosine - y * sine + tx, x * sine + y * cosine + ty]
        for x, y in points
    ]


def pixels(points, dpi, canvas_mm):
    scale = dpi / 25.4
    center = canvas_mm * scale / 2
    return np.rint(
        [[center + x * scale, center - y * scale] for x, y in points]
    ).astype("int32")


def rasterize(reference, rotation_deg, translation_mm, target_dpi):
    supersampling = INTERNAL_DPI // target_dpi
    size_hi = round(CANVAS_MM * INTERNAL_DPI / 25.4)
    mask_hi = np.zeros((size_hi, size_hi), dtype="uint8")
    for loop in reference["outer_loops"]:
        contour = pixels(
            transform_points(loop_points(loop), rotation_deg, translation_mm),
            INTERNAL_DPI, CANVAS_MM,
        )
        cv2.fillPoly(mask_hi, [contour], 255)
    for loop in reference["inner_loops"]:
        contour = pixels(
            transform_points(loop_points(loop), rotation_deg, translation_mm),
            INTERNAL_DPI, CANVAS_MM,
        )
        cv2.fillPoly(mask_hi, [contour], 0)
    size = round(CANVAS_MM * target_dpi / 25.4)
    coverage = cv2.resize(mask_hi, (size, size), interpolation=cv2.INTER_AREA).astype("float32") / 255.0
    binary = np.where(coverage >= 0.5, 255, 0).astype("uint8")
    coverage16 = np.rint(coverage * 65535).astype("uint16")
    return binary, coverage, coverage16, supersampling


def composite(background, foreground, alpha):
    return np.clip(
        background.astype("float32") * (1.0 - alpha[..., None])
        + foreground.astype("float32") * alpha[..., None],
        0, 255,
    ).astype("uint8")


def scanner_background(shape, rng):
    height, width = shape
    x = np.linspace(-1, 1, width, dtype="float32")
    y = np.linspace(-1, 1, height, dtype="float32")[:, None]
    field = 238.0 + 7.0 * x[None, :] - 4.0 * y + 3.0 * np.sin(x[None, :] * 5.0)
    noise = rng.normal(0, 1.2, shape).astype("float32")
    gray = np.clip(field + noise, 0, 255).astype("uint8")
    return cv2.merge((gray, np.clip(gray + 2, 0, 255).astype("uint8"), gray))


def add_dust(image, rng, count):
    result = image.copy()
    height, width = image.shape[:2]
    for _ in range(count):
        center = (int(rng.integers(0, width)), int(rng.integers(0, height)))
        radius = int(rng.integers(1, max(2, width // 500)))
        colour = int(rng.integers(80, 210))
        cv2.circle(result, center, radius, (colour, colour, colour), -1, cv2.LINE_AA)
    return result


def save_rgba(path, colour, coverage):
    rgba = np.dstack((colour, np.rint(coverage * 255).astype("uint8")))
    cv2.imwrite(str(path), cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))


def sha256(path):
    digest = hashlib.sha256(path.read_bytes())
    return digest.hexdigest()


def generate_view(part_dir, reference, view_index, dpi, rotation_deg, translation_mm, seed):
    directory = part_dir / "views" / f"view_{view_index:03d}"
    directory.mkdir(parents=True, exist_ok=True)
    binary, coverage, coverage16, supersampling = rasterize(
        reference, rotation_deg, translation_mm, dpi
    )
    rng = np.random.default_rng(seed)
    shape = binary.shape
    material = np.empty((*shape, 3), dtype="uint8")
    material[:] = (48, 58, 68)
    vertical = np.linspace(18, -10, shape[0], dtype="float32")[:, None]
    material = np.clip(material.astype("float32") + vertical[..., None], 0, 255).astype("uint8")
    white = np.full((*shape, 3), 255, dtype="uint8")
    clean_rgb = composite(white, material, coverage)
    save_rgba(directory / "clean_rgba.png", material, coverage)
    cv2.imwrite(str(directory / "clean_rgb.png"), cv2.cvtColor(clean_rgb, cv2.COLOR_RGB2BGR))
    cv2.imwrite(str(directory / "ideal_binary_mask.png"), binary)
    Image.fromarray(coverage16).save(directory / "ideal_coverage_16bit.png")

    background = scanner_background(shape, rng)
    scanner_clean = composite(background, material, coverage)
    cv2.imwrite(str(directory / "scanner_clean.png"), cv2.cvtColor(scanner_clean, cv2.COLOR_RGB2BGR))

    shift = max(1, round(dpi / 120))
    shadow = cv2.warpAffine(
        coverage, np.float32([[1, 0, shift], [0, 1, shift]]),
        (shape[1], shape[0]), borderValue=0,
    )
    shadow = cv2.GaussianBlur(shadow, (0, 0), max(1.0, dpi / 180.0)) * 0.42
    shadowed_background = composite(background, np.zeros_like(background), shadow)
    scanner_shadow = composite(shadowed_background, material, coverage)
    cv2.imwrite(str(directory / "scanner_shadow.png"), cv2.cvtColor(scanner_shadow, cv2.COLOR_RGB2BGR))

    reflection_material = material.astype("float32")
    stripe = np.exp(-((np.linspace(-1, 1, shape[1]) - 0.2) / 0.13) ** 2) * 105
    reflection_material += stripe[None, :, None]
    reflection_material = np.clip(reflection_material, 0, 255).astype("uint8")
    scanner_reflection = composite(background, reflection_material, coverage)
    cv2.imwrite(str(directory / "scanner_reflection.png"), cv2.cvtColor(scanner_reflection, cv2.COLOR_RGB2BGR))

    scanner_blur = cv2.GaussianBlur(scanner_shadow, (0, 0), max(0.7, dpi / 500.0))
    cv2.imwrite(str(directory / "scanner_blur.png"), cv2.cvtColor(scanner_blur, cv2.COLOR_RGB2BGR))
    scanner_dust = add_dust(scanner_shadow, rng, max(12, shape[0] // 35))
    cv2.imwrite(str(directory / "scanner_dust.png"), cv2.cvtColor(scanner_dust, cv2.COLOR_RGB2BGR))

    metadata = {
        "schema_version": "1.0", "generator_version": GENERATOR_VERSION,
        "renderer": "Scan2Sketch deterministic raster pilot", "renderer_dependencies": {
            "python": platform.python_version(), "opencv": cv2.__version__,
            "numpy": np.__version__, "pillow": PIL.__version__,
        },
        "source_model": "../../source.step", "source_url": "scan2sketch://pilot/" + reference["part_id"],
        "source_license": "CC0-1.0", "source_sha256": reference["source_sha256"],
        "seed": seed, "width_px": shape[1], "height_px": shape[0], "dpi": dpi,
        "mm_per_pixel": 25.4 / dpi, "projection": "orthographic XY",
        "canvas_mm": [CANVAS_MM, CANVAS_MM], "rotation_deg": rotation_deg,
        "translation_mm": translation_mm, "supersampling_factor": supersampling,
        "internal_raster_dpi": INTERNAL_DPI,
        "background": {"base_gray": 238, "gradient": "deterministic field"},
        "lighting": {"model": "2D scanner simulation", "reflection_stripe_strength": 105},
        "shadow": {"offset_px": [shift, shift], "opacity": 0.42, "blur_sigma_px": max(1.0, dpi / 180.0)},
        "blur_psf": {"type": "gaussian", "sigma_px": max(0.7, dpi / 500.0)},
        "noise": {"background_gaussian_sigma": 1.2, "dust_seed": seed},
        "colour": {"space": "sRGB", "gamma": "implicit sRGB"},
        "augmentations": ["background-gradient", "shadow", "reflection", "blur", "dust"],
        "ground_truth_invariant": True,
    }
    (directory / "render_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return {"view": directory.name, "dpi": dpi, "rotation_deg": rotation_deg, "seed": seed}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "benchmark-pilot")
    args = parser.parse_args()
    parts_root = args.output / "parts"
    manifest_parts = []
    for part_index, part_dir in enumerate(sorted(parts_root.glob("part_*"))):
        reference = json.loads((part_dir / "reference_contour.json").read_text(encoding="utf-8"))
        views = [generate_view(part_dir, reference, 0, 300, 0.0, [0.0, 0.0], 1000 + part_index)]
        if part_dir.name == "part_0010":
            views.append(generate_view(part_dir, reference, 1, 600, 17.0, [1.5, -1.0], 2010))
            views.append(generate_view(part_dir, reference, 2, 1200, -23.0, [-1.0, 1.5], 3010))
        manifest_parts.append({"part_id": part_dir.name, "views": views})
    manifest = {
        "schema_version": "1.0", "dataset": "Scan2Sketch synthetic CAD pilot",
        "license": "CC0-1.0", "part_count": len(manifest_parts),
        "view_count": sum(len(item["views"]) for item in manifest_parts),
        "parts": manifest_parts,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"parts": manifest["part_count"], "views": manifest["view_count"]}))


if __name__ == "__main__":
    main()
