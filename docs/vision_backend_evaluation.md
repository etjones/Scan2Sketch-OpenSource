# Scan2Sketch vision backend evaluation

Status: feasibility analysis and benchmark spike, 2026-07-15. No production
backend has been replaced by this work.

## Decision summary

The segmentation model selects the intended object; it is not the metrology
authority. Every model output must pass the same deterministic OpenCV boundary
refinement, physical-unit uncertainty calculation, neutral geometry conversion,
and FreeCAD/OpenCascade topology validation.

| Candidate | Intended role | Initial decision |
| --- | --- | --- |
| Existing OpenCV + SAM ViT-B | compatible fallback and current baseline | retain |
| Light HQ-SAM | sharper promptable default candidate | benchmark first |
| HQ-SAM ViT-B | quality reference on CPU or suitable GPU | optional benchmark |
| SAM 3.1 | region discovery and selection, never final CAD edge | external CUDA worker only |
| Specialized boundary model | long-term measurement-quality standard | highest strategic priority |
| VTracer | independent vector proposal | optional challenger, never unchecked output |

## Architectural boundary

Each segmentation worker must implement a versioned request/response contract:

1. Input: image path, calibration, positive/negative point or box prompts,
   quality budget, and optional prior mask.
2. Output: one or more full-resolution probability maps or masks, confidence,
   runtime/memory diagnostics, model/version/license identifiers, and transforms
   needed to map pixels back to the untouched source image.
3. Shared measurement stage: edge refinement against the source pixels,
   uncertainty in millimetres, loop hierarchy and validation.
4. Shared vector challenge: Scan2Sketch vectorization and optional VTracer both
   produce neutral geometry candidates. A scorer compares reprojection error,
   element count, corner retention, topology, and downstream FreeCAD validity.
5. FreeCAD document changes remain in FreeCAD's main process and main thread.

Workers live outside FreeCAD in isolated environments. A backend registry should
replace the current implicit `.venv-sam`/`.venv-opencv` selection. Missing models
must degrade to a documented fallback without modifying FreeCAD's Python runtime.

## Feasibility findings

### Light HQ-SAM / HQ-SAM

HQ-SAM code is Apache-2.0. Light HQ-SAM uses a TinyViT encoder and an HQ decoder.
The official repository advertises an approximately 40 MB parameter footprint,
but its published ONNX path exports the lightweight mask decoder only. Image
embedding still uses the PyTorch backbone in the official example. Therefore
"ONNX Runtime" is not yet equivalent to a torch-free deployment. The spike must
export and validate both encoder and decoder, or retain a small isolated PyTorch
worker. Numerical parity and preprocessing transforms are release gates.

### SAM 3.1

The official prerequisites are Python 3.12+, PyTorch 2.7+, CUDA 12.6+, gated
checkpoint access, and a CUDA GPU. This is incompatible with the current CPU-only
Python 3.11 helper and unsuitable as an Addon Manager dependency. It may be a
separately installed high-end worker for text/exemplar/point-based region discovery.
Its mask must still go through the shared measurement stage. The local GTX 1080 Ti
is not selected for the spike because the modern SAM 3.1 execution path is not a
credible supported target for this Pascal-generation GPU. SAM 3.1 is distributed
under Meta's custom SAM License rather than Apache/MIT, requires gated checkpoint
access, and its current checkpoint is about 3.5 GB. Redistribution terms therefore
need a release-specific legal review; the add-on should not bundle it.

### Specialized boundary model

Start with a compact U-Net++ using a MobileNetV3 or EfficientNet-B0 encoder via
segmentation-models-pytorch. It has a simpler training/export path than the full
MMSegmentation stack and can be exported to ONNX. Train two outputs: material
interior probability and a narrow material-boundary probability. Use Dice/focal
loss for the region plus a boundary-aware loss, and sample hard crops around
shadows, glare, printing, dirt, holes, and scanner-bed borders. SegFormer-B0 is
the first challenger if U-Net++ misses global context. DeepLabV3+ is a third
baseline, not the first implementation.

Training dependencies do not ship with the add-on. Inference ships as a pinned
ONNX model plus ONNX Runtime in an isolated helper. Dataset and every imported
weight need a separate provenance/license record.

### Correction-derived training data

Export is opt-in and local. A sample contains the original scan (or a lossless
crop with transform), original model mask/probabilities, corrected mask, physical
calibration, anonymized tool settings, and a manifest with explicit consent and
schema version. No upload is implied. Users can inspect and delete the dataset.
The UI must not preselect consent.

### VTracer

VTracer is MIT-licensed and available as a Rust binary or Python extension. It
supports polygon and spline modes and is suitable as an independent proposal.
Its own documentation notes that its stacking strategy avoids shapes with holes;
that is a warning for CAD profiles. Feed it the accepted binary mask, parse its
SVG into neutral geometry, reconstruct loop hierarchy, then score it against the
same source boundary. Never bypass Scan2Sketch topology and face validation.

## Benchmark protocol

Every case has an immutable source image, `mm_per_pixel`, object prompt, reference
material mask, reference corners/holes/circles where applicable, and expected
topology. Corrected masks may become references only after explicit review.

