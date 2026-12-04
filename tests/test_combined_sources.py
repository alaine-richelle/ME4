import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from me4.agent import answer_question, compare_document_and_web


class CombinedSourceTests(unittest.TestCase):
    def test_sparse_document_labels_do_not_collide(self):
        document = ('First [E2]. Last [E8].', ['[E2] local, page 2', '[E8] local, page 8'])
        web = ('Web results: External fact [E1].', ['[E1] Site — https://example.org'])
        with patch('me4.agent.answer_question', new=AsyncMock(return_value=document)), \
             patch('me4.web.search_web', new=AsyncMock(return_value=web)):
            text, sources = asyncio.run(compare_document_and_web('question', 'db'))
        self.assertIn('External fact [E9]', text)
        self.assertTrue(sources[-1].startswith('[E9] '))
        self.assertIn('Document findings:', text)
        self.assertIn('External web findings:', text)

    def test_failure_does_not_hide_supported_document_result(self):
        with patch('me4.agent.answer_question', new=AsyncMock(return_value=('Fact [E1].', ['[E1] doc, p1']))), \
             patch('me4.web.search_web', new=AsyncMock(side_effect=RuntimeError('private provider detail'))):
            text, sources = asyncio.run(compare_document_and_web('question', 'db'))
        self.assertIn('Fact [E1]', text)
        self.assertIn('Web lookup failed', text)
        self.assertNotIn('private provider detail', text)
        self.assertEqual(len(sources), 1)

    def test_only_explicit_comparison_dispatches(self):
        with patch('me4.agent.compare_document_and_web', new=AsyncMock(return_value=('ok', []))) as compare:
            result = asyncio.run(answer_question('Compare documents and web for the program', 'db'))
            self.assertEqual(result, ('ok', []))
            self.assertEqual(compare.await_args.args[:2], ('the program', 'db'))

    def test_separate_questions_are_dispatched_to_separate_sources(self):
        document = ('Fact [E1].', ['[E1] local, page 1'])
        web = ('Web results: External [E1].', ['[E1] Site — https://example.org'])
        with patch('me4.agent.answer_question', new=AsyncMock(return_value=document)) as local, \
             patch('me4.web.search_web', new=AsyncMock(return_value=web)) as external:
            text, sources = asyncio.run(compare_document_and_web('private document question', 'db', web_question='public web question'))
        self.assertEqual(local.await_args.args[0], 'private document question')
        self.assertEqual(external.await_args.args[0], 'public web question')
        self.assertIn('External [E2]', text); self.assertEqual(len(sources), 2)
        with patch('me4.agent.compare_document_and_web', new=AsyncMock(return_value=('ok', []))) as compare:
            asyncio.run(answer_question('compare documents for local question and web for public question', 'db'))
        self.assertEqual(compare.await_args.args[0], 'local question')
        self.assertEqual(compare.await_args.args[-1], 'public question')

    def test_document_branch_cannot_dispatch_nested_web_request(self):
        with patch('me4.web.search_web', new=AsyncMock()) as web:
            text, sources = asyncio.run(answer_question('search the web for details', '/missing-index', _documents_only=True))
        self.assertIn('No documents', text)
        self.assertEqual(sources, [])
        web.assert_not_awaited()

    def test_document_failure_preserves_web_results(self):
        with patch('me4.agent.answer_question', new=AsyncMock(side_effect=FileNotFoundError('private/path'))), \
             patch('me4.web.search_web', new=AsyncMock(return_value=('Web results: Fact [E1].', ['[E1] Site — https://example.org']))):
            text, sources = asyncio.run(compare_document_and_web('question', 'db'))
        self.assertIn('Document lookup failed', text)
        self.assertNotIn('private/path', text)
        self.assertIn('Fact [E1]', text)
        self.assertEqual(len(sources), 1)

    def test_cancelled_turn_does_not_start_web_lookup(self):
        with patch('me4.agent.answer_question', new=AsyncMock(side_effect=asyncio.CancelledError)), \
             patch('me4.web.search_web', new=AsyncMock()) as web:
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(compare_document_and_web('question', 'db'))
        web.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
