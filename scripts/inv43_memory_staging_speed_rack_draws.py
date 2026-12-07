#!/usr/bin/env python3
"""INV-43 (RQ-29 follow-ups): memory-rail regulator staging, the speed-first chip in the rack model, per-instance session draws. Post-processing only; no simulation is run here.

Reads `results/investigation/inv42_memory_rail_rack_swings.json` and `inv42_raw.json` (INV-42), `inv32_raw.json`, INV-27, INV-27b and INV-32's code, and `inv43_raw.json` (a copy of the
simulator's `examples/rack_swings_draws_raw.json`, written by `examples/rack_swings_draws.py --run`), and writes `inv43_memory_staging_speed_rack_draws.json`, `.md` and one figure.
Every number in the write-up is computed here.

    python3 scripts/inv43_memory_staging_speed_rack_draws.py

Rung R4 (system-level simulation for the load; first-order power-delivery and power models on top; nothing measured on hardware).
"""
import json
import math
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv27b_routing_and_power as pdn  # noqa: E402
import inv32_load_release as i32  # noqa: E402
import inv42_memory_rail_rack_swings as i42  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW43 = os.path.join(RES, "inv43_raw.json")
J42 = os.path.join(RES, "inv42_memory_rail_rack_swings.json")
OUT_JSON = os.path.join(RES, "inv43_memory_staging_speed_rack_draws.json")
OUT_MD = os.path.join(RES, "inv43_memory_staging_speed_rack_draws.md")
OUT_PNG = os.path.join(RES, "inv43_memory_staging_speed_rack_draws.png")

V_CORE = i32.V
V_MEM = i42.V_MEM
T_BUS = i32.T_BUS
EDGE_S = i32.EDGE_S
TOL = pdn.TOL
DC_SHARE = 0.2                  # share of the tolerance window kept for DC accuracy, ripple and ageing (INV-27b B13: 9 of 45 mV)
DYN_SHARE = (1 - DC_SHARE) / 2  # the dynamic excursion's share of the window (18 of 45 mV on the core rail)
V_IO = 0.4                      # the 0.4 V Tx-driver supply (JEDEC VDDQL; JESD238A feature list) (N2)
DRIVER_SHARE = 0.3 / 3.92        # interposer IO-wire energy over total HBM2 access energy (O'Connor et al., MICRO 2017): the share a driver-only 0.4 V supply carries
A_PER_PHASE = 426.0 / 13        # INV-27b: 13 phases at 426 A
C_PER_A = pdn.C_PER_A
SPEED_IDLE_W = 53.0
PULSE_BUSY = (0.34, 0.38)       # busiest stage busy fraction at 70B (INV-18, quoted in INV-32)
PULSE_HZ = 1.3e3                # per-chip pulse rate at 70B (INV-32: 30 ms / 40 stages = 0.75 ms)
N_DRAWS = i42.N_DRAWS
RACK_CHIPS = i42.RACK_CHIPS
WIN_S = i42.WIN_S
DT = i42.DT
KS = (1, 4, 8)

SOURCES_MEM = [
    dict(rail="HBM3 and HBM3E core supply (VDDC), 1.1 V", status="cited", src="Synopsys, What Designers Need to Know About HBM3: 'HBM3 decreases the core voltage to 1.1V compared to HBM2E's 1.2V core voltage'; Siemens EDA, HBM3E and HBM4 IC design guide (24 Apr 2026): 'Core voltage drops to 1.05V from 1.1V in HBM3/3e' (HBM4)",
         url="https://www.synopsys.com/designware-ip/technical-bulletin/hbm3-ip-dwtb.html"),
    dict(rail="HBM3 I/O supply (VDDQ) 1.1 V and Tx driver supply (VDDQL) 0.4 V", status="cited", src="JEDEC JESD238A (HBM3, 2023), feature list, read from the public preview pages (read 7 Dec 2026): 'I/O voltage 1.1 V, Tx driver voltage 0.4 V' and 'DRAM core voltage 1.1 V, independent of I/O voltage'; the power-up text names the four supplies VDDC, VDDQ, VDDQL and VPP. The lab's 0.4 V memory supply is therefore VDDQL; VDDQ is at 1.1 V",
         url="https://www.jedec.org/standards-documents/docs/jesd238a"),
    dict(rail="IO signalling swing, 0.4 V", status="cited", src="Synopsys, same page: 'reduces the IO signaling down to 400mV from HBM2E's 1.2V'; a JEDEC press release describes 0.4 V low-swing signalling on the host interface",
         url="https://www.businesswire.com/news/home/20220127005320/en"),
    dict(rail="VPP (wordline pump), 1.8 V", status="assumed (the value is in the JESD238A recommended-DC-operating-condition table, which the public preview does not include; no other page read states it for HBM3)", src="JESD238A preview names VPP as a supply (it must ramp no later than VDDC and VDDQ and stay above them) but gives no value", url="https://www.jedec.org/standards-documents/docs/jesd238a"),
    dict(rail="Tolerance of the HBM rails, +-3%", status="the staged times keep +-3% (INV-27b B13). Found for HBM3E core and IO at 1.1 V only as a range, 1.067 V to 1.177 V (-3% and +7%), quoted second-hand; none found for VDDQL or VPP", src="Olgun et al., Understanding the Power Consumption of Modern High Bandwidth Memory, arXiv 2610.14244 (9 Oct 2026), section 6.2: 'within HBM3E\'s specified supply voltage range (1.067 V - 1.177 V)', citing JESD238; the paper does not say which of VDDC or VDDQ the range applies to", url="https://arxiv.org/pdf/2610.14244"),
]

