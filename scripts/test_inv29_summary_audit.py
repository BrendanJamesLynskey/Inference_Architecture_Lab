"""Tests for scripts/inv29_summary_audit.py (INV-29 task 5) and the geometric-mean fix in inv20."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv29_summary_audit as g  # noqa: E402


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D))
    assert open(g.OUT_MD).read() == g.render(D)


def test_gmean_of_ratios_is_reference_free():
    # H&P 1.8: the geometric mean of ratios equals the ratio of geometric means
    a, b = [2.0, 8.0, 4.0], [1.0, 2.0, 2.0]
    assert g.gmean([x / y for x, y in zip(a, b)]) == pytest.approx(g.gmean(a) / g.gmean(b))


def test_inv20_tool_share_rows_use_the_geometric_mean():
    d = json.load(open(os.path.join(g.RES, "inv20_corrected_crossover.json")))
    row = d["sizes"]["70b"]["tool_share"][0]
    assert "lat_saved_frac_gmean" in row and "lat_saved_frac_mean" not in row
    assert row["lat_saved_frac_min"] <= row["lat_saved_frac_gmean"] <= row["lat_saved_frac_max"]
