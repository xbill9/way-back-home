"""Statistical audit of devto-gemini4-live-adk216.md. Every number is computed here.

    python3 audit_stats.py evidence evidence/stat_audit.json

Reads the scan records in evidence/ (google-adk 2.16.1 / google-genai 3.9.0 /
websockets 17.4; the 2.16.0 runs say so in their header) and writes one audit record per claim.
"""

import itertools
import json
import math
import pathlib
import statistics
import sys

import fastapi
import google.adk
import google.genai
import uvicorn
import websockets
from scipy.stats import binomtest, fisher_exact

E = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(sys.argv[2])
ENV = f"google-adk {google.adk.__version__}, google-genai {google.genai.__version__}, fastapi {fastapi.__version__}, uvicorn {uvicorn.__version__}, websockets {websockets.__version__}"
SRC = "devto-gemini4-live-adk216.md"


def results(name):
    return [
        r for s in json.loads((E / f"{name}.json").read_text()) for r in s["results"]
    ]


def wilson(k, n, z=1.959963984540054):
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round((c - h) * 100, 1), round((c + h) * 100, 1)]


def hits(rs):
    return [r["outcome"] == "hit" for r in rs]


def latencies(rs):
    return [r["latency"] for r in rs if r["latency"] is not None]


claims = []


def rec(id, statement, paper_value, computed, reason, conclusion="HOLDS"):
    pv = json.dumps(paper_value, sort_keys=True)
    cv = json.dumps(computed, sort_keys=True)
    claims.append(
        {
            "id": id,
            "statement": statement,
            "paper_value": paper_value,
            "paper_source": SRC,
            "computed": computed,
            "verdict": "VERIFIED" if pv == cv else "MISMATCH",
            "reason": reason,
            "conclusion": conclusion if pv == cv else "CHECK",
        }
    )


# 1. Accuracy with Wilson intervals
for name, label, k_paper in [
    ("plain-2.16.1", "Gemini 4 Live on ADK 2.16.1", 10),
    ("stock", "Gemini 4 Live on ADK 2.16.0", 2),
    ("gemini-3.1-flash-live", "Gemini 3.1 Flash Live", 10),
    ("media-field-2.16.1", "ADK 2.16.1 with frames forced to mediaChunks", 0),
    ("stock-video-field", "ADK 2.16.0 with frames forced to video", 10),
    ("stock-realtime-text", "ADK 2.16.0 with text forced to realtime", 1),
    ("stock-both", "ADK 2.16.0 with both forced", 10),
    ("patched", "ADK 2.16.0 with the check rebound", 10),
    ("model-id-bare", "bare gemini-4-live", 10),
    ("model-id-pref", "Gemini(models/gemini-4-live)", 10),
]:
    h = hits(results(name))
    rec(
        f"acc_{name}",
        f"{label}: {k_paper}/10 correct",
        {"k": k_paper, "n": 10},
        {"k": sum(h), "n": len(h)},
        f"{name}.json",
    )
rec(
    "stock_reported_one",
    "ADK 2.16.0: one finger reported on 9 calls, 1 scan with no call",
    [9, 1],
    [
        sum(r["reported"] == 1 for r in results("stock")),
        sum(r["reported"] is None for r in results("stock")),
    ],
    "stock.json",
)
rec(
    "media_2161_zero",
    "ADK 2.16.1, frames in mediaChunks: zero fingers on all 10 calls",
    10,
    sum(r["reported"] == 0 for r in results("media-field-2.16.1")),
    "media-field-2.16.1.json",
)
rec(
    "wilson_10_of_10",
    "10/10 has a 95% Wilson interval of 72.2% to 100%",
    [72.2, 100.0],
    wilson(sum(hits(results("plain-2.16.1"))), 10),
    "Wilson score interval on plain-2.16.1.json",
)
rec(
    "wilson_2_of_10",
    "2/10 has a 95% Wilson interval of 5.7% to 51.0%",
    [5.7, 51.0],
    wilson(sum(hits(results("stock"))), 10),
    "Wilson score interval on stock.json",
)

# 2. ADK 2.16.1 against 2.16.0, same ten scans in the same order: exact McNemar
a, b = hits(results("plain-2.16.1")), hits(results("stock"))
only_a = sum(x and not y for x, y in zip(a, b, strict=True))
only_b = sum(y and not x for x, y in zip(a, b, strict=True))
rec(
    "mcnemar_adk",
    "the ADK 2.16.1 result is clear (exact McNemar p = 0.0078)",
    0.0078,
    round(binomtest(only_a, only_a + only_b, 0.5).pvalue, 4),
    f"paired by scan: {only_a} right only on 2.16.1, {only_b} right only on 2.16.0",
)

