"""Tests for INV-36: INV-08's design points measured again with the bracketing probe and priced with INV-33's memory tables."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inv36_inv08_bracketed as m  # noqa: E402


def test_reads_the_copied_raw_json_and_reproduces():
    a, b = m.build(), m.build()
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert a["meta"]["n_brackets"] == len(json.load(open(m.RAW))["rows"])


def test_every_cell_has_a_cheapest_placement_and_a_gpu():
    R = m.build()
    assert len(R["cells"]) == 6
    for c in R["cells"]:
        assert c["headline"]["best_gpu"] and c["rule"]["best_gpu"] and c["headline"]["winner"] and c["old_inv08"]["winner"]


def test_repricing_at_the_rule_is_the_identity():
    R = json.load(open(m.RAW))
    r = next(x for x in R["rows"] if x.get("usd_per_task") and x["placement"] == "hbm-4")
    assert abs(m.repriced(r, r["usd_per_chip_hour"]) - r["usd_per_task"]) < 1e-9


def test_gpu_prices_do_not_move_with_memory():
    old = json.load(open(m.OLD))
    for key, (mt, j) in m.tables().items():
        assert m.usd_hour(old, "h100", 0.0, mt, j) == 3.0 and m.usd_hour(old, "b200", 0.0, mt, j) == 5.0


def test_hbm_price_rises_with_the_memory_corner():
    old = json.load(open(m.OLD))
    t = m.tables()
    lo, mid, hi = (m.usd_hour(old, "hbm-4", 0.0, *t[(2026, c)]) for c in m.CORNERS)
    assert lo < mid < hi


def test_findings_cover_the_decisions():
    R = m.build()
    ids = {f["id"] for f in R["findings"]}
    assert {"F1", "F1b", "F2", "F2b", "F2c", "F3", "F3b", "F4", "F5", "F6", "F7"} <= ids
    assert all(f["status"] in ("keeps its sign", "moves", "not re-tested", "not affected") for f in R["findings"])


def test_no_sram_placement_beats_the_best_gpu():
    R = m.build()
    assert all(c["rule"]["sram_to_gpu"] > 1 and c["headline"]["sram_to_gpu"] > 1 for c in R["cells"])
