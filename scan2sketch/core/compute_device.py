"""Conservative CPU/GPU selection for optional neural backends."""

from __future__ import annotations

import os


def select_torch_device(torch, requested=None):
    """Select a device without making GPU support an installation requirement.

    SCAN2SKETCH_DEVICE accepts ``cpu``, ``auto`` or ``cuda``.  ``auto`` is the
    default and safely resolves to CPU when the installed PyTorch build has no
    CUDA support. An explicit unavailable CUDA request raises a useful error.
    """
    value = (requested or os.environ.get("SCAN2SKETCH_DEVICE", "auto")).strip().lower()
    if value not in {"auto", "cpu", "cuda"}:
        raise ValueError("SCAN2SKETCH_DEVICE must be 'auto', 'cpu' or 'cuda'.")
    available = bool(torch.cuda.is_available())
    if value == "cuda" and not available:
        raise RuntimeError(
            "CUDA was requested, but this isolated Scan2Sketch runtime has no "
            "CUDA-capable PyTorch installation. Use CPU/auto or install the "
            "documented optional CUDA runtime."
        )
    return "cuda" if available and value in {"auto", "cuda"} else "cpu"
