import asyncio
import threading
import unittest
from me4.voice import write_audio

class PlaybackTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_aborts_before_worker_finishes(self):
        class Output:
            def __init__(self):
                self.started = threading.Event(); self.released = threading.Event(); self.aborted = False; self.writes = 0
            def write(self, chunk):
                self.writes += 1; self.started.set(); self.released.wait(2)
            def abort(self):
                self.aborted = True; self.released.set()
        out = Output(); task = asyncio.create_task(write_audio(out, b'a' * 2000))
        await asyncio.to_thread(out.started.wait, 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertTrue(out.aborted); self.assertEqual(out.writes, 1)
    async def test_writes_all_chunks(self):
        class Output:
            def __init__(self): self.chunks = []
            def write(self, chunk): self.chunks.append(chunk)
        out = Output(); await write_audio(out, b'a'*2000)
        self.assertEqual([len(x) for x in out.chunks], [960, 960, 80])

class SegmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_prefetch_and_cancel_drops_future_audio(self):
        from me4.voice import play_segments
        playback_started = asyncio.Event(); next_started = asyncio.Event(); played = []
        async def synthesize(part):
            if part == 'second':
                next_started.set()
                await asyncio.Event().wait()
            return part.encode()
        async def play(audio):
            played.append(audio); playback_started.set()
            await asyncio.Event().wait()
        task = asyncio.create_task(play_segments(['first','second'], synthesize, play))
        await asyncio.wait_for(playback_started.wait(), 1)
        await asyncio.wait_for(next_started.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(played, [b'first'])
    async def test_provider_failure_propagates(self):
        from me4.voice import play_segments
        async def synthesize(part): raise RuntimeError('provider unavailable')
        async def play(audio): self.fail('failed audio should not play')
        with self.assertRaisesRegex(RuntimeError, 'provider unavailable'):
            await play_segments(['one'], synthesize, play)

class OnsetConfigTests(unittest.TestCase):
    def test_preroll_is_configurable_and_preserves_onset(self):
        import os
        from unittest.mock import patch
        from me4.voice import preroll_frames
        with patch.dict(os.environ, {}, clear=True): self.assertEqual(preroll_frames(8), 10)
        with patch.dict(os.environ, {'ME4_VAD_PREROLL_MS':'600'}): self.assertEqual(preroll_frames(8), 20)
        with patch.dict(os.environ, {'ME4_VAD_PREROLL_MS':'300'}): self.assertEqual(preroll_frames(15), 17)
        for value in ('299', '301', '1530', 'invalid'):
            with patch.dict(os.environ, {'ME4_VAD_PREROLL_MS':value}):
                with self.assertRaises(ValueError): preroll_frames(8)

    def test_silence_window_is_bounded_and_aligned(self):
        from me4.voice import silence_frames
        from unittest.mock import patch
        import os
        with patch.dict(os.environ, {'ME4_VAD_SILENCE_MS': '900'}): self.assertEqual(silence_frames(), 30)
        for value in ('0', '301', '1501', 'bad'):
            with self.subTest(value=value), patch.dict(os.environ, {'ME4_VAD_SILENCE_MS': value}):
                with self.assertRaises(ValueError): silence_frames()
    def test_onset_configuration_and_bounds(self):
        import os
        from unittest.mock import patch
        from me4.voice import onset_frames
        with patch.dict(os.environ, {}, clear=True): self.assertEqual(onset_frames(), 8)
        with patch.dict(os.environ, {'ME4_VAD_ONSET_FRAMES':'5'}): self.assertEqual(onset_frames(), 5)
        for value in ('2', '16', 'invalid'):
            with patch.dict(os.environ, {'ME4_VAD_ONSET_FRAMES':value}):
                with self.assertRaises(ValueError): onset_frames()

class StopCommandTests(unittest.TestCase):
    def test_only_explicit_stop_commands(self):
        from me4.voice import is_stop_command
        self.assertTrue(is_stop_command('Stop!'))
        self.assertTrue(is_stop_command(' cancel '))
        self.assertFalse(is_stop_command('What is the next stop?'))

    def test_change_request_is_standalone_only(self):
        from me4.voice import is_change_request
        self.assertTrue(is_change_request('Let me change that.'))
        self.assertTrue(is_change_request('How about this question?'))
        self.assertTrue(is_change_request('Let me rephrase the question.'))
        self.assertFalse(is_change_request('How about this question: who is the manager?'))
        self.assertFalse(is_change_request('What changed?'))

    def test_action_confirmation_is_not_accepted_during_or_immediately_after_playback(self):
        from me4.voice import confirmation_allowed
        self.assertFalse(confirmation_allowed('confirm action', True, 5))
        self.assertFalse(confirmation_allowed('please confirm action', True, 5))
        self.assertFalse(confirmation_allowed('confirm action', False, 0.5))
        self.assertTrue(confirmation_allowed('confirm action', False, 1.1))
        self.assertTrue(confirmation_allowed('what time is it', True, 0))

    def test_speech_subprocess_does_not_receive_external_service_secrets(self):
        from me4.voice import speech_subprocess_env
        env = {'OPENAI_API_KEY': 'speech-placeholder', 'ME4_HA_TOKEN': 'ha-placeholder',
               'TWILIO_API_KEY_SECRET': 'phone-placeholder', 'ME4_TWILIO_TO': '+12025550102',
               'GITHUB_TOKEN': 'git-placeholder', 'PATH': '/bin'}
        filtered = speech_subprocess_env(env)
        self.assertEqual(filtered, {'OPENAI_API_KEY': 'speech-placeholder', 'PATH': '/bin'})

class RequestBudgetTests(unittest.TestCase):
    def test_limit_counts_reserved_even_if_later_cancelled(self):
        from me4.voice import RequestBudget
        budget = RequestBudget(2)
        self.assertTrue(budget.reserve())
        self.assertTrue(budget.reserve())
        self.assertFalse(budget.reserve())
    def test_zero_is_unlimited_and_negative_invalid(self):
        from me4.voice import RequestBudget
        budget = RequestBudget(0)
        self.assertTrue(all(budget.reserve() for _ in range(25)))
        with self.assertRaises(ValueError): RequestBudget(-1)

class FalseTriggerGuardTests(unittest.TestCase):
    def test_short_and_invalid_thresholds(self):
        import os
        from unittest.mock import patch
        from me4.voice import minimum_voiced_frames
        with patch.dict(os.environ, {}, clear=True): self.assertEqual(minimum_voiced_frames(8), 12)
        with patch.dict(os.environ, {'ME4_MIN_VOICED_FRAMES':'5'}): self.assertEqual(minimum_voiced_frames(8), 8)
        for value in ('2', '101', 'bad'):
            with patch.dict(os.environ, {'ME4_MIN_VOICED_FRAMES':value}):
                with self.assertRaises(ValueError): minimum_voiced_frames(8)
    def test_empty_streak_resets_and_can_be_disabled(self):
        from me4.voice import EmptyTranscriptGuard
        guard=EmptyTranscriptGuard(3)
        self.assertFalse(guard.record('')); self.assertFalse(guard.record(' '))
        self.assertFalse(guard.record('hello'))
        self.assertFalse(guard.record('')); self.assertFalse(guard.record(''))
        self.assertTrue(guard.record(''))
        disabled=EmptyTranscriptGuard(0)
        self.assertTrue(all(not disabled.record('') for _ in range(10)))
    def test_budget_exhaustion(self):
        from me4.voice import RequestBudget
        guard=RequestBudget(1)
        self.assertFalse(guard.exhausted); self.assertTrue(guard.reserve()); self.assertTrue(guard.exhausted)
        self.assertFalse(RequestBudget(0).exhausted)

class TranscriptionRateGuardTests(unittest.TestCase):
    def test_burst_limit_and_expiry(self):
        from me4.voice import TranscriptionRateGuard
        guard=TranscriptionRateGuard(2)
        self.assertTrue(guard.reserve(0)); self.assertTrue(guard.reserve(1))
        self.assertFalse(guard.reserve(2)); self.assertTrue(guard.reserve(30))
    def test_disabled_and_invalid(self):
        from me4.voice import TranscriptionRateGuard
        guard=TranscriptionRateGuard(0)
        self.assertTrue(all(guard.reserve(0) for _ in range(30)))
        with self.assertRaises(ValueError): TranscriptionRateGuard(-1)
