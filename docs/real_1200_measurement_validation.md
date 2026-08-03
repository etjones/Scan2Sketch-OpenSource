# Real 1200 dpi measurement validation

Date: 2026-07-16

The current production output was compared with the user's manual caliper
measurements. The PNG metadata scale of 1199.9976 dpi was used without fitting
the scale to the caliper values.

| Part / measurement | Caliper | Scan2Sketch | Absolute difference |
| --- | ---: | ---: | ---: |
| Nut, width across flats | 7.80 mm | 7.98 mm | 0.18 mm |
| Washer, outside diameter | 24.00 mm | 23.83 mm | 0.17 mm |
| Square, short side | 25.70 mm | 26.44 mm | 0.74 mm |
| Square, long side | 25.85 mm | 26.75 mm | 0.90 mm |

The current visible hole-edge candidates are deliberately not scored as the
functional hole dimensions:

- nut: 5.21, 6.12 and 7.18 mm visible edges versus about 4.30 mm minimum
  caliper opening;
- washer: 14.93, 16.33 and 19.16 mm visible edges versus 13.20 mm caliper
  opening.

Those discrepancies are not pixel-resolution errors. The scan sees upper
chamfers, thread entrances, reflections and shadows rather than necessarily
the hidden minimum opening. The UI therefore requires explicit selection and
must not label an ambiguous visible edge as a measured functional bore.

## Interpretation

- The 1200 dpi scale metadata is correct and reproducible.
- Nut and washer outside dimensions are within about 0.2 mm in this run.
- The square is still expanded by a shadow/material-boundary selection error;
  increasing DPI alone did not solve it.
- Release claims must distinguish visible scan contour accuracy from hidden
  functional dimensions.
