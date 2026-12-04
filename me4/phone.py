"""One-way calls and SMS to one explicitly configured Twilio number."""
import base64
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


class PhoneError(Exception):
    pass


def prepare_phone_action(text, env):
    call = re.fullmatch(r'call (?:the )?configured contact and say (.{1,160})', text, re.I)
    sms = re.fullmatch(r'send (?:an? )?(?:sms|text message) (.{1,160})', text, re.I)
    if not call and not sms: return None
    if env.get('ME4_TWILIO_ENABLED') != '1':
        raise PhoneError('Phone actions are disabled. Configure and explicitly enable the Twilio integration first.')
    account = env.get('TWILIO_ACCOUNT_SID', '')
    key = env.get('TWILIO_API_KEY_SID', '')
    secret = env.get('TWILIO_API_KEY_SECRET', '')
    sender = env.get('ME4_TWILIO_FROM', '')
    recipient = env.get('ME4_TWILIO_TO', '')
    if not re.fullmatch(r'AC[0-9a-fA-F]{32}', account) or not re.fullmatch(r'SK[0-9a-fA-F]{32}', key) or not secret:
        raise PhoneError('Twilio credentials are missing or invalid. Check the private credentials file.')
    if not re.fullmatch(r'\+[1-9][0-9]{7,14}', sender) or not re.fullmatch(r'\+[1-9][0-9]{7,14}', recipient):
        raise PhoneError('Configure sender and recipient phone numbers in international E.164 format.')
    message = (call or sms).group(1).strip()
    if not message or any(ord(char) < 32 or ord(char) in (0xfffe, 0xffff) for char in message):
        raise PhoneError('The message must be short plain text without control characters.')
    kind = 'call' if call else 'sms'
    description = f"{'Place an automated one-way spoken call to' if call else 'Send an SMS to'} {recipient} with the message “{message}”"
    return {'provider': 'twilio', 'account': account, 'key': key, 'secret': secret,
            'from': sender, 'to': recipient, 'message': message, 'kind': kind}, description


def send_phone_action(pending, opener):
    path = 'Calls.json' if pending['kind'] == 'call' else 'Messages.json'
    url = f"https://api.twilio.com/2010-04-01/Accounts/{pending['account']}/{path}"
    body = {'From': pending['from'], 'To': pending['to']}
    if pending['kind'] == 'call':
        response = ET.Element('Response')
        ET.SubElement(response, 'Say').text = 'This is an automated call.'
        ET.SubElement(response, 'Say').text = pending['message']
        body['Twiml'] = ET.tostring(response, encoding='unicode')
    else:
        body['Body'] = pending['message']
    auth = base64.b64encode((pending['key'] + ':' + pending['secret']).encode()).decode('ascii')
    request = urllib.request.Request(url, method='POST', data=urllib.parse.urlencode(body).encode(),
        headers={'Authorization': 'Basic ' + auth, 'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with opener.open(request, timeout=8) as result:
            if result.status != 201:
                raise PhoneError('Twilio did not confirm acceptance. Check the service before retrying.')
    except urllib.error.HTTPError as exc:
        status = exc.code; exc.close()
        if status in (401, 403): raise PhoneError('Twilio denied access. Check the private credentials and permissions.') from None
        if status == 429: raise PhoneError('Twilio rate limit reached. Check usage before retrying.') from None
        raise PhoneError('Twilio could not confirm the result. Check the call or message history before retrying.') from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise PhoneError('Twilio could not be reached or timed out. Check call or message history before retrying.') from None
    return 'Twilio accepted the request. Delivery or call completion is not verified.'
