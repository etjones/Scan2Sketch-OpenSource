# Real scanner calibration — 2026-07-16

Two full-bed 1200-dpi scans of the same A4 graph-paper sheet were taken with
the sheet rotated by 180 degrees for the second scan.

Combined calibration:

- image size: 9920 × 14030 pixels
- effective resolution: 1199.687 dpi
- standard uncertainty from two-scan repeatability: 0.045 mm
- two-scan RMS disagreement: 0.090 mm
- two-scan p95 disagreement: 0.138 mm
- quality classification: high

The combined profile is installed only in the FreeCAD user-data directory.
No FreeCAD program files were changed.

## Real-part benchmark

The spatial map preserved valid topology but did not improve the known
caliper comparisons consistently:

- nut hole: 0.0400 mm error before, 0.0403 mm after
- washer hole: 0.0125 mm before, 0.0307 mm after
- washer outside diameter: 0.0224 mm before, 0.0667 mm after

The differences remain small, but demonstrate that material-edge selection,
shadows and caliper reference uncertainty dominate the scanner distortion for
these samples. Therefore the full local 2D correction is available as an
advanced option but is disabled by default. The calibrated uncertainty remains
useful for reporting and future controlled benchmarks.

All corrected samples produced valid FreeCAD sketches, pads and one solid.
