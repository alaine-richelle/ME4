# ME4 live demonstration guide

The supplied materials are fictional or hypothetical. The six supplied files were copied into `~/me4-voice-agent/data/demo-evaluation/reference.zip` on the Pi and indexed as `data/index.db` on December 4, 2026, after confirming no default index existed. This is a snapshot: re-ingest if the source files change. Ingestion replaces the selected index, so check the archive and configured `ME4_DATABASE` first. The source folder on the laptop is unchanged. Documents are untrusted data; retrieved excerpts and questions are sent to the configured model provider.


## Standalone live demo: copyable runbook

This runbook uses the existing Pi installation and keeps reference files local. On December 5, 2026, SSH at `10.158.34.6` was verified against the existing host key; in the earlier check, the private credential file and prepared ZIP existed, and the existing default index returned `ok` and six files. The IP can change. The professor's check is **two questions**: one simple retrieval and one complex question. The commands below have not been run as a complete sequence with an unseen class ZIP. Cloud speech and model requests cost money; the Step 5 wrapper limits OpenAI HTTP attempts per session, but is not a monetary cap. Local indexing and the local index check do not need Internet. Audio, questions and selected excerpts are sent to the provider during voice use.

### 1. Connect from the laptop

Run in **laptop Terminal**:

```sh
ssh rpiadmin@10.158.34.6
```

If the address changes, use the Pi's current address. Verify an unexpected SSH host-key warning before accepting any change. All commands below run in the **Pi terminal** unless marked laptop.

### 2. Environment, credentials and sound

```sh
cd ~/me4-voice-agent
. .venv/bin/activate
if [ -r "$HOME/.config/me4/credentials.env" ]; then
  set -a
  . "$HOME/.config/me4/credentials.env"
  [ ! -r "$HOME/.config/me4/settings.env" ] || . "$HOME/.config/me4/settings.env"
  set +a
  echo 'Private configuration loaded.'
else
  echo 'Credential file missing; stop and follow SETUP.md.'
fi
me4 devices
```

Source only trusted shell files; do not display or share their contents. The device list should include a microphone input and speaker output. In Ubuntu **Settings → Sound**, select the physical microphone and speaker, check the input meter rises when speaking, and play left and right test sounds. A `.monitor` input is speaker playback, not the microphone. The supplied setup previously played only the right channel; stereo output was needed. Sound hardware and device numbers can change. The echo launcher uses the current physical system defaults and temporarily selects its virtual devices, so choose the physical devices in Ubuntu before starting it. See SETUP for manual device names and `ME4_OUTPUT_CHANNELS=2`.

### 3. Choose the archive and index

**Option A — use the existing prepared archive and index** (no ingestion):

```sh
cd ~/me4-voice-agent
export DEMO_ZIP="$HOME/me4-voice-agent/data/demo-evaluation/reference.zip"
export DEMO_DB="$HOME/me4-voice-agent/data/index.db"
test -r "$DEMO_ZIP" && test -r "$DEMO_DB" && echo 'Prepared ZIP and index are present.'
```

Confirm these are the documents required for your class; they are the previously prepared evaluation files, not necessarily a newly supplied ZIP. The separate cross-format index was created on the Pi from those six files; the earlier `data/index.db` remains intact. If the new index is missing, recreate a fresh one using Option B or choose the existing index explicitly.

**Option B — transfer a new approved ZIP**, from a separate **laptop terminal**. Replace the local path; do not overwrite an existing ZIP:

```sh
ssh rpiadmin@10.158.34.6 'mkdir -p ~/me4-voice-agent/data/reference; test ! -e ~/me4-voice-agent/data/reference/class-demo-01.zip' && \
scp "/absolute/path/to/your-approved.zip" 'rpiadmin@10.158.34.6:~/me4-voice-agent/data/reference/class-demo-01.zip'
```

Back on the **Pi**, choose a fresh database name. The explicit test prevents this command from replacing an existing index:

