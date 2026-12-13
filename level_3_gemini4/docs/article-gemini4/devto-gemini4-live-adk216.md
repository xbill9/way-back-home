---
title: "Gemini 4 Live Models and ADK Agents: What Changed?"
published: false
series: ADK
description: "Gemini 4 Live against the Live previews, and ADK 2.16.1 against the releases before it, measured on one camera-and-voice agent: the model id, the frame field, proactive audio, tool scheduling and thinking."
tags: python, googleadk, gemini, geminilive
cover_image: https://raw.githubusercontent.com/xbill9/way-back-home/main/level_3_gemini4/docs/article-gemini4/devto-cover.2a2b05f3.jpg
---

**Gemini 4 Live needs ADK 2.16.1 or later.** On ADK 2.16.0 the agent connects, answers and calls its tools while the model never sees a camera frame, and the scanner gets 2 of 10 counts right. On ADK 2.16.1 the same agent, passed the bare string `Agent(model="gemini-4-live")` with no monkey patch, gets 10 of 10.

```console
pip install --upgrade google-adk   # 2.16.1 or later
```

The reason is a name check. ADK 2.6.3 and 2.16.0 recognise a current Live model by a name starting with `gemini-3.`, so they drive `gemini-4-live` as a legacy model and send its camera frames in `mediaChunks`, a field Gemini 4 Live accepts and never shows the model. ADK 2.16.1 widens the check to every Gemini 3-or-later Live model, sends frames as `video`, removes `proactive_audio` from the connect config for Gemini 4, and lets a Gemini 4 Live session take context updates.

Gemini 4 Live is a single Live endpoint, `gemini-4-live`. The previews came as a family of names: Gemini 2.5 Flash Native Audio, Gemini 3.1 Flash Live Preview, and Gemini 3.8 Live beside a separate Extended Thinking model, both of which Gemini 4 Live replaces. It keeps the token limits of Gemini 3.1 Flash Live and its refusals of `TEXT` output and affective dialog. Three things change for an agent: an explicit `proactive_audio=False` closes the session, thinking above `MINIMAL` refuses tool response scheduling, and a `BLOCKING` tool result makes the model call the tool again. It also holds 1,645 image tokens for 90 camera frames where Gemini 3.1 Flash Live holds 10,710, and answers a scan in a median 0.645 s against 0.61 s.

This article walks the ADK biometric scanner demo from Gemini 3.1 Flash Live on ADK 2.6.3 to Gemini 4 Live on ADK 2.16.1: what `mediaChunks` is, the ways to run a Live model through ADK, what Gemini 4 Live accepts and refuses, and a fix for the first scan of a session, which a real browser misread. Every scan here was run on 2026-12-11 on ADK 2.16.1, google-genai 3.9.0, FastAPI 0.168.0 and websockets 17.4, against the real Live API, with the same backend, the same five hand images and the same scoring script; the model list and the setting table are from 2026-12-10.

```console
git clone https://github.com/xbill9/way-back-home
cd way-back-home/level_3_gemini4
```

---

#### What Does This Agent Do?

A browser streams webcam frames over one WebSocket to a FastAPI backend, which forwards them through the Agent Development Kit (ADK) to a Gemini Live model. The user holds up some fingers and says "scan". The model counts them, calls `report_digit(count)`, and says the count out loud.

The previous article in this series moved the same agent onto ADK 2.6.3 and Gemini 3.1 Flash Live and deleted a 187-line monkey patch on the way. This one moves it to Gemini 4 Live on ADK 2.16.1, with no patch at all.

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

The AI Studio model page describes the newest one this way: "Gemini 4 Live replaces both Gemini 3.8 Live and Gemini 3.8 Live Extended Thinking with a single `gemini-4-live` endpoint." Gemini 4 Live and Gemini 3.1 Flash Live list the same token limits, 131072 in and 65536 out.

---

#### 🔎 Tip: google-genai 3.x Lists No Live Models by Default

ADK 2.16.1 requires `google-genai>=2.34,<4`, so the upgrade pulls in google-genai 3.9.0. Its `Client` defaults to API version `v1`, and the `v1` model list has no Live models in it:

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

`requirements.txt` lists package names with no versions, and `install_deps.sh` installs them with `--upgrade`, so every install takes the latest release and none can move a package backwards. On 2026-12-11 that was:

```plaintext
google-adk==2.16.1
google-genai==3.9.0
fastapi==0.168.0
uvicorn==0.56.0
websockets==17.4
```

ADK 2.16.1 still declares `websockets>=15.0.1,<16`, so `overrides.txt` keeps lifting that cap. google-genai 3.9.0 allows websockets below 18, so ADK is the only package with a cap below the installed version. google-genai 3.9.0 also depends on `httpx2`.

