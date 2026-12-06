"""Tests of the INV-42 post-processing (no simulation): the memory-rail model follows the stated assumptions, the rack series conserve energy, the metrics behave, and the committed write-up is reproduced."""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv42_memory_rail_rack_swings as m  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")


def row(busy, ec, em, chips=1, b=1, pre=0, t0=0.0, n=1):
    return [t0, busy, busy, ec, em, chips, b, pre, 0, "m", n, t0 + busy * n]


def test_memory_rail_is_standing_plus_dram_side_dynamic_over_rail_voltage():
    r = row(0.01, 1.0, 2.0, chips=2)
    core, mem, io = m.rails(r)
    dyn = (1 - m.F) * 2.0 / 2 / 0.01
    assert abs(mem - (m.MEM_BG_W + dyn) / m.V_MEM) < 1e-9
    assert abs(io - m.IO_SHARE * dyn / m.V_MEM) < 1e-9
    assert abs(core - (m.IDLE_W + (1.0 + m.F * 2.0) / 2 / 0.01) / m.V) < 1e-9


def test_memory_rail_floor_is_standing_power_and_never_parks():
    # decode (all memory traffic) then a 50 ms wait: the memory rail falls to its standing current, a larger step than the core rail's
    dec = row(0.01, 0.1, 1.0, b=1, pre=0, t0=0.0)
    pre = row(0.1, 20.0, 0.5, b=0, pre=900, t0=0.06)
    ev, secs, amps = m.rail_events({"rows": [dec, pre]})
    down = [e for e in ev if e["cls"] == "down" and e["to"] == "idle"][0]
    assert abs(down["mem"] - (amps[0][1] - m.MEM_BG_W / m.V_MEM)) < 1e-9
    wake = [e for e in ev if e["cls"] == "up" and e["frm"] == "idle"][0]
    assert abs(wake["mem"] - (amps[1][1] - m.MEM_BG_W / m.V_MEM)) < 1e-9


def test_chip_series_conserves_energy_and_idles_in_gaps():
    rows = [row(1.0, 100.0, 0.0, t0=0.0), row(1.0, 50.0, 0.0, t0=3.0)]      # busy 0-1 s, gap 1-3 s, busy 3-4 s
    p = m.chip_series({"rows": rows}, 0.0, 4.0, dt=0.01)
    assert len(p) == 400
    assert abs(p[:100].mean() - (m.IDLE_W + 100.0)) < 1e-6
    assert abs(p[120:280].mean() - m.IDLE_W) < 1e-6
    assert abs(p[300:400].mean() - (m.IDLE_W + 50.0)) < 1e-6
    # energy over the window = the sum of the rows' energy plus idle for the whole window
    assert abs(p.sum() * 0.01 - (m.IDLE_W * 4.0 + 150.0)) < 1e-6


def test_metrics_swing_is_largest_range_in_one_second_and_zero_for_flat():
    flat = np.full(int(m.WIN_S / m.DT), 1000.0)
    assert m.metrics(flat)["swing_1s_kw"] == 0.0
    p = flat.copy()
    p[int(100 / m.DT):] += 500.0                                               # one 500 W step at 100 s
    mm = m.metrics(p)
    assert abs(mm["swing_1s_kw"] - 0.5) < 1e-9
    assert abs(mm["swing_1s_pct_rack"] - 100 * 500.0 / (m.RACK_KW * 1e3)) < 0.06
    assert mm["swing_first_min_pct_rack"] == 0.0 and mm["swing_after_2min_pct_rack"] == 0.0     # the step is between the windows


def test_ramp_limit_never_lowers_power_and_costs_energy():
    p = np.concatenate([np.full(500, 2000.0), np.full(500, 1000.0)])
    q = m.ramp_limited(p, 0.5)
    assert (q >= p - 1e-9).all() and q.sum() > p.sum()
    assert m.ramp_limited(p, 1000.0).sum() - p.sum() < 1e-6                     # a very fast ramp-down is no limit at all


def test_storage_is_zero_for_a_flat_draw_and_grows_with_the_time_constant():
    flat = np.full(1000, 1000.0)
    assert m.storage_j_per_chip(flat, 10, 1.0) < 1e-9
    sq = np.tile(np.concatenate([np.full(100, 3000.0), np.full(100, 1000.0)]), 5)
    assert m.storage_j_per_chip(sq, 10, 10.0) > m.storage_j_per_chip(sq, 10, 1.0) > 0


def test_committed_writeup_is_reproduced():
    j = json.load(open(os.path.join(RES, "inv42_memory_rail_rack_swings.json")))
    assert j["schema"] == "inv42/1" and j["verdict"]["cells"] == 8
    md = open(os.path.join(RES, "inv42_memory_rail_rack_swings.md")).read()
    assert j["headline_text"] in md
    # every aligned case lists its sessions as k x M
    for rec in j["rack"].values():
        for v in rec["aligned"].values():
            assert v["sessions_aligned"] == v["k"] * v["M"]
    # the fan-out table's worst placement is the maximum over the tested placements of that F
    for size, rows in j["rack_fanout"].items():
        for F_, v in rows.items():
            pts = [x for x in j["rack"][size]["aligned"].values() if x["sessions_aligned"] == int(F_)]
            assert v["swing_pct_mean"] == max(x["swing_1s_pct_mean"] for x in pts)
