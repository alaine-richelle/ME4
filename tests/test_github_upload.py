import io
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch

from me4.github_upload import review, upload, UploadValidationError, UploadFailure


class GitHubUploadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.source = self.root / 'summary.md'
        self.source.write_text('Synthetic summary for review.\n')

    def prepared(self):
        return review(str(self.source), None, 'example/repo', 'reports/summary.md', 'main')

    def test_explicit_matching_confirmation_and_no_overwrite(self):
        reviewed, content = self.prepared()
        class Opener:
            def __init__(self): self.request = None
            def open(self, request, timeout):
                self.request = request
                class Response:
                    status = 201
                    def __enter__(self): return self
                    def __exit__(self, *args): pass
                return Response()
        opener = Opener()
        with self.assertRaises(UploadValidationError): upload(reviewed, content, 'wrong', 'placeholder', opener)
        self.assertIsNone(opener.request)
        result = upload(reviewed, content, reviewed['confirmation'], 'placeholder', opener)
        self.assertIn('confirmed creation', result)
        self.assertEqual(opener.request.get_method(), 'PUT')
        self.assertTrue(opener.request.full_url.startswith('https://api.github.com/repos/example/repo/contents/'))
        self.assertNotIn('sha', json.loads(opener.request.data))

    def test_changed_content_or_destination_invalidates_confirmation(self):
        reviewed, content = self.prepared(); original = reviewed['confirmation']
        reviewed['destination'] = 'other.md'
        with self.assertRaises(UploadValidationError): upload(reviewed, content, original, 'placeholder')
        reviewed, content = self.prepared()
        with self.assertRaises(UploadValidationError): upload(reviewed, content + b'x', reviewed['confirmation'], 'placeholder')
        with self.assertRaises(UploadValidationError): upload(reviewed, content, reviewed['confirmation'], '')

    def test_conflict_and_network_failures_are_sanitized(self):
        reviewed, content = self.prepared()
        class Opener:
            def open(self, request, timeout):
                raise urllib.error.HTTPError(request.full_url, 409, 'private detail', {}, io.BytesIO())
        with self.assertRaises(UploadFailure) as caught:
            upload(reviewed, content, reviewed['confirmation'], 'placeholder', Opener())
        self.assertIn('No overwrite', str(caught.exception)); self.assertNotIn('private detail', str(caught.exception))
        class Network:
            def open(self, request, timeout): raise urllib.error.URLError('private connection detail')
        with self.assertRaises(UploadFailure) as caught:
            upload(reviewed, content, reviewed['confirmation'], 'placeholder', Network())
        self.assertIn('Check whether the file was created', str(caught.exception))
        self.assertNotIn('private connection detail', str(caught.exception))

    def test_preview_does_not_show_content_unless_requested(self):
        from me4.cli import main
        argv = ['me4', 'github-upload', 'preview', '--source', str(self.source), '--repository', 'example/repo',
                '--destination', 'reports/summary.md', '--branch', 'main']
        out = io.StringIO()
        with patch('sys.argv', argv), redirect_stdout(out): main()
        self.assertNotIn('Synthetic summary for review.', out.getvalue())
        self.assertIn('confirmation', out.getvalue())
        out = io.StringIO()
        with patch('sys.argv', argv + ['--show']), redirect_stdout(out): main()
        self.assertIn('Synthetic summary for review.', out.getvalue())

    def test_untrusted_zip_and_sensitive_content_are_rejected(self):
        archive = self.root / 'docs.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('safe.txt', 'synthetic'); z.writestr('../escape.txt', 'x')
        with self.assertRaises(UploadValidationError): review(str(archive), 'safe.txt', 'example/repo', 'safe.txt', 'main')
        self.source.write_text('password' + '=' + 'x' * 16)
        with self.assertRaises(UploadValidationError): self.prepared()
        with self.assertRaises(UploadValidationError): review(str(self.source), None, 'example/repo', '../escape.txt', 'main')
        with self.assertRaises(UploadValidationError): review(str(self.source), None, 'example/repo', 'PROMPT.md', 'main')

    def test_local_symlink_is_rejected(self):
        link = self.root / 'selected.md'
        link.symlink_to(self.source)
        with self.assertRaises(UploadValidationError):
            review(str(link), None, 'example/repo', 'selected.md', 'main')


if __name__ == '__main__':
    unittest.main()