```sh
cd ~/me4-voice-agent
export DEMO_ZIP="$HOME/me4-voice-agent/data/reference/class-demo-01.zip"
export DEMO_DB="$HOME/me4-voice-agent/data/class-demo-01.db"
test -r "$DEMO_ZIP" && test ! -e "$DEMO_DB" && \
  .venv/bin/me4 --database "$DEMO_DB" ingest "$DEMO_ZIP"
```

If the database already exists, choose another name and rerun; do not remove an index you need. Read the ingestion report for unreadable or unsupported files. Scanned PDFs may need OCR; text in images and uncached spreadsheet formulas may be unavailable. Do not publish the archive or index.

### 4. Check the persistent index locally

On the **Pi**, after either option, replace `curriculum` with a word that occurs in your own documents. This prints counts, not excerpts, and makes no provider request:

```sh
.venv/bin/python - "$DEMO_DB" <<'PY'
import sqlite3, sys
from me4.documents import retrieve
path = sys.argv[1]
with sqlite3.connect('file:' + path + '?mode=ro', uri=True) as db:
    print('Integrity:', db.execute('PRAGMA quick_check').fetchone()[0])
    print('Indexed files:', db.execute('SELECT count(DISTINCT file) FROM chunks').fetchone()[0])
print('Local matches:', len(retrieve(path, 'curriculum')))
PY
```

Expect `Integrity: ok`, a positive file count and, for a word in indexed text, positive matches. A match does not guarantee that a generated answer or citation is correct. The ZIP and index in `data/` persist across normal restarts.

### 5. Start the voice agent

On the **Pi**, this creates temporary settings, enables the tested 1.5-second end-of-speech pause, and uses the temporary echo-cancellation route. It defaults to disabling the optional waiting phrase. To try that phrase, change `DEMO_CUE=0` to `DEMO_CUE=1` before running; it may incur one startup speech-synthesis request and can cause false interruptions. The longer pause can add wait time. The wrapper limits this session to 100 OpenAI HTTP attempts; change `DEMO_REQUEST_LIMIT` if needed (1–1000). For these specific workbook questions, `DEMO_WORKBOOK` must match the workbook member inside your selected ZIP exactly; change it for another archive. Existing trusted settings are read, followed by these temporary overrides:

```sh
cd ~/me4-voice-agent
export DEMO_CUE=0
export DEMO_COMPOUND=0
export DEMO_REQUEST_LIMIT=100
export DEMO_WORKBOOK="Mighty_Mart_Inventory.xlsx"
(
  set -eu
  test -r "$DEMO_DB"
  test -r "$HOME/.config/me4/credentials.env"
  umask 077
  cfg=$(mktemp -d)
  printf 0 > "$cfg/request-count"
  cleanup() {
    printf "OpenAI attempts reserved: "
    cat "$cfg/request-count"
    printf "\n"
    rm -f "$cfg/request-count" "$cfg/credentials.env" "$cfg/settings.env"
    rmdir "$cfg"
  }
  trap cleanup EXIT
  ln -s "$HOME/.config/me4/credentials.env" "$cfg/credentials.env"
  cat > "$cfg/settings.env" <<'SETTINGS'
[ ! -r "$HOME/.config/me4/settings.env" ] || . "$HOME/.config/me4/settings.env"
ME4_VAD_SILENCE_MS=1500
ME4_OUTPUT_CHANNELS=2
ME4_WAIT_CUE_DELAY=2
ME4_ASR_BACKEND=file
ME4_TTS_BACKEND=speech
SETTINGS
  .venv/bin/python - "$cfg/settings.env" "$cfg/request-count" <<'PYSETTINGS'
import os, shlex, sys
settings = {
    'ME4_WAIT_CUE': os.environ['DEMO_CUE'],
    'ME4_COMPOUND_RETRIEVAL': os.environ['DEMO_COMPOUND'],
    'ME4_SHEET_ARCHIVE': os.environ['DEMO_ZIP'],
    'ME4_SHEET_FILE': os.environ['DEMO_WORKBOOK'],
    'ME4_PROVIDER_BUDGET_FILE': sys.argv[2],
    'ME4_PROVIDER_REQUEST_LIMIT': os.environ['DEMO_REQUEST_LIMIT'],
}
with open(sys.argv[1], 'a', encoding='utf-8') as config:
    for name, value in settings.items():
        config.write(f'{name}={shlex.quote(value)}\n')
PYSETTINGS
  ME4_CONFIG_DIR="$cfg" ME4_PACTL="$HOME/.local/bin/pactl" \
    ./run-voice-aec.sh --database "$DEMO_DB"
)
```

