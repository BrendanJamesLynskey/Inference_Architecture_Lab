"""Tests for scripts/inv29_roofline.py (INV-29 task 1)."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv29_roofline as g  # noqa: E402

SIM = os.environ.get("DISAGG_SIM_SRC", os.path.expanduser("~/Claude_sandbox/Disaggregated_Inference_Sim/src"))


def test_reproduces_committed_files():
    D = g.build()
    assert json.load(open(g.OUT_JSON)) == json.loads(json.dumps(D))
    assert open(g.OUT_MD).read() == g.render(D)


def test_decode_is_bandwidth_bound_and_prefill_is_not():
    for d in g.build()["designs"]:
        ph = d["phases"]
        assert ph["decode_1"]["binding"] == "memory bandwidth", d["id"]
        assert ph["decode_1"]["oi"] < 2.0
        assert ph["prefill"]["oi"] > 500
        if "decode_fit" in ph:
            assert ph["decode_fit"]["binding"] == "memory bandwidth", d["id"]


def test_attainable_never_exceeds_the_roof():
    for d in g.build()["designs"]:
        for k, p in d["phases"].items():
            if isinstance(p, dict) and "attainable_tflops" in p:
                assert p["attainable_tflops"] <= d["peak_tflops"] * g.FLOPS_EFF * (1 + 1e-9), (d["id"], k)


def test_measured_points_under_the_bandwidth_roof():
    D = g.build()
    bw = {d["id"]: max(v["bandwidth_tb_s"] for v in d["levels"].values()) for d in D["designs"]}
    for m in D["measured"]:
        assert m["achieved_tflops"] <= bw[m["design"]] * m["oi"] * 1.05, m


@pytest.mark.skipif(not os.path.isdir(SIM), reason="simulator not checked out beside this repository")
def test_shapes_match_the_simulator():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sim_hardware", os.path.join(SIM, "disagg_sim", "hardware.py"))   # the module alone: the package imports simpy
    hw = importlib.util.module_from_spec(spec)
    sys.modules["sim_hardware"] = hw
    spec.loader.exec_module(hw)
    LLAMA3_8B, LLAMA3_70B = hw.LLAMA3_8B, hw.LLAMA3_70B
    for key, m in (("8B", LLAMA3_8B), ("70B", LLAMA3_70B)):
        s = g.shape(g.MODELS[key])
        assert s["kv_per_token"] == pytest.approx(m.kv_bytes_per_token)
        assert s["matmul_params"] == pytest.approx(m.matmul_params, rel=0.02)
