"""Design selector for the many-chip proposal (PROP-SELECTOR): one drop-down of simulated configurations, two small controls
(workload, link step), and a panel of the chosen option's numbers against capacity-first, each read from a result file.

Nothing in the panel is typed in. Every value is a *provenance record* (file, path into the JSON, aggregation) that this module
resolves against the result file at build time; the page embeds the resolved values and the provenance as a small JSON blob, so
site/check.js and scripts/test_propsel.py can resolve the same paths independently and compare. The options come from the data:
a design appears when a result file holds a run of it, a workload or link step is offered for a design only when that
combination was run, and the rest are listed greyed out as "not run". No value is interpolated or estimated.

Sources, in order of precedence for a cost figure at the evidenced link range (low, default, high): INV-49 for the three designs it
re-ran (capacity-first, the hybrid and speed-first), otherwise INV-51. At the old 5 microsecond step: INV-48 for its designs,
otherwise INV-51. Speed, first token, sessions and energy come from the run that produced the cost (INV-51, or INV-48 at 5 microseconds).
INV-52 adds the SRAM-weights designs at 8-bit weights (speed-first and hybrid), read from its own file together with its own capacity-first 8-bit reference.
Weight precision: the other SRAM designs and capacity-first run 16-bit weights; the external-DRAM designs ran 8-bit weights where INV-51 also ran capacity-first at 8-bit
(read from the raw rows), and each panel is then compared with capacity-first at 8-bit, the 16-bit ratio shown as a separate line; a comparison across precisions is never silent.
A future result (INV-50, disaggregation) joins by adding a loader to LOADERS; its designs and values then appear without other code.

  html(), blob(), default() are used by proposals.py; resolve() is the one function that reads a value from a result file.
"""
import json
import math
import re
from html import escape

import charts
from arch import J, calc
from mdlite import blob_url, ROOT   # noqa: F401
import os

INV = "results/investigation"
F = {"51r": f"{INV}/inv51_raw.json", "51": f"{INV}/inv51_multichip_external_ram.json", "49": f"{INV}/inv49_link_latency_default.json", "48": f"{INV}/inv48_hybrid_sram_kv.json",
     "52": f"{INV}/inv52_sram_fp8.json", "54": f"{INV}/inv54_4bit_weights.json"}
NAMES = {"51r": "INV-51", "51": "INV-51", "49": "INV-49", "48": "INV-48", "52": "INV-52", "54": "INV-54"}

# workload id, plain label, the cell's name in the result files
WORKLOADS = [("w-code2", "70B coding, 2% tool share", "70B shape t=0, 2% tool share"),
             ("w-code90", "70B coding, 90% tool share", "70B shape t=0, 90% tool share"),
             ("w-agent", "70B measured agent trace", "70B `agent-measured` preset"),
             ("w-reason", "70B reasoning", "70B shape t=1, 2% tool share"),
             ("w-8b", "8B coding, 2% tool share", "8B shape t=0, 2% tool share")]
# link id, name in INV-51's cells, name in INV-49's cost table
LINKS = [("lo", "lo", "low"), ("mid", "mid", "middle"), ("hi", "hi", "high"), ("5us", "5us", "5us")]
DEFAULT = ("hyb-fp8", "w-code2", "mid")
OPS = {"tok": "tok_s_user", "ttft": "ttft_s", "sess": "sessions", "energy": "energy_kj", "spc": "sessions_per_chip"}
OPS48 = {"tok": ("light", "tok_s_user_p50"), "ttft": ("light", "ttft_p50_s"), "sess": ("load", "sessions_in_progress"), "energy": ("load", "energy_kj_per_task"), "spc": ("load", "sessions_per_chip")}
D49 = ("capacity", "hyb-hbm1", "speed")
D48 = ("capacity", "hyb-hbm1", "hyb-hbm2", "hyb-hbm4", "hyb-lpddr", "speed")
SRAM = ("hyb-hbm1", "speed", "hyb-hbm2", "hyb-hbm4", "hyb-lpddr")
SRAM8 = ("spd-fp8", "hyb-fp8")       # INV-52: the SRAM-weights designs at 8-bit weights, each against capacity-first at 8-bit weights run in the same file
SRAM4 = ("spd-fp4", "hyb-fp4", "lp8-fp4")   # INV-54: the SRAM-weights designs and the 16-chip LPDDR5X design at 4-bit weights (8-bit KV cache), each against capacity-first at 4-bit weights run in the same file
LOWBIT = {d: ("52", "cap-fp8", "capfp8", "fp8", "8-bit") for d in SRAM8}
LOWBIT.update({d: ("54", "cap-fp4", "capfp4", "fp4", "4-bit") for d in SRAM4})   # design -> (file id, its same-precision reference, ratio key, flag in the file, precision label)
FAM = [("lp8", "LPDDR5X on each chip, 8 channels"), ("lp4", "LPDDR5X on each chip, 4 channels"), ("gd", "GDDR6 on each chip")]
CHIPS_OK = (4, 8, 16, 32)


