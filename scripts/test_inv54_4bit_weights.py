"""INV-54: 4-bit weights with the 8-bit KV cache keep their pinned facts: the precision is read from the built job configuration, the sizing follows the simulator's rules, every ratio is against
capacity-first at the same (4-bit) weight precision and matches per seed, the LPDDR5X middle price is $13.0 a GB with ordered corners, and the public files name no company."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv33_dram_supply_outlook as g33  # noqa: E402
import inv54_4bit_weights as g  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv54_4bit_weights.json")))


def e(cell, d):
    return R["cells"][cell]["mid"][d]


def test_precision_is_read_from_the_built_configuration():
    assert R["precision"]
    for k, v in R["precision"].items():
        assert (v["weight_bytes"], v["kv_bytes"]) == (0.53125, 1.0), k
        assert (v["weight_format"], v["kv_format"]) == ("fp4", "fp8"), k
    assert R["quant_formats"]["fp4"] * 8 == 4.25
    assert R["precision"]["70b|spd-fp4-mid"]["compute_speedup"] == 4.0 and R["precision"]["70b|spd-fp4d-mid"]["compute_speedup"] == 2.0


def test_sizing_is_the_simulators_rule():
    z = R["sizing"]
    assert (z["llama3-70b|fp8"]["speed"]["chips"], z["llama3-70b|fp8"]["hybrid"]["chips"]) == (112, 80)
    assert (z["llama3-70b|fp4"]["speed"]["chips"], z["llama3-70b|fp4"]["hybrid"]["chips"]) == (48, 48)
    assert (z["llama3-8b|fp4"]["speed"]["chips"], z["llama3-8b|fp4"]["hybrid"]["chips"]) == (5, 5)
    assert e(g.CODING, "spd-fp4")["seeds"]["1"]["chips_per_instance"] == 48 and e(g.CODING, "lp8-fp4")["seeds"]["1"]["chips_per_instance"] == 16


def test_ratio_is_against_the_same_precision_reference_and_matches_per_seed():
    for cell in g.CELLS:
        for d in ("spd-fp4", "hyb-fp4", "lp8-fp4"):
            x = R["cells"][cell]["mid"].get(d)
            if not x:
                continue
            ref = e(cell, "cap-fp4")
            rs = [x["seeds"][s]["usd_2026_middle"] / ref["seeds"][s]["usd_2026_middle"] for s in x["seeds"] if s in ref["seeds"]]
            assert math.isclose(x["ratio_to_capfp4_2026_middle"], math.exp(sum(map(math.log, rs)) / len(rs)), rel_tol=1e-9), (cell, d)
            assert x["fp4"]


def test_reference_is_the_cheapest_capacity_first_count_of_the_cell():
    for cell in g.CELLS:
        cand = {n: v["usd_2026_middle"] for n, v in R["ref_candidates"][cell].items() if v["usd_2026_middle"]}
        assert R["ref_chips_name"][cell] == min(cand, key=cand.get)


def test_coding_cell_has_three_seeds_for_every_design():
    for d in ("spd-fp4", "hyb-fp4", "lp8-fp4", "cap-fp4"):
        assert len(e(g.CODING, d)["seeds"]) == 3, d


def test_one_user_is_faster_than_capacity_first():
    assert e(g.CODING, "spd-fp4")["seeds"]["1"]["tok_s_user"] > 2 * e(g.CODING, "cap-fp4")["seeds"]["1"]["tok_s_user"]


def test_lpddr5x_middle_price_is_thirteen_dollars_and_the_corners_are_ordered():
    lo, mid, hi = g33.price_table()["lpddr5x"][2026]["values"]
    assert mid == 13.0 and lo <= mid <= hi and R["lpddr5x_usd_per_gb_2026_middle"] == 13.0


def test_derated_runs_exist_for_the_main_case_and_carry_the_derating():
    for d in ("spd-fp4d", "hyb-fp4d", "lp8-fp4d", "cap-fp4d"):
        assert e(g.CODING, d)["seeds"]["1"]["usd_2026_middle"]
    assert abs(R["precision"]["70b|spd-fp4d-mid"]["weight_read_scale"] * 0.53125 - 1 / 1.4) < 1e-9


def test_no_company_named_in_the_public_files():
    for f in ("inv54_4bit_weights.md", "inv54_4bit_weights.json", "inv54_expectations.md"):
        t = open(os.path.join(RES, f), encoding="utf-8").read().lower()
        assert not any(w in t for w in ("tenstorrent", "blackhole", "wormhole", "nvidia", "rigpa", "new entrant", "lowrisc"))
