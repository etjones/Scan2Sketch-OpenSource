# Scan2Sketch

> **Early alpha:** Scan2Sketch is under active development. Do not use generated
> geometry without checking critical dimensions and the final FreeCAD shape.

Scan2Sketch is a FreeCAD add-on that turns calibrated flatbed scans of flat
parts into visually correctable, topologically validated Sketcher geometry.
It can optionally create a uniform Part Design pad with a height entered by the
user.

The project prioritizes valid, editable CAD geometry over a misleadingly fully
automatic pixel trace.

## Current capabilities

- PNG, JPEG and TIFF input
- DPI proposal and two-point calibration in millimetres
- hybrid OpenCV/SAM contour detection with an OpenCV fallback
- selectable target component instead of blindly choosing the largest region
- visual mask corrections, contour smoothing and undo/redo
- real FreeCAD lines, circles, arcs and B-splines
- inner-contour and hole handling
- negative-volume preparation with explicit XY clearance per side
- topology checks before document creation
- real `Sketcher::SketchObject` output and optional `PartDesign::Pad`
- German UI on German systems; English UI everywhere else
- dark, light and native FreeCAD themes

## Important limits

Scan2Sketch is not a general 3D scanner. A single flatbed scan supplies a 2D
silhouette, not hidden surfaces or a part height. The experimental XY/XZ/YZ
work currently validates shared dimensions for simple orthographic bodies, but
the complete three-scan assistant is not enabled yet.

Absolute accuracy depends on scanner calibration, part placement, shadows and
the quality of the source scan. Verify critical measurements with appropriate
tools.

## Supported development environment

The current alpha is developed and tested with FreeCAD 1.1.1 on Windows. The
image-analysis helper runs in a repository-local virtual environment and does
not modify FreeCAD's Python installation or program directory.

## Install the Windows alpha

1. Download `Scan2Sketch-0.2.0-alpha.1-windows.zip` from the latest GitHub
   release and unpack it to a normal folder.
2. Double-click `Install_Scan2Sketch.cmd`.
3. Wait while the isolated image-analysis packages are downloaded. This can
   take a few minutes on the first installation.
4. Restart FreeCAD completely and select the **Scan2Sketch** workbench.

The installer copies the add-on only to the current user's FreeCAD `Mod`
directory and creates its Python environment inside that add-on folder. It
does not install packages globally and does not modify FreeCAD program files.
Use `Uninstall_Scan2Sketch.cmd` from the unpacked download to remove it.

For source-based development installation, see
[docs/development_setup.md](docs/development_setup.md).

## Tests

Core tests:

```powershell
& '.\.venv-opencv\Scripts\python.exe' -m unittest discover -s tests -p 'test_*.py'
```

FreeCAD integration checks use the installed `FreeCADCmd.exe`; see the scripts
under `scripts/` and the reports under the ignored local `build/` directory.

## Project status

This repository is suitable for technical evaluation and early feedback. A
Windows alpha ZIP with a user-level installer is published under **Releases**.
It is not yet submitted to the official FreeCAD Addon Manager. Optional SAM
model files are not bundled; the standard OpenCV analysis works without them.

Suggestions and reproducible bug reports are welcome through GitHub
**Discussions** and **Issues**.

See [docs/work_plan.md](docs/work_plan.md) and
[docs/orthographic_3d_mode.md](docs/orthographic_3d_mode.md) for the roadmap.

## Privacy

Scans are processed locally. The add-on does not upload images. Virtual
environments, downloaded model files, local build reports and private benchmark
scans are excluded from version control.

## License

Scan2Sketch is licensed under `LGPL-2.1-or-later`. Third-party components and
optional model files keep their respective licenses and are not bundled unless
explicitly documented. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
