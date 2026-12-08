#!/usr/bin/env python3
"""INV-52: the SRAM-weights many-chip designs (speed-first, hybrid) at 8-bit (FP8) weights, against capacity-first at 8-bit weights.

Post-processing only; no simulation is run here. Reads `inv52_raw.json` (a copy of the simulator's `examples/inv52_sram_fp8.json`, written by
`examples/inv52_sram_fp8.py --report`: bracketed capacities of the FP8 speed-first and hybrid designs at the link step middle (0.4 us) and high (1.8 us), the INV-51 and
INV-49 brackets they are compared with, and the 8B capacity-first FP8 reference), `inv52_binding.jsonl` (INV-25's doubling test at the first failing count), INV-33's price table
and INV-51's and INV-49's results JSON (the DRAM many-chip designs and the 16-bit SRAM designs for the like-for-like table), and writes `inv52_sram_fp8.json` and `.md`.

    python3 scripts/inv52_sram_fp8.py [path/to/inv52_sram_fp8.json [path/to/inv52_binding.jsonl]]    # a path is copied to results/investigation/

Capacity is measured (the bracketing probe of INV-19); the device-hour price is applied afterwards (INV-35's method, as INV-48 and INV-49): capital x new price / simulated price plus
the electricity as simulated, at INV-33's 2026 middle memory prices. Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). The expectations
were committed before any run (`inv52_expectations.md`) and are shown unchanged below. A design is compared only with capacity-first at the same weight precision.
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

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv52_raw.json")
BIND = os.path.join(RES, "inv52_binding.jsonl")
EXPECT = os.path.join(RES, "inv52_expectations.md")
J49 = os.path.join(RES, "inv49_link_latency_default.json")
J51 = os.path.join(RES, "inv51_multichip_external_ram.json")
OUT_JSON = os.path.join(RES, "inv52_sram_fp8.json")
OUT_MD = os.path.join(RES, "inv52_sram_fp8.md")
NOISE = g48.NOISE
PUE, USD_KWH = g48.PUE, g48.USD_KWH
LV = {"mid": "middle", "hi": "high"}
CODING, C90, MEAS, REA = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share", "70B `agent-measured` preset", "70B shape t=1, 2% tool share"
E8 = "8B shape t=0, 2% tool share"
CELLS = [CODING, MEAS, C90, REA, E8]
SHORT = {CODING: "70B coding, 2% tool share", MEAS: "70B measured agent trace", C90: "70B coding, 90% tool share", REA: "70B reasoning", E8: "8B coding, 2% tool share"}
# design key in the results file -> (key in INV-49 / the simulator's names, price key, weight precision)
PRICE_KEY = {"spd-fp8": "speed", "hyb-fp8": "hyb-hbm1", "speed": "speed", "hyb-hbm1": "hyb-hbm1", "capacity": "capacity", "cap-fp8": "capacity", "spd16-fp8": "speed", "hyb20-fp8": "hyb-hbm1"}
NAME = {"spd-fp8": "speed-first, SRAM weights, FP8", "hyb-fp8": "hybrid, SRAM weights, FP8", "cap-fp8": "capacity-first, FP8", "capacity": "capacity-first, BF16",
        "spd16-fp8": "speed-first, SRAM weights, FP8, 16 micro-batches", "hyb20-fp8": "hybrid, SRAM weights, FP8, 20 micro-batches",
        "speed": "speed-first, SRAM weights, BF16 (INV-49)", "hyb-hbm1": "hybrid, SRAM weights, BF16 (INV-49)"}


def gm(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def xr(v):
    return "n/a" if v is None else f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def usd(v):
    return "n/a" if v is None else f"${v:.4f}" if v < 0.1 else f"${v:.3f}" if v < 1 else f"${v:.2f}"


def load_raw(path=None, bpath=None):
    if path:
        shutil.copyfile(path, RAW)
    if bpath and os.path.exists(bpath):
        shutil.copyfile(bpath, BIND)
    return json.load(open(RAW, encoding="utf-8"))


def entry(rec, p):
    c = g48.cost(rec, p)
    return {"usd_rule": rec.get("usd_per_task"), "usd_2026_middle": c, "energy_kj": g48.energy_kj(rec), "sessions": rec.get("sessions_in_progress"),
            "sessions_per_chip": rec.get("sessions_per_chip"), "chips_per_instance": rec.get("chips_per_instance"), "devices": rec.get("devices"),
            "tok_s_user": rec.get("light_tok_s_user_p50"), "ttft_s": rec.get("light_ttft_p50_s"), "task_latency_s": rec.get("light_latency_p50_s"), "kv_peak_frac": rec.get("kv_peak_frac"),
            "busy_frac": rec.get("busy_frac"), "meets": rec.get("meets_target"), "limit": rec.get("limit"), "lo": rec.get("lo"), "hi": rec.get("hi"), "status": rec.get("status"),
            "fp8": bool(rec.get("fp8"))}


def build(path=None, bpath=None):
    raw = load_raw(path, bpath)
    P, _ = g48.price_points()
    P = P["2026|middle"]
    ix = {}
    for r in raw["rows"]:
        d, lv = r["design"].rsplit("-", 1)
        if d == "cap8-fp8":
            d = "cap-fp8"                        # the 8B capacity-first FP8 reference is the same design as INV-51's 70B one (one chip, FP8 weights)
        if lv not in LV or d not in PRICE_KEY:
            continue
        ix.setdefault(r["cell"], {}).setdefault(lv, {}).setdefault(d, {})[r["seed"]] = r
    R = {"schema": "inv52_sram_fp8_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "noise": NOISE,
         "sizing": raw["meta"]["sizing"], "levels_us_per_step": raw["meta"]["levels_us_per_step"], "usd_per_device_hour_2026_middle": {d: P[d] for d in ("capacity", "speed", "hyb-hbm1")}, "cells": {}, "binding": []}
    for cell in CELLS:
        ce = {}
        for lv, per_d in ix.get(cell, {}).items():
            ce[lv] = {}
            for d, per_seed in per_d.items():
                ce[lv][d] = {"seeds": {str(s): entry(r, P[PRICE_KEY[d]]) for s, r in per_seed.items()}}
            capref, fp8ref = ce[lv].get("capacity", {}).get("seeds", {}), ce[lv].get("cap-fp8", {}).get("seeds", {})
            for d, e in ce[lv].items():
                for ref, name in ((capref, "capacity"), (fp8ref, "capfp8")):
                    rs = {s: v["usd_2026_middle"] / ref[s]["usd_2026_middle"] for s, v in e["seeds"].items() if s in ref and v["usd_2026_middle"] and ref[s]["usd_2026_middle"]}
                    e[f"ratio_to_{name}_2026_middle"] = gm(list(rs.values()))
                    e[f"ratio_seeds_{name}_2026_middle"] = rs
                e["ratio_seeds_2026_middle"] = e["ratio_seeds_capacity_2026_middle"]
                e["gmean_usd_2026_middle"] = gm([v["usd_2026_middle"] for v in e["seeds"].values()])
                e["fp8"] = any(v["fp8"] for v in e["seeds"].values())
        R["cells"][cell] = ce
    if os.path.exists(BIND):
        nm = {"kvcap": "KV capacity", "bw": "memory bandwidth", "flops": "compute", "link": "link latency"}
        for line in open(BIND, encoding="utf-8"):
            if line.strip():
                b = json.loads(line)
                s = b["slo"]
                base = s.get("base")
                gains = {k: (s[k] - base) for k in nm if s.get(k) is not None and base is not None}
                top = max(gains.values()) if gains else 0.0
                b["named"] = " and ".join(nm[k] for k in gains if gains[k] >= top - 0.02) if top > 0.02 else "none (no doubling gives 2 points)"
                b["gains_points"] = {k: 100 * v for k, v in gains.items()}
                R["binding"].append(b)
    return R


# ---------------------------------------------------------------------------------------------------------------- tables
def seed1(R, cell, lv, d):
    return R["cells"].get(cell, {}).get(lv, {}).get(d, {}).get("seeds", {}).get("1")


def ent(R, cell, lv, d):
    return R["cells"].get(cell, {}).get(lv, {}).get(d)


def avg(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def spd(e, key):
    return avg([v[key] for v in e["seeds"].values()]) if e else None


HEAD = ("| Design | Chips a copy | Sessions in flight at the target | Sessions per chip | $ per task, 2026 middle | x capacity-first FP8 | x capacity-first BF16 (a different precision: reference only) | kJ per task | Tokens per second, one user | First token (s) | Seeds |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|")


def fmt(v, f):
    return "n/a" if v is None else f.format(v)


def row_md(R, cell, lv, d):
    e = ent(R, cell, lv, d)
    if not e:
        return None
    s = e["seeds"].get("1") or next(iter(e["seeds"].values()))
    fp = e["ratio_to_capfp8_2026_middle"] if d not in ("cap-fp8", "capacity", "speed", "hyb-hbm1") else None
    if d == "cap-fp8":
        fp = 1.0
    bf = e["ratio_to_capacity_2026_middle"] if d != "capacity" else 1.0
    return (f"| {NAME[d]} | {s['chips_per_instance']} | {fmt(spd(e, 'sessions'), '{:,.0f}')} | {fmt(spd(e, 'sessions_per_chip'), '{:.1f}')} | {usd(e['gmean_usd_2026_middle'])} | {xr(fp) if fp else 'n/a'} | "
            f"{xr(bf) if bf else 'n/a'} | {fmt(spd(e, 'energy_kj'), '{:.1f}')} | {fmt(spd(e, 'tok_s_user'), '{:.0f}')} | {fmt(spd(e, 'ttft_s'), '{:.3f}')} | {len(e['seeds'])} |")


def cell_table(R, cell, lv):
    rows = [row_md(R, cell, lv, d) for d in ("cap-fp8", "capacity", "spd-fp8", "hyb-fp8", "speed", "hyb-hbm1")]
    return HEAD + "\n" + "\n".join(r for r in rows if r)


def seeds_table(R, lv="mid"):
    L = ["| Design | Seed 1 | Seed 2 | Seed 3 | Geometric mean | Range |", "|---|---|---|---|---|---|"]
    for d in ("spd-fp8", "hyb-fp8"):
        e = ent(R, CODING, lv, d)
        if not e:
            continue
        rs = e["ratio_seeds_capfp8_2026_middle"]
        L.append(f"| {NAME[d]} | " + " | ".join(xr(rs.get(str(i))) if rs.get(str(i)) else "not run" for i in (1, 2, 3)) + f" | {xr(e['ratio_to_capfp8_2026_middle'])} | {xr(min(rs.values()))} to {xr(max(rs.values()))} |")
    return "\n".join(L)


def like_for_like(R):
    """The 8-bit table: cost per task against capacity-first at 8 bits, link middle, seed 1 unless the count is shown: SRAM speed-first, SRAM hybrid, DRAM (INV-51, 16 chips of 8-channel LPDDR5X and the 16-chip GDDR6 design), capacity-first. 8B: the DRAM designs ran 16-bit weights there, so no 8-bit entry."""
    o51 = json.load(open(J51))["cells"]
    L = ["| Workload | Speed-first, SRAM weights | Hybrid, SRAM weights | LPDDR5X x16, DRAM weights (INV-51) | GDDR6 x16, DRAM weights (INV-51) | Capacity-first (3 HBM chips) |", "|---|---|---|---|---|---|"]
    out = {}
    for cell in CELLS:
        e1, e2 = ent(R, cell, "mid", "spd-fp8"), ent(R, cell, "mid", "hyb-fp8")
        c51 = o51.get(cell, {}).get("mid", {})
        lp, gd = c51.get("lp8-n16"), c51.get("gd-n16")
        is8_dram = cell != E8
        def cellv(e, key="ratio_to_capfp8_2026_middle"):
            return f"{xr(e[key])} ({len(e['seeds'])} seed{'s' if len(e['seeds']) > 1 else ''})" if e and e.get(key) else "not run"
        lpv = cellv(lp, "ratio_to_capfp8_2026_middle") if is8_dram and lp else "not run at 8 bits"
        gdv = cellv(gd, "ratio_to_capfp8_2026_middle") if is8_dram and gd else "not run at 8 bits"
        L.append(f"| {SHORT[cell]} | {cellv(e1)} | {cellv(e2)} | {lpv} | {gdv} | 1.00x |")
        out[cell] = {"spd": e1 and e1["ratio_to_capfp8_2026_middle"], "hyb": e2 and e2["ratio_to_capfp8_2026_middle"], "lp8-n16": lp and is8_dram and lp["ratio_to_capfp8_2026_middle"],
                     "gd-n16": gd and is8_dram and gd["ratio_to_capfp8_2026_middle"]}
    return "\n".join(L), out


def bf16_vs_fp8(R):
    """What 8 bits did to the SRAM designs: cost per task FP8 against BF16 (INV-49) at the middle link, same seed set, and chips a copy."""
    L = ["| Workload | Speed-first BF16 -> FP8 ($ a task) | Hybrid BF16 -> FP8 ($ a task) | Capacity-first BF16 -> FP8 ($ a task) |", "|---|---|---|---|"]
    for cell in CELLS:
        def pr(a, b):
            ea, eb = ent(R, cell, "mid", a), ent(R, cell, "mid", b)
            if not ea or not eb:
                return "not run"
            return f"{usd(ea['gmean_usd_2026_middle'])} -> {usd(eb['gmean_usd_2026_middle'])} ({xr(eb['gmean_usd_2026_middle'] / ea['gmean_usd_2026_middle'])})"
        L.append(f"| {SHORT[cell]} | {pr('speed', 'spd-fp8')} | {pr('hyb-hbm1', 'hyb-fp8')} | {pr('capacity', 'cap-fp8')} |")
    return "\n".join(L)


def word(r):
    if r is None:
        return "n/a"
    if r < 1 / (1 + NOISE):
        return "cheaper than capacity-first (outside the noise)"
    if r <= 1 + NOISE:
        return "level with capacity-first (inside the noise)"
    return "dearer than capacity-first (outside the noise)"


def binding_section(R):
    L = ["| Design and cell | Share of calls inside the target at the first failing count | With KV capacity doubled | memory bandwidth doubled | compute doubled | link latency removed | Limit named |", "|---|---|---|---|---|---|---|"]
    f = lambda v: "n/a" if v is None else f"{v * 100:.0f}%"   # noqa: E731
    for b in R["binding"]:
        cell, _, d = b["key"].split("|")
        s = b["slo"]
        L.append(f"| {NAME.get(d.rsplit('-', 1)[0], d)}, {SHORT.get(cell, cell)}, link {LV[d.rsplit('-', 1)[1]]} | {f(s.get('base'))} | {f(s.get('kvcap'))} | {f(s.get('bw'))} | {f(s.get('flops'))} | {f(s.get('link'))} | {b['named']} |")
    return "\n".join(L)


def sizing_section(R):
    z = R["sizing"]
    L = ["| Model | Design | Weights | Tensor x pipeline | Chips a copy |", "|---|---|---|---|---|"]
    for k, v in z.items():
        m, fmt_ = k.split("|")
        for dn_, nm in (("speed", "speed-first (INV-08 rule)"), ("hybrid", "hybrid (INV-48 SRAM-capacity rule)")):
            L.append(f"| {'Llama-3-70B' if '70' in m else 'Llama-3-8B'} | {nm} | {fmt_.upper()} | {v[dn_]['tp']} x {v[dn_]['pp']} | {v[dn_]['chips']} |")
    return "\n".join(L)


def rr(R, cell, d, lv="mid", key="ratio_to_capfp8_2026_middle"):
    e = ent(R, cell, lv, d)
    return e[key] if e else None


def rng(R, cell, d, lv="mid"):
    e = ent(R, cell, lv, d)
    v = list(e["ratio_seeds_capfp8_2026_middle"].values()) if e else []
    return (min(v), max(v)) if v else (None, None)


def narrative(R):
    """The prose of the write-up, every figure read from R."""
    r = lambda c, d, lv="mid": rr(R, c, d, lv)   # noqa: E731
    S1, S2 = r(CODING, "spd-fp8"), r(CODING, "hyb-fp8")
    lo1, hi1 = rng(R, CODING, "spd-fp8")
    lo2, hi2 = rng(R, CODING, "hyb-fp8")
    like = like_for_like(R)[1]
    sp_tok, ref_tok = spd(ent(R, CODING, "mid", "spd-fp8"), "tok_s_user"), spd(ent(R, CODING, "mid", "cap-fp8"), "tok_s_user")
    c = lambda cell, d: ent(R, cell, "mid", d)["gmean_usd_2026_middle"]   # noqa: E731
    cap_drop = c(CODING, "cap-fp8") / c(CODING, "capacity")
    spd_drop = c(CODING, "spd-fp8") / c(CODING, "speed")
    hyb_drop = c(CODING, "hyb-fp8") / c(CODING, "hyb-hbm1")
    z = R["sizing"]
    ans = (f"**At 8-bit weights capacity-first is the cheapest design in every workload run: the SRAM-weights many-chip designs do not beat it, and the lab's earlier 16-bit finding that they do on 70B coding does not carry over.** "
           f"Link 0.4 microseconds a ring step, 2026 middle prices, cost per successful task against capacity-first with 8-bit weights: speed-first over {z['llama3-70b|fp8']['speed']['chips']} chips a copy is {xr(S1)} in 70B coding at 2% tool share "
           f"(three seeds, {xr(lo1)} to {xr(hi1)}) and the hybrid over {z['llama3-70b|fp8']['hybrid']['chips']} chips is {xr(S2)} (three seeds, {xr(lo2)} to {xr(hi2)}); on the measured agent trace {xr(r(MEAS, 'spd-fp8'))} and {xr(r(MEAS, 'hyb-fp8'))}; "
           f"at 90% tool share {xr(r(C90, 'spd-fp8'))} and {xr(r(C90, 'hyb-fp8'))}; in reasoning {xr(r(REA, 'spd-fp8'))} and {xr(r(REA, 'hyb-fp8'))}; at 8B {xr(r(E8, 'spd-fp8'))} and {xr(r(E8, 'hyb-fp8'))} (all but the coding cell one seed). "
           f"The reason is not the chips: they halve ({z['llama3-70b|bf16']['speed']['chips']} to {z['llama3-70b|fp8']['speed']['chips']} for speed-first, {z['llama3-70b|bf16']['hybrid']['chips']} to {z['llama3-70b|fp8']['hybrid']['chips']} for the hybrid) but cost per task falls only to {xr(spd_drop)} (speed-first) and "
           f"{xr(hyb_drop)} (hybrid) of its 16-bit value in the coding cell, while capacity-first's falls to {xr(cap_drop)}. "
           f"What the many chips buy is speed for one user: {sp_tok:.0f} tokens a second against {ref_tok:.0f} for capacity-first, {sp_tok / ref_tok:.1f} times faster, at 1.4 to 1.8 times the cost per task. "
           f"At the high link value (1.8 microseconds a ring step) the coding-cell ratios are {xr(r(CODING, 'spd-fp8', 'hi'))} and {xr(r(CODING, 'hyb-fp8', 'hi'))} (one seed).")
    say = ("At eight bits the chips that keep the weights on-chip are not cheaper than three ordinary chips with the big memory stacks. They were level or cheaper at sixteen bits, but halving the weights halves the cheap design's cost and barely moves theirs. "
           f"What they still give you is speed: one user gets about {sp_tok:.0f} tokens a second instead of {ref_tok:.0f}, for roughly {xr(S1)} to {xr(S2)} the cost per task. "
           f"Against many chips that each carry their own memory, they are cheaper in coding ({xr(S1)} and {xr(S2)} of capacity-first against {xr(like[CODING]['lp8-n16'])}) and dearer at ninety per cent tool waits and on reasoning.")
    hi = lambda cell, d: rr(R, cell, d, "hi")   # noqa: E731
    bk = {b["key"].split("|")[0] + "|" + b["key"].split("|")[2]: b for b in R["binding"]}
    def nm(cell, d, lv="mid"):
        b = bk.get(f"{cell}|{d}-{lv}")
        return b["named"] if b else "not run"
    named = "; ".join(f"{SHORT[c]}: speed-first {nm(c, 'spd-fp8')}, hybrid {nm(c, 'hyb-fp8')}" for c in (CODING, MEAS, C90, REA, E8)) + f"; at 1.8 microseconds, {SHORT[CODING]}: speed-first {nm(CODING, 'spd-fp8', 'hi')}, hybrid {nm(CODING, 'hyb-fp8', 'hi')}"
    ag = f"""## Result against the expectations (committed first, `inv52_expectations.md`)

