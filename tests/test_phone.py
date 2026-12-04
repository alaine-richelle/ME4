import asyncio
import unittest
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET

from me4.home_assistant import HomeAssistant


class FakeOpener:
    def __init__(self, error=None): self.calls = []; self.error = error
    def open(self, request, timeout):
        self.calls.append(request)
        if self.error: raise self.error
        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *args): pass
        return Response()


class PhoneTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.env = {'ME4_TWILIO_ENABLED': '1', 'TWILIO_ACCOUNT_SID': 'AC' + 'a' * 32,
                    'TWILIO_API_KEY_SID': 'SK' + 'b' * 32, 'TWILIO_API_KEY_SECRET': 'test-placeholder',
                    'ME4_TWILIO_FROM': '+12025550101', 'ME4_TWILIO_TO': '+12025550102'}
        self.now = 100; self.opener = FakeOpener()
        self.actions = HomeAssistant(self.env, lambda: self.now, self.opener)

    async def test_one_way_call_requires_explicit_confirmation_and_escapes_message(self):
        prompt = await self.actions.handle('call the configured contact and say Hello <friend>')
        self.assertIn('+12025550102', prompt); self.assertIn('Hello <friend>', prompt)
        self.assertEqual(self.opener.calls, [])
        answer = await self.actions.handle('confirm action')
        self.assertIn('accepted', answer); self.assertIn('not verified', answer)
        self.assertEqual(len(self.opener.calls), 1)
        request = self.opener.calls[0]
        self.assertTrue(request.full_url.startswith('https://api.twilio.com/'))
        body = urllib.parse.parse_qs(request.data.decode())
        root = ET.fromstring(body['Twiml'][0])
        self.assertEqual([item.tag for item in root], ['Say', 'Say'])
        self.assertEqual(root[1].text, 'Hello <friend>')

    async def test_sms_expiry_and_no_automatic_retry(self):
        await self.actions.handle('send sms Hello')
        self.now += 61
        self.assertIn('no current action', await self.actions.handle('confirm action'))
        self.assertEqual(self.opener.calls, [])
        self.now += 1; self.opener.error = urllib.error.URLError('private detail')
        await self.actions.handle('send sms Hello')
        answer = await self.actions.handle('confirm action')
        self.assertIn('history before retrying', answer); self.assertNotIn('private detail', answer)
        self.assertEqual(len(self.opener.calls), 1)
        self.assertIn('no current action', await self.actions.handle('confirm action'))

    async def test_disabled_or_invalid_numbers_make_no_request(self):
        self.env['ME4_TWILIO_ENABLED'] = '0'
        self.assertIn('disabled', await self.actions.handle('send sms Hello'))
        self.env['ME4_TWILIO_ENABLED'] = '1'; self.env['ME4_TWILIO_TO'] = 'not-a-number'
        self.assertIn('international', await self.actions.handle('send sms Hello'))
        self.assertEqual(self.opener.calls, [])


if __name__ == '__main__': unittest.main()
