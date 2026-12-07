"""Tests of the INV-43 post-processing (no simulation): the memory-rail staging model follows its assumptions, per-instance draws are distinct, and the committed write-up is reproduced."""
import json
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv43_memory_staging_speed_rack_draws as m  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")


def test_vddq_carries_the_same_watts_at_a_lower_voltage_so_more_amps():
    r = m.mem_rail_defs()
    assert abs(r["VDDQL 0.4 V"]["amps_per_memory_amp"] - 0.4 * 1.1 / 0.4) < 1e-12
    assert abs(r["VDDC 1.1 V"]["amps_per_memory_amp"] - 0.6) < 1e-12
    # the two supplies carry the whole memory power: watts add up
    tot = r["VDDC 1.1 V"]["full_scale_a"] * 1.1 + r["VDDQL 0.4 V"]["full_scale_a"] * 0.4
    assert abs(tot - r["single 1.1 V supply"]["full_scale_a"] * 1.1) < 0.2
    # tolerance window scales with the voltage: the 0.4 V rail has the smaller band
    assert r["VDDQL 0.4 V"]["dyn_mv"] < r["single 1.1 V supply"]["dyn_mv"]
    assert abs(r["single 1.1 V supply"]["dyn_mv"] - 0.4 * 2 * 0.03 * 1.1 * 1e3) < 1e-6


def test_a_step_below_the_free_step_needs_no_staging_and_a_faster_class_stages_less():
    rail = m.mem_rail_defs()["VDDQL 0.4 V"]
    fa = m.free_a("A", rail)
    assert m.staged_us("A", rail, 0.9 * fa) == 0.0
    big = 3 * fa
    ta, tb, tc = (m.staged_us(c, rail, big) for c in "ABC")
    assert ta > tb >= tc >= 0.0
    assert m.free_a("B", rail) > fa
    # the staged ramp keeps the deficit within the allowance
    g = m.reg("A", rail)
    t = m.staged_us("A", rail, big) * 1e-6
    assert m.pdn.q_deficit(big, t, g["t_d"], g["s_dn"]) <= g["c_have"] * g["dv"] * 1.001


def test_staging_rows_cover_every_event_rail_and_class_and_energy_is_half_v_i_t():
    S = m.staging_analysis()
    assert len({(r["event"], r["stat"], r["rail"], r["cls"]) for r in S["rows"]}) == len(S["rows"])
    for r in S["rows"]:
        rail = S["rails"][r["rail"]]
        assert abs(r["energy_mj"] - r["step_a"] * rail["vout"] * r["staged_us"] * 1e-6 / 2 * 1e3) < 1e-3
        assert r["needs_staging"] == (r["staged_us"] > 0)


def test_pool_draws_are_taken_without_replacement_until_the_pool_runs_out():
    class T:
        def __init__(self):
            self.pool = [(d, i) for d in range(12) for i in (0, 1)]
            self.log = []

        def meta(self, size, kind, p, seed):
            return dict(chips=3)

        def burst_pool(self, size, k):
            return self.pool

        def burst(self, size, k, d, inst):
            self.log.append((d, inst))
            return np.full(int(m.WIN_S / m.DT) + 3000, 100.0 + d + 0.1 * inst)

        def steady(self, size, c, seed):
            return np.full(int(m.WIN_S / m.DT) + 3000, 100.0)

    t = T()
    m.rack_series43(t, "70b", 8, 23, random.Random(1))
    assert len(t.log) == 23 and len(set(t.log)) == 23          # 23 instances, 23 distinct instance traces of the 24
    t2 = T()
    t2.pool = t2.pool[:12]                                      # a pool smaller than the rack repeats traces
    m.rack_series43(t2, "70b", 1, 23, random.Random(1))
    assert len(t2.log) == 23 and len(set(t2.log)) == 12


def test_committed_writeup_is_reproduced():
    j = json.load(open(os.path.join(RES, "inv43_memory_staging_speed_rack_draws.json")))
    assert j["schema"] == "inv43/1"
    md = open(os.path.join(RES, "inv43_memory_staging_speed_rack_draws.md")).read()
    assert j["headline"] in md
    for size, rec in j["rack"].items():
        for v in rec["aligned"].values():
            assert v["sessions_aligned"] == v["k"] * v["M"]
    for size, rows in j["rack_fanout"].items():
        for F_, v in rows.items():
            pts = [x for x in j["rack"][size]["aligned"].values() if x["sessions_aligned"] == int(F_)]
            assert v["swing_pct_mean"] == max(x["swing_1s_pct_mean"] for x in pts)
    # the staged ramp is never longer on a faster class
    for r in j["staging"]["rows"]:
        pass
    by = {}
    for r in j["staging"]["rows"]:
        by.setdefault((r["event"], r["stat"], r["rail"]), {})[r["cls"]] = r["staged_us"]
    for v in by.values():
        assert v["A"] >= v["B"] >= v["C"]
