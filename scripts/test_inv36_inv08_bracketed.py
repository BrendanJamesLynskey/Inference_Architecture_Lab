"""Tests for INV-36: INV-08's design points measured again with the bracketing probe and priced with INV-33's memory tables."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inv36_inv08_bracketed as m  # noqa: E402


def test_reads_the_copied_raw_json_and_reproduces():
    a, b = m.build(), m.build()
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert a["meta"]["n_brackets"] == len(json.load(open(m.RAW))["rows"])


def test_every_cell_has_a_cheapest_placement_and_a_gpu():
    R = m.build()
    assert len(R["cells"]) == 6
    for c in R["cells"]:
        assert c["headline"]["best_gpu"] and c["rule"]["best_gpu"] and c["headline"]["winner"] and c["old_inv08"]["winner"]


def test_repricing_at_the_rule_is_the_identity():
    R = json.load(open(m.RAW))
    r = next(x for x in R["rows"] if x.get("usd_per_task") and x["placement"] == "hbm-4")
    assert abs(m.repriced(r, r["usd_per_chip_hour"]) - r["usd_per_task"]) < 1e-9


def test_gpu_prices_do_not_move_with_memory():
    old = json.load(open(m.OLD))
    for key, (mt, j) in m.tables().items():
        assert m.usd_hour(old, "h100", 0.0, mt, j) == 3.0 and m.usd_hour(old, "b200", 0.0, mt, j) == 5.0


def test_hbm_price_rises_with_the_memory_corner():
    old = json.load(open(m.OLD))
    t = m.tables()
    lo, mid, hi = (m.usd_hour(old, "hbm-4", 0.0, *t[(2026, c)]) for c in m.CORNERS)
    assert lo < mid < hi


def test_findings_cover_the_decisions():
    R = m.build()
    ids = {f["id"] for f in R["findings"]}
    assert {"F1", "F1b", "F2", "F2b", "F2c", "F3", "F3b", "F4", "F5", "F6", "F7"} <= ids
    assert all(f["status"] in ("keeps its sign", "moves", "not re-tested", "not affected") for f in R["findings"])


def test_no_sram_placement_beats_the_best_gpu():
    R = m.build()
    assert all(c["rule"]["sram_to_gpu"] > 1 and c["headline"]["sram_to_gpu"] > 1 for c in R["cells"])


def test_seeds_block_carries_three_seeds_per_cell():
    R = m.build()
    S = R["seeds"]
    assert S["seeds"] == [1, 2, 3] and len(S["cells"]) == 6
    for c in S["cells"]:
        for basis in ("rule", "headline"):
            b = c["basis"][basis]
            assert [r["seed"] for r in b["per_seed"]] == [1, 2, 3]
            ratios = [r["four_stack_vs_best_gpu"] for r in b["per_seed"]]
            assert b["sign_settled"] == (all(v < 0 for v in ratios) or all(v >= 0 for v in ratios))
            assert min(ratios) - 1e-9 <= b["four_stack_vs_best_gpu"]["mean"] <= max(ratios) + 1e-9
            assert b["bracket_width_max"] > 0


def test_seed_one_of_the_seeds_block_matches_the_cell_view():
    """Seed 1 restricted to the configurations the extra seeds ran gives the cell table's cheapest cost for the four-stack chip and the best GPU."""
    R = m.build()
    cells = {(c["model"], c["preset"]): c for c in R["cells"]}
    for c in R["seeds"]["cells"]:
        s1 = c["basis"]["rule"]["per_seed"][0]
        cv = cells[(c["model"], c["preset"])]["rule"]
        assert abs(s1["best_gpu"] - cv["best_gpu"]) < 1e-12
        assert s1["four_stack"] >= cv["generic"]["hbm-4"] - 1e-12


def test_stats_of_equal_values_have_no_spread():
    s = m.stats([2.0, 2.0, 2.0])
    assert s["mean"] == 2.0 and s["sd"] == 0.0 and s["cv"] == 0.0


def test_tables_at_three_seeds_cover_sensitivity_robustness_and_kv():
    """INV-41: the sensitivity, robustness and KV tables carry one value per seed, a mean inside the range, and a sign flag that follows the seeds."""
    T = m.build()["seeds"]["tables"]
    assert T["seeds"] == [1, 2, 3]
    assert len(T["robustness"]) == 6 * 6 and len(T["sensitivity"]) >= 6
    for x in T["robustness"] + T["sensitivity"]:
        v = x["four_stack_vs_best_gpu"] if "four_stack_vs_best_gpu" in x else x["four_stack_to_baseline"]
        assert len(v["per_seed"]) == 3 and v["min"] <= v["mean"] <= v["max"]
        assert x["sign_settled"] == (x["verdict"] != "not settled")
    for k, v in T["kv_placement_effect"].items():
        assert v["pairs"] > 0 and len(v["per_seed"]) == 3 and v["median_min"] <= v["median_mean"] <= v["median_max"]


def test_verdict_of_follows_the_signs():
    assert m.verdict_of([0.9, 0.95]) == {"verdict": "cheaper", "sign_settled": True}
    assert m.verdict_of([1.1, 1.2])["verdict"] == "dearer"
    assert m.verdict_of([0.99, 1.01])["sign_settled"] is False


def test_per_placement_three_seed_rows_sit_between_their_seeds():
    T = m.build()["seeds"]["tables"]
    full = [x for x in T["per_placement"] if "headline" in x]
    assert any(x["placement"] == "hbm-4" for x in full)
    for x in full:
        assert x["headline"]["min"] <= x["headline"]["mean"] <= x["headline"]["max"] and len(x["headline"]["per_seed"]) == 3


def test_no_placement_is_left_at_seed_one_only():
    """INV-44: a placement either has a cost at every seed or met the target at no count of 4 sessions or more at every seed."""
    T = m.build()["seeds"]["tables"]
    for x in T["per_placement"]:
        if "headline" in x:
            assert x["seeds_with_result"] == T["seeds"]
        else:
            assert x["no_pass_at_every_seed"] and not x["seeds_with_result"], (x["model"], x["preset"], x["placement"], x["seeds_with_result"])


def test_task_latency_of_the_map_placements_exists_at_every_seed():
    """INV-44: the six /approaches placements (70B, measured trace) carry a task latency per seed, the mean inside the range."""
    T = m.build()["seeds"]["tables"]
    for pl in ("sram-only", "sram+hbm-kv", "sram+lpddr-kv", "hbm-4", "b200", "h100"):
        x = next(z for z in T["per_placement"] if (z["model"], z["preset"], z["placement"]) == (m.MAP_MODEL, m.MAP_PRESET, pl))
        lt = x["latency_p50_light_s"]
        assert lt and len(lt["per_seed"]) == 3 and lt["min"] <= lt["mean"] <= lt["max"]
