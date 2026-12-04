import tempfile
import unittest
from pathlib import Path

from benchmarks.mixed_voice_smoke import build
from me4.documents import retrieve


class MixedVoiceSmokeTests(unittest.TestCase):
    def test_fresh_archive_and_no_overwrite(self):
        try:
            import docx, pptx, openpyxl, reportlab, PIL, pypdf
        except ImportError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'new'
            result = build(root)
            report = {item['file']: item['status'] for item in result['report']}
            self.assertEqual(sum('indexed' in value for value in report.values()), 6)
            self.assertIn('OCR may be required', report['scan.pdf'])
            self.assertIn('unreadable', report['broken.pdf'])
            self.assertEqual(report['unsupported.bin'], 'unsupported')
            files = {row['file'] for row in retrieve(result['database'], 'Project Aurora manager budget')}
            self.assertTrue({'overview.md', 'budget.csv'}.issubset(files))
            with self.assertRaises(FileExistsError): build(root)


if __name__ == '__main__': unittest.main()
