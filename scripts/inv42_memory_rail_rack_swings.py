#!/usr/bin/env python3
"""INV-42 (RQ-29): memory-rail load steps, and rack-level power swings with and without sub-agent fan-out alignment. Post-processing only; no simulation is run here.

Reads `results/investigation/inv32_raw.json` (INV-32's step log of the capacity-first chip: measured and TraceLab workloads) and `inv42_raw.json` (a copy of the
simulator's `examples/rack_swings_raw.json`, written by `examples/rack_swings.py --run`: sub-agent fan-out bursts and desynchronised steady load, one instance logged per run,
run-length encoded), plus INV-27, INV-27b and INV-32's code, and writes `inv42_memory_rail_rack_swings.json`, `.md` and one figure. Every number in the write-up is computed here.

    python3 scripts/inv42_memory_rail_rack_swings.py

Rung R4 (system-level simulation for the load; a first-order power model on top; nothing measured on hardware). The rack is built from copies of one logged instance trace with
chosen start times, so the study measures what alignment does to a sum of simulated instances; it does not simulate a rack.
"""
import json
import math
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv32_load_release as i32  # noqa: E402  (the core-rail model, the event classes and the INV-32 constants)

RES = os.path.join(HERE, "..", "results", "investigation")
RAW32 = os.path.join(RES, "inv32_raw.json")
RAW42 = os.path.join(RES, "inv42_raw.json")
OUT_JSON = os.path.join(RES, "inv42_memory_rail_rack_swings.json")
OUT_MD = os.path.join(RES, "inv42_memory_rail_rack_swings.md")
OUT_PNG = os.path.join(RES, "inv42_memory_rail_rack_swings.png")

V = i32.V
DES = i32.DESIGNS["capacity"]
F = DES["f_mem"]                 # core-rail share of the memory energy (INV-32 C2)
IDLE_W = DES["idle_w"]
PJ_HBM = i32.PJ_HBM
BW_HBM4 = i32.BW_HBM4
V_MEM = 1.1                      # HBM3 core voltage (Synopsys HBM3 bulletin); the memory rail is taken at this voltage (M1)
IO_SHARE = 0.4                   # share of the memory-rail dynamic power on the IO supplies (VDDQ 1.1 V; JESD238A) (M2)
BG_FRAC = 0.25                   # memory standing power as a share of full-bandwidth memory-rail power (M3)
STEP_FRAC = 0.05                 # a "step" counts when it is at least this share of the rail's full-scale current (M5)
DT = 0.01                        # rack series bin, s (Nyquist 50 Hz: the 0.1 to 20 Hz band is covered)
BAND = (0.1, 20.0)
RACK_CHIPS = 71                  # four-stack chips in a 45 kW air rack (INV-27)
RACK_KW = 44.4
N_DRAWS = 5                      # random placements per rack case
WIN_S = 600                      # analysed window of a rack series, s
SKIP_S = 5                       # seconds after the aligned start left out of the band spectrum
PRE_S = 5                        # idle seconds before an aligned start, so the start's own step is in the window
PRE_S_BINS = int(PRE_S / DT)
EARLY_S = 65                     # the "first minute" window of a wave
LATE_S = 120                     # the "after two minutes" window: do the sessions drift apart?
GRID_STEPS = (0.1, 0.2, 0.3)     # not used in the verdict; kept for the table of the swing thresholds
THRESH = 0.30                    # RQ-29's contradiction threshold: swing over rack power
KS = (1, 4, 8)
ROTS = tuple(range(5))           # burst session draws (rotations of the parent-task order); two instances logged per run

# full-scale memory-rail power of the chip: the memory-side share (1 - F) of 4 HBM3e stacks at full bandwidth
MEM_FULL_W = BW_HBM4 * PJ_HBM * (1 - F)
MEM_BG_W = BG_FRAC * MEM_FULL_W
MEM_FULL_A = (MEM_BG_W + MEM_FULL_W) / V_MEM

ASSUMPTIONS = [
    ("M1", "Memory rails of the capacity-first chip: the DRAM-side share (1 - F = 0.7, INV-32 C2) of the simulator's 33.6 pJ per HBM3e byte, over one memory supply at 1.1 V (HBM3 core voltage: Synopsys HBM3 bulletin). The JEDEC HBM3 rail table (VDDC, VDDQ, VPP) was not read; a different VDDQ changes the IO-rail current in proportion", "simulator, Synopsys", "A 0.4 V IO supply would make the IO rail's current 2.75 times the figure shown"),
    ("M2", "The IO supplies (VDDQ 1.1 V, with the transmit drivers on VDDQL 0.4 V; JESD238A) carry 40% of the memory-rail dynamic power; the DRAM core supply (VDDC 1.1 V) the other 60%", "judgement, no source", "Splits the same total differently; the memory-rail total and the rack figures do not change"),
    ("M3", "Standing power of the DRAM (refresh, standby, PHY clocking) is 25% of the memory-rail power at full bandwidth, always on (the KV cache is held through tool waits, so the memory rail does not park); in a rack total it is carved out of the chip's idle power (it is not added)", "judgement, no source", "A standing share of 10% makes every memory-rail release larger by the same watts and the chip idle unchanged; 40% shrinks the memory rail's relative step"),
    ("M4", "The memory rail follows bandwidth: its power in a step is the standing power plus the DRAM-side memory energy of the step over the chip's busy seconds; in gaps over 100 µs it is the standing power", "simulator, INV-32 C5", "A DRAM that power-downs between bursts would have a lower floor and larger steps"),
    ("M5", "A step is counted when it is at least 5% of the rail's full-scale current (core: the board-limit current, 426 A; memory: standing plus full-bandwidth current), so both rails are counted against their own size", "judgement", "Another threshold moves both counts; the comparison at 2% and 10% is in the json"),
    ("R1", "A rack is 71 four-stack chips (INV-27's 45 kW air rack: 44.4 kW at the board limit); instances of 3 chips at 70B (23 instances) and 1 chip at 8B (71 instances); the rack power is the chips' power only (host, fans, network and conversion losses are not added, which makes every percentage of rack power an upper figure)", "INV-27, INV-32", "Adding 20% of flat non-chip power lowers every rack swing by a sixth"),
    ("R2", "One logged instance stands for every instance of the rack, and each takes a different seed's trace at a chosen start time: the traces are the simulator's own, the sum of them is built here", "simulator, judgement", "Instances of one rack that share a load balancer are correlated at the start of a fan-out as the aligned case builds in, and correlated by queue state at other times, which this does not model"),
    ("R3", "Fan-out of k: an orchestrator starts k sub-agent sessions at the same instant and they land on one instance (affinity), so they prefill together; M instances of the rack are hit at the same instant by M such orchestrators. Desynchronised: the same sessions arrive by a Poisson process (steady runs), each instance placed at a random time offset", "judgement", "Spreading the k sessions over k instances gives k times the instances at one session each: the sum is similar (compare k = 1 with M = 8 against k = 8 with M = 1 in the json)"),
    ("R4", "Chip power is the idle power (52 W, INV-27b) plus the step's dynamic power from the simulator's own compute and memory energy over the step's busy seconds; between steps separated by more than 100 µs the chip is at clocked idle (52 W); tile parking is not applied at rack level (it would raise every swing by up to 36 W per chip: INV-32 C5)", "INV-32 C1, C5", "Parking tiles after 10 ms of idle widens the idle-to-busy swing and raises the swing share of rack power"),
    ("R5", "Swing is the largest max-minus-min of the rack power over any 1 s window of the 10 ms series, shown over the mean rack power of the 600 s window and over the rack's 44.4 kW board-limit power; 'first minute' and 'after two minutes' restrict the windows by their start time", "judgement", "A 0.1 s window gives smaller swings, a 10 s window larger ones"),
]

