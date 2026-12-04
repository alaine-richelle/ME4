import base64
import unittest
from types import SimpleNamespace as Obj
from me4.realtime_tts import same_words, synthesize_realtime

class FakeConnection:
    def __init__(self, transcript, status='completed'):
        self.transcript, self.status = transcript, status
        self.session = Obj(update=self.accept)
        self.conversation = Obj(item=Obj(create=self.accept))
        self.response = Obj(create=self.accept)
    async def accept(self, **kwargs): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *args): pass
    def __aiter__(self):
        async def events():
            yield Obj(type='response.output_audio.delta', delta=base64.b64encode(b'pcm').decode())
            yield Obj(type='response.output_audio_transcript.done', transcript=self.transcript)
            yield Obj(type='response.done', response=Obj(status=self.status))
        return events()

class RealtimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_matching_transcript_returns_audio(self):
        client=Obj(realtime=Obj(connect=lambda **kw: FakeConnection('Hello world!')))
        self.assertEqual(await synthesize_realtime(client,'Hello world.','model','coral'),b'pcm')
    async def test_changed_transcript_is_rejected(self):
        client=Obj(realtime=Obj(connect=lambda **kw: FakeConnection('Hello dangerous world')))
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            await synthesize_realtime(client,'Hello world.','model','coral')
    async def test_incomplete_response_is_rejected(self):
        client=Obj(realtime=Obj(connect=lambda **kw: FakeConnection('Hello world','cancelled')))
        with self.assertRaises(RuntimeError):
            await synthesize_realtime(client,'Hello world.','model','coral')

class WaveformVerificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_independent_transcription_accepts_match(self):
        from me4.realtime_tts import verify_waveform
        class Transcriptions:
            async def create(self,**kwargs):
                import wave
                with wave.open(kwargs['file'],'rb') as w:
                    assert w.getframerate()==24000
                return Obj(text='Hello world.')
        client=Obj(audio=Obj(transcriptions=Transcriptions()))
        await verify_waveform(client,b'\0\0'*240,'Hello world')
    async def test_independent_transcription_rejects_altered_audio(self):
        from me4.realtime_tts import verify_waveform
        class Transcriptions:
            async def create(self,**kwargs): return Obj(text='Unexpected words')
        client=Obj(audio=Obj(transcriptions=Transcriptions()))
        with self.assertRaisesRegex(RuntimeError,'did not match'):
            await verify_waveform(client,b'\0\0'*240,'Hello world')
