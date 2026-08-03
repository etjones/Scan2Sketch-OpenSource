"""Generate a reproducible distorted millimetre-grid calibration fixture."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np


def main():
    dpi = 300.0
    spacing = dpi / 25.4
    width, height = 2480, 3508
    clean = np.full((height, width, 3), 248, dtype="uint8")
    for index, x in enumerate(np.arange(40, width - 40, spacing)):
        shade = 70 if index % 10 == 0 else 145
        cv2.line(clean, (round(x), 30), (round(x), height - 30), (shade,) * 3, 1)
    for index, y in enumerate(np.arange(40, height - 40, spacing)):
        shade = 70 if index % 10 == 0 else 145
        cv2.line(clean, (30, round(y)), (width - 30, round(y)), (shade,) * 3, 1)
    yy, xx = np.indices((height, width), dtype="float32")
    map_x = xx + 1.8 * np.sin(yy / height * np.pi)
    map_y = yy - 1.2 * np.sin(xx / width * np.pi)
    distorted = cv2.remap(clean, map_x, map_y, cv2.INTER_LINEAR)
    output = ROOT / "build" / "calibration-grid"
    output.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output / "synthetic_grid_clean.png"), clean)
    cv2.imwrite(str(output / "synthetic_grid_distorted.png"), distorted)
    (output / "metadata.json").write_text(
        json.dumps(
            {
                "seed": 0,
                "dpi": dpi,
                "spacing_px": spacing,
                "distortion_x_amplitude_px": 1.8,
                "distortion_y_amplitude_px": 1.2,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(output)


if __name__ == "__main__":
    main()
