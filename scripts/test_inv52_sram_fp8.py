"""INV-52: the SRAM many-chip designs at 8-bit weights keep their pinned facts: the sizing follows the simulator's rules, every ratio is against capacity-first at the same weight precision,
capacity-first is the cheapest design in the coding cell, the 8-bit chip counts are as stated, and the public files name no company."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv52_sram_fp8 as g  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv52_sram_fp8.json")))


def e(cell, d, lv="mid"):
    return R["cells"][cell][lv][d]


def test_sizing_is_the_simulators_rule():
    z = R["sizing"]
    assert (z["llama3-70b|bf16"]["speed"]["chips"], z["llama3-70b|bf16"]["hybrid"]["chips"]) == (280, 160)
    assert (z["llama3-70b|fp8"]["speed"]["chips"], z["llama3-70b|fp8"]["hybrid"]["chips"]) == (112, 80)
    assert (z["llama3-8b|fp8"]["speed"]["chips"], z["llama3-8b|fp8"]["hybrid"]["chips"]) == (10, 10)
    assert e(g.CODING, "spd-fp8")["seeds"]["1"]["chips_per_instance"] == 112 and e(g.CODING, "hyb-fp8")["seeds"]["1"]["chips_per_instance"] == 80


def test_designs_are_8_bit_and_references_say_so():
    for cell in g.CELLS:
        for d in ("spd-fp8", "hyb-fp8", "cap-fp8"):
            assert e(cell, d)["fp8"], (cell, d)
        assert not e(cell, "capacity")["fp8"] if "capacity" in R["cells"][cell]["mid"] else True


def test_ratio_is_against_the_same_precision_reference_and_matches_per_seed():
    for cell in g.CELLS:
        for d in ("spd-fp8", "hyb-fp8"):
            x, ref = e(cell, d), e(cell, "cap-fp8")
            rs = [x["seeds"][s]["usd_2026_middle"] / ref["seeds"][s]["usd_2026_middle"] for s in x["seeds"] if s in ref["seeds"]]
            assert math.isclose(x["ratio_to_capfp8_2026_middle"], math.exp(sum(map(math.log, rs)) / len(rs)), rel_tol=1e-9), (cell, d)


def test_capacity_first_is_cheaper_in_the_coding_cell_outside_the_noise():
    for d in ("spd-fp8", "hyb-fp8"):
        assert e(g.CODING, d)["ratio_to_capfp8_2026_middle"] > 1 + g.NOISE
        assert len(e(g.CODING, d)["seeds"]) == 3


def test_one_user_is_faster_than_capacity_first():
    assert e(g.CODING, "spd-fp8")["seeds"]["1"]["tok_s_user"] > 3 * e(g.CODING, "cap-fp8")["seeds"]["1"]["tok_s_user"]


def test_no_company_named_in_the_public_files():
    for f in ("inv52_sram_fp8.md", "inv52_sram_fp8.json", "inv52_expectations.md"):
        t = open(os.path.join(RES, f), encoding="utf-8").read().lower()
        assert not any(w in t for w in ("tenstorrent", "blackhole", "wormhole", "nvidia", "rigpa", "new entrant"))
