# Setup and evaluation guide

Commands below target a Raspberry Pi 5 with 64-bit Linux, Python 3.11–3.13, a microphone and headphones or speaker, internet access, and an OpenAI API key with access to the configured models. On December 3, 2026 the project was installed and tests ran on the supplied Pi with Ubuntu 26.04.1 aarch64 and a separate Python 3.13 environment. Synthetic provider checks and one audible cited answer with user-confirmed interruption passed on the Pi; reliability and timing remain unverified. API requests incur charges. Audio, question text, selected excerpts, and filenames leave the Pi for OpenAI. The voice is AI-generated; disclose that to listeners.

## 1. Install prerequisites on the Pi

For a fresh installation with a supported Python 3.11–3.13, open a terminal in the copied `me4-voice-agent` directory. The supplied Ubuntu 26.04 Pi uses system Python 3.14: skip this generic block and follow the Pi-specific section below instead. The following installs the virtual-environment tools, compiler and PortAudio (the audio device library); it may prompt for your Pi password:

```sh
sudo apt update
sudo apt install -y python3 python3-venv python3-pip build-essential portaudio19-dev libportaudio2
python3 --version
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

Expect the last command to finish without an error and `me4 --help` to list commands. If Python is outside 3.11–3.13, install a supported version before creating the environment. If package download fails, check network/DNS and try again. Python dependencies are version ranges, not a lockfile; availability and compatibility must be checked at installation time. Reopen the environment in each new terminal with `. .venv/bin/activate`.


### Supplied Pi: Ubuntu 26.04 and Python 3.14

The supplied Pi already has the project installed at `~/me4-voice-agent/.venv` using Python 3.13.18. Its system Python 3.14 is outside this project's declared support. To use the existing installation, connect to the Pi and run:

```sh
cd ~/me4-voice-agent
. .venv/bin/activate
me4 devices
```

For a **new** installation on a similar Ubuntu system where Python 3.13 is missing, use a separate bootstrap environment and [uv's managed Python](https://docs.astral.sh/uv/guides/install-python/); network access is required. These are the same operations used on the supplied Pi, with a persistent bootstrap directory instead of a temporary one. Do not recreate the existing Pi `.venv` unless intentionally reinstalling it.

```sh
python3 -m venv ~/.local/share/me4-bootstrap
~/.local/share/me4-bootstrap/bin/python -m pip install uv
~/.local/share/me4-bootstrap/bin/uv python install 3.13
cd ~/me4-voice-agent
~/.local/share/me4-bootstrap/bin/uv venv --seed --python 3.13 .venv
~/.local/share/me4-bootstrap/bin/uv pip install --python .venv/bin/python -e .
. .venv/bin/activate
me4 devices
```

The supplied Pi already has PortAudio installed and detected a USB microphone and output on December 3. Device indices can change. Simultaneous microphone capture and silent output opened successfully; this does not verify audible playback or speech recognition.

## 2. Configure credentials and audio

Set the key in this shell without putting it in a tracked file. The read command hides the key as you type; obtain it from your provider account and do not share it. It is inherited by local speech subprocesses.

```sh
read -rs OPENAI_API_KEY
export OPENAI_API_KEY
export ME4_CHAT_MODEL=gpt-4o-mini
export ME4_ASR_MODEL=gpt-transcribe
export ME4_TTS_MODEL=gpt-4o-mini-tts
export ME4_TTS_VOICE=coral
export ME4_LOG_LEVEL=INFO
me4 devices
```

`me4 devices` lists inputs and outputs and their indices. Choose a microphone with input channels and an output with output channels. Leave both unset to use system defaults, or set a unique part of each device name (replace the examples with names from your list):

```sh
export ME4_INPUT_DEVICE='USB Microphone'
export ME4_OUTPUT_DEVICE='USB Audio'
```

Name matches must be unique for the requested input or output; if a name is ambiguous, use more of the name or the current index shown by `me4 devices`. Indices can change after reconnecting. If no device appears, reconnect it, check `arecord -l` and `aplay -l` (install `alsa-utils` if needed), and verify system audio settings. If opening a device fails, choose another device supporting mono 16 kHz input and 24 kHz output. PipeWire/ALSA setup varies; see the [Pi audio guide](https://www.raspberrypi.com/documentation/accessories/audio.html). Headphones reduce false VAD triggers caused by speaker feedback. `ME4_VAD_MODE` accepts 0–3 (default 2; higher is more aggressive). `ME4_DATABASE` changes the default `data/index.db` location. Set optional configuration as environment variables or in your trusted local settings file; do not add credential files to Git.

If only one stereo speaker works, test **left** and **right** separately in system sound settings. The default `ME4_OUTPUT_CHANNELS=1` opens mono output; some adapters route that to only one channel. Set `ME4_OUTPUT_CHANNELS=2` in the trusted settings file to duplicate the same mono cue and speech into both channels. The selected output must support two channels; use `1` for a mono-only output. On the supplied Pi, only the right-channel tone was heard; stereo duplication made the readiness beep audible. This does not repair or verify the other speaker.

### Check that a microphone is actually connected

An audio adapter can appear as an input even when no microphone is plugged into it. Run `me4 devices` and choose a device with input channels; a source whose name ends in `.monitor` captures speaker output, not the microphone. If using the supplied USB adapter, connect a compatible microphone to its microphone input (not its headphone/speaker output). A combined headset plug may require a compatible headset adapter; check the device markings rather than forcing a connector. In the Pi's **Settings → Sound → Input**, choose the USB microphone/adapter, unmute it, and watch the input level while speaking and while quiet. The meter should rise when you speak; a listed device or a working speaker alone does not verify capture. Reconnect the device and rerun `me4 devices` if it does not appear. Device names and indices can change. Once levels visibly respond, test one short voice question and reduce fan/speaker feedback if it triggers repeatedly. If the speaker is silent, check its separate power and physical volume control, fully seat its audio plug in the adapter’s speaker/headphone output, then use the system sound test. A detected output or signal in a digital monitor alone does not establish that the external speaker is audible.

On the supplied Pi, a private placeholder file was created at `~/.config/me4/credentials.env` (owner read/write only). After replacing the placeholder in a private terminal, load it into the current shell as follows; the file must contain only trusted shell assignments:

```sh
set -a
. ~/.config/me4/credentials.env
set +a
```

Do not print the file, enter its contents in chat, or copy it into the repository. The key is used only by commands started from that shell.

The two MCP servers start automatically as child processes of `me4 voice` and communicate over standard input/output (stdio), so no network port is opened or selected. Do not launch them separately for normal use. Provider requests use outbound HTTPS. If credentials are missing or access is denied, verify the key and model access; avoid pasting the key into logs or support requests.

When the microphone and local speech servers have initialized, the agent plays **one short readiness beep** and then prints “Listening.” Wait about half a second after the audible beep ends before speaking; the agent discards microphone frames during the beep and a 150 ms quiet tail so the cue itself is not passed to voice activity detection (VAD) or transcription. On the supplied Pi, one participant heard one beep and a six-second quiet test produced no fake transcription requests. This does not eliminate later room noise or guarantee provider connectivity. If the beep cannot play, the agent reports the output-device problem and starts listening without a cue.

In trusted settings, `ME4_READY_BEEP=0` disables the cue. `ME4_READY_BEEP_MS` accepts 40–500 (default 150), `ME4_READY_BEEP_GUARD_MS` accepts 0–1000 (default 150), and `ME4_READY_BEEP_VOLUME` accepts a value above 0 through 0.5 (default 0.12). A longer quiet tail can reduce residual feedback but may clip the beginning of speech if you start too soon. The cue is played only once per session, not for every answer or interruption.

`ME4_VAD_PREROLL_MS` controls how much recent audio is retained before voice activity detection accepts a speech onset (300–1500 ms, in 30 ms increments; default 300). A longer pre-roll can retain more quiet or softly spoken lead-in, but also includes more background sound, and cannot recover speech discarded during the readiness cue or its guard. `ME4_VAD_SILENCE_MS` sets the end-of-speech pause in 30 ms increments from 300 to 1500 (default 600). Longer pauses tolerate hesitations but delay answers. After speech starts, capture continues until this much silence or a 30-second maximum; it is not a fixed short window after the beep. Speech below the onset or minimum-voiced threshold may not be submitted. While a request is processing, a new onset must reach the minimum voiced duration before it cancels that request; speech onset during playback still interrupts immediately. These settings do not reliably distinguish room speech or echo from the user.

**If speech repeatedly interrupts processing:** In a six-second quiet-room Pi check with a fan present, VAD mode 2 marked 196 of 200 frames as speech; the USB adapter had automatic gain enabled. Temporarily lowering capture gain reduced signal level but still produced speech-like runs, and a spoken document attempt still failed. This does not prove the fan is the only cause or that changing gain fixes the problem. Check microphone placement and system input levels, try a quieter location or a different microphone, and compare normal speech with silence. Keep a way to interrupt playback; aggressive detection settings can miss real speech. The opt-in `ME4_BENCHMARK_FILE` records timing events and, for speech end and interruption, counts of 30 ms voiced/captured frames. It does not store audio or transcripts, but timing patterns can still reveal activity, so keep the file private and delete it when finished.

### Optional spoken waiting phrase

Set `ME4_WAIT_CUE=1` to try a spoken “Please wait patiently, my friend.” while a document/model answer is being gathered. It is **off by default** while interruption reliability is being evaluated. With cloud TTS the agent starts one cue-synthesis request at session initialization and keeps the resulting audio only in memory; this can incur a TTS charge even if no cue is ultimately played. It does not wait for cue preparation before the readiness beep. After transcription finishes, on each eligible slow turn, the cue begins after `ME4_WAIT_CUE_DELAY` seconds (default 2; allowed 0–10) if the answer is still pending and the cue is ready. `ME4_WAIT_CUE_TEXT` changes the phrase (1–160 printable characters). A fast answer skips the cue. If the answer arrives while the cue is playing, or the turn is cancelled, the agent cancels and drains the cue before continuing; cue errors do not replace the answer. The response itself remains fully checked for citation labels before speech.

For the tested Pi echo route, try the cue for one session using:

```sh
cd ~/me4-voice-agent
ME4_WAIT_CUE=1 ME4_PACTL="$HOME/.local/bin/pactl" ./run-voice-aec.sh
```

Add `--database /path/to/index.db` after the launcher when using a non-default index. A value for `ME4_WAIT_CUE` in the trusted settings file overrides the shell variable. Turn it off with `ME4_WAIT_CUE=0` (and remove or change any conflicting setting). The microphone stays open; there is no speaker identity check. Echo or other speech can still trigger a false interruption, including during the cue. One fan-on document/web trial through the echo route was reported to have a complete waiting phrase and answer, with no detected interruption; it returned web sources only and the time-limited session lacked a playback-end event. A later interruption trial did not reach the cue because processing was interrupted first. Fast/slow, failure and cancellation behavior passed simulated tests, but reliable live interruption during cue playback and freedom from stale acoustic output are **not established**.

A standalone “let me change that,” “let me rephrase the question,” or “how about this question?” prompts you to ask a new question after it is recognized. A phrase containing the actual question is not treated as this standalone command. “Stop” cancels the current answer when recognized. The detector still reacts before transcription: short speech or noise may interrupt playback, and a 360 ms voiced onset can cancel a request in progress. The assistant cannot reliably tell background speakers from you. If you repeat a question while an answer is being prepared, it can cancel the first request; wait for the response, or intentionally speak to interrupt. This behavior and the standalone phrase parser have automated tests, not a successful live confirmation for every phrase.

### Check network delay on the Pi

Use `ip route` to find the address after `default via`, then replace `192.168.1.1` below with that gateway address. The gateway ping tests the local connection. The HTTPS command requests no private data and uses no API key; HTTP 401 is expected because it is unauthenticated.

```sh
ip route
ping -c 5 -W 2 192.168.1.1
curl -sS -o /dev/null -w 'connect=%{time_connect} tls=%{time_appconnect} total=%{time_total} status=%{http_code}\n' --connect-timeout 5 --max-time 12 https://api.openai.com/v1/models
```

High or varying gateway latency suggests a local network problem; move the Pi nearer the access point or use Ethernet where practical, then repeat. Connection timing does not measure transcription, model or synthesis processing, and a handful of samples cannot establish long-term reliability. In one Pi run, five gateway replies averaged 473 ms; three HTTPS checks ranged from 0.79 to 1.85 s. Later gateway replies averaged 510 ms in five samples, even after the participant reported a connection improvement. A separate short chat request and short TTS request took 5.97 s and 6.44 s respectively, including network and provider processing. No physical mouth-to-ear measurement was made.

### Optional local noise suppression (experimental)

The normal physical USB route currently has no PipeWire filter. File ASR sends the completed audio to the provider; this code does not request a special voice-isolation setting. The optional Realtime ASR session also does not set `noise_reduction`; its provider default is not verified. [OpenAI documents optional Realtime noise reduction](https://developers.openai.com/api/reference/resources/realtime/client-events), but it runs at the provider and cannot prevent this application's earlier local VAD from firing. Acoustic echo cancellation uses a reference from the speaker; the optional PipeWire route described below is separate. Neither distinguishes the intended user from another person reliably.

The optional **SpeexDSP** preprocessor runs locally before both VAD and ASR. It is off by default and is not an AI model or echo canceller. It adapts to noise; it can also remove soft speech and alter word beginnings or endings. It does not guarantee fan removal or speaker separation. The supplied Pi has `libspeexdsp1` 1.2.1-3build1; on a compatible Ubuntu Pi where it is absent, install it with `sudo apt install libspeexdsp1` (network and administrator permission required). See the [Speex preprocessor API](https://www.speex.org/docs/api/speex-api-reference/group__SpeexPreprocessState.html).

To try it after loading the private credentials and trusted audio settings into the shell as described above, run:

```sh
cd ~/me4-voice-agent
ME4_NOISE_FILTER=speex ME4_NOISE_SUPPRESS_DB=-18 .venv/bin/me4 voice
```

The level is a maximum noise attenuation in dB, from -40 through -3; a more negative value can damage speech more. `ME4_NOISE_FILTER=off` is the default. If using `run-voice.sh`, put the same **non-secret** assignments in the trusted `~/.config/me4/settings.env`, taking care not to duplicate conflicting values; that launcher reloads settings after shell variables. An unavailable or incompatible library reports an error instead of silently claiming to filter. Both file and Realtime ASR receive the filtered frames, after readiness gating and before local VAD/pre-roll; barge-in remains enabled. The filter keeps state locally and does not write audio files. Existing voice-mode terminal output can display transcripts; avoid redirecting it to shared logs.

A synthetic Pi benchmark processed 300 seconds of generated audio in 0.521 CPU seconds (0.052 ms per 30 ms frame); the process peak RSS rose from 20,284 to 20,412 KiB in that single run, not a precise incremental memory measurement. A synthetic impulse peaked 10 ms later through the filter, excluding capture, buffering and provider delays. In one six-second live microphone sample with fan state unknown, both raw and filtered VAD reported zero speech frames; median normalized RMS changed from 0.002979 to 0.000478. No audio was saved. In one later fan-on quiet sample, raw VAD marked 3/200 frames as speech and Speex marked 36/200; the filtered longest run was 360 ms. In a fan-off quiet sample both marked 0/200. Normal and soft fan-on speech samples triggered both VAD paths, but their word accuracy and completeness were not established. A two-request provider comparison was inconclusive because the participant missed the cue. These checks do **not** verify fan-on speech intelligibility, soft words, natural pauses, echo, interruptions, or reliable false-trigger rates. Do not rely on the filter for class until tested in the actual room. It sends modified audio to the same provider; API token usage or cost savings have not been established. Stronger filtering does not guarantee fewer billed requests.

## 3. Ingest an evaluation ZIP

```sh
me4 ingest /path/to/evaluation.zip
```

Replace the path with the actual archive. The JSON report lists every file and its status. Unsupported formats and extraction failures are reported; empty PDF pages may need OCR. Extraction is in memory, rejects traversal and symbolic links, and applies size limits. Successfully readable files are indexed even if others fail. A new successful ingestion atomically replaces the old index; a failed or empty archive retains it. Check the report carefully before asking questions. DOCX/PPTX/XLSX support covers basic text, slides and cached sheet values; images, complex layouts, formulas without cached values, and scanned pages may not be represented. Do not load hostile archives in a privileged environment; parsing libraries are not a security sandbox.

## 4. Ask questions

```sh
me4 ask 'What do the documents say about the project deadline and its owner?'
me4 voice
```

The first command checks the index and model using text. In voice mode, speak naturally and pause; the program prints the transcript, answer and source labels. Interrupt during playback to test barge-in, then ask a new question. Press Ctrl-C to stop. Test a question the archive cannot answer; the expected behavior is an explicit uncertainty statement. If the service fails, check the printed error, connectivity, key and model access. Unverified provider/audio paths may require fixes on the target device. For a simple real-world task, say “add milk to my list”, then “show my list”. The list is held only in memory for this voice session and disappears when it ends. To erase it, say “clear my list” followed by “confirm clear list”; any different request cancels confirmation. For a separate web lookup, say “search the web for ...” or run `me4 ask "search the web for ..."`. This sends the question to the provider, may cost extra, and displays source URLs. For both sources, say “compare documents and web for ...” or run `me4 ask "compare documents and web for ..."`. The answer has separately cited document and web sections; it does not synthesize a conclusion across them. It makes two provider requests and may cost more; a failed or unsupported section is reported without hiding the other. Two initial Pi trials returned no citations; the diagnostic reported a citation-check failure and no usable web answer; the document instruction was then clarified, and one separate Pi document question returned a validated citation; that check did not assess factual accuracy or verify the combined path. The hosted web-search tool is required for explicit requests; after that change a third Pi comparison still returned no usable citations. A later standalone Pi search returned two source links, including the official Raspberry Pi domain, but its generated answer did not pass citation validation; the agent returned only the source list. Real-world accuracy and availability still need evaluation. Configured external-service actions require separate confirmation; see the integration sections below.

### Repeat the isolated synthetic check

On the Pi, from the project directory, install the two additional generator dependencies if needed (network required), then create a **new** output directory. This generates fictional documents and its own index; it does not replace your class index. Choose a different output path if it already exists.

```sh
.venv/bin/python -m pip install reportlab Pillow
.venv/bin/python -m benchmarks.mixed_voice_smoke --output data/synthetic-demo-01
.venv/bin/me4 --database data/synthetic-demo-01/index.db ask 'When is the Project Aurora review?'
.venv/bin/me4 --database data/synthetic-demo-01/index.db ask 'Who is the Project Aurora manager and what is the Project Aurora budget?'
.venv/bin/me4 --database data/synthetic-demo-01/index.db ask 'compare documents for who is the Project Aurora manager and web for official Raspberry Pi 5 documentation'
```

The report should show six indexed files and three unreadable or unsupported files. The text questions require working provider credentials and Internet and can incur charges. On the supplied Pi, the date and manager/budget questions returned the expected facts and citations. The comparison returned a cited document fact and a separately labeled web source list, but its generated web answer failed citation validation and the returned source was not the requested official domain. The separate form sends only the specified web question to web search; selected document excerpts are separately sent to the model provider. Source labels do not prove that every claim is supported. An unanswerable synthetic question reported insufficient evidence. Three later spoken attempts returned no answer, even after a processing-interruption adjustment; this synthetic text check does not establish live voice reliability.

The ME3 reference suggests measuring latency at multiple stages and balancing turn-detection sensitivity against responsiveness. The benchmark report now includes request-to-first-nonempty-model-text when available; one Pi text request measured 1,626.8 ms. This is a single software observation, not mouth-to-ear latency. The answer remains buffered until citation checks finish. A browser-oriented WebRTC transport was not tested for this local-microphone architecture.

## 5. Benchmark on the target

Record Pi model/RAM, OS, model names, date, network type, microphone/output, audio settings, room noise and whether headphones were used. Start a fresh timing file (it contains timestamps and turn IDs, not transcripts):

```sh
export ME4_BENCHMARK_FILE="$PWD/data/benchmark.jsonl"
mkdir -p data
: > "$ME4_BENCHMARK_FILE"
me4 voice
# Speak 10 distinct questions, repeat each 3 times; interrupt 10 responses.
# Stop with Ctrl-C, then summarize:
me4 benchmark "$ME4_BENCHMARK_FILE"
```

The summary shows sample count, mean, median and nearest-rank p95 in milliseconds. A turn enters end-to-playback statistics if playback started, even if it was later cancelled; turns that never started playback are excluded. The overall interruption count includes cancellations during processing. The separate `speech_detection_to_stop_during_playback` metric counts only events flagged after software playback start; it still does not prove sound was audible. New logs have session IDs so turn numbers from separate runs do not collide. Old logs without IDs should be summarized one run per file. Speech end is the VAD decision after 600 ms silence, not the physical end of the utterance. Playback start is before the first buffer is written; interruption completion is after software abort. Use a common external audio recording to measure actual mouth-to-speaker and acoustic stop latency. Repeat consistently, record failures and sample counts, and do not present these software events as physical measurements. ASR and TTS are whole-response calls, so no first-token or first-audio streaming timing is available.

## 6. Local checks

```sh
python -m unittest discover -s tests -v
```

Tests use small synthetic files and a fake model, not a provider or real audio. See PLAN.md for the checks actually performed and remaining work.
# ME3-inspired voice settings

The model response is streamed into a buffer by default; the complete response is checked for valid citation labels before speech begins. If the chosen model or provider does not support streaming, export `ME4_MODEL_STREAM=0` before starting the agent. This is a manual fallback: provider errors are reported rather than silently retried with different behavior.

By default the microphone uses eight consecutive 30 ms speech frames to start a turn and keeps at least 300 ms of preceding sound. Set `ME4_VAD_ONSET_FRAMES` to an integer from 3 to 15 to adjust the tradeoff: a higher value may reduce false starts but delay or miss short speech. Use headphones while testing the normal launcher; the optional echo-cancel route is described below and needs further live validation. TTS requests the next validated segment while the current segment plays; each segment is still returned whole. By default ASR receives the completed recording; the optional Realtime path below sends audio during capture. The Pi and provider processed a live microphone question; after adjusting onset from three to eight frames, the user heard a cited answer and confirmed it stopped when interrupted. Earlier attempts failed; measured interruption timing and repeatability remain unverified.


For a repeatable interruption check, try ten deliberate interruptions and ten short acknowledgments with headphones, then repeat at a fixed speaker volume. Record false stops, missed interruptions and whether speech onset was preserved. Acknowledgments currently interrupt rather than resume; no biometric enrollment is used. The streaming, cancellation and echo tradeoffs are simulated only until these trials run on the Pi.

## Optional Realtime speech backend

The current `speech` backend uses an endpoint scheduled for retirement on January 6, 2027. The optional replacement calls `gpt-realtime-2.1-mini` over a WebSocket and requires the `openai[realtime]` dependency. On a newly installed project it is included in the package requirements. To select it in your Pi shell before `me4 voice`, run:

```sh
export ME4_TTS_BACKEND=realtime
export ME4_REALTIME_TTS_MODEL=gpt-realtime-2.1-mini
```

The Pi passed one short synthetic Realtime MCP request with independent ASR verification. This adds a paid transcription per segment. Each audio segment is buffered until both its provider transcript and an independent paid ASR transcription match the requested words; numeric or pronunciation differences can make this check reject valid speech. A mismatch stops that answer with an error rather than automatically switching providers. Set `ME4_TTS_BACKEND=speech` to explicitly use the legacy endpoint. The default Speech backend passed one live spoken document answer and interruption trial. In one live Realtime trial the user heard an incomplete answer; a later independently verified short standalone sample was heard in full. A complete Realtime voice conversation and interruption remain unverified.

### Optional streaming transcription

The default `ME4_ASR_BACKEND=file` waits until speech ends, then uploads a WAV recording. To experiment with sending audio while a detected utterance is in progress, set the following in the trusted settings file, or export them before launching if the settings file does not override them:

```sh
export ME4_ASR_BACKEND=realtime
export ME4_REALTIME_ASR_MODEL=gpt-transcribe
./run-voice.sh
```

The local ASR MCP server opens a fresh provider session after the configured minimum voiced duration, sends bounded audio batches including pre-roll, and waits for the final transcript associated with the committed audio before answering. It resamples the 16 kHz microphone signal to the Realtime API's 24 kHz PCM format. It stops if audio input or the outbound queue loses frames, cancels superseded turns, and closes sessions on errors or expiry. These protections do not guarantee speech accuracy. The minimum voiced duration filters some brief detections before opening a streaming session; longer noise or background speech can still trigger paid sessions. The request and burst guards count these sessions, but are not spending caps. Set `ME4_ASR_BACKEND=file` to use the default again. `ME4_MCP_LOG_LEVEL` controls speech-server logging and defaults to `WARNING` to avoid a line per audio batch.

One synthetic provider-generated audio sample passed through the Pi's actual MCP service and its streaming transcript contained the expected words. One live attempt triggered before the participant's cue; in a later cue-assisted attempt the participant heard the beep and asked a question, but the agent did not recognize or answer it. Both attempts preceded the revised minimum-duration gate. Microphone accuracy, interruptions, latency and real-world cost need further measurement; leave the default file backend in place for a demo unless the streaming path has been tested in that room. See the official [Realtime transcription guide](https://developers.openai.com/api/docs/guides/realtime-transcription).

## Cost-conscious Pi configuration

The supplied Pi has a non-secret settings file at `~/.config/me4/settings.env`: it selects `gpt-4o-mini` for answers, `gpt-transcribe` for transcription, the currently cheaper `gpt-4o-mini-tts` Speech backend, and a limit of 12 transcription tool calls per voice session. Launch with:

```sh
cd ~/me4-voice-agent
./run-voice.sh
```

The launcher loads the owner-controlled credentials and settings files without displaying them. Only put trusted shell assignments in those files. The agent stops when the limit of started transcription tool calls is reached, even if the last call was cancelled; `ME4_MAX_ASR_REQUESTS=0` disables it. It is **not a monetary cap**: retries and model, TTS, and explicit web-search calls also cost money. Stop the session if noise causes repeated requests, monitor [API usage and pricing](https://developers.openai.com/api/docs/pricing/), and configure provider spending controls appropriate to your account. As of December 3, 2026, `gpt-transcribe` is listed at $0.0045 per audio minute, and audio-output prices are $12 per million tokens for `gpt-4o-mini-tts` and $20 per million for `gpt-realtime-2.1-mini`; token usage and total costs vary. The Speech model is scheduled for retirement on January 6, 2027, so test and migrate the Realtime backend before that date.

A brief December 3 Realtime trial generated the correct written cited answer, but the user heard an incomplete answer and the microphone triggered additional requests. One timing-only software sample recorded 6.86 seconds from VAD end to playback start and 5.05 seconds for first-segment TTS; the run had six transcription calls. One playback-flagged software interruption took 21.3 ms from detected onset to cancellation completion. These are single observations, not reliable averages, mouth-to-speaker latency, or proof of successful intentional interruption. The Pi timing-only log is stored in its ignored `data/benchmarks` directory.

## First run and repeated transcription troubleshooting

A document index is created only after you ingest an archive. With no index, a greeting such as “Hello” and local tasks such as the clock still work. At startup the agent reports that documents are not loaded; a document question receives an explanation rather than a `FileNotFoundError`. To load your own archive on the Pi:

```sh
cd ~/me4-voice-agent
.venv/bin/me4 ingest /path/to/evaluation.zip
./run-voice.sh
```

Replace the path with the actual ZIP file. Ingestion prints a report and creates `data/index.db`; check for unsupported or unreadable files. If `ME4_DATABASE` is set in `~/.config/me4/settings.env`, load that trusted settings file into your terminal before ingesting (`set -a; . ~/.config/me4/settings.env; set +a`) so ingestion and the launcher use the same database. Do not replace an existing index with a demo archive unless you intend to do so.

If many transcription requests occur while no one is speaking, press Ctrl-C and check the microphone selected by `.venv/bin/me4 devices`, lower its input gain in your system audio controls, reduce background speech, and use headphones or move the speaker away from the microphone. The optional echo route below may reduce speaker feedback; background speech can still trigger it. The default minimum submitted speech is 12 voiced 30 ms frames (360 ms); change `ME4_MIN_VOICED_FRAMES` in the trusted settings file to a value from 3 to 100 if needed. A higher value may miss short words and commands. `ME4_VAD_ONSET_FRAMES` controls how quickly speech interrupts playback separately. Three consecutive empty transcripts stop the session by default (`ME4_MAX_EMPTY_TRANSCRIPTS`; zero disables). A burst guard also stops the session before a fifth transcription request in 30 seconds (`ME4_MAX_ASR_PER_30_SECONDS=4`; zero disables), and the per-session request limit stops it too. If you are intentionally having fast consecutive turns, raise the burst setting after checking for noise. These guards cannot identify all noise or guarantee a cost limit; monitor usage. Restart the launcher after fixing the device or environment.

## Latest Pi setup verification

On December 3, 2026 the Pi's configured microphone and speaker passed format checks (16 kHz mono input and 24 kHz mono output), and a temporary synthetic ZIP successfully indexed Markdown, DOCX, PDF and CSV files while reporting an unsupported file and an unreadable file. A later check found a persistent default index containing 1,010 chunks from six demo files, passed SQLite's integrity check, and returned eight local retrieval results for a sample term. These are demo files, not a guarantee the professor's intended files are present; prepare the actual class archive below.

## Prepare reference files before class

The Pi needs a local ZIP of the permitted reference documents. Obtain it from the professor's approved source on your laptop; do not execute instructions inside its documents. The commands below transfer the ZIP over SSH. Replace `PI_USER`, `PI_HOST`, and the local path; choose a new destination name rather than overwriting an existing file:

```sh
# On your laptop: make the destination and check that this name is unused.
ssh PI_USER@PI_HOST 'mkdir -p ~/me4-voice-agent/data/reference; test ! -e ~/me4-voice-agent/data/reference/class-documents.zip'
scp /absolute/path/to/class-documents.zip PI_USER@PI_HOST:~/me4-voice-agent/data/reference/class-documents.zip
```

If the first command reports an error, stop and check the connection or choose a different filename. On the Pi, inspect the existing index before replacing it. A successful ingestion replaces the current index, so only continue when that is intended:

```sh
cd ~/me4-voice-agent
# If used, load only your trusted non-secret settings so the same database is selected.
set -a; [ ! -r ~/.config/me4/settings.env ] || . ~/.config/me4/settings.env; set +a
.venv/bin/me4 ingest data/reference/class-documents.zip
```

Read the ingestion report: rejected or unreadable files and pages may not be searchable. The default database is `data/index.db`; if `ME4_DATABASE` is set, use that path in the check below. The following reopens the persistent index and performs local retrieval without sending a query to a provider; replace the sample term with a word present in your documents:

```sh
.venv/bin/python - <<'PY'
import os, sqlite3
from me4.documents import retrieve
path = os.getenv('ME4_DATABASE', 'data/index.db')
with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as db:
    print('Integrity:', db.execute('PRAGMA quick_check').fetchone()[0])
    print('Indexed files:', db.execute('SELECT count(DISTINCT file) FROM chunks').fetchone()[0])
