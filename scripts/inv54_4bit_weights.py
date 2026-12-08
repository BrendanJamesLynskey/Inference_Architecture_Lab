#!/usr/bin/env python3
"""INV-54: 4-bit weights with the 8-bit KV cache, on INV-52's like-for-like set, against capacity-first at 4-bit weights.

Post-processing only; no simulation is run here. Reads `inv54_raw.json` (a copy of the simulator's `examples/inv54_4bit_weights.json`, written by
`examples/inv54_4bit_weights.py --report`: bracketed capacities of the 4-bit speed-first, hybrid, 16-chip LPDDR5X and capacity-first (1, 2, 3 chips) designs at the link step
middle (0.4 us), the derated-gain runs, the sizing and the precision read from the built simulations), `inv54_binding.jsonl` (INV-25's doubling test), INV-33's price table, and INV-52's and
INV-51's results JSON (the same designs at 8-bit weights, for the same-design comparison), and writes `inv54_4bit_weights.json` and `.md`.

    python3 scripts/inv54_4bit_weights.py [path/to/inv54_4bit_weights.json [path/to/inv54_binding.jsonl]]    # a path is copied to results/investigation/

Capacity is measured (the bracketing probe of INV-19); the device-hour price is applied afterwards (INV-35's method, as INV-48, INV-49 and INV-52): capital x new price / simulated
price plus the electricity as simulated, at INV-33's 2026 middle memory prices (LPDDR5X $13.0 a GB since INV-54, HBM3e $12.2 a GB). Rung R4 (system-level simulation priced with a die-cost model;
nothing measured on hardware). The expectations were committed before any run (`inv54_expectations.md`) and are shown unchanged below. Every ratio is a 4-bit design against capacity-first
at 4-bit weights; the same design at 8 bits is a separate table.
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
RAW = os.path.join(RES, "inv54_raw.json")
BIND = os.path.join(RES, "inv54_binding.jsonl")
EXPECT = os.path.join(RES, "inv54_expectations.md")
J52 = os.path.join(RES, "inv52_sram_fp8.json")
J51 = os.path.join(RES, "inv51_multichip_external_ram.json")
OUT_JSON = os.path.join(RES, "inv54_4bit_weights.json")
OUT_MD = os.path.join(RES, "inv54_4bit_weights.md")
NOISE = g48.NOISE
CODING, C90, MEAS, REA = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share", "70B `agent-measured` preset", "70B shape t=1, 2% tool share"
E8 = "8B shape t=0, 2% tool share"
CELLS = [CODING, MEAS, C90, REA, E8]
SHORT = {CODING: "70B coding, 2% tool share", MEAS: "70B measured agent trace", C90: "70B coding, 90% tool share", REA: "70B reasoning", E8: "8B coding, 2% tool share"}
# design in the raw rows (base name before "-mid") -> (key in the results file, price key, same design at 8 bits in INV-52 / INV-51)
D4 = {"spd-fp4": "spd-fp4", "hyb-fp4": "hyb-fp4", "lp8-fp4": "lp8-fp4", "cap1-fp4": "cap1-fp4", "cap2-fp4": "cap2-fp4", "cap3-fp4": "cap3-fp4",
      "spd-fp4d": "spd-fp4d", "hyb-fp4d": "hyb-fp4d", "lp8-fp4d": "lp8-fp4d", "cap1-fp4d": "cap1-fp4d", "cap2-fp4d": "cap2-fp4d", "cap3-fp4d": "cap3-fp4d"}
PRICE = {"spd": "speed", "hyb": "hyb-hbm1", "cap1": "capacity", "cap2": "capacity", "cap3": "capacity", "lp8": "lp8"}
NAME = {"spd-fp4": "speed-first, SRAM weights, 4-bit", "hyb-fp4": "hybrid, SRAM weights, 4-bit", "lp8-fp4": "LPDDR5X x16, DRAM weights, 4-bit", "cap-fp4": "capacity-first, HBM, 4-bit",
        "cap1-fp4": "capacity-first, 1 chip, 4-bit", "cap2-fp4": "capacity-first, 2 chips, 4-bit", "cap3-fp4": "capacity-first, 3 chips, 4-bit",
        "spd-fp8": "speed-first, SRAM weights, 8-bit", "hyb-fp8": "hybrid, SRAM weights, 8-bit", "lp8-n16": "LPDDR5X x16, DRAM weights, 8-bit", "cap-fp8": "capacity-first, 3 chips, 8-bit"}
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
            "fp4": True}


def prices():
    P, _ = g48.price_points()
    P = dict(P["2026|middle"])
    P["lp8"] = g51.Price().hour("lp8")
    return P


def build(path=None, bpath=None):
    raw = load_raw(path, bpath)
    P = prices()
    ix = {}
    for r in raw["rows"]:
        d, lv = r["design"].rsplit("-", 1)
        if lv != "mid" or d not in D4:
            continue
        ix.setdefault(r["cell"], {}).setdefault(d, {})[r["seed"]] = r
    R = {"schema": "inv54_4bit_weights_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "noise": NOISE, "sizing": raw["meta"]["sizing"],
         "precision": raw["meta"]["precision_check"], "quant_formats": raw["meta"]["quant_formats"], "derate_gain_per_step": raw["meta"]["derate_gain_per_step"],
         "usd_per_device_hour_2026_middle": {d: P[d] for d in ("capacity", "speed", "hyb-hbm1", "lp8")}, "lpddr5x_usd_per_gb_2026_middle": g51.mem_mix()["lpddr5x"][0],
         "cells": {}, "binding": []}
    # the capacity-first reference of a cell: the cheapest (seed 1) of the one, two and three chip runs of that cell; the derated runs use the same chip count where it was run, else three chips
    R["ref_candidates"] = {}
    R["ref_chips_name"] = {}
    for cell in CELLS:
        per = ix.get(cell, {})
        cand = {n: per.get(f"{n}-fp4", {}).get(1) for n in ("cap1", "cap2", "cap3")}
        cost1 = {n: g48.cost(r, P["capacity"]) for n, r in cand.items() if r}
        R["ref_candidates"][cell] = {n: {"usd_2026_middle": cost1.get(n), "chips": cand[n].get("chips_per_instance"), "meets": cand[n].get("meets_target")} for n in cand if cand[n]}
        ok = {n: c for n, c in cost1.items() if c}
        R["ref_chips_name"][cell] = min(ok, key=ok.get) if ok else None
    for cell in CELLS:
        ce = {}
        per = ix.get(cell, {})
        ref = R["ref_chips_name"][cell]
        for tag in ("fp4", "fp4d"):
            for d in ("spd", "hyb", "lp8"):
                if f"{d}-{tag}" in per:
                    ce[f"{d}-{tag}"] = {"seeds": {str(s): entry(r, P[PRICE[d]]) for s, r in per[f"{d}-{tag}"].items()}}
            rn = ref if f"{ref}-{tag}" in per else "cap3"
            src = per.get(f"{rn}-{tag}")
            if src:
                ce[f"cap-{tag}"] = {"seeds": {str(s): entry(r, P["capacity"]) for s, r in src.items()}, "chips_name": rn}
        for n in ("cap1", "cap2", "cap3"):
            if f"{n}-fp4" in per:
                ce[f"{n}-fp4"] = {"seeds": {str(s): entry(r, P["capacity"]) for s, r in per[f"{n}-fp4"].items()}}
        for d, e in ce.items():
            tag = "fp4d" if d.endswith("fp4d") else "fp4"
            refe = ce.get(f"cap-{tag}", {}).get("seeds", {})
            rs = {s: v["usd_2026_middle"] / refe[s]["usd_2026_middle"] for s, v in e["seeds"].items() if s in refe and v["usd_2026_middle"] and refe[s]["usd_2026_middle"]}
            e["ratio_seeds_capfp4_2026_middle"] = rs
            e["ratio_to_capfp4_2026_middle"] = gm(list(rs.values()))
            e["gmean_usd_2026_middle"] = gm([v["usd_2026_middle"] for v in e["seeds"].values()])
            e["fp4"] = True
        R["cells"][cell] = {"mid": ce}
    same_design_8bit(R)
    lp = ent(R, CODING, "lp8-fp4")
    if lp and "1" in lp["seeds"]:
        rec = ix[CODING]["lp8-fp4"][1]
        R["lp8_cost_at_old_price_ratio"] = g48.cost(rec, P["lp8"]) / g48.cost(rec, g51.Price().hour("lp8", 12.0 / 13.0))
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


def same_design_8bit(R):
    """Each 4-bit design's cost per task against the same design at 8 bits, same cell, seeds matched (INV-52 for the SRAM designs and capacity-first on 3 chips, INV-51 for the LPDDR5X x16 design)."""
    d52, d51 = json.load(open(J52))["cells"], json.load(open(J51))["cells"]
    R["against_own_8bit"] = {}
    for cell in CELLS:
        ce = R["cells"][cell]["mid"]
        out = {}
        for d4, (src, d8) in {"spd-fp4": (d52, "spd-fp8"), "hyb-fp4": (d52, "hyb-fp8"), "cap-fp4": (d52, "cap-fp8"), "cap3-fp4": (d52, "cap-fp8"), "lp8-fp4": (d51, "lp8-n16")}.items():
            e4 = ce.get(d4)
            e8 = src.get(cell, {}).get("mid", {}).get(d8)
            if not e4 or not e8 or (d8 == "lp8-n16" and cell == E8):
                continue
            rs = {s: v["usd_2026_middle"] / e8["seeds"][s]["usd_2026_middle"] for s, v in e4["seeds"].items() if s in e8["seeds"] and v["usd_2026_middle"] and e8["seeds"][s].get("usd_2026_middle")}
            if rs:
                s1 = e4["seeds"].get("1") or next(iter(e4["seeds"].values()))
                t8 = e8["seeds"].get("1") or next(iter(e8["seeds"].values()))
                out[d4] = {"ratio_4bit_to_8bit": gm(list(rs.values())), "seeds": rs, "chips_4bit": s1["chips_per_instance"], "chips_8bit": t8["chips_per_instance"],
                           "tok_s_user_4bit": s1["tok_s_user"], "tok_s_user_8bit": t8["tok_s_user"]}
        R["against_own_8bit"][cell] = out


