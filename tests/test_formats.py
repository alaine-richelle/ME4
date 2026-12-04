"""Optional integration checks with generated, synthetic office/PDF files."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from me4.documents import ingest, retrieve

class FormatTests(unittest.TestCase):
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
            b = io.BytesIO(); p.save(b); ppt = b.getvalue()
            w = Workbook(); w.active['A1'] = 'Mercury budget 50'; b = io.BytesIO(); w.save(b); xls = b.getvalue()
            b = io.BytesIO(); c = canvas.Canvas(b); c.drawString(80,700,'Mercury destination Mars'); c.save(); pdf = b.getvalue()
            archive = Path(root)/'sample.zip'; db = str(Path(root)/'db')
            with zipfile.ZipFile(archive,'w') as z:
                for name, content in [('a.docx',doc),('b.pptx',ppt),('c.xlsx',xls),('d.pdf',pdf)]: z.writestr(name,content)
            report = ingest(str(archive),db)
            self.assertTrue(all('indexed' in item['status'] for item in report))
            self.assertEqual({x['file'] for x in retrieve(db,'Mercury')},{'a.docx','b.pptx','c.xlsx','d.pdf'})
            self.assertEqual({x['location'] for x in retrieve(db,'Mercury')},{'document','slide 1','sheet Sheet','page 1'})
