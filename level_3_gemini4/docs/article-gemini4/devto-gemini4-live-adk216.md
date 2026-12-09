---
title: "Do I Need a Monkey Patch for Gemini 4 Live?"
published: false
series: ADK
description: "Yes. Stock ADK 2.16.0 drives Gemini 4 Live as a legacy model: the scanner connects, talks, and gets 1 of 10 right with no error anywhere. A short patch brings it to 10/10."
tags: python, googleadk, gemini, geminilive
cover_image: https://raw.githubusercontent.com/xbill9/way-back-home/main/level_3_gemini4/docs/article-gemini4/devto-cover.d81e006d.jpg
---

Yes. Gemini 4 Live counts fingers as well as Gemini 3.1 Flash Live does, and stock ADK 2.16.0 hands it video it never sees. The scanner connects, greets the user, answers every scan out loud and gets 1 of 10 right, with no error anywhere. ADK decides how to speak to a Live model by reading its name, its check knows only `gemini-3.`, and a short monkey patch brings the demo back to 10/10. ADK has since fixed the check upstream; until that fix reaches a release on PyPI, the patch stays.

This article covers everything that changed in the ADK biometric scanner demo between Gemini 3.1 Flash Live on ADK 2.6.3 and Gemini 4 Live on ADK 2.16.0: the gotchas, the features and the patch. Each change is measured against the real Live API with the same backend, the same five hand images and the same scoring script.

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

The Live API model list has eleven entries on this key:

```console
$ python3 list_models.py
models/gemini-2.5-flash-native-audio-latest          | Gemini 2.5 Flash Native Audio Latest
models/gemini-2.5-flash-native-audio-preview-09-2025 | Gemini 2.5 Flash Native Audio Preview 09-2025
models/gemini-2.5-flash-native-audio-preview-12-2025 | Gemini 2.5 Flash Native Audio Preview 12-2025
models/gemini-3.1-flash-live-preview                 | Gemini 3.1 Flash Live Preview
models/gemini-3.5-live-translate-preview             | Gemini 3.5 Live Translate Preview
models/gemini-3.5-transcribe-live                    | Gemini 3.5 Transcribe Live
models/gemini-3.8-live                               | Gemini 3.8 Live
models/gemini-3.8-live-extended-thinking             | Gemini 3.8 Live Extended Thinking
models/gemini-4-live                                 | Gemini 4 Live
models/gemini-4-live-translate                       | Gemini 4 Live Translate
models/gemini-robotics-er-2-streaming-preview        | Gemini Robotics-ER 2 Streaming Preview

11 models support bidiGenerateContent (the Live API).
```

The AI Studio documentation describes the newest one this way: "Gemini 4 Live replaces both Gemini 3.8 Live and Gemini 3.8 Live Extended Thinking with a single gemini-4-live endpoint." Gemini 4 Live and Gemini 3.1 Flash Live list the same token limits, 131072 in and 65536 out.

---

#### 🔎 Tip: google-genai 3.x Lists No Live Models by Default

ADK 2.16.0 requires `google-genai>=2.34,<4`, so the upgrade pulls in google-genai 3.7.0. Its `Client` defaults to API version `v1`, and the `v1` model list has no Live models in it:

```plaintext
default client api_version: v1
default client models.list(): 28 models, 0 with 'live' in the name

v1beta client, supported_actions containing bidiGenerateContent: 11
```

Ask for `v1beta` when listing models:

```python
client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
```

ADK's own Live connection picks its API version itself, so sessions keep working. Only scripts that list models are affected.

---

#### Step 1 — Swap the Model and Upgrade ADK

`requirements.txt` lists package names with no versions, and `install_deps.sh` installs them with `--upgrade`, so every install takes the latest release and none can move a package backwards. The runs in this article used the releases current on 2026-12-06:

```plaintext
google-adk==2.16.0
google-genai==3.7.0
fastapi==0.165.2
uvicorn==0.55.0
websockets==17.4
```

ADK 2.16.0 still declares `websockets>=15.0.1,<16`, so `overrides.txt` keeps lifting that cap. google-genai 3.7.0 allows websockets below 18, so ADK is now the only package with a cap below the installed version. google-genai 3.7.0 also adds a new dependency, `httpx2`.

