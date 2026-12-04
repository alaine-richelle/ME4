"""Buffered Realtime speech with a fail-closed transcript comparison."""
import asyncio
import base64
import io
import re
import wave


def same_words(left, right):
    """Reject added, omitted or changed words before audio is returned."""
    return bool(left.strip()) and re.findall(r'\w+', left.casefold()) == re.findall(r'\w+', right.casefold())


async def verify_waveform(client, pcm, expected, model='gpt-transcribe'):
    """Independently transcribe audio before playback; this is not a proof of waveform content."""
    audio = io.BytesIO()
    with wave.open(audio, 'wb') as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(24000); wav.writeframes(pcm)
    audio.seek(0)
    audio.name = 'verification.wav'
    result = await client.audio.transcriptions.create(model=model, file=audio)
    if not same_words(expected, result.text):
        raise RuntimeError('Independent speech verification did not match the requested words')


async def synthesize_realtime(client, text, model, voice):
    chunks = []
    transcript = None
    total = 0
    async with asyncio.timeout(60):
        async with client.realtime.connect(model=model) as connection:
            await connection.session.update(session={
                'type': 'realtime',
                'instructions': 'Read the user text aloud verbatim. Do not add, omit or change words.',
                'output_modalities': ['audio'],
                'audio': {'output': {'voice': voice, 'format': {'type': 'audio/pcm', 'rate': 24000}}},
            })
            await connection.conversation.item.create(item={
                'type': 'message', 'role': 'user',
                'content': [{'type': 'input_text', 'text': text}],
            })
            await connection.response.create(response={'output_modalities': ['audio']})
            async for event in connection:
                if event.type == 'error':
                    raise RuntimeError('Realtime speech provider reported an error')
                if event.type == 'response.output_audio.delta':
                    chunk = base64.b64decode(event.delta, validate=True)
                    total += len(chunk)
                    if total > 8_000_000:
                        raise ValueError('Realtime speech exceeded audio size limit')
                    chunks.append(chunk)
                elif event.type == 'response.output_audio_transcript.done':
                    transcript = event.transcript
                elif event.type == 'response.done':
                    if event.response.status != 'completed' or not chunks or not transcript or not same_words(text, transcript):
                        raise RuntimeError('Realtime speech was incomplete or changed the requested words')
                    return b''.join(chunks)
    raise RuntimeError('Realtime speech ended before completion')
