"""A local MCP stdio server for one OpenAI speech service."""
import base64
import asyncio
import io
import os
import re
import sys
from mcp.server.fastmcp import FastMCP
from .provider_budget import make_client, budget_enabled

kind = sys.argv[1] if len(sys.argv) > 1 else ''
if kind not in ('asr', 'tts'):
    raise SystemExit('Usage: python -m me4.speech_server asr|tts')
mcp = FastMCP('ME4 ' + kind.upper(), log_level=os.getenv('ME4_MCP_LOG_LEVEL', 'WARNING').upper())
client = make_client(timeout=45)

if kind == 'asr':
    streams = {}

    async def close_stream(stream_id):
        session = streams.pop(stream_id, None)
        if session is not None:
            await session.close()

    async def expire_stream(stream_id, session):
        await asyncio.sleep(75)
        if streams.get(stream_id) is session:
            await close_stream(stream_id)

    @mcp.tool()
    async def stream_open(stream_id: str) -> str:
        """Open one bounded manual-turn transcription session."""
        if budget_enabled():
            raise RuntimeError('Realtime ASR is unavailable with the strict HTTP request budget')
        from .realtime_asr import RealtimeTranscription
        if not re.fullmatch(r'[0-9a-f]{32}', stream_id) or streams:
            raise ValueError('Invalid or already active transcription session')
        session = RealtimeTranscription(client, os.getenv('ME4_REALTIME_ASR_MODEL', 'gpt-transcribe'))
        streams[stream_id] = session
        asyncio.create_task(expire_stream(stream_id, session))
        try:
            await session.open()
        except asyncio.CancelledError:
            await close_stream(stream_id)
            raise
        except Exception:
            await close_stream(stream_id)
            raise RuntimeError('Unable to open Realtime transcription; check network and model access') from None
        return 'ready'

    @mcp.tool()
    async def stream_append(stream_id: str, pcm_base64: str) -> str:
        """Append 16 kHz mono PCM16; audio is not stored or logged."""
        session = streams.get(stream_id)
        if session is None:
            raise ValueError('Transcription session is not active')
        if len(pcm_base64) > 42_668:
            raise ValueError('Audio chunk exceeds size limit')
        pcm = base64.b64decode(pcm_base64, validate=True)
        if len(pcm) > 32_000:
            raise ValueError('Audio chunk exceeds size limit')
        try:
            await session.append(pcm)
        except Exception:
            raise RuntimeError('Unable to send streaming audio; check connection and audio format') from None
        return 'accepted'

    @mcp.tool()
    async def stream_finish(stream_id: str) -> str:
        """Commit one turn and return only its matching final transcript."""
        session = streams.get(stream_id)
        if session is None:
            raise ValueError('Transcription session is not active')
        try:
            try:
                return await session.finish()
            except Exception:
                raise RuntimeError('Unable to finish Realtime transcription; check network and model access') from None
        finally:
            await close_stream(stream_id)

    @mcp.tool()
    async def stream_cancel(stream_id: str) -> str:
        """Discard any active turn and close its provider connection."""
        await close_stream(stream_id)
        return 'closed'

    @mcp.tool()
    async def transcribe(wav_base64: str) -> str:
        """Transcribe a base64-encoded mono WAV recording."""
        raw = base64.b64decode(wav_base64, validate=True)
        if len(raw) > 2_000_000:
            raise ValueError('Recording exceeds size limit')
        audio = io.BytesIO(raw)
        audio.name = 'speech.wav'
        result = await client.audio.transcriptions.create(model=os.getenv('ME4_ASR_MODEL', 'gpt-transcribe'), file=audio)
        return result.text
else:
    @mcp.tool()
    async def synthesize(text: str) -> str:
        """Return base64-encoded 24 kHz mono signed 16-bit PCM."""
        if len(text) > 4000:
            raise ValueError('Speech text exceeds 4000 characters')
        backend = os.getenv('ME4_TTS_BACKEND', 'speech')
        voice = os.getenv('ME4_TTS_VOICE', 'coral')
        if backend == 'realtime':
            if budget_enabled(): raise RuntimeError('Realtime TTS is unavailable with the strict HTTP request budget')
            from .realtime_tts import synthesize_realtime, verify_waveform
            pcm = await synthesize_realtime(client, text, os.getenv('ME4_REALTIME_TTS_MODEL', 'gpt-realtime-2.1-mini'), voice)
            await verify_waveform(client, pcm, text, os.getenv('ME4_ASR_MODEL', 'gpt-transcribe'))
        elif backend == 'espeak':
            from .local_tts import synthesize_local
            pcm = await synthesize_local(text)
        elif backend == 'speech':
            result = await client.audio.speech.create(model=os.getenv('ME4_TTS_MODEL', 'gpt-4o-mini-tts'), voice=voice, input=text, response_format='pcm')
            pcm = result.content
        else:
            raise ValueError('ME4_TTS_BACKEND must be speech, realtime or espeak')
        return base64.b64encode(pcm).decode('ascii')

if __name__ == '__main__':
    mcp.run(transport='stdio')
