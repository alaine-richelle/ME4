import math
import os
import struct
import unittest
from unittest.mock import patch
from me4.noise import SpeexDenoiser, configured_filter
from me4.errors import NoiseFilterUnavailable, user_error


class NoiseTests(unittest.TestCase):
    def test_disabled_and_invalid_config(self):
        with patch.dict(os.environ, {}, clear=True): self.assertIsNone(configured_filter())
        for env in ({'ME4_NOISE_FILTER':'bad'}, {'ME4_NOISE_FILTER':'speex','ME4_NOISE_SUPPRESS_DB':'bad'},
                    {'ME4_NOISE_FILTER':'speex','ME4_NOISE_SUPPRESS_DB':'-41'}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                with self.assertRaises(ValueError): configured_filter()
    def test_missing_library_fails_explicitly(self):
        with patch('ctypes.util.find_library', return_value=None):
            with self.assertRaises(NoiseFilterUnavailable) as caught: SpeexDenoiser()
        self.assertIn('libspeexdsp1', user_error(caught.exception))
        self.assertIn('ME4_NOISE_FILTER=off', user_error(caught.exception))
    def test_native_frames_and_cleanup(self):
        import ctypes.util
        if not ctypes.util.find_library('speexdsp'): self.skipTest('SpeexDSP is not installed')
        f = SpeexDenoiser(-18)
        try:
            sample = struct.pack('<480h', *(int(4000*math.sin(2*math.pi*440*i/16000)) for i in range(480)))
            output = [f.process(sample) for _ in range(10)]
            self.assertTrue(all(len(x) == len(sample) for x in output))
            self.assertTrue(any(any(x) for x in output))
            with self.assertRaises(ValueError): f.process(b'bad')
        finally: f.close()
        f.close()
        with self.assertRaises(RuntimeError): f.process(sample)
