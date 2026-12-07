#!/usr/bin/env python3
"""INV-47: latency at concurrency for each design point (per-user decode speed, time to first token, task completion time as sessions rise).

Reads `results/investigation/inv47_raw.json` (a copy of the simulator's `examples/latency_at_concurrency.json`, written by
`examples/latency_at_concurrency.py --report`) and writes `inv47_latency_at_concurrency.json`, `.md` and one chart per model. Post-processing only; no
simulation is run here.

    python3 scripts/inv47_latency_at_concurrency.py

Rung R4 (system-level simulation; nothing measured on hardware). Each point is one burst of sessions run to completion (INV-19's probe), per design,
model (Llama-3-8B and 70B, FP8 weights), AGS-1 workload and seed (1 to 3). A count meets the target when 90% of calls inside the steady window meet the
preset's first-token and per-token targets, some task succeeds, and for AGS-1U the median task time is at most 1.25 times its light-load value. The knee
of a series is the largest count that meets the target below the smallest count above which every tested count misses; the result is the mean over seeds with the range.

Stage 1 (committed before any run): the expectations below, kept unchanged by every later stage.
"""
import json
import math
import os

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "investigation")
RAW = os.path.join(RES, "inv47_raw.json")
OUT_JSON = os.path.join(RES, "inv47_latency_at_concurrency.json")
OUT_MD = os.path.join(RES, "inv47_latency_at_concurrency.md")
OUT_PNG = os.path.join(RES, "inv47_latency_{size}.png")

EXPECTATIONS = [
    "E1. Per-user decode speed at one session separates the designs by memory bandwidth per sequence, and the speed-first (SRAM weights) design is the fastest at both sizes: at 70B about 2x to 4x the tokens per second per user of the four-stack HBM3e chip, the B200 and the H100 (median TPOT 5 to 12 ms against 18 to 30 ms), the LPDDR5X appliance the slowest (above 30 ms at 70B). The speed-first lead shrinks as sessions rise, but less than the HBM designs' speed falls, because its pipeline keeps every stage busy.",
    "E2. Every design has a knee, and the order of the knees in absolute sessions is speed-first (hundreds of sessions: it is a 140 to 560 chip cluster) far above the single-instance designs (a few to a few tens). Normalised by the price of the cluster, the order changes: the most sessions inside the target per dollar is B200 at 70B and the four-stack chip at 8B (the order of INV-28's cost per task), and speed-first is not the cheapest per session on either model.",
    "E3. Time to first token fails before decode speed does for the four-stack chip and the H100 on interactive turns at 70B (prefill queueing behind long cached prefixes, as INV-24 found), so their knee there is a first-token knee, with TPOT still under 30 ms at the knee. On unattended sessions the binding rule for the HBM chips is the task deadline of 1.25 times the light-load median, not the per-call rule.",
    "E4. The LPDDR5X appliance has a knee of only a few sessions per instance at 70B (a bandwidth wall: TPOT above 30 ms already at one session in most seeds, so it may fail the per-call rule at every count) and holds a useful knee only at 8B, where its cost per task is still 4x to 10x the four-stack chip's.",
    "E5. Task completion time (p50) is flat to about 1.2x its one-session value up to the knee and rises steeply after it; on interactive turns a five-call task is dominated by tool waits, so task time moves little (under 30%) between one session and the knee, while per-user decode speed and first-token time move more.",
    "E6. Energy per task at the knee (per-device static and dynamic power, idle charged through waits): the speed-first and LPDDR5X designs sit above the HBM designs per task because static power over many chips is charged for every task, as in INV-28. Speed-first's best use is where a person waits (interactive turns at 70B), where its per-user speed is 1.3x or more of any HBM design at the knee.",
    "E7. Seed spread: three seeds change a knee by at most one step of the session grid (a factor of 2), and the latency at a fixed count by under 15% (coefficient of variation) away from the knee; near the knee a single count can pass at one seed and fail at another.",
]


MODEL = {"8b": "Llama-3-8B", "70b": "Llama-3-70B"}
SCEN = {"AGS-1I": "interactive turns (AGS-1I)", "AGS-1U": "unattended sessions (AGS-1U)"}
NAME = {"capacity": "capacity-first (4 HBM3e stacks)", "speed": "speed-first (SRAM + HBM)", "h100": "H100 node", "b200": "B200 node",
        "lp8": "LPDDR5X appliance (8 channels, 8 chips)", "speed-bf16": "speed-first at BF16 weights (INV-28's chip count)"}
SHORT = {"capacity": "capacity-first", "speed": "speed-first", "h100": "H100", "b200": "B200", "lp8": "LPDDR5X", "speed-bf16": "speed-first BF16"}
ORDER = ["capacity", "speed", "h100", "b200", "lp8", "speed-bf16"]
CHART = ["capacity", "speed", "h100", "b200", "lp8"]       # the five designs of the charts; the BF16 speed-first chip is in the tables
SEEDS = (1, 2, 3)
SLO = 0.90
DEADLINE = 1.25
LOAD_KW = "avg_power_w"


def ld(p):
    with open(p) as f:
        return json.load(f)


def trace():
    """INV-47b's decomposition of one session's step (None before it exists): the reason the per-user speed alone comes out as it does."""
    p = os.path.join(RES, "inv47b_step_trace.json")
    return ld(p) if os.path.exists(p) else None


def trace_reason(T):
    """One plain sentence (70B, speed-first) from INV-47b: which term sets the speed alone, and where the order flips."""
    if not T:
        return ""
    sp, cp = T["terms"]["70b/speed"], T["terms"]["70b/capacity"]
    return (f"The reason is one term of the model, not the SRAM weights: {100 * sp['allreduce_latency_ms'] / sp['step_mixed_ms']:.0f}% of the speed-first chip's {sp['step_mixed_ms']:.1f} ms a token is the waiting in the "
            f"{sp['allreduces_per_token']} all-reduces a token needs between the {sp['tp']} chips that share a layer (the simulator charges 5 microseconds a ring step), while its own work is {sp['roofline_ms']:.1f} ms against "
            f"{cp['roofline_ms']:.1f} ms on capacity-first; the order against B200 flips at about {T['crossover_us']['70b|b200']:.1f} microseconds a step (INV-47b).")


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def spread(xs):
    xs = [x for x in xs if x is not None]
    return (min(xs), max(xs)) if xs else (None, None)


def meets(rec, scen, light_p50):
    """AGS-1's rules for one count: the attainment test, a succeeding task, and for AGS-1U the task deadline against the light-load run."""
    if "error" in rec or rec.get("slo_attainment") is None or rec["slo_attainment"] < SLO or rec.get("success_rate", 0) <= 0:
        return False
    if scen == "AGS-1U" and light_p50:
        return rec.get("latency_p50") is not None and rec["latency_p50"] <= DEADLINE * light_p50
    return True