Step 9 repeats the local, Cloud Run and browser checks on the releases current on 2026-12-09.

The offline suite and the deprecation check both pass on the new versions:

```console
$ python3 -m pytest -q
74 passed, 15 subtests passed in 2.05s
$ python3 -W error::DeprecationWarning -m pytest -q
74 passed, 15 subtests passed in 1.73s
```

Those suites stub `run_live()`, so they say nothing about what the model receives. The next step is where that shows.

---

#### Step 2 — Run It Without a Patch

The scoring script drives the real endpoint with five hand images and a text "scan", then compares every `report_digit` call with the known count. Ten scans with stock ADK 2.16.0:

```console
$ ADK_PATCHES=0 make run   # in one terminal
$ python3 scripts/scan_accuracy.py --rounds 2
  custom              digit 1: WRONG    reported=3 latency=0.33s  speech="three digits."
  custom              digit 2: WRONG    reported=3 latency=0.35s  speech="three digits."
  custom              digit 3: OK       reported=3 latency=0.45s  speech="three digits."
  ...
custom               1/10 #.........   0.35s  0.51s   128.7kb   32.2kb  9 wrong
```

One correct answer in ten. The session connects, the model greets the user, calls the tool once per scan and speaks every answer, and every answer is a guess. Nothing in the server log is an error.

The backend logs the model's context size, and it shows where the video went. Both sessions received the same 90 frames:

```plaintext
== server-gemini-4-live-default.log  (ADK_PATCHES=unset (patch on))
2026-12-06 15:03:50,908 - INFO - Received binary image frame #90
2026-12-06 15:02:19,479 - INFO - [USAGE] context=866 output=None
2026-12-06 15:03:49,554 - INFO - [USAGE] context=3829 output=None

== server-gemini-4-live-no-patch.log  (ADK_PATCHES=0)
2026-12-06 15:16:32,020 - INFO - Received binary image frame #90
2026-12-06 15:14:59,462 - INFO - [USAGE] context=866 output=None
2026-12-06 15:16:31,963 - INFO - [USAGE] context=1950 output=None
```

With stock ADK the context grows by about a third of what it should, so most frames never reach the model.

---

#### Why Stock ADK Drives Gemini 4 Live as a Legacy Model

ADK chooses its Live wire protocol from the model's name. The check is identical in 2.6.3 and 2.16.0:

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

- `models/gemini_llm_connection.py` sends realtime media through the old `media=` field instead of `audio=` and `video=`, holds tool calls until `turn_complete`, and collects input transcription as partial pieces.
- `flows/llm_flows/basic.py` removes `enable_affective_dialog` and `proactivity` from the connect config for 3.x models only. Gemini 4 Live refuses both at setup, so a `RunConfig` that sets either ends every session.

The registry line is a separate trap. ADK matches `gemini-.*`, so `models/gemini-4-live` with its prefix fails to resolve. Pass a `Gemini(model="models/gemini-4-live")` instance to the agent instead of the string.

---

#### Step 3 — The Patch

Both call sites look the check up through the module at call time, so rebinding one attribute fixes both. The whole patch lives in `backend/app/biometric_agent/adk_patches.py`:

```python
from google.adk.utils import model_name_utils

# Absent on ADK releases that carry the fix (renamed in 7edd10e514).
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
custom               10/10 ##########   0.61s  0.68s   128.6kb   36.8kb  clean
```

Ten out of ten, one tool call per scan, every confirmation spoken.

---

#### 🔎 Tip: The Patch Retires Itself

The upstream report is google/adk-python issue #8494. ADK closed it on 2026-12-07 with commit `416c5e03fc`, which changes the name check to accept any Gemini 3.0-or-later Live name except Live Translate, and also keeps `proactive_video` while dropping `proactive_audio` for Gemini 4 Live. The maintainer's note on the issue says the fix ships in the next release after 2.16.0. On 2026-12-09, 2.16.0 was still the latest release on PyPI and on GitHub.

A second commit, `7edd10e514` on 2026-12-08, renames the check to `_is_gemini_3_or_newer_live()`. A patch that reads the old name at import would stop the app on that release with an `AttributeError`, so the patch steps aside on two conditions: the old name is gone, or ADK's own check already accepts `gemini-4-live`. On a release carrying the fix it changes nothing, and the module can be deleted.