# ---------------------------------------------------------------------------------------------------------------- tables
def ent(R, cell, d):
    return R["cells"].get(cell, {}).get("mid", {}).get(d)


def spd(e, key):
    v = [x[key] for x in e["seeds"].values() if x.get(key) is not None] if e else []
    return sum(v) / len(v) if v else None


def rr(R, cell, d, key="ratio_to_capfp4_2026_middle"):
    e = ent(R, cell, d)
    return e.get(key) if e else None


def rng(R, cell, d):
    e = ent(R, cell, d)
    v = list(e["ratio_seeds_capfp4_2026_middle"].values()) if e else []
    return (min(v), max(v)) if v else (None, None)


HEAD = ("| Design | Chips a copy | Sessions in flight at the target | Sessions per chip | $ per task, 2026 middle | x capacity-first 4-bit | kJ per task | Tokens per second, one user | First token (s) | Seeds |\n"
        "|---|---|---|---|---|---|---|---|---|---|")


def row_md(R, cell, d, label=None):
    e = ent(R, cell, d)
    if not e:
        return None
    s = e["seeds"].get("1") or next(iter(e["seeds"].values()))
    if not s["meets"] or not e.get("gmean_usd_2026_middle"):
        return f"| {label or NAME.get(d, d)} | {s['chips_per_instance']} | no count of sessions meets the target (misses at {s['hi']}) | | | | | | | {len(e['seeds'])} |"
    return (f"| {label or NAME.get(d, d)} | {s['chips_per_instance']} | {fmt(spd(e, 'sessions'), '{:,.0f}')} | {fmt(spd(e, 'sessions_per_chip'), '{:.1f}')} | {usd(e['gmean_usd_2026_middle'])} | "
            f"{xr(e.get('ratio_to_capfp4_2026_middle'))} | {fmt(spd(e, 'energy_kj'), '{:.1f}')} | {fmt(spd(e, 'tok_s_user'), '{:.0f}')} | {fmt(spd(e, 'ttft_s'), '{:.3f}')} | {len(e['seeds'])} |")


