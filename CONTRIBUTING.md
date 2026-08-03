# Contributing to Scan2Sketch

Thank you for helping improve Scan2Sketch.

## Before changing code

1. Search existing issues and open a focused issue for substantial changes.
2. Keep image processing, UI and FreeCAD document writes separated.
3. Never modify FreeCAD's installation directory or global Python packages.
4. Define physical tolerances in millimetres and convert to pixels only at
   image-processing boundaries.

## Development workflow

Follow [docs/development_setup.md](docs/development_setup.md), create a branch,
add tests with every behavioural change and run:

```powershell
& '.\.venv-opencv\Scripts\python.exe' -m unittest discover -s tests -p 'test_*.py'
```

For FreeCAD-facing changes, also run the relevant scripts in `scripts/` with
`FreeCADCmd.exe` and manually verify the UI in FreeCAD 1.1.1. Pull requests
should explain the user-visible change, tests performed, performance impact and
any accuracy measurements.

## Test data and privacy

Do not commit scans, CAD files or personal data without explicit permission and
clear licensing. Prefer synthetic fixtures. User correction exports are opt-in
and must be reviewed before publication.

## Licensing

By contributing, you agree that your contribution is distributed under
GPL-3.0-or-later. Do not copy code or model weights with incompatible or unclear
licenses. Document every new dependency in `THIRD_PARTY_NOTICES.md`.
