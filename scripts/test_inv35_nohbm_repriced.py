"""Tests for INV-35: INV-26's no-HBM comparison repriced with INV-33's memory tables."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inv35_nohbm_repriced as m  # noqa: E402


def test_baseline_reproduces_inv26():
    R = m.build()
    S = R["summary"]
    assert 1.4 < S["baseline_8b_over_gpu"][0] < 1.6 and 2.2 < S["baseline_8b_over_gpu"][1] < 2.4
    assert 3.1 < S["baseline_70b_fp8_over_gpu"][0] < 3.3 and 7.1 < S["baseline_70b_fp8_over_gpu"][1] < 7.3


def test_no_hbm_never_beats_gpu_and_no_runs():
    R = m.build()
    assert R["simulated_runs"] == 0
    assert R["summary"]["no_hbm_beats_best_gpu"] == []
    assert R["summary"]["min_no_hbm_over_gpu"] > 1.0