def cell_table(R, cell, tag="fp4"):
    ds = [f"cap-{tag}", f"spd-{tag}", f"hyb-{tag}", f"lp8-{tag}"]
    rows = [row_md(R, cell, d, NAME.get(d.replace("fp4d", "fp4"), d) + (" (derated gain)" if tag == "fp4d" else "")) for d in ds]
    return HEAD + "\n" + "\n".join(r for r in rows if r)


def like_for_like(R):
    """The 4-bit table: cost per task against capacity-first at 4 bits, link middle."""
    L = ["| Workload | Speed-first, SRAM weights | Hybrid, SRAM weights | LPDDR5X x16, DRAM weights | Capacity-first (reference) |", "|---|---|---|---|---|"]
    out = {}
    for cell in CELLS:
        def cv(d):
            e = ent(R, cell, d)
            if not e or not e.get("ratio_to_capfp4_2026_middle"):
                return "not run"
            return f"{xr(e['ratio_to_capfp4_2026_middle'])} ({len(e['seeds'])} seed{'s' if len(e['seeds']) > 1 else ''})"
        cap = ent(R, cell, "cap-fp4")
        capc = next(iter(cap["seeds"].values()))["chips_per_instance"] if cap else None
        L.append(f"| {SHORT[cell]} | {cv('spd-fp4')} | {cv('hyb-fp4')} | {cv('lp8-fp4')} | 1.00x ({capc} chip{'s' if capc != 1 else ''}) |")
        out[cell] = {"spd": rr(R, cell, "spd-fp4"), "hyb": rr(R, cell, "hyb-fp4"), "lp8": rr(R, cell, "lp8-fp4")}
    return "\n".join(L), out