ADK main at `f1017e14dd`, installed beside the release and run with `ADK_PATCHES=0`, shows both halves. The patch module imports without error, and ADK's own check now accepts `gemini-4-live`:

```plaintext
no _is_gemini_3_x_live
gemini-4-live True
models/gemini-4-live True
gemini-3.1-flash-live-preview True
gemini-4-live-translate False
```

The same backend on that ADK, patch off, over two ten-scan sessions:

```plaintext
custom               9/10 #########.   0.50s  0.74s   129.1kb   35.2kb  1 silent
custom               10/10 ##########   0.65s  0.70s   129.1kb   33.6kb  clean
```

Nineteen of twenty, with no wrong counts. The one miss is a scan with no tool call, whose "two digits." was spoken during the next scan. Stock ADK 2.16.0 with the patch off scored 1/10, so the upstream fix does the patch's job.

---

#### Step 4 — Keep One Tool Call per Scan

Gemini 4 Live calls the tool again on its own result when the result is allowed to start a new turn. Ten scans with tools declared `BLOCKING`:

```plaintext
calls per scan: [1, 2, 2, 1, 3, 1, 3, 3, 3, 3] total 22
custom               10/10 ##########   0.71s  0.88s   128.7kb   51.2kb  clean
```

Every count is right (median 0.70 s), but 22 calls for 10 scans means the spoken confirmation waits behind the repeats, and one scan got no confirmation at all. The fix has two halves that only work together:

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

Each setting below opens one session directly through google-genai on `v1beta`, sends one short text turn and records the first reply or the close code. Both models run the same list:

| Setting | Gemini 3.1 Flash Live | Gemini 4 Live |
|---|---|---|
| `AUDIO` response modality | ✅ | ✅ |
| `TEXT` response modality | ❌ 1007 | ❌ 1007 |
| `proactive_audio=False` | ✅ | ❌ 1007 |
| `proactive_audio=True` | ✅ | ✅ |
| `enable_affective_dialog=True` | ❌ 1007 | ❌ 1007 |
| `thinking_level` `MINIMAL` / `HIGH` | ✅ | ✅ |
| Tool, `BLOCKING` or `NON_BLOCKING` | ✅ | ✅ |
| Voice `Charon` | ✅ | ✅ |

The three refusals, verbatim:

```plaintext
REFUSED: 1007 None. The requested combination of response modalities (TEXT) is not supported by the model.
REFUSED: 1007 None. Explicitly disabling proactive audio is not supported for this model.
REFUSED: 1007 None. Request contains an invalid argument.
```

Proactive audio is the hard break. Gemini 4 Live keeps it permanently on, and an explicit `proactive_audio=False` closes the session. Both models refuse `TEXT` output and affective dialog. Read the output transcript when you need the words, since it carries the same text as the audio.

The script is `scripts/live_config_matrix.py`, and it costs one tiny session per cell.

---

#### 🔎 Tip: Thinking Above MINIMAL Refuses Response Scheduling

Gemini 4 Live takes `thinking_level` `MINIMAL`, `LOW`, `MEDIUM` or `HIGH`. The documentation states the limit for the deeper levels: "In LOW/MEDIUM/HIGH mode: NON_BLOCKING only; scheduling is not supported."

The setup check above accepts `HIGH` with tools, because the session only fails once a tool declaration carries a scheduling mode. With the `SILENT` default from Step 4, `THINKING_LEVEL=HIGH` closed every session:

```plaintext
ERROR - APIError in live flow: 1007 None. Function response scheduling is not supported for this model.
```

The agent now checks the level before building its tools. Above `MINIMAL`, it declares them `NON_BLOCKING` and sets no scheduling:

```python
if thinks_deeply(model_id):
    for tool in tools:
        tool.behavior = types.Behavior.NON_BLOCKING
    return tools
```

With that, `HIGH` works and costs time:

```plaintext
  custom              digit 1: OK       reported=1 latency=3.55s  speech="let me scan that gesture for you."
  custom              digit 3: OK       reported=3 latency=2.88s  speech="analyzing the hand gesture."
custom               5/5 ##########   2.53s  3.55s   128.7kb   85.8kb  clean
```

