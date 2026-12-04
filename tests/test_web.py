import asyncio
import unittest
from types import SimpleNamespace as Obj
from me4.web import search_web

class WebTests(unittest.TestCase):
    def run_search(self, annotations):
        class Responses:
            async def create(self, **kwargs):
                self.kwargs = kwargs
                content = Obj(type='output_text', text='The answer is 42.', annotations=annotations)
                return Obj(output=[Obj(type='message', content=[content])])
        r = Responses()
        answer = asyncio.run(search_web('question', Obj(responses=r)))
        self.assertEqual(r.kwargs['tools'], [{'type':'web_search'}])
        self.assertEqual(r.kwargs['tool_choice'], 'required')
        return answer
    def test_annotated_web_result(self):
        a = Obj(type='url_citation', url='https://example.org/a', title='Source', start_index=0, end_index=17)
        text, sources = self.run_search([a])
        self.assertIn('[E1]', text); self.assertIn('https://example.org/a', sources[0])
    def test_missing_or_unsafe_citation_fails_closed(self):
        a = Obj(type='url_citation', url='file:///secret', title='bad', start_index=0, end_index=4)
        text, sources = self.run_search([a])
        self.assertIn('could not find', text); self.assertEqual(sources, [])

    def test_uncited_extra_web_part_fails_closed(self):
        class Responses:
            async def create(self,**kwargs):
                a=Obj(type='url_citation',url='https://example.org',title='Source',start_index=0,end_index=5)
                return Obj(output=[Obj(type='message',content=[Obj(type='output_text',text='Fact.',annotations=[a]),Obj(type='output_text',text='Another unsupported fact.',annotations=[])])])
        answer,sources=asyncio.run(search_web('question',Obj(responses=Responses())))
        self.assertIn('could not verify a fully cited answer',answer)
        self.assertNotIn('Another unsupported fact',answer)
        self.assertEqual(len(sources),1); self.assertIn('[E1]',answer)