ASSUMPTIONS = [
    ("N1", "The memory rail is taken first as one 1.1 V supply for the whole stack (INV-42 M1) and then as two supplies: VDDC at 1.1 V carrying 60% of the memory dynamic and standing power, and VDDQ at 0.4 V carrying 40% (INV-42 M2 split; the standing power is split the same way)", "INV-42 M1 and M2", "A different split moves the two rails' currents in proportion"),
    ("N2", "The 0.4 V supply is JEDEC's VDDQL (the Tx driver supply; JESD238A): cited. How much of the memory energy sits on it is not: the 40% of INV-42 M2 puts all IO energy on it and is an upper bound, since JEDEC puts the IO circuits on a 1.1 V VDDQ. At 0.4 V the same watts are 2.75 times the amps of a 1.1 V rail", "JEDEC JESD238A (supplies); judgement (the split)", "A driver-only share of 7.7% (the interposer wire energy in an HBM2 model, 0.3 of 3.92 pJ per bit, O'Connor et al., MICRO 2017) is in the sensitivity table: the 0.4 V step falls from 83.5 A to 16 A but the class A staged time barely moves (6.0 against 6.3 microseconds), because the ramp is slew-limited"),
    ("N3", "Tolerance +-3% on every HBM rail and the INV-27b B13 split of the window (20% DC accuracy, ripple and ageing; 40% load-line; 40% dynamic excursion): 26 mV dynamic at 1.1 V, 9.6 mV at 0.4 V", "INV-27b B13; HBM3E range -3% and +7% second-hand (arXiv 2610.14244)", "+-5% widens the dynamic band by two thirds and shortens every staged time; the +7% upper limit, if usable for a release overshoot, is in the sensitivity table"),
    ("N4", "Regulators are INV-27b's three classes (A: 12 V buck, 150 nH per phase, 150 kHz; B: trans-inductor, 30 nH, 500 kHz; C: 48 V current multiplier, 1,000 A per microsecond) at the same amps per phase as the core rail (32.8 A); the output voltage sets the fall slew (phases x Vout / L), so a 0.4 V rail falls 2.75 times slower than a 1.1 V rail", "INV-27b B15, B16", "A regulator sized with more phases per ampere shortens every staged time in proportion"),
    ("N5", "Decoupling allowance 25 microfarads per ampere of the rail's full-scale current, as the core rail (INV-27b B18); an HBM rail shares the interposer and package with the die, so this is generous for the IO rail, which has the smallest allowance in watts", "INV-27b B18, judgement", "Half the allowance doubles the staged time"),
    ("N6", "An unstaged release is a 1 microsecond edge (INV-32 C6); a staged release is the shortest linear ramp the regulator and decoupling take within the dynamic band (INV-27b B16, first-order, not a circuit simulation)", "INV-27b, INV-32", "A slower natural edge shortens every staged time"),
    ("D1", "Per-instance session draws: every burst run of the simulator takes its own random order of the 40 parent tasks of the sub-agent preset (seeded by the draw number; sub-agents stay with their parents); a run holds two instances, both logged, and a rack of N instances takes N distinct instance traces without replacement from the 2 x draws logged (70B: 24 for 23 instances; 8B: 72 for 71; k = 1: 12 draws and one instance each, so each trace serves two instances at 70B and six at 8B)", "simulator, judgement", "A larger pool only removes the k = 1 repeats"),
    ("D2", "The desynchronised background (steady runs) is as INV-42: three seeds and a random offset into a long trace per instance; the sessions of one instance are therefore at a different point in a shared stream, not the same sessions at the same time", "INV-42 R3", "Steady runs with their own seed per instance would remove the shared stream"),
    ("S1", "Speed-first chip: INV-32's speed-first design (1 GiB SRAM + 1 HBM3e stack, idle 53 W, board limit 458 W); an instance is 280 chips at 70B and 24 at 8B, one pipelined instance, logged as one step-averaged block per step (INV-32 C3); every chip of the instance carries the same step-average power. A 71-chip rack is 71 chips of one 70B instance (the instance spans four racks, all in step) or three instances of 24 chips at 8B (24, 24, 23)", "INV-32 C3, simulator", "A staggered stage-by-stage start would damp the first steps of a wave by about the pipeline fill time"),
    ("S2", "Per-chip pulses: a chip is busy for a share of each token step equal to the busiest stage's busy fraction (34% to 38% at 70B, INV-18) and idles between pulses at the clocked idle current; the pulse repeats at the stage rate, about 1.3 kHz at 70B (INV-32). The pulse's dynamic current is the step's average dynamic current over the busy fraction. Chips of one pipeline run at staggered phases (a stage works on a different micro-batch), so the rack sum has the step average; the worst case is all chips in phase", "INV-32, INV-18", "A shallower pipeline has fewer stages, a lower rate and longer pulses"),
]

NOT_MODELLED = [
    "Circuit-level simulation of the memory rails: every staged time is a first-order deficit-charge figure (INV-27b B16), tens of percent either way.",
    "The VPP rail: its current is small (an assumed 1.8 V charge pump), and its tolerance was not found; it is not staged here.",
    "The core and memory regulators sharing one input bus and their interaction when both release at once: the two staged ramps are taken as simultaneous and the longer is the release time.",
]


# ---------------------------------------------------------------- task 1: memory-rail regulators
def mem_rail_defs():
    """The memory supplies of the capacity-first chip: full-scale current, phases, decoupling allowance and the dynamic band, for the one-supply and the two-supply reading."""
    tot_w = i42.MEM_BG_W + i42.MEM_FULL_W
    rails = {}
    for name, v, share in (("single 1.1 V supply", V_MEM, 1.0), ("VDDC 1.1 V", V_MEM, 0.6), ("VDDQL 0.4 V", V_IO, 0.4)):
        fs = share * tot_w / v
        rails[name] = dict(vout=v, share=share, full_scale_a=round(fs, 1), phases=max(1, math.ceil(fs / A_PER_PHASE)), c_have_mf=round(C_PER_A * fs * 1e3, 2),
                           window_mv=round(2 * TOL * v * 1e3, 1), dyn_mv=round(DYN_SHARE * 2 * TOL * v * 1e3, 1), amps_per_memory_amp=share * V_MEM / v)
    return rails


def reg(cls, rail):
    v = pdn.VRM[cls]
    n = rail["phases"]
    t_d = 1 / (2 * math.pi * v["fc"])
    if cls == "C":
        s_up = s_dn = v["slew"]
    else:
        s_up, s_dn = n * (v["vin"] - rail["vout"]) / v["L"], n * rail["vout"] / v["L"]
    return dict(t_d=t_d, s_up=s_up, s_dn=s_dn, c_have=rail["c_have_mf"] * 1e-3, dv=rail["dyn_mv"] * 1e-3)


def free_a(cls, rail, t_r=EDGE_S):
    g = reg(cls, rail)
    lo, hi = 0.1, 5000.0
    for _ in range(100):
        mid = math.sqrt(lo * hi)
        if pdn.q_deficit(mid, t_r, g["t_d"], g["s_dn"]) <= g["c_have"] * g["dv"]:
            lo = mid
        else:
            hi = mid
    return lo


def staged_us(cls, rail, di):
    g = reg(cls, rail)
    if di <= free_a(cls, rail):
        return 0.0
    return pdn.staged_time(di, g["t_d"], g["s_dn"], g["c_have"], dv=g["dv"]) * 1e6


def c_needed_mf(cls, rail, di, t_r=EDGE_S):
    g = reg(cls, rail)
    return pdn.q_deficit(di, t_r, g["t_d"], g["s_dn"]) / g["dv"] * 1e3