The model swap is one string:

```python
# MODEL_ID defaults to "gemini-4-live"
root_agent = Agent(
    name="biometric_agent",
    model=MODEL_ID,
    ...
)
```

The offline suite and the deprecation check both pass:

```console
$ python3 -m pytest -q
73 passed, 13 warnings, 15 subtests passed in 0.66s
$ python3 -W error::DeprecationWarning -m pytest -q -p no:langsmith_plugin -p no:asyncio
73 passed, 15 subtests passed in 0.76s
```

The two `-p no:` flags switch off globally installed pytest plugins this project does not use, which raise deprecation warnings of their own. The suites stub `run_live()`, so they say nothing about what the model receives.

---

#### Step 2 — Run It Against the Real Model

The scoring script drives the real endpoint with five hand images and a text "scan", then compares every `report_digit` call with the known count. Ten scans with the plain word "scan":

```console
$ SCAN_STIMULUS= make run   # in one terminal
$ python3 scripts/scan_accuracy.py --rounds 2
  custom              digit 1: OK       reported=1 latency=0.57s  speech="one digit."
  custom              digit 2: OK       reported=2 latency=0.67s  speech="two digits."
  ...
custom               10/10 ##########   0.67s  0.67s   129.4kb   27.9kb  clean
```

Ten out of ten, one tool call per scan, every confirmation spoken. `SCAN_STIMULUS=` sends the bare word; Step 6 explains the wording the backend uses by default.

---

#### Step 3 — Trace What the Model Receives

`biometric_agent/wire_trace.py` records every message google-genai sends to and receives from the Live socket when `WIRE_TRACE=<file>` is set, including which field each frame travels in, a hash of each JPEG, and the per-modality token counts the model reports. `scripts/wire_timeline.py` turns that file into a timeline, naming the hand in each frame.

On ADK 2.16.1 the frames travel in `realtime_input.video`, and the session ends with 1,645 image tokens in context. The same backend on ADK 2.16.0, the release before, gives this:

```plaintext
    9.07  out  SCAN #1 via client_content turn_complete=True; frames since last scan: 1 1 1 1 1
    9.36  in   TOOL report_digit({"count": 5})  (IMAGE tokens in the last usage report: 0)
   18.07  out  SCAN #2 via client_content turn_complete=True; frames since last scan: 1 1 1 1 2 2 2 2 2
   18.61  in   TOOL report_digit({"count": 5})  (IMAGE tokens in the last usage report: 0)
   27.07  out  SCAN #3 via client_content turn_complete=True; frames since last scan: 2 2 2 2 3 3 3 3 3
   27.38  in   TOOL report_digit({"count": 5})  (IMAGE tokens in the last usage report: 0)
```

Both releases send the same 90 frames. What differs is the field they travel in and what the model counts at the end of the session:

| | ADK 2.16.0 | ADK 2.16.1 |
|---|---|---|
| Field carrying the frames | `realtime_input.mediaChunks` | `realtime_input.video` |
| Field carrying "scan" | `client_content`, `turn_complete=True` | `realtime_input.text` |
| Prompt tokens at the end | 1,939 (text 1,123, audio 307) | 3,733 (text 1,119, audio 274, image 1,645) |
| Correct counts | 2/10 | 10/10 |

On 2.16.0 the model made one call per scan, every one reporting five fingers and saying "five digits." out loud. Both correct answers were the five-finger hand. To separate the two differences, `wire_trace.py` can rewrite one field in flight (`WIRE_FORCE_VIDEO`, `WIRE_FORCE_TEXT`), with everything else left as it was:

| Frames sent as | "scan" sent as | ADK | Correct | Image tokens |
|---|---|---|---|---|
| `mediaChunks` | `client_content` | 2.16.0 | 2/10, five fingers on every call | 0 |
| **`video`** | `client_content` | 2.16.0 | **10/10** | 1,645 |
| `mediaChunks` | `realtime_input.text` | 2.16.0 | 3/10, 6 wrong, 1 refused | 0 |
| `video` | `realtime_input.text` | 2.16.0 | 10/10 | 1,645 |
| `mediaChunks` | `realtime_input.text` | 2.16.1 | 2/10, 8 wrong | 0 |

The frame field decides it in both directions: moving the frames to `video` fixes 2.16.0, and moving them back to `mediaChunks` breaks 2.16.1. With no image in context the model still calls the tool and says a count out loud. Some sessions repeat one answer, five fingers every time; others spread over every count from one to five, and the right answers among them land by chance.

---

#### What Is `mediaChunks`?

