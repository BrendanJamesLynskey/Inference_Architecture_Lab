"""Tests of the LINKS arithmetic (no simulation): the figures follow from the stated inputs and the committed JSON is reproduced."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import links_arithmetic as m  # noqa: E402


def test_chip_counts_follow_the_65_percent_rule():
    d = m.build()["fit"]["rule"]
    assert d["hbm4"]["70b"] == dict(bf16=3, fp8=2) and d["hbm4"]["8b"]["fp8"] == 1 and d["hbm4"]["mixtral"] == dict(bf16=2, fp8=1)
    assert d["hbm1"]["70b"]["fp8"] == 5 and d["hbm1"]["mixtral"]["bf16"] == 6


def test_allreduce_budget_and_bytes():
    t = m.build()["tp"]
    assert t["allreduces"]["70b"] == 160 and abs(t["budget_us"]["70b"] - 18.75) < 1e-9
    assert t["message_b"][1] == 16384 and t["message_b"][64] == 64 * 16384


def test_latency_dominates_at_batch_one():
    for r in m.build()["tp"]["classes"]:
        assert r["by_batch"]["1"]["share"] < r["by_batch"]["64"]["share"]


def test_disaggregation_rates():
    d = m.build()["disagg"]
    assert abs(d["rows"][2]["rate_gbs"] - 53.2) < 0.1 and abs(d["rows"][0]["rate_gbs"] - 1.1) < 0.1
    assert abs(d["park_each_way_ms"] - 55.5) < 0.1


def test_committed_json_is_reproduced():
    committed = json.load(open(m.OUT_JSON))
    assert json.loads(json.dumps(m.build(), sort_keys=True)) == committed
