#!/usr/bin/env python3
"""INV-51: many chips with the weights and the KV cache both in external DRAM (LPDDR5X), at the evidenced link latency per ring step.

Post-processing only; no simulation is run here. Reads `inv51_raw.json` (a copy of the simulator's `examples/inv51_multichip_dram.json`, written by
`examples/inv51_multichip_dram.py --report`: bracketed capacities of LPDDR5X chips with 4 and 8 channels over 4 to 32 chips per instance, and of the capacity-first
(four HBM3e stacks) and B200 references, in the INV-40 cells, at the link latency low / middle / high of INV-49 and at the old 5 microseconds),
`inv51_binding.jsonl` (INV-25's doubling test at the first failing count, plus a run with no link latency), `inv26_raw.json` (the chips) and INV-33's price table, and
writes `inv51_multichip_external_ram.json` and `.md`.

    python3 scripts/inv51_multichip_external_ram.py [path/to/inv51_multichip_dram.json [path/to/inv51_binding.jsonl]]    # a path is copied to results/investigation/

Capacity is measured (the bracketing probe of INV-19); it does not depend on what memory costs, so the price of a device-hour is applied afterwards (the method of
INV-35, INV-36 and INV-40): capital x new price / simulated price plus the electricity as simulated, at INV-33's 2026 middle memory prices (headline: LPDDR5X $12.0 a GB, HBM3e
$12.2 a GB) and at the simulator's own rule. Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). The expectations were committed
before any run (`inv51_expectations.md`) and are shown unchanged below.
"""
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
sys.path.insert(0, HERE)
import die_cost as dc  # noqa: E402
import inv33_dram_supply_outlook as g33  # noqa: E402
import inv35_nohbm_repriced as g35  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv51_raw.json")
BIND = os.path.join(RES, "inv51_binding.jsonl")
RAW26 = os.path.join(RES, "inv26_raw.json")
EXPECT = os.path.join(RES, "inv51_expectations.md")
OUT_JSON = os.path.join(RES, "inv51_multichip_external_ram.json")
OUT_MD = os.path.join(RES, "inv51_multichip_external_ram.md")

NOISE = 0.28                  # INV-19: seed-to-seed spread of a bracketed cost ratio; a ratio inside 1/1.28 to 1.28 is not a finding
PUE, USD_KWH = 1.3, 0.08      # the simulator's INV-08 rule
LV = {"lo": "low", "mid": "middle", "hi": "high", "5us": "5 us (old)"}
CODING, C90, MEAS, REA = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share", "70B `agent-measured` preset", "70B shape t=1, 2% tool share"
E8 = "8B shape t=0, 2% tool share"
CELL_SHORT = {CODING: "70B coding, 2% tool share", C90: "70B coding, 90% tool share", MEAS: "70B measured agent preset", REA: "70B reasoning (t = 1)", E8: "8B coding, 2% tool share"}
W_GB = {"70b": 70.6, "8b": 16.06}          # FP8 weights at 70B, BF16 at 8B (the simulator's parameter counts)
W_BF16_70 = 141.2
PLACE = {"lp4": "lp4", "lp8": "lp8", "hbm-4": "hbm-4", "gddr6": "gddr6"}
NAME = {"lp8": "LPDDR5X, 8 channels", "lp4": "LPDDR5X, 4 channels", "capacity": "capacity-first, BF16 (INV-40)", "cap-fp8": "capacity-first, FP8", "b200": "B200, BF16", "b200-fp8": "B200, FP8"}
MID = 1       # corner index of the memory table: middle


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


def split(design):
    base, lv = design.rsplit("-", 1)
    return base, lv


def mem_mix(scale_lp=1.0, corner=MID, year=2026):
    T = g33.price_table()
    m = g33.mem_for_year(T, year)
    mix = {k: (m[k][corner],) * 3 for k in m}
    mix["lpddr5x"] = (m["lpddr5x"][corner] * scale_lp,) * 3
    return mix


class Price:
    """USD per device-hour of a placement, INV-35's method (die cost model at 7 nm, the H100 anchored at $3.00), with the LPDDR5X price scaled by `scale_lp`."""

    def __init__(self, chips=None):
        self.chips = chips or {}
        self.raw26 = json.load(open(RAW26, encoding="utf-8"))
        self.cache = {}

    def hour(self, placement, scale_lp=1.0):
        k = (placement, scale_lp)
        if k not in self.cache:
            if placement not in PLACE:
                self.cache[k] = None
            elif placement == "gddr6":          # priced as LPDDR5X per GB (no GDDR6 row in INV-33: ASSUMPTION), the simulator's die area with the 190 MB of SRAM
                c = self.chips["gddr6"]
                cc = dc.chip_cost(dc.Chip("gddr6", c["area_mm2"] - c["extra_phy_mm2"], "lpddr5x", c["mem_gb"], "organic", c["extra_phy_mm2"], "7"), dc.MID, j=1, mem=mem_mix(scale_lp))
                self.cache[k] = 3.0 * cc["total"] / dc.chip_cost(dc.h100_reference(), dc.MID)["total"] if cc["feasible"] else None
            else:
                self.cache[k] = g35.device_hour(self.raw26, placement, mem_mix(scale_lp), 1)
        return self.cache[k]


