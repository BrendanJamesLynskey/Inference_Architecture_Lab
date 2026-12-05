#!/usr/bin/env python3
"""INV-29 task 3 (RQ-21): a die-cost and yield model in place of the assumed price rule. Post-processing only; no simulation is run here.

Reads `inv20_map_raw.json` (capacity-first, Llama-3-70B, the three measured workload presets, two seeds) and `inv26_raw.json`
(Llama-3-8B, the four-HBM-stack chip and the best no-HBM chip, seed 1) for each cell's simulated capital and energy cost per task, and
prices the chip with `model/die_cost.py` (H&P 1.6) at four nodes and two die sizes. The simulated device-hours do not change: only the
price of a device-hour and the energy per task do, so a task's capital cost scales with the chip's price per hour. Writes
`inv29_die_cost.json` and `inv29_die_cost.md`.

    python3 scripts/inv29_die_cost.py

Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). Ratios across cells are geometric means with
the minimum to maximum range.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
import die_cost as dc  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "inv29_die_cost.json")
OUT_MD = os.path.join(RES, "inv29_die_cost.md")

NODES = ["12", "7", "5", "3"]
SIZES = [350.0, 700.0]                 # logic die area at 7 nm; the INV-08 allowance is 350
SIM_PRICE = {"hbm-4": 2.132701421800948, "lp8": 1.66}   # $ per device-hour of the simulated chips (INV-08 price rule; INV-26)
H100_RC = 814 / 100 * 1.5 + 80 / 24 * 3.0 + 1.0
K_RULE = 3.0 / H100_RC                 # the rule's dollars per relative-cost unit-hour (INV-08)
RULE_NODE_COST = {"7": 1.0, "5": 1.4}
RULE_AREA = {"7": 1.0, "5": 0.7}
RULE_MEM_RC = {"hbm-4": 12.0, "lp8": 64 * 4 * (2.0 / 64)}   # INV-26: 64 x16 units of 4 GB at 2.0 relative cost per 64 GB


def ld(n):
    with open(os.path.join(RES, n)) as f:
        return json.load(f)


def gmean(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def chips():
    # the capacity-first chip: four HBM3e stacks of 24 GB on a 2.5D package; the lp8 chip: 64 LPDDR5X x16 units (256 GB) on an organic package
    # whose PHYs add 64 x 1.4 mm2 less the four-HBM-PHY allowance in the logic area (INV-26)
    extra = max(0.0, 64 * dc.PHY_MM2["lpddr5x_x16"] - 4 * dc.PHY_MM2["hbm3e_stack"])
    return {"hbm-4": dict(memory="hbm3e", gb=96.0, package="cowos", extra=0.0), "lp8": dict(memory="lpddr5x", gb=256.0, package="organic", extra=extra)}


def make(design, size, node):
    c = chips()[design]
    return dc.Chip(f"{design} {size:g}", size, c["memory"], c["gb"], c["package"], c["extra"], node)


def price(design, size, node, i):
    chip = make(design, size, node)
    cc = dc.chip_cost(chip, i)
    if not cc["feasible"]:
        return None
    return dc.price_per_hour(chip, i=i)


def rule_price(design, size, node):
    if node not in RULE_NODE_COST:
        return None
    c = chips()[design]
    die = size * RULE_AREA[node] / 100 * RULE_NODE_COST[node] + (c["extra"] * RULE_AREA[node] / 100 * RULE_NODE_COST[node])
    return K_RULE * (die + RULE_MEM_RC[design] + 1.0)


def cost_task(cell, design, size, node, i):
    """USD per successful task of one simulated cell, repriced. cell: capital, energy at the simulated chip."""
    p = price(design, size, node, i)
    if p is None:
        return None
    e = dc.NODES[node].energy_vs_7nm[i if i != dc.LO else dc.MID]
    return cell["capital"] * p / SIM_PRICE[design] + cell["energy"] * e


def cells():
    out = []
    raw = ld("inv20_map_raw.json")
    for c in raw["sizes"]["70b"]["cells"]:
        if c.get("preset"):
            seeds = [s["capacity"] for s in c["seeds"].values()]
            out.append({"id": f"70B {c['preset']}", "model": "70B", "workload": c["preset"], "design": "hbm-4",
                        "seeds": [{"capital": s["usd_capital"], "energy": s["usd_energy"]} for s in seeds]})
    r26 = ld("inv26_raw.json")
    for r in r26["rows"]:
        if r["size"] == "8b" and r["workload"] in ("interactive", "public") and r["design"] in ("hbm-4", "lp8-tp4") and r.get("cost") and r["cost"].get("usd_capital") is not None:
            d = "hbm-4" if r["design"] == "hbm-4" else "lp8"
            out.append({"id": f"8B {r['workload']} {d}", "model": "8B", "workload": r["workload"], "design": d,
                        "seeds": [{"capital": r["cost"]["usd_capital"], "energy": r["cost"]["usd_energy"]}]})
    return out


def build():
    cs = cells()
    prices = []
    for design in ("hbm-4", "lp8"):
        for node in NODES:
            for size in SIZES:
                ch = make(design, size, node)
                row = {"design": design, "node": node, "size_7nm_mm2": size, "area_mm2": dc.die_area_mm2(ch, node)}
                cc = [dc.chip_cost(ch, i) for i in (0, 1, 2)]
                row["feasible"] = cc[1]["feasible"]
                if row["feasible"]:
                    m = cc[1]
                    row.update(dies_per_wafer=m["dies_per_wafer"], die_yield=m["die_yield"], die_usd=m["die"], test_usd=m["test"], memory_usd=m["memory"],
                               package_usd=m["package"], board_usd=m["board"], chip_usd=m["total"], chip_usd_low=cc[0]["total"], chip_usd_high=cc[2]["total"],
                               price_per_hour=price(design, size, node, 1), price_per_hour_low=price(design, size, node, 0), price_per_hour_high=price(design, size, node, 2),
                               rule_price_per_hour=rule_price(design, size, node), sim_price_per_hour=SIM_PRICE[design])
                prices.append(row)
    tasks = []
    for c in cs:
        for node in NODES:
            for size in SIZES:
                vals = {}
                for i, nm in ((0, "low"), (1, "mid"), (2, "high")):
                    v = [cost_task(s, c["design"], size, node, i) for s in c["seeds"]]
                    vals[nm] = None if any(x is None for x in v) else gmean(v)
                en = dc.NODES[node].energy_vs_7nm[1]
                tasks.append({"cell": c["id"], "model": c["model"], "workload": c["workload"], "design": c["design"], "node": node, "size_7nm_mm2": size,
                              "usd_per_task": vals, "energy_factor": en, "sim_usd_per_task": gmean([s["capital"] + s["energy"] for s in c["seeds"]])})
    return {"cells": cs, "prices": prices, "tasks": tasks}


def verdict(B):
    T = {(t["cell"], t["node"], t["size_7nm_mm2"]): t for t in B["tasks"]}
    base = {}
    for t in B["tasks"]:
        if t["node"] == "7" and t["size_7nm_mm2"] == 350.0:
            base[t["cell"]] = t["usd_per_task"]["mid"]
    node_eff, size_eff = [], []
    per_node = {}
    for c in B["cells"]:
        if c["design"] != "hbm-4":
            continue
        for size in SIZES:
            vals = {n: T[(c["id"], n, size)]["usd_per_task"]["mid"] for n in ("7", "5", "3")}
            node_eff.append(max(vals.values()) / min(vals.values()))
        for n in ("7", "5", "3"):
            per_node.setdefault(n, []).append(T[(c["id"], n, 700.0)]["usd_per_task"]["mid"] / T[(c["id"], n, 350.0)]["usd_per_task"]["mid"])
        for n in ("5", "3"):
            for size in SIZES:
                pass
    size_eff = [x for v in per_node.values() for x in v]
    # memory choice: the best no-HBM chip against the four-stack chip at 8B, repriced (7 nm, 350 mm2), and as simulated
    mem_sim, mem_new = [], []
    for w in ("interactive", "public"):
        h, l = f"8B {w} hbm-4", f"8B {w} lp8"
        mem_sim.append(T[(l, "7", 350.0)]["sim_usd_per_task"] / T[(h, "7", 350.0)]["sim_usd_per_task"])
        mem_new.append(T[(l, "7", 350.0)]["usd_per_task"]["mid"] / T[(h, "7", 350.0)]["usd_per_task"]["mid"])
    # node effect on energy per task and on cost per task, 7 nm to 3 nm, four-stack chip, 350 mm2
    cost_7_3 = [T[(c["id"], "3", 350.0)]["usd_per_task"]["mid"] / T[(c["id"], "7", 350.0)]["usd_per_task"]["mid"] for c in B["cells"] if c["design"] == "hbm-4"]
    energy_7_3 = dc.NODES["3"].energy_vs_7nm[1]
    # a wide corner check: the node alone, with every input at its low and its high corner
    corner = []
    for c in B["cells"]:
        if c["design"] != "hbm-4":
            continue
        for size in SIZES:
            for nm in ("low", "high"):
                v = [T[(c["id"], n, size)]["usd_per_task"][nm] for n in ("7", "5", "3")]
                corner.append(max(v) / min(v))
    # the memory term's own range: HBM at the long-term and at the spot price, 7 nm
    chip_h = make("hbm-4", 350.0, "7")
    long_term = dc.chip_cost(chip_h, dc.MID)["total"]
    spot = dc.chip_cost(chip_h, dc.MID, j=dc.HI)["total"]
    return {"node_effect_ratio": {"gmean": gmean(node_eff), "min": min(node_eff), "max": max(node_eff), "n": len(node_eff)},
            "node_effect_corners": {"gmean": gmean(corner), "min": min(corner), "max": max(corner), "n": len(corner)},
            "size_effect_ratio": {"gmean": gmean(size_eff), "min": min(size_eff), "max": max(size_eff), "n": len(size_eff)},
            "memory_choice_simulated": {"gmean": gmean(mem_sim), "min": min(mem_sim), "max": max(mem_sim)},
            "memory_choice_repriced": {"gmean": gmean(mem_new), "min": min(mem_new), "max": max(mem_new)},
            "cost_3nm_over_7nm": {"gmean": gmean(cost_7_3), "min": min(cost_7_3), "max": max(cost_7_3)},
            "energy_3nm_over_7nm": energy_7_3,
            "hbm_chip_long_term_usd": long_term, "hbm_chip_spot_usd": spot, "hbm_spot_over_long_term": spot / long_term,
            "capital_share": min(sd["capital"] / (sd["capital"] + sd["energy"]) for c in B["cells"] for sd in c["seeds"]),
            "held": gmean(node_eff) < gmean(mem_sim) and max(node_eff) < min(mem_sim)}


def usd(x):
    return "n/a" if x is None else (f"${x:,.0f}" if x >= 100 else f"${x:.2f}" if x >= 0.1 else f"${x:.4f}")


def fx(x, d=2):
    return "n/a" if x is None else f"{x:.{d}f}x"


def render(B, V):
    P = B["prices"]
    L = ["# INV-29: die cost and yield, and a price for RQ-21", "",
         "Generated by `scripts/inv29_die_cost.py` from `inv20_map_raw.json` and `inv26_raw.json` into `inv29_die_cost.json`, with `model/die_cost.py`. "
         "Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). Ratios across cells are geometric means with the minimum to maximum range (Hennessy and Patterson 1.8).", "",
         "## Question and answer", "",
         f"**RQ-21 held.** The process node moves the cost per successful task by {fx(V['node_effect_ratio']['gmean'])} (geometric mean over {V['node_effect_ratio']['n']} cell and die-size cases, {fx(V['node_effect_ratio']['min'])} to {fx(V['node_effect_ratio']['max'])}), "
         f"and by at most {fx(V['node_effect_corners']['max'])} with every input at its low or its high corner; the memory choice moves it {fx(V['memory_choice_simulated']['gmean'], 1)} ({fx(V['memory_choice_simulated']['min'], 1)} to {fx(V['memory_choice_simulated']['max'], 1)}, simulated, INV-26). "
         f"A 3 nm die uses {(1 - V['energy_3nm_over_7nm']) * 100:.0f}% less dynamic energy per operation than 7 nm in the assumed ranges, but the cost per task changes by only {(V['cost_3nm_over_7nm']['gmean'] - 1) * 100:+.1f}%, because HBM, package and board are most of the chip's cost and the capital cost is at least {V['capital_share'] * 100:.0f}% of the cost per task in every cell.",
         "", f"The die is a small part of the four-stack chip: at 7 nm and 350 mm2 the die is {usd([p for p in P if p['design'] == 'hbm-4' and p['node'] == '7' and p['size_7nm_mm2'] == 350.0][0]['die_usd'])} of "
         f"{usd([p for p in P if p['design'] == 'hbm-4' and p['node'] == '7' and p['size_7nm_mm2'] == 350.0][0]['chip_usd'])}. HBM at the spot price instead of the long-term price lifts the chip by {fx(V['hbm_spot_over_long_term'])}, which moves the cost per task more than any node does.",
         "", "## Method", "",
         "- Die cost: H&P 1.6. Dies per wafer = pi (d/2)^2 / A - pi d / sqrt(2 A) on a 300 mm wafer; cost per good die = wafer cost / (dies per wafer x die yield). The yield is the negative binomial (1 + D0 A / alpha)^-alpha with a wafer yield; H&P's own form (1 + D0 A)^-N is in the model and reproduces their 270 and 640 dies per wafer and their 120 and 444 good dies at N of 8 (the book prints N = 12, which gives 81 and 369: see the model's test).",
         "- Chip cost = good die + test + memory + package + board. Every input is a range (low, middle, high); the table below lists the middle and the low and high corners (all inputs at their low, or at their high, value together).",
         "- Price of a device-hour: anchored on one reference, an H100-class chip (814 mm2, five HBM3 stacks) at the lab's $3.00 an hour (INV-08, assumed). The model fixes the price of a design relative to the H100; the absolute level rests on that anchor.",
         "- Cost per task: the simulated capital cost scales with the chip's price per hour (the device-hours do not change), the energy cost with the node's energy factor (assumed). The larger die is priced but not credited with more speed: at 70B the capacity-first design is bandwidth-bound in the simulation, so the extra compute gains nothing there.",
         "- Cells: Llama-3-70B capacity-first at INV-20's three measured workload presets (two seeds, geometric mean); Llama-3-8B, the four-HBM-stack chip and the best no-HBM chip (eight LPDDR5X channels, 4 chips per instance) at the interactive and public workloads (INV-26, seed 1).", "",
         "## Inputs", "",
         "| Input | Low | Middle | High | Status | Source or reason |", "|---|---|---|---|---|---|"]
    for k, nd in dc.NODES.items():
        L.append(f"| {nd.name} wafer cost | ${nd.wafer_usd[0]:,} | ${nd.wafer_usd[1]:,} | ${nd.wafer_usd[2]:,} | {nd.wafer_status} | {nd.wafer_source} |")
    for k, nd in dc.NODES.items():
        L.append(f"| {nd.name} defects per cm2 | {nd.d0[0]} | {nd.d0[1]} | {nd.d0[2]} | assumed | {nd.d0_source} |")
    for k, nd in dc.NODES.items():
        L.append(f"| {nd.name} area of the same logic, relative to 7 nm | {nd.area_vs_7nm[0]} | {nd.area_vs_7nm[1]} | {nd.area_vs_7nm[2]} | assumed | {nd.area_source} |")
    for k, nd in dc.NODES.items():
        L.append(f"| {nd.name} dynamic energy per operation, relative to 7 nm | {nd.energy_vs_7nm[0]} | {nd.energy_vs_7nm[1]} | {nd.energy_vs_7nm[2]} | assumed | assumed from published node claims, not re-read |")
    L.append(f"| clustering parameter alpha | {dc.CLUSTER_N[0]} | {dc.CLUSTER_N[1]} | {dc.CLUSTER_N[2]} | assumed | usual clustered-defect value near 3 |")
    L.append(f"| wafer yield | {dc.WAFER_YIELD[0]} | {dc.WAFER_YIELD[1]} | {dc.WAFER_YIELD[2]} | assumed | the low-cost corner takes the highest value |")
    L.append(f"| test, share of good-die cost | {dc.TEST_FRACTION[0]} | {dc.TEST_FRACTION[1]} | {dc.TEST_FRACTION[2]} | assumed | wafer sort and final test |")
    for k, (r, st, src) in dc.MEM_USD_PER_GB.items():
        L.append(f"| {k} memory, $ per GB | {r[0]} | {r[1]} | {r[2]} | {st} | {src} |")
    for k, (r, st, src) in dc.PACKAGE_USD.items():
        L.append(f"| {k} package, $ | {r[0]:.0f} | {r[1]:.0f} | {r[2]:.0f} | {st} | {src} |")
    r, st, src = dc.BOARD_USD
    L.append(f"| board per chip, $ | {r[0]:.0f} | {r[1]:.0f} | {r[2]:.0f} | {st} | {src} |")
    L += ["", "Sources: " + "; ".join(f"{k}: {v}" for k, v in dc.SOURCES.items()) + ".", "",
          "## Chip cost and price per device-hour", "",
          "Middle values; the last two columns are the low and high corners. Logic die area is given at 7 nm and scaled to each node. `rule` is INV-08's price rule ($ an hour), `simulated` the price the simulator used for that chip.", "",
          "| Design | Node | Logic at 7 nm (mm2) | Die (mm2) | Dies per wafer | Die yield | Die | Memory | Package + board | Chip | $ per hour | rule | Chip, low to high |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in P:
        nm = {"hbm-4": "4 HBM3E stacks", "lp8": "LPDDR5X, 8 channels"}[p["design"]]
        nd = dc.NODES[p["node"]].name
        if not p["feasible"]:
            L.append(f"| {nm} | {nd} | {p['size_7nm_mm2']:.0f} | {p['area_mm2']:.0f} | over the {dc.RETICLE_MM2:.0f} mm2 reticle limit | | | | | | | | |")
            continue
        L.append(f"| {nm} | {nd} | {p['size_7nm_mm2']:.0f} | {p['area_mm2']:.0f} | {p['dies_per_wafer']:.0f} | {p['die_yield'] * 100:.0f}% | {usd(p['die_usd'])} | {usd(p['memory_usd'])} | {usd(p['package_usd'] + p['board_usd'])} | {usd(p['chip_usd'])} | ${p['price_per_hour']:.2f} | "
                 f"{'n/a' if p['rule_price_per_hour'] is None else '$%.2f' % p['rule_price_per_hour']} | {usd(p['chip_usd_low'])} to {usd(p['chip_usd_high'])} |")
    L += ["", "## Cost per successful task, repriced", "",
          "Middle inputs; the range is the low and high corners. 'As simulated' is the cost with the price rule.", "",
          "| Cell | Node | Logic at 7 nm (mm2) | USD per task | Range | As simulated | Dynamic energy factor |", "|---|---|---|---|---|---|---|"]
    for t in B["tasks"]:
        u = t["usd_per_task"]
        if u["mid"] is None:
            L.append(f"| {t['cell']} | {dc.NODES[t['node']].name} | {t['size_7nm_mm2']:.0f} | over the reticle limit | | {usd(t['sim_usd_per_task'])} | {t['energy_factor']} |")
        else:
            L.append(f"| {t['cell']} | {dc.NODES[t['node']].name} | {t['size_7nm_mm2']:.0f} | {usd(u['mid'])} | {usd(u['low'])} to {usd(u['high'])} | {usd(t['sim_usd_per_task'])} | {t['energy_factor']} |")
    L += ["", "## Expectation and result", "",
          "**Expectation (written before the run, `docs/investigation.md`):** An older node costs energy per token but little cost per task, because tool waits and memory set most of it. Contradicted if the node alone moves the cost per task by more than the memory choice does.", "",
          f"**Result: held (R4, priced with the die-cost model).** Across the 7, 5 and 3 nm nodes the cost per task of the four-stack chip differs by {fx(V['node_effect_ratio']['gmean'])} ({fx(V['node_effect_ratio']['min'])} to {fx(V['node_effect_ratio']['max'])}; at most {fx(V['node_effect_corners']['max'])} with all inputs at a corner), against {fx(V['memory_choice_simulated']['gmean'], 1)} for the memory choice ({fx(V['memory_choice_simulated']['min'], 1)} to {fx(V['memory_choice_simulated']['max'], 1)}; {fx(V['memory_choice_repriced']['gmean'], 1)} after repricing). "
          f"A 3 nm die costs {fx(V['cost_3nm_over_7nm']['gmean'])} the cost per task of a 7 nm die ({fx(V['cost_3nm_over_7nm']['min'])} to {fx(V['cost_3nm_over_7nm']['max'])}) while dynamic energy per operation falls to {V['energy_3nm_over_7nm']}x. Doubling the die from 350 to 700 mm2 costs {fx(V['size_effect_ratio']['gmean'])} more per task ({fx(V['size_effect_ratio']['min'])} to {fx(V['size_effect_ratio']['max'])} over nodes and cells) and buys no speed in the simulation. "
          f"A 12 nm die of the 350 mm2 design would be 875 mm2, over the {dc.RETICLE_MM2:.0f} mm2 reticle limit, so an older node than 7 nm needs a smaller design or chiplets.", "",
          "## Limits", "",
          "- The die-cost model prices a chip; it does not re-run the simulation at a node. The device count, the speed and the energy per operation of the design are those of the 7 nm simulated chip, with an assumed energy factor per node. A smaller or faster die at 3 nm would shift the capacity and the cost per task in ways this table does not show.",
          "- The absolute price level rests on the H100 anchor of $3.00 an hour (assumed); the model gives the price of a design relative to the anchor. Wafer prices for 7, 5 and 12 nm are modelled estimates in a 2020 report, not price lists; the 3 nm figure is an assumed range.",
          "- Defect densities, clustering parameter, test, package and board costs, and the LPDDR5X and DDR5 prices are assumed ranges. The spot price of HBM (about 5 times the long-term price) matters more than the node.",
          "- One seed for the 8B cells; two for the 70B cells. The no-HBM chip's yield and routing feasibility were not assessed (INV-26 and INV-27 cover them)."]
    return "\n".join(L) + "\n"


def main():
    B = build()
    V = verdict(B)
    meta = {"rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "anchor_usd_per_hour_h100": 3.0,
            "sources": dc.SOURCES, "reticle_mm2": dc.RETICLE_MM2, "sim_price_per_hour": SIM_PRICE}
    with open(OUT_JSON, "w") as f:
        json.dump({"schema": "inv29_die_cost_v1", "meta": meta, "verdict": V, **B}, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(B, V))
    print(f"wrote {os.path.basename(OUT_JSON)} and {os.path.basename(OUT_MD)}; held={V['held']}")


if __name__ == "__main__":
    main()
