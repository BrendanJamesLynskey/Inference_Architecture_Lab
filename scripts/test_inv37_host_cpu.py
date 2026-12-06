"""Tests for INV-37: host-CPU starvation (RQ-28), post-processing of the simulator's runs."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inv37_host_cpu as m  # noqa: E402


def test_every_inv25_cell_with_a_capacity_is_run_in_the_main_variant_at_every_core_count():
    R = m.build()
    S = R["summary"]
    assert S["n_cells"] == 26
    main = S["by_variant"]["main"]
    assert sorted(main) == [4, 8, 16, 32, 64]
    assert all(b["cells"] == 26 for b in main.values())


def test_more_cores_never_lose_capacity_in_the_main_variant():
    R = m.build()
    keep = [R["summary"]["by_variant"]["main"][n]["keep"] for n in (4, 8, 16, 32, 64)]
    assert keep == sorted(keep) and keep[-1] == 26          # the 64-core run is its own reference


def test_stall_shares_are_fractions_and_work_is_positive():
    R = m.build()
    for c in R["cells"]:
        for v, byn in c["runs"].items():
            for n, r in byn.items():
                assert 0.0 <= r["stall_share"] < 1.0 and r["work_s_per_task"] > 0 and r["cores"] >= 1


def test_the_contradiction_rule_is_the_briefs():
    assert m.CONTRADICT == 0.10 and m.SLO == 0.90


def test_generator_is_deterministic():
    a, b = m.md(m.build()), m.md(m.build())
    assert a == b
