"""Tests for scripts/inv28_agentic_scenario.py (INV-28)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv28_agentic_scenario as g  # noqa: E402


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D))
    assert open(g.OUT_MD).read() == g.render(D)


def test_ranks_and_spearman():
    r = g.ranks({"a": 1.0, "b": 2.0, "c": 3.0, "d": None})
    assert r == {"a": 1, "b": 2, "c": 3}
    assert g.ranks({"a": 1.0, "b": 2.0}, reverse=True) == {"b": 1, "a": 2}
    assert g.spearman({"a": 1, "b": 2, "c": 3}, {"a": 1, "b": 2, "c": 3}) == 1.0
    assert g.spearman({"a": 1, "b": 2, "c": 3}, {"a": 3, "b": 2, "c": 1}) == -1.0


def test_gmean_is_geometric():
    assert abs(g.gmean([1.0, 4.0]) - 2.0) < 1e-12


def test_prediction_file_precedes_results():
    P = json.load(open(g.PRED))
    assert P["committed_before_any_run"] is True and P["date"] == "2026-12-06"


def test_every_cost_is_a_run_that_met_the_rules():
    D = g.build()
    for grp in D["groups"]:
        for d, r in grp["rows"].items():
            if "usd_per_task" in r:
                assert r["slo_attainment"] >= D["meta"]["slo_target"], (grp["key"], d)
                assert r["status"] in ("bracketed", "unbracketed")
                if grp["scenario"] == "AGS-1U":
                    assert r["task_stretch"] <= D["meta"]["deadline_factor"] + 1e-9, (grp["key"], d)
            else:
                assert r["status"] == "no-pass"


def test_rank_one_is_the_cheapest():
    for grp in g.build()["groups"]:
        c = {d: r["usd_per_task"] for d, r in grp["rows"].items() if "usd_per_task" in r}
        assert grp["order_by_cost"][0] == min(c, key=c.get)
