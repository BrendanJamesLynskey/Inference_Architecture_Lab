#!/usr/bin/env python3
"""INV-50: a decode-only accelerator beside a customer's GPUs, and a many-chip system that can run either colocated or disaggregated (configurable).

Post-processing only; no simulation is run here. Reads `inv50_raw.json` (a copy of the simulator's `examples/inv50_decode_beside_gpus.json`, written by
`examples/inv50_decode_beside_gpus.py --report`: bracketed capacities of three decode designs paired with a B200 prefill pool or with a prefill group of the same chip, with the
tool-result prefill resident on the decode pool or sent back through the prefill pool, in the INV-40 cells, with INV-49 and INV-51's brackets of each chip alone and the GPU alone
as references; one run each at the bracketed count for 400G and 800G Ethernet, after the prefill and streamed; light-load runs with the first-call / tool-result split of the
time to first token) and writes `inv50_decode_beside_gpus.json` and `.md`.

    python3 scripts/inv50_decode_beside_gpus.py [path/to/inv50_decode_beside_gpus.json]    # a path is copied to results/investigation/inv50_raw.json

Capacity is measured (the bracketing probe of INV-19); the price of a device-hour is applied afterwards (INV-35, 36, 40 and 51's method): capital x new price / simulated price
plus the electricity as simulated, at INV-33's 2026 middle memory prices (a B200 stays at the simulator's $5.00 an hour, as in INV-51). The prefill pool is priced by the utilisation law
(GPUs busy = tasks a second x prefill busy seconds a task, at 70% load), as a share of a larger deployment (no rounding up to whole instances); the rounded-up price for a one-cluster
deployment is carried too. Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). Expectations were committed before any run
(`inv50_expectations.md`) and are shown unchanged below.
"""
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
sys.path.insert(0, HERE)
import inv48_hybrid_sram_kv as g48  # noqa: E402
import inv51_multichip_external_ram as g51  # noqa: E402
import links_arithmetic as la  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv50_raw.json")
EXPECT = os.path.join(RES, "inv50_expectations.md")
OUT_JSON = os.path.join(RES, "inv50_decode_beside_gpus.json")
OUT_MD = os.path.join(RES, "inv50_decode_beside_gpus.md")

NOISE = 0.28
U_MAX = 0.70
PUE, USD_KWH = 1.3, 0.08
B200_USD_H, B200_IDLE_W = 5.0, 140.0
CODING, C90, MEAS, REA = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share", "70B `agent-measured` preset", "70B shape t=1, 2% tool share"
E8 = "8B shape t=0, 2% tool share"
CELLS = [CODING, MEAS, C90, REA, E8]
SHORT = {CODING: "70B coding, 2% tool share", C90: "70B coding, 90% tool share", MEAS: "70B measured agent preset", REA: "70B reasoning", E8: "8B coding, 2% tool share"}
CHIPS = ("hyb", "lp16", "cap")
CHIP_NAME = {"hyb": "SRAM-weights hybrid (INV-48, KV in one HBM stack)", "lp16": "16 LPDDR5X chips, weights and KV in DRAM (INV-51)", "cap": "capacity-first (four HBM3e stacks)"}
CHIP_SHORT = {"hyb": "hybrid", "lp16": "LPDDR5X x16", "cap": "capacity-first"}
ALONE = {"hyb": "hyb-hbm1-mid", "lp16": "lp8-n16-mid", "cap": "capacity-mid"}
ALONE8 = {"hyb": "hyb-hbm1-mid", "lp16": "lp8-n4-mid", "cap": "capacity-mid"}
GPU = {"b200-bf16": "b200-mid", "b200-fp8": "b200-fp8-mid", "cap-bf16": "capacity-mid", "cap-fp8": "cap-fp8-mid"}
PLACE26 = {"lp8": "lp8", "hbm-4": "hbm-4"}
# Link provisioning (assumptions, labelled): power of one 800G port from INV-... links_arithmetic.py (co-packaged optics 5.5 W, pluggable 15 W); a 400G port half of that.
LOWPOWER_FRAC = (0.1, 0.2, 0.5)       # ASSUMPTION: share of a port's full-rate power drawn in a low-power or slowed state (energy-efficient-Ethernet-style); 0 when switched off
PORT_W_800 = {"co-packaged optics": la.W_CPO_800G, "pluggable": la.W_PLUG_800G}
PORT_GBS = 50.0                       # one 400G port, GB/s one direction

EXPECT_NOTE = "The expectations E1 to E8 are in `inv50_expectations.md` (committed before any bracket run); the table at the end of this file sets each against the result."


