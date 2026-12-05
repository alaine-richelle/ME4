"""Exercise utterance boundaries with synthetic frames, never real audio."""
import asyncio
import base64
import io
import os
import tempfile
import unittest
import wave
from contextlib import asynccontextmanager, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch


class VoiceTimingTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, delay, speech, expected, transcript="Hello.", synthesized=None, transcription_delay=0):
        try:
            import mcp, mcp.client.stdio, sounddevice, webrtcvad
        except ImportError as exc:
            self.skipTest(str(exc))
        from me4.voice import run
        loop = asyncio.get_running_loop()
        captured = []
        class VAD:
            def __init__(self, mode): pass
            def is_speech(self, frame, rate): return frame[0] in (1, 2, 3)
        class Input:
            def __init__(self, **kwargs): self.callback = kwargs['callback']
            def __enter__(self):
                # Frames while the cue plays must not reach recognition.
                for _ in range(12): self.callback(bytes([9]) + bytes(959), 480, None, None)
                def send():
                    for value in speech:
                        self.callback(bytes([value]) + bytes(959), 480, None, None)
                loop.call_later(delay, send)
                return self
            def __exit__(self, *args): pass
        class Output:
            def __init__(self, **kwargs): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def start(self): pass
            def write(self, data): pass
            def stop(self): pass
            def close(self): pass
            def abort(self): pass
        class Session:
            def __init__(self, *args): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            async def initialize(self): pass
            async def call_tool(self, name, args):
                if name == 'transcribe':
                    if transcription_delay: await asyncio.sleep(transcription_delay)
                    with wave.open(io.BytesIO(base64.b64decode(args['wav_base64']))) as wav:
                        captured.append(wav.readframes(wav.getnframes()))
                    value = transcript
                else:
                    if synthesized is not None: synthesized.append(args['text'])
                    value = base64.b64encode(b'\0\0').decode()
                return SimpleNamespace(isError=False, content=[SimpleNamespace(text=value)])
        @asynccontextmanager
        async def stdio(params): yield object(), object()
        settings = {'OPENAI_API_KEY':'test-placeholder', 'ME4_READY_BEEP':'1', 'ME4_ASR_BACKEND':'file',
                    'ME4_MAX_ASR_REQUESTS':'1', 'ME4_VCM_MODEL_DIR':'', 'ME4_VAD_ONSET_FRAMES':'8',
                    'ME4_MIN_VOICED_FRAMES':'12', 'ME4_VAD_SILENCE_MS':'600', 'ME4_VAD_PREROLL_MS':'600'}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, settings), \
             patch.object(mcp, 'ClientSession', Session), patch.object(mcp.client.stdio, 'stdio_client', stdio), \
             patch.object(sounddevice, 'RawInputStream', Input), patch.object(sounddevice, 'RawOutputStream', Output), \
             patch.object(webrtcvad, 'Vad', VAD), redirect_stdout(io.StringIO()):
            if expected:
                await asyncio.wait_for(run(os.path.join(tmp, 'missing.db')), 3)
            else:
                with self.assertRaises(TimeoutError): await asyncio.wait_for(run(os.path.join(tmp, 'missing.db')), 0.6)
        return captured

    async def test_immediate_and_delayed_speech_preserve_onset_pause_and_ending(self):
        for delay in (0.001, 0.2):
            with self.subTest(delay=delay):
                # A 450 ms pause stays within the 600 ms end-of-speech window.
                recorded = await self.exercise(delay, [4]*10 + [1]*12 + [0]*15 + [2]*10 + [3]*3 + [0]*20, True)
                self.assertEqual(len(recorded), 1)
                pcm = recorded[0]
                self.assertNotIn(b'\x09', pcm)
                self.assertEqual(pcm.count(b'\x04'), 10)
                self.assertEqual(pcm.count(b'\x01'), 12)
                self.assertEqual(pcm.count(b'\x02'), 10)
                self.assertEqual(pcm.count(b'\x03'), 3)

    async def test_filtered_frames_reach_vad_and_transcription(self):
        class Filter:
            closed = False
            def process(self, frame): return bytes([2 if frame[0] == 8 else frame[0]]) + frame[1:]
            def close(self): self.closed = True
        audio_filter = Filter()
        with patch('me4.noise.configured_filter', return_value=audio_filter):
            recorded = await self.exercise(0.001, [8]*12 + [0]*20, True)
        self.assertEqual(recorded[0].count(b'\x02'), 12)
        self.assertNotIn(b'\x08', recorded[0])
        self.assertTrue(audio_filter.closed)

    async def test_slow_answer_plays_cue_then_validated_answer(self):
        spoken = []
        async def answer(*args, **kwargs):
            await asyncio.sleep(0.8)
            return ('The date is March 18 [E1].', ['[E1] synthetic.pdf, page 1'])
        with patch.dict(os.environ, {'ME4_WAIT_CUE':'1', 'ME4_WAIT_CUE_DELAY':'0.5'}), \
             patch('me4.voice.answer_question', side_effect=answer):
            await self.exercise(0.001, [1]*12 + [0]*20, True,
                                transcript='When is the review?', synthesized=spoken)
        self.assertEqual(spoken[0], 'Please wait patiently, my friend.')
        self.assertIn('synthetic.pdf', spoken[1])

    async def test_cue_starts_only_after_transcription_finishes(self):
        events = []
        async def answer(*args, **kwargs):
            await asyncio.sleep(0.2)
            return ('Answer [E1].', ['[E1] synthetic.txt, text'])
        with patch.dict(os.environ, {'ME4_WAIT_CUE':'1', 'ME4_WAIT_CUE_DELAY':'0'}), \
             patch('me4.voice.event', side_effect=lambda name, **fields: events.append(name)), \
             patch('me4.voice.answer_question', side_effect=answer):
            await self.exercise(0.001, [1]*12 + [0]*20, True, transcript='Review?',
                                transcription_delay=0.2)
        self.assertLess(events.index('speech_end'), events.index('waiting_cue_playback_start'))
        self.assertLess(events.index('asr_end'), events.index('waiting_cue_playback_start'))

    async def test_change_request_prompts_for_new_question(self):
        spoken = []
        await self.exercise(0.001, [1]*12 + [0]*20, True,
                            transcript='Let me change that.', synthesized=spoken)
        self.assertEqual(spoken, ['Go ahead with your new question.'])

    async def test_short_speech_below_threshold_is_not_submitted(self):
        self.assertEqual(await self.exercise(0.001, [1]*7 + [0]*20, False), [])
