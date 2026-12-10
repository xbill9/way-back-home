"""Statistical audit of devto-gemini4-live-adk216.md. Every number is computed here.

    python3 audit_stats.py evidence evidence/stat_audit.json

Reads the scan records in evidence/ (all google-adk 2.16.0 / google-genai 3.9.0
unless the run's header says otherwise) and writes one audit record per claim.
"""

import json
import math
import pathlib
import statistics
import sys

import fastapi
import google.adk
import google.genai
from scipy.stats import binomtest, fisher_exact

E = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(sys.argv[2])
ENV = f"google-adk {google.adk.__version__}, google-genai {google.genai.__version__}, fastapi {fastapi.__version__}"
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
    ("patched", "Gemini 4 Live patched", 10),
    ("stock", "Gemini 4 Live on stock ADK 2.16.0", 0),
    ("gemini-3.1-flash-live", "Gemini 3.1 Flash Live", 10),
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
    "wilson_10_of_10",
    "10/10 has a 95% Wilson interval of 72.2% to 100%",
    [72.2, 100.0],
    wilson(sum(hits(results("patched"))), 10),
    "Wilson score interval on patched.json",
)
rec(
    "wilson_0_of_10",
    "0/10 has a 95% Wilson interval of 0% to 27.8%",
    [0.0, 27.8],
    wilson(sum(hits(results("stock"))), 10),
    "Wilson score interval on stock.json",
)

# 2. Patched against stock, same ten scans in the same order: exact McNemar
a, b = hits(results("patched")), hits(results("stock"))
only_a = sum(x and not y for x, y in zip(a, b, strict=True))
only_b = sum(y and not x for x, y in zip(a, b, strict=True))
rec(
    "mcnemar_patch",
    "the patch result is clear (exact McNemar p = 0.002)",
    0.002,
    round(binomtest(only_a, only_a + only_b, 0.5).pvalue, 4),
    f"paired by scan: {only_a} right only patched, {only_b} right only stock",
)

# 3. True medians and slowest scans
for name, med, mx in [
    ("patched", 0.64, 0.78),
    ("stock", 0.34, 0.44),
    ("gemini-3.1-flash-live", 0.56, 0.68),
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
    "latency_thinking_high",
    "HIGH thinking: median 2.28 s",
    2.28,
    round(statistics.median(lat), 2),
    f"true median of {len(lat)} latencies in thinking-high.json",
)

# 4. One call per scan, and BLOCKING repeats
for name, total in [("patched", 10), ("blocking", 25), ("gemini-3.1-flash-live", 10)]:
    rec(
        f"calls_{name}",
        f"{name}: {total} tool calls for 10 scans",
        total,
        sum(r["calls"] for r in results(name)),
        f"{name}.json",
    )

# 5. ADK 2.16.1 with the patch off
h = hits(results("adk-2.16.1-no-patch-1")) + hits(results("adk-2.16.1-no-patch-2"))
rec(
    "adk_2161",
    "ADK 2.16.1, patch off: 20/20",
    {"k": 20, "n": 20},
    {"k": sum(h), "n": len(h)},
    "adk-2.16.1-no-patch-{1,2}.json",
)

# 6. Frame-to-scan gap
for gap, k in [("0.05", 2), ("0.2", 10), ("0.4", 10), ("0.7", 10), ("1.0", 10)]:
    h = hits(results(f"gap-{gap}"))
    rec(f"gap_{gap}", f"gap {gap} s: {k}/10", k, sum(h), f"gap-{gap}.json")
prev = [
    r
    for r in results("gap-0.05")
    if r["outcome"] == "wrong" and r["reported"] == (r["expected"] - 2) % 5 + 1
]
rec(
    "gap_0.05_previous",
    "at 0.05 s, 6 misses reported the previous hand",
    6,
    len(prev),
    "digits run 1..5 then 1..5, so the previous hand is expected-1 (5 before 1)",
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
    "bare 'scan' after a held hand: 18/24 first scans",
    {"k": 18, "n": 24},
    {"k": len(plain_first) - plain_miss, "n": len(plain_first)},
    "first-scan-gap-0.5.json + first-scan-gap-2.0.json",
)
rec(
    "first_scan_plain_primed",
    "every first-scan miss named the held hand (6 of 6)",
    6,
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
    "36/36 against 18/24, two-sided Fisher p = 0.0027",
    0.0027,
    round(
        fisher_exact(
            [
                [plain_miss, len(plain_first) - plain_miss],
                [new_miss, len(new_first) - new_miss],
            ]
        )[1],
        4,
    ),
    "independent sessions, misses vs hits",
)

# 8. Cloud Run, revision 00001-5p2 on google-genai 3.9.0 (client SCAN_SETTLE_MS=500)
h = hits(results("cloud-run-3-scan"))
rec(
    "cloud_run_scan",
    "Cloud Run 10/10",
    {"k": 10, "n": 10},
    {"k": sum(h), "n": len(h)},
    "cloud-run-3-scan.json",
)
cf, cl = first_and_later(["cloud-run-3-es-primed"])
rec(
    "cloud_run_es_primed",
    "Cloud Run, Spanish, primed: 5/6 first, 18/18 later",
    [5, 18],
    [sum(hits(cf)), sum(hits(cl))],
    "cloud-run-3-es-primed.json",
)

# 9. Wait after the burst, on Cloud Run
gaps = {}
for g in ("0.2", "0.5"):
    f, later = first_and_later([f"cloud-run-2-gap-{g}"])
    gaps[g] = (sum(hits(f)), len(f), sum(hits(later)), len(later))
    gaps[g + "_prev"] = sum(
        r["outcome"] == "wrong" and r["reported"] == p
        for s in json.loads((E / f"cloud-run-2-gap-{g}.json").read_text())
        for p, r in zip(
            [1] + [x["expected"] for x in s["results"]], s["results"], strict=False
        )
    )
rec(
    "cloud_run_gap",
    "Cloud Run later scans: 33/36 at 0.2 s, 36/36 at 0.5 s; first scans 12/12 each",
    [12, 33, 12, 36],
    [gaps["0.2"][0], gaps["0.2"][2], gaps["0.5"][0], gaps["0.5"][2]],
    "cloud-run-2-gap-{0.2,0.5}.json",
)
rec(
    "cloud_run_gap_misses",
    "on Cloud Run 0.2 s missed 3 of 36 later scans, 0.5 s none",
    [3, 0],
    [gaps["0.2"][3] - gaps["0.2"][2], gaps["0.5"][3] - gaps["0.5"][2]],
    "cloud-run-2-gap-{0.2,0.5}.json",
)
rec(
    "cloud_run_gap_previous",
    "two misses at 0.2 s reported the hand before; the third made no call",
    2,
    gaps["0.2_prev"],
    "previous hand = primed 1, then the session's prior expected digit",
)

cr_first = sum(
    sum(hits(first_and_later([n])[0]))
    for n in ("cloud-run-3-es-primed", "cloud-run-2-gap-0.2", "cloud-run-2-gap-0.5")
)
rec(
    "cloud_run_first_scans",
    "on Cloud Run 29 of 30 scripted first scans after a held hand were right",
    [29, 30],
    [cr_first, 30],
    "cloud-run-3-es-primed + cloud-run-2-gap-{0.2,0.5}: 6 + 12 + 12 sessions",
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
