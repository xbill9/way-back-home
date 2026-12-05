"""Model-selection rules for Gemini 4 Live.

Hermetic: every function here is pure apart from reading MODEL_ID, so nothing
in this file opens a socket or needs a key. What it cannot check is whether the
endpoint actually accepts what these rules produce -- `make test` stubs
`run_live()`. The feature matrix below was measured against the real endpoint
on 2026-12-05; see the live_models.py docstring.
"""

import os
import sys
import unittest
from unittest import mock

from google.adk.models.google_llm import Gemini
from google.genai import types

from .live_models import (
    CLI_FALLBACK_MODEL,
    DEFAULT_MODEL_ID,
    GEMINI_4_LIVE,
    Gemini4LiveGemini,
    build_generate_content_config,
    build_live_model,
    get_model_id,
    is_gemini_4_live,
    normalize_model_id,
    supports_thinking,
)

PRE_4 = "gemini-3.1-flash-live-preview"
TRANSLATE = "models/gemini-4-live-translate"


class TestModelIdResolution(unittest.TestCase):
    def test_default_is_gemini_4_live(self):
        with (
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch.object(sys, "argv", ["pytest"]),
        ):
            os.environ.pop("MODEL_ID", None)
            self.assertEqual(get_model_id(), GEMINI_4_LIVE)
        self.assertEqual(DEFAULT_MODEL_ID, GEMINI_4_LIVE)

    def test_bare_name_gets_the_models_prefix(self):
        self.assertEqual(normalize_model_id("gemini-4-live"), GEMINI_4_LIVE)
        self.assertEqual(normalize_model_id('"gemini-4-live"'), GEMINI_4_LIVE)
        self.assertEqual(normalize_model_id(" gemini-2.5-flash "), "gemini-2.5-flash")

    def test_env_override_is_respected(self):
        with (
            mock.patch.dict(os.environ, {"MODEL_ID": "gemini-2.5-flash"}),
            mock.patch.object(sys, "argv", ["pytest"]),
        ):
            self.assertEqual(get_model_id(), "gemini-2.5-flash")

    def test_adk_run_falls_back_off_every_live_only_model(self):
        """`adk run` drives generateContent, which Live-only models 404 on.

        This used to key off one hardcoded model name, so an explicit
        MODEL_ID=<some other live model> sailed past it into a 404.
        """
        for model in (GEMINI_4_LIVE, TRANSLATE, PRE_4):
            with (
                self.subTest(model=model),
                mock.patch.dict(os.environ, {"MODEL_ID": model}),
                mock.patch.object(sys, "argv", ["/usr/bin/adk", "run", "."]),
            ):
                self.assertEqual(get_model_id(), CLI_FALLBACK_MODEL)

    def test_adk_run_keeps_a_model_that_speaks_generate_content(self):
        with (
            mock.patch.dict(os.environ, {"MODEL_ID": "gemini-2.5-flash"}),
            mock.patch.object(sys, "argv", ["/usr/bin/adk", "run", "."]),
        ):
            self.assertEqual(get_model_id(), "gemini-2.5-flash")


class TestCapabilityMatrix(unittest.TestCase):
    def test_gemini_4_live_membership(self):
        self.assertTrue(is_gemini_4_live(GEMINI_4_LIVE))
        self.assertTrue(is_gemini_4_live("gemini-4-live"))
        self.assertFalse(is_gemini_4_live(TRANSLATE))
        self.assertFalse(is_gemini_4_live(PRE_4))
        self.assertFalse(is_gemini_4_live("gemini-4-neon"))

    def test_gemini_4_live_thinks(self):
        self.assertTrue(supports_thinking(GEMINI_4_LIVE))
        self.assertFalse(supports_thinking(PRE_4))


class TestModelConstruction(unittest.TestCase):
    def test_gemini_4_live_becomes_an_instance(self):
        model = build_live_model(GEMINI_4_LIVE)
        self.assertIsInstance(model, Gemini4LiveGemini)
        self.assertEqual(model.model, GEMINI_4_LIVE)

    def test_other_ids_stay_strings(self):
        """Unchanged path: ADK resolves the name exactly as it did before."""
        self.assertEqual(build_live_model(PRE_4), PRE_4)

    def test_wrapper_forces_the_gemini_3_x_live_protocol(self):
        """Without this, tool calls are buffered until turn_complete.

        ADK selects the 3.x path by name (`gemini-3.` prefix), which
        `gemini-4-live` fails.
        """
        self.assertTrue(issubclass(Gemini4LiveGemini, Gemini))

        captured = {}

        class FakeConnection:
            _is_gemini_3_x_live = False

        import contextlib

        @contextlib.asynccontextmanager
        async def fake_connect(self, llm_request):
            yield FakeConnection()

        async def run():
            with mock.patch.object(Gemini, "connect", fake_connect):
                async with Gemini4LiveGemini(model=GEMINI_4_LIVE).connect(None) as conn:
                    captured["flag"] = conn._is_gemini_3_x_live

        import asyncio

        asyncio.run(run())
        self.assertTrue(captured["flag"])

    def test_thinking_config_defaults_to_minimal(self):
        self.assertIsNone(build_generate_content_config(PRE_4))

        config = build_generate_content_config(GEMINI_4_LIVE)
        self.assertEqual(
            config.thinking_config.thinking_level, types.ThinkingLevel.MINIMAL
        )

    def test_thinking_level_is_tunable(self):
        with mock.patch.dict(os.environ, {"THINKING_LEVEL": "high"}):
            config = build_generate_content_config(GEMINI_4_LIVE)
        self.assertEqual(
            config.thinking_config.thinking_level, types.ThinkingLevel.HIGH
        )


if __name__ == "__main__":
    unittest.main()
