import unittest
from me4.cli import benchmark_report

class BenchmarkTests(unittest.TestCase):
    def test_sessions_do_not_merge_turn_numbers(self):
        events = [
            {'session':'a','turn':1,'event':'speech_end','monotonic_ns':0},
            {'session':'a','turn':1,'event':'playback_start','monotonic_ns':100_000_000},
            {'session':'b','turn':1,'event':'speech_end','monotonic_ns':0},
            {'session':'b','turn':1,'event':'playback_start','monotonic_ns':300_000_000},
            {'session':'b','turn':2,'event':'speech_end','monotonic_ns':500_000_000},
        ]
        result=benchmark_report(events)['speech_end_to_playback']
        self.assertEqual(result['n'],2)
        self.assertEqual(result['mean_ms'],200)
        self.assertEqual(result['p95_ms'],300)
    def test_only_flagged_interruptions_count_as_playback(self):
        events=[
            {'session':'a','event':'speech_start','monotonic_ns':0},
            {'session':'b','event':'speech_start','monotonic_ns':1_000_000},
            {'session':'a','event':'interruption_stopped','monotonic_ns':20_000_000,'during_playback':True},
            {'session':'b','event':'interruption_stopped','monotonic_ns':31_000_000,'during_playback':False},
        ]
        result=benchmark_report(events)
        self.assertEqual(result['speech_detection_to_stop']['n'],2)
        self.assertEqual(result['speech_detection_to_stop_during_playback']['n'],1)
        self.assertEqual(result['speech_detection_to_stop_during_playback']['mean_ms'],20)
    def test_legacy_events_warn(self):
        self.assertIn('Legacy', benchmark_report([{'event':'speech_start','monotonic_ns':0}])['warning'])

    def test_first_text_uses_provider_request_boundary(self):
        events = [{'session':'a','turn':1,'event':'model_request_start','monotonic_ns':100_000_000},
                  {'session':'a','turn':1,'event':'model_first_text','monotonic_ns':350_000_000}]
        self.assertEqual(benchmark_report(events)['model_time_to_first_text']['mean_ms'], 250)
