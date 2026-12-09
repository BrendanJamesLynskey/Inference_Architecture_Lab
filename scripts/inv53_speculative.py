#!/usr/bin/env python3
"""INV-53: speculative decoding on INV-52's like-for-like designs (8-bit weights, 8-bit KV cache): does it change the ranking or the speed gap, and where should the draft run?

Post-processing only; no simulation is run here. Reads `inv53_raw.json` (a copy of the simulator's `examples/inv53_speculative.json`, written by `examples/inv53_speculative.py --report`:
bracketed capacities of speed-first, hybrid and capacity-first at the link step middle (0.4 us) with and without a speculative setting, the precision read from the built simulations, the
decode-batch cutoff arithmetic and the extra-chip draft arithmetic), INV-33's price table, and writes `inv53_speculative.json` and `.md`.

    python3 scripts/inv53_speculative.py [path/to/inv53_speculative.json]    # a path is copied to results/investigation/

Capacity is measured (the bracketing probe of INV-19); the device-hour price is applied afterwards (INV-35's method, as INV-48, 49, 52 and 54): capital x new price / simulated price plus the
electricity as simulated, at INV-33's 2026 middle memory prices. Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). The no-speculation reference
of every cell is INV-52's bracket of the same design (INV-51's for the 3-chip capacity-first). Every ratio below compares designs at the same weight precision (8 bit), the same KV cache
(8 bit) and the same speculative setting, unless the column says it is a design against its own no-speculation cost. Acceptance per drafted token is an assumption in every head-draft row;
the two prompt-lookup rows use the yields measured by INV-22 and INV-22c.
"""
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "model"))
import inv48_hybrid_sram_kv as g48  # noqa: E402
import inv51_multichip_external_ram as g51  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv53_raw.json")
EXPECT = os.path.join(RES, "inv53_expectations.md")
OUT_JSON = os.path.join(RES, "inv53_speculative.json")
OUT_MD = os.path.join(RES, "inv53_speculative.md")
NOISE = g48.NOISE
CODING, C90, MEAS, REA = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share", "70B `agent-measured` preset", "70B shape t=1, 2% tool share"
E8 = "8B shape t=0, 2% tool share"
CELLS = [CODING, MEAS, C90, REA, E8]
SHORT = {CODING: "70B coding, 2% tool share", MEAS: "70B measured agent trace", C90: "70B coding, 90% tool share", REA: "70B reasoning", E8: "8B coding, 2% tool share"}
KINDS = ("spd", "hyb", "cap")
PRICE = {"spd": "speed", "hyb": "hyb-hbm1", "cap": "capacity"}
NAME = {"spd": "speed-first, SRAM weights", "hyb": "hybrid, SRAM weights", "cap": "capacity-first, HBM"}
MAIN = "hd4a70"
KS, ALPHAS = (2, 4, 8), (50, 70, 90)
HEADS = [f"hd{k}a{a}" for k in KS for a in ALPHAS]
CODE_NAME = {"none": "no speculation", "lk279": "prompt lookup, 2.79 tokens a step (INV-22c replay)", "lk380": "prompt lookup, 3.80 tokens a step (INV-22 curve at INV-22c's share)",
             "sm4a70": "separate 8B draft on the same chips, k 4, acceptance 0.7"}
PUE, USD_KWH = g48.PUE, g48.USD_KWH


