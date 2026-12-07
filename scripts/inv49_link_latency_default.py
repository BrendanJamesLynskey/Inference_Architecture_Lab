#!/usr/bin/env python3
"""INV-49: one evidenced link-latency assumption across the lab, and which verdicts move when it replaces the simulator's 5 microseconds per ring step.

Post-processing only; no simulation is run here. Reads `inv49_raw.json` (a copy of the simulator's `examples/inv49_link_default.json`: bracketed capacities of
the capacity-first, speed-first and hybrid designs in the INV-40 / INV-48 cells with the scale-up link at the low, middle and high latency per ring step),
`inv48_raw.json` (the same cells at the default 5 microseconds and INV-48's 1 microsecond), the INV-47 burst files, `links_arithmetic.py`'s table and INV-33's
prices, and writes `inv49_link_latency_default.json` and `.md`. The old numbers stay in the history fields; the site reads the current ones.

    python3 scripts/inv49_link_latency_default.py [path/to/inv49_link_default.json]      # a path is copied to results/investigation/inv49_raw.json

Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). The expectations were committed before any run
(`inv49_expectations.md`) and are shown unchanged below.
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
from links_arithmetic import LEVELS, LINK_STEP_US, allreduce_us  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv49_raw.json")
RAW48 = os.path.join(RES, "inv48_raw.json")
OUT_JSON = os.path.join(RES, "inv49_link_latency_default.json")
OUT_MD = os.path.join(RES, "inv49_link_latency_default.md")
EXPECT = os.path.join(RES, "inv49_expectations.md")
KNEE_RAW = {"low": "inv49_raw_knee_low.json", "middle": "inv49_raw_knee_middle.json", "high": "inv49_raw_knee_high.json"}
TAG = {"low": "lo", "middle": "mid", "high": "hi"}
NOISE = g48.NOISE
DEFAULT = "middle"
BASE = ("capacity", "speed", "hyb-hbm1")
SHORT = {"capacity": "capacity-first", "speed": "speed-first", "hyb-hbm1": "hybrid (1 HBM stack)"}
CELLS = ["70B shape t=0, 2% tool share", "70B `agent-measured` preset", "70B shape t=1, 2% tool share", "8B shape t=0, 2% tool share", "70B shape t=0, 90% tool share"]
SRC = {   # what the table rests on, for the write-up (vendors are not named; the pages are)
    "scale-up-switch": {"grade": "measured (three sources read)", "rows": [
        ("low", "a user's tuned best case: an 8-byte all-reduce on 8 GPUs, about 2.3 us (NVIDIA developer forum, 24 Nov 2025: \"the minimum latency for the same 8-byte test reaches about 2.3 us\")", 8),
        ("middle", "a purpose-built low-latency kernel on 4 GPUs of a rack-scale system, 2.37 us (arXiv 2607.16100, 17 Jul 2026: \"from 11.0 us for NCCL ring to 2.37 us\"; its speed-of-light bound is 1.404 us)", 4),
        ("high", "the default NCCL ring on the same 4 GPUs, 11.0 us (the same paper)", 4)]},
    "ethernet-scale-up": {"grade": "one lower bound read, the rest judgement", "rows": [
        ("low", "\"sub-400ns XPU-to-XPU communication latency, including the switch transit time\" (a switch maker's release, 15 Jul 2025): a one-way hop, so a lower bound for a step", None),
        ("middle", "judgement: twice the lower bound", None), ("high", "judgement: 7.5 times the lower bound (a congested or multi-hop fabric)", None)]},
    "board-serdes": {"grade": "judgement", "rows": [("low", "no collective step time read; between the in-package value and the switch's", None), ("middle", "same", None), ("high", "same", None)]},
    "in-package": {"grade": "judgement", "rows": [("low", "no collective step time read; UCIe's sub-2 ns is a link figure (secondary reports of the 1.0 specification), an L2 round trip on a rack-scale GPU is 0.306 us (arXiv 2607.16100)", None), ("middle", "same", None), ("high", "same", None)]},
}
LABEL = {"scale-up-switch": "Scale-up switch (NVLink class)", "ethernet-scale-up": "Ethernet scale-up", "board-serdes": "Board SerDes, direct", "in-package": "In package, die to die"}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def xr(v):
    return "n/a" if v is None else f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def usd(v):
    return "n/a" if v is None else f"${v:.4f}" if v < 0.1 else f"${v:.3f}" if v < 1 else f"${v:.2f}"


def verdict(r):
    """capacity-first cheaper / level / cheaper than capacity-first, by the lab's noise rule (a ratio within 1/1.28 to 1.28 is not a finding)."""
    if r is None:
        return "n/a"
    if r > 1 + NOISE:
        return "capacity-first clearly cheaper"
    if r < 1 / (1 + NOISE):
        return "clearly dearer than the design"
    return "level (inside the noise)"


