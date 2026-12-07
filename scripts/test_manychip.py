"""Checks for the /many-chips page (site/manychip.py): its figures are read from the results JSON, and the page reads INV-50 when it exists."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "site"))
import manychip  # noqa: E402

INV = os.path.join(ROOT, "results", "investigation")


def j(n):
    return json.load(open(os.path.join(INV, n)))


def test_share_waiting_matches_the_step_trace_at_five_microseconds():
    T = j("inv47b_step_trace.json")
    t = T["terms"]["70b/speed"]
    assert abs(manychip.share_waiting(T, "speed", 5.0) - t["allreduce_latency_ms"] / t["step_mixed_ms"]) < 1e-12
    assert manychip.share_waiting(T, "speed", 0.4) < manychip.share_waiting(T, "speed", 5.0)


def test_workload_rows_read_the_two_result_files():
    rows = {r["key"]: r for r in manychip.workload_rows()}
    assert list(rows) == ["coding", "coding90", "measured", "reasoning", "8b"]
    d49, d51 = j("inv49_link_latency_default.json"), j("inv51_multichip_external_ram.json")
    assert abs(rows["coding"]["sram"] - d49["cost"]["70B shape t=0, 2% tool share"]["2026|middle"]["middle"]["speed"]["ratio_to_capacity"]) < 1e-12
    assert abs(rows["coding90"]["dram"] - d51["cells"]["70B shape t=0, 90% tool share"]["mid"]["lp8-n16"]["ratio_to_capacity_2026_middle"]) < 1e-12
    assert rows["8b"]["fp8"] is None and rows["coding"]["fp8"] < 1


def test_verdict_words_follow_the_noise_band():
    assert manychip.word(0.5).startswith("cheaper") and manychip.word(1.0).startswith("level") and manychip.word(2.0).startswith("dearer")


def test_page_builds_with_a_still_frame_for_the_splitting_figure():
    title, desc, body, script = manychip.entry()
    assert 'id="anim-splitting"' in body and 'class="anim-cap"' in body and "Being tested (INV-50)" in body or manychip.inv50()
    assert "us at most" not in body
