"""INV-55: the attention-type write-up keeps its pinned facts: the analytic multiples follow the public shapes, every ratio is against the grouped-query run of the same design, case, seed and
precision, the reference reproduces INV-52's speed-first over capacity-first ratio, the doubling test names compute after a smaller KV, and the public files name no company."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv55_attention_types as g  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv55_attention_types.json")))
S = R["simulation"]


def shape(k):
    return next(x for x in R["analytic"]["shapes"] if x["key"] == k)


def test_analytic_multiples_follow_the_public_shapes():
    assert shape("gqa70")["values_per_token_all_layers"] == 2 * 80 * 8 * 128
    assert shape("mha70")["against_gqa70"] == 8.0
    assert math.isclose(shape("mla70")["against_gqa70"], 576 / 2048)
    assert shape("mlads")["values_per_token_all_layers"] == 61 * 576
    c = lambda k, n: shape(k)["contexts"][str(n)]["session_kv_against_gqa70"]      # noqa: E731
    assert c("sw8k", 4096) == 1.0 and c("sw8k", 32768) == 0.25 and c("sw8k", 131072) == 0.0625 and c("sw32k", 32768) == 1.0 and c("sw32k", 131072) == 0.25
    assert 0.25 < c("h4", 131072) < 0.26 and 0.125 < c("h8", 131072) < 0.13


def test_latent_attention_does_about_four_times_the_dense_arithmetic_per_cached_value():
    x = shape("mla70")["contexts"]["32768"]["attention_flop_against_gqa70"]
    assert math.isclose(x, 4.25)
    assert shape("sw8k")["contexts"]["131072"]["attention_flop_against_gqa70"] < 0.07


def test_ratios_are_against_the_same_design_case_and_seed():
    for k, x in S["comparisons"].items():
        assert x["seeds"] >= 1 and x["cost_ratio"] > 0
        assert x["inside_noise"] == (1 / g.NOISE <= x["cost_ratio"] <= g.NOISE)
        assert x["ratio_min"] <= x["cost_ratio"] <= x["ratio_max"] or math.isclose(x["ratio_min"], x["ratio_max"])


def test_reference_reproduces_inv52_speed_over_capacity_in_coding():
    z = S["speed_over_capacity"]["coding|gqa"]
    assert z["seeds"] == 3 and abs(z["ratio"] - 1.45) < 0.01        # INV-52's 1.45x (1.38x to 1.52x) at the same prices and seeds


def test_capacity_first_is_cheaper_with_every_type_that_cuts_the_bytes_by_40_percent():
    for v in ("mla", "sw8k", "h4", "h8"):
        x = S["comparisons"][f"coding|cap|{v}"]
        assert x["cost_ratio"] < 1 / g.NOISE and x["seeds"] == 3


def test_compute_is_the_limit_after_a_smaller_kv():
    for k, b in R["binding"].items():
        if b["base"] == "cap" and b["variant"] != "gqa":
            assert b["named"] == "flops", k
            assert b["gains"]["kvcap"] < 0.02, k


def test_no_company_named_in_the_public_files():
    for f in ("inv55_attention_types.md", "inv55_attention_types.json", "inv55_expectations.md", "inv55_analytic.json"):
        t = open(os.path.join(RES, f), encoding="utf-8").read().lower()
        assert not any(w in t for w in ("tenstorrent", "blackhole", "wormhole", "nvidia", "rigpa", "new entrant", "deepseek-ai", "mistral ai", "google"))
