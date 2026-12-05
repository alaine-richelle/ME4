"""Explicit offline eSpeak NG TTS, returned as 24 kHz PCM16."""
import asyncio
from array import array
import io
import os
import sys
import wave


def pcm16_resample(pcm, source_rate, target_rate=24000):
    if len(pcm) % 2 or not 8000 <= source_rate <= 48000:
        raise ValueError('Unsupported local speech audio')
    samples = array('h'); samples.frombytes(pcm)
    if sys.byteorder != 'little': samples.byteswap()
    if not samples: raise ValueError('Empty local speech audio')
    count = len(samples) * target_rate // source_rate
    output = array('h')
    for i in range(count):
        pos = i * source_rate
        index, fraction = divmod(pos, target_rate)
        left = samples[min(index, len(samples)-1)]
        right = samples[min(index+1, len(samples)-1)]
        output.append((left * (target_rate-fraction) + right*fraction) // target_rate)
    if sys.byteorder != 'little': output.byteswap()
    return output.tobytes()


async def synthesize_local(text):
    program = os.getenv('ME4_ESPEAK_PATH', 'espeak-ng')
    try:
        process = await asyncio.create_subprocess_exec(program, '--stdout', '--stdin',
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    except OSError as exc:
        raise RuntimeError('Offline speech engine unavailable') from exc
    try:
        async with asyncio.timeout(20):
            output, _ = await process.communicate(text.encode('utf-8'))
    except BaseException:
        if process.returncode is None:
            process.kill(); await process.wait()
        raise
    if process.returncode or len(output) > 20_000_000:
        raise RuntimeError('Offline speech synthesis failed')
    with wave.open(io.BytesIO(output), 'rb') as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError('Unsupported offline speech format')
        return pcm16_resample(wav.readframes(wav.getnframes()), wav.getframerate())
