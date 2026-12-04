import math
import tempfile
import unittest
from pathlib import Path
from benchmarks.vidore_hr import index_corpus, metrics, page_id
from me4.documents import retrieve

class ViDoReBenchmarkTests(unittest.TestCase):
    def test_page_scoring_uses_graded_linear_gain_and_deduplication(self):
        ndcg, recall=metrics(['b','b','a'],{'a':2,'b':1,'c':0})
        expected=(1+2/math.log2(3))/(2+1/math.log2(3))
        self.assertAlmostEqual(ndcg,expected)
        self.assertEqual(recall,1)
        self.assertIsNone(metrics(['a'],{'a':0}))
    def test_batch_index_uses_standard_ingestion(self):
        docs=[{'corpus_id':i,'doc_id':f'doc{i}','page_number_in_doc':0,'markdown':f'specialterm{i}'} for i in range(401)]
        with tempfile.TemporaryDirectory() as tmp:
            db,count,empty=index_corpus(docs,Path(tmp))
            self.assertEqual((count,empty),(401,0))
            self.assertEqual(retrieve(str(db),'specialterm400')[0]['file'],page_id(docs[-1])+'.md')
