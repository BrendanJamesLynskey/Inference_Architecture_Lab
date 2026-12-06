#!/usr/bin/env python3
"""INV-32 (RQ-26): is the end of prefill the most dangerous load release for core power delivery? Post-processing only; no simulation is run here.

Reads `results/investigation/inv32_raw.json` (a copy of the simulator's `examples/load_release_raw.json`, written by `examples/load_release.py --run`: one row per
step of one instance, run-length encoded) and the committed INV-26, INV-27, INV-27b and INV-29 files, and writes `inv32_load_release.json`, `.md` and one figure.
Every number in the write-up is computed here; the md is generated from the JSON.

    python3 scripts/inv32_load_release.py

Rung R4 (system-level simulation for the load; a first-order power-delivery model of INV-27b on top; nothing measured on hardware). Core-rail current of a step is
the chip's idle power plus the step's dynamic energy on the core rail, over the step's busy time, over the rail voltage (C1 to C9 below).
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv27b_routing_and_power as pdn  # noqa: E402  (the load-step model and constants of INV-27b)
import inv29_roofline as rl  # noqa: E402  (shapes and the simulator's efficiencies)

RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv32_raw.json")
OUT_JSON = os.path.join(RES, "inv32_load_release.json")
OUT_MD = os.path.join(RES, "inv32_load_release.md")
OUT_PNG = os.path.join(RES, "inv32_load_release.png")

V = pdn.CORE_V
DESIGNS = {"capacity": dict(name="capacity-first (4 HBM3e stacks)", p27="hbm-4", chip="hbm-4", idle_w=52.0, f_mem=0.3),
           "speed": dict(name="speed-first (1 GiB SRAM + 1 HBM3e stack)", p27="speed", chip=None, idle_w=53.0, f_mem=0.5)}
SIZES = ["70b", "8b"]
WLS = {"measured": "measured interactive", "tracelab": "TraceLab interactive"}
GAP_S = 100e-6          # a gap after a step longer than this leaves the arrays idle (C5)
GATE_S = 10e-3          # idle longer than this and the tiles are parked (C5)
BUBBLE = "short gap"
T_BUS = 30e-3           # the per-token latency target (INV-13)
EDGE_S = 1e-6           # the load's own edge when a step ends without staging (C6)
Z_PEAK_X = 5.0          # anti-resonance peak over the flat target impedance (C8)
RES_BAND = (0.7e6, 1.1e6)

ASSUMPTIONS = [
    ("C1", "Core-rail current of a step is (idle power + (compute energy + F x memory energy) per chip over the chip's busy seconds) over 0.75 V. Compute and memory energy are the simulator's own per step (0.28 pJ per FLOP; 33.6 pJ per byte of HBM3e, INV-26's rule); idle power is INV-27b's (52 W, 53 W) taken wholly on the core rail", "INV-27b B13, B14; simulator hardware.py", "A smaller core share of idle power lowers every idle and parked current and enlarges every release into idle"),
    ("C2", "F, the share of the memory energy that falls on the core rail (PHY, controller, on-die movement; the DRAM devices and their IO have their own rails): 0.3 for the capacity-first chip, 0.5 for the speed-first chip (SRAM reads are on die, HBM reads are not); range 0 to 1 reported", "judgement", "F = 1 raises decode current most and shrinks the prefill-to-decode step; F = 0 does the reverse"),
    ("C3", "A step's current is its average over the step's seconds, which include the simulator's 0.5 ms of per-step overhead; inside a step the arrays are not modelled, so a step is a flat-topped block. The speed-first instance (INV-10's pipeline-overlap model, 280 or 24 chips) is one step-averaged block: all its chips carry the step's average power at once, so a chip's pulse at its own stage time is not modelled", "simulator, judgement", "A step whose overhead is hidden is higher by 0.5 ms over its time (4% at 12 ms; 10% at 5 ms)"),
    ("C4", "Compute runs at 55% of peak (the simulator's flops_eff) and the dynamic compute power therefore peaks near 154 W (0.28 pJ x 550 TFLOP/s); the chip's board limit rule allows 300 W of compute, so no modelled step reaches the design limit current of INV-27b; utilisation 1.0 is reported as a sensitivity", "simulator, INV-02", "Real prefill kernels may run above 55% of peak, which raises the prefill current and the step"),
    ("C5", "The arrays are idle (clocked) when the chip has no step to run for more than 100 µs; after 10 ms of idle the tiles park (5% of the limit current, INV-27b B14). Gaps of 100 µs to 10 ms are called bubbles; gaps of 10 ms or more are called waits", "judgement", "A longer gating delay moves wake-ups from the parked level to the clocked-idle level and makes them smaller"),
    ("C6", "A load step that is not staged changes over 1 µs (the arrays' pipeline drain; an unstaged release is therefore a 1 µs ramp in the deficit model of INV-27b); the regulator models, the decoupling allowance (25 µF per ampere of limit current) and the 18 mV dynamic band are INV-27b's (B13, B15, B16, B18)", "INV-27b", "A slower natural edge shortens every staged time below"),
    ("C7", "Logged: instance 0 of each run, whole run (light load) or a window of up to 30,000 run-length-encoded rows around the middle (capacity); instances are identical and load-balanced, so a chip's events per second are the instance's. Capacity counts are the largest session counts that met the latency target in INV-26 (measured workload) and INV-28 (TraceLab); light load is 12 sessions at the preset's light rate", "INV-26, INV-28", "A single seed; another seed moves counts, not sizes"),
    ("C8", "The anti-resonance peak of the power-delivery network is taken as 5 times the flat target impedance of INV-27b, at 0.7 to 1.1 MHz (INV-27b B20), with a quality factor of about 5 (ring-down about 2 µs); the tolerable current amplitude at the peak is then the 18 mV dynamic band over that impedance", "INV-27b B20, judgement", "A peak of 20 times lowers the tolerable amplitude 4 times; every ratio below stays under 1% of the tolerable amplitude"),
    ("C9", "Instance-level lockstep: the chips of one tensor-parallel instance step together, so the swing on their shared input bus is the chip step times the chips in the instance (3 for the capacity-first chip at 70B, 1 at 8B); a pipelined instance (speed-first) holds different micro-batches at different chips and is not in lockstep", "simulator", "Data-parallel instances launched together would add further"),
]

C_KEYS = ("compute_j", "memory_j")


def load(p):
    return json.load(open(p))


def pct(xs, p):
    s = sorted(xs)
    return s[min(len(s) - 1, int(p / 100 * len(s)))] if s else None


def wmean(xs, ws):
    t = sum(ws)
    return sum(x * w for x, w in zip(xs, ws)) / t if t else None


def wpct(xs, ws, p):
    """Weighted percentile (weights are counts or seconds)."""
    pairs = sorted(zip(xs, ws))
    tot = sum(w for _, w in pairs)
    acc = 0.0
    for x, w in pairs:
        acc += w
        if acc >= p / 100 * tot:
            return x
    return pairs[-1][0] if pairs else None


# ---------------------------------------------------------------- the power model
def current(row, idle_w, f_mem):
    """Core-rail current (A) of one logged row (a run of steps of one composition): C1."""
    _t0, busy, _step, ec, em, chips = row[0], row[1], row[2], row[3], row[4], row[5]
    return (idle_w + (ec + f_mem * em) / chips / busy) / V


def limits(design):
    p27 = [d for d in load(os.path.join(RES, "inv27_physical_feasibility.json"))["designs"] if d["key"] == DESIGNS[design]["p27"]][0]
    lim = p27["core_current_a"]
    return dict(limit_a=lim, peak_a=PEAK_X * lim, park_a=PARK_FRAC * lim, idle_a=DESIGNS[design]["idle_w"] / V, board_limit_w=p27["board_limit_w"])


PEAK_X, PARK_FRAC = pdn.PEAK_X, pdn.PARK_FRAC


# ---------------------------------------------------------------- phases from the cost model (task 1)
PJ_FLOP, PJ_HBM, PJ_SRAM = 0.28e-12, 33.6e-12, 0.273 * 8e-12
PEAK, BW_HBM4, BW_HBM1, BW_SRAM = 1000e12, 4.8e12, 1.2e12, 40e12
OVERHEAD = 0.5e-3


def phase(design, size, chips, tokens, batch, ctx, f_mem, util=rl.FLOPS_EFF):
    """Step time, dynamic watts per chip and core-rail amps per chip of one phase under the simulator's roofline cost model (the same arithmetic as INV-29's `step`).
    ``tokens`` new input tokens of one prompt; ``batch`` sequences decoding (each over ``ctx`` cached tokens). Weights read once; KV read once per sequence."""
    m = rl.MODELS[size.upper()]
    s = rl.shape(m)
    P, W, KV, AF = s["matmul_params"], s["w_bytes"], s["kv_per_token"], s["attn_flops_per_token_ctx"]
    flops = batch * (2 * P + AF * ctx) + tokens * (2 * P + AF * ctx)
    kvb = batch * ctx * KV + tokens * KV + (ctx * KV if tokens else 0)
    t_c = flops / (chips * PEAK * util)
    if design == "capacity":
        t_m = (W + kvb) / (chips * BW_HBM4 * rl.BW_EFF)
        e_mem_c, e_mem_t = f_mem * (W + kvb) * PJ_HBM, (W + kvb) * PJ_HBM
        t = max(t_c, t_m) + OVERHEAD
    else:                              # weights in SRAM, KV in HBM, the two read in parallel; a pipeline keeps every stage busy (no per-step overhead per chip)
        t_m = max(W / (chips * BW_SRAM * rl.BW_EFF), kvb / (chips * BW_HBM1 * rl.BW_EFF))
        e_mem_t = W * PJ_SRAM + kvb * PJ_HBM
        e_mem_c = f_mem * e_mem_t
        t = max(t_c, t_m)
    ec = flops * PJ_FLOP
    return dict(time_s=t, bound="compute" if t_c >= t_m else "memory", flops=flops, bytes=W + kvb, p_dyn_w=(ec + e_mem_t) / chips / t, p_core_dyn_w=(ec + e_mem_c) / chips / t,
                compute_util=min(1.0, t_c / t))


def phases_table(chips_of, util=rl.FLOPS_EFF):
    out = {}
    for design in DESIGNS:
        for size in SIZES:
            n = chips_of[(design, size)]
            f = DESIGNS[design]["f_mem"]
            idle = DESIGNS[design]["idle_w"]
            lim = limits(design)
            cap_tok = int(0.9 * (96e9 * n if design == "capacity" else 24e9 * n))
            m = rl.MODELS[size.upper()]
            s = rl.shape(m)
            room = cap_tok - (s["w_bytes"] if design == "capacity" else 0)
            b_fit = max(1, int(room // (rl.CONTEXT * s["kv_per_token"])))
            rows = {}
            for key, (tok, b) in (("prefill, 907 new tokens", (rl.NEW_TOKENS, 0)), ("prefill, 2,048-token chunk", (rl.COLD_CHUNK, 0)), ("decode, 1 sequence", (0, 1)),
                                  ("decode, batch that fits", (0, b_fit)), ("mixed step, 2,048-token chunk + batch that fits", (rl.COLD_CHUNK, b_fit))):
                p = phase(design, size, n, tok, b, rl.CONTEXT, f, util)
                rows[key] = dict(p, current_a=(idle + p["p_core_dyn_w"]) / V, batch=b, tokens=tok)
            rows["idle, clocked"] = dict(current_a=lim["idle_a"], time_s=None, bound="n/a", batch=0, tokens=0)
            rows["idle, tiles parked"] = dict(current_a=lim["park_a"], time_s=None, bound="n/a", batch=0, tokens=0)
            out[(design, size)] = dict(chips=n, b_fit=b_fit, phases=rows, limit_a=lim["limit_a"], peak_a=lim["peak_a"])
    return out


# ---------------------------------------------------------------- events from the logged steps (task 2)
def rows_of(cell_kind):
    return cell_kind["rows"]


def classify(r):
    b, pre = r[6], r[7]
    return "P" if (pre > 0 and b == 0) else "M" if (pre > 0 and b > 0) else "D"


def events(cell_kind, design, f_mem):
    """Transitions between consecutive logged rows, with the gap between them. Returns the per-event list and the window seconds."""
    idle_w = DESIGNS[design]["idle_w"]
    lim = limits(design)
    rows = [r[:12] + [current(r, idle_w, f_mem)] for r in rows_of(cell_kind)]      # index 12: amps
    ev = []
    for a, b in zip(rows, rows[1:]):
        gap = b[0] - a[11]
        ia, ib = a[12], b[12]
        ca, cb = classify(a), classify(b)
        floor = lim["idle_a"]
        if gap > GAP_S:
            kind = "wait" if gap >= GATE_S else BUBBLE
            up_floor = lim["park_a"] if gap >= GATE_S else lim["idle_a"]
            down = ia - floor
            up = ib - up_floor
            ev.append(dict(t=a[11], cls="down", frm=ca, to="idle", gap=kind, di=down, n=1, rate_w=a[10]))
            ev.append(dict(t=b[0], cls="up", frm="idle", to=cb, gap=kind, di=up, n=1, rate_w=b[10]))
        else:
            d = ib - ia
            ev.append(dict(t=a[11], cls="down" if d < 0 else "up", frm=ca, to=cb, gap="none", di=abs(d), n=1, rate_w=b[10]))
    t0, t1 = rows[0][0], rows[-1][11]
    # the arrays also idle outside the window edges: not counted
    return ev, max(t1 - t0, 1e-9), rows


def summ(xs):
    return None if not xs else dict(n=len(xs), p50=round(pct(xs, 50), 1), p95=round(pct(xs, 95), 1), max=round(max(xs), 1), mean=round(sum(xs) / len(xs), 1))


def stats_for(ev, secs, design):
    """The events of the study's four release types and the two step-ups, per second per chip and as sizes."""
    ends = [e for e in ev if e["cls"] == "down" and e["frm"] in ("P", "M") and e["to"] == "D"]
    ends_idle = [e for e in ev if e["cls"] == "down" and e["frm"] in ("P", "M") and e["to"] == "idle"]
    d2i_wait = [e for e in ev if e["cls"] == "down" and e["frm"] == "D" and e["to"] == "idle" and e["gap"] == "wait"]
    d2i_bub = [e for e in ev if e["cls"] == "down" and e["frm"] == "D" and e["to"] == "idle" and e["gap"] == BUBBLE]
    wake_p = [e for e in ev if e["cls"] == "up" and e["frm"] == "idle" and e["to"] in ("P", "M") and e["gap"] == "wait"]
    wake_d = [e for e in ev if e["cls"] == "up" and e["frm"] == "idle" and e["to"] == "D" and e["gap"] == "wait"]
    join = [e for e in ev if e["cls"] == "up" and e["frm"] == "D" and e["to"] in ("P", "M") and e["gap"] == "none"]
    chunk_dn = [e for e in ev if e["cls"] == "down" and e["frm"] in ("P", "M") and e["to"] in ("P", "M") and e["gap"] == "none"]
    allsteps = [e["di"] for e in ev if e["gap"] == "none"]

    def pack(lst):
        d = summ([e["di"] for e in lst])
        return dict(per_s=round(len(lst) / secs, 4), events=len(lst), size_a=d)
    return {"prefill_to_decode": pack(ends), "prefill_to_idle": pack(ends_idle), "decode_to_idle_wait": pack(d2i_wait), "decode_to_idle_bubble": pack(d2i_bub),
            "wake_into_prefill": pack(wake_p), "wake_into_decode": pack(wake_d), "decode_to_prefill_join": pack(join), "prefill_chunk_to_chunk_down": pack(chunk_dn),
            "all_steps_no_gap": dict(per_s=round(len(allsteps) / secs, 3), size_a=summ(allsteps))}


