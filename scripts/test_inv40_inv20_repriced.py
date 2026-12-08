"""Tests for INV-40: INV-20's speed-first against capacity-first map repriced with INV-33's memory tables."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv40_inv20_repriced as m  # noqa: E402
import inv33_dram_supply_outlook as g33  # noqa: E402


def test_rule_reproduces_inv20_and_inv24():
    R = m.build()
    s = R["sizes"]["70b"]["summary"]["rule"]
    inv20 = json.load(open(os.path.join(m.RES, "inv20_crossover_map.json")))["sizes"]["70b"]["summary"]
    assert abs(s["ratio_min"] - inv20["cost_ratio_min"]) < 1e-9 and abs(s["ratio_max"] - inv20["cost_ratio_max"]) < 1e-9
    assert s["capacity_cheaper_cells"] == inv20["cost_capacity_wins"] == 36 and R["simulated_runs"] == 0
    inv24 = json.load(open(os.path.join(m.RES, "inv24_usage_mix.json")))["capacity_vs_speed"]["70b"]
    for r in R["inv24"]:
        if r["size"] == "70b" and not r["no_pair"]:
            assert abs(r["rule"]["ratio"] - inv24[r["preset"]]["cost_ratio"]) < 1e-9, r["preset"]


def test_reproduces_committed_json_md():
    R = m.build()
    on_disk = json.load(open(m.OUT_JSON))
    assert on_disk == json.loads(json.dumps(R, sort_keys=True))
    assert open(m.OUT_MD).read() == m.render(on_disk)


def test_memory_price_moves_only_the_price():
    R = m.build()
    p = R["usd_per_device_hour"]
    assert p["2026|low"]["capacity"] < p["2026|middle"]["capacity"] < p["2026|high"]["capacity"]
    # four stacks against one: the capacity-first hour grows faster than the speed-first hour as HBM gets dearer
    assert p["2026|high"]["capacity"] / p["2026|high"]["speed"] > p["2026|low"]["capacity"] / p["2026|low"]["speed"]
    cells = R["sizes"]["70b"]["cells"]
    assert all(c["at"]["2026|high"]["ratio"] < c["rule"]["ratio"] for c in cells)


def test_lpddr5x_2026_middle_is_thirteen_dollars_and_ordered():
    T = g33.price_table()
    lo, mid, hi = T["lpddr5x"][2026]["values"]
    assert mid == 13.0 and lo <= mid <= hi and T["lpddr5x"][2026]["status"][1] == "derived"


def test_no_first_person_plural():
    text = open(m.OUT_MD).read().lower()
    assert not re.search(r"\b(we|our|us)\b", text)
