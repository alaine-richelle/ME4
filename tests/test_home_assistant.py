import asyncio
import io
import json
import unittest
import urllib.error

from me4.home_assistant import HomeAssistant


class Opener:
    def __init__(self, data=None, error=None):
        self.calls = []; self.data = data if data is not None else []; self.error = error
    def open(self, request, timeout):
        self.calls.append(request)
        if self.error: raise self.error
        data = json.dumps(self.data).encode()
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size): return data
        return Response()


class HomeAssistantTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 100
        self.env = {'ME4_HA_URL': 'https://ha.example', 'ME4_HA_TOKEN': 'test-placeholder',
                    'ME4_HA_LIGHT_ENTITY': 'light.study', 'ME4_HA_MEDIA_PLAYER_ENTITY': 'media_player.room',
                    'ME4_HA_CLIMATE_ENTITY': 'climate.room', 'ME4_HA_CLIMATE_UNIT': 'C',
                    'ME4_HA_WEATHER_ENTITY': 'weather.home', 'ME4_HA_NOTIFY_ENTITY': 'notify.phone'}
        self.opener = Opener()
        self.ha = HomeAssistant(self.env, lambda: self.now, self.opener)

    async def test_confirmation_required_for_lights_and_no_duplicate(self):
        answer = await self.ha.handle('turn on the lights')
        self.assertIn('confirm action', answer); self.assertEqual(self.opener.calls, [])
        first, second = await asyncio.gather(self.ha.handle('confirm action'), self.ha.handle('confirm action'))
        self.assertEqual(len(self.opener.calls), 1)
        self.assertIn('accepted', first); self.assertIn('no current action', second)
        request = self.opener.calls[0]
        self.assertTrue(request.full_url.endswith('/api/services/light/turn_on'))
        self.assertEqual(json.loads(request.data), {'entity_id': 'light.study'})

    async def test_expiry_cancel_and_intervening_question_prevent_send(self):
        await self.ha.handle('send a message hello there')
        self.now += 61
        self.assertIn('no current action', await self.ha.handle('confirm action'))
        await self.ha.handle('send a message hello there')
        await self.ha.handle('cancel action')
        self.assertIn('no current action', await self.ha.handle('confirm action'))
        await self.ha.handle('send a message hello there')
        self.assertIsNone(await self.ha.handle('what do the documents say'))
        self.assertIn('no current action', await self.ha.handle('confirm action'))
        self.assertEqual(self.opener.calls, [])

    async def test_message_review_and_media_climate_mapping(self):
        prompt = await self.ha.handle('send a message Synthetic hello')
        self.assertIn('Synthetic hello', prompt); self.assertIn('notify.phone', prompt)
        await self.ha.handle('confirm action')
        self.assertEqual(json.loads(self.opener.calls[-1].data)['message'], 'Synthetic hello')
        await self.ha.handle('set the volume to 40 percent'); await self.ha.handle('confirm action')
        self.assertEqual(json.loads(self.opener.calls[-1].data)['volume_level'], 0.4)
        await self.ha.handle('set the thermostat to 22 degrees celsius'); await self.ha.handle('confirm action')
        self.assertEqual(json.loads(self.opener.calls[-1].data)['temperature'], 22)

    async def test_alternative_light_and_media_phrases(self):
        self.assertIn('confirm action', await self.ha.handle('turn the lights off'))
        await self.ha.handle('confirm action')
        self.assertTrue(self.opener.calls[-1].full_url.endswith('/light/turn_off'))
        self.assertIn('confirm action', await self.ha.handle('turn the volume up'))
        await self.ha.handle('confirm action')
        self.assertTrue(self.opener.calls[-1].full_url.endswith('/media_player/volume_up'))

    async def test_weather_reads_current_configured_entity(self):
        self.opener.data = {'state': 'sunny', 'attributes': {'temperature': 25, 'temperature_unit': '°C'}}
        text = await self.ha.handle('what is the weather')
        self.assertIn('sunny', text); self.assertIn('25', text)
        self.assertEqual(self.opener.calls[0].get_method(), 'GET')

    async def test_missing_configuration_and_unencrypted_connection_are_rejected(self):
        self.env['ME4_HA_TOKEN'] = ''
        self.assertIn('token', (await self.ha.handle('turn on the lights')).lower())
        self.env['ME4_HA_TOKEN'] = 'test-placeholder'; self.env['ME4_HA_URL'] = 'http://ha.example:8123'
        self.assertIn('HTTPS', await self.ha.handle('turn on the lights'))
        self.assertEqual(self.opener.calls, [])

    async def test_timeout_does_not_retry_or_expose_details(self):
        self.opener.error = urllib.error.URLError('private detail')
        await self.ha.handle('pause music')
        answer = await self.ha.handle('confirm action')
        self.assertIn('check the device', answer.lower()); self.assertNotIn('private detail', answer)
        self.assertEqual(len(self.opener.calls), 1)
        self.assertIn('no current action', await self.ha.handle('confirm action'))

    async def test_document_question_cannot_trigger_action(self):
        self.assertIsNone(await self.ha.handle('What do the documents say about turning on lights?'))
        self.assertEqual(self.opener.calls, [])


if __name__ == '__main__': unittest.main()