`mediaChunks` is the original realtime input field of the Live API. A client streams input with a `realtimeInput` message, and `mediaChunks` holds a list of blobs of any type, audio or image, for the server to sort out. The API later added a dedicated field per kind of input: `audio`, `video` and `text`. The Gemini API reference now marks the old one: "DEPRECATED: Use one of `audio`, `video`, or `text` instead." It also says only the first chunk in the list is used. The Agent Platform reference for the same message still lists `media_chunks[]` with no note.

google-genai 3.9.0 still writes it. `send_realtime_input()` takes both `media=` and `video=`, and the SDK's own docstring example passes an image and audio through `media=`. Captured from the SDK with a fake socket:

```plaintext
send_realtime_input(media=blob)  {"realtime_input": {"mediaChunks": [{"data": "...", "mime_type": "image/jpeg"}]}}
send_realtime_input(video=blob)  {"realtime_input": {"video": {"data": "...", "mime_type": "image/jpeg"}}}
```

ADK picks between the two in `models/gemini_llm_connection.py`, in code 2.16.1 leaves alone apart from the translate-model check. When `_is_gemini_3_x_live(model)` is true, audio goes out as `audio=` and images as `video=`. Any other model gets `media=` for both, the path built for older Live models.

Gemini 4 Live takes the message without an error and never shows the image to the model. The server's own usage report says so: every session that sent frames in `mediaChunks` ended with zero image tokens, and every session that sent them in `video` ended with 1,645 for the same 90 frames. The model still calls `report_digit` and answers, so the failure looks like bad vision.

Two ways to check your own client: count the image tokens in the usage report at the end of a session, or log the JSON that leaves the socket and look for `mediaChunks`.

---

#### Why ADK 2.16.0 Drives Gemini 4 Live as a Legacy Model

ADK chooses its Live wire protocol from the model's name. In 2.6.3 and 2.16.0 the check reads:

```python
# google/adk/utils/model_name_utils.py, _is_gemini_3_x_live(), ADK 2.16.0
model_name = extract_model_name(model_string)
return (
    model_name.startswith('gemini-3.')
    and '-live' in model_name
    and not is_gemini_3_5_live_translate(model_string)
)
```

`gemini-4-live` does not start with `gemini-3.`, so 2.16.0 takes the legacy path for it. ADK 2.16.1 keeps the function's name and widens it to any Gemini 3.0-or-later Live model:

```python
# the same function, ADK 2.16.1
model_name = extract_model_name(model_string)
return (
    _is_gemini_3_or_newer(model_string)
    and '-live' in model_name
    and not _is_gemini_live_translate(model_string)
)
```

Every current Live model through it, on ADK 2.16.1:

```plaintext
model                                  _is_gemini_3_x_live  LLMRegistry.resolve
gemini-2.5-flash-native-audio-latest   False                ok
gemini-3.1-flash-live-preview          True                 ok
gemini-3.5-live-translate-preview      False                ok
gemini-3.8-live                        True                 ok
gemini-3.8-live-extended-thinking      True                 ok
gemini-4-live                          True                 ok
models/gemini-4-live                   True                 ValueError: Model models/gemini-4-live not found.
gemini-4-live-translate                False                ok
```

Two places read the result:

- `models/gemini_llm_connection.py` picks `video` or `mediaChunks` for images, realtime text or a `client_content` turn for single-part text, yields tool calls as they arrive or holds them until `turn_complete`, and collects input transcription whole or in pieces.
- `flows/llm_flows/basic.py` strips settings the newer models refuse from the connect config. Gemini 4 Live refuses `proactive_audio=False` at setup, and for a Gemini 4 model 2.16.1 removes `proactive_audio` and passes the rest of `proactivity` through.

On ADK 2.16.0, rebinding `model_name_utils._is_gemini_3_x_live` to a version that also accepts `gemini-4` names brings the scanner to 10/10, because both call sites look the function up through the module. That was the patch this demo carried until 2.16.1 reached PyPI on 2026-12-10. The upstream report is google/adk-python issue #8494.

---

#### Step 4 — Pass the Bare Model Id

The registry column above is a separate trap. ADK's registry matches `gemini-.*`, so it resolves `gemini-4-live` and rejects `models/gemini-4-live`. Pass the bare string:

```python
Agent(model="gemini-4-live")
```

google-genai adds the prefix itself when it builds the setup message, so both spellings reach the server as the same model:

```plaintext
model='gemini-4-live'          -> setup.model='models/gemini-4-live'
model='models/gemini-4-live'   -> setup.model='models/gemini-4-live'
```

A `models/`-prefixed id passed as a `Gemini(model=...)` instance skips the registry. Ten scans with each, on otherwise identical backends:

