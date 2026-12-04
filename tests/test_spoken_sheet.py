import asyncio
import os
import unittest
from unittest.mock import patch

from me4.errors import MissingCachedFormula
from me4.spoken_sheet import answer_spreadsheet


class SpokenSheetTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'ME4_SHEET_ARCHIVE': '/trusted.zip',
                                         'ME4_SHEET_FILE': 'book.xlsx', 'ME4_SHEET_NAME': 'Stock'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_explicit_lookup_and_cell_citations(self):
        result = {'matches': [{'value': '10', 'cell': 'B2'}, {'value': '5', 'cell': 'B4'}]}
        with patch('me4.sheets.query_sheet', return_value=result) as query:
            text, sources = asyncio.run(answer_spreadsheet('Spreadsheet lookup Price where Item equals Milk'))
        self.assertEqual(query.call_args.args[3:], ('lookup', 'Price', 'Item', 'Milk'))
        self.assertIn('10 [E1]', text)
        self.assertIn('cell B4', sources[1])

    def test_aggregate_and_unbounded_results(self):
        with patch('me4.sheets.query_sheet', return_value={'value': 15, 'cells': ['B2', 'B4']}):
            text, sources = asyncio.run(answer_spreadsheet('Spreadsheet sum Price'))
        self.assertIn('15 [E1] [E2]', text)
        self.assertEqual(len(sources), 2)
        with patch('me4.sheets.query_sheet', return_value={'value': 21, 'cells': ['B2'] * 21}):
            text, sources = asyncio.run(answer_spreadsheet('Spreadsheet count Price'))
        self.assertIn('Too many', text)
        self.assertEqual(sources, [])

    def test_missing_cache_and_no_accidental_dispatch(self):
        with patch('me4.sheets.query_sheet', side_effect=MissingCachedFormula('C2')):
            text, _ = asyncio.run(answer_spreadsheet('Spreadsheet sum Formula'))
        self.assertIn('C2', text)
        self.assertIsNone(asyncio.run(answer_spreadsheet('What does the spreadsheet say?')))
        with patch.dict(os.environ, {'ME4_SHEET_ARCHIVE': ''}):
            text, _ = asyncio.run(answer_spreadsheet('Spreadsheet lookup Price'))
        self.assertIn('not configured', text)


if __name__ == '__main__':
    unittest.main()