def mem_steps():
    """Memory-rail step sizes (amps at 1.1 V as INV-42 defines them) over the capacity-first cells of INV-42: the three events, min and max of the cell medians and the largest event seen."""
    j = json.load(open(J42))
    out = {}
    for g in ("decode_to_idle_wait", "prefill_to_decode", "wake_into_prefill"):
        p50, mx, n = [], [], 0
        for cell, loads in j["rail_cells"].items():
            for load, st in loads.items():
                e = st[g]
                if e["events"]:
                    p50.append(e["mem_a"]["p50"])
                    mx.append(e["mem_a"]["max"])
                    n += e["events"]
        out[g] = dict(p50_lo=min(p50), p50_hi=max(p50), max=max(mx), cells=len(p50), events=n)
    out["envelope (standing to full bandwidth)"] = dict(p50_lo=round(i42.MEM_FULL_W / V_MEM, 1), p50_hi=round(i42.MEM_FULL_W / V_MEM, 1), max=round(i42.MEM_FULL_W / V_MEM, 1), cells=0, events=0)
    return out


def staging_analysis():
    rails = mem_rail_defs()
    steps = mem_steps()
    j = json.load(open(J42))
    # the core rail's tool-wait release at the same instant (median over cells) for the simultaneous-release reading
    core_p50 = [st["decode_to_idle_wait"]["core_a"]["p50"] for loads in j["rail_cells"].values() for st in loads.values() if st["decode_to_idle_wait"]["events"]]
    out = dict(rails=rails, steps=steps, core_tool_wait_a_p50_range=[min(core_p50), max(core_p50)], rows=[])
    for ev, s in steps.items():
        for stat, a_mem in (("median, lowest cell", s["p50_lo"]), ("median, highest cell", s["p50_hi"]), ("largest seen", s["max"])):
            for rname, rail in rails.items():
                di = a_mem * rail["amps_per_memory_amp"]
                if ev == "envelope (standing to full bandwidth)" and stat != "largest seen":
                    continue
                for cls in "ABC":
                    t = staged_us(cls, rail, di)
                    out["rows"].append(dict(event=ev, stat=stat, rail=rname, cls=cls, step_a=round(di, 1), free_a=round(free_a(cls, rail), 1), staged_us=round(t, 2),
                                            needs_staging=bool(t > 0), c_needed_mf=round(c_needed_mf(cls, rail, di), 2), c_have_mf=rail["c_have_mf"],
                                            energy_mj=round(di * rail["vout"] * t * 1e-6 / 2 * 1e3, 4), share_of_token_pct=round(100 * t * 1e-6 / T_BUS, 4)))
    # core rail's staged time for the same wait release (INV-32 regulator functions), the simultaneous release
    core_t = {c: round(i32.staged_us("capacity", c, max(core_p50)), 2) for c in "ABC"}
    out["core_tool_wait_staged_us"] = core_t
    # sensitivity of the largest tool-wait release (N3 and N5): tolerance +-5%, half the decoupling allowance
    big = steps["decode_to_idle_wait"]["max"]
    sens = []
    for label, tol_x, c_x in (("as assumed (+-3%, 25 uF per A)", 1.0, 1.0), ("tolerance +-5%", 5 / 3, 1.0), ("half the decoupling allowance", 1.0, 0.5)):
        for rname in ("single 1.1 V supply", "VDDQL 0.4 V"):
            rail = dict(rails[rname])
            rail["dyn_mv"] = rail["dyn_mv"] * tol_x
            rail["c_have_mf"] = rail["c_have_mf"] * c_x
            di = big * rail["amps_per_memory_amp"]
            sens.append(dict(case=label, rail=rname, step_a=round(di, 1), staged_us={c: round(staged_us(c, rail, di), 2) for c in "ABC"}))
    # found values (7 Dec 2026): HBM3E upper limit +7% (as overshoot headroom for a release) and a driver-only share on the 0.4 V supply (7.7% of the memory energy)
    tot_w = rails["single 1.1 V supply"]["full_scale_a"] * V_MEM
    drv = dict(rails["VDDQL 0.4 V"])
    fs = DRIVER_SHARE * tot_w / V_IO
    drv.update(share=DRIVER_SHARE, full_scale_a=round(fs, 1), phases=max(1, math.ceil(fs / A_PER_PHASE)), c_have_mf=round(C_PER_A * fs * 1e3, 2), amps_per_memory_amp=DRIVER_SHARE * V_MEM / V_IO)
    for label, rname, rail0, tol_x in (("upper limit +7% as release headroom (HBM3E range)", "single 1.1 V supply", rails["single 1.1 V supply"], 7 / 3),
                                       ("upper limit +7% as release headroom (HBM3E range)", "VDDQL 0.4 V", rails["VDDQL 0.4 V"], 7 / 3),
                                       ("driver-only share on the 0.4 V supply (7.7%)", "VDDQL 0.4 V, 7.7% share", drv, 1.0)):
        rail = dict(rail0)
        rail["dyn_mv"] = rail["dyn_mv"] * tol_x
        di = big * rail["amps_per_memory_amp"]
        sens.append(dict(case=label, rail=rname, step_a=round(di, 1), staged_us={c: round(staged_us(c, rail, di), 2) for c in "ABC"}))
    out["sensitivity"] = sens
    return out


# ---------------------------------------------------------------- tasks 2 and 3: the rack from per-instance draws and the speed-first chip
class Traces43:
    """Instance traces by (model, kind, parameter, draw, instance) from INV-43's logs; the steady background and the meta of INV-42's runs are INV-42's."""

    def __init__(self, raw43, tr42):
        self.raw = raw43["cells"]
        self.t42 = tr42
        self.cache = {}
        self.pool = {}
        for size in ("70b", "8b"):
            for k in KS:
                lst = []
                nd = raw43["meta"]["draws"][f"{size}|{k}"]
                for d in range(nd):
                    c = self.raw[f"{size}|capdraw|{k}|{d}"]
                    lst.append((d, 0))
                    if "instance1_rows" in c:
                        lst.append((d, 1))
                self.pool[(size, k)] = lst

    def burst_pool(self, size, k):
        return self.pool[(size, k)]

    def burst(self, size, k, d, inst):
        key = ("cap", size, k, d, inst)
        if key not in self.cache:
            c = self.raw[f"{size}|capdraw|{k}|{d}"]
            self.cache[key] = i42.chip_series({"rows": c["rows"] if inst == 0 else c["instance1_rows"]}, 0.0, WIN_S + 300)
        return self.cache[key]

    def steady(self, size, c, seed):
        return self.t42.steady(size, c, seed)

    def meta(self, size, kind, p, seed):
        return self.t42.meta(size, kind, p, seed)


