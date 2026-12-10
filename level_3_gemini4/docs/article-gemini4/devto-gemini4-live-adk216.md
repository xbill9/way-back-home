---
title: "Do I Need a Monkey Patch for Gemini 4 Live?"
published: false
series: ADK
description: "On ADK 2.16.0, yes: Gemini 4 Live drops every camera frame stock ADK sends it, and the scanner scores 0 of 10 with no error anywhere. ADK 2.16.1 carries the fix, and the first scan needed one more."
tags: python, googleadk, gemini, geminilive
cover_image: https://raw.githubusercontent.com/xbill9/way-back-home/main/level_3_gemini4/docs/article-gemini4/devto-cover.d81e006d.jpg
---

On ADK 2.16.0, yes. Stock ADK 2.16.0 sends Gemini 4 Live its camera frames in a field the model drops without an error, so the scanner connects, greets the user, calls the tool once per scan and gets 0 of 10 right. A short monkey patch brings it to 10/10. ADK 2.16.1, tagged on GitHub on 2026-12-09, carries the same fix, and the patch steps aside on it.

This article covers what changed in the ADK biometric scanner demo between Gemini 3.1 Flash Live on ADK 2.6.3 and Gemini 4 Live on ADK 2.16.0: the gotchas, the features, the patch, and a fix for the first scan of a session, which a real browser misread. Every measurement here was taken on 2026-12-10 on google-genai 3.9.0 and FastAPI 0.167.0, against the real Live API, with the same backend, the same five hand images and the same scoring script.

```console
git clone https://github.com/xbill9/way-back-home
cd way-back-home/level_3_gemini4
```

---

#### What Does This Agent Do?

A browser streams webcam frames over one WebSocket to a FastAPI backend, which forwards them through the Agent Development Kit (ADK) to a Gemini Live model. The user holds up some fingers and says "scan". The model counts them, calls `report_digit(count)`, and says the count out loud.

The previous article in this series moved the same agent onto ADK 2.6.3 and Gemini 3.1 Flash Live and deleted a 187-line monkey patch on the way. This one moves it to Gemini 4 Live on ADK 2.16.0, and a monkey patch comes back, one short module this time.

---

#### At This Point You Should Have…

- Python 3.11 or newer, installed into the active interpreter
- A Gemini API key with Live API access in `~/gemini.key`
- Node.js for the frontend build (`make frontend`)

Dependencies install through one script, which takes the latest release of every package and lifts ADK's cap on websockets:

```console
./scripts/install_deps.sh --dev
```

---

#### Which Live Models Are There Now?

The Live API model list has twelve entries on this key:

```plaintext
models/gemini-2.5-flash-native-audio-latest          Gemini 2.5 Flash Native Audio Latest  in=131072 out=8192
models/gemini-2.5-flash-native-audio-preview-09-2025 Gemini 2.5 Flash Native Audio Preview 09-2025  in=131072 out=8192
models/gemini-2.5-flash-native-audio-preview-12-2025 Gemini 2.5 Flash Native Audio Preview 12-2025  in=131072 out=8192
models/gemini-3.1-flash-live-preview                 Gemini 3.1 Flash Live Preview  in=131072 out=65536
models/gemini-3.5-live-translate-preview             Gemini 3.5 Live Translate Preview  in=16384 out=32768
models/gemini-3.5-transcribe-live                    Gemini 3.5 Transcribe Live  in=131072 out=65536
models/gemini-3.8-live                               Gemini 3.8 Live  in=131072 out=65536
models/gemini-3.8-live-extended-thinking             Gemini 3.8 Live Extended Thinking  in=131072 out=65536
models/gemini-4-live                                 Gemini 4 Live  in=131072 out=65536
models/gemini-4-live-translate                       Gemini 4 Live Translate  in=16384 out=32768
models/gemini-robotics-er-2-streaming-preview        Gemini Robotics-ER 2 Streaming Preview  in=131072 out=65536
models/gemini-transcribe-live-1                      Gemini Transcribe Live 1  in=32768 out=8192
```

The AI Studio model page describes the newest one this way: "Gemini 4 Live replaces both Gemini 3.8 Live and Gemini 3.8 Live Extended Thinking with a single gemini-4-live endpoint." Gemini 4 Live and Gemini 3.1 Flash Live list the same token limits, 131072 in and 65536 out.

---