```plaintext
# model="gemini-4-live"
custom               10/10 ##########   0.55s  0.74s   129.4kb   30.7kb  clean
# model=Gemini(model="models/gemini-4-live")
custom               10/10 ##########   0.60s  0.66s   129.4kb   31.0kb  clean
```

Both sessions ended with 1,645 image tokens. The backend uses the bare string and strips a `models/` prefix from a `MODEL_ID` set in the environment. The registry rejects the prefix for every Gemini model, `models/gemini-2.5-flash` included; that is google/adk-python issue #8618.

---

#### 🔎 Tip: Ways to Run a Live Model Through ADK

ADK offers a live agent three routes, and Gemini 4 Live fits each differently on 2.16.1.

**`Runner.run_live()` behind your own server.** This demo: a FastAPI WebSocket feeds a `LiveRequestQueue`, and `run_live()` returns events. ADK runs the tools, keeps the session and resumes the connection. The model goes on the agent as the bare string, which ADK's registry resolves, or as a `Gemini` instance.

**ADK's own server.** `adk web` and `adk api_server` serve the same agent over a `/run_live` WebSocket, with no server code of your own. `make adk` starts it here; this article's runs all went through the first route.

**Cascade.** `google.adk.live.CascadeLive` chains a speech-to-text model, any text model and a text-to-speech model under the same `run_live()` loop. ADK's documentation lists it as experimental in Python and without video input, so a camera scanner stays on a native audio model.

Outside ADK, google-genai's `client.aio.live.connect()` gives full control of every field, and leaves tool execution, reconnection and session state to you. `scripts/live_config_matrix.py` uses it for the one-session setting checks in this article.

What changes for Gemini 4 Live beyond the frame field:

- **Proactivity.** For a Gemini 4 model ADK removes `proactive_audio`, which the model refuses, and passes the rest of `proactivity` through, so `proactive_video` reaches the model.
- **Context updates.** `GeminiLlmConnection.send_context_update()` is in 2.16.0 and 2.16.1, and raises for a model that fails the name check, so on 2.16.0 it refuses `gemini-4-live`. Nothing in ADK calls it, and `LiveRequestQueue` has no method for it, so an app cannot update instructions or tools mid-session through ADK yet.
- **`interaction_status`.** ADK 2.16.0 and 2.16.1 both copy it from the server message onto the `turn_complete` event for every model, so it is readable as `event.interaction_status`; 2.6.3 drops it.

ADK's model documentation still lists Gemini 2.5 Flash Live through Gemini 3.8 Live Extended Thinking, and `LlmAgent.DEFAULT_LIVE_MODEL` in 2.16.1 is `gemini-live-2.5-flash-native-audio`.

---

#### Step 5 — Keep One Tool Call per Scan

Gemini 4 Live calls the tool again on its own result when the result is allowed to start a new turn. Ten scans with tools declared `BLOCKING`:

```plaintext
calls per scan: [1, 2, 2, 3, 1, 2, 3, 3, 3, 3]
custom               10/10 ##########   0.54s  0.66s   129.4kb   44.9kb  clean
```

Every count is right, but 23 calls for 10 scans means the spoken confirmation waits behind the repeats, and three replies said the count twice ("four digits. four digits."). The fix has two halves that only work together:

- **The tool result is `SILENT`.** It goes into context without starting a new turn, so the model has nothing to re-call from.
- **The backend asks for the spoken confirmation on the first call.** A `SILENT` result on its own produces a scanner that detects digits and says nothing.

In ADK 2.16.1, setting `response_scheduling` on a tool also declares it `NON_BLOCKING`:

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
| `AUDIO` response modality | ✅ accepted | ✅ accepted |
| `TEXT` response modality | ❌ 1007 | ❌ 1007 |
| `proactive_audio=False` | ✅ accepted | ❌ 1007 |
| `proactive_audio=True` | ✅ accepted | ✅ accepted |
| `enable_affective_dialog=True` | ❌ 1007 | ❌ 1007 |
| `thinking_level` `MINIMAL` / `HIGH` | ✅ accepted | ✅ accepted |
| Tool, `BLOCKING` or `NON_BLOCKING` | ✅ accepted | ✅ accepted |
| `MINIMAL` + tool response `SILENT` | ✅ accepted | ✅ accepted |
| `HIGH` + tool response `SILENT` | ✅ accepted | ❌ 1007 |
| Voice `Charon` | ✅ accepted | ✅ accepted |

The refusals, verbatim:

