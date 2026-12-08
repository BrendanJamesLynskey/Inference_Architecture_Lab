#!/usr/bin/env python3
"""INV-56: how many more sessions the capacity-first chip holds at the latency target when the KV of sessions waiting on tools is parked in host memory, than when every KV stays in HBM.

Post-processing only; no simulation is run here. Reads `inv56_raw.json` (a copy of the simulator's `examples/inv56_sessions_held.json`, written by `examples/inv56_sessions_held.py --report`: every
bracket of the parked and the native designs with the keep / swap / drop counts of the held run) and `inv56_binding.jsonl` (INV-25's doubling test at the first failing count), and writes
`inv56_sessions_held.json` and `.md`.

    python3 scripts/inv56_sessions_held.py [path/to/inv56_sessions_held.json [path/to/inv56_binding.jsonl]]    # a path is copied to results/investigation/

Rung R4 (system-level simulator; nothing measured on hardware). Capacity-first: three chips of four HBM3e stacks, FP8 weights, the job stack of INV-51/52 whose lever sets `kv_format = fp8`, so the KV
cache is 8-bit (163,840 bytes a token at 70B); the raw file records the configuration check. A ratio is parked over native sessions in progress at the largest session count that meets the target,
same cell, same seed, same precision. The expectations were committed before any run (`inv56_expectations.md`) and are shown unchanged.
"""
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv56_raw.json")
BIND = os.path.join(RES, "inv56_binding.jsonl")
OUT_JSON = os.path.join(RES, "inv56_sessions_held.json")
OUT_MD = os.path.join(RES, "inv56_sessions_held.md")
NOISE = 0.28            # INV-19: a ratio inside 1/1.28 to 1.28 is not a finding
KV_BYTES_PER_TOKEN = 163840          # 70B, 8-bit KV: 2 x 80 layers x 8 KV heads x 128 x 1 byte (checked against the simulator's configuration below)
C2, C50, MEAS, C90 = "70B shape t=0, 2% tool share", "70B shape t=0, 50% tool share", "70B `agent-measured` preset", "70B shape t=0, 90% tool share"
CELLS = [C2, C50, MEAS, C90]
SHORT = {C2: "coding agent, 2% of the time waiting on tools", C50: "coding agent, 50% waiting", MEAS: "real agent sessions (measured trace)", C90: "agents mostly waiting on tools (90%)"}
NAT = "cap-fp8-mid"
LINKS = {"def": ("cap-fp8-park-def-mid", "64 GB/s a chip (PCIe Gen5 x16, the simulator default)"), "slow": ("cap-fp8-park-slow-mid", "16 GB/s a chip (0.25x)"),
         "fast": ("cap-fp8-park-fast-mid", "256 GB/s a chip (4x, assumed)")}


def load_raw(path=None, bpath=None):
    if path:
        shutil.copyfile(path, RAW)
    if bpath and os.path.exists(bpath):
        shutil.copyfile(bpath, BIND)
    return json.load(open(RAW, encoding="utf-8"))


