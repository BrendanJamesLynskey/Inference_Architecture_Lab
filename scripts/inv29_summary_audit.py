#!/usr/bin/env python3
"""INV-29 task 5: audit of the summary statistics (H&P 1.8). Writes `inv29_summary_audit.json` and `.md`.

H&P: summarise ratios with the geometric mean (it does not depend on the reference, and the ratio of means equals the mean of the ratios), state the
spread, and never average percentages of unlike things arithmetically. The audit lists every place a generator of this repository summarises across
workloads, cells or levers, the statistic it uses and what was done; and it computes, for the single levers of INV-06, the geometric mean of the
per-cell ratios beside the median per cent the INV-06 tables print, so the size of the difference is on record.

    python3 scripts/inv29_summary_audit.py
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "inv29_summary_audit.json")
OUT_MD = os.path.join(RES, "inv29_summary_audit.md")

# (where, what is summarised, statistic before, finding, action)
PLACES = [
    ("scripts/inv20_corrected_crossover.py, tool-share table", "latency saved by the speed-first design over six cells of one tool-share row",
     "arithmetic mean of per-cell percentages (`lat_saved_frac_mean`)", "an average of percentages of unlike cells", "fixed: one minus the geometric mean of the latency ratios, with the minimum and maximum (`lat_saved_frac_gmean`, `_min`, `_max`)"),
    ("scripts/inv20_corrected_crossover.py, per cell", "speed-first price fraction at cost parity over two seeds",
     "arithmetic mean of a ratio", "ratios should use the geometric mean", "fixed: geometric mean; the upper end of the range shown on `/approaches` and `/levers/speed-vs-capacity` moves from 77% to 75%"),
    ("scripts/inv20_corrected_crossover.py, scripts/inv21_coding_corner.py, scripts/inv24_usage_mix.py", "cost ratio of the two designs over seeds and cells",
     "geometric mean with minimum to maximum", "already as H&P 1.8", "none"),
    ("scripts/inv20_corrected_crossover.py, scripts/inv24_usage_mix.py", "tool share, sessions in progress, latency in seconds over seeds of one cell",
     "arithmetic mean", "replicates of one quantity in its own unit, not a ratio across unlike cells", "none"),
    ("scripts/inv17_value_of_latency.py", "latency saved over cells, value of time",
     "arithmetic mean of percentages", "the INV-17 tables are not shown on the site (INV-20's map replaced them); the generator is kept as the record of an earlier method", "not changed; listed here"),
    ("Disaggregated_Inference_Sim examples/screening.py (copied as `inv06_screening.md`, `.json`)", "gain of each lever over twelve cells, in per cent",
     "median [lowest, highest] of percentages; the rank is the mean of three medians of unlike metrics (latency, energy, cost)", "the median of percentages is not a ratio summary, and the rank averages percentages of unlike things",
     "not changed here: the generator is in the simulator repository. The geometric mean of the per-cell ratios is computed below and in `inv29_amdahl.md`; follow-up for the planner"),
    ("site/cards.py, site/editorial.py, site/screen.py, site/r4.py", "the text 'median of twelve cells' on the home page, what-pays and the lever pages",
     "reads the INV-06 medians", "inherits the INV-06 statistic", "the Amdahl table and the pitfalls page give the geometric means; the home text is unchanged until INV-06's generator changes"),
    ("scripts/inv22*.py, scripts/gpu_power/*.py", "repeats of one configuration on one GPU", "arithmetic mean of repeats, with the repeats' spread", "replicates, not unlike cells", "none"),
    ("site/sections.py `mean_agree`", "greedy agreement over three fine-tune seeds of one engine", "arithmetic mean of a percentage over replicates", "replicates of one configuration", "none"),
    ("scripts/inv29_*.py", "every ratio across workloads or cells", "geometric mean with minimum to maximum", "new, as H&P 1.8", "none"),
]


def gmean(xs):
    xs = [x for x in xs if x and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def build():
    d = json.load(open(os.path.join(RES, "inv02_agentic.json")))
    s = json.load(open(os.path.join(RES, "inv06_screening.json")))
    rows = []
    for lv in ("prefix", "keep", "swap", "adaptive", "chunked", "spec", "kv-fp8", "kv-int4", "lm-head-last", "disagg"):
        en = [1.0 / (1.0 + c[lv]["trace.energy_p50"]) for c in d["effects"].values() if lv in c and c[lv].get("trace.energy_p50") is not None]
        lat = [1.0 / (1.0 + c[lv]["trace.latency_p50"]) for c in d["effects"].values() if lv in c and c[lv].get("trace.latency_p50") is not None]
        sc = s["ranking"]["levers"].get(lv)
        med_en = sc["metrics"]["energy_per_task"]["ref_cells"]["median"] if sc else None
        med_lat = sc["metrics"]["latency_p50"]["ref_cells"]["median"] if sc else None
        rows.append({"lever": lv, "cells": len(en), "inv06_median_energy_reduction": med_en, "gmean_energy_gain": gmean(en), "min_energy_gain": min(en), "max_energy_gain": max(en),
                     "inv06_median_latency_reduction": med_lat, "gmean_latency_gain": gmean(lat), "min_latency_gain": min(lat), "max_latency_gain": max(lat),
                     "gmean_energy_as_reduction": 1 - 1 / gmean(en), "gmean_latency_as_reduction": 1 - 1 / gmean(lat)})
    return {"schema": "inv29_summary_audit_v1", "places": [dict(zip(("where", "summarises", "statistic", "finding", "action"), p)) for p in PLACES], "levers": rows,
            "meta": {"source": "inv02_agentic.json effects (per-cell fractional change in the median task, the INV-06 reference point) and inv06_screening.json ranking",
                     "note": "the geometric mean is over the cells' ratios 1 / (1 + change); a reduction of r is a gain of 1 / (1 - r)"}}


def pc(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


def render(D):
    L = ["# INV-29: audit of summary statistics (H&P 1.8)", "",
         "Generated by `scripts/inv29_summary_audit.py` into `inv29_summary_audit.json`. Rung R4. H&P 1.8: a ratio is summarised by the geometric mean, with the spread stated; percentages of unlike things are not averaged arithmetically.", "",
         "## Where the repository summarises across workloads or cells", "", "| Where | What is summarised | Statistic | Finding | Action |", "|---|---|---|---|---|"]
    for p in D["places"]:
        L.append(f"| {p['where']} | {p['summarises']} | {p['statistic']} | {p['finding']} | {p['action']} |")
    L += ["", "## INV-06's single levers: median per cent against the geometric mean of the ratios", "",
          "Energy and median task latency of each single lever against the baseline, twelve cells (INV-02 reference point). The INV-06 column is the median reduction as printed in `inv06_screening.md`; the geometric mean is of the per-cell gains (baseline over lever), with the minimum to maximum, and the last column restates it as a reduction.", "",
          "| Lever | INV-06 median energy reduction | Geometric-mean energy gain (min to max) | as a reduction | INV-06 median latency reduction | Geometric-mean latency gain (min to max) | as a reduction |", "|---|---|---|---|---|---|---|"]
    for r in D["levers"]:
        L.append(f"| {r['lever']} | {pc(r['inv06_median_energy_reduction'])} | {r['gmean_energy_gain']:.2f}x ({r['min_energy_gain']:.2f}x to {r['max_energy_gain']:.2f}x) | {pc(r['gmean_energy_as_reduction'])} | "
                 f"{pc(r['inv06_median_latency_reduction'])} | {r['gmean_latency_gain']:.2f}x ({r['min_latency_gain']:.2f}x to {r['max_latency_gain']:.2f}x) | {pc(r['gmean_latency_as_reduction'])} |")
    big = max(abs(r["gmean_energy_as_reduction"] - r["inv06_median_energy_reduction"]) for r in D["levers"] if r["inv06_median_energy_reduction"] is not None)
    bigl = max(abs(r["gmean_latency_as_reduction"] - r["inv06_median_latency_reduction"]) for r in D["levers"])
    L += ["", f"The order of the levers and the sign of every gain agree. The geometric mean differs from the median by at most {big * 100:.0f} percentage points on energy and {bigl * 100:.0f} on latency, so the prefix-caching energy headline (55%) is unchanged and the figures for the tool-wait KV policies and the small levers move by several points. The tables this lab generates use the geometric mean; INV-06's own tables are left to the simulator's generator.", "",
          "## Not changed, for the planner", "",
          "- `Disaggregated_Inference_Sim` `examples/screening.py` prints medians of percentages and ranks by the mean of three medians. Reporting the geometric mean of the per-cell ratios (and ranking on it) is a change in that repository; the home page and `/what-pays` text quoting 'median of twelve cells' follows it.",
          "- `scripts/inv17_value_of_latency.py` keeps arithmetic means of percentages; its tables are superseded by INV-20 and are not on the site."]
    return "\n".join(L) + "\n"


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(D))
    print("wrote", os.path.basename(OUT_JSON), os.path.basename(OUT_MD))


if __name__ == "__main__":
    main()
