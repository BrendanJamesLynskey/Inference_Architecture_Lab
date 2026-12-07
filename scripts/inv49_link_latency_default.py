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


def cost_table(P):
    """cell -> level (or '5us' / '1us' history) -> design -> cost per task at the 2026 middle price (seed 1) and the ratio to capacity-first on the same link."""
    raw = load(RAW)
    r48 = load(RAW48)
    rows = {}
    for r in raw["rows"]:
        d, lv = r["design"].rsplit("-", 1)
        level = {v: k for k, v in TAG.items()}[lv]
        rows.setdefault(r["cell"], {}).setdefault(level, {})[d] = r
    hist = {}
    for c in r48["cells"]:
        s1 = c["seeds"].get("1", {})
        for k, names in (("5us", {"capacity": "capacity", "speed": "speed", "hyb-hbm1": "hyb-hbm1"}), ("1us", {"capacity": "capacity-l1", "speed": "speed-l1", "hyb-hbm1": "hyb-hbm1-l1"})):
            for d, n in names.items():
                if n in s1:
                    hist.setdefault(c["cell"], {}).setdefault(k, {})[d] = s1[n]
    out = {}
    for cell in CELLS:
        e = {"levels": {}, "history": {}}
        for pk in ("2026|middle", "2026|high"):
            e["levels"][pk] = {}
            e["history"][pk] = {}
            for src, dst, names in ((rows.get(cell, {}), e["levels"][pk], None), (hist.get(cell, {}), e["history"][pk], None)):
                for lv, per in src.items():
                    cs = {d: g48.cost(rec, P[pk][d]) for d, rec in per.items() if d in BASE}
                    cap = cs.get("capacity")
                    dst[lv] = {d: {"usd_per_task": c, "ratio_to_capacity": (c / cap if c and cap and d != "capacity" else None), "status": per[d]["status"],
                                   "sessions": per[d].get("sessions_in_progress")} for d, c in cs.items()}
        out[cell] = e
    return out


def gm(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def knees():
    """INV-47's burst cells (70B, seed 1, capacity-first, speed-first, B200) at the three levels, through INV-47's own builder."""
    import inv47_latency_at_concurrency as I47
    out = {}
    for lv, f in KNEE_RAW.items():
        p = os.path.join(RES, f)
        if not os.path.exists(p):
            continue
        D = I47.build(load(p))
        for sc in I47.SCEN:
            for d in ("capacity", "speed", "b200"):
                c = D["cells"].get(f"70b|{sc}|{d}")
                if not c:
                    continue
                k = c.get("at_knee") or {}
                out.setdefault(lv, {})[f"{sc}|{d}"] = {"alone_tok_s": c["alone"]["tok_s_user"], "knee_sessions": k.get("sessions"), "devices": k.get("devices"), "usd_per_task": k.get("usd_per_task"),
                                                        "sessions_per_usd_hour": k.get("sessions_per_usd_hour"), "tok_s_at_128": c["at_count"]["128"]["tok_s_user"] if "128" in c["at_count"] else None,
                                                        "seeds": len(c["seeds"])}
    # history: INV-47's own (5 us) and INV-47b's 1 us
    for tag, f in (("5us", "inv47_raw.json"), ("1us", "inv47b_raw_link1us.json")):
        D = I47.build(load(os.path.join(RES, f)))
        for sc in I47.SCEN:
            for d in ("capacity", "speed", "b200"):
                c = D["cells"].get(f"70b|{sc}|{d}")
                if c:
                    k = c.get("at_knee") or {}
                    out.setdefault(tag, {})[f"{sc}|{d}"] = {"alone_tok_s": c["alone"]["tok_s_user"], "knee_sessions": k.get("sessions"), "devices": k.get("devices"), "usd_per_task": k.get("usd_per_task"),
                                                            "sessions_per_usd_hour": k.get("sessions_per_usd_hour"), "seeds": len(c["seeds"])}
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
    for cls, rows in SRC.items():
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
          "Seed 1. Ratios are to capacity-first on the same link latency (its 3-chip tensor group moves least). History columns are the same bracket at the old default (5 us a step, INV-40 and INV-48) and INV-48's 1 us.\n",
          "| Cell | Design | 5 us (old default) | 1 us (INV-48) | low | middle | high |", "|---|---|---|---|---|---|---|"]
    for cell in CELLS:
        e = D["cost"][cell]
        lv, hi = e["levels"]["2026|middle"], e["history"]["2026|middle"]
        for d in BASE:
            def cellv(src, k):
                r = src.get(k, {}).get(d)
                if not r or not r["usd_per_task"]:
                    return "n/a"
                return f"{usd(r['usd_per_task'])}" + ("" if d == "capacity" else f" ({xr(r['ratio_to_capacity'])})")
            L.append(f"| {cell} | {SHORT[d]} | {cellv(hi, '5us')} | {cellv(hi, '1us')} | {cellv(lv, 'low')} | {cellv(lv, 'middle')} | {cellv(lv, 'high')} |")
    L += ["", "At the 2026 high memory price (HBM3e at $58.33 a GB), the ratio to capacity-first:\n", "| Cell | Design | 5 us | low | middle | high |", "|---|---|---|---|---|---|"]
    for cell in CELLS:
        e = D["cost"][cell]
        lv, hi = e["levels"]["2026|high"], e["history"]["2026|high"]
        for d in ("speed", "hyb-hbm1"):
            def cv(src, k):
                r = src.get(k, {}).get(d)
                return "n/a" if not r or not r["ratio_to_capacity"] else xr(r["ratio_to_capacity"])
            L.append(f"| {cell} | {SHORT[d]} | {cv(hi, '5us')} | {cv(lv, 'low')} | {cv(lv, 'middle')} | {cv(lv, 'high')} |")
    L += ["", "## INV-47's knees at the three values (70B, seed 1)\n", "@@KNEES@@\n"]
    L += ["## Verdicts: which move\n", "@@VERDICTS@@\n"]
    L += ["## Expectations (committed before any run) against the result\n", "@@EXPECT@@\n"]
    L += ["## Limits\n", "@@LIMITS@@\n"]
    return "\n".join(L)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    D = build(path)
    json.dump(D, open(OUT_JSON, "w", encoding="utf-8"), indent=1, sort_keys=True)
    open(OUT_MD, "w", encoding="utf-8").write(render(D))
    print("wrote", OUT_JSON)


if __name__ == "__main__":
    main()