def cost(rec, p):
    """Cost per successful task at device-hour price p (None keeps the simulator's rule price): capital x p / simulated price plus electricity as simulated."""
    if not rec or not rec.get("usd_per_task") or not rec.get("meets_target"):
        return None
    p = rec["rule_usd_per_hour"] if p is None else p
    return rec["usd_capital"] * p / rec["rule_usd_per_hour"] + rec["usd_energy"]


def energy_kj(rec):
    return rec["usd_energy"] * 3.6e6 / (PUE * USD_KWH) / 1000.0 if rec and rec.get("usd_energy") else None


def mem_unused(rec, size):
    """Share of each chip's DRAM not in use at the capacity the bracket found: weights over the chips, plus the peak KV of the 90% pool the engine may use."""
    n = rec.get("chips_per_instance") or 1
    if rec["placement"] == "lp8":
        mem = 256.0
    elif rec["placement"] == "lp4":
        mem = 128.0
    elif rec["placement"] == "gddr6":
        mem = 32.19
    elif rec["placement"] == "hbm-4":
        mem = 96.0
    else:
        mem = 192.0
    w = (W_BF16_70 if (size == "70b" and not rec.get("fp8")) else W_GB[size]) / n
    pool = max(0.9 * mem - w, 0.0)
    used = w + (rec.get("kv_peak_frac") or 0.0) * pool
    return max(0.0, 1.0 - used / mem), mem, w


def index(raw):
    ix = {}
    for r in raw["rows"]:
        if r["design"].count("-") == 0:
            continue
        base, lv = split(r["design"])
        if lv not in LV:
            continue
        ix.setdefault(r["cell"], {}).setdefault(lv, {}).setdefault(base, {})[r["seed"]] = r
    return ix


def entry(rec, P, size):
    c_mid = cost(rec, P.hour(rec["placement"]) if rec["placement"] in PLACE else None)
    un, mem, w = mem_unused(rec, size)
    return {"usd_rule": rec.get("usd_per_task"), "usd_2026_middle": c_mid, "energy_kj": energy_kj(rec), "sessions": rec.get("sessions_in_progress"),
            "sessions_per_chip": rec.get("sessions_per_chip"), "chips_per_instance": rec.get("chips_per_instance"), "devices": rec.get("devices"),
            "tok_s_user": rec.get("light_tok_s_user_p50"), "ttft_s": rec.get("light_ttft_p50_s"), "task_latency_s": rec.get("light_latency_p50_s"), "kv_peak_frac": rec.get("kv_peak_frac"),
            "mem_gb_per_chip": mem, "weights_gb_per_chip": w, "mem_unused": un, "busy_frac": rec.get("busy_frac"), "meets": rec.get("meets_target"), "limit": rec.get("limit"),
            "lo": rec.get("lo"), "hi": rec.get("hi"), "status": rec.get("status")}


def build(path=None, bpath=None):
    raw = load_raw(path, bpath)
    P = Price(raw["meta"].get("chips"))
    ix = index(raw)
    R = {"schema": "inv51_multichip_external_ram_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "noise": NOISE,
         "usd_per_device_hour_2026_middle": {p: P.hour(p) for p in PLACE}, "lpddr5x_usd_per_gb_2026_middle": mem_mix()["lpddr5x"][0], "hbm3e_usd_per_gb_2026_middle": mem_mix()["hbm3e"][0],
         "chips": raw["meta"].get("chips"), "cells": {}, "binding": [], "break_even": {}}
    for cell, per_lv in ix.items():
        size = "8b" if cell.startswith("8B") else "70b"
        ce = {}
        for lv, per_d in per_lv.items():
            ce[lv] = {}
            for d, per_seed in per_d.items():
                recs = {s: dict(r, fp8=(size == "70b" and d not in ("capacity", "b200"))) for s, r in per_seed.items()}
                ce[lv][d] = {"seeds": {str(s): entry(r, P, size) for s, r in recs.items()}}
            capref = ce[lv].get("capacity", {}).get("seeds", {})
            fp8ref = ce[lv].get("cap-fp8", {}).get("seeds", {})
            for d, e in ce[lv].items():
                for key, ref, tag in (("2026_middle", capref, "usd_2026_middle"), ("rule", capref, "usd_rule")):
                    rs = {s: v[tag] / ref[s][tag] for s, v in e["seeds"].items() if s in ref and v[tag] and ref[s][tag]}
                    e[f"ratio_to_capacity_{key}"] = gm(list(rs.values()))
                    e[f"ratio_seeds_{key}"] = rs
                for key, tag in (("2026_middle", "usd_2026_middle"), ("rule", "usd_rule")):
                    rs = {s: v[tag] / fp8ref[s][tag] for s, v in e["seeds"].items() if s in fp8ref and v[tag] and fp8ref[s][tag]}
                    e[f"ratio_to_capfp8_{key}"] = gm(list(rs.values()))
                e["gmean_usd_2026_middle"] = gm([v["usd_2026_middle"] for v in e["seeds"].values()])
        R["cells"][cell] = ce
    # binding limits
    if os.path.exists(BIND):
        for line in open(BIND, encoding="utf-8"):
            if line.strip():
                b = json.loads(line)
                s = b["slo"]
                base = s.get("base")
                gains = {k: (s[k] - base) for k in ("kvcap", "bw", "flops", "link") if s.get(k) is not None and base is not None}
                nm = {"kvcap": "DRAM capacity", "bw": "DRAM bandwidth", "flops": "compute", "link": "link latency"}
                top = max(gains.values()) if gains else 0.0
                b["named"] = " and ".join(nm[k] for k in gains if gains[k] >= top - 0.02) if top > 0.02 else "none (no doubling gives 2 points)"
                b["gains_points"] = {k: 100 * v for k, v in gains.items()}
                R["binding"].append(b)
    # break-even LPDDR5X price: the factor on $/GB at which the design costs what the capacity-first FP8 chips cost
    for cell in (CODING, MEAS, C90, REA):
        ce = R["cells"].get(cell, {}).get("mid", {})
        ref = ce.get("cap-fp8", {}).get("seeds", {}).get("1")
        refb = ce.get("capacity", {}).get("seeds", {}).get("1")
        if not ref:
            continue
        for d, e in ce.items():
            if d.startswith("lp") and "1" in e["seeds"] and e["seeds"]["1"]["usd_rule"]:
                rec = ix[cell]["mid"][d][1]
                row = {}
                for tag, rr in (("capacity_fp8", ref), ("capacity_bf16", refb)):
                    if not rr or not rr["usd_2026_middle"]:
                        continue
                    lo_f, hi_f = 0.0, 4.0
                    c0 = cost(rec, P.hour(rec["placement"], 1e-6))
                    if c0 is None or c0 > rr["usd_2026_middle"]:
                        row[tag] = None          # even free memory does not reach the reference
                        continue
                    for _ in range(40):
                        f = (lo_f + hi_f) / 2
                        if cost(rec, P.hour(rec["placement"], f)) > rr["usd_2026_middle"]:
                            hi_f = f
                        else:
                            lo_f = f
                    row[tag] = lo_f
                R["break_even"].setdefault(cell, {})[d] = row
    return R


