"""Frame tests for the story animations (site/anim.py): every frame is checked against the results JSON it is computed from."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "site"))
import anim  # noqa: E402

INV = os.path.join(ROOT, "results", "investigation")


def j(n):
    return json.load(open(os.path.join(INV, n)))


A = {f()["id"]: f() for f in anim.ANIMS}


def text(fr):
    return " ".join(re.findall(r">([^<]+)<", fr["s"])) + " " + fr["c"]


def test_five_animations_each_with_a_still_caption_and_label():
    assert list(A) == ["task", "batching", "families", "rackswing", "splitting"]
    for a in A.values():
        assert 2 <= len(a["frames"]) <= 60 and 0 <= a["still"] < len(a["frames"])
        assert all(f["c"] and f["l"] and f["s"] for f in a["frames"])
        assert a["alt"] and a["sources"]
        for s in a["sources"]:
            assert os.path.exists(os.path.join(ROOT, s))


def test_task_tool_share_and_kv_match_the_trace_statistics():
    t = j("inv03_trace_stats.json")["classes"]["interactive"]
    r = t["tool_wait_vs_model_time"]["total_wait_over_total_model"]
    share = r / (1 + r)
    a = A["task"]
    assert abs(a["facts"]["share"] - share) < 1e-12
    last = a["frames"][-1]
    assert f"{share * 100:.0f}%" in last["c"] and f"tool wait {share * 100:.0f}%" in last["s"]
    kvb = j("inv16_model_churn.json")["scale_ladder"]["rows"][0]["kv_bytes_per_token_bf16"]
    first = a["frames"][1]                                                    # call 1 prefill: the whole prompt is in the cache
    assert f"{t['first_step_total_input']['p50'] * kvb / 1e9:.1f} GB held" in first["s"]
    kv = [float(m) for f in a["frames"] for m in re.findall(r"([\d.]+) GB held", f["s"])]
    assert kv[0] == 0.0 and max(kv) == kv[-1] and kv == sorted(kv)             # the cache only grows over a task


def test_task_timeline_is_five_calls_in_order():
    a = A["task"]
    labels = [f["l"] for f in a["frames"]]
    assert labels[0] == "start" and labels[-1] == "summary"
    assert labels[1:4] == ["call 1 prefill", "call 1 decode", "call 1 wait"] and len(labels) == 17


def test_batching_frames_are_the_inv47_curve_and_the_knee_is_the_still():
    d = j("inv47_latency_at_concurrency.json")["cells"]["70b|AGS-1I|capacity"]
    a = A["batching"]
    assert len(a["frames"]) == len(d["curve"])
    for fr, pt in zip(a["frames"], d["curve"]):
        assert f"per user: {pt['tok_s_user']:.0f} tokens/s" in fr["s"]
        assert f"sessions x speed: {pt['sessions'] * pt['tok_s_user']:.0f}" in fr["s"]
    speeds = [p["tok_s_user"] for p in d["curve"]]
    k = d["knee_n"][0]
    up = [p["tok_s_user"] for p in d["curve"] if p["n"] <= k]
    assert up == sorted(up, reverse=True) and speeds[0] > speeds[-1]           # per-user speed falls as sessions rise to the knee (noise past it)
    assert d["curve"][a["still"]]["n"] == d["knee_n"][0]
    assert "The knee" in a["frames"][a["still"]]["c"]


def test_families_final_frame_is_the_inv47_knee_cost():
    v = j("inv47_latency_at_concurrency.json")["cells"]
    last = A["families"]["frames"][-1]
    for k in ("capacity", "speed"):
        kn = v[f"70b|AGS-1I|{k}"]["at_knee"]
        assert f"${kn['usd_per_task']:.4f}" in last["c"] and f"{kn['sessions']:.0f}" in last["c"]
    f = A["families"]["facts"]
    assert f["spd_chips"] == 224 and f["cap_chips"] == 6 and f["chips_inst_spd"] == 280
    assert "chips idle" in A["families"]["frames"][4]["s"]                      # the tool-wait step


def test_rackswing_numbers_and_trace():
    d = j("inv46_speed_rack_mitigation.json")
    case = d["cases"]["70b"]["desync, about a dozen sessions in progress"]
    f = A["rackswing"]["facts"]
    assert f["rack_kw"] == d["rack_kw"] and abs(f["swing_pct"] - case["baseline_swing_pct_rack"]["mean"]) < 1e-12
    s = f["series"]
    assert abs((max(s["raw"]) - min(s["raw"])) / s["rack_kw"] * 100 - f["swing_pct"] * (max(s["act"]) - min(s["act"])) / s["n"]) < 1e-9
    assert max(s["smooth"]) - min(s["smooth"]) < max(s["raw"]) - min(s["raw"])  # the store smooths the trace
    assert f"{f['swing_pct']:.1f}%" in A["rackswing"]["frames"][-1]["c"] and f"{f['store_pct']:.1f}%" in A["rackswing"]["frames"][-1]["c"]


def test_rackswing_series_is_reproducible():
    assert anim.rack_series()["raw"] == anim.rack_series()["raw"]


def test_splitting_arithmetic():
    f = A["splitting"]["facts"]
    assert f["msg"] == 16384 and f["n_ar"] == 160 and f["layers"] * 8 * 128 * 4 == j("inv16_model_churn.json")["scale_ladder"]["rows"][0]["kv_bytes_per_token_bf16"]
    assert abs(f["budget_us"] - 0.1 * 30000 / 160) < 1e-9 and abs(f["hop_us"] - 0.1 * 30000 / 39) < 1e-9
    assert abs(f["ring3"] - 2 * 2 / 3 * 16384) < 1e-9 and f["stages"] * f["per_stage"] == 280
    last = A["splitting"]["frames"][-1]
    assert "160 all-reduces" in last["c"] and "39 hops" in last["c"] and "160 all-reduces, 3,413 KiB" in last["s"].replace("&#x27;", "'")


def test_start_draft_has_six_chapters_in_story_order():
    files = anim.build()
    h = files["start_draft.html"]
    ids = re.findall(r'<section class="chapter" id="([^"]+)"', h)
    assert ids == ["the-shift", "the-catch", "the-question", "how-tested", "what-found", "what-proposes"]
    for sec in h.split('<section class="chapter"')[1:]:
        assert len(re.findall(r"<p>", sec)) == 1 and len(re.findall(r"[.] (?=[A-Z])", re.search(r"<p>(.*?)</p>", sec, re.S).group(1))) == 2   # three sentences
        assert "<svg" in sec and 'href="/' in sec
    assert "<noscript" not in h and files["glossary.json"].startswith("[")


def test_no_forbidden_words_in_output():
    files = anim.build()
    for n, t in files.items():
        low = t.lower()
        for w in ("new entrant", "nvidia", "nvlink", "glow"):
            assert w not in low, (n, w)


def test_generator_is_deterministic():
    assert anim.build() == anim.build()


# ---- brief ANIM-C (8 Dec): speculative, two pools, token walk ----------------------------------------------------------------


def test_anim_c_figures_open_on_step_zero_paused_and_say_dataflow_sketch():
    for fn in (anim.anim7, anim.anim8, anim.anim9):
        a = fn()
        assert a["still"] == 0 and a["auto"] is False and a["w"] == 360 and a["play_label"]
        assert "Dataflow sketch" in a["note"] and all(f["c"] and f["l"] and f["s"] for f in a["frames"])
        fig = anim.figure(a, paths=False)
        assert 'data-auto="0"' in fig and 'data-still="0"' in fig and "Replay" in fig
    assert anim.anim7()["note"].count("illustrative") == 1


def test_speculative_numbers_are_the_gpu_run():
    a = anim.anim7()
    acc = j("inv22b_respec_score.json")["mean"]["acceptance"]
    f = a["facts"]
    assert f["k"] == 4 and f["passes"] == acc["verify_steps"] and f["tok_out"] == acc["tokens_out"]
    assert abs(f["per_pass"] - acc["tokens_out"] / acc["verify_steps"]) < 1e-12 and 3.80 < f["per_pass"] < 3.82
    assert "3.81 a pass" in a["frames"][-1]["c"] and "6,085 passes" in a["frames"][-1]["c"]
    assert text(a["frames"][3]).count("kept") >= 3 and "wrong" in text(a["frames"][3])


def test_pools_hand_off_is_the_links_arithmetic_kv():
    a = anim.anim8()
    kv = j("links_arithmetic.json")["disagg"]["kv_gb"]["70b"]["65000"]
    assert abs(a["facts"]["kv_first"] - kv) < 1e-12
    busy = [fr["s"].count('class="chip busy"') for fr in a["frames"]]
    assert busy[0] == 6 and busy[3] == 12 and busy[5] == 6          # step 3: prefill and decode pools busy at once; step 5: prefill pool idle
    assert f"{kv:.1f} GB" in a["frames"][-1]["c"]


def test_token_walk_adds_up_to_the_recorded_first_token():
    a = anim.anim9()
    cy = json.load(open(os.path.join(ROOT, "results", "agent_features_2026-12-04.json")))["cycles"]
    names = [b[0] for b in a["facts"]["blocks"]]
    assert names == ["Embed", "Attn 1", "FFN 1", "Attn 2", "FFN 2", "LM head", "Sample"]
    assert sum(b[1] for b in a["facts"]["blocks"]) == cy["full_token_pos0"] == 119626
    run = 0
    for i, (nm, c) in enumerate(a["facts"]["blocks"]):
        run += c
        assert f"{run:,} of 119,626 cycles" in text(a["frames"][i + 1])
    assert a["facts"]["pre"] == cy["prefill_token_pos0"] == 86096 and "86,096 cycles, 28% fewer" in a["frames"][-1]["c"]
    assert f"{run - sum(c for n, c in a['facts']['blocks'][5:]):,} of 119,626 cycles" in text(a["frames"][5])      # after FFN 2 the token is at the prefill-mode total
