# Implementation plan and progress

## Raspberry Pi continuation (December 3)
- [x] Added the supplied SSH address to the parent project instructions as a changeable network setting.
- [ ] Inspect the Pi and its audio devices, install the project, and run target-device and provider checks. SSH to the configured Pi address succeeded on December 3, 2026 after the Pi joined the laptop's network; the reported system is Ubuntu on aarch64. Never store credentials in this file.
- [x] Added audio device selection by unique name substring or current index and documented it. The local test suite ran 20 tests successfully, with two optional tests skipped. Actual device selection still needs Pi testing.
- [ ] Complete remaining live speech, combined-source answering, provider migration, and physical benchmark work described below. Record real provider and hardware results separately from simulated tests.

## ME3-inspired integration (in progress)
- [x] Updated shared prompt and agent instructions while preserving existing requirements.
- [x] Stream model output into a buffer, validate citations before speech, and synthesize validated segments through the Pi-hosted TTS MCP server. Explicit manual non-streaming model fallback added. File-based ASR remains; live audio requires a separate realtime protocol and has not been implemented.
- [ ] Improve interruption: added 300 ms pre-roll and a three-frame onset threshold to existing cancellation. Stale-output protection, robust audio write cancellation, echo and backchannel behavior remain to be designed and tested on hardware; no speaker enrollment is required.
- [ ] Added a local clock tool; optional cited web retrieval and useful action tools with confirmation remain to be implemented.
- [ ] Tested fake streaming and non-streaming model responses, speech segmentation, clock and MCP handshake; 10 tests passed, one optional PDF test skipped in the Python 3.12 environment. Tests for cancellation, streaming speech, failures and end-to-end remain needed. Updated overview and setup; diagram rendering and revised benchmark validation remain open. Pi, audio, credentials and real provider verification remain unavailable.

## Architecture and assumptions
A Python MCP host runs on a Raspberry Pi 5, starts local ASR and TTS MCP subprocesses over stdio, and uses local voice activity detection (VAD) and audio I/O. OpenAI APIs provide speech and model inference; a configured key and network are required. A local SQLite index holds extracted, untrusted document text. Retrieval supplies labeled evidence to the model, and answers must cite it. Headphones or echo cancellation may be needed to prevent speaker audio triggering VAD. No real hardware, credentials, or evaluation archive are assumed.

## Steps and checks
- [x] Inspected prompt, workspace and ME2 reference; preserved parent files. Created independent, uncommitted Git repository.
- [x] Established Python configuration and dependencies. Installed them in an isolated Python 3.12 environment on macOS after network access was enabled. Pi installation remains untested.
- [x] Implemented bounded ZIP ingestion, local retrieval, evidence-labeled model prompting, citation-label checks and tests. Generated examples of PDF, DOCX, PPTX, XLSX, Markdown and CSV were read on macOS; a fake model tested multi-document evidence. This does not establish real model answer quality or robust prompt-injection resistance.
- [x] Implemented MCP speech servers and a continuous capture/cancellable playback host. The actual MCP stdio initialization and tool advertisement were checked on macOS with a placeholder key; no API calls or audio were tested. Cancellation and concurrent audio remain unverified.
- [x] Added software timing events, benchmark summary, overview and setup guide. No latency measurements have been taken. Mermaid diagram source was checked for consistency but could not be rendered in this environment; visual rendering remains to be checked.
- [ ] Complete target Pi installation, real device discovery and duplex/barge-in tests, provider integration and latency benchmark, with actual evaluation documents. Confirm citations and safety against real model responses. Add safe real-world task tools and optional web retrieval if required, then validate them. Improve streaming and assess echo cancellation. Migrate the TTS integration before its provider retirement date.

