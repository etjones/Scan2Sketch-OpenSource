# Material-edge metrology architecture

## Why segmentation is not the measurement

OpenCV, SAM and Light HQ-SAM identify the selected object, holes and an
approximate boundary. Their fused mask is a topology/ROI prior. A majority vote
cannot decide whether a visible parallel band is material, a bevel, reflection
or scanner shadow, so it must not become an unquestioned CAD measurement.

## Implemented foundation

`scan2sketch/core/material_edge_optimizer.py` now provides a FreeCAD- and
model-independent measurement layer:

- all search distances and smoothing scales are expressed in millimetres;
- original linear-light RGB pixels are sampled along inward normal profiles;
- several physical scales produce multiple candidate bands;
- every candidate records contrast, scale support, score and uncertainty;
- rectangle-like objects fit four complete sides and intersect the globally
  consistent lines instead of tracing local texture;
- integer masks are only previews; continuous corner coordinates retain the
  subpixel result;
- non-rectangular objects are explicitly rejected instead of being silently
  forced into a rectangle.

The triple hybrid records the measurement report in its diagnostics. Automatic
replacement remains disabled by default and requires
`SCAN2SKETCH_EXPERIMENTAL_MATERIAL_EDGE=1`, because the first real 1200-dpi
square benchmark improved both dimensions in one isolated run but regressed one
side in the complete production run. This is a deliberate benchmark gate, not
an unfinished installation dependency.

## Next acceptance gates

1. Optimise line-band classification on at least three repeated scans and two
   rotations; accept only if every reported physical dimension improves.
2. Add the equivalent joint radial optimiser for outer circles and holes.
3. Add cyclic dynamic programming for genuinely free contours.
4. Calibrate scanner scale and two-dimensional distortion independently of DPI.
5. Report localization, calibration and model-choice uncertainty separately.
6. Offer an optional 180-degree paired scan when competing bands cannot be
   distinguished from one image.

CPU performs deterministic metrology. Neural inference uses CPU by default and
can use CUDA automatically when the isolated PyTorch runtime supports it. No
FreeCAD system files or global Python packages are changed.

## July 2026 radial and smoothing result

The first global radial implementation samples 720 normal profiles and retains
up to five scale-stable concentric bands. On the real 1200-dpi scans it exposed
the following manually selectable candidates:

- nut hole: 4.260 mm versus 4.3 mm caliper reference;
- washer hole: 13.212 mm versus 13.2 mm caliper reference.

The strongest visible band is not always the functional edge, so these values
remain alternatives in the correction UI rather than automatic replacements.

The old full-resolution Hough proposal was redundantly executed in both neural
backends and the final hybrid. SAM and HQ-SAM now skip circle measurement; one
full-resolution Hough proposal remains in the deterministic stage. With CUDA on
the GTX 1080 Ti, the real washer run fell from about 100.5 seconds to 39.8
seconds while preserving the more accurate full-resolution candidate set.

Organic smoothing now uses a bounded Taubin-style pass plus area compensation.
On the real wrench contour it reduced the roughness metric from 0.7483 to
0.6070 (about 18.9 percent) while changing enclosed area by only 0.000067
percent. Protected corners and the user-selected 0.25 mm displacement bound
remained intact.
