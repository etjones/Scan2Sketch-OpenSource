# 25-candidate precision campaign

Date: 2026-07-15

The requested optimization cycle was interpreted strictly: a candidate must be
run three times, all three canonical hashes must match, topology failures must
remain zero, point count may grow by no more than five percent, no tracked error
metric may regress, and at least one error metric must improve. A rejected
candidate does not count as an accepted pass.

## Result

Two 25-candidate campaigns were executed around the deployed 0.060 mm precision
tolerance. One varied the global simplification tolerance; the second varied
only the adaptive precision tolerance used for holes and almost-convex parts.

| Campaign | Candidates | Executions | Accepted |
| --- | ---: | ---: | ---: |
| Global tolerance | 25 | 75 | 0 |
| Adaptive precision | 25 | 75 | 0 |

In the global campaign, 13 candidates regressed one or more measurement metrics
and 12 exceeded the complexity guard. The adaptive campaign reached the same
conclusion. A separate half-pixel subpixel-contour experiment was also repeated
three times and rejected because mean boundary error increased from 0.012934 mm
to 0.015651 mm and area error increased from 0.12775% to 0.17255%.

The deployed incumbent therefore remains:

- mean boundary error: 0.012934 mm;
- RMS boundary error: 0.027331 mm;
- P95 boundary error: 0.062442 mm;
- maximum boundary error: 0.082903 mm;
- area error: 0.12775%;
- mean contour points: 70.67;
- topology failures: 0.

At 300 dpi one pixel is 0.08467 mm. The incumbent maximum error is already just
under one input pixel. Forcing 25 accepted parameter changes at this point would
require accepting regressions, exploding contour complexity, or overfitting the
few manually measured real parts. None of those outcomes is a valid product
improvement.

## Decision

Further fixed-parameter tuning is closed. The next legitimate optimization
stage must change the information or method: higher-resolution/coverage ground
truth, image-aware subpixel boundary estimation with uncertainty, or a trained
technical boundary model. Raw audit reports are stored under
`build/twenty-five-pass` and the campaign runner is
`benchmark_tools/run_iterative_precision_campaign.py`.