CORE = ["gd-n8", "gd-n16", "gd-n32", "lp8-n4", "lp8-n8", "lp8-n16", "lp8-n32", "lp8-t4p4", "lp8-t8p4", "lp4-n8", "lp4-n16", "lp4-n32", "lp4-t8p4"]
REFS = ["capacity", "cap-fp8", "b200", "b200-fp8"]
DESC = {"gd-n8": "GDDR6 chip (32 GB, 0.5 TB/s, 190 MB SRAM), 8 chips", "gd-n16": "GDDR6 chip, 16 chips", "gd-n32": "GDDR6 chip, 32 chips",
        "lp8-n4": "LPDDR5X x8ch, 4 chips (tensor)", "lp8-n8": "LPDDR5X x8ch, 8 chips (tensor)", "lp8-n16": "LPDDR5X x8ch, 16 chips (tensor)", "lp8-n32": "LPDDR5X x8ch, 32 chips (tensor)",
        "lp8-t4p4": "LPDDR5X x8ch, 16 chips (4 tensor x 4 pipeline)", "lp8-t8p4": "LPDDR5X x8ch, 32 chips (8 tensor x 4 pipeline)", "lp4-n4": "LPDDR5X x4ch, 4 chips (tensor)",
        "lp4-n8": "LPDDR5X x4ch, 8 chips (tensor)", "lp4-n16": "LPDDR5X x4ch, 16 chips (tensor)", "lp4-n32": "LPDDR5X x4ch, 32 chips (tensor)", "lp4-t4p4": "LPDDR5X x4ch, 16 chips (4 x 4)",
        "lp4-t8p4": "LPDDR5X x4ch, 32 chips (8 x 4)", "lp8-n1": "LPDDR5X x8ch, 1 chip", "lp8-n2": "LPDDR5X x8ch, 2 chips", "lp4-n1": "LPDDR5X x4ch, 1 chip", "lp4-n2": "LPDDR5X x4ch, 2 chips", "lp4-n4b": "",
        "capacity": "capacity-first, 4 HBM3e stacks, BF16 (INV-40's reference)", "cap-fp8": "capacity-first, 4 HBM3e stacks, FP8", "b200": "B200, BF16 (KV parked in host memory)", "b200-fp8": "B200, FP8"}


def seed1(R, cell, lv, d):
    e = R["cells"].get(cell, {}).get(lv, {}).get(d)
    return (e["seeds"].get("1"), e) if e else (None, None)


def fmt(v, f):
    return "n/a" if v is None else f.format(v)


def row_md(R, cell, lv, d, extra=True):
    s, e = seed1(R, cell, lv, d)
    if not s:
        return None
    if not s["meets"] or not s["usd_rule"]:
        return f"| {DESC.get(d, d)} | {fmt(s['chips_per_instance'], '{}')} | no count of sessions meets the target (misses at {s['hi']}) | | | | | | | | | |"
    return (f"| {DESC.get(d, d)} | {s['chips_per_instance']} | {s['sessions']:.0f} | {s['sessions_per_chip']:.2f} | {usd(s['usd_rule'])} | {usd(s['usd_2026_middle'])} | "
            f"{xr(e['ratio_to_capfp8_2026_middle'])} | {xr(e['ratio_to_capacity_2026_middle'])} | {fmt(s['energy_kj'], '{:.1f}')} | {fmt(s['tok_s_user'], '{:.0f}')} | {fmt(s['ttft_s'], '{:.2f}')} | {100 * s['mem_unused']:.0f}% |")


HEAD = "| Design | Chips per instance | Sessions in flight at the target | Sessions per chip | $ per task, simulator price rule | $ per task, 2026 middle | x capacity-first FP8 (2026 middle) | x capacity-first BF16 (2026 middle) | kJ per task | Tokens per second, one user | First token (s) | DRAM unused per chip |\n|---|---|---|---|---|---|---|---|---|---|---|---|"


