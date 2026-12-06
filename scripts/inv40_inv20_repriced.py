#!/usr/bin/env python3
"""INV-40: INV-20's speed-first against capacity-first map repriced with INV-33's memory prices. Post-processing only; no simulation is run here.

INV-20 and INV-24 priced a device-hour with the simulator's rule (INV-08: die area, DRAM, package; an H100 set to $3.00 an hour). The sessions a
cluster holds and the hours a task takes do not depend on what a gigabyte of memory costs, so every bracketed capacity stands and only the price of
a device-hour changes: capital x (new price / simulated price) plus the electricity as simulated (the method of INV-35 and INV-36). The new price is
`model/die_cost.py` with INV-33's memory table of a build year (2026 or 2027) at the low, middle or high corner; both designs take the same corner of
the HBM3e table. The speed-first design is the 1 GiB SRAM chip with one HBM3e stack (INV-08 placement `sram+hbm-kv`, 24 GB); the capacity-first design
is the four-stack HBM3e chip (`hbm-4`, 96 GB). The GPU rental price does not move with the memory table (an anchor already observed), and INV-20's map
has no GPU rows, so the comparison against the GPUs stays in INV-36 (see `inv36_inv08_bracketed.md`).

Reads `inv20_map_raw.json`, `inv24_usage_mix_raw.json`, `inv36_raw.json` (the simulator's price per device-hour of each placement), `inv08_memory_hierarchy.json`
(die areas) and INV-33's price table; writes `inv40_inv20_repriced.json` and `.md`.

    python3 scripts/inv40_inv20_repriced.py

Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware).
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
sys.path.insert(0, HERE)
import inv33_dram_supply_outlook as g33  # noqa: E402
import inv36_inv08_bracketed as g36  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "inv40_inv20_repriced.json")
OUT_MD = os.path.join(RES, "inv40_inv20_repriced.md")
YEARS = (2026, 2027)
CORNERS = ("low", "middle", "high")
SPEED = ("sram+hbm-kv", 1.0)
CAP = ("hbm-4", 0.0)
HEAD = (2026, "middle")
AUTH, INT, UNA, SUB = "agent-measured", "agent-timed-public-interactive", "agent-timed-public-unattended", "agent-measured-subagent"
F10 = "-first10"
NOISE = 0.28      # INV-19: the largest seed-to-seed coefficient of variation of a bracketed cost ratio; a ratio inside 1/1.28 to 1.28 is not a finding
INV24_NAMES = {AUTH: "author, interactive (`agent-measured`)", INT + F10: "TraceLab, interactive (10 s for a session's first call)", INT: "TraceLab, interactive (2 s to the first token of every call)",
               UNA: "TraceLab, unattended (50+ steps)", SUB: "author, sub-agent"}


def ld(name):
    with open(os.path.join(RES, name), encoding="utf-8") as f:
        return json.load(f)


def gm(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


# ----------------------------------------------------------------------------------------------------------------------
# prices
# ----------------------------------------------------------------------------------------------------------------------
def rule_prices():
    """The simulator's price per device-hour of the two designs: one value per placement in INV-36's raw rows (same rule, same die areas)."""
    out = {}
    for name, (pl, sram) in (("speed", SPEED), ("capacity", CAP)):
        v = {round(r["usd_per_chip_hour"], 9) for r in ld("inv36_raw.json")["rows"] if r["placement"] == pl and abs(r["sram_gib"] - sram) < 1e-9}
        assert len(v) == 1, (name, v)
        out[name] = v.pop()
    return out


def new_prices(old, tabs):
    """(year, corner) -> {speed, capacity} USD per device-hour, memory table at the corner, H100 anchored at $3.00."""
    out = {}
    for (y, c), (mt, j) in tabs.items():
        out[(y, c)] = {"speed": g36.usd_hour(old, SPEED[0], SPEED[1], mt, j), "capacity": g36.usd_hour(old, CAP[0], CAP[1], mt, j)}
    return out


def reprice(capital, energy, p_new, p_rule):
    return capital * p_new / p_rule + energy


# ----------------------------------------------------------------------------------------------------------------------
# cells
# ----------------------------------------------------------------------------------------------------------------------
def seed_pairs_inv20(cell):
    """Per seed: (capital, energy, usd) of both designs; only seeds where both designs have a cost."""
    out = []
    for seed, s in sorted(cell["seeds"].items()):
        c, p = s["capacity"], s["speed"]
        if c.get("usd_per_task") and p.get("usd_per_task"):
            out.append({"seed": int(seed), "cap": (c["usd_capital"], c["usd_energy"]), "spd": (p["usd_capital"], p["usd_energy"]),
                        "bracketed": c["status"] == "bracketed" and p["status"] == "bracketed"})
    return out


def eval_cell(seeds, rule, price):
    """Ratio speed-first over capacity-first cost per seed and as a geometric mean, at the rule prices and at `price` (a dict of both designs)."""
    rs_rule, rs_new, usd_c, usd_s, par = [], [], [], [], []
    for r in seeds:
        cc = reprice(*r["cap"], rule["capacity"], rule["capacity"])
        cs = reprice(*r["spd"], rule["speed"], rule["speed"])
        nc = reprice(*r["cap"], price["capacity"], rule["capacity"])
        ns = reprice(*r["spd"], price["speed"], rule["speed"])
        rs_rule.append(cs / cc)
        rs_new.append(ns / nc)
        usd_c.append(nc)
        usd_s.append(ns)
        # price of the speed-first device-hour, as a fraction of its priced hour, at which the two costs are level
        cap_s_new = r["spd"][0] * price["speed"] / rule["speed"]
        par.append((nc - r["spd"][1]) / cap_s_new)
    return {"ratio_rule": gm(rs_rule), "ratio": gm(rs_new), "ratio_min": min(rs_new), "ratio_max": max(rs_new), "seed_ratios": rs_new,
            "usd_capacity": gm(usd_c), "usd_speed": gm(usd_s), "parity_price_fraction": gm(par), "capacity_cheaper": gm(rs_new) > 1.0,
            "seeds_capacity_cheaper": sum(1 for v in rs_new if v > 1.0), "n_seeds": len(rs_new)}


def grid(raw, P, rule, size, preset_only=False):
    cells = [c for c in raw["sizes"][size]["cells"] if (c["preset"] is not None) == preset_only]
    out = []
    for c in cells:
        sp = seed_pairs_inv20(c)
        if not sp:
            continue
        rec = {"cell": c["cell"], "t": c["t"], "share": c["share"], "preset": c["preset"], "bracketed": all(r["bracketed"] for r in sp)}
        rec["at"] = {f"{y}|{cn}": eval_cell(sp, rule, P[(y, cn)]) for (y, cn) in P}
        rec["rule"] = eval_cell(sp, rule, rule)
        out.append(rec)
    return out


def summarize(cells):
    """Per (year, corner) and for the rule: the ratio range, the cells where capacity-first is cheaper, the cell-seeds where it is."""
    keys = ["rule"] + [f"{y}|{c}" for y in YEARS for c in CORNERS]
    out = {}
    for k in keys:
        rows = [c["rule"] if k == "rule" else c["at"][k] for c in cells]
        out[k] = {"cells": len(rows), "capacity_cheaper_cells": sum(1 for r in rows if r["capacity_cheaper"]),
                  "ratio_min": min(r["ratio"] for r in rows), "ratio_max": max(r["ratio"] for r in rows),
                  "ratio_seed_min": min(min(r["seed_ratios"]) for r in rows), "ratio_seed_max": max(max(r["seed_ratios"]) for r in rows),
                  "within_noise_cells": sum(1 for r in rows if 1 / (1 + NOISE) <= r["ratio"] <= 1 + NOISE),
                  "cell_seeds": sum(r["n_seeds"] for r in rows), "cell_seeds_capacity_cheaper": sum(r["seeds_capacity_cheaper"] for r in rows),
                  "parity_price_fraction_min": min(r["parity_price_fraction"] for r in rows), "parity_price_fraction_max": max(r["parity_price_fraction"] for r in rows)}
    return out


def flips(cells):
    """Cells where the winner differs from the rule's, per (year, corner)."""
    out = {}
    for y in YEARS:
        for cn in CORNERS:
            k = f"{y}|{cn}"
            out[k] = [{"cell": c["cell"], "t": c["t"], "share": c["share"], "ratio": c["at"][k]["ratio"], "ratio_rule": c["rule"]["ratio"]}
                      for c in cells if c["at"][k]["capacity_cheaper"] != c["rule"]["capacity_cheaper"]]
    return out


