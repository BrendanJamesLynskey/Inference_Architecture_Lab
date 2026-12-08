"""INV-56: sessions held with the KV parked in host memory against kept in HBM keep their pinned facts: every ratio is parked over kept in the same cell and seed at the same precision (8-bit weights,
8-bit KV, checked in the job configuration), the gain is at 90% tool share only, the KV precision is stated as the configuration has it, and the public files name no company."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv56_sessions_held as g  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv56_sessions_held.json")))
C = R["cells"]


def test_job_configuration_is_8_bit_weights_and_8_bit_kv():
    cc = R["meta"]["config_check"]
    assert (cc["weight_format"], cc["kv_format_in_job_config"], cc["tool_wait_kv"]) == ("fp8", "fp8", "adaptive")
    assert R["meta"]["kv_bytes_per_token"] == 2 * 80 * 8 * 128 * 1


def test_ratio_is_against_the_same_seed_native_run():
    for cell in g.CELLS:
        for lk, p in C[cell]["parked"].items():
            rs = []
            for s, x in p["seeds"].items():
                nat = C[cell]["native"][s]["sessions"]
                assert math.isclose(x["ratio_to_native"], x["sessions"] / nat, rel_tol=1e-9), (cell, lk, s)
                rs.append(x["ratio_to_native"])
            assert math.isclose(p["ratio_gm"], math.exp(sum(map(math.log, rs)) / len(rs)), rel_tol=1e-9)


def test_gain_only_at_90_percent_and_level_elsewhere():
    d = lambda cell: C[cell]["parked"]["def"]      # noqa: E731
    assert d(g.C90)["ratio_min"] > 1 + g.NOISE * 0.5 and 1.8 < d(g.C90)["ratio_gm"] < 2.3 and d(g.C90)["n_seeds"] == 3
    for cell in (g.C2, g.C50, g.MEAS):
        assert 1 / (1 + g.NOISE) <= d(cell)["ratio_min"] and d(cell)["ratio_max"] <= 1 + g.NOISE, cell


def test_ratio_rises_with_the_host_link_at_90_percent():
    p = C[g.C90]["parked"]
    assert p["slow"]["ratio_gm"] < p["def"]["seeds"]["1"]["ratio_to_native"] < p["fast"]["ratio_gm"]


def test_parking_moves_the_first_limit_at_90_percent():
    b = R["binding"]
    nat = b[f"{g.C90}|1|{g.NAT}"]["regained_by"]
    par = b[f"{g.C90}|1|cap-fp8-park-def-mid"]["regained_by"]
    assert "kvcap" in nat and "kvcap" not in par and {"bw", "flops"} & set(par)


def test_host_memory_is_terabyte_scale_per_instance_at_90_percent():
    h = C[g.C90]["host_memory_seed1_default"]
    assert 500 < h["gb_per_instance"] < 1500 and h["instances"] == 2


def test_public_files_name_no_company():
    bad = ("nvidia", "amd", "intel", "google", "openai", "anthropic", "tenstorrent", "rigpa")
    for f in ("inv56_sessions_held.md", "inv56_sessions_held.json", "inv56_expectations.md"):
        t = open(os.path.join(RES, f), encoding="utf-8").read().lower()
        assert not [w for w in bad if w in t], f