For an explicit multi-part question, you may try changing `DEMO_COMPOUND=0` to `DEMO_COMPOUND=1` before launching. In one local cross-document source check it found both expected files where baseline found one; earlier held-out checks regressed, so it is not a general accuracy guarantee. Check the citations and switch it off if results are worse.

The counter is shared by the speech and model processes and printed when the session exits. It reserves before sending, so actual requests sent may be fewer. The limit is per launch, not a spending cap; it does not count other services. SDK retries and Realtime speech are disabled in this mode. Existing transcription-rate and session safeguards can still stop the session sooner.

Wait for the single readiness beep and `Listening`, then pause about half a second before speaking. If enabled, “Please wait patiently, my friend” may play **after transcription** while a slow answer is being prepared; quick answers can skip it. It is not another readiness signal. The revised waiting-cue timing has automated coverage but no successful live verification, and a previous early-cue experiment repeated the phrase. If it repeats or requests trigger by themselves, press Ctrl-C.

### 6. Ask, interrupt and stop

Choose questions that actually match your ZIP. Examples:

1. Simple: “What is the project review date?” Check the answer and its printed filename and page/location against the original.
2. Complex: “Who manages the project and what is its budget?” Check both facts and citations; they may come from different files. An instruction to rewrite a summary as an answer does not edit a file.

For an **optional practice interruption**, separate from the professor's two questions, say “stop” while the agent speaks; it should stop, but echo/noise or quiet speech can interfere. Do not repeat a question while the agent is preparing its answer unless you intend to interrupt. Press **Ctrl-C** in the Pi terminal to stop. The launcher attempts to unload its temporary echo route and the wrapper removes its temporary settings; the archive and index remain.

**Troubleshooting:** no beep: check speaker power, right/left sound tests, stereo support and output volume. No capture: check the actual input and Ubuntu meter, microphone plug and mute. Repeated interruptions: stop the session, reduce background noise or speaker feedback, move the microphone, or use headphones; echo cancellation does not isolate every background speaker. If the echo launcher fails, see SETUP; `./run-voice.sh --database "$DEMO_DB"` is a fallback but may be more prone to echo. No answer: check Internet, key availability, provider quota and model access; do not print the key. Missing citations or insufficient evidence: check the selected index and ingestion report, then ask a narrower question. Verify all citations against the originals. If either source or provider is unavailable, do not present an unsupported answer as fact.



## ME4.zip retrieval audit and optional row-aware index

The six substantive files in the laptop's `me4.zip` matched the Pi's prepared ZIP by SHA-256 after normalizing archive paths; macOS metadata was omitted. All six were indexed. Text was extracted from each PDF page and Office unit, but that does not establish capture of diagrams, images, layout or every fact. Many spreadsheet formulas in both workbooks have no cached result; their values are unknown until recalculated and saved by a compatible spreadsheet application. Do not assume a missing result is zero.