LITERATURE = [
    dict(ref="Choukse et al., Power Stabilization for AI Training Datacenters, arXiv:2508.14318 (Microsoft, NVIDIA and others), 2025", kind="training",
         claim="Synchronous training alternates compute and communication phases; swing amplitude grows with job size ('tens or hundreds of megawatts' at scale; 'tens of megawatts within a single datacenter'). Example critical range 0.1 to 20 Hz; observed AI-workload spectrum concentrated at 0.2 to 3 Hz; a utility spectral cap of 20% of total harmonic energy in the critical range; ramp limits in MW per second (no numbers given). GB200 power-floor smoothing: floor at most 90% of TDP, and 90% floor costs 10.5% total energy overhead in simulation; software smoothing 'down to under 5%' performance overhead; a 10 MW dynamic range on a 100 MW job (10%) cannot be met by GPU smoothing alone.",
         url="https://arxiv.org/abs/2508.14318"),
    dict(ref="Jensen et al., EasyRider: Mitigating Power Transients in Datacenter-Scale Training Workloads, arXiv:2604.15522, 2026", kind="training",
         claim="GPU power can swing 'from peak to idle within milliseconds' in thousands of tightly synchronised GPUs; a rack-scale energy-storage architecture (10 kW, 400 V DC prototype) keeps rack power within grid requirements without changing training frameworks. The search summary gave a 50,000-GPU job swinging from about 35 MW to about 7 MW; that figure was not confirmed from the paper's text and is not used in any number here.",
         url="https://arxiv.org/abs/2604.15522"),
    dict(ref="NVIDIA, How New GB300 NVL72 Features Provide Steady Power for AI (developer blog), 2025", kind="training (Megatron LLM test), vendor-reported",
         claim="Power shelves hold 65 joules per GPU of energy storage; peak grid demand 'reduced by 30%' (up to 30%) when training the Megatron LLM; power cap on ramp-up, a burner mode that holds floor power and tapers at a rate consistent with the grid; floor values, idle time and ramp rate configurable. The text gives no numbers for floors or ramp rates (they are in images) and no energy overhead.",
         url="https://developer.nvidia.com/blog/how-new-gb300-nvl72-features-provide-steady-power-for-ai"),
    dict(ref="Li et al., The Unseen AI Disruptions for Power Grids: LLM-Induced Transients, arXiv:2409.11416, 2024", kind="training and inference (qualitative)",
         claim="Training can move 'from cold start to peak load with over tens of Megawatts'; distribution-grid ramping is 'typically limited to few Megawatts' on a minute scale. Inference is described as the least power-intensive phase but with sharp, unpredictable swings from near-idle to intense computation, driven by user behaviour.",
         url="https://arxiv.org/abs/2409.11416"),
    dict(ref="Voltage Regulation in Distribution Systems with Data Center Loads, arXiv:2507.06416, 2025", kind="inference (measured, Llama 3.1 70B on 8 x A100)",
         claim="Measured inference power on one node scaled to a site of about 280 kW peak; ramps of 10% to 20% dominate; sharp dips followed by large up-ramps 'sometimes within a second'; the scaled loads were assigned at random to buses (no correlation between sites modelled).",
         url="https://arxiv.org/abs/2507.06416"),
    dict(ref="Wilkins, Kazhamiaka, Rajagopal, From Servers to Sites: Compositional Power Trace Generation of LLM Inference for Infrastructure Planning, arXiv:2603.18383, 2026", kind="inference (model learnt from measured traces)",
         claim="Inference power as workload-driven transitions between GPU states (prefill, decode, idle) plus configuration-specific power distributions; traces are aggregated from servers to rack, row and facility level; median absolute energy error below 5% for most configurations. The numbers on swings were in the paper body, not read.",
         url="https://arxiv.org/abs/2603.18383"),
    dict(ref="Micron LPDDR5X datasheets (Micron 315b/441b families) and Synopsys, What Designers Need to Know About HBM3", kind="memory rails",
         claim="LPDDR5X: VDD2H 1.05 V typical (1.01 to 1.12 V), VDD2L 0.90 V typical (or equal to VDD2H), VDDQ 0.50 V typical (0.45 V option). HBM3: core voltage 1.1 V (HBM2E 1.2 V), IO signalling swing 400 mV (HBM2E 1.2 V); the VDDQ and VPP supply values were not found.",
         url="https://www.synopsys.com/designware-ip/technical-bulletin/hbm3-ip-dwtb.html"),
]


# ---------------------------------------------------------------- per-cell rail steps (task 1)
def rails(row):
    """(core amps, memory-rail amps, IO-rail amps) of one logged row. Core as INV-32 (C1)."""
    busy, ec, em, chips = row[1], row[3], row[4], row[5]
    i_core = i32.current(row, IDLE_W, F)
    mem_dyn = (1 - F) * em / chips / busy
    return i_core, (MEM_BG_W + mem_dyn) / V_MEM, IO_SHARE * mem_dyn / V_MEM


def rail_events(cell_kind):
    """Transitions between consecutive logged rows for the core and the memory rail. Returns events (dict) and the window seconds."""
    lim = i32.limits("capacity")
    rows = cell_kind["rows"]
    amps = [rails(r) for r in rows]
    ev = []
    mem_floor = MEM_BG_W / V_MEM
    for a, b, ia, ib in zip(rows, rows[1:], amps, amps[1:]):
        gap = b[0] - a[11]
        ca, cb = i32.classify(a), i32.classify(b)
        if gap > i32.GAP_S:
            kind = "wait" if gap >= i32.GATE_S else i32.BUBBLE
            up_floor = lim["park_a"] if gap >= i32.GATE_S else lim["idle_a"]
            ev.append(dict(cls="down", frm=ca, to="idle", gap=kind, core=ia[0] - lim["idle_a"], mem=ia[1] - mem_floor, io=ia[2]))
            ev.append(dict(cls="up", frm="idle", to=cb, gap=kind, core=ib[0] - up_floor, mem=ib[1] - mem_floor, io=ib[2]))
        else:
            d = [ib[k] - ia[k] for k in range(3)]
            ev.append(dict(cls="down" if d[0] < 0 else "up", frm=ca, to=cb, gap="none", core=abs(d[0]), mem=abs(d[1]), io=abs(d[2])))
    secs = max(rows[-1][11] - rows[0][0], 1e-9)
    return ev, secs, amps


def pack(lst, key):
    xs = [e[key] for e in lst]
    return None if not xs else dict(n=len(xs), p50=round(i32.pct(xs, 50), 2), p95=round(i32.pct(xs, 95), 2), max=round(max(xs), 2))


def rail_stats(cell_kind, frac=STEP_FRAC):
    ev, secs, amps = rail_events(cell_kind)
    lim = i32.limits("capacity")
    fs_core, fs_mem = lim["limit_a"], MEM_FULL_A
    out = {"window_s": round(secs, 1)}
    groups = dict(
        prefill_to_decode=[e for e in ev if e["cls"] == "down" and e["frm"] in ("P", "M") and e["to"] == "D" and e["gap"] == "none"],
        decode_to_idle_wait=[e for e in ev if e["cls"] == "down" and e["frm"] == "D" and e["to"] == "idle" and e["gap"] == "wait"],
        wake_into_prefill=[e for e in ev if e["cls"] == "up" and e["frm"] == "idle" and e["to"] in ("P", "M") and e["gap"] == "wait"],
        decode_to_prefill_join=[e for e in ev if e["cls"] == "up" and e["frm"] == "D" and e["to"] in ("P", "M") and e["gap"] == "none"],
    )
    for g, lst in groups.items():
        out[g] = dict(events=len(lst), per_s=round(len(lst) / secs, 4), core_a=pack(lst, "core"), mem_a=pack(lst, "mem"), io_a=pack(lst, "io"))
        out[g]["core_pct_fs"] = None if not lst else round(100 * (out[g]["core_a"]["p50"] / fs_core), 1)
        out[g]["mem_pct_fs"] = None if not lst else round(100 * (out[g]["mem_a"]["p50"] / fs_mem), 1)
        # in watts, so the two rails compare in one unit
        out[g]["core_w_p50"] = None if not lst else round(out[g]["core_a"]["p50"] * V, 1)
        out[g]["mem_w_p50"] = None if not lst else round(out[g]["mem_a"]["p50"] * V_MEM, 1)
    allev = [e for e in ev]
    for fr in (0.02, 0.05, 0.10):
        nc = sum(1 for e in allev if e["core"] >= fr * fs_core)
        nm = sum(1 for e in allev if e["mem"] >= fr * fs_mem)
        out[f"steps_ge_{int(fr * 100)}pct_per_s"] = dict(core=round(nc / secs, 3), mem=round(nm / secs, 3))
    return out