def table_cell(R, cell, lv, designs):
    L = [HEAD]
    for d in designs:
        r = row_md(R, cell, lv, d)
        if r:
            L.append(r)
    return "\n".join(L)


def best_lp(R, cell, lv, key="usd_2026_middle", seed="1", only=None, prefix="lp"):
    best = None
    for d, e in R["cells"].get(cell, {}).get(lv, {}).items():
        if not d.startswith(prefix) or (only and d not in only):
            continue
        s = e["seeds"].get(seed)
        if s and s["meets"] and s[key]:
            if best is None or s[key] < best[1]:
                best = (d, s[key])
    return best


def ref_cost(R, cell, lv, d, key="usd_2026_middle", seed="1"):
    s, _ = seed1(R, cell, lv, d)
    return s[key] if s and s["meets"] and s[key] else None


def summary_rows(R):
    out = []
    for cell in (CODING, MEAS, C90, REA, E8):
        for lv in ("mid",):
            for key, nm in (("usd_2026_middle", "2026 middle"), ("usd_rule", "simulator rule")):
                b = best_lp(R, cell, lv, key)
                if not b:
                    continue
                refs = {d: ref_cost(R, cell, lv, d, key) for d in REFS}
                out.append((cell, nm, b, refs))
    return out


def link_table(R, cell, designs):
    L = ["| Design | " + " | ".join(f"{LV[lv]}" for lv in ("5us", "hi", "mid", "lo")) + " | tokens per second (one user): " + " / ".join(LV[lv] for lv in ("5us", "hi", "mid", "lo")) + " |", "|---|---|---|---|---|---|"]
    for d in designs:
        cs, ts = [], []
        for lv in ("5us", "hi", "mid", "lo"):
            s, _ = seed1(R, cell, lv, d)
            cs.append(usd(s["usd_2026_middle"]) if s and s["meets"] and s["usd_2026_middle"] else "n/a")
            ts.append(fmt(s["tok_s_user"], "{:.0f}") if s else "n/a")
        if any(c != "n/a" for c in cs):
            L.append(f"| {DESC.get(d, d)} | " + " | ".join(cs) + " | " + " / ".join(ts) + " |")
    return "\n".join(L)


I49 = os.path.join(RES, "inv49_link_latency_default.json")


def i49_ratio(cell, d, lv="middle"):
    """INV-49's cost ratio to capacity-first (BF16) at 2026 middle prices, matched seeds, for the SRAM-weights designs."""
    try:
        j = json.load(open(I49, encoding="utf-8"))
        return j["cost"][cell]["2026|middle"][lv][d]["ratio_matched"]
    except (KeyError, OSError):
        return None


def placement_table(R, cell):
    """Weights on chip in SRAM (the speed-first chip and the hybrid, INV-20 and INV-48, at INV-49's default link) against weights in external DRAM on each chip (this brief)."""
    rows = []
    best8, best6 = best_lp(R, cell, "mid", only=[d for d in R["cells"].get(cell, {}).get("mid", {}) if d.startswith("lp8")]), best_lp(R, cell, "mid", prefix="gd")
    items = [("speed", "weights in on-chip SRAM: speed-first chip (1 GiB SRAM, 1 HBM3e stack for KV)", i49_ratio(cell, "speed")), ("hyb-hbm1", "weights in on-chip SRAM: hybrid (SRAM weights, KV tier in HBM3e)", i49_ratio(cell, "hyb-hbm1")),
             (best8[0] if best8 else None, "weights in external DRAM: best LPDDR5X (8 channels) design", None), (best6[0] if best6 else None, "weights in external DRAM: best GDDR6 design", None),
             ("cap-fp8", "weights in HBM3e (three chips): capacity-first, FP8", None), ("capacity", "weights in HBM3e (three chips): capacity-first, BF16", None), ("b200-fp8", "weights in HBM3e (two B200 chips): B200, FP8", None)]
    L = ["| Weights placement | Design | Chips per instance | Sessions in flight | x capacity-first BF16 ($ per task, 2026 middle) | Tokens per second, one user | First token (s) |", "|---|---|---|---|---|---|---|"]
    for d, nm, i49 in items:
        if not d:
            continue
        s, e = seed1(R, cell, "mid", d)
        if not s or not s["meets"]:
            continue
        rt = i49 if i49 is not None else e.get("ratio_to_capacity_2026_middle")
        pl, _, rest = nm.partition(": ")
        L.append(f"| {pl} | {DESC.get(d, rest or d) if d not in ('speed', 'hyb-hbm1') else rest} | {s['chips_per_instance']} | {s['sessions']:.0f} | {xr(rt)} | {fmt(s['tok_s_user'], '{:.0f}')} | {fmt(s['ttft_s'], '{:.2f}')} |")
    return "\n".join(L)


KV_B_PER_TOKEN_70B = 2 * 80 * 8 * 128 * 2          # K and V, 80 layers, 8 KV heads, head 128, BF16 KV: 327,680 bytes a token
SRAM_MB_PER_CHIP = 190.05


def spread(vals):
    v = [x for x in vals if x]
    return (max(v) / min(v)) if len(v) > 1 else None


def link_spread(R, cell, d):
    out = {}
    for lv in ("5us", "hi", "mid", "lo"):
        s, _ = seed1(R, cell, lv, d)
        out[lv] = s["usd_2026_middle"] if s and s["meets"] else None
    return out


