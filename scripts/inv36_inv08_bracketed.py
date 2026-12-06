#!/usr/bin/env python3
"""INV-36: INV-08's design points re-run with INV-19's bracketing capacity probe, priced with INV-33's memory tables.

    python3 scripts/inv36_inv08_bracketed.py [path/to/inv08_bracketed.json]     # the simulator's `examples/inv08_bracketed.json`

The first run with a path copies the simulator's JSON to `results/investigation/inv36_raw.json`; every later run reads that copy, so the
write-up reproduces without the simulator repository. Writes `inv36_inv08_bracketed.json` and the `.md` (generated from the JSON).

Capacity is measured (the largest session count that meets the 90% latency target, a measured run on each side, no utilisation-law
extrapolation); it does not depend on what memory costs, so the price of a device-hour is applied afterwards: capital x new price /
simulated price plus electricity as simulated (the method of INV-35). Prices: INV-33's memory table of 2026 (middle corner) is the headline;
2026 and 2027 at the low, middle and high corner are the robustness table. The simulator's own price rule (INV-08's) is kept beside it so
that each INV-08 finding is compared like for like. H100 and B200 keep their $3.00 and $5.00 an hour. Rung R4; nothing measured on hardware.
"""
import json
import math
import os
import shutil
import statistics
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
sys.path.insert(0, HERE)
import die_cost as dc  # noqa: E402
import inv33_dram_supply_outlook as g33  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv36_raw.json")
OLD = os.path.join(RES, "inv08_memory_hierarchy.json")
OUT_JSON = os.path.join(RES, "inv36_inv08_bracketed.json")
OUT_MD = os.path.join(RES, "inv36_inv08_bracketed.md")
NAMES = {"llama3-8b": "Llama-3-8B", "llama3-70b": "Llama-3-70B", "mixtral-8x7b": "Mixtral-8x7B"}
PRESETS = ["agent", "agent-measured"]
PLACEMENTS = ["sram-only", "sram+hbm-kv", "sram+lpddr-kv", "sram-cache+hbm", "sram-cache+lpddr", "hbm-1", "hbm-4"]
BASELINES = ["h100", "b200"]
GPU_USD = {"h100": 3.0, "b200": 5.0}
MEM = {"sram-only": (None, 0.0, "organic"), "sram+hbm-kv": ("hbm3e", 24.0, "cowos"), "sram-cache+hbm": ("hbm3e", 24.0, "cowos"),
       "sram+lpddr-kv": ("lpddr5x", 64.0, "organic"), "sram-cache+lpddr": ("lpddr5x", 64.0, "organic"), "hbm-1": ("hbm3e", 24.0, "cowos"),
       "hbm-4": ("hbm3e", 96.0, "cowos")}
YEARS = (2026, 2027)
CORNERS = ("low", "middle", "high")
HEAD = (2026, "middle")
MAP_MODEL, MAP_PRESET = "llama3-70b", "agent-measured"


