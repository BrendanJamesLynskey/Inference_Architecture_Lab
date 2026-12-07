"""Tests of the INV-48 post-processing (no simulation): the repricing matches INV-40's for the baselines, the hybrid is priced as the speed-first chip, the write-up keeps the
expectations as committed, and the committed result agrees with its own tables."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv48_hybrid_sram_kv as m  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv48_hybrid_sram_kv.json")))
I40 = json.load(open(os.path.join(RES, "inv40_inv20_repriced.json")))


def test_hybrid_with_one_stack_is_priced_as_the_speed_first_chip_and_more_stacks_cost_more():
    p = R["usd_per_device_hour"]["2026|middle"]
    assert p["hyb-hbm1"] == p["speed"] and p["hyb-hbm1"] < p["hyb-hbm2"] < p["hyb-hbm4"]
    assert p["capacity"] > p["speed"]


def test_speed_first_over_capacity_first_agrees_with_inv40_on_the_shared_seeds():
    inv40 = {c["cell"]: c["at"]["2026|middle"]["seed_ratios"] for c in I40["sizes"]["70b"]["cells"]}
    for c in R["cells"]:
        if c["cell"] in inv40:
            ours = [v for k, v in sorted(c["at"]["2026|middle"]["speed"]["ratio_seeds"].items()) if k in ("1", "2")]
            assert all(math.isclose(a, b, rel_tol=1e-6) for a, b in zip(ours, inv40[c["cell"]])), c["cell"]


def test_cost_reprices_capital_only():
    rec = dict(usd_per_task=1.0, meets_target=True, usd_capital=0.9, usd_energy=0.1, rule_usd_per_hour=2.0)
    assert m.cost(rec, 2.0) == 1.0 and math.isclose(m.cost(rec, 4.0), 1.9)
    assert m.cost(dict(rec, meets_target=False), 2.0) is None


def test_chip_counts_are_sized_by_sram_capacity():
    assert R["chips"]["hyb-hbm1"]["70b"] == 160 and R["chips"]["speed"]["70b"] == 280


def test_step_trace_terms_add_up_and_the_link_term_leads_at_five_microseconds():
    for k, v in R["trace"].items():
        assert math.isclose(v["sum_of_terms_ms"], v["step_mixed_ms"], rel_tol=1e-6), k
    h = R["trace"]["70b/hyb-hbm1/5us"]
    assert h["allreduce_latency_ms"] > 0.8 * h["step_mixed_ms"]
    assert R["trace"]["70b/hyb-hbm1/1us"]["tok_s_user_p50"] > 3 * h["tok_s_user_p50"]


def test_expectations_were_committed_unchanged_and_the_write_up_lists_them():
    md = open(os.path.join(RES, "inv48_hybrid_sram_kv.md")).read()
    for e in m.EXPECTATIONS:
        assert e in md
    assert md.index("Expectations (committed before any run)") < md.index("## Answer")


def test_every_cell_ratio_is_the_geometric_mean_of_its_seed_ratios():
    for c in R["cells"]:
        for d, x in c["at"]["2026|middle"].items():
            rs = list(x.get("ratio_seeds", {}).values())
            if rs:
                assert math.isclose(x["ratio_to_capacity"], math.exp(sum(math.log(v) for v in rs) / len(rs)), rel_tol=1e-9)
