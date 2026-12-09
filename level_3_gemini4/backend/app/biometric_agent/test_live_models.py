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
    def test_gemini_4_live_becomes_a_plain_gemini_instance(self):
        """ADK's registry rejects the `models/`-prefixed id, so hand it an instance."""
        model = build_live_model(GEMINI_4_LIVE)
        self.assertIs(type(model), Gemini)
        self.assertEqual(model.model, GEMINI_4_LIVE)

    def test_other_ids_stay_strings(self):
        """Unchanged path: ADK resolves the name exactly as it did before."""
        self.assertEqual(build_live_model(PRE_4), PRE_4)


def _live_check_name() -> str:
    """ADK 2.16.0 calls it `_is_gemini_3_x_live`; main renamed it (7edd10e514)."""
    from google.adk.utils import model_name_utils as u

    for name in ("_is_gemini_3_x_live", "_is_gemini_3_or_newer_live"):
        if hasattr(u, name):
            return name
    raise AssertionError("ADK has neither Live-generation check; re-read ADK")


def _patch_targets_this_adk() -> bool:
    from . import adk_patches

    return adk_patches._ORIGINAL_IS_GEMINI_3_X_LIVE is not None


class TestAdkPatch(unittest.TestCase):
    """adk_patches: ADK 2.16.0 picks the 3.x Live protocol by a `gemini-3.` name check.

    The first two tests hold on any ADK, patched or fixed upstream; the rest only
    mean something while the patch is the thing doing the work.
    """

    def test_check_accepts_gemini_4_live_and_keeps_the_rest(self):
        from google.adk.utils import model_name_utils as u

        check = getattr(u, _live_check_name())
        for name in (GEMINI_4_LIVE, "gemini-4-live", PRE_4, "gemini-3.8-live"):
            with self.subTest(name=name):
                self.assertTrue(check(name))
        for name in (
            TRANSLATE,
            "gemini-3.5-live-translate-preview",
            "gemini-2.5-flash-native-audio-latest",
            "gemini-4-neon",
            None,
        ):
            with self.subTest(name=name):
                self.assertFalse(check(name))

    def test_real_connection_takes_the_3_x_path(self):
        """Without this, tool calls are buffered until turn_complete."""
        from google.adk.models.gemini_llm_connection import GeminiLlmConnection

        conn = GeminiLlmConnection(gemini_session=object(), model_version=GEMINI_4_LIVE)
        self.assertTrue(getattr(conn, _live_check_name()))

    def test_both_adk_call_sites_see_the_patch(self):
        """Both read the check through the module attribute, not a local copy."""
        if not _patch_targets_this_adk():
            self.skipTest("this ADK carries the upstream fix; the patch is inert")
        from google.adk.flows.llm_flows import basic
        from google.adk.models import gemini_llm_connection

        from . import adk_patches

        patched = adk_patches._is_gemini_3_x_or_later_live
        self.assertIs(basic.model_name_utils._is_gemini_3_x_live, patched)
        self.assertIs(
            gemini_llm_connection.model_name_utils._is_gemini_3_x_live, patched
        )

    def test_apply_is_idempotent(self):
        if not _patch_targets_this_adk():
            self.skipTest("this ADK carries the upstream fix; the patch is inert")
        from google.adk.utils import model_name_utils as u

        from . import adk_patches

        adk_patches.apply()
        adk_patches.apply()
        self.assertIs(u._is_gemini_3_x_live, adk_patches._is_gemini_3_x_or_later_live)

    def test_import_survives_the_upstream_rename(self):
        """The fixed ADK has no `_is_gemini_3_x_live`; importing must not raise."""
        import importlib

        from google.adk.utils import model_name_utils as u

        from . import adk_patches

        had = hasattr(u, "_is_gemini_3_x_live")
        saved = adk_patches._ORIGINAL_IS_GEMINI_3_X_LIVE
        current = getattr(u, "_is_gemini_3_x_live", None)
        try:
            if had:
                delattr(u, "_is_gemini_3_x_live")
            importlib.reload(adk_patches)
            self.assertFalse(adk_patches.needed())
            self.assertFalse(hasattr(u, "_is_gemini_3_x_live"))
        finally:
            if had:
                u._is_gemini_3_x_live = saved
                importlib.reload(adk_patches)
                self.assertIs(type(current), type(u._is_gemini_3_x_live))

    def test_steps_aside_when_adk_already_accepts_gemini_4(self):
        from . import adk_patches

        with mock.patch.object(
            adk_patches, "_ORIGINAL_IS_GEMINI_3_X_LIVE", lambda name: True
        ):
            self.assertFalse(adk_patches.needed())


class TestThinkingConfig(unittest.TestCase):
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