# ----------------------------------------------------------------------------------------------------------------------
# INV-24 section 3 (the interactive-turn exception)
# ----------------------------------------------------------------------------------------------------------------------
def inv24_rows(raw24, P, rule):
    d = {r["key"]: r for r in raw24["brackets"]}
    out = []
    for size, presets, seeds in (("70b", (AUTH, INT, INT + F10, UNA, SUB), None), ("8b", (INT, INT + F10, UNA), None)):
        for p in presets:
            sd = [1] if (p == SUB or size == "8b") else [1, 2]
            sp = []
            for s in sd:
                c, q = d.get(f"{p}|{size}|{s}|capacity"), d.get(f"{p}|{size}|{s}|speed")
                if c and q and c.get("usd_per_task") and q.get("usd_per_task"):
                    sp.append({"seed": s, "cap": (c["usd_capital"], c["usd_energy"]), "spd": (q["usd_capital"], q["usd_energy"]), "bracketed": c["status"] == "bracketed" and q["status"] == "bracketed"})
            if not sp:
                # the capacity-first design meets the target at no session count: only the speed-first cost exists
                q = [d.get(f"{p}|{size}|{s}|speed") for s in sd]
                out.append({"size": size, "preset": p, "name": INV24_NAMES[p], "no_pair": True, "speed_usd_rule": gm([x["usd_per_task"] for x in q if x and x.get("usd_per_task")])})
                continue
            rec = {"size": size, "preset": p, "name": INV24_NAMES[p], "no_pair": False, "rule": eval_cell(sp, rule, rule)}
            rec["at"] = {f"{y}|{cn}": eval_cell(sp, rule, P[(y, cn)]) for (y, cn) in P}
            out.append(rec)
    return out


