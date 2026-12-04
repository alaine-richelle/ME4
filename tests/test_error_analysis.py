import asyncio
import os
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from me4.agent import answer_question, validate_answer
from me4.errors import (user_error, MissingCachedFormula, SpeechServiceError,
                        MissingProviderCredential, TruncatedProviderResponse, IncompleteProviderResponse)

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

    def test_structured_provider_failures_do_not_echo_details(self):
        class ProviderError(Exception): pass
        context = ProviderError('private detail'); context.code = 'context_length_exceeded'
        quota = ProviderError('private detail'); quota.status_code = 429; quota.code = 'credit_balance_exhausted'
        outage = ProviderError('private detail'); outage.status_code = 503
        self.assertIn('context limit', user_error(context))
        self.assertIn('credit', user_error(quota))
        self.assertIn('service problem', user_error(outage))
        for error in (context, quota, outage, MissingProviderCredential(), TruncatedProviderResponse(), IncompleteProviderResponse()):
            self.assertNotIn('private detail', user_error(error))

    def test_truncated_stream_never_returns_partial_cited_answer(self):
        from unittest.mock import patch
        async def stream():
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content='Partial [E1].'), finish_reason='length')])
        class Completions:
            async def create(self, **kwargs): return stream()
        client=SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'index'; db.touch()
            with patch('me4.agent.retrieve', return_value=[{'file':'f', 'location':'p', 'text':'x'}]):
                with self.assertRaises(TruncatedProviderResponse):
                    asyncio.run(answer_question('question', str(db), client))

    def test_missing_credential_is_detected_before_provider_call(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / 'index'; db.touch()
            with patch.dict(os.environ, {}, clear=True), patch('me4.agent.retrieve', return_value=[{'file':'f', 'location':'p', 'text':'x'}]):
                with self.assertRaises(MissingProviderCredential):
                    asyncio.run(answer_question('question', str(db)))

    def test_stream_without_completion_is_rejected(self):
        from unittest.mock import patch
        async def stream():
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content='Partial [E1].'), finish_reason=None)])
        class Completions:
            async def create(self, **kwargs): return stream()
        client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / 'index'; db.touch()
            with patch('me4.agent.retrieve', return_value=[{'file':'f', 'location':'p', 'text':'x'}]):
                with self.assertRaises(IncompleteProviderResponse):
                    asyncio.run(answer_question('question', str(db), client))

    def test_incomplete_web_response_is_not_a_cited_answer(self):
        from me4.web import search_web
        class Responses:
            async def create(self, **kwargs):
                return SimpleNamespace(status='incomplete', incomplete_details=SimpleNamespace(reason='max_output_tokens'))
        with self.assertRaises(TruncatedProviderResponse):
            asyncio.run(search_web('question', SimpleNamespace(responses=Responses())))
