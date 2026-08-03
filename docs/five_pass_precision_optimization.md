# Five-pass precision optimization

Date: 2026-07-15

The CAD-derived pilot benchmark was evaluated three times per candidate. A
candidate was accepted only when all three runs produced the same canonical
result, topology remained valid, and at least one boundary metric improved
without an unexplained regression. The 0.14 mm and 0.08 mm candidates were
rejected; they are retained under `build/five-pass` for auditability.

| Stage | Simplification | Mean boundary | RMS boundary | P95 boundary | Max boundary | Area error | Mean points | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Baseline | 0.20 mm | 0.01874 mm | 0.03541 mm | 0.07796 mm | 0.12094 mm | 0.1824% | 39.75 | baseline |
| Pass 1 | 0.18 mm | 0.01849 mm | 0.03453 mm | 0.07556 mm | 0.11496 mm | 0.2012% | 41.67 | accepted for lower boundary error |
| Pass 2 | 0.16 mm | 0.01510 mm | 0.02983 mm | 0.06632 mm | 0.10440 mm | 0.1652% | 44.00 | accepted |
| Pass 3 | 0.12 mm | 0.01469 mm | 0.02957 mm | 0.06491 mm | 0.10158 mm | 0.1374% | 46.83 | accepted |
| Pass 4 | 0.10 mm | 0.01350 mm | 0.02830 mm | 0.06350 mm | 0.09735 mm | 0.1246% | 49.83 | accepted |
| Pass 5 | 0.06 mm | 0.01293 mm | 0.02733 mm | 0.06244 mm | 0.08290 mm | 0.1277% | 70.67 | accepted, then scoped adaptively |
| Production adaptive | 0.06 mm for holes and almost-convex parts; conservative for concave parts | 0.01481 mm | 0.03006 mm | 0.06244 mm | 0.08714 mm | 0.1261% | 66.50 | deployed |

Compared with the baseline, the deployed adaptive configuration reduces mean
boundary error by 21.0%, P95 error by 19.9%, maximum error by 28.0%, and area
error by 30.9%. The global 0.06 mm candidate was not deployed unconditionally:
it produced 407 source points on the real wrench. The adaptive configuration
keeps that wrench at 116 source points and nine FreeCAD sketch geometries while
using the fine tolerance for the nut, washer and circular holes.

Real-scan reproducibility was checked with three complete neural analyses each:

* nut: identical geometry hashes, one centered circle hole;
* washer: identical geometry hashes, one mask-anchored circle hole and one
  reviewable outer-circle proposal;
* a circularity gate rejects the hex nut as an outer-circle proposal;
* all four production scans created valid Sketches and valid Pads in FreeCAD
  1.1.1, in original and negative modes;
* the 0.20 mm per-side offset measured 0.399999-0.402031 mm total width growth.

Raw reports are stored under `build/five-pass`. The benchmark runner is
`benchmark_tools/benchmark_geometry_precision.py`.
