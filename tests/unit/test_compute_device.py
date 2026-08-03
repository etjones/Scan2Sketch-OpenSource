import os
import unittest
from unittest.mock import patch

from scan2sketch.core.compute_device import select_torch_device


class _Cuda:
    def __init__(self, available):
        self._available = available

    def is_available(self):
        return self._available


class _Torch:
    def __init__(self, available):
        self.cuda = _Cuda(available)


class ComputeDeviceTests(unittest.TestCase):
    def test_auto_uses_cpu_without_cuda(self):
        self.assertEqual(select_torch_device(_Torch(False), "auto"), "cpu")

    def test_auto_uses_cuda_when_available(self):
        self.assertEqual(select_torch_device(_Torch(True), "auto"), "cuda")

    def test_cpu_remains_available_on_gpu_machine(self):
        self.assertEqual(select_torch_device(_Torch(True), "cpu"), "cpu")

    def test_explicit_unavailable_cuda_is_explained(self):
        with self.assertRaisesRegex(RuntimeError, "CUDA was requested"):
            select_torch_device(_Torch(False), "cuda")

    def test_environment_is_supported(self):
        with patch.dict(os.environ, {"SCAN2SKETCH_DEVICE": "cpu"}):
            self.assertEqual(select_torch_device(_Torch(True)), "cpu")