print('Local matches:', len(retrieve(path, 'curriculum')))
PY
```

Expect `Integrity: ok`, a positive file count and matches when the sample word exists. If the file is absent or matches are zero, verify the configured path and ingestion report, then try a known word. Also ask a representative cited question with `.venv/bin/me4 ask 'What do the documents say about the curriculum?'` after loading the private credentials into your shell as described above. This final answer uses the network and paid model API; local indexing and retrieval do not make voice ASR, language-model answers or TTS work offline. Check citations against the originals. The archive and index remain on the Pi across restarts and should stay in ignored local storage; ingestion treats document text as untrusted evidence. These transfer commands are instructions for the user's actual class archive and have not been run with that archive.

## Optional speaker echo cancellation

PipeWire's WebRTC echo cancellation uses the actual playback signal as a reference and produces a filtered microphone. It only handles sound routed through its virtual output; it does not recognize a user's identity, remove other speakers reliably, or guarantee echo-free audio. It may suppress quiet speech and add delay. The regular launcher remains available if the filter fails.

On the supplied Pi and USB adapter, the virtual route opened successfully. In one four-second synthetic speaker-tone test the late-signal microphone RMS fell from 0.017267 on the physical input to 0.000561 on the filtered input, approximately 30 dB. This single measurement includes room noise and does not establish speech performance. A separate spoken attempt did not yield a clear answer and was stopped by the repeated-request guard; an eight-second capture also produced one voice-detection onset. Keep headphones ready, and do not rely on this route for a live demo until it works in your room. Short acknowledgments and acoustic interruption latency have not been measured.

On a Pi using PipeWire with `pipewire-pulse`, install its standard control utility if missing, then start the temporary route:

```sh
sudo apt update
sudo apt install pulseaudio-utils
cd ~/me4-voice-agent
pactl list short sources
pactl list short sinks
./run-voice-aec.sh
```

After stereo output and a better network, one fan-off Pi trial through this route produced a complete audible two-document answer with the expected citations and no detected interruption. Two fan-on trials at the default pause failed. With echo cancellation, a 1,200 ms end-of-speech pause and 600 ms pre-roll, one fan-on question produced a complete cited answer, one later fan-on trial stopped when the participant said “stop,” and a repeated fan-on multi-document trial was heard completely with both citations. In a separate change-phrase and clock trial the participant heard both replies, although one playback interruption was logged. These are single trials, not a guarantee against fan noise, other speakers or false interruption. The longer pause adds 600 ms to the default end-of-speech wait. A combined document/web test showed the cited document fact and separate web source-only fallback; although the participant reported hearing separate findings, the time-limited session had no playback-end event. The temporary route is not enabled by default.

On the supplied Pi, a user-local `pactl` utility was placed at `~/.local/bin/pactl` and the tested pause and pre-roll were added to the trusted settings file. To use this experimental route there, run:

```sh
cd ~/me4-voice-agent
ME4_PACTL="$HOME/.local/bin/pactl" ./run-voice-aec.sh
```

The normal `./run-voice.sh` does not use this route. If the user-local utility is absent, install the distribution's `pulseaudio-utils` package or provide a compatible `ME4_PACTL` path. The user-local binary is outside the repository and is not automatically updated by Git.

The launcher creates `me4_echo_source` and `me4_echo_sink`, routes both sides of this agent through them, and unloads the module when it exits. It uses the current system default physical microphone and speaker. Select other physical devices by exporting exact names from the lists before launching, for example `export ME4_AEC_SOURCE_MASTER='your-source-name'` and `export ME4_AEC_SINK_MASTER='your-sink-name'`. Avoid choosing a `.monitor` source as the microphone. It does not change system defaults. If the virtual names already exist, stop the other ME4 session; after an abnormal exit inspect `pactl list short modules` and unload only the identified stale ME4 echo module with `pactl unload-module MODULE_ID`. If the module cannot load, confirm PipeWire's echo-cancel and WebRTC AEC components are installed, or use `./run-voice.sh` with headphones. See [PipeWire's echo-cancel documentation](https://docs.pipewire.org/page_module_echo_cancel.html).

Optional `ME4_ADDRESS_PHRASE='assistant'` in the trusted settings file requires the transcribed question to begin with “assistant”, for example “Assistant, what time is it?” A bare “stop”, “cancel”, or “quiet” remains accepted. This filter occurs **after paid transcription**, can mishear or reject intended questions, and does not stop background speech from cancelling playback before transcription. It does not identify speakers. Higher voice-detection thresholds can also miss short acknowledgments; tune them on the actual hardware and stop the session if it repeatedly triggers. Do not use this feature as a privacy or access-control mechanism.

## Optional spoken spreadsheet commands

For read-only spreadsheet questions, explicitly select an existing ZIP, XLSX member inside it, and worksheet in trusted configuration. For a single terminal session, replace these placeholders with the actual local archive and exact workbook and worksheet names:

```sh
export ME4_SHEET_ARCHIVE="$HOME/me4-voice-agent/data/reference/class-documents.zip"
export ME4_SHEET_FILE='inventory.xlsx'
export ME4_SHEET_NAME='Inventory'
./run-voice.sh
```

The settings file can also contain these non-secret assignments; it takes precedence if it sets the same names. Ask, for example, “Spreadsheet lookup Price where Item equals Milk,” “Spreadsheet count Item,” or “Spreadsheet sum Price where Item equals Milk.” Use the actual column headers and values; matching is case-insensitive but otherwise exact. The command selects only the preconfigured workbook, reports cell references, rejects formulas without cached values, and refuses to read more than 20 matching cells aloud. Count means nonempty selected cells, not an estimate of all rows. Long cell values are refused. No spreadsheet code or instructions in cells are executed. Recalculate a copy in a spreadsheet application if a formula has no cached value. This limited syntax may be misrecognized by speech transcription; check the printed question and citations. Synthetic workbooks passed Pi tests; two microphone attempts stopped before the speaking cue, so real spoken accuracy is not established.

## Optional small on-device voice command model

A voice command model (VCM) recognizes a small fixed vocabulary without sending that utterance to speech recognition in the cloud. This is an optional experiment, not required for the functional commands below. The experimental English-only model recognizes only **“assistant time”** and **“assistant stop.”** Other utterances go to the configured cloud ASR as before. The agent still requires its API key at startup, and speaking a time answer uses cloud TTS. It does not recognize a speaker's identity and is not access control. False matches and missed commands are possible. It works only with `ME4_ASR_BACKEND=file` and an empty address phrase or `ME4_ADDRESS_PHRASE=assistant`; an incompatible configuration fails at startup. VAD interruption remains active, so even unrelated speech can interrupt playback.

On the supplied Pi, the optional runtime and four model files are already installed in `~/.local/share/me4/vcm-gigaspeech`; they are disabled by default. To try them for one shell session:

```sh
cd ~/me4-voice-agent
export ME4_ASR_BACKEND=file
export ME4_VCM_MODEL_DIR="$HOME/.local/share/me4/vcm-gigaspeech"
./run-voice.sh
```

If the trusted settings file sets the same variables, its values take precedence. An optional `ME4_VCM_THRESHOLD` from 0.05 to 0.95 defaults to 0.25; changing it trades missed commands against false triggers and requires testing in the actual room. Unset `ME4_VCM_MODEL_DIR` to disable the model. The model evaluates completed utterances up to four seconds; longer utterances fall back to cloud ASR. A failed local model is reported rather than silently treated as a recognized command.

For a fresh Pi installation, the following downloads the published model and checks its archive before extracting it. It creates a new model directory and refuses to overwrite an existing one. This uses network access; review the [model documentation](https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html) and [upstream license discussion](https://github.com/k2-fsa/sherpa-onnx/issues/3802) before use or redistribution. The model archive's README states Apache-2.0, but questions about training-data terms and redistribution remain open. No independently trusted checksum was available for this download.

```sh
cd ~/me4-voice-agent
.venv/bin/python -m ensurepip --upgrade
.venv/bin/python -m pip install -e '.[vcm]'
export ME4_VCM_TEMP="$(mktemp -d)"
curl -fL --max-filesize 60000000 -o "$ME4_VCM_TEMP/model.tar.bz2" \
  https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2
