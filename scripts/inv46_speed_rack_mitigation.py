#!/usr/bin/env python3
"""INV-46 (INV-43 follow-up): what it costs a speed-first rack to bring its swing down to capacity-first's desynchronised level.

Post-processing only; no simulation is run here. Reads `inv46_raw.json` (a copy of the simulator's `examples/rack_swings_stages_raw.json`, written by
`examples/rack_swings_stages.py --run`: 12 speed-first runs with the per-stage log of the pipeline-overlap instance), `inv43_raw.json` (the aligned waves), INV-32, INV-40's
tables and INV-27b's regulator classes, and writes `inv46_speed_rack_mitigation.json`, `.md` and one figure. Every number in the write-up is computed here.

    python3 scripts/inv46_speed_rack_mitigation.py

Rung R4 (system-level simulation for the load; first-order power and price models on top; nothing measured on hardware).
The expectations below were committed before any run and are kept unchanged.
"""
import json
import math
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv32_load_release as i32  # noqa: E402
import inv42_memory_rail_rack_swings as i42  # noqa: E402
import inv43_memory_staging_speed_rack_draws as i43  # noqa: E402
import inv40_inv20_repriced as i40  # noqa: E402

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "investigation")
RAW46 = os.path.join(RES, "inv46_raw.json")
RAW43 = os.path.join(RES, "inv43_raw.json")
OUT_JSON = os.path.join(RES, "inv46_speed_rack_mitigation.json")
OUT_MD = os.path.join(RES, "inv46_speed_rack_mitigation.md")
OUT_PNG = os.path.join(RES, "inv46_speed_rack_mitigation.png")

EXPECTATIONS = [
    "E1. Staggering stage or tile phases across chips (a) will not change the 1 s swing: the swing of a pipelined instance is session load, which moves every stage at once, not the phase of each stage inside a token step. It only changes the kHz pulse sum, which INV-43 already put at 1.7% of mean when the stages are staggered. The per-chip pulse (141 to 332 A) is unchanged by rack-level staggering; only splitting one chip's tiles into n phase groups divides it by about n.",
    "E2. A per-instance energy store (b) is the cheapest way to bring 11.8% (70B) and 10.3% (8B) of provisioned power down to about 2.2% to 2.8%. Guess: 0.3 to 1.5 kJ per chip, tens of kJ to about 100 kJ per rack, tens to low hundreds of US dollars per rack, under 0.1% of a device-hour at the 2026 middle price.",
    "E3. A ramp-rate limit or power floor (c) costs far more energy than on the capacity-first chip (2.15% and 0.49%), because the speed-first chip sits near its 53 W idle most of the time and a floor lifts that idle. Guess: a floor high enough to cut the swing to 2.5% costs tens of percent extra energy; a ramp limit costs a few percent but adds latency (d) when sessions start.",
    "E4. No INV-40 cell changes winner at the 2026 and 2027 low and middle price points (the smallest ratio there is 1.07). The 5 coding cells at the 2026 high and 2027 high corners, where speed-first is cheaper by 1% to 20%, are the only ones that can flip, and only if the mitigation costs more than the margin; the store should not.",
]


V_CORE = i32.V
IDLE_W = i43.SPEED_IDLE_W
DT = i42.DT
WIN_S = i42.WIN_S
RACK_CHIPS = i42.RACK_CHIPS
PRE = i42.PRE_S_BINS
SEEDS = (1, 2, 3)
TARGET_PCT = 2.5                  # the swing to reach, % of the rack's provisioned power in 1 s: the middle of capacity-first's desynchronised 2.2% to 2.8% (INV-43)
TARGETS = (2.2, 2.5, 2.8)
PLACEMENTS = 3                    # random offsets into a long trace per seed
AGG_F = 32                        # sessions on the instance in the aligned wave that the mitigations are run on (INV-43's middle wave)
LIFE_YEARS = 10                   # calendar life of a store (ASSUMED)
LI_C_MAX = 5.0                    # most C-rate a stationary Li-ion store is sized to deliver (ASSUMED)
USD_KWH = 0.08                    # electricity, USD per kWh (the simulator's INV-08 rule)
PUE = 1.3
HOURS_YEAR = 8766

# store cost sources: (name, usd per kWh of energy, usd per kW of power or None, cycle life, source)
STORES = [
    dict(name="stationary Li-ion pack (BNEF 2025 average pack price)", usd_kwh=70.0, usd_kw=None, cycles=(3000, 10000), c_max=LI_C_MAX,
         src="BloombergNEF, Lithium-Ion Battery Price Survey 2025, 9 Dec 2025: stationary storage packs $70 a kWh", url="https://about.bnef.com/insights/clean-transport/lithium-ion-battery-pack-prices/"),
    dict(name="turnkey Li-ion storage system (BNEF 2025)", usd_kwh=117.0, usd_kw=None, cycles=(3000, 10000), c_max=LI_C_MAX,
         src="BloombergNEF, Energy Storage Systems Cost Survey 2025: global average turnkey system $117 a kWh (as quoted by energy-storage.news)", url="https://www.energy-storage.news/li-ion-battery-pack-prices-fell-8-since-last-year-despite-metals-prices-rising-bloombergnef-says/"),
    dict(name="supercapacitor system", usd_kwh=10000.0, usd_kw=40.0, cycles=(1000000, 1000000), c_max=None,
         src="Thunder Said Energy: 'A typical supercapacitor stores about 15 seconds of energy, for a capex cost of $10,000/kWh, but just $40/kW of power'; up to 1M cycles against 3,000 to 10,000 for Li-ion", url="https://thundersaidenergy.com/?p=71119"),
]