## Results and blockers
The bundled Python 3.12 environment ran seven synthetic core/format tests successfully. The project virtual environment installed the declared dependencies and initialized both MCP servers; its test run skips the optional generated-PDF integration test because ReportLab is not a runtime dependency. No Pi, audio hardware, real provider credentials, real evaluation ZIP or target network were available. Network installation initially failed in the sandbox but succeeded with approved access. No commits were made. This prototype does **not** yet satisfy the complete requested project: it lacks real-world action tools and verified end-to-end speech, and the TTS model has a published shutdown date. Citation labels and prompt separation are defenses, not proof of factual support or prompt-injection immunity.

## Continuation plan (updated requirements)

**Skills decision:** No `SKILLS.md` is needed now. The custom harness does not discover framework skills, and its actual commands, tools, safety boundaries and checks are described in README.md and SETUP.md. A separate guide would duplicate those documents. Revisit if reusable, independently invocable skills are implemented.

1. [x] Hardened cancellation by aborting and awaiting the in-flight write before closing; retained pre-roll. Simulated tests cover cancelled writes, segment prefetch cancellation and synthesis failure. Physical stop timing still requires the Pi.
2. [x] Added a session-only list with an explicit two-utterance clear confirmation and tests; it is dispatched only from user speech, not document content. Added overlap of whole validated TTS segments; it is not PCM streaming. Added an explicit web-only lookup via OpenAI Responses web search, with URL annotations and fail-closed missing-citation handling; fake-response tests pass, but real provider/model compatibility and source presentation require verification (https://developers.openai.com/api/docs/guides/tools-web-search).
3. [x] Inspected the ME3 reference and official speech/web documentation; documented actual streaming differences, echo/backchannel trial procedure and limitations. Mermaid renderer is not installed; visual rendering remains unverified.
4. [x] Ran applicable tests, byte compilation and pip check on macOS; preserve existing uncommitted work and do not commit. Target hardware, provider and real-world checks remain open below.

## Continuation results and outstanding work

The Python 3.12 project environment ran 19 tests: 18 passed and one optional generated-PDF test was skipped because ReportLab is not a project dependency. The generated-format test passed separately in the bundled environment before this continuation. Simulated playback cancellation cannot prove PortAudio driver timing or acoustic silence. At the time of the earlier continuation, no Pi, microphone/speaker, provider key, or real evaluation archive was available; Pi setup, full-duplex operation, physical interruption latency, speech onset, backchannel/echo behavior, API calls and real-model grounding remain unverified. Combining web and document evidence, streaming ASR and PCM, persistent/external task tools, and migration from the retiring TTS endpoint remain outstanding. No Pi or provider measurements have been invented.

## December 3 target-device plan
1. [x] Inspect Pi over SSH without recording secrets: Ubuntu 26.04.1 aarch64, Python 3.14.4, USB capture and playback devices present; SSH environment has no provider key, and passwordless sudo is unavailable.
2. [x] Installed into new `~/me4-voice-agent` on the Pi with uv-managed Python 3.13.18; all 20 tests passed with optional ReportLab installed, and uv dependency check passed. Fixed SQLite connection cleanup and natural clock command following Pi checks.
3. [ ] USB capture and silent output opened simultaneously at 16 kHz/24 kHz, one captured frame was classified by VAD, and silent playback cancellation completed. Audio was not stored. MCP initialization and synthetic ingestion tests passed on Pi. Provider calls and spoken/acoustic full-duplex checks remain pending user key and an acoustic test setup.
4. [ ] Updated setup for Ubuntu/Python 3.14 and recorded real Pi checks; finish provider and spoken checks when credentials and an acoustic test are available.

**Pi observations, December 3:** Ubuntu 26.04.1, aarch64; local Python 3.13.18; USB PulseAudio input/output. `uv pip check` passed. A single silent-output cancellation operation completed, but its isolated software duration is not an end-to-end or acoustic latency benchmark. A private placeholder credential file was created at `~/.config/me4/credentials.env`, mode 600; no key was copied or displayed. Awaiting user configuration before provider tests.

## Provider continuation plan
- [x] Loaded the Pi credential privately. Real provider tests passed for a two-file cited answer, one prompt-injection example, an insufficient-evidence question, explicit cited web search, and synthetic TTS-to-ASR via both MCP servers. These are narrow checks, not proof of general reliability.
- [x] Added an optional Realtime TTS backend to address the legacy endpoint retirement. Three simulated tests passed and a short real Pi MCP request passed. It buffers audio, compares the provider transcript against the requested words, and fails closed on mismatch; this may reject legitimate pronunciation differences and is not proof the waveform matches. The existing backend remains default pending live evaluation. The credential was not copied.
- [x] Conducted a live Pi test with the user: a synthetic two-file question produced the correct cited answer; the user heard it and confirmed interruption stopped it, and ASR recognized the stop command. Earlier attempts produced false triggers and no audible response. One success does not establish repeatability or latency; no acoustic benchmark was run.

### Live trial and threshold adjustment
The original three-frame onset repeatedly triggered ASR and cancelled turns during live testing. A user confirmed the USB speaker could play a test tone. Changed the default onset to eight consecutive 30 ms frames, configurable from 3–15 with `ME4_VAD_ONSET_FRAMES`; pre-roll expands to retain onset. Added explicit stop-command handling and tests. The user then heard a clock answer and subsequently heard and interrupted a correct cited two-document answer. This is one successful document trial, not proof of robust barge-in, backchannel handling, echo resistance, or measured latency. The user heard no answer on earlier attempts. Both live trials used the legacy Speech backend; the optional Realtime backend passed synthetic MCP testing only.

## Next implementation steps (December 3)
1. [x] Added benchmark session IDs, separated playback-flagged from processing interruptions, and tested repeated turn IDs, legacy logs and incomplete turns. Boundaries remain software events, not acoustic measurements.
2. [x] Three synthetic Pi provider TTS samples, including a time and citation, were accepted. A live Realtime document trial produced an incomplete audible answer and extra VAD triggers; no success is claimed. The Pi was switched back to the lower-priced previously successful Speech backend pending further Realtime and echo testing.
3. [x] Final Pi suite passed all 30 tests and dependency check; local suite passed 29 with one optional PDF skip. The user participated in one Realtime live trial; repeated interruption testing was deferred to limit spend after six ASR calls and an incomplete answer. No credential was copied or exposed.

**Cost guard:** Added `ME4_MAX_ASR_REQUESTS`, a per-session count of started transcription calls, including cancelled calls. Zero disables the limit; it does not limit retries, TTS, model, web calls, or actual spend. The supplied Pi settings select 12 calls by default and the lower-priced Speech backend; its retirement remains an urgent migration item. One Realtime test recorded 6.8645 s VAD-end-to-software-playback, 5.0497 s first-segment TTS, and one 21.3 ms detected-onset-to-software-cancellation sample while playback was flagged active. The user heard an incomplete answer. These are single software samples, not robust statistics or acoustic latency measurements.

## Missing index and repeated transcription fix
1. [x] Added local greetings and an actionable missing-index response without swallowing other database errors; tested without an index.
2. [x] Added a configurable 360 ms minimum voiced duration, consecutive empty-transcript and request-burst guards, and automatic shutdown on the ASR request limit. A fake-audio/MCP session test verifies that a last permitted turn finishes and the session exits; cancellation and exact thresholds have unit coverage. False speech and echo can still trigger ASR, and short utterances can be missed.
3. [x] All 37 tests and the dependency check passed on the Pi; local tests passed with one optional PDF skip. Pi text-mode greeting and missing-index responses worked with no provider calls. A ten-second microphone-only sample still produced one eligible trigger; its source is unknown. No user index or credentials were changed. Physical false-trigger reliability still requires live verification.

## Setup continuation
1. [x] Verified Python 3.13.18, mode 600 credential file, selected input/output formats, 37 passing tests and dependency check on the Pi; no secrets printed.
2. [x] In a temporary Pi directory, indexed synthetic Markdown, DOCX, PDF and CSV files, reported an unsupported and an unreadable file, retrieved four sources and found no result for an unrelated query. Removed the temporary index; the default remains absent.
3. [ ] A real evaluation ZIP and an available participant were not confirmed during this continuation. Default index is absent. A spoken retry and repeatable acoustic benchmark remain outstanding; no new paid API calls were made. The launcher is executable and a session request limit is configured.

## ME4 RAG benchmark evaluation
1. [x] Inspected benchmark README, adapter contract, dataset licences and metrics at upstream revision a4ba400f18ec15f3f6a9184cc6112136ea3db23b. ViDoRe V3 is CC BY 4.0 (Loison et al.); CRAG is CC BY-NC 4.0 (Yang et al.), non-commercial use only. The official run requires an adapter and OpenRouter judge key.
2. [x] Fetched CC BY 4.0 ViDoRe HR text, questions and qrels; on the Pi indexed 1,110 pages in ZIP batches (12 empty) and tested the first 20 English queries with positive labels. Non-official text-only nDCG@10 36.43, Recall@10 47.59; page IDs deduplicated. Repeated the retrieval-only method on 1,360 Computer Science pages (two empty), with 20 first English queries: nDCG@10 60.35 and Recall@10 67.51. Benchmark data and temporary indexes did not replace the user index.
3. [x] Ran three paid OpenAI answers using existing grounded pipeline on the Pi. All cited sources; full reference substring matched 0/3, which is not accuracy. Informal review: one matched the central explanation, one omitted the central comparison and one gave different reasons. No official judge was used; dataset text remained untrusted, and credentials were not printed or copied.
4. [x] Added reproducible commands, result records, licences and limits. Pi tests passed, with the final updated dataset support checked below. Results are non-official, text-only, non-random, and do not include CRAG, page images, an HTTP adapter, benchmark judges or token proxy.

## Live demonstration dataset evaluation (December 4)
1. [x] Inspected six supplied files as untrusted data. The sources are fictional/hypothetical; spreadsheet formula caches and graphical PDF relationships have extraction limits. Selected seven manually checkable questions, including conflicting source facts and an unanswerable question.
2. [x] Built an ignored ZIP and temporary index; all six files ingested. On Pi ran seven paid text-mode answer checks: five factual checks and one unanswerable check were satisfactory in a narrow manual review; one cross-document answer was incomplete because the needed chart chunk ranked 12th, outside the top eight. The conflict case correctly reported different managers. No credentials were printed or copied. Loaded the supplied ZIP into the Pi default index after checking that it did not exist; preserved source files.
3. [x] Added DEMO.md with tested and untested example tasks, findings, practical human-like conversation proposals and hardware/provider limitations. No commit or push; PROMPT.md remains outside the standalone project and was not uploaded.

## Requested implementation and public delivery plan
1. [ ] Compound retrieval: split clear compound questions locally, retrieve bounded evidence per part, deduplicate and test held-out questions; compare existing retrieval metrics and record regressions.
2. [ ] Conversation: add bounded session-only history with source attribution, clear reset and separation of untrusted evidence; test stale citations, missing evidence and cancellation.
3. [ ] Turn-taking: assess echo, backchannels and interruption without biometric enrollment; test using simulations and the actual Pi where possible. Do not claim physical verification without a live operator.
4. [ ] Speech: integrate supported streaming ASR and lower-latency output while preserving pre-roll, cancellation and validated evidence; measure on Pi and document fallback and provider limits.
5. [ ] Add deterministic spreadsheet row lookups and aggregates, precise cell citations and explicit handling for missing formula caches, with failure tests and untrusted archive safeguards.
6. [ ] Verify Realtime speech migration and transcript/waveform limitations; use actual provider tests and user playback tests if available, preserve truthful fallbacks.
7. [x] Reviewed and pushed initial commit dec2224 to the verified public destination; it includes sanitized AGENTS.md and excludes PROMPT.md, environment/credential files and data. Subsequent fixes are reviewed separately.

### Progress on requested improvements
- Compound question clauses are retrieved separately and interleaved; a held-out synthetic test and one real Pi/provider demo question passed. Broader held-out benchmark/regression evaluation remains open.
- Voice sessions retain at most two prior user questions (no prior answers/citations), use them only as untrusted context, and support “clear conversation”; current evidence supplies citations. Unit tests passed; live follow-up is not verified.
- A read-only terminal spreadsheet lookup/count/sum tool returns cell references and fails on missing formula caches. Synthetic tests passed and the Pi returned the expected demo cell. Voice integration and general formulas are not implemented.
- Realtime TTS now requires independent waveform transcription as well as matching the provider transcript. One synthetic Pi/provider request passed; this adds cost and delay, can reject correct speech, and is not a proof of audio content. Live migration remains unverified; legacy backend remains default.
- A live test attempt had repeated microphone triggers before a question and was stopped at the four-request cap. No new successful live echo, backchannel or interruption verification is claimed. Live streaming ASR and lower-latency validated PCM are not implemented.

### Held-out retrieval and publication status
The original and clause-interleaving retrievers were compared on held-out ViDoRe compound questions on the local Mac: HR n=19, baseline nDCG@8 54.24 / recall 51.41 versus experimental 43.37 / 42.39; Computer Science n=18, baseline 55.74 / 52.49 versus experimental 52.96 / 49.78. These are small convenience samples. The experimental retriever is now opt-in locally and on the Pi because of the regression; one demo question improved with it enabled.

Created public `alaine-richelle/ME4` and pushed reviewed root commit `dec2224`; it includes a sanitized `AGENTS.md` and excludes PROMPT.md, environment files, credentials and data. GitHub no-reply author identity was used. The held-out test and opt-in correction occurred after the initial commit and were subsequently committed and pushed with the user’s authorization. At that time the initial public commit still enabled experimental retrieval by default; the following authorized correction changes it to opt-in.

A second live Pi follow-up attempt had repeated microphone transcriptions and the participant reported no clear answer; the session was stopped. No new successful backchannel or echo verification is claimed. Pi/provider tests of the spreadsheet lookup, one compound example and one Realtime-plus-independent-ASR synthetic sample passed. Streaming microphone ASR, low-latency validated PCM, reliable echo/backchannel handling, spreadsheet voice integration and verified Realtime migration remain unfinished.

A Pi/provider follow-up initially gave a wrong cited degree despite relevant evidence. The local and Pi working trees now narrowly rewrite person references after an explicit prior “who is” question and ask for clarification on unresolved references. One subsequent Pi text-mode check passed; the live spoken attempt produced no clear answer. Broader follow-up accuracy and physical audio behavior remain unverified. The public initial commit predates this safety fix, the experimental-retrieval opt-in and held-out results; they are included in the subsequent authorized changes.

## Error analysis and capability boundaries
1. [x] Added offline tests for unsupported actions, missing index, unsafe ZIP, uncached formula, provider-error sanitization and missing/unknown citations; existing tests cover ingestion and grounding boundaries. No deliberate real provider failures were induced.
2. [x] Added explicit download/filesystem refusals, sanitized error messages and sentence-level citation-label checks for document and web answers. Label checks cannot prove factual support and can reject valid formatting.
3. [x] Added ERROR_ANALYSIS.md and updated user-facing guidance. The Pi passed 55 offline tests, explicitly refused sample download/folder requests, and passed one real cited curriculum check and one insufficient-evidence check. Provider error classes were simulated; no live failure was induced.
4. [x] Reviewed staged files and the outgoing diff for excluded paths and sensitive patterns; verified the destination and pushed focused commits 9748aed and 0858772 without force. No credentials, private data, environment files or PROMPT.md were included.

**Error-analysis Pi checks:** 55 tests passed. Offline Pi CLI requests to download a file and list a folder returned explicit limitations. Two short real provider checks passed for a cited curriculum answer and an unanswerable question. Exception mapping, uncited sentence handling and web missing-citation behavior were tested with simulated failures; citations are not proof of entailment. No real invalid-key, quota-exhaustion or full acoustic retry was induced.