Every count is right, the median detection time rises from 0.61 s to 2.53 s, and the spoken reply is mostly a filler line in place of the count. The documentation also says to track `server_content.interaction_status` at these levels, and ADK drops that field when it rebuilds server messages. This demo stays on `MINIMAL`.

---

#### Step 5 — Validate Locally

The final commit, at default settings, against the real endpoint:

```console
$ make run   # in one terminal
$ python3 scripts/scan_accuracy.py --rounds 2
  custom              digit 1: OK       reported=1 latency=0.61s  speech="one digit."
  ...
  custom              digit 1: OK       reported=1 latency=0.66s  speech=""
  ...
custom               10/10 ##########   0.62s  0.67s   128.7kb   42.0kb  clean
```

Ten correct counts, one tool call per scan, no errors in the server log, and one of the ten confirmations came back empty. The count still reached the UI for that scan; only the spoken line was missing.

---

#### Step 6 — Deploy to Cloud Run

`build.sh` and `deploy.sh` read the project from `~/project_id.txt`, and a `PROJECT_ID` in the environment now overrides it. The image builds with Cloud Build, and its install step resolves the latest releases:

```console
$ PROJECT_ID=aisprint-491218 make build
 + google-adk==2.16.0
 + google-genai==3.7.0
 + websockets==17.4
ID                                    CREATE_TIME                DURATION  ...  STATUS
ba38bfe9-379c-4c5c-b1d7-ef650b6b4aa6  2026-12-07T00:23:07+00:00  54S       ...  SUCCESS
```

The deploy stores the API key in Secret Manager and passes it to the service with `--set-secrets`:

```console
$ PROJECT_ID=aisprint-491218 make deploy
Service [biometric-scout-gemini4] revision [biometric-scout-gemini4-00001-ckv] has been deployed and is serving 100 percent of traffic.
Service URL: https://biometric-scout-gemini4-289270257791.us-central1.run.app
WARNING: deployed with an open WebSocket origin policy.
```

The open origin policy is deliberate for a short-lived demo. Set `ALLOWED_ORIGINS` to the service URL for anything that stays up.

---

#### Step 7 — Validate on Cloud Run

The same ten scans, pointed at the deployed service:

```console
$ python3 scripts/scan_accuracy.py --url wss://biometric-scout-gemini4-289270257791.us-central1.run.app --rounds 2
custom               10/10 ##########   0.74s  0.85s   128.7kb   32.6kb  clean
```

Ten correct counts, one call per scan, every confirmation spoken, and a median of 0.72 s, a tenth of a second slower than the local run with the network hop added. The service's Cloud Run log has no errors in 233 lines.

Then the real UI, in Chrome, with a webcam and the wake word by voice. The service log for that session:

```plaintext
GEMINI TRANSCRIPT: Ready.
USER TEXT: scan (heard: 'scan')
[SERVER-SIDE TOOL EXECUTION] DIGIT DETECTED: 5
GEMINI TRANSCRIPT: Five digits.
USER TEXT: scan (heard: 'scan')
[SERVER-SIDE TOOL EXECUTION] DIGIT DETECTED: 4
GEMINI TRANSCRIPT: Four digits.
...
USER TEXT: scan (heard: 'scan')
[SERVER-SIDE TOOL EXECUTION] DIGIT DETECTED: 3
```

Six spoken scans, six detections and one tool call each, and the round completed on the sixth match. The browser's telemetry panel showed the context as image 3.0k, text 967, audio 179, so the frames are reaching the model.

---

#### Step 8 — Tear It Down

The service runs with `--min-instances=1`, so it bills while idle. Delete it and its image when the demo is over:

```console
$ gcloud run services delete biometric-scout-gemini4 --project aisprint-491218 --region us-central1 --quiet
Deleted service [biometric-scout-gemini4].
$ gcloud container images delete gcr.io/aisprint-491218/biometric-scout-gemini4@sha256:45f5... --force-delete-tags --quiet
Deleted [gcr.io/aisprint-491218/biometric-scout-gemini4@sha256:45f52341f473a5d283693a64cfa7662dadbf155ddd4918cca550fbef2dcdad3b].
```

