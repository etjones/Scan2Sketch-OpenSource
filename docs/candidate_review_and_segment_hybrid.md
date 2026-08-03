# Candidate review and future segment hybrid

## Current interaction

Primitive and material-edge alternatives use stable proposal IDs. The correction
window keeps every pending candidate internally but displays only the selected
one by default. Clicking either its list row or its geometry synchronizes:

- the highlighted list entry;
- the strong canvas outline;
- the measured diameter/residual details;
- Accept and Reject actions;
- focus/zoom to the selected geometry.

The optional **Show all candidates with color coding** mode assigns matching
numbers and colors to list rows and canvas paths. The selected candidate remains
solid and fully opaque; siblings are dashed and partially transparent.

Candidates belonging to one ambiguity group are mutually exclusive. Accepting
one rejects its siblings in the same undoable transaction. This prevents two
different interpretations of the same physical edge from entering one sketch.

## Implemented segment-level hybrid foundation

The correction window now reuses this proposal model at section granularity
rather than merging complete masks:

1. A closed contour is split at protected corners and stable millimetre-scale
   line transitions.
2. Every section receives a stable ID and source, fitted-line and bounded-spline
   candidates where those interpretations are supported.
3. Candidate paths use the same selected-only and color-coded comparison modes.
4. A user can select a fitted line on one section and a bounded spline or
   original contour on another.
5. An explicit junction solver joins neighboring selections only within the
   declared 0.15 mm tolerance.
6. Gaps, overlaps, branches, self-intersections and stale source plans are
   rejected before document creation.
7. **Apply hybrid** commits the complete contour as one undoable correction.
8. Provenance is stored for every resulting section.

On the real 1200-dpi wrench, automatic splitting produced eight main sections:
two robust fitted handle lines and six bounded organic spline sections. The
assembled contour generated a valid FreeCAD sketch with four CAD geometries, a
valid pad and one solid.

No segment hybrid may silently average positions from incompatible candidates.
Where endpoints disagree, the proposed junction and its movement in millimetres
must be shown before acceptance.
