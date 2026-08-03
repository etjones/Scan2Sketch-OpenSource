"""Optional Light HQ-SAM challenger using the same CAD conversion as SAM."""

from __future__ import annotations

from pathlib import Path
import time

from .opencv_backend import OpenCVBackend
from .sam_backend import SAMBackend
from .compute_device import select_torch_device


class LightHQSAMBackend(SAMBackend):
    name = "light-hq-sam-vit-tiny-prototype"

    def __init__(self, checkpoint_path):
        try:
            import cv2
            import numpy as np
            import torch
            from segment_anything_hq import SamPredictor, sam_model_registry
        except ImportError as exc:
            raise RuntimeError(
                "Light HQ-SAM is only available in the isolated benchmark runtime."
            ) from exc
        checkpoint = Path(checkpoint_path)
        if not checkpoint.is_file():
            raise FileNotFoundError(checkpoint)
        started = time.perf_counter()
        self.device = select_torch_device(torch)
        model = sam_model_registry["vit_tiny"](checkpoint=None)
        state = torch.load(str(checkpoint), map_location=self.device, weights_only=True)
        model.load_state_dict(state)
        model.to(device=self.device)
        model.eval()
        self.predictor = SamPredictor(model)
        self.cv2 = cv2
        self.np = np
        self.torch = torch
        self.model_load_seconds = time.perf_counter() - started
        self._loop_extractor = OpenCVBackend()
        self._embedding_key = None
