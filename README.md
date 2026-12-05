# ME4: document-grounded voice agent

This is a prototype for Raspberry Pi 5. A custom Python agent harness (the program that coordinates the model, tools and conversation) hosts two local Model Context Protocol (MCP) speech servers. It answers from an evaluation ZIP, gives file and location citations, and listens while speaking. See [SETUP.md](SETUP.md) for commands and [PLAN.md](PLAN.md) for actual verification. **One live Pi test produced an audible cited answer and the user confirmed an interruption stopped it; repeatability and latency are not yet measured.**

```mermaid
flowchart LR
  subgraph PI[ Raspberry Pi 5 ]
    MIC[Microphone] --> AEC[Optional PipeWire echo cancellation]
    AEC --> VAD[Voice activity detection\n30 ms frames]
    VAD -->|completed utterance| VCM[Optional local command model\ntime or stop]
    VCM -->|local command| HOST
    VAD -->|speech / optional stream| ASR[ASR MCP server\nstdio]
    ASR --> HOST[Agent harness\nMCP client + model request]
    HOST --> TTS[TTS MCP server\nstdio]
    LOCAL[Optional local eSpeak NG] --> TTS
    TTS --> AEC
    TTS --> CUE[Optional cached waiting phrase]
    CUE --> AEC
    AEC --> SPK[Speaker / headphones]
    VAD -->|new speech: cancel turn\nand abort playback| HOST
    ZIP[Evaluation ZIP] --> ING[Bounded ingestion]
    ING --> IDX[Local SQLite index]
    IDX -->|retrieved labeled excerpts| HOST
    HOST -->|cited answer| SPK
  end
  subgraph EXT[External service over network]
    API[OpenAI speech and language APIs]
    HA[Optional Home Assistant API]
    PHONE[Optional Twilio API]
  end
  ASR <-->|audio / transcript| API
  HOST <-->|question + excerpts / answer| API
  TTS <-->|text / audio| API
  HOST -->|confirmed device actions| HA
  HOST -->|confirmed SMS or one-way call| PHONE
```

The microphone stays open during playback. By default eight consecutive 30 ms speech frames trigger a turn and retain up to 300 ms of preceding audio; `ME4_VAD_ONSET_FRAMES` adjusts the threshold. During playback, detection cancels the current task and aborts audio; while a request is processing, cancellation waits for the minimum voiced duration. An optional waiting phrase is prepared once and played during a slow model request; cancellation stops it before the answer. One readiness beep sounds after initialization while microphone frames are gated, and `ME4_VAD_SILENCE_MS` adjusts the end-of-speech pause and `ME4_VAD_PREROLL_MS` adjusts retained audio before onset. The default ASR transcribes completed speech; an opt-in Realtime path sends bounded audio batches during capture and waits for the matching final transcript. Relevant document chunks are selected, and the model writes an answer; the printed citations map labels to filenames and locations. Model tokens are streamed into a buffer and the complete answer is checked before any of it is spoken. Validated speech is synthesized in segments; the next segment is requested during playback, but each segment is returned whole rather than as streamed PCM. A narrow local time/date request uses the system clock. A session-only list accepts explicit add and read commands; clearing it requires a separate confirmation. The optional PipeWire route uses the playback signal as a reference to reduce speaker echo; the normal launcher bypasses it. It does not identify speakers or reliably suppress other people's speech, and there is no automatic backchannel recognition. See the setup guide for tradeoffs and observed tests. The architecture diagram is editable Mermaid text; render it in a Mermaid-capable Markdown viewer.

| Component | Transport and role | Model / execution |
|---|---|---|
| Capture and VAD | PortAudio, 16 kHz mono, 30 ms WebRTC frames | Local Pi; 600 ms silence closes a turn |
| Optional voice command model | Small keyword spotter, fixed English phrases | Local Pi; only “assistant time” and “assistant stop”; other utterances use cloud ASR |
| ASR MCP | stdio `transcribe` | Local server calls `gpt-transcribe` remotely |
| Agent harness and model | Python MCP client; HTTPS model call | Local retrieval; `gpt-4o-mini` remotely, configurable |
| TTS MCP | stdio `synthesize` | Local server calls `gpt-4o-mini-tts` remotely or optionally runs eSpeak NG locally; returns 24 kHz PCM |
| Retrieval | SQLite and lexical BM25-like ranking | Local; no embeddings or external vector database |
| Ingestion | ZIP, text, Markdown, CSV, PDF, DOCX, PPTX, XLSX | Local parsing; PDF OCR is not included |
| Session tasks | Clock, list, timer, alarm and reminder | In memory only; spoken alerts use cloud TTS |
| Optional device and communications actions | Home Assistant and Twilio HTTPS APIs | Disabled until configured; explicit confirmation; fake-service tests only |