def knee_of(passes):
    """(status, lo, hi) of one series: ``passes`` maps a count to whether it meets the target. hi is the smallest count above which every tested count misses
    (a stray miss among counts that meet, at small samples, is not a knee), lo the largest count that meets below it. "no-pass": no count meets;
    "unbracketed": the largest count tested meets."""
    ps = sorted(n for n, ok in passes.items() if ok)
    if not ps:
        return "no-pass", None, None
    top = max(passes)
    if passes[top]:
        return "unbracketed", top, None
    hi = top
    for n in sorted(passes, reverse=True):
        if passes[n]:
            break
        hi = n
    return "bracketed", max(n for n in ps if n < hi), hi


def load_series(raw):
    S = {}
    for r in raw["points"]:
        k = (r["size"], r["scenario"], r["design"], r["seed"])
        S.setdefault(k, {"light": None, "pts": {}})
        if r["n"] == "light":
            S[k]["light"] = r
        else:
            S[k]["pts"][r["n"]] = r
    return S


COMMON = (32, 128)          # offered counts of the common-load table


def point(rec):
    """The numbers one point contributes (None where the run had none)."""
    lat = rec.get("lat") or {}
    sc = rec.get("score") or {}
    tp = lat.get("tpot_ms_p50")
    return {"sessions": rec.get("concurrent_sessions"), "tpot_ms_p50": tp, "tpot_ms_p90": lat.get("tpot_ms_p90"), "tok_s_user": 1000 / tp if tp else None,
            "ttft_p50_s": lat.get("ttft_p50"), "ttft_p90_s": lat.get("ttft_p90"), "ttft_first_p50_s": lat.get("ttft_first_p50"), "ttft_later_p90_s": lat.get("ttft_later_p90"),
            "task_p50_s": rec.get("latency_p50"), "task_p95_s": rec.get("latency_p95"), "attainment": rec.get("slo_attainment"), "success_rate": rec.get("success_rate"),
            "usd_per_task": sc.get("usd_total"), "kj_per_task": sc["energy_j"] / 1000 if sc.get("energy_j") else None, "devices": rec.get("devices"),
            "price_per_hour": sc.get("price_per_hour"), "avg_power_w": rec.get(LOAD_KW)}


def miss_reason(p, scen, light_p50):
    """What is over its line at the first count that misses: the 90th percentile of the first token of calls after the first (2 s), of the time per token (30 ms),
    the first call's median first token (10 s in AGS-1I, 2 s in AGS-1U), and for AGS-1U the task deadline."""
    r = []
    if p["ttft_later_p90_s"] is not None and p["ttft_later_p90_s"] > 2.0:
        r.append("first token")
    if p["tpot_ms_p90"] is not None and p["tpot_ms_p90"] > 30.0:
        r.append("time per token")
    if p["ttft_first_p50_s"] is not None and p["ttft_first_p50_s"] > (10.0 if scen == "AGS-1I" else 2.0):
        r.append("first call")
    if scen == "AGS-1U" and light_p50 and p["task_p50_s"] is not None and p["task_p50_s"] > DEADLINE * light_p50:
        r.append("task deadline")
    return r or ["no single limit (both near the line)"]


def build(raw=None):
    raw = raw or ld(RAW)
    S = load_series(raw)
    cells = {}
    for size in MODEL:
        for scen in SCEN:
            for d in ORDER:
                seeds = []
                for sd in SEEDS:
                    ser = S.get((size, scen, d, sd))
                    if not ser or not ser["pts"] or ser["light"] is None:
                        continue
                    lp = ser["light"].get("latency_p50")
                    passes = {n: meets(r, scen, lp) for n, r in ser["pts"].items() if "error" not in r}
                    status, lo, hi = knee_of(passes)
                    at = ser["pts"].get(lo) if lo is not None else None
                    miss = ser["pts"].get(hi) if hi is not None else None
                    seeds.append({"seed": sd, "status": status, "knee_n": lo, "first_miss_n": hi, "light": point(ser["light"]), "light_task_p50_s": lp,
                                  "miss_reason": miss_reason(point(miss), scen, lp) if miss else None,
                                  "at_knee": point(at) if at else None, "passes": {str(n): ok for n, ok in sorted(passes.items())},
                                  "points": {str(n): point(r) for n, r in sorted(ser["pts"].items()) if "error" not in r}})
                if not seeds:
                    continue
                cells[f"{size}|{scen}|{d}"] = {"size": size, "scenario": scen, "design": d, "seeds": seeds, **aggregate(seeds)}
    return {"meta": {**raw["meta"], "crosscheck": raw.get("crosscheck"), "source": "inv47_raw.json", "knee_rule": "the largest count that meets the target below the smallest count above which every tested count misses"},
            "cells": cells, "findings": findings(cells)}


def agg_curve(seeds):
    """Per count (over the grid and the refinement counts that any seed ran): the mean over the seeds that ran it, and the range."""
    ns = sorted({int(n) for s in seeds for n in s["points"]})
    out = []
    for n in ns:
        ps = [s["points"][str(n)] for s in seeds if str(n) in s["points"]]
        row = {"n": n, "seeds": len(ps), "pass_seeds": sum(1 for s in seeds if s["passes"].get(str(n)))}
        for k in ("sessions", "tpot_ms_p50", "tpot_ms_p90", "tok_s_user", "ttft_p50_s", "ttft_p90_s", "ttft_first_p50_s", "ttft_later_p90_s", "task_p50_s", "task_p95_s",
                  "attainment", "usd_per_task", "kj_per_task"):
            xs = [p[k] for p in ps]
            row[k] = mean(xs)
            row[k + "_range"] = spread(xs)
        out.append(row)
    return out


