"""Automatic physical-scale calibration from a metric ruler scan.

The implementation deliberately does not use segmentation AI.  It finds a
long ruler-like region, extracts the repeating millimetre ticks from its two
outer bands and fits one global lattice.  Results are rejected when the marks
are too short, irregular, or inconsistent with the nominal scanner setting.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class RulerCalibrationResult:
    accepted: bool
    reason: str
    orientation: str | None = None
    nominal_dpi: float | None = None
    effective_dpi: float | None = None
    scale_factor: float | None = None
    tick_pitch_px: float | None = None
    tick_count: int = 0
    covered_length_mm: float = 0.0
    rms_residual_mm: float | None = None
    max_residual_mm: float | None = None
    ruler_bbox_px: tuple[int, int, int, int] | None = None

    def to_dict(self):
        return asdict(self)


def _longest_true_run(np, values):
    best_start = best_end = start = 0
    for index, value in enumerate(values):
        if value:
            continue
        if index + 1 - start > best_end - best_start:
            best_start, best_end = start, index + 1
        start = index + 1
    if len(values) + 1 - start > best_end - best_start:
        best_start, best_end = start, len(values) + 1
    return best_start, best_end


def fit_tick_lattice(np, signal, expected_pitch_px, source_scale=1.0):
    """Fit consecutive 1 mm ticks in a one-dimensional darkness signal."""
    try:
        from scipy.signal import find_peaks
    except ImportError as exc:  # isolated OpenCV runtime normally has SciPy
        raise RuntimeError("SciPy is required for ruler calibration") from exc
    signal = np.asarray(signal, dtype=float).reshape(-1)
    if signal.size < max(80, expected_pitch_px * 20):
        return None
    peaks, _properties = find_peaks(
        signal,
        distance=max(2.0, expected_pitch_px * 0.55),
        prominence=max(1e-9, float(np.std(signal)) * 0.30),
    )
    if len(peaks) < 20:
        return None
    peaks = peaks[signal[peaks] > np.percentile(signal, 60)]
    refined = []
    for index in peaks:
        if index <= 0 or index >= len(signal) - 1:
            continue
        left, center, right = signal[index - 1:index + 2]
        denominator = left - 2.0 * center + right
        offset = 0.5 * (left - right) / denominator if abs(denominator) > 1e-12 else 0.0
        refined.append(float(index) + max(-0.5, min(0.5, float(offset))))
    refined = np.asarray(refined)
    if len(refined) < 20:
        return None
    differences = np.diff(refined)
    consecutive = ((differences > expected_pitch_px * 0.72) &
                   (differences < expected_pitch_px * 1.28))
    first, last = _longest_true_run(np, consecutive)
    sequence = refined[first:last]
    if len(sequence) < 30:
        return None
    indices = np.arange(len(sequence), dtype=float)
    pitch, intercept = np.polyfit(indices, sequence, 1)
    predicted = pitch * indices + intercept
    residual_source_px = (sequence - predicted) / float(source_scale)
    return {
        "pitch_source_px": float(pitch / source_scale),
        "tick_positions_source_px": [float(value / source_scale) for value in sequence],
        "tick_count": int(len(sequence)),
        "rms_residual_source_px": float(np.sqrt(np.mean(residual_source_px ** 2))),
        "max_residual_source_px": float(np.max(np.abs(residual_source_px))),
    }


def detect_metric_ruler(cv2, np, image_bgr, nominal_dpi, maximum_dimension=4096):
    """Detect a vertical or horizontal metric ruler and estimate true DPI."""
    nominal_dpi = float(nominal_dpi)
    if not 30.0 <= nominal_dpi <= 9600.0:
        return RulerCalibrationResult(False, "nominal-dpi-implausible")
    height, width = image_bgr.shape[:2]
    scale = min(1.0, float(maximum_dimension) / max(height, width))
    working = (cv2.resize(image_bgr, None, fx=scale, fy=scale,
                          interpolation=cv2.INTER_AREA)
               if scale < 1.0 else image_bgr.copy())

    hsv = cv2.cvtColor(working, cv2.COLOR_BGR2HSV)
    saturation = hsv[:, :, 1]
    candidates = []
    # Wooden/folding rulers are strongly chromatic.  Several thresholds make
    # this tolerant of pale wood while keeping scanner gradients out.
    for threshold in (65, 55, 45, 35):
        mask = (saturation > threshold).astype(np.uint8) * 255
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                               np.ones((15, 15), dtype=np.uint8))
        count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask)
        for label in range(1, count):
            x, y, w, h, area = map(int, stats[label])
            long_side, short_side = max(w, h), max(1, min(w, h))
            if long_side < 0.35 * max(working.shape[:2]) or long_side / short_side < 2.0:
                continue
            candidates.append((area / (w * h), area, x, y, w, h))
        if candidates:
            break
    if not candidates:
        return RulerCalibrationResult(False, "no-ruler-like-region")
    _solidity, _area, x, y, w, h = max(candidates)
    orientation = "vertical" if h >= w else "horizontal"
    crop = working[y:y + h, x:x + w]
    if orientation == "horizontal":
        crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(float)
    background = cv2.GaussianBlur(gray, (0, 0), sigmaX=7, sigmaY=7)
    darkness = np.maximum(background - gray, 0.0)
    band = max(4, int(darkness.shape[1] * 0.28))
    signal = np.mean(np.concatenate((darkness[:, :band], darkness[:, -band:]), axis=1), axis=1)
    signal = cv2.GaussianBlur(signal.reshape(-1, 1), (1, 0), sigmaX=0, sigmaY=0.7).reshape(-1)
    expected_pitch = nominal_dpi / 25.4 * scale
    fit = fit_tick_lattice(np, signal, expected_pitch, source_scale=scale)
    bbox_source = tuple(round(value / scale) for value in (x, y, w, h))
    if fit is None:
        return RulerCalibrationResult(False, "regular-millimetre-ticks-not-found",
                                      orientation=orientation, nominal_dpi=nominal_dpi,
                                      ruler_bbox_px=bbox_source)
    pitch = fit["pitch_source_px"]
    effective_dpi = pitch * 25.4
    factor = effective_dpi / nominal_dpi
    rms_mm = fit["rms_residual_source_px"] / pitch
    maximum_mm = fit["max_residual_source_px"] / pitch
    covered = float(fit["tick_count"] - 1)
    accepted = (0.94 <= factor <= 1.06 and fit["tick_count"] >= 50 and
                covered >= 50.0 and rms_mm <= 0.10 and maximum_mm <= 0.35)
    return RulerCalibrationResult(
        accepted, "accepted" if accepted else "tick-lattice-quality-insufficient",
        orientation, nominal_dpi, effective_dpi, factor, pitch,
        fit["tick_count"], covered, rms_mm, maximum_mm, bbox_source,
    )