```plaintext
REFUSED: 1007 None. The requested combination of response modalities (TEXT) is not supported by the model.
REFUSED: 1007 None. Explicitly disabling proactive audio is not supported for this model.
REFUSED: 1007 None. Affective dialog is not supported for this model.
REFUSED: 1007 None. Function response scheduling is not supported for this model.
```

Proactive audio is the hard break. Gemini 4 Live accepts `proactive_audio=True` and closes the session on an explicit `proactive_audio=False`. Both models refuse `TEXT` output and affective dialog. Read the output transcript when you need the words, since it carries the same text as the audio.

The script is `scripts/live_config_matrix.py`, and it costs one tiny session per cell.

---

#### 🔎 Tip: Thinking Above MINIMAL Refuses Response Scheduling

Gemini 4 Live takes `thinking_level` `MINIMAL`, `LOW`, `MEDIUM` or `HIGH`. The capabilities guide states the limit for the deeper levels: "In `LOW`/`MEDIUM`/`HIGH` mode: `NON_BLOCKING` only; scheduling is not supported."

The last refusal in the table is that limit: `HIGH` thinking with a `SILENT` tool response closes the session with a 1007. With the `SILENT` default from Step 5, `THINKING_LEVEL=HIGH` would end every session, so the agent checks the level before building its tools. Above `MINIMAL`, it declares them `NON_BLOCKING` and sets no scheduling:

```python
if thinks_deeply(model_id):
    for tool in tools:
        tool.behavior = types.Behavior.NON_BLOCKING
    return tools
```

With that, `HIGH` runs and costs time:

```plaintext
  custom              digit 1: OK       reported=1 latency=2.1s   speech="let me verify that hand gesture."
  custom              digit 2: OK       reported=2 latency=1.68s  speech="checking the visual scan. two digits."
  custom              digit 3: OK       reported=3 latency=1.85s  speech="processing the current frame. three digits."
  custom              digit 4: OK       reported=4 latency=2.61s  speech="evaluating the live feed."
  custom              digit 5: OK       reported=5 latency=2.24s  speech="let me analyze the open palm. five digits."
custom               5/5 ##########   2.10s  2.61s   129.4kb   81.2kb  clean
```

Every count is right, one call per scan, and the median detection time rises from 0.65 s to 2.10 s. Every reply opens with a filler line ("let me verify that hand gesture."), and two of the five never say the count. The guide also says to check `server_content.interaction_status` at these levels; ADK 2.16 puts it on the `turn_complete` event. This demo stays on `MINIMAL`.

---

#### Step 6 — Fix the First Scan

The scoring script holds each hand for four seconds before it says "scan". A person poses and speaks within a second, and in Chrome the first scan of a session read wrong. Two separate properties of Gemini 4 Live caused it.

**A frame sent just before the question is missed.** The scan is answered from frames the model has already taken in. With "scan" sent a fixed time after the new hand's first frame, one session of ten scans per gap:

| Frame to "scan" | Correct | Misses |
|---|---|---|
| 0.05 s | 0/10 | 9 wrong, 1 refused |
| 0.2 s | 10/10 | — |
| 0.4 s | 10/10 | — |
| 0.7 s | 10/10 | — |
| 1.0 s | 10/10 | — |

At 0.05 s every answer after the session's first named the hand shown just before ("two digits." for three fingers), and the first scan got "i cannot detect a hand. stabilize hand." with no call.

The browser sent its scan before its own frames. On the wake word, the old `useGeminiSocket.js` grabbed two fresh frames and sent the text in the same tick, but `canvas.toBlob()` is asynchronous, so the trace shows "scan" leaving 6 to 95 ms ahead of both frames, every time. That client in Chrome, three rounds of four scans, each target posed 0.7 s before its "scan": 3 of 12 right. Seven of the nine misses named the hand shown just before, and the other two an earlier one. The client now waits until both frames are on the socket, then `SCAN_SETTLE_MS` (500 ms) more:

```javascript
await captureBurstRef.current?.();
await new Promise((r) => setTimeout(r, SCAN_SETTLE_MS));
```

The same holds over a real network. On Cloud Run, with one finger held 12 s and then four new hands per session, twelve sessions per gap:

```console
$ python3 scripts/scan_accuracy.py --url wss://... --prime 1:12 --digits 4,2,5,3 --hold 7 --stimulus-delay 0.2 --sessions 12
first scan of a session: 12/12 correct (0 reported the primed pose); later scans: 36/36
$ python3 scripts/scan_accuracy.py --url wss://... --prime 1:12 --digits 4,2,5,3 --hold 7 --stimulus-delay 0.5 --sessions 12
first scan of a session: 12/12 correct (0 reported the primed pose); later scans: 36/36
```

Both gaps scored 48 of 48. Locally, the same primed setup at 0.2 s got 23 of 24, with one first scan naming the held hand. The client keeps 500 ms.