# ---------------------------------------------------------------- staging, mitigations (task 4)
def regulator(design, cls):
    r = [x for x in load(os.path.join(RES, "inv27b_routing_and_power.json"))["power"] if x["key"] == DESIGNS[design]["p27"]][0]
    v = pdn.VRM[cls]
    n = r["phases"]
    t_d = 1 / (2 * math.pi * v["fc"])
    s_up, s_dn = pdn.slews(cls, n) if cls != "C" else (v["slew"], v["slew"])
    return dict(t_d=t_d, s_up=s_up, s_dn=s_dn, c_have=r["c_have_mf"] * 1e-3, phases=n, z_target_uohm=r["z_target_uohm"])


def free_step(design, cls, direction="down", t_r=EDGE_S):
    """Largest step (A) a regulator class takes unstaged over ``t_r`` within the dynamic band, for the design's decoupling allowance."""
    g = regulator(design, cls)
    s = g["s_dn"] if direction == "down" else g["s_up"]
    lo, hi = 0.1, 5000.0
    for _ in range(100):
        mid = math.sqrt(lo * hi)
        if pdn.q_deficit(mid, t_r, g["t_d"], s) <= g["c_have"] * pdn.DYN_V:
            lo = mid
        else:
            hi = mid
    return lo


def staged_us(design, cls, dI, direction="down"):
    g = regulator(design, cls)
    s = g["s_dn"] if direction == "down" else g["s_up"]
    if dI <= free_step(design, cls, direction):
        return 0.0
    return pdn.staged_time(dI, g["t_d"], s, g["c_have"]) * 1e6


