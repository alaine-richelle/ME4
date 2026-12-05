import array
import sys
import unittest
from me4.local_tts import pcm16_resample

class LocalSpeechTests(unittest.TestCase):
    def test_resampling_preserves_duration_and_bounds(self):
        samples=array.array('h', [0, 1000, -1000, 500]*25)
        if sys.byteorder != 'little': samples.byteswap()
        out=pcm16_resample(samples.tobytes(), 16000)
        self.assertEqual(len(out), 300)
        with self.assertRaises(ValueError): pcm16_resample(b'x', 16000)
        with self.assertRaises(ValueError): pcm16_resample(b'', 16000)
