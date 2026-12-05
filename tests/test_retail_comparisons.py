import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from openpyxl import Workbook
from me4.retail_comparisons import compare, matching_kind


class RetailComparisonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'fixture.zip'
        self.book = Workbook(); inv = self.book.active; inv.title = 'Inventory'
        inv.append(['Category', 'Unit Price (PHP)', 'Units Sold (30d)'])
        inv.append(['Drinks', 10, 5]); inv.append(['Food', 8, 4]); inv.append(['Drinks', 5, 4])
        sup = self.book.create_sheet('Suppliers')
        sup.append(['Name', 'Payment Terms (days)', 'Delivery Cycle', 'Rating (1-5)'])
        sup.append(['Alpha', 30, 'Daily', 4.8]); sup.append(['Beta', 15, 'Daily', 4.9])
        sup.append(['Gamma', 15, 'Daily', 4.8]); sup.append(['Other', 2, 'Weekly', 5])
        self.save()

    def save(self):
        b=io.BytesIO(); self.book.save(b)
        with zipfile.ZipFile(self.path, 'w') as z: z.writestr('book.xlsx',b.getvalue())

    def test_revenue_and_tied_supplier_sources(self):
        answer, citations = compare(self.path,'book.xlsx','revenue')
        self.assertIn('Drinks', answer); self.assertIn('70.00',answer); self.assertIn('A2:A4',citations[0])
        answer, citations = compare(self.path,'book.xlsx','supplier')
        self.assertIn('Beta',answer); self.assertIn('Gamma',answer); self.assertIn('15 days',answer)
        self.assertEqual(len(citations),3); self.assertIn('B3',citations[1])

    def test_missing_formula_or_invalid_data_fails_closed(self):
        self.book['Inventory']['B2']='=1+2'; self.save()
        with self.assertRaises(ValueError): compare(self.path,'book.xlsx','revenue')
        self.book['Inventory']['B2']=10; self.book['Suppliers']['B3']=None; self.save()
        with self.assertRaises(ValueError): compare(self.path,'book.xlsx','supplier')

    def test_intents_and_unsafe_path(self):
        self.assertEqual(matching_kind('Which category leads 30-day revenue?'),'revenue')
        self.assertEqual(matching_kind('A supplier delivers daily and rates 4.8 plus. Which has the shortest payment term?'),'supplier')
        self.assertIsNone(matching_kind('What is a category?'))
        self.assertIsNone(matching_kind('Which supplier delivers daily, rates under 4.8, and has the shortest payment term?'))
        with self.assertRaises(ValueError): compare(self.path,'../book.xlsx','revenue')
