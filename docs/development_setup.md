# Development runtime setup

Scan2Sketch currently uses a repository-local helper process for image
analysis. This keeps OpenCV, PyTorch and optional segmentation models separate
from FreeCAD's bundled Python installation.

The existing development machine contains `.venv-opencv` and `.venv-sam`
environments. They are intentionally excluded from Git because virtual
environments are platform-specific and occupy several gigabytes.

Before the first public binary-style alpha release, this setup will be replaced
or wrapped by a guided installer that verifies checksums, licenses and the
selected installation directory. Until that installer exists, public clones
should be treated as source/development snapshots rather than one-click user
packages.

Never install packages into FreeCAD's program directory and never replace its
bundled Python packages.