def seeds_section(R):
    L = ["## Three seeds, 70B coding at 2% tool share, default link (ratio to capacity-first BF16, 2026 middle)\n",
         "| Design | seed 1 | seed 2 | seed 3 | geometric mean |", "|---|---|---|---|---|"]
    c = R["cells"].get(CODING, {}).get("mid", {})
    for d in ["cap-fp8", "b200-fp8"] + [x for x in CORE if x in c]:
        e = c.get(d)
        if not e:
            continue
        rs = e["ratio_seeds_2026_middle"]
        if not rs:
            continue
        L.append(f"| {DESC.get(d, d)} | " + " | ".join(xr(rs.get(k)) for k in ("1", "2", "3")) + f" | {xr(e['ratio_to_capacity_2026_middle'])} |")
    return "\n".join(L) + "\n"


def binding_section(R):
    if not R["binding"]:
        return ""
    L = ["## What limits it: INV-25's doubling test at the first failing count\n",
         "At the first count of sessions that misses the target, one resource is doubled (or the link latency set to nothing) and the share of calls inside the target is read again; the one that gains most names the limit. A gain under 2 points is reported as none.\n",
         "| Cell | Design | First failing count | Share inside target | with DRAM capacity x2 | with DRAM bandwidth x2 | with compute x2 | with no link latency | Limit |", "|---|---|---|---|---|---|---|---|---|"]
    for b in R["binding"]:
        cell, seed, d = b["key"].split("|")
        sl = b["slo"]
        f = lambda k: "n/a" if sl.get(k) is None else f"{100 * sl[k]:.0f}%"
        L.append(f"| {CELL_SHORT.get(cell, cell)} | {DESC.get(d.rsplit('-', 1)[0], d)} ({LV.get(d.rsplit('-', 1)[1], '')} link) | {b['hi']} | {f('base')} | {f('kvcap')} | {f('bw')} | {f('flops')} | {f('link')} | {b['named']} |")
    return "\n".join(L) + "\n"


def breakeven_section(R):
    if not R["break_even"]:
        return ""
    L = ["## What would make it level: the LPDDR5X price per GB at which a design costs what capacity-first costs (2026 middle, other inputs unchanged)\n",
         "Cost is linear in the device-hour price, so this is solved on the die-cost model with the LPDDR5X $ per GB scaled (middle $%.1f a GB). A factor of 0.10 means a tenth of today's price. Capacity-first keeps its HBM3e price.\n" % R["lpddr5x_usd_per_gb_2026_middle"],
         "| Cell | Design | Factor against capacity-first FP8 | Factor against capacity-first BF16 |", "|---|---|---|---|"]
    for cell, per in R["break_even"].items():
        for d, r in per.items():
            if d not in ("lp8-n8", "lp8-n16", "lp8-n32", "lp4-n16", "lp4-n32"):
                continue
            f = lambda t: "n/a" if t not in r else ("not reached even with free memory" if r[t] is None else ("under 0.01" if r[t] < 0.005 else f"{r[t]:.2f}"))
            L.append(f"| {CELL_SHORT[cell]} | {DESC[d]} | {f('capacity_fp8')} | {f('capacity_bf16')} |")
    return "\n".join(L) + "\n"


def all_sram_section(R):
    ch = R["chips"].get("sram-only-0.177", {})
    sp = R["chips"].get("speed-first-chip", {})
    if not ch:
        return ""
    spd, _ = seed1(R, CODING, "mid", "speed")
    w_chips = W_GB["70b"] * 1e9 / (SRAM_MB_PER_CHIP * 1e6 * 0.9 * 0.65)
    kv_gb_8k = KV_B_PER_TOKEN_70B * 8192 / 1e9
    per_chip_gb = SRAM_MB_PER_CHIP * 1e6 * 0.9 / 1e9
    kv_chips = kv_gb_8k / per_chip_gb
    h = ch["rule_usd_per_hour"]
    L = ["## All-SRAM: the whole 70B model and its KV in the SRAM of enough chips\n",
         f"The chip is the GDDR6 design's SRAM alone, {SRAM_MB_PER_CHIP:.0f} MB and no DRAM (area {ch['area_mm2']:.0f} mm2, ${h:.2f} a device-hour at the simulator's rule; the speed-first chip is ${sp.get('rule_usd_per_hour', float('nan')):.2f}). "
         f"The simulator's capacity rule refuses it: with FP8 weights the weights alone ({W_GB['70b']:.1f} GB) need about {w_chips:.0f} chips at 90% of 65% of the SRAM, and the embedding stage is heavier, which is past the rule's 640-chip ceiling. No bracket was run; the answer is arithmetic on the simulator's own prices.\n",
         f"- One instance holds nothing but weights at about {w_chips:.0f} chips. Every session then needs its KV in SRAM: at 8,192 tokens of context {kv_gb_8k:.1f} GB (BF16 KV, {KV_B_PER_TOKEN_70B / 1e3:.0f} KB a token), which is {kv_chips:.0f} more chips a session ({per_chip_gb * 1e3:.0f} MB usable a chip).",
         f"- At ${h:.2f} a chip-hour the weights cost ${w_chips * h:.0f} an hour before the first session, and each session adds ${kv_chips * h:.1f} an hour in KV chips alone."]
    if spd:
        sph = sp.get("rule_usd_per_hour", 0) / spd["sessions_per_chip"]
        L.append(f"- The speed-first chip keeps its KV in one HBM3e stack a chip and, at the default link, carries {spd['sessions']:.0f} sessions on {spd['devices']:.0f} chips in this cell ({spd['sessions_per_chip']:.2f} a chip at ${sp.get('rule_usd_per_hour', 0):.2f} a chip-hour: ${sph:.2f} an hour a session). "
                 f"The all-SRAM mode's KV chips alone cost {kv_chips * h / sph:.0f} times that a session, so it is dearer at any number of sessions; on-chip SRAM at this size is a weight store, not a KV store.")
    return "\n".join(L) + "\n"