#### 🔎 Tip: google-genai 3.x Lists No Live Models by Default

ADK 2.16.0 requires `google-genai>=2.34,<4`, so the upgrade pulls in google-genai 3.9.0. Its `Client` defaults to API version `v1`, and the `v1` model list has no Live models in it:

```plaintext
default client api_version: v1
default client models.list(): 29 models, 0 with 'live' in the name

v1beta client, supported_actions containing bidiGenerateContent: 12
```

Ask for `v1beta` when listing models:

```python
client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
```

ADK's own Live connection picks its API version itself, so sessions keep working. Only scripts that list models are affected.

---

#### Step 1 — Swap the Model and Upgrade ADK

`requirements.txt` lists package names with no versions, and `install_deps.sh` installs them with `--upgrade`, so every install takes the latest release and none can move a package backwards. On 2026-12-10 that was:

```plaintext
google-adk==2.16.0
google-genai==3.9.0
fastapi==0.167.0
uvicorn==0.56.0
websockets==17.4
```

ADK 2.16.0 still declares `websockets>=15.0.1,<16`, so `overrides.txt` keeps lifting that cap. google-genai 3.9.0 allows websockets below 18, so ADK is the only package with a cap below the installed version. google-genai 3.9.0 also depends on `httpx2`.

The offline suite and the deprecation check both pass:

```console
$ python3 -m pytest -q
77 passed, 13 warnings, 15 subtests passed in 1.10s
$ python3 -W error::DeprecationWarning -m pytest -q -p no:langsmith_plugin -p no:asyncio
77 passed, 15 subtests passed in 1.43s
```

The two `-p no:` flags switch off globally installed pytest plugins this project does not use, which raise deprecation warnings of their own. The suites stub `run_live()`, so they say nothing about what the model receives. The next step is where that shows.

---

#### Step 2 — Run It Without a Patch

The scoring script drives the real endpoint with five hand images and a text "scan", then compares every `report_digit` call with the known count. Ten scans with stock ADK 2.16.0:

```console
$ ADK_PATCHES=0 make run   # in one terminal
$ python3 scripts/scan_accuracy.py --rounds 2
  custom              digit 1: WRONG    reported=0 latency=0.34s  speech=""
  custom              digit 2: WRONG    reported=0 latency=0.33s  speech=""
  custom              digit 3: WRONG    reported=0 latency=0.31s  speech=""
  ...
custom               0/10 ..........   0.34s  0.44s   129.4kb    7.4kb  10 wrong
```

No correct answers in ten. The session connects, the model greets the user and calls the tool once per scan. Nine of the ten calls report zero fingers and come with no spoken reply; the tenth says "Three digits." to a two-finger hand. Nothing in the server log is an error.

---

#### Step 3 — Trace What the Model Receives

`biometric_agent/wire_trace.py` records every message google-genai sends to and receives from the Live socket when `WIRE_TRACE=<file>` is set, including which field each frame travels in, a hash of each JPEG, and the per-modality token counts the model reports. `scripts/wire_timeline.py` turns that file into a timeline, naming the hand in each frame. The stock run:

```plaintext
    9.72  out  SCAN #1 via client_content turn_complete=True; frames since last scan: 1 1 1 1 1
   10.04  in   TOOL report_digit({"count": 0})  (IMAGE tokens in the last usage report: 0)
   18.72  out  SCAN #2 via client_content turn_complete=True; frames since last scan: 1 1 1 1 2 2 2 2 2
   19.04  in   TOOL report_digit({"count": 0})  (IMAGE tokens in the last usage report: 0)
   27.71  out  SCAN #3 via client_content turn_complete=True; frames since last scan: 2 2 2 2 3 3 3 3 3
   28.02  in   TOOL report_digit({"count": 0})  (IMAGE tokens in the last usage report: 0)
```

Both runs send the same 90 frames. What differs is the field they travel in and what the model counts at the end of the session:

| | Stock ADK 2.16.0 | Patched |
|---|---|---|
| Field carrying the frames | `realtime_input.mediaChunks` | `realtime_input.video` |
| Field carrying "scan" | `client_content`, `turn_complete=True` | `realtime_input.text` |
| Prompt tokens at the end | 1,351 (text 934, audio 59) | 3,764 (text 1,128, audio 286, image 1,645) |
| Correct counts | 0/10 | 10/10 |

