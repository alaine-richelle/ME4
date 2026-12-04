"""Explicitly confirmed, allowlisted Home Assistant actions for voice sessions."""
import asyncio
import ipaddress
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request


class IntegrationError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None


class HomeAssistant:
    def __init__(self, environment=None, monotonic=time.monotonic, opener=None):
        self.env = os.environ if environment is None else environment
        self.monotonic = monotonic
        self.opener = opener or urllib.request.build_opener(NoRedirect())
        self.pending = None

    def _configuration(self, domain):
        entity = self.env.get('ME4_HA_' + domain.upper() + '_ENTITY', '').strip()
        if not re.fullmatch(re.escape(domain) + r'\.[a-z0-9_]+', entity):
            raise IntegrationError(f'Configure a valid {domain} entity in trusted settings first.')
        url = self.env.get('ME4_HA_URL', '').strip().rstrip('/')
        token = self.env.get('ME4_HA_TOKEN', '')
        try:
            parsed = urllib.parse.urlsplit(url)
            port = parsed.port
        except ValueError:
            raise IntegrationError('Home Assistant URL is invalid; check trusted settings.') from None
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or
            parsed.path not in ('', '/') or parsed.query or parsed.fragment or (port is not None and not 1 <= port <= 65535)):
            raise IntegrationError('Use an HTTP or HTTPS Home Assistant base URL without credentials or a path.')
        try: loopback = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError: loopback = parsed.hostname.casefold() == 'localhost'
        if parsed.scheme == 'http' and not loopback and self.env.get('ME4_HA_ALLOW_INSECURE') != '1':
            raise IntegrationError('Use HTTPS, or explicitly allow unencrypted local HTTP in trusted settings.')
        if not token:
            raise IntegrationError('Set the Home Assistant token in the private credentials file.')
        return url, token, entity

    def _request(self, url, token, method, path, body=None):
        request = urllib.request.Request(url + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        try:
            with self.opener.open(request, timeout=8) as response:
                raw = response.read(65537)
                if len(raw) > 65536: raise IntegrationError('Home Assistant response was too large. Check the device before retrying.')
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            status = exc.code; exc.close()
            if status in (401, 403): raise IntegrationError('Home Assistant denied access. Check the private token and permissions.') from None
            if status == 404: raise IntegrationError('Home Assistant could not find the entity or action. Check its configuration.') from None
            raise IntegrationError('Home Assistant could not confirm the result. Check the device or service before retrying.') from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise IntegrationError('Could not reach Home Assistant or the request timed out. For actions, check the device before retrying.') from None
        except (ValueError, UnicodeError):
            raise IntegrationError('Home Assistant returned an unreadable response. Check the device before retrying an action.') from None

    async def handle(self, question):
        text = question.strip().rstrip(' .!?')
        text = re.sub(r'^(?:please|can you|could you)\s+', '', text, flags=re.I)
        if re.fullmatch(r'cancel action', text, re.I):
            self.pending = None
            return 'Pending action cancelled.'
        if re.fullmatch(r'confirm action', text, re.I):
            pending = self.pending; self.pending = None
            if pending is None or self.monotonic() > pending['expires']:
                return 'There is no current action to confirm. Please request it again.'
            if pending.get('provider') == 'twilio':
                from .phone import send_phone_action, PhoneError
                try:
                    return await asyncio.to_thread(send_phone_action, pending, self.opener)
                except PhoneError as exc:
                    return str(exc)
            try:
                await asyncio.to_thread(self._request, pending['url'], pending['token'], 'POST',
                    '/api/services/' + pending['domain'] + '/' + pending['service'], pending['data'])
            except IntegrationError as exc:
                return str(exc)
            return 'Home Assistant accepted the action. Check the device or service for the result.'
        self.pending = None
        from .phone import prepare_phone_action, PhoneError
        try:
            phone = prepare_phone_action(text, self.env)
        except PhoneError as exc:
            return str(exc)
        if phone is not None:
            pending, description = phone
            pending['expires'] = self.monotonic() + 60
            self.pending = pending
            return f'{description}. Say confirm action within 60 seconds, or say cancel action.'
        if re.fullmatch(r'(?:what(?: is|\x27s) the weather|how(?: is|\x27s) the weather|check the weather)', text, re.I):
            try:
                url, token, entity = self._configuration('weather')
                result = await asyncio.to_thread(self._request, url, token, 'GET', '/api/states/' + entity)
                state = result.get('state') if isinstance(result, dict) else None
                attrs = result.get('attributes', {}) if isinstance(result, dict) else {}
                if not isinstance(attrs, dict) or not isinstance(state, str) or not re.fullmatch(r'[a-z_-]{1,40}', state) or state in ('unknown', 'unavailable'):
                    return 'The configured Home Assistant weather reading is unavailable.'
                temp = attrs.get('temperature'); unit = attrs.get('temperature_unit')
                if isinstance(temp, (int, float)) and not isinstance(temp, bool) and math.isfinite(temp) and -150 <= temp <= 150 and unit in ('°C', '°F', 'C', 'F'):
                    return f'Home Assistant reports {state} and {temp} degrees {unit}. Check the weather source for updates.'
                return f'Home Assistant reports {state}. Temperature is unavailable.'
            except IntegrationError as exc:
                return str(exc)
        action = self._parse(text)
        if action is None: return None
        domain, service, data, description = action
        try:
            url, token, entity = self._configuration(domain)
        except IntegrationError as exc:
            return str(exc)
        if domain == 'climate' and self.env.get('ME4_HA_CLIMATE_UNIT', '').upper() != 'C':
            return 'Set ME4_HA_CLIMATE_UNIT=C only after verifying the thermostat uses Celsius.'
        data['entity_id'] = entity
        self.pending = {'domain': domain, 'service': service, 'data': data, 'url': url, 'token': token,
                        'expires': self.monotonic() + 60}
        return f'{description} on {entity}. Say confirm action within 60 seconds, or say cancel action.'

    @staticmethod
    def _parse(text):
        lower = text.casefold()
        if re.fullmatch(r'(?:(?:turn on|switch on) (?:the )?lights?|(?:turn|switch) (?:the )?lights? on)', lower):
            return 'light', 'turn_on', {}, 'Turn on the lights'
        if re.fullmatch(r'(?:(?:turn off|switch off) (?:the )?lights?|(?:turn|switch) (?:the )?lights? off)', lower):
            return 'light', 'turn_off', {}, 'Turn off the lights'
        m = re.fullmatch(r'(?:dim|set) (?:the )?lights? to (\d{1,3}) percent', lower)
        if m and 1 <= int(m.group(1)) <= 100:
            value = int(m.group(1)); return 'light', 'turn_on', {'brightness_pct': value}, f'Set light brightness to {value} percent'
        m = re.fullmatch(r'(?:set|change) (?:the )?lights? to (red|blue|green|white|yellow|orange|purple)', lower)
        if m:
            color = m.group(1); return 'light', 'turn_on', {'color_name': color}, f'Set the light color to {color}'
        services = {'play music': ('media_play', 'Resume the media player'), 'pause music': ('media_pause', 'Pause the media player'),
                    'skip track': ('media_next_track', 'Skip to the next track'), 'previous track': ('media_previous_track', 'Go to the previous track'),
                    'volume up': ('volume_up', 'Increase the media volume'), 'volume down': ('volume_down', 'Decrease the media volume')}
        aliases = {'play the music': 'play music', 'pause the music': 'pause music', 'skip the track': 'skip track',
                   'next track': 'skip track', 'turn the volume up': 'volume up', 'turn the volume down': 'volume down'}
        lower = aliases.get(lower, lower)
        if lower in services:
            service, description = services[lower]; return 'media_player', service, {}, description
        m = re.fullmatch(r'set (?:the )?volume to (\d{1,3}) percent', lower)
        if m and 0 <= int(m.group(1)) <= 100:
            value = int(m.group(1)); return 'media_player', 'volume_set', {'volume_level': value / 100}, f'Set media volume to {value} percent'
        m = re.fullmatch(r'set (?:the )?thermostat to (\d{1,2}(?:\.\d)?) degrees? celsius', lower)
        if m and 10 <= float(m.group(1)) <= 35:
            value = float(m.group(1)); return 'climate', 'set_temperature', {'temperature': value}, f'Set the thermostat to {value:g} degrees Celsius'
        m = re.fullmatch(r'send (?:a )?message (.{1,180})', text, re.I)
        if m:
            message = m.group(1).strip()
            if not message or any(ord(char) < 32 for char in message): return None
            return 'notify', 'send_message', {'message': message}, f'Send the message “{message}”'
        return None
