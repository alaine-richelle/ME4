import asyncio
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from me4.agent import answer_question, validate_answer
from me4.errors import user_error, MissingCachedFormula, SpeechServiceError

class ErrorAnalysisTests(unittest.TestCase):
    def test_unavailable_actions_are_explicit_without_index(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ['Download https://example.com/a.pdf', 'Can you list files in my folder?', 'Browse the filesystem']:
                answer,cites=asyncio.run(answer_question(text,str(Path(d)/'missing')))
                self.assertIn('cannot download',answer); self.assertEqual(cites,[])
    def test_document_question_about_downloads_is_not_action(self):
        with tempfile.TemporaryDirectory() as d:
            answer,_=asyncio.run(answer_question('What do the documents say about downloading files?',str(Path(d)/'missing')))
            self.assertIn('No documents are loaded',answer)
    def test_sensitive_exception_body_is_never_returned(self):
        class AuthenticationError(Exception): status_code=401
        exc=AuthenticationError('secret-marker-do-not-display')
        text=user_error(exc)
        self.assertIn('authentication',text.lower()); self.assertNotIn('secret-marker',text)
    def test_actionable_failure_classes(self):
        self.assertIn('ZIP',user_error(zipfile.BadZipFile('detail')))
        self.assertIn('re-ingest',user_error(sqlite3.DatabaseError('detail')))
        self.assertIn('network',user_error(TimeoutError('detail')).lower())
        class RateLimitError(Exception): status_code=429
        self.assertIn('quota',user_error(RateLimitError('detail')).lower())
        self.assertIn('C7',user_error(MissingCachedFormula('C7')))
        self.assertIn('TTS',user_error(SpeechServiceError('TTS')))

    def test_uncited_second_sentence_is_rejected(self):
        evidence=[{'text':'example'}]
        self.assertIn('lacked a citation',validate_answer('A supported statement [E1]. An invented statement.',evidence))
        self.assertEqual(validate_answer('Dr. Lin leads the team [E1].',evidence),'Dr. Lin leads the team [E1].')
