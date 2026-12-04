import unittest
from me4.tasks import SessionList

class TaskTests(unittest.TestCase):
    def test_clear_needs_confirmation_and_cancel_keeps_items(self):
        t = SessionList()
        self.assertIn('Added', t.handle('add milk to my list'))
        self.assertIn('confirm clear list', t.handle('clear my list'))
        self.assertIn('not cleared', t.handle('cancel'))
        self.assertIn('milk', t.handle('show my list'))
        self.assertIn('pending', t.handle('confirm clear list'))
        t.handle('clear my list')
        self.assertIn('cleared', t.handle('confirm clear list'))
        self.assertIn('empty', t.handle('read my list'))
    def test_unrelated_request_cancels_confirmation(self):
        t = SessionList(); t.handle('add milk to list'); t.handle('clear list')
        self.assertIsNone(t.handle('What do the documents say?'))
        self.assertIn('pending', t.handle('confirm clear list'))
        self.assertIn('milk', t.handle('show my list'))
