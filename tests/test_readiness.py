import array
import os
import sys
import unittest
from unittest.mock import patch

from me4.voice import readiness_pcm, readiness_settings


class ReadinessTests(unittest.TestCase):
    def test_tone_is_bounded_and_has_silent_guard(self):
        samples = array.array('h'); samples.frombytes(readiness_pcm(150, 150, 0.12))
        if sys.byteorder != 'little': samples.byteswap()
        self.assertEqual(len(samples), 7200)
        self.assertTrue(any(samples[:3600]))
        self.assertTrue(all(value == 0 for value in samples[3600:]))
        self.assertLessEqual(max(abs(value) for value in samples), int(32767 * 0.12))

    def test_invalid_settings_rejected(self):
        for settings in ({'ME4_READY_BEEP': 'yes'}, {'ME4_READY_BEEP_MS': '1001'},
                         {'ME4_READY_BEEP_GUARD_MS': '-1'}, {'ME4_READY_BEEP_VOLUME': 'nan'}):
            with self.subTest(settings=settings), patch.dict(os.environ, settings, clear=True):
                with self.assertRaises(ValueError): readiness_settings()


if __name__ == '__main__': unittest.main()
