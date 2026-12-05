"""Tests for scripts/inv29_die_cost.py (INV-29, RQ-21): the committed files reproduce and the verdict follows from the numbers."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv29_die_cost as g  # noqa: E402


def test_reproduces_committed_json():
    B = g.build()
    V = g.verdict(B)
    with open(g.OUT_JSON) as f:
        on_disk = json.load(f)
    assert on_disk["verdict"] == json.loads(json.dumps(V))
    assert on_disk["prices"] == json.loads(json.dumps(B["prices"]))


def test_md_reproduces():
    B = g.build()
    V = g.verdict(B)
    assert open(g.OUT_MD).read() == g.render(B, V)


def test_verdict_held_means_node_smaller_than_memory():
    V = g.verdict(g.build())
    assert V["held"]
    assert V["node_effect_ratio"]["max"] < V["memory_choice_simulated"]["min"]


def test_old_node_is_over_the_reticle():
    P = g.build()["prices"]
    assert all(not p["feasible"] for p in P if p["node"] == "12")
