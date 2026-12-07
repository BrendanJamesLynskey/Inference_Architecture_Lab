"""INV-49: the link-latency table is ordered, the all-reduce arithmetic is the ring's 2 (n - 1) steps, /links and the analysis read one table, and the result file keeps the
old (5 microsecond) figures beside the new ones."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv49_link_latency_default as g  # noqa: E402
import links_arithmetic as la  # noqa: E402

J = os.path.join(HERE, "..", "results", "investigation", "inv49_link_latency_default.json")


def test_levels_ordered_and_default_is_middle():
    for cls, v in la.LINK_STEP_US.items():
        assert len(v) == 3 and v[0] < v[1] < v[2], cls
    assert g.DEFAULT == "middle" and la.LEVELS[1] == "middle"
    assert la.LINK_STEP_US["scale-up-switch"] == (0.17, 0.4, 1.8)        # the simulator's hardware.LINK_LATENCY_US carries the same table (its test pins it)


def test_allreduce_is_two_n_minus_one_steps():
    for n, steps in ((2, 2), (4, 6), (7, 12), (8, 14)):
        assert abs(la.allreduce_us(0.4, n) - 0.4 * steps) < 1e-12
    # the measured all-reduces the table rests on, converted per ring step
    assert abs(2.3 / 14 - 0.17) < 0.01 and abs(2.37 / 6 - 0.4) < 0.01 and abs(11.0 / 6 - 1.8) < 0.05


def test_links_arithmetic_uses_the_table():
    d = json.load(open(os.path.join(HERE, "..", "results", "investigation", "links_arithmetic.json")))
    pre = [c for c in d["tp"]["classes"] if c["id"] == "preset"][0]
    assert abs(pre["alpha_us"] - la.allreduce_us(0.4, 4)) < 1e-9 and pre["step_us"] == 0.4
    st = d["sram_stage"]["cases"]
    assert [c["level"] for c in st] == ["low", "middle", "high"] and abs(st[1]["alpha_us"] - 4.8) < 1e-9


def test_result_keeps_old_numbers_in_history():
    d = json.load(open(J))
    assert d["default_level"] == "middle"
    cell = d["cost"]["70B shape t=0, 2% tool share"]["2026|middle"]
    assert "5us" in cell and "middle" in cell and "low" in cell and "high" in cell
    assert d["knees"]["5us"]["speed"]["alone_tok_s"] < 100 < d["knees"]["middle"]["speed"]["alone_tok_s"]
    assert cell["5us"]["speed"]["ratio_to_capacity"] > 1.0 > cell["middle"]["speed"]["ratio_to_capacity"]