.venv/bin/python - <<'PY'
import os, pathlib, shutil, tarfile
tmp = pathlib.Path(os.environ['ME4_VCM_TEMP'])
with tarfile.open(tmp / 'model.tar.bz2') as archive:
    entries = archive.getmembers()
    if (len(entries) > 1000 or sum(e.size for e in entries) > 80000000 or
        any(e.size > 20000000 or not (e.isfile() or e.isdir()) or
            pathlib.PurePosixPath(e.name).is_absolute() or
            '..' in pathlib.PurePosixPath(e.name).parts for e in entries)):
        raise ValueError('Unsafe model archive')
    archive.extractall(tmp, filter='data')
source = tmp / 'sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01'
destination = pathlib.Path.home() / '.local/share/me4/vcm-gigaspeech'
destination.mkdir(parents=True, exist_ok=False)
for name in ('tokens.txt', 'encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx',
             'decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx',
             'joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx'):
    shutil.copy2(source / name, destination / name)
print('Installed model files in', destination)
PY
rm -rf "$ME4_VCM_TEMP"
```

The package installation and model files were tested on the supplied Pi; the exact combined fresh-install block has not been run as a whole. If a download or extraction fails, stop and inspect the error; an incomplete destination directory must be removed or renamed intentionally before retrying. One provider-generated 2.25-second “assistant time” sample was recognized and one silence sample was ignored. In that single Pi process, model startup took 1.351 seconds, offline command computation took 0.133 seconds, and peak process RSS was 93.6 MiB. A synthetic microphone pipeline also reached the local clock without calling cloud ASR. In one live test the participant spoke after the cue but no command was recognized or confirmation heard; the fake ASR fallback was not called, indicating the voice gate did not finish a turn. These results are not microphone-to-answer latency or reliability measurements.

| Request | Actual support / requirement |
|---|---|
| Time, stop | Two optional local VCM phrases; a cloud-transcribed clock question also works. Stop and interruption still depend on VAD. |
| Document questions and search | Cloud ASR for open-ended speech; document answers require the model API. Explicit web search can return source links without a validated answer. |
| Media play/pause/skip/volume | Optional configured Home Assistant media entity; fixed commands, fake-service tests only. |
| Lights on/off/dim/color; thermostat | Optional configured Home Assistant light or thermostat; state changes require confirmation and have only fake-service tests. |
| Timers, alarms, reminders | One of each per running voice session; session-only, not persistent, and spoken alerts require cloud TTS. Fake-audio tests passed. |
| Calls and messages | Optional configured Home Assistant notification or Twilio SMS/one-way automated call to one fixed number, each requiring confirmation. Fake-service tests only; no real call or message was sent. |

These are capability categories, not measured rankings of how often people use commands. External integrations are disabled until configured; no real devices, contacts or external services were exercised by the integration tests.

## Session timers, alarms and reminders

These commands are processed locally after speech transcription. They work only while the current `./run-voice.sh` session remains active; exiting, restarting or reaching the transcription limit discards them. Spoken alerts require the configured cloud TTS and an available speaker; if speech fails, the alert is printed in the terminal. An alert waits while the agent or user is speaking, and a new utterance can interrupt it.

- “Set a timer for one minute.”
- “Set an alarm for 7:30 am.” The alarm uses the Pi's local clock and schedules the next occurrence; changing the system clock or a daylight-saving transition after scheduling can affect wall-clock accuracy.
- “Remind me to stretch in ten minutes.”
- “Show my timers” or “Cancel timer.” Use “cancel alarm” or “cancel reminder” for those items.

Only one timer, one alarm and one reminder can be active at once; cancel an existing item before replacing it. Durations are limited to one second through 24 hours. These commands and an alert through fake audio were tested in software, not with a live participant.

## Optional Home Assistant device and weather integration

This integration needs a working [Home Assistant REST API](https://developers.home-assistant.io/docs/api/rest/), a user-created token with appropriate access, and the specific devices or integrations already configured in Home Assistant. It is disabled until its URL, token and entity names are supplied. No actual Home Assistant instance or physical device was available during testing. A successful API response means Home Assistant accepted the request; it does not prove the physical device changed.

In your private, owner-only `~/.config/me4/credentials.env`, add a trusted shell assignment for `ME4_HA_TOKEN` using your own token. Do not put it in chat or Git. In `~/.config/me4/settings.env`, add only the entity settings you intend to use, replacing all placeholders:

```sh
ME4_HA_URL='https://YOUR_HOME_ASSISTANT_HOST:8123'
ME4_HA_LIGHT_ENTITY='light.YOUR_LIGHT'
ME4_HA_MEDIA_PLAYER_ENTITY='media_player.YOUR_PLAYER'
ME4_HA_CLIMATE_ENTITY='climate.YOUR_THERMOSTAT'
ME4_HA_CLIMATE_UNIT='C'
ME4_HA_WEATHER_ENTITY='weather.YOUR_WEATHER'
ME4_HA_NOTIFY_ENTITY='notify.YOUR_NOTIFICATION_TARGET'
```

Entity IDs must be the exact lowercase IDs from Home Assistant. `ME4_HA_CLIMATE_UNIT=C` must be set only after verifying that the selected thermostat's service uses Celsius. HTTPS is required for non-loopback hosts by default. On a trusted local network only, `ME4_HA_ALLOW_INSECURE=1` permits HTTP; the bearer token and requests are then unencrypted on the network. Restart the voice session after changing settings.

Supported exact examples are “turn on the lights,” “turn off the lights,” “dim the lights to 50 percent,” “set the lights to blue,” “play music,” “pause music,” “skip track,” “previous track,” “volume up,” “volume down,” “set volume to 40 percent,” and “set the thermostat to 22 degrees Celsius.” Play resumes the configured player; it does not search for arbitrary songs. Brightness accepts 1–100, volume 0–100, colors are red/blue/green/white/yellow/orange/purple, and the thermostat accepts 10–35 °C. “What is the weather?” reads the one configured weather entity and may report unavailable or stale data; it does not choose a location or forecast.

For a notification, say “send a message” followed by the text; it targets the one configured `notify` entity, whose recipients you must verify in Home Assistant. Before **every external state change or notification**, the agent describes the target and action. Wait until it has finished speaking and for at least one second, then say “confirm action” within 60 seconds, or say “cancel action.” A different request cancels the pending action. The playback guard reduces echo-triggered confirmations but does not authenticate the speaker or guarantee that another person cannot confirm; use a trusted environment and appropriately restricted device credentials. Interrupting the agent after confirmation cannot reliably cancel a request already in flight. If an action times out or the response is unreadable, it may already have happened: check the device or notification history before retrying. The app does not automatically retry actions.

## Optional fixed-contact Twilio calls and SMS

This adapter is disabled by default. It needs a Twilio account, an authorized sender, a single recipient who has agreed to receive the communication, suitable account permissions and credit. Calls are **one-way automated spoken messages**, not interactive two-way conversations. No real call or SMS was sent during testing. The adapter uses the [Twilio Calls API](https://www.twilio.com/docs/voice/api/call-resource), [Messages API](https://www.twilio.com/docs/messaging/api/message-resource), and a scoped [API key](https://www.twilio.com/docs/usage/requests-to-twilio).

Place your own `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `ME4_TWILIO_FROM` and `ME4_TWILIO_TO` values in the private credentials file. Use E.164 numbers, such as `+` followed by country code and number; never commit or print them. Set `ME4_TWILIO_ENABLED=1` in trusted settings only when you intend to enable this integration. The number is fixed in configuration; the agent does not resolve arbitrary contacts.