def noise():
    return J(F["51"])["noise"]


def band():
    n = noise()
    return 1 / (1 + n), 1 + n


# ----------------------------------------------------------------------------------------------------------------------
# Provenance: resolve a (file, path, aggregation) against the result files
# ----------------------------------------------------------------------------------------------------------------------
def _walk(node, path):
    """All values at a path; "*" fans out over a dict's values, an int indexes a list."""
    nodes = [node]
    for p in path:
        nxt = []
        for n in nodes:
            if p == "*":
                nxt.extend(n.values() if isinstance(n, dict) else n)
            elif isinstance(n, dict):
                if p in n:
                    nxt.append(n[p])
            elif isinstance(n, list) and isinstance(p, int) and p < len(n):
                nxt.append(n[p])
        nodes = nxt
    return nodes


def gm(xs):
    xs = [x for x in xs if isinstance(x, (int, float)) and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def resolve(file_id, path, agg):
    """The value a provenance record names: "val" (the one value), "gm" (geometric mean of the values the path fans out to), "len" (how many), "one" (the constant 1)."""
    if agg == "one":
        return 1.0
    vals = _walk(J(F[file_id]), path)
    if agg == "len":
        return len(vals[0]) if vals and isinstance(vals[0], (dict, list)) else len(vals)
    if agg == "val":
        return vals[0] if vals and isinstance(vals[0], (int, float)) else None
    if agg == "gm":
        return gm(vals)
    raise ValueError(agg)


def cell_index48(cell):
    return [i for i, c in enumerate(J(F["48"])["cells"]) if c["cell"] == cell][0]


def _p(fid, path, agg="val"):
    return {"f": fid, "p": path, "a": agg}


# ----------------------------------------------------------------------------------------------------------------------
# What was run
# ----------------------------------------------------------------------------------------------------------------------
def _has51(cell, l51, d):
    e = J(F["51"])["cells"].get(cell, {}).get(l51, {}).get(d)
    return e if e and e.get("seeds") else None


def _has48(cell, d):
    c = J(F["48"])["cells"][cell_index48(cell)]
    e = c["at"]["2026|middle"].get(d)
    if e and e.get("seeds") and c["load"].get(d, {}).get("sessions_in_progress"):
        return e
    return None


def _has52(cell, l51, d):
    e = J(F["52"])["cells"].get(cell, {}).get(l51, {}).get(d)
    return e if e and e.get("seeds") else None


def _has54(cell, l51, d):
    e = J(F["54"])["cells"].get(cell, {}).get(l51, {}).get(d)
    return e if e and e.get("seeds") else None


def _has49(cell, l49, d):
    e = J(F["49"])["cost"].get(cell, {}).get("2026|middle", {}).get(l49, {}).get(d)
    return e if e and e.get("seeds") else None


def source_of(d, w, lid):
    """(ops source, cost source) for one combination, or None when it was not run."""
    cell = [x[2] for x in WORKLOADS if x[0] == w][0]
    _, l51, l49 = [x for x in LINKS if x[0] == lid][0]
    if d in LOWBIT:                     # INV-52 and INV-54: only where the design's own same-precision capacity-first reference was run in the same cell and link
        fid, refd = LOWBIT[d][0], LOWBIT[d][1]
        has = _has52 if fid == "52" else _has54
        return (fid, fid) if has(cell, l51, d) and has(cell, l51, refd) else None
    if lid == "5us" and d in D48 and _has48(cell, d):
        return ("48", "48")
    if _has51(cell, l51, d):
        if lid != "5us" and d in D49 and _has49(cell, l49, d):
            return ("51", "49")
        return ("51", "51")
    return None


def designs():
    """The options, in group order, from the files: capacity-first, the SRAM-weights family, then each external-memory family by chip count."""
    c51 = J(F["51"])["cells"]
    found = {}
    for cell, lv in c51.items():
        for ln, ds in lv.items():
            for d in ds:
                found.setdefault(d, set()).add(cell)
    out = [("capacity", "Capacity-first reference")]
    out += [(d, "Weights in on-chip SRAM") for d in SRAM]
    out += [(d, "Weights in on-chip SRAM, 8-bit weights") for d in SRAM8]
    out += [(d, "Weights in on-chip SRAM, 4-bit weights") for d in SRAM4 if d != "lp8-fp4"]
    out += [("lp8-fp4", "LPDDR5X on each chip, 4-bit weights")]
    for fam, glabel in FAM:
        ns = sorted({int(m.group(1)) for d in found for m in [re.fullmatch(fam + r"-n(\d+)", d)] if m and int(m.group(1)) in CHIPS_OK})
        out += [(f"{fam}-n{n}", glabel) for n in ns]
    return out


def design_label(d):
    """A plain name, chip counts read from the runs (the 70B model's where it was run, else the 8B model's)."""
    chips = None
    for w in ("w-code2", "w-code90", "w-8b"):
        for lid in ("mid", "5us"):
            r = source_of(d, w, lid)
            if r:
                chips = _chips(d, w, lid, r)
                if chips:
                    break
        if chips:
            break
    ch = f"{chips} chips" if chips else ""
    if d == "capacity":
        return f"Capacity-first, {ch}, 4 HBM3e stacks each, 16-bit weights (the reference)"
    if d in SRAM8:
        return f"SRAM weights, {ch}, 1 HBM stack, {'speed-first sizing' if d == 'spd-fp8' else 'hybrid sizing'}, 8-bit weights"
    if d in ("spd-fp4", "hyb-fp4"):
        return f"SRAM weights, {ch}, 1 HBM stack, {'speed-first sizing' if d == 'spd-fp4' else 'hybrid sizing'}, 4-bit weights, 8-bit KV cache"
    if d == "lp8-fp4":
        return f"LPDDR5X on each chip, 8 channels, {ch}, 4-bit weights, 8-bit KV cache"
    if d in SRAM:
        mem = {"hyb-hbm1": "1 HBM stack", "speed": "1 HBM stack, speed-first sizing", "hyb-hbm2": "2 HBM stacks", "hyb-hbm4": "4 HBM stacks", "hyb-lpddr": "an LPDDR5X pool"}[d]
        return f"SRAM weights, {ch}, {mem}, 16-bit weights"
    fam, n = re.fullmatch(r"(\w+)-n(\d+)", d).groups()
    g = dict(FAM)[fam]
    return f"{g}, {n} chips"


def _chips(d, w, lid, src):
    cell = [x[2] for x in WORKLOADS if x[0] == w][0]
    if src[0] == "48":
        return resolve("48", ["cells", cell_index48(cell), "light", d, "chips_per_instance"], "val")
    l51 = [x for x in LINKS if x[0] == lid][0][1]
    return resolve(src[0], ["cells", cell, l51, d, "seeds", "1", "chips_per_instance"], "val")


# ----------------------------------------------------------------------------------------------------------------------
# One record: provenance first, values by resolving it, then the strings the panel shows
# ----------------------------------------------------------------------------------------------------------------------
_RAW = {}


def raw_index(key):
    """Position of an INV-51 raw row by its key (the aggregated file does not keep the weight precision; the raw rows do)."""
    if not _RAW:
        for i, r in enumerate(J(F["51r"])["rows"]):
            _RAW[r["key"]] = i
    return _RAW.get(key)


def fp8_prov(d, w, lid):
    """Provenance of the 'weights are 8-bit' flag of a design's run (INV-51 raw row), or None when the source does not record it (INV-48: 16-bit designs)."""
    src = source_of(d, w, lid)
    if src and src[0] in ("52", "54"):
        cell = [x[2] for x in WORKLOADS if x[0] == w][0]
        return _p(src[0], ["cells", cell, [x for x in LINKS if x[0] == lid][0][1], d, LOWBIT[d][3]])
    if not src or src[0] != "51":
        return None
    cell = [x[2] for x in WORKLOADS if x[0] == w][0]
    l51 = [x for x in LINKS if x[0] == lid][0][1]
    i = raw_index(f"{cell}|1|{d}-{l51}")
    return _p("51r", ["rows", i, "fp8"]) if i is not None else None


def is8(d, w, lid):
    """True when design d ran with 8-bit weights AND capacity-first at 8-bit weights (INV-51's cap-fp8) was run in the same cell and link, so a same-precision reference exists."""
    p = fp8_prov(d, w, lid)
    if not p or d == "capacity" or not resolve(p["f"], p["p"], p["a"]):
        return False
    if p["f"] in ("52", "54"):
        return True                      # source_of already required the same-precision reference in the same file
    cell = [x[2] for x in WORKLOADS if x[0] == w][0]
    l51 = [x for x in LINKS if x[0] == lid][0][1]
    return bool(_has51(cell, l51, "cap-fp8"))


def design_bits(d, w, lid):
    p = fp8_prov(d, w, lid)
    if p and resolve(p["f"], p["p"], p["a"]):
        return LOWBIT[d][4] if d in LOWBIT else "8-bit"
    return "16-bit"


def prov_for(d, w, lid, kind):
    """The provenance records of design d (kind "me") or of its capacity-first reference (kind "ref") for one combination."""
    src = source_of(d, w, lid)
    cell = [x[2] for x in WORKLOADS if x[0] == w][0]
    _, l51, l49 = [x for x in LINKS if x[0] == lid][0]
    e8 = is8(d, w, lid)
    dd = d if kind == "me" else (LOWBIT[d][1] if d in LOWBIT else "cap-fp8" if e8 else "capacity")
    ops_src, cost_src = src
    if kind == "ref" and cost_src == "49":
        pass
    pv = {}
    fp = fp8_prov(d, w, lid) if kind == "me" else None
    if fp:
        pv["fp8"] = fp
    if ops_src == "48":
        i = cell_index48(cell)
        pv["cost"] = _p("48", ["cells", i, "at", "2026|middle", dd, "gmean"])
        pv["n"] = _p("48", ["cells", i, "at", "2026|middle", dd, "n_pairs" if dd != "capacity" else "seeds"], "val" if dd != "capacity" else "len")
        pv["ratio"] = _p("48", ["cells", i, "at", "2026|middle", dd, "ratio_to_capacity"]) if dd != "capacity" else _p("48", [], "one")
        pv["chips"] = _p("48", ["cells", i, "light", dd, "chips_per_instance"])
        for k, (sec, fld) in OPS48.items():
            pv[k] = _p("48", ["cells", i, sec, dd, fld])
        return pv
    if ops_src in ("52", "54"):
        fid = ops_src
        rk = LOWBIT[d][2]
        base = ["cells", cell, l51, dd]
        for k, fld in OPS.items():
            pv[k] = _p(fid, base + ["seeds", "*", fld], "gm")
        pv["chips"] = _p(fid, base + ["seeds", "1", "chips_per_instance"])
        pv["cost"] = _p(fid, base + ["gmean_usd_2026_middle"])
        if dd in ("cap-fp8", "cap-fp4"):
            pv["ratio"] = _p(fid, [], "one")
            pv["n"] = _p(fid, base + ["seeds"], "len")
        else:
            pv["ratio"] = _p(fid, base + [f"ratio_to_{rk}_2026_middle"])
            pv["n"] = _p(fid, base + [f"ratio_seeds_{rk}_2026_middle"], "len")
            if resolve(fid, base + ["ratio_to_capacity_2026_middle"], "val") is not None:
                pv["ratio16"] = _p(fid, base + ["ratio_to_capacity_2026_middle"])
        return pv
    base = ["cells", cell, l51, dd]
    for k, fld in OPS.items():
        pv[k] = _p("51", base + ["seeds", "*", fld], "gm")
    pv["chips"] = _p("51", base + ["seeds", "1", "chips_per_instance"])
    if cost_src == "49" and dd in D49:
        b = ["cost", cell, "2026|middle", l49, dd]
        pv["cost"] = _p("49", b + ["gmean"])
        if dd == "capacity":
            pv["ratio"] = _p("49", [], "one")
            pv["n"] = _p("49", b + ["seeds"], "len")
        else:
            pv["ratio"] = _p("49", b + ["ratio_to_capacity"])
            pv["n"] = _p("49", b + ["ratio_seeds"], "len")
    else:
        pv["cost"] = _p("51", base + ["gmean_usd_2026_middle"])
        if dd == "cap-fp8":
            pv["ratio"] = _p("51", [], "one")
        elif kind == "me" and e8:
            pv["ratio"] = _p("51", base + ["ratio_to_capfp8_2026_middle"])
            pv["ratio16"] = _p("51", base + ["ratio_to_capacity_2026_middle"])
        else:
            pv["ratio"] = _p("51", base + ["ratio_to_capacity_2026_middle"])
        pv["n"] = _p("51", base + ["ratio_seeds_2026_middle"], "len")
    return pv


def _val(pv):
    return {k: resolve(p["f"], p["p"], p["a"]) for k, p in pv.items()}


def usd(v):
    return f"${v:.4f}" if v < 0.1 else f"${v:.3f}" if v < 1 else f"${v:.2f}"


def xr(v):
    return f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def tm(v):
    return f"{v * 1000:.0f} ms" if v < 1 else f"{v:.1f} s"


def num(v):
    return f"{v:,.0f}"


def verdict_words(r, ref="capacity-first"):
    r2 = round(r, 2)
    if r2 == 1:
        return f"the same cost as {ref}"
    if r2 < 1:
        return f"{round((1 - r2) * 100):.0f}% cheaper than {ref}"
    if r2 >= 2:
        return f"{r2:.1f} times dearer than {ref}" if r2 < 10 else f"{r2:.0f} times dearer than {ref}"
    return f"{round((r2 - 1) * 100):.0f}% dearer than {ref}"


def seeds_words(n):
    return {1: "one seed", 2: "two seeds", 3: "three seeds"}.get(n, f"{n} seeds")


def link_label(lid):
    st = J(F["49"])["step_us"]["scale-up-switch"]
    old = J(f"{INV}/inv47b_step_trace.json")["meta"]["link_default_us"]
    return {"lo": f'{st["low"]:g} µs a step (low)', "mid": f'{st["middle"]:g} µs a step (evidenced default)', "hi": f'{st["high"]:g} µs a step (high)', "5us": f"{old:g} µs a step (old assumption)"}[lid]


def _binding(d, w, lid, fid="51"):
    cell = [x[2] for x in WORKLOADS if x[0] == w][0]
    if lid not in ("mid", "hi"):
        return None
    for b in J(F[fid])["binding"]:
        if b["key"] == f"{cell}|1|{d}-{lid}":
            return b
    return None


def _trace(d, w):
    """INV-48's step trace at the old 5 microsecond step (the coding corner only): link waiting as a share of one step."""
    size = "8b" if w == "w-8b" else "70b" if w == "w-code2" else None
    if not size:
        return None
    t = J(F["48"])["trace"].get(f"{size}/{d}/5us")
    return t


def make(d, w, lid):
    src = source_of(d, w, lid)
    if not src:
        return None
    me_p, ref_p = prov_for(d, w, lid, "me"), prov_for(d, w, lid, "ref")
    me, rf = _val(me_p), _val(ref_p)
    C = lambda s: calc(s, f"{', '.join(sorted({NAMES[x] for x in src}))}, via site/propsel.py")   # noqa: E731
    wl = [x[1] for x in WORKLOADS if x[0] == w][0]
    lo, hi = band()
    cell = [x[2] for x in WORKLOADS if x[0] == w][0]
    rec = {"d": d, "w": w, "l": lid, "src": list(src), "prov": {"me": me_p, "ref": ref_p}, "me": me, "ref": rf}
    s = {}
    if me["cost"] is None or me["sess"] is None:
        e = J(F[src[0]])["cells"][cell][[x for x in LINKS if x[0] == lid][0][1]][d]["seeds"]["1"]
        s["badge"] = C(f"No result at {link_label(lid)}; R4 system simulation. The design missed the latency target.")
        s["verdict"] = C(f"No number of sessions met the latency target; the smallest tried, {e['hi']}, missed it.")
        s["state"] = "none"
        rec["fail"] = e["hi"]
        bd = _binding(d, w, lid, src[0] if src[0] in ("52", "54") else "51")
        if bd:
            s["failbind"] = C(f"What limits it: {bd['named']} ({NAMES[src[0]]}'s doubling tests).")
        rec["s"] = s
        rec["sf"] = {}
        rec["cs"] = []
        return rec
    n = me["n"]
    r = me["ratio"]
    e8 = is8(d, w, lid)
    bits = design_bits(d, w, lid)
    cross = bits == "8-bit" and not e8
    refbits = bits if e8 else "16-bit"
    refn = f"capacity-first at {refbits} weights"
    rec["bits"] = refbits
    s["prec"] = C(f"{bits.capitalize()} weights; compared with capacity-first at {refbits} weights" + (" (no 8-bit reference was run in this cell, so this compares across precisions)" if cross else " (same precision" + (", 8-bit KV cache on both" if bits == "4-bit" else "") + ")"))
    if e8 and me.get("ratio16") is not None:
        s["ref16"] = C(f"{xr(me['ratio16'])} the cost per task of capacity-first at 16-bit weights (a different precision, shown for reference only)")
    if d == "capacity":
        s["verdict"] = C(f"This is the reference (16-bit weights): every other design is compared with capacity-first at its own weight precision, {seeds_words(n)}")
        state = "ref"
    else:
        inside = lo <= r <= hi
        state = "inside" if inside else "outside"
        band_txt = f"{xr(lo)} to {xr(hi)}"
        s["verdict"] = C(f"{verdict_words(r, refn)} ({xr(r)} the cost per task); {'inside' if inside else 'outside'} the {band_txt} noise band")
    notres = []
    if d != "capacity":
        if n < 3:
            notres.append(seeds_words(n))
        if state == "inside":
            notres.append("inside the noise band")
    s["badge"] = C(f"{seeds_words(n).capitalize()}; {link_label(lid)}; R4 system simulation. " + ("Reference design." if d == "capacity" else ("Not yet a result: " + " and ".join(notres) + "." if notres else "A result: three or more seeds, outside the noise band.")))
    s["state"] = "ref" if d == "capacity" else ("no" if notres else "yes")
    s["chips"] = C(f"{me['chips']:.0f} chips ({refn}: {rf['chips']:.0f})")
    s["cost"] = C(f"{usd(me['cost'])} a task ({refn}: {usd(rf['cost'])})")
    s["tok"] = C(f"{me['tok']:.0f} tokens a second ({refn}: {rf['tok']:.0f})")
    s["ttft"] = C(f"{tm(me['ttft'])} ({refn}: {tm(rf['ttft'])})")
    s["sess"] = C(f"{num(me['sess'])} sessions ({refn}: {num(rf['sess'])})")
    s["energy"] = C(f"{me['energy']:.1f} kJ a task ({refn}: {rf['energy']:.1f} kJ)") if me["energy"] else "not recorded"
    b = _binding(d, w, lid, src[0] if src[0] in ("52", "54") else "51")
    tr = _trace(d, w) if lid == "5us" else None
    if b:
        best = max(v for k, v in b["slo"].items() if k != "base")
        s["binding"] = C(f"{b['named']} ({NAMES[src[0]]}'s doubling tests)")
        s["why"] = C(f"With that limit removed the share of calls inside the targets rises from {b['slo']['base'] * 100:.0f}% to {best * 100:.0f}% at the first failing session count.")
        rec["bind"] = {"key": b["key"], "base": b["slo"]["base"], "best": best, "f": src[0] if src[0] in ("52", "54") else "51"}
    elif tr:
        share = tr["allreduce_latency_ms"] / tr["step_mixed_ms"]
        s["binding"] = C(f"link waiting ({tr['allreduce_latency_ms']:.2f} ms of a {tr['step_mixed_ms']:.2f} ms step)")
        s["why"] = C(f"Link waiting is {share * 100:.0f}% of each decode step at the old {tr['link_latency_us']:g} µs step.")
        rec["trace"] = {"key": f"{'8b' if w == 'w-8b' else '70b'}/{d}/5us", "share": share}
    else:
        s["binding"] = "not analysed for this option"
        sp = me["spc"]
        s["why"] = C(f"It holds {sp:.1f} sessions per chip at the target against {rf['spc']:.1f} for {refn}." if sp else "No further analysis of this option.")
    # the interactive latency knee (INV-49), where the design was run there
    kn = J(F["49"])["knees"].get([x for x in LINKS if x[0] == lid][0][2], {}).get(d) if d in ("capacity", "speed") else None
    if kn:
        s["knee"] = C(f"{kn['knee_sessions']:.0f} sessions at {usd(kn['usd_per_task'])} a task (70B interactive, INV-49)")
        rec["knee"] = {"level": [x for x in LINKS if x[0] == lid][0][2], "d": d}
    else:
        s["knee"] = "not simulated for this option"
    lv = [x for x in LINKS if x[0] == lid][0][2]
    al = J(F["49"])["knees"].get(lv, {})
    if d in ("capacity", "speed") and d in al and "capacity" in al:
        rec["prov"]["me"]["alone"] = _p("49", ["knees", lv, d, "alone_tok_s"])
        rec["prov"]["ref"]["alone"] = _p("49", ["knees", lv, "capacity", "alone_tok_s"])
        me["alone"], rf["alone"] = _val({"a": rec["prov"]["me"]["alone"]})["a"], _val({"a": rec["prov"]["ref"]["alone"]})["a"]
        s["alone"] = C(f"{me['alone']:.0f} tokens a second (capacity-first: {rf['alone']:.0f})")
    rec["s"] = s
    rec["sf"] = {f: _src(rec, f) for f, _, _ in FIELDS}
    rec["cs"] = [list(x) for x in chart_rows(rec)]
    return rec


def build():
    """Every simulated combination: the option lists, the records and the files they cite."""
    ds = designs()
    recs = {}
    for d, _ in ds:
        for w, _, _ in WORKLOADS:
            for lid, _, _ in LINKS:
                r = make(d, w, lid)
                if r:
                    recs[f"{d}|{w}|{lid}"] = r
    for k, r in recs.items():
        if r.get("fail") is None:
            continue
        m = re.fullmatch(r"(\w+)-n(\d+)", r["d"])
        cands = []
        if m:
            for k2, r2 in recs.items():
                m2 = re.fullmatch(r"(\w+)-n(\d+)", r2["d"])
                if m2 and m2.group(1) == m.group(1) and int(m2.group(2)) > int(m.group(2)) and r2["w"] == r["w"] and r2["l"] == r["l"] and r2.get("fail") is None:
                    cands.append((int(m2.group(2)), r2["d"]))
        r["near"] = min(cands)[1] if cands else None
    used = {x for d, _ in ds for x in [d] if any(k.startswith(d + "|") for k in recs)}
    ds = [x for x in ds if x[0] in used]
    return {"designs": [{"id": d, "g": g, "label": design_label(d)} for d, g in ds],
            "workloads": [{"id": w, "label": l} for w, l, _ in WORKLOADS if any(f"|{w}|" in k for k in recs)],
            "links": [{"id": lid, "label": link_label(lid)} for lid, _, _ in LINKS if any(k.endswith("|" + lid) for k in recs)],
            "files": {k: {"name": os.path.basename(v), "path": v, "url": blob_url(v)} for k, v in F.items()},
            "noise": noise(), "default": list(DEFAULT), "recs": recs}


_B = []


def data():
    if not _B:
        _B.append(build())
    return _B[0]


# ----------------------------------------------------------------------------------------------------------------------
# The block
# ----------------------------------------------------------------------------------------------------------------------
FIELDS = [("prec", "Weight precision and reference", "prec"), ("ref16", "Against capacity-first at 16-bit weights", "ref16"), ("chips", "Chips per copy of the model", "chips"), ("cost", "Cost per finished task, 2026 middle prices", "cost"), ("alone", "One session alone, 70B interactive trace", "alone"), ("tok", "Per user at light load, this workload", "tok"),
          ("ttft", "First token", "ttft"), ("sess", "Sessions in flight at the latency target", "sess"), ("energy", "Energy per task", "energy"),
          ("binding", "What limits it", "binding"), ("knee", "At the interactive latency knee", "knee")]


def _src(rec, field):
    pv = rec["prov"]["me"]
    key = {"binding": None, "knee": None}.get(field, field)
    if field in ("binding",):
        f = rec["bind"]["f"] if rec.get("bind") else "48" if rec.get("trace") else None
    elif field == "knee":
        f = "49" if rec.get("knee") else None
    elif field == "chips":
        f = pv["chips"]["f"]
    elif field == "prec":
        f = None
    elif field == "ref16":
        f = pv["ratio16"]["f"] if "ratio16" in pv else None
    elif field == "alone":
        f = pv["alone"]["f"] if "alone" in pv else None
    else:
        f = pv[key]["f"]
    return f


def _srcs(rec, field, files):
    f = rec["sf"].get(field)
    return f'<span class="ps">Source: <a data-s="{field}" href="{files[f]["url"]}">{files[f]["name"]}</a></span>' if f else f'<span class="ps">Source: <a data-s="{field}" hidden></a></span>'


def chart_rows(rec):
    me, rf = rec["me"], rec["ref"]
    b = rec["bits"]
    return [("Cost a task", usd(me["cost"]), usd(rf["cost"]), me["cost"], rf["cost"], f"lower is cheaper; reference: capacity-first at {b} weights"),
            ("Tokens a second per user, light load", f"{me['tok']:.0f}", f"{rf['tok']:.0f}", me["tok"], rf["tok"], "higher is faster"),
            ("Sessions in flight", num(me["sess"]), num(rf["sess"]), me["sess"], rf["sess"], "higher holds more")]


def charts_html(rec):
    if rec.get("fail") is not None:
        return ""
    out = []
    for lab_, ms, rs, mv, rv, note in rec["cs"]:
        vmax = max(mv, rv) * 1.0
        out.append(f'<figure class="psfig"><figcaption>{lab_} <span class="ps">({note})</span></figcaption>' +
                   charts.hbar([("This design", mv, ms, "c1"), ("Capacity-first", rv, rs, "c2")], vmax, "", f"{lab_}: this design {ms}, capacity-first {rs}", width=400, left=100, cls="narrow") + "</figure>")
    return "".join(out)


def near_html(rec, labels):
    if rec.get("fail") is None:
        return '<p class="psnear" data-near-wrap hidden><button type="button" class="psnearb" data-near=""></button></p>'
    n = rec.get("near")
    if n:
        return f'<p class="psnear" data-near-wrap><button type="button" class="psnearb" data-near="{n}">Nearest design that met it: {escape(labels[n])}</button></p>'
    return '<p class="psnear" data-near-wrap>No design of this family with more chips met the target in this workload and link step.</p>'


def panel_html(rec, files, labels=None):
    s = rec["s"]
    labels = labels or {x["id"]: x["label"] for x in data()["designs"]}
    fail = rec.get("fail") is not None
    rows = []
    for f, label, _ in FIELDS:
        rows.append(f'<div class="psrow" data-row="{f}"{"" if f in s else " hidden"}><dt>{label}</dt><dd><span data-f="{f}">{escape(s.get(f, ""))}</span> {_srcs(rec, f, files)}</dd></div>')
    fb = escape(s.get("failbind", ""))
    return (f'<p class="psbadge psb-{s["state"]}" data-f="badge">{escape(s["badge"])}</p>'
            f'<p class="psverdict"><b data-f="verdict">{escape(s["verdict"])}</b></p>'
            f'<div data-sec="fail"{"" if fail else " hidden"}><p class="psfb" data-f="failbind"{"" if fb else " hidden"}>{fb}</p>{near_html(rec, labels)}</div>'
            f'<div data-sec="full"{" hidden" if fail else ""}><p class="ps psnote">Two speeds, two runs: "one session alone" is INV-49\'s single-session run on the 70B interactive trace, run only for capacity-first and speed-first; "per user at light load" is the simulator run of a few sessions in the chosen workload (INV-51, or INV-52 for the 8-bit SRAM designs), so its context length and mix differ.</p><dl class="psdl">{"".join(rows)}<div class="psrow"><dt>Why</dt><dd><span data-f="why">{escape(s.get("why", ""))}</span></dd></div></dl>'
            f'<div class="pscharts" data-f="charts">{charts_html(rec)}</div></div>')


def table_html(D):
    files = D["files"]
    dl = {x["id"]: x["label"] for x in D["designs"]}
    wl = {x["id"]: x["label"] for x in D["workloads"]}
    ll = {x["id"]: x["label"] for x in D["links"]}
    rows = []
    for k, r in D["recs"].items():
        s, me = r["s"], r["me"]
        if r.get("fail") is not None:
            cells = ["no result"] * 4
            rat = "no result"
        else:
            rat = xr(me["ratio"]) + (" (reference)" if r["d"] == "capacity" else "")
            cells = [usd(me["cost"]), f"{me['tok']:.0f}", num(me["sess"]), f"{me['chips']:.0f}"]
        rows.append(f'<tr><th scope="row">{escape(dl[r["d"]])}</th><td>{escape(wl[r["w"]])}</td><td>{escape(ll[r["l"]])}</td><td>{rat}</td>' + "".join(f"<td>{c}</td>" for c in cells) +
                    f'<td>{escape(seeds_words(me["n"]) if me.get("n") else "")}</td></tr>')
    # the strings above are all numbers from the result files; register them for the build's number check
    calc(" ".join(re.findall(r">([^<]+)<", "".join(rows))), "the selector's table, site/propsel.py")
    th = "".join(f'<th scope="col">{h}</th>' for h in ("Design", "Workload", "Link step", "Cost against capacity-first at the same weight precision", "Cost a task", "Tokens a second per user at light load", "Sessions in flight", "Chips per copy", "Seeds"))
    return (f'<div class="tw" tabindex="0" role="region" aria-label="Every simulated combination of the selector, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def select_html(D):
    dk, wk, lk = D["default"]
    cur = D["recs"][f"{dk}|{wk}|{lk}"]
    recs = D["recs"]

    def opts(items, kind, sel):
        out, group = [], None
        for it in items:
            if kind == "d" and it["g"] != group:
                if group is not None:
                    out.append("</optgroup>")
                out.append(f'<optgroup label="{escape(it["g"])}">')
                group = it["g"]
            if kind == "d":
                ok = True
            elif kind == "w":
                ok = f"{dk}|{it['id']}|{lk}" in recs or any(k.startswith(f"{dk}|{it['id']}|") for k in recs)
            else:
                ok = f"{dk}|{wk}|{it['id']}" in recs
            label = it["label"] + ("" if ok else " (not run)")
            out.append(f'<option value="{it["id"]}"{" selected" if it["id"] == sel else ""}{"" if ok else " disabled"}>{escape(label)}</option>')
        if group is not None:
            out.append("</optgroup>")
        return "".join(out)

    sel = (f'<form class="psctl" hidden onsubmit="return false"><label>Design<select id="ps-d" aria-controls="ps-panel">{opts(D["designs"], "d", dk)}</select></label>'
           f'<label>Workload<select id="ps-w" aria-controls="ps-panel">{opts(D["workloads"], "w", wk)}</select></label>'
           f'<label>Link step<select id="ps-l" aria-controls="ps-panel">{opts(D["links"], "l", lk)}</select></label></form>')
    return sel, cur


def block(guard_link=None):
    """The selector for proposal 1: controls, the default option's panel, a static table of every simulated combination, the data blob."""
    D = data()
    sel, cur = select_html(D)
    files = D["files"]
    n = len(D["recs"])
    calc(str(n), "the number of simulated combinations the selector lists")
    blob = json.dumps({"designs": D["designs"], "workloads": D["workloads"], "links": D["links"], "files": files, "default": D["default"], "noise": D["noise"],
                       "recs": {k: {"d": r["d"], "w": r["w"], "l": r["l"], "src": r["src"], "prov": r["prov"], "me": r["me"], "ref": r["ref"], "s": r["s"], **{x: r[x] for x in ("fail", "bind", "trace", "knee", "sf", "cs", "near") if x in r}} for k, r in D["recs"].items()}},
                      separators=(",", ":"), ensure_ascii=False)
    more = ""
    if guard_link:
        more = f'<p class="psmore"><a href="{guard_link}">How this works, step by step: {guard_link}</a></p>'
    return (f'<div class="psel" id="psel"><h4 class="pselh">Pick a design: the numbers change</h4>'
            f'<p class="pselp">Each design below was simulated; a workload or link step it was not run at is greyed out. Figures are against capacity-first with the same workload, link and weight precision.</p>'
            f'{sel}<div class="pspanel" id="ps-panel" aria-live="polite">{panel_html(cur, files)}</div>{more}'
            f'<details class="drawer" id="ps-table"><summary>All {n} simulated combinations as a table</summary>{table_html(D)}</details>'
            f'<script type="application/json" id="ps-data">{blob.replace("</", "<\\/")}</script></div>')
