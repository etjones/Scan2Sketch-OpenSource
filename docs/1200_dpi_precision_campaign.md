# 1200 dpi precision campaign

Date: 2026-07-15

The four new NAPS2 scans are 9920 x 14030 pixels and contain PNG metadata of
1199.9976 dpi. Tests used `Calibration.from_dpi(1200.0)`, i.e. 0.0211667 mm per
pixel. The source scans were not modified; lossless object ROIs under
`build/real-1200-roi` only avoid processing the empty scanner bed repeatedly.

## Five accepted CAD precision passes

Each stage was repeated three times. All three canonical hashes matched, and
no component or hole topology changed. Metrics use CAD-derived 1200 dpi masks,
not an estimated segmentation as ground truth.

| Stage | Tolerance | Mean edge error | RMS | P95 | Maximum | Area error | Mean points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 0.200 mm | 0.02023 mm | 0.03740 mm | 0.08890 mm | 0.19877 mm | 0.08274% | 67 |
| Pass 1 | 0.160 mm | 0.01610 mm | 0.02751 mm | 0.05927 mm | 0.15227 mm | 0.05129% | 73 |
| Pass 2 | 0.140 mm | 0.01410 mm | 0.02235 mm | 0.04650 mm | 0.11853 mm | 0.03295% | 76 |
| Pass 3 | 0.045 mm | 0.00893 mm | 0.01413 mm | 0.02117 mm | 0.04233 mm | 0.02939% | 130 |
| Pass 4 | 0.040 mm | 0.00859 mm | 0.01380 mm | 0.02117 mm | 0.04233 mm | 0.02515% | 138 |
| Pass 5 | 0.030 mm | 0.00839 mm | 0.01358 mm | 0.02117 mm | 0.04233 mm | 0.02357% | 155 |

Relative to the 0.20 mm baseline, pass 5 lowers mean edge error by 58.5%, RMS
error by 63.7%, P95 error by 76.2%, maximum error by 78.7%, and area error by
71.5%. Production applies 0.03 mm only to holes and almost-convex technical
loops. Concave/organic loops retain the normal simplification tolerance so a
wrench does not become a pixel-by-pixel Sketch.

## Real scans and FreeCAD

The triple hybrid now contributes a full-resolution deterministic edge pass
alongside SAM ViT-B and Light HQ-SAM. All four 1200 dpi results passed neutral
geometry validation, then created valid FreeCAD 1.1.1 Sketches, valid Pads and
one solid each. The test files and summary are under `build/real-1200-freecad`.

The complete real runs took approximately 9 s (nut), 105 s (washer), 23 s
(square) and 45 s (wrench) on this machine. The washer is the present
performance outlier; this campaign intentionally did not reject it on time.

## Measurement limitation visible in the new scans

The nut and washer holes show several concentric image edges caused by chamfers,
thread entrances, reflections and depth. The currently fitted visible diameters
are therefore larger than the caliper's minimum functional bore. A flatbed scan
cannot infer a hidden minimum diameter from the top chamfer. Scan2Sketch must
show these as alternative/reviewable edges rather than silently tuning a model
to the caliper number.

Raw reproducibility evidence is stored in
`build/real-1200-optimization/campaign.json`. The runner is
`benchmark_tools/run_1200_precision_campaign.py`.
