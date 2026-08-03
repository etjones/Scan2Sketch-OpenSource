# Ten-task pre-calibration campaign

Completed while waiting for the real A4 millimetre-paper scan:

1. Persistent scanner profiles can be loaded and applied to neutral geometry.
2. The start dialog shows whether the local profile is available and lets the
   user disable it.
3. A second scan rotated by 180 degrees can be selected.
4. Double-scan review uses green for stable edges, yellow for possible edges
   and red for disagreement.
5. Segment alternatives receive recommendations without silent acceptance.
6. Ordered partial circles can be fitted as true mathematical arcs.
7. The final success message includes the estimated 95% uncertainty.
8. The real 1200-dpi washer run was profiled. Hough downsampling was rejected
   because it reduced runtime but increased the best hole error from 0.012 mm
   to more than 0.21 mm.
9. CPU, CUDA and copied user-add-on layouts were validated.
10. 110 automated tests, both UI smoke tests and the complete FreeCAD 1.1.1
    production suite passed.

The distortion profile is applied only when the calibration image and object
scan have identical pixel dimensions. A mismatch is reported and never
silently rescaled.
