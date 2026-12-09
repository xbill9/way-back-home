"""Statistical audit of docs/article-gemini4/devto-gemini4-live-adk216.md. All numbers computed here."""

import json
import math
import pathlib
import statistics
import sys

from scipy.stats import binomtest, fisher_exact, mannwhitneyu, wilcoxon

E = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(sys.argv[2])


def load(n):
    return json.load(open(E / f"scan-{n}.json"))[0]


runs = {
    k: load(k)
    for k in [
        "gemini-4-live-default",
        "gemini-4-live-no-patch",
        "gemini-3.1-flash-live",
        "gemini-4-live-blocking",
        "gemini-4-live-thinking-high",
        "latest-deps-local",
        "latest-deps-cloud-run",
        "adk-main-no-patch",
        "adk-main-no-patch-2",
    ]
}


def wilson(k, n, z=1.959963984540054):
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round((c - h) * 100, 1), round((c + h) * 100, 1)]


def hits(r):
    return [x["outcome"] == "hit" for x in r["results"]]


def lat(r):
    return [x["latency"] for x in r["results"]]


def mcnemar(a, b):
    bb = sum(x and not y for x, y in zip(a, b, strict=True))
    cc = sum(y and not x for x, y in zip(a, b, strict=True))
    p = 1.0 if bb + cc == 0 else binomtest(bb, bb + cc, 0.5).pvalue
    return bb, cc, p


claims, rows = [], []


def rec(id, statement, paper_value, source, computed, verdict, reason, conclusion):
    claims.append(
        dict(
            id=id,
            statement=statement,
            paper_value=paper_value,
            paper_source=source,
            computed=computed,
            verdict=verdict,
            reason=reason,
            conclusion=conclusion,
        )
    )


src = "devto-gemini4-live-adk216.md"
# 1. accuracy rates with Wilson intervals
for key, label, pv in [
    ("gemini-4-live-default", "Gemini 4 Live patched", "10/10"),
    ("gemini-4-live-no-patch", "Gemini 4 Live stock ADK", "1/10"),
    ("gemini-3.1-flash-live", "Gemini 3.1 Flash Live", "10/10"),
    ("gemini-4-live-blocking", "Gemini 4 Live BLOCKING", "10/10"),
    ("gemini-4-live-thinking-high", "Gemini 4 Live HIGH thinking", "5/5"),
    (
        "latest-deps-local",
        "Gemini 4 Live patched, google-genai 3.8.0 (2026-12-09)",
        "10/10",
    ),
    (
        "latest-deps-cloud-run",
        "Gemini 4 Live patched on Cloud Run, google-genai 3.8.0",
        "10/10",
    ),
    ("adk-main-no-patch", "ADK main f1017e14dd, patch off, session 1", "9/10"),
    ("adk-main-no-patch-2", "ADK main f1017e14dd, patch off, session 2", "10/10"),
]:
    r = runs[key]
    k, n = r["hits"], r["trials"]
    rec(
        f"acc-{key}",
        f"{label} correct counts {pv}",
        {"k": int(pv.split("/")[0]), "n": int(pv.split("/")[1])},
        f"{src} Compare and Contrast / Summary; evidence scan-{key}.json",
        {
            "k": k,
            "n": n,
            "rate_pct": round(100 * k / n, 1),
            "wilson95_pct": wilson(k, n),
        },
        "VERIFIED" if f"{k}/{n}" == pv else "MISMATCH",
        "k/n recomputed from per-trial outcomes",
        "HOLDS",
    )
# 2. paired comparisons (same digit order 1..5 x2 in every 10-scan run)
for a, b, claim, concl in [
    (
        "gemini-4-live-default",
        "gemini-4-live-no-patch",
        "patch on (10/10) vs stock ADK (1/10)",
        None,
    ),
    (
        "gemini-3.1-flash-live",
        "gemini-4-live-default",
        "3.1 (10/10) and 4 patched (10/10) match on accuracy",
        None,
    ),
]:
    ra, rb = runs[a], runs[b]
    assert [x["expected"] for x in ra["results"]] == [
        x["expected"] for x in rb["results"]
    ]
    bb, cc, p = mcnemar(hits(ra), hits(rb))
    f_or, f_p = fisher_exact(
        [
            [ra["hits"], ra["trials"] - ra["hits"]],
            [rb["hits"], rb["trials"] - rb["hits"]],
        ]
    )
    concl = "HOLDS" if (p < 0.05) == ("vs" in claim) else "WITHIN NOISE"
    rec(
        f"mcnemar-{a}-vs-{b}",
        claim,
        None,
        f"{src}",
        {
            "b_only_first": bb,
            "c_only_second": cc,
            "mcnemar_exact_p": round(p, 5),
            "mcnemar_exact_p_printed": f"{p:.4f}",
            "fisher_two_sided_p": round(f_p, 5),
        },
        "NOT CHECKABLE",
        "the article prints no p-value; record holds the test for the comparison it states",
        concl,
    )