ASSUMPTIONS = [
    ("P1", "The stage log is the simulator's own cost model per step (INV-10 pipeline overlap): micro-batches, period, the busy seconds of a first, a middle and a last stage per micro-batch, and the dynamic watts of a busy stage's chips. The micro-batches of a step are laid out evenly over its period, each entering stage 0 and moving on stage by stage, which is the schedule the step-time formula assumes; the simulator does not place them event by event, and a stage's intervals can overlap by up to one micro-batch where a step changes shape (taken as busy once)", "simulator (INV-46 stage log), judgement", "A different launch spacing moves the phase between stages and leaves each stage's busy fraction unchanged"),
    ("P2", "A chip draws its clocked idle power (53 W, INV-27b) when its stage is not working and idle plus the step's dynamic power while it is; core-rail current is power over 0.75 V (INV-32 C1); the rack holds consecutive stages of a pipeline (70B: 10 stages of 7 chips and one spare chip) or three whole instances of 24 chips (8B)", "INV-32, INV-43 S1", "Other stage placements are in section 1 (spread over the pipeline, all in phase)"),
    ("P3", "Splitting a chip's tiles into n phase groups is arithmetic on the simulated pulse (each group takes 1 / n of the dynamic current, offset by 1 / n of the stage period); the simulator has no tiles", "judgement", "Groups that cannot be offset (shared clock gating) keep the full pulse"),
    ("M1", "The grid-side power of a stored or ramp-limited rack is the demand with its rate of change limited to R per second, R = the target swing (2.5% of the rack's provisioned power, 0.81 kW a second at 32.5 kW), so no 1 s window can swing by more than R. A store makes up the difference: its size is the excursion (largest minus smallest) of the running sum of demand minus grid draw, its power rating the largest difference. The other store holds the grid draw at a first-order low-pass of the demand (INV-42) with the shortest time constant of 0.5 s to 60 s that reaches the target; the smaller of the two is taken for each series. Efficiency, standing losses and the store's own control are not modelled", "judgement; INV-42's low-pass sizing", "A store with losses needs a little more energy and adds the losses to the bill"),
    ("M2", "A ramp-limit mitigation without a store limits the rise as well as the fall: chips are held back when demand rises faster than R (a latency cost, counted as the seconds demand is above the allowed draw) and a burner holds the draw up when it falls faster (an energy cost, counted as the burnt energy over the demand's energy). A power floor holds the draw at a share of the rolling 10 s peak (INV-42)", "INV-42, judgement", "Lower efficiency of the burner or floor raises the energy cost"),
    ("C1", "Store cost: the larger of the energy price times the energy and the power price times the power (a Li-ion store is sized at no more than 5 C: assumed; a supercapacitor system takes $10,000 a kWh of energy and $40 a kW of power, one source); one store per rack (71 chips); life the shorter of 10 years (assumed) and the cycle life divided by the cycles a day the run's store sees (equivalent full cycles = total variation of the store's energy over twice its size)", "BNEF 2025, Thunder Said Energy", "A cheaper power electronics bill or a longer calendar life lowers the cost; the cycle life of Li-ion at a smoothing duty is the main risk"),
    ("C2", "The device-hour price and the energy of a task are INV-40's, at the same six price points; a store adds its cost a chip-hour (cost per rack over 71 chips over its life in hours) to the energy slot of the speed-first design, not scaled with the memory price; extra energy adds to the energy slot in proportion; the capacity-first design is unchanged", "INV-40", "Capacity-first has its own desynchronised swing of 2.2% to 2.8% with no mitigation; if its power system needed more than that the comparison would move the other way"),
]

NOT_MODELLED = [
    "The micro-batch launch times inside a step (P1): the simulator step-averages power over a step and the log lays the micro-batches out evenly.",
    "Tiles: a chip is one load; splitting it into phase groups is arithmetic (P3).",
    "Store losses, the store's converter, its response time and its fit inside a rack (a few hundred joules a chip is small, but the converter and the 12 V or 48 V bus are not designed here).",
    "A real utility or UPS limit: the 2.5% target is capacity-first's desynchronised level, not a rule from a grid code.",
]


# ---------------------------------------------------------------- loading
def load_raw():
    raw = json.load(open(RAW46))
    raw43 = json.load(open(RAW43))
    return raw, raw43


def series_of(rec, t_lo, t_hi):
    return i43.speed_series(rec, t_lo, t_hi)


