"""Continuous microphone capture, VAD, and cancellable answer playback."""
import asyncio
from array import array
import base64
from collections import deque
from contextlib import AsyncExitStack
import io
import json
import logging
import math
import os
import re
from pathlib import Path
import sys
import time
import uuid
import wave

from .agent import answer_question, ConversationContext
from .tasks import SessionList
from .timers import SessionTimers
from .home_assistant import HomeAssistant
from .errors import user_error, SpeechServiceError, VoiceCommandModelUnavailable, MissingProviderCredential

log = logging.getLogger(__name__)
RATE = 16000
FRAME_MS = 30
FRAME = RATE * FRAME_MS // 1000
SESSION_ID = uuid.uuid4().hex


def onset_frames():
    """Choose how many consecutive voiced frames start a turn."""
    try:
        count = int(os.getenv('ME4_VAD_ONSET_FRAMES', '8'))
    except ValueError as exc:
        raise ValueError('ME4_VAD_ONSET_FRAMES must be an integer from 3 to 15') from exc
    if not 3 <= count <= 15:
        raise ValueError('ME4_VAD_ONSET_FRAMES must be an integer from 3 to 15')
    return count


def is_stop_command(text):
    return bool(re.fullmatch(r'\s*(?:stop|cancel|quiet)[\s.!?]*', text, re.I))


def is_change_request(text):
    """Recognize only standalone requests to rephrase, never a new question."""
    return bool(re.fullmatch(
        r'\s*(?:let me (?:change|rephrase) (?:that|the question)|how about (?:this|another) question)[\s.!?]*',
        text, re.I))


def is_confirmation(text):
    return bool(re.fullmatch(r'\s*(?:(?:please|can you|could you)\s+)?confirm action[\s.!?]*', text, re.I))


def confirmation_allowed(text, during_prior_turn, since_playback):
    """Do not treat playback echo or its immediate tail as confirmation."""
    if not is_confirmation(text):
        return True
    return not during_prior_turn and since_playback >= 1.0


def addressed_question(text, phrase):
    """Optionally require an address at the beginning of a transcript."""
    phrase = phrase.strip()
    if not phrase:
        return text
    words = phrase.split()
    pattern = r'^\s*' + r'\s+'.join(map(re.escape, words)) + r'(?=$|[\s,.:!?-])'
    match = re.match(pattern, text, re.I)
    if not match:
        return None
    return text[match.end():].lstrip(' ,.:!?-')


class RequestBudget:
    """Limit billable transcription calls, including calls later cancelled."""
    def __init__(self, maximum):
        if maximum < 0:
            raise ValueError('ME4_MAX_ASR_REQUESTS must be zero or a positive integer')
        self.maximum = maximum
        self.used = 0

    def reserve(self):
        if self.maximum and self.used >= self.maximum:
            return False
        self.used += 1
        return True

    @property
    def exhausted(self):
        return self.maximum > 0 and self.used >= self.maximum


class EmptyTranscriptGuard:
    """Stop after repeated empty transcriptions; real noise may transcribe as text."""
    def __init__(self, maximum):
        if maximum < 0:
            raise ValueError('ME4_MAX_EMPTY_TRANSCRIPTS must be zero or a positive integer')
        self.maximum = maximum
        self.count = 0

    def record(self, text):
        self.count = 0 if text.strip() else self.count + 1
        return self.maximum > 0 and self.count >= self.maximum


class TranscriptionRateGuard:
    """Stop a burst before sending another paid transcription request."""
    def __init__(self, maximum, window=30):
        if maximum < 0:
            raise ValueError('ME4_MAX_ASR_PER_30_SECONDS must be zero or a positive integer')
        self.maximum = maximum
        self.window = window
        self.starts = deque()

    def reserve(self, now):
        while self.starts and now - self.starts[0] >= self.window:
            self.starts.popleft()
        if self.maximum and len(self.starts) >= self.maximum:
            return False
        self.starts.append(now)
        return True


def minimum_voiced_frames(required_onset):
    try:
        value = int(os.getenv('ME4_MIN_VOICED_FRAMES', '12'))
    except ValueError as exc:
        raise ValueError('ME4_MIN_VOICED_FRAMES must be an integer from 3 to 100') from exc
    if not 3 <= value <= 100:
        raise ValueError('ME4_MIN_VOICED_FRAMES must be an integer from 3 to 100')
    return max(value, required_onset)


