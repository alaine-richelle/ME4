"""Explicit responses for common action requests without configured integrations."""
import re


def unsupported_action(question):
    text = re.sub(r'^\s*(?:(?:please|can you|could you)\s+)?', '', question, flags=re.I)
    patterns = (
        (r'^(?:(?:play|pause|resume|skip)\b|stop\s+(?:the\s+)?(?:music|song|track|media)\b|(?:turn|set|increase|decrease|change|raise|lower)\s+(?:the\s+)?volume\b|volume\s+(?:up|down)\b)',
         'I cannot control media or speaker volume; a configured media service or device integration is needed.'),
        (r'^(?:(?:turn|switch|set|dim|change)\s+(?:(?:on|off)\s+)?(?:(?:the|my)\s+)?lights?\b|lights?\s+(?:on|off|dim)\b)',
         'I cannot control lights; a configured lighting device and integration are needed.'),
        (r'^(?:set|change|adjust|increase|decrease|raise|lower)\s+(?:the\s+)?(?:thermostat|temperature)\b',
         'I cannot control a thermostat; a configured device and integration are needed.'),
        (r'^(?:set|start|cancel|create)\s+(?:(?:a|an|the|my)\s+)?(?:timer|alarm)\b',
         'I cannot set timers or alarms in this version.'),
        (r'^(?:remind\s+me\b|(?:set|create|cancel)\s+(?:(?:a|the|my)\s+)?reminder\b)',
         'I cannot schedule reminders. The session list can store items temporarily while voice mode is running.'),
        (r'^(?:call|phone|text|message|send\s+(?:(?:a|an)\s+)?(?:message|email))\b',
         'Calling or messaging needs a configured integration and explicit confirmation. This version supports only its configured contact, not arbitrary contacts.'),
        (r'^(?:what(?:\s+is|\x27s)\s+the\s+weather|(?:check|tell\s+me)\s+(?:the\s+)?weather)\b',
         'I cannot check weather directly. You can explicitly ask me to search the web for weather in a named place; web results need source review.'),
    )
    for pattern, answer in patterns:
        if re.match(pattern, text, re.I):
            return answer
    return None
