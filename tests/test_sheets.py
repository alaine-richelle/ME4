import io,tempfile,unittest,zipfile
from pathlib import Path
from openpyxl import Workbook
from me4.sheets import query_sheet

class SheetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'data.zip'; w=Workbook(); s=w.active; s.title='Stock'
        s.append(['Item','Price','Formula']); s.append(['Milk',10,'=1+2']); s.append(['Bread',20,3]); s.append(['Milk',5,7])
        b=io.BytesIO(); w.save(b)
        with zipfile.ZipFile(self.path,'w') as z: z.writestr('book.xlsx',b.getvalue())
    def query(self, operation, column, **kw):
        return query_sheet(str(self.path),'book.xlsx','Stock',operation,column,**kw)
    def test_index_keeps_headers_rows_and_missing_formula_marker(self):
        from me4.documents import read_units
        with zipfile.ZipFile(self.path) as z: units = read_units('book.xlsx', z.read('book.xlsx'))
        text = '\n'.join(value for _, value in units)
        self.assertIn('A: Item', text)
        self.assertIn('A2: Milk', text)
        self.assertIn('C2: [formula result unavailable]', text)
        self.assertTrue(any('rows 2-' in location for location, _ in units))

    def test_lookup_and_sum_with_cell_locations(self):
        result=self.query('lookup','Price',match_column='Item',match_value='milk')
        self.assertEqual([x['cell'] for x in result['matches']],['B2','B4'])
        self.assertEqual(self.query('sum','Price',match_column='Item',match_value='milk')['value'],15)
        self.assertEqual(self.query('count','Item')['value'],3)
    def test_missing_formula_cache_fails_closed(self):
        with self.assertRaisesRegex(ValueError,'B2|C2'): self.query('sum','Formula')
    def test_invalid_selection_rejected(self):
        with self.assertRaises(ValueError): self.query('sum','Item')
        with self.assertRaises(ValueError): self.query('lookup','missing')
        with self.assertRaises(ValueError): query_sheet(str(self.path),'../book.xlsx','Stock','lookup','Item')

    def test_spoken_lookup_uses_real_workbook(self):
        import asyncio, os
        from unittest.mock import patch
        from me4.agent import answer_question
        settings = {'ME4_SHEET_ARCHIVE': str(self.path), 'ME4_SHEET_FILE': 'book.xlsx', 'ME4_SHEET_NAME': 'Stock'}
        with patch.dict(os.environ, settings):
            answer, citations = asyncio.run(answer_question('spreadsheet sum Price where Item equals Milk', 'unused.db'))
        self.assertIn('15 [E1] [E2]', answer)
        self.assertIn('cell B2', citations[0]); self.assertIn('cell B4', citations[1])
