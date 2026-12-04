import unittest

from me4.voice import addressed_question, is_stop_command


class AddressPhraseTests(unittest.TestCase):
    def test_optional_and_case_insensitive_address(self):
        self.assertEqual(addressed_question('What time?', ''), 'What time?')
        self.assertEqual(addressed_question('  Hey Assistant, what time?', 'hey assistant'), 'what time?')
        self.assertEqual(addressed_question('Assistant!', 'assistant'), '')

    def test_requires_whole_prefix(self):
        self.assertIsNone(addressed_question('The assistant knows', 'assistant'))
        self.assertIsNone(addressed_question('assistantship matters', 'assistant'))
        self.assertTrue(is_stop_command('Stop!'))


if __name__ == '__main__':
    unittest.main()