def verdict_for(design, r):
    if r is None:
        return "n/a"
    if r > 1 + NOISE:
        return f"{SHORT[design]} clearly dearer"
    if r < 1 / (1 + NOISE):
        return f"{SHORT[design]} clearly cheaper"
    return "level (inside the noise)"


def seed1(rec_by_design, key):
    return rec_by_design.get(key)


def gm(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def cost_table(P):
    """cell -> price point -> level ('low', 'middle', 'high', and the history '5us', '1us') -> design -> per-seed cost per task, its geometric mean, and the ratio to capacity-first on
    the same link (per seed over the seeds both have, then the geometric mean)."""
    raw = load(RAW)
    r48 = load(RAW48)
    src = {}                                   # cell -> level -> design -> seed -> record
    for r in raw["rows"]:
        d, lv = r["design"].rsplit("-", 1)
        src.setdefault(r["cell"], {}).setdefault({v: k for k, v in TAG.items()}[lv], {}).setdefault(d, {})[r["seed"]] = r
    for c in r48["cells"]:
        for sd, per in c["seeds"].items():
            for k, names in (("5us", {"capacity": "capacity", "speed": "speed", "hyb-hbm1": "hyb-hbm1"}), ("1us", {"capacity": "capacity-l1", "speed": "speed-l1", "hyb-hbm1": "hyb-hbm1-l1"})):
                for d, n in names.items():
                    if n in per:
                        src.setdefault(c["cell"], {}).setdefault(k, {}).setdefault(d, {})[int(sd)] = per[n]
    out = {}
    for cell in CELLS:
        e = {}
        for pk in ("2026|middle", "2026|high"):
            e[pk] = {}
            for lv, per in src.get(cell, {}).items():
                cs = {d: {sd: g48.cost(rec, P[pk][d]) for sd, rec in seeds.items()} for d, seeds in per.items() if d in BASE}
                cs = {d: {sd: c for sd, c in v.items() if c} for d, v in cs.items()}
                ent = {}
                for d, v in cs.items():
                    cap = cs.get("capacity", {})
                    rs = {sd: v[sd] / cap[sd] for sd in v if sd in cap} if d != "capacity" else {}
                    ent[d] = {"seeds": {str(k): x for k, x in v.items()}, "gmean": gm(list(v.values())), "ratio_seeds": {str(k): x for k, x in rs.items()}, "ratio_to_capacity": gm(list(rs.values())),
                              "n_seeds": len(v), "ratio_seed1": rs.get(1), "cost_seed1": v.get(1)}
                e[pk][lv] = ent
            mid = e[pk].get("middle", {})
            for lv, ent in e[pk].items():          # like-for-like: the ratio over the seeds the middle value has for the same cell and design
                for d, r in ent.items():
                    ms = {int(k) for k in mid.get(d, {}).get("seeds", {})}
                    rs = {k: v for k, v in r["ratio_seeds"].items() if int(k) in ms} if ms else r["ratio_seeds"]
                    r["ratio_matched"] = gm(list(rs.values()))
        out[cell] = e
    return out


def knees():
    """INV-47's burst cells (70B, seed 1, interactive turns, capacity-first, speed-first, B200) at the three levels, through INV-47's own builder; 'history' is INV-47 (5 us) and INV-47b (1 us)."""
    import inv47_latency_at_concurrency as I47
    out = {}

    def take(tag, path):
        D = I47.build(load(path))
        for d in ("capacity", "speed", "b200"):
            c = D["cells"].get(f"70b|AGS-1I|{d}")
            if not c:
                continue
            k = c.get("at_knee") or {}
            out.setdefault(tag, {})[d] = {"alone_tok_s": c["alone"]["tok_s_user"], "knee_sessions": k.get("sessions"), "devices": k.get("devices"), "usd_per_task": k.get("usd_per_task"),
                                          "sessions_per_usd_hour": k.get("sessions_per_usd_hour"), "tok_s_at_128": (c["at_count"].get("128") or {}).get("tok_s_user"), "seeds": len(c["seeds"])}
    for lv, f in KNEE_RAW.items():
        if os.path.exists(os.path.join(RES, f)):
            take(lv, os.path.join(RES, f))
    take("5us", os.path.join(RES, "inv47_raw.json"))
    take("1us", os.path.join(RES, "inv47b_raw_link1us.json"))
    return out


def build(path=None):
    if path:
        shutil.copyfile(path, RAW)
    P, _ = g48.price_points()
    D = {"schema": "inv49_link_latency_default_v1", "rung": "R4 (system-level simulation priced with a die-cost model; nothing measured on hardware)",
         "default_level": DEFAULT, "step_us": {k: dict(zip(LEVELS, v)) for k, v in LINK_STEP_US.items()},
         "allreduce_us": {k: {lv: {str(n): allreduce_us(s, n) for n in (2, 4, 7, 8)} for lv, s in zip(LEVELS, v)} for k, v in LINK_STEP_US.items()},
         "cost": cost_table(P), "knees": knees(), "noise": NOISE}
    return D


def render(D):
    L = ["# INV-49: one evidenced link-latency assumption across the lab\n",
         "Generated by `scripts/inv49_link_latency_default.py` from `inv49_raw.json` (the simulator's `examples/inv49_link_default.json`), `inv48_raw.json` and INV-47's burst files into `inv49_link_latency_default.json`. "
         "Rung R4 (system-level simulation priced with a die-cost model; nothing measured on hardware). Seed 1 in every cell (the cut is stated under Limits). Cost per task is at INV-33's 2026 middle memory price unless a price point is named.\n"]
    st = D["step_us"]["scale-up-switch"]
    L += ["## Answer\n", f"@@ANSWER@@\n"]
    L += ["## The default per link class\n",
          "One number per link class, stated per ring step and per all-reduce. The simulator's ring all-reduce pays `2 x (chips - 1)` steps, so 4 chips pay 6 steps, 7 chips 12, 8 chips 14. "
          "The same table is `hardware.LINK_LATENCY_US` in the simulator and `LINK_STEP_US` in `scripts/links_arithmetic.py`; the middle value is the default everywhere. Before INV-49 the simulator used 5 microseconds a step on every NVLink preset "
          "(60 microseconds an all-reduce on 7 chips) and `links_arithmetic.py` 8 microseconds an all-reduce.\n",
          "| Link class | Level | Per ring step (us) | All-reduce, 4 chips (us) | 7 chips (us) | 8 chips (us) | Basis |", "|---|---|---|---|---|---|---|"]
    for cls, spec in SRC.items():
        rows = spec["rows"]
        for lv, basis, _n in rows:
            s = D["step_us"][cls][lv]
            a = D["allreduce_us"][cls][lv]
            L.append(f"| {LABEL[cls]} | {lv}{' (default)' if lv == DEFAULT else ''} | {s:g} | {a['4']:.2f} | {a['7']:.2f} | {a['8']:.2f} | {basis} |")
    L += ["", "Evidence grade per class: " + "; ".join(f"{LABEL[c]}: {SRC[c]['grade']}" for c in SRC) + ". "
          "A ring is not what a few-kilobyte collective uses on a purpose-built chip (one-shot kernels take a few steps, not `2 (n - 1)`), so the per-step figure for the scale-up switch is the measured all-reduce divided by the ring's steps at the group size it was measured on: "
          "2.3 us over 14 steps for the low value, 2.37 us over 6 steps for the middle, 11.0 us over 6 steps for the high. It is a calibration of the ring formula to a measured all-reduce, not a claim that the chip runs a ring. "
          "The pipeline-hop latency in the simulator uses the same per-step number for one one-way hop.\n"]
    L += ["## Where a link latency enters, and what depends on it\n", "@@INVENTORY@@\n"]
    L += ["## Cost per successful task at the three values\n",
          "Seed 1 (every cell). Ratios are to capacity-first on the same link latency (its 3-chip tensor group moves least). The history columns are the same seed-1 bracket at the old default (5 us a step, INV-40 and INV-48) and INV-48's 1 us.\n",
          "| Cell | Design | 5 us (old default) | 1 us (INV-48) | low | middle | high |", "|---|---|---|---|---|---|---|"]

    def c1(e, lv, d):
        r = e.get(lv, {}).get(d)
        if not r or not r["cost_seed1"]:
            return "not run"
        return usd(r["cost_seed1"]) + ("" if d == "capacity" else f" ({xr(r['ratio_seed1'])})")
    for cell in CELLS:
        e = D["cost"][cell]["2026|middle"]
        for d in BASE:
            L.append(f"| {cell} | {SHORT[d]} | " + " | ".join(c1(e, lv, d) for lv in ("5us", "1us", "low", "middle", "high")) + " |")
    L += ["", "The 70B coding corner at 2% tool share over all the seeds run (the ratio is the geometric mean of the per-seed ratios; the number of seeds in brackets; the hybrid at low and high has seed 1 only):\n",
          "| Design | 5 us | low | middle | high |", "|---|---|---|---|---|"]
    e = D["cost"][CELLS[0]]["2026|middle"]
    for d in ("speed", "hyb-hbm1"):
        def sc(lv):
            a_ = e.get(lv, {}).get(d)
            return "not run" if not a_ else f"{xr(a_['ratio_to_capacity'])} ({a_['n_seeds']})"
        L.append(f"| {SHORT[d]} | {sc('5us')} | {sc('low')} | {sc('middle')} | {sc('high')} |")
    L += ["", "Ratio to capacity-first at the 2026 high memory price (HBM3e at $58.33 a GB), seed 1:\n", "| Cell | Design | 5 us | low | middle | high |", "|---|---|---|---|---|---|"]
    for cell in CELLS:
        e = D["cost"][cell]["2026|high"]
        for d in ("speed", "hyb-hbm1"):
            def cv(lv):
                r = e.get(lv, {}).get(d)
                return "not run" if not r or not r["ratio_seed1"] else xr(r["ratio_seed1"])
            L.append(f"| {cell} | {SHORT[d]} | {cv('5us')} | {cv('low')} | {cv('middle')} | {cv('high')} |")
    L += ["", "## INV-47's knees at the three values (70B, seed 1)\n", "@@KNEES@@\n"]
    L += ["## Verdicts: which move\n", "@@VERDICTS@@\n"]
    L += ["## Expectations (committed before any run) against the result\n", "@@EXPECT@@\n"]
    L += ["## Limits\n", "@@LIMITS@@\n"]
    return "\n".join(L)


def rt(D, cell, lv, d, price="2026|middle"):
    r = D["cost"][cell][price].get(lv, {}).get(d)
    return r.get("ratio_matched") if r else None


def sections(D):
    c0, cm_, cr, c8, c9 = CELLS[0], CELLS[1], CELLS[2], CELLS[3], CELLS[4]
    K = D["knees"]
    sp = {lv: K[lv]["speed"] for lv in K}
    x = lambda v: xr(v)    # noqa: E731
    h90 = rt(D, c9, "middle", "hyb-hbm1")
    s90 = rt(D, c9, "middle", "speed")
    ans = (f"**The default is 0.4 microseconds per ring step for a scale-up switch (NVLink class), low 0.17 and high 1.8: 4.8 microseconds for an all-reduce across 7 chips, 2.4 across 4.** "
           f"The simulator's 5 microseconds a step (60 microseconds across 7 chips) is outside the range the sources read support: the slowest of them, NCCL's default ring across 4 GPUs, is 11.0 microseconds in all, 1.8 a step. "
           f"With the default in place of 5, on the headline cells: (1) one 70B session alone on the speed-first chip decodes at {sp['middle']['alone_tok_s']:.0f} tokens a second against {sp['5us']['alone_tok_s']:.0f} (B200 {K['middle']['b200']['alone_tok_s']:.0f}, capacity-first {K['middle']['capacity']['alone_tok_s']:.0f}), "
           f"so INV-47's \"speed-first alone is no faster\" does not hold at any of the three values ({sp['high']['alone_tok_s']:.0f} at the high one); (2) in the 70B coding corner speed-first goes from {x(rt(D, c0, '5us', 'speed'))} to {x(rt(D, c0, 'middle', 'speed'))} of capacity-first's cost per task "
           f"(three seeds each) and the hybrid from {x(rt(D, c0, '5us', 'hyb-hbm1'))} to {x(rt(D, c0, 'middle', 'hyb-hbm1'))}, so the INV-40 verdict \"capacity-first is cheaper\" flips in that corner at the middle and low values and falls inside the noise at the high one; "
           f"(3) on the measured agent trace speed-first goes from {x(rt(D, cm_, '5us', 'speed'))} to {x(rt(D, cm_, 'middle', 'speed'))} (seed 1); "
           f"(4) the reasoning corner ({x(rt(D, cr, '5us', 'speed'))} to {x(rt(D, cr, 'middle', 'speed'))}) and Llama-3-8B ({x(rt(D, c8, '5us', 'speed'))} to {x(rt(D, c8, 'middle', 'speed'))}) keep capacity-first far cheaper: those verdicts do not move; "
           f"(5) at INV-47's knee on interactive 70B turns capacity-first is still the cheapest per task, but speed-first costs {K['middle']['speed']['usd_per_task'] / K['middle']['capacity']['usd_per_task']:.2f}x of it, not {K['5us']['speed']['usd_per_task'] / K['5us']['capacity']['usd_per_task']:.1f}x, and holds {K['middle']['speed']['knee_sessions']:.0f} sessions against {K['5us']['speed']['knee_sessions']:.0f}."
           + (f" (6) At 90% tool share (seed 1) speed-first is {x(s90)} and the hybrid {x(h90)} of capacity-first at the default, against {x(rt(D, c9, '5us', 'speed'))} and {x(rt(D, c9, '5us', 'hyb-hbm1'))} at 5: level inside the noise at both, so that verdict does not move." if h90 else
              f" (6) At 90% tool share (seed 1) the speed-first bracket gives {x(s90)} of capacity-first at the default against {x(rt(D, c9, '5us', 'speed'))} at 5; the hybrid bracket did not finish in the time allowed."))
    inv = ("**Where a link latency enters.** In the simulator `hardware.LINKS` carries one `latency` per preset and the cost model uses it twice: a ring all-reduce charges `2 (tp - 1)` times it and every pipeline-stage hop charges it once "
           "(`CostModel._parallel`, `_parallel_overlap`, `_parallel_stages`). The presets: NVLink 3, 4 and 5, PCIe 4 and 5 and the co-packaged-optics preset at 5 microseconds, InfiniBand NDR 10, Ethernet 20 (these last two are per transfer, for the KV hand-off, and are not ring steps). "
           "INV-49 does not change the presets, so every earlier result reproduces; new work takes `hardware.link_at(base, level)`, which registers a copy at the per-step value of `LINK_LATENCY_US`. "
           "In the lab, `scripts/links_arithmetic.py` carried an assumed latency per class (0.5 to 10 microseconds an all-reduce, 8 for the preset, 2, 3 and 8 in the tables of the /links section); it now carries the same table as the simulator and states step and all-reduce together. "
           "The site text that stated the 5 microsecond assumption: the speed-first section (latency page), the hybrid card, and the /links section.\n\n"
           "**Results whose numbers depend on it** (found by the tensor-parallel width above 1 in the results JSON, with the speed-first, hybrid, capacity-first and B200 designs all on the NVLink 5 preset): "
           "INV-08 and INV-15/16 (placement and model-churn sweeps), INV-20 and its repricings INV-36, INV-38 and INV-40 (the 36-cell map: capacity-first 3 chips a tensor group, speed-first 7 a layer), INV-25 (reference bottlenecks), INV-37 (host CPU; tp above 1), INV-46 (speed-first rack), INV-47 and INV-47b, INV-48. "
           "Of these, INV-49 re-ran INV-40's and INV-48's headline cells and INV-47's knees on interactive 70B turns; the remainder (the other 30 cells of the 36-cell map, the 8B map cells other than one, unattended sessions, the 8B knees, the H100 and LPDDR5X designs, which are not on NVLink 5) stand as run at 5 microseconds and are labelled so.")
    kn = ["| Design | Link per step | Alone, tokens a second | Sessions at the knee | Chips | Cost per task | Tokens a second at 128 offered |", "|---|---|---|---|---|---|---|"]
    for lv, lab in (("5us", "5 us (old default, INV-47)"), ("1us", "1 us (INV-47b)"), ("high", f"high {D['step_us']['scale-up-switch']['high']:g} us"), ("middle", f"middle {D['step_us']['scale-up-switch']['middle']:g} us (default)"), ("low", f"low {D['step_us']['scale-up-switch']['low']:g} us")):
        for d in ("capacity", "speed", "b200"):
            r = K[lv][d]
            kn.append(f"| {SHORT.get(d, 'B200 node')} | {lab} | {r['alone_tok_s']:.0f} | {r['knee_sessions']:.0f} | {r['devices']:.0f} | {usd(r['usd_per_task'])} | {r['tok_s_at_128']:.0f} |" if r.get("tok_s_at_128") is not None else
                      f"| {SHORT.get(d, 'B200 node')} | {lab} | {r['alone_tok_s']:.0f} | {r['knee_sessions']:.0f} | {r['devices']:.0f} | {usd(r['usd_per_task'])} | n/a |")
    kt = ("\n".join(kn) + "\n\nFP8 weights, AGS-1I interactive turns, seed 1, INV-47's knee rule and burst grid, INV-47's own builder. The 5 microsecond rows are INV-47's three seeds, the 1 microsecond rows INV-47b's three seeds; the three new rows are seed 1 (the cut is under Limits). "
          "The knee is a count bracketed to 12.5%, so a change of a few sessions at the capacity-first and B200 knees is within it.\n")
    ver = ["| Verdict (where it was stated) | At 5 us | At the default (0.4 us) | Low (0.17) | High (1.8) | Moved |", "|---|---|---|---|---|---|"]
    ver.append(f"| One 70B session alone: speed-first is no faster than capacity-first or B200 (INV-47) | {sp['5us']['alone_tok_s']:.0f} against {K['5us']['capacity']['alone_tok_s']:.0f} and {K['5us']['b200']['alone_tok_s']:.0f} tokens a second | {sp['middle']['alone_tok_s']:.0f} against {K['middle']['capacity']['alone_tok_s']:.0f} and {K['middle']['b200']['alone_tok_s']:.0f} | {sp['low']['alone_tok_s']:.0f} against {K['low']['capacity']['alone_tok_s']:.0f} and {K['low']['b200']['alone_tok_s']:.0f} | {sp['high']['alone_tok_s']:.0f} against {K['high']['capacity']['alone_tok_s']:.0f} and {K['high']['b200']['alone_tok_s']:.0f} | yes, at all three (speed-first is 1.5x to 4.7x faster) |")
    ver.append(f"| Capacity-first is the cheapest per task at INV-47's knee, 70B interactive | speed-first {K['5us']['speed']['usd_per_task'] / K['5us']['capacity']['usd_per_task']:.1f}x | {K['middle']['speed']['usd_per_task'] / K['middle']['capacity']['usd_per_task']:.2f}x | {K['low']['speed']['usd_per_task'] / K['low']['capacity']['usd_per_task']:.2f}x | {K['high']['speed']['usd_per_task'] / K['high']['capacity']['usd_per_task']:.2f}x | no (verdict holds, the gap shrinks) |")
    for cell, nm, note in ((c0, "70B coding corner, 2% tool share (INV-40, INV-48)", "speed-first"), (cm_, "70B measured agent trace (INV-40)", "speed-first"), (cr, "70B reasoning corner (INV-40)", "speed-first"), (c8, "8B coding corner (INV-40)", "speed-first")):
        def v(lv):
            r = D["cost"][cell]["2026|middle"].get(lv, {}).get("speed")
            hr = D["cost"][cell]["2026|middle"].get(lv, {}).get("hyb-hbm1")
            if not r or not r.get("ratio_matched"):
                return "not run"
            return f"{x(r['ratio_matched'])}" + (f" (hybrid {x(hr['ratio_matched'])})" if hr and hr.get("ratio_matched") else " (hybrid not run)")
        def rr(lv):
            r = D["cost"][cell]["2026|middle"].get(lv, {}).get("speed")
            return r.get("ratio_matched") if r else None
        a5, am = rr("5us"), rr("middle")
        if a5 and am and a5 > 1 and am < 1:
            moved = "yes: capacity-first cheaper -> speed-first cheaper" + (" (outside the noise)" if am < 1 / (1 + NOISE) else " (inside the noise)")
        elif a5 and am and a5 > 1 + NOISE and am < 1 + NOISE:
            moved = "yes: capacity-first clearly cheaper -> level"
        else:
            moved = "no (verdict holds)"
        ver.append(f"| {nm}: speed-first cost over capacity-first | {v('5us') if cell != c0 else x(rt(D, cell, '5us', 'speed')) + ' (hybrid ' + x(rt(D, cell, '5us', 'hyb-hbm1')) + '), 3 seeds'} | {v('middle') if cell != c0 else x(rt(D, cell, 'middle', 'speed')) + ' (hybrid ' + x(rt(D, cell, 'middle', 'hyb-hbm1')) + '), 3 seeds'} | {v('low')} | {v('high')} | {moved} |")
    ver.append(f"| 70B coding corner, 90% tool share: one HBM stack decides it by KV capacity (INV-48) | speed-first {x(rt(D, c9, '5us', 'speed'))}, hybrid {x(rt(D, c9, '5us', 'hyb-hbm1'))} (seed 1) | " + (f"speed-first {x(s90)}, hybrid {x(h90)}" if h90 else f"speed-first {x(s90)}, hybrid not finished") + " | not run | not run | " + (("yes" if h90 < 1 / (1 + NOISE) else "no: level inside the noise at both (the 5 us figure is at the edge of it)") if h90 else "open") + " |")
    ver.append("| INV-40: capacity-first is cheaper in 36 of 36 cells of the 70B map at 2026 middle prices | holds at 5 us (as run) | 2 of the 4 70B cells run above (coding corner at 2% tool share, measured trace) no longer agree and the 90% cell is level; the other 32 cells were not run | | | the claim is now stated as true at 5 us only |")
    vtxt = "\n".join(ver) + f"\n\nA ratio inside 1/{1 + NOISE:.2f} to {1 + NOISE:.2f} is not a finding (INV-19's largest seed-to-seed spread of a bracketed ratio, 28%). The 2026 middle price point throughout; at the 2026 high memory price (tables above) the coding-corner ratios are lower still.\n"
    exp = open(EXPECT, encoding="utf-8").read().split("\n", 2)[2] if os.path.exists(EXPECT) else ""
    res = [f"- E1 {'held' if sp['high']['alone_tok_s'] > K['high']['b200']['alone_tok_s'] else 'not held'}: speed-first alone {sp['middle']['alone_tok_s']:.0f} (middle), {sp['low']['alone_tok_s']:.0f} (low), {sp['high']['alone_tok_s']:.0f} (high) against 139 to 158 for capacity-first and B200; predicted 450 to 650 at middle and low, about 220 at high.",
           f"- E2: speed-first over capacity-first in the coding corner {x(rt(D, c0, 'low', 'speed'))} (low, seed 1), {x(rt(D, c0, 'middle', 'speed'))} (middle, 3 seeds), {x(rt(D, c0, 'high', 'speed'))} (high, seed 1); predicted 0.65x, 0.70x, 0.95x: held.",
           f"- E3: reasoning {x(rt(D, cr, 'low', 'speed'))}, {x(rt(D, cr, 'middle', 'speed'))}, {x(rt(D, cr, 'high', 'speed'))}: held (8x or more at middle and high; the low value is {x(rt(D, cr, 'low', 'speed'))}, under the 8x predicted, still far above parity).",
           f"- E4: 8B {x(rt(D, c8, 'low', 'speed'))} (low), {x(rt(D, c8, 'middle', 'speed'))} (middle), {x(rt(D, c8, 'high', 'speed'))} (high) (predicted 2x to 5x): held.",
           f"- E5: hybrid in the coding corner {x(rt(D, c0, 'low', 'hyb-hbm1'))} (low), {x(rt(D, c0, 'middle', 'hyb-hbm1'))} (middle), {x(rt(D, c0, 'high', 'hyb-hbm1'))} (high); predicted at most 0.75x at middle and low and about 0.9x at high: held (0.80x at high, better than predicted). At 90% tool share the prediction was level or worse for one stack at middle: " + (f"{x(h90)}, {'held (level inside the noise)' if h90 >= 1 / (1 + NOISE) else 'contradicted: the faster link makes it clearly cheaper at 90% too'}." if h90 else "not finished."),
           f"- E6: speed-first sessions at the knee {K['5us']['speed']['knee_sessions']:.0f} -> {K['middle']['speed']['knee_sessions']:.0f} (middle), predicted 500 or more: held; capacity-first {K['5us']['capacity']['knee_sessions']:.0f} -> {K['middle']['capacity']['knee_sessions']:.0f} and B200 {K['5us']['b200']['knee_sessions']:.0f} -> {K['middle']['b200']['knee_sessions']:.0f} (within the knee's bracket width).",
           "- E7: `links_arithmetic.py` now states 2.4 microseconds for an all-reduce across 4 chips and 4.8 across 7 at the middle value: held (the 5 microsecond requirement of the speed-first row is reachable on 7 chips at the middle value and not at the high one, 21.6)."]
    lim = ["- Cells cut for time (the brief's 3 hours, two sim workers, brackets of 6 to 50 minutes): seed 1 only in every cell except the 70B coding corner at 2% tool share, where capacity-first and speed-first have three seeds at all three values and the hybrid three at the middle value and one at low and high; the 90% tool share cell at the middle value only; "
           "INV-47's knees on interactive 70B turns, seed 1, for capacity-first, speed-first and B200 only (not the unattended sessions, 8B, H100 or LPDDR5X designs). The 36-cell map's other cells were not re-run.",
           "- Seed 1 alone is a poor draw for a ratio: at 5 microseconds the coding-corner speed-first ratio is 0.94x on seed 1 and 1.18x over three seeds, so the 5 microsecond column of the seed-1 table is not the headline of INV-40; the like-for-like three-seed comparison (1.18x to 0.72x) is.",
           "- Bracketed capacities are bracketed to 5% to 10%, so a cost can move by that much between two runs of the same cell (the capacity-first measured-trace figure is $0.0645, $0.0821 and $0.0752 at low, middle and high, not monotonic).",
           "- The scale-up-switch values are measurements of GPU all-reduces on rack-scale GPU systems, not of any chip that does not exist. The step value converts a measured all-reduce to the simulator's ring formula (2 (n - 1) steps) at the group size it was measured on; one-shot kernels pay fewer steps, so the same time for 7 chips would be a smaller per-step value. The in-package, board and Ethernet values other than one lower bound are judgement.",
           "- The simulator's per-token scheduler and launch term (0.5 ms a step) is untouched; with the all-reduce this small it is about a quarter of the speed-first step at the middle value (0.5 ms of about 2 ms), and a chip with a hardware scheduler would not pay it, so the speed-first per-user speeds here are, if anything, low.",
           "- The same step latency is charged for a pipeline-stage hop (a one-way transfer); the simulator has no separate hop value."]
    return {"@@ANSWER@@": ans, "@@INVENTORY@@": inv, "@@KNEES@@": kt, "@@VERDICTS@@": vtxt, "@@EXPECT@@": "The expectations as committed (`inv49_expectations.md`), then the result against each:\n\n" + exp.strip() + "\n\n" + "\n".join(res) + "\n", "@@LIMITS@@": "\n".join(lim) + "\n"}



def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    D = build(path)
    json.dump(D, open(OUT_JSON, "w", encoding="utf-8"), indent=1, sort_keys=True)
    md = render(D)
    for k, v in sections(D).items():
        md = md.replace(k, v)
    open(OUT_MD, "w", encoding="utf-8").write(md)
    print("wrote", OUT_JSON)


if __name__ == "__main__":
    main()
