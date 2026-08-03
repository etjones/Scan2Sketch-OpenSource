# Early full-scan ROI pipeline (2026-07-16)

The production helper now separates object localization from dimensional
analysis:

1. Load the lossless full scan once.
2. Locate the relevant component on a preview capped at 2200 pixels.
3. Build an envelope from compatible segmentation strategies.
4. Add at least 8 mm and 12% proportional safety margin.
5. Run OpenCV, SAM, Light HQ-SAM, and material-edge metrology only on the
   unchanged full-resolution pixels inside that ROI.
6. Expand and repeat once if the result approaches the ROI safety border.
7. Translate all contours, circles, proposals, diagnostic overlays, clicks,
   and mask edits back to full-image coordinates.

The preview is never used for dimensional measurement.

## Measured full A4 1200-dpi runs

| Scan | Previous full-image time | Early-ROI time | Result |
|---|---:|---:|---|
| Nut | 166–177 s | 14.6 s | Valid sketch/pad |
| Wrench | 253 s | 53.8 s | Valid sketch/pad |

The wrench ROI was deliberately enlarged because a narrow saturation component
described only part of the tool. The final multi-strategy envelope retained the
full silhouette.

Compared with the preceding wrench reference run:

- width difference: approximately 0.071 mm
- length difference: approximately 0.052 mm

These differences include the fact that the older comparison geometry had the
optional scanner distortion profile applied. The profile remains disabled by
default.

## Verification

- 123 Python tests passed.
- Empty stability candidates no longer crash boundary comparison.
- Unicode input paths are recovered and passed through an ASCII-safe temporary
  link on Windows.
- Real nut and wrench ROI results created valid FreeCAD sketches, pads, and one
  solid each.
