"""INV-53: speculative decoding on INV-52's like-for-like designs keeps its pinned facts: precision (8-bit weights, 8-bit KV cache) is read from the built job configuration, every ratio is against
capacity-first at the same weight precision and the same speculative setting and matches per seed, the no-speculation references are INV-52's and INV-51's brackets, the lookup yields are the
simulator's curve at the calibration, the batch cutoff arithmetic has its expected shape, and the public files name no company."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv53_speculative as g  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv53_speculative.json")))
R52 = json.load(open(os.path.join(RES, "inv52_sram_fp8.json")))


def e(cell, kind, code):
    return R["cells"][cell][kind][code]


def test_precision_is_read_from_the_built_configuration_and_kv_is_one_byte():
    assert R["precision"]
    for k, v in R["precision"].items():
        assert (v["weight_bytes"], v["kv_bytes"]) == (1.0, 1.0), k
        assert (v["weight_format"], v["kv_format"]) == ("fp8", "fp8"), k
    assert R["precision"]["70b|spd-fp8-hd4a70-mid"]["speculative"]["on_parallel"] is True
    assert R["precision"]["70b|spd-fp8-mid"]["speculative"] is None
    assert (R["precision"]["70b|spd-fp8-mid"]["chips"], R["precision"]["70b|hyb-fp8-mid"]["chips"], R["precision"]["70b|cap-fp8-mid"]["chips"]) == (112, 80, 3)


def test_no_speculation_references_are_inv52_brackets():
    for kind, d52 in (("spd", "spd-fp8"), ("hyb", "hyb-fp8"), ("cap", "cap-fp8")):
        a = e(g.CODING, kind, "none")["seeds"]["1"]["usd_2026_middle"]
        b = R52["cells"][g.CODING]["mid"][d52]["seeds"]["1"]["usd_2026_middle"]
        assert math.isclose(a, b, rel_tol=1e-9), kind


def test_ratio_is_against_capacity_first_with_the_same_setting_and_matches_per_seed():
    for cell in g.CELLS:
        for kind in ("spd", "hyb"):
            for code, x in R["cells"][cell].get(kind, {}).items():
                ref = R["cells"][cell].get("cap", {}).get(code)
                if not ref or x.get("ratio_to_cap_same_setting") is None:
                    continue
                rs = [x["seeds"][s]["usd_2026_middle"] / ref["seeds"][s]["usd_2026_middle"] for s in x["seeds"] if s in ref["seeds"] and x["seeds"][s]["usd_2026_middle"] and ref["seeds"][s]["usd_2026_middle"]]
                assert math.isclose(x["ratio_to_cap_same_setting"], math.exp(sum(map(math.log, rs)) / len(rs)), rel_tol=1e-9), (cell, kind, code)


def test_main_point_has_at_least_three_seeds_in_the_coding_cell():
    for kind in ("spd", "hyb", "cap"):
        assert len(e(g.CODING, kind, g.MAIN)["seeds"]) >= 3, kind
        assert len(e(g.CODING, kind, "none")["seeds"]) == 3, kind


def test_one_user_is_faster_with_speculation_and_the_first_token_does_not_move_much():
    for kind in ("spd", "hyb", "cap"):
        a, b = e(g.CODING, kind, "none")["seeds"]["1"], e(g.CODING, kind, g.MAIN)["seeds"]["1"]
        assert b["tok_s_user"] > 2 * a["tok_s_user"], kind
        assert abs(b["ttft_s"] / a["ttft_s"] - 1) < 0.2, kind


def test_lookup_yields_are_the_simulators_curve_at_the_calibration():
    assert abs(R["lookup_shares"]["2.79"] - 0.1791) < 1e-9 and abs(R["lookup_shares"]["3.80"] - 0.4791) < 1e-9


def test_cutoff_arithmetic_has_the_expected_shape():
    c = R["cutoff"]["70b|cap-fp8-hd4a70-mid"]
    f = [x["factor"] for x in c["by_ctx"]["4096"]["rows"]]
    assert f[0] > 2.0 and f[-1] < f[0]
    sm = R["cutoff"]["70b|spd-fp8-sm4a70-mid"]["by_ctx"]["4096"]["crossing_b"]
    assert sm is not None and sm <= 16        # a separate draft model crosses early on the ring


def test_extra_chip_draft_is_arithmetic_and_does_not_beat_the_head():
    for k, v in R["placement"].items():
        assert max(x["factor"] for x in v["extra_chip"].values()) < v["head_factor"], k


def test_best_setting_ratios_exist_in_every_cell():
    for cell in g.CELLS:
        b = R["best"][cell]["by_design"]
        assert {"spd", "hyb", "cap"} <= set(b) and b["spd"]["ratio_to_cap_best"] > 0, cell


def test_no_company_named_in_the_public_files():
    for f in ("inv53_speculative.md", "inv53_speculative.json", "inv53_expectations.md"):
        t = open(os.path.join(RES, f), encoding="utf-8").read().lower()
        assert not any(w in t for w in ("tenstorrent", "blackhole", "wormhole", "nvidia", "rigpa", "new entrant", "lowrisc"))