The stock session reports zero image tokens. Gemini 4 Live accepts frames in `mediaChunks` and never puts them in front of the model. To separate the two differences, `wire_trace.py` can rewrite one field in flight (`WIRE_FORCE_VIDEO`, `WIRE_FORCE_TEXT`), with everything else left as it was:

| Frames sent as | "scan" sent as | ADK | Correct |
|---|---|---|---|
| `mediaChunks` | `client_content` | stock | 0/10, 10 wrong |
| **`video`** | `client_content` | stock | **10/10** |
| `mediaChunks` | `realtime_input.text` | stock | 0/10, 3 wrong, 7 with no count |
| `video` | `realtime_input.text` | stock | 10/10 |
| `mediaChunks` | `realtime_input.text` | patched | 1/10, 8 wrong, 1 with no count |

The frame field decides it in both directions: moving the frames to `video` fixes stock ADK, and moving them back to the old field breaks the patched one. With no image in context the model fills the gap differently each time. Stock ADK reported zero fingers on nine scans of ten and said nothing on those nine. With only the text moved, it called the tool on three scans, all wrong, two of them answered in Tamil and Telugu, and on the other seven said a line such as "scanning." or "inadequate lighting." with no count. The patched session with its frames forced back reported five fingers on every call and said "five digits." on nine scans, right only for the five-finger hand.

---

#### Why Stock ADK Drives Gemini 4 Live as a Legacy Model

ADK chooses its Live wire protocol from the model's name. The check's logic is identical in 2.6.3 and 2.16.0:

```python
# google/adk/utils/model_name_utils.py, _is_gemini_3_x_live()
model_name = extract_model_name(model_string)
return (
    model_name.startswith('gemini-3.')
    and '-live' in model_name
    and not is_gemini_3_5_live_translate(model_string)
)
```

Every current Live model through it, on ADK 2.16.0 with no patch:

```plaintext
model                                  _is_gemini_3_x_live  LLMRegistry.resolve
gemini-2.5-flash-native-audio-latest   False                ok
gemini-3.1-flash-live-preview          True                 ok
gemini-3.5-live-translate-preview      False                ok
gemini-3.8-live                        True                 ok
gemini-3.8-live-extended-thinking      True                 ok
gemini-4-live                          False                ok
models/gemini-4-live                   False                ValueError: Model models/gemini-4-live not found.
gemini-4-live-translate                False                ok
```

ADK's support ends at 3.8. Two places read the result:

- `models/gemini_llm_connection.py` sends images through the old `media` field instead of `video`, sends single-part text as a `client_content` turn instead of realtime text, holds tool calls until `turn_complete`, and collects input transcription as partial pieces.
- `flows/llm_flows/basic.py` removes `enable_affective_dialog` and `proactivity` from the connect config for 3.x models only. Gemini 4 Live refuses `proactive_audio=False` at setup, so a `RunConfig` that sets it ends every session.

The registry line is a separate trap. ADK matches `gemini-.*`, so `models/gemini-4-live` with its prefix fails to resolve. Pass a `Gemini(model="models/gemini-4-live")` instance to the agent instead of the string.

---

#### Step 4 — The Patch

Both call sites look the check up through the module at call time, so rebinding one attribute fixes both. The whole patch lives in `backend/app/biometric_agent/adk_patches.py`:

```python
from google.adk.utils import model_name_utils

# Absent on ADK releases that rename it (7edd10e514 on main).
_ORIGINAL_IS_GEMINI_3_X_LIVE = getattr(model_name_utils, "_is_gemini_3_x_live", None)


def _is_gemini_3_x_or_later_live(model_string: str | None) -> bool:
    if _ORIGINAL_IS_GEMINI_3_X_LIVE(model_string):
        return True
    if not model_string:
        return False
    name = model_name_utils.extract_model_name(model_string)
    return name.startswith("gemini-4") and "-live" in name and "translate" not in name


def needed() -> bool:
    return (
        _ORIGINAL_IS_GEMINI_3_X_LIVE is not None
        and not _ORIGINAL_IS_GEMINI_3_X_LIVE("gemini-4-live")
    )


def apply() -> None:
    if os.getenv("ADK_PATCHES", "1").strip() == "0" or not needed():
        return
    if model_name_utils._is_gemini_3_x_live is not _is_gemini_3_x_or_later_live:
        model_name_utils._is_gemini_3_x_live = _is_gemini_3_x_or_later_live


apply()
```