def aggregate(seeds):
    knees = [s["knee_n"] for s in seeds]
    ak = [s["at_knee"] for s in seeds if s["at_knee"]]
    reasons = sorted({r for s in seeds if s["miss_reason"] for r in s["miss_reason"]})
    out = {"status": [s["status"] for s in seeds], "knee_n": knees, "miss_reasons": reasons, "first_miss_n": [s["first_miss_n"] for s in seeds], "curve": agg_curve(seeds),
           "light": {k: mean([s["light"][k] for s in seeds]) for k in ("tpot_ms_p50", "tok_s_user", "ttft_p50_s", "ttft_first_p50_s", "task_p50_s", "devices", "price_per_hour")},
           "light_range": {k: spread([s["light"][k] for s in seeds]) for k in ("tpot_ms_p50", "tok_s_user", "ttft_p50_s", "task_p50_s")}}
    out["at_count"] = {}
    for n in COMMON:
        pts = [s["points"][str(n)] for s in seeds if str(n) in s["points"]]
        out["at_count"][str(n)] = {k: mean([a[k] for a in pts]) for k in ("sessions", "tpot_ms_p50", "tok_s_user", "ttft_later_p90_s", "ttft_first_p50_s", "task_p50_s", "attainment")}
        out["at_count"][str(n)]["pass_seeds"] = sum(1 for s in seeds if s["passes"].get(str(n)))
    alone = [s["points"]["1"] for s in seeds if "1" in s["points"]]
    out["alone"] = {k: mean([a[k] for a in alone]) for k in ("tpot_ms_p50", "tok_s_user", "ttft_p50_s", "ttft_first_p50_s", "task_p50_s")}
    out["alone_range"] = {k: spread([a[k] for a in alone]) for k in ("tpot_ms_p50", "tok_s_user", "ttft_p50_s", "ttft_first_p50_s", "task_p50_s")}
    if ak:
        k = {"sessions": mean([a["sessions"] for a in ak]), "n_seeds": len(ak), "devices": ak[0]["devices"], "price_per_hour": ak[0]["price_per_hour"]}
        for key in ("tpot_ms_p50", "tok_s_user", "ttft_p50_s", "ttft_p90_s", "ttft_later_p90_s", "ttft_first_p50_s", "task_p50_s", "usd_per_task", "kj_per_task", "avg_power_w", "attainment"):
            k[key] = mean([a[key] for a in ak])
            k[key + "_range"] = spread([a[key] for a in ak])
        k["sessions_range"] = spread([a["sessions"] for a in ak])
        k["cluster_usd_per_hour"] = mean([a["devices"] * a["price_per_hour"] for a in ak])
        k["sessions_per_usd_hour"] = mean([a["sessions"] / (a["devices"] * a["price_per_hour"]) for a in ak])
        k["sessions_per_kw"] = mean([a["sessions"] / (a["avg_power_w"] / 1000) for a in ak if a["avg_power_w"]])
        k["sessions_per_usd_hour_range"] = spread([a["sessions"] / (a["devices"] * a["price_per_hour"]) for a in ak])
        k["sessions_per_kw_range"] = spread([a["sessions"] / (a["avg_power_w"] / 1000) for a in ak if a["avg_power_w"]])
        out["at_knee"] = k
    return out


def findings(cells):
    f = {}
    for size in MODEL:
        for scen in SCEN:
            rows = {d: cells[f"{size}|{scen}|{d}"] for d in CHART if f"{size}|{scen}|{d}" in cells}
            ak = {d: r["at_knee"] for d, r in rows.items() if "at_knee" in r}
            f[f"{size}|{scen}"] = {
                "most_sessions": max(ak, key=lambda d: ak[d]["sessions"]) if ak else None,
                "most_per_dollar": max(ak, key=lambda d: ak[d]["sessions_per_usd_hour"]) if ak else None,
                "most_per_watt": max(ak, key=lambda d: ak[d]["sessions_per_kw"]) if ak else None,
                "cheapest_per_task": min(ak, key=lambda d: ak[d]["usd_per_task"]) if ak else None,
                "fastest_per_user_at_one": max((d for d in rows if d != "speed-bf16"), key=lambda d: rows[d]["alone"]["tok_s_user"]) if rows else None,
                "fastest_per_user_at_knee": max(ak, key=lambda d: ak[d]["tok_s_user"]) if ak else None,
                "no_pass": [d for d, r in rows.items() if "at_knee" not in r]}
    return f


COLOR = {"capacity": "#2b6cb0", "speed": "#c05621", "h100": "#718096", "b200": "#2f855a", "lp8": "#805ad5", "speed-bf16": "#c05621"}
PANELS = [("tpot_ms_p50", "time per output token, median (ms)", 30.0, "30 ms target"), ("ttft_later_p90_s", "first token, later calls, 90th percentile (s)", 2.0, "2 s target"),
          ("task_p50_s", "task completion time, median (s)", None, None)]


def figure(D, size, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.6), sharex=True)
    for i, scen in enumerate(SCEN):
        for j, (key, lab, tgt, tgt_lab) in enumerate(PANELS):
            ax = axes[i][j]
            for d in CHART:
                c = D["cells"].get(f"{size}|{scen}|{d}")
                if not c:
                    continue
                cur = [r for r in c["curve"] if r[key] is not None and not (key == "task_p50_s" and scen == "AGS-1U" and r["n"] < 8)]
                if not cur:
                    continue
                xs = [r["n"] for r in cur]
                ax.plot(xs, [r[key] for r in cur], "-o", color=COLOR[d], ms=3, lw=1.4, label=SHORT[d])
                ax.fill_between(xs, [r[key + "_range"][0] for r in cur], [r[key + "_range"][1] for r in cur], color=COLOR[d], alpha=0.15, lw=0)
                k = c.get("at_knee")
                if k and k.get(key) is not None:
                    ax.plot([mean([n for n in c["knee_n"] if n])], [k[key]], marker="v", ms=9, color=COLOR[d], mec="black", mew=1.0, zorder=5)
            if tgt:
                ax.axhline(tgt, color="black", lw=0.8, ls="--")
                ax.text(0.98, tgt, tgt_lab, transform=ax.get_yaxis_transform(), ha="right", va="bottom", fontsize=7)
            ax.set_xscale("log")
            ax.set_yscale("log")
            from matplotlib.ticker import FuncFormatter
            sparse = FuncFormatter(lambda v, _: f"{v:g}" if round(v / 10 ** math.floor(math.log10(v)), 1) in (1.0, 2.0, 3.0, 5.0) else "")
            for axis in (ax.xaxis, ax.yaxis):
                axis.set_major_formatter(sparse)
                axis.set_minor_formatter(sparse)
            ax.set_title(f"{SCEN[scen]}" if j == 0 else "", fontsize=8, loc="left")
            ax.set_ylabel(lab, fontsize=7)
            ax.tick_params(labelsize=7)
            ax.grid(alpha=0.25, lw=0.5)
            if i == 1:
                ax.set_xlabel("sessions offered together in a burst (mean of 3 seeds)", fontsize=7)
    h, l = axes[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=5, fontsize=8, frameon=False)
    fig.suptitle(f"{MODEL[size]} FP8: latency against sessions in the burst, by design (R4, mean of 3 seeds with min to max band; triangle = knee, the largest count that meets the target)", fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 1, 0.96))
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return True


def f1(x, nd=1):
    return "n/a" if x is None else f"{x:,.{nd}f}"


