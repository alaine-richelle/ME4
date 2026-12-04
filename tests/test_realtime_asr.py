import array
import asyncio
import base64
from contextlib import asynccontextmanager
import sys
import unittest
from types import SimpleNamespace as Obj

from me4.realtime_asr import RealtimeTranscription, pcm16_to_24k
from me4.voice import stream_transcription


class RealtimeASRTests(unittest.IsolatedAsyncioTestCase):
    def pcm(self, values):
        data = array.array('h', values)
        if sys.byteorder != 'little': data.byteswap()
        return data.tobytes()

    def test_resampling_and_validation(self):
        out = array.array('h'); out.frombytes(pcm16_to_24k(self.pcm([0, 3000, 6000, 9000])))
        if sys.byteorder != 'little': out.byteswap()
        self.assertEqual(list(out), [0, 2000, 4000, 6000, 8000, 9000])
        with self.assertRaises(ValueError): pcm16_to_24k(b'\0\0')

    async def test_final_transcript_matches_commit_even_if_arriving_first(self):
        events = iter([Obj(type='session.created'), Obj(type='session.updated'),
                       Obj(type='conversation.item.input_audio_transcription.completed', item_id='other', content_index=0, transcript='wrong'),
                       Obj(type='conversation.item.input_audio_transcription.completed', item_id='wanted', content_index=0, transcript='correct'),
                       Obj(type='input_audio_buffer.committed', item_id='wanted')])
        class Connection:
            def __init__(self):
                self.session = self; self.input_audio_buffer = self; self.sent = []
            async def recv(self): return next(events)
            async def update(self, **kwargs): self.config = kwargs
            async def append(self, **kwargs): self.sent.append(kwargs)
            async def commit(self): pass
        conn = Connection(); closed = []
        @asynccontextmanager
        async def connect(**kwargs):
            try: yield conn
            finally: closed.append(True)
        session = RealtimeTranscription(Obj(realtime=Obj(connect=connect)), 'test-model')
        await session.open(); await session.append(self.pcm([0, 1000, 2000, 3000]))
        self.assertEqual(await session.finish(), 'correct')
        await session.close()
        self.assertEqual(len(conn.sent), 1)
        self.assertEqual(conn.config['session']['audio']['input']['turn_detection'], None)
        self.assertTrue(closed)

    async def test_provider_error_does_not_return_transcript(self):
        class Conn:
            async def recv(self): return Obj(type='error')
        session = RealtimeTranscription(None, 'test'); session.connection = Conn()
        with self.assertRaises(RuntimeError): await session._receive()

    async def test_recording_size_limit_fails_closed(self):
        session = RealtimeTranscription(None, 'test')
        session.connection = Obj()
        session.total = 1_000_000
        with self.assertRaises(ValueError): await session.append(self.pcm([0, 0]))

    async def test_failed_open_still_requests_cleanup(self):
        class ASR:
            def __init__(self): self.calls = []
            async def call_tool(self, name, args):
                self.calls.append(name)
                return Obj(isError=name == 'stream_open', content=[Obj(text='failed')])
        asr = ASR()
        with self.assertRaises(Exception):
            await stream_transcription(asr, asyncio.Queue(), 'a' * 32)
        self.assertEqual(asr.calls, ['stream_open', 'stream_cancel'])

    async def test_stream_batches_preroll_and_cleans_up(self):
        class ASR:
            def __init__(self): self.calls = []
            async def call_tool(self, name, args):
                self.calls.append((name, args))
                return Obj(isError=False, content=[Obj(text='question' if name == 'stream_finish' else 'ok')])
        asr = ASR(); queue = asyncio.Queue()
        for i in range(7): queue.put_nowait(bytes([i]) * 4)
        queue.put_nowait(None)
        text = await stream_transcription(asr, queue, 'a' * 32)
        self.assertEqual(text, 'question')
        chunks = [base64.b64decode(args['pcm_base64']) for name, args in asr.calls if name == 'stream_append']
        self.assertEqual(chunks, [b''.join(bytes([i]) * 4 for i in range(5)), b''.join(bytes([i]) * 4 for i in range(5, 7))])
        self.assertEqual(asr.calls[-1][0], 'stream_cancel')

    async def test_cancelled_stream_closes_session(self):
        class ASR:
            def __init__(self): self.calls = []
            async def call_tool(self, name, args):
                self.calls.append(name)
                return Obj(isError=False, content=[Obj(text='ok')])
        asr = ASR(); task = asyncio.create_task(stream_transcription(asr, asyncio.Queue(), 'a' * 32))
        await asyncio.sleep(0); task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(asr.calls, ['stream_open', 'stream_cancel'])


if __name__ == '__main__':
    unittest.main()