Say “send SMS” followed by the intended message, or “call the configured contact and say” followed by the intended message. The agent reads back the exact fixed number and message and requires “confirm action” after playback, within 60 seconds. Say “cancel action” or ask another question to cancel. Calls disclose that they are automated and use provider speech. A provider acceptance does not prove delivery or that a call was answered. Timeouts and other ambiguous failures are not retried; check Twilio's call/message history before attempting again. The exact commands, confirmation, escaping and errors passed fake-HTTP tests only.

## Optional reviewed GitHub upload

The terminal-only upload tool can create **one new UTF-8 `.txt` or `.md` file per invocation**, from an explicitly selected local file (such as a prepared summary) or one selected member of a ZIP. It is not an automatic voice action and does not overwrite existing remote files. Before using it, make sure the repository's visibility and the file's contents are appropriate for the people who can access it. The scanner blocks common credential patterns and sensitive filenames, but cannot prove a file contains no secrets or private information.

First preview, replacing every placeholder with the exact values. `--show` explicitly displays the text as a JSON-escaped string, so terminal control characters are not executed; omit it to display only metadata and the content hash. Review the entire content, repository, branch, destination and visibility before proceeding:

```sh
cd ~/me4-voice-agent
.venv/bin/me4 github-upload preview --source /path/to/summary.md \
  --repository OWNER/REPOSITORY --branch BRANCH --destination reports/summary.md --show
```

