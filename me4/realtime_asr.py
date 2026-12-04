"""A single bounded Realtime transcription turn; no partial text is logged."""
import asyncio
from array import array
import base64
from contextlib import AsyncExitStack
import sys


def pcm16_to_24k(pcm):
    """Linearly resample 16 kHz mono PCM16 to 24 kHz in independent even frames."""
    if not pcm or len(pcm) % 4:
        raise ValueError('Audio must contain an even number of PCM16 samples')
    source = array('h'); source.frombytes(pcm)
    if sys.byteorder != 'little': source.byteswap()
    output = array('h')
    for i in range(0, len(source), 2):
        first, second = source[i], source[i + 1]
        following = source[i + 2] if i + 2 < len(source) else second
        output.extend((first, (first + 2 * second) // 3, (2 * second + following) // 3))
    if sys.byteorder != 'little': output.byteswap()
    return output.tobytes()


class RealtimeTranscription:
    """One session and one manual commit; each instance owns its connection."""
    def __init__(self, client, model):
        self.client, self.model = client, model
        self.stack = AsyncExitStack()
        self.connection = None
        self.total = 0

    async def _receive(self):
        event = await self.connection.recv()
        if event.type == 'error':
            raise RuntimeError('Realtime transcription provider reported an error')
        return event

    async def _wait(self, event_type):
        while (await self._receive()).type != event_type:
            pass

    async def open(self):
        try:
            async with asyncio.timeout(20):
                self.connection = await self.stack.enter_async_context(
                    self.client.realtime.connect(extra_query={'intent': 'transcription'}))
                await self._wait('session.created')
                await self.connection.session.update(session={
                    'type': 'transcription', 'audio': {'input': {
                        'format': {'type': 'audio/pcm', 'rate': 24000},
                        'transcription': {'model': self.model}, 'turn_detection': None,
                    }},
                })
                await self._wait('session.updated')
        except BaseException:
            await self.close()
            raise

    async def append(self, pcm):
        if self.connection is None:
            raise RuntimeError('Realtime transcription session is not open')
        self.total += len(pcm)
        if self.total > 1_000_000:
            raise ValueError('Streaming recording exceeds size limit')
        data = base64.b64encode(pcm16_to_24k(pcm)).decode('ascii')
        async with asyncio.timeout(10):
            await self.connection.input_audio_buffer.append(audio=data)

    async def finish(self):
        if not self.total:
            raise ValueError('No audio was sent for transcription')
        async with asyncio.timeout(45):
            await self.connection.input_audio_buffer.commit()
            item_id, completed, failed = None, {}, set()
            while True:
                event = await self._receive()
                if event.type == 'input_audio_buffer.committed':
                    if item_id is not None or not event.item_id:
                        raise RuntimeError('Unexpected transcription commit acknowledgement')
                    item_id = event.item_id
                elif event.type in ('conversation.item.input_audio_transcription.completed',
                                    'conversation.item.input_audio_transcription.failed'):
                    if event.content_index != 0 or not event.item_id:
                        raise RuntimeError('Unexpected transcription result')
                    if event.type.endswith('.completed'):
                        completed[event.item_id] = event.transcript
                    else:
                        failed.add(event.item_id)
                    if len(completed) + len(failed) > 32:
                        raise RuntimeError('Too many transcription results in one session')
                if item_id in failed:
                    raise RuntimeError('Realtime transcription failed')
                if item_id in completed:
                    text = completed[item_id]
                    if not isinstance(text, str):
                        raise RuntimeError('Invalid transcription result')
                    return text

    async def close(self):
        self.connection = None
        await self.stack.aclose()