def placement_section(R):
    L = ["## Weights on the chip or off it: many chips joined by fast links, two placements\n",
         "Both placements are the same idea (a model spread over many chips joined by a scale-up link at the default 0.4 microseconds a ring step for the NVLink class; the GDDR6 design on the Ethernet class value, 0.8 microseconds). "
         "The variant is where the weights sit: in on-chip SRAM (the speed-first chip, 280 chips for 70B, and the hybrid, INV-20 and INV-48 at INV-49's default link) or in external DRAM on each chip (this brief). The first column to read is cost per task against capacity-first with BF16 weights, INV-40's reference, at 2026 middle prices (SRAM-weights ratios from INV-49, three seeds where it ran them; DRAM ratios this brief, seed 1).\n"]
    for cell in (CODING, REA, MEAS, C90):
        if cell in R["cells"]:
            L.append(f"### {CELL_SHORT[cell]}\n")
            L.append(placement_table(R, cell) + "\n")
    return "\n".join(L)


ANSWER = """**Many cheap-DRAM chips do not beat capacity-first on cost in four of the five cells; they beat capacity-first with BF16 weights in one (70B coding with 90% tool share), and no DRAM-weights design beats the SRAM-weights chips on the coding cell or the measured agent preset.** The link assumption sits beside every figure: 0.4 microseconds a ring step at the NVLink class value (low 0.17, high 1.8), 0.8 for the Ethernet class (low 0.4, high 3.0); 2026 middle prices (LPDDR5X $13.0 a GB since INV-54, $12.0 before; HBM3e $12.2 a GB), seed 1 unless a seed count is given.

- **The link was most of INV-26's many-chip LPDDR5X result.** At the old 5 microseconds a ring step the 16-chip design held 2 sessions at $5.81 a task in the 70B coding cell and 8 chips cost $0.269 a task; at 0.4 it holds 153 sessions at $0.067 and 8 chips cost $0.079. The 8-chip measured-agent figure at 5 microseconds ($0.810 a task, 24.3x capacity-first with FP8) reproduces INV-26/35's at the same prices, so the same chip now sits at $0.214 (7.0x). Across the evidenced range the 16-chip design moves from $0.059 (low) to $0.067 (default) to $0.100 (high): +49% at the high value, which is where more chips stop paying.
- **Cost per successful task, best many-chip DRAM design against capacity-first, default link, 2026 middle.** 70B coding at 2% tool share: LPDDR5X with 8 channels over 16 chips is 2.8x capacity-first with BF16 weights (three seeds 2.5x to 3.0x) and 5.9x with FP8 weights; GDDR6 over 16 chips 3.0x and 6.3x. 70B measured agent preset: 2.3x and 6.2x (GDDR6 2.2x and 5.8x over 32 chips). 70B reasoning: 4.4x and 7.6x. 8B coding: 6.7x at four chips (BF16, no FP8 reference), and the extra chips' memory is 80% or more unused. At the simulator's own price rule (LPDDR5X 4x cheaper per GB than HBM3e) the coding cell is level with capacity-first BF16 (1.04x) and 2.2x FP8; at INV-33's prices the two memories cost the same per GB and LPDDR5X gives 1.23 TB/s for 256 GB where an HBM3e stack gives 1.2 TB/s for 24 GB.
- **The one cell where it wins is capacity-bound.** 70B coding at 90% tool share (the KV held in place over long tool waits): LPDDR5X 8 channels over 16 chips holds 941 sessions against 59 for capacity-first BF16 and costs 0.71x (cheaper beyond the 28% noise), 1.29x of capacity-first FP8 (at the edge of the noise band) and, at the simulator's rule, 0.48x of FP8. The SRAM-weights speed-first chip is 0.92x and the hybrid 0.88x there, so DRAM weights are cheaper than SRAM weights in this cell. One seed; B200 with FP8 weights and the KV parked in host memory is 0.29x, so the cell is not won against the best GPU.
- **Placement, SRAM weights against DRAM weights, the same many-chip idea.** On-chip SRAM weights give 311 to 524 tokens a second for one user (280 chips for 70B) against 110 to 141 for DRAM weights on 16 chips, and cost 0.66x to 0.72x of capacity-first in the coding cell and the measured preset against 2.3x to 2.8x; DRAM weights are 3.8x dearer than SRAM weights in the coding cell and 3.5x in the measured preset. They are cheaper than SRAM weights where the SRAM chips are worst: reasoning (4.4x against 10.3x) and, as above, 90% tool share (0.71x against 0.92x).
- **Binding limit.** DRAM bandwidth in every cell tried (doubling it takes the share inside the target to 100% at the first failing count; doubling DRAM capacity gains nothing, even at 90% tool share where the memory is full of KV). Link latency is the second limit at 32 chips and at the high value (setting it to nothing also reaches 100%). Memory left unused per chip: 77% to 94% for LPDDR5X in the 70B coding (2%), reasoning and measured cells, 38% to 72% for the GDDR6 chip, 11% to 12% for 8 to 16 LPDDR5X chips at 90% tool share.
- **All-SRAM** (the whole model and KV in the SRAM of enough 190 MB chips) is dearer: the simulator refuses it (about 635 chips for the weights alone) and the KV for one 8,192-token session needs 16 more chips, 22 times the speed-first chip's hourly cost a session at its prices.
- **What a winning design would need** (coding at 2% tool share, 2026 middle): LPDDR5X at 0.25 of today's price a GB to equal capacity-first BF16, and no price to equal FP8 (0.02 of today's price); at 90% tool share, 0.74 of today's price to equal capacity-first FP8. Bandwidth per chip: doubling it clears every cell at the first failing count, so a chip with twice the channels (and the beachfront and cost that implies) is the lever, not the link. Link: about 0.4 microseconds a ring step or better at 16 chips (1.8 costs +49%, 5 is unusable). Chips: 16 in the 70B cells (8 is dearer at 3.3x, 32 buys speed, not cost); a tensor-by-pipeline split is worse than tensor alone (6.2x against 2.8x).

Say aloud: "A rack of cheap-memory chips has a real case in exactly one place: coding agents that sit waiting on tools for ninety per cent of the time, where the cache, not the speed, is the limit. There sixteen low-power-memory chips beat the standard three-chip design with the big memory stacks, and beat the chips that hold the model on-chip. Everywhere else they cost two to four times as much, because the memory bandwidth you buy through the cheap memory costs about the same per gigabyte as the fast memory, and bandwidth, not size, is what runs out. The old finding that they were twenty times dearer was mostly a link-speed mistake. And a GPU with the cache parked in host memory still beats every cheap-memory design."
"""