`live_models.py` imports it, so `make run`, `make adk` and `make testadk` all get it before ADK builds a connection. Live Translate models keep ADK's own handling, because `gemini-4-live-translate` has not been tested here. `ADK_PATCHES=0` exists only to measure what the patch changes.

The same ten scans with the patch on:

```plaintext
custom               10/10 ##########   0.66s  0.78s   129.4kb   30.0kb  clean
```

Ten out of ten, one tool call per scan, every confirmation spoken, and a median of 0.64 s from "scan" to `report_digit`.

---

#### 🔎 Tip: ADK 2.16.1 Carries the Fix

The upstream report is google/adk-python issue #8494, closed on 2026-12-07. The fix landed on main as `416c5e03fc` on 2026-12-04, and ADK v2.16.1, tagged on GitHub on 2026-12-09, carries it as `3e4a6a732b`. On 2.16.1 the check keeps its old name and accepts any Gemini 3.0-or-later Live name except Live Translate. At the time of writing 2.16.0 is still the newest release on PyPI.

v2.16.1 installed from its tag, beside the PyPI release:

```plaintext
google-adk 2.16.1
gemini-4-live True
models/gemini-4-live True
gemini-3.1-flash-live-preview True
gemini-4-live-translate False
adk_patches.needed(): False | check left as ADK shipped it: True
LLMRegistry.resolve(models/gemini-4-live): ValueError Model models/gemini-4-live not found.
```

The patch sees that ADK's own check already accepts `gemini-4-live` and leaves it alone. The registry still rejects the prefixed name, so keep passing a `Gemini` instance. Main has since renamed the check to `_is_gemini_3_or_newer_live()` (`7edd10e514`); there the old name is missing, and the patch steps aside on that condition too.

The same backend on 2.16.1 with `ADK_PATCHES=0`, over two ten-scan sessions:

```plaintext
custom               10/10 ##########   0.66s  0.84s   129.4kb   33.2kb  clean
custom               10/10 ##########   0.66s  0.69s   129.4kb   32.2kb  clean
```

Twenty of twenty, frames in `video`, and 1,645 image tokens in context in each session. Once 2.16.1 is on PyPI, the patch module can be deleted.

---

#### Step 5 — Keep One Tool Call per Scan

Gemini 4 Live calls the tool again on its own result when the result is allowed to start a new turn. Ten scans with tools declared `BLOCKING`:

```plaintext
calls per scan: [1, 2, 3, 2, 3, 3, 3, 2, 3, 3]
custom               10/10 ##########   0.66s  0.71s   129.4kb   40.7kb  clean
```

Every count is right, but 25 calls for 10 scans means the spoken confirmation waits behind the repeats. The fix has two halves that only work together:

- **The tool result is `SILENT`.** It goes into context without starting a new turn, so the model has nothing to re-call from.
- **The backend asks for the spoken confirmation on the first call.** A `SILENT` result on its own produces a scanner that detects digits and says nothing.

In ADK 2.16.0, setting `response_scheduling` on a tool also declares it `NON_BLOCKING`:

```python
# google/adk/flows/llm_flows/tools/_agent_tools.py
elif tool.behavior is not None:
    declaration.behavior = tool.behavior
elif tool.response_scheduling is not None:
    declaration.behavior = types.Behavior.NON_BLOCKING
```

So the default here is `NON_BLOCKING` plus `SILENT`, with ten calls for ten scans.

---

#### What Gemini 4 Live Accepts and Refuses

Each setting below opens one session directly through google-genai 3.9.0 on `v1beta`, sends one short text turn and records the first reply or the close code. Both models run the same list:

| Setting | Gemini 3.1 Flash Live | Gemini 4 Live |
|---|---|---|
| `AUDIO` response modality | ✅ | ✅ |
| `TEXT` response modality | ❌ 1007 | ❌ 1007 |
| `proactive_audio=False` | ✅ | ❌ 1007 |
| `proactive_audio=True` | ✅ | ✅ |
| `enable_affective_dialog=True` | ❌ 1007 | ❌ 1007 |
| `thinking_level` `MINIMAL` / `HIGH` | ✅ | ✅ |
| Tool, `BLOCKING` or `NON_BLOCKING` | ✅ | ✅ |
| `MINIMAL` + tool response `SILENT` | ✅ | ✅ |
| `HIGH` + tool response `SILENT` | ✅ | ❌ 1007 |
| Voice `Charon` | ✅ | ✅ |