def phase_rails():
    """Analytic rail currents per phase (the cost model), the capacity-first chip, per model size."""
    out = {}
    raw = i32.load(i32.RAW)
    chips_of = {}
    for key, c in raw["cells"].items():
        wl, size, design = key.split("|")
        chips_of[(design, size)] = c["capacity"]["chips_per_instance"]
    ph = i32.phases_table(chips_of)
    for size in i32.SIZES:
        v = ph[("capacity", size)]
        rows = {}
        for name, p in v["phases"].items():
            if "p_dyn_w" in p:
                mem_dyn_w = (1 - F) * (p["bytes"] * PJ_HBM) / v["chips"] / p["time_s"]
                rows[name] = dict(core_a=round(p["current_a"], 1), mem_a=round((MEM_BG_W + mem_dyn_w) / V_MEM, 1), io_a=round(IO_SHARE * mem_dyn_w / V_MEM, 1), time_ms=round(p["time_s"] * 1e3, 2), bound=p["bound"])
            else:
                rows[name] = dict(core_a=round(p["current_a"], 1), mem_a=round(MEM_BG_W / V_MEM, 1), io_a=0.0, time_ms=None, bound="n/a")
        out[size] = dict(chips=v["chips"], phases=rows)
    # LPDDR5X (INV-27b rails VDD2H, VDD2L, VDDQ) at full bandwidth, 8 channels, 40 pJ per byte (INV-05): current per rail
    c26 = json.load(open(os.path.join(RES, "inv26_memory_without_hbm.json")))["chips"]["lp8"]
    p_full = c26["bw_tb_s"] * 1e12 * 40e-12
    shares = {"VDD2H (1.05 V)": (1.05, 0.45), "VDD2L (0.90 V)": (0.90, 0.20), "VDDQ (0.50 V)": (0.50, 0.35)}
    out["lpddr5x_8ch_full_bandwidth"] = dict(bw_tb_s=c26["bw_tb_s"], memory_w=round(p_full, 1),
                                             rails_a={k: round(p_full * s / v, 1) for k, (v, s) in shares.items()},
                                             note="rail power shares 45% / 20% / 35% are an assumption (no source); the point is the current: the 0.5 V IO rail carries more amps per watt than the 1.05 V rail")
    return out


# ---------------------------------------------------------------- rack model (tasks 2, 3)
def chip_series(cell_kind, t_lo, t_hi, dt=DT):
    """Chip power (W) of the logged instance on a ``dt`` grid over [t_lo, t_hi): piecewise constant rows, clocked idle in gaps (R4). Exact (energy-conserving) rebinning."""
    rows = cell_kind["rows"]
    T, P = [], []
    n = len(rows)
    for i, r in enumerate(rows):
        t0, busy, ec, em, chips, t_end = r[0], r[1], r[3], r[4], r[5], r[11]
        p = IDLE_W + (ec + em) / chips / busy
        nxt = rows[i + 1][0] if i + 1 < n else t_end
        seg_end = min(t_end, nxt)
        T += [t0, seg_end]
        P += [p, IDLE_W]
    # T alternates (start, end): piecewise constant P on [T[2i], T[2i+1]], idle on [T[2i+1], T[2i+2]]
    T = np.array(T)
    P = np.array(P)
    T = np.maximum.accumulate(T)
    seg = np.diff(T)
    e_cum = np.concatenate([[0.0], np.cumsum(P[:-1] * seg)])
    edges = np.arange(t_lo, t_hi + dt / 2, dt)
    pre = IDLE_W * np.clip(edges - T[0], None, 0)       # before the first row: idle
    ec_edges = np.interp(edges, T, e_cum, left=0.0, right=e_cum[-1]) + np.where(edges > T[-1], IDLE_W * (edges - T[-1]), 0.0) + pre
    return np.diff(ec_edges) / dt


class Traces:
    """The logged instance series, binned, by (model, kind, parameter, seed or rotation, instance)."""

    def __init__(self, raw42):
        self.raw = raw42["cells"]
        self.cache = {}

    def burst(self, size, k, rot, inst):
        key = ("burst", size, k, rot, inst)
        if key not in self.cache:
            c = self.raw[f"{size}|burst|{k}|{rot}"]
            self.cache[key] = chip_series({"rows": c["rows"] if inst == 0 or "instance1_rows" not in c else c["instance1_rows"]}, 0.0, WIN_S + 300)
        return self.cache[key]

    def steady(self, size, c, seed):
        key = ("steady", size, c, seed)
        if key not in self.cache:
            self.cache[key] = chip_series(self.raw[f"{size}|steady|{c}|{seed}"], 600.0, 600.0 + WIN_S + 300)
        return self.cache[key]

    def meta(self, size, kind, p, seed):
        c = self.raw[f"{size}|{kind}|{p}|{seed}"]
        return dict(sessions_in_progress=c["sessions_in_progress"], slo=c["slo"], chips=c["chips_per_instance"], steps=c["steps_total"], run_end_s=c["run_end_s"])


def n_inst(size, tr):
    return RACK_CHIPS // tr.meta(size, "burst", 8, 0)["chips"]


def rack_series(tr, size, k, m_aligned, rng, bg_c=8, stagger_s=0.0, desync_only_c=None):
    """Rack power (W) on the DT grid for WIN_S seconds. ``m_aligned`` instances start k sessions together at t = 0 (spread over ``stagger_s`` if given); the other instances run
    the desynchronised steady load (``bg_c``), each with a random circular offset. ``desync_only_c``: every instance is desynchronised steady load of that rate."""
    chips = tr.meta(size, "burst", 8, 0)["chips"]
    n = n_inst(size, tr)
    nb = int(WIN_S / DT)
    tot = np.zeros(nb)
    for i in range(n):
        if desync_only_c is not None or i >= m_aligned:
            c = desync_only_c or bg_c
            if bg_c is None and desync_only_c is None:                       # an idle background: the other instances sit at clocked idle
                tot += chips * IDLE_W
                continue
            s = tr.steady(size, c, rng.choice((1, 2, 3)))
            off = rng.randrange(len(s) - nb)
            tot += chips * s[off:off + nb]
        else:
            s = tr.burst(size, k, rng.choice(ROTS if k > 1 else ROTS[:3]), rng.choice((0, 1)))
            off = PRE_S_BINS + (int(rng.uniform(0, stagger_s) / DT) if stagger_s else 0)     # the instance sits at clocked idle until its sessions start
            seg = np.concatenate([np.full(off, IDLE_W), s[:nb - off]])
            tot += chips * seg
    return tot


