"""Create a fresh synthetic mixed-format ZIP and isolated index for a Pi demo."""
import argparse
import io
import json
from pathlib import Path
import zipfile

from me4.documents import ingest


def build(output):
    from docx import Document
    from pptx import Presentation
    from openpyxl import Workbook
    from reportlab.pdfgen import canvas
    from PIL import Image

    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    doc = Document(); doc.add_paragraph('Project Aurora testing lead is Dr. Mira Chen.')
    stream = io.BytesIO(); doc.save(stream); doc_bytes = stream.getvalue()
    presentation = Presentation(); slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = 'Project Aurora launch readiness is 25 March 2027.'
    stream = io.BytesIO(); presentation.save(stream); slide_bytes = stream.getvalue()
    workbook = Workbook(); sheet = workbook.active; sheet.title = 'Costs'
    sheet.append(['Project', 'Equipment USD']); sheet.append(['Aurora', 12000])
    stream = io.BytesIO(); workbook.save(stream); sheet_bytes = stream.getvalue()
    stream = io.BytesIO(); page = canvas.Canvas(stream)
    page.drawString(60, 700, 'Project Aurora review occurs on 18 March 2027.'); page.save(); pdf = stream.getvalue()
    stream = io.BytesIO(); page = canvas.Canvas(stream)
    page.drawInlineImage(Image.new('RGB', (20, 20), 'white'), 30, 30, 100, 100); page.save(); scan = stream.getvalue()
    archive = output / 'unseen.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        for name, data in [('overview.md', 'Project Aurora manager is Dr. Mira Chen.'),
                           ('budget.csv', 'project,budget_usd\nAurora,42000\n'), ('team.docx', doc_bytes),
                           ('timeline.pptx', slide_bytes), ('costs.xlsx', sheet_bytes), ('review.pdf', pdf),
                           ('scan.pdf', scan), ('broken.pdf', b'not a PDF'), ('unsupported.bin', b'unknown')]:
            z.writestr(name, data)
    report = ingest(str(archive), str(output / 'index.db'))
    return {'archive': str(archive), 'database': str(output / 'index.db'), 'report': report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, help='New directory; never overwrites an existing path')
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.output), indent=2))
    except FileExistsError:
        parser.error('output directory already exists; choose a new path')
    except ImportError:
        parser.error('install reportlab and Pillow in addition to the project dependencies')


if __name__ == '__main__':
    main()
