from datetime import datetime
import unittest
from me4.timers import SessionTimers


class TimerTests(unittest.TestCase):
    def setUp(self):
        self.ticks = 100.0
        self.timers = SessionTimers(lambda: self.ticks, lambda: datetime(2026, 12, 4, 20, 0))

    def test_timer_and_reminder_fire_once(self):
        self.assertIn('60 seconds', self.timers.handle('Set a timer for one minute'))
        self.assertIn('10 seconds', self.timers.handle('remind me to stretch in 10 seconds'))
        self.ticks += 10
        self.assertEqual(self.timers.pop_due(), ['Reminder: stretch'])
        self.ticks += 50
        self.assertEqual(self.timers.pop_due(), ['Timer finished.'])
        self.assertEqual(self.timers.pop_due(), [])

    def test_alarm_next_day_cancel_and_bounds(self):
        self.assertIn('07:30 AM', self.timers.handle('set an alarm for 7:30 am'))
        self.assertEqual(self.timers.pop_due(), [])
        self.assertIn('cancelled', self.timers.handle('cancel alarm'))
        self.assertIn('No alarm', self.timers.handle('cancel alarm'))
        self.assertIn('07:00 AM', self.timers.handle('set an alarm for 7 am'))
        self.timers.handle('cancel alarm')
        self.assertIn('invalid', self.timers.handle('set an alarm for 29:99'))
        self.assertIn('24 hours', self.timers.handle('set a timer for 99999 hours'))

    def test_duplicate_not_silently_replaced(self):
        self.timers.handle('set a timer for 1 minute')
        self.assertIn('already set', self.timers.handle('set a timer for 2 minutes'))
        self.ticks += 60
        self.assertEqual(self.timers.pop_due(), ['Timer finished.'])


if __name__ == '__main__': unittest.main()