The refusals, verbatim:

```plaintext
REFUSED: 1007 None. The requested combination of response modalities (TEXT) is not supported by the model.
REFUSED: 1007 None. Explicitly disabling proactive audio is not supported for this model.
REFUSED: 1007 None. Affective dialog is not supported for this model.
REFUSED: 1007 None. Function response scheduling is not supported for this model.
```

Proactive audio is the hard break. Gemini 4 Live keeps it permanently on, and an explicit `proactive_audio=False` closes the session. Both models refuse `TEXT` output and affective dialog. Read the output transcript when you need the words, since it carries the same text as the audio.

The script is `scripts/live_config_matrix.py`, and it costs one tiny session per cell.

---

#### 🔎 Tip: Thinking Above MINIMAL Refuses Response Scheduling

Gemini 4 Live takes `thinking_level` `MINIMAL`, `LOW`, `MEDIUM` or `HIGH`. The capabilities guide states the limit for the deeper levels: "In LOW/MEDIUM/HIGH mode: NON_BLOCKING only; scheduling is not supported."

The last refusal in the table is that limit: `HIGH` thinking with a `SILENT` tool response closes the session with a 1007. With the `SILENT` default from Step 5, `THINKING_LEVEL=HIGH` would end every session, so the agent checks the level before building its tools. Above `MINIMAL`, it declares them `NON_BLOCKING` and sets no scheduling:

```python
if thinks_deeply(model_id):
    for tool in tools:
        tool.behavior = types.Behavior.NON_BLOCKING
    return tools
```

With that, `HIGH` works and costs time:

```plaintext
  custom              digit 1: OK       reported=1 latency=2.43s  speech="let me scan that gesture."
  custom              digit 2: OK       reported=2 latency=1.85s  speech="scanning the next gesture. two digits."
  custom              digit 3: OK       reported=3 latency=1.73s  speech="checking this gesture now. checking this ges"
custom               5/5 ##########   2.28s  2.52s   129.4kb   74.5kb  clean
```

Every count is right, and the median detection time rises from 0.64 s to 2.28 s. Every reply opens with a filler line, and three of the five ("let me scan that gesture.", "checking this gesture now.", "evaluating this hand position.") never reach the count. The guide also says to check `server_content.interaction_status` at these levels, and ADK drops that field when it rebuilds server messages. This demo stays on `MINIMAL`.

---

#### Step 6 — Fix the First Scan

The scoring script holds each hand for four seconds before it says "scan". A person poses and speaks within a second, and in Chrome the first scan of a session read wrong. Two separate properties of Gemini 4 Live caused it.

**A frame sent just before the question is missed.** The scan is answered from frames the model has already taken in. With "scan" sent a fixed time after the new hand's first frame, one session of ten scans per gap:

| Frame to "scan" | Correct | Misses |
|---|---|---|
| 0.05 s | 2/10 | 6 reported the previous hand, 1 another count, 1 gave no count |
| 0.2 s | 10/10 | — |
| 0.4 s | 10/10 | — |
| 0.7 s | 10/10 | — |
| 1.0 s | 10/10 | — |

The browser sent its scan before its own frames. On the wake word, `useGeminiSocket.js` grabbed two fresh frames and sent the text in the same tick, but `canvas.toBlob()` is asynchronous, so the trace shows "scan" arriving 6 to 184 ms ahead of both frames. Of the eleven scans after a pose change in that session, three were right and eight named a hand shown earlier, six of them the one just before. The client now waits until both frames are on the socket, then `SCAN_SETTLE_MS` (500 ms) more:

```javascript
await captureBurstRef.current?.();
await new Promise((r) => setTimeout(r, SCAN_SETTLE_MS));
```

Over a real network, 0.2 s is too short. On Cloud Run, with one finger held 12 s and then four new hands per session, twelve sessions per gap:

```console
$ python3 scripts/scan_accuracy.py --url wss://... --prime 1:12 --digits 4,2,5,3 --hold 7 --stimulus-delay 0.2 --sessions 12
first scan of a session: 12/12 correct (0 reported the primed pose); later scans: 33/36
$ python3 scripts/scan_accuracy.py --url wss://... --prime 1:12 --digits 4,2,5,3 --hold 7 --stimulus-delay 0.5 --sessions 12
first scan of a session: 12/12 correct (0 reported the primed pose); later scans: 36/36
```