def rng(r, nd=1):
    return "n/a" if not r or r[0] is None else f"{r[0]:,.{nd}f} to {r[1]:,.{nd}f}"


def usd(x):
    return "n/a" if x is None else f"${x:.4f}" if x < 0.1 else f"${x:.3f}" if x < 1 else f"${x:.2f}"


def cell_row_knee(c):
    k = c.get("at_knee")
    d = c["design"]
    st = c["status"]
    kn = ", ".join("none" if n is None else str(n) for n in c["knee_n"])
    if not k:
        return f"| {NAME[d]} | no count meets the target, at any seed | | | | | | | | | | |"
    mark = "" if all(x == "bracketed" for x in st) else " (a lower bound at a seed: the top count met the target)"
    return (f"| {NAME[d]} | {k['devices']} | ${k['cluster_usd_per_hour']:,.0f} | {kn}{mark} | {f1(k['sessions'], 0)} ({rng(k['sessions_range'], 0)}) | {f1(k['tpot_ms_p50'])} | {f1(k['tok_s_user'], 0)} | "
            f"{f1(k['ttft_later_p90_s'], 2)} | {f1(k['task_p50_s'], 0)} ({f1(c['light']['task_p50_s'], 0)} at light load) | {usd(k['usd_per_task'])} | {f1(k['kj_per_task'], 1)} | "
            f"{f1(k['sessions_per_usd_hour'], 2)} | {f1(k['sessions_per_kw'], 1)} |")