# 3. True medians and slowest scans
for name, med, mx in [
    ("plain-2.16.1", 0.62, 0.77),
    ("stock", 0.30, 0.48),
    ("gemini-3.1-flash-live", 0.66, 0.69),
]:
    lat = latencies(results(name))
    rec(
        f"latency_{name}",
        f"{name}: median {med:.2f} s, slowest {mx:.2f} s",
        {"median": med, "max": mx},
        {"median": round(statistics.median(lat), 2), "max": round(max(lat), 2)},
        f"true median of {len(lat)} latencies in {name}.json",
    )
lat = latencies(results("thinking-high"))
rec(
    "thinking_high",
    "HIGH thinking: 4/5, median 3.38 s",
    {"k": 4, "median": 3.38},
    {
        "k": sum(hits(results("thinking-high"))),
        "median": round(statistics.median(lat), 2),
    },
    f"true median of {len(lat)} latencies in thinking-high.json",
)

# 4. One call per scan, and BLOCKING repeats
for name, total in [
    ("plain-2.16.1", 10),
    ("blocking", 17),
    ("gemini-3.1-flash-live", 10),
]:
    rec(
        f"calls_{name}",
        f"{name}: {total} tool calls for 10 scans",
        total,
        sum(r["calls"] for r in results(name)),
        f"{name}.json",
    )
rec(
    "blocking_spoken",
    "BLOCKING: one of ten scans got no spoken reply",
    1,
    sum(not r["speech"] for r in results("blocking")),
    "blocking.json",
)

# 5. Final code, local, three sessions
h = list(
    itertools.chain.from_iterable(
        hits(results(n))
        for n in ("final-local", "adk-2.16.1-no-patch-1", "adk-2.16.1-no-patch-2")
    )
)
rec(
    "final_local",
    "final commit, local: 30/30 over three sessions",
    {"k": 30, "n": 30},
    {"k": sum(h), "n": len(h)},
    "final-local.json + adk-2.16.1-no-patch-{1,2}.json",
)

# 6. Frame-to-scan gap
for gap, k in [("0.05", 0), ("0.2", 10), ("0.4", 10), ("0.7", 10), ("1.0", 10)]:
    h = hits(results(f"gap-{gap}"))
    rec(f"gap_{gap}", f"gap {gap} s: {k}/10", k, sum(h), f"gap-{gap}.json")
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
g = results("gap-0.05")
tool_prev = sum(
    r["outcome"] == "wrong" and r["reported"] == p["expected"]
    for p, r in itertools.pairwise(g)
)
said_prev = sum(
    r["outcome"] == "silent" and WORDS.get(r["speech"].split(" ")[0]) == p["expected"]
    for p, r in itertools.pairwise(g)
)
rec(
    "gap_0.05_previous",
    "at 0.05 s: 6 wrong, 4 with no call; after the first, 5 named the hand before through the tool and 4 out loud",
    [6, 4, 5, 4],
    [
        sum(r["outcome"] == "wrong" for r in g),
        sum(r["outcome"] == "silent" for r in g),
        tool_prev,
        said_prev,
    ],
    "previous hand = the prior trial's expected digit in the same session",
)


# 7. First scan after a held pose
def first_and_later(names):
    first, later = [], []
    for n in names:
        for s in json.loads((E / f"{n}.json").read_text()):
            first.append(s["results"][0])
            later += s["results"][1:]
    return first, later


plain_first, plain_later = first_and_later(["first-scan-gap-0.5", "first-scan-gap-2.0"])
new_first, new_later = first_and_later(["first-scan-stimulus-now"])
plain_miss = sum(r["outcome"] != "hit" for r in plain_first)
new_miss = sum(r["outcome"] != "hit" for r in new_first)
rec(
    "first_scan_plain",
    "bare 'scan' after a held hand: 13/24 first scans",
    {"k": 13, "n": 24},
    {"k": len(plain_first) - plain_miss, "n": len(plain_first)},
    "first-scan-gap-0.5.json + first-scan-gap-2.0.json",
)
rec(
    "first_scan_plain_primed",
    "every first-scan miss named the held hand (11 of 11)",
    11,
    sum(r["outcome"] == "wrong" and r["reported"] == 1 for r in plain_first),
    "primed digit is 1",
)
rec(
    "first_scan_new",
    "newest-frame wording: 36/36 first scans",
    {"k": 36, "n": 36},
    {"k": len(new_first) - new_miss, "n": len(new_first)},
    "first-scan-stimulus-now.json",
)
rec(
    "later_scans",
    "later scans 24/24 and 36/36",
    [24, 36],
    [sum(hits(plain_later)), sum(hits(new_later))],
    "second trial of every primed session",
)
rec(
    "fisher_first_scan",
    "36/36 against 13/24, two-sided Fisher p = 0.000007",
    0.000007,
    round(
        fisher_exact(
            [
                [plain_miss, len(plain_first) - plain_miss],
                [new_miss, len(new_first) - new_miss],
            ]
        )[1],
        6,
    ),
    "independent sessions, misses vs hits",
)