Two of the three misses at 0.2 s reported the hand before, and the third made no tool call and said "two digits.", the hand before, out loud. At 0.5 s every scan was correct, so the wait stays at 500 ms.

**The first scan leans towards a hand held for a long time.** The scoring script's `--prime 1:12` shows one finger for 12 s with no scan, then a new hand and the session's first scan. With the plain word "scan", twelve sessions per gap:

```console
$ python3 scripts/scan_accuracy.py --prime 1:12 --digits 4,2 --hold 7 --stimulus-delay 0.5 --sessions 12
first scan of a session: 7/12 correct (5 reported the primed pose); later scans: 12/12
$ python3 scripts/scan_accuracy.py --prime 1:12 --digits 4,2 --hold 7 --stimulus-delay 2.0 --sessions 12
first scan of a session: 11/12 correct (1 reported the primed pose); later scans: 12/12
```

Two full seconds of the new hand did not remove it, so this one is separate from timing. Every miss named the held hand, and no later scan missed. The backend now replaces the bare word with an instruction that names the frame to count:

```python
SCAN_STIMULUS = os.getenv(
    "SCAN_STIMULUS", "Scan now: count the fingers on the hand in the newest frame."
).strip()
```

Thirty-six sessions with that wording, set up the same way:

```plaintext
first scan of a session: 36/36 correct (0 reported the primed pose); later scans: 36/36
```

Thirty-six of thirty-six first scans against eighteen of twenty-four, a two-sided Fisher p of 0.0027. `SCAN_STIMULUS=` with an empty value restores the bare word.

The wording is English whatever language the session speaks, and the model still answers in the session's language. Picked with `--lang`, the same value the UI's language menu sends:

```console
$ python3 scripts/scan_accuracy.py --lang es-ES --rounds 2
  custom              digit 3: OK       reported=3 latency=0.45s  speech="tres dígitos."
custom               10/10 ##########   0.66s  0.74s   129.4kb   33.7kb  clean
$ python3 scripts/scan_accuracy.py --lang es-ES --prime 1:12 --digits 4,2 --hold 7 --stimulus-delay 0.5 --sessions 12
first scan of a session: 12/12 correct (0 reported the primed pose); later scans: 12/12
```

Japanese scored 10/10 in each of three sessions.

---

#### Step 7 — Validate Locally

The final commit, at default settings, against the real endpoint:

```console
$ make run   # in one terminal
$ python3 scripts/scan_accuracy.py --rounds 2
custom               10/10 ##########   0.62s  0.73s   129.4kb   88.1kb  clean
```

Ten correct counts, one tool call per scan, and every confirmation spoken.

---

#### Step 8 — Deploy to Cloud Run

`build.sh` and `deploy.sh` read the project from `~/project_id.txt`, and a `PROJECT_ID` in the environment overrides it. The image builds with Cloud Build, and its install step resolves the latest releases:

```console
$ PROJECT_ID=aisprint-491218 make build
 + fastapi==0.167.0
 + google-adk==2.16.0
 + google-genai==3.9.0
 + uvicorn==0.56.0
 + websockets==17.4
ID                                    CREATE_TIME                DURATION  SOURCE ...
f59613e4-f984-49fa-8fc8-84dba73f15e2  2026-12-10T18:33:12+00:00  50S       gs://aisprint-491218_cloudbuild/source/...
```

The deploy stores the API key in Secret Manager and passes it to the service with `--set-secrets`:

```console
$ PROJECT_ID=aisprint-491218 make deploy
Service [biometric-scout-gemini4] revision [biometric-scout-gemini4-00001-5p2] has been deployed and is serving 100 percent of traffic.
Service URL: https://biometric-scout-gemini4-289270257791.us-central1.run.app
WARNING: deployed with an open WebSocket origin policy.
```

The open origin policy is deliberate for a short-lived demo. Set `ALLOWED_ORIGINS` to the service URL for anything that stays up.

---

#### Step 9 — Validate on Cloud Run

The ten scans, pointed at the deployed service, then six primed sessions in Spanish:

```console
$ python3 scripts/scan_accuracy.py --url wss://biometric-scout-gemini4-289270257791.us-central1.run.app --rounds 2
custom               10/10 ##########   0.72s  1.46s   129.4kb   31.3kb  clean
$ python3 scripts/scan_accuracy.py --url wss://... --lang es-ES --prime 1:12 --digits 4,2,5,3 --hold 7 --stimulus-delay 0.5 --sessions 6
first scan of a session: 5/6 correct (1 reported the primed pose); later scans: 18/18
```

Then the real UI in Chrome, six rounds of four scans. The page's camera was a canvas drawing the same five hand images, and its speech recognizer was a stand-in that hears "scan", so the app's own wake-word, scan-queue and socket code ran unchanged (`scripts/browser_standin.js`). Each round held one finger for 12 s before its first scan, and each target went up 0.7 s before its "scan":

```plaintext
round:shown->reported
1:3->3 1:1->1 1:2->2 1:4->4 2:2->2 2:5->5 2:1->1 2:4->4 3:4->4 3:5->5 3:1->1 3:3->3
4:3->3 4:1->1 4:4->4 4:2->2 5:2->2 5:5->5 5:3->3 5:1->1 6:5->5 6:2->2 6:3->3 6:4->4
```

Twenty-four of twenty-four, one detection per scan, and every first scan correct after the held finger. Three more rounds with Spanish picked in the language menu scored 12 of 12, with the transcript reading "Cinco dígitos." and "Un dígito."

The one miss on Cloud Run was a first scan: in the second Spanish session the model answered "un dígito." for four fingers, the one finger held for 12 s before it. Counting the 0.2 s and 0.5 s sessions above, the newest-frame wording got 29 of 30 scripted first scans right on Cloud Run, so the held-hand miss is now rare: one first scan in thirty.

The service log has 2,513 entries and no errors over all of it. Its nine warnings are 404s for `/config.json`, which the UI's optional progress hook requests once per completed round and this deploy does not ship.

---

#### Step 10 — Tear It Down

The service runs with `--min-instances=1`, so it bills while idle. Delete it and its image when the demo is over:

```console
$ gcloud run services delete biometric-scout-gemini4 --project aisprint-491218 --region us-central1 --quiet
Deleted service [biometric-scout-gemini4].
$ gcloud container images delete gcr.io/aisprint-491218/biometric-scout-gemini4@sha256:40243119... --force-delete-tags --quiet
Deleted [gcr.io/aisprint-491218/biometric-scout-gemini4@sha256:4024311976bc6595e63bd9006bdc36a7c1446363cf3475905c0765dbd63143cf].
```

The Secret Manager secret stays, since other services in the project share it.

---

#### Compare and Contrast

Same backend, same ADK 2.16.0, same ten scans with the plain word "scan" per column:

| | Gemini 3.1 Flash Live | Gemini 4 Live, patched | Gemini 4 Live, stock ADK |
|---|---|---|---|
| Correct counts | 🥇 10/10 | 🥇 10/10 | 0/10 |
| Tool calls for 10 scans | 🥇 10 | 🥇 10 | 10 |
| Median scan to `report_digit` | 0.56 s | 0.64 s | 0.34 s |
| Slowest scan | 0.68 s | 0.78 s | 0.44 s |
| Image tokens at the end | 10,710 | 1,645 | 0 |
| Needs `SILENT` + confirmation prompt | no | yes | yes |
| Needs the ADK patch on 2.16.0 | no | yes | — |

The stock-ADK column answers fastest because it has no image to look at. Gemini 3.1 Flash Live holds 10,710 image tokens for the same 90 frames where Gemini 4 Live holds 1,645.

---

#### So, Which One?

For this demo, Gemini 4 Live with the patch, or on ADK 2.16.1 without it. It matches Gemini 3.1 Flash Live on accuracy and calls, with a median of 0.64 s against 0.56 s, it is the model the documentation now points to, and the pieces it needs (one module, one scheduling rule and one scan wording) are small and isolated.

Gemini 3.1 Flash Live is the choice for a project that cannot carry a patch and cannot wait for 2.16.1 on PyPI: stock ADK 2.16.0 drives it correctly, and it needs no scheduling help to stay at one call per scan.

---

#### What Did Not Change

The three server-side tools, context window compression, Secret Manager for the key and the Cloud Run deployment all came through unchanged. The ADK 2.x rules from the previous article still hold: a plain `Agent`, no hand-appended session events, `auto_create_session=True`, and `user_id`/`session_id` passed to `run_live()`.

---

#### So What Really Changed?

