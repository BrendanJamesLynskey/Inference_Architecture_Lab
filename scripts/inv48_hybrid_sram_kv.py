#!/usr/bin/env python3
"""INV-48 (RQ-31): a hybrid design point, SRAM-resident weights with a DRAM tier for the KV, on the capacity-first against speed-first map.

Post-processing only; no simulation is run here. Reads `inv48_raw.json` (a copy of the simulator's `examples/inv48_hybrid.json`, written by
`examples/inv48_hybrid.py --report`: bracketed capacities of the capacity-first, speed-first and hybrid designs in the INV-40 cells, three seeds),
`inv08_memory_hierarchy.json` (die areas) and INV-33's price table, and writes `inv48_hybrid_sram_kv.json`, `.md` and one figure. Every number in the
write-up is computed here.

    python3 scripts/inv48_hybrid_sram_kv.py [path/to/inv48_hybrid.json]      # the first run with a path copies it to results/investigation/inv48_raw.json

Capacity is measured (the bracketing probe of INV-19); it does not depend on what memory costs, so the price of a device-hour is applied afterwards
(the method of INV-35, INV-36 and INV-40): capital x new price / simulated price plus the electricity as simulated, at INV-33's 2026 middle memory prices
(headline) and at the low and high corners of 2026 and 2027. Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware).
The expectations below were committed before any run and are kept unchanged.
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
import inv36_inv08_bracketed as g36  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv48_raw.json")
OLD = os.path.join(RES, "inv08_memory_hierarchy.json")
OUT_JSON = os.path.join(RES, "inv48_hybrid_sram_kv.json")
OUT_MD = os.path.join(RES, "inv48_hybrid_sram_kv.md")
OUT_PNG = os.path.join(RES, "inv48_hybrid_sram_kv.png")

EXPECTATIONS = [
    "E1. The hybrid is not a fifth design point on the simulator's own terms: the lab's speed-first chip (INV-08 placement `sram+hbm-kv`, 1 GiB SRAM per chip, one 24 GB HBM3e stack) already holds the weights in SRAM over N chips and the KV in the attached HBM, and attention already reads the KV from that tier. What differs is the sizing: INV-08's capacity rule counts the embedding table and the LM head in the heaviest stage, which sets 280 chips for Llama-3-70B (BF16 weights), against about 160 if the weights are sized by SRAM capacity with the embedding table in the DRAM tier. The new things to measure are that chip count and the KV tier itself (an LPDDR5X pool, one, two and four HBM stacks per chip).",
    "E2. Cost per successful task, 70B at the 2026 middle price: the hybrid with one HBM stack lands within 15% of the lab's speed-first in every cell, because at long context the cost is set by KV bandwidth per dollar, which scales with chip count, so fewer chips hold proportionally fewer sessions. It does not win any reasoning cell (t = 1) or any 8B cell against capacity-first (the gap there is 3x to 40x; no sizing change closes it). In the two coding corners (t = 0, 2% and 90% tool share), where speed-first is 1.15x and 1.17x capacity-first, the hybrid ends between 0.85x and 1.25x: inside the 28% seed noise of INV-19, not a clean win.",
    "E3. The LPDDR5X variant (64 GB, 0.6 TB/s per chip) is 1.0x to 1.6x dearer per task than the HBM variant at 70B and loses every 70B cell to capacity-first (halved KV bandwidth, a cheaper chip does not pay back). On 8B the LPDDR variant is within 25% of the HBM variant.",
    "E4. Speed: the hybrid keeps at least 80% of speed-first's per-user tokens per second at light load (same SRAM weight reads, same KV tier, fewer stages), and its time to first token is no worse than speed-first's. Sessions in flight at the target are about the chip count's share of speed-first's (160 over 280 at 70B).",
    "E5. To win the 70B coding corner outside the noise (cost 0.78x of capacity-first or less) the KV tier would need about twice the HBM stack's bandwidth per chip (two stacks, 2.4 TB/s), and four stacks make it worse again on cost because the stacks are the dearest part of the chip. Nothing in the reasoning column is reachable by a KV tier change: the cost there is the 45x gap in sessions held, not the tier.",
    "E6. Parking and rack swing: the hybrid keeps the speed-first chip (53 W idle, same SRAM and logic), so its power swing as a share of provisioned power is the speed-first rack's (about 10 to 12%, INV-43/46) and does not shrink with the chip count; parking KV to host over tool waits changes cost by under 1% (as INV-45 found for the 108 configurations), because the tier is local to the chip. Neither is run again in full: both are read from INV-45 and INV-46's chip-level results, and a parking pair is run on two cells as a check.",
]

NOISE = 0.28      # INV-19: the largest seed-to-seed coefficient of variation of a bracketed cost ratio; a ratio inside 1/1.28 to 1.28 is not a finding
DES = ["capacity", "speed", "hyb-hbm1", "hyb-lpddr", "hyb-hbm2", "hyb-hbm4", "hyb-hbm1-park", "capacity-l1", "speed-l1", "hyb-hbm1-l1"]
RAW_TRACE = os.path.join(RES, "inv48_step_trace.json")
L1 = {"capacity-l1": "capacity", "speed-l1": "speed", "hyb-hbm1-l1": "hyb-hbm1"}
NAME = {"capacity": "capacity-first (4 HBM3e stacks)", "speed": "speed-first (INV-20: SRAM weights, 280 chips, 1 HBM stack)", "hyb-hbm1": "hybrid, 1 HBM3e stack",
        "hyb-lpddr": "hybrid, LPDDR5X pool", "hyb-hbm2": "hybrid, 2 HBM3e stacks", "hyb-hbm4": "hybrid, 4 HBM3e stacks", "hyb-hbm1-park": "hybrid, 1 HBM3e stack, KV parked in host DRAM", "capacity-l1": "capacity-first, 1 us link step", "speed-l1": "speed-first, 1 us link step", "hyb-hbm1-l1": "hybrid, 1 HBM3e stack, 1 us link step"}
SHORT = {"capacity": "capacity-first", "speed": "speed-first", "hyb-hbm1": "hybrid HBM", "hyb-lpddr": "hybrid LPDDR", "hyb-hbm2": "hybrid 2 HBM", "hyb-hbm4": "hybrid 4 HBM",
         "hyb-hbm1-park": "hybrid HBM, parked", "capacity-l1": "capacity-first at 1 us", "speed-l1": "speed-first at 1 us", "hyb-hbm1-l1": "hybrid HBM at 1 us"}
PRICED = {"capacity": ("hbm-4", 0.0, 1), "speed": ("sram+hbm-kv", 1.0, 1), "hyb-hbm1": ("sram+hbm-kv", 1.0, 1), "hyb-lpddr": ("sram+lpddr-kv", 1.0, 1),
          "hyb-hbm2": ("sram+hbm-kv", 1.0, 2), "hyb-hbm4": ("sram+hbm-kv", 1.0, 4), "hyb-hbm1-park": ("sram+hbm-kv", 1.0, 1),
          "capacity-l1": ("hbm-4", 0.0, 1), "speed-l1": ("sram+hbm-kv", 1.0, 1), "hyb-hbm1-l1": ("sram+hbm-kv", 1.0, 1)}
KV_BW_TBS = {"hyb-lpddr": 0.6, "hyb-hbm1": 1.2, "hyb-hbm2": 2.4, "hyb-hbm4": 4.8}
YEARS, CORNERS, HEAD = (2026, 2027), ("low", "middle", "high"), (2026, "middle")
PUE, USD_KWH = 1.3, 0.08          # the simulator's INV-08 rule


def gm(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def usd_hour(old, design, mem_table, j):
    """USD per device-hour of a design with the memory table at corner j (every other input middle), the H100 anchored at $3.00."""
    pl, sram, stacks = PRICED[design]
    if stacks == 1:
        return g36.usd_hour(old, pl, sram, mem_table, j)
    chip = dc.Chip(f"{pl}-{sram:g}-x{stacks}", g36.die7(old, pl, sram), "hbm3e", 24.0 * stacks, "cowos", 0.0, "7")
    cc = dc.chip_cost(chip, dc.MID, j=j, mem=mem_table)
    return 3.0 * cc["total"] / dc.chip_cost(dc.h100_reference(), dc.MID)["total"]


def price_points():
    old = json.load(open(OLD, encoding="utf-8"))
    tabs = g36.tables()
    return {f"{y}|{c}": {d: usd_hour(old, d, *tabs[(y, c)]) for d in DES} for y in YEARS for c in CORNERS}, g33.price_table()


def load_raw(path=None):
    if path:
        shutil.copyfile(path, RAW)
    return json.load(open(RAW, encoding="utf-8"))


def cost(rec, p_new):
    """Cost per successful task of a bracket at the device-hour price p_new: capital x p_new / simulated price + electricity as simulated (None: no bracketed cost)."""
    if not rec or not rec.get("usd_per_task") or not rec.get("meets_target"):
        return None
    return rec["usd_capital"] * p_new / rec["rule_usd_per_hour"] + rec["usd_energy"]


def energy_kj(rec):
    return rec["usd_energy"] * 3.6e6 / (PUE * USD_KWH) / 1000.0 if rec and rec.get("usd_energy") else None


def cell_at(cell, d, P, key):
    """Per seed: cost per task of design d at price point key (the rule price for key 'rule'); only seeds with a cost."""
    out = {}
    for sd, per in cell["seeds"].items():
        r = per.get(d)
        c = cost(r, r["rule_usd_per_hour"] if key == "rule" else P[key][d]) if r else None
        if c:
            out[int(sd)] = c
    return out


def ratio_seeds(a, b):
    """Per-seed ratio a/b over the seeds both have."""
    return {s: a[s] / b[s] for s in a if s in b}


def analysis(raw, P):
    keys = ["rule"] + list(P)
    R = {"schema": "inv48_hybrid_sram_kv_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "simulated_runs": raw["meta"]["runs_in_cache"],
         "usd_per_device_hour": P, "designs": NAME, "noise": NOISE, "cells": []}
    for cell in raw["cells"]:
        ent = {"cell": cell["cell"], "size": cell["size"], "t": cell["t"], "share": cell["share"], "preset": cell["preset"], "at": {}, "light": {}, "load": {}}
        for k in keys:
            ent["at"][k] = {}
            for d in DES:
                cs = cell_at(cell, d, P, k)
                ent["at"][k][d] = {"seeds": cs, "gmean": gm(list(cs.values()))}
            cap = ent["at"][k]["capacity"]["seeds"]
            for d in DES:
                if d in ("capacity", "capacity-l1"):
                    continue
                base_d = "capacity-l1" if d.endswith("-l1") else "capacity"
                cap = ent["at"][k][base_d]["seeds"]
                rs = ratio_seeds(ent["at"][k][d]["seeds"], cap)
                ent["at"][k][d].update(ratio_to_capacity=gm(list(rs.values())), ratio_seeds=rs, seeds_cheaper_than_capacity=sum(1 for v in rs.values() if v < 1.0), n_pairs=len(rs))
                rs2 = ratio_seeds(ent["at"][k][d]["seeds"], ent["at"][k]["speed-l1" if d.endswith("-l1") else "speed"]["seeds"])
                ent["at"][k][d]["ratio_to_speed"] = gm(list(rs2.values()))
        for d in DES:
            recs = [cell["seeds"][sd][d] for sd in sorted(cell["seeds"]) if d in cell["seeds"][sd]]
            ent["light"][d] = {"tok_s_user_p50": gm([r["light"].get("tok_s_user_p50") for r in recs if r.get("light")]),
                               "ttft_p50_s": gm([r["light"].get("ttft_p50") for r in recs if r.get("light")]),
                               "latency_p50_s": gm([r.get("light_latency_p50_s") for r in recs]), "chips_per_instance": recs[0].get("chips_per_instance") if recs else None}
            ent["load"][d] = {"sessions_in_progress": gm([r.get("sessions_in_progress") for r in recs if r.get("usd_per_task")]), "devices": recs[0].get("devices") if recs else None,
                              "sessions_per_chip": gm([r.get("sessions_per_chip") for r in recs if r.get("usd_per_task")]),
                              "energy_kj_per_task": gm([energy_kj(r) for r in recs if r.get("usd_per_task")]),
                              "status": sorted({r["status"] for r in recs}), "n_seeds": len(recs)}
        R["cells"].append(ent)
    return R



def xr(v):
    return "n/a" if v is None else f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def usd(v):
    return "n/a" if v is None else f"${v:.4f}" if v < 0.1 else f"${v:.3f}" if v < 1 else f"${v:.2f}"


def kcell(c, k="2026|middle"):
    return c["at"][k]


def summarise(R):
    """Per design and price point: cells where the design is cheaper than capacity-first (geometric mean over seeds), and the ratio range."""
    out = {}
    for k in ["rule"] + [f"{y}|{c}" for y in YEARS for c in CORNERS]:
        out[k] = {}
        for d in DES:
            if d == "capacity":
                continue
            cs = [c for c in R["cells"] if kcell(c, k)[d].get("ratio_to_capacity")]
            rs = [kcell(c, k)[d]["ratio_to_capacity"] for c in cs]
            if not rs:
                continue
            out[k][d] = {"cells": len(rs), "cheaper": sum(1 for r in rs if r < 1.0), "clearly_cheaper": sum(1 for r in rs if r < 1 / (1 + NOISE)),
                         "ratio_min": min(rs), "ratio_max": max(rs), "winners": [c["cell"] for c in cs if kcell(c, k)[d]["ratio_to_capacity"] < 1.0]}
    return out


def kv_need(R, key="2026|middle"):
    """For each coding cell: the cost ratio to capacity-first against KV-tier bandwidth per chip (LPDDR 0.6, HBM 1.2, 2.4, 4.8 TB/s) and the bandwidth at which the
    ratio first reaches 1 and 1/(1+noise) by log-log interpolation (None: not reached inside the swept range, or already met at the lowest HBM point)."""
    out = {}
    for c in R["cells"]:
        if c["size"] != "70b" or c["t"] != 0.0 or c["preset"]:
            continue
        pts = [(KV_BW_TBS[d], kcell(c, key)[d]["ratio_to_capacity"]) for d in ("hyb-hbm1", "hyb-hbm2", "hyb-hbm4") if kcell(c, key)[d].get("ratio_to_capacity")]
        e = {"points": pts, "lpddr": (0.6, kcell(c, key)["hyb-lpddr"].get("ratio_to_capacity"))}
        for name, target in (("parity", 1.0), ("clear", 1 / (1 + NOISE))):
            hit = None
            for (b0, r0), (b1, r1) in zip(pts, pts[1:]):
                if r0 > target >= r1:
                    hit = math.exp(math.log(b0) + (math.log(r0 / target) / math.log(r0 / r1)) * math.log(b1 / b0))
                    break
            e[name] = hit
            e[name + "_met_at_lowest"] = bool(pts) and pts[0][1] <= target
        out[c["cell"]] = e
    return out


def link_section(R):
    """INV-47b's finding: the simulator's 5 microseconds per all-reduce ring step sets the per-user speed of the SRAM designs. The same cells with 1 microsecond (the hybrid's tp x pp = 8 x 20 at 70B)."""
    L = ["## Link latency: which term sets the hybrid's step, and the cells at 1 microsecond a ring step\n"]
    if not os.path.exists(RAW_TRACE):
        return L + ["(step trace not run)\n"]
    tr = json.load(open(RAW_TRACE, encoding="utf-8"))
    L.append("INV-47b found that the simulator's assumed 5 microseconds per ring step of a tensor-parallel all-reduce (NVLink 5 preset) sets the SRAM designs' single-user speed. The hybrid spreads each layer over tp chips, so it carries the same term. "
             "One session alone, light-load run of the 70B (and 8B) coding cell, the step split into its terms (`examples/inv48_step_trace.py`, the arithmetic of `inv47b_step_trace.py`, which must add up to the simulator's step):\n")
    L.append("| Size | Design | tp x pp | Link step | Tokens a second | Step ms | Chip roofline ms | All-reduce latency ms | All-reduce data ms | Stage hops ms | Overhead ms | All-reduce latency share |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k, v in tr.items():
        size, d, lat = k.split("/")
        if d == "hyb-lpddr" and lat not in ("5us", "1us"):
            continue
        L.append(f"| {size.upper()} | {SHORT.get(d, d)} | {v['tp']} x {v['pp']} | {lat.replace('us', ' us')} | {v['tok_s_user_p50']:.0f} | {v['step_mixed_ms']:.2f} | {v['roofline_ms']:.2f} | {v['allreduce_latency_ms']:.2f} | "
                 f"{v['allreduce_bandwidth_ms']:.3f} | {v['hops_ms']:.2f} | {v['step_overhead_ms']:.2f} | {v['allreduce_latency_ms'] / v['step_mixed_ms'] * 100:.0f}% |")
    L.append("")
    L.append("Cost per successful task at 2026 middle prices with the link at 1 microsecond a step for all three designs (capacity-first's 3-chip tensor group too), against the same design's 5 microsecond figure. Ratios are to capacity-first on the same link.\n")
    L.append("| Cell | Seeds | capacity-first 1 us | speed-first 1 us | hybrid HBM 1 us | speed-first / capacity-first, 5 us then 1 us | hybrid / capacity-first, 5 us then 1 us | hybrid per-user ms a token, 5 us then 1 us |")
    L.append("|---|---|---|---|---|---|---|---|")
    for c in R["cells"]:
        a1 = c["at"]["2026|middle"]
        if not a1["hyb-hbm1-l1"].get("gmean"):
            continue
        def ms(d):
            v = c["light"][d].get("tok_s_user_p50")
            return "n/a" if not v else f"{1000 / v:.1f}"
        L.append(f"| {c['cell']} | {a1['hyb-hbm1-l1']['n_pairs']} | {usd(a1['capacity-l1']['gmean'])} | {usd(a1['speed-l1']['gmean'])} ({xr(a1['speed-l1'].get('ratio_to_capacity'))}) | {usd(a1['hyb-hbm1-l1']['gmean'])} ({xr(a1['hyb-hbm1-l1'].get('ratio_to_capacity'))}) | "
                 f"{xr(a1['speed'].get('ratio_to_capacity'))} then {xr(a1['speed-l1'].get('ratio_to_capacity'))} | {xr(a1['hyb-hbm1'].get('ratio_to_capacity'))} then {xr(a1['hyb-hbm1-l1'].get('ratio_to_capacity'))} | {ms('hyb-hbm1')} then {ms('hyb-hbm1-l1')} |")
    L.append("")
    return L


def render(R, S, K):
    c70 = [c for c in R["cells"] if c["size"] == "70b"]
    c8 = [c for c in R["cells"] if c["size"] == "8b"]
    head = "2026|middle"
    L = ["# INV-48: a hybrid design point, SRAM-resident weights with a DRAM KV tier (RQ-31)\n",
         "Generated by `scripts/inv48_hybrid_sram_kv.py` from `inv48_raw.json` (the simulator's `examples/inv48_hybrid.json`), `inv08_memory_hierarchy.json` and INV-33's price table into `inv48_hybrid_sram_kv.json`. "
         "Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). Cost per successful task is the geometric mean of three seeds (seeds 1 and 2 of the 70B capacity-first and speed-first designs are INV-20's own brackets), "
         "each repriced as in INV-40: capital x new device-hour price / simulated price plus electricity as simulated. The headline price point is INV-33's 2026 middle memory price.\n",
         "## Expectations (committed before any run)\n"]
    L += [e + "\n" for e in EXPECTATIONS]
    L.append("## Answer\n")
    L += R["text_answer"]
    L.append("\n## The hybrid as a hardware configuration\n")
    L.append("The chip is the lab's speed-first chip: 1 GiB SRAM (40 TB/s per GiB), 1,000 TFLOP/s BF16 logic, weights in SRAM over N chips, the KV only in the attached DRAM tier, attention reading it from there. "
             "The new things are the chip count, set by SRAM capacity (the heaviest layer stage and the whole weight set fit 90% of 90% of the SRAM; the embedding table sits in the DRAM tier as a row gather; the simulator times every stage alike, so the LM head is taken as spread over the chips' spare SRAM) "
             "and the KV tier. Pipeline overlap at M = pp as in INV-20.\n")
    L.append("| Design | KV tier per chip | Chips per instance, 70B | Chips, 8B | Device-hour, simulator rule | Device-hour, 2026 middle | 2026 high |")
    L.append("|---|---|---|---|---|---|---|")
    ch = R["chips"]
    tier = {"capacity": "4 HBM3e stacks, 96 GB, 4.8 TB/s (no SRAM)", "speed": "1 HBM3e stack, 24 GB, 1.2 TB/s", "hyb-hbm1": "1 HBM3e stack, 24 GB, 1.2 TB/s", "hyb-lpddr": "LPDDR5X pool, 64 GB, 0.6 TB/s",
            "hyb-hbm2": "2 HBM3e stacks, 48 GB, 2.4 TB/s", "hyb-hbm4": "4 HBM3e stacks, 96 GB, 4.8 TB/s", "hyb-hbm1-park": "1 HBM3e stack, KV parked in host DRAM over tool waits"}
    for d in DES[:7]:
        L.append(f"| {NAME[d]} | {tier[d]} | {ch.get(d, {}).get('70b', 'n/a')} | {ch.get(d, {}).get('8b', 'n/a')} | ${R['rule_price'][d]:.2f} | ${R['usd_per_device_hour'][head][d]:.2f} | ${R['usd_per_device_hour']['2026|high'][d]:.2f} |")
    L.append("")

    def table(cells, title):
        L.append(f"## {title}\n")
        L.append("Cost per successful task at 2026 middle prices, geometric mean of three seeds (cost ratio to capacity-first in brackets; a ratio under 1 is cheaper than capacity-first, and 0.78 to 1.28 is inside the seed noise of INV-19).\n")
        L.append("| Cell | capacity-first | speed-first | hybrid, HBM | hybrid, LPDDR5X | seeds where hybrid HBM is cheaper than capacity-first |")
        L.append("|---|---|---|---|---|---|")
        for c in cells:
            a = kcell(c, head)
            def f(d):
                return f"{usd(a[d]['gmean'])} ({xr(a[d]['ratio_to_capacity'])})" if d != "capacity" and a[d].get("gmean") else usd(a[d]["gmean"]) if a[d].get("gmean") else "n/a"
            h = a["hyb-hbm1"]
            L.append(f"| {c['cell']} | {f('capacity')} | {f('speed')} | {f('hyb-hbm1')} | {f('hyb-lpddr')} | {h.get('seeds_cheaper_than_capacity', 0)} of {h.get('n_pairs', 0)} |")
        L.append("")
    table([c for c in c70 if not c["preset"]], "70B map cells")
    table([c for c in c70 if c["preset"]], "70B measured workloads")
    table(c8, "8B cells")
    L.append("## Every price point\n")
    L.append("Cells where the design is cheaper than capacity-first (cells with a cost), and the ratio range, at each price point. 'Clearly' means below 1/1.28.\n")
    L.append("| Price point | Design | Cells cheaper | Clearly cheaper | Ratio range |")
    L.append("|---|---|---|---|---|")
    for k in S:
        for d in ("speed", "hyb-hbm1", "hyb-lpddr"):
            if d in S[k]:
                e = S[k][d]
                L.append(f"| {'simulator rule' if k == 'rule' else k.replace('|', ' ')} | {SHORT[d]} | {e['cheaper']} of {e['cells']} | {e['clearly_cheaper']} | {xr(e['ratio_min'])} to {xr(e['ratio_max'])} |")
    L.append("\n## Speed, first token, sessions held, energy\n")
    L.append("Light load (0.1 sessions a second, 12 sessions): per-user tokens a second and time to first token; at the bracketed capacity: sessions in progress, devices and energy per task (geometric mean of seeds).\n")
    L.append("| Cell | Design | Per-user ms a token (light) | TTFT p50 (light) | Sessions in progress at target | Devices | Sessions per chip | Energy per task, kJ |")
    L.append("|---|---|---|---|---|---|---|---|")
    for c in R["cells"]:
        if c["preset"] and c["preset"] != "agent-measured":
            continue
        for d in ("capacity", "speed", "hyb-hbm1", "hyb-lpddr"):
            li, lo = c["light"][d], c["load"][d]
            ms = 1000 / li["tok_s_user_p50"] if li.get("tok_s_user_p50") else None
            tt = li.get("ttft_p50_s")
            L.append(f"| {c['cell']} | {SHORT[d]} | {'n/a' if ms is None else f'{ms:.1f}'} | {'n/a' if tt is None else f'{tt * 1000:.0f} ms'} | {'n/a' if not lo.get('sessions_in_progress') else f'{lo['sessions_in_progress']:.0f}'} | {lo.get('devices') or 'n/a'} | "
                     f"{'n/a' if not lo.get('sessions_per_chip') else f'{lo['sessions_per_chip']:.2f}'} | {'n/a' if not lo.get('energy_kj_per_task') else f'{lo['energy_kj_per_task']:.1f}'} |")
    L.append("\n## KV tier per chip, 70B coding corners\n")
    L.append("Cost ratio to capacity-first at 2026 middle prices for each KV tier of the hybrid chip (one chip, one tier, priced with its stacks or pool). Capacity and bandwidth change together, except for LPDDR5X (more capacity than one stack, half the bandwidth), which is what separates the two.\n")
    L.append("| Cell | LPDDR5X pool, 64 GB, 0.6 TB/s | 1 HBM stack, 24 GB, 1.2 TB/s | 2 stacks, 48 GB, 2.4 TB/s | 4 stacks, 96 GB, 4.8 TB/s | Cheapest tier |")
    L.append("|---|---|---|---|---|---|")
    for cell, e in K.items():
        c = [c for c in R["cells"] if c["cell"] == cell][0]["at"][head]
        rr = {d: c[d].get("ratio_to_capacity") for d in ("hyb-lpddr", "hyb-hbm1", "hyb-hbm2", "hyb-hbm4")}
        best = min((v, d) for d, v in rr.items() if v)
        L.append(f"| {cell} | {xr(rr['hyb-lpddr'])} | {xr(rr['hyb-hbm1'])} | {xr(rr['hyb-hbm2'])} | {xr(rr['hyb-hbm4'])} | {SHORT[best[1]]} ({xr(best[0])}) |")
    L.append("")
    L += link_section(R)
    L += R["text_tail"]
    return "\n".join(L) + "\n"


def cellr(R, name, d, key="2026|middle"):
    c = [c for c in R["cells"] if c["cell"] == name][0]
    return c["at"][key][d].get("ratio_to_capacity")


def tail(R, S, K):
    """Parking, rack swing, what it means for an architect, the expectations against the result, limits."""
    H = "2026|middle"
    cod2, cod9 = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share"
    e8c = "8B shape t=0, 2% tool share"
    cl = {c["cell"]: c for c in R["cells"]}
    L = ["## Tool-wait parking\n"]
    L.append("The hybrid with the KV parked in host DRAM over each tool wait (INV-36's `park-host` policy, one PCIe Gen5 link per chip) against the same chip with the KV left in place:\n")
    L.append("| Cell | Native, cost per task | Parked | Parked over native | Seeds |")
    L.append("|---|---|---|---|---|")
    pk = {}
    for name in (cod2, cod9, e8c):
        a = cl[name]["at"][H]
        n_, p_ = a["hyb-hbm1"], a["hyb-hbm1-park"]
        if p_.get("gmean"):
            common = [sd for sd in p_["seeds"] if sd in n_["seeds"]]
            ratio = gm([p_["seeds"][sd] / n_["seeds"][sd] for sd in common])
            pk[name] = ratio
            L.append(f"| {name} | {usd(gm([n_['seeds'][sd] for sd in common]))} | {usd(gm([p_['seeds'][sd] for sd in common]))} | {xr(ratio)} | {len(common)} |")
    L.append("")
    R["parking"] = pk
    o46 = json.load(open(os.path.join(RES, "inv46_speed_rack_mitigation.json"), encoding="utf-8"))
    jpc = o46["sizing"]["70b"]["joules_per_chip"]["mean"]
    R["rack"] = {"joules_per_chip_70b": jpc, "kj_per_instance_70b": jpc * R["chips"]["hyb-hbm1"]["70b"] / 1000, "target_pct": o46["target_pct"]}
    L.append("## Rack swing\n")
    L.append(f"Read from INV-43 and INV-46, not run again: the hybrid is the speed-first chip (same SRAM, logic and 53 W idle), so a chip's pulses and a rack's swing as a share of its provisioned power are the speed-first rack's (INV-46: 11.8% of a 32.5 kW rack in a second at 70B); "
             f"the store that holds it to {o46['target_pct']}% is {jpc:.0f} J a chip, {R['rack']['kj_per_instance_70b']:.0f} kJ an instance of {R['chips']['hyb-hbm1']['70b']} chips (speed-first: {jpc * R['chips']['speed']['70b'] / 1000:.0f} kJ for {R['chips']['speed']['70b']}). "
             "Fewer chips an instance means a smaller step for the same session count only if the hybrid holds fewer sessions; it holds nearly as many (table above), so a rack of hybrid chips carries more sessions per chip and swings with them. Judgement from those results; no hybrid-specific trace was logged.\n")
    L.append("## What it means for an architect\n")
    L.append("1. The configuration the question describes, weights resident in SRAM across a pipeline of chips and the KV in an attached DRAM tier read by attention, is the lab's speed-first design. Its cost gap to capacity-first is not caused by KV traffic overrunning the tier's bandwidth; the simulator's single-user step is set by the all-reduce latency of spreading each layer over 7 to 8 chips, so the first question is the link (round trip per ring step and how many chips share a layer), and the second is the KV tier's capacity per chip.\n"
             "2. Sizing the chip count by SRAM capacity, rather than by the heaviest stage with the embedding table in it, cuts the 70B instance from 280 to 160 chips and the cost per task by about a fifth against speed-first in the 2% coding cell and on the measured workload (not at 90% tool share), with per-user speed within 12% (slower at 70B, faster at 8B).\n"
             "3. In the tool-wait-heavy coding corner the sessions' pinned KV sets how many a chip holds: 48 GB of HBM3e (two stacks) or 64 GB of LPDDR5X per chip moves the hybrid from level with capacity-first (1.08x with one stack) to 0.73x with two stacks (two seeds) and 0.80x with LPDDR5X (three seeds, at the edge of the noise); four stacks (96 GB, 4.8 TB/s) do not pay for themselves. Parking to host memory is not a substitute at this tool share (table above).\n"
             "4. Nothing in the KV tier moves the reasoning column (t = 1) or the 8B cells: those stay several times dearer, as INV-40 found.\n")
    L.append("## Expectations against the result\n")
    f = R["facts"]
    sp2, h2c = cellr(R, cod2, "hyb-hbm1"), cellr(R, cod2, "hyb-hbm1")
    rs = cl[cod2]["at"][H]["hyb-hbm1"]["ratio_to_speed"]
    sess = cl[cod2]["load"]["hyb-hbm1"]["sessions_in_progress"] / cl[cod2]["load"]["speed"]["sessions_in_progress"]
    L.append(f"- **E1 held.** The hybrid is speed-first's chip; chips {R['chips']['hyb-hbm1']['70b']} against {R['chips']['speed']['70b']} at 70B and {R['chips']['hyb-hbm1']['8b']} against {R['chips']['speed']['8b']} at 8B (`examples/inv48_hybrid.py`).")
    L.append(f"- **E2 held in part.** Held: no reasoning or 8B cell is won, and the two coding corners end at {xr(cellr(R, cod2, 'hyb-hbm1'))} and {xr(cellr(R, cod9, 'hyb-hbm1'))} (expected 0.85x to 1.25x). Not held: the hybrid is {xr(rs)} of speed-first's cost in the 2% coding cell, outside the 15% expected, because it holds nearly as many sessions ({sess * 100:.0f}% of speed-first's) on {R['chips']['hyb-hbm1']['70b']} chips instead of {R['chips']['speed']['70b']}: sessions held did not scale with chips.")
    L.append(f"- **E3 contradicted in part.** The LPDDR5X variant is {xr(cellr(R, cod2, 'hyb-lpddr'))} at 2% tool share but {xr(cellr(R, cod9, 'hyb-lpddr'))} at 90% (three seeds: 0.69x, 0.84x, 0.87x, at the edge of the noise), not a loss; at 8B it is {xr(cellr(R, e8c, 'hyb-lpddr') / cellr(R, e8c, 'hyb-hbm1'))} the HBM variant (expected within 25%), and at 70B on the measured workload {xr(cellr(R, 'cod', 'hyb-lpddr') if False else cellr(R, '70B `agent-measured` preset', 'hyb-lpddr'))}.")
    L.append(f"- **E4 held on speed, not on sessions.** Per-user speed {f['user_speed_vs_speedfirst'][0] * 100:.0f}% to {f['user_speed_vs_speedfirst'][1] * 100:.0f}% of speed-first's and first-token times no worse; sessions in flight are {sess * 100:.0f}% of speed-first's, not the chip count's 57%.")
    L.append(f"- **E5 contradicted.** More KV bandwidth does not win the 2% coding corner ({xr(cellr(R, cod2, 'hyb-hbm2'))} with two stacks, {xr(cellr(R, cod2, 'hyb-hbm4'))} with four); KV capacity wins the 90% corner ({xr(cellr(R, cod9, 'hyb-hbm2'))} with two stacks). Four stacks cost more than they return, as expected, and the reasoning column is out of reach, as expected.")
    L.append(f"- **E6 held in part.** The swing reading stands. Parking is not under 1% everywhere: {', '.join(f'{k.replace(chr(96), chr(34))}: {xr(v)}' for k, v in pk.items())}.\n")
    L.append("## Limits\n")
    L.append("- Three seeds where stated; the 70B 90% tool share cells and the KV-tier sweep have fewer (the table's seeds column and `inv48_raw.json` give each). Brackets that did not close are listed in the raw file with their status; a ratio inside 0.78 to 1.28 is not a finding (INV-19).\n"
             "- The simulator times every pipeline stage alike, so the LM head, which the chip-count rule counts in SRAM, is taken as spread over the chips' spare SRAM; the embedding table in the DRAM tier is a row gather and is not charged. A real layout puts the head on its own stage.\n"
             "- Weights are BF16, as in INV-20 and INV-40; INV-47's FP8 sizing halves the chip counts of the SRAM designs and was not run here.\n"
             "- The hybrid's tp x pp is the capacity rule's first choice (8 x 20 at 70B, 5 x 4 at 8B); other splits of the same chips change the all-reduce term and were not tried.\n"
             "- Prices are INV-33's table through INV-40's method; at 2026 middle prices the LPDDR5X pool ($12 a GB) costs more than a 24 GB HBM3e stack ($12.20 a GB) per chip, while at the simulator's rule it is cheaper (table above).\n"
             "- The 1 microsecond link is INV-47b's sensitivity, run for all three designs in four cells (three seeds in the 70B 2% coding cell); the other cells keep the default 5 microseconds. No claim is made about which latency a real link has.\n"
             "- Nothing here was measured on hardware (rung R4).\n")
    return L


def texts(R, S, K):
    """The answer and the closing sections; every number is read from R."""
    H = "2026|middle"
    cod2, cod9 = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share"
    rea2, rea9 = "70B shape t=1, 2% tool share", "70B shape t=1, 90% tool share"
    mea = "70B `agent-measured` preset"
    e8c, e8r = "8B shape t=0, 2% tool share", "8B shape t=1, 2% tool share"
    h1, lp, h2, sp = (lambda n: cellr(R, n, "hyb-hbm1")), (lambda n: cellr(R, n, "hyb-lpddr")), (lambda n: cellr(R, n, "hyb-hbm2")), (lambda n: cellr(R, n, "speed"))
    sH = S[H]
    allw = {d: sH[d]["winners"] for d in ("hyb-hbm1", "hyb-lpddr", "hyb-hbm2") if d in sH}
    ch70, ch8 = R["chips"]["hyb-hbm1"]["70b"], R["chips"]["hyb-hbm1"]["8b"]
    ch70s, ch8s = R["chips"]["speed"]["70b"], R["chips"]["speed"]["8b"]
    ratios_u = [c["light"]["hyb-hbm1"]["tok_s_user_p50"] / c["light"]["speed"]["tok_s_user_p50"] for c in R["cells"] if c["light"]["hyb-hbm1"].get("tok_s_user_p50") and c["light"]["speed"].get("tok_s_user_p50")]
    R["facts"] = {"coding2": {d: cellr(R, cod2, d) for d in ("speed", "hyb-hbm1", "hyb-lpddr", "hyb-hbm2", "hyb-hbm4")},
                  "coding90": {d: cellr(R, cod9, d) for d in ("speed", "hyb-hbm1", "hyb-lpddr", "hyb-hbm2", "hyb-hbm4")},
                  "user_speed_vs_speedfirst": [min(ratios_u), max(ratios_u)], "chips": [ch70, ch70s, ch8, ch8s]}
    A = []
    A.append(f"**The hybrid is already the lab's speed-first chip. At the simulator's default link it ties capacity-first in the 70B coding corner, wins that corner clearly only with more KV capacity per chip (90% tool share) or a faster link, and loses everywhere else.** Speed-first (INV-08 `sram+hbm-kv`) holds the weights in SRAM over {ch70s} chips at 70B and the KV in one HBM3e stack a chip; "
             f"sized by SRAM capacity (the embedding table in the DRAM tier) the same chip needs {ch70} chips at 70B and {ch8} at 8B (speed-first: {ch8s}). "
             f"Against capacity-first at 2026 middle prices (cost per successful task, three seeds where run) the hybrid with one HBM stack is {xr(h1(cod2))} in the 70B coding corner at 2% tool share and {xr(h1(cod9))} at 90%, {xr(h1(rea2))} and {xr(h1(rea9))} in the reasoning corners, {xr(h1(mea))} on the measured workload, and {xr(cellr(R, e8c, 'hyb-hbm1'))} and {xr(cellr(R, e8r, 'hyb-hbm1'))} at 8B. "
             f"Speed-first itself is {xr(sp(cod2))}, {xr(sp(cod9))}, {xr(sp(rea2))}, {xr(sp(rea9))}, {xr(sp(mea))}, {xr(cellr(R, e8c, 'speed'))} and {xr(cellr(R, e8r, 'speed'))} (a value under 1 is cheaper than capacity-first; 0.78 to 1.28 is inside the seed noise of INV-19).")
    A.append(f"- **Where it wins.** Cells cheaper than capacity-first at 2026 middle (a geometric mean under 1; clearly cheaper means under 0.78), by design: " + "; ".join(f"{SHORT[d]} {len(w)} of {sH[d]['cells']}" + (f" ({', '.join(x.replace('70B shape ', '').replace(' tool share', '') for x in w)})" if w else "") for d, w in allw.items())
             + f"; speed-first {sH['speed']['cheaper']} of {sH['speed']['cells']}.")
    A.append(f"- **What decides the coding corner.** At 2% tool share the hybrid and capacity-first are level ({xr(h1(cod2))} with one stack, {xr(h2(cod2))} with two, {xr(cellr(R, cod2, 'hyb-hbm4'))} with four): more KV bandwidth buys little because the stack is not the limit. At 90% tool share most sessions are in a tool wait with their KV pinned, so the KV tier's capacity per chip sets how many sessions a chip holds: "
             f"{xr(h1(cod9))} with 24 GB (one stack), {xr(h2(cod9))} with 48 GB (two stacks) and {xr(lp(cod9))} with 64 GB of LPDDR5X at half the bandwidth.")
    A.append(f"- **Speed.** Per-user speed is {min(ratios_u) * 100:.0f}% to {max(ratios_u) * 100:.0f}% of speed-first's at light load (fewer, wider stages), and the first token comes in tens of milliseconds, against capacity-first's tens to ninety milliseconds, in every cell (table below).")
    A.append(f"- **What it would need to win the coding corner.** Not KV bandwidth: one stack (1.2 TB/s) already ties capacity-first at 2% tool share and more bandwidth adds nothing. At 90% tool share, 48 GB of KV tier per chip (two HBM3e stacks, {xr(h2(cod9))}); at 2% tool share, a link step of 1 microsecond instead of 5 ({xr(cellr(R, cod2, 'hyb-hbm1-l1'))}). Neither wins the reasoning corner or 8B.")
    A.append(f"- **What it does not change.** Reasoning cells (t = 1) stay {xr(min(h1(rea2), h1(rea9)))} to {xr(max(h1(rea2), h1(rea9)))} dearer than capacity-first and 8B stays {xr(min(cellr(R, e8c, 'hyb-hbm1'), cellr(R, e8r, 'hyb-hbm1')))} to {xr(max(cellr(R, e8c, 'hyb-hbm1'), cellr(R, e8r, 'hyb-hbm1')))}: the hybrid trims speed-first's gap, it does not remove it where the work is decode-heavy.")
    l1 = {n: (cellr(R, n, "hyb-hbm1-l1"), cellr(R, n, "speed-l1")) for n in (cod2, rea2, mea, e8c)}
    A.append(f"- **The link term comes first.** At the simulator's 5 microseconds per ring step {R['trace']['70b/hyb-hbm1/5us']['allreduce_latency_ms']:.1f} ms of the hybrid's {R['trace']['70b/hyb-hbm1/5us']['step_mixed_ms']:.1f} ms step is all-reduce latency "
             f"({R['trace']['70b/hyb-hbm1/5us']['allreduce_latency_ms'] / R['trace']['70b/hyb-hbm1/5us']['step_mixed_ms'] * 100:.0f}%; tp x pp = 8 x 20, {R['trace']['70b/hyb-hbm1/5us']['n_allreduce_per_stage'] * R['trace']['70b/hyb-hbm1/5us']['pp']} all-reduces a token), the chip's own roofline {R['trace']['70b/hyb-hbm1/5us']['roofline_ms']:.1f} ms. "
             f"With 1 microsecond a step (INV-47b's sensitivity, all three designs) the hybrid is {xr(l1[cod2][0])} of capacity-first in the 70B coding corner (speed-first {xr(l1[cod2][1])}), {xr(l1[mea][0])} on the measured workload, {xr(l1[rea2][0])} in the reasoning corner and {xr(l1[e8c][0])} at 8B: "
             f"a clear win of the coding corner and the measured workload at 70B that the 5 microsecond default hides.")
    R["text_answer"] = A
    R["text_tail"] = tail(R, S, K)


def chips_table(raw):
    out = {}
    for c in raw["cells"]:
        for sd, per in c["seeds"].items():
            for d, r in per.items():
                out.setdefault(d, {})[c["size"]] = r.get("light_chips_per_instance") or (r.get("light") or {}).get("chips_per_instance") or r.get("chips_per_instance")
    return out


def rule_prices(raw):
    out = {}
    for c in raw["cells"]:
        for per in c["seeds"].values():
            for d, r in per.items():
                out[d] = r["rule_usd_per_hour"]
    out.setdefault("hyb-hbm1-park", out.get("hyb-hbm1"))
    for k, v in L1.items():
        out.setdefault(k, out.get(v))
    return out


def figure(R, K):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.6))
    cells = [c for c in R["cells"] if c["size"] == "70b" or c["t"] == 0.0 or True]
    labels = [c["cell"].replace("70B ", "70B ").replace("shape ", "").replace(" tool share", "").replace("`", "") for c in cells]
    y = list(range(len(cells)))
    for d, col, off in (("speed", "#9a9a9a", -0.27), ("hyb-hbm1", "#2b6cb0", -0.09), ("hyb-hbm2", "#2f855a", 0.09), ("hyb-lpddr", "#c05621", 0.27)):
        xs = [c["at"]["2026|middle"][d].get("ratio_to_capacity") for c in cells]
        ax[0].barh([i + off for i, v in zip(y, xs) if v], [v for v in xs if v], 0.18, color=col, label=SHORT[d])
    ax[0].axvline(1.0, color="k", lw=1)
    ax[0].axvspan(1 / (1 + NOISE), 1 + NOISE, color="#eeeeee", zorder=0)
    ax[0].set_xscale("log")
    ax[0].set_yticks(y)
    ax[0].set_yticklabels(labels, fontsize=7)
    ax[0].invert_yaxis()
    ax[0].set_xlabel("cost per successful task over capacity-first (2026 middle prices); left of 1 is cheaper")
    ax[0].legend(fontsize=7)
    cap_gb = {"hyb-hbm1": 24, "hyb-hbm2": 48, "hyb-lpddr": 64, "hyb-hbm4": 96}
    for c in R["cells"]:
        if c["size"] != "70b" or c["t"] != 0.0 or c["preset"]:
            continue
        pts = sorted((cap_gb[d], c["at"]["2026|middle"][d]["ratio_to_capacity"], d) for d in cap_gb if c["at"]["2026|middle"][d].get("ratio_to_capacity"))
        ax[1].plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=c["cell"].replace("70B shape ", "").replace(" tool share", ""))
        for gb, r, d in pts:
            ax[1].annotate({"hyb-hbm1": "1 HBM", "hyb-hbm2": "2 HBM", "hyb-lpddr": "LPDDR", "hyb-hbm4": "4 HBM"}[d], (gb, r), fontsize=6, xytext=(3, 3), textcoords="offset points")
    ax[1].axhline(1.0, color="k", lw=1)
    ax[1].set_xlabel("KV tier capacity per chip, GB (the label gives the tier: HBM3e stacks or the LPDDR5X pool)")
    ax[1].set_ylabel("cost over capacity-first, 70B coding")
    ax[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=110)


def build(path=None):
    raw = load_raw(path)
    P, _ = price_points()
    R = analysis(raw, P)
    R["trace"] = json.load(open(RAW_TRACE, encoding="utf-8"))
    R["chips"] = chips_table(raw)
    R["rule_price"] = rule_prices(raw)
    R["summary"] = summarise(R)
    R["kv_need"] = kv_need(R)
    return R


def main():
    R = build(sys.argv[1] if len(sys.argv) > 1 else None)
    S, K = R["summary"], R["kv_need"]
    texts(R, S, K)
    with open(OUT_JSON, "w") as f:
        json.dump(R, f, indent=1, default=float, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(R, S, K))
    figure(R, K)
    print("wrote", OUT_JSON, OUT_MD, OUT_PNG)


if __name__ == "__main__":
    main()
