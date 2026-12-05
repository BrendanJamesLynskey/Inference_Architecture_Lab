#!/usr/bin/env python3
"""INV-29 task 2: Amdahl bounds for each lever (H&P 1.9). Post-processing only; no simulation is run here.

For a lever that speeds up the fraction p of a task's time (or energy) and leaves the rest unchanged, the gain cannot exceed
1 / (1 - p). Two readings, both from recorded runs:

* Baseline (INV-02, 12 cells: Llama-3-8B and 70B on H100, B200 and the SRAM chip, the `agent` and `agent-measured` workloads): the share of the
  baseline task (paged KV, no cache) spent in model calls and queueing against waiting on tools, and the simulated gain of each single lever
  against that baseline, per cell.
* After the stack (INV-25, 70B on 8 x H100 and 8 x B200, the interactive, public and reasoning-heavy workloads, run with INV-06's best stack):
  the share of the task each remaining lever can still touch, so the bound on a further gain.

Gains and bounds are ratios; they are summarised by the geometric mean with the minimum to maximum range (H&P 1.8). Writes
`inv29_amdahl.json` and `inv29_amdahl.md`.

    python3 scripts/inv29_amdahl.py

Rung R4 (system-level simulation). The mapping of a lever to the phases it touches is a judgement, stated in `TOUCHES`.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "inv29_amdahl.json")
OUT_MD = os.path.join(RES, "inv29_amdahl.md")

# lever key in inv02 lever_table -> (name, what it touches in words, baseline phases touched, INV-25 phases touched, in the stack)
TOUCHES = {
    "prefix": ("Prefix caching", "prefill of repeated context", "model", None, True),
    "chunked": ("Chunked prefill", "how prefill shares steps with decode", "model", None, True),
    "kv-fp8": ("FP8 KV cache", "KV bytes read in decode", "model", None, True),
    "adaptive": ("Adaptive KV over tool waits", "resume work after a tool wait", "model", None, True),
    "keep": ("Keep KV over tool waits", "resume work after a tool wait", "model", None, False),
    "swap": ("Swap KV to host over tool waits", "resume work after a tool wait", "model", None, False),
    "spec": ("Speculative decoding", "decode", "model", ("decode",), False),
    "kv-int4": ("4-bit KV cache", "KV bytes read in decode", "model", ("decode",), False),
    "lm-head-last": ("Skip the LM head on prompt tokens", "prefill", "model", ("prefill",), False),
    "disagg": ("Prefill and decode on separate instances", "prefill and decode interference", "model", ("prefill", "decode"), False),
}
KEYS = list(TOUCHES)


def ld(n):
    with open(os.path.join(RES, n)) as f:
        return json.load(f)


def gmean(xs):
    xs = [x for x in xs if x and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def rng(xs):
    return {"gmean": gmean(xs), "min": min(xs), "max": max(xs), "n": len(xs)}


def med(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def bound(p):
    return math.inf if p >= 1 else 1.0 / (1.0 - p)


def baseline():
    d = ld("inv02_agentic.json")
    rows = d["lever_table"]
    base = {(r["model"], r["system"], r["preset"]): r for r in rows if r["lever"] == "base"}
    cells = {}
    for k, b in base.items():
        t = b["trace"]
        L = t["latency_s"]["mean"]
        E = t["energy_j"]["mean"]
        tool = t["tool_s"]["mean"] / L
        st = t["energy_split_j"]["static_mean"] / E
        cells["|".join(k)] = {"tool_share": tool, "model_share": t["model_s"]["mean"] / L, "queue_share": t["queue_s"]["mean"] / L, "static_energy_share": st,
                              "p_time": 1 - tool,     # model calls and the queue they cause: everything but the tool wait
                              "p_energy": 1 - st * tool,   # dynamic energy plus the static energy of the busy time: all but the static energy burnt in waits
                              }
    out = {}
    for lv in KEYS:
        per = []
        for r in rows:
            if r["lever"] != lv:
                continue
            k = (r["model"], r["system"], r["preset"])
            b = base[k]
            c = cells["|".join(k)]
            g_t = b["trace"]["latency_s"]["mean"] / r["trace"]["latency_s"]["mean"]
            g_e = b["trace"]["energy_j"]["mean"] / r["trace"]["energy_j"]["mean"]
            per.append({"cell": "|".join(k), "gain_time": g_t, "gain_energy": g_e, "bound_time": bound(c["p_time"]), "bound_energy": bound(c["p_energy"]),
                        "bound_time_exceeded": g_t > bound(c["p_time"]) * (1 + 1e-9), "bound_energy_exceeded": g_e > bound(c["p_energy"]) * (1 + 1e-9)})
        out[lv] = {"cells": per, "gain_time": rng([x["gain_time"] for x in per]), "gain_energy": rng([x["gain_energy"] for x in per]),
                   "bound_time": rng([x["bound_time"] for x in per]), "bound_energy": rng([x["bound_energy"] for x in per]),
                   "exceeded_time": sum(x["bound_time_exceeded"] for x in per), "exceeded_energy": sum(x["bound_energy_exceeded"] for x in per),
                   "share_of_bound_time": None}
    # the share of the bound reached, in log terms, per lever (cells where the lever gains)
    for lv in KEYS:
        v = [math.log(x["gain_time"]) / math.log(x["bound_time"]) for x in out[lv]["cells"] if x["gain_time"] > 1]
        out[lv]["share_of_bound_time"] = (sum(v) / len(v)) if v else None
    return cells, out


def after_stack():
    d = ld("inv25_reference_bottlenecks.json")
    cells = [c for c in d["cells"] if c["model"] == "70b" and c["task_budget_share"]]
    res = {}
    for c in cells:
        sh = c["task_budget_share"]
        en = c["energy_share"]
        dts = c["device_time_share"]
        busy = 1 - dts.get("idle", 0.0)
        res["|".join([c["system"], c["workload"]])] = {"share": sh, "energy_share": en, "device_time_share": dts, "busy": busy}
    out = {}
    for lv in [k for k in KEYS if k not in ("keep", "swap")] + ["idle-gate", "token-mask"]:   # keep and swap are replaced by the adaptive policy in the stack
        info = TOUCHES.get(lv)
        ph = (info[3] or ()) if info else (("decode",) if lv == "token-mask" else ())
        in_stack = bool(info and info[4])
        per = []
        for key, r in res.items():
            sh, en, dts, busy = r["share"], r["energy_share"], r["device_time_share"], r["busy"]
            if in_stack:
                p_t = p_e = 0.0
            elif lv == "idle-gate":
                p_t, p_e = 0.0, en["static_idle_in_waits"]
            elif ph:
                p_t = sum(sh[x] for x in ph)
                p_e = sum(en["active_" + x] for x in ph) + en["static_while_busy"] * sum(dts[x] for x in ph) / (busy or 1.0)
            else:
                p_t = p_e = None
            if p_t is None:
                continue
            per.append({"cell": key, "p_time": p_t, "p_energy": p_e, "bound_time": bound(p_t), "bound_energy": bound(p_e)})
        out[lv] = {"in_stack": in_stack, "touches": list(ph) if lv != "idle-gate" else ["static energy burnt in tool waits"], "cells": per,
                   "p_time": {"min": min(x["p_time"] for x in per), "max": max(x["p_time"] for x in per), "median": med([x["p_time"] for x in per])},
                   "p_energy": {"min": min(x["p_energy"] for x in per), "max": max(x["p_energy"] for x in per), "median": med([x["p_energy"] for x in per])},
                   "bound_time": rng([x["bound_time"] for x in per]), "bound_energy": rng([x["bound_energy"] for x in per])}
    shares = {k: {"tool": v["share"]["tool"], "decode": v["share"]["decode"], "prefill": v["share"]["prefill"], "queue": v["share"]["queue"], "host": v["share"]["host"]} for k, v in res.items()}
    return out, shares


def build():
    cells, base = baseline()
    stack, shares = after_stack()
    tool = [c["tool_share"] for c in cells.values()]
    return {"schema": "inv29_amdahl_v1",
            "meta": {"rung": "R4 (system-level simulation; nothing measured on hardware)",
                     "baseline_cells": "INV-02: Llama-3-8B and 70B on H100, B200 and the SRAM chip; `agent` and `agent-measured` workloads; paged KV, KV freed at tool waits, no cache; one seed",
                     "stack_cells": "INV-25: Llama-3-70B on 8 x H100 and 8 x B200; interactive, public and reasoning-heavy workloads; INV-06's stack; seed 1",
                     "bound": "gain <= 1 / (1 - p), p the share of task time or energy the lever touches",
                     "assumption": "a model-side lever touches every part of a baseline task except the tool wait (model calls and the queue they cause): an upper bound for a narrow lever, which touches part of it",
                     "tool_share_baseline": rng(tool)},
            "baseline_cells": cells, "baseline": base, "after_stack": stack, "stack_task_shares": shares}


def pc(x, d=0):
    return f"{x * 100:.{d}f}%"


def fx(x, d=1):
    return "unbounded" if x is None or x == math.inf else ("over 100x" if x > 100 else f"{x:.{d}f}x")


def render(D):
    B, S = D["baseline"], D["after_stack"]
    tl = D["meta"]["tool_share_baseline"]
    L = ["# INV-29: Amdahl bounds on each lever (H&P 1.9)", "",
         "Generated by `scripts/inv29_amdahl.py` from `inv02_agentic.json` and `inv25_reference_bottlenecks.json` into `inv29_amdahl.json`. " + D["meta"]["rung"] + ". Ratios are geometric means with the minimum to maximum range (H&P 1.8).", "",
         "## Answer", "",
         f"No single lever can do more than the share of the task it touches allows. In the baseline the tool wait is {pc(min(c['tool_share'] for c in D['baseline_cells'].values()))} to {pc(max(c['tool_share'] for c in D['baseline_cells'].values()))} of task time over twelve cells (geometric-mean bound {fx(gmean([1 / c['tool_share'] for c in D['baseline_cells'].values()]))} on any model-side lever), so Amdahl is not what limits a first lever there: the baseline is queue-bound, and prefix caching gains "
         f"{fx(B['prefix']['gain_time']['gmean'], 2)} against a {fx(B['prefix']['bound_time']['gmean'])} bound. With INV-06's stack applied on GPUs, the tool wait and the decode phase are what remain: a lever that touches decode alone can add at most {fx(S['spec']['bound_time']['min'])} to {fx(S['spec']['bound_time']['max'])}, "
         f"one that touches prefill alone {fx(S['lm-head-last']['bound_time']['min'], 2)} to {fx(S['lm-head-last']['bound_time']['max'], 2)}.", "",
         "## Baseline: share of task time and energy touched, bound, and the simulated gain", "",
         "Share of time touched = model calls and the queue behind them (every model-side lever); the bound is per cell, then summarised. The 'share of the bound reached' is the log of the gain over the log of the bound, averaged over the cells where the lever gains.", "",
         "| Lever | Touches | Share of task time touched (range over cells) | Amdahl bound, time | Simulated gain, time | Share of the bound reached | Share of energy touched | Bound, energy | Simulated gain, energy | Cells above the bound (time, energy) |", "|---|---|---|---|---|---|---|---|---|---|"]
    pts = sorted(D["baseline_cells"].values(), key=lambda c: c["p_time"])
    pe = sorted(D["baseline_cells"].values(), key=lambda c: c["p_energy"])
    for lv in KEYS:
        b = B[lv]
        sob = b["share_of_bound_time"]
        L.append(f"| {TOUCHES[lv][0]} | {TOUCHES[lv][1]} | {pc(pts[len(pts) // 2]['p_time'])} ({pc(pts[0]['p_time'])} to {pc(pts[-1]['p_time'])}) | {fx(b['bound_time']['gmean'])} ({fx(b['bound_time']['min'])} to {fx(b['bound_time']['max'])}) | "
                 f"{fx(b['gain_time']['gmean'], 2)} ({fx(b['gain_time']['min'], 2)} to {fx(b['gain_time']['max'], 2)}) | {'n/a (no gain)' if sob is None else pc(sob)} | "
                 f"{pc(pe[len(pe) // 2]['p_energy'])} ({pc(pe[0]['p_energy'])} to {pc(pe[-1]['p_energy'])}) | {fx(b['bound_energy']['gmean'])} | {fx(b['gain_energy']['gmean'], 2)} ({fx(b['gain_energy']['min'], 2)} to {fx(b['gain_energy']['max'], 2)}) | {b['exceeded_time']} of {b['gain_time']['n']}, {b['exceeded_energy']} of {b['gain_energy']['n']} |")
    L += ["", "## After the stack: what a further lever can still touch", "",
          "70B on 8 x H100 and 8 x B200, three workloads (six cells), run with prefix caching, chunked prefill, FP8 KV cache and the adaptive KV policy already on. Levers in that stack have no headroom left by construction. The shares are of task wall time on the critical path (tool wait included) and of task energy.", "",
          "| Lever | Touches | Share of task time (min, median, max) | Amdahl bound, time | Share of task energy (min, median, max) | Bound, energy |", "|---|---|---|---|---|---|"]
    for lv in ["spec", "kv-int4", "lm-head-last", "disagg", "token-mask", "idle-gate"]:
        s = S[lv]
        name = TOUCHES[lv][0] if lv in TOUCHES else {"token-mask": "Token mask (constrained decoding)", "idle-gate": "Idle power gating"}[lv]
        L.append(f"| {name} | {', '.join(s['touches']) if s['touches'] else 'resume work (already in the stack as the adaptive policy)'} | {pc(s['p_time']['min'])}, {pc(s['p_time']['median'])}, {pc(s['p_time']['max'])} | {fx(s['bound_time']['gmean'], 2)} ({fx(s['bound_time']['min'], 2)} to {fx(s['bound_time']['max'], 2)}) | "
                 f"{pc(s['p_energy']['min'])}, {pc(s['p_energy']['median'])}, {pc(s['p_energy']['max'])} | {fx(s['bound_energy']['gmean'], 2)} ({fx(s['bound_energy']['min'], 2)} to {fx(s['bound_energy']['max'], 2)}) |")
    L += ["", "Where each task's time goes after the stack (shares of task wall time):", "", "| Cell | Queue | Prefill | Decode | Host link | Tool wait |", "|---|---|---|---|---|---|"]
    for k, v in D["stack_task_shares"].items():
        L.append(f"| {k.replace('|', ', ')} | {pc(v['queue'], 1)} | {pc(v['prefill'], 1)} | {pc(v['decode'], 1)} | {pc(v['host'], 1)} | {pc(v['tool'], 1)} |")
    L += ["", "## Limits", "",
          "- The baseline cells are saturated (queueing is a large share), so the bound there is loose and says little about a tuned system; the after-stack table is the tighter reading.",
          "- A model-side lever is assigned every part of the baseline task except the tool wait. A narrow lever (the LM-head skip, the KV format) touches a fraction of that, so its true bound is lower than shown.",
          "- Energy bounds treat the static energy burnt in tool waits as untouched; idle power gating is the lever that touches it, with its saving an assumption (50% of static power, INV-06). At INV-25's capacity load the devices are busy, so the static energy burnt in waits is 0% and gating has nothing to touch there; it matters at low load, where INV-04b measured the idle share at 45% to 73% of task energy on an L4.",
          "- The simulated gains are single-seed ratios of means, against INV-02's baseline; the after-stack shares are INV-25's, one seed. Where a gain exceeds its bound the table counts it (the right-hand column); none is expected unless a lever changes something outside the phases assigned."]
    return "\n".join(L) + "\n"


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(D))
    print("wrote", os.path.basename(OUT_JSON), os.path.basename(OUT_MD))


if __name__ == "__main__":
    main()
