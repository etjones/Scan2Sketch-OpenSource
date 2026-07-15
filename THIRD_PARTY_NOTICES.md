# Third-party components

Scan2Sketch is licensed under LGPL-2.1-or-later. The following optional or
development dependencies are separate projects and retain their own licenses.
They are not vendored in this repository.

| Component | Purpose | License |
| --- | --- | --- |
| FreeCAD | Host CAD application and Python/Qt API | LGPL-2.0-or-later |
| OpenCV | Image segmentation and contour processing | Apache-2.0 |
| NumPy | Numerical array processing | BSD-3-Clause |
| Pillow | Image loading and metadata handling | HPND |
| Segment Anything (SAM) | Optional segmentation backend and model checkpoint | Apache-2.0 |
| PyTorch | Optional runtime used by SAM | BSD-style license |

The optional SAM checkpoint is intentionally excluded from Git. Users must
review and accept its upstream terms before downloading it. Scan2Sketch does
not claim ownership of third-party code, models or trademarks.

Upstream projects:

- https://www.freecad.org/
- https://github.com/opencv/opencv
- https://github.com/numpy/numpy
- https://github.com/python-pillow/Pillow
- https://github.com/facebookresearch/segment-anything
- https://github.com/pytorch/pytorch

