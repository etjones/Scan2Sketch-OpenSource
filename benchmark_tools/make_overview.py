"""Create a compact visual inspection sheet for the synthetic pilot."""

from pathlib import Path
import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "build" / "benchmark-pilot"
tiles = []
for part_dir in sorted((DATASET / "parts").glob("part_*")):
    view = part_dir / "views" / "view_000"
    image = cv2.imread(str(view / "scanner_shadow.png"))
    mask = cv2.imread(str(view / "ideal_binary_mask.png"), cv2.IMREAD_GRAYSCALE)
    contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(image, contours, -1, (0, 255, 0), max(1, image.shape[0] // 500), cv2.LINE_AA)
    image = cv2.resize(image, (360, 360), interpolation=cv2.INTER_AREA)
    cv2.putText(image, part_dir.name, (12, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (20, 20, 255), 2, cv2.LINE_AA)
    tiles.append(image)
rows = [np.hstack(tiles[index:index + 5]) for index in range(0, len(tiles), 5)]
overview = np.vstack(rows)
output = DATASET / "pilot_overview.png"
cv2.imwrite(str(output), overview)
print(output)
