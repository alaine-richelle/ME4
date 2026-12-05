"""Optional integration checks with generated, synthetic office/PDF files."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from me4.documents import ingest, retrieve, read_units

class FormatTests(unittest.TestCase):
    def test_image_only_pdf_and_malformed_files_reported(self):
        try:
            from reportlab.pdfgen import canvas
            from PIL import Image
            import pypdf
        except ImportError as exc:
            self.skipTest(f'Optional image/PDF test dependency unavailable: {exc}')
        with tempfile.TemporaryDirectory() as root:
            pdf = io.BytesIO(); page = canvas.Canvas(pdf)
            page.drawInlineImage(Image.new('RGB', (20, 20), 'white'), 20, 20, width=100, height=100)
            page.save()
            archive = Path(root) / 'docs.zip'; db = str(Path(root) / 'index.db')
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('text.txt', 'Mercury launch Friday')
                z.writestr('scan.pdf', pdf.getvalue())
                z.writestr('broken.pdf', b'not a PDF')
                z.writestr('unknown.xyz', b'data')
            report = {item['file']: item['status'] for item in ingest(str(archive), db)}
            self.assertIn('OCR may be required', report['scan.pdf'])
            self.assertIn('unreadable', report['broken.pdf'])
            self.assertEqual(report['unknown.xyz'], 'unsupported')
            self.assertEqual([row['file'] for row in retrieve(db, 'Mercury')], ['text.txt'])

    def test_partial_pdf_keeps_page_numbers_and_reports_textless_page(self):
        try:
            from reportlab.pdfgen import canvas
            from PIL import Image
            import pypdf
        except ImportError as exc:
            self.skipTest(f'Optional image/PDF dependency unavailable: {exc}')
        with tempfile.TemporaryDirectory() as root:
            pdf = io.BytesIO(); c = canvas.Canvas(pdf)
            c.drawString(30, 700, 'Mercury launch Friday'); c.showPage()
            c.drawInlineImage(Image.new('RGB', (20, 20), 'white'), 20, 20, width=100, height=100); c.showPage()
            c.drawString(30, 700, 'Saturn review Tuesday'); c.save()
            archive = Path(root)/'docs.zip'; db = str(Path(root)/'index.db')
            with zipfile.ZipFile(archive, 'w') as z: z.writestr('ordered.pdf', pdf.getvalue())
            status = ingest(str(archive), db)[0]['status']
            self.assertIn('page 2', status); self.assertIn('OCR may be required', status)
            self.assertEqual(retrieve(db, 'Mercury')[0]['location'], 'page 1')
            self.assertEqual(retrieve(db, 'Saturn')[0]['location'], 'page 3')

    def test_pdf_page_exception_does_not_discard_other_pages(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        try:
            import pypdf
        except ImportError as exc:
            self.skipTest(str(exc))
        class Page:
            def __init__(self, text): self.text = text
            def extract_text(self):
                if self.text is None: raise ValueError('private parser detail')
                return self.text
        with patch('pypdf.PdfReader', return_value=SimpleNamespace(pages=[Page('first'), Page(None), Page('last')])):
            units = read_units('test.pdf', b'%PDF- synthetic')
        self.assertEqual(units, [('page 1','first'), ('page 2 (extraction failed)',''), ('page 3','last')])

    def test_docx_preserves_table_order(self):
        try:
            from docx import Document
        except ImportError as exc:
            self.skipTest(str(exc))
        d = Document(); d.add_paragraph('Before table')
        t = d.add_table(rows=1, cols=1); t.cell(0,0).text = 'Middle table'
        d.add_paragraph('After table'); out = io.BytesIO(); d.save(out)
        text = read_units('test.docx', out.getvalue())[0][1]
        self.assertLess(text.index('Before table'), text.index('Middle table'))
        self.assertLess(text.index('Middle table'), text.index('After table'))

    def test_csv_later_rows_keep_headers_and_locations(self):
        lines = ['Item,Price'] + [f'Product{i},{i}' for i in range(1, 25)]
        units = read_units('test.csv', '\n'.join(lines).encode())
        self.assertEqual(units[1][0], 'header row 1, rows 22-25')
        self.assertIn('Header: Item | Price', units[1][1])
        self.assertIn('Row 25: Product24 | 24', units[1][1])
        wide = ['Item,Details'] + [f'Product{i},' + 'x'*180 for i in range(12)]
        for location, text in read_units('wide.csv', '\n'.join(wide).encode()):
            self.assertIn('Header: Item | Details', text)
            self.assertLess(len(text), 1200)

    def test_office_and_pdf(self):
        try:
            from docx import Document
            from pptx import Presentation
            from openpyxl import Workbook
            from reportlab.pdfgen import canvas
            import pypdf
        except ImportError as exc:
            self.skipTest(f'Optional format-test dependency unavailable: {exc}')
        with tempfile.TemporaryDirectory() as root:
            d = Document(); d.add_paragraph('Mercury mission leader Ada')
            b = io.BytesIO(); d.save(b); doc = b.getvalue()
            p = Presentation(); slide = p.slides.add_slide(p.slide_layouts[1]); slide.shapes.title.text = 'Mercury launch Friday'
            table = slide.shapes.add_table(1, 2, 0, 0, 1000000, 1000000).table
            table.cell(0, 0).text = 'Saturn'; table.cell(0, 1).text = 'Orbit'
            b = io.BytesIO(); p.save(b); ppt = b.getvalue()
            w = Workbook(); w.active['A1'] = 'Topic'; w.active['A2'] = 'Mercury budget 50'; b = io.BytesIO(); w.save(b); xls = b.getvalue()
            b = io.BytesIO(); c = canvas.Canvas(b); c.drawString(80,700,'Mercury destination Mars'); c.save(); pdf = b.getvalue()
            archive = Path(root)/'sample.zip'; db = str(Path(root)/'db')
            with zipfile.ZipFile(archive,'w') as z:
                for name, content in [('a.docx',doc),('b.pptx',ppt),('c.xlsx',xls),('d.pdf',pdf)]: z.writestr(name,content)
            report = ingest(str(archive),db)
            self.assertTrue(all('indexed' in item['status'] for item in report))
            self.assertEqual({x['file'] for x in retrieve(db,'Mercury')},{'a.docx','b.pptx','c.xlsx','d.pdf'})
            self.assertEqual({x['location'] for x in retrieve(db,'Mercury')},{'document','slide 1','sheet Sheet, rows 2-2','page 1'})
            self.assertEqual(retrieve(db, 'Saturn')[0]['file'], 'b.pptx')