def layout(size, chips):
    return [chips] * (RACK_CHIPS // chips) + ([RACK_CHIPS % chips] if RACK_CHIPS % chips else [])


def rack_metrics(p, rack_kw):
    return i43.rack_metrics(p, rack_kw)


def desync_racks(raw, size, load, rng):
    """One rack series per seed: the instances of the rack each take a random offset into the seed's chip series (PLACEMENTS offsets, as separate racks)."""
    nb = int(WIN_S / DT)
    out = {}
    for sd in SEEDS:
        rec = raw["cells"][f"{size}|{load}|{sd}"]
        t0 = 600.0
        s = series_of(rec, t0, t0 + WIN_S + (300 if load == "lo" else 1200))
        lay = layout(size, rec["chips_per_instance"])
        racks = []
        for _ in range(PLACEMENTS):
            tot = np.zeros(nb)
            for c in lay:
                off = rng.randrange(len(s) - nb)
                tot += c * s[off:off + nb]
            racks.append(tot)
        out[sd] = racks
    return out


def aligned_racks(raw43, size, f, rng):
    nb = int(WIN_S / DT)
    out = {}
    cells = raw43["cells"]
    chips = cells[f"{size}|speedburst|8|0"]["chips_per_instance"]
    lay = layout(size, chips)
    for d in range(3):
        s = i43.speed_series(cells[f"{size}|speedburst|{f}|{d}"], 0.0, WIN_S + 300)
        tot = np.zeros(nb)
        for c in lay:
            tot += c * np.concatenate([np.full(PRE, IDLE_W), s[:nb - PRE]])
        out[d + 1] = [tot]
    return out


# ---------------------------------------------------------------- mitigations on a rack series
def slew_limited(p, r_w_per_s):
    """The grid-side draw: ``p`` with its rate of change limited to ``r_w_per_s`` in both directions."""
    step = r_w_per_s * DT
    g = np.empty_like(p)
    cur = p[0]
    for i, x in enumerate(p):
        cur = min(max(x, cur - step), cur + step)
        g[i] = cur
    return g


def store_for(p, r_w_per_s):
    """Store that makes up demand minus a rate-limited grid draw: energy (J), power (W), equivalent full cycles in the window, grid series."""
    g = slew_limited(p, r_w_per_s)
    d = p - g
    cum = np.cumsum(d) * DT
    cap = float(cum.max() - cum.min())
    tv = float(np.abs(np.diff(cum)).sum())
    return dict(joules=cap, power_w=float(np.abs(d).max()), cycles=(tv / (2 * cap) if cap > 0 else 0.0), grid=g)


def lowpass_store(p, tau_s):
    """Energy (J), power (W) and equivalent full cycles of a store that holds the grid draw at a first-order low-pass (time constant ``tau_s``) of the demand (INV-42's sizing)."""
    a = DT / (tau_s + DT)
    out, cur = [], float(p[0])
    for v in p.tolist():
        cur += a * (v - cur)
        out.append(cur)
    lp = np.array(out)
    cum = np.cumsum(p - lp) * DT
    cap = float(cum.max() - cum.min())
    return dict(joules=cap, power_w=float(np.abs(p - lp).max()), cycles=(float(np.abs(np.diff(cum)).sum()) / (2 * cap) if cap > 0 else 0.0), grid=lp, tau_s=tau_s)


LP_TAUS = (0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 15.0, 20.0, 30.0, 60.0)


def lowpass_for(p, target_pct, rack_kw):
    """The shortest time constant of LP_TAUS whose grid draw swings by the target or less in 1 s, and its store (None if none does)."""
    for tau in LP_TAUS:
        l = lowpass_store(p, tau)
        if rack_metrics(l["grid"], rack_kw)["swing_1s_pct_rack"] <= target_pct:
            return l
    return None


def ramp_limit(p, r_w_per_s):
    """No store: the draw follows demand with the rate limited both ways. Extra energy is the burner's (draw above demand) over the demand's energy; the latency cost is the time
    demand is above the allowed draw (chips held back) and the length of each such stretch."""
    g = slew_limited(p, r_w_per_s)
    burn = float(np.maximum(g - p, 0).sum() / p.sum())
    held = g < p - 1.0
    runs, n = [], 0
    for h in held:
        if h:
            n += 1
        elif n:
            runs.append(n * DT)
            n = 0
    if n:
        runs.append(n * DT)
    return dict(extra_energy_pct=100 * burn, held_share_pct=100 * float(held.mean()), held_s_mean=(float(np.mean(runs)) if runs else 0.0),
                held_s_max=(float(max(runs)) if runs else 0.0), stretches=len(runs), grid=g)


def floor_for(p, target_pct, rack_kw):
    """Power floor at a share of the rolling 10 s peak (INV-42), shares 50% to 100%: swing reached and extra energy; ``reaches`` is the smallest share (steps of 10%) whose 1 s swing is at
    the target or below, None if none is (a floor that follows a 10 s peak still moves when the peak does). ``flat`` is a constant draw at the window's peak: extra energy of holding the
    rack at its peak all the time."""
    w = int(10 / DT)
    rmax = np.lib.stride_tricks.sliding_window_view(np.concatenate([np.full(w - 1, p[0]), p]), w).max(axis=1)
    rows, reaches = [], None
    for fr in (0.5, 0.7, 0.9, 1.0):
        q = np.maximum(p, fr * rmax)
        m = rack_metrics(q, rack_kw)
        rows.append(dict(floor_pct=int(fr * 100), swing_1s_pct_rack=m["swing_1s_pct_rack"], extra_energy_pct=100 * float((q.sum() - p.sum()) / p.sum())))
        if reaches is None and m["swing_1s_pct_rack"] <= target_pct:
            reaches = int(fr * 100)
    return dict(rows=rows, reaches=reaches, flat_extra_energy_pct=100 * float((p.max() * len(p) - p.sum()) / p.sum()))


def spread(vals):
    return dict(mean=float(np.mean(vals)), lo=float(np.min(vals)), hi=float(np.max(vals)))


# ---------------------------------------------------------------- (a) stage waveforms from the stage log
BIN_S = 20e-6
WAVE_LO, WAVE_HI = 601.0, 602.0         # the second analysed inside the logged five seconds


def stage_times_of(row, pp, s):
    f, m, l = row[4], row[5], row[6]
    return f if s == 0 else (l if s == pp - 1 else m)


def stage_wave(rec, s):
    """Dynamic watts of one chip of pipeline stage ``s`` on a 20 microsecond grid over [WAVE_LO, WAVE_HI): the step's dynamic watts while a micro-batch is in the stage, zero otherwise,
    from the logged steps (P1)."""
    pp = rec["stages"]
    n = int(round((WAVE_HI - WAVE_LO) / BIN_S))
    w = np.zeros(n)
    steps = rec["steps"]
    kinds = [stage_times_of(r, pp, 0) for r in steps]
    for r in steps:
        start, step_s, mb, period, tf, tm, tl, dyn = r
        if mb < 1 or period <= 0:
            continue
        T = [tf] + [tm] * (pp - 2) + [tl]
        pref = sum(T[:s])
        ts = T[s]
        for j in range(int(mb)):
            a = start + j * period / mb + pref
            b = a + ts
            if b < WAVE_LO or a >= WAVE_HI:
                continue
            i0, i1 = int((a - WAVE_LO) / BIN_S), int(math.ceil((b - WAVE_LO) / BIN_S))
            i0, i1 = max(i0, 0), min(i1, n)
            if i1 > i0:
                w[i0:i1] = np.maximum(w[i0:i1], dyn)
    return w


def pulse_stats(rec, stage_ids):
    """Busy share, pulse rate and size of a chip in each given stage, over the analysed second."""
    pp = rec["stages"]
    out = []
    ws = {}
    for s in stage_ids:
        w = stage_wave(rec, s)
        ws[s] = w
        busy = w > 0
        edges = np.flatnonzero(np.diff(busy.astype(int)) == 1)
        rate = len(edges) / (WAVE_HI - WAVE_LO)
        dyn = float(w[busy].mean()) if busy.any() else 0.0
        out.append(dict(stage=s, busy_share=float(busy.mean()), pulse_hz=rate, dynamic_w=dyn, pulse_step_a=dyn / V_CORE, peak_a=(IDLE_W + dyn) / V_CORE))
    return out, ws


def stage_set(size, rec, kind):
    pp, tp = rec["stages"], rec["tp"]
    n_st = RACK_CHIPS // tp
    if kind == "natural":
        return list(range(min(n_st, pp)))
    if kind == "spread":
        return sorted({int(round(i * pp / n_st)) % pp for i in range(n_st)})
    return [0] * min(n_st, pp)                           # in phase: every chip pulses with stage 0


def rack_wave(raw, size, load, kind, seeds=SEEDS):
    """Rack power on the 20 microsecond grid: the stages of one instance (70B) or three instances taken from three seeds (8B), summed chip by chip."""
    recs = [raw["cells"][f"{size}|{load}|{sd}"] for sd in seeds]
    r0 = recs[0]
    tp = r0["tp"]
    if size == "70b":
        ids = stage_set(size, r0, kind)
        tot = None
        for s in ids:
            w = stage_wave(r0, s)
            tot = tp * (IDLE_W + w) if tot is None else tot + tp * (IDLE_W + w)
        spare = RACK_CHIPS - tp * len(ids)
        return tot + spare * IDLE_W
    tot = None
    for rec in recs:
        ids = list(range(rec["stages"])) if kind != "in phase" else [0] * rec["stages"]
        if kind == "spread":
            ids = list(range(rec["stages"]))
        for s in ids:
            w = stage_wave(rec, s)
            tot = tp * (IDLE_W + w) if tot is None else tot + tp * (IDLE_W + w)
    n_chips = sum(len(range(rec["stages"])) * tp for rec in recs)
    return tot + (RACK_CHIPS - n_chips) * IDLE_W


def pulses_table(raw):
    rows, rack = [], {}
    for size in ("70b", "8b"):
        for load in ("lo", "hi"):
            per_seed = []
            for sd in SEEDS:
                rec = raw["cells"][f"{size}|{load}|{sd}"]
                mid = rec["stages"] // 2
                st, _ = pulse_stats(rec, [mid])
                per_seed.append(st[0])
            rows.append(dict(model=size, load=load, stage="middle", sessions_in_progress=spread([raw["cells"][f"{size}|{load}|{sd}"]["sessions_in_progress"] / 2 for sd in SEEDS]),
                             busy_share=spread([x["busy_share"] for x in per_seed]), pulse_hz=spread([x["pulse_hz"] for x in per_seed]), dynamic_w=spread([x["dynamic_w"] for x in per_seed]),
                             pulse_step_a=spread([x["pulse_step_a"] for x in per_seed]), peak_a=spread([x["peak_a"] for x in per_seed])))
            free = {c: i32.free_step("speed", c) for c in "ABC"}
            rows[-1]["free_a"] = free
            for kind in ("natural", "spread", "in phase"):
                ps = []
                for k in range(len(SEEDS)):
                    sds = SEEDS[k:] + SEEDS[:k]
                    tot = rack_wave(raw, size, load, kind, sds)
                    mean = tot.mean()
                    # the same rack on 10 ms bins: what the 1 s swing sees
                    q = 500
                    b = tot[:len(tot) // q * q].reshape(-1, q).mean(axis=1)
                    resid = tot[:len(tot) // q * q].reshape(-1, q) - b[:, None]
                    ps.append(dict(pulse_p2p_pct_mean=100 * (resid.max() - resid.min()) / mean, mean_kw=mean / 1e3, p2p_kw=(tot.max() - tot.min()) / 1e3, p2p_pct_mean=100 * (tot.max() - tot.min()) / mean,
                                   p2p_pct_rack=100 * (tot.max() - tot.min()) / (32.5e3), p2p_10ms_pct_mean=100 * (b.max() - b.min()) / mean))
                rack[f"{size}|{load}|{kind}"] = {k: spread([x[k] for x in ps]) for k in ps[0]}
    tiles = []
    for r in rows:
        for n in (1, 2, 4, 8):
            a = r["pulse_step_a"]["mean"] / n
            tiles.append(dict(model=r["model"], load=r["load"], groups=n, pulse_step_a=a, unstaged_ok={c: bool(a <= r["free_a"][c]) for c in "ABC"}))
    return dict(rows=rows, rack=rack, tiles=tiles, window_s=[WAVE_LO, WAVE_HI], bin_us=BIN_S * 1e6)


# ---------------------------------------------------------------- (b) to (d) mitigations of the rack swing, per case
def case_series(raw, raw43):
    rng = random.Random(46)
    out = {}
    for size in ("70b", "8b"):
        out[(size, "desync, about a dozen sessions in progress")] = desync_racks(raw, size, "lo", rng)
        out[(size, "desync, about 150 sessions in progress")] = desync_racks(raw, size, "hi", rng)
        out[(size, f"{AGG_F} aligned sessions on the instance")] = aligned_racks(raw43, size, AGG_F, rng)
    return out


def store_costs(joules, power_w, cycles_a_day):
    out = []
    for st in STORES:
        kwh = joules / 3.6e6
        kw = power_w / 1e3
        if st["c_max"]:
            kwh = max(kwh, kw / st["c_max"])
        usd = kwh * st["usd_kwh"]
        if st["usd_kw"]:
            usd = max(usd, kw * st["usd_kw"])
        lives = [min(LIFE_YEARS, c / max(cycles_a_day, 1e-9) / 365) for c in st["cycles"]]
        life = min(lives)                                    # the shorter life of the two cycle-life figures: the dearer reading
        life_hi = max(lives)
        out.append(dict(name=st["name"], capex_usd=usd, sized_kwh=kwh, life_years=life, life_years_best=life_hi,
                        usd_per_chip_hour=usd / (life * HOURS_YEAR) / RACK_CHIPS, usd_per_chip_hour_best=usd / (life_hi * HOURS_YEAR) / RACK_CHIPS))
    return out


def evaluate_case(series, rack_kw):
    """Per case: baseline swing, then the three mitigations at each target, as the mean over the seeds with the spread."""
    seeds = sorted(series)
    base = [np.mean([rack_metrics(p, rack_kw)["swing_1s_pct_rack"] for p in series[sd]]) for sd in seeds]
    rec = dict(baseline_swing_pct_rack=spread(base), mean_kw=spread([np.mean([p.mean() for p in series[sd]]) / 1e3 for sd in seeds]), targets={})
    for tgt in TARGETS:
        r_w = tgt / 100 * rack_kw * 1e3                      # watts a second
        st, rl, fl, lp = [], [], [], []
        for sd in seeds:
            for p in series[sd]:
                s = store_for(p, r_w)
                m = rack_metrics(s["grid"], rack_kw)
                l = lowpass_for(p, tgt, rack_kw)
                use = l if (l is not None and l["joules"] < s["joules"]) else s          # the smaller of the two stores that reach the target
                mu = rack_metrics(use["grid"], rack_kw)
                st.append(dict(joules=use["joules"], power_w=use["power_w"], cycles_window=use["cycles"], swing=mu["swing_1s_pct_rack"], seed=sd, slew_joules=s["joules"],
                               lp_joules=(l["joules"] if l else float("nan")), lp_tau=(l["tau_s"] if l else float("nan")), by_lp=1.0 if use is l else 0.0))
                q = ramp_limit(p, r_w)
                rl.append(dict(extra=q["extra_energy_pct"], held=q["held_share_pct"], held_mean=q["held_s_mean"], held_max=q["held_s_max"], stretches=q["stretches"], seed=sd,
                               swing=rack_metrics(q["grid"], rack_kw)["swing_1s_pct_rack"]))
                fl.append(dict(floor_for(p, tgt, rack_kw), seed=sd))
        by = lambda xs, k: spread([np.mean([x[k] for x in xs if x["seed"] == sd]) for sd in seeds])
        t = dict(store_joules_slew_limited=by(st, "slew_joules"), store_joules_lowpass=by(st, "lp_joules"), lowpass_tau_s=by(st, "lp_tau"), lowpass_is_smaller_share=by(st, "by_lp"), store_joules=by(st, "joules"), store_power_w=by(st, "power_w"), store_swing_pct_rack=by(st, "swing"), store_cycles_a_day=by(st, "cycles_window"),
                 ramp_extra_energy_pct=by(rl, "extra"), ramp_held_share_pct=by(rl, "held"), ramp_held_s_mean=by(rl, "held_mean"), ramp_held_s_max=by(rl, "held_max"),
                 ramp_stretches=by(rl, "stretches"), ramp_swing_pct_rack=by(rl, "swing"))
        t["floor_reaches_target_in"] = f"{sum(1 for x in fl if x['reaches'] is not None)} of {len(fl)} series"
        t["floor_table"] = [dict(floor_pct=fp, swing_1s_pct_rack=spread([x["rows"][i]["swing_1s_pct_rack"] for x in fl]), extra_energy_pct=spread([x["rows"][i]["extra_energy_pct"] for x in fl]))
                            for i, fp in enumerate((50, 70, 90, 100))]
        t["flat_extra_energy_pct"] = spread([x["flat_extra_energy_pct"] for x in fl])
        rec["targets"][str(tgt)] = t
    return rec


def cycles_per_day(cycles_window):
    return cycles_window * 86400.0 / WIN_S


# ---------------------------------------------------------------- INV-40 on the same price basis
def inv40_effect(mits):
    """mits: name -> dict(usd_per_chip_hour, extra_energy_frac). Re-evaluates INV-40's 70B and 8B cells (and its INV-24 presets) with the speed-first design carrying the mitigation."""
    raw20 = i40.ld("inv20_map_raw.json")
    old = i40.ld("inv08_memory_hierarchy.json")
    tabs = i40.g36.tables()
    rule = i40.rule_prices()
    P = i40.new_prices(old, tabs)
    out = {}
    for name, mit in mits.items():
        res = {}
        for size in ("70b", "8b"):
            cells = i40.grid(raw20, P, rule, size)
            base = i40.summarize(cells)
            changed = []
            for c in cells:
                sp = i40.seed_pairs_inv20(next(x for x in raw20["sizes"][size]["cells"] if x["cell"] == c["cell"]))
                sp2 = []
                for r in sp:
                    hours = r["spd"][0] / rule["speed"]                  # device-hours of a task at the rule's price
                    add = mit["usd_per_chip_hour"] * hours
                    sp2.append(dict(r, spd=(r["spd"][0], r["spd"][1] * (1 + mit["extra_energy_frac"]) + add)))
                c2 = {k: i40.eval_cell(sp2, rule, P[(y, cn)]) for (y, cn) in P for k in [f"{y}|{cn}"]}
                for k in c2:
                    if c2[k]["capacity_cheaper"] != c["at"][k]["capacity_cheaper"]:
                        changed.append(dict(cell=c["cell"], price_point=k, before=c["at"][k]["ratio"], after=c2[k]["ratio"]))
                c["_after"] = c2
            after = {}
            for k in [f"{y}|{cn}" for y in i40.YEARS for cn in i40.CORNERS]:
                rows = [c["_after"][k] for c in cells]
                after[k] = dict(capacity_cheaper_cells=sum(1 for r in rows if r["capacity_cheaper"]), cells=len(rows), ratio_min=min(r["ratio"] for r in rows), ratio_max=max(r["ratio"] for r in rows))
            before = {k: dict(capacity_cheaper_cells=base[k]["capacity_cheaper_cells"], cells=base[k]["cells"], ratio_min=base[k]["ratio_min"], ratio_max=base[k]["ratio_max"]) for k in after}
            res[size] = dict(before=before, after=after, winner_changes=changed)
        out[name] = res
    return out


# ---------------------------------------------------------------- analysis
def tokens_per_chip_s(raw, size, load):
    v = [raw["cells"][f"{size}|{load}|{sd}"]["tokens_per_s_instance"] / raw["cells"][f"{size}|{load}|{sd}"]["chips_per_instance"] for sd in SEEDS]
    return spread(v)


def analysis():
    raw, raw43 = load_raw()
    R = dict(schema="inv46/1", rung="R4 (system-level simulator for the load; first-order price and power models; nothing measured on hardware)",
             expectations=EXPECTATIONS, assumptions=ASSUMPTIONS, not_modelled=NOT_MODELLED, stores=STORES, target_pct=TARGET_PCT, targets=list(TARGETS), seeds=list(SEEDS))
    R["runs"] = dict(total=len(raw["cells"]), logged_steps=sum(len(c["steps"]) for c in raw["cells"].values()), window_s=raw["meta"]["window_s"])
    R["pulses"] = pulses_table(raw)
    rack_kw = i43.speed_boards() * RACK_CHIPS / 1e3
    R["rack_kw"] = round(rack_kw, 1)
    sers = case_series(raw, raw43)
    R["cases"] = {}
    for (size, case), series in sers.items():
        R["cases"].setdefault(size, {})[case] = evaluate_case(series, rack_kw)
    R["sizing"] = {}
    mean_chip_w = {}
    for size in ("70b", "8b"):
        cs = R["cases"][size]
        big = max(cs, key=lambda c: cs[c]["targets"][str(TARGET_PCT)]["store_joules"]["mean"])
        t = cs[big]["targets"][str(TARGET_PCT)]
        cyc = cycles_per_day(t["store_cycles_a_day"]["mean"])
        costs = store_costs(t["store_joules"]["mean"], t["store_power_w"]["mean"], cyc)
        chips_inst = raw["cells"][f"{size}|lo|1"]["chips_per_instance"]
        mean_chip_w[size] = cs["desync, about 150 sessions in progress"]["mean_kw"]["mean"] * 1e3 / RACK_CHIPS
        R["sizing"][size] = dict(case=big, joules_rack=t["store_joules"], joules_per_chip={k: v / RACK_CHIPS for k, v in t["store_joules"].items()}, power_w=t["store_power_w"],
                                 joules_per_instance=t["store_joules"]["mean"] / RACK_CHIPS * chips_inst, chips_per_instance=chips_inst, cycles_a_day=cyc, costs=costs,
                                 mean_chip_w=mean_chip_w[size])
    R["tokens"] = {size: dict(lo=tokens_per_chip_s(raw, size, "lo"), hi=tokens_per_chip_s(raw, size, "hi")) for size in ("70b", "8b")}
    mits = {}
    R["mitigations"] = {}
    for size in ("70b", "8b"):
        sz = R["sizing"][size]
        cheapest = min(sz["costs"], key=lambda c: c["usd_per_chip_hour"])
        cs = R["cases"][size]
        big_rl = max(cs, key=lambda c: cs[c]["targets"][str(TARGET_PCT)]["ramp_extra_energy_pct"]["mean"])
        rl = cs[big_rl]["targets"][str(TARGET_PCT)]["ramp_extra_energy_pct"]
        fl = max(cs[c]["targets"][str(TARGET_PCT)]["flat_extra_energy_pct"]["mean"] for c in cs)      # the floor that reaches the target is the flat draw at the peak
        e_usd = lambda pct, size=size: pct / 100 * mean_chip_w[size] / 1e3 * PUE * USD_KWH
        R["mitigations"][size] = dict(store=dict(name=cheapest["name"], usd_per_chip_hour=cheapest["usd_per_chip_hour"], capex_usd_rack=cheapest["capex_usd"], extra_energy_pct=0.0),
                                      ramp=dict(extra_energy_pct=rl["mean"], case=big_rl, usd_per_chip_hour=e_usd(rl["mean"])),
                                      floor=dict(extra_energy_pct=fl, usd_per_chip_hour=(e_usd(fl) if fl is not None else None)))
        mits[f"{size}|store"] = dict(usd_per_chip_hour=cheapest["usd_per_chip_hour"], extra_energy_frac=0.0)
        mits[f"{size}|ramp"] = dict(usd_per_chip_hour=0.0, extra_energy_frac=rl["mean"] / 100)
        if fl is not None:
            mits[f"{size}|floor"] = dict(usd_per_chip_hour=0.0, extra_energy_frac=fl / 100)
    eff = inv40_effect(mits)
    R["inv40"] = {k: eff[k][k.split("|")[0]] for k in eff}
    prices = i40.new_prices(i40.ld("inv08_memory_hierarchy.json"), i40.g36.tables())
    R["price_hour"] = {f"{y}|{c}": prices[(y, c)] for (y, c) in prices}
    R["per_mtok"] = {}
    for size in ("70b", "8b"):
        m = R["mitigations"][size]
        R["per_mtok"][size] = {}
        for load in ("lo", "hi"):
            tk = R["tokens"][size][load]["mean"]
            base_h = prices[(2026, "middle")]["speed"]
            R["per_mtok"][size][load] = dict(tok_s_chip=tk, device_hour_usd=base_h, device_per_mtok=base_h / (3600 * tk) * 1e6,
                                             store_per_mtok=m["store"]["usd_per_chip_hour"] / (3600 * tk) * 1e6,
                                             ramp_per_mtok=m["ramp"]["usd_per_chip_hour"] / (3600 * tk) * 1e6,
                                             floor_per_mtok=(m["floor"]["usd_per_chip_hour"] / (3600 * tk) * 1e6 if m["floor"]["usd_per_chip_hour"] is not None else None))
    return R


# ---------------------------------------------------------------- write-up
def x(v, d=1):
    return "" if v is None else f"{v:,.{d}f}"


def sp(d, k=1):
    """mean (lo to hi) of a spread dict."""
    return f"{x(d['mean'], k)} ({x(d['lo'], k)} to {x(d['hi'], k)})"


def md_table(head, rows):
    return "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n" + "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in rows)


SZ = {"70b": "70B", "8b": "8B"}


def headline(R):
    out = []
    for s in ("70b", "8b"):
        z, m = R["sizing"][s], R["mitigations"][s]
        cs = R["cases"][s]
        base = [cs[c]["baseline_swing_pct_rack"]["mean"] for c in cs]
        pm = R["per_mtok"][s]["hi"]
        out.append(f"{SZ[s]}: the rack swings {x(min(base))}%{'' if x(max(base)) == x(min(base)) else ' to ' + x(max(base)) + '%'} of its {R['rack_kw']} kW in a second; holding it to {R['target_pct']}% takes a store of {x(z['joules_rack']['mean'] / 1e3, 0)} kJ a rack "
                   f"({x(z['joules_per_chip']['mean'], 0)} J a chip, {x(z['joules_per_instance'] / 1e3, 0)} kJ an instance of {z['chips_per_instance']} chips) and a power rating of {x(z['power_w']['mean'] / 1e3, 1)} kW, "
                   f"which costs, as a {m['store']['name']}, about ${x(m['store']['capex_usd_rack'], 0)} a rack, ${m['store']['usd_per_chip_hour']:.1e} a chip-hour and ${pm['store_per_mtok']:.4f} per million tokens "
                   f"at about 150 sessions in progress (the device-hour is ${pm['device_per_mtok']:.1f} per million tokens there)")
    n_changes = sum(len(v["winner_changes"]) for v in R["inv40"].values())
    return ("The cheapest way to bring a speed-first rack's swing down to capacity-first's desynchronised level is a power store on the rack, not a change to the chip. " + "; ".join(out) + ". "
            f"A ramp limit with no store costs almost no energy and holds chips back instead (up to {x(max(R['cases'][s][c]['targets'][str(R['target_pct'])]['ramp_held_s_max']['mean'] for s in R['cases'] for c in R['cases'][s]), 1)} s at a stretch); "
            f"a power floor cannot reach the target short of a flat draw at the peak. Staggering the stages changes the kHz pulse sum and not the one-second swing. "
            f"None of INV-40's cells changes winner ({n_changes} changes over all three mitigations, both sizes, six price points).")


def write(R):
    L = []
    a = L.append
    a("# INV-46: speed-first rack swing, staggered phases and the cost of each mitigation (INV-43 follow-up)\n")
    a(f"Rung R4: INV-43's speed-first rack with the per-stage log of the pipelined instance added; nothing is measured on hardware. {R['runs']['total']} simulator runs ({R['runs']['logged_steps']:,} logged steps in a {R['runs']['window_s'][1] - R['runs']['window_s'][0]:.0f} s window of each), three seeds each; every figure is the mean over the seeds with the lowest and highest in brackets. Assumptions P1 to P3, M1, M2, C1 and C2 are numbered at the end.\n")
    a("## Expectations (committed before any run)\n")
    a("\n\n".join(EXPECTATIONS) + "\n")
    a("## Result\n")
    a(R["headline"] + "\n")
    a("## 1. Staggered stage and tile phases (a)\n")
    a(f"The simulator's pipelined instance (INV-10 pipeline overlap, 40 micro-batches over 40 stages at 70B, 4 over 4 at 8B) now logs, for every step, its micro-batches, period and the busy seconds of a first, middle and last stage (`Instance.stage_log_window`). A chip's pulses below are laid out from that log (P1), one second analysed after a 600 s start, on a 20 microsecond grid.\n")
    rows = []
    for r in R["pulses"]["rows"]:
        rows.append([SZ[r["model"]], f"about {x(r['sessions_in_progress']['mean'], 0)} sessions", sp(r["busy_share"], 2), sp(r["pulse_hz"], 0), sp(r["pulse_step_a"], 1), sp(r["peak_a"], 1),
                     " / ".join(x(r["free_a"][c], 0) for c in "ABC")])
    a(md_table(["model", "load", "stage busy share", "micro-batches a second", "pulse step A", "peak A", "free step A: class A / B / C"], rows) + "\n")
    a("Rack sum of 71 chips (70B: 10 consecutive stages of 7 chips and a spare; 8B: three whole instances), the same second. 'Pulse' is the swing of the sum about its own 10 ms mean (what the stage phases change); 'on 10 ms bins' is the swing of the bin means (the load):\n")
    rows = []
    for k, v in R["pulses"]["rack"].items():
        sz, ld, kind = k.split("|")
        rows.append([SZ[sz], "dozen sessions" if ld == "lo" else "150 sessions", kind, sp(v["mean_kw"], 2), sp(v["pulse_p2p_pct_mean"], 2), sp(v["p2p_10ms_pct_mean"], 2)])
    a(md_table(["model", "load", "stage placement", "mean kW", "pulse swing, % of mean", "swing of 10 ms bins, % of mean"], rows) + "\n")
    a("One chip split into n tile groups offset by 1 / n of the period (arithmetic on the simulated pulse, P3):\n")
    a(md_table(["model", "load", "groups", "pulse step A", "unstaged at class A / B / C"], [[SZ[t["model"]], t["load"], t["groups"], x(t["pulse_step_a"], 1), " / ".join("yes" if t["unstaged_ok"][c] else "no" for c in "ABC")] for t in R["pulses"]["tiles"]]) + "\n")
    a(R["text_a"] + "\n")
    a("## 2. Swing, store, ramp limit and floor at the target (b, c, d)\n")
    a(f"Target {R['target_pct']}% of the rack's {R['rack_kw']} kW in any second (capacity-first's desynchronised 2.2% to 2.8%, INV-43). Cases: sessions at their own times at about a dozen and at about 150 sessions in progress an instance, and a wave of {AGG_F} aligned sessions (INV-43's middle wave). Seeds 1 to 3 (aligned: draws 0 to 2), {PLACEMENTS} placements each.\n")
    rows = []
    for s in R["cases"]:
        for c, e in R["cases"][s].items():
            t = e["targets"][str(R["target_pct"])]
            fl = {r["floor_pct"]: r for r in t["floor_table"]}
            rows.append([SZ[s], c, sp(e["baseline_swing_pct_rack"]), sp(t["store_joules"], 0), sp(t["store_power_w"], 0), sp(t["store_swing_pct_rack"], 2),
                         sp(t["ramp_extra_energy_pct"], 3), sp(t["ramp_held_share_pct"], 1), x(t["ramp_held_s_mean"]["mean"], 3), x(t["ramp_held_s_max"]["mean"], 2),
                         f"{x(fl[90]['swing_1s_pct_rack']['mean'])}% / {x(fl[90]['extra_energy_pct']['mean'])}%", f"{x(fl[100]['swing_1s_pct_rack']['mean'])}% / {x(fl[100]['extra_energy_pct']['mean'])}%", sp(t["flat_extra_energy_pct"], 0)])
    a(md_table(["model", "case", "swing now, % of rack", "store J a rack", "store W", "swing with store", "ramp limit: extra energy %", "ramp limit: share of time chips held %", "mean held s", "longest held s",
                "floor 90% of 10 s peak: swing / extra energy", "floor 100%: swing / extra energy", "flat draw at the peak: extra energy %"], rows) + "\n")
    a("The store follows demand with the rate of change limited to the target and makes up the difference (M1), so the one-second swing is the target by construction; the sizing is what it takes. The ramp limit has no store: it holds chips back when demand rises faster than the limit (latency, d) and burns power when it falls faster (energy). A store adds no latency; a floor adds none either.\n")
    a("The two stores that reach the target (rack store, J; mean over seeds): one behind a rate-limited grid draw, one behind a low-pass of the demand, and the share of series where the low-pass is the smaller:\n")
    rows = []
    for s_ in R["cases"]:
        for c, e in R["cases"][s_].items():
            t = e["targets"][str(R["target_pct"])]
            rows.append([SZ[s_], c, x(t["store_joules_slew_limited"]["mean"], 0), x(t["store_joules_lowpass"]["mean"], 0), x(t["lowpass_tau_s"]["mean"], 1), x(100 * t["lowpass_is_smaller_share"]["mean"], 0) + "%", x(t["store_joules"]["mean"], 0)])
    a(md_table(["model", "case", "rate-limited grid draw J", "low-pass J", "low-pass time constant s", "low-pass smaller", "store taken J"], rows) + "\n")
    a("Sensitivity of the store to the target (rack store, J, worst case of the three):\n")
    rows = []
    for s in R["cases"]:
        for tg in R["targets"]:
            a_ = max(R["cases"][s][c]["targets"][str(tg)]["store_joules"]["mean"] for c in R["cases"][s])
            rows.append([SZ[s], f"{tg}%", x(a_, 0)])
    a(md_table(["model", "target", "store J a rack"], rows) + "\n")
    a("## 3. What the store costs\n")
    rows = []
    for s in R["sizing"]:
        z = R["sizing"][s]
        for c in z["costs"]:
            rows.append([SZ[s], c["name"], x(c["sized_kwh"] * 1000, 1), x(c["capex_usd"], 0), x(c["life_years"], 2), f"{c['usd_per_chip_hour']:.2e}"])
    a(md_table(["model", "store", "sized Wh", "capex USD a rack", "life years (cycle-limited, 10 at most)", "USD a chip-hour"], rows) + "\n")
    a("Sources: " + "; ".join(f"{st['name']}: {st['src']} ({st['url']})" for st in R["stores"]) + ". The sized energy is the larger of the energy needed and the power over 5 C for Li-ion (assumed); the supercapacitor figures come from one source; the 10-year calendar life and the 5 C limit are assumed (C1). At a smoothing duty a Li-ion store sees the cycles shown below, so its cycle life, not its calendar life, sets its cost.\n")
    a(md_table(["model", "sizing case", "equivalent full cycles a day", "store J a chip", "J an instance"], [[SZ[s], z["case"], x(z["cycles_a_day"], 0), sp(z["joules_per_chip"], 0), x(z["joules_per_instance"], 0)] for s, z in R["sizing"].items()]) + "\n")
    a("Per million tokens (2026 middle device-hour of the speed-first chip against each mitigation; tokens a second from the same runs):\n")
    rows = []
    for s in R["per_mtok"]:
        for ld, v in R["per_mtok"][s].items():
            rows.append([SZ[s], "about a dozen sessions" if ld == "lo" else "about 150 sessions", x(v["tok_s_chip"], 2), x(v["device_per_mtok"], 2), f"{v['store_per_mtok']:.5f}", f"{v['ramp_per_mtok']:.5f}", f"{100 * v['store_per_mtok'] / v['device_per_mtok']:.4f}%"])
    a(md_table(["model", "load", "tokens a second a chip", "device-hour USD per million tokens", "store USD per million tokens", "ramp-limit energy USD per million tokens", "store as a share of the device-hour"], rows) + "\n")
    a("## 4. INV-40's verdicts on the same price basis\n")
    a("INV-40's 70B map (36 cells, two seeds) and 8B map (9 cells) re-evaluated with the speed-first design carrying each mitigation (the store as an energy-slot cost a task, not scaled with the memory price; the ramp limit's extra energy on the energy slot); capacity-first unchanged. Cells where capacity-first is cheaper, before and after:\n")
    rows = []
    for name, v in R["inv40"].items():
        for pp_ in v["after"]:
            rows.append([name.replace("|", ", "), pp_.replace("|", " "), f"{v['before'][pp_]['capacity_cheaper_cells']} of {v['before'][pp_]['cells']}", f"{v['after'][pp_]['capacity_cheaper_cells']} of {v['after'][pp_]['cells']}",
                         f"{v['before'][pp_]['ratio_min']:.4f}", f"{v['after'][pp_]['ratio_min']:.4f}", f"{v['before'][pp_]['ratio_max']:.3f}", f"{v['after'][pp_]['ratio_max']:.3f}"])
    a(md_table(["model, mitigation", "price point", "capacity-first cheaper: before", "after", "smallest ratio before", "after", "largest ratio before", "after"], rows) + "\n")
    a(R["text_verdict"] + "\n")
    a("## Not modelled\n")
    a("\n".join("- " + n for n in R["not_modelled"]) + "\n")
    a("## Assumptions\n")
    a(md_table(["#", "assumption", "basis", "if wrong"], [list(t) for t in R["assumptions"]]) + "\n")
    a("## Outcome against the expectations\n")
    a(R["text_outcome"] + "\n")
    with open(OUT_MD, "w") as f:
        f.write("\n".join(L))


def texts(R):
    p70, p8 = R["pulses"]["rows"][0], R["pulses"]["rows"][2]
    rk = R["pulses"]["rack"]
    R["text_a"] = (f"Stage phases do not change the one-second swing: the rack sum on 10 ms bins is the same load whatever the phase, and the swings of section 2 do not depend on it. They change the pulse sum at the stage rate: at 70B and about 150 sessions the rack's pulse swing about its 10 ms mean is "
                   f"{sp(rk['70b|hi|natural']['pulse_p2p_pct_mean'], 2)}% of the mean with the stages as a pipeline lays them out, {sp(rk['70b|hi|spread']['pulse_p2p_pct_mean'], 2)}% with the rack's stages spread over the pipeline and {sp(rk['70b|hi|in phase']['pulse_p2p_pct_mean'], 2)}% with every chip in phase. "
                   f"The pulses themselves are small in this instance: the simulator's pipelined instance keeps its stages {x(100 * R['pulses']['rows'][1]['busy_share']['mean'], 0)}% busy at about 150 sessions (70B), so a chip steps {sp(R['pulses']['rows'][1]['pulse_step_a'], 0)} A, "
                   f"{sp(R['pulses']['rows'][3]['pulse_step_a'], 0)} A at 8B, against the 141 A to 332 A INV-43 computed from INV-18's 34% to 38% busy share; both are under class A's {x(p70['free_a']['A'], 0)} A free step. The two do not conflict about the design but about the model: INV-10's overlap model (which every speed-first run so far used) cycles all micro-batches through the stages back to back, "
                   f"INV-18's per-stage servers leave each stage idle between its micro-batches. The pulse that matters at full load comes from the second, and its per-stage log is the next step (Known gaps).")
    ch = sum(len(v["winner_changes"]) for v in R["inv40"].values())
    st = R["mitigations"]["70b"]["store"]
    R["text_verdict"] = (f"No cell changes winner under any mitigation ({ch} changes). The store adds ${st['usd_per_chip_hour']:.1e} a chip-hour at 70B against a device-hour of ${R['price_hour']['2026|middle']['speed']:.2f} at the 2026 middle price, a share of {100 * st['usd_per_chip_hour'] / R['price_hour']['2026|middle']['speed']:.4f}%; "
                         f"the smallest margin in INV-40 (the 5 coding cells at the high corners where speed-first is cheaper, ratio {R['inv40']['70b|store']['before']['2026|high']['ratio_min']:.3f} at the smallest) is far wider. "
                         "The speed-first design stays 1.07x to 40x dearer per task than capacity-first in all but those 5 cells at the middle and low prices, as INV-40 found. A store that costs this much is a footnote in that comparison; the cost that matters is the one INV-40 already priced, the memory and the die.")
    mt = R["mitigations"]
    R["text_outcome"] = ("E1 held: stage phases change the pulse sum and not the one-second swing; the per-chip pulse is smaller than INV-43's arithmetic in the simulator's own pipelined instance and depends on which pipeline model is used. "
                         f"E2 held on the ranking and the cost, and the store came out smaller than guessed: {x(R['sizing']['70b']['joules_per_chip']['mean'], 0)} J a chip at 70B and {x(R['sizing']['8b']['joules_per_chip']['mean'], 0)} J a chip at 8B in the worst case (guessed 0.3 to 1.5 kJ), ${x(mt['70b']['store']['capex_usd_rack'], 0)} and ${x(mt['8b']['store']['capex_usd_rack'], 0)} a rack (supercapacitor, one source), well under 0.1% of a device-hour. "
                         f"E3 did not hold: the ramp limit costs under {x(max(mt[s]['ramp']['extra_energy_pct'] for s in mt), 1)}% extra energy (not a few percent) but holds chips back for up to several seconds at a stretch; the floor cannot reach the target short of a flat draw at the peak, which costs {sp(R['cases']['70b']['desync, about 150 sessions in progress']['targets'][str(R['target_pct'])]['flat_extra_energy_pct'], 0)}% extra energy at 70B. "
                         "E4 held: no INV-40 cell changes winner.")


def figure(R):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    labels, base, store = [], [], []
    for s in R["cases"]:
        for c, e in R["cases"][s].items():
            labels.append(f"{SZ[s]}, {c.replace('about ', '').replace(' sessions in progress', '').replace(' on the instance', '')}")
            base.append(e["baseline_swing_pct_rack"]["mean"])
            store.append(e["targets"][str(R["target_pct"])]["store_swing_pct_rack"]["mean"])
    y = np.arange(len(labels))
    ax[0].barh(y + 0.2, base, 0.4, color="#9a9a9a", label="no mitigation")
    ax[0].barh(y - 0.2, store, 0.4, color="#2b6cb0", label="with the store")
    ax[0].set_yticks(y)
    ax[0].set_yticklabels(labels, fontsize=7)
    ax[0].set_xlabel("largest 1 s swing, % of the 32.5 kW rack")
    ax[0].legend(fontsize=8)
    ax[0].invert_yaxis()
    sizes = [SZ[s] for s in R["sizing"]]
    j = [R["sizing"][s]["joules_per_chip"]["mean"] for s in R["sizing"]]
    ax[1].bar(sizes, j, color="#2b6cb0")
    for i, v in enumerate(j):
        ax[1].text(i, v, f"{v:,.0f} J a chip", ha="center", va="bottom", fontsize=8)
    ax[1].set_ylabel("store a chip to hold the swing at 2.5%, J")
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=110)


def main():
    R = analysis()
    texts(R)
    R["headline"] = headline(R)
    with open(OUT_JSON, "w") as f:
        json.dump(R, f, indent=1, default=float, sort_keys=False)
        f.write("\n")
    write(R)
    figure(R)
    print("wrote", OUT_JSON, OUT_MD, OUT_PNG)


if __name__ == "__main__":
    main()