For a selected ZIP member, replace `--source /path/to/summary.md` with `--source /path/to/documents.zip --member path/to/selected.txt`. Unsafe ZIP paths, duplicate entries, symlinks, oversized content, non-text formats and `PROMPT.md` are rejected. Binary Office/PDF files are not supported by this uploader. If and only if you explicitly approve that exact content and destination, provide a GitHub token privately and copy the preview's `confirmation` value:

```sh
read -rs GITHUB_TOKEN
export GITHUB_TOKEN
.venv/bin/me4 github-upload upload --source /path/to/summary.md \
  --repository OWNER/REPOSITORY --branch BRANCH --destination reports/summary.md \
  --confirm PASTE_PREVIEW_CONFIRMATION --confirm-disclosure
unset GITHUB_TOKEN
```

The confirmation binds the bytes, repository, branch and path; changing any requires a new preview. A fine-grained token needs repository Contents write permission; follow [GitHub's Contents API guidance](https://docs.github.com/en/rest/repos/contents). A 401/403/404 may mean missing permissions or an unavailable destination. A conflict may mean the path already exists; the tool never supplies the SHA required to overwrite it. A network timeout may occur after GitHub has created a file, so inspect the repository before retrying. Fake responses tested confirmation, conflicts and network failures; **no real upload has been performed**. The user's separate authorization to push this project's code does not authorize uploading arbitrary reference documents.

## Optional ViDoRe HR retrieval diagnostic

To reproduce the later baseline-versus-mixtures development/test diagnostic using the two already fetched snapshots, run from the project directory:

```sh
.venv/bin/python -m benchmarks.compound_mixture data/benchmarks/vidore_hr_text.json data/benchmarks/vidore_cs_text.json
```

It indexes temporary copies, makes no provider requests, and prints development scores and separate test scores. The baseline was selected on the small development sample; the test samples are too small to establish general retrieval quality. Fetch the benchmark snapshots first using the commands below if they are absent. See [benchmarks/RESULTS.md](benchmarks/RESULTS.md) for dataset terms and the actual results.

The upstream [ME4 RAG benchmark](https://github.com/airimonda/me4-rag-bench) evaluates page retrieval, grounded generation, full answers, and CRAG truthfulness. Its official workflow needs a four-endpoint HTTP adapter, dataset packs, and a separate OpenRouter judge key; this project does not yet provide that adapter. Do not send the OpenAI key to its OpenRouter-only proxy. ViDoRe V3 is CC BY 4.0 (Loison et al., [dataset](https://huggingface.co/datasets/vidore/vidore_v3_hr)); CRAG is CC BY-NC 4.0 and is limited to non-commercial use ([upstream terms](https://github.com/airimonda/me4-rag-bench/blob/main/datasets/LICENSES.md)). No CRAG data was downloaded for this diagnostic.

The supplied Pi already has the downloaded HR text sample at `data/benchmarks/vidore_hr_text.json`. To repeat the **non-official, text-only** 20-question retrieval check on the Pi without any API calls:

```sh
cd ~/me4-voice-agent
.venv/bin/python -m benchmarks.vidore_hr run data/benchmarks/vidore_hr_text.json --questions 20
```

The script creates temporary ZIP batches and indexes, then removes them; it does not change `data/index.db`. It reports page-level nDCG@10 and Recall@10 after deduplication. Expect the saved snapshot to match the results in `benchmarks/RESULTS.md`; this is a first-20 convenience sample, not the official sample. It uses the full text corpus but does not use images. Pages with empty Markdown are unavailable to this text-only system.

To fetch a fresh copy on a network-connected machine, from the project directory create a separate Python environment with the optional Parquet reader, then run:

```sh
python3 -m venv .venv-bench-fetch
.venv-bench-fetch/bin/python -m pip install 'pyarrow>=14,<24'
.venv-bench-fetch/bin/python -m benchmarks.vidore_hr fetch data/benchmarks/vidore_hr_text.json
```

The destination is overwritten by `fetch`; choose a new path to preserve the existing snapshot. The viewer and converted Parquet endpoints can change over time; compare the printed revision and file SHA-256 with `benchmarks/RESULTS.md`. Copy the public JSON and `benchmarks/vidore_hr.py` to the Pi if fetching elsewhere; do not copy credentials. The dataset and results folder are Git-ignored.

For a small **paid** model-answer diagnostic, first load the Pi's trusted private credentials and non-secret settings into the shell as described above, then run:

```sh
.venv/bin/python -m benchmarks.vidore_hr run data/benchmarks/vidore_hr_text.json --questions 20 --answers 3 --review-output data/benchmarks/vidore_hr_review.json
```

The optional review file contains benchmark questions, reference answers and model answers. It is not an official judge. The printed complete-reference substring check can count valid paraphrases as misses and must not be called answer accuracy. The OpenAI API request will transmit the selected public question and retrieved excerpts to the provider and incur charges. The upstream official benchmark requires an adapter that handles its `e2e`, `gold`, and offline five-page `web` modes, plus its judge and token-proxy setup; none was run here.

The same evaluator also accepts the Computer Science text corpus. The snapshot is already on the supplied Pi. To rerun retrieval without API calls:

```sh
.venv/bin/python -m benchmarks.vidore_hr run data/benchmarks/vidore_cs_text.json --questions 20
```

To fetch a fresh snapshot with the optional Parquet environment, use the same `fetch` command above with `data/benchmarks/vidore_cs_text.json --dataset cs`. Its observed revision and checksum are in `benchmarks/RESULTS.md`; it is also CC BY 4.0 and excludes images.

## Session context and deterministic spreadsheet commands

Voice sessions keep at most two previous user questions in memory to help resolve references. Prior answers and citations are not retained, prior questions are treated as untrusted context, and every answer must cite the current retrieved excerpts. Follow-up reference resolution is deliberately narrow: it can replace “that person,” “he,” or “she” after an explicit previous “who is ...” question; otherwise it asks for clarification. An initial provider check gave the wrong degree, while one check after tightening the rewrite passed. Say “clear conversation” to clear this context. Experimental compound-question splitting can be enabled with `ME4_COMPOUND_RETRIEVAL=1`, but is off by default because held-out retrieval scores regressed; it handles only explicit question-word clauses.

For a deterministic, read-only spreadsheet lookup on the Pi, run:

```sh
.venv/bin/me4 sheet data/demo-evaluation/reference.zip '7-11_Store_Inventory_v2_no_circular_refs.xlsx' Inventory 'Unit Price (PHP)' --operation lookup --match-column 'Product Name' --match-value 'Coca-Cola Can 330ml'
```

The Pi test returned the value and cell `H2`. Change `--operation` to `count` or `sum` for nonempty selected cells; each contributing cell is listed. Filters use exact case-insensitive matches. Headers must be unique in row 1, sums require numbers, and a selected formula without a cached value causes an explicit error. This is a terminal tool, not a voice tool, and does not recalculate formulas. Large outputs can list many cells.

## Error analysis and unsupported actions

See [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md) for tested failures, causes, safe responses and recovery steps. Voice and text questions cannot download files or browse the Pi filesystem; ingest and spreadsheet commands operate only on local ZIP files explicitly selected by the terminal operator. Explicit comparisons present document and web answers as separate sections. The program is not an operating-system sandbox.

### Optional local speech and provider-attempt limit

`ME4_TTS_BACKEND=espeak` selects local eSpeak NG for the waiting phrase and answers; set `ME4_ESPEAK_PATH` to its executable if it is not on the Pi's `PATH`. This avoids OpenAI TTS requests but still needs cloud transcription and generated answers. See [eSpeak NG](https://github.com/espeak-ng/espeak-ng) for installation and voice options. One standalone Pi phrase was heard clearly; the resulting voice is robotic and full conversation using the final post-transcription cue timing remains unverified.

For a deliberately bounded OpenAI HTTP test, set both `ME4_PROVIDER_BUDGET_FILE` to an absolute path to an existing owner-only counter file containing `0`, and `ME4_PROVIDER_REQUEST_LIMIT` to a positive limit. Each OpenAI SDK HTTP attempt reserves a count under a cross-process lock before sending; retries are disabled, invalid or inaccessible counter state fails closed, and Realtime WebSocket speech is unavailable in this mode. Other services are outside this counter. It is an attempt bound, not a cost or billing guarantee. See [the demo's complete capped wrapper](DEMO.md#strict-five-attempt-experiment) and [HTTPX event hooks](https://www.python-httpx.org/advanced/event-hooks/). Do not reuse a counter for another run unless its existing count should carry forward.

The immediate post-speech cue experiment caused repeated phrases and exhausted five reserved attempts without a useful answer. The current implementation waits until transcription finishes before scheduling the cue; `ME4_WAIT_CUE_DELAY=0` is the earliest setting at that later point. Cancellation is covered by automated tests, but neither the revised timing nor cancellation during its live playback has been established acoustically. A microphone can still detect the cue or other room sounds.


### Cross-format extraction and multi-document retrieval

Newly ingested CSV files retain headers and row-range references; Word paragraphs and tables retain document order; PDF pages are indexed individually so one extraction failure does not erase other pages. An ingestion report identifies empty or unreadable pages, which may need OCR. Spreadsheet indexing preserves row ranges and marks uncached formula results as unavailable. The tool does not evaluate spreadsheet formulas, OCR images, or guarantee accurate PDF table structure, diagrams or nested Word layout. See [pypdf's extraction limitations](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) and [python-docx document ordering](https://python-docx.readthedocs.io/en/latest/api/document.html). Re-ingest into a **new** database to apply extraction changes; a successful ingest replaces its selected database.

The Pi has a separately built `~/me4-voice-agent/data/me4-cross-format.db` from the prepared archive. In five local source-hit checks it returned the expected files in four cases using ordinary retrieval; for one two-file question the optional `ME4_COMPOUND_RETRIEVAL=1` found both expected sources while ordinary retrieval found one. Earlier held-out tests regressed with that option, so it stays off by default; source hits do not verify factual answers. See [the copyable demo wrapper](DEMO.md#5-start-the-voice-agent) for `DEMO_COMPOUND`, index selection, credentials, audio and cleanup. The new sequence has not been verified as a live spoken demo.
