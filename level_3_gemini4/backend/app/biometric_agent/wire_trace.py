"""Diagnostic trace of the Gemini Live socket. Inert unless WIRE_TRACE is set.

Wraps google-genai's `AsyncSession` at the WebSocket boundary, below ADK, so
the trace records what actually went over the wire whatever ADK decided to do.
One JSON object per line in the file named by WIRE_TRACE:

  out  every client message: which field carried it (realtimeInput.video,
       realtimeInput.mediaChunks, realtimeInput.text, clientContent,
       toolResponse, ...), plus the JPEG's sha1 so a frame can be matched to a
       fixture image
  in   every server message: usageMetadata with its per-modality prompt
       tokens, toolCall, turnComplete / generationComplete / interrupted, and
       transcription text

Two switches rewrite outgoing messages, so the differences between ADK's two
Live paths can be measured one at a time:

  WIRE_FORCE_VIDEO=video   realtimeInput.mediaChunks[image] -> realtimeInput.video
  WIRE_FORCE_VIDEO=media   realtimeInput.video -> realtimeInput.mediaChunks
  WIRE_FORCE_TEXT=realtime clientContent{one user text, turnComplete} -> realtimeInput.text
  WIRE_FORCE_TEXT=client   realtimeInput.text -> clientContent{..., turnComplete: true}

Never set any of these in a deployment.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time

PATH = os.getenv("WIRE_TRACE", "").strip() or None
FORCE_VIDEO = os.getenv("WIRE_FORCE_VIDEO", "").strip().lower() or None
FORCE_TEXT = os.getenv("WIRE_FORCE_TEXT", "").strip().lower() or None
# Directory to keep one copy of every distinct image sent, named by the same
# hash the trace records, so a frame in any session can be looked at later.
# (DEBUG_FRAME_DIR numbers frames per connection and overwrites across rounds.)
FRAMES = os.getenv("WIRE_FRAMES", "").strip() or None

_lock = threading.Lock()
_t0 = time.monotonic()


def _write(record: dict) -> None:
    record["t"] = round(time.monotonic() - _t0, 3)
    with _lock, open(PATH, "a") as fh:
        fh.write(json.dumps(record) + "\n")


def _sha(data_b64: str | None) -> str | None:
    if not data_b64:
        return None
    # google-genai encodes bytes as URL-safe base64; accept either alphabet.
    try:
        raw = base64.b64decode(
            data_b64.replace("-", "+").replace("_", "/"), validate=True
        )
    except Exception:
        return None
    sha = hashlib.sha1(raw).hexdigest()[:12]
    if FRAMES and raw[:2] == b"\xff\xd8":
        path = os.path.join(FRAMES, f"{sha}.jpg")
        if not os.path.exists(path):
            os.makedirs(FRAMES, exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(raw)
    return sha


def _rewrite(msg: dict) -> dict:
    ri = msg.get("realtime_input") or msg.get("realtimeInput")
    key = "realtime_input" if "realtime_input" in msg else "realtimeInput"
    if ri is not None and FORCE_VIDEO == "video":
        chunks = ri.get("media_chunks") or ri.get("mediaChunks")
        if chunks and len(chunks) == 1:
            mime = chunks[0].get("mime_type") or chunks[0].get("mimeType") or ""
            if mime.startswith("image/"):
                return {key: {"video": chunks[0]}}
    if ri is not None and FORCE_VIDEO == "media" and ri.get("video"):
        # The key google-genai itself writes for send_realtime_input(media=...).
        return {key: {"mediaChunks": [ri["video"]]}}
    if ri is not None and FORCE_TEXT == "client" and ri.get("text"):
        return {
            "client_content": {
                "turns": [{"role": "user", "parts": [{"text": ri["text"]}]}],
                "turn_complete": True,
            }
        }
    cc = msg.get("client_content") or msg.get("clientContent")
    if cc is not None and FORCE_TEXT == "realtime":
        turns = cc.get("turns") or []
        tc = cc.get("turn_complete", cc.get("turnComplete"))
        if (
            tc
            and len(turns) == 1
            and len(turns[0].get("parts") or []) == 1
            and turns[0]["parts"][0].get("text")
        ):
            return {"realtime_input": {"text": turns[0]["parts"][0]["text"]}}
    return msg


def _describe_out(msg: dict) -> dict:
    rec: dict = {"dir": "out"}
    for top, body in msg.items():
        rec["msg"] = top
        if not isinstance(body, dict):
            continue
        if top in ("realtime_input", "realtimeInput"):
            for field, value in body.items():
                rec["field"] = field
                if field in ("video", "audio"):
                    rec["mime"] = value.get("mime_type") or value.get("mimeType")
                    rec["sha"] = _sha(value.get("data"))
                elif field in ("media_chunks", "mediaChunks"):
                    rec["mime"] = value[0].get("mime_type") or value[0].get("mimeType")
                    rec["sha"] = _sha(value[0].get("data"))
                elif field == "text":
                    rec["text"] = value
        elif top in ("client_content", "clientContent"):
            turns = body.get("turns") or []
            rec["text"] = " | ".join(
                p.get("text", "") for t in turns for p in t.get("parts", [])
            )
            rec["turn_complete"] = body.get("turn_complete", body.get("turnComplete"))
        elif top in ("tool_response", "toolResponse"):
            frs = body.get("function_responses") or body.get("functionResponses") or []
            rec["tool"] = [fr.get("name") for fr in frs]
            rec["scheduling"] = [
                (fr.get("scheduling") or (fr.get("response") or {}).get("scheduling"))
                for fr in frs
            ]
    return rec


def _describe_in(raw: dict) -> dict | None:
    rec: dict = {"dir": "in"}
    um = raw.get("usageMetadata")
    if um:
        rec["prompt_tokens"] = um.get("promptTokenCount")
        rec["by_modality"] = {
            d.get("modality"): d.get("tokenCount")
            for d in um.get("promptTokensDetails") or []
        }
    tc = raw.get("toolCall")
    if tc:
        rec["tool_call"] = [
            {"name": fc.get("name"), "args": fc.get("args")}
            for fc in tc.get("functionCalls") or []
        ]
    sc = raw.get("serverContent") or {}
    for flag in ("turnComplete", "generationComplete", "interrupted"):
        if sc.get(flag):
            rec[flag] = True
    ot = (sc.get("outputTranscription") or {}).get("text")
    if ot:
        rec["out_text"] = ot
    it = (sc.get("inputTranscription") or {}).get("text")
    if it:
        rec["in_text"] = it
    audio = sum(
        len(p.get("inlineData", {}).get("data", ""))
        for p in (sc.get("modelTurn") or {}).get("parts") or []
    )
    if audio:
        rec["audio_b64_chars"] = audio
    if raw.get("setupComplete") is not None:
        rec["setup_complete"] = True
    if raw.get("goAway"):
        rec["go_away"] = raw["goAway"]
    return rec if len(rec) > 1 else None


def install() -> bool:
    if not PATH:
        return False
    from google.genai import live

    if getattr(live.AsyncSession, "_wire_trace_installed", False):
        return True
    original_init = live.AsyncSession.__init__

    def __init__(self, api_client, websocket, *args, **kwargs):
        original_init(self, api_client, websocket, *args, **kwargs)
        ws_send = websocket.send
        ws_recv = websocket.recv

        async def send(message, *a, **k):
            if isinstance(message, str):
                try:
                    msg = json.loads(message)
                except ValueError:
                    msg = None
                if isinstance(msg, dict):
                    msg = _rewrite(msg)
                    message = json.dumps(msg)
                    _write(_describe_out(msg))
            return await ws_send(message, *a, **k)

        async def recv(*a, **k):
            raw = await ws_recv(*a, **k)
            try:
                parsed = json.loads(raw)
                rec = _describe_in(parsed) if isinstance(parsed, dict) else None
                if rec:
                    _write(rec)
            except Exception:
                pass
            return raw

        websocket.send = send
        websocket.recv = recv
        _write(
            {
                "dir": "session",
                "event": "open",
                "force_video": FORCE_VIDEO,
                "force_text": FORCE_TEXT,
            }
        )

    live.AsyncSession.__init__ = __init__
    live.AsyncSession._wire_trace_installed = True
    return True


install()
