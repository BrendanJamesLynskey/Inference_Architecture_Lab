#!/usr/bin/env python3
"""INV-35 item 2: INV-26's no-HBM comparison repriced with INV-33's memory price ranges. Post-processing only; no simulation is run here.

INV-26's cost per successful task is capital (devices x price per device-hour x hours) plus electricity. The sessions a cluster holds and the
hours a task takes do not depend on what a gigabyte of memory costs, so the simulated capacity of every cell stands and only the price of a
device-hour changes: capital x (new price / simulated price) plus the electricity as simulated. The new price is `model/die_cost.py` with the
memory table of a build year (2026 or 2027) at the low, middle or high corner (INV-33), against the H100 anchor at its observed $3.00 an hour (the
GPU rental price does not move with the memory table). GPU rows keep their simulated cost; the speed-first SRAM design has no DRAM and keeps its
simulated cost. No-HBM chips take LPDDR5X and DDR5 at the same corner; the four-stack HBM3e chip takes the same corner of the HBM table.

Reads `inv26_raw.json` and `inv33_dram_supply_outlook.py`'s price table; writes `inv35_nohbm_repriced.json` and `.md`.

    python3 scripts/inv35_nohbm_repriced.py

Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware).
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
sys.path.insert(0, HERE)
import die_cost as dc  # noqa: E402
import inv33_dram_supply_outlook as g33  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv26_raw.json")
OUT_JSON = os.path.join(RES, "inv35_nohbm_repriced.json")
OUT_MD = os.path.join(RES, "inv35_nohbm_repriced.md")
YEARS = (2026, 2027)
CORNERS = ("low", "middle", "high")
MODEL = {"70b": "Llama-3-70B", "8b": "Llama-3-8B"}
WLS = ("interactive", "public")
NOHBM_BASE = ("lp2", "lp4", "lp8", "ddr5-8", "lp4-sram")
GPU = {"bf16": ("h100", "b200"), "fp8": ("h100-fp8", "b200-fp8")}
ANCHOR = 3.0


def gm(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def base_of(design):
    d = design.replace("-fp8", "")
    for b in sorted(NOHBM_BASE, key=len, reverse=True):
        if d == b or d.startswith(b + "-tp"):
            return b
    return d if d == "hbm-4" else None


def chip_of(raw, base):
    c = raw["chips"][base]
    if base == "hbm-4":
        return dc.Chip("hbm-4", 350.0, "hbm3e", c["mem_gb"], "cowos", 0.0, "7")
    mem = "ddr5" if base.startswith("ddr5") else "lpddr5x"
    extra = c.get("extra_phy_mm2", 0.0)
    return dc.Chip(base, c["area_mm2"] - extra, mem, c["mem_gb"], "organic", extra, "7")


def device_hour(raw, base, mem, j):
    """USD per device-hour at corner j of the memory table `mem` (every other input at the middle), against the H100 anchor at $3.00."""
    cc = dc.chip_cost(chip_of(raw, base), dc.MID, j=j, mem=mem)
    if not cc["feasible"]:
        return None
    return ANCHOR * cc["total"] / dc.chip_cost(dc.h100_reference(), dc.MID)["total"]


def table():
    return g33.price_table()


def reprice(row, p):
    c = row["cost"]
    return c["usd_capital"] * p / c["price_per_hour"] + c["usd_energy"]


def best(rows, size, wl, names, price_of):
    out = []
    for n in names:
        r = rows.get((size, wl, n))
        if r and r.get("cost") and r["cost"].get("usd_per_task") is not None:
            b = base_of(n)
            if b is None:
                continue
            p = price_of(b)
            if p is None:
                continue
            out.append((reprice(r, p), n))
    return min(out) if out else (None, None)


def build():
    raw = json.load(open(RAW, encoding="utf-8"))
    rows = {(r["size"], r["workload"], r["design"]): r for r in raw["rows"]}
    T = table()
    designs = sorted({k[2] for k in rows})
    nohbm = {s: [d for d in designs if base_of(d) in NOHBM_BASE and (d.endswith("-fp8") == (s == "fp8"))] for s in ("bf16", "fp8")}
    res = {"schema": "inv35_nohbm_repriced_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)",
           "simulated_runs": 0, "memory_tables": {}, "cells": [], "baseline": {}, "summary": {}}
    # the simulated prices, for the baseline column
    for s, w in ((s, w) for s in ("70b", "8b") for w in WLS):
        gpu, _ = best(rows, s, w, GPU["bf16"], lambda b: None)
    for y in YEARS:
        mem = g33.mem_for_year(T, y)
        res["memory_tables"][str(y)] = {m: list(mem[m]) for m in mem}
        for jn, jname in enumerate(CORNERS):
            mix = {"hbm3e": (mem["hbm3e"][jn],) * 3, "lpddr5x": (mem["lpddr5x"][jn],) * 3, "ddr5": (mem["ddr5"][jn],) * 3}
            pr = {b: device_hour(raw, b, mix, 1) for b in NOHBM_BASE + ("hbm-4",)}
            for size in ("70b", "8b"):
                for w in WLS:
                    for prec in (("bf16", "fp8") if size == "70b" else ("bf16",)):
                        sfx = "-fp8" if prec == "fp8" else ""
                        gpu = [(rows[(size, w, g)]["cost"]["usd_per_task"], g) for g in GPU[prec] if rows.get((size, w, g)) and rows[(size, w, g)].get("cost") and rows[(size, w, g)]["cost"].get("usd_per_task") is not None]
                        gpu = min(gpu) if gpu else (None, None)
                        nh = best(rows, size, w, nohbm[prec], lambda b: pr[b])
                        hbm_row = rows.get((size, w, "hbm-4" + sfx))
                        hbm = reprice(hbm_row, pr["hbm-4"]) if hbm_row and hbm_row.get("cost") and hbm_row["cost"].get("usd_per_task") is not None else None
                        spd = rows.get((size, w, "speed"))
                        spd = spd["cost"]["usd_per_task"] if spd and spd.get("cost") and spd["cost"].get("usd_per_task") is not None else None
                        res["cells"].append({"year": y, "corner": jname, "size": size, "workload": w, "precision": prec, "usd_hbm_four_stack": hbm, "usd_best_gpu": gpu[0], "best_gpu": gpu[1],
                                             "usd_best_no_hbm": nh[0], "best_no_hbm": nh[1], "usd_speed_first": spd,
                                             "no_hbm_over_gpu": nh[0] / gpu[0] if nh[0] and gpu[0] else None,
                                             "no_hbm_over_hbm": nh[0] / hbm if nh[0] and hbm else None,
                                             "no_hbm_over_speed": nh[0] / spd if nh[0] and spd else None})
    # the baseline: INV-26's own figures at its simulated prices
    for size in ("70b", "8b"):
        for w in WLS:
            for prec in (("bf16", "fp8") if size == "70b" else ("bf16",)):
                sfx = "-fp8" if prec == "fp8" else ""
                nh = min([(rows[(size, w, d)]["cost"]["usd_per_task"], d) for d in nohbm[prec] if rows.get((size, w, d)) and rows[(size, w, d)].get("cost") and rows[(size, w, d)]["cost"].get("usd_per_task") is not None] or [(None, None)])
                gpu = min([(rows[(size, w, g)]["cost"]["usd_per_task"], g) for g in GPU[prec] if rows.get((size, w, g)) and rows[(size, w, g)].get("cost") and rows[(size, w, g)]["cost"].get("usd_per_task") is not None] or [(None, None)])
                hb = rows.get((size, w, "hbm-4" + sfx))
                hb = hb["cost"]["usd_per_task"] if hb and hb.get("cost") and hb["cost"].get("usd_per_task") is not None else None
                res["baseline"][f"{size}|{w}|{prec}"] = {"no_hbm": nh[0], "best_no_hbm": nh[1], "gpu": gpu[0], "best_gpu": gpu[1], "hbm": hb,
                                                          "no_hbm_over_gpu": nh[0] / gpu[0] if nh[0] and gpu[0] else None, "no_hbm_over_hbm": nh[0] / hb if nh[0] and hb else None}
    cells = res["cells"]
    ok = [c for c in cells if c["no_hbm_over_gpu"] is not None]

    def rng(sel, key):
        v = [c[key] for c in sel if c[key] is not None]
        return [min(v), max(v)] if v else None
    s = {"cells_total": len(cells), "cells_with_both": len(ok), "no_hbm_beats_best_gpu": [c for c in ok if c["no_hbm_over_gpu"] < 1.0],
         "min_no_hbm_over_gpu": min(c["no_hbm_over_gpu"] for c in ok)}
    s["no_hbm_beats_best_gpu"] = [{k: c[k] for k in ("year", "corner", "size", "workload", "precision", "no_hbm_over_gpu")} for c in s["no_hbm_beats_best_gpu"]]
    for y in YEARS:
        for size in ("8b", "70b"):
            sel = [c for c in ok if c["year"] == y and c["size"] == size and c["precision"] == "bf16"]
            if sel:
                s[f"{y}_{size}_over_gpu"] = rng(sel, "no_hbm_over_gpu")
                s[f"{y}_{size}_over_hbm"] = rng(sel, "no_hbm_over_hbm")
        sel = [c for c in ok if c["year"] == y and c["size"] == "70b" and c["precision"] == "fp8"]
        s[f"{y}_70b_fp8_over_gpu"] = rng(sel, "no_hbm_over_gpu")
        s[f"{y}_70b_fp8_over_hbm"] = rng(sel, "no_hbm_over_hbm")
    for corner in CORNERS:
        sel = [c for c in ok if c["size"] == "8b" and c["corner"] == corner]
        s[f"8b_{corner}_over_gpu"] = rng(sel, "no_hbm_over_gpu")
    b = res["baseline"]
    s["baseline_8b_over_gpu"] = rng([v for k, v in b.items() if k.startswith("8b")], "no_hbm_over_gpu")
    s["baseline_8b_over_hbm"] = rng([v for k, v in b.items() if k.startswith("8b")], "no_hbm_over_hbm")
    s["baseline_70b_fp8_over_gpu"] = rng([v for k, v in b.items() if k.startswith("70b") and k.endswith("fp8")], "no_hbm_over_gpu")
    s["memory_choice_holds"] = all(c["no_hbm_over_hbm"] > 1.0 for c in ok if c["no_hbm_over_hbm"] is not None)
    res["summary"] = s
    return res


def x(v):
    return f"{v:.1f}x"


def render(R):
    S = R["summary"]
    L = ["# INV-35: INV-26's no-HBM comparison repriced with INV-33's memory prices (RQ-19)\n",
         "Generated by `scripts/inv35_nohbm_repriced.py` from `inv26_raw.json` and INV-33's price table into `inv35_nohbm_repriced.json`. Rung R4 (system-level simulation priced "
         "with a die-cost model; nothing measured on hardware). No simulator run was needed (0 runs): the sessions a cluster holds and the hours a task takes do not depend on "
         "what a gigabyte of memory costs, so every cell's simulated capacity stands and only the price of a device-hour changes (capital x new price / simulated price, plus the "
         "electricity as simulated).\n",
         "## Answer\n"]
    ok = S["no_hbm_beats_best_gpu"]
    L.append(f"**No no-HBM design beats the best GPU: {'holds' if not ok else 'does not hold'} at every memory price in the table.** Over {S['cells_with_both']} cells "
             f"(2026 and 2027, memory at the low, middle and high corner of INV-33, both models, both workloads, BF16 and FP8) the cheapest no-HBM design costs at least {S['min_no_hbm_over_gpu']:.2f} times the best GPU.\n")
    b8 = S["baseline_8b_over_gpu"]
    L.append(f"At 8B the cheapest no-HBM design costs {x(b8[0])} to {x(b8[1])} the best GPU at INV-26's assumed price rule (INV-26: 1.5x to 2.3x). With INV-33's prices it costs "
             + "; ".join(f"{S[f'{y}_8b_over_gpu'][0]:.1f}x to {S[f'{y}_8b_over_gpu'][1]:.1f}x in {y}" for y in YEARS) + ". By corner: "
             + ", ".join(f"{c} {S[f'8b_{c}_over_gpu'][0]:.1f}x to {S[f'8b_{c}_over_gpu'][1]:.1f}x" for c in CORNERS) + ".\n")
    f0 = S["baseline_70b_fp8_over_gpu"]
    L.append(f"At 70B in FP8 (the only no-HBM configuration that meets the 30 ms target) it costs {x(f0[0])} to {x(f0[1])} the best GPU at INV-26's rule (INV-26: 3.2x to 7.2x). With INV-33's prices: "
             + "; ".join(f"{S[f'{y}_70b_fp8_over_gpu'][0]:.1f}x to {S[f'{y}_70b_fp8_over_gpu'][1]:.1f}x in {y}" for y in YEARS) + ".\n")
    L.append("Against the four-stack HBM3e chip at the same memory corner: "
             + "; ".join(f"8B {S[f'{y}_8b_over_hbm'][0]:.1f}x to {S[f'{y}_8b_over_hbm'][1]:.1f}x in {y}" for y in YEARS)
             + f" (INV-26: {S['baseline_8b_over_hbm'][0]:.1f}x to {S['baseline_8b_over_hbm'][1]:.1f}x). The four-stack chip stays cheaper in every cell: {'yes' if S['memory_choice_holds'] else 'no'}.\n")
    L.append("## Cells\n")
    L.append("Cost per successful task (USD), cheapest no-HBM design, best GPU (simulated rental price) and four-stack chip; ratios of the no-HBM design.\n")
    L.append("| year | memory corner | model | workload | precision | best no-HBM | no-HBM $ | best GPU $ | four-stack $ | no-HBM / GPU | no-HBM / four-stack |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")

    def u(v):
        return "n/a" if v is None else f"${v:.4f}"

    def r(v):
        return "n/a" if v is None else f"{v:.2f}x"
    for c in R["cells"]:
        L.append(f"| {c['year']} | {c['corner']} | {MODEL[c['size']]} | {c['workload']} | {c['precision'].upper()} | {c['best_no_hbm'] or 'n/a'} | {u(c['usd_best_no_hbm'])} | {u(c['usd_best_gpu'])} | {u(c['usd_hbm_four_stack'])} | {r(c['no_hbm_over_gpu'])} | {r(c['no_hbm_over_hbm'])} |")
    L.append("\n## Memory tables used (USD per GB, low, middle, high)\n")
    L.append("| year | HBM3e | LPDDR5X | DDR5 |")
    L.append("|---|---|---|---|")
    for y, t in R["memory_tables"].items():
        L.append(f"| {y} | " + " | ".join(", ".join(f"${v:.1f}" for v in t[m]) for m in ("hbm3e", "lpddr5x", "ddr5")) + " |")
    L.append("\n## Limits\n")
    L.append("- The memory price is INV-33's table (cited, derived or assumed per entry there); the rest of the die-cost model is INV-29's, at 7 nm and the middle corner of every other input.\n"
             "- GPU rental prices and the speed-first SRAM design keep their simulated cost; a repriced GPU anchor moves the ratios by under 1% (INV-33).\n"
             "- No-HBM chips take LPDDR5X and DDR5 at the same corner; the four-stack chip takes the same corner of the HBM table, so a crossed corner (HBM low, LPDDR5X high) is the 1.7x to 9.0x range of INV-33 and is not repeated here.\n"
             "- A no-HBM design could spend its saved area and power differently; the variants keep INV-26's logic die and scale-up link.\n")
    return "\n".join(L) + "\n"


def main():
    R = build()
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(R, fh, indent=1, sort_keys=True)
        fh.write("\n")
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write(render(R))
    print(json.dumps(R["summary"], indent=1)[:3000])


if __name__ == "__main__":
    main()
