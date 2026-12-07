"""Tests for scripts/inv47_latency_at_concurrency.py (INV-47)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv47_latency_at_concurrency as g  # noqa: E402


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D))
    assert open(g.OUT_MD).read() == g.render(D)


def test_expectations_are_kept_verbatim():
    md = open(g.OUT_MD).read()
    for e in g.EXPECTATIONS:
        assert e in md
    assert md.index("Expectations (committed before any run)") < md.index("## Question and answer")


def test_knee_rule():
    assert g.knee_of({1: True, 2: True, 4: True, 8: False}) == ("bracketed", 4, 8)
    assert g.knee_of({1: True, 2: True, 4: False, 8: True, 16: False, 32: False}) == ("bracketed", 8, 16)     # a stray miss at a small count is not a knee
    assert g.knee_of({1: True, 2: True}) == ("unbracketed", 2, None)
    assert g.knee_of({1: False, 2: False}) == ("no-pass", None, None)


def test_meets_applies_the_deadline_to_unattended_only():
    rec = {"slo_attainment": 0.95, "success_rate": 1.0, "latency_p50": 130.0}
    assert g.meets(rec, "AGS-1I", 100.0)
    assert not g.meets(rec, "AGS-1U", 100.0)
    assert g.meets(dict(rec, latency_p50=120.0), "AGS-1U", 100.0)
    assert not g.meets(dict(rec, slo_attainment=0.89), "AGS-1I", None)


def test_every_knee_is_a_run_that_met_the_target():
    D = g.build()
    for key, c in D["cells"].items():
        for s in c["seeds"]:
            if s["knee_n"] is None:
                assert s["status"] == "no-pass"
                continue
            k = s["at_knee"]
            assert k["attainment"] >= D["meta"]["slo_target"], (key, s["seed"])
            assert s["passes"][str(s["knee_n"])]
            if s["first_miss_n"] is not None:
                assert not s["passes"][str(s["first_miss_n"])]
                assert s["first_miss_n"] > s["knee_n"]
                assert all(not ok for n, ok in s["passes"].items() if int(n) >= s["first_miss_n"])


def test_cost_and_energy_come_from_the_knee_run():
    D = g.build()
    for key, c in D["cells"].items():
        k = c.get("at_knee")
        if k:
            lo, hi = k["usd_per_task_range"]
            assert lo <= k["usd_per_task"] <= hi
            assert k["sessions_per_usd_hour"] > 0 and k["sessions_per_kw"] > 0


def test_every_cell_has_three_seeds():
    D = g.build()
    for key, c in D["cells"].items():
        assert len(c["seeds"]) == 3, key