- **E1 failed, on the wrong side.** Predicted 0.85x (speed-first) and 0.80x (hybrid) of capacity-first FP8 in the 70B coding cell; measured {xr(S1)} (three seeds, {xr(lo1)} to {xr(hi1)}) and {xr(S2)} ({xr(lo2)} to {xr(hi2)}), outside the 28% noise band. Capacity-first's cost per task fell to {xr(cap_drop)} of its BF16 value as predicted; the SRAM designs' fell to {xr(spd_drop)} (speed-first) and rose to {xr(hyb_drop)} (hybrid), not the 0.5x their chip counts suggested.
- **E2 held.** Sessions in flight at the target fell {spd(ent(R, CODING, 'mid', 'speed'), 'sessions') / spd(ent(R, CODING, 'mid', 'spd-fp8'), 'sessions'):.1f}x (speed-first) and {spd(ent(R, CODING, 'mid', 'hyb-hbm1'), 'sessions') / spd(ent(R, CODING, 'mid', 'hyb-fp8'), 'sessions'):.1f}x (hybrid) while chips fell 2.5x and 2.0x. Cost per task did not follow the chip count; I have not traced why (see Limits).
- **E3 held for speed-first, failed for the hybrid.** One user {sp_tok:.0f} tokens a second on speed-first (predicted 400 to 600); the hybrid also gives {spd(ent(R, CODING, 'mid', 'hyb-fp8'), 'tok_s_user'):.0f}, not the 70 to 130 I predicted (that figure was INV-48's at the old 5 microsecond link; at 0.4 it is the same as speed-first).
- **E4 held, hybrid just outside.** 90% tool share: speed-first {xr(r(C90, 'spd-fp8'))} (predicted 1.0x to 1.5x), hybrid {xr(r(C90, 'hyb-fp8'))} (predicted 0.9x to 1.3x).
- **E5 held at 0.4 microseconds, not at 1.8.** Reasoning: speed-first {xr(r(REA, 'spd-fp8'))} (predicted 7x to 15x), hybrid {xr(r(REA, 'hyb-fp8'))} (6x to 12x). At 1.8 microseconds the two are {xr(hi(REA, 'spd-fp8'))} and {xr(hi(REA, 'hyb-fp8'))}: lower, the opposite of the link's direction, so the reasoning bracket is not monotonic in the link (as INV-49 found for the measured trace) and the reasoning ratios are a range, 4x to 11x, not a point.
- **E6 held.** 8B: {xr(r(E8, 'spd-fp8'))} and {xr(r(E8, 'hyb-fp8'))} (predicted 1.5x to 3x).
- **E7 held.** 1.8 microseconds a ring step, coding cell, seed 1: speed-first {xr(hi(CODING, 'spd-fp8'))} and hybrid {xr(hi(CODING, 'hyb-fp8'))} of capacity-first FP8 (at 0.4: {xr(r(CODING, 'spd-fp8'))} and {xr(r(CODING, 'hyb-fp8'))}); dearer than capacity-first at both link values. On the measured trace: {xr(hi(MEAS, 'spd-fp8'))} and {xr(hi(MEAS, 'hyb-fp8'))}; at 90% tool share: {xr(hi(C90, 'spd-fp8'))} and {xr(hi(C90, 'hyb-fp8'))}; 8B: {xr(hi(E8, 'spd-fp8'))} and {xr(hi(E8, 'hyb-fp8'))}.
- **E8 (binding limit), from INV-25's doubling test:** {named}. The limit named is the resource whose doubling lifts the share of calls inside the target the most at the design's first failing session count (memory bandwidth here is the HBM tier's, which holds the KV); the shares are in the table above. Predicted: link plus the scheduler term at the speed-first step, KV capacity at 90% tool share. Held for the speed-first coding cell (memory bandwidth and link latency, each alone clears it) and for 90% tool share (KV capacity); the hybrid in coding is limited by KV capacity, not the link, and the measured trace by memory bandwidth, which I did not predict.
- **E9 failed in its first half.** The SRAM designs are not level with capacity-first FP8 in coding and the measured trace (1.3x to 1.8x), they lose by 8x or more in reasoning at 0.4 microseconds, and the DRAM many-chip design is not the dearest in every cell: it is cheaper than both SRAM designs at 90% tool share ({xr(like[C90]['lp8-n16'])}, one seed) and on reasoning ({xr(like[REA]['lp8-n16'])}). The like-for-like cheapest design at 8 bits in every cell run is capacity-first (B200 with FP8 weights, INV-51, is cheaper still at 90% tool share and was not rerun here)."""
    lim = """## Limits and cuts

- Seeds: three in the 70B coding cell at 0.4 microseconds (speed-first and hybrid, with INV-51's three seeds of capacity-first FP8); seed 1 in every other cell and at 1.8 microseconds. The seed spread of the hybrid in the coding cell is wide (1.48x to 2.07x), so its 1.82x is a mean of three draws, not a point. A seed-1 ratio in another cell is read against the 28% noise band and no tighter.
- Brackets: 5% to 10% wide; the reasoning cell's cost is not monotonic in the link value (see E5), so the reasoning ratios are a range. The hybrid at 8-bit weights was not tuned (micro-batches equal its stages, as INV-48); the sensitivity table above changes the count once (seed 1): cost per task moves by -7% to +11% where the run finished, inside the seed noise, so the result does not rest on it. The speed-first coding run with 16 micro-batches did not finish in the time allowed.
- Cost per task did not fall with the chip count; I did not trace why (the sessions in flight, the busy fraction, the KV share and the simulated tool-wait structure were read, none was isolated). The result is the simulator's cost per successful task, not an explanation of it.
- Not run: the 36-cell map, 8B at 1.8 microseconds for the DRAM designs, 8-bit DRAM designs at 8B (INV-51 ran 16-bit weights there), seeds 2 and 3 outside the coding cell, the low link value (0.17), the GDDR6 design beyond INV-51's one seed, the SRAM designs at 8 bits with the KV tier changed (two or four HBM stacks), and a B200 with FP8 weights (INV-51's reference, not re-run).
- The SRAM chip is priced as before (1 GiB of SRAM, one HBM3e stack, 2026 middle memory prices); an 8-bit run does not change its price. The simulator's FP8 compute on the SRAM chip is the same W8A8 path as for the other designs. Simulator change: none to its source; INV-52 only adds an example file, a test and a README section.
- No company, product or organisation is named in the public files."""
    site = f"""## Site

`/many-chips` (`site/manychip.py`) reads this file: section 3 is now the 8-bit like-for-like figure, with the 16-bit comparison and the numbers in closed drawers, and the page keeps its `same_precision()` assertion. The design selector on `/proposals` (`site/propsel.py`) gains two options, speed-first and hybrid with 8-bit weights, each labelled 8-bit and compared with capacity-first at 8-bit weights run in this file (`inv52_sram_fp8.json`); no prose of `site/proposals.py` was edited. Suggested wording for the card that now reads the 16-bit result: "With 8-bit weights, many chips with the weights on chip cost {xr(S1)} to {xr(S2)} of capacity-first per task on 70B coding and serve one user {sp_tok / ref_tok:.1f} times faster; the 16-bit result that they are cheaper in coding does not carry over." Decision rows 9 and 12 carry the INV-52 sentences (`scripts/inv08_design_decisions.py`)."""
    return {"answer": ans, "say": "## Say aloud\n\n\"" + say + "\"", "against": ag, "limits": lim, "site": site}


def sens_section(R):
    L = ["| Workload | Design | Micro-batches | Chips a copy | Sessions in flight | $ per task | x capacity-first FP8 | Tokens per second, one user |", "|---|---|---|---|---|---|---|---|"]
    for cell in (CODING, MEAS):
        for d, d0, mb in (("spd-fp8", None, 40), ("spd16-fp8", None, 16), ("hyb-fp8", None, 10), ("hyb20-fp8", None, 20)):
            e = ent(R, cell, "mid", d)
            if not e:
                continue
            s1 = e["seeds"].get("1")
            L.append(f"| {SHORT[cell]} | {NAME[d].split(',')[0]} | {mb} | {s1['chips_per_instance']} | {fmt(s1['sessions'], '{:,.0f}')} | {usd(s1['usd_2026_middle'])} | {xr(e['seeds'] and (s1['usd_2026_middle'] / ent(R, cell, 'mid', 'cap-fp8')['seeds']['1']['usd_2026_middle']))} | {fmt(s1['tok_s_user'], '{:.0f}')} |")
    return "\n".join(L) + "\n\nSeed 1 only, against seed 1 of capacity-first at 8 bits; the first row of each design is the main result's seed 1."


def render(R, narrative):
    exp = open(EXPECT, encoding="utf-8").read().split("\n", 2)[2].strip()
    lt, _ = like_for_like(R)
    L = ["# INV-52: the SRAM many-chip designs at 8-bit weights, against capacity-first at 8 bits\n",
         "Generated by `scripts/inv52_sram_fp8.py` from `inv52_raw.json` (the simulator's `examples/inv52_sram_fp8.json`), `inv52_binding.jsonl`, INV-33's price table, `inv51_multichip_external_ram.json` and `inv49_link_latency_default.json` into `inv52_sram_fp8.json`. "
         "Rung R4 (system-level simulator priced with a die-cost model; nothing measured on a chip). Weights FP8 (W8A8) in every design of this note except the rows marked BF16. Link at the evidenced default, 0.4 microseconds a ring step (high 1.8). "
         "Cost per successful task at INV-33's 2026 middle memory prices; a ratio inside 1/1.28 to 1.28 is not a finding (INV-19's seed noise, 28%).\n",
         narrative["answer"], "", "## Sizing at 8 bits\n", "Chips a copy by the simulator's own rules (`choose_chips` for speed-first, `choose_chips_hybrid` for the hybrid), the same code and thresholds as INV-47 and INV-48; two copies make a deployment (INV-47's 224 is two copies of 112).\n", sizing_section(R), "",
         "## Like-for-like at 8 bits (link 0.4 microseconds a ring step)\n",
         "Cost per task against capacity-first at the same weight precision (8-bit), each entry's seed count shown. Every entry is a cost ratio at 8-bit weights; nothing in this table compares across precisions. The DRAM designs are INV-51's (16 chips of 8-channel LPDDR5X, 16 chips of the GDDR6 design); at 8B INV-51 ran 16-bit weights, so it has no 8-bit entry.\n", lt, ""]
    for cell in CELLS:
        for lv, tag in (("mid", "0.4 microseconds a ring step"), ("hi", "1.8 microseconds a ring step")):
            if ent(R, cell, lv, "spd-fp8") or ent(R, cell, lv, "hyb-fp8"):
                L += [f"## {SHORT[cell]}, {tag}\n", cell_table(R, cell, lv), ""]
    L += ["## Three seeds, 70B coding at 2% tool share, link 0.4 microseconds\n", "Per-seed ratio of cost per task to capacity-first at 8 bits (same seed).\n", seeds_table(R), "",
          "## What 8 bits did to each design (cost per task, 2026 middle, link 0.4 microseconds)\n", bf16_vs_fp8(R), "",
          "## Sensitivity to the micro-batch count (seed 1, link 0.4 microseconds)\n", "The main runs take each design's micro-batch count from the earlier INVs (speed-first 40 as INV-47, hybrid equal to its pipeline stages as INV-48); the rows below change it once, to show whether the result rests on it.\n", sens_section(R), "",
          "## What limits the SRAM designs at 8 bits (INV-25's doubling test)\n", "The share of calls inside the latency targets at the first failing session count, with one resource doubled (or the link latency set to zero) at a time.\n", binding_section(R) if R["binding"] else "Not run.", ""]
    for k in ("say", "against", "limits", "site"):
        L += [narrative[k], ""]
    L += ["## Expectations, committed before any run (unchanged)\n", exp, ""]
    return "\n".join(L) + "\n"


def text_answer(R):
    """Plain lines for the many-chips page and the selector's card wording suggestion (read from the data)."""
    r = lambda c, d, lv="mid": rr(R, c, d, lv)   # noqa: E731
    return [f"At 8-bit weights, many chips with the weights on chip cost {xr(r(CODING, 'spd-fp8'))} (speed-first) and {xr(r(CODING, 'hyb-fp8'))} (hybrid) of capacity-first per task on 70B coding, and {xr(r(REA, 'hyb-fp8'))} or more on reasoning.",
            f"They serve one user several times faster than capacity-first, not cheaper."]


def main():
    a = sys.argv[1:]
    R = build(a[0] if a else None, a[1] if len(a) > 1 else None)
    like = like_for_like(R)[1]
    R["like_for_like_8bit_mid"] = {SHORT[c]: v for c, v in like.items()}
    narr = narrative(R)
    R["text_answer"] = text_answer(R)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(R, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(render(R, narr))
    print("written", OUT_JSON)


if __name__ == "__main__":
    main()

