# Scan2Sketch synthetic CAD benchmark

## Scope

The pilot contains ten original, flat parametric mechanical parts and twelve
orthographic views. It is generated outside the production add-on. The immutable
continuous reference is extracted from FreeCAD/OpenCascade edges in millimetres;
PNG masks are derived products rather than the geometric authority.

The generated pilot lives under `build/benchmark-pilot` and is intentionally not
tracked by Git because it is about 150 MB. Reproduction scripts and part recipes
are tracked in `benchmark_tools`.

## Reproduction

FreeCAD 1.1.1 on Windows currently needs a clean temporary configuration and its
console accepts the generator through stdin:

```powershell
"p=r'benchmark_tools/generate_cad.py'; exec(compile(open(p,encoding='utf-8').read(),p,'exec'),{'__file__':p,'__name__':'__main__'})`nexit()" |
  & 'C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe' -c -u build/benchmark-user.cfg -s build/benchmark-system.cfg
& .venv-opencv/Scripts/python.exe benchmark_tools/generate_images.py
& .venv-opencv/Scripts/python.exe benchmark_tools/validate_pilot.py
& .venv-opencv/Scripts/python.exe benchmark_tools/make_overview.py
```

The seed, CAD hash, dimensions, DPI, physical transform, internal raster DPI,
supersampling factor, background, shadow, blur, noise and colour parameters are
stored in every `render_metadata.json`.

## Data format

`manifest.json` indexes parts and views. Each part contains:

* `source.step` and `source.FCStd` exact solids;
* `reference_contour.json` with oriented outer/inner loops, exact line, circle and
  arc primitives, bounding box, area, perimeter and topology;
* `ground_truth.json` with source hash and dimensional references;
* one or more `views/view_NNN` directories.

Each view contains clean RGBA/RGB, an exact hard binary mask, 16-bit fractional
coverage, and clean/shadow/reflection/blur/dust scanner simulations. Continuous
geometry plus the orthographic transform remains authoritative near subpixel
features.

The pilot rasterizes at a constant internal 2400 dpi. Therefore 300, 600 and
1200 dpi outputs use 8x, 4x and 2x supersampling respectively. The full benchmark
should add tiled 8x coverage at 1200/2400 dpi for critical microfeature crops.

## Pilot classes

Rectangle, triangle, hexagon, octagon, washer, three-hole rounded plate, slot
plate, concave bracket, open-ended wrench plate and a near-resolution-limit
coupon are included. The full 50-100-part version should add true ellipses,
B-spline profiles, tangent arc chains, multiple separate objects and additional
material appearances.

## Evaluation

`scan2sketch.benchmark.metrics.compare_masks` reports IoU, Dice, one-pixel boundary
precision/recall, symmetric mean/RMS/p95/max/Hausdorff errors in millimetres,
area/perimeter error and component/hole deltas. `benchmark_tools/evaluate_masks.py`
evaluates any backend that writes `mask.png` in the mirrored dataset structure.

CAD-stage expansion still required: primitive centre/radius/angle errors, vector
reprojection, element count, valid FreeCAD wire/face and optional pad. Those must
be evaluated after a common deterministic boundary refinement so segmentation
and vectorization errors remain distinguishable.

## First model comparison

Ten 300-dpi shadow variants were tested with one identical positive point chosen
from the maximum interior distance of the ideal mask. These are raw promptable
segmentation results, before Scan2Sketch boundary refinement:

| Model | Mean CPU time | Mean IoU | Mean boundary p95 | Topology failures |
| --- | ---: | ---: | ---: | ---: |
| SAM ViT-B | 5.31 s | 0.9497 | 5.52 mm | 5 / 10 |
| Light HQ-SAM TinyViT | 0.78 s | 0.9625 | 4.42 mm | 4 / 10 |

The large mean p95 values are caused by missing holes/slots, not ordinary outer
edge drift. For example, Light HQ-SAM retained the washer hole while SAM ViT-B
filled it, but both models filled all three holes in the rounded plate. On simple
outer silhouettes SAM ViT-B was often slightly closer (commonly 0.085 mm p95),
while Light HQ-SAM was much faster. This proves that topology-aware prompting and
the specialized boundary model matter more than selecting by IoU alone.

## License and source decisions

Pilot recipes and generated shapes are original Scan2Sketch fixtures and marked
CC0-1.0 for dataset reuse, subject to maintainer release approval. Generator code
follows the repository license.

* NIST: preferred external source. NIST explicitly permits unrestricted use of
  its test cases, CAD models and STEP files and requests acknowledgement.
* ABC: useful for research selection, but model copyrights stay with individual
  Onshape creators. The repository's MIT license does not automatically license
  every CAD model for redistribution. Do not bundle selected models without
  per-model provenance review.
* MCB: aggregates TraceParts, 3D Warehouse and GrabCAD. No uniform redistribution
  permission is stated on the project page. Use only after file-level provenance
  and license review; do not include it in the public pilot.
* BlenderProc: GPL-3.0 and capable of RGB/depth/segmentation rendering. Keep it as
  an optional separate renderer. It must not define the measurement ground truth;
  OpenCascade vector projection remains authoritative.
