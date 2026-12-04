import threading
import unittest
from unittest.mock import Mock

from me4.vcm import VoiceCommandModel


class VoiceCommandModelTests(unittest.TestCase):
    def test_rejects_missing_long_or_incomplete_audio(self):
        model = VoiceCommandModel.__new__(VoiceCommandModel)
        model.lock = threading.Lock()
        model._recognize = Mock(return_value='ME4_TIME')
        self.assertIsNone(model.recognize(b''))
        self.assertIsNone(model.recognize(b'\0'))
        self.assertIsNone(model.recognize(bytes(4 * 16000 * 2 + 2)))
        self.assertEqual(model.recognize(b'\0\0'), 'ME4_TIME')
        model._recognize.assert_called_once()


if __name__ == '__main__':
    unittest.main()