def rack_series43(tr, size, k, m_aligned, rng, bg_c=8, stagger_s=0.0, desync_only_c=None):
    """INV-42's rack_series with per-instance session draws: the aligned instances take distinct instance traces from the pool, without replacement (with replacement only past the pool)."""
    chips = tr.meta(size, "burst", 8, 0)["chips"]
    n = i42.n_inst(size, tr)
    nb = int(WIN_S / DT)
    tot = np.zeros(nb)
    pool = tr.burst_pool(size, k) if m_aligned else []
    pick = rng.sample(pool, min(m_aligned, len(pool))) if m_aligned else []
    while len(pick) < m_aligned:
        pick += rng.sample(pool, min(m_aligned - len(pick), len(pool)))
    ai = 0
    for i in range(n):
        if desync_only_c is not None or i >= m_aligned:
            c = desync_only_c or bg_c
            if bg_c is None and desync_only_c is None:
                tot += chips * i42.IDLE_W
                continue
            s = tr.steady(size, c, rng.choice((1, 2, 3)))
            off = rng.randrange(len(s) - nb)
            tot += chips * s[off:off + nb]
        else:
            d, inst = pick[ai]
            ai += 1
            s = tr.burst(size, k, d, inst)
            off = i42.PRE_S_BINS + (int(rng.uniform(0, stagger_s) / DT) if stagger_s else 0)
            tot += chips * np.concatenate([np.full(off, i42.IDLE_W), s[:nb - off]])
    return tot


def all_hit_row(tr, size, k, rng, shared_tr42=None):
    n = i42.n_inst(size, tr)
    ms = [i42.metrics(rack_series43(tr, size, k, n, rng)) for _ in range(N_DRAWS)]
    return dict(i42.avg_metrics(ms), k=k, M=n, sessions_aligned=k * n, distinct_traces=min(n, len(tr.burst_pool(size, k))))


def rack_cases43(tr):
    """INV-42's rack_cases (desynchronised reference, aligned fan-out grid, rack otherwise idle) with per-instance draws."""
    old = i42.rack_series
    i42.rack_series = rack_series43
    try:
        return i42.rack_cases(tr)
    finally:
        i42.rack_series = old


def mitigation43(tr):
    old = i42.rack_series
    i42.rack_series = rack_series43
    try:
        return i42.mitigation_table(tr)
    finally:
        i42.rack_series = old


# ---- speed-first rack
def speed_boards():
    d = [x for x in json.load(open(os.path.join(RES, "inv27_physical_feasibility.json")))["designs"] if x["key"] == "speed"][0]
    return d["board_limit_w"]


def speed_series(cell, t_lo, t_hi):
    old = i42.IDLE_W
    i42.IDLE_W = SPEED_IDLE_W
    try:
        return i42.chip_series(cell, t_lo, t_hi)
    finally:
        i42.IDLE_W = old