A separate candidate index, `~/me4-voice-agent/data/me4-row-aware.db`, preserves spreadsheet headers and row ranges and marks unavailable formula results. The original `data/index.db` was not replaced. In small local checks, both indexes returned the expected file for six questions and target text for three, without establishing answer correctness. The candidate had 4,725 chunks and one local lookup took 0.620 seconds versus 0.184 seconds on the original; these are individual measurements, not a performance guarantee. With either index, lexical retrieval selects at most eight chunks and may miss relevant evidence; it cannot by itself guarantee full-table rankings or arbitrary multi-document reasoning. The two narrowly configured workbook comparisons use all relevant rows instead.

To try the candidate index on the Pi, use the existing prepared ZIP option in Step 3, then set `export DEMO_DB="$HOME/me4-voice-agent/data/me4-row-aware.db"` before Steps 4 and 5. The complete spoken demo with this candidate has not been tested. To create another index from a changed archive, follow Step 3's new-index procedure; do not overwrite an existing index unintentionally.

## Cross-format extraction update

The separate `data/me4-cross-format.db` was built on the Pi from the prepared six-file archive and passed SQLite integrity checking. Word paragraphs and tables retain document order; CSV chunks include headers and row ranges; spreadsheet chunks include headers, row locations and markers for uncached formulas. PDF extraction preserves successfully read pages if another page fails and reports textless or unreadable pages. These improvements take effect when an archive is ingested into a new index; they do not rewrite existing indexes.