Primary metrics:

* symmetric boundary mean, p95 and maximum error in pixels and millimetres;
* corner localization error and angle error;
* small-hole recall by diameter band and topology deltas;
* fitted circle centre/radius error and line straightness residual;
* manual correction actions and corrected pixel area;
* vector reprojection p95/max error, element count and primitive mix;
* valid closed loops, valid OpenCascade face, valid optional pad;
* wall time, peak RAM/VRAM, model and installed-runtime size.

IoU is reported but cannot win the benchmark when physical boundary or topology
regresses. A candidate fails if it removes a required hole, changes component
topology, exceeds the configured physical error budget, or cannot create a valid
FreeCAD face.

## First Light HQ-SAM spike results

The reproducible runner is `scripts/benchmark_hq_sam_spike.py`. It compares the
same positive point prompt at 300 dpi. Original SAM is only a comparator because
reviewed ground-truth masks do not yet exist.

On nut, washer, square and wrench, Light HQ-SAM took a mean 0.79 seconds on CPU
versus 5.53 seconds for SAM ViT-B (about 7x faster). Its checkpoint is 42.5 MB
versus 375.0 MB. Mean mask agreement was IoU 0.950 and the symmetric mean boundary
disagreement was 0.146 mm. These disagreement values do not say which model is
more accurate.

The clean open-box case is the important counterexample. With a single point,
original SAM selected one box half while Light HQ-SAM selected the connected
two-half object plus several tiny dark regions. Agreement fell below 0.47 and HQ
introduced extra components/holes. Its own predicted score was nevertheless
higher. Therefore model confidence cannot be the selection rule, and Light HQ-SAM
is not ready to become the default. Box prompts, negative prompts, component
filtering and reviewed references must be benchmarked next.

The CPU spike also exposed an upstream packaging defect: the official Tiny
checkpoint contains CUDA storage tags while the published builder does not map
them to CPU. The benchmark loads the official file explicitly with CPU mapping.
Any production worker must normalize the checkpoint or use a safer portable
weight format. The official ONNX example exports only the decoder, so a complete
torch-free encoder+decoder export remains unproven.

Minimum real set: nut, washer, square, wrench, clean box, difficult pliers, low
contrast part, reflective part, and a scan with reference object/dirt. Synthetic
fixtures cover calibrated lines, circles, hexagons, sub-millimetre holes, shadows,
blur, glare, border contact, and known gaps.

## Prioritized implementation plan

### P0 - Reproducible truth set and scorer

1. Freeze benchmark manifests and reviewed reference masks; never commit private
   scans without permission.
2. Complete mask, primitive, vector and FreeCAD metrics. Store JSON plus overlays.
3. Record backend/model hashes, dependencies, hardware and cold/warm runtime.
4. Gate changes on physical boundary and topology, not only IoU.

Verification: repeated runs produce equivalent masks within a declared tolerance;
synthetic metric tests and the existing FreeCAD production suite pass.

### P1 - Backend registry and Light HQ-SAM spike

1. Introduce named backend descriptors and a versioned worker protocol.
2. Run Light HQ-SAM with identical prompts against the baseline cases.
3. Export encoder and decoder to ONNX if possible; compare ONNX with PyTorch at
   mask-logit and final-boundary level. Measure package size and CPU time.
4. Keep the existing hybrid backend as fallback until Light HQ-SAM wins the
   physical metrics and installation test.

Verification: fresh Windows user install, no FreeCAD Python mutation, under the
30-second quality budget on representative scans, valid FreeCAD faces and pads.

### P2 - Correction dataset export

Add explicit opt-in export, preview, provenance manifest, removal command and tests
that cancellation writes nothing. This provides the data needed for P3.

### P3 - Specialized model

1. Label/review an initial diverse set, split by physical object and scan session
   to prevent leakage.
2. Train U-Net++ compact baseline with interior and boundary heads.
3. Compare SegFormer-B0 and DeepLabV3+ only after the baseline pipeline is stable.
4. Export the winner to ONNX, quantize only if boundary metrics remain stable.

Promotion target: fewer manual corrections and lower boundary p95 than HQ-SAM,
with no topology regression across the locked set.

### P4 - VTracer challenger

Integrate as an optional isolated tool, parse SVG safely, rebuild holes and score
against Scan2Sketch vectorization. Select per case/loop only when the score wins;
show the selected vectorizer and uncertainty to the user.

### P5 - SAM 3.1 experiment

Build a separately installed CUDA worker on supported modern hardware. Use it for
object/region discovery and multi-object prompts. Do not block or enlarge the
normal installation, and never promote its raw mask directly to CAD geometry.

## Recommendation before model measurements

Keep the existing hybrid backend as the production fallback. Make Light HQ-SAM
the first challenger, but do not call it the new default until the complete ONNX
path and physical benchmark win. Invest most long-term effort in the specialized
boundary model and consent-based dataset, because generic promptable segmentation
is not trained to distinguish a true material edge from scanner shadow. Treat
VTracer as a vector proposal and SAM 3.1 as optional region discovery.