TAIL = """## Result against the expectations

- **E1 did not hold, and it was the instructive miss.** The expectation counted one all-reduce a step; a layer has two, so 160 a token, and at 5 microseconds a ring step 16 chips pay about 24 ms of link against 4.4 ms of DRAM reads. The old result was link-bound. From 5 microseconds to the default 0.4 the 8-chip cost falls 3.4x and the 16-chip cost 87x; across the evidenced range the 16-chip cost is 12% below the default at the low value and 49% above at the high (8 chips: about 15% above at high). The binding limit is DRAM bandwidth; the link is second at 32 chips and at the high value.
- **E2 held against FP8 capacity-first (5.9x, at least 5x; 2.2x at the simulator's rule, at least 2x) and failed against BF16 capacity-first (2.8x, and 1.04x at the rule) and in the 90% tool share cell.**
- **E3 half held.** Per-user speed rises with chips (83, 131, 141 tokens a second at 8, 16, 32 chips), but cost per task is lowest at 16 chips (not 4 or 8) and rises slightly at 32; the tensor-by-pipeline split is worse than tensor alone, as expected.
- **E4 held in part.** At 8B the cost stays more than 4x capacity-first at 4 chips (6.7x), but it is not flat from 1 to 4 chips: it falls from 11.6x to 6.7x as sessions per chip rise. Memory unused is 80% or more.
- **E5 held**, with the 90% tool share exception where 8 to 16 chips leave 11% to 12% unused (the KV fills them) yet doubling capacity does not help: bandwidth is the limit there too.
- **E6 was wrong on the cell it named.** The 90% tool share cell is not 3x to 6x capacity-first, it is 0.71x BF16 and 1.29x FP8 (at the edge of the noise band); "no design point beats capacity-first anywhere" becomes "one, and only against the HBM chips, not against a B200 with the KV parked in host memory".

## GDDR6 many-chip design

A new opt-in placement `gddr6` in the simulator, from public figures: per chip 32 GB at 0.512 TB/s (eight 4 GB devices at 64 GB/s), 190 MB of SRAM in front, the 1 PFLOP/s-class logic die of every chip here, Ethernet chip to chip at the INV-49 Ethernet class value (0.4, 0.8, 3.0 microseconds a ring step) with 200 GB/s on the tensor ring (4 of 10 x 400 GbE links, assumed). Assumed, not in the sources: 7 pJ a bit, 0.3 W background a device, 2.5 mm2 of PHY a device, cost per GB as LPDDR5X ($13.0 a GB at 2026 middle: there is no GDDR6 row in INV-33). The 190 MB of SRAM cannot hold the 70B weights (70.6 GB in FP8: about 635 such chips), so it acts only as a small cache in front of the DRAM. Results at the default link: 8 chips are too few (9 sessions in the coding cell, no count meets the target in the measured preset); 16 chips are the cheapest (3.0x capacity-first BF16 in the coding cell, 4.1x reasoning, 3.7x measured preset, 0.87x at 90% tool share); 32 chips cost about the same (3.2x, 4.4x, 2.2x, 0.87x) for twice the sessions. At the Ethernet high value (3 microseconds) 8 and 32 chips fail the target and 16 chips cost $0.205 a task (7.8x); at the low value (0.4) 32 chips cost $0.057 (2.4x). The GDDR6 chip is cheaper per device-hour than the 8-channel LPDDR5X chip ($1.45 against $5.62 at 2026 middle) and has 0.42x its bandwidth; cost per task ends 7% above LPDDR5X at 16 chips in the coding cell.

## Limits and cuts

- Seed 1 everywhere except the 70B coding cell at the default link, where the LPDDR5X designs and the references have three seeds (the GDDR6 designs seed 1 only). Seed spread of a cost ratio is up to 28% (INV-19); the 4-chip and 4-channel 8-chip designs vary far more because they sit at the edge of the target (4 chips: 6.8x, 25x, 13x over seeds). The 90% tool share result is one seed.
- The low and high link values were run in the 70B coding cell only (core designs; LPDDR5X with 32 chips and the other cells at the default value only). 8B at low and high and the rest of the design-by-cell grid (stages 7 and 8 of the plan, about 90 brackets) were not run, to keep the work inside the time allowed; the 8B cell has no FP8 reference.
- Tensor-parallel groups of 16 and 32 extrapolate the simulator's ring all-reduce (2 (n - 1) steps) beyond its usual 8; the model has 8 KV heads and the simulator does not check a 16-way or 32-way layout against them. The pipeline split (opt-in `pp_force`, microbatches equal to the stages) is the simulator's, not tuned.
- Prices: the die-cost model of INV-29 and INV-33's table; the GDDR6 chip priced with LPDDR5X's $ a GB and the simulator's die area (SRAM included); the B200 keeps its simulated rental price. Capacity-first with FP8 weights uses the three chips of its BF16 rule (INV-26's convention). The B200 keeps the KV in host memory (INV-25).
- FP8 (the DRAM designs at 70B and the FP8 references) and BF16 (INV-40's capacity-first) are shown as two columns rather than chosen between.
- Rung R4, nothing measured on hardware. The Ethernet link bandwidth and the GDDR6 chip's energy, area and cost are assumptions, listed above.
"""


