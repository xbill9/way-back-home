#!/usr/bin/env python3
"""Render a WIRE_TRACE file (biometric_agent/wire_trace.py) as a per-scan timeline.

Offline and free: reads the JSONL the backend wrote during a billed run.

    python3 scripts/wire_timeline.py docs/article-gemini4/evidence/rerun/stock.wire.jsonl

Frames are labelled with the hand they show by hashing the frames
scripts/scan_accuracy.py sends (default settings: 640x480, q60, no jitter or
blur); frames from any other source print as "?".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def fixture_hashes() -> dict[str, int]:
    import scan_accuracy as sa

    args = argparse.Namespace(
        jitter=0, blur_prob=0, blur_radius=0, scale=1.0, jpeg_quality=60
    )
    return {
        hashlib.sha1(sa.encode_frame(im, random.Random(0), args)).hexdigest()[:12]: d
        for d, im in sa.load_fixtures([1, 2, 3, 4, 5]).items()
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("trace")
    p.add_argument(
        "--scans-only", action="store_true", help="one summary line per scan"
    )
    a = p.parse_args()
    hands = fixture_hashes()
    recs = [json.loads(line) for line in Path(a.trace).read_text().splitlines()]

    image_tokens = 0
    frames_since_scan: list[str] = []
    field = None
    scan_no = 0
    rows = []
    for r in recs:
        t = r.get("t", 0.0)
        if r.get("dir") == "out" and r.get("mime") == "image/jpeg":
            field = r.get("field")
            frames_since_scan.append(str(hands.get(r.get("sha"), "?")))
            if not a.scans_only:
                rows.append(
                    f"{t:8.2f}  out  frame  hand {hands.get(r.get('sha'), '?')}  via {field}"
                )
        elif r.get("dir") == "out" and r.get("text") is not None:
            how = (
                f"realtime_input.{r.get('field')}"
                if r.get("msg") == "realtime_input"
                else f"client_content turn_complete={r.get('turn_complete')}"
            )
            if r.get("text") == "scan":
                scan_no += 1
                rows.append(
                    f"{t:8.2f}  out  SCAN #{scan_no} via {how}; frames since last scan: "
                    f"{' '.join(frames_since_scan) or 'none'}"
                )
                frames_since_scan = []
            elif not a.scans_only:
                rows.append(f"{t:8.2f}  out  text {r.get('text')[:50]!r} via {how}")
        elif r.get("dir") == "out" and r.get("msg") in (
            "tool_response",
            "toolResponse",
        ):
            if not a.scans_only:
                rows.append(f"{t:8.2f}  out  tool_response {r.get('tool')}")
        elif r.get("dir") == "in":
            if "by_modality" in r:
                image_tokens = r["by_modality"].get("IMAGE", 0)
                if not a.scans_only:
                    rows.append(
                        f"{t:8.2f}  in   usage prompt={r.get('prompt_tokens')} {r['by_modality']}"
                    )
            if r.get("tool_call"):
                calls = ", ".join(
                    f"{c['name']}({json.dumps(c.get('args'))})" for c in r["tool_call"]
                )
                rows.append(
                    f"{t:8.2f}  in   TOOL {calls}  (IMAGE tokens in the last usage report: {image_tokens})"
                )
            if r.get("out_text") and not a.scans_only:
                rows.append(f"{t:8.2f}  in   says {r['out_text']!r}")
            if r.get("turnComplete") and not a.scans_only:
                rows.append(f"{t:8.2f}  in   turnComplete")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
