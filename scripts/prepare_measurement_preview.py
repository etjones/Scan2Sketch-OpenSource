"""Create a bounded JPEG preview without segmentation or model loading."""

import argparse
import cv2

parser = argparse.ArgumentParser()
parser.add_argument("--image", required=True)
parser.add_argument("--output", required=True)
parser.add_argument("--maximum", type=int, default=4096)
args = parser.parse_args()

image = cv2.imread(args.image, cv2.IMREAD_COLOR)
if image is None:
    raise SystemExit("image could not be loaded")
scale = min(1.0, float(args.maximum) / max(image.shape[:2]))
if scale < 1.0:
    image = cv2.resize(
        image,
        (max(1, round(image.shape[1] * scale)), max(1, round(image.shape[0] * scale))),
        interpolation=cv2.INTER_AREA,
    )
if not cv2.imwrite(args.output, image, [cv2.IMWRITE_JPEG_QUALITY, 94]):
    raise SystemExit("preview could not be written")
