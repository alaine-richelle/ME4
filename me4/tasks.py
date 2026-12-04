"""Explicit, session-only list commands; never executed from document excerpts."""
import re

class SessionList:
    def __init__(self):
        self.items = []
        self.confirm_clear = False

    def handle(self, utterance):
        text = utterance.strip()
        normalized = re.sub(r'[.!?]+$', '', text).strip()
        if self.confirm_clear:
            self.confirm_clear = False
            if normalized.lower() == 'confirm clear list':
                self.items.clear()
                return 'The session list has been cleared.'
            if normalized.lower() in ('cancel', 'no', 'do not clear'):
                return 'The session list was not cleared.'
            # Any other request cancels the pending operation and is interpreted anew.
        match = re.fullmatch(r'add (.{1,200}) to (?:my |the )?list', normalized, re.I)
        if match:
            if len(self.items) >= 50:
                return 'The session list is full. Clear it before adding more items.'
            self.items.append(match.group(1))
            return 'Added to your session list.'
        if re.fullmatch(r'(?:show|read|what is on) (?:my |the )?list', normalized, re.I):
            return 'Your session list contains: ' + '; '.join(self.items) if self.items else 'Your session list is empty.'
        if re.fullmatch(r'clear (?:my |the )?list', normalized, re.I):
            if not self.items:
                return 'Your session list is already empty.'
            self.confirm_clear = True
            return 'This will delete all items in your session list. Say confirm clear list to proceed, or say cancel.'
        if normalized.lower() == 'confirm clear list':
            return 'There is no pending request to clear the list.'
        return None
