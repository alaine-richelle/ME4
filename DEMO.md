# ME4 live demonstration guide

The supplied materials are fictional or hypothetical. The six supplied files were copied into `~/me4-voice-agent/data/demo-evaluation/reference.zip` on the Pi and indexed as `data/index.db` on December 4, 2026, after confirming no default index existed. This is a snapshot: re-ingest if the source files change. Ingestion replaces the selected index, so check the archive and configured `ME4_DATABASE` first. The source folder on the laptop is unchanged. Documents are untrusted data; retrieved excerpts and questions are sent to the configured model provider.

## Start the agent

On the Pi terminal:

```sh
cd ~/me4-voice-agent
./run-voice.sh
```

Before class, transfer the approved reference ZIP to the Pi, ingest it, and check the persistent index and a cited sample answer using the ordered steps in [SETUP.md](SETUP.md#prepare-reference-files-before-class). The supplied demo index contains six demo files; confirm it is the material required for your class. Local indexing and retrieval work without the Internet, but live voice and generated answers require an Internet connection and working API credentials.

Wait about half a second after the one short readiness beep ends and for “Listening,” then ask one question at a time and pause while it answers. Use headphones or keep the speaker away from the microphone to reduce feedback. An optional `./run-voice-aec.sh` route attempts to reduce echo with PipeWire; a spoken trial did not produce a clear answer, so keep the ordinary headphone setup as a fallback. The voice is AI-generated. Say “stop” to interrupt; a standalone “let me change that” prompts for a new question after recognition. Repeating a question while waiting can cancel the pending answer. Press Ctrl-C to end. ASR calls cost money and the session has a request limit. Short utterances and interruptions can be missed; echo or other speech may trigger extra requests. The default speech endpoint is scheduled to retire January 6, 2027.

## Fresh synthetic archive check

The reproducible isolated mixed-format check in [SETUP.md](SETUP.md#repeat-the-isolated-synthetic-check) indexed six fictional files and reported three unreadable or unsupported files. Real Pi text-mode checks answered a single-document date and a two-document manager/budget question with citations. A separately labeled document/web comparison returned a document fact and external source list, not a validated generated web answer. Three subsequent spoken date attempts produced no answer, including one after the false-start mitigation; do not present this as a verified live document demo. One participant heard the readiness beep, and a quiet test produced no fake transcription calls.

A later fan-off check returned the synthetic review date with a PDF citation, and the participant heard one complete answer. A multi-document trial printed the expected facts and source filenames but the participant reported choppy speech. One further review-date answer was also choppy; its single software sample took 7.34 seconds from detected speech end to playback start. These results do not establish reliable speech or conversational latency. Playback interruptions were recorded, but their cause is not established.

After the Pi network improved, one fan-off spoken synthetic review-date question produced the correct date and PDF citation, and the participant reported hearing the complete answer. The software measured 8.14 seconds from detected speech end to playback start in that one trial; physical latency was not measured. A following multi-document trial on the normal route was interrupted and the participant heard an incomplete answer. A later fan-off test using the temporary echo-cancel route returned both expected facts and citations and was heard completely, with no detected interruption; fan-on trials through echo cancellation, alone and with Speex, did not produce an answer. These are individual observations, not reliability guarantees.

With the fan on, one test using the optional echo route, a 1,200 ms pause and 600 ms pre-roll produced the correct cited synthetic review date and was heard completely; one later answer stopped when the participant said “stop.” A repeated fan-on multi-document answer was also heard completely with the expected two citations; other fan-on tests failed, so do not assume this setup is reliable in every room. On the supplied Pi, the tested experimental command is `ME4_PACTL="$HOME/.local/bin/pactl" ./run-voice-aec.sh`; see SETUP for limits.

## Questions tested against these files

The table reports **one text-mode, provider-backed Pi run**, not repeated spoken trials. Correctness was checked manually against extractable source content. Citations refer to the fictional files, not real organizations or people.

| Ask | Observed result | Source to check |
|---|---|---|
| Who is the chancellor of the University of Applied Intelligence? | Correct name with a citation | `UAI_Org_Chart.pdf`, page 1 |
| How many total units and internship hours are required in the BS Applied Intelligence curriculum? | 152 units and at least 240 hours, cited | `BS_Applied_Intelligence_Curriculum.pdf`, pages 1–2 |
| Who manages 7-Eleven San Juan Corner PHB-5524 in the branch directory, and what manager is listed in its inventory workbook? | Identified Glenn Borja and Maria Santos as conflicting entries, citing both | `7-11_Branch_Directory.docx`; inventory workbook, `Store Info` sheet |
| What is the unit price of Coca-Cola Can 330ml in the 7-Eleven inventory? | PHP 45.43, cited | 7-Eleven inventory workbook, `Inventory` sheet |
| How many products are shared with 7-Eleven in the Mighty Mart workbook? | 1,116, cited | `Mighty_Mart_Inventory.xlsx`, `Store Info` and `Dashboard` sheets |
| What is the spacecraft registration number for the university? | Said the available evidence was insufficient | No such fact was found in the selected excerpts; not a proof it is absent from every possible source |

A seventh initial test missed the chancellor because the relevant chart chunk ranked twelfth. With experimental compound-question retrieval enabled, a single Pi text-mode provider check returned both the chancellor and internship hours with citations. Held-out ViDoRe samples regressed, so it is disabled by default and the combined question remains unreliable. The model can make other errors and citation-label validation does not establish that every cited claim is supported.

## Other available tasks

- Say “Hello” or ask “What time is it?” The greeting and clock are local; the Pi's configured timezone determines the time. A clock voice turn was heard in one earlier Pi test.
- In a voice session, say “Add milk to my list,” “Show my list,” then “Clear my list.” Clearing requires the separate phrase “Confirm clear list”; “Cancel” preserves it. The list is memory-only and disappears when the session ends. These commands were unit-tested, not verified in a live spoken demo.
- “Set a timer for one minute,” “Set an alarm for 7:30 am,” and “Remind me to stretch in ten minutes” use session-only scheduling. A fake-audio test exercised a timer alert; microphone recognition and audible alerts have not been verified live. The session must remain running and spoken alerts need TTS.
- Say “Search the web for official Raspberry Pi 5 documentation.” This explicit web-only path uses a paid provider request and shows source URLs separately. A later Pi lookup returned two annotated source links through the source-only fallback, not a validated generated answer; reliability and URL reading in voice mode have not been broadly tested. For both, say “Compare documents and web for ...”; it presents separate source sections and makes two paid requests. Three Pi trials returned no usable citations, including one after requiring the provider web-search tool, so do not rely on this comparison for the demo without testing it first.
- Load a new document ZIP from the Pi terminal with `.venv/bin/me4 ingest /path/to/new.zip`. Check the report for unsupported files, empty pages and errors; an existing successful index is replaced. The agent does not ingest an archive by voice.

The terminal `me4 sheet` command performs deterministic lookups, counts and sums with cell references. The same bounded operations are available through explicit spoken commands after a workbook is configured; see SETUP.md. It rejects missing formula caches and is not a general spreadsheet calculator. Synthetic Pi tests passed; live recognition is not yet established. Document retrieval still uses cached spreadsheet values. PDF diagrams, arrows and scanned images may not be captured by text extraction. Broad counts, aggregation, multi-step joins and claims drawn from multiple files need careful source verification. Optional configured Home Assistant and Twilio integrations can request device actions, notifications, SMS and one-way calls after explicit confirmation; these have only fake-service tests and are disabled until configured. The system does not make purchases or maintain persistent conversation history. Voice mode retains at most two prior user questions for follow-up context, with current citations only; say “clear conversation” to reset it. Reference resolution handles only narrow explicit “who is ...” cases and asks for clarification otherwise. An initial Pi text follow-up failed, one retry after tightening the rewrite passed, and a spoken retry gave no clear answer.

## Practical next improvements and remaining work

1. Improve experimental compound-question retrieval: one Pi example improved, but held-out ViDoRe samples regressed. The baseline remains the default.
2. Test the new two-question, session-only context with real spoken follow-ups; prior questions are untrusted and current evidence supplies citations.
3. Improve turn-taking with microphone calibration, the optional echo-cancel route or headphones, and repeated tests for short acknowledgments and interruptions. The echo-cancel route reduced the measured level of one synthetic test tone, but a live voice attempt produced repeated triggers and no clear answer. Avoid biometric enrollment. Stronger detection can miss short speech.
4. Test the opt-in streaming ASR and lower-latency speech output while preserving pre-roll, cancellation and evidence validation. Streaming ASR passed one synthetic Pi/provider check, but a live attempt triggered before the cue. Model text and Realtime speech are buffered before output; real speech and latency measurements are needed.
5. Test the explicit spoken spreadsheet lookup/count/sum commands with real voice and additional workbooks; expand operations only after testing missing caches, large outputs and unsupported formats.
6. Validate and migrate the Realtime speech backend before the current Speech model retires. It passed synthetic MCP checks but one live answer was incomplete. It now compares both the provider transcript and an independently transcribed waveform against the requested text before playback; one short standalone sample was independently checked and heard in full, but full voice conversation and interruption remain unverified. It adds cost and latency, may reject valid speech, and cannot prove waveform correctness.


The optional on-device keyword model recognizes only “assistant time” and “assistant stop”; one synthetic time recording and silence were tested on the Pi. One live attempt did not produce a recognized command or audible confirmation. The model itself does not control devices or services. Separately configured command handlers can do so after confirmation; see SETUP.md for configuration, costs and the full capability table.
