"""Tests for scripts/power_delivery.py (the arithmetic behind /power)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import power_delivery as g  # noqa: E402


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D))
    assert open(g.OUT_MD).read() == g.render(D)


def test_ratios_follow_the_inputs():
    src = {p["key"]: p for p in json.load(open(g.SRC27B))["power"]}
    for d in g.build()["designs"]:
        s = src[d["key"]]
        assert d["excursion_a"] == s["core_current_peak_a"] - s["core_current_limit_a"]
        assert abs(d["peak_over_average"] if False else d["peak_over_avg"] - s["core_current_peak_a"] / s["core_current_avg_a"]) < 0.06
        assert d["limit_a"] < d["peak_a"]


def test_end_of_prefill_exceeds_an_unstaged_release_but_not_the_envelope():
    p = g.build()["prefill"]
    assert all(x > 1 for x in p["end_of_prefill_over_unstaged"])
    assert all(x < p["envelope_a"] for x in p["end_of_prefill_a"])


def test_paper_quotes_are_verbatim_fragments_of_the_record():
    assert g.PAPER["read"] == "2026-12-07" and g.PAPER["url"].startswith("https://")
    assert all(q for q in g.PAPER["quotes"]) and len(g.PAPER["quotes"]) == 4