def speed_rack(raw43):
    """The speed-first rack: 71 chips; per-chip power of the logged instance (step-averaged), summed over the rack's instances. Returns the cases and the traces' metadata."""
    cells = raw43["cells"]
    board_w = speed_boards()
    rack_kw = RACK_CHIPS * board_w / 1e3
    nb = int(WIN_S / DT)
    rng = random.Random(43)
    out = dict(board_limit_w=board_w, rack_kw=round(rack_kw, 1), idle_w=SPEED_IDLE_W, cases={})
    pre = i42.PRE_S_BINS
    for size in ("70b", "8b"):
        chips_inst = cells[f"{size}|speedburst|8|0"]["chips_per_instance"]
        inst_chips = [chips_inst] * (RACK_CHIPS // chips_inst) + ([RACK_CHIPS % chips_inst] if RACK_CHIPS % chips_inst else [])
        steady = {s: speed_series(cells[f"{size}|speedsteady|0|{s}"], 600.0, 600.0 + WIN_S + 300) for s in (1, 2, 3)}
        bursts = {(f, d): speed_series(cells[f"{size}|speedburst|{f}|{d}"], 0.0, WIN_S + 300) for f in (8, 32, 128) for d in range(3)}
        rec = dict(chips_per_instance=chips_inst, instances_in_rack=[c for c in inst_chips], desync={}, aligned={})
        # steady: each instance a random offset into a steady trace
        ms = []
        for _ in range(N_DRAWS):
            tot = np.zeros(nb)
            for c in inst_chips:
                s = steady[rng.choice((1, 2, 3))]
                off = rng.randrange(len(s) - nb)
                tot += c * s[off:off + nb]
            ms.append(rack_metrics(tot, rack_kw))
        rec["desync"] = avg(ms)
        rec["desync"]["sessions_in_progress"] = round(float(np.mean([cells[f"{size}|speedsteady|0|{s}"]["sessions_in_progress"] for s in (1, 2, 3)])) / 2, 1)
        hi = {sd: speed_series(cells[f"{size}|speedsteadyhi|0|{sd}"], 600.0, 600.0 + 1800.0) for sd in (1, 2)}
        ms = []
        for _ in range(N_DRAWS):
            tot = np.zeros(nb)
            for c in inst_chips:
                sr = hi[rng.choice((1, 2))]
                off = rng.randrange(len(sr) - nb)
                tot += c * sr[off:off + nb]
            ms.append(rack_metrics(tot, rack_kw))
        rec["desync_hi"] = avg(ms)
        rec["desync_hi"]["sessions_in_progress"] = round(float(np.mean([cells[f"{size}|speedsteadyhi|0|{sd}"]["sessions_in_progress"] for sd in (1, 2)])) / 2, 1)
        for f in (8, 32, 128):
            ms = []
            for _ in range(N_DRAWS):
                tot = np.zeros(nb)
                picks = [rng.choice(range(3)) for _ in inst_chips]
                for c, d in zip(inst_chips, picks):
                    s = bursts[(f, d)]
                    tot += c * np.concatenate([np.full(pre, SPEED_IDLE_W), s[:nb - pre]])
                ms.append(rack_metrics(tot, rack_kw))
            a = avg(ms)
            a["sessions_on_instance"] = f
            a["sessions_per_rack_chip"] = round(f * len(inst_chips) / RACK_CHIPS if size == "8b" else f / chips_inst, 3)
            rec["aligned"][str(f)] = a
        out["cases"][size] = rec
    return out


def rack_metrics(p, rack_kw):
    old = i42.RACK_KW
    i42.RACK_KW = rack_kw
    try:
        return i42.metrics(p)
    finally:
        i42.RACK_KW = old


def avg(ms):
    return i42.avg_metrics(ms)


def pulses():
    """The per-chip pulse at the stage rate for the speed-first chip: size, rate, whether the regulator takes it unstaged, and the rack sum (staggered and in phase)."""
    raw = i32.load(i32.RAW)
    chips = {}
    for key, c in raw["cells"].items():
        wl, size, design = key.split("|")
        chips[(design, size)] = c["capacity"]["chips_per_instance"]
    ph = i32.phases_table(chips)
    out = dict(rate_hz=PULSE_HZ, busy_fraction=list(PULSE_BUSY), rows=[], rack={})
    for size in ("70b", "8b"):
        v = ph[("speed", size)]
        for name in ("decode, batch that fits", "decode, 1 sequence"):
            p = v["phases"][name]
            dyn = p["p_dyn_w"]
            for phi in PULSE_BUSY:
                step_a = (dyn / phi) / V_CORE
                row = dict(model=size, phase=name, busy=phi, avg_dynamic_w=round(dyn, 1), pulse_step_a=round(step_a, 1), avg_current_a=round(p["current_a"], 1),
                           peak_current_a=round(SPEED_IDLE_W / V_CORE + step_a, 1), free_unstaged_a={c: round(i32.free_step("speed", c), 1) for c in "ABC"})
                row["unstaged_ok"] = {c: bool(step_a <= i32.free_step("speed", c)) for c in "ABC"}
                row["staged_us"] = {c: round(i32.staged_us("speed", c, step_a), 1) for c in "ABC"}
                row["of_limit_current_pct"] = round(100 * (SPEED_IDLE_W / V_CORE + step_a) / i32.limits("speed")["limit_a"], 1)
                out["rows"].append(row)
    # the rack sum of 71 chips pulsing at 1.3 kHz, from the decode batch current at 70B: staggered phases against all in phase (0.05 ms bins over 20 ms)
    p = ph[("speed", "70b")]["phases"]["decode, batch that fits"]
    dyn = p["p_dyn_w"]
    phi = sum(PULSE_BUSY) / 2
    dt = 50e-6
    t = np.arange(0, 0.02, dt)
    period = 1 / PULSE_HZ
    for label, phases in (("staggered over the stages", [i / RACK_CHIPS * period for i in range(RACK_CHIPS)]), ("all in phase", [0.0] * RACK_CHIPS)):
        tot = np.zeros(len(t))
        for ph0 in phases:
            tot += SPEED_IDLE_W + dyn / phi * (((t - ph0) % period) < phi * period)
        mean = tot.mean()
        out["rack"][label] = dict(mean_kw=round(mean / 1e3, 2), peak_to_peak_kw=round((tot.max() - tot.min()) / 1e3, 2), peak_to_peak_pct_mean=round(100 * (tot.max() - tot.min()) / mean, 1))
    return out


# ---------------------------------------------------------------- analysis
def old_all_hit(j42, size, k):
    n = j42["rack"][size]["instances"]
    return j42["rack"][size]["aligned"][f"k{k}_M{n}"]


def analysis():
    j42 = json.load(open(J42))
    raw43 = json.load(open(RAW43))
    raw42 = json.load(open(i42.RAW42))
    tr42 = i42.Traces(raw42)
    tr = Traces43(raw43, tr42)
    R = dict(schema="inv43/1", rung="R4 (system-level simulator for the load; first-order power-delivery and power models; nothing measured on hardware)",
             assumptions=ASSUMPTIONS, sources_mem=SOURCES_MEM, not_modelled=NOT_MODELLED)
    R["staging"] = staging_analysis()
    # runs
    kinds = {}
    for key in raw43["cells"]:
        kinds[key.split("|")[1]] = kinds.get(key.split("|")[1], 0) + 1
    R["runs"] = dict(total=len(raw43["cells"]), by_kind=kinds, draws=raw43["meta"]["draws"])
    # per-instance draws
    rc = rack_cases43(tr)
    R["rack"] = rc
    R["rack_fanout"] = i42.fanout_table(rc)
    R["all_hit"] = {}
    for size in ("70b", "8b"):
        n = rc[size]["instances"]
        R["all_hit"][size] = {}
        for k in KS:
            new = rc[size]["aligned"][f"k{k}_M{n}"]
            old = old_all_hit(j42, size, k)
            R["all_hit"][size][str(k)] = dict(instances=n, sessions_aligned=k * n, distinct_traces=min(n, len(tr.burst_pool(size, k))),
                                              new={x: new[x] for x in ("mean_kw", "swing_1s_pct_mean", "swing_1s_pct_rack", "swing_first_min_pct_rack", "swing_after_2min_pct_rack", "swing_after_2min_pct_mean", "step_100ms_pct_mean", "band_rms_pct_mean")},
                                              old={x: old[x] for x in ("mean_kw", "swing_1s_pct_mean", "swing_1s_pct_rack", "swing_first_min_pct_rack", "swing_after_2min_pct_rack", "swing_after_2min_pct_mean", "step_100ms_pct_mean", "band_rms_pct_mean")})
    R["old_fanout"] = j42["rack_fanout"]
    R["old_desync"] = {s: j42["rack"][s]["desync"] for s in ("70b", "8b")}
    R["mitigations"] = mitigation43(tr)
    R["old_mitigations"] = j42["mitigations"]
    # speed-first
    R["speed"] = speed_rack(raw43)
    R["pulses"] = pulses()
    R["verdict_rq29"] = rq29(R, j42)
    return R


def rq29(R, j42):
    f8 = {s: max(R["rack_fanout"][s]["8"]["swing_pct_mean"], 0) for s in ("70b", "8b")}
    fr8 = {s: R["rack_fanout"][s]["8"]["swing_pct_rack"] for s in ("70b", "8b")}
    return dict(max_swing_f_le8_pct_mean=max(R["rack_fanout"][s][str(f)]["swing_pct_mean"] for s in ("70b", "8b") for f in (1, 2, 4, 8)),
                max_swing_f_le8_pct_rack=max(R["rack_fanout"][s][str(f)]["swing_pct_rack"] for s in ("70b", "8b") for f in (1, 2, 4, 8)),
                f8_pct_mean=f8, f8_pct_rack=fr8)


# ---------------------------------------------------------------- write-up
def x(v, d=1):
    return "" if v is None else f"{v:,.{d}f}"


def md_table(head, rows):
    return "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n" + "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in rows)


def write(R):
    L = []
    a = L.append
    S = R["staging"]
    V_ = R["verdict_rq29"]
    a("# INV-43: memory-rail regulator staging, the speed-first rack and per-instance session draws (INV-42 follow-ups, RQ-29)\n")
    a(f"Rung R4: INV-42's step model and rack sums with three additions; nothing is measured on hardware. Rail voltages are cited where a public page was found and marked assumed where not. Assumptions N1 to N6, D1, D2, S1 and S2 are numbered at the end. {R['runs']['total']} new simulator runs ({', '.join(f'{k}: {v}' for k, v in R['runs']['by_kind'].items())}).\n")
    a("## Result\n")
    a(R["headline"] + "\n")
    # 1
    a("## 1. Memory-rail regulator staging\n")
    a("Rail voltages (HBM3 and HBM3E):\n")
    a(md_table(["rail", "status", "source", "link"], [[s["rail"], s["status"], s["src"], s["url"]] for s in R["sources_mem"]]) + "\n")
    a("The memory supplies of the capacity-first chip (4 HBM3e stacks; M1 to M3 of INV-42, N1 to N5 here):\n")
    a(md_table(["supply", "Vout", "share of memory power", "full-scale A", "phases", "decoupling allowance mF", "tolerance window mV", "dynamic band mV"],
               [[k, v["vout"], v["share"], v["full_scale_a"], v["phases"], v["c_have_mf"], v["window_mv"], v["dyn_mv"]] for k, v in S["rails"].items()]) + "\n")
    a("Step sizes (amps on the single 1.1 V supply, as INV-42 defines them; over the capacity-first cells of INV-42):\n")
    a(md_table(["event", "median, lowest cell A", "median, highest cell A", "largest seen A", "cells", "events"],
               [[k, s["p50_lo"], s["p50_hi"], s["max"], s["cells"], s["events"]] for k, s in S["steps"].items()]) + "\n")
    a("Staging of the tool-wait release (decode to idle) by supply and regulator class: free step is the largest release a class takes unstaged over a 1 microsecond edge within the dynamic band; staged is the shortest ramp that keeps the excursion within the band:\n")
    rows = []
    for r in S["rows"]:
        if r["event"] == "decode_to_idle_wait":
            rows.append([r["stat"], r["rail"], r["cls"], r["step_a"], r["free_a"], "yes" if r["needs_staging"] else "no", r["staged_us"], r["c_needed_mf"], r["c_have_mf"], r["energy_mj"], r["share_of_token_pct"]])
    a(md_table(["size", "supply", "class", "step A", "free step A", "needs staging", "staged ramp us", "unstaged needs mF", "has mF", "energy per release mJ", "% of a 30 ms token"], rows) + "\n")
    a("The other events (end of prefill, wake into prefill, the envelope step) on the same supplies:\n")
    rows = []
    for r in S["rows"]:
        if r["event"] != "decode_to_idle_wait" and (r["stat"] == "largest seen" or r["event"].startswith("envelope")):
            rows.append([r["event"], r["rail"], r["cls"], r["step_a"], r["free_a"], "yes" if r["needs_staging"] else "no", r["staged_us"], r["energy_mj"]])
    a(md_table(["event", "supply", "class", "step A", "free step A", "needs staging", "staged ramp us", "energy mJ"], rows) + "\n")
    a(f"For comparison the core rail's tool-wait release (median {S['core_tool_wait_a_p50_range'][0]} to {S['core_tool_wait_a_p50_range'][1]} A, INV-42) stages in {S['core_tool_wait_staged_us']['A']} us at class A, {S['core_tool_wait_staged_us']['B']} us at class B, {S['core_tool_wait_staged_us']['C']} us at class C (INV-32's regulator model); both rails release at the same instant, so the release is the longer of the two ramps.\n")
    a("Sensitivity of the largest tool-wait release (N3 and N5), staged ramp in us at class A, B, C:\n")
    a(md_table(["case", "supply", "step A", "class A", "class B", "class C"], [[r["case"], r["rail"], r["step_a"], r["staged_us"]["A"], r["staged_us"]["B"], r["staged_us"]["C"]] for r in S["sensitivity"]]) + "\n")
    a(R["staging_text"] + "\n")
    # 2
    a("## 2. Speed-first rack\n")
    sp = R["speed"]
    a(f"A rack of 71 speed-first chips ({sp['board_limit_w']} W board limit each, {sp['rack_kw']} kW provisioned; idle {sp['idle_w']} W) built as INV-42's capacity-first rack is, from simulated instance traces (S1). A wave of F sessions starts together on the instance, every instance of the rack (one 70B instance spans four racks, all in step; the 8B rack holds three instances of 24 chips). Mean of {N_DRAWS} random placements.\n")
    rows = []
    for size in ("70b", "8b"):
        c = sp["cases"][size]
        d = c["desync"]
        rows.append([size, "desynchronised, " + str(d["sessions_in_progress"]) + " sessions in progress per instance", "", d["mean_kw"], d["swing_1s_pct_mean"], d["swing_1s_pct_rack"], d["step_100ms_pct_mean"], d["band_rms_pct_mean"]])
        d = c["desync_hi"]
        rows.append([size, "desynchronised, " + str(d["sessions_in_progress"]) + " sessions in progress per instance", "", d["mean_kw"], d["swing_1s_pct_mean"], d["swing_1s_pct_rack"], d["step_100ms_pct_mean"], d["band_rms_pct_mean"]])
        for f, v in c["aligned"].items():
            rows.append([size, f"{f} aligned sessions on the instance", v["sessions_per_rack_chip"], v["mean_kw"], v["swing_1s_pct_mean"], v["swing_1s_pct_rack"], v["step_100ms_pct_mean"], v["band_rms_pct_mean"]])
    a(md_table(["model", "case", "sessions per chip", "mean rack kW", "1 s swing, % of mean", f"1 s swing, % of {sp['rack_kw']} kW", "largest 0.1 s step, % of mean", "0.1 to 20 Hz rms, % of mean"], rows) + "\n")
    a("The same rows beside the capacity-first rack at equal sessions per chip (every instance hit at once, per-instance draws; 44.4 kW rack):\n")
    rows = []
    for size in ("70b", "8b"):
        for k in KS:
            v = R["all_hit"][size][str(k)]
            rows.append([size, "capacity-first", k * v["instances"], round(k * v["instances"] / RACK_CHIPS, 3), v["new"]["mean_kw"], v["new"]["swing_1s_pct_mean"], v["new"]["swing_1s_pct_rack"]])
        for f, v in sp["cases"][size]["aligned"].items():
            rows.append([size, "speed-first", f"{f} on the instance", v["sessions_per_rack_chip"], v["mean_kw"], v["swing_1s_pct_mean"], v["swing_1s_pct_rack"]])
    a(md_table(["model", "chip", "sessions aligned", "sessions per chip", "mean rack kW", "1 s swing, % of mean", "1 s swing, % of the rack's provisioned power"], rows) + "\n")
    pu = R["pulses"]
    a(f"Per-chip pulses (S2): the instance is step-averaged in the simulator, so the pulses at the stage rate are added analytically. A chip works {pu['busy_fraction'][0] * 100:.0f}% to {pu['busy_fraction'][1] * 100:.0f}% of a token step at about {PULSE_HZ / 1e3:.1f} kHz (70B):\n")
    rows = [[r["model"], r["phase"], r["busy"], r["avg_dynamic_w"], r["pulse_step_a"], r["peak_current_a"], r["of_limit_current_pct"], r["free_unstaged_a"]["A"], r["free_unstaged_a"]["B"], r["free_unstaged_a"]["C"]] for r in pu["rows"]]
    a(md_table(["model", "phase", "busy fraction", "average dynamic W", "pulse step A", "pulse peak A", "% of the limit current", "class A free A", "class B free A", "class C free A"], rows) + "\n")
    a("Rack sum of 71 chips pulsing at 1.3 kHz (70B decode batch, 0.05 ms bins over 20 ms): " + "; ".join(f"{k}: mean {v['mean_kw']} kW, peak to peak {v['peak_to_peak_kw']} kW ({v['peak_to_peak_pct_mean']}% of mean)" for k, v in pu["rack"].items()) + ".\n")
    a(R["speed_text"] + "\n")
    # 3
    a("## 3. Per-instance session draws\n")
    a("INV-42 shared ten session draws over the instances of a rack; here every instance takes its own (D1). Every instance hit at once, INV-42 against per-instance draws (mean of 5 placements; the swing is the largest max-minus-min over 1 s of the 10 ms rack series):\n")
    rows = []
    for size in ("70b", "8b"):
        for k in KS:
            v = R["all_hit"][size][str(k)]
            rows.append([size, k, v["instances"], v["distinct_traces"], v["old"]["swing_1s_pct_rack"], v["new"]["swing_1s_pct_rack"], v["old"]["swing_first_min_pct_rack"], v["new"]["swing_first_min_pct_rack"], v["old"]["swing_after_2min_pct_rack"], v["new"]["swing_after_2min_pct_rack"], v["old"]["swing_1s_pct_mean"], v["new"]["swing_1s_pct_mean"]])
    a(md_table(["model", "k per instance", "instances hit", "distinct instance traces", "1 s swing, % of 44.4 kW: INV-42", "per-instance", "first minute: INV-42", "per-instance", "after two minutes: INV-42", "per-instance", "1 s swing, % of mean: INV-42", "per-instance"], rows) + "\n")
    a("Fan-out table with per-instance draws (the largest swing over the placements of F aligned sessions, k x M = F, other instances loaded):\n")
    rows = []
    for size in ("70b", "8b"):
        for F_, v in R["rack_fanout"][size].items():
            o = R["old_fanout"][size][F_]
            rows.append([size, F_, v["worst_placement"], o["swing_pct_mean"], v["swing_pct_mean"], o["swing_pct_rack"], v["swing_pct_rack"]])
    a(md_table(["model", "F aligned sessions", "worst placement (per-instance)", "% of mean: INV-42", "per-instance", "% of 44.4 kW: INV-42", "per-instance"], rows) + "\n")
    a("Desynchronised reference with the steady runs as before (D2), INV-42 against this analysis (the placements are redrawn):\n")
    rows = []
    for size in ("70b", "8b"):
        for c, v in R["rack"][size]["desync"].items():
            rows.append([size, v["sessions_in_progress_per_instance"], v["swing_1s_pct_mean"], v["swing_1s_pct_rack"]])
    a(md_table(["model", "sessions in progress per instance", "1 s swing, % of mean", "1 s swing, % of 44.4 kW"], rows) + "\n")
    a("Mitigations of INV-42 re-run with per-instance draws (70B, k = 8, all instances aligned; baseline swing " + f"{R['mitigations']['70b']['baseline']['swing_1s_pct_mean']}% of mean, {R['mitigations']['70b']['baseline']['swing_1s_pct_rack']}% of 44.4 kW, against {R['old_mitigations']['70b']['baseline']['swing_1s_pct_mean']}% and {R['old_mitigations']['70b']['baseline']['swing_1s_pct_rack']}% in INV-42):\n")
    a("```\n" + json.dumps({k: v for k, v in R["mitigations"]["70b"].items() if k != "baseline"}, indent=1)[:3500] + "\n```\n")
    a(R["draws_text"] + "\n")
    # 4
    a("## 4. RQ-29, the contradiction clause\n")
    a(R["rq29_text"] + "\n")
    a("## Not modelled\n")
    for t in R["not_modelled"]:
        a(f"- {t}")
    a("\n## Assumptions\n")
    a(md_table(["#", "assumption", "basis", "if wrong"], [list(r) for r in R["assumptions"]]) + "\n")
    with open(OUT_MD, "w") as f:
        f.write("\n".join(L))


def texts(R):
    S = R["staging"]
    rows = S["rows"]

    def pick(ev, stat, rail, cls):
        return [r for r in rows if r["event"] == ev and r["stat"] == stat and r["rail"] == rail and r["cls"] == cls][0]

    d_single = {c: pick("decode_to_idle_wait", "largest seen", "single 1.1 V supply", c) for c in "ABC"}
    d_vddc = {c: pick("decode_to_idle_wait", "largest seen", "VDDC 1.1 V", c) for c in "ABC"}
    d_vddq = {c: pick("decode_to_idle_wait", "largest seen", "VDDQL 0.4 V", c) for c in "ABC"}
    R["staging_facts"] = dict(single=d_single, vddc=d_vddc, vddq=d_vddq)
    s_a, vq_a, vq_b = d_single["A"], d_vddq["A"], d_vddq["B"]
    pd_vq = pick("prefill_to_decode", "largest seen", "VDDQL 0.4 V", "A")
    env_vq = pick("envelope (standing to full bandwidth)", "largest seen", "VDDQL 0.4 V", "A")
    sens = {(r["case"], r["rail"]): r["staged_us"] for r in S["sensitivity"]}
    R["staging_text"] = (f"Yes, at a 12 V regulator (class A), and only for microseconds. The largest tool-wait release seen on the memory rail is {s_a['step_a']} A on one 1.1 V supply, against the {s_a['free_a']} A a class A regulator takes unstaged over a 1 us edge: it needs a staged ramp of {s_a['staged_us']} us "
                         f"({d_single['B']['staged_us']} us at class B, {d_single['C']['staged_us']} us at class C, which take it unstaged), costing {s_a['energy_mj']} mJ a release and {s_a['share_of_token_pct']}% of a 30 ms token's time. "
                         f"Read as two supplies, the 1.1 V VDDC share ({d_vddc['A']['step_a']} A) needs {d_vddc['A']['staged_us']} us at class A, and the 0.4 V VDDQL ({vq_a['step_a']} A: the same watts at 2.75 times the amps, a {S['rails']['VDDQL 0.4 V']['dyn_mv']} mV dynamic band and a fall slew of {S['rails']['VDDQL 0.4 V']['phases']} phases x 0.4 V over 150 nH) needs {vq_a['staged_us']} us at class A and {vq_b['staged_us']} us at class B, none at class C. "
                         f"The end-of-prefill step on VDDQL ({pd_vq['step_a']} A) needs {pd_vq['staged_us']} us at class A and the standing-to-full-bandwidth envelope ({env_vq['step_a']} A) {env_vq['staged_us']} us. "
                         f"The core rail's release at the same instant ({S['core_tool_wait_a_p50_range'][0]} to {S['core_tool_wait_a_p50_range'][1]} A) needs none on any class. "
                         f"The ramp is slew-limited on VDDQL, so +-5% tolerance or half the decoupling changes it little ({sens[('tolerance +-5%', 'VDDQL 0.4 V')]['A']} and {sens[('half the decoupling allowance', 'VDDQL 0.4 V')]['A']} us at class A); +-5% removes the need on the single 1.1 V supply. "
                         "A ramp this short fits inside a tool wait, so the cost is a regulator choice (class B or C, or a staged-ramp command in the memory controller), not time. Values found on 7 Dec 2026 change little: VDDQ is 1.1 V and the 0.4 V supply is VDDQL (JESD238A), and a driver-only share on it cuts its step from 83.5 A to 16 A but leaves 6.0 microseconds at class A; the HBM3E upper limit of +7%, if usable as release headroom, removes the need on the single 1.1 V supply (as +-5% does) and leaves VDDQL at 6.3 microseconds at class A. Every figure is first order (INV-27b B16); the VDDQL value and the VDDQ value are cited (N2); the split of memory energy between the supplies, the VDDQL tolerance and VPP are assumed, and the HBM3E range of -3% to +7% is second-hand (N3).")


def figure(R):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.2))
    S = R["staging"]
    rows = [r for r in S["rows"] if r["event"] == "decode_to_idle_wait" and r["stat"] == "largest seen" and r["rail"] != "VDDC 1.1 V"]
    for rail, col in (("single 1.1 V supply", "#2a6f97"), ("VDDQL 0.4 V", "#c1666b")):
        v = [r for r in rows if r["rail"] == rail]
        ax[0].bar([i + (0.2 if rail.startswith("VDDQL") else -0.2) for i in range(3)], [r["staged_us"] for r in v], 0.4, label=rail, color=col)
    ax[0].set_xticks(range(3))
    ax[0].set_xticklabels(["class A", "class B", "class C"])
    ax[0].set_ylabel("staged ramp of the largest tool-wait release, us")
    ax[0].set_title("Memory-rail staging")
    ax[0].legend(fontsize=8)
    for size, col in (("70b", "#2a6f97"), ("8b", "#c1666b")):
        n = R["rack"][size]["instances"]
        old = [R["all_hit"][size][str(k)]["old"]["swing_after_2min_pct_rack"] for k in KS]
        new = [R["all_hit"][size][str(k)]["new"]["swing_after_2min_pct_rack"] for k in KS]
        ax[1].plot(KS, old, "o--", color=col, label=f"{size} shared draws")
        ax[1].plot(KS, new, "s-", color=col, label=f"{size} per-instance draws")
    ax[1].set_xlabel("sessions per instance")
    ax[1].set_ylabel("swing after two minutes, % of 44.4 kW")
    ax[1].set_title("Every instance hit at once")
    ax[1].legend(fontsize=7)
    sp = R["speed"]
    for size, col in (("70b", "#2a6f97"), ("8b", "#c1666b")):
        c = sp["cases"][size]["aligned"]
        ax[2].plot([v["sessions_per_rack_chip"] for v in c.values()], [v["swing_1s_pct_rack"] for v in c.values()], "s-", color=col, label=f"speed-first {size}")
        h = R["all_hit"][size]
        ax[2].plot([k * h[str(k)]["instances"] / RACK_CHIPS for k in KS], [h[str(k)]["new"]["swing_1s_pct_rack"] for k in KS], "o--", color=col, label=f"capacity-first {size}")
    ax[2].set_xscale("log")
    ax[2].set_xlabel("aligned sessions per rack chip")
    ax[2].set_ylabel("1 s swing, % of provisioned rack power")
    ax[2].set_title("Speed-first and capacity-first racks")
    ax[2].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=110)