def preroll_frames(required_onset):
    """Keep a bounded audio history before VAD accepts an onset."""
    try:
        milliseconds = int(os.getenv('ME4_VAD_PREROLL_MS', '300'))
    except ValueError as exc:
        raise ValueError('ME4_VAD_PREROLL_MS must be 300–1500 in 30 ms increments') from exc
    if not 300 <= milliseconds <= 1500 or milliseconds % FRAME_MS:
        raise ValueError('ME4_VAD_PREROLL_MS must be 300–1500 in 30 ms increments')
    return max(milliseconds // FRAME_MS, required_onset + 2)


def silence_frames():
    try:
        milliseconds = int(os.getenv('ME4_VAD_SILENCE_MS', '600'))
    except ValueError as exc:
        raise ValueError('ME4_VAD_SILENCE_MS must be 300–1500 in 30 ms increments') from exc
    if not 300 <= milliseconds <= 1500 or milliseconds % FRAME_MS:
        raise ValueError('ME4_VAD_SILENCE_MS must be 300–1500 in 30 ms increments')
    return milliseconds // FRAME_MS


def wav_bytes(pcm):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm)
    return stream.getvalue()


def event(name, **fields):
    path = os.getenv('ME4_BENCHMARK_FILE')
    if path:
        with open(path, 'a', encoding='utf-8') as out:
            out.write(json.dumps({'session': SESSION_ID, 'event': name, 'monotonic_ns': time.monotonic_ns(), **fields}) + '\n')


def device(name):
    value = os.getenv(name, '').strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        # sounddevice resolves a unique case-insensitive device name substring.
        return value


def readiness_settings():
    enabled = os.getenv('ME4_READY_BEEP', '1')
    if enabled not in ('0', '1'):
        raise ValueError('ME4_READY_BEEP must be 0 or 1')
    try:
        duration = int(os.getenv('ME4_READY_BEEP_MS', '150'))
        guard = int(os.getenv('ME4_READY_BEEP_GUARD_MS', '150'))
        volume = float(os.getenv('ME4_READY_BEEP_VOLUME', '0.12'))
    except ValueError as exc:
        raise ValueError('Invalid readiness beep configuration') from exc
    if not 40 <= duration <= 500 or not 0 <= guard <= 1000 or not 0 < volume <= 0.5:
        raise ValueError('Readiness beep duration, guard or volume is outside the allowed range')
    return enabled == '1', duration, guard, volume


