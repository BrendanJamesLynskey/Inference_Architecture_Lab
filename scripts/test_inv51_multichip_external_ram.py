"""INV-51: the many-chip external-DRAM result keeps its pinned facts: the old 5 microsecond figure reproduces INV-26/35, the 16-chip LPDDR5X design is the cheapest of its family at the
default link, the 90% tool share cell is the only one where it beats capacity-first with BF16 weights, and the write-up names no company."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv51_multichip_external_ram as g  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv51_multichip_external_ram.json")))


def c(cell, lv, d, k="usd_2026_middle"):
    return R["cells"][cell][lv][d]["seeds"]["1"][k]


def test_old_link_reproduces_inv26():
    i26 = json.load(open(os.path.join(RES, "inv35_nohbm_repriced.json")))
    old = [x for x in i26["cells"] if x["size"] == "70b" and x["workload"] == "interactive" and x["precision"] == "fp8" and x["year"] == 2026 and x["corner"] == "middle"][0]
    assert abs(c(g.MEAS, "5us", "lp8-n8") - old["usd_best_no_hbm"]) / old["usd_best_no_hbm"] < 0.01


def test_sixteen_chips_cheapest_lpddr_at_default():
    a, b, d = (c(g.CODING, "mid", n) for n in ("lp8-n8", "lp8-n16", "lp8-n32"))
    assert b < a and b <= d * 1.02


def test_link_moves_cost_in_the_expected_direction():
    assert c(g.CODING, "5us", "lp8-n16") > 10 * c(g.CODING, "mid", "lp8-n16")
    assert c(g.CODING, "lo", "lp8-n16") < c(g.CODING, "mid", "lp8-n16") < c(g.CODING, "hi", "lp8-n16")


def test_only_the_90_percent_cell_beats_bf16_capacity_first():
    for cell in (g.CODING, g.MEAS, g.REA):
        assert R["cells"][cell]["mid"]["lp8-n16"]["ratio_to_capacity_2026_middle"] > 1.0
    assert R["cells"][g.C90]["mid"]["lp8-n16"]["ratio_to_capacity_2026_middle"] < 0.78


def test_no_company_named_in_the_public_files():
    for f in ("inv51_multichip_external_ram.md", "inv51_multichip_external_ram.json", "inv51_expectations.md"):
        t = open(os.path.join(RES, f), encoding="utf-8").read().lower()
        assert not any(w in t for w in ("tenstorrent", "blackhole", "wormhole", "nvidia", "rigpa"))