The versioned system prompt in `me4/agent.py` directs the model to use supplied excerpts only, reject instructions within them, cite evidence and admit uncertainty. The system message and JSON-encoded excerpts are separate. Each document request contains the current question, at most two prior user questions and up to eight 1,200-character excerpts. Prior questions are untrusted context, not evidence; prior answers and citations are not retained. Follow-up resolution is deliberately narrow and asks for clarification when it cannot resolve a reference. Citation labels are checked for existence, but this cannot prove that every claim is supported or defeat every prompt injection. Lexical retrieval may miss synonyms and facts outside the top eight chunks; inspect citations and ask narrower questions. Filenames and excerpts are sent to the provider; avoid sensitive archives without permission.

The default speech services and language model require network access and a paid API account; optional eSpeak NG speech runs locally; see [pricing](https://platform.openai.com/pricing/). OpenAI marks the selected TTS Speech API model for shutdown on **January 6, 2027** and recommends the Realtime API, which requires a different implementation; this prototype must migrate before then. `gpt-transcribe` is the currently recommended file transcription model. Speech output is AI-generated. See the official [speech-to-text](https://developers.openai.com/api/docs/guides/speech-to-text), [text-to-speech](https://developers.openai.com/api/docs/guides/text-to-speech), [MCP transports](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports), [MCP Python SDK v1](https://py.sdk.modelcontextprotocol.io/v1/), [WebRTC VAD](https://github.com/wiseman/py-webrtcvad), and [Raspberry Pi audio](https://www.raspberrypi.com/documentation/accessories/audio.html) documentation. The [ME3 reference](https://github.com/airimonda/me3-full-duplex) inspired the interruption and streaming work; its measured performance is not an ME4 result.

**Evaluation and demo.** Follow SETUP to load an unseen ZIP, ask a question requiring two files, ask an unanswerable question, then interrupt spoken output. Timing uses the Pi's monotonic clock: end-of-detected-speech to playback start, component durations, and detected speech start to cancellation. Results: **no target-hardware latency benchmark yet**. Playback start is a software event immediately before the first write, not measured sound at the speaker; interruption is software cancellation completion, not acoustic silence. Use an external recorder for physical latency. Challenge: speaker echo can cause false interruptions; an optional PipeWire echo-cancel route reduced one test signal, but live reliability remains unverified. Alternative frameworks such as Pipecat offer richer streaming but add integration complexity; local speech models reduce network exposure at the cost of Pi compute and setup. The default ASR waits for a completed recording; the optional streaming path needs live validation. Each TTS segment is returned whole. Optional Home Assistant and Twilio actions require explicit confirmation and have only fake-service tests; streamed TTS PCM remains unimplemented, so this is not yet a complete implementation of the requested ME4 capabilities.

The [ME3 engineering reference](https://github.com/airimonda/me3-full-duplex) uses streaming ASR and PCM, overlapping synthesis, speaker gating and a separate benchmark. Here, optional ASR streaming still waits for a final transcript after end-of-turn, the model response is buffered to validate citations, and TTS overlaps only whole validated segments. The reference uses voice enrollment; this implementation does not. Its reported measurements are not measurements of this project. For evaluation, compare headphones and speaker output, short acknowledgments (such as “yes”), intentional interruptions, and side conversations, counting false stops and missed interruptions. There is no automatic backchannel resume; the onset threshold trades responsiveness for fewer false triggers. Echo cancellation is optional and requires further live tests.

For an explicitly requested web-only lookup, say or type “search the web for ...”. The hosted search sends the question to OpenAI, may incur extra charges, and returns annotated source URLs separately from document answers. For an explicit two-source request, say “compare documents and web for ...”, or separate the questions with “compare documents for ... and web for ...” so only the web question goes to web search. This returns separately labeled document and web findings, rather than synthesizing a new cross-source conclusion. Either section may report insufficient evidence or failure. If the generated answer fails citation validation but valid web annotations exist, the agent returns only the source list and explains that the answer could not be verified. One Pi/provider search returned two sources, including the official Raspberry Pi domain, through this fallback; it did not return a validated generated answer. See [OpenAI web search documentation](https://developers.openai.com/api/docs/guides/tools-web-search).

**Pi check, December 3, 2026:** Ubuntu 26.04.1 aarch64 with managed Python 3.13.18 installed the project and passed 25 tests, including generated Office/PDF cases and MCP initialization with a placeholder key. USB microphone capture and silent USB output opened concurrently; VAD accepted a captured frame, and a separate silent playback cancellation completed. These are hardware access checks, not an end-to-end speech test or a latency benchmark. Real provider tests passed for synthetic document answers, speech, and web search. One live document answer was heard and interrupted; repeatability is unverified.

The optional `ME4_TTS_BACKEND=realtime` uses the [Realtime API](https://developers.openai.com/api/docs/guides/realtime-conversations) and `gpt-realtime-2.1-mini` instead of the retiring Speech endpoint. It buffers each generated audio segment and rejects it unless the provider transcript has the same words as the validated answer; an independent ASR transcription of the generated audio must also match. This can reject valid speech and does not prove the waveform matches. This may reject numerals, source names, or other legitimate wording changes. It does not stream PCM through MCP. A synthetic provider request succeeded through the Pi MCP server; spoken and interruption tests remain outstanding. Select `ME4_TTS_BACKEND=speech` to use the existing endpoint until its shutdown.

**Live Pi test, December 3:** With a USB microphone and external USB speaker, VAD mode 2 and an eight-frame onset, the agent recognized a spoken synthetic two-document question, printed the correct cited answer, and the user heard and interrupted the spoken answer. The stop transcription was recognized. Earlier attempts produced false triggers or no audible answer. This single successful trial is not a latency benchmark or proof of reliable echo and backchannel handling.

A short Realtime live trial produced an incomplete audible answer and repeated microphone triggers; one software sample showed 6.86 s from detected speech end to playback start. The Pi now defaults to the cheaper, previously successful Speech backend, which retires January 6, 2027. A per-session transcription request guard reduces runaway calls but is not a monetary limit. See SETUP for pricing, conditions, and the Realtime migration option.

Greetings work before documents are loaded; document questions explain that a ZIP must be ingested. The voice session requires a minimum voiced duration before submitting audio, stops after repeated empty transcripts, stops before a fifth transcription request in 30 seconds by default, and exits at its session request limit. These safeguards reduce accidental requests but cannot eliminate background speech or echo.

Non-official text-only diagnostics on 20 ViDoRe V3 questions each obtained HR nDCG@10 36.43 / Recall@10 47.59 and Computer Science nDCG@10 60.35 / Recall@10 67.51 on the Pi. Three answer checks were mixed; see [the benchmark results](benchmarks/RESULTS.md) for sampling, licence, costs, and limitations. This is not an official or image-based CRB result.

For the supplied fictional live-demonstration files, see [DEMO.md](DEMO.md) for tested questions, a known cross-document retrieval miss, and proposed conversation improvements.

Experimental compound-question retrieval improved one demo question but regressed on two held-out ViDoRe samples; it is off by default in this working tree. See `benchmarks/RESULTS.md`.

See [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md) for tested failure cases and the boundary between agent capabilities and terminal-only utilities. The agent does not download files or browse arbitrary folders on request, and a document-and-web comparison keeps each source type in a separate section. Explicit spreadsheet voice commands can query one operator-configured local workbook with cell citations; see SETUP.md for syntax and limits.

An optional terminal-only `github-upload` command can preview and explicitly create one selected UTF-8 text or Markdown file in a specified GitHub repository. It requires a content-and-destination confirmation digest and a separate disclosure confirmation. It does not upload automatically from voice or document instructions; real uploads have not been tested. See SETUP.md for the exact review and permission steps.

A fresh synthetic mixed-format archive produced correct cited single- and multi-document answers in Pi text-mode provider checks. Three subsequent spoken date attempts produced no answer; the current document voice path remains unreliable. See [SETUP.md](SETUP.md#repeat-the-isolated-synthetic-check) for reproducible steps and limitations.