def readiness_pcm(duration_ms, guard_ms, volume):
    """A short 750 Hz cue, faded at both ends, followed by a silent guard."""
    rate = 24000; count = rate * duration_ms // 1000; fade = min(rate // 100, count // 2)
    samples = array('h', (int(32767 * volume * min(1, i / fade, (count - 1 - i) / fade) *
                              math.sin(2 * math.pi * 750 * i / rate)) for i in range(count)))
    samples.extend([0] * (rate * guard_ms // 1000))
    if sys.byteorder != 'little': samples.byteswap()
    return samples.tobytes()


def output_channels():
    value = os.getenv('ME4_OUTPUT_CHANNELS', '1')
    if value not in ('1', '2'):
        raise ValueError('ME4_OUTPUT_CHANNELS must be 1 or 2')
    return int(value)


def output_pcm(mono, channels):
    """Duplicate little-endian mono PCM16 to left and right when requested."""
    if channels not in (1, 2) or len(mono) % 2:
        raise ValueError('Output must be mono PCM16 and one or two channels')
    if channels == 1:
        return mono
    stereo = bytearray(len(mono) * 2)
    stereo[0::4] = stereo[2::4] = mono[0::2]
    stereo[1::4] = stereo[3::4] = mono[1::2]
    return bytes(stereo)


def play_readiness(sd, settings):
    _, duration, guard, volume = settings
    channels = output_channels()
    with sd.RawOutputStream(samplerate=24000, channels=channels, dtype='int16', device=device('ME4_OUTPUT_DEVICE')) as output:
        output.write(output_pcm(readiness_pcm(duration, guard, volume), channels))


def waiting_cue_settings():
    enabled = os.getenv('ME4_WAIT_CUE', '0')
    if enabled not in ('0', '1'):
        raise ValueError('ME4_WAIT_CUE must be 0 or 1')
    try:
        delay = float(os.getenv('ME4_WAIT_CUE_DELAY', '2'))
    except ValueError as exc:
        raise ValueError('ME4_WAIT_CUE_DELAY must be 0–10 seconds') from exc
    if not 0 <= delay <= 10:
        raise ValueError('ME4_WAIT_CUE_DELAY must be 0–10 seconds')
    text = os.getenv('ME4_WAIT_CUE_TEXT', 'Please wait patiently, my friend.').strip()
    if not text or len(text) > 160 or any(ord(c) < 32 for c in text):
        raise ValueError('ME4_WAIT_CUE_TEXT must be 1–160 printable characters')
    return enabled == '1', delay, text


async def await_with_waiting_cue(answer, cue, delay):
    """Cancel and drain the cue before returning or propagating cancellation."""
    task = asyncio.create_task(answer)
    async def delayed_cue():
        await asyncio.sleep(delay)
        if not task.done():
            await cue()
    pending_cue = asyncio.create_task(delayed_cue())
    try:
        return await task
    finally:
        if not pending_cue.done(): pending_cue.cancel()
        await asyncio.gather(pending_cue, return_exceptions=True)
        if not task.done(): task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def speech_subprocess_env(environment):
    """Pass the speech provider key, but not unrelated integration credentials."""
    excluded = ('ME4_HA_', 'ME4_TWILIO_', 'TWILIO_')
    return {key: value for key, value in environment.items()
            if not key.startswith(excluded) and key not in ('GITHUB_TOKEN', 'GH_TOKEN')}


def speech_parts(text):
    """Split a validated answer into bounded speech requests."""
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    parts = []
    for sentence in sentences:
        while len(sentence) > 4000:
            cut = sentence.rfind(' ', 0, 4000)
            cut = cut if cut > 0 else 4000
            parts.append(sentence[:cut])
            sentence = sentence[cut:].lstrip()
        if sentence:
            parts.append(sentence)
    return parts


async def write_audio(stream, audio):
    """Abort on cancellation, and wait for any in-flight write before closing."""
    for offset in range(0, len(audio), 960):
        write = asyncio.create_task(asyncio.to_thread(stream.write, audio[offset:offset+960]))
        try:
            await asyncio.shield(write)
        except asyncio.CancelledError:
            # PortAudio abort wakes a blocked write.  The caller owns close(),
            # which must not race the still-running worker thread.
            try:
                stream.abort()
            finally:
                try:
                    await write
                except Exception:
                    pass  # An aborted write may report a device error.
            raise


async def play_segments(parts, synthesize, play):
    """Prepare the next validated segment during the current segment's playback."""
    iterator = iter(parts)
    first = next(iterator, None)
    if first is None:
        return
    pending = asyncio.create_task(synthesize(first))
    try:
        for next_part in iterator:
            audio = await pending
            pending = asyncio.create_task(synthesize(next_part))
            await play(audio)
        audio = await pending
        pending = None
        await play(audio)
    finally:
        if pending is not None and not pending.done():
            pending.cancel()
        if pending is not None:
            await asyncio.gather(pending, return_exceptions=True)


async def stream_transcription(asr, audio_queue, stream_id):
    """Send bounded batches while recording, then return the committed transcript."""
    async def call(name, arguments):
        result = await asr.call_tool(name, arguments)
        if result.isError:
            raise SpeechServiceError('ASR')
        return result.content[0].text
    try:
        await call('stream_open', {'stream_id': stream_id})
        frames = []
        while True:
            frame = await audio_queue.get()
            if frame is None or len(frames) == 4:
                if frame is not None:
                    frames.append(frame)
                if frames:
                    await call('stream_append', {'stream_id': stream_id,
                        'pcm_base64': base64.b64encode(b''.join(frames)).decode('ascii')})
                    frames = []
                if frame is None:
                    break
            else:
                frames.append(frame)
        return (await call('stream_finish', {'stream_id': stream_id})).strip()
    finally:
        try:
            async with asyncio.timeout(3):
                await asr.call_tool('stream_cancel', {'stream_id': stream_id})
        except Exception:
            log.warning('Unable to close streaming transcription session')


async def run(database):
    import sounddevice as sd
    import webrtcvad
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    if not os.getenv('OPENAI_API_KEY'):
        raise MissingProviderCredential()
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=100)
    vad = webrtcvad.Vad(int(os.getenv('ME4_VAD_MODE', '2')))
    ready_settings = readiness_settings()
    wait_enabled, wait_delay, wait_text = waiting_cue_settings()
    channels = output_channels()
    capture_enabled = not ready_settings[0]
    asr_backend = os.getenv('ME4_ASR_BACKEND', 'file')
    if asr_backend not in ('file', 'realtime'):
        raise ValueError('ME4_ASR_BACKEND must be file or realtime')
    required_onset = onset_frames()
    minimum_voiced = minimum_voiced_frames(required_onset)
    required_silence = silence_frames()
    required_preroll = preroll_frames(required_onset)
    try:
        request_budget = RequestBudget(int(os.getenv('ME4_MAX_ASR_REQUESTS', '20')))
        empty_guard = EmptyTranscriptGuard(int(os.getenv('ME4_MAX_EMPTY_TRANSCRIPTS', '3')))
        rate_guard = TranscriptionRateGuard(int(os.getenv('ME4_MAX_ASR_PER_30_SECONDS', '4')))
    except ValueError as exc:
        raise ValueError('ASR and empty-transcript limits must be zero or positive integers') from exc
    stop_session = asyncio.Event()
    audio_lost = asyncio.Event()
    playback = None
    playback_active = False
    last_playback_end = 0.0
    turn = None
    streaming_task = None
    streaming_queue = None
    sequence = 0
    session_list = SessionList()
    session_timers = SessionTimers()
    home_assistant = HomeAssistant()
    conversation = ConversationContext()
    address_phrase = os.getenv('ME4_ADDRESS_PHRASE', '').strip()
    if len(address_phrase) > 80:
        raise ValueError('ME4_ADDRESS_PHRASE must be at most 80 characters')
    vcm = None
    vcm_directory = os.getenv('ME4_VCM_MODEL_DIR', '').strip()
    if vcm_directory:
        if asr_backend != 'file' or address_phrase.casefold() not in ('', 'assistant'):
            raise ValueError('The optional voice command model requires file ASR and an empty or assistant address phrase')
        try:
            from .vcm import VoiceCommandModel
            vcm = VoiceCommandModel(vcm_directory, float(os.getenv('ME4_VCM_THRESHOLD', '0.25')))
        except Exception as exc:
            raise VoiceCommandModelUnavailable() from exc
    if not Path(database).exists():
        print('No document index found. Greetings and local tools work; use me4 ingest ZIP to load documents.', flush=True)

    def callback(indata, frames, timing, status):
        if not capture_enabled:
            return
        if status:
            log.warning('Audio input status: %s', status)
            if asr_backend == 'realtime':
                loop.call_soon_threadsafe(audio_lost.set)
        data = bytes(indata)
        def put():
            if queue.full():
                queue.get_nowait()
                log.warning('Audio input queue overflow; dropped a frame')
                if asr_backend == 'realtime':
                    audio_lost.set()
            queue.put_nowait(data)
        loop.call_soon_threadsafe(put)

    async with AsyncExitStack() as stack:
        from .noise import configured_filter
        noise_filter = configured_filter()
        if noise_filter is not None: stack.callback(noise_filter.close)
        sessions = []
        for kind in ('asr', 'tts'):
            params = StdioServerParameters(command=sys.executable, args=['-m', 'me4.speech_server', kind], env=speech_subprocess_env(os.environ))
            reader, writer = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(reader, writer))
            await session.initialize()
            sessions.append(session)
        asr, tts = sessions

        async def prepare_waiting_audio():
            try:
                result = await tts.call_tool('synthesize', {'text': wait_text})
                if result.isError: raise SpeechServiceError('TTS')
                audio = base64.b64decode(result.content[0].text, validate=True)
                if not audio or len(audio) % 2 or len(audio) > 720_000: raise ValueError('Invalid cue audio')
                return audio
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning('Waiting cue preparation failed (%s); continuing without it', type(exc).__name__)
                return None

        cue_audio = asyncio.create_task(prepare_waiting_audio()) if wait_enabled else None
        async def stop_cue_preparation():
            if cue_audio is not None:
                if not cue_audio.done(): cue_audio.cancel()
                await asyncio.gather(cue_audio, return_exceptions=True)
        stack.push_async_callback(stop_cue_preparation)

        async def speak(answer, citations, turn_id=None):
            nonlocal playback, playback_active, last_playback_end
            if turn_id is not None: event('tts_start', turn=turn_id)
            spoken = answer
            for citation in citations:
                label, source = citation.split(' ', 1)
                spoken = spoken.replace(label, f' (source: {source})')
            playback = sd.RawOutputStream(samplerate=24000, channels=channels, dtype='int16', device=device('ME4_OUTPUT_DEVICE'), blocksize=480)
            playback.start()
            started = False
            async def synthesize(part):
                result = await tts.call_tool('synthesize', {'text': part})
                if result.isError: raise SpeechServiceError('TTS')
                return base64.b64decode(result.content[0].text, validate=True)
            async def play(audio):
                nonlocal started, playback_active
                if not started:
                    if turn_id is not None:
                        event('tts_end', turn=turn_id)
                        event('playback_start', turn=turn_id)
                    started = True; playback_active = True
                await write_audio(playback, output_pcm(audio, channels))
            await play_segments(speech_parts(spoken), synthesize, play)
            playback.stop(); playback.close(); playback = None
            playback_active = False
            last_playback_end = time.monotonic()
            if turn_id is not None: event('playback_end', turn=turn_id)

        def abort_playback():
            nonlocal playback, playback_active, last_playback_end
            if playback is not None:
                playback.abort(); playback.close(); playback = None
                last_playback_end = time.monotonic()
            playback_active = False

        async def waiting_cue(turn_id):
            nonlocal playback, playback_active, last_playback_end
            try:
                event('waiting_cue_requested', turn=turn_id)
                audio = await asyncio.shield(cue_audio)
                if not audio: return
                playback = sd.RawOutputStream(samplerate=24000, channels=channels, dtype='int16',
                                              device=device('ME4_OUTPUT_DEVICE'), blocksize=480)
                playback.start()
                playback_active = True
                event('waiting_cue_playback_start', turn=turn_id)
                await write_audio(playback, output_pcm(audio, channels))
                playback.stop(); playback.close(); playback = None
                playback_active = False
                last_playback_end = time.monotonic()
                event('waiting_cue_playback_end', turn=turn_id)
            except asyncio.CancelledError:
                abort_playback()
                event('waiting_cue_cancelled', turn=turn_id)
                raise
            except Exception as exc:
                abort_playback()
                log.warning('Waiting cue failed (%s); continuing answer', type(exc).__name__)

        async def announce(message):
            try:
                print('Session alert:', message, flush=True)
                await speak(message, [])
            except asyncio.CancelledError:
                abort_playback()
                raise
            except Exception as exc:
                abort_playback()
                log.error('Session alert failed (%s)', type(exc).__name__)
                print('The alert could not be spoken. Check the speaker, network and speech service.', flush=True)

        async def process(pcm, turn_id, streamed=None, allow_confirmation=True):
            nonlocal playback, playback_active
            cue_started = False
            async def turn_cue():
                nonlocal cue_started
                if not cue_started:
                    cue_started = True
                    await waiting_cue(turn_id)
            try:
                local_command = None
                if vcm is not None and streamed is None:
                    try:
                        local_command = await asyncio.to_thread(vcm.recognize, pcm)
                    except Exception as exc:
                        raise VoiceCommandModelUnavailable() from exc
                if local_command == 'ME4_STOP':
                    print('Stopped.', flush=True)
                    return
                if local_command == 'ME4_TIME':
                    question = ('assistant ' if address_phrase else '') + 'what time is it?'
                    print('Local voice command recognized: time.', flush=True)
                elif streamed is None:
                    if not rate_guard.reserve(time.monotonic()):
                        print('Too many transcription requests in 30 seconds; stopping. Check microphone noise and audio devices.', flush=True)
                        stop_session.set()
                        return
                    if not request_budget.reserve():
                        stop_session.set()
                        return
                    event('asr_start', turn=turn_id)
                    result = await asr.call_tool('transcribe', {'wav_base64': base64.b64encode(wav_bytes(pcm)).decode()})
                    if result.isError: raise SpeechServiceError('ASR')
                    question = result.content[0].text.strip()
                else:
                    question = await streamed
                if local_command is None:
                    event('asr_end', turn=turn_id)
                if empty_guard.record(question):
                    print('Repeated empty transcriptions; stopping. Check microphone noise and audio devices.', flush=True)
                    stop_session.set()
                    return
                if not question: return
                if is_stop_command(question):
                    print('Stopped.', flush=True)
                    return
                question = addressed_question(question, address_phrase)
                if question is None:
                    print('Speech ignored: address phrase not detected.', flush=True)
                    return
                if not question:
                    print('Address detected; please include a question.', flush=True)
                    return
                if is_stop_command(question):
                    print('Stopped.', flush=True)
                    return
                if is_change_request(question):
                    print('Agent: Go ahead with your new question.', flush=True)
                    await speak('Go ahead with your new question.', [], turn_id)
                    return
                if not allow_confirmation and is_confirmation(question):
                    print('Wait until the agent finishes speaking, then repeat confirm action.', flush=True)
                    return
                print('You:', question, flush=True)
                event('model_start', turn=turn_id)
                external_answer = await home_assistant.handle(question)
                if re.fullmatch(r'\s*(?:clear|reset) conversation[\s.!?]*', question, re.I):
                    conversation.clear()
                    task_answer = 'Conversation context cleared.'
                else:
                    task_answer = session_list.handle(question)
                    if task_answer is None:
                        task_answer = session_timers.handle(question)
                    if task_answer is None:
                        task_answer = external_answer
                if task_answer is None:
                    request = answer_question(question, database, history=conversation.history(),
                        on_model_event=lambda name: event(name, turn=turn_id))
                    if wait_enabled:
                        answer, citations = await await_with_waiting_cue(request, turn_cue, wait_delay)
                    else:
                        answer, citations = await request
                    conversation.add(question)
                else:
                    answer, citations = task_answer, []
                event('model_end', turn=turn_id)
                print('Agent:', answer, *citations, sep='\n', flush=True)
                await speak(answer, citations, turn_id)
            except asyncio.CancelledError:
                abort_playback()
                event('cancelled', turn=turn_id)
                raise
            except Exception as exc:
                log.error('Turn failed (%s); check device, connectivity and provider configuration', type(exc).__name__)
                abort_playback()
                print(user_error(exc), flush=True)
            finally:
                from .provider_budget import budget_exhausted
                if budget_exhausted() and not stop_session.is_set():
                    print('Provider request budget reached; stopping.', flush=True)
                    stop_session.set()
                if request_budget.exhausted and not stop_session.is_set():
                    print('Transcription request limit reached; stopping. Restart the session to continue.', flush=True)
                    stop_session.set()

        try:
            with sd.RawInputStream(samplerate=RATE, blocksize=FRAME, channels=1, dtype='int16', device=device('ME4_INPUT_DEVICE'), callback=callback):
                if ready_settings[0]:
                    try:
                        await asyncio.to_thread(play_readiness, sd, ready_settings)
                    except Exception as exc:
                        log.warning('Readiness tone unavailable (%s); check the output device', type(exc).__name__)
                        print('Readiness tone unavailable; check the speaker. Listening will still start.', flush=True)
                capture_enabled = True
                event('ready')
                print('Listening. Press Ctrl-C to stop. Use headphones to reduce echo.', flush=True)
                active, silence, frames, voiced = False, 0, [], 0
                preroll = deque(maxlen=required_preroll)
                pending_alerts = deque()
                onset = 0
                allow_confirmation = True
                processing_interruption = None
                while not stop_session.is_set():
                    pending_alerts.extend(session_timers.pop_due())
                    if pending_alerts and not active and onset == 0 and (turn is None or turn.done()):
                        turn = asyncio.create_task(announce(pending_alerts.popleft()))
                    if audio_lost.is_set():
                        print('Audio input lost frames; stopping streaming transcription. Check the microphone and system load.', flush=True)
                        stop_session.set()
                        break
                    try:
                        frame = await asyncio.wait_for(queue.get(), timeout=0.25)
                    except TimeoutError:
                        continue
                    if stop_session.is_set():
                        break
                    if noise_filter is not None:
                        frame = noise_filter.process(frame)
                    speech = vad.is_speech(frame, RATE)
                    if not active:
                        preroll.append(frame)
                        onset = onset + 1 if speech else 0
                    if not active and onset >= required_onset:
                        active = True; silence = 0; frames = list(preroll)[:-1]; voiced = onset - 1
                        preroll.clear(); onset = 0
                        event('speech_start')
                        allow_confirmation = confirmation_allowed('confirm action', bool(turn and not turn.done()),
                                                                  time.monotonic() - last_playback_end)
                        if turn and not turn.done():
                            if playback_active:
                                turn.cancel()
                                try: await turn
                                except asyncio.CancelledError: pass
                                event('interruption_stopped', during_playback=True, voiced_frames=voiced + 1)
                            else:
                                processing_interruption = turn
                    if active:
                        frames.append(frame)
                        voiced += bool(speech)
                        if processing_interruption is not None:
                            if processing_interruption.done():
                                processing_interruption = None
                            elif playback_active or voiced >= minimum_voiced:
                                during_playback = playback_active
                                processing_interruption.cancel()
                                try: await processing_interruption
                                except asyncio.CancelledError: pass
                                processing_interruption = None
                                event('interruption_stopped', during_playback=during_playback, voiced_frames=voiced)
                        if asr_backend == 'realtime' and streaming_task is None and voiced >= minimum_voiced:
                            if not rate_guard.reserve(time.monotonic()) or not request_budget.reserve():
                                print('Transcription request limit reached; stopping. Check microphone noise and audio devices.', flush=True)
                                stop_session.set()
                                break
                            streaming_queue = asyncio.Queue(maxsize=333)
                            if len(frames) >= streaming_queue.maxsize:
                                print('Streaming audio backlog exceeded its limit; stopping. Check microphone noise.', flush=True)
                                stop_session.set()
                                break
                            streaming_task = asyncio.create_task(stream_transcription(asr, streaming_queue, uuid.uuid4().hex))
                            event('asr_start', turn=sequence + 1)
                            for previous in frames:
                                streaming_queue.put_nowait(previous)
                        elif streaming_queue is not None:
                            try:
                                streaming_queue.put_nowait(frame)
                            except asyncio.QueueFull:
                                print('Streaming audio backlog exceeded its limit; stopping. Check the connection.', flush=True)
                                stop_session.set()
                                break
                        silence = 0 if speech else silence + 1
                        if silence >= required_silence or len(frames) >= 1000:
                            active = False
                            processing_interruption = None
                            if voiced >= minimum_voiced:
                                sequence += 1
                                event('speech_end', turn=sequence, voiced_frames=voiced, captured_frames=len(frames))
                                if streaming_queue is not None:
                                    try:
                                        streaming_queue.put_nowait(None)
                                    except asyncio.QueueFull:
                                        print('Streaming audio backlog exceeded its limit; stopping. Check the connection.', flush=True)
                                        stop_session.set()
                                        break
                                turn = asyncio.create_task(process(b''.join(frames), sequence, streaming_task, allow_confirmation))
                                streaming_task = None; streaming_queue = None
                            elif streaming_task is not None:
                                streaming_task.cancel()
                                await asyncio.gather(streaming_task, return_exceptions=True)
                                streaming_task = None; streaming_queue = None
                                if request_budget.exhausted:
                                    print('Transcription request limit reached; stopping.', flush=True)
                                    stop_session.set()
        finally:
            if streaming_task is not None:
                streaming_task.cancel()
                await asyncio.gather(streaming_task, return_exceptions=True)
            if turn and not turn.done():
                turn.cancel()
                try: await turn
                except asyncio.CancelledError: pass
