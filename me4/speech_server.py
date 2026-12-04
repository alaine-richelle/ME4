"""A local MCP stdio server for one OpenAI speech service."""
import base64
import io
import os
import sys
from mcp.server.fastmcp import FastMCP
from openai import AsyncOpenAI

kind = sys.argv[1] if len(sys.argv) > 1 else ''
if kind not in ('asr', 'tts'):
    raise SystemExit('Usage: python -m me4.speech_server asr|tts')
mcp = FastMCP('ME4 ' + kind.upper())
client = AsyncOpenAI(timeout=45, max_retries=1)

if kind == 'asr':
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
            from .realtime_tts import synthesize_realtime, verify_waveform
            pcm = await synthesize_realtime(client, text, os.getenv('ME4_REALTIME_TTS_MODEL', 'gpt-realtime-2.1-mini'), voice)
            await verify_waveform(client, pcm, text, os.getenv('ME4_ASR_MODEL', 'gpt-transcribe'))
        elif backend == 'speech':
            result = await client.audio.speech.create(model=os.getenv('ME4_TTS_MODEL', 'gpt-4o-mini-tts'), voice=voice, input=text, response_format='pcm')
            pcm = result.content
        else:
            raise ValueError('ME4_TTS_BACKEND must be speech or realtime')
        return base64.b64encode(pcm).decode('ascii')

if __name__ == '__main__':
    mcp.run(transport='stdio')
