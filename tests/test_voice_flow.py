"""Exercise the session stop guard with fake audio and fake MCP servers."""
import asyncio
import base64
from contextlib import asynccontextmanager, redirect_stdout
import io
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

class VoiceFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_timer_is_announced_during_session(self):
        try:
            import mcp, mcp.client.stdio, sounddevice, webrtcvad
        except ImportError as exc:
            self.skipTest(str(exc))
        from me4.voice import run
        calls = []
        class VAD:
            def __init__(self, mode): pass
            def is_speech(self, frame, rate): return frame[0] == 1
        class Input:
            def __init__(self, **kwargs): self.callback = kwargs['callback']
            def __enter__(self):
                for value in [1] * 12 + [0] * 20:
                    self.callback(bytes([value]) + bytes(959), 480, None, None)
                return self
            def __exit__(self, *args): pass
        class Output:
            def __init__(self, **kwargs): pass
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
                calls.append(name)
                value = 'set a timer for one second' if name == 'transcribe' else base64.b64encode(b'\0\0').decode()
                return SimpleNamespace(isError=False, content=[SimpleNamespace(text=value)])
        @asynccontextmanager
        async def stdio(params): yield object(), object()
        settings = {'OPENAI_API_KEY': 'test-placeholder', 'ME4_ASR_BACKEND': 'file', 'ME4_MAX_ASR_REQUESTS': '0',
                    'ME4_VCM_MODEL_DIR': '', 'ME4_VAD_ONSET_FRAMES': '8', 'ME4_MIN_VOICED_FRAMES': '12'}
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, settings), \
             patch.object(mcp, 'ClientSession', Session), patch.object(mcp.client.stdio, 'stdio_client', stdio), \
             patch.object(sounddevice, 'RawInputStream', Input), patch.object(sounddevice, 'RawOutputStream', Output), \
             patch.object(webrtcvad, 'Vad', VAD), redirect_stdout(out):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(run(os.path.join(tmp, 'missing.db')), timeout=2.5)
        self.assertIn('Session alert: Timer finished.', out.getvalue())
        self.assertGreaterEqual(calls.count('synthesize'), 2)

    async def test_request_limit_ends_session_after_last_greeting(self):
        await self.check_request_limit('file')

    async def test_streaming_pre_roll_and_request_limit(self):
        await self.check_request_limit('realtime')

    async def test_short_false_start_does_not_open_stream(self):
        try:
            import mcp, mcp.client.stdio, sounddevice, webrtcvad
        except ImportError as exc:
            self.skipTest(str(exc))
        from me4.voice import run
        calls = []
        class VAD:
            def __init__(self, mode): pass
            def is_speech(self, frame, rate): return frame[0] == 1
        class Input:
            def __init__(self, **kwargs): self.callback = kwargs['callback']
            def __enter__(self):
                for value in [1] * 8 + [0] * 20:
                    self.callback(bytes([value]) + bytes(959), 480, None, None)
                return self
            def __exit__(self, *args): pass
        class Session:
            def __init__(self, *args): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            async def initialize(self): pass
            async def call_tool(self, name, args):
                calls.append(name)
                raise AssertionError('Short false start should not call a provider')
        @asynccontextmanager
        async def stdio(params):
            yield object(), object()
        settings = {'OPENAI_API_KEY': 'test-placeholder', 'ME4_ASR_BACKEND': 'realtime',
                    'ME4_VAD_ONSET_FRAMES': '8', 'ME4_MIN_VOICED_FRAMES': '12'}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, settings), \
             patch.object(mcp, 'ClientSession', Session), patch.object(mcp.client.stdio, 'stdio_client', stdio), \
             patch.object(sounddevice, 'RawInputStream', Input), patch.object(webrtcvad, 'Vad', VAD), \
             redirect_stdout(io.StringIO()):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(run(os.path.join(tmp, 'missing.db')), timeout=0.3)
        self.assertEqual(calls, [])

    async def test_local_command_avoids_cloud_transcription(self):
        try:
            import mcp, mcp.client.stdio, sounddevice, webrtcvad
        except ImportError as exc:
            self.skipTest(str(exc))
        from me4.voice import run
        calls = []
        class VAD:
            def __init__(self, mode): pass
            def is_speech(self, frame, rate): return frame[0] == 1
        class Input:
            def __init__(self, **kwargs): self.callback = kwargs['callback']
            def __enter__(self):
                for value in [1] * 12 + [0] * 20:
                    self.callback(bytes([value]) + bytes(959), 480, None, None)
                return self
            def __exit__(self, *args): pass
        class Output:
            def __init__(self, **kwargs): pass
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
                calls.append(name)
                return SimpleNamespace(isError=False, content=[SimpleNamespace(text=base64.b64encode(b'\0\0').decode())])
        @asynccontextmanager
        async def stdio(params): yield object(), object()
        settings = {'OPENAI_API_KEY': 'test-placeholder', 'ME4_ASR_BACKEND': 'file',
                    'ME4_VCM_MODEL_DIR': '/fake/model', 'ME4_VAD_ONSET_FRAMES': '8',
                    'ME4_MIN_VOICED_FRAMES': '12', 'ME4_ADDRESS_PHRASE': ''}
        out = io.StringIO()
        fake = SimpleNamespace(recognize=lambda pcm: 'ME4_TIME')
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, settings), \
             patch('me4.vcm.VoiceCommandModel', return_value=fake), \
             patch.object(mcp, 'ClientSession', Session), patch.object(mcp.client.stdio, 'stdio_client', stdio), \
             patch.object(sounddevice, 'RawInputStream', Input), patch.object(sounddevice, 'RawOutputStream', Output), \
             patch.object(webrtcvad, 'Vad', VAD), redirect_stdout(out):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(run(os.path.join(tmp, 'missing.db')), timeout=0.5)
        self.assertNotIn('transcribe', calls)
        self.assertIn('synthesize', calls)
        self.assertIn('Local voice command recognized: time.', out.getvalue())
        self.assertIn('The local date and time is', out.getvalue())

    async def test_optional_real_model_pipeline_on_synthetic_audio(self):
        import wave
        model = os.getenv('ME4_VCM_TEST_MODEL')
        sample = os.getenv('ME4_VCM_TEST_WAV')
        if not model or not sample:
            self.skipTest('Optional synthetic audio and VCM model are not configured')
        try:
            import mcp, mcp.client.stdio, sounddevice, webrtcvad
        except ImportError as exc:
            self.skipTest(str(exc))
        from me4.voice import run
        with wave.open(sample, 'rb') as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()), (16000, 1, 2))
            pcm = wav.readframes(wav.getnframes())
        frames = [pcm[i:i+960].ljust(960, b'\0') for i in range(0, len(pcm), 960)]
        self.assertLess(len(frames) + 20, 100)
        calls = []
        class VAD:
            def __init__(self, mode): pass
            def is_speech(self, frame, rate): return frame != bytes(960)
        class Input:
            def __init__(self, **kwargs): self.callback = kwargs['callback']
            def __enter__(self):
                for frame in frames + [bytes(960)] * 20:
                    self.callback(frame, 480, None, None)
                return self
            def __exit__(self, *args): pass
        class Output:
            def __init__(self, **kwargs): pass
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
                calls.append(name)
                return SimpleNamespace(isError=False, content=[SimpleNamespace(text=base64.b64encode(b'\0\0').decode())])
        @asynccontextmanager
        async def stdio(params): yield object(), object()
        settings = {'OPENAI_API_KEY': 'test-placeholder', 'ME4_ASR_BACKEND': 'file', 'ME4_VCM_MODEL_DIR': model,
                    'ME4_VAD_ONSET_FRAMES': '8', 'ME4_MIN_VOICED_FRAMES': '12', 'ME4_ADDRESS_PHRASE': ''}
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, settings), \
             patch.object(mcp, 'ClientSession', Session), patch.object(mcp.client.stdio, 'stdio_client', stdio), \
             patch.object(sounddevice, 'RawInputStream', Input), patch.object(sounddevice, 'RawOutputStream', Output), \
             patch.object(webrtcvad, 'Vad', VAD), redirect_stdout(out):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(run(os.path.join(tmp, 'missing.db')), timeout=4)
        self.assertNotIn('transcribe', calls)
        self.assertIn('synthesize', calls)
        self.assertIn('Local voice command recognized: time.', out.getvalue())

    async def check_request_limit(self, backend):
        try:
            import mcp, mcp.client.stdio, sounddevice, webrtcvad
        except ImportError as exc:
            self.skipTest(str(exc))
        from me4.voice import run
        calls=[]
        class VAD:
            def __init__(self, mode): pass
            def is_speech(self, frame, rate): return frame[0] == 1
        class Input:
            def __init__(self, **kwargs): self.callback=kwargs['callback']
            def __enter__(self):
                for b in [1]*12+[0]*20:
                    self.callback(bytes([b])+bytes(959), 480, None, None)
                return self
            def __exit__(self,*args): pass
        class Output:
            def __init__(self, **kwargs): pass
            def start(self): pass
            def write(self, data): pass
            def stop(self): pass
            def close(self): pass
            def abort(self): pass
        class Session:
            def __init__(self, reader, writer): pass
            async def __aenter__(self): return self
            async def __aexit__(self,*args): pass
            async def initialize(self): pass
            async def call_tool(self, name, args):
                calls.append(name)
                value='Hello.' if name in ('transcribe', 'stream_finish') else base64.b64encode(b'\0\0').decode()
                return SimpleNamespace(isError=False,content=[SimpleNamespace(text=value)])
        @asynccontextmanager
        async def stdio(params):
            yield object(), object()
        settings={'OPENAI_API_KEY':'test-placeholder','ME4_MAX_ASR_REQUESTS':'1','ME4_MIN_VOICED_FRAMES':'12', 'ME4_ASR_BACKEND':backend}
        out=io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,settings), \
             patch.object(mcp,'ClientSession',Session), patch.object(mcp.client.stdio,'stdio_client',stdio), \
             patch.object(sounddevice,'RawInputStream',Input), patch.object(sounddevice,'RawOutputStream',Output), \
             patch.object(webrtcvad,'Vad',VAD), redirect_stdout(out):
            await asyncio.wait_for(run(os.path.join(tmp,'missing.db')), timeout=3)
        self.assertEqual(calls.count('transcribe'), 1 if backend == 'file' else 0)
        if backend == 'realtime':
            self.assertEqual(calls.count('stream_open'), 1)
            self.assertEqual(calls.count('stream_finish'), 1)
            self.assertGreater(calls.count('stream_append'), 0)
            self.assertEqual(calls.count('stream_cancel'), 1)
        self.assertGreater(calls.count('synthesize'), 0)
        self.assertIn('Transcription request limit reached; stopping',out.getvalue())
        self.assertIn('Hello. How can I help?',out.getvalue())
