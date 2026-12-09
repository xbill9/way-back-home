#!/usr/bin/env python3
"""Which LiveConnectConfig settings each Live model accepts. **Billed** (tiny).

One connection per (model, setting): connect, send one short text turn, and
record the first server message or the close error. The SDK talks to the API
directly (no ADK), on v1beta, so the answer is the API's and not the
framework's.

    GOOGLE_API_KEY=... ./scripts/live_config_matrix.py [--models m1,m2] [--out file]
"""

import argparse
import asyncio
import datetime
import os
import sys

import google.genai
from google import genai
from google.genai import types

REPORT_DIGIT = types.FunctionDeclaration(
    name="report_digit",
    description="Report how many fingers are held up.",
    parameters=types.Schema(
        type="OBJECT",
        properties={"count": types.Schema(type="INTEGER")},
        required=["count"],
    ),
)


def tool(behavior=None):
    decl = REPORT_DIGIT.model_copy()
    if behavior:
        decl.behavior = behavior
    return [types.Tool(function_declarations=[decl])]


def cases():
    audio = {"response_modalities": ["AUDIO"]}
    return [
        ("AUDIO response modality", audio),
        ("TEXT response modality", {"response_modalities": ["TEXT"]}),
        (
            "proactive_audio=False",
            {**audio, "proactivity": types.ProactivityConfig(proactive_audio=False)},
        ),
        (
            "proactive_audio=True",
            {**audio, "proactivity": types.ProactivityConfig(proactive_audio=True)},
        ),
        ("enable_affective_dialog=True", {**audio, "enable_affective_dialog": True}),
        (
            "thinking_level=MINIMAL",
            {
                **audio,
                "thinking_config": types.ThinkingConfig(thinking_level="MINIMAL"),
            },
        ),
        (
            "thinking_level=HIGH",
            {**audio, "thinking_config": types.ThinkingConfig(thinking_level="HIGH")},
        ),
        ("tool, default (BLOCKING)", {**audio, "tools": tool()}),
        ("tool, NON_BLOCKING", {**audio, "tools": tool(types.Behavior.NON_BLOCKING)}),
        (
            "thinking HIGH + BLOCKING tool",
            {
                **audio,
                "thinking_config": types.ThinkingConfig(thinking_level="HIGH"),
                "tools": tool(),
            },
        ),
        (
            "thinking HIGH + NON_BLOCKING tool",
            {
                **audio,
                "thinking_config": types.ThinkingConfig(thinking_level="HIGH"),
                "tools": tool(types.Behavior.NON_BLOCKING),
            },
        ),
        (
            "MINIMAL + tool response SILENT",
            {
                **audio,
                "thinking_config": types.ThinkingConfig(thinking_level="MINIMAL"),
                "tools": tool(types.Behavior.NON_BLOCKING),
                "_respond": types.FunctionResponseScheduling.SILENT,
            },
        ),
        (
            "HIGH + tool response SILENT",
            {
                **audio,
                "thinking_config": types.ThinkingConfig(thinking_level="HIGH"),
                "tools": tool(types.Behavior.NON_BLOCKING),
                "_respond": types.FunctionResponseScheduling.SILENT,
            },
        ),
        (
            "speech_config voice Charon",
            {
                **audio,
                "speech_config": types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name="Charon"
                        )
                    )
                ),
            },
        ),
    ]


async def one(client, model, config, respond=None):
    # `respond`: make the model call report_digit and answer with that
    # scheduling, since a scheduling refusal only shows up once a function
    # response carries one. Cases carry it as `_respond`, which is ours.
    try:
        async with client.aio.live.connect(model=model, config=config) as session:
            if respond is not None:
                await session.send_realtime_input(
                    text="Call report_digit with count 3, then say the count."
                )

                async def answered():
                    async for msg in session.receive():
                        if msg.tool_call:
                            await session.send_tool_response(
                                function_responses=[
                                    types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"status": "ok"},
                                        scheduling=respond,
                                    )
                                    for fc in msg.tool_call.function_calls
                                ]
                            )
                            break
                    else:
                        return "accepted: stream ended before a tool call"
                    async for msg in session.receive():
                        sc = msg.server_content
                        if sc and (sc.model_turn or sc.output_transcription):
                            return "accepted: replied after the tool response"
                        if sc and sc.turn_complete:
                            return "accepted: turn complete after the tool response"
                    return "accepted: stream ended"

                return await asyncio.wait_for(answered(), timeout=20)
            await session.send_realtime_input(text="Say hello.")

            async def first():
                async for msg in session.receive():
                    sc = msg.server_content
                    if sc and (sc.model_turn or sc.output_transcription):
                        return "accepted: model replied"
                    if msg.setup_complete is None and sc is None and msg.tool_call:
                        return "accepted: tool call"
                return "accepted: stream ended"

            return await asyncio.wait_for(first(), timeout=15)
    except TimeoutError:
        return "connected, no reply in 15 s"
    except Exception as e:
        text = " ".join(str(e).split())
        return f"REFUSED: {text[:160]}"


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", default="gemini-3.1-flash-live-preview,gemini-4-live")
    p.add_argument("--out")
    a = p.parse_args()
    client = genai.Client(
        api_key=os.environ["GOOGLE_API_KEY"], http_options={"api_version": "v1beta"}
    )
    models = a.models.split(",")
    lines = [
        f"# live_config_matrix.py {datetime.datetime.now():%Y-%m-%d %H:%M}"
        f"  google-genai {google.genai.__version__}  api_version v1beta",
        f"{'setting':<34} " + " | ".join(f"{m:<44}" for m in models),
    ]
    for name, cfg in cases():
        respond = cfg.pop("_respond", None)
        row = [
            await one(client, m, types.LiveConnectConfig(**cfg), respond)
            for m in models
        ]
        lines.append(f"{name:<34} " + " | ".join(f"{r:<44}" for r in row))
        print(lines[-1], flush=True)
    if a.out:
        with open(a.out, "w") as f:
            f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