- **The model id** is `models/gemini-4-live`, passed to the agent as a `Gemini` instance because the registry rejects the prefixed name.
- **A short patch** teaches ADK 2.16.0's name check about Gemini 4 Live, which drops frames sent in the old `mediaChunks` field. ADK 2.16.1 does this itself.
- **Tool results are `SILENT`**, paired with a first-call confirmation prompt, to hold one call per scan.
- **Deeper thinking switches the tools to `NON_BLOCKING`** with no scheduling, since the model refuses scheduling above `MINIMAL`.
- **`proactive_audio=False` must never be sent.** Gemini 4 Live refuses it at setup.
- **The scan waits for its frames**, and **asks for the newest frame by name**, which made a wrong first scan rare.
- **Model listing asks for `v1beta`**, because google-genai 3.x defaults to `v1`.
- **Every dependency installs unpinned at its latest release**, with no deprecation warnings from ADK, google-genai, FastAPI, Uvicorn or websockets.

---

#### Summary

The goal of this article was to move a working Gemini Live agent from Gemini 3.1 Flash Live on ADK 2.6.3 to Gemini 4 Live on ADK 2.16.0. The key to the solution was tracing what the model receives, since every offline test passes while stock ADK sends Gemini 4 Live frames it never sees. The results were:

- 🟢 **Gemini 4 Live with the patch scores 10/10** with one tool call per scan, a 0.64 s median and every confirmation spoken.
- ❌ **Stock ADK 2.16.0 scores 0/10 on Gemini 4 Live.** It sends frames in `mediaChunks`, and the model reports zero image tokens for the whole session.
- 🟢 **ADK 2.16.1 carries the fix**: 20/20 with the patch off, and the patch steps aside on its own.
- ❌ **`HIGH` thinking with `SILENT` scheduling is refused at setup** with a 1007, until the tools switch to `NON_BLOCKING` with no scheduling.
- ⚠️ **`HIGH` thinking works but costs 2.28 s median per detection**, and three of five replies were filler with no count.
- ❌ **A frame sent 50 ms before "scan" is mostly missed** (2/10); locally 200 ms and more scored 10/10, but on Cloud Run 0.2 s missed 3 of 36 later scans and 0.5 s none.
- 🟢 **Asking for the newest frame fixed most first scans**: 36/36 locally against 18/24 for the bare word after a held hand, and 29/30 on Cloud Run.
- 🟢 **It holds on Cloud Run**: 10/10, 23/24 primed scans in Spanish, 0.5 s clean over 48 scans, and 36/36 in the real UI in English and Spanish.
- ⚠️ **google-genai 3.x lists no Live models** unless the client asks for `v1beta`.

Scope: one backend on one Linux machine and one Cloud Run service in us-central1, against the Gemini API with an API key, on google-genai 3.9.0, FastAPI 0.167.0 and ADK 2.16.0 (2.16.1 from its GitHub tag where named), all on 2026-12-10. The scoring script uses five static hand images; the browser runs replaced the camera and speech recognizer with stand-ins feeding the same images and the word "scan". Most conditions are one session of ten scans (five for `HIGH` thinking). Ten scans bound accuracy loosely: 10/10 has a 95% Wilson interval of 72.2% to 100%, and 0/10 one of 0% to 27.8%, so the patch result is clear (exact McNemar p = 0.002) while 10/10 against 9/10 would be indistinguishable. Medians in the text are true medians; the scoring script's summary line prints the upper of the two middle values.

The strategy for moving a Gemini Live agent to a new model and ADK release was validated with an incremental step by step approach.

---

#### References

- [Gemini Live API overview, AI Studio](https://aistudio.google.com/docs/live-api)
- [Live API capabilities guide](https://aistudio.google.com/docs/live-api/capabilities)
- [Gemini 4 Live model page](https://aistudio.google.com/docs/models/gemini-4-live)
- [google/adk-python issue #8494: Live models after Gemini 3.x get the legacy realtime protocol](https://github.com/google/adk-python/issues/8494)
- [google/adk-python v2.16.1 release](https://github.com/google/adk-python/releases/tag/v2.16.1)
- [Do I Still Need a Monkey Patch for Gemini Live?](https://dev.to/gde/do-i-still-need-a-monkey-patch-for-gemini-live-4c3e)
- [Source for this article: level_3_gemini4](https://github.com/xbill9/way-back-home/tree/main/level_3_gemini4)
