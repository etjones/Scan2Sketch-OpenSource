# Five-pass optimization campaign — 2026-07-16

All real-scan measurements were repeated three times. Changes were retained
only when the result was deterministic and did not regress topology.

| Pass | Change | Verified result |
|---|---|---|
| 1 | Centre-perturbation stability for radial edge bands | 40–43% fewer hole candidates; best nut and washer measurements unchanged at 0.040 mm and 0.012 mm error |
| 2 | Globally coupled opposite rectangle sides | Real square error improved from 0.74/0.90 mm to 0.17/0.37 mm |
| 3 | Bounded Taubin-style segment smoothing | Wrench dimensions unchanged; smoothing no longer has the systematic inward pull of plain Laplacian smoothing |
| 4 | Component-wise measurement uncertainty | Pixel, edge localization, calibration, model choice and repeatability are reported separately and combined |
| 5 | Shared full-resolution image decode | Washer median runtime improved from 41.88 s to 40.33 s with identical geometry |

Verification:

- 102 Python/OpenCV/unit tests passed.
- FreeCAD 1.1.1 production suite passed for nut, washer, square and wrench.
- Every generated sketch and pad was valid and contained exactly one solid.
- Negative-mode XY growth remained approximately 0.40 mm for 0.20 mm
  allowance per side.

The next precision step is a two-dimensional scanner distortion calibration
and, after that, an optional 180-degree double-scan comparison for ambiguous
shadow/facet/material edge bands.
