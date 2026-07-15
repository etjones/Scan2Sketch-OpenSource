# Scan2Sketch appearance

Scan2Sketch uses one centralized Qt theme module. The user can choose:

- **FreeCAD design** (default): derives its colors from the active FreeCAD palette.
- **Dark**: a high-contrast dark palette scoped to Scan2Sketch.
- **Light**: a restrained light palette scoped to Scan2Sketch.

The selected appearance is carried from the start dialog into the correction
dialog. Applying it never changes FreeCAD's global palette, preferences, or
installation files.

## Visual language

Dialogs share spacing, rounded panels, input focus states, primary actions, and
hover feedback. The correction overlays remain semantic and independent of the
window appearance:

- green: accepted outer contour
- blue: accepted hole
- red: invalid or suspicious geometry
- yellow: proposal or simplified section
- cyan: target contour after an offset

Offscreen smoke tests render both explicit themes to `build/ui-smoke` and verify
that the correction canvas changes with the selected appearance.
