"""Which Live model this process talks to, and what that model changes.

Everything that depends on *which* Live model is in use lives here, so main.py
and agent.py can ask a question instead of pattern-matching model names in
three places.

Production is `models/gemini-4-live` (Gemini 4 Live, announced 2026-12-02).
Measured against the real endpoint on 2026-12-05 with a `~/gemini.key` key:

    response_modalities=["TEXT"]          1007, AUDIO is the only modality
    proactivity.proactive_audio=False     1007 "Explicitly disabling proactive
                                          audio is not supported"
    enable_affective_dialog=True          1007 "invalid argument"
    thinking_config MINIMAL / HIGH        accepted; HIGH audibly thinks first
    tools, BLOCKING and NON_BLOCKING      accepted
    speech_config voice "Charon"          accepted

That is walkie-talkie's rule set plus thinking, which walkie-talkie refused.

ADK 2.8.0 decides how to speak the Live protocol from the model *name*:
`_is_gemini_3_x_live()` means "starts with `gemini-3.` and contains `-live`",
which `gemini-4-live` fails. See `Gemini4LiveGemini`.
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import AsyncGenerator

from google.adk.models.base_llm_connection import BaseLlmConnection
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_request import LlmRequest
from google.genai import types

GEMINI_4_LIVE = "models/gemini-4-live"
DEFAULT_MODEL_ID = GEMINI_4_LIVE

# `adk run` drives generateContent, which every Live-only model 404s on.
CLI_FALLBACK_MODEL = "gemini-2.5-flash"

# MINIMAL keeps the reasoning budget as close to zero as the model allows: this
# demo counts fingers, and HIGH spends its first second saying "Let me think
# about that."
DEFAULT_THINKING_LEVEL = "MINIMAL"


def normalize_model_id(model_id: str) -> str:
    """Strip quotes/whitespace and add the `models/` prefix to Gemini 4 Live ids."""
    candidate = model_id.strip().strip('"').strip("'")
    if candidate.startswith("gemini-4") and "-live" in candidate:
        return f"models/{candidate}"
    return candidate


def _bare_name(model_id: str) -> str:
    return normalize_model_id(model_id).removeprefix("models/")


def is_gemini_4_live(model_id: str) -> bool:
    """A Gemini 4 Live conversation model (not Live Translate).

    These share one rule set: AUDIO only, proactive audio always on, and the
    3.x Live wire behaviour that ADK does not select for them by name.
    """
    name = _bare_name(model_id)
    return name.startswith("gemini-4") and "-live" in name and "translate" not in name


def supports_thinking(model_id: str) -> bool:
    """Whether the model accepts thinking_config."""
    return is_gemini_4_live(model_id)


def is_live_only(model_id: str) -> bool:
    """Whether the model speaks bidiGenerateContent and nothing else."""
    return "live" in normalize_model_id(model_id)


def get_model_id() -> str:
    """The model id for this process.

    `MODEL_ID` wins when set. The exception is `adk run`, which uses
    generateContent: a Live-only model 404s there, so the CLI falls back to a
    model that speaks both. `make testadk` therefore exercises a different
    model than production -- set MODEL_ID to a non-Live model to pick your own.
    """
    is_adk_run = any("adk" in arg.lower() for arg in sys.argv) and "run" in sys.argv
    model_id = normalize_model_id(os.getenv("MODEL_ID", "")) or DEFAULT_MODEL_ID

    if is_adk_run and is_live_only(model_id):
        return CLI_FALLBACK_MODEL
    return model_id


class Gemini4LiveGemini(Gemini):
    """`Gemini` with the Gemini 3.x Live wire behaviour forced on.

    ADK infers that behaviour from the model name, and `gemini-4-live` does not
    start with `gemini-3.`, so without this every 3.x branch in
    `GeminiLlmConnection` takes the legacy path:

    * realtime media goes out as `send_realtime_input(media=...)` instead of
      the split `audio=` / `video=` fields;
    * tool calls are buffered until `turn_complete` instead of being yielded
      as they arrive, which strands a call that lands after turn_complete;
    * input transcription is accumulated as partials rather than taken as the
      single final event.

    The flag is computed in `GeminiLlmConnection.__init__` from the model name
    and never read from config, so the seam is one assignment on the connection
    ADK just built. A subclass, not a patch. Delete it once ADK recognises
    `gemini-4-*-live`.
    """

    @contextlib.asynccontextmanager
    async def connect(
        self, llm_request: LlmRequest
    ) -> AsyncGenerator[BaseLlmConnection, None]:
        async with super().connect(llm_request) as connection:
            connection._is_gemini_3_x_live = True
            yield connection


def build_live_model(model_id: str) -> str | Gemini:
    """The value to hand to `Agent(model=...)`.

    Gemini 4 Live ids get the subclass above; everything else stays a string,
    resolved by ADK's registry as before.
    """
    model_id = normalize_model_id(model_id)
    if is_gemini_4_live(model_id):
        return Gemini4LiveGemini(model=model_id)
    return model_id


def build_generate_content_config(
    model_id: str,
) -> types.GenerateContentConfig | None:
    """Per-model generation config, or None to leave ADK's default alone.

    `RunConfig` has no `thinking_config` field, but `Gemini.connect()` copies
    `llm_request.config.thinking_config` into the LiveConnectConfig, and
    `llm_request.config` is the agent's `generate_content_config`. That is the
    only route to thinking_config in a live session.
    """
    if not supports_thinking(model_id):
        return None
    # Read at call time, not import time: agent.py calls load_dotenv() after
    # importing this module.
    thinking_level = os.getenv("THINKING_LEVEL", DEFAULT_THINKING_LEVEL).strip().upper()
    return types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level=thinking_level),
    )
