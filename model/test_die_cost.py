"""Tests for model/die_cost.py (INV-29): the textbook examples of Hennessy and Patterson 6th ed. section 1.6 reproduce.

run: pytest model/test_die_cost.py
"""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import die_cost as dc  # noqa: E402


def test_dies_per_wafer_textbook():
    # H&P 1.6: a 300 mm wafer, die 1.5 cm on a side gives 270 dies, 1.0 cm on a side gives 640
    assert round(dc.dies_per_wafer(225.0)) == 270
    assert round(dc.dies_per_wafer(100.0)) == 640


def test_good_dies_textbook_effective_n():
    # H&P print N = 12 and good dies of 120 and 444; those two figures follow from N of about 8 (the 28 nm range, 7.5 to 9.5).
    assert round(dc.good_dies(225.0, 0.047, 8)) == pytest.approx(120, abs=1)
    assert round(dc.good_dies(100.0, 0.047, 8)) == pytest.approx(444, abs=1)


def test_good_dies_with_printed_n_differs_from_the_book():
    # the formula with the printed N = 12 gives 81 and 369, not 120 and 444: recorded in the report as a textbook inconsistency
    assert dc.good_dies(225.0, 0.047, 12) == pytest.approx(80.8, abs=0.5)
    assert dc.good_dies(100.0, 0.047, 12) == pytest.approx(368.9, abs=0.5)


def test_yield_limits():
    assert dc.die_yield(100.0, 0.0, 3) == 1.0
    assert dc.murphy_yield(100.0, 0.0) == 1.0
    assert 0 < dc.die_yield(800.0, 0.1, 3) < dc.die_yield(100.0, 0.1, 3) < 1


def test_negative_binomial_tends_to_poisson():
    x = 0.4
    assert dc.die_yield_nb(100.0, x, 1e5) == pytest.approx(math.exp(-x), rel=1e-3)


def test_cost_per_good_die_scales_with_wafer_cost():
    a = dc.cost_per_good_die(10000, 300, 0.1, 3)
    assert dc.cost_per_good_die(20000, 300, 0.1, 3) == pytest.approx(2 * a)


def test_over_reticle_is_infeasible():
    c = dc.Chip("big", 700.0, "hbm3e", 96, "cowos", 0.0, "7")
    assert dc.chip_cost(c, node="7")["feasible"]
    assert not dc.chip_cost(dc.Chip("huge", 900.0, "hbm3e", 96, "cowos"), node="7")["feasible"]


def test_corners_are_ordered():
    c = dc.Chip("cap", 350.0, "hbm3e", 96, "cowos", 0.0, "7")
    lo, mid, hi = (dc.chip_cost(c, i)["total"] for i in (0, 1, 2))
    assert lo < mid < hi


def test_price_anchor():
    h = dc.h100_reference()
    assert dc.price_per_hour(h) == pytest.approx(3.0)
    assert dc.chip_cost(h)["area_mm2"] == pytest.approx(814.0)
