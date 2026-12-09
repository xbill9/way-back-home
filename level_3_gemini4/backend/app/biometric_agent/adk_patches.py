"""Monkey patches for google-adk. Applied on import; idempotent.

Project rule (CLAUDE.md): when an ADK release mishandles something, patch it
here and keep the new version. Never pin a package back. Each patch names the
ADK version it was written against and the upstream behaviour it corrects, so
it can be deleted the moment upstream catches up.

Patch 1: teach ADK that Gemini 4 Live is a 3.x-generation Live model.
---------------------------------------------------------------------
Written against google-adk 2.16.0 (latest on PyPI, 2026-12-06).

`google.adk.utils.model_name_utils._is_gemini_3_x_live()` decides by *name*:
"starts with `gemini-3.` and contains `-live`". `gemini-4-live` fails it, so
ADK drives Gemini 4 Live as a legacy (2.5-era) Live model. Two call sites read
the check, both through the module attribute, so rebinding it covers both:

* `models/gemini_llm_connection.py` -- realtime media goes out as
  `send_realtime_input(media=)` instead of split `audio=`/`video=`; tool calls
  are buffered until `turn_complete` instead of yielded as they arrive (a
  `report_digit` landing after turn_complete would be stranded); input
  transcription is accumulated as partials.
* `flows/llm_flows/basic.py` -- for 3.x models ADK drops
  `enable_affective_dialog` and `proactivity` from the connect config. Gemini 4
  Live refuses both at setup with 1007, so without this a RunConfig that sets
  either kills every session.

Live Translate models keep ADK's own handling: ADK gives
`gemini-3.5-live-translate` a separate path, and `gemini-4-live-translate` has
not been exercised here.

Upstream: https://github.com/google/adk-python/issues/8494, closed 2026-12-07 by
commit 416c5e03fc ("use the Gemini 3 Live handling for Gemini 4 and later Live
models"), which ships in the first release after 2.16.0. This wrapper asks ADK's
own check first, so on that release it is a no-op: delete this patch then.
"""

from __future__ import annotations

import os

from google.adk.utils import model_name_utils

_ORIGINAL_IS_GEMINI_3_X_LIVE = model_name_utils._is_gemini_3_x_live


def _is_gemini_3_x_or_later_live(model_string: str | None) -> bool:
    if _ORIGINAL_IS_GEMINI_3_X_LIVE(model_string):
        return True
    if not model_string:
        return False
    name = model_name_utils.extract_model_name(model_string)
    return name.startswith("gemini-4") and "-live" in name and "translate" not in name


def apply() -> None:
    """Rebind ADK's Live-generation check. Safe to call more than once.

    `ADK_PATCHES=0` skips it, for measuring what the patch changes; never set it
    in a deployment.
    """
    if os.getenv("ADK_PATCHES", "1").strip() == "0":
        return
    if model_name_utils._is_gemini_3_x_live is not _is_gemini_3_x_or_later_live:
        model_name_utils._is_gemini_3_x_live = _is_gemini_3_x_or_later_live


apply()