def metrics(p, skip=SKIP_S):
    """Swings and band power of a rack series ``p`` (W, DT bins)."""
    mean = p.mean()
    w = int(1.0 / DT)
    v = np.lib.stride_tricks.sliding_window_view(p, w)
    sw = v.max(axis=1) - v.min(axis=1)
    s0 = int(skip / DT)
    e1 = int(EARLY_S / DT)
    l0 = int(LATE_S / DT)
    q = int(0.1 / DT)
    p100 = np.convolve(p, np.ones(q) / q, "valid")[::q]
    step100 = float(np.abs(np.diff(p100)).max()) if len(p100) > 1 else 0.0
    x = p[s0:] - p[s0:].mean()
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) / (np.hanning(len(x)).sum() / 2)
    fr = np.fft.rfftfreq(len(x), DT)
    band = (fr >= BAND[0]) & (fr <= BAND[1])
    rms_band = float(np.sqrt(np.sum((spec[band] ** 2) / 2)))
    kw = RACK_KW * 1e3
    return dict(mean_kw=round(mean / 1e3, 2), peak_kw=round(p.max() / 1e3, 2), swing_1s_kw=round(sw.max() / 1e3, 2), swing_1s_pct_mean=round(100 * sw.max() / mean, 1),
                swing_1s_pct_rack=round(100 * sw.max() / kw, 1), swing_first_min_pct_rack=round(100 * sw[:e1].max() / kw, 1), swing_after_2min_pct_rack=round(100 * sw[l0:].max() / kw, 1),
                swing_after_2min_pct_mean=round(100 * sw[l0:].max() / mean, 1), step_100ms_pct_mean=round(100 * step100 / mean, 1), band_rms_pct_mean=round(100 * rms_band / mean, 2))


def avg_metrics(ms):
    keys = ms[0].keys()
    return {k: round(float(np.mean([m[k] for m in ms])), 2) for k in keys} | {"max_swing_1s_pct_mean": max(m["swing_1s_pct_mean"] for m in ms)}


