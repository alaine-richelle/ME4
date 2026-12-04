import asyncio
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from me4.agent import ConversationContext, answer_question
from me4.documents import ingest, retrieve_for_question

class RetrievalContextTests(unittest.TestCase):
    def test_held_out_compound_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            archive=Path(root)/'docs.zip'; db=Path(root)/'index.db'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('person.txt','The Harbor Institute director is Celia.')
                z.writestr('program.txt','The Harbor Institute fellowship requires 320 hours.')
                for i in range(10): z.writestr(f'noise{i}.txt','Harbor Institute fellowship program details.')
            ingest(str(archive),str(db))
            result=retrieve_for_question(str(db),'Who is the Harbor Institute director and how many hours does the Harbor Institute fellowship require?')
            self.assertTrue({'person.txt','program.txt'}.issubset({r['file'] for r in result}))
    def test_bounded_history_and_no_prior_citations(self):
        c=ConversationContext()
        for q in ['first','second','third']: c.add(q)
        self.assertEqual(c.history(),['second','third'])
        c.clear(); self.assertEqual(c.history(),[])
    def test_followup_context_untrusted_and_cites_current_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            archive=Path(root)/'d.zip'; db=Path(root)/'d.db'
            with zipfile.ZipFile(archive,'w') as z: z.writestr('leader.txt','Harbor Institute director Celia earned an engineering degree.')
            ingest(str(archive),str(db))
            class Completions:
                async def create(self, **kwargs):
                    self.msg=kwargs['messages']
                    async def stream(): yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content='Engineering [E1].'), finish_reason='stop')])
                    return stream()
            c=Completions(); client=SimpleNamespace(chat=SimpleNamespace(completions=c))
            answer,citations=asyncio.run(answer_question('What degree did that person earn?',str(db),client,history=['Who is the Harbor Institute director?']))
            self.assertEqual(answer,'Engineering [E1].'); self.assertEqual(len(citations),1)
            self.assertIn('not evidence',c.msg[0]['content'])
            self.assertEqual(json.loads(c.msg[1]['content'])['untrusted_previous_questions'],['Who is the Harbor Institute director?'])

    def test_compound_retrieval_is_opt_in(self):
        import os
        from unittest.mock import patch
        import me4.agent as agent
        with tempfile.TemporaryDirectory() as root:
            db=Path(root)/'exists'; db.touch()
            with patch.dict(os.environ, {'ME4_COMPOUND_RETRIEVAL':'0'}), patch.object(agent,'retrieve',return_value=[]) as base, patch.object(agent,'retrieve_for_question',return_value=[]) as experimental:
                asyncio.run(answer_question('Who is A and what is B?',str(db)))
                base.assert_called_once(); experimental.assert_not_called()
            with patch.dict(os.environ, {'ME4_COMPOUND_RETRIEVAL':'1'}), patch.object(agent,'retrieve',return_value=[]) as base, patch.object(agent,'retrieve_for_question',return_value=[]) as experimental:
                asyncio.run(answer_question('Who is A and what is B?',str(db)))
                experimental.assert_called_once(); base.assert_not_called()

    def test_reference_resolution_is_narrow_and_fails_closed(self):
        from me4.agent import resolve_followup
        history=['Who is the Harbor Institute director?']
        self.assertEqual(resolve_followup('What degree did that person earn?',history),'What degree did the Harbor Institute director earn?')
        self.assertIsNone(resolve_followup('What degree did that person earn?',[]))
        self.assertIsNone(resolve_followup('What is its price?',history))
