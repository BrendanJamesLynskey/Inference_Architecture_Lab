"""Tests for scripts/inv29_dependability.py (INV-29 task 4)."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv29_dependability as g  # noqa: E402


def test_rate_from_llama3():
    assert g.RATE == pytest.approx(419 / (16384 * 54 * 24))
    assert 1 / (16384 * g.RATE) == pytest.approx(3.09, abs=0.02)      # a failure somewhere in the cluster about every three hours


def test_series_system():
    a = g.extra_cost(1, 100.0, 0.1, 1e-4, 0.5, 0.0)
    b = g.extra_cost(10, 100.0, 0.1, 1e-4, 0.5, 0.0)
    assert b["instance_mttf_h"] == pytest.approx(a["instance_mttf_h"] / 10)
    assert b["p_hit"] == pytest.approx(10 * a["p_hit"])


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D))
    assert open(g.OUT_MD).read() == g.render(D)
