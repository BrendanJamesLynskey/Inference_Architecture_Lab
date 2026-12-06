"""Tests for scripts/inv33_dram_supply_outlook.py (INV-33, RQ-27): the committed files reproduce and the price table follows from its anchors."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv33_dram_supply_outlook as g  # noqa: E402


def test_reproduces_committed_json_md_svg():
    D = g.build()
    on_disk = json.load(open(g.OUT_JSON))
    assert on_disk == json.loads(json.dumps(D, sort_keys=True))
    assert open(g.OUT_MD).read() == g.render(on_disk)
    assert open(g.OUT_SVG).read() == g.timeline_svg(on_disk)


def test_every_forecast_names_a_known_source_and_a_segment():
    ids = {s["id"] for s in g.SOURCES}
    for f in g.F:
        assert f[7] in ids and f[0] in g.SEGMENTS


def test_ranges_are_ordered_and_statused():
    T = g.price_table()
    for m in T:
        for y in g.YEARS:
            e = T[m][y]
            lo, mid, hi = e["values"]
            assert lo <= mid <= hi, (m, y)
            assert len(e["status"]) == 3 and set(e["status"]) <= {"cited", "derived", "assumed"}
            assert all(e["basis"])


def test_2027_ddr5_middle_matches_the_analyst_level_it_is_built_on():
    # GF Securities' path (+6%, +3%, 0%, 0%) from the Q4 2026 level is the one the 2027 middle uses
    avg, ex = g.path_avg(100.0, [0.06, 0.03, 0.0, 0.0])
    assert abs(avg - 100 * (1.06 + 1.06 * 1.03 * 3) / 4) < 1e-9 and abs(ex - 109.18) < 1e-9


def test_anchors_are_unit_conversions():
    assert abs(g.A["hbm3e_factory_gate"] - 300 / 36) < 1e-12
    assert abs(g.A["ddr5_rdimm_contract"] - 28.125) < 1e-12


def test_inv29_default_memory_prices_unchanged_by_the_new_argument():
    import die_cost as dc
    ch = g.g29.make("hbm-4", 350.0, "7")
    assert dc.chip_cost(ch, dc.MID)["total"] == dc.chip_cost(ch, dc.MID, mem=None)["total"]


def test_node_smaller_than_memory_choice_in_every_year():
    H = g.build()["die_cost"]["held_by_year"]
    assert all(h["holds_all_crossed"] for h in H.values())