KNEE_HEAD = ("| Design | Accelerators | Cluster price per hour | Knee count, seeds 1 to 3 | Sessions in flight at the knee (min to max) | Time per token, median (ms) | Tokens per second per user | "
             "First token, calls after the first, 90th percentile (s) | Task time, median (s) | Cost per successful task | Energy per task (kJ) | Sessions per dollar-hour | Sessions per kW |\n"
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def curve_table(size, scen, D):
    rows = ["| Design | Count | Sessions in flight | Time per token, median (ms) | First token, calls after the first, 90th percentile (s) | Task time, median (s) | Calls inside target | Seeds that meet |",
            "|---|---|---|---|---|---|---|---|"]
    for d in ORDER:
        c = D["cells"].get(f"{size}|{scen}|{d}")
        if not c:
            continue
        for r in c["curve"]:
            rows.append(f"| {SHORT[d]} | {r['n']} | {f1(r['sessions'], 0)} | {f1(r['tpot_ms_p50'])} | {f1(r['ttft_later_p90_s'], 2)} | {f1(r['task_p50_s'], 0)} | {f1(100 * r['attainment'], 0)}% | {r['pass_seeds']} of {r['seeds']} |")
    return "\n".join(rows)


def cell(D, size, scen, d):
    return D["cells"].get(f"{size}|{scen}|{d}")


def kn(D, size, scen, d):
    c = cell(D, size, scen, d)
    return c["at_knee"] if c and "at_knee" in c else None


def lo_hi_text(vals, nd=0, unit=""):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "n/a"
    lo, hi = min(vals), max(vals)
    return f"{lo:,.{nd}f}{unit}" if round(lo, nd) == round(hi, nd) else f"{lo:,.{nd}f}{unit} to {hi:,.{nd}f}{unit}"


def knee_phrase(D, size, scen, d):
    c = cell(D, size, scen, d)
    k = c.get("at_knee") if c else None
    if not k:
        return f"{SHORT[d]} meets no count"
    lower = " or more" if any(st == "unbracketed" for st in c["status"]) else ""
    return f"{SHORT[d]} {k['sessions']:,.0f}{lower}"


def runner_up(D, size, scen, key):
    ak = {d: kn(D, size, scen, d)[key] for d in CHART if kn(D, size, scen, d)}
    ranked = sorted(ak, key=ak.get, reverse=True)
    return ranked[0], ranked[1], ak[ranked[0]] / ak[ranked[1]]


def answers(D):
    F = D["findings"]
    out = []
    for size in ("70b", "8b"):
        for scen in SCEN:
            row = []
            for d in CHART:
                c = cell(D, size, scen, d)
                k = c.get("at_knee") if c else None
                if k:
                    row.append(f"{SHORT[d]} {k['sessions']:,.0f}{' or more' if any(st == 'unbracketed' for st in c['status']) else ''} on {k['devices']} chips")
            top_d, nxt_d, r_d = runner_up(D, size, scen, "sessions_per_usd_hour")
            top_w, nxt_w, r_w = runner_up(D, size, scen, "sessions_per_kw")
            kp, kw = kn(D, size, scen, top_d), kn(D, size, scen, top_w)
            ct = F[f"{size}|{scen}"]["cheapest_per_task"]
            out.append(f"- **{MODEL[size]}, {SCEN[scen]}.** Sessions in flight at the knee: {'; '.join(row)}. Most sessions inside the target per dollar: {SHORT[top_d]} ({kp['sessions_per_usd_hour']:.2f} per dollar-hour, {r_d:.2f}x the next, {SHORT[nxt_d]}); "
                       f"per watt: {SHORT[top_w]} ({kw['sessions_per_kw']:.1f} per kW, {r_w:.2f}x the next, {SHORT[nxt_w]}). Cheapest per successful task at its knee: {SHORT[ct]} ({usd(kn(D, size, scen, ct)['usd_per_task'])}).")
    return out


def render(D):
    L = []
    A = L.append
    m = D["meta"]
    A("# INV-47: latency at concurrency for each design point\n")
    A("Generated by `scripts/inv47_latency_at_concurrency.py` from `inv47_raw.json` (the simulator's `examples/latency_at_concurrency.json`, written by `examples/latency_at_concurrency.py`) into `inv47_latency_at_concurrency.json`. "
      f"Rung R4 (system-level simulator; nothing measured on a chip or a GPU). {m['runs']:,} simulator runs: five design points (and the speed-first chip at BF16 weights as a sixth, for the per-user comparison), Llama-3-8B and Llama-3-70B at FP8 weights, "
      "the two AGS-1 workloads, seeds 1 to 3, a grid of 1 to 128 sessions, then counts above 128 where the top count still met the target and a bisection of every knee to within 12.5%.\n")
    A("## Expectations (committed before any run)\n")
    A("\n\n".join(EXPECTATIONS) + "\n")
    A("## Question and answer\n")
    A("**Question.** For each design point (capacity-first four-stack HBM3e chip, speed-first SRAM chip, LPDDR5X appliance, H100 and B200 nodes), how do per-user decode speed (ms per token), time to first token and agent task completion time change as sessions in flight rise, at 8B and 70B FP8, on the lab's agent workloads? Where is each design's knee, and what do cost and energy per successful task come to there?\n")
    A("**Answer.**\n")
    A("\n".join(answers(D)) + "\n")
    A(findings_text(D))
    A("## What the existing results hold\n")
    A("No existing result holds latency at several loads for these design points on these workloads. INV-28 (AGS-1) reports one capacity point per design, at BF16 weights except the 70B LPDDR5X chip; INV-20, INV-36, INV-38 and INV-41 to INV-45 bracket a capacity count and report light-load task latency, not a curve; "
      "INV-24 and INV-25 score one load; INV-02's tokens-per-second-per-user curves use the older `agent` presets, three systems and BF16 weights. The one reuse is a cross-check (section Cross-check): INV-28's cached runs of the 70B LPDDR5X chip at FP8 are the same jobs as this sweep's, and the sweep's quantile wrapper reproduces them.\n")
    A("## Method\n")
    A("- **Design points.** The lab's AGS-1 designs, all with FP8 weights and FP8 compute (W8A8). Capacity-first: four HBM3e stacks per chip, 3 chips per instance at 70B and 1 at 8B (the brief's \"capacity-first HBM chip\" and \"four-stack chip\" are this one design). Speed-first: 1 GiB of SRAM per chip, weights in SRAM over the chips the FP8 capacity rule gives, KV in HBM, pipelined with 40 micro-batches at 70B and 4 at 8B (INV-20's settings). H100 and B200 nodes: 4 and 2 chips per instance at 70B, 1 at 8B, KV parked to host DRAM at tool waits. LPDDR5X appliance: eight LPDDR5X channels per chip, 8 chips per instance at both sizes (INV-26's best no-HBM point), no HBM. Two instances of each. The speed-first chip at BF16 weights (INV-20 and INV-28's chip count, 2.5x the chips) is run beside it.")
    A("- **Workloads.** AGS-1I, TraceLab interactive turns (a session is a human turn of about five calls; 2 s to the first token of every call but the first, which gets 10 s; 30 ms a token; 90% of calls inside); AGS-1U, TraceLab unattended sessions (tens of calls; 2 s, 30 ms, 90% of calls, and the median task time at most 1.25 times its light-load value). Rules in `docs/agentic_scenario.md`.")
    A("- **Sweep.** One run per count of sessions offered in a burst (INV-19's probe: 3 sessions a second up to 40, in proportion above), run to completion. The charts' x axis is that burst size (the sessions offered together); the tables give the sessions in flight the run measured beside it (the average over the window where at least 80% of the peak is in progress). Measured in flight is below the burst size for the fastest designs at moderate counts, because a short turn ends before the burst has all arrived, and where that window is under 20 s the simulator falls back to the whole run and understates it further; the knees sit where the window is long. Three seeds (different draws of tasks and arrival times).")
    A("- **Latency measures.** Time per output token: the median over calls of the steady window; tokens per second per user is 1000 over it. Time to first token: the 90th percentile over calls after a session's first call (the target of 2 s applies to them in both scenarios), the median of first calls separately. Task completion time: the median task latency of the run. Counts under 8 sessions in flight hold only a few tasks, and an unattended task varies from seconds to thousands of seconds, so task time at those counts is not drawn.")
    A("- **Knee.** A count meets the target when 90% of calls meet the first-token and per-token targets, some task succeeds and, for AGS-1U, the median task time is at most 1.25 times its light-load value (a light-load run of the same design, size and seed). The knee of a series is the largest count that meets the target below the smallest count above which every tested count misses; the first count that misses is the other side of it. The grid doubles, so the knee is first known within a factor of 2, then bisected to within 12.5% of the count. If the largest count tested (1,024) meets the target, the knee is a lower bound and marked so.")
    A("- **Cost and energy at the knee.** The run at the knee count, scored without extrapolation (the simulator's price rule, H100 $3.00 and B200 $5.00 per device-hour, $0.08 per kWh, PUE 1.3; tool waits charged, idle power charged through them): cost and energy per successful task. Sessions per dollar-hour is the sessions in flight over the cluster's price per hour (devices times the device price); sessions per kW is over the run's average power.")
    A("- **Seeds.** Every figure is the mean of the three seeds with the min to max beside it; the knee count is shown per seed.\n")
    for size in ("70b", "8b"):
        A(f"## {MODEL[size]}: the knee of each design\n")
        for scen in SCEN:
            A(f"**{SCEN[scen]}.** Sessions in flight and latency at the knee, with the cost and energy of a successful task there.\n")
            A(KNEE_HEAD)
            for d in ORDER:
                c = cell(D, size, scen, d)
                if c:
                    A(cell_row_knee(c))
            A("")
            miss = "; ".join(f"{SHORT[d]}: {', '.join(cell(D, size, scen, d)['miss_reasons']) or 'no miss'}" for d in ORDER if cell(D, size, scen, d))
            A(f"What is over its line at the first count that misses: {miss}.\n")
        A(f"![{MODEL[size]} latency against the sessions in the burst](inv47_latency_{size}.png)\n")
    A("## Two common loads: 32 and 128 sessions offered\n")
    A("Every design at the same offered burst, 32 and 128 sessions (mean of 3 seeds). The sessions in flight that the run measured are in the fourth column: a fast design finishes a short interactive turn before the burst has all arrived, so at 32 offered it holds fewer in flight "
      "than a slow one (at 128 every design holds about as many as were offered). Calls inside the target under 90% means the design is past its knee at that load.\n")
    A("| Model | Workload | Offered | Design | Sessions in flight | Time per token, median (ms) | Tokens per second per user | First token, calls after the first, 90th percentile (s) | First call, median first token (s) | Task time, median (s) | Calls inside the target | Seeds that meet |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    for size in ("70b", "8b"):
        for scen in SCEN:
            for n in COMMON:
                for d in ORDER:
                    c = cell(D, size, scen, d)
                    if c and c["at_count"][str(n)].get("tpot_ms_p50") is not None:
                        a = c["at_count"][str(n)]
                        A(f"| {MODEL[size]} | {SCEN[scen]} | {n} | {SHORT[d]} | {f1(a['sessions'], 0)} | {f1(a['tpot_ms_p50'])} | {f1(a['tok_s_user'], 0)} | {f1(a['ttft_later_p90_s'], 2)} | {f1(a['ttft_first_p50_s'], 2)} | {f1(a['task_p50_s'], 0)} | {f1(100 * a['attainment'], 0)}% | {a['pass_seeds']} of 3 |")
    A("")
    A("## One session alone\n")
    A("The first count of the grid: a single session, no queueing (mean of 3 seeds; few calls, so the quantiles are noisy for the first-call column).\n")
    A("| Model | Workload | Design | Time per token (ms) | Tokens per second per user | First token, median, all calls (s) | First call, median (s) | Task time (s) |\n|---|---|---|---|---|---|---|---|")
    for size in ("70b", "8b"):
        for scen in SCEN:
            for d in ORDER:
                c = cell(D, size, scen, d)
                if c and c["alone"].get("tpot_ms_p50") is not None:
                    a = c["alone"]
                    A(f"| {MODEL[size]} | {SCEN[scen]} | {SHORT[d]} | {f1(a['tpot_ms_p50'])} | {f1(a['tok_s_user'], 0)} | {f1(a['ttft_p50_s'], 3)} | {f1(a['ttft_first_p50_s'], 2)} | {f1(a['task_p50_s'], 0)} |")
    A("")
    A("## Latency against the burst size, every count\n")
    for size in ("70b", "8b"):
        for scen in SCEN:
            A(f"**{MODEL[size]}, {SCEN[scen]}** (mean of 3 seeds; \"Seeds that meet\" counts the seeds whose run at that count meets the target).\n")
            A(curve_table(size, scen, D))
            A("")
    A("## Expectations against results\n")
    A(check_text(D))
    A("## Cross-check\n")
    A(cross_text(D))
    A("## Limits and known gaps\n")
    A(limits_text(D))
    A("## Next question\n")
    A(next_text(D))
    return "\n".join(L).rstrip("\n") + "\n"


def cv(xs):
    xs = [x for x in xs if x]
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5 / m


def stats(D):
    """The numbers the findings and the expectation checks quote."""
    st = {}
    # per-user speed alone and at the knee
    for size in MODEL:
        for scen in SCEN:
            al = {d: cell(D, size, scen, d)["alone"]["tok_s_user"] for d in ORDER if cell(D, size, scen, d)}
            st[f"alone|{size}|{scen}"] = al
    # knee spread across seeds, in grid steps (ratio of the largest to the smallest knee count)
    ratios, tcv = [], []
    for key, c in D["cells"].items():
        ks = [n for n in c["knee_n"] if n]
        if len(ks) == 3:
            ratios.append(max(ks) / min(ks))
        for n in ("2", "4", "8", "16"):
            v = [s["points"][n]["tpot_ms_p50"] for s in c["seeds"] if n in s["points"]]
            if len(v) == 3:
                tcv.append(cv(v))
    st["knee_ratio_max"], st["tpot_cv_mean"] = max(ratios), mean([x for x in tcv if x is not None])
    st["tpot_cv_max"] = max(x for x in tcv if x is not None)
    return st


def findings_text(D):
    F = D["findings"]
    out = []
    A = out.append
    A("**Reading the answer.** Sessions in flight at the knee are counts for the whole cluster, and the clusters differ in size (2 to 224 chips), so the comparison that decides is per dollar-hour and per kW. "
      "A knee is bracketed to within 12.5% of its count, so a lead smaller than that is not resolved.\n")
    n_cap = sum(1 for f in F.values() if f["most_per_dollar"] == "capacity")
    a70 = runner_up(D, "70b", "AGS-1I", "sessions_per_usd_hour")
    w70 = runner_up(D, "70b", "AGS-1I", "sessions_per_kw")
    A(f"- **Most sessions inside the target per dollar and per watt.** Capacity-first (four HBM3e stacks) in {n_cap} of 4 cells by dollar, and in {sum(1 for f in F.values() if f['most_per_watt'] == 'capacity')} of 4 by watt; the exception is 70B interactive turns, where B200 leads capacity-first by "
      f"{100 * (a70[2] - 1):.0f}% per dollar and {100 * (w70[2] - 1):.0f}% per watt, inside the width of a knee. At 8B capacity-first leads by {runner_up(D, '8b', 'AGS-1I', 'sessions_per_usd_hour')[2]:.2f}x (interactive) and {runner_up(D, '8b', 'AGS-1U', 'sessions_per_usd_hour')[2]:.2f}x (unattended) per dollar.")
    sp_cost = {(z, sc): kn(D, z, sc, "speed")["usd_per_task"] / kn(D, z, sc, F[f"{z}|{sc}"]["cheapest_per_task"])["usd_per_task"] for z in MODEL for sc in SCEN}
    n_sp_top = sum(1 for z in MODEL for sc in SCEN if F[f"{z}|{sc}"]["most_sessions"] == "speed")
    c128 = lambda z, d, k: cell(D, z, "AGS-1I", d)["at_count"]["128"][k]   # noqa: E731
    A(f"- **Speed-first.** It holds the most sessions in flight in {n_sp_top} of 4 cells ({lo_hi_text([kn(D, z, 'AGS-1I', 'speed')['sessions'] for z in MODEL])} on interactive turns, on {lo_hi_text([kn(D, z, 'AGS-1I', 'speed')['devices'] for z in MODEL])} chips), and at the same burst of 128 interactive turns at 70B it still meets the target "
      f"(first token {c128('70b', 'speed', 'ttft_later_p90_s'):.2f} s, {c128('70b', 'speed', 'tok_s_user'):.0f} tokens per second per user) where the other four designs have passed their knees. "
      f"Per successful task at its knee it costs {min(sp_cost.values()):.1f}x to {max(sp_cost.values()):.1f}x the cheapest design in each cell, and it is last per dollar-hour at 70B.")
    al = {size: {d: cell(D, size, "AGS-1I", d)["alone"]["tok_s_user"] for d in ORDER} for size in MODEL}
    f70, f8 = F["70b|AGS-1I"]["fastest_per_user_at_one"], F["8b|AGS-1I"]["fastest_per_user_at_one"]
    A(f"- **Where per-user speed matters.** One session alone decodes at {lo_hi_text([al['70b'][d] for d in CHART], 0)} tokens per second at 70B and {lo_hi_text([al['8b'][d] for d in CHART], 0)} at 8B across the five designs; the fastest is {SHORT[f70]} at 70B ({al['70b'][f70]:.0f}) and {SHORT[f8]} at 8B ({al['8b'][f8]:.0f}), "
      f"and speed-first alone ({al['70b']['speed']:.0f} at 70B) is no faster than capacity-first ({al['70b']['capacity']:.0f}). {trace_reason(trace())} Speed-first's advantage is that its per-user speed and first token hold as the burst grows (interactive turns at 70B, 128 offered: {c128('70b', 'speed', 'tok_s_user'):.0f} tokens per second against {c128('70b', 'capacity', 'tok_s_user'):.0f} to {c128('70b', 'b200', 'tok_s_user'):.0f}), "
      "so it matters on interactive turns at a load the other designs cannot meet at that cluster size, and not for one user on an empty system.")
    A(f"- **Task time.** At the knee an interactive turn takes {lo_hi_text([kn(D, '70b', 'AGS-1I', d)['task_p50_s'] / cell(D, '70b', 'AGS-1I', d)['light']['task_p50_s'] for d in CHART], 1, 'x')} its light-load time at 70B and {lo_hi_text([kn(D, '8b', 'AGS-1I', d)['task_p50_s'] / cell(D, '8b', 'AGS-1I', d)['light']['task_p50_s'] for d in CHART], 1, 'x')} at 8B: the per-call target does not bound the turn. "
      "An unattended session is held by the 1.25x task deadline.")
    return "\n".join(out) + "\n"


def check_text(D):
    F = D["findings"]
    st = stats(D)
    out = []
    A = out.append
    al = lambda size, d: cell(D, size, "AGS-1I", d)["alone"]["tok_s_user"]   # noqa: E731
    A(f"- **E1 (per-user speed alone, speed-first fastest by 2x to 4x): not held.** One session alone decodes at {al('70b', 'speed'):.0f} tokens per second on the speed-first chip at 70B (median {cell(D, '70b', 'AGS-1I', 'speed')['alone']['tpot_ms_p50']:.1f} ms a token), "
             f"against {al('70b', 'capacity'):.0f} on capacity-first, {al('70b', 'h100'):.0f} on H100, {al('70b', 'b200'):.0f} on B200 and {al('70b', 'lp8'):.0f} on LPDDR5X; at 8B {al('8b', 'speed'):.0f} against {al('8b', 'capacity'):.0f}, {al('8b', 'h100'):.0f}, {al('8b', 'b200'):.0f} and {al('8b', 'lp8'):.0f}. "
             f"B200 is the fastest at both sizes; speed-first is {100 * (1 - al('70b', 'speed') / al('70b', 'capacity')):.0f}% slower than capacity-first at 70B, and its BF16 form ({al('70b', 'speed-bf16'):.0f}) is no faster, so the chip count is not the cause. "
             f"INV-47b traced it. {trace_reason(trace())} The hops between stages are not the cause ({(trace() or {'terms': {'70b/speed': {'hops_ms': 0}}})['terms']['70b/speed']['hops_ms']:.2f} ms). Under load the picture changes (E6).")
    n_abs = sum(1 for z in MODEL for sc in SCEN if F[f"{z}|{sc}"]["most_sessions"] == "speed")
    A(f"- **E2 (speed-first's knee far above the single-instance designs; per dollar, B200 at 70B and the four-stack chip at 8B): partly held.** Speed-first holds the most sessions in flight in {n_abs} of 4 cells (the fourth, 8B unattended, goes to {SHORT[F['8b|AGS-1U']['most_sessions']]}). "
             f"Per dollar the leaders are {', '.join(f'{SHORT[F[f'{z}|{sc}']['most_per_dollar']]} ({MODEL[z]}, {SCEN[sc]})' for z in ('70b', '8b') for sc in SCEN)}: B200 at 70B on interactive turns as predicted, capacity-first on 70B unattended sessions (not B200), capacity-first at 8B. Speed-first is the last per dollar at 70B and not first at 8B.")
    A("- **E3 (first token fails before decode speed on 70B interactive turns for capacity-first and H100; the task deadline binds the HBM chips on unattended work): half held.** "
      f"On 70B interactive turns, at the first count that misses, neither tail is over its line alone on capacity-first, H100 or B200 (the line under the knee table reads \"no single limit\"): at the capacity-first and H100 knees the 90th percentile of the first token is {kn(D, '70b', 'AGS-1I', 'capacity')['ttft_later_p90_s']:.2f} s and {kn(D, '70b', 'AGS-1I', 'h100')['ttft_later_p90_s']:.2f} s (line 2 s) and the median time per token {kn(D, '70b', 'AGS-1I', 'capacity')['tpot_ms_p50']:.0f} ms and {kn(D, '70b', 'AGS-1I', 'h100')['tpot_ms_p50']:.0f} ms (line 30 ms); the 10% of calls outside the target are the two tails together, not one. "
      "On unattended work the task deadline is what ends the knee for capacity-first, speed-first, H100 and B200 at both sizes, as predicted (the LPDDR5X chip at 70B fails the per-call rule instead).")
    lp = {(z, sc): kn(D, z, sc, "lp8")["usd_per_task"] / kn(D, z, sc, "capacity")["usd_per_task"] for z in MODEL for sc in SCEN}
    A(f"- **E4 (LPDDR5X appliance: a knee of a few sessions at 70B and a bandwidth wall; 4x to 10x the four-stack chip's cost per task at 8B): partly held.** At FP8 the 70B appliance meets the per-call rule at one session ({cell(D, '70b', 'AGS-1I', 'lp8')['alone']['tpot_ms_p50']:.0f} ms a token) and holds {kn(D, '70b', 'AGS-1I', 'lp8')['sessions']:.0f} sessions in flight on interactive turns and {kn(D, '70b', 'AGS-1U', 'lp8')['sessions']:.0f} on unattended ones, on 16 chips: not a few sessions per instance. "
             f"Its cost per successful task at the knee is {lp[('70b', 'AGS-1I')]:.1f}x to {lp[('70b', 'AGS-1U')]:.1f}x capacity-first's at 70B and {lp[('8b', 'AGS-1I')]:.1f}x to {lp[('8b', 'AGS-1U')]:.1f}x at 8B (predicted 4x to 10x at 8B).")
    ratios_i = [(z, d, kn(D, z, "AGS-1I", d)["task_p50_s"] / cell(D, z, "AGS-1I", d)["light"]["task_p50_s"]) for z in MODEL for d in CHART]
    r70 = [r for z, d, r in ratios_i if z == "70b"]
    r8 = [r for z, d, r in ratios_i if z == "8b"]
    ru = [kn(D, z, "AGS-1U", d)["task_p50_s"] / cell(D, z, "AGS-1U", d)["light"]["task_p50_s"] for z in MODEL for d in CHART]
    A(f"- **E5 (task time flat to 1.2x up to the knee; under 30% on interactive turns): not held on interactive turns, held on unattended sessions by construction.** On interactive turns the median task time at the knee is {min(r70):.1f}x to {max(r70):.1f}x its light-load value at 70B and {min(r8):.1f}x to {max(r8):.1f}x at 8B: meeting 2 s and 30 ms for 90% of calls lets the time per token rise several-fold (median {cell(D, '8b', 'AGS-1I', 'capacity')['alone']['tpot_ms_p50']:.1f} ms alone to {kn(D, '8b', 'AGS-1I', 'capacity')['tpot_ms_p50']:.0f} ms at the knee for capacity-first at 8B) and the median task time includes queueing and the first call, which is allowed 10 s. "
             f"On unattended sessions the knee is at {min(ru):.2f}x to {max(ru):.2f}x by the 1.25x deadline.")
    ranks = {}
    for z in MODEL:
        for sc in SCEN:
            ks = {d: kn(D, z, sc, d)["kj_per_task"] for d in CHART}
            ranks[(z, sc)] = sorted(ks, key=ks.get)
    a_hi = sum(1 for r in ranks.values() if r.index("speed") > r.index("capacity"))
    l_hi = sum(1 for r in ranks.values() if r.index("lp8") > r.index("capacity"))
    sp_i = {z: (kn(D, z, "AGS-1I", "speed")["tok_s_user"], max(kn(D, z, "AGS-1I", d)["tok_s_user"] for d in ("capacity", "h100", "b200"))) for z in MODEL}
    c128 = lambda z, d, k: cell(D, z, "AGS-1I", d)["at_count"]["128"][k]   # noqa: E731
    top_e = {d: sum(1 for r in ranks.values() if r[-1] == d) for d in CHART}
    A(f"- **E6 (energy per task above the HBM designs for speed-first and LPDDR5X; speed-first's per-user speed 1.3x or more of any HBM design at the knee): half held.** Per task at the knee, speed-first uses more energy than capacity-first in {a_hi} of 4 cells and LPDDR5X in {l_hi} of 4; "
             f"the most energy per task is on {', '.join(f'{SHORT[d]} in {n}' for d, n in top_e.items() if n)} of the 4 cells. At each design's own knee speed-first's per-user speed is not above the HBM designs' ({sp_i['70b'][0]:.0f} against {sp_i['70b'][1]:.0f} tokens per second at 70B): it holds {kn(D, '70b', 'AGS-1I', 'speed')['sessions'] / kn(D, '70b', 'AGS-1I', 'capacity')['sessions']:.1f}x the sessions of capacity-first there. "
             f"At the same burst of 128 interactive turns speed-first keeps {c128('70b', 'speed', 'tok_s_user'):.0f} tokens per second per user at 70B against {c128('70b', 'capacity', 'tok_s_user'):.0f}, {c128('70b', 'h100', 'tok_s_user'):.0f} and {c128('70b', 'b200', 'tok_s_user'):.0f} on capacity-first, H100 and B200 (first token {c128('70b', 'speed', 'ttft_later_p90_s'):.2f} s against {c128('70b', 'capacity', 'ttft_later_p90_s'):.1f}, {c128('70b', 'h100', 'ttft_later_p90_s'):.1f} and {c128('70b', 'b200', 'ttft_later_p90_s'):.1f} s), which is where its per-user speed matters.")
    A(f"- **E7 (seeds move a knee by at most one grid step, latency by under 15% away from the knee): held.** The largest knee count over the smallest across the three seeds is {st['knee_ratio_max']:.2f}x over all {len(D['cells'])} cells (under the factor of 2 of the grid; the bisection ends within 12.5%); the coefficient of variation of the median time per token at 2 to 16 sessions is {100 * st['tpot_cv_mean']:.1f}% on average and at most {100 * st['tpot_cv_max']:.1f}%. The seeds change the draw of tasks and arrival times and nothing else, so the spread understates the uncertainty of the model.")
    return "\n".join(out) + "\n"


def cross_text(D):
    cc = D["meta"].get("crosscheck")
    if not cc:
        return "Not run.\n"
    rows = cc["rows"]
    return (f"INV-28's cache holds {len(rows)} runs of the 70B LPDDR5X chip at FP8 weights (seed 1) that are the same jobs as this sweep's configuration. They were re-run through this sweep's `measure` (which adds the per-request quantiles), and the record's own fields were compared: "
            f"{'all agree to rounding' if cc['agree'] else 'THEY DISAGREE'} (slo attainment, median task latency, sessions in progress, tokens per second per user and successful tasks, {len(rows)} runs).\n")


def limits_text(D):
    return "\n".join([
        "- Rung R4: a system simulation driven by roofline device models and trace-fitted presets; nothing here is measured on a chip or a GPU. The price rule is the simulator's (H100 $3.00 and B200 $5.00 per device-hour; the other chips by die area, memory and package); INV-33's memory prices and INV-40's repricing are not applied, so a cost ratio between a GPU node and a chip depends on that rule.",
        "- The knee is the lab's rule (90% of calls inside 2 s and 30 ms, and for unattended sessions the 1.25x task deadline, an assumption; the first call of an interactive turn gets 10 s, also an assumption). A different target moves every knee; the curves show how.",
        "- A burst is a transient (INV-19): sessions arrive in 13 s and run to completion, so the steady state of a long-lived cluster is not simulated. The measured sessions in flight is the average over the window where at least 80% of the peak is in progress; where that window is under 20 s it falls back to the whole run and understates the count (small counts of short turns on the fastest designs).",
        "- Task time at counts under 8 sessions in flight rests on a few tasks, and an unattended task varies from seconds to thousands of seconds, so it is not drawn and not read; the light-load run of 100 sessions is the baseline.",
        "- Three seeds change the draw of tasks and arrival times only; they do not test the model's constants, so the narrow spread (E7) is not a statement of accuracy.",
        "- The speed-first chip at FP8 uses the chip count the FP8 capacity rule gives (224 at 70B, 20 at 8B), not INV-20's 560; the BF16 chip is run beside it and reaches a higher knee at a higher price. The other designs keep the BF16 chip counts (INV-26's convention). The LPDDR5X appliance is INV-26's eight-chip, eight-channel point at both sizes and is not optimised for either.",
        "- No design uses speculative decoding, disaggregation or a different scheduler than INV-06's best stack; two instances of each design run side by side.",
        "- Tool waits are TraceLab's, charged as wall time with the cluster held (the AGS-1 rule), so sessions per dollar-hour is the held sessions over the cluster price, not an arrival rate.",
    ]) + "\n"


def next_text(D):
    F = D["findings"]
    sp = [kn(D, z, sc, "speed")["usd_per_task"] / kn(D, z, sc, F[f"{z}|{sc}"]["cheapest_per_task"])["usd_per_task"] for z in MODEL for sc in SCEN]
    return (f"What is the first token and the stream per user worth to a person who waits for them, so that the speed-first design's flat latency to hundreds of sessions can be priced against its cost per successful task, {min(sp):.1f}x to {max(sp):.1f}x the cheapest design's at the knee? "
            "INV-17 priced a faster task at a developer's wage; this would price the first-token delay and the per-user speed at the load a rack is run at.\n")


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(D))
    for size in MODEL:
        figure(D, size, OUT_PNG.format(size=size))


if __name__ == "__main__":
    main()