The Secret Manager secret stays, since other services in the project share it.

---

#### Step 9 — Re-run on the Latest Releases

On 2026-12-09 the unpinned install brought google-genai 3.8.0, FastAPI 0.166.0, Uvicorn 0.56.0 and websockets 17.4, with ADK 2.16.0 still the latest. Cloud Build resolved the same set:

```console
$ PROJECT_ID=aisprint-491218 make build
 + fastapi==0.166.0
 + google-adk==2.16.0
 + google-genai==3.8.0
 + uvicorn==0.56.0
 + websockets==17.4
```

The ten-scan check, locally and then against the redeployed service:

```console
$ python3 scripts/scan_accuracy.py --rounds 2
custom               10/10 ##########   0.66s  0.74s   129.1kb   66.8kb  clean
$ python3 scripts/scan_accuracy.py --url wss://biometric-scout-gemini4-289270257791.us-central1.run.app --rounds 2
custom               10/10 ##########   0.67s  0.72s   129.1kb   32.0kb  clean
```

Both ran one tool call per scan. On Cloud Run every confirmation was spoken, and the service log has no errors in 146 lines.

Then the real UI in Chrome against the deployed service, six rounds of four scans. The page's camera was a canvas drawing the same five hand images, and its speech recognizer was a stand-in that hears "scan", so the app's own wake-word, scan-queue and socket code ran unchanged. Each pose went up 2.5 s before its scan:

```plaintext
round  sequence  held for ~12 s   shown -> reported            outcome
1      2 5 4 3   1                2->1  5->5  4->4  3->3       failed
2      5 1 3 2   3 (~5 s)         5->5  1->1  3->3  2->2       complete
3      5 3 4 1   1                5->1  3->3  4->4  1->1       failed
4      3 2 1 5   3                3->3  2->2  1->1  5->5       complete
5      3 4 2 1   2                3->3  4->4  2->2  1->1       complete
6      4 1 3 5   1                4->4  1->1  3->3  5->5       complete
```

Twenty-two of twenty-four, one tool call per scan. Both misses were a round's first scan, each reporting the one-finger pose held before it. Round 6 repeated that setup and read every scan correctly, so the cause is unconfirmed.

The service and its image were deleted again afterwards.

---

#### Compare and Contrast

Same backend, same ADK 2.16.0, same ten scans per row:

| | Gemini 3.1 Flash Live | Gemini 4 Live, patched | Gemini 4 Live, stock ADK |
|---|---|---|---|
| Correct counts | 🥇 10/10 | 🥇 10/10 | 1/10 |
| Tool calls for 10 scans | 🥇 10 | 🥇 10 | 10 |
| Median scan to `report_digit` | 0.62 s | 0.61 s | 0.35 s |
| Slowest scan | 0.66 s | 0.68 s | 0.51 s |
| Needs `SILENT` + confirmation prompt | no | yes | yes |
| Needs the ADK patch | no | yes | — |

The stock-ADK row answers fastest because it has the least to look at.

---

#### So, Which One?

For this demo, Gemini 4 Live with the patch. It matches Gemini 3.1 Flash Live on accuracy, calls and speed (an exact McNemar test gives p = 1.0 on accuracy, and a signed-rank test p = 1.0 on per-scan latency), it is the model the documentation now points to, and the two pieces it needs (one module and one scheduling rule) are small and isolated.

Gemini 3.1 Flash Live is the choice for a project that cannot carry a patch: stock ADK drives it correctly, and it needs no scheduling help to stay at one call per scan.

---

#### What Did Not Change

The three server-side tools, context window compression, Secret Manager for the key and the Cloud Run deployment all came through unchanged. The ADK 2.x rules from the previous article still hold: a plain `Agent`, no hand-appended session events, `auto_create_session=True`, and `user_id`/`session_id` passed to `run_live()`.

---

#### So What Really Changed?