**The first scan leans towards a hand held for a long time.** The scoring script's `--prime 1:12` shows one finger for 12 s with no scan, then a new hand and the session's first scan. With the plain word "scan", twelve sessions per gap:

```console
$ python3 scripts/scan_accuracy.py --prime 1:12 --digits 4,2 --hold 7 --stimulus-delay 0.5 --sessions 12
first scan of a session: 11/12 correct (1 reported the primed pose); later scans: 12/12
$ python3 scripts/scan_accuracy.py --prime 1:12 --digits 4,2 --hold 7 --stimulus-delay 2.0 --sessions 12
first scan of a session: 9/12 correct (3 reported the primed pose); later scans: 12/12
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

Thirty-six of thirty-six first scans against twenty of twenty-four, a two-sided Fisher p of 0.022. `SCAN_STIMULUS=` with an empty value restores the bare word.

The wording is English whatever language the session speaks, and the model still answers in the session's language. Picked with `--lang`, the same value the UI's language menu sends:

```console
$ python3 scripts/scan_accuracy.py --lang es-ES --rounds 2
  custom              digit 3: OK       reported=3 latency=0.53s  speech="tres dígitos."
custom               10/10 ##########   0.60s  0.65s   129.4kb   34.1kb  clean
$ python3 scripts/scan_accuracy.py --lang es-ES --prime 1:12 --digits 4,2 --hold 7 --stimulus-delay 0.5 --sessions 12
first scan of a session: 12/12 correct (0 reported the primed pose); later scans: 12/12
```

Japanese scored 10/10 in each of three sessions.

---

#### Step 7 — Validate Locally

The final commit, at default settings, against the real endpoint, three sessions:

```console
$ make run   # in one terminal
$ python3 scripts/scan_accuracy.py --rounds 2
custom               10/10 ##########   0.60s  0.67s   129.4kb   30.3kb  clean
custom               10/10 ##########   0.59s  0.66s   129.4kb   26.5kb  clean
custom               10/10 ##########   0.63s  0.67s   129.4kb   30.6kb  clean
```

Thirty correct counts, one tool call per scan, every confirmation spoken, and 1,645 image tokens in context at the end of each session.

Then the real UI in Chrome against the same local backend, six rounds of four scans. The page's camera was a canvas drawing the same five hand images, and its speech recognizer was a stand-in that hears "scan", so the app's own wake-word, scan-queue and socket code ran unchanged (`scripts/browser_standin.js`). Each round held one finger for 12 s before its first scan, and each target went up 0.7 s before its "scan":

```plaintext
round:shown->reported
1:2->2 1:4->4 1:3->3 1:1->1 2:2->2 2:5->5 2:3->3 2:1->1 3:3->3 3:4->4 3:2->2 3:1->1
4:5->5 4:2->2 4:4->4 4:3->3 5:4->4 5:5->5 5:3->3 5:1->1 6:1->1 6:2->2 6:5->5 6:3->3
```

Twenty-four of twenty-four, one detection per scan, against 3 of 12 for the old client with the bare word "scan".

---

#### Step 8 — Deploy to Cloud Run

`build.sh` and `deploy.sh` read the project from `~/project_id.txt`, and a `PROJECT_ID` in the environment overrides it. The image builds with Cloud Build, and its install step resolves the latest releases:

```console
$ PROJECT_ID=aisprint-491218 make build
 + fastapi==0.168.0
 + google-adk==2.16.1
 + google-genai==3.9.0
 + uvicorn==0.56.0
 + websockets==17.4
