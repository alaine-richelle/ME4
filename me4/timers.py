"""Bounded, session-only timers, alarms and reminders."""
from datetime import datetime, timedelta
import re
import time

NUMBERS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
           'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10}
NUMBER = r'(?:\d{1,5}|one|two|three|four|five|six|seven|eight|nine|ten)'


class SessionTimers:
    def __init__(self, monotonic=time.monotonic, now=datetime.now):
        self.monotonic, self.now = monotonic, now
        self.entries = {}

    def handle(self, text):
        text = text.strip().rstrip(' .!?')
        match = re.fullmatch(r'(?:set|start) (?:a )?timer for (' + NUMBER + r') (seconds?|minutes?|hours?)', text, re.I)
        if match:
            seconds = self._duration(match.group(1), match.group(2))
            return self._set('timer', seconds, 'Timer finished.')
        match = re.fullmatch(r'remind me to (.{1,120}?) in (' + NUMBER + r') (seconds?|minutes?|hours?)', text, re.I)
        if match:
            seconds = self._duration(match.group(2), match.group(3))
            return self._set('reminder', seconds, 'Reminder: ' + match.group(1).strip())
        match = re.fullmatch(r'set (?:an? )?alarm for (\d{1,2})(?::(\d{2}))?(?:\s*(am|pm))?', text, re.I)
        if match:
            hour, minute, period = int(match.group(1)), int(match.group(2) or '0'), match.group(3)
            if minute > 59 or (period and not 1 <= hour <= 12) or (not period and hour > 23):
                return 'That alarm time is invalid. Say a time such as 7:30 am.'
            if period: hour = hour % 12 + (12 if period.casefold() == 'pm' else 0)
            now = self.now(); target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target <= now: target += timedelta(days=1)
            return self._set('alarm', (target - now).total_seconds(), 'Alarm: the requested time has arrived.',
                             f"Alarm set for {target.strftime('%I:%M %p')} local time.")
        match = re.fullmatch(r'(?:cancel|stop) (?:the |my )?(timer|alarm|reminder)', text, re.I)
        if match:
            kind = match.group(1).casefold()
            if self.entries.pop(kind, None) is None: return f'No {kind} is set.'
            return f'The {kind} was cancelled.'
        if re.fullmatch(r'(?:show|list) (?:my )?(?:timers|alarms|reminders)', text, re.I):
            if not self.entries: return 'No session timers, alarms or reminders are set.'
            return 'Active session items: ' + ', '.join(sorted(self.entries)) + '.'
        return None

    @staticmethod
    def _duration(value, unit):
        factor = 3600 if unit.lower().startswith('hour') else 60 if unit.lower().startswith('minute') else 1
        return (NUMBERS[value.casefold()] if value.casefold() in NUMBERS else int(value)) * factor

    def _set(self, kind, seconds, message, confirmation=None):
        if not 1 <= seconds <= 86400:
            return 'Choose a duration from one second to 24 hours.'
        if kind in self.entries:
            return f'A {kind} is already set. Cancel it before setting another.'
        self.entries[kind] = (self.monotonic() + seconds, message)
        return confirmation or f'{kind.capitalize()} set for {int(seconds)} seconds. It lasts only while this voice session is running.'

    def pop_due(self):
        now = self.monotonic(); due = []
        for kind, (deadline, message) in list(self.entries.items()):
            if now >= deadline:
                due.append(message); del self.entries[kind]
        return due
