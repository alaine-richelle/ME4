import array
import os
import sys
import unittest
from unittest.mock import patch

from me4.voice import readiness_pcm, readiness_settings, output_channels, output_pcm, play_readiness


class ReadinessTests(unittest.TestCase):
    def test_tone_is_bounded_and_has_silent_guard(self):
        samples = array.array('h'); samples.frombytes(readiness_pcm(150, 150, 0.12))
        if sys.byteorder != 'little': samples.byteswap()
        self.assertEqual(len(samples), 7200)
        self.assertTrue(any(samples[:3600]))
        self.assertTrue(all(value == 0 for value in samples[3600:]))
        self.assertLessEqual(max(abs(value) for value in samples), int(32767 * 0.12))

    def test_stereo_output_duplicates_each_sample(self):
        mono = b'\x01\x02\x03\x04'
        self.assertEqual(output_pcm(mono, 1), mono)
        self.assertEqual(output_pcm(mono, 2), b'\x01\x02\x01\x02\x03\x04\x03\x04')
        with self.assertRaises(ValueError): output_pcm(b'x', 2)
        with patch.dict(os.environ, {'ME4_OUTPUT_CHANNELS':'2'}): self.assertEqual(output_channels(), 2)
        with patch.dict(os.environ, {'ME4_OUTPUT_CHANNELS':'3'}):
            with self.assertRaises(ValueError): output_channels()

    def test_readiness_uses_stereo_device_and_samples(self):
        class Stream:
            def __init__(self, **kwargs): self.kwargs = kwargs; sd.stream = self
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def write(self, value): self.data = value
        class Sound: RawOutputStream = Stream
        sd = Sound()
        with patch.dict(os.environ, {'ME4_OUTPUT_CHANNELS':'2'}):
            play_readiness(sd, (True, 150, 150, 0.12))
        self.assertEqual(sd.stream.kwargs['channels'], 2)
        self.assertEqual(len(sd.stream.data), 7200 * 4)
        self.assertEqual(sd.stream.data[0::4], sd.stream.data[2::4])
        self.assertEqual(sd.stream.data[1::4], sd.stream.data[3::4])

    def test_invalid_settings_rejected(self):
        for settings in ({'ME4_READY_BEEP': 'yes'}, {'ME4_READY_BEEP_MS': '1001'},
                         {'ME4_READY_BEEP_GUARD_MS': '-1'}, {'ME4_READY_BEEP_VOLUME': 'nan'}):
            with self.subTest(settings=settings), patch.dict(os.environ, settings, clear=True):
                with self.assertRaises(ValueError): readiness_settings()


if __name__ == '__main__': unittest.main()