- **The model id** is `models/gemini-4-live`, passed to the agent as a `Gemini` instance because the registry rejects the prefixed name.
- **A short patch** teaches ADK's name check about Gemini 4 Live. Without it the demo scores 1/10.
- **Tool results are `SILENT`**, paired with a first-call confirmation prompt, to hold one call per scan.
- **Deeper thinking switches the tools to `NON_BLOCKING`** with no scheduling, since the model refuses scheduling above `MINIMAL`.
- **`proactive_audio=False` must never be sent.** Gemini 4 Live refuses it at setup.
- **Model listing asks for `v1beta`**, because google-genai 3.x defaults to `v1`.
- **Every dependency installs unpinned at its latest release**, with no deprecation warnings from ADK, google-genai, FastAPI, Uvicorn or websockets.

---

#### Summary

The goal of this article was to move a working Gemini Live agent from Gemini 3.1 Flash Live on ADK 2.6.3 to Gemini 4 Live on ADK 2.16.0. The key to the solution was measuring what the model receives, since every offline test passes while stock ADK sends Gemini 4 Live video it never sees. The results were:

- 🟢 **Gemini 4 Live with the patch scores 10/10** with one tool call per scan, a 0.61 s median and every confirmation spoken.
- ❌ **Stock ADK 2.16.0 scores 1/10 on Gemini 4 Live.** Its Live protocol check matches `gemini-3.` names only, unchanged since 2.6.3.
- ❌ **`THINKING_LEVEL=HIGH` with `SILENT` scheduling closes every session** with a 1007, until the tools switch to `NON_BLOCKING` with no scheduling.
- ⚠️ **`HIGH` thinking works but costs 2.53 s median per detection** and mostly speaks filler in place of the count.
- ⚠️ **google-genai 3.x lists no Live models** unless the client asks for `v1beta`.
- 🟢 **The dependency upgrade itself was clean**: 74 tests and zero deprecation warnings on ADK 2.16.0.
- 🟢 **It holds on Cloud Run**: 10/10 with one call per scan through the deployed service, and six of six voice scans in a real browser session.
- ⚠️ **One local confirmation in ten came back empty** while its count still reached the UI.
- 🟢 **The latest releases hold**: google-genai 3.8.0, FastAPI 0.166.0 and Uvicorn 0.56.0 scored 10/10 locally and 10/10 on Cloud Run.
- ⚠️ **The browser read 22 of 24** across six rounds on Cloud Run; both misses were a first scan reporting the pose held before it.
- 🟢 **ADK fixed the name check upstream** on 2026-12-07 (commit `416c5e03fc`). ADK main with the patch off scored 19 of 20, and the patch steps aside on its own once the fix ships.

Scope: one backend on one Linux machine and one Cloud Run service in us-central1, against the Gemini API with an API key, scoring five hand images through `scripts/scan_accuracy.py`, plus one browser session on the deployed service whose counts were judged by the person holding up the fingers. Each condition is one session of ten scans (five for `HIGH` thinking), run once on 2026-12-06. Step 9 and the ADK main runs are from 2026-12-09; there the browser's camera and speech recognizer were stand-ins feeding the five hand images and the word "scan", and ADK main is an unreleased commit. Ten scans bound accuracy loosely: 10/10 has a 95% Wilson interval of 72.2% to 100%, and 1/10 one of 1.8% to 40.4%, so the patch result is clear (exact McNemar p = 0.0039) while 10/10 against 9/10 would be indistinguishable. Medians in the text are true medians; the scoring script's summary line prints the upper of the two middle values, so its pasted output can read a hundredth of a second higher. The scoring images are static, so the runs measure counting a held pose.

The strategy for moving a Gemini Live agent to a new model and ADK release was validated with an incremental step by step approach.

---

#### References

- [Gemini Live API overview, AI Studio](https://aistudio.google.com/docs/live-api)
- [Live API capabilities guide](https://aistudio.google.com/docs/live-api/capabilities)
- [Gemini 4 Live model page](https://aistudio.google.com/docs/models/gemini-4-live)
- [google/adk-python issue #8494: Live models after Gemini 3.x get the legacy realtime protocol](https://github.com/google/adk-python/issues/8494)
- [Do I Still Need a Monkey Patch for Gemini Live?](https://dev.to/gde/do-i-still-need-a-monkey-patch-for-gemini-live-4c3e)
- [Source for this article: level_3_gemini4](https://github.com/xbill9/way-back-home/tree/main/level_3_gemini4)