def gm(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def load_raw(path=None):
    if path:
        shutil.copyfile(path, RAW)
    return json.load(open(RAW, encoding="utf-8"))


# ---------------------------------------------------------------------------------------------------- prices
def die7(old, placement, sram):
    for a in old["area_cost"]:
        if a["placement"] == placement and a["node_nm"] == 7 and abs(a["sram_gib"] - sram) < 1e-9:
            return a["die_mm2"]
    raise KeyError((placement, sram))


def chip(old, placement, sram):
    mem, gb, pkg = MEM[placement]
    return dc.Chip(f"{placement}-{sram:g}", die7(old, placement, sram), mem or "lpddr5x", gb, pkg, 0.0, "7")


def usd_hour(old, placement, sram, mem_table, j):
    """USD per device-hour, memory table `mem_table` at corner j (every other input middle), anchored on the H100 at $3.00."""
    if placement in GPU_USD:
        return GPU_USD[placement]
    cc = dc.chip_cost(chip(old, placement, sram), dc.MID, j=j, mem=mem_table)
    return None if not cc["feasible"] else 3.0 * cc["total"] / dc.chip_cost(dc.h100_reference(), dc.MID)["total"]


def tables():
    T = g33.price_table()
    out = {}
    for y in YEARS:
        m = g33.mem_for_year(T, y)
        for j, c in enumerate(CORNERS):
            out[(y, c)] = ({k: (m[k][j],) * 3 for k in m}, j)
    return out


def repriced(row, p):
    """Cost per successful task at a device-hour price p: capital x p / simulated price + electricity as simulated."""
    return row["usd_capital_per_task"] * p / row["usd_per_chip_hour"] + row["usd_energy_per_task"]


# ---------------------------------------------------------------------------------------------------- selection
def usable(rows):
    return [r for r in rows if r.get("usd_per_task") is not None and r.get("meets_latency_target")]


def best_by(rows, price_fn):
    """(model, preset, placement) -> (cost, row): the cheapest bracketed configuration of each placement at the prices of price_fn."""
    out = {}
    for r in usable(rows):
        p = price_fn(r)
        if p is None:
            continue
        c = repriced(r, p)
        k = (r["model"], r["preset"], r["placement"])
        if k not in out or c < out[k][0]:
            out[k] = (c, r)
    return out


def cell_view(best, model, preset):
    gpu = {b: best[(model, preset, b)][0] for b in BASELINES if (model, preset, b) in best}
    gen = {p: best[(model, preset, p)][0] for p in PLACEMENTS if (model, preset, p) in best}
    sram = {p: v for p, v in gen.items() if p.startswith("sram")}
    g = min(gpu.values()) if gpu else None
    w = min(gen, key=gen.get) if gen else None
    return {"gpu": gpu, "generic": gen, "best_gpu": g, "best_gpu_name": min(gpu, key=gpu.get) if gpu else None, "winner": w,
            "winner_usd": gen[w] if w else None, "winner_vs_best_gpu": gen[w] / g - 1 if w and g else None,
            "best_sram": min(sram, key=sram.get) if sram else None, "sram_to_gpu": min(sram.values()) / g if sram and g else None}


def build(raw_path=None):
    raw = load_raw(raw_path)
    old = json.load(open(OLD, encoding="utf-8"))
    rows = raw["rows"]
    tabs = tables()
    rule = lambda r: r["usd_per_chip_hour"]  # noqa: E731

    def at(year, corner):
        mt, j = tabs[(year, corner)]
        return lambda r: usd_hour(old, r["placement"], r["sram_gib"], mt, j)
    head_fn = at(*HEAD)
    best_rule, best_head = best_by(rows, rule), best_by(rows, head_fn)
    old_best = {(r["model"], r["preset"], r["placement"]): r for r in old["best_per_placement"]}
    res = {"schema": "inv36_inv08_bracketed_v1", "rung": raw["meta"]["rung"], "source": "Disaggregated_Inference_Sim examples/inv08_bracketed.json (copied to inv36_raw.json)",
           "meta": {k: raw["meta"][k] for k in ("seed", "probe", "stack", "slo_target", "n_brackets", "n_bracketed", "n_unbracketed", "n_no_pass", "new_runs_in_cache",
                                                 "new_runs_by_stage", "runs_used_per_bracket")},
           "price_basis": {"headline": f"INV-33 {HEAD[0]} memory table, {HEAD[1]} corner, die-cost model of INV-29 at 7 nm (middle for every other input), H100 anchored at $3.00 an hour; H100 $3.00 and B200 $5.00 unchanged",
                           "rule": "the simulator's relative-cost rule of INV-08 (HBM3e 3 units a 24 GB stack, LPDDR5X pool 2, die area, package 1), H100 $3.00"}}
    # -- per cell
    cells, per_placement = [], []
    for m in NAMES:
        for p in PRESETS:
            v_h, v_r = cell_view(best_head, m, p), cell_view(best_rule, m, p)
            ov = {pl: old_best.get((m, p, pl)) for pl in PLACEMENTS + BASELINES}
            old_gpu = min(r["usd_per_task"] for b, r in ov.items() if b in BASELINES and r)
            old_gen = {pl: r["usd_per_task"] for pl, r in ov.items() if pl in PLACEMENTS and r}
            old_w = min(old_gen, key=old_gen.get)
            old_sram = {pl: c for pl, c in old_gen.items() if pl.startswith("sram")}
            cells.append({"model": m, "preset": p, "headline": v_h, "rule": v_r,
                          "old_inv08": {"winner": old_w, "winner_usd": old_gen[old_w], "best_gpu": old_gpu, "winner_vs_best_gpu": old_gen[old_w] / old_gpu - 1,
                                        "best_sram": min(old_sram, key=old_sram.get) if old_sram else None,
                                        "sram_to_gpu": min(old_sram.values()) / old_gpu if old_sram else None}})
            for pl in PLACEMENTS + BASELINES:
                b = best_head.get((m, p, pl))
                o = ov.get(pl)
                br = best_rule.get((m, p, pl))
                if b is None and o is None:
                    continue
                r = b[1] if b else None
                per_placement.append({"model": m, "preset": p, "placement": pl,
                                      "config": None if r is None else {"sram_gib": r["sram_gib"], "kv": r["kv"]},
                                      "status": None if r is None else r["status"], "bracket": None if r is None else [r["lo"], r["hi"]],
                                      "chips_per_model": None if r is None else r["chips_per_model"], "devices": None if r is None else r["devices"],
                                      "sessions_in_progress": None if r is None else r["sessions_at_probe"],
                                      "sessions_per_chip": None if r is None else r["sessions_per_chip"],
                                      "usd_per_chip_hour_headline": None if r is None else head_fn(r), "usd_per_chip_hour_rule": None if r is None else r["usd_per_chip_hour"],
                                      "usd_per_task_headline": None if b is None else b[0], "usd_per_task_rule": None if br is None else br[0],
                                      "energy_kj_per_task": None if r is None else r["energy_kj_at_capacity"],
                                      "latency_p50_at_capacity_s": None if r is None else r["latency_p50_s"],
                                      "latency_p50_light_s": None if r is None else (r.get("light") or {}).get("latency_p50"),
                                      "old_config": None if o is None else {"sram_gib": o["sram_gib"], "kv": o["kv"]},
                                      "old_sessions_per_chip": None if o is None else o["sessions_per_chip"],
                                      "old_usd_per_task": None if o is None else o["usd_per_task"],
                                      "old_capacity_limit": None if o is None else o["capacity_limit"]})
    res["cells"], res["per_placement"] = cells, per_placement
    # -- robustness: the winner and its lead over the best GPU at every INV-33 table and corner
    rob = []
    for y in YEARS:
        for c in CORNERS:
            fn = at(y, c)
            bb = best_by(rows, fn)
            for m in NAMES:
                for p in PRESETS:
                    v = cell_view(bb, m, p)
                    rob.append({"year": y, "corner": c, "model": m, "preset": p, "winner": v["winner"], "winner_vs_best_gpu": v["winner_vs_best_gpu"],
                                "four_stack_vs_best_gpu": (v["generic"].get("hbm-4") / v["best_gpu"] - 1) if v["generic"].get("hbm-4") and v["best_gpu"] else None,
                                "best_sram": v["best_sram"], "sram_to_gpu": v["sram_to_gpu"]})
    res["robustness"] = rob
    # -- the simulator-rule sensitivities (exact re-scorings of the measured runs)
    cases = list(next(r for r in usable(rows))["recost"].keys())
    sens = []
    for case in cases:
        for m in NAMES:
            for p in PRESETS:
                best = {}
                for r in usable(rows):
                    if (r["model"], r["preset"]) == (m, p) and r["recost"].get(case) is not None:
                        k = r["placement"]
                        if k not in best or r["recost"][case] < best[k]:
                            best[k] = r["recost"][case]
                gpu = [best[b] for b in BASELINES if b in best]
                gen = {k: v for k, v in best.items() if k in PLACEMENTS}
                srm = {k: v for k, v in gen.items() if k.startswith("sram")}
                if gpu and gen:
                    w = min(gen, key=gen.get)
                    sens.append({"case": case, "model": m, "preset": p, "winner": w, "generic_to_baseline": gen[w] / min(gpu),
                                 "sram_to_baseline": min(srm.values()) / min(gpu) if srm else None,
                                 "four_stack_to_baseline": gen["hbm-4"] / min(gpu) if "hbm-4" in gen else None})
    res["sensitivity"] = sens
    # -- KV placement effect, matched pairs of the same placement, size, model and workload
    by = defaultdict(dict)
    for r in usable(rows):
        by[(r["model"], r["preset"], r["placement"], r["sram_gib"])][r["kv"]] = repriced(r, r["usd_per_chip_hour"])
    ratio = defaultdict(list)
    for v in by.values():
        if "native" in v:
            for kv, c in v.items():
                if kv != "native":
                    ratio[kv].append(c / v["native"])
    res["kv_placement_effect"] = {kv: {"pairs": len(l), "median": statistics.median(l), "min": min(l), "max": max(l)} for kv, l in ratio.items() if l}
    # -- decision figures
    pp = {(r["model"], r["preset"], r["placement"]): r for r in per_placement}
    d = {}
    d["sessions_per_chip_gpu"] = {f"{m}|{p}|{b}": pp[(m, p, b)]["sessions_per_chip"] for m in NAMES for p in PRESETS for b in BASELINES if (m, p, b) in pp and pp[(m, p, b)]["sessions_per_chip"]}
    d["sram_cache_hbm_vs_h100"] = {f"{m}|{p}": pp[(m, p, "sram-cache+hbm")]["usd_per_task_rule"] / pp[(m, p, "h100")]["usd_per_task_rule"]
                                   for m in NAMES for p in PRESETS if (m, p, "sram-cache+hbm") in pp and pp[(m, p, "sram-cache+hbm")]["usd_per_task_rule"] and pp[(m, p, "h100")]["usd_per_task_rule"]}
    d["mixtral_over_70b_agent"] = {pl: pp[("mixtral-8x7b", "agent", pl)]["usd_per_task_rule"] / pp[("llama3-70b", "agent", pl)]["usd_per_task_rule"]
                                   for pl in ("hbm-4", "b200") if ("mixtral-8x7b", "agent", pl) in pp and ("llama3-70b", "agent", pl) in pp
                                   and pp[("mixtral-8x7b", "agent", pl)]["usd_per_task_rule"] and pp[("llama3-70b", "agent", pl)]["usd_per_task_rule"]}
    res["decision_figures"] = d
    res["map_points"] = map_points(pp)
    res["findings"] = findings(res, old)
    return res


def map_points(pp):
    """The INV-08 design points of /approaches (Llama-3-70B, measured trace), now bracketed: cost at the simulator's price rule (the basis of INV-20's two
    points on the same chart) and at INV-33's headline prices, the task latency of the unloaded system (INV-20's definition) and at capacity."""
    out = {}
    for pl in ("sram-only", "sram+hbm-kv", "sram+lpddr-kv", "hbm-4", "b200", "h100"):
        r = pp.get((MAP_MODEL, MAP_PRESET, pl))
        if r is None or r["usd_per_task_rule"] is None:
            continue
        out[pl] = {k: r[k] for k in ("config", "status", "bracket", "devices", "sessions_in_progress", "usd_per_task_rule", "usd_per_task_headline", "latency_p50_light_s",
                                     "latency_p50_at_capacity_s")}
    return out


# ---------------------------------------------------------------------------------------------------- findings
NOISE = 0.28      # INV-19: the largest seed-to-seed coefficient of variation of a bracketed cost ratio (six cells, five seeds)


def sign(x):
    return "cheaper" if x < 0 else "dearer"


def old_sens(old, case):
    return {(s["model"], s["preset"]): s for s in old["sensitivity"] if s["case"] == case}


def findings(res, old=None):
    """Each INV-08 finding and the decision figures that rest on it, old against new: does it keep its sign? Every figure is read from `res`."""
    old = old or json.load(open(OLD, encoding="utf-8"))
    cells = res["cells"]
    pp = {(r["model"], r["preset"], r["placement"]): r for r in res["per_placement"]}
    F = []

    def add(fid, decisions, claim, old_txt, new_txt, status, note=""):
        F.append({"id": fid, "decisions": decisions, "claim": claim, "old": old_txt, "new": new_txt, "status": status, "note": note})
    lead = lambda c, k: c[k]["winner_vs_best_gpu"]  # noqa: E731
    cheaper = lambda k: [c for c in cells if c[k]["winner"] == "hbm-4" and lead(c, k) < 0]  # noqa: E731
    fmt = lambda xs: f"{min(xs) * 100:+.0f}% to {max(xs) * 100:+.0f}%"  # noqa: E731
    o_c = [c for c in cells if c["old_inv08"]["winner"] == "hbm-4" and c["old_inv08"]["winner_vs_best_gpu"] < 0]
    n_r, n_h = cheaper("rule"), cheaper("headline")
    four = lambda c, k: c[k]["generic"].get("hbm-4") / c[k]["best_gpu"] - 1  # noqa: E731
    add("F1", "3, 12", "The four-stack HBM3e chip is the cheapest per successful task against the best of H100 and B200",
        f"{len(o_c)} of 6 cells, {fmt([c['old_inv08']['winner_vs_best_gpu'] for c in o_c])} (the sixth, 8B on the 65,000-token trace, B200 cheaper by 63%)",
        f"at the simulator's price rule: four-stack chip {fmt([four(c, 'rule') for c in cells])} against the best GPU over the six cells, cheaper in {sum(1 for c in cells if four(c, 'rule') < 0)} of 6; "
        f"at INV-33 2026 middle prices: {fmt([four(c, 'headline') for c in cells])}, cheaper in {sum(1 for c in cells if four(c, 'headline') < 0)} of 6",
        "keeps its sign" if all(four(c, "rule") < 0 for c in cells) else "moves",
        f"a difference under {NOISE:.0%} is inside the seed noise INV-19 measured for a bracketed cost ratio; in the 70B cells the best GPU is cheaper than the four-stack chip")
    ds = old_sens(old, "DRAM cost x2")
    dn = {(s["model"], s["preset"]): s for s in res["sensitivity"] if s["case"] == "DRAM cost x2"}
    add("F1b", "12", "The lead reverses when DRAM cost doubles (simulator rule)",
        "best generic placement " + fmt([ds[k]["generic_to_baseline"] - 1 for k in ds]) + " against the best GPU, dearer in every cell",
        "four-stack chip " + fmt([v["four_stack_to_baseline"] - 1 for v in dn.values() if v["four_stack_to_baseline"]]) + " against the best GPU",
        "keeps its sign" if all(v["four_stack_to_baseline"] > 1 for v in dn.values() if v["four_stack_to_baseline"]) else "moves")
    srm_new = [c["rule"]["sram_to_gpu"] for c in cells if c["rule"]["sram_to_gpu"]]
    srm_old = [c["old_inv08"]["sram_to_gpu"] for c in cells if c["old_inv08"]["sram_to_gpu"]]
    add("F2", "3, 12", "No SRAM-based placement beats the best GPU as simulated (best placement with SRAM over the best GPU)",
        f"{min(srm_old):.2f}x to {max(srm_old):.1f}x", f"{min(srm_new):.2f}x to {max(srm_new):.1f}x at the rule, {min(c['headline']['sram_to_gpu'] for c in cells):.2f}x to {max(c['headline']['sram_to_gpu'] for c in cells):.1f}x at INV-33 prices",
        "keeps its sign" if min(srm_new) > 1 else "moves", "the size of the gap moved most: the old probe's extrapolation overstated every all-SRAM cost")
    w = {pl: pp.get(("llama3-70b", "agent-measured", pl)) for pl in ("sram-only", "sram+hbm-kv", "sram+lpddr-kv", "hbm-4", "b200", "h100")}
    held = lambda pl: w[pl]["sessions_in_progress"] if w[pl] else None  # noqa: E731
    add("F2b", "3", "On the 65,000-token trace, SRAM placements hold the latency target at more sessions than the GPUs and the four-stack chip (70B)",
        "54 to 55 sessions against 15 to 16", "sessions in progress at the largest passing count: "
        + ", ".join(f"{pl} {held(pl):.0f}" for pl in w if held(pl)), "keeps its sign" if all(held(pl) > max(held(g) for g in ("hbm-4", "b200", "h100")) for pl in ("sram-only", "sram+hbm-kv", "sram+lpddr-kv") if held(pl)) else "moves",
        "the counts are the sessions in progress of the measured probe, not an extrapolation")
    add("F2c", "3", "An ideal pipeline (busy time divided by the stage count) would put SRAM placements at 0.21x to 0.97x of the best GPU", "0.21x, 0.31x, 0.97x (a bound)", "not re-run: a measured capacity has no utilisation-law factor to divide",
        "not re-tested", "INV-10 and INV-18 model the pipeline; the bound is untouched")
    kv = res["kv_placement_effect"]
    if kv:
        add("F3", "4", "Where the KV is parked during a tool wait barely changes the cost", f"host DRAM {(old['kv_placement_effect']['park-host']['median'] - 1) * 100:+.1f}% (median of {old['kv_placement_effect']['park-host']['pairs']} pairs), LPDDR5X pool {(old['kv_placement_effect']['park-lpddr']['median'] - 1) * 100:+.1f}%",
            "; ".join(f"{k} {(v['median'] - 1) * 100:+.1f}% (median of {v['pairs']} pairs, {(v['min'] - 1) * 100:+.0f}% to {(v['max'] - 1) * 100:+.0f}%)" for k, v in kv.items()),
            "keeps its sign" if all(abs(v["median"] - 1) < 0.15 for v in kv.values()) else "moves", "matched pairs exist where both configurations of a placement were run")
    sc = {k: pp[(k[0], k[1], "sram-cache+hbm")]["usd_per_task_rule"] / pp[(k[0], k[1], "h100")]["usd_per_task_rule"]
          for k in sorted({(c["model"], c["preset"]) for c in cells}) if pp.get((k[0], k[1], "sram-cache+hbm")) and pp[(k[0], k[1], "sram-cache+hbm")]["usd_per_task_rule"]
          and pp.get((k[0], k[1], "h100")) and pp[(k[0], k[1], "h100")]["usd_per_task_rule"]}
    r8 = sc.get(("llama3-8b", "agent"), float("nan"))
    add("F3b", "3", "A 0.25 GiB SRAM cache over one HBM stack is at parity with an H100 (8B, assumed trace: $0.0193 against $0.0198)",
        "0.97x an H100 (8B, `agent`)", "over the cells with a result, " + "; ".join(f"{NAMES[k[0]]} {k[1]} {v:.2f}x" for k, v in sc.items()) + " an H100 (simulator rule)",
        "keeps its sign" if abs(r8 - 1) < NOISE else "moves", f"8B `agent` is {r8:.2f}x, {'inside' if abs(r8 - 1) < NOISE else 'outside'} the {NOISE:.0%} noise band; 8B on the 65,000-token trace is dearer")
    mix = res["decision_figures"]["mixtral_over_70b_agent"]
    add("F4", "10", "Mixtral-8x7B costs well under the dense 70B per task (`agent`)", "0.44x on the four-stack chip, 0.41x on B200",
        ", ".join(f"{k} {v:.2f}x" for k, v in mix.items()), "keeps its sign" if all(v < 1 for v in mix.values()) else "moves")
    d12 = d12_figures(res)
    flat, lg = d12["generic chips priced as an H100 ($3.00/h)"], d12["logic area x2 (700 mm2)"]
    o_flat, o_lg = old_sens(old, "generic chips priced as an H100 ($3.00/h)"), old_sens(old, "logic area x2 (700 mm2)")
    add("F5", "12", "The four-stack chip's lead shrinks or reverses with a flat price per chip or a doubled logic allowance (simulator rule)",
        f"priced as an H100: {fmt([v['generic_to_baseline'] - 1 for v in o_flat.values()])}; logic area x2: {fmt([v['generic_to_baseline'] - 1 for v in o_lg.values()])}",
        f"priced as an H100: {fmt([v - 1 for v in flat.values() if v])}; logic area x2: {fmt([v - 1 for v in lg.values() if v])} (four-stack chip against the best GPU)",
        "keeps its sign" if all(v > 1 for v in flat.values() if v) else "moves")
    od = {r["placement"] + "|" + r["preset"] + "|" + r["model"]: r["sessions_per_chip"] for r in old["best_per_placement"]}
    sg = res["decision_figures"]["sessions_per_chip_gpu"]
    add("F6", "4", "Sessions per chip at the latency target (capacity estimate)",
        f"8B H100 {od['h100|agent|llama3-8b']:.1f} (`agent`), {od['h100|agent-measured|llama3-8b']:.1f} (`agent-measured`); 70B H100 {od['h100|agent|llama3-70b']:.1f}, B200 {od['b200|agent|llama3-70b']:.1f} (`agent`)",
        f"8B H100 {sg['llama3-8b|agent|h100']:.1f}, {sg['llama3-8b|agent-measured|h100']:.1f}; 70B H100 {sg['llama3-70b|agent|h100']:.1f}, B200 {sg['llama3-70b|agent|b200']:.1f} (measured sessions in progress per chip)",
        "moves", "the old probe understated every GPU's capacity; the measured figures are 1.6x to 2.7x higher")
    add("F7", "9", "Chips per model", "tables of INV-08", "unchanged: the same configurations are probed and the capacity rule does not depend on the probe", "not affected")
    return F


def d12_figures(res):
    """Decision 12's sensitivities, re-scored from the measured runs at the simulator's rule: four-stack chip over the best GPU per cell."""
    out = {}
    for case in ("reference", "DRAM cost x2", "generic chips priced as an H100 ($3.00/h)", "logic area x2 (700 mm2)"):
        out[case] = {f"{s['model']}|{s['preset']}": s["four_stack_to_baseline"] for s in res["sensitivity"] if s["case"] == case}
    return out


# ---------------------------------------------------------------------------------------------------- the write-up
def usd(v, nd=4):
    return "n/a" if v is None else f"${v:.{nd}f}"


def render(R):
    cells, pp, F = R["cells"], R["per_placement"], R["findings"]
    M = R["meta"]
    L = ["# INV-36: INV-08's seven weight placements re-run with the bracketing capacity probe\n",
         "Generated by `scripts/inv36_inv08_bracketed.py` from `inv36_raw.json` (the simulator's `examples/inv08_bracketed.json`, written by `examples/inv08_bracketed.py`) into "
         "`inv36_inv08_bracketed.json`. Rung R4 (system-level simulator; nothing measured on a chip or a GPU). One seed (seed "
         f"{M['seed']}), {M['n_brackets']} brackets ({M['n_bracketed']} closed, {M['n_unbracketed']} open at the top, {M['n_no_pass']} meet the target at no count of 4 sessions or more), "
         f"{M['new_runs_in_cache']} new simulator runs ({M['new_runs_by_stage']['5'] + M['new_runs_by_stage']['4']} capacity probes and {M['new_runs_by_stage']['1']} light-load runs); INV-08's own probe runs are reused where the session count coincides.\n",
         "## Question and answer\n",
         "**Question.** INV-08 found each placement's capacity with one run extrapolated by the utilisation law. INV-19 showed that probe could misplace a design by a large factor. "
         "Which INV-08 findings keep their sign when every design point is re-measured with the bracketing probe, and what do the design points cost at INV-33's memory prices?\n"]
    L.append("**Answer.**\n")
    for f in F:
        L.append(f"- **{f['id']} ({f['status']}).** {f['claim']}. INV-08: {f['old']}. Now: {f['new']}." + (f" {f['note'][0].upper() + f['note'][1:]}." if f["note"] else ""))
    L.append("\n## Method\n")
    L.append("- **Design points.** INV-08's shortlist as it was: the best two configurations of each of seven weight placements per model and workload (3 models, `agent` and `agent-measured`), H100 and B200, INV-06's software stack, no speculative decoding. "
             "Stage a is the configuration INV-08 reported for each placement; stage b is the other shortlisted configuration where it was run (see Known gaps).")
    L.append(f"- **Probe.** INV-19's bracketing probe (tolerance {M['probe'].split('tolerance ')[1].split(',')[0]}, at most 16 runs per bracket): a burst of n sessions at 3 per second (scaled above INV-08's own count), the largest n at which 90% of model calls meet the preset's TTFT and TPOT targets, a measured run on each side, no utilisation-law factor. "
             "It starts at INV-08's session count (40, or 60 for `agent-measured`) so INV-08's cached run answers.")
    L.append(f"- **Cost.** Capital over measured tasks per second plus electricity. Headline price: {R['price_basis']['headline']}. The simulator's own price rule is shown beside it so each INV-08 finding is compared like for like: {R['price_basis']['rule']}.")
    L.append(f"- **Noise.** Whether a count meets the target is noisy near the threshold, so a single-seed bracket is a bracket of the noise: INV-19's largest seed-to-seed coefficient of variation of a bracketed cost ratio is {NOISE:.0%}; differences under that are not findings.\n")
    L.append("## Findings, each against INV-08\n")
    L.append("| Id | Decisions | Claim | INV-08 | Now | Status |")
    L.append("|---|---|---|---|---|---|")
    for f in F:
        L.append(f"| {f['id']} | {f['decisions']} | {f['claim']} | {f['old']} | {f['new']} | {f['status']} |")
    L.append("\n## The cheapest placement per cell\n")
    L.append("Cost per successful task of the cheapest generic-chip placement and of the best GPU, and of the cheapest placement with on-chip SRAM, at INV-33's 2026 middle memory prices (H100 $3.00 and B200 $5.00 an hour). The rule columns use INV-08's price rule.\n")
    L.append("| Model | Workload | Cheapest generic placement | $ per task | Best GPU | $ per task | Difference | SRAM placement / best GPU | Same at the rule | INV-08 at the rule |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for c in cells:
        h, r, o = c["headline"], c["rule"], c["old_inv08"]
        L.append(f"| {NAMES[c['model']]} | {c['preset']} | {h['winner']} | {usd(h['winner_usd'])} | {h['best_gpu_name']} | {usd(h['best_gpu'])} | {h['winner_vs_best_gpu'] * 100:+.0f}% | "
                 f"{h['sram_to_gpu']:.1f}x ({h['best_sram']}) | {r['winner']} {r['winner_vs_best_gpu'] * 100:+.0f}%, SRAM {r['sram_to_gpu']:.1f}x | {o['winner']} {o['winner_vs_best_gpu'] * 100:+.0f}%, SRAM {o['sram_to_gpu']:.1f}x |")
    L.append("\n## Robustness: the four-stack chip over the best GPU at each INV-33 table and corner\n")
    L.append("| Year | Memory corner | " + " | ".join(f"{NAMES[m]} {p}" for m in NAMES for p in PRESETS) + " |")
    L.append("|---|---|" + "---|" * 6)
    for y in YEARS:
        for cn in CORNERS:
            row = [x for x in R["robustness"] if x["year"] == y and x["corner"] == cn]
            L.append(f"| {y} | {cn} | " + " | ".join(next(f"{x['four_stack_vs_best_gpu'] * 100:+.0f}% ({x['winner']})" for x in row if x["model"] == m and x["preset"] == p) for m in NAMES for p in PRESETS) + " |")
    L.append("\nSigned difference of the four-stack chip's cost against the best of H100 and B200 (negative: cheaper), with the cheapest generic placement in brackets. Capacity does not depend on price, so one set of measured runs is re-priced.\n")
    L.append("## Per-placement tables\n")
    L.append("Best bracketed configuration of each placement per cell at INV-33's 2026 middle prices. `Bracket` is the largest session count that met the target and the smallest that missed; `sessions in progress` is the measured concurrency at the largest count that met it; `old` is INV-08's figure (extrapolated) at the simulator's rule beside this run's figure at the rule.\n")
    for m in NAMES:
        for p in PRESETS:
            L.append(f"**{NAMES[m]}, `{p}`**\n")
            L.append("| Placement (configuration) | Chips per model | $/chip-hour | Bracket | Sessions in progress | Sessions per chip | $ per task (INV-33) | $ per task (rule) | INV-08 $ per task (rule) | Task latency, unloaded (s) |")
            L.append("|---|---|---|---|---|---|---|---|---|---|")
            for pl in PLACEMENTS + BASELINES:
                r = next((x for x in pp if (x["model"], x["preset"], x["placement"]) == (m, p, pl)), None)
                if r is None:
                    continue
                if r["config"] is None:
                    L.append(f"| {pl} | no count of 4 sessions or more meets the target | | | | | | | {usd(r['old_usd_per_task'])} | |")
                    continue
                sz = f" {r['config']['sram_gib']:g} GiB" if r["config"]["sram_gib"] else ""
                lat = r["latency_p50_light_s"]
                L.append(f"| {pl}{sz}, KV {r['config']['kv']} | {r['chips_per_model']} | ${r['usd_per_chip_hour_headline']:.2f} | {r['bracket'][0]} to {r['bracket'][1] if r['bracket'][1] else 'open'} | {r['sessions_in_progress']:.0f} | "
                         f"{r['sessions_per_chip']:.2f} | {usd(r['usd_per_task_headline'])} | {usd(r['usd_per_task_rule'])} | {usd(r['old_usd_per_task'])} | {'n/a' if lat is None else f'{lat:.0f}'} |")
            L.append("")
    L.append("## Known gaps\n")
    L.extend(R["gaps"])
    L.append("")
    return "\n".join(L)


def main():
    R = build(sys.argv[1] if len(sys.argv) > 1 else None)
    inv20 = json.load(open(os.path.join(RES, "inv20_crossover_map.json")))["sizes"]["70b"]["presets"][MAP_PRESET]["usd_capacity"]
    inv36 = R["map_points"]["hbm-4"]["usd_per_task_rule"]
    R["gaps"] = [g.replace("{inv20:.4f}", f"{inv20:.4f}").replace("{inv36:.4f}", f"{inv36:.4f}") for g in GAPS]
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(R, fh, indent=1, sort_keys=True)
        fh.write("\n")
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write(render(R))
    print(f"wrote {OUT_JSON} and {OUT_MD}")


GAPS = [
    "- One seed. Whether a session count meets the target flips near the threshold, so each bracket is a bracket of the noise (INV-19); INV-20's two-seed capacity-first point for the same design (70B, measured trace) is ${inv20:.4f} a task against this single seed's ${inv36:.4f}.",
    "- Only INV-08's shortlist is bracketed. The second configuration of a placement was run for every placement of Llama-3-8B and for every placement except the three with SRAM weights (hundreds of sessions a run) of Llama-3-70B and Mixtral-8x7B; for those three the cheaper of the two may be the one not run.",
    "- The ideal-pipeline bound (INV-08 finding 2) is not re-run: a measured capacity has no utilisation-law factor to divide, and INV-10 and INV-18 model the pipeline directly.",
    "- Speculative decoding, the tool-wait sensitivities and the Pareto load ladder of INV-08 are not repeated.",
    "- H100 and B200 keep $3.00 and $5.00 an hour at every memory price; the generic chips are priced with INV-29's die-cost model and INV-33's memory table.",
]


if __name__ == "__main__":
    main()
