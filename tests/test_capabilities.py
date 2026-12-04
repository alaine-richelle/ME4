import asyncio
import unittest
from me4.agent import answer_question
from me4.capabilities import unsupported_action


class CapabilityTests(unittest.TestCase):
    def test_common_external_actions_are_not_claimed(self):
        cases = [('play music', 'media'), ('turn on the lights', 'lights'),
                 ('set a timer for ten minutes', 'timers'), ('remind me tomorrow', 'reminders'),
                 ('set the thermostat to 22', 'thermostat'), ('send a message', 'configured integration'),
                 ('what is the weather in Manila', 'search the web')]
        for question, expected in cases:
            with self.subTest(question=question):
                answer, sources = asyncio.run(answer_question(question, '/missing/index'))
                self.assertIn(expected, answer.lower()); self.assertEqual(sources, [])

    def test_document_questions_are_not_external_actions(self):
        self.assertIsNone(unsupported_action('What do the documents say about turning on the lights?'))


if __name__ == '__main__':
    unittest.main()
