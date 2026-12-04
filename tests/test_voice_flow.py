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
    async def test_request_limit_ends_session_after_last_greeting(self):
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
                value='Hello.' if name == 'transcribe' else base64.b64encode(b'\0\0').decode()
                return SimpleNamespace(isError=False,content=[SimpleNamespace(text=value)])
        @asynccontextmanager
        async def stdio(params):
            yield object(), object()
        settings={'OPENAI_API_KEY':'test-placeholder','ME4_MAX_ASR_REQUESTS':'1','ME4_MIN_VOICED_FRAMES':'12'}
        out=io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,settings), \
             patch.object(mcp,'ClientSession',Session), patch.object(mcp.client.stdio,'stdio_client',stdio), \
             patch.object(sounddevice,'RawInputStream',Input), patch.object(sounddevice,'RawOutputStream',Output), \
             patch.object(webrtcvad,'Vad',VAD), redirect_stdout(out):
            await asyncio.wait_for(run(os.path.join(tmp,'missing.db')), timeout=3)
        self.assertEqual(calls.count('transcribe'), 1)
        self.assertTrue(all(name == 'synthesize' for name in calls[1:]))
        self.assertGreater(calls.count('synthesize'), 0)
        self.assertIn('Transcription request limit reached; stopping',out.getvalue())
        self.assertIn('Hello. How can I help?',out.getvalue())