ID                                    CREATE_TIME                DURATION  SOURCE ...
c1b69d7b-d0b0-451c-957c-2e520b143e29  2026-12-11T23:21:35+00:00  58S       gs://aisprint-491218_cloudbuild/source/...
```

The deploy stores the API key in Secret Manager and passes it to the service with `--set-secrets`:

```console
$ PROJECT_ID=aisprint-491218 make deploy
Service [biometric-scout-gemini4] revision [biometric-scout-gemini4-00001-fpp] has been deployed and is serving 100 percent of traffic.
Service URL: https://biometric-scout-gemini4-289270257791.us-central1.run.app
WARNING: deployed with an open WebSocket origin policy.
```

The open origin policy is deliberate for a short-lived demo. Set `ALLOWED_ORIGINS` to the service URL for anything that stays up.

---

#### Step 9 — Validate on Cloud Run

The ten scans, pointed at the deployed service, then six primed sessions in Spanish:

```console
$ python3 scripts/scan_accuracy.py --url wss://biometric-scout-gemini4-289270257791.us-central1.run.app --rounds 2
custom               10/10 ##########   0.66s  0.74s   129.4kb   41.2kb  clean
$ python3 scripts/scan_accuracy.py --url wss://... --lang es-ES --prime 1:12 --digits 4,2,5,3 --hold 7 --stimulus-delay 0.5 --sessions 6
first scan of a session: 6/6 correct (0 reported the primed pose); later scans: 18/18
```

Then the real UI in Chrome against the service, with the same stand-in camera and wake word as Step 7, six rounds of four scans:

```plaintext
round:shown->reported
1:1->1 1:4->4 1:3->3 1:5->5 2:2->2 2:3->3 2:4->4 2:5->5 3:4->4 3:3->3 3:5->5 3:1->1
4:1->1 4:4->4 4:3->3 4:5->5 5:4->4 5:5->5 5:2->2 5:1->1 6:4->4 6:1->1 6:5->5 6:2->2
```

Twenty-four of twenty-four, one detection per scan. Three more rounds with Spanish picked in the language menu scored 12 of 12, with the transcript reading "Un dígito." through "Cinco dígitos."

With the two gap runs from Step 6, the deployed service got all 30 scripted first scans after a held hand right, and every one of its 130 scripted scans.

The service log has 2,515 entries and no errors. Its nine warnings are 404s for `/config.json`, which the UI's optional progress hook requests once per completed round and this deploy does not ship.

---

#### Step 10 — Tear It Down

The service runs with `--min-instances=1`, so it bills while idle. Delete it and its images when the demo is over:

```console
$ gcloud run services delete biometric-scout-gemini4 --project aisprint-491218 --region us-central1 --quiet
Deleted service [biometric-scout-gemini4].
$ gcloud container images delete gcr.io/aisprint-491218/biometric-scout-gemini4@sha256:c17f70f6cde8 --force-delete-tags --quiet
Deleted [gcr.io/aisprint-491218/biometric-scout-gemini4@sha256:c17f70f6cde882c28466e0032a2b947247225c55826c0abdbe29262afe537b9b].
```

`gcloud container images list-tags` lists every digest the earlier deploys left in the repository; delete each one. The Secret Manager secret stays, since other services in the project share it.

---

#### Compare and Contrast

Same backend, same ten scans with the plain word "scan" per column:

| | Gemini 3.1 Flash Live, ADK 2.16.1 | Gemini 4 Live, ADK 2.16.1 | Gemini 4 Live, ADK 2.16.0 |
|---|---|---|---|
| Correct counts | 🥇 10/10 | 🥇 10/10 | 2/10 |
| Tool calls for 10 scans | 🥇 10 | 🥇 10 | 10 |
| Median scan to `report_digit` | 0.61 s | 0.645 s | 0.295 s |
| Slowest scan | 0.68 s | 0.67 s | 0.54 s |
| Image tokens at the end | 10,710 | 1,645 | 0 |
| Needs `SILENT` + confirmation prompt | no | yes | not run |

The ADK 2.16.0 column answers fastest because it has no image to look at. Gemini 3.1 Flash Live holds 10,710 image tokens for the same 90 frames where Gemini 4 Live holds 1,645.

---

#### So, Which One?

For this demo, Gemini 4 Live on ADK 2.16.1. It matches Gemini 3.1 Flash Live on accuracy and calls, with a median of 0.645 s against 0.61 s, it is the model the documentation now points to, and it runs on plain ADK as a bare string. The pieces it needs (one scheduling rule and one scan wording) are small and isolated.

Stay on Gemini 3.1 Flash Live if the project cannot leave ADK 2.16.0: 2.16.0 routes it on the current Live path, and on 2.16.1 it held one call per scan with no scheduling help. Its scan accuracy on 2.16.0 was not run.

---

#### What Did Not Change

The three server-side tools, context window compression, Secret Manager for the key and the Cloud Run deployment all came through unchanged. The ADK 2.x rules from the previous article still hold: a plain `Agent`, no hand-appended session events, `auto_create_session=True`, and `user_id`/`session_id` passed to `run_live()`.

---

#### So What Really Changed?

- **The model id** is the bare string `gemini-4-live`, which ADK's registry resolves; google-genai adds `models/` in the setup message.
- **ADK 2.16.1 or later.** 2.16.0 sends Gemini 4 Live its frames in `mediaChunks`, which the model drops.
- **Tool results are `SILENT`**, paired with a first-call confirmation prompt, to hold one call per scan.
- **Deeper thinking switches the tools to `NON_BLOCKING`** with no scheduling, since the model refuses scheduling above `MINIMAL`.
- **`proactive_audio=False` must never be sent.** Gemini 4 Live refuses it at setup.
- **The scan waits for its frames**, and **asks for the newest frame by name**, which made a wrong first scan rare.
- **Model listing asks for `v1beta`**, because google-genai 3.x defaults to `v1`.
- **Every dependency installs unpinned at its latest release**, with no deprecation warnings from ADK, google-genai, FastAPI, Uvicorn or websockets.

---

#### Summary

The goal of this article was to move a working Gemini Live agent from Gemini 3.1 Flash Live on ADK 2.6.3 to Gemini 4 Live on the current ADK. The key to the solution was tracing what the model receives, since every offline test passes while ADK 2.16.0 sends Gemini 4 Live frames it never sees. The results were:

- 🟢 **Gemini 4 Live on ADK 2.16.1 scores 10/10** with one tool call per scan, a 0.645 s median and every confirmation spoken, passed to the agent as the bare `gemini-4-live`.
- ❌ **ADK 2.16.0 scores 2/10 on Gemini 4 Live.** It sends frames in `mediaChunks`, and the model reports zero image tokens for the whole session.
- 🟢 **Both model id spellings reach the server as `models/gemini-4-live`** and scored 10/10; ADK's registry takes only the bare one as a string.
- ❌ **`HIGH` thinking with `SILENT` scheduling is refused at setup** with a 1007, until the tools switch to `NON_BLOCKING` with no scheduling.
- ⚠️ **`HIGH` thinking runs but costs 2.10 s median per detection**, against 0.645 s at `MINIMAL`, and every reply opens with filler.
- ❌ **A frame sent 50 ms before "scan" is missed** (0/10, each answer naming the hand before); locally 200 ms and more scored 10/10. Primed with a held hand, 0.2 s got 23/24 locally; on Cloud Run 0.2 s and 0.5 s both scored 48/48.
- 🟢 **Asking for the newest frame fixed the first scan after a held hand**: 36/36 locally against 20/24 for the bare word (Fisher p = 0.022). Cloud Run got 30/30.
- 🟢 **It holds in the real UI and on Cloud Run**: 24/24 in Chrome locally, against 3/12 for the old client that sent the bare word "scan" before its frames. On Cloud Run: 130 of 130 scripted scans, and 36/36 in the real UI in English and Spanish.
- ⚠️ **google-genai 3.x lists no Live models** unless the client asks for `v1beta`.

Scope: one backend on one Linux machine and one Cloud Run service in us-central1, against the Gemini API with an API key, on ADK 2.16.1 (2.16.0 for the runs named as such), google-genai 3.9.0, FastAPI 0.168.0, Uvicorn 0.56.0 and websockets 17.4, all on 2026-12-11; the model list and the setting table went through google-genai 3.9.0 directly on 2026-12-10. The scoring script uses five static hand images; the browser runs replaced the camera and speech recognizer with stand-ins feeding the same images and the word "scan". Most conditions are one session of ten scans (five for `HIGH` thinking). Ten scans bound accuracy loosely: 10/10 has a 95% Wilson interval of 72.2% to 100%, and 2/10 one of 5.7% to 51.0%, so the ADK 2.16.1 result is clear (exact McNemar p = 0.0078) while 10/10 against 9/10 would be indistinguishable. Medians in the text are true medians; the scoring script's summary line prints the upper of the two middle values.

The strategy for moving a Gemini Live agent to a new model and ADK release was validated with an incremental step by step approach.

---

#### References

- [Gemini Live API overview, AI Studio](https://aistudio.google.com/docs/live-api)
- [Live API capabilities guide](https://aistudio.google.com/docs/live-api/capabilities)
- [Live API reference, BidiGenerateContentRealtimeInput](https://aistudio.google.com/api-reference/live)
- [Agent Platform Live API reference](https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/models/live-api)
- [Gemini 4 Live model page](https://aistudio.google.com/docs/models/gemini-4-live)
- [ADK: Live models](https://adk.dev/live/models)
- [ADK: Live architectures](https://adk.dev/live/architectures)
- [google/adk-python issue #8494: Live models after Gemini 3.x get the legacy realtime protocol](https://github.com/google/adk-python/issues/8494)
- [google/adk-python issue #8618: LLMRegistry rejects the `models/` prefix](https://github.com/google/adk-python/issues/8618)
- [google/adk-python v2.16.1 release](https://github.com/google/adk-python/releases/tag/v2.16.1)
- [Do I Still Need a Monkey Patch for Gemini Live?](https://dev.to/gde/do-i-still-need-a-monkey-patch-for-gemini-live-4c3e)
- [Source for this article: level_3_gemini4](https://github.com/xbill9/way-back-home/tree/main/level_3_gemini4)