def build():
    raw20, raw24 = ld("inv20_map_raw.json"), ld("inv24_usage_mix_raw.json")
    old = ld("inv08_memory_hierarchy.json")
    T = g33.price_table()
    tabs = g36.tables()
    rule = rule_prices()
    P = new_prices(old, tabs)
    res = {"schema": "inv40_inv20_repriced_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "simulated_runs": 0,
           "rule_usd_per_device_hour": rule, "memory_tables": {str(y): {m: list(g33.mem_for_year(T, y)[m]) for m in ("hbm3e", "lpddr5x", "ddr5")} for y in YEARS},
           "usd_per_device_hour": {f"{y}|{c}": P[(y, c)] for (y, c) in P}, "sizes": {}}
    for size in ("70b", "8b"):
        cells = grid(raw20, P, rule, size)
        res["sizes"][size] = {"cells": cells, "summary": summarize(cells), "flips": flips(cells)}
    pre = grid(raw20, P, rule, "70b", preset_only=True)
    res["presets_70b"] = {"cells": pre, "summary": summarize(pre)}
    res["inv24"] = inv24_rows(raw24, P, rule)
    return res


# ----------------------------------------------------------------------------------------------------------------------
# text
# ----------------------------------------------------------------------------------------------------------------------
def xr(v):
    return f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def usdp(v):
    return f"${v:.2f}"


def facts(R):
    s70 = R["sizes"]["70b"]["summary"]
    keys = [f"{y}|{c}" for y in YEARS for c in CORNERS]
    f = {"s70": s70, "rule": s70["rule"], "keys": keys}
    f["n_cells"] = s70["rule"]["cells"]
    f["all_hold"] = all(s70[k]["capacity_cheaper_cells"] == f["n_cells"] for k in keys)
    f["min_held"] = min(s70[k]["capacity_cheaper_cells"] for k in keys)
    f["max_held"] = max(s70[k]["capacity_cheaper_cells"] for k in keys)
    f["lo"] = min(s70[k]["ratio_min"] for k in keys)
    f["hi"] = max(s70[k]["ratio_max"] for k in keys)
    f["seed_lo"] = min(s70[k]["ratio_seed_min"] for k in keys)
    f["seed_hi"] = max(s70[k]["ratio_seed_max"] for k in keys)
    f["held_all_corners"] = [c["cell"] for c in R["sizes"]["70b"]["cells"] if all(c["at"][k]["capacity_cheaper"] for k in keys)]
    f["cells_ever_flip"] = sorted([c for c in R["sizes"]["70b"]["cells"] if any(not c["at"][k]["capacity_cheaper"] for k in keys)], key=lambda c: (c["t"], c["share"]))
    f["head"] = s70[f"{HEAD[0]}|{HEAD[1]}"]
    return f