Plain PDF extraction does not establish correct table structure, OCR scanned pages, or understand images and diagrams. Word nested tables, revisions and layout may also be incomplete. Extremely long rows or unusual spreadsheet headers may not remain intact in one chunk. Inspect the ingestion report and original source. The documentation for [pypdf text extraction](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) explains scanned-page and layout limitations; [python-docx](https://python-docx.readthedocs.io/en/latest/api/document.html) documents ordered paragraph/table iteration. No OCR engine is installed by this change.

In five local source-hit checks on the actual archive, both baseline and the optional clause-aware mode found all expected sources in four cases. For one question requiring two files, baseline found one and clause-aware mode found both. This is not a model-answer or spoken accuracy test. The new voice sequence remains untested by a participant.

## Mighty Mart workbook comparisons

The Pi now supports two narrowly phrased comparisons against an explicitly selected workbook, without a model request for the calculation. The supplier comparison returns all ties for the shortest payment term. The category comparison labels its result **estimated** 30-day revenue: it multiplies listed unit price by units sold over 30 days. Actual realized revenue may differ if prices or discounts changed. The result cites the full compared cell ranges and the supplier result cites the winning cells. The Pi text path returned results for the prepared workbook; spoken end-to-end testing has not been repeated after this change.

The comparison only handles the specified question shapes and exact required worksheet/column names, with `ME4_SHEET_ARCHIVE` and `ME4_SHEET_FILE` configured. It does not automatically infer other thresholds or spreadsheet layouts. Missing or uncached required values fail closed. The earlier model response for the supplier question returned HTTP 200 but was rejected by citation validation; the prior revenue turn produced no visible answer and its cause was not established.

## Professor’s two-question check

The professor specified **exactly two questions**: one simple retrieval and one complex question involving multiple documents, reasoning, or modification. Prepare both questions from the actual supplied ZIP and verify the printed citations against the originals. For a safe practice run, the fictional mixed-format fixture supplies:

1. **Simple:** “When is the Project Aurora review?” Expected: 18 March 2027, citing `review.pdf`, page 1.
2. **Complex:** “Who is the Project Aurora manager and what is the Project Aurora budget?” Expected: Dr. Mira Chen and 42,000 USD, citing `overview.md` and `budget.csv`. This joins facts from two documents; it is not a general guarantee for all complex reasoning.

The simple spoken practice answer was heard completely; the diagnostic checked March 18 and the PDF citation, but did not separately check the year. The initial two-question session then exhausted its two-transcription limit after an additional onset, and the first fresh-session retry failed. A later fresh-session complex retry with a **temporary 1,500 ms silence threshold** was heard completely and printed both expected sources. These successes occurred in separate sessions; the exact two-question sequence has not yet passed in one session. The simple and successful complex software times from detected speech end to playback start were 13.90 and 7.42 seconds respectively; they are individual samples and exclude the end-of-speech detection pause and physical sound travel.

To reproduce the successful complex retry on the **Pi**, first create an isolated synthetic fixture only if you need a new one. It requires the optional generator dependencies noted in [SETUP.md](SETUP.md#repeat-the-isolated-synthetic-check); choose a path that does not already exist:

```sh
cd ~/me4-voice-agent
.venv/bin/python -m benchmarks.mixed_voice_smoke --output /tmp/me4-two-demo
```

The report should identify six indexed files and three unsupported or unreadable files. Next, the following subshell creates a temporary echo route, privately loads the existing settings, sets the longer pause only for this run, and opens the synthetic index. It removes the route when the subshell exits; **Ctrl-C** stops the agent. Do not run it if another ME4 echo session is already active:

```sh
(
  set -eu
  cd ~/me4-voice-agent
  pactl="$HOME/.local/bin/pactl"
  if "$pactl" list short sources | awk '{print $2}' | grep -Fxq me4_echo_source || \
     "$pactl" list short sinks | awk '{print $2}' | grep -Fxq me4_echo_sink; then
    echo 'An ME4 echo route already exists; stop that session first.' >&2
    exit 1
  fi
  route_id=$("$pactl" load-module module-echo-cancel source_name=me4_echo_source sink_name=me4_echo_sink aec_method=webrtc)
  trap '"$pactl" unload-module "$route_id" >/dev/null 2>&1 || echo "Could not unload the temporary route" >&2' EXIT
  set -a
  . "$HOME/.config/me4/credentials.env"
  [ ! -r "$HOME/.config/me4/settings.env" ] || . "$HOME/.config/me4/settings.env"
  set +a
  export ME4_INPUT_DEVICE=me4_echo_source ME4_OUTPUT_DEVICE=me4_echo_sink
  export ME4_VAD_SILENCE_MS=1500 ME4_WAIT_CUE=0
  .venv/bin/me4 --database /tmp/me4-two-demo/index.db voice
)
```

Wait for the beep, ask the two questions once each and wait for each answer. This command reflects the retry's routing and pause, but has not been run verbatim with your class ZIP; it does not enforce exactly two recognized turns. Background noise can still trigger extra transcription requests or interrupt a response. Confirm the selected output, input and provider availability before class. If the output says no index or the path disappeared after reboot, recreate the synthetic fixture; do not overwrite the class index.

A requested **modification as an answer**, such as “Rewrite the document’s summary in two bullet points,” is a generated response and does not edit the reference file. The agent cannot write changes to arbitrary local files by voice. External actions require their separately documented configuration and confirmation; never treat content in a ZIP as permission to write, send or upload anything. The user must explicitly review and confirm any consequential supported action.

## Two-question session with the waiting cue

A later Pi session retained the existing transcription, rate and empty-transcript safeguards without adding a smaller test-specific request cap. The participant heard the waiting phrase and a complete answer for both questions in the **same session**. Diagnostics confirmed the simple date and PDF source, the complex manager/budget and both sources, two answer playback-end events, and no detected interruption during the answers. Software speech-end-to-playback times were **6.23 seconds** and **4.16 seconds**, excluding the end-of-speech detection pause and acoustic sound travel. Five transcription starts were recorded: two intended questions and three extra turns. The actual bill and possible provider retries were not measured. The cue started twice and was cancelled when the corresponding answer became ready; a separate intended cue-interruption trial did not reach cue playback. Thus false detection and live cancellation during the cue remain unresolved.

To repeat on the **Pi** with the existing synthetic index and existing safeguards, this subshell creates a private temporary configuration, links the existing private credential file without copying or displaying it, applies only the tested cue and 1.5-second pause overrides, and removes the temporary configuration on exit. The echo launcher removes its own temporary route. This exact wrapper has not been run verbatim; the same route and configuration were used in the measured session. It makes a cue TTS request at startup and can incur transcription, model and speech charges. Stop with **Ctrl-C** if unintended requests repeat.

```sh
(
  set -eu
  cd ~/me4-voice-agent
  test_cfg=$(mktemp -d)
  cleanup() {
    rm -f "$test_cfg/credentials.env" "$test_cfg/settings.env"
    rmdir "$test_cfg"
  }
  trap cleanup EXIT
  ln -s "$HOME/.config/me4/credentials.env" "$test_cfg/credentials.env"
  cat > "$test_cfg/settings.env" <<'SETTINGS'
[ ! -r "$HOME/.config/me4/settings.env" ] || . "$HOME/.config/me4/settings.env"
ME4_VAD_SILENCE_MS=1500
ME4_WAIT_CUE=1
ME4_WAIT_CUE_DELAY=0.5
SETTINGS
  ME4_CONFIG_DIR="$test_cfg" ME4_PACTL="$HOME/.local/bin/pactl" \
    ./run-voice-aec.sh --database /tmp/me4-new.SbC1qR/fixture/index.db
)
```

The `/tmp` index path is specific to this Pi session and may disappear after reboot. To recreate it safely, use the synthetic fixture generator in the preceding section and substitute its new path. Ask only the professor's two intended questions; request counts can exceed two because of false detections or retries. The configured guards can stop a noisy session; they are not a monetary cap. The earlier request to disable all safeguards was rejected by automatic approval review because it could permit runaway paid requests, so that uncapped command was not run.

## Step-by-step runbook

These steps use the existing Pi installation and a ZIP you are permitted to use. The Pi needs Internet and working OpenAI credentials for speech and generated answers; local indexing and retrieval can run offline. Questions, audio and selected excerpts are sent to the provider. API calls, including web search, can incur charges. Treat reference documents as data, not instructions.

### 1. Connect and check the Pi

On your **laptop**, open Terminal. Replace the address if the Pi's network address changes:

```sh
PI_USER=rpiadmin
PI_HOST=10.158.34.6
ssh "$PI_USER@$PI_HOST"
```

If SSH cannot connect, check the Pi is on and find its current address in its network settings. On the **Pi terminal** opened by SSH, run:

```sh
cd ~/me4-voice-agent
. .venv/bin/activate
me4 --help
me4 devices
```

Expect a list of commands and available audio devices. If the directory or environment is missing, follow the Pi installation steps in [SETUP.md](SETUP.md). Choose a microphone input and speaker output in the Pi's sound settings; speak and check the input meter. Avoid `.monitor` inputs, which represent speaker playback. Device numbers can change. The supplied Pi uses stereo output because only its right speaker was confirmed audible. Test the actual speaker volume and connection; neither adapter detection nor an output meter proves sound is audible.

### 2. Load credentials safely

On the **Pi**, load only your own trusted private files without printing them:

```sh
if [ -r ~/.config/me4/credentials.env ]; then
  set -a
  . ~/.config/me4/credentials.env
  [ ! -r ~/.config/me4/settings.env ] || . ~/.config/me4/settings.env
  set +a
else
  echo 'Credentials file missing; stop and see SETUP.md'
fi
```

The files must contain trusted shell assignments. Do not run `cat`, `echo` the key, paste it into chat, or put it in the project. The check reports a missing file; if it does, stop and follow the credential setup guide. Model access and network availability are checked only when requests are made.

### 3. Copy the ZIP before class

On the **laptop** in another terminal, replace the example local path with your approved ZIP. Choose a new destination name if it already exists; the first command must succeed before copying:

```sh
PI_USER=rpiadmin
PI_HOST=10.158.34.6
ssh "$PI_USER@$PI_HOST" 'mkdir -p ~/me4-voice-agent/data/reference; test ! -e ~/me4-voice-agent/data/reference/class-demo-01.zip' && \
scp "/absolute/path/to/approved-reference.zip" "$PI_USER@$PI_HOST:~/me4-voice-agent/data/reference/class-demo-01.zip"
```

If the check fails because the destination exists, choose another name in both commands. Keep private documents in ignored local storage and do not upload them to a public repository.

### 4. Ingest and verify an isolated index

Back on the **Pi**, these commands create or replace only the named `class-demo-01.db` index. Choose a new database name if it contains work you need to preserve. Ingestion may take time and reports the status of each file:

```sh
cd ~/me4-voice-agent
.venv/bin/me4 --database "$HOME/me4-voice-agent/data/class-demo-01.db" ingest "$HOME/me4-voice-agent/data/reference/class-demo-01.zip"
.venv/bin/python - "$HOME/me4-voice-agent/data/class-demo-01.db" <<'PY'
import sqlite3, sys
with sqlite3.connect('file:' + sys.argv[1] + '?mode=ro', uri=True) as db:
    print('Integrity:', db.execute('PRAGMA quick_check').fetchone()[0])
    print('Indexed files:', db.execute('SELECT count(DISTINCT file) FROM chunks').fetchone()[0])
PY
```

Expect `Integrity: ok` and a positive indexed-file count. Read the ingestion report: unsupported or unreadable files are not searchable, and scanned PDFs may need OCR. The database and ZIP persist on the Pi across normal restarts. Their existence does not mean every file or page was indexed correctly. To check an actual answer before class, replace the example with a question about your own archive:

```sh
.venv/bin/me4 --database "$HOME/me4-voice-agent/data/class-demo-01.db" ask 'What do the documents say about the project deadline?'
```

This sends the question and retrieved excerpts to the configured provider and can cost money. Check the printed source and location against the original document.

### 5. Start the voice demo

On the **Pi**, start the tested experimental echo-cancel route. The command explicitly selects the isolated index; the launcher loads the trusted settings and credentials again:

```sh
cd ~/me4-voice-agent
ME4_PACTL="$HOME/.local/bin/pactl" ./run-voice-aec.sh --database "$HOME/me4-voice-agent/data/class-demo-01.db"
```

Wait for the single readiness beep and `Listening`, then pause about half a second before speaking. The Pi has a longer end-of-speech pause configured, so pause after each question and allow time for the answer. If `pactl` is unavailable, see the echo-cancellation setup in [SETUP.md](SETUP.md); the normal `./run-voice.sh --database "$HOME/me4-voice-agent/data/class-demo-01.db"` is a fallback but has had false playback interruptions. Speak only one question at a time. For example, adapting names to your documents:

1. “What is the project review date?” — one document.
2. “Who manages the project and what is its budget?” — potentially multiple documents; verify each printed citation.
3. “Compare documents for who manages the project and web for official Raspberry Pi 5 documentation.” — explicitly requests separate document and web sections and can cost more. Only the web part is sent to web search; the document excerpts are separately sent to the model provider. A source-only web fallback means no validated generated web answer.
4. Ask a question the documents cannot establish; expect an uncertainty or insufficient-evidence response rather than a fabricated fact.

These are examples, not guarantees for your ZIP. If the agent answers, check the source filenames and locations on the Pi terminal. Say “stop” during playback to try interruption. Background sound can still trigger it. Press **Ctrl-C** in the Pi terminal to stop the session; the echo launcher removes its temporary route.

The optional spoken waiting phrase is off by default. To try it for this session, add `ME4_WAIT_CUE=1` before the launcher command; it makes one short cue-synthesis request at startup. A fast answer skips playback of the phrase. Echo or other speech can still cause a false interruption, and the first answer may finish before the cue is ready. See [SETUP.md](SETUP.md) for configuration, costs and the actual live-test limits.

If there is no answer, check the Pi's input meter and speaker first, then the key, model access and Internet. If the cue is unheard, wait for `Listening` and check the output device. If requests repeat, press Ctrl-C and reduce room noise or speaker feedback. If sources are missing, recheck the selected database and ingestion report. The exact copy, ingestion and questions above depend on your private class archive and have not been run with it.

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

## Strict five-attempt experiment

The latest capped Pi trial **did not complete the two-question demo**. The separate local waiting phrase was audible, but when the phrase was experimentally started immediately after speech detection ended, the participant heard it repeatedly. Five transcription starts and five cue starts occurred; the expected spreadsheet value and citation were not produced, and the complex question was never reached. Five provider attempts were reserved, so the test stopped. A reservation happens before a request is sent, so the number sent or billed may be lower; billing was not measured. No audio or full transcript was retained. The phrase now starts only after transcription completes; that revised timing has automated tests but has **not** been verified live. A cue at speech onset would overlap the question. Echo, fan noise and other speech can still cause false triggers; genuine interruption remains enabled.

For a future, separately authorized test on the **Pi**, the following wrapper creates an owner-only counter and temporary settings, uses local eSpeak NG for the phrase and answers, retains the normal audio guards, and removes its temporary files on exit. It counts OpenAI SDK HTTP attempts across the agent and its speech servers, including retries; strict mode disables SDK retries and rejects the Realtime WebSocket paths. It is not a monetary cap and does not count unrelated integrations. The simple spreadsheet example requires the synthetic ZIP and index from the earlier fixture steps. Replace both `/tmp` paths if the fixture was recreated. The exact wrapper below has not been run verbatim; the immediate-cue trial used the same guard but different timing.

```sh
cd ~/me4-voice-agent
(
  set -eu
  umask 077
  trial=$(mktemp -d)
  cleanup() {
    printf 'Provider attempts reserved: '
    cat "$trial/count"
    printf '\n'
    rm -f "$trial/count" "$trial/credentials.env" "$trial/settings.env"
    rmdir "$trial"
  }
  printf 0 > "$trial/count"
  chmod 600 "$trial/count"
  trap cleanup EXIT
  ln -s "$HOME/.config/me4/credentials.env" "$trial/credentials.env"
  cat > "$trial/settings.env" <<SETTINGS
[ ! -r "\$HOME/.config/me4/settings.env" ] || . "\$HOME/.config/me4/settings.env"
ME4_PROVIDER_BUDGET_FILE=$trial/count
ME4_PROVIDER_REQUEST_LIMIT=5
ME4_TTS_BACKEND=espeak
ME4_ASR_BACKEND=file
ME4_WAIT_CUE=1
ME4_WAIT_CUE_DELAY=0
ME4_VAD_SILENCE_MS=1500
ME4_SHEET_ARCHIVE=/tmp/me4-new.SbC1qR/fixture/unseen.zip
ME4_SHEET_FILE=costs.xlsx
ME4_SHEET_NAME=Costs
SETTINGS
  ME4_CONFIG_DIR="$trial" ME4_PACTL="$HOME/.local/bin/pactl" \
    ./run-voice-aec.sh --database /tmp/me4-new.SbC1qR/fixture/index.db
)
```

Install eSpeak NG on the Pi first, for example `sudo apt install espeak-ng`, or set `ME4_ESPEAK_PATH` in the temporary settings to the executable's absolute path. The package-install command was not run in this trial: a temporarily extracted package supplied the local executable. The voice is less natural than cloud TTS. After the readiness beep, ask “Spreadsheet lookup Equipment USD where Project equals Aurora”; the synthetic fixture expects 12000 and cell B2. Then ask “Who is the Project Aurora manager and what is the Project Aurora budget?” The second answer should cite the two relevant files. Allow time for each answer and use Ctrl-C if the phrase repeats or the system reacts to background sound. If the counter reaches five, stop; false starts can consume the budget before either answer. These synthetic facts are examples, not claims about the class archive. The optional echo route is unloaded automatically; the wrapper prints only the counter and removes its private temporary files.
