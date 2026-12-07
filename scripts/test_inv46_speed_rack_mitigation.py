"""Tests of the INV-46 post-processing (no simulation): the slew-limited grid draw obeys its limit, stores and floors behave, stage pulses come from the logged steps, and the committed result agrees with the expectations text."""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv46_speed_rack_mitigation as m  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")


def _series():
    p = np.full(6000, 3000.0)
    p[2000:4000] = 7000.0
    return p


def test_slew_limited_draw_never_moves_faster_than_the_limit_and_the_store_covers_the_gap():
    p = _series()
    r = 800.0
    g = m.slew_limited(p, r)
    assert np.abs(np.diff(g)).max() <= r * m.DT + 1e-9
    s = m.store_for(p, r)
    assert s["power_w"] > 0 and s["joules"] > 0
    cum = np.cumsum(p - g) * m.DT
    assert abs(s["joules"] - (cum.max() - cum.min())) < 1e-6
    # a faster limit needs a smaller store
    assert m.store_for(p, 4000.0)["joules"] < s["joules"]


def test_ramp_limit_holds_chips_on_rises_and_burns_on_falls():
    p = _series()
    q = m.ramp_limit(p, 800.0)
    assert q["held_share_pct"] > 0 and q["extra_energy_pct"] > 0
    assert q["held_s_max"] >= 4000 / 800 - 0.1                    # the 4 kW rise takes five seconds at 0.8 kW a second


def test_lowpass_store_sizes_up_with_the_time_constant():
    p = _series()
    a, b = m.lowpass_store(p, 1.0), m.lowpass_store(p, 5.0)
    assert b["joules"] > a["joules"] > 0
    assert np.isclose(a["grid"][0], p[0])


def test_stage_pulse_comes_from_the_logged_steps():
    # one step: 4 micro-batches over a 4 ms period, stages of 0.5 ms each, 10 W dynamic: a stage works 4 x 0.5 ms of the period
    rec = dict(stages=4, tp=1, steps=[[601.0, 0.0041, 4, 0.004, 0.0005, 0.0005, 0.0005, 10.0]])
    w = m.stage_wave(rec, 0)
    assert abs((w > 0).sum() * m.BIN_S - 4 * 0.0005) < 5 * m.BIN_S
    assert w.max() == 10.0
    w3 = m.stage_wave(rec, 3)
    first = np.flatnonzero(w3 > 0)[0] * m.BIN_S
    assert abs(first - 3 * 0.0005) < 5 * m.BIN_S                  # the last stage starts after the three before it


def test_store_cost_takes_the_larger_of_energy_and_power_and_cycle_life_limits_li_ion():
    c = {x["name"].split()[0]: x for x in m.store_costs(1000.0, 4000.0, 100.0)}
    sc = [x for x in m.store_costs(1000.0, 4000.0, 100.0) if x["name"].startswith("supercap")][0]
    assert abs(sc["capex_usd"] - max(1000 / 3.6e6 * 10000, 4.0 * 40)) < 1e-6
    li = [x for x in m.store_costs(1000.0, 4000.0, 100.0) if x["name"].startswith("stationary")][0]
    assert li["life_years"] < 1 and sc["life_years"] == m.LIFE_YEARS
    assert li["sized_kwh"] >= 4.0 / m.LI_C_MAX


def test_expectations_were_committed_unchanged_and_the_write_up_lists_them():
    md = open(os.path.join(RES, "inv46_speed_rack_mitigation.md")).read()
    for e in m.EXPECTATIONS:
        assert e in md
    assert md.index("Expectations (committed before any run)") < md.index("## Result")


def test_result_json_matches_its_headline_and_reaches_the_target():
    R = json.load(open(os.path.join(RES, "inv46_speed_rack_mitigation.json")))
    for s in ("70b", "8b"):
        for c, e in R["cases"][s].items():
            t = e["targets"][str(R["target_pct"])]
            assert t["store_swing_pct_rack"]["hi"] <= R["target_pct"] + 0.05
            assert t["store_joules"]["mean"] > 0
    assert sum(len(v["winner_changes"]) for v in R["inv40"].values()) == 0 or "changes" in R["headline"]
