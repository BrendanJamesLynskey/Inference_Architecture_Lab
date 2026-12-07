"""Tests for scripts/inv47b_step_trace.py (INV-47b)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv47b_step_trace as g  # noqa: E402


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D))
    assert open(g.OUT_MD).read() == g.render(D)


def test_terms_add_up_to_the_step_and_to_the_runs_time_per_token():
    for k, t in g.ld(g.RAW_TRACE).items():
        s = sum(t[x] for x, _ in g.TERMS)
        assert abs(s - t["step_mixed_ms"]) < 1e-6, k
        assert abs(t["tpot_ms_p50"] - t["step_mixed_ms"]) < 1e-3, k          # nothing else is on one session's path


def test_the_default_sweep_point_is_the_trace():
    tr, sw = g.ld(g.RAW_TRACE), g.ld(g.RAW_SWEEP)
    for z in g.SIZES:
        for d in g.DES:
            assert abs(sw[f"{z}/{d}/5us"]["tok_s_user_p50"] - tr[f"{z}/{d}"]["tok_s_user_p50"]) < 1e-9


def test_crossover_is_where_the_steps_meet():
    tr = g.ld(g.RAW_TRACE)
    a, b = tr["70b/speed"], tr["70b/b200"]
    x = g.crossover_us(a, b)
    at = lambda t: t["step_mixed_ms"] + t["allreduce_latency_ms"] * (x / t["link_latency_us"] - 1)   # noqa: E731
    assert abs(at(a) - at(b)) < 1e-9


def test_only_latency_terms_move_in_the_sweep():
    sw = g.ld(g.RAW_SWEEP)
    a, b = sw["70b/speed/5us"], sw["70b/speed/1us"]
    for k in ("roofline_ms", "hops_ms", "step_overhead_ms", "allreduce_bandwidth_ms"):
        assert abs(a[k] - b[k]) < 1e-12 or k == "hops_ms"
    assert abs(b["allreduce_latency_ms"] * 5 - a["allreduce_latency_ms"]) < 1e-9