def gm(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def xr(v):
    return "n/a" if v is None else f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def usd(v):
    return "n/a" if v is None else f"${v:.4f}" if v < 0.1 else f"${v:.3f}" if v < 1 else f"${v:.2f}"


def fmt(v, f):
    return "n/a" if v is None else f.format(v)


def code_name(c):
    if c in CODE_NAME:
        return CODE_NAME[c]
    k, a = c[2:].split("a")
    return f"draft head on the target's chips, k {k}, acceptance 0.{a[0]}" if a != "90" else f"draft head on the target's chips, k {k}, acceptance 0.9"


def load_raw(path=None):
    if path:
        shutil.copyfile(path, RAW)
    return json.load(open(RAW, encoding="utf-8"))


def parse(design):
    """'spd-fp8-hd4a70-mid' -> ('spd', 'hd4a70'); 'cap8-fp8-mid' -> ('cap', 'none')."""
    parts = design.split("-")
    kind = {"spd": "spd", "hyb": "hyb", "cap": "cap", "cap8": "cap"}[parts[0]]
    return kind, (parts[2] if len(parts) == 4 else "none")


def entry(rec, p):
    c = g48.cost(rec, p)
    return {"usd_rule": rec.get("usd_per_task"), "usd_2026_middle": c, "energy_kj": g48.energy_kj(rec), "sessions": rec.get("sessions_in_progress"),
            "sessions_per_chip": rec.get("sessions_per_chip"), "chips_per_instance": rec.get("chips_per_instance"), "devices": rec.get("devices"),
            "tok_s_user": rec.get("light_tok_s_user_p50"), "ttft_s": rec.get("light_ttft_p50_s"), "task_latency_s": rec.get("light_latency_p50_s"), "kv_peak_frac": rec.get("kv_peak_frac"),
            "busy_frac": rec.get("busy_frac"), "meets": rec.get("meets_target"), "limit": rec.get("limit"), "lo": rec.get("lo"), "hi": rec.get("hi"), "status": rec.get("status"),
            "tokens_per_verify": rec.get("spec_tokens_per_verify"), "draft_time_frac": rec.get("spec_draft_time_frac")}


def prices():
    P, _ = g48.price_points()
    return dict(P["2026|middle"])


def build(path=None):
    raw = load_raw(path)
    P = prices()
    R = {"schema": "inv53_speculative_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "noise": NOISE,
         "precision": raw["meta"]["precision_check"], "cutoff": raw["meta"]["cutoff"], "placement": raw["meta"]["placement"], "lookup_shares": raw["meta"]["lookup_shares"],
         "usd_per_device_hour_2026_middle": {d: P[d] for d in ("capacity", "speed", "hyb-hbm1")}, "cells": {}}
    ix = {}
    for r in raw["rows"]:
        d = r["design"]
        if not d.endswith("-mid"):
            continue
        kind, code = parse(d)
        ix.setdefault(r["cell"], {}).setdefault(kind, {}).setdefault(code, {})[r["seed"]] = r
    for cell in CELLS:
        ce = {}
        for kind in KINDS:
            for code, per in ix.get(cell, {}).get(kind, {}).items():
                ce.setdefault(kind, {})[code] = {"seeds": {str(s): entry(r, P[PRICE[kind]]) for s, r in per.items()}}
        R["cells"][cell] = ce
        for kind, codes in ce.items():
            for code, e in codes.items():
                e["gmean_usd_2026_middle"] = gm([v["usd_2026_middle"] for v in e["seeds"].values()])
                e["tok_s_user"] = mean([v["tok_s_user"] for v in e["seeds"].values()])
                # the same design at the same seeds without speculation (INV-52 / INV-51)
                base = codes.get("none")
                if base:
                    rs = {s: v["usd_2026_middle"] / base["seeds"][s]["usd_2026_middle"] for s, v in e["seeds"].items()
                          if s in base["seeds"] and v["usd_2026_middle"] and base["seeds"][s]["usd_2026_middle"]}
                    e["ratio_to_own_none_seeds"] = rs
                    e["ratio_to_own_none"] = gm(list(rs.values()))
                # against capacity-first with the same setting, same seeds (the like-for-like ratio)
                ref = ce.get("cap", {}).get(code)
                if ref and kind != "cap":
                    rs = {s: v["usd_2026_middle"] / ref["seeds"][s]["usd_2026_middle"] for s, v in e["seeds"].items()
                          if s in ref["seeds"] and v["usd_2026_middle"] and ref["seeds"][s]["usd_2026_middle"]}
                    e["ratio_to_cap_same_setting_seeds"] = rs
                    e["ratio_to_cap_same_setting"] = gm(list(rs.values()))
                    # the same ratio against capacity-first WITHOUT speculation (a speculating design against a non-speculating reference: shown, labelled, never the headline)
                    cn = ce.get("cap", {}).get("none")
                    if cn:
                        rs2 = {s: v["usd_2026_middle"] / cn["seeds"][s]["usd_2026_middle"] for s, v in e["seeds"].items()
                               if s in cn["seeds"] and v["usd_2026_middle"] and cn["seeds"][s]["usd_2026_middle"]}
                        e["ratio_to_cap_none"] = gm(list(rs2.values()))
    R["best"] = best_settings(R)
    R["summary"] = summary(R)
    return R


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def s1(e):
    return e["seeds"].get("1") if e else None


def cost1(R, cell, kind, code):
    e = R["cells"].get(cell, {}).get(kind, {}).get(code)
    v = s1(e)
    return v["usd_2026_middle"] if v else None


def best_settings(R):
    """Per cell: each design's cheapest head setting (seed 1) among the settings run, capacity-first's cheapest, and the ratio of the two; and the same at every acceptance (the best k at
    each assumed acceptance, so the choice of 'best' does not just pick the highest assumed acceptance)."""
    out = {}
    for cell in CELLS:
        o = {"by_design": {}, "by_alpha": {}}
        for kind in KINDS:
            c = {code: cost1(R, cell, kind, code) for code in HEADS if cost1(R, cell, kind, code)}
            if c:
                b = min(c, key=c.get)
                o["by_design"][kind] = {"code": b, "usd": c[b], "n_settings": len(c)}
        for a in ALPHAS:
            row = {}
            for kind in KINDS:
                c = {f"hd{k}a{a}": cost1(R, cell, kind, f"hd{k}a{a}") for k in KS}
                c = {k: v for k, v in c.items() if v}
                if c:
                    b = min(c, key=c.get)
                    row[kind] = {"code": b, "usd": c[b], "n_settings": len(c)}
            if row:
                o["by_alpha"][str(a)] = row
        cap = o["by_design"].get("cap")
        for kind in ("spd", "hyb"):
            b = o["by_design"].get(kind)
            if b and cap:
                b["ratio_to_cap_best"] = b["usd"] / cap["usd"]
        for a, row in o["by_alpha"].items():
            for kind in ("spd", "hyb"):
                if kind in row and "cap" in row:
                    row[kind]["ratio_to_cap_best"] = row[kind]["usd"] / row["cap"]["usd"]
        out[cell] = o
    return out


def proxy_own(R):
    """The noise cross-check: light-load task latency over sessions at the target, a design with the main point against the same design without speculation, same seeds. The bracketed cost per task
    divides by the mean latency of the tasks the loaded run completed and moves a lot between seeds when speculation is on; this proxy uses only the sessions the bracket found and the light-load
    median latency, and is stable to a few per cent between seeds. It leaves out the energy (under 3% of the cost) and any difference between the loaded and the light-load latency."""
    out = {}
    for cell in CELLS:
        for kind in KINDS:
            n, m = ent(R, cell, kind, "none"), ent(R, cell, kind, MAIN)
            if not n or not m:
                continue
            rs = {s: (m["seeds"][s]["task_latency_s"] / m["seeds"][s]["sessions"]) / (n["seeds"][s]["task_latency_s"] / n["seeds"][s]["sessions"]) for s in m["seeds"]
                  if s in n["seeds"] and m["seeds"][s]["sessions"] and n["seeds"][s]["sessions"] and m["seeds"][s]["task_latency_s"] and n["seeds"][s]["task_latency_s"]}
            if rs:
                out.setdefault(cell, {})[kind] = {"ratio": gm(list(rs.values())), "min": min(rs.values()), "max": max(rs.values()), "n": len(rs)}
    return out


def summary(R):
    """The figures the prose and the site section quote, every one read from the cells."""
    S = {"main": {}, "none": {}, "own": {}, "cap_own_seeds": {}, "cap_main_usd_seeds": {}, "cap_none_usd_seeds": {}}
    for cell in CELLS:
        for kind in ("spd", "hyb"):
            for code, key in (("none", "none"), (MAIN, "main")):
                e = ent(R, cell, kind, code)
                if e and e.get("ratio_to_cap_same_setting") is not None:
                    rs = list(e["ratio_to_cap_same_setting_seeds"].values())
                    S[key].setdefault(cell, {})[kind] = {"ratio": e["ratio_to_cap_same_setting"], "n": len(rs), "min": min(rs), "max": max(rs)}
            e = ent(R, cell, kind, MAIN)
            if e and e.get("ratio_to_own_none"):
                S["own"].setdefault(cell, {})[kind] = e["ratio_to_own_none"]
        e = ent(R, cell, "cap", MAIN)
        if e and e.get("ratio_to_own_none"):
            S["own"].setdefault(cell, {})["cap"] = e["ratio_to_own_none"]
    e = ent(R, CODING, "cap", MAIN)
    S["cap_main_usd_seeds"] = {s: v["usd_2026_middle"] for s, v in e["seeds"].items()}
    S["cap_none_usd_seeds"] = {s: v["usd_2026_middle"] for s, v in ent(R, CODING, "cap", "none")["seeds"].items()}
    S["cap_main_sessions_seeds"] = {s: v["sessions"] for s, v in e["seeds"].items()}
    c0, c1 = spd1(R, CODING, "cap", "none"), spd1(R, CODING, "cap", MAIN)
    S["proxy_own"] = proxy_own(R)
    S["bestvbest"], S["none_s1"] = {}, {}
    for cell in CELLS:
        for kind in ("spd", "hyb"):
            b = R["best"][cell]["by_design"].get(kind)
            if b and "ratio_to_cap_best" in b:
                S["bestvbest"].setdefault(cell, {})[kind] = {"ratio": b["ratio_to_cap_best"], "code": b["code"], "cap_code": R["best"][cell]["by_design"]["cap"]["code"]}
            e = ent(R, cell, kind, "none")
            if e and "1" in e.get("ratio_to_cap_same_setting_seeds", {}):
                S["none_s1"].setdefault(cell, {})[kind] = e["ratio_to_cap_same_setting_seeds"]["1"]
    S["speed_gap"] = {k: {"none": spd1(R, CODING, k, "none") / c0, "main": spd1(R, CODING, k, MAIN) / c1, "gain": spd1(R, CODING, k, MAIN) / spd1(R, CODING, k, "none")} for k in ("spd", "hyb")}
    S["speed_gain_cap"] = c1 / c0
    return S


# ---------------------------------------------------------------------------------------------------------------- lookups
def ent(R, cell, kind, code):
    return R["cells"].get(cell, {}).get(kind, {}).get(code)


def val(R, cell, kind, code, key):
    e = ent(R, cell, kind, code)
    return e.get(key) if e else None


def spd1(R, cell, kind, code, key="tok_s_user"):
    v = s1(ent(R, cell, kind, code))
    return v.get(key) if v else None


HEAD = ("| Design | Chips a copy | Sessions in flight at the target | $ per task, 2026 middle | x own cost without speculation | x capacity-first, same setting | kJ per task | Tokens per second, one user | First token (s) | Seeds |\n"
        "|---|---|---|---|---|---|---|---|---|---|")


def row_md(R, cell, kind, code, label=None):
    e = ent(R, cell, kind, code)
    if not e:
        return None
    s = e["seeds"].get("1") or next(iter(e["seeds"].values()))
    lab = label or f"{NAME[kind]}, {code_name(code)}"
    if not s["meets"] or not e.get("gmean_usd_2026_middle"):
        return f"| {lab} | {s['chips_per_instance']} | no count of sessions meets the target (misses at {s['hi']}) | | | | | | | {len(e['seeds'])} |"
    own = e.get("ratio_to_own_none")
    cap = 1.0 if kind == "cap" else e.get("ratio_to_cap_same_setting")
    return (f"| {lab} | {s['chips_per_instance']} | {fmt(mean([v['sessions'] for v in e['seeds'].values()]), '{:,.0f}')} | {usd(e['gmean_usd_2026_middle'])} | {xr(own) if code != 'none' else '1.00x'} | "
            f"{xr(cap)} | {fmt(mean([v['energy_kj'] for v in e['seeds'].values()]), '{:.1f}')} | {fmt(e.get('tok_s_user'), '{:.0f}')} | {fmt(mean([v['ttft_s'] for v in e['seeds'].values()]), '{:.3f}')} | "
            f"{len(e['seeds'])} |")


def cell_table(R, cell, codes):
    rows = []
    for code in codes:
        for kind in ("cap", "spd", "hyb"):
            r = row_md(R, cell, kind, code)
            if r:
                rows.append(r)
    return HEAD + "\n" + "\n".join(rows)


def codes_in(R, cell):
    s = set()
    for kind in KINDS:
        s |= set(R["cells"].get(cell, {}).get(kind, {}))
    order = ["none"] + HEADS + ["lk279", "lk380", "sm4a70"]
    return [c for c in order if c in s]


def main_table(R):
    """The headline: each design against capacity-first at the same setting, no speculation and the main point, every cell."""
    L = ["| Workload | Speed-first, no speculation | Speed-first, head k 4 acc 0.7 | Hybrid, no speculation | Hybrid, head k 4 acc 0.7 | Capacity-first: main point against its own no-speculation cost |", "|---|---|---|---|---|---|"]
    for cell in CELLS:
        def f(kind, code):
            e = ent(R, cell, kind, code)
            v = e.get("ratio_to_cap_same_setting") if e else None
            return "not run" if v is None else f"{xr(v)} ({len(e['ratio_to_cap_same_setting_seeds'])} seed{'s' if len(e['ratio_to_cap_same_setting_seeds']) > 1 else ''})"
        cp = ent(R, cell, "cap", MAIN)
        cs = xr(cp.get("ratio_to_own_none")) if cp and cp.get("ratio_to_own_none") else "not run"
        L.append(f"| {SHORT[cell]} | {f('spd', 'none')} | {f('spd', MAIN)} | {f('hyb', 'none')} | {f('hyb', MAIN)} | {cs} |")
    return "\n".join(L)


def own_table(R):
    L = ["| Workload | Capacity-first | Speed-first | Hybrid |", "|---|---|---|---|"]
    for cell in CELLS:
        def f(kind):
            e = ent(R, cell, kind, MAIN)
            return xr(e.get("ratio_to_own_none")) if e and e.get("ratio_to_own_none") else "not run"
        L.append(f"| {SHORT[cell]} | {f('cap')} | {f('spd')} | {f('hyb')} |")
    return "\n".join(L) + "\n\nCost per task of the design with a head draft (k 4, acceptance 0.7) divided by the cost of the same design without speculation (INV-52 / INV-51), same workload and seeds; under 1.00x is cheaper."


def speed_table(R):
    L = ["| Design (70B coding, 2% tool share, seed 1) | No speculation | Head k 4 acc 0.7 | Gain | Prompt lookup 2.79 | Separate draft, same chips | First token: none / head (s) |", "|---|---|---|---|---|---|---|"]
    for kind in ("cap", "spd", "hyb"):
        a, b = spd1(R, CODING, kind, "none"), spd1(R, CODING, kind, MAIN)
        lk, sm = spd1(R, CODING, kind, "lk279"), spd1(R, CODING, kind, "sm4a70")
        t0, t1 = spd1(R, CODING, kind, "none", "ttft_s"), spd1(R, CODING, kind, MAIN, "ttft_s")
        L.append(f"| {NAME[kind]} | {fmt(a, '{:.0f}')} | {fmt(b, '{:.0f}')} | {xr(b / a) if a and b else 'n/a'} | {fmt(lk, '{:.0f}')} | {fmt(sm, '{:.0f}')} | {fmt(t0, '{:.4f}')} / {fmt(t1, '{:.4f}')} |")
    c0, c1 = spd1(R, CODING, "cap", "none"), spd1(R, CODING, "cap", MAIN)
    gaps = []
    for kind in ("spd", "hyb"):
        a, b = spd1(R, CODING, kind, "none"), spd1(R, CODING, kind, MAIN)
        if a and b and c0 and c1:
            gaps.append(f"{NAME[kind]}: {xr(a / c0)} of capacity-first's speed without speculation, {xr(b / c1)} with it")
    return "\n".join(L) + "\n\nTokens a second for one user at light load (median over requests). Speed gap, one user: " + "; ".join(gaps) + "."


def grid_table(R, kind):
    L = [f"| {NAME[kind]}, 70B coding | acceptance 0.5 | acceptance 0.7 | acceptance 0.9 |", "|---|---|---|---|"]
    base = cost1(R, CODING, kind, "none")
    for k in KS:
        cells = []
        for a in ALPHAS:
            v = cost1(R, CODING, kind, f"hd{k}a{a}")
            cells.append("not run" if v is None else xr(v / base))
        L.append(f"| k {k} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n\nSeed 1: cost per task over the same design's seed-1 cost without speculation; under 1.00x is cheaper. Acceptance is an assumption. One seed each, and a seed moved the speculative cost threefold (see the seeds table), so neighbouring cells are not ordered by this table."


def best_table(R):
    L = ["| Workload | Speed-first best head setting | Hybrid best head setting | Capacity-first best head setting | Speed-first / capacity-first, each at its best | Hybrid / capacity-first, each at its best |", "|---|---|---|---|---|---|"]
    for cell in CELLS:
        b = R["best"][cell]["by_design"]

        def nm(kind):
            x = b.get(kind)
            return f"{x['code'][2:].replace('a', ', acc 0.')} ({x['n_settings']} run)" if x else "not run"
        L.append(f"| {SHORT[cell]} | {nm('spd')} | {nm('hyb')} | {nm('cap')} | {xr(b.get('spd', {}).get('ratio_to_cap_best')) if b.get('spd') and b.get('cap') else 'n/a'} | "
                 f"{xr(b.get('hyb', {}).get('ratio_to_cap_best')) if b.get('hyb') and b.get('cap') else 'n/a'} |")
    return "\n".join(L) + "\n\nSeed 1. Head setting k, acceptance. 'Best' is the cheapest of the settings run for that design in that cell: in the coding cell all nine for capacity-first and a cross of five for the SRAM designs; elsewhere the main point and, for capacity-first, the nine. Acceptance is assumed, so the cheapest setting is usually the highest assumed acceptance; the next table fixes the acceptance instead."


def alpha_table(R):
    L = ["| Assumed acceptance | Speed-first / capacity-first | Hybrid / capacity-first | Best k: speed-first, hybrid, capacity-first |", "|---|---|---|---|"]
    for a in ALPHAS:
        row = R["best"][CODING]["by_alpha"].get(str(a), {})
        ks = ", ".join(row[k]["code"][2:].split("a")[0].replace("d", "") if k in row else "n/a" for k in KINDS)
        L.append(f"| 0.{str(a)[0]}{'' if a != 90 else ''} | {xr(row.get('spd', {}).get('ratio_to_cap_best'))} | {xr(row.get('hyb', {}).get('ratio_to_cap_best'))} | {ks} |")
    return "\n".join(L) + "\n\n70B coding, 2% tool share, seed 1: at each assumed acceptance every design takes its cheapest k among those run (k 2, 4, 8)."


def seeds_table(R):
    L = ["| Design | Seed 1 | Seed 2 | Seed 3 | Seed 4 | Seed 5 | Geometric mean | Range |", "|---|---|---|---|---|---|---|---|"]
    for kind in ("spd", "hyb"):
        for code in ("none", MAIN):
            e = ent(R, CODING, kind, code)
            rs = e.get("ratio_to_cap_same_setting_seeds") if e else None
            if not rs:
                continue
            L.append(f"| {NAME[kind]}, {code_name(code)} | " + " | ".join(xr(rs.get(str(i))) if rs.get(str(i)) else "not run" for i in (1, 2, 3, 4, 5)) + f" | {xr(e['ratio_to_cap_same_setting'])} | {xr(min(rs.values()))} to {xr(max(rs.values()))} |")
    return "\n".join(L) + "\n\nCost per task over capacity-first with the same setting (none against none, head against head), same seed."


def proxy_table(R):
    L = ["| Workload | Capacity-first | Speed-first | Hybrid |", "|---|---|---|---|"]
    P = R["summary"]["proxy_own"]
    for cell in CELLS:
        def f(kind):
            x = P.get(cell, {}).get(kind)
            return "not run" if not x else f"{xr(x['ratio'])}" + (f" ({xr(x['min'])} to {xr(x['max'])}, {x['n']} seeds)" if x["n"] > 1 else " (1 seed)")
        L.append(f"| {SHORT[cell]} | {f('cap')} | {f('spd')} | {f('hyb')} |")
    return "\n".join(L) + "\n\nLight-load task latency divided by sessions at the target, the main point against the same design without speculation, same seeds; under 1.00x means speculation lowers the cost a task. A cross-check of the bracketed cost, which moves threefold between seeds with speculation on (see the seeds table); it leaves out energy (under 3% of the cost) and any difference between loaded and light-load latency."


def cutoff_table(R):
    L = ["| Design, setting (70B) | Tokens a pass | Crossing at 4k context | Crossing at 16k context | Speed-up of one row at b = 1 / 8 / 32 / 128 / 256 (4k context) |", "|---|---|---|---|---|"]
    for key, v in R["cutoff"].items():
        if not key.startswith("70b|") or v["code"] not in (MAIN, "lk279", "sm4a70"):
            continue
        r = {x["b"]: x["factor"] for x in v["by_ctx"]["4096"]["rows"]}
        cr = lambda c: ("none up to 256" if v["by_ctx"][c]["crossing_b"] is None else f"{v['by_ctx'][c]['crossing_b']} rows")   # noqa: E731
        L.append(f"| {NAME[v['kind']]}, {code_name(v['code'])} | {v['expected_tokens']:.2f} | {cr('4096')} | {cr('16384')} | " + " / ".join(f"{r[b]:.2f}" for b in (1, 8, 32, 128, 256)) + " |")
    return "\n".join(L) + "\n\nOne decode step of b rows each holding the context shown: the speed-up of one row's token rate = tokens a pass x plain step time / speculative step time, from the simulator's own step costs (no queueing, no prefill in the step). The same b rows on the same chips, so the per-chip token rate moves by the same factor. Crossing = the smallest b in {1, 2, 4, 8, 16, 32, 64, 128, 256} where the factor is under 1.00 (speculation would be switched off at that many rows a copy or more)."


def placement_table(R):
    L = ["| Design (70B), b rows of 4k context | Plain step (us) | Verify pass alone (us) | Head on the target's chips: step (us), speed-up | 4 draft passes of the 8B draft on one extra chip (us) | Extra chip, speed-up at a 0.4 / 2 / 10 / 50 us round trip |", "|---|---|---|---|---|---|"]
    for key, v in sorted(R["placement"].items(), key=lambda kv: (KINDS.index(kv[1]["kind"]), kv[1]["b"])):
        ec = v["extra_chip"]
        L.append(f"| {NAME[v['kind']]}, b = {v['b']} | {v['plain_s'] * 1e6:.0f} | {v['verify_s'] * 1e6:.0f} | {v['head_step_s'] * 1e6:.0f}, {v['head_factor']:.2f}x | {v['draft_one_chip_s'] * 1e6:.0f} | "
                 + " / ".join(f"{ec[r]['factor']:.2f}" for r in ("0.4", "2.0", "10.0", "50.0")) + " |")
    return "\n".join(L) + "\n\nArithmetic on the simulator's cost model, not a simulation: k 4, acceptance 0.7 (2.77 tokens a pass), draft = Llama-3-8B at 8 bits on one capacity-first chip running its four passes back to back, one round trip a step. Upper bound: the draft's own KV and the chip's capacity for every session of an instance are not charged."


def precision_section(R):
    L = ["| Design (70B coding) | Weight bytes a value | KV bytes a value | Weight format | KV format | Chips a copy | Speculation |", "|---|---|---|---|---|---|---|"]
    for k, v in R["precision"].items():
        if not k.startswith("70b|"):
            continue
        sp = v["speculative"]
        L.append(f"| {k.split('|')[1]} | {v['weight_bytes']} | {v['kv_bytes']} | {v['weight_format']} | {v['kv_format']} | {v['chips']} | "
                 + ("none" if not sp else f"{sp['drafter']}, draft {sp['draft']}, k {sp['gamma']}, " + (f"share {sp['ngram_share']}" if sp['drafter'] == 'lookup' else f"acceptance {sp['alpha']}")) + " |")
    return "\n".join(L)


NARR = {}


def render(R, narrative):
    exp = open(EXPECT, encoding="utf-8").read().split("\n", 2)[2].strip()
    L = ["# INV-53: speculative decoding on INV-52's like-for-like designs\n",
         "Generated by `scripts/inv53_speculative.py` from `inv53_raw.json` (the simulator's `examples/inv53_speculative.json`) and INV-33's price table into `inv53_speculative.json`. "
         "Rung R4 (system-level simulator priced with a die-cost model; nothing measured on a chip). **Weights 8-bit, KV cache 8-bit (FP8), both read from the built job configuration (table below), not from the simulator's defaults.** "
         "Link 0.4 microseconds a ring step, 2026 middle prices. A ratio inside 1/1.28 to 1.28 is not a finding (INV-19's seed noise, 28%). **Acceptance per drafted token is an assumption in every head-draft row;** the lookup rows use the yields measured in INV-22 and INV-22c. Every ratio is at the same weight precision, the same KV cache and the same speculative setting unless its heading says it is a design against its own cost without speculation.\n",
         narrative["answer"], "", "## Precision, read from the built simulations\n", precision_section(R), "",
         "## What the simulator does on a pipeline (new, opt-in)\n", narrative["model"], "",
         "## Like-for-like: cost per task against capacity-first at the same setting\n", main_table(R), "",
         "## Each design against its own cost without speculation\n", own_table(R), "",
         "## Noise cross-check: latency over sessions, each design against its own cost without speculation\n", proxy_table(R), "",
         "## One user's speed (70B coding, 2% tool share)\n", speed_table(R), ""]
    L += ["## Best setting of each design against capacity-first at its own best setting\n", best_table(R), "", alpha_table(R), "",
          "## Seeds, 70B coding at 2% tool share (three without speculation, five with the main point)\n", seeds_table(R), "",
          "## The head-draft grid in 70B coding\n"] + [grid_table(R, k) + "\n" for k in KINDS]
    for cell in CELLS:
        L += [f"## {SHORT[cell]}, every setting run\n", cell_table(R, cell, codes_in(R, cell)), ""]
    L += ["## Batch cutoff\n", cutoff_table(R), "", narrative["cutoff"], "",
          "## Where the draft should run\n", placement_table(R), "", narrative["placement"], ""]
    for k in ("say", "limits", "site"):
        L += [narrative[k], ""]
    L += ["## Expectations, committed before any scored run (unchanged)\n", exp, "", "## Expectations scored\n", narrative["scored"], ""]
    return "\n".join(L) + "\n"


def main():
    a = sys.argv[1:]
    R = build(a[0] if a else None)
    import inv53_narrative as nar   # noqa: E402  (prose of the write-up, every figure read from R)
    narr = nar.narrative(R, sys.modules[__name__])
    R["answer"] = narr["answer"]
    for k in ("site_title", "site_answer", "site_fig_title"):
        R[k] = narr[k]
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(R, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(render(R, narr))
    print("written", OUT_JSON)


if __name__ == "__main__":
    main()