def own_8bit_table(R):
    L = ["| Workload | Capacity-first 8-bit (3 chips) to 4-bit | Speed-first 8-bit to 4-bit | Hybrid 8-bit to 4-bit | LPDDR5X x16 8-bit to 4-bit |", "|---|---|---|---|---|"]

    def c(cell, d4):
        v = R["against_own_8bit"][cell].get(d4)
        if not v:
            return "not run"
        return f"{xr(v['ratio_4bit_to_8bit'])} ({v['chips_8bit']} to {v['chips_4bit']} chips)"
    for cell in CELLS:
        L.append(f"| {SHORT[cell]} | {c(cell, 'cap-fp4')} | {c(cell, 'spd-fp4')} | {c(cell, 'hyb-fp4')} | {c(cell, 'lp8-fp4')} |")
    return "\n".join(L) + "\n\nEach entry is the cost per successful task of the 4-bit design divided by the cost of the same design at 8-bit weights, same workload, same seeds, link 0.4 microseconds a ring step, 2026 middle prices (a value under 1.00x means 4 bits are cheaper). Capacity-first moves from the three chips of INV-51 to the chip count shown."


def derated_table(R):
    L = ["| Workload and design | Full gain: $ a task | Derated gain: $ a task | Derated against full | Ratio to capacity-first 4-bit, full | Ratio, derated |", "|---|---|---|---|---|---|"]
    for cell in (CODING, C90):
        for d in ("cap", "spd", "hyb", "lp8"):
            a, b = ent(R, cell, f"{d}-fp4"), ent(R, cell, f"{d}-fp4d")
            if not a or not b:
                continue
            s1, s2 = a["seeds"].get("1"), b["seeds"].get("1")
            if not s1 or not s2 or not s1["usd_2026_middle"] or not s2["usd_2026_middle"]:
                continue
            ra, rb = (a.get("ratio_seeds_capfp4_2026_middle") or {}).get("1"), (b.get("ratio_seeds_capfp4_2026_middle") or {}).get("1")
            L.append(f"| {SHORT[cell]}, {NAME[d + '-fp4']} | {usd(s1['usd_2026_middle'])} | {usd(s2['usd_2026_middle'])} | {xr(s2['usd_2026_middle'] / s1['usd_2026_middle'])} | {xr(ra)} | {xr(rb)} |")
    return "\n".join(L) + "\n\nSeed 1. Full gain: weights read at 4.25 bits and the matmul at four times the BF16 rate. Derated gain: weight reads charged as if 0.714 bytes a weight (the practitioners' 1.4x a precision step in decode speed against 8-bit) and the matmul at the FP8 rate, twice BF16. Residency, chip counts and the KV room are the true 4.25 bits in both."


def sizing_section(R):
    z = R["sizing"]
    L = ["| Model | Weights | GB | Speed-first (tensor x pipeline, chips) | Hybrid (chips) | Capacity-first by the simulator's rule (chips) |", "|---|---|---|---|---|---|"]
    for k, v in z.items():
        m, f = k.split("|")
        L.append(f"| {'Llama-3-70B' if '70' in m else 'Llama-3-8B'} | {f.upper().replace('FP', '')}-bit{' (4.25 bits with block scales)' if f == 'fp4' else ''} | {v['weights_gb']} | {v['speed']['tp']} x {v['speed']['pp']} = {v['speed']['chips']} | {v['hybrid']['chips']} | {v['capacity_rule']['chips']} |")
    return "\n".join(L)