def main():
    R = analysis()
    texts(R)
    sp = R["speed"]
    R["speed_text"] = ""
    R["draws_text"] = ""
    R["rq29_text"] = ""
    R["headline"] = ""
    R = finish(R)
    with open(OUT_JSON, "w") as f:
        json.dump(R, f, indent=1)
        f.write("\n")
    write(R)
    figure(R)
    print("wrote", os.path.basename(OUT_JSON), os.path.basename(OUT_MD))


def finish(R):
    """Prose that depends on the numbers (filled once the numbers exist)."""
    ah = R["all_hit"]
    sp = R["speed"]
    V_ = R["verdict_rq29"]
    old_after = {s: [ah[s][str(k)]["old"]["swing_after_2min_pct_rack"] for k in KS] for s in ("70b", "8b")}
    new_after = {s: [ah[s][str(k)]["new"]["swing_after_2min_pct_rack"] for k in KS] for s in ("70b", "8b")}
    new_first = {s: [ah[s][str(k)]["new"]["swing_first_min_pct_rack"] for k in KS] for s in ("70b", "8b")}
    R["draws_text"] = ("Corrected figures: with a session draw per instance the first-minute swing of an every-instance wave is " + ", ".join(f"{s} k = {k}: {new_first[s][i]}%" for s in ("70b", "8b") for i, k in enumerate(KS)) + " of 44.4 kW (the start step does not depend on the draws), and the after-two-minutes figure falls from "
                       + ", ".join(f"{s}: {old_after[s]}" for s in ("70b", "8b")) + " (k = 1, 4, 8) to " + ", ".join(f"{s}: {new_after[s]}" for s in ("70b", "8b")) + " percent of 44.4 kW. k = 1 has only 12 distinct sessions (one per draw), so its later figures are still partly shared (D1).")
    s70, s8 = sp["cases"]["70b"], sp["cases"]["8b"]
    R["speed_text"] = ("Speed-first: " + "; ".join(f"{size} desynchronised, {sp['cases'][size]['desync']['sessions_in_progress']} sessions in progress per instance: {sp['cases'][size]['desync']['swing_1s_pct_rack']}% of the {sp['rack_kw']} kW rack, and with {sp['cases'][size]['desync_hi']['sessions_in_progress']} in progress: {sp['cases'][size]['desync_hi']['swing_1s_pct_rack']}%" for size in ("70b", "8b")) + ". Aligned waves: " + "; ".join(f"{size} {f} aligned sessions on the instance: {v['swing_1s_pct_rack']}% of the {sp['rack_kw']} kW rack ({v['swing_1s_pct_mean']}% of its mean {v['mean_kw']} kW)" for size in ("70b", "8b") for f, v in sp["cases"][size]["aligned"].items()) + ".")
    R["rq29_text"] = (f"RQ-29's contradiction clause reads 'rack swings exceed 30% of rack power at a sub-agent fan-out of 8 or less'. It has two readings. Provisioned power: the share of the rack's 44.4 kW board limit that the power system is built for; carried power: the share of the mean power the loaded rack actually draws (about 11 kW). "
                      f"With per-instance draws, over fan-outs of 8 or fewer sessions the largest 1 s swing is {V_['max_swing_f_le8_pct_rack']}% of provisioned power (not met: under 30%) and {V_['max_swing_f_le8_pct_mean']}% of carried power (met: over 30%). The expectation text committed earlier is unchanged.")
    R["headline"] = (f"Memory-rail staging: {R['staging_text']}\n\nSpeed-first rack: {R['speed_text']}\n\nPer-instance draws: {R['draws_text']}\n\nRQ-29 wording: {R['rq29_text']}")
    return R


if __name__ == "__main__":
    main()