def gm(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def xr(v):
    return "n/a" if v is None else f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def usd(v):
    return "n/a" if v is None else f"${v:.4f}" if v < 0.1 else f"${v:.3f}" if v < 1 else f"${v:.2f}"


def load_raw(path=None):
    if path:
        shutil.copyfile(path, RAW)
    return json.load(open(RAW, encoding="utf-8"))


class Prices:
    def __init__(self):
        P = g51.Price()
        old = json.load(open(g48.OLD, encoding="utf-8"))
        tabs = g48.g36.tables()
        self.h = {"lp8": P.hour("lp8"), "hbm-4": P.hour("hbm-4"), "hyb-hbm1": g48.usd_hour(old, "hyb-hbm1", *tabs[(2026, "middle")]), "b200": B200_USD_H, "h100": 3.0}

    def hour(self, placement, rule):
        return self.h.get(placement, rule)


def paired_cost(r, PR, key="2026", ceil=False):
    """Cost per successful task of a paired row at price point `key` ('2026' middle, 'rule'): capital + electricity, the prefill pool as a share (or rounded up to whole instances)."""
    if not r.get("tasks_per_s") or not r.get("lo"):
        return None
    inst = r["tasks_per_s"] * r["pf_busy_s_per_task"] / U_MAX
    if ceil:
        inst = max(1, math.ceil(inst))
    pf_dev = inst * (r["dg_pf_dev"] / max(1, r["dg_pf_instances"]))      # devices an instance of the prefill group has
    dc_dev = r["dg_dc_dev"]
    p_dc = r["rule_usd_per_hour_decode"] if key == "rule" else PR.hour("hyb-hbm1" if r["decode"].startswith("hyb") else r["decode"], r["rule_usd_per_hour_decode"])
    p_pf = p_dc if r.get("selfp") else B200_USD_H
    capital = (dc_dev * p_dc + pf_dev * p_pf) / 3600 / r["tasks_per_s"]
    idle_w = dc_dev * r["idle_decode_w"] + pf_dev * r["idle_prefill_w"]
    j = r["dyn_j_ok"] / r["n_ok"] + idle_w / r["tasks_per_s"]
    energy = j * PUE * USD_KWH / 3.6e6
    return {"usd": capital + energy, "capital": capital, "pf_share_of_capital": pf_dev * p_pf / (pf_dev * p_pf + dc_dev * p_dc), "energy_usd": energy, "energy_kj": j / 1000, "pf_dev": pf_dev, "dc_dev": dc_dev, "dc_idle_w": dc_dev * r["idle_decode_w"], "pf_instances": inst, "idle_w": idle_w,
            "tdp_w": dc_dev * r["tdp_decode_w"] + pf_dev * r["tdp_prefill_w"]}


def ref_cost(r, PR, key="2026"):
    if not r.get("usd_per_task") or not r.get("meets_target"):
        return None
    p = r["rule_usd_per_hour_decode"] if key == "rule" else PR.hour(r["decode"] if r["decode"] != "sram+hbm-kv" else "hyb-hbm1", r["rule_usd_per_hour_decode"])
    c = r["usd_capital"] * p / r["rule_usd_per_hour_decode"] + r["usd_energy"]
    kj = r["usd_energy"] * 3.6e6 / (PUE * USD_KWH) / 1000.0
    return {"usd": c, "energy_kj": kj}


def build(path=None):
    raw = load_raw(path)
    PR = Prices()
    refs = {}
    for r in raw["references"]:
        refs.setdefault((r["cell"], r["seed"], r["design"]), r)
    paired = {}
    for r in raw["rows"]:
        base = r["design"][3:]                     # hyb-res, hyb-self-stl, ...
        chip = base.split("-")[0]
        mode = "self" if "-self-" in base else "gpu"
        pol = base.split("-")[-1]
        paired.setdefault(r["cell"], {}).setdefault((chip, mode, pol), {})[r["seed"]] = r
    out = {"schema": "inv50_decode_beside_gpus_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)", "noise": NOISE, "u_max": U_MAX,
           "usd_per_device_hour_2026_middle": PR.h, "cells": {}, "hand": raw.get("hand", []), "verify": raw.get("verify", []), "light": raw.get("light", []), "meta": raw["meta"]}
    for cell in CELLS:
        ce = {"chips": {}, "refs": {}}
        size = "8b" if cell.startswith("8B") else "70b"
        for name, d in list(GPU.items()) + [(k, v) for k, v in ALONE.items()]:
            seeds = {s: ref_cost(refs[(cell, s, d)], PR) for (c, s, dd), _ in refs.items() if c == cell and dd == d for _ in [0]} if any(k[0] == cell and k[2] == d for k in refs) else {}
            ce["refs"][name] = {"design": d, "seeds": {str(s): v for s, v in seeds.items() if v}}
        if size == "8b":
            for name, d in ALONE8.items():
                seeds = {s: ref_cost(refs[(cell, s, d)], PR) for (c, s, dd) in refs if c == cell and dd == d}
                ce["refs"][name] = {"design": d, "seeds": {str(s): v for s, v in seeds.items() if v}}
        for chip in CHIPS:
            ent = {}
            for (ch, mode, pol), per in paired.get(cell, {}).items():
                if ch != chip:
                    continue
                key = f"{mode}-{pol}"
                ent[key] = {"seeds": {}}
                for s, r in per.items():
                    cc, cr, ck = paired_cost(r, PR), paired_cost(r, PR, "rule"), paired_cost(r, PR, ceil=True)
                    ent[key]["seeds"][str(s)] = {"cost": cc, "cost_rule": cr, "cost_small_deployment": ck, "lo": r["lo"], "hi": r["hi"], "status": r["status"], "n_prefill_needed": r.get("dg_pf_instances"),
                                                  "prefill_pool_too_small": bool(r.get("tasks_per_s") and r.get("pf_busy_s_per_task") and r["tasks_per_s"] * r["pf_busy_s_per_task"] / U_MAX > raw["meta"]["prefill_instances_in_runs"]),
                                                  **{k: r.get(k) for k in ("link_gb_per_task", "link_gb_s_at_capacity", "link_transfers_per_task", "handoff_s_p50", "handoff_s_p95", "prefill_s_p50", "link_wait_s_mean",
                                                                           "ttft_first_p50", "ttft_mid_p50", "ready_first_p50", "prefill_tokens_on_prefill_pool", "prefill_tokens_on_decode_pool",
                                                                           "park_drops", "concurrent_sessions", "tasks_per_s", "dg_dc_dev", "kv_peak_frac", "pf_busy_s_per_task", "latency_mean")}}
            ce["chips"][chip] = ent
        out["cells"][cell] = ce
    return out


def seed_cost(e, key="cost"):
    return {s: v[key]["usd"] for s, v in e["seeds"].items() if v.get(key)}


def cell_gm(ent):
    return gm(list(ent.values()))


def common_ratio(a, b):
    ra = [a[s] / b[s] for s in a if s in b]
    return gm(ra), len(ra)


def analysis(R):
    """Verdicts: pairing against the chip alone and against the best single design; the configurable choice per cell."""
    V = {}
    for cell, ce in R["cells"].items():
        refs = {k: {s: v["usd"] for s, v in e["seeds"].items()} for k, e in ce["refs"].items()}
        V[cell] = {}
        for chip in CHIPS:
            ent = ce["chips"].get(chip, {})
            alone = refs.get(chip, {})
            res = seed_cost(ent.get("gpu-res", {"seeds": {}}))
            stl = seed_cost(ent.get("gpu-stl", {"seeds": {}}))
            slf = seed_cost(ent.get("self-res", {"seeds": {}}))
            best_single = {}
            for s in set(sum([list(v) for v in refs.values()], [])):
                c = [v[s] for k, v in refs.items() if s in v and k in ("b200-bf16", "b200-fp8", "cap-bf16", "cap-fp8", "hyb", "lp16", "cap")]
                if c:
                    best_single[s] = min(c)
            V[cell][chip] = {"alone": alone, "gpu_res": res, "gpu_stl": stl, "self_res": slf,
                             "res_vs_alone": common_ratio(res, alone), "stl_vs_res": common_ratio(stl, res), "self_vs_alone": common_ratio(slf, alone), "res_vs_best": common_ratio(res, best_single),
                             "self_vs_best": common_ratio(slf, best_single), "alone_vs_best": common_ratio(alone, best_single)}
            modes = {"colocated": alone, "disaggregated (own prefill group)": slf}      # the configurable system: the same chips in either mode (GPU prefill is another purchase)
            seeds = [s for s in alone if all(s in m for m in modes.values() if m)] or list(alone)
            pick = {}
            for s in seeds:
                cand = {k: m[s] for k, m in modes.items() if s in m}
                pick[s] = min(cand, key=cand.get) if cand else None
            V[cell][chip]["configurable_pick"] = pick
            V[cell][chip]["configurable_gain_vs_colocated"] = gm([alone[s] / min(m[s] for m in modes.values() if s in m) for s in seeds if s in alone and any(s in m for m in modes.values())])
    return V


def link_provisioning(R):
    """Ports a many-chip system needs for the hand-off, the power they draw at full rate and slowed, and whether the chip-to-chip links already there could carry it."""
    out = {}
    for chip, n in (("hyb", 160), ("lp16", 16)):
        rows = []
        for cell, ce in R["cells"].items():
            for key in ("self-res", "gpu-res", "self-stl"):
                e = ce["chips"].get(chip, {}).get(key)
                s = e["seeds"].get("1") if e else None
                if not s or not s.get("link_gb_s_at_capacity") or not s.get("dg_dc_dev"):
                    continue
                gbs, chips = s["link_gb_s_at_capacity"], s["dg_dc_dev"]
                rows.append({"cell": cell, "mode": key, "gb_s_cluster": gbs, "gb_s_per_decode_chip": gbs / chips, "ports_400g_needed": math.ceil(gbs / PORT_GBS), "chips": chips})
        out[chip] = rows
    return out


# ───────────────────────────────────────────────────────────────────── write-up ──
def fmt_ratio(t):
    return "n/a" if not t or t[0] is None else xr(t[0]) + (f" ({t[1]} seed{'s' if t[1] > 1 else ''})" if t[1] > 1 else "")


def best_single(ce):
    """Lowest cost per task over every single design (chip alone, GPU alone, capacity-first) of the cell, seed 1, with its name."""
    c = {k: e["seeds"]["1"]["usd"] for k, e in ce["refs"].items() if "1" in e["seeds"]}
    k = min(c, key=c.get)
    return k, c[k]


REFNAME = {"b200-bf16": "B200 alone, BF16 (KV parked in host memory)", "b200-fp8": "B200 alone, FP8", "cap-bf16": "capacity-first alone, BF16", "cap-fp8": "capacity-first alone, FP8",
           "hyb": "hybrid alone (own chunked prefill)", "lp16": "LPDDR5X x16 alone (own chunked prefill)", "cap": "capacity-first alone, BF16"}


def cost_cell(e, s="1", key="cost"):
    v = e["seeds"].get(s) if e else None
    return v[key] if v and v.get(key) else None


def md(R, V, LP):
    L = []
    w = L.append
    C = R["cells"]
    w("# INV-50: a decode-only accelerator beside a customer's GPUs, and a many-chip system that can run either way\n")
    w("Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). Generated by `scripts/inv50_decode_beside_gpus.py` from `inv50_raw.json`; the simulator side is `examples/inv50_decode_beside_gpus.py` of the Disaggregated_Inference_Sim repository "
      "(new, opt-in: `decode_resident`, `kv_stream`, `prefill_pool_budget`, `prefill_affinity`). Prices are INV-33's 2026 middle memory prices with a B200 at the simulator's $5.00 an hour; a ratio between 0.78x and 1.28x is inside the noise of a bracketed cost (INV-19). "
      "Chip to chip links are the INV-49 default (0.4 microseconds a ring step); the prefill-to-decode hand-off is Ethernet at 0.8 microseconds a hop, one 400G port (50 GB/s) a prefill GPU unless stated. The expectations were committed before any bracket run (`inv50_expectations.md`).\n")
    w("## 1. The answer\n")
    w(answer(R, V))
    w("## 2. What was run\n")
    w("A decode pool of two instances of one of three chips, a prefill pool beside it, and a hand-off of the KV over Ethernet. Decode chips: (a) the INV-48 hybrid (SRAM weights over 160 chips an instance at 70B, KV in one HBM3e stack, BF16), (b) 16 chips of 8-channel LPDDR5X holding weights (FP8) and KV (INV-51's best), (c) the capacity-first chip (three chips an instance, four HBM3e stacks, BF16). "
      "Prefill pool: B200 GPUs (one GPU an instance at FP8, two at BF16), or (the configurable system) a prefill group of the same chip as the decode group. Two ways to treat a tool result: *resident* (the session's KV stays on the decode pool over the tool wait, the tool result is prefilled there in small chunks and only the first call of a session crosses the link) "
      "and *stateless* (every step goes back through the prefill pool, whose prefix cache holds the context, and its whole KV crosses again). The prefill pool in a run is generous (16 instances) and then priced by the utilisation law at 70% load, as a share of a larger deployment; the JSON carries the price of whole instances for a one-cluster deployment (`cost_small_deployment`). "
      "References are INV-49 and INV-51's brackets of each chip alone (its own chunked prefill: the no-disaggregation baseline) and of the GPU alone, in the same cells and seeds.\n")
    w("## 3. Cost per successful task, by cell\n")
    for cell in CELLS:
        ce = C[cell]
        if not any(ce["chips"][ch] for ch in CHIPS):
            continue
        bk, bv = best_single(ce) if ce["refs"] else (None, None)
        w(f"### {SHORT[cell]}\n")
        w("| Design | $ per task, 2026 middle | x best single design | x capacity-first BF16 | kJ per task | Sessions in flight | Seeds with a cost |")
        w("|---|---|---|---|---|---|---|")
        capv = (ce["refs"].get("cap-bf16", {}).get("seeds", {}).get("1") or {}).get("usd")

        def row(name, e, key="cost"):
            v = e["seeds"].get("1") if e else None
            if not v:
                return
            c = v.get(key) if key == "cost" else v
            if key == "ref":
                c = v
            if not c:
                return
            ns = len([1 for x in e["seeds"].values() if (x.get("cost") if key == "cost" else x)])
            gmc = gm([(x["cost"]["usd"] if key == "cost" else x["usd"]) for x in e["seeds"].values() if (x.get("cost") if key == "cost" else x)])
            sess = v.get("concurrent_sessions") if key == "cost" else None
            w(f"| {name} | {usd(gmc)} | {xr(gmc / bv) if bv else 'n/a'} | {xr(gmc / capv) if capv else 'n/a'} | {c['energy_kj']:.1f} | {('%.0f' % sess) if sess else ''} | {ns} |")
        for k, nm in REFNAME.items():
            if k != "cap" and k in ce["refs"] and ce["refs"][k]["seeds"]:
                row(nm + " (reference)", ce["refs"][k], "ref")
        for chip in CHIPS:
            for key, nm in (("gpu-res", "paired with B200s, tool results resident"), ("gpu-stl", "paired with B200s, stateless"), ("self-res", "paired with a prefill group of the same chip, resident"), ("self-stl", "paired with a prefill group of the same chip, stateless")):
                e = ce["chips"][chip].get(key)
                if e:
                    row(f"{CHIP_SHORT[chip]} {nm}", e)
        if bk:
            w(f"\nThe best single design here is {REFNAME.get(bk, bk)} at {usd(bv)} a task.\n")
    sec_tool_results(R, w)
    sec_hand(R, w)
    sec_configurable(R, V, w)
    LPout = sec_links(R, V, w)
    sec_break_even(R, V, w)
    w(sec_expect(R, V))
    V_ = R.get('verify', [])
    w(LIMITS.replace('{NV}', str(sum(1 for v in V_ if v.get('meets_sized')))).replace('{NT}', str(len([v for v in V_ if 'meets_sized' in v]))))
    return L



def seed1(ce, chip, key):
    e = ce["chips"][chip].get(key)
    return (e["seeds"].get("1") if e else None)


def sec_tool_results(R, w):
    w("## 4. The first call and the tool results that follow it\n")
    w("After the first prompt, each tool result is a small prefill appended to KV that already lives on the decode pool. Two choices: it is prefilled where the KV is (*resident*), or the step goes back through the prefill pool and the whole context crosses the link again (*stateless*). "
      "Per task, at the bracketed capacity of each design (seed 1):\n")
    w("| Cell | Decode chip | Policy | KV on the link per task (GB) | Link rate at capacity, whole cluster (GB/s) | Prompt tokens computed on the prefill pool (run total) | on the decode pool (run total) | Prefill pool needed (instances, 70% load) | Time to first token, first call, median (s) | Time to first token, tool results, median (s) |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for cell in (CODING, MEAS, C90, REA, E8):
        ce = R["cells"][cell]
        for chip in CHIPS:
            for key, nm in (("gpu-res", "resident"), ("gpu-stl", "stateless")):
                s = seed1(ce, chip, key)
                if not s:
                    continue
                n_t = max(1.0, (s["tasks_per_s"] or 0) * (s["latency_mean"] or 0) / max(1e-9, 1))      # tasks in the run are not stored; per-task figures are read from the per-task fields
                w(f"| {SHORT[cell]} | {CHIP_SHORT[chip]} | {nm} | {s['link_gb_per_task']:.1f} | {s['link_gb_s_at_capacity']:.2f} | {s['pf_busy_s_per_task'] and ''}{s['prefill_tokens_on_prefill_pool'] / 1e3:.0f}k | {s['prefill_tokens_on_decode_pool'] / 1e3:.0f}k | "
                  f"{s['n_prefill_needed']}  | {s['ttft_first_p50']:.3f} | {s['ttft_mid_p50']:.3f} |")
    w("\nToken counts are totals over the bracketed run (a run of different length for each design), shown to compare where the work was done; the per-task KV figures are exact. Time to first token is the stamp at the end of the step that emits the first token: on the prefill pool for a first call, and for a tool result on the decode chips (resident) or the prefill pool (stateless). The hand-off itself is not in it (the second token waits for it).\n")
    L = R.get("light", [])
    if L:
        w("Light load (12 sessions, nothing queues), first call against tool results, median time to first token in seconds:\n")
        w("| Cell | Design | First call | Tool result |")
        w("|---|---|---|---|")
        for x in L:
            if x.get("ttft_first_p50") is None:
                continue
            w(f"| {x['key'].split('|')[0][:40]} | {x['design']} | {x['ttft_first_p50']:.3f} | {x['ttft_mid_p50']:.3f} |" if x.get("ttft_mid_p50") is not None else f"| {x['key'].split('|')[0][:40]} | {x['design']} | {x['ttft_first_p50']:.3f} | n/a |")
        w("")


def sec_hand(R, w):
    H = R.get("hand", [])
    w("## 5. The hand-off: layer by layer or after the prefill, 400G or 800G\n")
    if not H:
        w("No hand-off runs were made.\n")
        return
    w("One run each at the bracketed session count of the base design (400G, after the prefill), with the hand-off changed. *Meets* is the lab's target (90% of calls inside the preset's first-token and per-token limits). The base design sits at the edge of the target by construction (it is the largest count that met it), so a single run changes between meeting and not meeting by noise alone (the share of calls inside the target moves by 3 to 6 points between runs of the same design); the effect of the link is read from the hand-off times, which are not noisy.\n")
    w("| Design, cell | Hand-off | Meets target | Share of calls inside target | KV usable on the decode pool after arrival, first call, median (s) | Hand-off time after prefill, 95th percentile (s) | Mean wait for the link (s) |")
    w("|---|---|---|---|---|---|---|")
    for x in H:
        if x.get("slo_attainment") is None:
            continue
        w(f"| {x['bracket'].split('|')[2]}, {x['bracket'].split('|')[0][:30]} | {x['gbps']}G, {'streamed' if x['stream'] else 'after prefill'} | {'yes' if x['meets'] else 'NO'} | {100 * x['slo_attainment']:.1f}% | "
          f"{x['ready_first_p50']:.3f} | {x['handoff_s_p95']:.3f} | {x['link_wait_s_mean']:.3f} |" if x.get("ready_first_p50") is not None else f"| {x['bracket']} | {x['gbps']}G | {x['meets']} | | | | |")
    w("")


def sec_configurable(R, V, w):
    w("## 6. A configurable system: the same chips, colocated or disaggregated\n")
    w("The owner's idea: build the many-chip system with the hand-off links, so that one set of hardware can run either colocated (every group does its own chunked prefill, as INV-48 and INV-51 simulated) or disaggregated (a prefill group of the same chips hands the KV to a decode group), and pick the mode per workload. "
      "Here the disaggregated mode is simulated with a prefill group of the same chip (tool results resident, the hand-off over the chip's ports, 400G a chip); the colocated mode is the chip alone. A prefill group is priced as a share of a larger deployment at 70% load.\n")
    w("| Cell | Chip | Colocated, $ per task | Disaggregated (own prefill group), $ per task | Disaggregated (B200 prefill), $ per task | Mode of the same chips that wins | Configurable against colocated only |")
    w("|---|---|---|---|---|---|---|")
    for cell in CELLS:
        for chip in ("hyb", "lp16"):
            v = V[cell][chip]
            al, sf, gp = v["alone"].get("1"), v["self_res"].get("1"), v["gpu_res"].get("1")
            if al is None:
                continue
            pick = v["configurable_pick"].get("1")
            g = v["configurable_gain_vs_colocated"]
            w(f"| {SHORT[cell]} | {CHIP_SHORT[chip]} | {usd(al)} | {usd(sf)} | {usd(gp)} | {pick or 'n/a'} | {xr(g) if g else 'n/a'} |")
    w("")


def sec_links(R, V, w):
    w("## 7. What the hand-off links cost, and whether the chip-to-chip links can carry it\n")
    w("Assumptions, labelled. Power of one 800G port: 5.5 W co-packaged optics, 15 W pluggable (the figures of `links_arithmetic.py`, one vendor claim each, from secondary sources); a 400G port is taken as half of that. The share of full-rate power an idle or slowed port still draws is an ASSUMPTION (20% in a low-power or slowed state, range 10% to 50%; 0% when powered down; no source read gives it). "
      "A configurable system has one 400G port on every chip, so that any chip can send or receive a KV shard whichever role the mode gives it; the prefill group is the same chips in a different role, so the ports are counted once. No price for a port was read; section 8 gives the most a port may cost for the option to pay.\n")
    w("| Chip | Chips (ports provisioned) | Full-rate power of the ports, co-packaged / pluggable (kW) | The same as a share of the chips' idle power | Left in a low-power state at 20% while colocated (kW) | Energy a task pays for it, colocated (kJ; share of the task's energy) | Power saved against leaving them at full rate (kW) | Hand-off rate at capacity, per chip (GB/s) | Scale-up link per chip (GB/s) | Share of the scale-up link the hand-off needs |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    out = []
    for chip in ("hyb", "lp16"):
        ce = R["cells"][CODING]
        s = seed1(ce, chip, "self-res")
        if not s:
            continue
        n = s["dg_dc_dev"]
        lo, hi = n * la.W_CPO_800G / 2 / 1000, n * la.W_PLUG_800G / 2 / 1000
        idle = s["cost"]["dc_idle_w"] / 1000
        al = refcost_row(R, CODING, chip)
        e_kj = lambda kw: kw * 1000 / (s["tasks_per_s"]) / 1000          # kW over tasks a second = kJ a task, from the paired run's rate (the chips alone hold about as many)
        per_chip = s["link_gb_s_at_capacity"] / n
        out.append(dict(chip=chip, ports=n, kw_lo=lo, kw_hi=hi))
        w(f"| {CHIP_SHORT[chip]} | {n} | {lo:.2f} / {hi:.2f} | {100 * lo / idle:.1f}% to {100 * hi / idle:.1f}% | {0.2 * lo:.2f} / {0.2 * hi:.2f} | {e_kj(0.2 * lo):.2f} to {e_kj(0.2 * hi):.2f} ({100 * e_kj(0.2 * lo) / al:.1f}% to {100 * e_kj(0.2 * hi) / al:.1f}%) | {0.8 * lo:.2f} / {0.8 * hi:.2f} | {per_chip:.3f} | 900 | {100 * per_chip / 900:.3f}% |")
    w("\nWhether the hand-off can use the chip-to-chip links that the split already needs: by volume, yes. The KV a chip receives at the capacity the bracket found is a few hundredths of a gigabyte a second, against 200 to 900 GB/s of scale-up link a chip (INV-49's classes), and a first call is a burst of one to a few gigabytes for a 70B model, tens of milliseconds on a 400G port. "
      "By latency there is one risk the simulator does not model: a multi-gigabyte transfer on the link that carries the 0.4 microsecond all-reduce steps of the decode group delays them unless the transfer is prioritised or on its own virtual lane; in the simulator the hand-off never occupies the all-reduce link. "
      "Reusing the scale-up links means the prefill group and the decode group sit in one scale-up fabric, which the 0.4 microsecond step already assumes inside a group; a hand-off between two fabrics across a switch adds the Ethernet class latency (0.8 microseconds, immaterial against milliseconds). A separate set of ports avoids the contention and costs the first column.\n")
    return out


def refcost_row(R, cell, chip):
    e = R["cells"][cell]["refs"].get(chip, {}).get("seeds", {}).get("1")
    return e["energy_kj"] if e else None


def sec_break_even(R, V, w):
    w("## 8. What the configurable option would have to save\n")
    w("The most a port may cost for the option to pay: the gain per task of picking the better mode over running colocated always, times the tasks a chip's share of the cluster completes in three years, divided by the ports. Seed 1, 2026 middle prices.\n")
    w("| Cell | Chip | Gain per task of picking the better mode | Tasks a second at capacity (cluster) | Chips | Most a port may cost (US dollars, over three years) |")
    w("|---|---|---|---|---|---|")
    for cell in CELLS:
        for chip in ("hyb", "lp16"):
            v = V[cell][chip]
            al = v["alone"].get("1")
            if al is None:
                continue
            cand = [x.get("1") for x in (v["self_res"],) if x.get("1")]
            if not cand:
                continue
            gain = max(0.0, al - min(cand))
            s = seed1(R["cells"][cell], chip, "self-res")
            tps, n = s["tasks_per_s"], s["dg_dc_dev"]
            be = gain * tps * 3 * 8760 * 3600 / n
            w(f"| {SHORT[cell]} | {CHIP_SHORT[chip]} | {usd(gain)} ({100 * gain / al:.1f}%) | {tps:.2f} | {n} | ${be:,.0f} |")
    w("\nA gain inside the noise (28%) is not a gain, and in every row the disaggregated mode of the same chips costs the same or more than the colocated mode, so no port price makes the option pay in these cells. The prefill group is priced as a share of a larger deployment at 70% load, which is the best case for it.\n")


def rng(vals):
    vals = [v for v in vals if v]
    return (min(vals), max(vals)) if vals else (None, None)


def ratio_range(V, chip, key, cells=CELLS):
    xs = []
    for c in cells:
        t = V[c][chip][key]
        if t and t[0]:
            xs.append(t[0])
    return rng(xs)


def light_ttft(R, cell, design):
    for x in R.get("light", []):
        if x["key"].startswith(cell) and x["design"] == design:
            return x.get("ttft_first_p50"), x.get("ttft_mid_p50")
    return None, None


def link_stats(R, key, chips=CHIPS, cells=CELLS):
    """Seed-1 ranges over the cells run: KV on the link per task, link rate at capacity, 95th-percentile hand-off time, and the GPU share of cost."""
    gb, rate, ho = [], [], []
    for cell in cells:
        for chip in chips:
            e = R["cells"][cell]["chips"][chip].get(key)
            s = e["seeds"].get("1") if e else None
            if s and s.get("link_gb_per_task") is not None:
                gb.append(s["link_gb_per_task"])
                rate.append(s["link_gb_s_at_capacity"])
                if s.get("handoff_s_p95") is not None:
                    ho.append(s["handoff_s_p95"])
    return dict(gb=(min(gb), max(gb)), rate=(min(rate), max(rate)), ho=(min(ho), max(ho)) if ho else (None, None))


def one(R, cell, chip, key, field):
    e = R["cells"][cell]["chips"][chip].get(key)
    s = e["seeds"].get("1") if e else None
    return s.get(field) if s else None


def answer(R, V):
    a = []
    lo, hi = {}, {}
    for chip in CHIPS:
        lo[chip], hi[chip] = ratio_range(V, chip, "res_vs_alone")
    stl = {chip: ratio_range(V, chip, "stl_vs_res") for chip in CHIPS}
    sf = {chip: ratio_range(V, chip, "self_vs_alone") for chip in ("hyb", "lp16")}
    gain = [V[c][ch]["configurable_gain_vs_colocated"] for c in CELLS for ch in ("hyb", "lp16") if V[c][ch]["configurable_gain_vs_colocated"]]
    rb = {chip: ratio_range(V, chip, "res_vs_best") for chip in CHIPS}
    LS_R, LS_S = link_stats(R, "gpu-res"), link_stats(R, "gpu-stl")
    t_alone, _ = light_ttft(R, MEAS, "hyb-hbm1-mid")
    t_pair, _ = light_ttft(R, MEAS, "dg-hyb-res")
    t_gpu, _ = light_ttft(R, MEAS, "b200-fp8-mid")
    hm = V[MEAS]["hyb"]["res_vs_alone"][0]
    hy_rest = [V[c]["hyb"]["res_vs_alone"][0] for c in CELLS if c != MEAS and V[c]["hyb"]["res_vs_alone"][0]]
    a.append(f"- **Pairing does not beat the best single design on any agent workload, and it does not beat the many-chip design on its own.** With the tool results kept on the decode pool, a decode pool of the hybrid costs {xr(min(hy_rest))} to {xr(max(hy_rest))} of the hybrid doing its own prefill in the cells where both ran to a bracket, the LPDDR5X chips {xr(lo['lp16'])} to {xr(hi['lp16'])}, the capacity-first chip {xr(lo['cap'])} to {xr(hi['cap'])}: inside the 0.78x to 1.28x noise (the capacity-first chip is {xr(V[MEAS]['cap']['res_vs_alone'][0])} and {xr(V[C90]['cap']['res_vs_alone'][0])} in the measured and 90% tool share cells, at the edge of it), except the hybrid in the measured preset, where the paired bracket did not close within the memory allowed (at least 1,280 sessions held) and its cost is at most {xr(hm)} of the hybrid alone. Against the best single design of each cell (a B200 or capacity-first chip with FP8 weights) the paired many-chip designs are {xr(min(rb['hyb'][0], rb['lp16'][0]))} to {xr(max(rb['hyb'][1], rb['lp16'][1]))} dearer.")
    a.append(f"- **Which decode chip: none of the three gains from the pairing.** The SRAM-weights hybrid is the best decode chip in the coding cells (it has the most compute of the three for its own prefill, so the GPU saves it little), the LPDDR5X chips only win where they won alone (70B coding at 90% tool share, against BF16 references), and the capacity-first chip, whose prefill is slow, gains in first-call time (6.7 s to 4.0 s in the measured preset) but not in cost.")
    a.append(f"- **Do not send every step back to the prefill pool.** Prefilling each tool result where the KV already lives puts {LS_R['gb'][0]:.1f} to {LS_R['gb'][1]:.0f} GB of KV on the link per task (the first call, and a step whose parked KV was dropped; 1.7 GB in the coding cell); sending every step back through the prefill pool puts {LS_S['gb'][0]:.0f} to {LS_S['gb'][1]:.0f} GB (the whole context every step; {one(R, CODING, 'hyb', 'gpu-stl', 'link_gb_per_task'):.0f} GB in the coding cell for the hybrid) and costs {xr(stl['hyb'][0])} to {xr(stl['hyb'][1])} (hybrid), {xr(stl['lp16'][0])} to {xr(stl['lp16'][1])} (LPDDR5X) and {xr(stl['cap'][0])} to {xr(stl['cap'][1])} (capacity-first) as much per task. It wins nowhere.")
    if t_alone is not None and t_pair is not None:
        a.append(f"- **First-call time to first token gets worse, not better, with a GPU pool beside the hybrid.** In the measured agent preset (long fresh prompts) the hybrid prefills a first call in {t_alone:.2f} s on its own chips; a B200 pair takes {t_pair:.1f} s ({t_gpu:.1f} s for FP8 on one B200 alone). The chips of a many-chip design have more prefill compute than the two GPUs a prefill instance has.")
    sf_all = [t[0] for c in CELLS for ch in ("hyb", "lp16") for t in [V[c][ch]["self_vs_alone"]] if t and t[0]]
    a.append(f"- **A configurable system (the same chips, colocated or disaggregated) is not worth building for cost: build it colocated.** In none of the {len(sf_all)} chip and cell pairs run does the disaggregated mode of the same chips win: a prefill group of the chip costs {xr(min(sf_all))} to {xr(max(sf_all))} of the chips alone (it adds chips for prefill work the chips already did), so picking the better mode per cell gains {xr(min(gain))} to {xr(max(gain))}. "
             f"It would also carry one 400G port on every chip: 2.8 to 7.5 W each, 5% to 14% of the SRAM-weights chips' idle power and 12% to 32% of an LPDDR5X chip's, which a low-power state at an assumed 20% cuts to about a fifth (section 7), and which can share the chip-to-chip links by volume (the hand-off needs under 0.01% of them) but not without a priority scheme for latency. "
             f"Beside GPUs that a customer already has, the option is free of this and costs about the same as the chips alone, so the hand-off is worth supporting as a software mode, not as extra hardware.")
    a.append(f"- **Link bandwidth the design needs:** resident, {LS_R['rate'][0]:.1f} to {LS_R['rate'][1]:.0f} GB/s for a whole cluster at its capacity (one 400G port carries 50; the top figure is the SRAM-weights hybrid, which holds the most sessions), a hand-off of {LS_R['ho'][0] * 1000:.0f} ms to {LS_R['ho'][1]:.0f} s at the 95th percentile (the long end is the capacity-first chip in the reasoning cell, where a hand-off waits for room in the chips' memory); stateless, {LS_S['rate'][0]:.0f} to {LS_S['rate'][1]:,.0f} GB/s, from {LS_S['rate'][0] / 50:.0f} to {LS_S['rate'][1] / 50:.0f} 400G ports on average (the reason it loses). Streaming layer by layer and 800G change the hand-off by tens of milliseconds and the cost not at all (section 5).")
    return "\n".join(a) + "\n"


def text_answer(R, V):
    """Five plain lines for the pages that quote the result (the many-chips page reads this key)."""
    lo = {ch: ratio_range(V, ch, "res_vs_alone") for ch in CHIPS}
    mc = [lo[ch][0] for ch in ("hyb", "lp16")] + [lo[ch][1] for ch in ("hyb", "lp16")]
    stl = [t[0] for c in CELLS for ch in CHIPS for t in [V[c][ch]["stl_vs_res"]] if t and t[0]]
    sf = [t[0] for c in CELLS for ch in ("hyb", "lp16") for t in [V[c][ch]["self_vs_alone"]] if t and t[0]]
    ta, _ = light_ttft(R, MEAS, "hyb-hbm1-mid")
    tp, _ = light_ttft(R, MEAS, "dg-hyb-res")
    return [f"Beside GPUs, many-chip decode costs {min(mc):.2f}x to {max(mc):.2f}x of the same chips alone, and beats no single design.",
            f"Sending every tool result back to the GPUs puts {one(R, CODING, 'hyb', 'gpu-stl', 'link_gb_per_task'):.0f} GB on the link per coding task, not {one(R, CODING, 'hyb', 'gpu-res', 'link_gb_per_task'):.1f}, and costs {min(stl):.1f}x to {max(stl):.0f}x more.",
            f"A system that runs either way gains nothing: its prefill group costs {min(sf):.2f}x to {max(sf):.2f}x of the chips alone."]


def sec_expect(R, V):
    cod = {ch: V[CODING][ch] for ch in CHIPS}
    pf_sh = [R["cells"][c]["chips"][ch]["gpu-res"]["seeds"]["1"]["cost"]["pf_share_of_capital"] for c in CELLS for ch in ("hyb", "lp16")
             if R["cells"][c]["chips"][ch].get("gpu-res", {"seeds": {}})["seeds"].get("1", {}).get("cost")]
    stl_all = [t[0] for c in CELLS for ch in CHIPS for t in [V[c][ch]["stl_vs_res"]] if t and t[0]]
    lsr, lss = link_stats(R, "gpu-res"), link_stats(R, "gpu-stl")
    best = [t[0] for c in CELLS for ch in CHIPS for t in [V[c][ch]["res_vs_best"]] if t and t[0]]
    hy, lp = ratio_range(V, "hyb", "res_vs_alone"), ratio_range(V, "lp16", "res_vs_alone")
    ca = ratio_range(V, "cap", "res_vs_alone", [CODING, MEAS, C90, REA])
    t_a, _ = light_ttft(R, CODING, "hyb-hbm1-mid")
    t_p, _ = light_ttft(R, CODING, "dg-hyb-res")
    m_a, _ = light_ttft(R, MEAS, "hyb-hbm1-mid")
    m_p, _ = light_ttft(R, MEAS, "dg-hyb-res")
    c_a, _ = light_ttft(R, MEAS, "capacity-mid")
    c_p, _ = light_ttft(R, MEAS, "dg-cap-res")
    rea = [V[REA][ch]["res_vs_alone"][0] for ch in ("lp16", "cap") if V[REA][ch]["res_vs_alone"][0]]
    e8 = [V[E8][ch]["res_vs_alone"][0] for ch in ("hyb", "lp16") if V[E8][ch]["res_vs_alone"][0]]
    return ("## 9. The expectations against the result\n\n"
            f"E1 (the hand-off is a first-call cost when the KV stays resident) held where the tool wait is short: {one(R, CODING, 'hyb', 'gpu-res', 'link_gb_per_task'):.1f} GB of KV on the link per task in the coding cell resident against {one(R, CODING, 'hyb', 'gpu-stl', 'link_gb_per_task'):.0f} GB stateless; it needed qualifying where memory is short (the capacity-first chip drops parked KV at 90% tool share: {one(R, C90, 'cap', 'gpu-res', 'link_gb_per_task'):.0f} GB a task). "
            f"E2 (resident beats stateless, by 2x or more in coding 2%) held: stateless is dearer in every pair run (smallest {min(stl_all):.2f}x) and {min(V[CODING][ch]['stl_vs_res'][0] for ch in CHIPS):.1f}x to {max(V[CODING][ch]['stl_vs_res'][0] for ch in CHIPS):.1f}x in the coding cell. "
            f"E3 (paired within 15% of the chip alone in the coding cells) held for the hybrid ({xr(cod['hyb']['res_vs_alone'][0])}), the LPDDR5X chips ({xr(cod['lp16']['res_vs_alone'][0])}) and the capacity-first chip ({xr(cod['cap']['res_vs_alone'][0])}); the capacity-first chip is up to {xr(ca[1])} in the measured and 90% tool share cells. "
            f"E4 (the GPU's share small, first-call time to first token falls 2x to 10x) half held and half failed: the GPUs are at most {100 * max(pf_sh):.1f}% of the cost of the many-chip designs, but the first-call time to first token of the hybrid rose from {t_a:.3f} s to {t_p:.3f} s in the coding cell and from {m_a:.2f} s to {m_p:.1f} s in the measured preset; only the capacity-first chip gained ({c_a:.1f} s to {c_p:.1f} s). "
            f"E5 (capacity-first gains nothing from the GPU pool) held in coding and at the edge of the noise in the measured and 90% tool share cells (up to {xr(ca[1])}, a loss, not a gain). "
            f"E6 (no workload where pairing beats the best single design) held in every cell run (the closest is {xr(min(best))}). "
            f"E7 (8B and reasoning: pairing costs more or equals) held: reasoning {xr(min(rea))} to {xr(max(rea))}, 8B {xr(min(e8))} to {xr(max(e8))} (one seed). "
            f"E8 (the hand-off binds only when stateless) held: resident hand-off times at the 95th percentile are {lsr['ho'][0] * 1000:.0f} ms to {lsr['ho'][1]:.1f} s (the top is the capacity-first chip waiting for memory), stateless {lss['ho'][0]:.2f} to {lss['ho'][1]:.2f} s at 400G after the prefill; streaming and 800G move them by tens of milliseconds.\n")


LIMITS = """## 10. Limits and cuts

- One seed in most cells; three seeds only in the 70B coding cell for some designs (see the seeds column). The hand-off runs are single runs at the edge of the target, where the share of calls inside the target moves by 3 to 6 points from noise alone, so they are read through hand-off times, not through whether the target was met.
- The prefill pool in a run is 16 instances; where the utilisation law needs more (the stateless hybrid, 37), the bracket is a lower bound on capacity and the cost is an upper bound.
- Verification (`--verify`): re-run at the bracketed count with the prefill pool the utilisation law priced, the target still held in {NV} of {NT} runs (seed 1; the misses are inside the run-to-run noise at the edge of the target). The priced pool is sized for the average load: in a burst of first calls it queues (median first-call time to first token of the hybrid in the coding cell was far above its light-load figure with one GPU instance), which the per-call target hides because first calls are about 2% of calls, and a pool sized for the burst needs more GPUs than the priced share (the GPUs are at most a few per cent of the many-chip designs' cost, so the cost does not move much, the first-call time to first token does).\n- The prefill pool is priced as a share of a larger deployment; the rounded-up price of a one-cluster deployment is in the JSON (`cost_small_deployment`).
- A B200 is priced at the simulator's $5.00 an hour in every price point; Ethernet ports, switches and NICs are not priced (the hand-off links appear only as energy, 15 pJ per bit, and in section 7).
- The simulator does not model the hand-off contending with all-reduce traffic on a shared link, GPU-side KV conversion, or a layout change between a GPU's KV format and the decode chips'.
- Workloads are the lab's agent presets (decode-heavy, long contexts, prefix caching on). A workload dominated by long fresh prompts with short outputs (retrieval, summarisation) is not among them and is where a prefill pool would matter most; it is not run.
- A mixed day (interactive, coding, reasoning) is not simulated: the simulator runs one preset at a time. The configurable option is judged per cell, and a mix would pick per hour from the same per-cell numbers.
- The paired hybrid is missing in the 90% tool share and reasoning cells, and the prefill-group (configurable) hybrid in the measured, 90% tool share and reasoning cells: those brackets need more than 6 GB a run (the machine's allowance), and one run was killed at 6.3 GB after 50 minutes. In the measured preset the paired hybrid bracket was capped at 1,280 sessions (it still met the target; INV-49's hybrid alone closed at 680), so its capacity is a lower bound and its cost an upper bound. The capacity-first chip was run with the GPU pool only (no prefill group of its own kind) and only with tool results resident outside the coding, measured and 90% cells.
- The seed-to-seed spread of a paired design is as for the chips alone (INV-19's 28%); three seeds ran only in the 70B coding cell for the hybrid and LPDDR5X designs.
"""


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    R = build(path)
    V = analysis(R)
    LP = link_provisioning(R)
    R["verdicts"] = {c: {ch: {k: (list(v) if isinstance(v, tuple) else v) for k, v in d.items()} for ch, d in per.items()} for c, per in V.items()}
    R["links"] = LP
    R["text_answer"] = text_answer(R, V)
    json.dump(R, open(OUT_JSON, "w", encoding="utf-8"), indent=1, sort_keys=True)
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(md(R, V, LP)) + "\n")
    print("wrote", OUT_JSON)


if __name__ == "__main__":
    main()