def render(R):
    from_exp = open(EXPECT, encoding="utf-8").read().split("\n", 2)[2] if os.path.exists(EXPECT) else ""
    L = ["# INV-51: many chips with the weights and the KV cache both in external DRAM, at the evidenced link latency\n",
         "Generated by `scripts/inv51_multichip_external_ram.py` from `inv51_raw.json` (the simulator's `examples/inv51_multichip_dram.py`), `inv51_binding.jsonl`, `inv26_raw.json` and INV-33's price table into `inv51_multichip_external_ram.json`. "
         "Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). Capacity is a bracketing probe (INV-19): the largest burst of sessions in which 90% of model calls meet the preset's first-token and per-token targets. "
         "The link assumption sits beside every figure: the scale-up switch step is 0.4 microseconds per ring step by default (low 0.17, high 1.8; INV-49), the old 5 microseconds a step is shown as history.\n"]
    L.append("## Answer\n")
    L.append(ANSWER)
    L.append("## Cells at the default link (0.4 microseconds a ring step), seed 1\n")
    L.append("Prices: the simulator's own rule, and INV-33's 2026 middle memory table (LPDDR5X $%.1f a GB, HBM3e $%.1f a GB; device-hour of an 8-channel LPDDR5X chip $%.2f, 4-channel $%.2f, four-stack HBM3e chip $%.2f, B200 as simulated). "
             "The comparison that holds weights and precision equal is capacity-first with FP8 weights; capacity-first with BF16 weights is INV-40's reference.\n" %
             (R["lpddr5x_usd_per_gb_2026_middle"], R["hbm3e_usd_per_gb_2026_middle"], R["usd_per_device_hour_2026_middle"]["lp8"], R["usd_per_device_hour_2026_middle"]["lp4"], R["usd_per_device_hour_2026_middle"]["hbm-4"]))
    for cell in (CODING, MEAS, REA, C90):
        if cell in R["cells"] and "mid" in R["cells"][cell]:
            L.append(f"### {CELL_SHORT[cell]}\n")
            L.append(table_cell(R, cell, "mid", CORE + ["lp4-n4", "lp4-t4p4"] + REFS) + "\n")
    if E8 in R["cells"] and "mid" in R["cells"][E8]:
        L.append(f"### {CELL_SHORT[E8]}, one to four chips (BF16 weights)\n")
        L.append(table_cell(R, E8, "mid", ["lp8-n1", "lp8-n2", "lp8-n4", "lp4-n1", "lp4-n2", "lp4-n4", "capacity", "b200"]) + "\n")
    L.append("## Link latency: low, middle, high and the old 5 microseconds (seed 1, $ per task at 2026 middle)\n")
    for cell in (CODING, MEAS):
        if cell in R["cells"]:
            L.append(f"### {CELL_SHORT[cell]}\n")
            L.append(link_table(R, cell, ["gd-n8", "gd-n16", "gd-n32", "lp8-n8", "lp8-n16", "lp8-n32", "lp8-t4p4", "lp4-n8", "lp4-n16", "cap-fp8", "capacity", "b200-fp8"]) + "\n")
    L.append(placement_section(R))
    L.append(all_sram_section(R))
    L.append(seeds_section(R))
    L.append(binding_section(R))
    L.append(breakeven_section(R))
    L.append("## Expectations, committed before any run (unchanged)\n")
    L.append(from_exp)
    L.append(TAIL)
    return "\n".join(L) + "\n"


def main():
    a = sys.argv[1:]
    R = build(a[0] if a else None, a[1] if len(a) > 1 else None)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(R, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(render(R))
    print("written", OUT_JSON)


if __name__ == "__main__":
    main()