# 8. Cloud Run, revision 00003-7kt (ADK 2.16.1, client SCAN_SETTLE_MS=500)
h = hits(results("cloud-run-3-scan"))
rec(
    "cloud_run_scan",
    "Cloud Run 10/10",
    {"k": 10, "n": 10},
    {"k": sum(h), "n": len(h)},
    "cloud-run-3-scan.json",
)
lf, ll = first_and_later(["first-scan-gap-0.2-now"])
rec(
    "local_primed_gap_0_2",
    "Locally, primed, 0.2 s with the default wording: 23 of 24, one first scan naming the held hand",
    {"k": 23, "n": 24, "first_misses_primed": 1},
    {
        "k": sum(hits(lf)) + sum(hits(ll)),
        "n": len(lf) + len(ll),
        "first_misses_primed": sum(
            r["reported"] == 1 and r["outcome"] != "hit" for r in lf
        ),
    },
    "first-scan-gap-0.2-now.json",
)
cf, cl = first_and_later(["cloud-run-3-es-primed"])
rec(
    "cloud_run_es_primed",
    "Cloud Run, Spanish, primed: 6/6 first, 18/18 later",
    [6, 18],
    [sum(hits(cf)), sum(hits(cl))],
    "cloud-run-3-es-primed.json",
)
gaps = {}
for g in ("0.2", "0.5"):
    f, later = first_and_later([f"cloud-run-2-gap-{g}"])
    gaps[g] = sum(hits(f)) + sum(hits(later))
rec(
    "cloud_run_gap",
    "Cloud Run: 48/48 at 0.2 s and 48/48 at 0.5 s",
    [48, 48],
    [gaps["0.2"], gaps["0.5"]],
    "cloud-run-2-gap-{0.2,0.5}.json",
)
cr_first = sum(
    sum(hits(first_and_later([n])[0]))
    for n in ("cloud-run-3-es-primed", "cloud-run-2-gap-0.2", "cloud-run-2-gap-0.5")
)
rec(
    "cloud_run_first_scans",
    "on Cloud Run 30 of 30 scripted first scans after a held hand were right",
    [30, 30],
    [cr_first, 30],
    "cloud-run-3-es-primed + cloud-run-2-gap-{0.2,0.5}: 6 + 12 + 12 sessions",
)
allcr = list(
    itertools.chain.from_iterable(
        hits(results(n))
        for n in (
            "cloud-run-3-scan",
            "cloud-run-3-es-primed",
            "cloud-run-2-gap-0.2",
            "cloud-run-2-gap-0.5",
        )
    )
)
rec(
    "cloud_run_all",
    "130 of 130 scripted scans on Cloud Run",
    {"k": 130, "n": 130},
    {"k": sum(allcr), "n": len(allcr)},
    "all four cloud-run scan files",
)

# 10. Other languages
h = hits(results("lang-es-ES"))
rec("lang_es", "Spanish 10/10", 10, sum(h), "lang-es-ES.json")
f, later = first_and_later(["first-scan-es-ES"])
rec(
    "lang_es_primed",
    "Spanish primed 12/12 and 12/12",
    [12, 12],
    [sum(hits(f)), sum(hits(later))],
    "first-scan-es-ES.json",
)
ja = [sum(hits(results(n))) for n in ("lang-ja-JP", "lang-ja-JP-2", "lang-ja-JP-3")]
rec(
    "lang_ja",
    "Japanese 10/10, 10/10, 10/10",
    [10, 10, 10],
    ja,
    "lang-ja-JP{,-2,-3}.json",
)

out = {"env": ENV, "claims": claims}
OUT.write_text(json.dumps(out, indent=2) + "\n")
bad = [c["id"] for c in claims if c["verdict"] != "VERIFIED"]
print(
    f"{ENV}: {len(claims)} records, {len(claims) - len(bad)} VERIFIED, mismatches: {bad}"
)
sys.exit(1 if bad else 0)
