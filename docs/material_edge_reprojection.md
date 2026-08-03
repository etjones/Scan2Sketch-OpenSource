# Material-edge reprojection

Date: 2026-07-15

The triple-hybrid mask now receives a final, deterministic image-space check
for circular material boundaries. Scanner shadows, bevels and polished surfaces
often create two concentric edges. The final rule preserves material:

- an outside circle may move only to a supported outer edge;
- a hole may move only to a supported inner edge;
- the trusted circle centre remains fixed;
- a hole adjustment above 0.25 mm is reported as ambiguous and is not applied
  automatically;
- an outside adjustment above 0.50 mm is likewise rejected.

This is deliberately not a learned correction and does not infer an invisible
thread root or lower edge from the top scan.

## Real reference result

The manually measured washer outer diameter is 24.00 mm. Before reprojection,
the reviewable outer-circle proposal measured 23.468 mm (absolute difference
0.532 mm). The supported material-envelope candidate measures 24.158 mm
(absolute difference 0.158 mm), reducing this real-reference difference by
about 70 percent.

The washer hole contains two plausible concentric image edges. The extreme
material-envelope candidate would require a 0.396 mm radius change, so it is
not applied automatically. The existing 13.544 mm result remains reviewable
against the 13.20 mm caliper measurement. The nut hole is also left unchanged:
its candidate would enlarge a hole and therefore violates the material-
preservation rule.

## Verification

- 24 OpenCV/fusion/regularization tests pass.
- The CAD-derived geometry benchmark is three-run reproducible, with zero
  topology failures and unchanged 0.082903 mm mean maximum boundary error.
- FreeCAD 1.1.1 production validation passes for nut, washer, square and wrench,
  in original and negative modes.
- Every generated Sketch and Pad is valid and contains one solid.
- The slowest full analysis is 19.58 seconds, below the 30-second ceiling.

FreeCADCmd emitted its existing user/system configuration warnings after the
successful test result. No FreeCAD configuration or installation file was
modified.
