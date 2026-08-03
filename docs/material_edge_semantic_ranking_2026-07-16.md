# Semantic material-edge ranking (2026-07-16)

## Problem

The radial optimizer already detected the useful material edge, but the
automatic recommendation often preferred a stronger chamfer, thread entrance,
reflection, or shadow band.

## Change

Each radial edge candidate now records:

- transition width in millimetres
- sustained contrast behind the edge
- uniformity on both sides
- gradient-polarity confidence
- multi-scale and centre-stability support
- a fitted localization uncertainty

Candidate ranking uses these material-transition features. Absolute gradient
strength is only a weak signal. Ambiguous candidates remain visible and require
explicit user confirmation.

## Real 1200-dpi benchmark

The local scanner-distortion map remains disabled by default because the
available physical references do not yet prove that it improves dimensions.
Using nominal 1200 dpi, the recommended candidates were:

| Measurement | Recommendation | Caliper reference | Absolute difference |
|---|---:|---:|---:|
| Nut hole | 4.260 mm | 4.300 mm | 0.040 mm |
| Washer hole | 13.212 mm | 13.200 mm | 0.012 mm |
| Washer outer diameter | 24.022 mm | 24.000 mm | 0.022 mm |

These values are validation observations, not a general accuracy guarantee.

## Verification

- 116 Python tests passed.
- Start and correction dialogs passed offscreen FreeCAD 1.1.1 smoke tests.
- Nut, washer, square, and wrench produced valid sketches and pads.
- Every tested pad contained exactly one valid solid.
- The development add-on link was refreshed in the FreeCAD user add-on folder.