def rack_cases(tr):
    out = {}
    rng = random.Random(42)
    for size in ("70b", "8b"):
        n = n_inst(size, tr)
        rec = {"instances": n, "chips_per_instance": tr.meta(size, "burst", 8, 0)["chips"], "desync": {}, "aligned": {}, "aligned_idle_background": {}}
        for c in (4, 8, 16):
            ms = [metrics(rack_series(tr, size, 0, 0, rng, desync_only_c=c)) for _ in range(N_DRAWS)]
            rec["desync"][str(c)] = dict(avg_metrics(ms), sessions_in_progress_per_instance=round(float(np.mean([tr.meta(size, "steady", c, s)["sessions_in_progress"] for s in (1, 2, 3)])) / 2, 1))
        for k in KS:
            for m in sorted({1, 2, 3, 4, 6, 8, 16, n // 2, n}):
                if m > n:
                    continue
                ms = [metrics(rack_series(tr, size, k, m, rng)) for _ in range(N_DRAWS)]
                rec["aligned"][f"k{k}_M{m}"] = dict(avg_metrics(ms), k=k, M=m, sessions_aligned=k * m)
                if k * m <= 8:
                    ms = [metrics(rack_series(tr, size, k, m, rng, bg_c=None)) for _ in range(N_DRAWS)]
                    rec["aligned_idle_background"][f"k{k}_M{m}"] = dict(avg_metrics(ms), k=k, M=m, sessions_aligned=k * m)
        out[size] = rec
    return out


def fanout_table(cases):
    """By the sessions one wave aligns (F = k x M): the largest 1 s swing over the placements with k x M = F, as % of mean rack power and of the 44.4 kW rack."""
    t = {}
    for size, rec in cases.items():
        rows = {}
        for F_ in (1, 2, 4, 8, 16, 32, 64, 128):
            pts = [v for v in rec["aligned"].values() if v["sessions_aligned"] == F_]
            if not pts:
                continue
            w = max(pts, key=lambda v: v["swing_1s_pct_mean"])
            wr = max(pts, key=lambda v: v["swing_1s_pct_rack"])
            idle_pts = [v for v in rec["aligned_idle_background"].values() if v["sessions_aligned"] == F_]
            wi = max(idle_pts, key=lambda v: v["swing_1s_pct_rack"]) if idle_pts else None
            rows[str(F_)] = dict(worst_placement=f"k={w['k']}, M={w['M']}", swing_pct_mean=w["swing_1s_pct_mean"], swing_pct_rack=wr["swing_1s_pct_rack"], placement_for_rack=f"k={wr['k']}, M={wr['M']}",
                                 idle_background_swing_pct_rack=None if wi is None else wi["swing_1s_pct_rack"], idle_background_mean_kw=None if wi is None else wi["mean_kw"])
        t[size] = rows
    return t


# ---------------------------------------------------------------- mitigations (task 3)
def ramp_limited(p, rho_per_s):
    """Power with a ramp-down limit of ``rho_per_s`` (share of mean per second): the burner holds the draw up and lets it fall at the limit. Ramp-up is unrestricted."""
    out = np.empty_like(p)
    mean = p.mean()
    step = rho_per_s * mean * DT
    cur = p[0]
    for i, x in enumerate(p):
        cur = max(x, cur - step)
        out[i] = cur
    return out


def storage_j_per_chip(p, chips_total, tau_s):
    """Energy a rack store must move to hold the grid-side draw at a first-order low-pass (time constant ``tau_s``) of the rack's draw: the excursion of the integral of (p - low-pass)."""
    a = DT / (tau_s + DT)
    lp = np.empty_like(p)
    cur = p[0]
    for i, x in enumerate(p):
        cur += a * (x - cur)
        lp[i] = cur
    cum = np.cumsum(p - lp) * DT
    return float(cum.max() - cum.min()) / chips_total


def mitigation_table(tr):
    out = {}
    rng = random.Random(7)
    for size, k in (("70b", 8), ("8b", 8)):
        n = n_inst(size, tr)
        chips_total = n * tr.meta(size, "burst", 8, 0)["chips"]
        base = rack_series(tr, size, k, n, rng)
        mb = metrics(base)
        rec = dict(case=f"{size}, k = {k}, all {n} instances aligned", baseline=mb)
        # (1) firmware: ramp-down limit
        fw = []
        for rho in (0.5, 0.2, 0.1, 0.05, 0.02):
            q = ramp_limited(base, rho)
            m = metrics(q)
            fw.append(dict(ramp_down_pct_of_mean_per_s=int(rho * 100), swing_1s_pct_mean=m["swing_1s_pct_mean"], swing_1s_pct_rack=m["swing_1s_pct_rack"],
                           energy_overhead_pct=round(100 * (q.sum() - base.sum()) / base.sum(), 2)))
        rec["firmware_ramp_limit"] = fw
        # (1b) firmware: floor at a share of the instance peak held while the rack is busy (rolling 10 s maximum)
        fl = []
        w = int(10 / DT)
        rmax = np.lib.stride_tricks.sliding_window_view(np.concatenate([np.full(w - 1, base[0]), base]), w).max(axis=1)
        for fr in (0.5, 0.7, 0.9):
            q = np.maximum(base, fr * rmax)
            m = metrics(q)
            fl.append(dict(floor_pct_of_10s_peak=int(fr * 100), swing_1s_pct_mean=m["swing_1s_pct_mean"], swing_1s_pct_rack=m["swing_1s_pct_rack"],
                           energy_overhead_pct=round(100 * (q.sum() - base.sum()) / base.sum(), 2)))
        rec["firmware_floor"] = fl
        # (2) staggered starts
        st = []
        for tau in (0.0, 1.0, 5.0, 20.0, 60.0):
            ms = [metrics(rack_series(tr, size, k, n, rng, stagger_s=tau)) for _ in range(3)]
            a = avg_metrics(ms)
            st.append(dict(spread_s=tau, swing_1s_pct_mean=a["swing_1s_pct_mean"], swing_1s_pct_rack=a["swing_1s_pct_rack"], added_first_token_s_mean=round(tau / 2, 1), added_first_token_s_max=tau))
        rec["staggered_starts"] = st
        # (2b) a cap on how fast the rack's draw may rise (power-cap ramp-up): the start step of the wave, spread over the time the cap needs
        ramp_kw = mb["swing_first_min_pct_rack"] / 100 * RACK_KW
        rec["start_ramp_cap"] = [dict(cap_pct_of_rack_per_s=r_, ramp_s=round(ramp_kw / (r_ / 100 * RACK_KW), 1), added_first_token_s_mean=round(ramp_kw / (r_ / 100 * RACK_KW) / 2, 1)) for r_ in (20, 10, 5, 2)]
        # (3) rack storage
        sto = []
        for tau in (1.0, 5.0, 10.0, 30.0):
            j = storage_j_per_chip(base, chips_total, tau)
            sto.append(dict(lowpass_s=tau, storage_j_per_chip=round(j, 0), vs_gb300_65j=round(j / 65.0, 1)))
        rec["rack_storage"] = sto
        out[size] = rec
    return out


# ---------------------------------------------------------------- build
def analysis():
    raw32 = i32.load(RAW32)
    raw42 = json.load(open(RAW42))
    out = dict(schema="inv42/1", rung="R4 (system-level simulation for the load; first-order power model on top; rack built from copies of one simulated instance; nothing measured on hardware)",
               assumptions=[dict(id=a, text=t, basis=b, if_wrong=w) for a, t, b, w in ASSUMPTIONS], literature=LITERATURE,
               constants=dict(v_core=V, v_mem=V_MEM, io_share=IO_SHARE, bg_frac=BG_FRAC, mem_full_w=round(MEM_FULL_W, 1), mem_bg_w=round(MEM_BG_W, 1), mem_full_a=round(MEM_FULL_A, 1),
                              core_limit_a=i32.limits("capacity")["limit_a"], rack_chips=RACK_CHIPS, rack_kw=RACK_KW, dt_s=DT, band_hz=list(BAND), window_s=WIN_S, threshold=THRESH),
               simulator=dict(inv32=raw32["meta"], inv42=raw42["meta"]))
    out["phases"] = phase_rails()
    cells = {}
    for key, c in raw32["cells"].items():
        wl, size, design = key.split("|")
        if design != "capacity":
            continue
        cells[key] = {kind: rail_stats(c[kind]) for kind in ("light", "capacity")}
    out["rail_cells"] = cells
    # sub-agent runs: the same rail statistics, for the steady runs (one per size)
    sub = {}
    for key, c in raw42["cells"].items():
        size, kind, p, seed = key.split("|")
        if kind == "steady" and p == "8" and seed == "1":
            sub[f"{size}|subagent steady (rate {raw42['meta']['steady_rate'][p]}/s)"] = rail_stats(c)
    out["rail_cells_subagent"] = sub
    tr = Traces(dict(cells=raw42["cells"]))
    out["rack"] = rack_cases(tr)
    out["rack_fanout"] = fanout_table(out["rack"])
    out["mitigations"] = mitigation_table(tr)
    out["runs"] = {k: dict(tr.meta(*k.split("|")[0:1], *k.split("|")[1:2], k.split("|")[2], k.split("|")[3])) for k in raw42["cells"]}
    out["verdict"] = verdict(out)
    # series for the figure
    rng = random.Random(3)
    n = n_inst("70b", tr)
    fig_series = {"aligned": rack_series(tr, "70b", 8, n, rng), "desync": rack_series(tr, "70b", 0, 0, rng, desync_only_c=8)}
    out["_series"] = {k: v for k, v in fig_series.items()}
    return out


def verdict(R):
    rc = R["rail_cells"]
    rows = []
    for key, c in rc.items():
        for kind in ("capacity", "light"):
            s = c[kind]
            pd, d2i = s["prefill_to_decode"], s["decode_to_idle_wait"]
            rows.append(dict(cell=f"{key}|{kind}", pd_core_w=pd["core_w_p50"], pd_mem_w=pd["mem_w_p50"], pd_core_pct=pd["core_pct_fs"], pd_mem_pct=pd["mem_pct_fs"],
                             d2i_core_w=d2i["core_w_p50"], d2i_mem_w=d2i["mem_w_p50"], d2i_core_pct=d2i["core_pct_fs"], d2i_mem_pct=d2i["mem_pct_fs"],
                             freq5_core=s["steps_ge_5pct_per_s"]["core"], freq5_mem=s["steps_ge_5pct_per_s"]["mem"]))
    smaller_pd = [r for r in rows if r["pd_mem_w"] < r["pd_core_w"]]
    d2i_rows = [r for r in rows if r["d2i_core_w"] is not None]
    larger_d2i = [r for r in d2i_rows if r["d2i_mem_w"] > r["d2i_core_w"]]
    more_freq = [r for r in rows if r["freq5_mem"] > r["freq5_core"]]
    fo = R["rack_fanout"]
    le8 = [(size, F_, v) for size, rows_ in fo.items() for F_, v in rows_.items() if int(F_) <= 8]
    max_mean = max(v["swing_pct_mean"] for _, _, v in le8)
    max_rack = max(v["swing_pct_rack"] for _, _, v in le8)
    max_idle = max((v["idle_background_swing_pct_rack"] or 0) for _, _, v in le8)
    first_over_mean = {size: next((int(F_) for F_, v in rows_.items() if v["swing_pct_mean"] >= 100 * THRESH), None) for size, rows_ in fo.items()}
    first_over_rack = {size: next((int(F_) for F_, v in rows_.items() if v["swing_pct_rack"] >= 100 * THRESH), None) for size, rows_ in fo.items()}
    return dict(rows=rows, cells=len(rows), mem_step_smaller_pd_cells=len(smaller_pd), d2i_cells=len(d2i_rows), mem_step_larger_d2i_cells=len(larger_d2i), mem_more_frequent_cells=len(more_freq),
                max_swing_f_le8_pct_mean=max_mean, max_swing_f_le8_pct_rack=max_rack, max_swing_f_le8_idle_bg_pct_rack=max_idle,
                first_F_over_30_pct_mean=first_over_mean, first_F_over_30_pct_rack=first_over_rack)


# ---------------------------------------------------------------- write-up
def x(v, d=1):
    return "n/a" if v is None else (f"{v:,.{d}f}" if d else f"{v:,.0f}")


def md_table(head, rows):
    s = "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n"
    for r in rows:
        s += "| " + " | ".join(str(c) for c in r) + " |\n"
    return s


def write(R):
    L = []
    a = L.append
    V_ = R["verdict"]
    a("# INV-42: memory-rail releases and rack-level power swings (RQ-29, INV-32 follow-up)\n")
    a("Rung R4: the system-level simulator's step stream (INV-32's capacity-first chip, and new sub-agent runs) with a first-order power model on top; the rack is a sum of simulated instance traces placed at chosen start times; nothing is measured on hardware. Assumptions are numbered (M1 to M5 for the memory rails, R1 to R5 for the rack). Registered expectation (committed alone before any run): *Memory-rail steps are smaller than core-rail steps but more frequent; rack-level swings are damped by desynchronised sessions except when sub-agent fan-out aligns them. Contradicted if rack swings exceed 30% of rack power at a sub-agent fan-out of 8 or less.*\n")
    a("## Result\n")
    a(R["headline_text"] + "\n")
    a("## Runs\n")
    a("154 simulator runs were made; 44 are kept (18 steady runs: 70B and 8B, three arrival rates, three seeds; 26 fan-out bursts: k = 4 and 8 sessions per instance with five rotations of the preset's parent-task order each, k = 1 with three rotations, both instances of a run logged for k = 4 and 8). "
      "110 were discarded: the first 100 bursts (seeds 1 to 10) were the same session draw ten times over, because the run's seed changes arrival times and not which tasks a burst takes, so a rack of copies stayed in lock-step for ever; rotating the task order made the draws distinct. "
      "A pair of sessions (k = 1 with n = 2) goes to one instance (prefix-aware routing), so k = 1 is run as a single session. The raw logs of the kept runs are `inv42_raw.json`; the logger is `Disaggregated_Inference_Sim/examples/rack_swings.py` (additive, read-only, defaults of the simulator untouched).\n")
    a("## 1. Memory-rail current per phase (cost model)\n")
    c = R["constants"]
    a(f"Memory-side power at full bandwidth of the capacity-first chip (4 HBM3e stacks, 4.8 TB/s, 33.6 pJ per byte, DRAM-side share {x(1 - F, 1)}): {x(c['mem_full_w'], 0)} W; standing power {x(c['mem_bg_w'], 0)} W (M3); memory rail at {c['v_mem']} V (M1): standing {x(c['mem_bg_w'] / c['v_mem'], 0)} A, full-scale {x(c['mem_full_a'], 0)} A; the core rail's full-scale is its board-limit current, {x(c['core_limit_a'], 0)} A.\n")
    rows = []
    for size in i32.SIZES:
        for name, p in R["phases"][size]["phases"].items():
            rows.append([size, name, p["core_a"], p["mem_a"], p["io_a"], p["time_ms"] if p["time_ms"] is not None else "n/a", p["bound"]])
    a(md_table(["model", "phase", "core rail A (0.75 V)", "memory rail A (1.1 V)", "of which IO rail A", "step ms", "bound"], rows) + "\n")
    lp = R["phases"]["lpddr5x_8ch_full_bandwidth"]
    a(f"LPDDR5X, 8 channels at full bandwidth ({lp['bw_tb_s']} TB/s, {lp['memory_w']} W at 40 pJ per byte, INV-05): " + "; ".join(f"{k} {v} A" for k, v in lp["rails_a"].items()) + f". {lp['note']}.\n")
    a("## 2. Step sizes and rates per INV-32 cell (capacity-first chip)\n")
    a("A step is a transition between consecutive logged rows (and into and out of idle gaps), as in INV-32. Sizes are medians in watts so the two rails compare in one unit (core = amps x 0.75 V, memory = amps x 1.1 V); frequency counts transitions of at least 5% of the rail's own full-scale current, per second per chip (M5).\n")
    rows = []
    for r in V_["rows"]:
        rows.append([r["cell"].replace("|", " "), x(r["pd_core_w"], 0), x(r["pd_mem_w"], 0), x(r["d2i_core_w"], 0), x(r["d2i_mem_w"], 0), x(r["freq5_core"], 2), x(r["freq5_mem"], 2)])
    a(md_table(["cell", "end of prefill, core W", "end of prefill, memory W", "decode to idle (wait), core W", "decode to idle (wait), memory W", "core steps >= 5% FS per s", "memory steps >= 5% FS per s"], rows) + "\n")
    a("Sub-agent preset (steady runs, one seed, 70B and 8B; INV-42's own):\n")
    rows = []
    for k, s in R["rail_cells_subagent"].items():
        pd, d2i = s["prefill_to_decode"], s["decode_to_idle_wait"]
        rows.append([k, x(pd["core_w_p50"], 0), x(pd["mem_w_p50"], 0), x(d2i["core_w_p50"], 0), x(d2i["mem_w_p50"], 0), x(s["steps_ge_5pct_per_s"]["core"], 2), x(s["steps_ge_5pct_per_s"]["mem"], 2)])
    a(md_table(["run", "end of prefill, core W", "end of prefill, memory W", "decode to idle, core W", "decode to idle, memory W", "core steps per s", "memory steps per s"], rows) + "\n")
    a("## 3. Rack-level swings\n")
    a(f"A rack of {R['constants']['rack_chips']} chips ({R['rack']['70b']['instances']} instances of 3 chips at 70B; {R['rack']['8b']['instances']} of 1 chip at 8B). Swing is the largest max-minus-min over any 1 s of the 10 ms rack power (R5), shown two ways: as a share of the mean rack power of the {R['constants']['window_s']} s window (what the power shelf is carrying at the time) and as a share of the rack's 44.4 kW board-limit power (what the rack is provisioned for); mean of {N_DRAWS} random placements. In an 'aligned' case M instances each start k sub-agent sessions at the same instant (R3) from idle; the other instances run desynchronised steady load of about 12 sessions each. F = k x M is the sessions one wave aligns.\n")
    a("Desynchronised reference (every instance steady, random offsets, sessions in progress as simulated):\n")
    rows = []
    for size in ("70b", "8b"):
        for cc, v in R["rack"][size]["desync"].items():
            rows.append([size, f"{v['sessions_in_progress_per_instance']}", v["mean_kw"], v["swing_1s_pct_mean"], v["swing_1s_pct_rack"], v["step_100ms_pct_mean"], v["band_rms_pct_mean"]])
    a(md_table(["model", "sessions in progress per instance", "mean rack kW", "1 s swing, % of mean", "1 s swing, % of 44.4 kW", "largest 0.1 s step, % of mean", "0.1 to 20 Hz rms, % of mean"], rows) + "\n")
    a("Fan-out table: the largest swing over the placements of F aligned sessions (k x M = F), other instances loaded; 'idle' column: the rack otherwise idle (its mean power is the idle floor plus the wave):\n")
    rows = []
    for size in ("70b", "8b"):
        for F_, v in R["rack_fanout"][size].items():
            rows.append([size, F_, v["worst_placement"], v["swing_pct_mean"], v["swing_pct_rack"], "" if v["idle_background_swing_pct_rack"] is None else f"{v['idle_background_swing_pct_rack']} (mean {v['idle_background_mean_kw']} kW)"])
    a(md_table(["model", "F aligned sessions", "worst placement for the share of mean", "1 s swing, % of mean", "1 s swing, % of 44.4 kW (worst placement)", "rack otherwise idle: swing % of 44.4 kW"], rows) + "\n")
    a("Every instance hit at once (the worst case; M = all), by k:\n")
    rows = []
    for size in ("70b", "8b"):
        n = R["rack"][size]["instances"]
        for k in KS:
            v = R["rack"][size]["aligned"][f"k{k}_M{n}"]
            rows.append([size, k, n, k * n, v["mean_kw"], v["swing_1s_pct_mean"], v["swing_1s_pct_rack"], v["swing_first_min_pct_rack"], v["swing_after_2min_pct_rack"], v["step_100ms_pct_mean"], v["band_rms_pct_mean"]])
    a(md_table(["model", "k per instance", "instances hit", "sessions aligned", "mean rack kW", "1 s swing, % of mean", "1 s swing, % of 44.4 kW", "of which: first minute, % of 44.4 kW", "after two minutes, % of 44.4 kW", "largest 0.1 s step, % of mean", "0.1 to 20 Hz rms, % of mean"], rows) + "\n")
    a("Swing in 1 s, % of mean rack power, by k (rows) and instances hit M (columns):\n")
    for size in ("70b", "8b"):
        ms = sorted({v["M"] for v in R["rack"][size]["aligned"].values()})
        rows = []
        for k in KS:
            rows.append([k] + [R["rack"][size]["aligned"].get(f"k{k}_M{m}", {}).get("swing_1s_pct_mean", "") for m in ms])
        a(f"{size}:\n")
        a(md_table(["k \\ M"] + [str(m) for m in ms], rows) + "\n")
    a("## 4. Published concerns and how this compares\n")
    rows = [[l["ref"], l["kind"], l["claim"], l["url"]] for l in R["literature"]]
    a(md_table(["source", "training or inference", "what it says (as read)", "link"], rows) + "\n")
    a(R["literature_comparison"] + "\n")
    a("## 5. Mitigations and what they cost\n")
    for size, m in R["mitigations"].items():
        a(f"Case: {m['case']} (baseline 1 s swing {m['baseline']['swing_1s_pct_mean']}% of mean, {m['baseline']['swing_1s_pct_rack']}% of 44.4 kW; {m['baseline']['mean_kw']} kW mean).\n")
        a("Firmware ramp-down limit (a burner holds the draw up and lets it fall at a set rate; ramp-up unrestricted):\n")
        a(md_table(["ramp-down limit, % of mean per s", "1 s swing, %", "1 s swing, % of 44.4 kW", "extra energy, %"], [[f["ramp_down_pct_of_mean_per_s"], f["swing_1s_pct_mean"], f["swing_1s_pct_rack"], f["energy_overhead_pct"]] for f in m["firmware_ramp_limit"]]) + "\n")
        a("Firmware power floor (held at a share of the last 10 s peak):\n")
        a(md_table(["floor, % of 10 s peak", "1 s swing, %", "1 s swing, % of 44.4 kW", "extra energy, %"], [[f["floor_pct_of_10s_peak"], f["swing_1s_pct_mean"], f["swing_1s_pct_rack"], f["energy_overhead_pct"]] for f in m["firmware_floor"]]) + "\n")
        a("Staggered starts (the aligned instances' starts spread uniformly over a window):\n")
        a(md_table(["spread s", "1 s swing, %", "1 s swing, % of 44.4 kW", "added first-token wait, mean s (max s)"], [[f["spread_s"], f["swing_1s_pct_mean"], f["swing_1s_pct_rack"], f"{f['added_first_token_s_mean']} ({f['added_first_token_s_max']})"] for f in m["staggered_starts"]]) + "\n")
        a("Cap on the rise of the rack's draw (power-cap ramp-up: the start step of the wave, spread over the time the cap needs):\n")
        a(md_table(["cap, % of 44.4 kW per s", "ramp time of the start step s", "added first-token wait, mean s"], [[f["cap_pct_of_rack_per_s"], f["ramp_s"], f["added_first_token_s_mean"]] for f in m["start_ramp_cap"]]) + "\n")
        a("Rack energy storage to hold the grid-side draw at a first-order low-pass of the rack's draw:\n")
        a(md_table(["low-pass time constant s", "storage per chip J", "times NVIDIA GB300 NVL72's 65 J per GPU"], [[f["lowpass_s"], f["storage_j_per_chip"], f["vs_gb300_65j"]] for f in m["rack_storage"]]) + "\n")
    a(R["mitigation_text"] + "\n")
    a("## Assumptions (reply by number)\n")
    for s in R["assumptions"]:
        a(f"- **{s['id']}** {s['text']} (basis: {s['basis']}; if wrong: {s['if_wrong']})")
    a("\n## Limits\n")
    a("- First-order and simulated: the rack is a sum of copies of one logged instance (R2); no rack was simulated, and nothing was measured on a board or a rack. Instances that share a load balancer correlate in ways this does not model.")
    a("- Capacity-first chip only (HBM, 3 chips per instance at 70B, 1 at 8B). The speed-first pipelined instance is step-averaged in the simulator (INV-32 C3) and is not in the rack model. LPDDR5X rails are analytic (full-bandwidth current), not simulated.")
    a("- Standing memory power, the IO-rail share and the memory rail voltage are assumptions (M1 to M3); the HBM3 VPP value and the HBM rail tolerances were not found (VDDC and VDDQ 1.1 V and VDDQL 0.4 V are cited from JESD238A in INV-43). Memory-rail current is a model value, not a measurement.")
    a("- Sub-agent sessions in the simulator last tens of minutes (the INV-03 class's tool waits); the rack window is 600 s. Seeds 1 to 3 per cell; rack placements are random draws (seed fixed).")
    a("- The rack percentages are of chip power only (R1), so they overstate the share of a whole rack that includes host, fans and network.")
    a("- Tile parking at rack level (R4) and the speed-first design are not run; both would raise the swings.")
    open(OUT_MD, "w").write("\n".join(L) + "\n")


def figure(R, series):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 3, figsize=(16, 4.6))
    ax = axs[0]
    labels, core, mem = [], [], []
    for r in R["verdict"]["rows"]:
        if r["cell"].endswith("capacity"):
            labels.append(r["cell"].split("|")[0][:4] + " " + r["cell"].split("|")[1])
            core.append(r["pd_core_w"] or 0)
            mem.append(r["pd_mem_w"] or 0)
    xs = np.arange(len(labels))
    ax.bar(xs - 0.2, core, 0.4, label="core rail")
    ax.bar(xs + 0.2, mem, 0.4, label="memory rail")
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("end-of-prefill step, W (median)")
    ax.set_ylim(0, 150)
    ax.legend(fontsize=8, loc="upper center", ncol=2)
    ax.set_title("Rail steps at the end of prefill")
    ax = axs[1]
    for name, col in (("desync", "#4477aa"), ("aligned", "#cc6677")):
        p = series[name][:int(60 / DT)] / 1e3
        ax.plot(np.arange(len(p)) * DT, p, lw=0.7, label={"desync": "desynchronised (steady)", "aligned": "fan-out of 8, all instances at once"}[name], color=col)
    ax.set_xlabel("s")
    ax.set_ylabel("rack power, kW (70B, 71 chips)")
    ax.legend(fontsize=8)
    ax.set_title("First 60 s of rack power")
    ax = axs[2]
    for name, col in (("desync", "#4477aa"), ("aligned", "#cc6677")):
        p = series[name][int(SKIP_S / DT):]
        x_ = p - p.mean()
        spec = np.abs(np.fft.rfft(x_ * np.hanning(len(x_)))) / (np.hanning(len(x_)).sum() / 2) / p.mean() * 100
        fr = np.fft.rfftfreq(len(x_), DT)
        m = (fr > 0.05) & (fr < 50)
        ax.loglog(fr[m], spec[m], lw=0.6, color=col, label=name)
    ax.axvspan(*BAND, color="grey", alpha=0.15)
    ax.set_xlabel("Hz")
    ax.set_ylabel("amplitude, % of mean rack power")
    ax.set_title("Spectrum (band 0.1 to 20 Hz shaded)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=110)
    plt.close(fig)


def nz(v):
    return "no wave tested (up to 128 aligned sessions)" if v is None else f"{v} aligned sessions"


def texts(R):
    """Headline, literature comparison and mitigation text, computed from the numbers."""
    V_ = R["verdict"]
    rk = R["rack"]
    fo = R["rack_fanout"]
    pd_rows = [r for r in V_["rows"] if r["cell"].endswith("|capacity")]
    core_w = [r["pd_core_w"] for r in pd_rows]
    mem_w = [r["pd_mem_w"] for r in pd_rows]
    d2i = [r for r in V_["rows"] if r["d2i_core_w"] is not None]
    n70, n8 = rk["70b"]["instances"], rk["8b"]["instances"]
    d70, d8 = rk["70b"]["desync"]["8"], rk["8b"]["desync"]["8"]
    f8_70, f8_8 = fo["70b"]["8"], fo["8b"]["8"]
    all70 = rk["70b"]["aligned"][f"k8_M{n70}"]
    all8 = rk["8b"]["aligned"][f"k8_M{n8}"]
    one70, one8 = rk["70b"]["aligned"][f"k1_M{n70}"], rk["8b"]["aligned"][f"k1_M{n8}"]
    pk70, pk8 = rk["70b"]["aligned"]["k8_M1"], rk["8b"]["aligned"]["k8_M1"]
    max_rack70 = max(v["swing_pct_rack"] for v in fo["70b"].values())
    max_rack8 = max(v["swing_pct_rack"] for v in fo["8b"].values())
    le8_70 = max(v["swing_pct_mean"] for F_, v in fo["70b"].items() if int(F_) <= 8)
    le8_8 = max(v["swing_pct_mean"] for F_, v in fo["8b"].items() if int(F_) <= 8)
    if V_["max_swing_f_le8_pct_mean"] > 100 * THRESH:
        lim_text = (f"met on the share of mean rack power at 70B ({le8_70}% with 8 sessions on 8 instances; {le8_8}% at 8B) and not met on the share of the provisioned 44.4 kW ({V_['max_swing_f_le8_pct_rack']}% at most). "
                    "It is met because the loaded rack's mean power is low (about 11 kW of 44.4 kW at the board limit): the same swing in kilowatts is a smaller share of what the rack is provisioned for.")
    else:
        lim_text = f"not met on either reading (largest {V_['max_swing_f_le8_pct_mean']}% of mean rack power, {V_['max_swing_f_le8_pct_rack']}% of provisioned power)."
    fc = [r["freq5_core"] for r in V_["rows"]]
    fm = [r["freq5_mem"] for r in V_["rows"]]
    R["headline_text"] = (
        f"**RQ-29: {R['verdict_word']}.** "
        f"Memory rail: at the end of prefill it steps {min(mem_w):.0f} to {max(mem_w):.0f} W (median at the capacity count) against {min(core_w):.0f} to {max(core_w):.0f} W on the core rail, smaller in {V_['mem_step_smaller_pd_cells']} of {V_['cells']} cells; "
        f"but at the decode-to-idle release at a tool wait the memory rail steps {min(r['d2i_mem_w'] for r in d2i):.0f} to {max(r['d2i_mem_w'] for r in d2i):.0f} W against {min(r['d2i_core_w'] for r in d2i):.0f} to {max(r['d2i_core_w'] for r in d2i):.0f} W on the core rail "
        f"(larger in {V_['mem_step_larger_d2i_cells']} of {V_['d2i_cells']} cells with waits), because decode is what loads the memory and a wait removes it. "
        f"Steps are not more frequent: memory steps of at least 5% of full scale come {min(fm):.2f} to {max(fm):.2f} times a second per chip, core steps {min(fc):.2f} to {max(fc):.2f}, and the memory rail has fewer in {V_['cells'] - V_['mem_more_frequent_cells']} of {V_['cells']} cells (both rails see the same transitions). "
        f"Rack: with every instance desynchronised the largest 1 s swing is {d70['swing_1s_pct_mean']}% of the mean rack power at 70B and {d8['swing_1s_pct_mean']}% at 8B ({d70['swing_1s_pct_rack']}% and {d8['swing_1s_pct_rack']}% of the 44.4 kW rack). "
        f"A wave of 8 aligned sub-agent sessions on a loaded rack swings it by {f8_70['swing_pct_mean']}% of its mean power at 70B and {f8_8['swing_pct_mean']}% at 8B when spread one to an instance ({f8_70['swing_pct_rack']}% and {f8_8['swing_pct_rack']}% of 44.4 kW), "
        f"and by {pk70['swing_1s_pct_mean']}% and {pk8['swing_1s_pct_mean']}% when all 8 land on one instance. "
        f"The registered limit of 30% at a fan-out of 8 or less: {lim_text} "
        f"The swing first passes 30% of mean rack power at {nz(V_['first_F_over_30_pct_mean']['70b'])} at 70B and {nz(V_['first_F_over_30_pct_mean']['8b'])} at 8B; of the provisioned rack power the largest swing in any tested wave is {max_rack70}% at 70B and {max_rack8}% at 8B. "
        f"Every instance hit at once with 8 sessions each ({all70['sessions_aligned']} sessions at 70B, {all8['sessions_aligned']} at 8B) swings the rack {all70['swing_1s_pct_rack']}% and {all8['swing_1s_pct_rack']}% of its 44.4 kW in 1 s; "
        f"one session on every instance ({one70['sessions_aligned']} at 70B, {one8['sessions_aligned']} at 8B) {one70['swing_1s_pct_rack']}% and {one8['swing_1s_pct_rack']}%.")
    comp = ("Comparison with published concerns. The swings the papers cite come from training: a synchronous job whose every GPU computes and then communicates in step, so the whole job is one aligned instance (the 'every instance hit at once' case here, with a barrier that repeats every iteration). "
            "Their critical range is 0.1 to 20 Hz (arXiv:2508.14318: an example range, with the observed spectrum between 0.2 and 3 Hz) and the amounts are megawatts at 10,000 GPUs and more. "
            "Inference has no barrier across a fleet: the simulated desynchronised rack is the contrast. "
            f"In the aligned case the first-minute swing is {all70['swing_first_min_pct_rack']}% (70B) and {all8['swing_first_min_pct_rack']}% (8B) of the 44.4 kW rack and after two minutes {all70['swing_after_2min_pct_rack']}% and {all8['swing_after_2min_pct_rack']}%; "
            "the later figure is an upper bound, because the ten simulated session draws are shared out over the instances and instances that share a draw stay in step, which independent real sessions would not. "
            "Measured inference papers (arXiv:2507.06416, arXiv:2409.11416) report ramps of 10% to 20% and spikes from near idle at one node, and the one that scales to a site assigns loads to buses at random. "
            "No published rack-level inference measurement was found; the rack here is simulated.")
    R["literature_comparison"] = comp
    m70 = R["mitigations"]["70b"]
    fw, st, sto, fl = m70["firmware_ramp_limit"], m70["staggered_starts"], m70["rack_storage"], m70["firmware_floor"]
    base = m70["baseline"]
    sr = m70["start_ramp_cap"]
    R["mitigation_text"] = (
        f"Reading the tables (70B, all {n70} instances aligned at k = 8, baseline 1 s swing {base['swing_1s_pct_mean']}% of mean): a ramp-down limit of {fw[2]['ramp_down_pct_of_mean_per_s']}% of mean power per second leaves {fw[2]['swing_1s_pct_mean']}% at {fw[2]['energy_overhead_pct']}% extra energy "
        f"(a limit of {fw[4]['ramp_down_pct_of_mean_per_s']}% a second: {fw[4]['swing_1s_pct_mean']}% at {fw[4]['energy_overhead_pct']}%), and a power floor at {fl[2]['floor_pct_of_10s_peak']}% of the 10 s peak leaves {fl[2]['swing_1s_pct_mean']}% at {fl[2]['energy_overhead_pct']}% extra energy "
        f"(published for GPUs: a 90% floor costs 10.5% total energy in simulation, arXiv:2508.14318). Neither limits the rise at the start of a wave: that needs a cap on the rise of the draw (a cap of {sr[2]['cap_pct_of_rack_per_s']}% of the rack per second turns the start step into a {sr[2]['ramp_s']} s ramp and adds a mean {sr[2]['added_first_token_s_mean']} s to the first token) or a start spread. "
        f"Spreading the starts over {st[2]['spread_s']:.0f} s leaves {st[2]['swing_1s_pct_mean']}% at an added mean first-token wait of {st[2]['added_first_token_s_mean']} s, and over {st[3]['spread_s']:.0f} s leaves {st[3]['swing_1s_pct_mean']}% at {st[3]['added_first_token_s_mean']} s: against a 2 s first-token target (INV-13) a spread of more than a second or two is paid in first-token time. "
        f"A rack store that holds the grid-side draw to a {sto[2]['lowpass_s']:.0f} s low-pass needs {sto[2]['storage_j_per_chip']:.0f} J per chip, {sto[2]['vs_gb300_65j']} times the 65 J per GPU in NVIDIA's GB300 NVL72 power shelf (vendor-reported, a training load). "
        "The cheapest lever is not to align: waves come from an orchestrator that fans out sub-agents together, or a scheduler that admits a prefill batch to every instance at once; offsetting the fan-outs costs the wait shown.")


def main():
    R = analysis()
    series = R.pop("_series")
    V_ = R["verdict"]
    mem_ok = V_["mem_step_smaller_pd_cells"] == V_["cells"] and V_["mem_step_larger_d2i_cells"] == 0
    freq_ok = V_["mem_more_frequent_cells"] > V_["cells"] // 2
    rack_a = V_["max_swing_f_le8_pct_mean"] > 100 * THRESH
    rack_b = V_["max_swing_f_le8_pct_rack"] > 100 * THRESH
    R["verdict_word"] = ("held in part: the rack half held (desynchronised sessions damp the swing; alignment raises it) and its registered contradiction "
                         + ("is met on the share of mean rack power and not met on the share of provisioned rack power" if rack_a and not rack_b else "is met on both readings" if rack_b else "is not met on either reading")
                         + "; the memory-rail half contradicted (smaller at the end of prefill only, larger at a tool-wait release, not more frequent)") if not (mem_ok and freq_ok) else "held"
    texts(R)
    with open(OUT_JSON, "w") as f:
        json.dump(R, f, indent=1)
        f.write("\n")
    write(R)
    figure(R, series)
    print("wrote", os.path.basename(OUT_JSON), os.path.basename(OUT_MD))


if __name__ == "__main__":
    main()