def gm(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def xr(v):
    return f"{v:.2f}x" if v < 10 else f"{v:.1f}x"


def rows_of(raw, cell, design):
    return {str(r["seed"]): r for r in raw["rows"] if r["cell"] == cell and r["design"] == design}


def host_memory(r):
    """Host DRAM the parked sessions hold at the held count (an estimate): sessions in progress x the share of their time waiting on a tool x the mean context at resume x the bytes of KV a token.
    The raw run covers two three-chip instances (six devices); the figure is given for both and for one."""
    w = r["waits"]
    resumes = w["keep"] + w["swap"] + w["discard"]
    ctx = r["resumed_tokens"] / resumes
    parked = r["sessions_in_progress"] * r["tool_wait_frac"]
    gb = parked * ctx * KV_BYTES_PER_TOKEN / 1e9
    return {"parked_sessions": parked, "mean_context_tokens_at_resume": ctx, "gb_total": gb, "instances": r["devices"] // 3, "gb_per_instance": gb / (r["devices"] // 3)}


def build(path=None, bpath=None):
    raw = load_raw(path, bpath)
    cc = raw["meta"]["config_check"]
    assert cc["kv_format_in_job_config"] == "fp8" and cc["weight_format"] == "fp8" and cc["tool_wait_kv"] == "adaptive", "the job configuration changed; the precision statements need rewording"
    assert cc["host_link_bw_GBs"] == 192.0, "the default host link (3 x 64 GB/s) changed"
    out = {"meta": {"rung": "R4 (system-level simulation; nothing measured on a chip)", "noise_band": NOISE, "kv_bytes_per_token": KV_BYTES_PER_TOKEN, "config_check": cc,
                    "weights": "8-bit (FP8) in every run; KV cache 8-bit (FP8), set by the job stack `prefix+adaptive+chunked+kv-fp8` of INV-51 and INV-52 (`kv_format` is set; the simulator's own default, BF16, does not apply)",
                    "hosts": {k: v[1] for k, v in LINKS.items()}, "designs": raw["meta"]["designs"]}, "cells": {}, "binding": {}}
    for cell in CELLS:
        nat = rows_of(raw, cell, NAT)
        e = {"native": {s: dict(sessions=r["sessions_in_progress"], kv_peak_frac=r["kv_peak_frac"], kept_contexts_dropped=r["kept_contexts_dropped"], tool_wait_frac=r["tool_wait_frac"], first_failing_n=r["hi"], devices=r["devices"])
                        for s, r in nat.items()}, "parked": {}}
        for lk, (d, _) in LINKS.items():
            pk = rows_of(raw, cell, d)
            if not pk:
                continue
            ent = {}
            for s, r in pk.items():
                x = dict(sessions=r["sessions_in_progress"], waits=r["waits"], first_failing_n=r["hi"], tool_wait_frac=r["tool_wait_frac"], kept_contexts_dropped=r["kept_contexts_dropped"])
                if s in nat:
                    x["ratio_to_native"] = r["sessions_in_progress"] / nat[s]["sessions_in_progress"]
                    x["inside_noise"] = 1 / (1 + NOISE) <= x["ratio_to_native"] <= 1 + NOISE
                ent[s] = x
            rs = [x["ratio_to_native"] for x in ent.values() if "ratio_to_native" in x]
            e["parked"][lk] = {"seeds": ent, "n_seeds": len(rs), "ratio_gm": gm(rs) if rs else None, "ratio_min": min(rs) if rs else None, "ratio_max": max(rs) if rs else None}
        if "def" in e["parked"] and "1" in pk_rows(raw, cell):
            e["host_memory_seed1_default"] = host_memory(pk_rows(raw, cell)["1"])
        out["cells"][cell] = e
    for l in open(BIND, encoding="utf-8"):
        b = json.loads(l)
        cell, seed, design = b["key"].split("|")
        s = b["slo"]
        out["binding"][b["key"]] = {"cell": cell, "design": design, "seed": seed, "first_failing_n": b["hi"], "slo": s, "regained_by": [k for k in ("kvcap", "bw", "flops") if s[k] >= 0.9]}
    json.dump(out, open(OUT_JSON, "w"), indent=1, sort_keys=True)
    open(OUT_MD, "w").write("\n".join(build_md(out)) + "\n")
    return out


def pk_rows(raw, cell):
    return rows_of(raw, cell, LINKS["def"][0])


def seed1(p):
    return p["seeds"]["1"]["ratio_to_native"]


def build_md(o):
    c = o["cells"]
    d90, d50, dm, d2 = (c[x]["parked"]["def"] for x in (C90, C50, MEAS, C2))
    w = []
    a = w.append
    a("# INV-56: how many more sessions the capacity-first chip holds when waiting sessions' KV is parked in host memory")
    a("")
    a("Generated by `scripts/inv56_sessions_held.py` from `inv56_raw.json` (the simulator's `examples/inv56_sessions_held.json`) and `inv56_binding.jsonl` into `inv56_sessions_held.json`. Rung R4 (system-level simulator; nothing measured on a chip). "
      "Capacity-first: three chips of four HBM3e stacks, 8-bit (FP8) weights, 8-bit (FP8) KV cache (the job stack of INV-51 and INV-52 sets `kv_format = fp8`; checked in the simulator's configuration, recorded in the raw file), link 0.4 microseconds a ring step. "
      "\"Sessions held\" is the simulator's sessions in progress at the largest session count that meets the target (90% of calls inside 2 s to the first token and 30 ms a token; INV-19's bracketing probe), sessions mid-call and sessions waiting on a tool alike. "
      "A ratio inside 1/1.28 to 1.28 is not a finding (INV-19's noise band).")
    a("")
    a(f"**With 8-bit weights and an 8-bit KV cache the capacity-first chip holds about {xr(d90['ratio_gm'])} the sessions its HBM holds, but only when sessions spend about 90% of their time waiting on tools "
      f"(70B coding agent, three seeds {xr(d90['ratio_min'])} to {xr(d90['ratio_max'])}, host link 64 GB/s a chip). At 50% waiting, on the measured agent trace and at 2% the parked design holds no more sessions than the one that keeps the KV in HBM "
      f"({xr(d50['ratio_gm'])}, {xr(dm['ratio_gm'])} and {xr(d2['ratio_gm'])}; all inside the noise band).** The gain needs a fast copy: at 90% waiting the ratio is "
      f"{xr(c[C90]['parked']['slow']['ratio_gm'])} with a 16 GB/s link, {xr(seed1(d90))} at 64 GB/s and {xr(c[C90]['parked']['fast']['ratio_gm'])} at 256 GB/s a chip (all seed 1; the fast link is assumed). "
      "The parked sessions need host memory: about " f"{c[C90]['host_memory_seed1_default']['gb_per_instance'] / 1000:.1f} terabytes for each three-chip instance at 90% waiting (an estimate, below); the simulator does not limit or price it.")
    a("")
    a("## Sessions held, parked against kept in HBM")
    a("")
    a("Seed 1 unless the seeds column says more; the ratio is the geometric mean over the seeds, each seed against the native run of the same seed. The native runs are INV-51's for 2%, the measured trace and 90% (seeds 1 to 3 at 2% and 90%); the 50% native run is new.")
    a("")
    a("| Workload | Host link per chip | Sessions held, KV kept in HBM | Sessions held, KV parked | Ratio | Seeds | What the policy did at the held count (seed 1) |")
    a("|---|---|---|---|---|---|---|")
    for cell in CELLS:
        e = c[cell]
        for lk in ("def", "slow", "fast"):
            if lk not in e["parked"]:
                continue
            p = e["parked"][lk]
            s1 = p["seeds"]["1"]
            ns = sorted(p["seeds"])
            nat = "; ".join(f"{e['native'][s]['sessions']:.1f}" for s in ns if s in e["native"])
            par = "; ".join(f"{p['seeds'][s]['sessions']:.1f}" for s in ns)
            wt = s1["waits"]
            tot = wt["keep"] + wt["swap"] + wt["discard"]
            a(f"| {SHORT[cell]} | {LINKS[lk][1]} | {nat} | {par} | {xr(p['ratio_gm'])} | {p['n_seeds']} | kept {wt['keep']:,} of {tot:,} waits, swapped {wt['swap']:,} |")
    a("")
    a("The native designs at the same cells keep the KV pinned over every wait (`keep`) and drop the oldest kept contexts to recompute them only when the pool is full: dropped contexts at 90% waiting were "
      f"{', '.join(str(c[C90]['native'][s]['kept_contexts_dropped']) for s in sorted(c[C90]['native']))} (seeds 1 to 3), so the native count already leans on recompute there. The parked design chooses per wait (`adaptive`, INV-36's `park-host`).")
    a("")
    a("## What binds at the held count (INV-25's doubling test at the first failing session count)")
    a("")
    a("The sessions count at which the target first fails is re-run with one resource doubled; \"regains\" means 90% of calls inside the targets again.")
    a("")
    a("| Workload | Design | First failing count | Share inside target | Memory capacity doubled | Memory bandwidth doubled | Compute doubled | Regained by |")
    a("|---|---|---|---|---|---|---|---|")
    for k, b in sorted(o["binding"].items()):
        s = b["slo"]
        a(f"| {SHORT[b['cell']]} | {'KV parked' if 'park' in b['design'] else 'KV kept in HBM'} | {b['first_failing_n']} | {s['base']:.3f} | {s['kvcap']:.3f} | {s['bw']:.3f} | {s['flops']:.3f} | {', '.join({'kvcap': 'capacity', 'bw': 'bandwidth', 'flops': 'compute'}[x] for x in b['regained_by']) or 'none'} |")
    a("")
    hm = c[C90]["host_memory_seed1_default"]
    a("## Host memory the parked sessions need (estimate)")
    a("")
    a(f"At 90% waiting, host link 64 GB/s, seed 1: {c[C90]['parked']['def']['seeds']['1']['sessions']:.0f} sessions held across the two three-chip instances of the run, {hm['parked_sessions']:.0f} of them waiting on a tool on average "
      f"(sessions held x the share of time waiting, {c[C90]['parked']['def']['seeds']['1']['tool_wait_frac']:.2f}), each with a mean context of {hm['mean_context_tokens_at_resume']:,.0f} tokens at resume, at {KV_BYTES_PER_TOKEN:,} bytes of KV a token (8-bit): "
      f"{hm['gb_total']:,.0f} GB in all, {hm['gb_per_instance']:,.0f} GB for each three-chip instance. The simulator treats host memory as unlimited and does not price it, so cost per task is not compared here.")
    a("")
    a("## Reading")
    a("")
    a("- The gain exists only where almost all of a session's time is a tool wait. With 8-bit weights and an 8-bit KV cache the HBM pool is 99% full at the target in every run, kept or parked, so parking frees memory only for as many more sessions as the generating ones can use; this is a reading of the table, not a separate test. At 50% waiting and below the copy to and from host memory (serialised with compute in the simulator, INV-25's finding) costs as much as it frees.")
    a("- At 90% waiting parking moves the first limit: with the KV kept in HBM doubling memory capacity regains the target and doubling bandwidth just misses it (0.900); with parking capacity no longer regains it and bandwidth or compute do (table above).")
    a("- The ratio rises with the host link at 90% waiting (seed 1: 1.2x, 2.3x, 2.9x at 16, 64 and 256 GB/s a chip) and there is no gain at 50% at any of the three links (the 16 and 256 GB/s runs reach the kept-in-HBM count, 1.00x, and no more).")
    a("- Caveats: one seed except at 2% and 90% (three seeds); the policy's wait estimate is the `agent` preset's mean (2.4 s), right at 50% (2.3 s), too long at 2% (47 ms) and too short at 90% (16 to 21 s); host memory is unlimited and unpriced; "
      "the 256 GB/s link is an assumption; every run is at 8-bit weights and an 8-bit KV cache, so a 16-bit KV cache (half the sessions per HBM, twice the bytes to copy) is not covered.")
    a("")
    a("## Expectations committed before the runs, and what happened")
    a("")
    a("(`inv56_expectations.md`, unchanged.)")
    a("")
    a("| Prediction | Result |")
    a("|---|---|")
    a(f"| P1: 2% tool share, ratio 1.0x to 1.15x | {xr(d2['ratio_gm'])} (seeds {xr(d2['ratio_min'])} to {xr(d2['ratio_max'])}): level, held |")
    a(f"| P2: 90% tool share, 2.5x to 5x, point 3.5x | {xr(d90['ratio_gm'])} ({xr(d90['ratio_min'])} to {xr(d90['ratio_max'])}): below the range, failed |")
    a(f"| P3: 50%, 1.5x to 2.5x | {xr(d50['ratio_gm'])}: failed (no gain) |")
    a(f"| P4: measured trace, 1.2x to 1.7x | {xr(dm['ratio_gm'])}: failed (no gain) |")
    a(f"| P5: slower link lowers the 90% ratio; the faster adds at most 25% | slower {xr(c[C90]['parked']['slow']['ratio_gm'])} (below the predicted 1.3x to 2.5x), faster {xr(c[C90]['parked']['fast']['ratio_gm'])}, which is {c[C90]['parked']['fast']['ratio_gm'] / seed1(d90) - 1:.0%} over the default's seed-1 {xr(seed1(d90))}: the link still limits at the default; the slower side failed, the faster side is just over the 25% |")
    a("| P6: doubling test names compute or bandwidth at 90%, not capacity | held (capacity does not regain it; bandwidth and compute do) |")
    a(f"| P7: terabytes of host memory | about {hm['gb_per_instance'] / 1000:.1f} terabytes an instance: held |")
    a(f"| P8: three-seed spread inside 28% | 90%: {xr(d90['ratio_min'])} to {xr(d90['ratio_max'])} (spread {d90['ratio_max'] / d90['ratio_min'] - 1:.0%}): {'held' if d90['ratio_max'] / d90['ratio_min'] <= 1.28 else 'failed'} |")
    return w


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    build(args[0] if args else None, args[1] if len(args) > 1 else None)
