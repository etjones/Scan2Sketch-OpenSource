# 1200-dpi performance profile

The real washer case was profiled before changing the algorithm.

- Total analysis: about 42.3 seconds.
- Full-resolution `HoughCircles`: about 30.2 seconds.
- SAM and Light HQ-SAM inference together: about 6.5 seconds.
- Boundary regularization: about 6.2 seconds.

Two reproducible downsampling experiments were rejected:

| Hough resolution | Runtime | Best hole error |
|---|---:|---:|
| 1200 dpi | ~40.3 s median | 0.012 mm |
| 900 dpi | ~21.2 s median | 0.245 mm |
| 600 dpi | ~13.1 s median | 0.216 mm |

The faster variants materially reduced measurement accuracy and therefore
were not retained. Scan2Sketch continues to prioritize physical accuracy while
the full run remains below one minute.
