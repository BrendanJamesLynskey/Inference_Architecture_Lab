"""Tests of the INV-32 post-processing (no simulation): the current model follows the stated assumptions, the events are consistent with the logged rows and the committed write-up is reproduced."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv32_load_release as m  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")


def row(busy, ec, em, chips=1, b=1, pre=0, t0=0.0, n=1):
    return [t0, busy, busy, ec, em, chips, b, pre, 0, "m", n, t0 + busy * n]


def test_current_is_idle_plus_core_dynamic_over_rail_voltage():
    r = row(0.01, 1.0, 2.0, chips=2)
    # per chip: (1.0 + 0.3 x 2.0) / 2 over 0.01 s = 80 W dynamic; plus 52 W idle; over 0.75 V
    assert abs(m.current(r, 52.0, 0.3) - (52.0 + 80.0) / 0.75) < 1e-9
    # F = 0 drops the memory term, F = 1 takes all of it
    assert m.current(r, 52.0, 0.0) < m.current(r, 52.0, 0.3) < m.current(r, 52.0, 1.0)


def test_classes():
    assert m.classify(row(1, 1, 1, b=0, pre=5)) == "P"
    assert m.classify(row(1, 1, 1, b=3, pre=5)) == "M"
    assert m.classify(row(1, 1, 1, b=3, pre=0)) == "D"


def test_events_sizes_and_gaps():
    # a prefill step, a decode step right after it, then a 50 ms wait and a prefill again
    pre = row(0.1, 20.0, 1.0, b=0, pre=900, t0=0.0)
    dec = row(0.01, 0.1, 1.0, b=1, pre=0, t0=0.1)
    pre2 = row(0.1, 20.0, 1.0, b=0, pre=900, t0=0.16)
    cell = {"rows": [pre, dec, pre2]}
    ev, secs, rows = m.events(cell, "capacity", 0.3)
    kinds = [(e["cls"], e["frm"], e["to"], e["gap"]) for e in ev]
    assert ("down", "P", "D", "none") in kinds
    assert ("down", "D", "idle", "wait") in kinds and ("up", "idle", "P", "wait") in kinds
    pd = [e for e in ev if e["frm"] == "P" and e["to"] == "D"][0]
    assert abs(pd["di"] - (rows[0][12] - rows[1][12])) < 1e-9
    wake = [e for e in ev if e["cls"] == "up" and e["frm"] == "idle"][0]
    lim = m.limits("capacity")
    assert abs(wake["di"] - (rows[2][12] - lim["park_a"])) < 1e-9          # a wait of 10 ms or more parks the tiles
    assert secs > 0


def test_free_step_and_staging_are_consistent():
    for d in m.DESIGNS:
        fa = m.free_step(d, "A", "down")
        assert m.free_step(d, "B", "down") > fa and m.free_step(d, "C", "down") > m.free_step(d, "B", "down")
        assert m.free_step(d, "A", "up") > fa                              # a 12 V buck rises faster than it falls
        assert m.staged_us(d, "A", 0.9 * fa, "down") == 0.0
        assert m.staged_us(d, "A", 2 * fa, "down") > 0.0
        assert m.staged_us(d, "A", 4 * fa, "down") > m.staged_us(d, "A", 2 * fa, "down")


def test_harmonic_ratio_falls_with_slower_edges_and_lower_swing():
    a = m.harmonic_ratio(200.0, 100.0, 1e-6, "capacity")
    assert m.harmonic_ratio(200.0, 100.0, 11e-6, "capacity") < a
    assert m.harmonic_ratio(100.0, 100.0, 1e-6, "capacity") < a
    assert m.harmonic_ratio(200.0, 100.0, 1e-6, "capacity") / m.tolerable_at_peak_a("capacity") < 1e-3


def test_committed_results_are_reproduced():
    R = m.analysis()
    committed = json.load(open(os.path.join(RES, "inv32_load_release.json")))
    assert json.loads(json.dumps(R)) == committed
    for c in R["verdict_cells"]:
        assert c["pd_p95_capacity_a"] < c["envelope_a"]
    H = R["headline"]
    assert H["smaller_than_envelope"] == H["cells"] == 8
    for d, v in H["by_design"].items():
        assert v["pd_over_di_larger_in"] == 4
    for k, f in H["f_equal_step_and_release"].items():
        assert f is None or isinstance(f, str) or 0.0 < f < 1.0


def test_raw_is_the_simulators_step_log():
    raw = json.load(open(os.path.join(RES, "inv32_raw.json")))
    assert len(raw["cells"]) == 8
    for c in raw["cells"].values():
        for kind in ("light", "capacity"):
            k = c[kind]
            assert k["columns"][0] == "t0_s" and all(len(r) == len(k["columns"]) for r in k["rows"])
            assert sum(r[10] for r in k["rows"]) <= k["steps_total"]