def precision_section(R):
    L = ["| Design (70B) | Weight bytes a value | KV bytes a value | Weight format | KV format | Compute format | Matmul rate (x BF16) | Weight traffic scale | Chips a copy |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in R["precision"].items():
        if not k.startswith("70b|") or k.split("|")[1] in ("cap2-fp4-mid", "cap2-fp4d-mid", "cap3-fp4d-mid", "cap1-fp4d-mid"):
            continue
        L.append(f"| {k.split('|')[1]} | {v['weight_bytes']} | {v['kv_bytes']} | {v['weight_format']} | {v['kv_format']} | {v['compute_format']} | {v['compute_speedup']:.1f} | {v['weight_read_scale']:.3f} | {v['chips']} |")
    return "\n".join(L)


def binding_section(R):
    L = ["| Design and cell | Share of calls inside the target at the first failing count | With KV capacity doubled | memory bandwidth doubled | compute doubled | link latency removed | Limit named |", "|---|---|---|---|---|---|---|"]
    f = lambda v: "n/a" if v is None else f"{v * 100:.0f}%"   # noqa: E731
    for b in R["binding"]:
        cell, _, d = b["key"].split("|")
        s = b["slo"]
        L.append(f"| {NAME.get(d.rsplit('-', 1)[0], d)}, {SHORT.get(cell, cell)} | {f(s.get('base'))} | {f(s.get('kvcap'))} | {f(s.get('bw'))} | {f(s.get('flops'))} | {f(s.get('link'))} | {b['named']} |")
    return "\n".join(L)


def ref_table(R):
    L = ["| Workload | Capacity-first chips | Meets the target | $ per task (seed 1) | Against the reference | Reference |", "|---|---|---|---|---|---|"]
    for cell in CELLS:
        cands = R["ref_candidates"].get(cell, {})
        best = cands.get(R["ref_chips_name"].get(cell), {}).get("usd_2026_middle") if R["ref_chips_name"].get(cell) else None
        for n, v in cands.items():
            L.append(f"| {SHORT[cell]} | {n[-1]} | {v['meets']} | {usd(v['usd_2026_middle'])} | {xr(v['usd_2026_middle'] / best) if v['usd_2026_middle'] and best else 'n/a'} | {'yes' if n == R['ref_chips_name'].get(cell) else ''} |")
    return "\n".join(L)


def lpddr_price_section():
    return ("LPDDR5X 2026 middle price: $13.0 a GB (was $12.0), owner-agreed 8 Dec 2026: the Q2 2026 contract of $145.9 for 12 GB ($12.16 a GB) with the Q3 2026 rise reported at +4.6% to +9.3% "
            "($12.72 to $13.29 a GB). Low corner $12.16 (was $12.00), high corner $16.08 (unchanged). Where it lives: `ANCHORS` and `price_table()` in `scripts/inv33_dram_supply_outlook.py`. "
            "Capacity is measured and does not depend on the price, so nothing was re-simulated: the generators that read the price table were re-run (INV-33, 35, 36, 40, 48, 50, 51, 52 and the decisions table). "
            "The designs that move are those with LPDDR5X or GDDR6 memory (GDDR6 is priced per GB as LPDDR5X): the 8-channel and 4-channel LPDDR5X many-chip designs of INV-51, INV-35's no-HBM designs, INV-48's LPDDR hybrid and INV-50's decode pools where they use it. "
            "Speed-first, the hybrid with HBM and capacity-first (HBM3e) do not move.")


def render(R, narrative):
    exp = open(EXPECT, encoding="utf-8").read().split("\n", 2)[2].strip()
    lt, _ = like_for_like(R)
    L = ["# INV-54: 4-bit weights with the 8-bit KV cache, against capacity-first at 4-bit weights\n",
         "Generated by `scripts/inv54_4bit_weights.py` from `inv54_raw.json` (the simulator's `examples/inv54_4bit_weights.json`), `inv54_binding.jsonl`, INV-33's price table, `inv52_sram_fp8.json` and `inv51_multichip_external_ram.json` into `inv54_4bit_weights.json`. "
         "Rung R4 (system-level simulator priced with a die-cost model; nothing measured on a chip). **Weights: block-scaled 4-bit floating point, 4.25 bits a weight (one 8-bit scale per 32 values). KV cache: 8-bit (FP8), unchanged.** "
         "Both read from the built job configuration (table below), not from the simulator's defaults. Link at the evidenced default, 0.4 microseconds a ring step. "
         "Cost per successful task at INV-33's 2026 middle memory prices (LPDDR5X $13.0 a GB); a ratio inside 1/1.28 to 1.28 is not a finding (INV-19's seed noise, 28%).\n",
         narrative["answer"], "", "## Precision, read from the built simulations\n",
         "Each row builds the design's job (`build_cfg`), constructs the simulation and reads what it will use, so the figures below are the run's, not a default. The KV cache is 8-bit because the primary stack's `kv-fp8` lever is on in every job (INV-51/52/55/56 too).\n", precision_section(R), "",
         "## Sizing at 4 bits\n", "Chips a copy by the simulator's own rules (`choose_chips`, `choose_chips_hybrid`, the capacity rule), the same code and thresholds as INV-47, INV-48 and INV-52. The brief expected about 56 chips for speed-first at 70B (half of 112); the rule gives 48, because the weights shrink 1.88x, not 2x, and the stage count falls with them.\n", sizing_section(R), "",
         "## Which capacity-first chip count is the reference\n", "INV-51 and INV-52 used three chips (the BF16 rule). At 4 bits the weights are 37.5 GB and the rule gives one chip; one, two and three chips were run in every 70B cell (seed 1; 8B is one chip) and the cheapest in each cell is that cell's reference for every ratio below. The derated runs use the same count where it was run, else three.\n", ref_table(R), "",
         "## Like-for-like at 4 bits (link 0.4 microseconds a ring step)\n",
         "Cost per task against capacity-first at the same weight precision (4-bit), each entry's seed count shown. Every entry is a ratio at 4-bit weights; nothing in this table compares across precisions.\n", lt, ""]
    for cell in CELLS:
        if ent(R, cell, "spd-fp4") or ent(R, cell, "hyb-fp4"):
            L += [f"## {SHORT[cell]}, 4-bit weights\n", cell_table(R, cell), ""]
    cc = ent(R, CODING, "cap1-fp4")
    if cc:
        L += ["## Capacity-first on one, two and three chips (70B coding, 2% tool share)\n", HEAD, "\n".join(r for r in (row_md(R, CODING, f"cap{n}-fp4") for n in (1, 2, 3)) if r), ""]
    L += ["## Three seeds, 70B coding at 2% tool share\n", "Per-seed ratio of cost per task to capacity-first at 4 bits (same seed).\n", seeds_table(R), "",
          "## What 4 bits did to each design (same design, same cell, 8-bit to 4-bit)\n", own_8bit_table(R), "",
          "## Full against derated gain (bracket)\n", derated_table(R), "",
          "## What limits the 4-bit designs (INV-25's doubling test)\n", "The share of calls inside the latency targets at the first failing session count, with one resource doubled (or the link latency set to zero) at a time.\n", binding_section(R) if R["binding"] else "Not run.", "",
          "## LPDDR5X price\n", lpddr_price_section(), ""]
    for k in ("say", "against", "limits", "site"):
        L += [narrative[k], ""]
    L += ["## Expectations, committed before any run (unchanged)\n", exp, ""]
    return "\n".join(L) + "\n"


def seeds_table(R):
    L = ["| Design | Seed 1 | Seed 2 | Seed 3 | Geometric mean | Range |", "|---|---|---|---|---|---|"]
    for d in ("spd-fp4", "hyb-fp4", "lp8-fp4"):
        e = ent(R, CODING, d)
        if not e:
            continue
        rs = e["ratio_seeds_capfp4_2026_middle"]
        if not rs:
            continue
        L.append(f"| {NAME[d]} | " + " | ".join(xr(rs.get(str(i))) if rs.get(str(i)) else "not run" for i in (1, 2, 3)) + f" | {xr(e['ratio_to_capfp4_2026_middle'])} | {xr(min(rs.values()))} to {xr(max(rs.values()))} |")
    return "\n".join(L)


def text_answer(R):
    r = lambda c, d: rr(R, c, d)   # noqa: E731
    return [f"At 4-bit weights with the 8-bit KV cache, many chips with the weights on chip cost {xr(r(CODING, 'spd-fp4'))} (speed-first) and {xr(r(CODING, 'hyb-fp4'))} (hybrid) of capacity-first per task on 70B coding.",
            "They serve one user faster than capacity-first, not cheaper."]


def main():
    a = sys.argv[1:]
    R = build(a[0] if a else None, a[1] if len(a) > 1 else None)
    R["like_for_like_4bit_mid"] = {SHORT[c]: v for c, v in like_for_like(R)[1].items()}
    import inv54_narrative as nar   # noqa: E402  (prose of the write-up, every figure read from R)
    narr = nar.narrative(R, sys.modules[__name__])
    R["text_answer"] = text_answer(R)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(R, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(render(R, narr))
    print("written", OUT_JSON)


if __name__ == "__main__":
    main()
