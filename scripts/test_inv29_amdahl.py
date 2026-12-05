"""Tests for scripts/inv29_amdahl.py (INV-29 task 2)."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv29_amdahl as g  # noqa: E402


def test_bound_formula():
    assert g.bound(0.5) == 2.0
    assert g.bound(0.0) == 1.0
    assert g.bound(1.0) == math.inf


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D, allow_nan=True))
    assert open(g.OUT_MD).read() == g.render(D)


def test_no_gain_exceeds_its_bound():
    D = g.build()
    for lv, b in D["baseline"].items():
        assert b["exceeded_time"] == 0 and b["exceeded_energy"] == 0, lv


def test_lever_in_the_stack_has_no_headroom():
    D = g.build()
    assert "prefix" in D["after_stack"] and D["after_stack"]["prefix"]["bound_time"]["max"] == 1.0
