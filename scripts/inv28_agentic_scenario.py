#!/usr/bin/env python3
"""INV-28: scoring the lab's design points on the agentic scenario AGS-1 (rules: docs/agentic_scenario.md). Post-processing only; no simulation is run here.

Reads `results/investigation/inv28_raw.json` (a copy of the simulator's `examples/agentic_scenario.json`, written by
`examples/agentic_scenario.py --report`) and `inv28_prediction_2026-12-06.json` (committed before any run). Writes `inv28_agentic_scenario.json` and `.md`
(the md is generated from the JSON).

    python3 scripts/inv28_agentic_scenario.py

Rung R4 (system-level simulation; nothing measured on hardware). Per cell: the largest session count that meets the scenario's rules (INV-19's
bracketing probe, a measured run on each side), cost and energy per successful task at that count, the binding limit (INV-25's doubling test at
the first failing count), tokens per second per accelerator and per user. The two rankings (cost per successful task, tokens per second per
accelerator) are compared with Spearman's rank correlation and the largest move of a design. Ratios across cells use the geometric mean with the
min-max spread (H&P 1.8).
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv28_raw.json")
PRED = os.path.join(RES, "inv28_prediction_2026-12-06.json")
OUT_JSON = os.path.join(RES, "inv28_agentic_scenario.json")
OUT_MD = os.path.join(RES, "inv28_agentic_scenario.md")

MODEL = {"70b": "Llama-3-70B", "8b": "Llama-3-8B"}
SCEN = {"AGS-1I": "interactive turns (AGS-1I)", "AGS-1U": "unattended sessions (AGS-1U)"}
NAME = {"capacity": "capacity-first (4 HBM3e stacks)", "speed": "speed-first (SRAM + HBM)", "h100": "H100 (TP 4 instances)", "b200": "B200 (TP 2 instances)",
        "lp8": "no HBM: LPDDR5X x8", "lp8-tp8": "no HBM: LPDDR5X x8, 8 chips per instance", "lp8-tp8-fp8": "no HBM: LPDDR5X x8, 8 chips, FP8 weights",
        "gb10": "GB10 box (DGX Spark class)"}
SHORT = {"capacity": "capacity-hbm4"}
GPUS = ("h100", "b200")
NAMES = {"capacity": "capacity-hbm4"}


def ld(p):
    with open(p) as f:
        return json.load(f)


def gmean(xs):
    xs = [x for x in xs if x and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def ranks(vals, reverse=False):
    """1 = best; vals: dict key -> number (None excluded). Ties share the lower rank."""
    items = sorted(((v, k) for k, v in vals.items() if v is not None), reverse=reverse)
    out = {}
    for i, (v, k) in enumerate(items):
        out[k] = 1 + sum(1 for w, _ in items if (w > v if reverse else w < v))
    return out


def spearman(ra, rb):
    ks = [k for k in ra if k in rb]
    n = len(ks)
    if n < 3:
        return None
    d2 = sum((ra[k] - rb[k]) ** 2 for k in ks)
    return 1 - 6 * d2 / (n * (n * n - 1))


def binding(c):
    """INV-25's doubling test at the first failing count: the doubling that gives the highest share of calls inside the target. Where the count failed
    on the task deadline (AGS-1U: per-call attainment still met), the doubling that lowers the median task time most (by more than 2%) names the limit."""
    hi, cf = c.get("record_hi"), c.get("cf") or {}
    if not hi or not cf:
        return None
    base = hi.get("slo_attainment")
    names = {"kvcap": "memory capacity", "bw": "memory bandwidth", "flops": "compute"}
    if c["scenario"] == "AGS-1U" and c.get("light_p50_s") and base is not None and base >= 0.9 and hi["latency_p50"] > 1.25 * c["light_p50_s"]:
        lat = {k: v["latency_p50"] for k, v in cf.items() if v and v.get("latency_p50")}
        if not lat:
            return None
        best = min(lat, key=lat.get)
        gain = 100 * (1 - lat[best] / hi["latency_p50"])
        return {"named": names[best] if gain > 2 else "none of the three alone", "gain_points": round(gain, 1), "miss_slo": base, "test": "task deadline",
                "with": {names[k]: v for k, v in lat.items()}}
    got = {k: v["slo_attainment"] for k, v in cf.items() if v and v.get("slo_attainment") is not None}
    if not got or base is None:
        return None
    best = max(got, key=got.get)
    gain = 100 * (got[best] - base)
    return {"named": names[best] if gain > 0.5 else "none of the three alone", "gain_points": round(gain, 1), "miss_slo": base, "test": "per-call latency",
            "with": {names[k]: v for k, v in got.items()}}


def row(c):
    r = {"design": c["design"], "status": c["status"], "lo": c["lo"], "hi": c["hi"], "simulated": c["simulated"]}
    sc, rec = c.get("score"), c.get("record")
    if sc and sc.get("meets_slo") and rec:
        r.update(usd_per_task=sc["usd_total"], usd_capital=sc["usd_capital"], usd_energy=sc["usd_energy"], energy_kj=sc["energy_j"] / 1e3,
                 price_per_hour=sc["price_per_hour"], sessions_in_progress=rec["concurrent_sessions"], devices=rec["devices"],
                 chips_per_instance=rec.get("chips_per_instance"), tok_s_per_accelerator=rec["tok_s_device"], tok_s_user_p50=rec.get("tok_s_user_p50"),
                 slo_attainment=rec["slo_attainment"], task_stretch=c.get("task_stretch"), light_task_p50_s=c.get("light_p50_s"),
                 tool_share_light=(c.get("light") or {}).get("tool_wait_frac"))
        # the capital share of the cost per task: the cluster is held through tool waits
        r["capital_share"] = sc["usd_capital"] / sc["usd_total"] if sc["usd_total"] else None
    r["binding"] = binding(c)
    hi = c.get("record_hi")
    if hi and c["scenario"] == "AGS-1U" and c.get("light_p50_s"):
        r["first_fail_reason"] = ("task deadline" if hi.get("slo_attainment", 0) >= 0.9 and hi["latency_p50"] > 1.25 * c["light_p50_s"] else "per-call latency")
    elif hi:
        r["first_fail_reason"] = "per-call latency"
    return r


def build():
    raw = ld(RAW)
    pred = ld(PRED)
    cells = {}
    for c in raw["cells"]:
        cells.setdefault((c["scenario"], c["size"]), {})[c["design"]] = row(c)
    groups = []
    for (s, z), ds in sorted(cells.items(), key=lambda kv: (kv[0][1] != "70b", kv[0][0])):
        cost = {d: r.get("usd_per_task") for d, r in ds.items()}
        tps = {d: r.get("tok_s_per_accelerator") for d, r in ds.items()}
        tpu = {d: r.get("tok_s_user_p50") for d, r in ds.items()}
        rc, rt, ru = ranks(cost), ranks(tps, reverse=True), ranks(tpu, reverse=True)
        for d, r in ds.items():
            r["rank_cost"], r["rank_tokens"], r["rank_user"] = rc.get(d), rt.get(d), ru.get(d)
            r["rank_move"] = (rt[d] - rc[d]) if d in rc and d in rt else None
        moves = {d: r["rank_move"] for d, r in ds.items() if r["rank_move"] is not None}
        order_c = sorted(rc, key=lambda d: rc[d])
        order_t = sorted(rt, key=lambda d: rt[d])
        best_gpu = min((d for d in GPUS if cost.get(d)), key=lambda d: cost[d], default=None)
        groups.append({"scenario": s, "size": z, "key": f"{z}|{s}", "rows": ds, "order_by_cost": order_c, "order_by_tokens": order_t,
                       "spearman": spearman(rc, rt), "spearman_user": spearman(rc, ru),
                       "order_by_user": sorted(ru, key=lambda d: ru[d]),
                       "top_by_cost": order_c[0] if order_c else None, "top_by_tokens": order_t[0] if order_t else None,
                       "top_by_user": min(ru, key=ru.get) if ru else None, "max_move": max(moves.values(), key=abs) if moves else None,
                       "max_move_design": max(moves, key=lambda d: abs(moves[d])) if moves else None,
                       "best_gpu": best_gpu, "no_pass": [d for d, r in ds.items() if r["status"] == "no-pass"],
                       "unbracketed": [d for d, r in ds.items() if r["status"] == "unbracketed"],
                       "cost_vs_best_gpu": {d: cost[d] / cost[best_gpu] for d in cost if cost[d] and best_gpu}})
    # spread of each design's cost relative to the best GPU over the cells where both pass
    rel = {}
    for g in groups:
        for d, v in g["cost_vs_best_gpu"].items():
            rel.setdefault(d, []).append(v)
    spread = {d: {"gmean": gmean(v), "min": min(v), "max": max(v), "n": len(v)} for d, v in rel.items()}
    check = prediction_check(groups, pred)
    n_disagree = sum(1 for g in groups if g["max_move"] is not None and abs(g["max_move"]) >= 2)
    n_top = sum(1 for g in groups if g["top_by_cost"] != g["top_by_tokens"])
    n_top_u = sum(1 for g in groups if g["top_by_cost"] != g["top_by_user"])
    n_dl = sum(1 for g in groups for r in g["rows"].values() if r.get("first_fail_reason") == "task deadline" and "usd_per_task" in r and g["scenario"] == "AGS-1U")
    n_u = sum(1 for g in groups for r in g["rows"].values() if g["scenario"] == "AGS-1U" and "usd_per_task" in r)
    return {"meta": raw["meta"], "groups": groups, "cost_vs_best_gpu_spread": spread, "prediction_check": check,
            "finding": {"cells_with_a_move_of_2_or_more": n_disagree, "cells": len(groups), "cells_top_by_tokens_differs_from_top_by_cost": n_top,
                        "cells_top_by_user_speed_differs_from_top_by_cost": n_top_u, "unattended_passing_designs": n_u, "unattended_designs_set_by_deadline": n_dl,
                        "spearman": {g["key"]: g["spearman"] for g in groups}}}


def prediction_check(groups, pred):
    out = {"cost_rank": {}, "no_pass": {}, "finding": None, "binding": {}}
    fam = {"capacity": "capacity-hbm4", "h100": "h100", "b200": "b200", "speed": "speed", "gb10": "gb10"}
    for g in groups:
        for d, r in g["rows"].items():
            b = (r.get("binding") or {}).get("named")
            if b is None or r["status"] != "bracketed":
                continue
            f = fam.get(d, "lp-variants")
            out["binding"].setdefault(f, {}).setdefault(b, 0)
            out["binding"][f][b] += 1
    out["no_pass"] = {f"{g['key']}|{d}": r["status"] for g in groups for d, r in g["rows"].items() if r["status"] == "no-pass"}
    alias = {"capacity-hbm4": "capacity"}
    for g in groups:
        p = [alias.get(x, x) for x in pred["cost_rank_prediction"].get(g["key"], [])]
        got = g["order_by_cost"]
        pp = [x for x in p if x in got]
        gg = [x for x in got if x in pp]
        same_pos = sum(1 for a, b in zip(pp, gg) if a == b)
        out["cost_rank"][g["key"]] = {"predicted": p, "got": got, "same_position": same_pos, "of": len(pp), "exact": pp == gg,
                                      "first_correct": bool(pp and gg and pp[0] == gg[0])}
    return out


def usd(x):
    return "n/a" if x is None else f"${x:.4f}" if x < 0.1 else f"${x:.3f}" if x < 1 else f"${x:.2f}"


def fx(x, d=2):
    return "n/a" if x is None else f"{x:.{d}f}x"


def render(D):
    m = D["meta"]
    L = ["# INV-28: the agentic scenario AGS-1, scored on the lab's design points", "",
         "Generated by `scripts/inv28_agentic_scenario.py` from `inv28_raw.json`. Rung R4 (system-level simulation; nothing measured on hardware). Rules: `docs/agentic_scenario.md`.", "",
         "## Method", "",
         f"- Two scenarios, one metric each: cost per successful task (and energy per successful task) at the largest session count that meets the rules. AGS-1I: TraceLab interactive turns, 2 s to the first token of every call but a session's first call ({m['first_call_ttft_s']:g} s), 30 ms a token, {m['slo_target'] * 100:.0f}% of calls. AGS-1U: TraceLab unattended sessions, 2 s, 30 ms, {m['slo_target'] * 100:.0f}% of calls, and the median task time under load at most {m['deadline_factor']}x its light-load value (assumed).",
         "- Capacity is INV-19's bracketing probe: a measured run on each side of the count, no utilisation-law factor. Tool waits count in wall time; the cluster is held and idle power charged through them.",
         f"- Stack: INV-06's best (prefix caching, adaptive tool-wait KV policy, chunked prefill, FP8 KV); BF16 weights unless named FP8; seed 1. Price: the simulator's rule (H100 $3.00, B200 $5.00 per device-hour); the GB10 box is an assumed ${m['gb10_usd_per_hour']:.3f} an hour ($4,000 over three years); $0.08 per kWh, PUE 1.3.",
         "- The tokens-per-second-only ranking is by output tokens per second per accelerator at the same count (a Server-scenario-like view; MLPerf Server reports the highest rate meeting a per-request bound). Spearman's rank correlation compares the two rankings.", ""]
    for g in D["groups"]:
        L += [f"## {MODEL[g['size']]}, {SCEN[g['scenario']]}", "",
              "| design | status | sessions | accelerators | cost per task | energy per task (kJ) | capital share | tokens/s per accelerator | tokens/s per user | binding limit | rank by cost | rank by tokens/s per accelerator | rank by tokens/s per user |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for d, r in g["rows"].items():
            b = r.get("binding")
            if "usd_per_task" in r:
                L.append(f"| {NAME[d]} | {r['status']} | {r['sessions_in_progress']:.0f} | {r['devices']} | {usd(r['usd_per_task'])} | {r['energy_kj']:.1f} | {r['capital_share'] * 100:.0f}% | {r['tok_s_per_accelerator']:.0f} | {r['tok_s_user_p50']:.0f} | {(b or {}).get('named', 'n/a') if b else 'unbracketed'} | {r['rank_cost']} | {r['rank_tokens']} | {r['rank_user']} |")
            else:
                L.append(f"| {NAME[d]} | {r['status']} (no count of 4 or more sessions meets the rules) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | {(b or {}).get('named', 'n/a') if b else 'n/a'} | n/a | n/a | n/a |")
        sp = g["spearman"]
        L += ["", f"Order by cost per task: {', '.join(g['order_by_cost']) or 'none'}. Order by tokens/s per accelerator: {', '.join(g['order_by_tokens']) or 'none'}. Order by tokens/s per user: {', '.join(g['order_by_user']) or 'none'}. "
              f"Spearman rank correlation with cost: {'n/a' if sp is None else f'{sp:.2f}'} (per accelerator), {'n/a' if g['spearman_user'] is None else f'{g['spearman_user']:.2f}'} (per user); largest move {g['max_move']} places ({g['max_move_design']}).", ""]
    L += ["## Cost per task against the best GPU, over the cells where both pass (geometric mean, min-max)", "", "| design | geometric mean | min | max | cells |", "|---|---|---|---|---|"]
    for d, s in D["cost_vs_best_gpu_spread"].items():
        L.append(f"| {NAME[d]} | {fx(s['gmean'])} | {fx(s['min'])} | {fx(s['max'])} | {s['n']} |")
    f = D["finding"]
    L += ["", "## The finding", "", f"- The design ranked first by tokens/s per accelerator is not the cheapest per successful task in {f['cells_top_by_tokens_differs_from_top_by_cost']} of {f['cells']} cells; the design with the highest tokens/s per user is not the cheapest in {f['cells_top_by_user_speed_differs_from_top_by_cost']} of {f['cells']}.",
          f"- The two rankings by tokens/s per accelerator and by cost differ by two places or more for at least one design in {f['cells_with_a_move_of_2_or_more']} of {f['cells']} cells.",
          f"- In AGS-1U the task deadline, not the per-call latency rule, sets the session count of {f['unattended_designs_set_by_deadline']} of {f['unattended_passing_designs']} passing designs.", "",
          "## Prediction check (committed before any run)", ""]
    for k, v in D["prediction_check"]["cost_rank"].items():
        L.append(f"- {k}: predicted {', '.join(v['predicted'])}; got {', '.join(v['got'])}; same position {v['same_position']} of {v['of']}; cheapest design predicted correctly: {'yes' if v['first_correct'] else 'no'}.")
    L += ["", "Binding limits found (design family: limit, count of bracketed cells):"]
    for fam_, v in D["prediction_check"]["binding"].items():
        L.append(f"- {fam_}: " + ", ".join(f"{k} {n}" for k, n in sorted(v.items())))
    return "\n".join(L) + "\n"


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1)
    with open(OUT_MD, "w") as f:
        f.write(render(D))
    print("wrote", OUT_JSON)


if __name__ == "__main__":
    main()