# 3. latency: article's 'median' and '90th percentile' vs scan_accuracy's index method and the true median
for key, med, p90 in [
    ("gemini-4-live-default", 0.61, 0.68),
    ("gemini-4-live-no-patch", 0.35, 0.51),
    ("gemini-3.1-flash-live", 0.62, 0.66),
    ("gemini-4-live-blocking", 0.70, 0.88),
    ("gemini-4-live-thinking-high", 2.53, 3.55),
    ("latest-deps-local", 0.66, 0.74),
]:
    L = sorted(lat(runs[key]))
    idx_med = L[len(L) // 2]
    idx_90 = L[min(len(L) - 1, int(len(L) * 0.9))]
    true_med = statistics.median(L)
    v = "VERIFIED" if round(true_med, 2) == med else "MISMATCH"
    rec(
        f"median-{key}",
        f"median scan to report_digit {med} s",
        {"median_s": med},
        f"{src}",
        {
            "median_s": round(true_med, 3),
            "median_s_printed": f"{true_med:.2f}",
            "upper_middle_value_s": idx_med,
            "sorted_latencies_s": L,
        },
        v,
        "article calls scan_accuracy's p50 (sorted[n//2], the upper middle value for even n) the median; "
        "true median is the mean of the two middle values"
        if v == "MISMATCH"
        else "true median matches",
        "HOLDS",
    )
    rec(
        f"p90-{key}",
        f"90th percentile {p90} s",
        {"p90_s": p90},
        f"{src}",
        {
            "p90_s": idx_90,
            "method": "sorted[min(n-1, int(0.9 n))], i.e. the maximum for n=10 and n=5",
        },
        "VERIFIED" if idx_90 == p90 else "MISMATCH",
        "reproduces with scan_accuracy's index method; with n=10 that index is the slowest scan",
        "HOLDS",
    )


# 4. latency comparisons
def wil(a, b):
    la, lb = lat(runs[a]), lat(runs[b])
    return wilcoxon(la, lb).pvalue


p_31_vs_4 = wil("gemini-3.1-flash-live", "gemini-4-live-default")
rec(
    "lat-3.1-vs-4",
    "latency differences of a few hundredths of a second sit within run-to-run noise (0.63 vs 0.61 s)",
    None,
    f"{src} Scope",
    {"wilcoxon_signed_rank_p_paired_by_scan": round(p_31_vs_4, 4)},
    "NOT CHECKABLE",
    "no number printed; test supports the wording if p >= 0.05",
    "HOLDS" if p_31_vs_4 >= 0.05 else "OVERSTATED",
)
p_blk = wil("gemini-4-live-blocking", "gemini-4-live-default")
rec(
    "lat-blocking-vs-silent",
    "BLOCKING 0.71 s vs SILENT 0.61 s median (table, no claim of difference)",
    None,
    src,
    {"wilcoxon_signed_rank_p_paired_by_scan": round(p_blk, 4)},
    "NOT CHECKABLE",
    "comparison is shown, not asserted",
    "WITHIN NOISE" if p_blk >= 0.05 else "HOLDS",
)
hi = lat(runs["gemini-4-live-thinking-high"])
lo = lat(runs["gemini-4-live-default"])
p_hi = mannwhitneyu(hi, lo, alternative="two-sided").pvalue
p_hi_paired = wilcoxon(hi, lo[:5]).pvalue
rec(
    "lat-high-vs-minimal",
    "median detection time rises from 0.61 s to 2.53 s under HIGH thinking",
    None,
    src,
    {
        "mann_whitney_two_sided_p": round(p_hi, 5),
        "wilcoxon_paired_first5_p": round(p_hi_paired, 4),
        "note": "HIGH ran 5 scans in a separate session; minimal ran 10",
    },
    "NOT CHECKABLE",
    "no p-value printed; with n=5 the smallest possible two-sided Wilcoxon p is 0.0625",
    "HOLDS" if p_hi < 0.05 else "WITHIN NOISE",
)
# 5. call counts and spoken
blk_calls = sum(x["calls"] for x in runs["gemini-4-live-blocking"]["results"])
def_calls = sum(x["calls"] for x in runs["gemini-4-live-default"]["results"])
blk_spoken = sum(
    bool((x.get("speech") or "").strip())
    for x in runs["gemini-4-live-blocking"]["results"]
)
pw = wilcoxon(
    [x["calls"] for x in runs["gemini-4-live-blocking"]["results"]],
    [x["calls"] for x in runs["gemini-4-live-default"]["results"]],
).pvalue
rec(
    "calls-blocking",
    "22 calls for 10 scans under BLOCKING vs 10 under SILENT",
    {"blocking": 22, "silent": 10},
    src,
    {"blocking": blk_calls, "silent": def_calls, "wilcoxon_paired_p": round(pw, 4)},
    "VERIFIED" if (blk_calls, def_calls) == (22, 10) else "MISMATCH",
    "summed from per-trial calls",
    "HOLDS" if pw < 0.05 else "WITHIN NOISE",
)
rec(
    "spoken-blocking",
    "one scan got no confirmation at all under BLOCKING",
    {"unspoken": 1},
    src,
    {"unspoken": 10 - blk_spoken},
    "VERIFIED" if 10 - blk_spoken == 1 else "MISMATCH",
    "a single event; McNemar vs SILENT (10/10 spoken) cannot separate 9/10 from 10/10 (p=1.0)",
    "HOLDS",
)
# 6. 2026-12-09 runs: ADK main without the patch, Cloud Run on latest deps, browser
main_k = runs["adk-main-no-patch"]["hits"] + runs["adk-main-no-patch-2"]["hits"]
main_n = runs["adk-main-no-patch"]["trials"] + runs["adk-main-no-patch-2"]["trials"]
stock_k = runs["gemini-4-live-no-patch"]["hits"]
stock_n = runs["gemini-4-live-no-patch"]["trials"]
p_main = fisher_exact([[main_k, main_n - main_k], [stock_k, stock_n - stock_k]]).pvalue
rec(
    "adk-main-no-patch-combined",
    "ADK main with the patch off: 19 of 20 over two sessions, against 1/10 for stock 2.16.0",
    {"k": 19, "n": 20},
    src,
    {
        "k": main_k,
        "n": main_n,
        "wilson95_pct": wilson(main_k, main_n),
        "fisher_two_sided_p_vs_stock_2_16": round(p_main, 6),
    },
    "VERIFIED" if (main_k, main_n) == (19, 20) else "MISMATCH",
    "independent sessions on different ADK builds, so Fisher's exact rather than McNemar",
    "HOLDS" if p_main < 0.05 else "WITHIN NOISE",
)
cr = lat(runs["latest-deps-cloud-run"])
rec(
    "max-latest-deps-cloud-run",
    "Cloud Run on latest releases: slowest scan 0.72 s (script's p90 column)",
    {"max_s": 0.72},
    src,
    {"max_s": max(cr), "median_s": statistics.median(cr)},
    "VERIFIED" if round(max(cr), 2) == 0.72 else "MISMATCH",
    "the article quotes the printed row only",
    "HOLDS",
)
browser = [
    (2, 1),
    (5, 5),
    (4, 4),
    (3, 3),
    (5, 5),
    (1, 1),
    (3, 3),
    (2, 2),
    (5, 1),
    (3, 3),
    (4, 4),
    (1, 1),
    (3, 3),
    (2, 2),
    (1, 1),
    (5, 5),
    (3, 3),
    (4, 4),
    (2, 2),
    (1, 1),
    (4, 4),
    (1, 1),
    (3, 3),
    (5, 5),
]
bk = sum(a == b for a, b in browser)
rec(
    "browser-latest-deps",
    "browser on Cloud Run: 22 of 24 across six rounds",
    {"k": 22, "n": 24},
    src
    + "; evidence cloud-run-browser-latest-deps.txt (pairs transcribed from the trace)",
    {"k": bk, "n": len(browser), "wilson95_pct": wilson(bk, len(browser))},
    "VERIFIED" if (bk, len(browser)) == (22, 24) else "MISMATCH",
    "shown -> reported pairs from the Trace panel",
    "HOLDS",
)
OUT.write_text(json.dumps({"article": src, "claims": claims}, indent=1))
for c in claims:
    print(
        f"{c['id']:<48} {c['verdict']:<14} {c['conclusion']:<13} {json.dumps(c['computed'])[:150]}"
    )