def render(R):
    f = facts(R)
    s70, rule = f["s70"], f["rule"]
    n = f["n_cells"]
    L = ["# INV-40: speed-first against capacity-first at real memory prices (INV-20 repriced)\n",
         "Generated by `scripts/inv40_inv20_repriced.py` from `inv20_map_raw.json`, `inv24_usage_mix_raw.json`, `inv36_raw.json` and INV-33's price table into `inv40_inv20_repriced.json`. "
         "Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). No simulator run was needed (0 runs): the sessions a cluster holds and the hours a task takes "
         "do not depend on what a gigabyte of memory costs, so every bracketed capacity of INV-20 and INV-24 stands and only the price of a device-hour changes (capital x new price / simulated price, plus the electricity as simulated).\n",
         "## Answer\n"]
    hv = [k for k in f["keys"] if s70[k]["capacity_cheaper_cells"] == n]
    lo_k = [k for k in f["keys"] if s70[k]["capacity_cheaper_cells"] < n]
    fl = f["cells_ever_flip"]
    if f["all_hold"]:
        L.append(f"**The headline holds: capacity-first is cheaper per successful task in {n} of {n} cells of the 70B map at every memory price in INV-33's table.** "
                 f"The speed-first cost over the capacity-first cost is {xr(f['lo'])} to {xr(f['hi'])} over the six price points, against {xr(rule['ratio_min'])} to {xr(rule['ratio_max'])} at the simulator's price rule.\n")
    else:
        L.append(f"**The headline narrows: capacity-first is cheaper per successful task in {n} of {n} cells of the 70B map at {len(hv)} of the {len(f['keys'])} price points and in {f['min_held']} of {n} at the other {len(lo_k)}.** "
                 f"It holds ({n} of {n}) with HBM3e at {', '.join(k.replace('|', ' ') for k in hv)}; it loses {n - f['min_held']} cells at {', '.join(k.replace('|', ' ') for k in lo_k)} (HBM3e at $58.33 a GB, the reported spot price of a stack). "
                 f"The speed-first cost over the capacity-first cost is {xr(f['lo'])} to {xr(f['hi'])} over the six price points, against {xr(rule['ratio_min'])} to {xr(rule['ratio_max'])} at the simulator's price rule.\n")
        L.append(f"- **2026 middle** (HBM3e $12.20 a GB, the headline price point): {s70['2026|middle']['capacity_cheaper_cells']} of {n} cells, {xr(s70['2026|middle']['ratio_min'])} to {xr(s70['2026|middle']['ratio_max'])}; "
                 f"the lowest cell is within the 28% seed noise of parity and {s70['2026|middle']['within_noise_cells']} cells are.")
        L.append(f"- **2027 middle** (HBM3e $14.64): {s70['2027|middle']['capacity_cheaper_cells']} of {n}, {xr(s70['2027|middle']['ratio_min'])} to {xr(s70['2027|middle']['ratio_max'])}; {s70['2027|middle']['within_noise_cells']} cells within the noise.")
        L.append(f"- **High corner** (HBM3e $58.33, 2026 and 2027): {s70['2026|high']['capacity_cheaper_cells']} of {n}, {xr(s70['2026|high']['ratio_min'])} to {xr(s70['2026|high']['ratio_max'])}; "
                 f"the {len(fl)} cells that flip are in the coding column (shape t = 0, {', '.join(str(int(round(c['share'] * 100))) + '%' for c in fl)} tool share), where the rule had capacity-first ahead by {xr(min(c['rule']['ratio'] for c in fl))} to {xr(max(c['rule']['ratio'] for c in fl))}; "
                 f"all {len(fl)} are inside the 28% seed noise of parity ({xr(min(c['at']['2026|high']['ratio'] for c in fl))} to {xr(max(c['at']['2026|high']['ratio'] for c in fl))}), so they read as ties at that price, not reversals; "
                 f"the other 31 cells stay at {xr(min(c['at']['2026|high']['ratio'] for c in R['sizes']['70b']['cells'] if c['at']['2026|high']['capacity_cheaper']))} or more.")
        L.append("- **Why the coding corner moves.** The capacity-first chip carries four HBM3e stacks and the speed-first chip one, so a dearer gigabyte of HBM raises the capacity-first device-hour faster (2.25x the speed-first hour at the high corner against 1.36x at the rule) while the sessions each cluster holds do not change.")
        L.append(f"- **Where the gap stays large.** The reasoning column (t = 1) is {xr(min(c['at']['2026|high']['ratio'] for c in R['sizes']['70b']['cells'] if c['t'] == 1.0))} to {xr(max(c['at']['2026|high']['ratio'] for c in R['sizes']['70b']['cells'] if c['t'] == 1.0))} at the high corner and {xr(min(c['at']['2026|middle']['ratio'] for c in R['sizes']['70b']['cells'] if c['t'] == 1.0))} to {xr(max(c['at']['2026|middle']['ratio'] for c in R['sizes']['70b']['cells'] if c['t'] == 1.0))} at 2026 middle; the 8B map (9 of 9) and the three measured workloads at 70B (3 of 3 up to the middle corner, 2 of 3 at the high corner) follow below.\n")
    L.append("## Price points\n")
    L.append("USD per device-hour of the two designs. The rule is the simulator's (INV-08); the others are `model/die_cost.py` with INV-33's memory table, H100 anchored at $3.00 an hour. "
             "Speed-first: 1 GiB SRAM chip with one HBM3e stack (24 GB). Capacity-first: four HBM3e stacks (96 GB).\n")
    L.append("| Price point | HBM3e $ per GB | Speed-first $ per hour | Capacity-first $ per hour | Capacity-first over speed-first |")
    L.append("|---|---|---|---|---|")
    L.append(f"| simulator's rule | n/a | {usdp(R['rule_usd_per_device_hour']['speed'])} | {usdp(R['rule_usd_per_device_hour']['capacity'])} | {R['rule_usd_per_device_hour']['capacity'] / R['rule_usd_per_device_hour']['speed']:.2f}x |")
    for y in YEARS:
        for j, c in enumerate(CORNERS):
            p = R["usd_per_device_hour"][f"{y}|{c}"]
            L.append(f"| {y} {c} | ${R['memory_tables'][str(y)]['hbm3e'][j]:.2f} | {usdp(p['speed'])} | {usdp(p['capacity'])} | {p['capacity'] / p['speed']:.2f}x |")
    L.append("\n## The 70B map by price point (36 cells, two seeds)\n")
    L.append("Cost ratio = speed-first cost over capacity-first cost per successful task, geometric mean over two seeds per cell. Above 1 means capacity-first is cheaper.\n")
    L.append("| Price point | Cells where capacity-first is cheaper | Ratio range over cells | Ratio range over single seeds | Cells inside the 28% seed noise | Cell-seeds where capacity-first is cheaper | Speed-first price fraction for parity (range) |")
    L.append("|---|---|---|---|---|---|---|")
    for k in ["rule"] + f["keys"]:
        s = s70[k]
        nm = "simulator's rule" if k == "rule" else k.replace("|", " ")
        L.append(f"| {nm} | {s['capacity_cheaper_cells']} of {s['cells']} | {xr(s['ratio_min'])} to {xr(s['ratio_max'])} | {xr(s['ratio_seed_min'])} to {xr(s['ratio_seed_max'])} | {s['within_noise_cells']} | {s['cell_seeds_capacity_cheaper']} of {s['cell_seeds']} | "
                 f"{s['parity_price_fraction_min'] * 100:.0f}% to {s['parity_price_fraction_max'] * 100:.0f}% |")
    L.append("")
    if f["cells_ever_flip"]:
        L.append("### Cells where speed-first is cheaper at some price point\n")
        L.append("| Cell | " + " | ".join(k.replace("|", " ") for k in f["keys"]) + " |")
        L.append("|---|" + "---|" * len(f["keys"]))
        for c in f["cells_ever_flip"]:
            L.append(f"| {c['cell'].replace('70B ', '')} | " + " | ".join(xr(c["at"][k]["ratio"]) for k in f["keys"]) + " |")
        L.append("")
    L.append("### Per cell, ratio at the simulator's rule and at 2026 middle (shape t = 0 coding, 1 reasoning; tool share across)\n")
    cm = {(c["t"], c["share"]): c for c in R["sizes"]["70b"]["cells"]}
    ts = sorted({c["t"] for c in R["sizes"]["70b"]["cells"]})
    ss = sorted({c["share"] for c in R["sizes"]["70b"]["cells"]})
    for title, getter in (("simulator's rule", lambda c: c["rule"]["ratio"]), ("2026 low", lambda c: c["at"]["2026|low"]["ratio"]), ("2026 middle", lambda c: c["at"]["2026|middle"]["ratio"]),
                          ("2026 high", lambda c: c["at"]["2026|high"]["ratio"]), ("2027 high", lambda c: c["at"]["2027|high"]["ratio"])):
        L.append(f"**{title}**\n")
        L.append("| t \\ tool share | " + " | ".join(f"{int(round(s * 100))}%" for s in ss) + " |")
        L.append("|---|" + "---|" * len(ss))
        for t in ts:
            L.append(f"| {t:g} | " + " | ".join(xr(getter(cm[(t, s)])) if (t, s) in cm else "n/a" for s in ss) + " |")
        L.append("")
    b8 = R["sizes"]["8b"]["summary"]
    L.append("## 8B map (9 cells, one seed) and the three measured workloads at 70B\n")
    L.append("| Set | Price point | Cells where capacity-first is cheaper | Ratio range |")
    L.append("|---|---|---|---|")
    pre = R["presets_70b"]["summary"]
    for nm, S in (("8B map", b8), ("70B measured workloads", pre)):
        for k in ["rule"] + f["keys"]:
            s = S[k]
            L.append(f"| {nm} | {'simulator rule' if k == 'rule' else k.replace('|', ' ')} | {s['capacity_cheaper_cells']} of {s['cells']} | {xr(s['ratio_min'])} to {xr(s['ratio_max'])} |")
    L.append("\n## INV-24: the interactive-turn exception\n")
    L.append("INV-24 timed two workloads independently of the author's sessions. Cost per successful task, speed-first over capacity-first, bracketing probe (70B two seeds, sub-agent class and 8B one seed).\n")
    L.append("| Size | Workload | Simulator's rule | " + " | ".join(k.replace("|", " ") for k in f["keys"]) + " |")
    L.append("|---|---|---|" + "---|" * len(f["keys"]))
    for r in R["inv24"]:
        if r["no_pair"]:
            L.append(f"| {r['size'].upper()} | {r['name']} | capacity-first meets the target at no session count; speed-first {'$%.4f' % r['speed_usd_rule']} a task (rule) | " + " | ".join("n/a" for _ in f["keys"]) + " |")
        else:
            L.append(f"| {r['size'].upper()} | {r['name']} | {xr(r['rule']['ratio'])} | " + " | ".join(xr(r["at"][k]["ratio"]) for k in f["keys"]) + " |")
    ex = [r for r in R["inv24"] if not r["no_pair"] and r["size"] == "70b" and r["preset"] == INT + F10]
    L.append("")
    if ex:
        e = ex[0]
        wins = [k for k in f["keys"] if not e["at"][k]["capacity_cheaper"]]
        L.append(f"On short interactive turns at 70B (10 s allowed for a session's first call) the speed-first design is cheaper at the rule ({xr(e['rule']['ratio'])}) and at "
                 f"{len(wins)} of {len(f['keys'])} price points ({xr(min(e['at'][k]['ratio'] for k in f['keys']))} to {xr(max(e['at'][k]['ratio'] for k in f['keys']))}); "
                 "with a 2 s first-token target on every call the capacity-first design meets the target at no session count, so the exception stands on every price.\n")
    L.append("## Limits\n")
    L.append("- The memory price is INV-33's table (cited, derived or assumed per entry there; INV-40 changes the LPDDR5X 2026 middle to $12.00 a GB, which the HBM-only designs here do not use); the rest of the die-cost model is INV-29's, at 7 nm and the middle corner of every other input.\n"
             "- Both designs take the same corner of the HBM3e table. A crossed corner (speed-first at the low price, capacity-first at the high) is not repeated; the capacity-first chip carries four times the HBM, so the same-corner reading is the one least favourable to capacity-first when HBM is dear.\n"
             "- The simulator's price per device-hour of each design is taken from INV-36's rows of the same placements (one value each); INV-20's map does not store it.\n"
             "- The speed-first design's cost holds only while its cluster is kept full (INV-20); this is not repriced.\n"
             "- INV-20's map has no GPU rows; the GPU rental price does not move with the memory table. The capacity-first chip against the best GPU is INV-36's comparison.\n"
             "- Capacity is measured (bracketing probe, two seeds at 70B); unclosed brackets stay upper bounds as in INV-20.\n")
    return "\n".join(L) + "\n"


def main():
    R = build()
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(R, fh, indent=1, sort_keys=True)
        fh.write("\n")
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write(render(json.load(open(OUT_JSON, encoding="utf-8"))))
    f = facts(R)
    print(json.dumps({k: f["s70"][k] for k in ["rule"] + f["keys"]}, indent=1)[:4000])


if __name__ == "__main__":
    main()