def harmonic_ratio(delta_a, f0, tr, design):
    """Largest current amplitude (A) of a harmonic of a periodic load of swing ``delta_a`` and fundamental ``f0`` inside the resonance band, as a fraction of the amplitude
    the network tolerates there (C8). Trapezoid with edge time ``tr``: |c_n| <= (2 delta / (n pi)) |sinc(n pi tr f0)|; scanned over the harmonics in the band."""
    best = 0.0
    n0 = max(1, int(RES_BAND[0] / f0))
    n1 = int(RES_BAND[1] / f0) + 1
    step = max(1, (n1 - n0) // 2000)
    for n in range(n0, n1 + 1, step):
        f = n * f0
        if f < RES_BAND[0] or f > RES_BAND[1]:
            continue
        x = math.pi * f * tr
        s = 1.0 if x == 0 else abs(math.sin(x) / x)
        best = max(best, 2 * delta_a / (n * math.pi) * s)
    return best


def tolerable_at_peak_a(design):
    z = regulator(design, "A")["z_target_uohm"] * 1e-6 * Z_PEAK_X
    return pdn.DYN_V / z


# ---------------------------------------------------------------- build
def build():
    raw = load(RAW)
    chips_of = {}
    for key, c in raw["cells"].items():
        wl, size, design = key.split("|")
        chips_of[(design, size)] = c["capacity"]["chips_per_instance"]
    ph = phases_table(chips_of)
    cells = {}
    for key, c in raw["cells"].items():
        wl, size, design = key.split("|")
        f = DESIGNS[design]["f_mem"]
        lim = limits(design)
        rec = {"workload": wl, "size": size, "design": design, "chips": chips_of[(design, size)], "limit_a": lim["limit_a"], "envelope_release_a": round(lim["peak_a"] - lim["park_a"]), "loads": {}}
        for kind in ("light", "capacity"):
            ck = c[kind]
            ev, secs, rows = events(ck, design, f)
            st = stats_for(ev, secs, design)
            # class means, time-weighted
            tw = {}
            for cl in "PMD":
                rr = [r for r in rows if classify(r) == cl]
                if rr:
                    w = [r[1] * r[10] for r in rr]
                    tw[cl] = dict(steps=sum(r[10] for r in rr), current_a=round(wmean([r[12] for r in rr], w), 1), p95_a=round(wpct([r[12] for r in rr], w, 95), 1), batch_mean=round(wmean([r[6] for r in rr], w), 1),
                                  step_ms_p50=round(wpct([r[1] for r in rr], [r[10] for r in rr], 50) * 1e3, 2))
            busy_share = sum(r[1] * r[10] for r in rows) / secs
            avg_a = sum(r[12] * r[1] * r[10] for r in rows) / sum(r[1] * r[10] for r in rows)
            rec["loads"][kind] = dict(window_s=round(secs, 1), steps_logged=sum(r[10] for r in rows), steps_total=ck["steps_total"], slo=ck["slo"], sessions_in_progress=ck["sessions_in_progress"],
                                      classes=tw, events=st, busy_share=round(min(1.0, busy_share), 3), mean_busy_current_a=round(avg_a, 1))
            # distributions kept for the figure
            if kind == "capacity":
                rec["loads"][kind]["pd_sizes_a"] = [round(e["di"], 1) for e in ev if e["cls"] == "down" and e["frm"] in ("P", "M") and e["to"] == "D"]
        cells[key] = rec
    return raw, ph, cells


def sens_f(raw, key, kind, f):
    c = raw["cells"][key]
    design = key.split("|")[2]
    ev, secs, _rows = events(c[kind], design, f)
    st = stats_for(ev, secs, design)
    return st


def analysis():
    raw, ph, cells = build()
    out = dict(schema="inv32/1", rung="R4 (system-level simulation for the load; first-order power-delivery model of INV-27b on top; nothing measured on hardware)",
               assumptions=[dict(id=a, text=t, basis=b, if_wrong=w) for a, t, b, w in ASSUMPTIONS],
               constants=dict(core_v=V, gap_s=GAP_S, gate_s=GATE_S, dyn_mv=round(pdn.DYN_V * 1e3, 1), z_peak_x=Z_PEAK_X, res_band_mhz=[0.7, 1.1], edge_us=EDGE_S * 1e6, flops_eff=rl.FLOPS_EFF),
               simulator=raw["meta"])
    # phases
    out["phases"] = {f"{d}|{s}": dict(chips=v["chips"], b_fit=v["b_fit"], limit_a=v["limit_a"], peak_a=round(v["peak_a"]),
                                      phases={k: dict(current_a=round(p["current_a"], 1), time_ms=None if p["time_s"] is None else round(p["time_s"] * 1e3, 2), bound=p["bound"], batch=p["batch"], tokens=p["tokens"],
                                                      core_dynamic_w=None if "p_core_dyn_w" not in p else round(p["p_core_dyn_w"], 1), compute_util=None if "compute_util" not in p else round(p["compute_util"], 3))
                                              for k, p in v["phases"].items()}) for (d, s), v in ph.items()}
    # sensitivity of the prefill-to-decode step to F and to utilisation 1.0 (analytic)
    sens = {}
    for (d, s), v in ph.items():
        n = v["chips"]
        for f in (0.0, DESIGNS[d]["f_mem"], 1.0):
            pre = phase(d, s, n, rl.COLD_CHUNK, 0, rl.CONTEXT, f)
            dec = phase(d, s, n, 0, v["b_fit"], rl.CONTEXT, f)
            sens[f"{d}|{s}|F={f}"] = dict(prefill_a=round((DESIGNS[d]["idle_w"] + pre["p_core_dyn_w"]) / V, 1), decode_fit_a=round((DESIGNS[d]["idle_w"] + dec["p_core_dyn_w"]) / V, 1),
                                          step_a=round((pre["p_core_dyn_w"] - dec["p_core_dyn_w"]) / V, 1))
        pre1 = phase(d, s, n, rl.COLD_CHUNK, 0, rl.CONTEXT, DESIGNS[d]["f_mem"], util=1.0)
        dec1 = phase(d, s, n, 0, v["b_fit"], rl.CONTEXT, DESIGNS[d]["f_mem"], util=1.0)
        sens[f"{d}|{s}|util=1.0"] = dict(prefill_a=round((DESIGNS[d]["idle_w"] + pre1["p_core_dyn_w"]) / V, 1), decode_fit_a=round((DESIGNS[d]["idle_w"] + dec1["p_core_dyn_w"]) / V, 1),
                                         step_a=round((pre1["p_core_dyn_w"] - dec1["p_core_dyn_w"]) / V, 1))
    out["phase_sensitivity"] = sens
    # cells (stripped of the distribution lists in the JSON's main body; the sizes are kept summarised)
    out["cells"] = {}
    for k, c in cells.items():
        cc = json.loads(json.dumps(c))
        for kind in cc["loads"].values():
            kind.pop("pd_sizes_a", None)
        out["cells"][k] = cc
    # F sensitivity of the prefill-to-decode step median in each cell
    fs = {}
    for key in raw["cells"]:
        design = key.split("|")[2]
        fs[key] = {}
        for f in (0.0, DESIGNS[design]["f_mem"], 1.0):
            st = sens_f(raw, key, "capacity", f)
            fs[key][str(f)] = dict(prefill_to_decode_p50_a=(st["prefill_to_decode"]["size_a"] or {}).get("p50"), decode_to_idle_wait_p50_a=None)
            st2 = sens_f(raw, key, "light", f)
            fs[key][str(f)]["decode_to_idle_wait_p50_a"] = (st2["decode_to_idle_wait"]["size_a"] or {}).get("p50")
            fs[key][str(f)]["prefill_to_decode_light_p50_a"] = (st2["prefill_to_decode"]["size_a"] or {}).get("p50")
    out["f_sensitivity"] = fs
    # verdict: per cell, the registered comparison and the like-for-like one
    vcells = []
    for key, c in cells.items():
        wl, size, design = key.split("|")
        env = c["envelope_release_a"]
        pd_cap = c["loads"]["capacity"]["events"]["prefill_to_decode"]
        pd_light = c["loads"]["light"]["events"]["prefill_to_decode"]
        di_light = c["loads"]["light"]["events"]["decode_to_idle_wait"]
        di_cap = c["loads"]["capacity"]["events"]["decode_to_idle_wait"]
        w_light = c["loads"]["light"]["events"]["wake_into_prefill"]
        pdp50 = (pd_light["size_a"] or pd_cap["size_a"] or {}).get("p50")
        dip50 = (di_light["size_a"] or di_cap["size_a"] or {}).get("p50")
        pd_rate = pd_cap["per_s"]
        di_rate = di_cap["per_s"] if di_cap["events"] else di_light["per_s"]
        vcells.append(dict(key=key, workload=wl, size=size, design=design, envelope_a=env,
                           pd_p50_capacity_a=(pd_cap["size_a"] or {}).get("p50"), pd_p95_capacity_a=(pd_cap["size_a"] or {}).get("p95"), pd_max_capacity_a=(pd_cap["size_a"] or {}).get("max"),
                           pd_p50_light_a=(pd_light["size_a"] or {}).get("p50"), pd_p95_light_a=(pd_light["size_a"] or {}).get("p95"), pd_max_light_a=(pd_light["size_a"] or {}).get("max"),
                           di_wait_p50_light_a=(di_light["size_a"] or {}).get("p50"), di_wait_p95_light_a=(di_light["size_a"] or {}).get("p95"),
                           di_wait_p50_capacity_a=(di_cap["size_a"] or {}).get("p50"),
                           pd_per_s_capacity=pd_cap["per_s"], pd_per_s_light=pd_light["per_s"], di_wait_per_s_light=di_light["per_s"], di_wait_per_s_capacity=di_cap["per_s"],
                           wake_prefill_p50_light_a=(w_light["size_a"] or {}).get("p50"), wake_prefill_per_s_light=w_light["per_s"],
                           pd_share_of_envelope_capacity=None if not pd_cap["size_a"] else round(pd_cap["size_a"]["p50"] / env, 3),
                           pd_share_of_envelope_max=None if not pd_cap["size_a"] else round(pd_cap["size_a"]["max"] / env, 3),
                           smaller_than_envelope=bool(pd_cap["size_a"] and pd_cap["size_a"]["p95"] < env)))
    out["verdict_cells"] = vcells
    # staging, regulator choice, mitigations: per design and the step sizes of interest
    mit = {}
    for design in DESIGNS:
        lim = limits(design)
        env = lim["peak_a"] - lim["park_a"]
        ph_c = {s: ph[(design, s)] for s in SIZES}
        d = {}
        d["envelope_step_a"] = round(env)
        d["free_step_a"] = {cls: dict(release=round(free_step(design, cls, "down"), 1), wake=round(free_step(design, cls, "up"), 1)) for cls in "ABC"}
        # sizes: analytic prefill to decode (b_fit) and to decode-1, per model size, and the simulated p95 of the capacity runs
        sizes = {}
        for s in SIZES:
            pr = ph_c[s]["phases"]
            sizes[f"{s}: prefill (2,048-token chunk) to decode batch that fits"] = round(pr["prefill, 2,048-token chunk"]["current_a"] - pr["decode, batch that fits"]["current_a"], 1)
            sizes[f"{s}: prefill (2,048-token chunk) to decode of one sequence"] = round(pr["prefill, 2,048-token chunk"]["current_a"] - pr["decode, 1 sequence"]["current_a"], 1)
            sizes[f"{s}: decode of one sequence to clocked idle"] = round(pr["decode, 1 sequence"]["current_a"] - pr["idle, clocked"]["current_a"], 1)
            sizes[f"{s}: prefill (2,048-token chunk) to clocked idle"] = round(pr["prefill, 2,048-token chunk"]["current_a"] - pr["idle, clocked"]["current_a"], 1)
            sizes[f"{s}: wake from parked into prefill (2,048-token chunk)"] = round(pr["prefill, 2,048-token chunk"]["current_a"] - pr["idle, tiles parked"]["current_a"], 1)
        sizes["envelope: parked to peak (INV-27b)"] = round(env)
        d["sizes_a"] = sizes
        d["staged_release_us"] = {k: {cls: round(staged_us(design, cls, v, "down"), 2) for cls in "ABC"} for k, v in sizes.items()}
        d["staged_wake_us"] = {k: {cls: round(staged_us(design, cls, v, "up"), 2) for cls in "ABC"} for k, v in sizes.items()}
        # taper by scheduler rule: steps needed so no step exceeds the free step of class A; each costs one decode step of the model
        taper = {}
        for s in SIZES:
            dI = sizes[f"{s}: prefill (2,048-token chunk) to decode batch that fits"]
            free = free_step(design, "A", "down")
            k = max(0, math.ceil(dI / free) - 1)
            dec_ms = ph_c[s]["phases"]["decode, batch that fits"]["time_s"] * 1e3
            taper[s] = dict(step_a=dI, extra_steps=k, extra_latency_ms=round(k * dec_ms, 1), share_of_token=round(k * dec_ms / (T_BUS * 1e3), 2))
        d["taper"] = taper
        # current floor: hold the arrays at I_prefill - free_step during decode, extra watts over the decode current
        floor = {}
        for s in SIZES:
            pr = ph_c[s]["phases"]
            free = free_step(design, "A", "down")
            ip, idc = pr["prefill, 2,048-token chunk"]["current_a"], pr["decode, batch that fits"]["current_a"]
            i_floor = max(0.0, ip - free)
            extra_w = max(0.0, (i_floor - idc)) * V
            floor[s] = dict(floor_a=round(i_floor, 1), decode_a=round(idc, 1), extra_w=round(extra_w, 1), extra_pct_of_decode_chip_power=round(100 * extra_w / (DESIGNS[design]["idle_w"] + pr["decode, batch that fits"]["p_core_dyn_w"]), 1))
        d["floor"] = floor
        # staged cost: time and energy per release; the energy of the stretched edge is dI x V x t / 2
        stg = {}
        for s in SIZES:
            dI = sizes[f"{s}: prefill (2,048-token chunk) to decode batch that fits"]
            for cls in "AB":
                t_us = staged_us(design, cls, dI, "down")
                stg[f"{s} class {cls}"] = dict(step_a=dI, staged_us=round(t_us, 2), share_of_token_pct=round(100 * t_us * 1e-6 / T_BUS, 4), energy_mj=round(dI * V * t_us * 1e-6 / 2 * 1e3, 3))
        d["staged"] = stg
        mit[design] = d
    out["mitigations"] = mit
    # periodicity: step rates from the logs; the harmonics in the resonance band
    per = {}
    for key, c in raw["cells"].items():
        wl, size, design = key.split("|")
        f = DESIGNS[design]["f_mem"]
        idle_w = DESIGNS[design]["idle_w"]
        rows = [r[:12] + [current(r, idle_w, f)] for r in c["capacity"]["rows"]]
        pre = [r for r in rows if r[7] > 0]
        dec = [r for r in rows if r[7] == 0]
        # a prefill chunk's own step time; a decode step's
        pre_t = wpct([r[1] for r in pre], [r[10] for r in pre], 50) if pre else None
        dec_t = wpct([r[1] for r in dec], [r[10] for r in dec], 50) if dec else None
        # swing at the step rate if the 0.5 ms overhead is not hidden: busy current over the overhead's idle current (C3)
        lim = limits(design)
        swing_pre = None
        if pre:
            ip = wmean([r[12] for r in pre], [r[1] * r[10] for r in pre])
            swing_pre = (ip * pre_t - lim["idle_a"] * 0.5e-3) / (pre_t - 0.5e-3) - lim["idle_a"] if pre_t > 0.5e-3 else None
        # staged chips: launch interval
        t0s = [r[0] for r in rows if r[10] == 1]
        gaps = sorted(b - a for a, b in zip(t0s, t0s[1:]) if b - a > 0) if len(t0s) > 10 else []
        tol = tolerable_at_peak_a(design)
        rec = dict(prefill_step_ms_p50=None if pre_t is None else round(pre_t * 1e3, 2), prefill_step_hz=None if pre_t is None else round(1 / pre_t, 1),
                   decode_step_ms_p50=None if dec_t is None else round(dec_t * 1e3, 2), decode_step_hz=None if dec_t is None else round(1 / dec_t, 1), tolerable_amp_a=round(tol, 1))
        if pre_t and swing_pre:
            f0 = 1 / pre_t
            rec["swing_a_overhead_exposed"] = round(swing_pre, 1)
            rec["res_band_ratio_unstaged"] = harmonic_ratio(swing_pre, f0, EDGE_S, design) / tol
            rec["res_band_ratio_staged"] = harmonic_ratio(swing_pre, f0, 11.6e-6, design) / tol
            rec["harmonic_a_unstaged"] = harmonic_ratio(swing_pre, f0, EDGE_S, design)
        per[key] = rec
    out["periodicity"] = per
    # lockstep
    out["lockstep"] = {k: dict(chips=c["chips"], chip_step_p50_a=(c["loads"]["capacity"]["events"]["prefill_to_decode"]["size_a"] or {}).get("p50")) for k, c in cells.items() if c["design"] == "capacity"}
    out["raw_pd_sizes"] = {k: c["loads"]["capacity"].get("pd_sizes_a", []) for k, c in cells.items()}
    # headline numbers, by design
    vc = out["verdict_cells"]
    hl = dict(cells=len(vc), smaller_than_envelope=sum(1 for v in vc if v["smaller_than_envelope"]), by_design={})
    for design in DESIGNS:
        cs = [v for v in vc if v["design"] == design]
        pd_l = [v["pd_p50_light_a"] for v in cs]
        di_l = [v["di_wait_p50_light_a"] for v in cs]
        wk_l = [v["wake_prefill_p50_light_a"] for v in cs]
        pd_c = [v["pd_p50_capacity_a"] for v in cs]
        env = cs[0]["envelope_a"]
        rate_pd = [v["pd_per_s_capacity"] for v in cs]
        rate_di = [v["di_wait_per_s_light"] for v in cs]
        rate_ratio = [v["pd_per_s_light"] / v["di_wait_per_s_light"] for v in cs if v["di_wait_per_s_light"]]
        ratios = [v["pd_p50_light_a"] / max(v["di_wait_p50_light_a"], 1.0) for v in cs]
        hl["by_design"][design] = dict(
            envelope_a=env, pd_light_p50=[min(pd_l), max(pd_l)], pd_capacity_p50=[min(pd_c), max(pd_c)], pd_capacity_p95=[min(v["pd_p95_capacity_a"] for v in cs), max(v["pd_p95_capacity_a"] for v in cs)],
            pd_capacity_max=max(v["pd_max_capacity_a"] for v in cs), di_light_p50=[min(di_l), max(di_l)], wake_light_p50=[min(wk_l), max(wk_l)],
            pd_share_of_envelope=[round(min(pd_c) / env, 3), round(max(pd_c) / env, 3)], pd_max_share_of_envelope=round(max(v["pd_max_capacity_a"] for v in cs) / env, 3),
            wake_share_of_envelope=[round(min(wk_l) / env, 3), round(max(wk_l) / env, 3)],
            pd_over_di=[round(min(ratios), 1), round(max(ratios), 1)], pd_over_di_larger_in=sum(1 for x_ in ratios if x_ > 1),
            rate_ratio=[round(min(rate_ratio), 1), round(max(rate_ratio), 1)] if rate_ratio else None,
            pd_rate_capacity=[min(rate_pd), max(rate_pd)], di_rate_light=[min(rate_di), max(rate_di)],
            batching_ratio=[round(v["pd_p50_capacity_a"] / v["pd_p50_light_a"], 2) for v in cs],
            free_release_class_a=out["mitigations"][design]["free_step_a"]["A"]["release"], free_wake_class_a=out["mitigations"][design]["free_step_a"]["A"]["wake"])
    # the core share F at which the prefill-to-decode step equals the decode-to-idle release (analytic phases, capacity-first, central F elsewhere)
    brk = {}
    for (d, s), v in ph.items():
        n = v["chips"]
        def diff(f):
            pre = phase(d, s, n, rl.COLD_CHUNK, 0, rl.CONTEXT, f)
            dec = phase(d, s, n, 0, v["b_fit"], rl.CONTEXT, f)
            d1 = phase(d, s, n, 0, 1, rl.CONTEXT, f)
            return (pre["p_core_dyn_w"] - dec["p_core_dyn_w"]) / V - d1["p_core_dyn_w"] / V
        lo, hi = 0.0, 1.0
        if diff(0.0) > 0 and diff(1.0) < 0:
            for _ in range(60):
                mid = (lo + hi) / 2
                if diff(mid) > 0:
                    lo = mid
                else:
                    hi = mid
            brk[f"{d}|{s}"] = round((lo + hi) / 2, 2)
        else:
            brk[f"{d}|{s}"] = None if diff(0.0) <= 0 else "above 1"
    hl["f_equal_step_and_release"] = brk
    out["min_step_ms"] = {k: round(min(r[1] for r in c["capacity"]["rows"]) * 1e3, 2) for k, c in raw["cells"].items()}
    out["headline"] = hl
    return out


# ---------------------------------------------------------------- write-up
def x(v, d=1):
    return "n/a" if v is None else f"{v:,.{d}f}"


def md_table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


NAMEZ = {"capacity": "capacity-first", "speed": "speed-first"}
SZ = {"70b": "70B", "8b": "8B"}


def write(R):
    H = R["headline"]
    vc = R["verdict_cells"]
    L = []
    a = L.append
    a("# INV-32: is the end of prefill the most dangerous load release? (RQ-26)\n")
    a("Rung R4 for the load (the system-level simulator's steps on INV-26 and INV-28's capacity points) with the first-order power-delivery model of INV-27b on top; nothing measured on hardware. "
      "Generated by `scripts/inv32_load_release.py` from `inv32_raw.json` (written by the simulator's `examples/load_release.py`). Every figure states its method; assumptions C1 to C9 are at the end.\n")
    a("## Answer\n")
    C, S_ = H["by_design"]["capacity"], H["by_design"]["speed"]
    brk = H["f_equal_step_and_release"]
    a(f"**Held in part.** The end of prefill is the largest release the workload makes and the most frequent one, but it is well below the figure INV-27b sized its staging on.\n")
    a(f"- **Larger and more frequent than the release at a tool wait: held.** Capacity-first chip: the prefill-to-decode step is a median of {x(C['pd_light_p50'][0], 0)} to {x(C['pd_light_p50'][1], 0)} A at light load "
      f"and {x(C['pd_capacity_p50'][0], 0)} to {x(C['pd_capacity_p50'][1], 0)} A at the capacity count (largest {x(C['pd_capacity_max'], 0)} A), against {x(C['di_light_p50'][0], 0)} to {x(C['di_light_p50'][1], 0)} A for the decode-to-idle release at a tool wait: "
      f"{x(C['pd_over_di'][0], 1)} to {x(C['pd_over_di'][1], 1)} times larger in {C['pd_over_di_larger_in']} of 4 cells, and {x(C['rate_ratio'][0], 1)} to {x(C['rate_ratio'][1], 0)} times as often (once per model call against once per wait that empties the chip). "
      f"Speed-first chip: {x(S_['pd_light_p50'][0], 0)} to {x(S_['pd_light_p50'][1], 0)} A against {x(S_['di_light_p50'][0], 1)} to {x(S_['di_light_p50'][1], 1)} A (its static power is so large that decode draws what idle draws), {x(S_['rate_ratio'][0], 1)} to {x(S_['rate_ratio'][1], 1)} times as often. "
      f"The ordering holds while the share F of memory energy that sits on the core rail is below {x(min(v for k, v in brk.items() if k.startswith('capacity') and isinstance(v, float)), 2)} to {x(max(v for k, v in brk.items() if k.startswith('capacity') and isinstance(v, float)), 2)} (assumed 0.3); above that a bandwidth-bound decode draws nearly what prefill draws (C2).")
    a(f"- **Larger than INV-27b's active-to-idle release: contradicted, in {H['smaller_than_envelope']} of {H['cells']} cells.** INV-27b's figure is {C['envelope_a']} A (capacity-first) and {S_['envelope_a']} A (speed-first): "
      f"the envelope from parked tiles to 1.3 times the limit current, not a step the workload produces. The simulated prefill-to-decode step is {x(C['pd_share_of_envelope'][0] * 100, 0)}% to {x(C['pd_share_of_envelope'][1] * 100, 0)}% of it on the capacity-first chip "
      f"(largest {x(C['pd_max_share_of_envelope'] * 100, 0)}%) and {x(S_['pd_share_of_envelope'][0] * 100, 0)}% to {x(S_['pd_share_of_envelope'][1] * 100, 0)}% on the speed-first chip (largest {x(S_['pd_max_share_of_envelope'] * 100, 0)}%), because compute runs at 55% of peak in the simulator's cost model and a dense prefill at the full 300 W compute budget is not reached (C4).")
    n_small_b = sum(1 for r in S_["batching_ratio"] if r < 1)
    a(f"- **Batching with decoding sessions** leaves the capacity-first step where it is ({x(min(C['batching_ratio']), 2)} to {x(max(C['batching_ratio']), 2)} times its light-load size: the chunk's own compute dominates) and changes the speed-first step to {x(min(S_['batching_ratio']), 2)} to {x(max(S_['batching_ratio']), 2)} times "
      f"(smaller in {n_small_b} of 4 cells). It does not take the step below the decode-to-idle release in any cell: the smallest capacity-count median is {x(C['pd_capacity_p50'][0], 0)} A against at most {x(C['di_light_p50'][1], 0)} A on the capacity-first chip, and {x(S_['pd_capacity_p50'][0], 0)} A against at most {x(S_['di_light_p50'][1], 1)} A on the speed-first chip.")
    mC = R["mitigations"]["capacity"]
    mS = R["mitigations"]["speed"]
    st_us = [mC["staged"][f"{s} class A"]["staged_us"] for s in SIZES] + [mS["staged"][f"{s} class A"]["staged_us"] for s in SIZES]
    st_mj = [mC["staged"][f"{s} class A"]["energy_mj"] for s in SIZES] + [mS["staged"][f"{s} class A"]["energy_mj"] for s in SIZES]
    tp_ms = [mC["taper"][s]["extra_latency_ms"] for s in SIZES] + [mS["taper"][s]["extra_latency_ms"] for s in SIZES]
    fl = [mC["floor"][s]["extra_pct_of_decode_chip_power"] for s in SIZES] + [mS["floor"][s]["extra_pct_of_decode_chip_power"] for s in SIZES]
    wk_us = mC["staged_wake_us"]["70b: wake from parked into prefill (2,048-token chunk)"]["A"]
    a(f"- **The largest single step is the wake into prefill after a wait**, {x(C['wake_light_p50'][0], 0)} to {x(C['wake_light_p50'][1], 0)} A on the capacity-first chip ({x(C['wake_share_of_envelope'][0] * 100, 0)}% to {x(C['wake_share_of_envelope'][1] * 100, 0)}% of the envelope). "
      f"On a 12 V (class A) regulator the prefill-to-decode step is {x(C['pd_capacity_p50'][0] / C['free_release_class_a'], 2)} to {x(C['pd_capacity_p50'][1] / C['free_release_class_a'], 2)} times the {C['free_release_class_a']} A an unstaged release takes, the wake into prefill {x(C['wake_light_p50'][0] / C['free_wake_class_a'], 2)} to {x(C['wake_light_p50'][1] / C['free_wake_class_a'], 2)} times the {C['free_wake_class_a']} A an unstaged wake takes, "
      f"and the decode-to-idle release at most {x(C['di_light_p50'][1] / C['free_release_class_a'], 2)} times: the first two need staging, the third does not. The fall is the slower direction (staged ramp {x(min(st_us[:2]), 1)} to {x(max(st_us[:2]), 1)} µs for the end of prefill, {wk_us} µs for the wake).")
    a(f"- **What to do:** stage the release at the end of prefill as well as at a tool wait. A staged ramp-down of the arrays costs {x(min(st_us), 1)} to {x(max(st_us), 1)} µs and {x(min(st_mj), 2)} to {x(max(st_mj), 2)} mJ per release; a scheduler taper costs {x(min(tp_ms), 0)} to {x(max(tp_ms), 0)} ms (whole decode steps) to the finishing request; "
      f"a current floor costs {x(min(fl), 0)}% to {x(max(fl), 0)}% of decode power for as long as decode runs (task 4). A regulator with a fast fall (class B or C) takes every modelled step unstaged.\n")
    a("## Core current per phase (task 1)\n")
    a("Per chip, from the simulator's roofline cost model (INV-29's arithmetic with the simulator's power coefficients), 20,000-token contexts, 907 or 2,048 new tokens, the batch that fits the KV memory; "
      "idle power from INV-27b; core share F of memory energy per C2. Currents are core-rail amps at 0.75 V.\n")
    for design in DESIGNS:
        for s in SIZES:
            P = R["phases"][f"{design}|{s}"]
            a(f"### {NAMEZ[design]}, Llama-3-{SZ[s]}: {P['chips']} chip(s) per instance; design limit current {P['limit_a']} A, envelope peak {P['peak_a']} A\n")
            rows = []
            for k, p in P["phases"].items():
                rows.append([k, p["batch"] if p["batch"] else "", "" if p["time_ms"] is None else x(p["time_ms"], 1), p["bound"], x(p["current_a"], 0), x(100 * p["current_a"] / P["limit_a"], 0) + "%"])
            a(md_table(["phase", "decode rows", "step ms", "bound", "core current A", "of the limit current"], rows) + "\n")
    a("The speed-first rows assume a full pipeline (every stage busy for the whole step), so their prefill current is the busy-chip value; the simulated step log below treats the instance as one step-averaged block and gives lower currents (C3). The mitigation tables use these busy-chip steps for the speed-first chip, which is the conservative side.\n")
    a("Sensitivity of the step from a 2,048-token prefill chunk to decode at the batch that fits (A): "
      + "; ".join(f"{k} {v['step_a']}" for k, v in R["phase_sensitivity"].items() if k.startswith("capacity|70b")) + " (capacity-first, 70B). Utilisation 1.0 is compute at the chip's whole peak rate (C4).\n")
    a("## Release events in the simulated step stream (task 2)\n")
    a("Sizes are core-rail amps of the transition between consecutive steps (C5: gaps over 100 µs idle the arrays; waits are gaps of 10 ms or more); events per second are per chip.\n")
    for kind, title in (("capacity", "At the capacity count"), ("light", "At light load (12 sessions)")):
        a(f"### {title}\n")
        rows = []
        for v in vc:
            c = R["cells"][v["key"]]["loads"][kind]
            e = c["events"]
            def cell(k):
                z = e[k]
                return "none" if not z["events"] else f"{x(z['size_a']['p50'], 0)} / {x(z['size_a']['p95'], 0)} / {x(z['size_a']['max'], 0)} A, {z['per_s']:.3g} /s"
            rows.append([f"{WLS[v['workload']]}, {SZ[v['size']]}, {NAMEZ[v['design']]}", c["steps_logged"], cell("prefill_to_decode"), cell("decode_to_idle_wait"), cell("wake_into_prefill"), cell("decode_to_prefill_join"), cell("prefill_chunk_to_chunk_down")])
        a(md_table(["cell", "steps logged", "prefill to decode (p50 / p95 / max, rate)", "decode to idle at a wait", "wake into prefill after a wait", "prefill joins decode (step up)", "prefill chunk to a smaller chunk (step down)"], rows) + "\n")
    a("INV-27b's envelope step (parked to peak, the figure its regulator staging is sized on) is 533 A capacity-first and 696 A speed-first.\n")
    a("### Share of the envelope and the like-for-like comparison\n")
    rows = []
    for v in vc:
        rows.append([f"{WLS[v['workload']]}, {SZ[v['size']]}, {NAMEZ[v['design']]}", v["envelope_a"], x(v["pd_p50_capacity_a"], 0), x(v["pd_p95_capacity_a"], 0), x(v["pd_max_capacity_a"], 0),
                     "" if v["pd_share_of_envelope_capacity"] is None else f"{v['pd_share_of_envelope_capacity'] * 100:.0f}%", x(v["pd_p50_light_a"], 0), x(v["di_wait_p50_light_a"], 0),
                     f"{v['pd_per_s_capacity']:.3g}", f"{v['di_wait_per_s_light']:.3g}", "yes" if v["smaller_than_envelope"] else "no"])
    a(md_table(["cell", "envelope A", "prefill to decode, capacity p50", "p95", "max", "p50 over envelope", "p50 at light load", "decode to idle at a wait, light p50", "prefill-to-decode per s (capacity)", "decode-to-idle per s (light)", "below the envelope (p95)"], rows) + "\n")
    a("Mixed batches: the 'prefill to decode' step at the capacity count is a step from a chunk-bearing step to the next step, which has the decoding sessions' own current under it: "
      "its size is the chunk's dynamic share, so batching changes it little on the capacity-first chip (ratio of capacity-count to light-load median, by cell: "
      + ", ".join(f"{x(r, 2)}" for r in H["by_design"]["capacity"]["batching_ratio"]) + ") and shrinks it on the speed-first chip (" + ", ".join(f"{x(r, 2)}" for r in H["by_design"]["speed"]["batching_ratio"]) + "), where the pipelined instance spreads a chunk over micro-batches. "
      "'Prefill joins decode' is the same step in the other direction.\n")
    a("### Sensitivity to F (the core share of memory energy)\n")
    rows = []
    for k, d in R["f_sensitivity"].items():
        rows.append([k] + [f"{x(d[f]['prefill_to_decode_p50_a'], 0)} / {x(d[f]['decode_to_idle_wait_p50_a'], 0)}" for f in d])
    a(md_table(["cell (capacity-count prefill-to-decode p50 / light decode-to-idle p50, A)", "F low", "F central", "F = 1"], rows) + "\n")
    a("## Periodicity and resonance (task 3)\n")
    rows = []
    for k, p in R["periodicity"].items():
        wl, sz, dz = k.split("|")
        rows.append([f"{WLS[wl]}, {SZ[sz]}, {NAMEZ[dz]}", x(p["prefill_step_ms_p50"], 1), x(p["prefill_step_hz"], 0), x(p["decode_step_ms_p50"], 1), x(p["decode_step_hz"], 0), x(p.get("swing_a_overhead_exposed"), 0),
                     "" if "res_band_ratio_unstaged" not in p else f"{p['harmonic_a_unstaged'] * 1e3:.2g} mA", "" if "res_band_ratio_unstaged" not in p else f"{p['res_band_ratio_unstaged']:.1e}", x(p["tolerable_amp_a"], 0)])
    a(md_table(["cell (capacity count)", "prefill step ms (p50)", "its rate Hz", "decode step ms (p50)", "rate Hz", "swing A if the 0.5 ms overhead is exposed (C3)", "largest harmonic in 0.7 to 1.1 MHz, 1 µs edges", "as a share of the tolerable amplitude", "tolerable amplitude A (C8)"], rows) + "\n")
    P = list(R["periodicity"].values())
    hz_pre = [p["prefill_step_hz"] for p in P if p["prefill_step_hz"]]
    hz_dec = [p["decode_step_hz"] for p in P if p["decode_step_hz"]]
    mn = min(R["min_step_ms"].values())
    rat = [p["res_band_ratio_unstaged"] for p in P if "res_band_ratio_unstaged" in p]
    har = [p["harmonic_a_unstaged"] for p in P if "harmonic_a_unstaged" in p]
    a(f"Steps of one composition run back to back at a flat current, so chunked prefill makes the current periodic at the step rate only through the per-step overhead (C3). The step rate is {x(min(hz_pre), 0)} to {x(max(hz_pre), 0)} Hz for a prefill chunk and "
      f"{x(min(hz_dec), 0)} to {x(max(hz_dec), 0)} Hz for decode; the shortest step logged is {x(mn, 1)} ms. That is about {x(math.log10(0.7e6 / max(hz_dec)), 1)} to {x(math.log10(0.7e6 / min(hz_pre)), 1)} decades under the 0.7 to 1.1 MHz anti-resonance and "
      f"{x(math.log10(150e3 / max(hz_dec)), 1)} decades under the class A regulator crossover (150 kHz). A train of steps with 1 µs edges puts a harmonic of {x(min(har) * 1e3, 1)} to {x(max(har) * 1e3, 1)} mA in the band, {min(rat):.0e} to {max(rat):.0e} of the {x(min(p['tolerable_amp_a'] for p in P), 0)} A the network tolerates there. "
      "The harmonics fall as 1/n and the band sits at harmonic numbers of 10,000 and more. Each edge is an isolated response: an anti-resonance of Q about 5 at 0.9 MHz rings down in about 2 µs, against steps at least "
      f"{x(mn, 0)} ms apart, so nothing accumulates. Resonance could be excited only by a load that alternates in lock step at 1 to 10 µs across the whole array (INV-27b B20), which neither chunked prefill nor batching produces. "
      "The pipelined speed-first instance is modelled as step-averaged (C3): a pulse per micro-batch at each chip is not in this result.\n")
    a("## Mitigations and what they cost (task 4)\n")
    for design in DESIGNS:
        m = R["mitigations"][design]
        a(f"### {NAMEZ[design]} chip\n")
        a(f"The step an unstaged release takes within the 18 mV band over a 1 µs edge, with the decoupling allowance of INV-27b: class A (12 V buck) {m['free_step_a']['A']['release']} A release and {m['free_step_a']['A']['wake']} A wake; "
          f"class B (trans-inductor) {m['free_step_a']['B']['release']} and {m['free_step_a']['B']['wake']} A; class C (48 V multiplier) {m['free_step_a']['C']['release']} and {m['free_step_a']['C']['wake']} A.\n")
        rows = []
        for k, v in m["sizes_a"].items():
            sr = m["staged_release_us"][k]
            sw = m["staged_wake_us"][k]
            rows.append([k, x(v, 0), f"{sr['A']} / {sr['B']} / {sr['C']}", f"{sw['A']} / {sw['B']} / {sw['C']}"])
        a(md_table(["release or step", "A", "staged release µs, class A / B / C", "staged wake µs, class A / B / C"], rows) + "\n")
        rows = []
        for s in SIZES:
            t = m["taper"][s]
            f = m["floor"][s]
            g = m["staged"][f"{s} class A"]
            rows.append([SZ[s], x(g["step_a"], 0), f"{g['staged_us']} µs ({g['share_of_token_pct']}% of a token, {g['energy_mj']} mJ)", f"{t['extra_steps']} extra steps, {x(t['extra_latency_ms'], 0)} ms ({x(t['share_of_token'], 2)} tokens)",
                         f"{f['floor_a']} A floor: +{f['extra_w']} W ({f['extra_pct_of_decode_chip_power']}% of decode power)"])
        a(md_table(["model", "prefill-to-decode step A", "staged ramp-down of the arrays (class A)", "scheduler taper of the chunk size", "dummy activity: current floor during decode"], rows) + "\n")
    a("The staged ramp costs microseconds and millijoules per release; a taper by the scheduler costs whole decode steps (milliseconds) of latency to the request that is finishing; a current floor costs a permanent share of decode power. "
      "A regulator with a faster fall takes every modelled step unstaged (class B: " + f"{R['mitigations']['capacity']['free_step_a']['B']['release']:.0f} A release; class C: {R['mitigations']['capacity']['free_step_a']['C']['release']:.0f} A) at the price of the regulator.\n")
    a("## Instance-level lockstep (decision 9)\n")
    a("The chips of one tensor-parallel instance step together, so their input bus sees the sum: " + "; ".join(f"{k}: {v['chips']} chip(s) x {x(v['chip_step_p50_a'], 0)} A = {x((v['chips'] or 0) * (v['chip_step_p50_a'] or 0), 0)} A of core current at 0.75 V" for k, v in R["lockstep"].items()) +
      " (capacity-first; the pipelined speed-first instance is not in lockstep, C9).\n")
    a("## Assumptions (reply by number)\n")
    for s in R["assumptions"]:
        a(f"- **{s['id']}** {s['text']} (basis: {s['basis']}; if wrong: {s['if_wrong']})")
    a("\n## Limits\n")
    a("- First-order: steps are flat blocks, the regulators and decoupling are INV-27b's first-order deficit model; no circuit or die-level simulation was run; nothing was measured on a board.")
    a("- The simulator's step power is an average over a step including its 0.5 ms overhead; within-step current structure (the layer-rate alternation of INV-27b B20, kernel launches) is not in it.")
    a("- One seed per cell; one instance of each run is logged. The memory rails (HBM and LPDDR supplies) see their own releases; they are not modelled.")
    a("- Speed-first pulses per chip are not modelled: the pipelined instance is one step-averaged block (C3). Per-chip pulses at the stage rate would add two things. "
      f"Frequency: a chip is busy for about the per-token time over the stage count, 30 ms / 40 stages = 0.75 ms at 70B, a pulse rate near {1 / 0.75e-3 / 1e3:.1f} kHz, "
      f"{math.log10(0.7e6 / (1 / 0.75e-3)):.1f} decades under the 0.7 to 1.1 MHz anti-resonance and {math.log10(150e3 / (1 / 0.75e-3)):.1f} decades under the class A crossover, so the regulator would follow each pulse as a load step rather than see a resonant excitation. "
      "Amplitude: a chip's pulse is its busy-chip current, the averaged figure divided by its busy fraction (the busiest stage is 34% to 38% busy at 70B, INV-18), which is 2.6 to 2.9 times the averaged figure; the mitigation tables already use the busy-chip value (conservative side). "
      "A per-chip model needs the simulator's per-stage busy intervals, which the step log does not record; that is not run here.")
    a("- Compute at the simulator's 55% of peak: a design that sustains more in prefill has a larger step (utilisation 1.0 is in the sensitivity).")
    open(OUT_MD, "w").write("\n".join(L) + "\n")


def figure(R):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(14, 5))
    ax = axs[0]
    for i, (design, s) in enumerate([("capacity", "70b"), ("capacity", "8b"), ("speed", "70b"), ("speed", "8b")]):
        P = R["phases"][f"{design}|{s}"]["phases"]
        names = ["idle, tiles parked", "idle, clocked", "decode, 1 sequence", "decode, batch that fits", "prefill, 2,048-token chunk"]
        ys = [P[n]["current_a"] for n in names]
        ax.plot(range(len(names)), ys, marker="o", label=f"{NAMEZ[design]} {SZ[s]}")
    ax.set_xticks(range(5))
    ax.set_xticklabels(["parked", "idle", "decode 1", "decode batch", "prefill chunk"], fontsize=8)
    ax.set_ylabel("core current per chip, A at 0.75 V")
    ax.legend(fontsize=8)
    ax.set_title("Core current by phase (cost model)")
    ax = axs[1]
    labels, a1, a2 = [], [], []
    for v in R["verdict_cells"]:
        labels.append(f"{v['workload'][:4]} {SZ[v['size']]} {v['design'][:3]}")
        a1.append(v["pd_p50_light_a"] or 0)
        a2.append(v["di_wait_p50_light_a"] or 0)
    xs = range(len(labels))
    ax.bar([i - 0.2 for i in xs], a1, 0.4, label="prefill to decode (p50, light)")
    ax.bar([i + 0.2 for i in xs], a2, 0.4, label="decode to idle at a wait (p50, light)")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(labels, rotation=60, fontsize=7)
    ax.set_ylabel("step, A")
    ax.legend(fontsize=8)
    ax.set_title("Workload releases (simulated)")
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=110)
    plt.close(fig)


def main():
    R = analysis()
    with open(OUT_JSON, "w") as f:
        json.dump(R, f, indent=1)
        f.write("\n")
    write(R)
    figure(R)
    print("wrote", os.path.basename(OUT_JSON), os.path.basename(OUT_MD))


if __name__ == "__main__":
    main()
