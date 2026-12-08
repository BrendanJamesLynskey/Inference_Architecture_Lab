#!/usr/bin/env python3
"""INV-08 task 0: the design decisions table (what an architect of a token-in, token-out inference system for agent workloads needs
to know), written as `results/investigation/design_decisions.json` and spliced into `docs/investigation.md` between the markers
`<!-- design-decisions:start -->` and `<!-- design-decisions:end -->`.

    python3 scripts/inv08_design_decisions.py          # rewrites both from the ROWS below

The table is data: edit ROWS, rerun. Every figure in `current_answer` names its method and rung (R1 board, R2 RTL simulation,
R3 engine cost model, R4 system simulation, GPU = a measurement on a GPU, trace = statistics of recorded agent sessions) and its
source file. `confidence` is one of answered, partial, assumed, not started. Row 14 belongs to INV-09 and is left to it.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(ROOT, "results", "investigation", "design_decisions.json")
DOC = os.path.join(ROOT, "docs", "investigation.md")
START, END = "<!-- design-decisions:start -->", "<!-- design-decisions:end -->"

SCHEMA = {
    "schema": "design_decisions_v1",
    "rows[]": "id (1 to 14), decision (the question an architect takes before tape-out), answers_with (what answers it: levers, tools, "
              "experiments), rungs (list: R1 board, R2 RTL simulation, R3 engine cost model, R4 system simulation, GPU, trace, or an "
              "empty list when nothing has run), current_answer (plain text with numbers; each figure's method and rung are in the "
              "text), sources (files of this repository or of the simulator, by brief), confidence (answered | partial | assumed | "
              "not started), next_step, rqs (research-question IDs that sit under this decision), history (optional: provenance of superseded figures, never shown on the site)",
    "confidence": {"answered": "the question has a result at the rung that can settle it, with its caveats stated",
                   "partial": "a result exists at a lower rung, on assumed inputs, or for part of the question",
                   "assumed": "the answer rests on an input that no rung has measured",
                   "not started": "nothing has been run for this decision"},
}

def _inv20():
    """Figures of INV-20 (the corrected crossover map) for the rows it changes, formatted from `inv20_crossover_map.json` and the
    earlier JSONs it corrects, so the row text cannot drift from the data. Empty strings when the file is not there yet."""
    d = os.path.join(ROOT, "results", "investigation")
    path = os.path.join(d, "inv20_crossover_map.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    i15 = json.load(open(os.path.join(d, "inv15_speed_vs_capacity.json")))
    i16 = json.load(open(os.path.join(d, "inv16_model_churn.json")))
    x = lambda v: f"{v:.1f}x" if v < 10 else f"{v:.0f}x"                                          # noqa: E731
    p = lambda v: f"{v * 100:.0f}%"                                                               # noqa: E731
    dl = lambda v: f"${v:.2f}" if v < 10 else f"${v:,.0f}"                                       # noqa: E731
    b70, b8 = o["sizes"]["70b"], o["sizes"]["8b"]
    s70, s8 = b70["summary"], b8["summary"]
    o70, o8 = i15["sizes"]["70b"]["summary"], i15["sizes"]["8b"]["summary"]
    pre = b70["presets"]
    dev = o["meta"]["scenarios"][1]["values"]
    wins = [v["speed_wins"] for v in b70["scenarios"]["b"]]
    npts = b70["scenarios"]["b"][0]["cells"]
    cod = [c for c in b70["grid"]["cells"] if c["t"] == 0.0]
    rea = [c for c in b70["grid"]["cells"] if c["t"] == 1.0]
    cx = f"{x(min(c['cost_ratio'] for c in cod))} to {x(max(c['cost_ratio'] for c in cod))}"
    rx = f"{x(min(c['cost_ratio'] for c in rea))} to {x(max(c['cost_ratio'] for c in rea))}"
    p21 = os.path.join(d, "inv21_coding_corner.json")
    c21, l21, m21 = "", [], ""
    if os.path.exists(p21):                                   # INV-21: the coding column under INV-18's per-stage pipeline model (the more faithful reading)
        c0 = json.load(open(p21))["columns"]["0.0"]
        o21 = json.load(open(p21))
        l21 = o21["ladder"]
        gq = [r["ratio"] for r in o21["shapes"] if r["shape"] == "moe-gqa" and r["ratio"]]
        m21 = (f" INV-21 (R4, one seed, bracketing probe) runs the shapes at the coding shape and 99 to 1 (tool shares 2%, 30%, 90%): the Mixtral-8x22B shape costs {x(min(gq))} to {x(max(gq))} on the speed-first design against the capacity-first design "
               f"(some upper bounds), and the DeepSeek-V3 shape does not fit the speed-first design (over 640 chips), so no ratio exists there.")
        c21 = f" ({x(c0['stage_min'])} to {x(c0['stage_max'])} under INV-21's per-stage pipeline model, the more faithful reading)"
    dated = o["meta"]["corrected"]
    ip = f"{s70['in_progress_speed_min']:,.0f} to {s70['in_progress_speed_max']:,.0f}"
    why = ("(INV-19 found that the capacity probe of INV-08, INV-15, INV-16 and INV-17 steps from 40 sessions to 16, 8 and 4, which understated the capacity-first chip, "
           "and holds the arrival rate at 3 sessions a second, which caps the sessions in progress at about 300 and so could not measure the speed-first design)")
    nc = i15["sizes"]["70b"]["summary"]["cells"] + i15["sizes"]["8b"]["summary"]["cells"]
    ev = o["earlier"]["inv17"]
    stg = ""
    for st in o["stages"]:
        c = next(c for c in b70["grid"]["cells"] if c["t"] == (0.0 if "coding" in st["cell"] else 1.0) and c["share"] == 0.1)
        r1 = next(r for r in c["seeds"] if r["seed"] == 1)
        stg += f"{st['cell'].split(',')[0]}: {x(st['usd_per_task'] / r1['cost_capacity'])} the capacity-first cost with {st['sessions_in_progress']:,.0f} sessions in progress and the busiest stage {p(st['stage_busy_frac_bottleneck'])} busy; "
    lad = o["ladder"]["rows"]
    K = {}
    K["r1"] = (f"INV-20 (R4, Llama-3-70B and 8B) maps a generation-heavy agent over the input-to-output ratio (about 309 to 2 to 1 in six shapes; the measured traces are 178, 108 and 86 to 1) and the tool share of task time (2% to 90%), with a measured capacity (INV-19's bracketing probe; 70B two seeds, 8B one seed): the measured coding traces and every shape sit on the capacity-first side, and the speed-first SRAM design is faster per task "
               f"(70B {p(1 - s70['latency_ratio_max'])} to {p(1 - s70['latency_ratio_min'])} shorter) but not cheaper at the simulator's price rule ({x(s70['cost_ratio_min'])} to {x(s70['cost_ratio_max'])} dearer per successful task at 70B); the reasoning-heavy shapes are an assumption, and no tool share for a reasoning agent is measured.")
    K["r3"] = (f"INV-20 (R4) puts the two designs side by side over a map of workloads, with a measured capacity {why}: "
               f"at the simulator's price rule the capacity-first HBM design is cheaper per successful task in {s70['cost_capacity_wins']} of {s70['cells']} cells at 70B (the speed-first SRAM design is {x(s70['cost_ratio_min'])} to {x(s70['cost_ratio_max'])} dearer; {cx} in the coding corner, {rx} in the reasoning corner; two seeds, "
               f"no seed of any cell favours the speed-first design) and in {s8['cost_capacity_wins']} of {s8['cells']} cells at 8B ({x(s8['cost_ratio_min'])} to {x(s8['cost_ratio_max'])}; one seed), while the speed-first design finishes tasks sooner everywhere "
               f"(70B {p(1 - s70['latency_ratio_max'])} to {p(1 - s70['latency_ratio_min'])} shorter, the lead falling as tool share rises). It needs its cluster kept at {ip} sessions in progress to be charged that cost. "
               f"Not run with the bracketed probe: sensitivity cases (SRAM cost, static power, per-token target) and shape maps (latent attention, hybrid, Mixtral-8x22B), so no range is quoted for them. "
               f"INV-18 (R4) simulates the pipeline with every stage a server: it fills to more than 900 sessions in progress at the 30 ms per-token target at 70B. "
               f"Bracketed as the map is, the per-stage model gives (one seed): {stg.rstrip('; ')}.")
    K["r4"] = (f"INV-16 (R4): KV per token is a model property that is changing. At BF16, per token: dense GQA 327,680 B, latent attention 92,160 B (0.28x), a 5:1 sliding-window hybrid about 62,000 B (0.19x, an assumed average over the `agent` trace), Mixtral-8x22B 229,376 B. "
               + (f"INV-20 (R4) runs a ladder cell (coding shape, 90% tool share, dense 70B) with a measured capacity: the speed-first design is {x(lad[0]['ratio'])} dearer at full KV; "
                  + (f"INV-21 (R4) closed the speed-first brackets with a ceiling of 10,240 sessions: the speed-first cost falls with KV (from {l21[0]['cost_speed']:.3f} to {l21[-1]['cost_speed']:.3f} dollars a task) but the capacity-first cost falls as fast, the ratio is {x(min(r['ratio'] for r in l21))} to {x(max(r['ratio'] for r in l21))} at every step down to 1/16 of dense KV per token, and no crossover is found at this cell. " if l21 else "the speed-first brackets below full KV did not close, so those ratios are upper bounds. ")
                  + "Sessions per chip at reduced KV are not given: they need the bracketed probe. " if lad else "The KV ladder is not run with a measured capacity, so no sessions-per-chip figure or 'no crossover' reading is given. "))
    K["r9"] = (f"INV-18 (R4) simulates the stage fill. At 70B (40 stages) the busiest stage stays 34% to 38% busy up to 900 sessions in progress and the per-token p95 reaches 31 ms, so the number of stages (a token must cross all 40) sets the latency, not the stage busy time; "
               f"at 8B (4 stages) the KV capacity binds (92% to 99% used) with the busiest stage 81% to 93% busy. INV-20 (R4) bracketed the per-stage model at two 70B anchors (one seed): {stg.rstrip('; ')}. The stage link (NVLink 5 preset, illustrative) was not varied; link busy time was recorded in every run and is in the JSON. ")
    K["r10"] = ("INV-16 (R4) adds Mixtral-8x22B (141B parameters, 39B active, config.json; no open model of about 70B active was found). The mixture-of-experts ordering with a measured capacity is untested; only the dense shape is bracketed, where the speed-first design is " + (f"{x(s70['cost_ratio_min'])} to {x(s70['cost_ratio_max'])}" if s70 else "") + " dearer; "
                "6 chips per instance for the four-stack chip and 392 for the speed-first design; a DeepSeek-V3 shape (256 experts, latent attention) did not resolve (the speed-first design needs over 640 chips; the four-stack chip's 61-stage pipeline misses the latency target without overlap)." + m21)
    K["r12a"] = (f"INV-20 (R4): over a map of agent workloads from coding to reasoning-heavy shapes, none of {s70['cells']} points (70B, two seeds) or {s8['cells']} (8B, one seed) makes the speed-first SRAM design cheaper at the simulator's price rule than the capacity-first four-stack chip "
                 f"with a measured capacity ({x(s70['cost_ratio_min'])} to {x(s70['cost_ratio_max'])} dearer at 70B, {cx} in the coding corner in the map's pipeline model{c21}), so a build case for a speed-first design rests on latency and on the value of time, not on cost per task. ")
    K["r12b"] = (f"INV-17 (R4, post-processed) prices the latency, from the bracketed costs of INV-20: the speed-first design wins on total cost per task (device cost plus the value of the time someone waits) above a break-even value of time of {dl(s70['v_star_min'])} to {dl(s70['v_star_max'])} an hour for Llama-3-70B "
                 f"and {dl(s8['v_star_min'])} to {dl(s8['v_star_max'])} for 8B (p50 task latency). "
                 f"An unattended agent makes it win nowhere; a waiting developer, loaded at {dl(dev[0])} to {dl(dev[2])} an hour (BLS May 2025 software-developer wages over the June 2026 wage share of compensation), makes it the cheaper total in {wins[0]} to {wins[2]} of {npts} points at 70B (the map and the three measured workloads). "
                 f"On the three measured workloads at 70B the break-even is {dl(pre['agent-measured']['v_star'])}, {dl(pre['agent']['v_star'])} and {dl(pre['agent-public']['v_star'])} an hour. Tool time is shared by both designs, so the break-even rises with tool share "
                 f"({dl(b70['tool_share'][0]['v_star_min'])} to {dl(b70['tool_share'][0]['v_star_max'])} at 2% to {dl(b70['tool_share'][-1]['v_star_min'])} to {dl(b70['tool_share'][-1]['v_star_max'])} at 90%): the case for a speed-first design is interactive, human-waiting work, and it holds only while the cluster is kept at {ip} sessions in progress.")
    K["ip"] = ip
    # Provenance only: shown nowhere on the site. What the superseded results said, so the git history is not the only record.
    K["history"] = {
        1: f"INV-15 had {x(o70['cost_ratio_min'])} to {x(o70['cost_ratio_max'])} dearer at 70B, from a capacity probe that understated the capacity-first chip and could not measure the speed-first design. INV-20 replaced it on {dated}.",
        3: (f"INV-15 had {x(o70['cost_ratio_min'])} to {x(o70['cost_ratio_max'])} (70B) and {x(o8['cost_ratio_min'])} to {x(o8['cost_ratio_max'])} (8B) and a bubble-filling upper estimate of {x(o70['cost_ratio_stage_fill_min'])} to {x(o70['cost_ratio_stage_fill_max'])}; "
            "those ranges are superseded by INV-20 (" + dated + "). INV-16's shape maps (speed-first 24.5x to 81.6x dearer) used the old probe. INV-18 replaced INV-10's assumed bubble filling with a simulated pipeline; "
            "INV-18's own ratios (3.2x to 3.8x at 70B; speed-first cheaper in two of three 8B cells) used the old capacity-first side."),
        4: f"INV-16 had {x(min(o['earlier']['inv16']['ladder_ratios']))} to {x(max(o['earlier']['inv16']['ladder_ratios']))} at full KV; its sessions-per-chip figures (capacity-first KV-limited at dense, busy-limited at a quarter) came from the old probe.",
        10: "INV-16: on INV-15's 3 x 3 map the speed-first design was 24.5x to 79.5x dearer per task with the old capacity probe; for the dense shape the same probe gave 25.6x to 52.6x.",
        12: f"INV-17 had {dl(ev['v_star_range_70b'][0])} to {dl(ev['v_star_range_70b'][1])} and {dl(ev['v_star_range_8b'][0])} to {dl(ev['v_star_range_8b'][1])} an hour with the old probe; INV-10's bubble-filling upper estimate no longer applies.",
    }
    return K


K = _inv20()


def _inv22():
    """Figures of INV-22 (the prompt-lookup drafter) for row 8, formatted from `inv22_ngram_drafter.json`, so the row text cannot drift from
    the data. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv22_ngram_drafter.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    c2, c8 = o["l4_check"]
    sc = o["scale"]
    cen = "%g" % sc["central_share"]
    cells = sc["cells"]
    sg = lambda v: f"{v:+.1f}%"                                                                    # noqa: E731
    rg = lambda xs: f"{sg(min(xs))} to {sg(max(xs))}"                                              # noqa: E731
    lk = lambda cv: [c["lookup"][cv][cen]["energy_j_p50"] for c in cells]                         # noqa: E731
    return {"l4": f"{sg(c2['variants']['lookup']['j_per_task_pct'])} and {sg(c8['variants']['lookup']['j_per_task_pct'])}",
            "meas": f"{sg(c2['measured']['j_per_task_pct'])} and {sg(c8['measured']['j_per_task_pct'])}",
            "err": f"{abs(c2['error_pp']['j_per_task']):.1f} and {abs(c8['error_pp']['j_per_task']):.1f}",
            "tok8": f"{c8['variants']['lookup']['tokens_per_s_per_user_pct']:+.0f}% against the measured {c8['measured']['tokens_per_s_per_user_pct']:+.0f}%",
            "cen": cen, "power": rg(lk("power")), "linear": rg(lk("linear")), "head": rg([c["head"]["energy_j_p50"] for c in cells]),
            "beats": sum(1 for c in cells if c["lookup"]["power"][cen]["energy_j_p50"] < c["head"]["energy_j_p50"]), "n": len(cells),
            "zero": rg([c["lookup"]["power"]["0"]["energy_j_p50"] for c in cells])}


K22 = _inv22()


def _inv22b():
    """Figures of INV-22b (the respec GPU run scored against the INV-22 prediction) for row 8, formatted from `inv22b_respec_score.json`.
    Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv22b_respec_score.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    m, a, ps = o["mean"]["metrics"], o["mean"]["acceptance"], o["prompt_share"]
    sg = lambda v: f"{v:+.1f}%"                                                                    # noqa: E731
    rng = lambda x: f"{sg(x['predicted_linear_pct'])} to {sg(x['predicted_power_pct'])}"           # noqa: E731
    j, lat, tp = m["j_per_task_pct"], m["task_latency_p50_pct"], m["tokens_per_s_per_user_pct"]
    return {"j": sg(j["measured_pct"]), "j_rng": rng(j), "j_pp": f"{abs(j['error_pp']):.1f}", "j_reps": ", ".join(sg(v) for v in j["repeat_values_pct"]),
            "lat": sg(lat["measured_pct"]), "lat_rng": rng(lat), "lat_pos": lat["position"],
            "lat_reps": ", ".join(f"{r['metrics']['task_latency_p50_pct']['position']}" for r in o["repeats"]),
            "tp": sg(tp["measured_pct"]), "tp_rng": rng(tp), "tp_pp": f"{abs(tp['error_pp']):.0f}",
            "acc": f"{a['mean_acceptance_length']:.2f}", "acc_lines": f"{a['line_mean_acceptance_length']:.2f}", "acc_rng": f"{a['predicted_linear']:.2f} to {a['predicted_power']:.2f}",
            "acc1": f"{o['first_run']['mean_acceptance_length_pooled']:.2f}", "draft": f"{100 * a['draft_acceptance']:.0f}%",
            "share2": f"{ps['respec_v2']['share_output_weighted_all']:.2f}", "share1": f"{ps['first_run_v1']['share_output_weighted_all']:.2f}",
            "implied": f"{o['implied_share']['of_measured_mean_acceptance_length']:.2f}"}


K22B = _inv22b()


def _inv25():
    """Figures of INV-25 (bottlenecks of the reference GPU systems, RQ-17) for rows 8, 9 and 11, read from `inv25_reference_bottlenecks.json`, so the
    row text cannot drift from the data. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv25_reference_bottlenecks.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    cs = [c for c in o["cells"] if c.get("cf_verdict")]
    allc = o["cells"]
    p = lambda v, d=0: f"{v * 100:.{d}f}%"                                                          # noqa: E731
    rg = lambda xs, d=0: f"{p(min(xs), d)} to {p(max(xs), d)}"                                      # noqa: E731
    prim = lambda k: len([c for c in cs if c["cf_verdict"]["limit"] == k])                          # noqa: E731
    kvr = len([c for c in cs if c["cf_verdict"]["recovers"]["kvcap"]])
    hs = lambda c: c["thresholds"]["scheduling"]["host_scheduler_200us_exposed_share_of_instance_time"]   # noqa: E731
    over = [c for c in allc if c["task_budget_share"]["host"] > 0.05]
    tool = [c["task_budget_share"]["tool"] for c in allc]
    dec = [c["task_budget_share"]["decode"] for c in allc]
    ia = [c for c in cs if c["workload"] == "interactive"]
    hl = max(c["utilisation"]["host_link"] for c in allc)
    base = (f"INV-25 (R4, {len(allc)} cells: Llama-3-70B, Llama-3-8B and Mixtral-8x7B on 8 x H100 and 8 x B200 with vLLM-style serving, the author's interactive, the public-trajectory and a reasoning-heavy workload; capacity by INV-19's bracketing probe; "
            "one seed; results/investigation/inv25_reference_bottlenecks.md): ")
    r8 = (base + f"where the target is lost, doubling one resource of the device at the first missing burst gives the largest gain from HBM bandwidth in {prim('HBM bandwidth')} of {len(cs)} cells, from KV capacity in {prim('KV capacity')} and from compute (prefill of long contexts) in {prim('compute')} "
          f"({len([c for c in ia if c['cf_verdict']['limit'] == 'compute'])} of {len(ia)} interactive cells); decode is {rg([c['device_time_share']['decode'] for c in allc])} of device time and {rg(dec)} of task wall time at capacity, prefill {rg([c['device_time_share']['prefill'] for c in allc])} of device time (an attribution).")
    r9 = (base + f"the host link is not a bandwidth limit (at most {p(hl)} of a PCIe Gen5 x16 link at capacity), the scale-up link at most {p(max(c['utilisation']['scale_up_share_of_busy'] * (1 - c['device_time_share']['idle']) for c in allc))} of device time and board power at most "
          f"{p(max(c['utilisation']['board_w'] / c['utilisation']['tdp_w'] for c in allc))} of the limit; KV swaps stall steps because the simulator serialises them with compute: that costs more than 5% of task wall time in {len(over)} of {len(allc)} cells (the public-trajectory workload, up to {p(max(c['task_budget_share']['host'] for c in allc))}), and an overlapped copy engine is the software fix.")
    r11 = (base + f"a host scheduler at INV-12's 200 µs base, repeated at each cell's capacity count, exposes {rg([hs(c) for c in allc], 1)} of device time against mean steps of {min(c['thresholds']['scheduling']['mean_step_s'] for c in allc) * 1e3:.0f} to {max(c['thresholds']['scheduling']['mean_step_s'] for c in allc) * 1e3:.0f} ms; "
            f"a decision of {min(c['thresholds']['scheduling']['host_decision_time_for_5pct_of_step_s'] for c in allc) * 1e3:.1f} ms or more would cost 5% of a step.")
    r4 = (base + f"KV capacity is the first limit in {prim('KV capacity')} of {len(cs)} cells and the second (its doubling alone regains the target) in {kvr}; the KV pool is 90% or more occupied at most capacity runs, which includes the prefix cache filling free memory, so occupancy alone overstates the limit.")
    r6 = (base + f"tool wait is {rg(tool)} of a capacity-loaded task's wall time, so it is not the dominant part there (decode is); no chip changes it.")
    return {"r4": r4, "r6": r6, "r8": r8, "r9": r9, "r11": r11}


K25 = _inv25()
def _inv22c():
    """Figures of INV-22c (natural-stop L4 run, prompt-lookup replay on recorded agent text) for row 8, from `inv22c_lookup_real_text.json`.
    Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv22c_lookup_real_text.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    g, r = o["gpu"], o["replay"]
    pa, ds = r["pooled"]["all"], r["datasets"]
    sg = lambda v: f"{v:+.1f}%"                                                                    # noqa: E731
    lp = g["loops"]["baseline"]["by_n"]["8"]["share_of_requests"]
    return {"j": sg(g["mean"]["metrics"]["j_per_task_pct"]["change_of_means_pct"]), "stopped": g["repetition"]["baseline"]["requests_stopped_before_planned_length"],
            "reqs": g["repetition"]["baseline"]["requests"], "loop8": f"{100 * lp:.0f}%", "self": f"{100 * g['repetition']['baseline']['self_share']:.0f}%",
            "acc_l4": f"{g['mean']['acceptance']['mean_acceptance_length']:.2f}", "turns": f"{pa['turns']:,}",
            "acc": f"{pa['recent']['mean_acceptance_length']:.2f}", "tps": f"{pa['recent']['tokens_per_step']:.2f}",
            "acc_rng": f"{min(d['all']['recent']['mean_acceptance_length'] for d in ds.values()):.2f} to {max(d['all']['recent']['mean_acceptance_length'] for d in ds.values()):.2f}",
            "tps_rng": f"{min(d['all']['recent']['tokens_per_step'] for d in ds.values()):.2f} to {max(d['all']['recent']['tokens_per_step'] for d in ds.values()):.2f}",
            "look": f"{100 * pa['lookup_share']:.0f}%", "look_l4": f"{100 * g['repetition']['baseline']['lookup_share']:.0f}%",
            "call_tps": f"{r['pooled']['by_segment']['call']['recent']['tokens_per_step']:.2f}", "text_tps": f"{r['pooled']['by_segment']['text']['recent']['tokens_per_step']:.2f}",
            "save": f"{100 * (1 - 1 / pa['recent']['tokens_per_step']):.0f}%", "save_l4": f"{100 * (1 - 1 / g['mean']['acceptance']['mean_acceptance_length']):.0f}%",
            "loops_real": f"{100 * r['pooled']['loops']['all']['8'] / r['pooled']['loops']['all']['turns']:.0f}%",
            "n_traj": r["pooled"]["trajectories"]}


K22C = _inv22c()


def _inv23():
    """Figures of INV-23 (timed public traces, TraceLab) for row 1, read from `inv23_timed_public_traces.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv23_timed_public_traces.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    C, A, cmp_ = o["classes"], o["author"]["classes"], {m["comparison"]: m for m in o["call_length_by_model"]["matched_percent_change"]}
    sh = lambda a: round(100 * a["tool_wait_vs_model_time"]["tool_share_of_task_time"])                  # noqa: E731
    ci, cu, cl, xi, xu = (C[k] for k in ("claude_interactive", "claude_unattended", "claude_unattended_long", "codex_interactive", "codex_unattended"))
    mt = lambda a: a["model_time_s"]["p50"]                                                              # noqa: E731
    gm = lambda k: next(v for n, v in cmp_.items() if n.startswith(k))                                   # noqa: E731
    sg = lambda v: f"{v:+.0f}%"                                                                          # noqa: E731
    return {"n_claude": ci["sessions"] + cu["sessions"], "n_i": ci["sessions"], "n_u": cu["sessions"], "n_codex": xi["sessions"] + xu["sessions"],
            "users": o["meta"]["users_pseudonymous"], "ci": sh(ci), "cu": sh(cu), "cl": sh(cl), "xi": sh(xi), "xu": sh(xu),
            "ai": sh(A["interactive"]), "asub": sh(A["subagent"]), "aun": sh(A["unattended"]),
            "p99i": round(ci["tool_wait_s"]["p99"]), "p99u": round(cu["tool_wait_s"]["p99"]), "p50i": f"{ci['tool_wait_s']['p50']:.2f}", "p50u": f"{cu['tool_wait_s']['p50']:.2f}",
            "cs_lo": f"{100 * min(ci['cached_share_token_weighted'], cu['cached_share_token_weighted'], xi['cached_share_token_weighted']):.1f}",
            "cs_hi": f"{100 * max(ci['cached_share_token_weighted'], cu['cached_share_token_weighted'], xi['cached_share_token_weighted']):.1f}",
            "first": round(ci["first_step_total_input"]["p50"] / 1000), "mti": f"{mt(ci):.1f}", "mta": f"{mt(A['interactive']):.1f}",
            "fan": f"{100 * ci['agent_call_step_share']:.1f}", "afan": f"{100 * A['interactive']['agent_call_step_share']:.1f}",
            "opus_sub_mt": f"{gm('author: sub-agent Opus 5.5 against interactive')['model_time_p50']:+.0f}%",
            "opus_sub_out": sg(gm("author: sub-agent Opus 5.5 against interactive")["output_p50"]),
            "son_mt": sg(gm("author: sub-agent Sonnet 5.5 against one-brief")["model_time_p50"]),
            "tier_mt": sg(gm("author: sub-agent Opus 5.5 against sub-agent")["model_time_p50"]),
            "tl_out": sg(gm("TraceLab Claude: Opus unattended against")["output_p50"]), "tl_mt": sg(gm("TraceLab Claude: Opus unattended against")["model_time_p50"]),
            "tl_son": sg(gm("TraceLab Claude: claude-sonnet-4-6")["output_p50"]), "tl_cx": sg(gm("TraceLab Codex: gpt-5.5 unattended against")["output_p50"]),
            "tl_p90u": f"{cl['tool_wait_s']['p90']:.1f}", "sub_p90": round(A["subagent"]["tool_wait_s"]["p90"])}


K23 = _inv23()


def _screen():
    """INV-06's current figures (geometric mean of the per-cell ratios since INV-30) and INV-13's, read from their JSON files, for decisions 5 and 6. Empty when a file is missing."""
    d = os.path.join(ROOT, "results", "investigation")
    try:
        a = json.load(open(os.path.join(d, "inv06_screening.json")))["ranking"]
        b = json.load(open(os.path.join(d, "inv13_three_workloads.json")))
    except OSError:
        return {}
    pc = lambda v: f"{abs(v) * 100:.0f}%"                                                           # noqa: E731
    rc = a["levers"]["prefix"]["metrics"]["cost_per_success"]
    mg = a["marginals"]["adaptive | prefix"]["energy_per_task"]
    mk, ms = a["marginals"]["keep | prefix"]["energy_per_task"], a["marginals"]["swap | prefix"]["energy_per_task"]
    f13 = {r["finding"]: r for r in b["findings"]}
    pf = f13["Prefix caching alone cuts task latency, energy and cost"]["values"]
    pol = f13["The same tool-wait KV policy (keep, swap, adaptive) has the largest cost gain alone"]["values"]
    ig = f13["Idle gating saves most of energy on the SRAM ASIC and least on H100 and B200"]["values"]["agent-public"]
    ie = f13["Idle gating (assumed 50% of static power) cuts energy and leaves cost unchanged (never worse)"]["values"]["agent-public"]["energy_per_task"]
    return dict(prefix_cost=pc(rc["ref_cells"]["geomean"]), prefix_lo=pc(rc["ref_cells"]["min"]), prefix_hi=pc(rc["ref_cells"]["max"]),
                adaptive_m=pc(mg["geomean"]), keep_m=pc(mk["geomean"]), swap_m=pc(ms["geomean"]), adaptive_med=pc(mg["median"]),
                p13=[pf[w]["cost_per_success"].lstrip("+").lstrip("-") for w in ("agent", "agent-measured", "agent-public")],
                pol=[pol[w]["winner"] for w in ("agent", "agent-measured", "agent-public")], ig_pub=ie.lstrip("+"), ig_sram=ig["sram-asic"].lstrip("+").split(".")[0] + "%",
                ig_h100=ig["h100"].lstrip("+").split(".")[0] + "%", ig_b200=ig["b200"].lstrip("+").split(".")[0] + "%")


SC = _screen()


def _inv24():
    """Figures of INV-24 (usage mix and the independently timed workloads) for rows 1, 3, 4, 6 and 12, read from `inv24_usage_mix.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv24_usage_mix.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    INT, UNA, SUB = "agent-timed-public-interactive", "agent-timed-public-unattended", "agent-measured-subagent"
    cs, M, P = o["capacity_vs_speed"], o["mixes"], o["presets"]
    x = lambda v: f"{v:.1f}x" if v < 10 else f"{v:.0f}x"                                           # noqa: E731
    p = lambda v: f"{v * 100:.0f}%"                                                                # noqa: E731
    d = lambda v: f"${v:.2f}"                                                                      # noqa: E731
    dec = {r["finding"]: r for r in o["decisive"]["rows"]}
    n_ok, n = sum(1 for r in o["decisive"]["rows"] if r["survives"]), len(o["decisive"]["rows"])
    ig = dec["idle gating on energy per task"]["values"]
    sram = {w: v["sram-asic"] for w, v in next(r for r in o["decisive"]["rows"] if r["kind"] == "idle_by_system")["values"].items()}
    ie, un, sub = cs["70b"][INT + "-first10"], cs["70b"][UNA], cs["70b"][SUB]
    r = lambda k: M[k]["pair"]["ratio"]                                                            # noqa: E731
    kw = {k: M[k]["capacity"]["kv_waiting_gb_per_100_sessions"] for k in ("mix-int80", "mix-today", "mix-unatt80")}
    kg = {k: M[k]["capacity"]["kv_gb_per_waiting_session"] for k in ("mix-int80", "mix-today", "mix-unatt80")}
    kshare = {k: M[k]["capacity"]["sessions_waiting_share"] for k in ("mix-int80", "mix-today", "mix-unatt80")}
    sh = lambda q: f"{p(P[q]['measured_tool_share'])} measured, {p(sum(P[q]['sim_tool_share_70b_gpu']) / 2)} simulated (70B on H100 and B200)"   # noqa: E731
    K = {}
    K["r1"] = (f" INV-24 (R4, decisive cells of INV-13 on TraceLab's timed presets, {sh(INT)} for interactive and {sh(UNA)} for unattended 50+ steps; the author's sub-agent class as the heavy tail): "
               f"{n_ok} of {n} decisive findings keep their sign on all five workloads (prefix caching, speculation, FP8 KV, idle gating and the `all` stack gain on every one); "
               f"the best single lever, the best tool-wait KV policy and the claim that a KV policy adds under 10% of energy over a prefix cache do not hold at 20% to 48% tool share (they differ by workload), so those were checked only at 55% to 88% and are narrowed. "
               f"The simulated tool shares sit 8 to 9 points above the measured ones for TraceLab and the author's interactive preset sits 23 points below; they are not within 5 points.")
    K["r3"] = (f" INV-24 (R4, bracketing probe, 70B two seeds): on TraceLab unattended the capacity-first design is {x(un['cost_ratio'])} cheaper per successful task ({d(un['usd_capacity'])} against {d(un['usd_speed'])}) and {x(sub['cost_ratio'])} on the author's sub-agent class, so the winner holds there. "
               f"On TraceLab interactive turns the winner changes: the capacity-first design misses a 2 s first token on every cold first call at any load, and with 10 s allowed for a session's first call (an assumption) it holds about {ie['in_flight_capacity']:.0f} sessions and the speed-first design is cheaper ({x(ie['cost_ratio'])}; {x(o['steady_checks'][0]['ratio_steady'])} to {x(o['steady_checks'][1]['ratio_steady'])} at steady arrivals); at 8B capacity-first still wins ({x(cs['8b'][INT + '-first10']['cost_ratio'])}). "
               f"The cause is first-call prefill and the first-token target, not tool share.")
    K["r4"] = (f" INV-24 (R4, 70B, FP8 KV, capacity-first design at its capacity point): the KV demand of sessions waiting for a tool rises from {kw['mix-int80']:.0f} GB per 100 sessions in flight at 80% interactive sessions to {kw['mix-today']:.0f} (today's TraceLab ratio) and {kw['mix-unatt80']:.0f} at 80% unattended (measured over every session's whole life: a waiting session holds {kg['mix-int80']:.0f} to {kg['mix-unatt80']:.0f} GB, a context of about 60,000 to 70,000 tokens at 160 KiB a token, and what rises is the {p(kshare['mix-int80'])} to {p(kshare['mix-unatt80'])} of session time spent waiting); "
               f"keeping KV over tool waits is the best single policy on both timed presets (on the other workloads the best single policy varies).")
    K["r6"] = (f" INV-24 (R4, geometric mean over 6 cells, tool shares 46% and 48%): idle gating saves {p(ig[INT])} of energy per task on TraceLab interactive and {p(ig[UNA])} on unattended, against {p(ig['agent-public'])} on the public preset at 87%, and {p(sram[INT])} and {p(sram[UNA])} on the SRAM chip ({p(sram['agent-public'])} there); "
               f"the saving follows utilisation at 0.1 sessions a second rather than tool share, so it falls from the 87% preset as expected but not in the order of tool share. Still an assumed 50% of static power.")
    K["r12"] = (f" INV-24 (R4): the cost ratio speed-first over capacity-first is {x(r('mix-int80'))} at 80% interactive sessions, {x(r('mix-today'))} at TraceLab's session ratio and {x(r('mix-unatt80'))} at 80% unattended (sub-agent as the unattended part {x(r('mix-today-sub'))} to {x(r('mix-unatt80-sub'))}): the lead narrows, not widens, with unattended share, and v* is {d(M['mix-int80']['pair']['v_star'])}, {d(M['mix-today']['pair']['v_star'])} and {d(M['mix-unatt80']['pair']['v_star'])} an hour. "
                f"In an interactive-dominated mix (76% of calls) the speed-first design is at parity or cheaper, so the build case for a capacity-first chip rests on the share of unattended work.")
    return K


K24 = _inv24()

def _inv28():
    """Figures of INV-28 (the agentic scenario AGS-1) for rows 12 and 13, read from `inv28_agentic_scenario.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv28_agentic_scenario.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    G, f, sp = o["groups"], o["finding"], o["finding"]["spearman"]
    cheapest = {g["key"]: g["top_by_cost"] for g in G}
    n = f["cells"]
    names = {"b200": "B200", "capacity": "the capacity-first design", "speed": "the speed-first design"}
    cost_first = "; ".join(f"{g['size'].upper()} {'interactive' if g['scenario'] == 'AGS-1I' else 'unattended'} {names.get(g['top_by_cost'], g['top_by_cost'])} at ${min(r['usd_per_task'] for r in g['rows'].values() if r.get('usd_per_task') is not None):.4f}"
                          for g in G)
    base = " INV-28 (R4, scenario AGS-1, rules written and the prediction committed before any run): "
    K = {}
    K["r12"] = (base + f"cost per successful task is scored at the largest session count that meets the per-call latency target (2 s to the first token, 30 ms a token, 90% of calls) and, for unattended sessions of 50 or more steps, a task deadline, with tool waits counted as wall time. "
                f"Cheapest in each of {n} cells: {cost_first}. The design ranked first by tokens/s per accelerator is B200 in every cell and the cheapest in {n - f['cells_top_by_tokens_differs_from_top_by_cost']} of {n}; "
                f"the design with the highest tokens/s per user is the cheapest in {n - f['cells_top_by_user_speed_differs_from_top_by_cost']} of {n}. "
                f"Rank correlation of tokens/s per accelerator with cost is {min(sp.values()):.2f} to {max(sp.values()):.2f}, so the cost ranking is mostly kept but the winner changes. "
                f"The task deadline sets the session count of {f['unattended_designs_set_by_deadline']} of {f['unattended_passing_designs']} passing unattended designs. One seed; the deadline factor, the 10 s first call and the prices are assumptions.")
    K["r13"] = (base + f"the acceptance test to run on a first board or first silicon is this scenario's metric, cost and energy per successful task at the largest passing session count, with tokens/s per accelerator and per user as secondary figures. "
                f"A bring-up report that quotes only tokens/s per accelerator would name the cheapest design in {n - f['cells_top_by_tokens_differs_from_top_by_cost']} of {n} cells, so the report has to carry the session count, the latency rules and the task rule beside any throughput figure. "
                f"Nothing here has been run on hardware.")
    return K


K28 = _inv28()


def _inv29():
    """Figures of INV-29 (die cost and dependability) for rows 12 and 13, read from `inv29_die_cost.json` and `inv29_dependability.json`. Empty when the files are not there."""
    pd = os.path.join(ROOT, "results", "investigation", "inv29_die_cost.json")
    pf = os.path.join(ROOT, "results", "investigation", "inv29_dependability.json")
    if not (os.path.exists(pd) and os.path.exists(pf)):
        return {}
    v = json.load(open(pd))["verdict"]
    rows = json.load(open(pf))["rows"]
    cap = [r for r in rows if r["design"] == "capacity-first"]
    spd = [r for r in rows if r["design"] == "speed-first"]
    pc = lambda r, c: 100 * r["cases"][c]["extra_cost_share"]                                         # noqa: E731
    rg = lambda xs, f: f"{f(xs):.2f}"                                                                # noqa: E731
    K = {}
    K["r12"] = (f" INV-29 (R4, die-cost model of Hennessy and Patterson 1.6 with public and assumed inputs; RQ-21 {'held' if v['held'] else 'not held'}): the process node moves the cost per successful task by {v['node_effect_ratio']['gmean']:.2f}x "
                f"(geometric mean over {v['node_effect_ratio']['n']} cases, at most {v['node_effect_corners']['max']:.2f}x with every input at a corner) while the memory choice moves it {v['memory_choice_simulated']['gmean']:.1f}x "
                f"({v['memory_choice_simulated']['min']:.1f}x to {v['memory_choice_simulated']['max']:.1f}x, simulated; {v['memory_choice_repriced']['gmean']:.1f}x repriced). A 3 nm die uses {100 * (1 - v['energy_3nm_over_7nm']):.0f}% less dynamic energy per operation (assumed) for {v['cost_3nm_over_7nm']['gmean']:.2f}x the cost per task, "
                f"because capital is {100 * v['capital_share']:.0f}% of it and HBM, package and board are most of the chip; HBM at the spot price instead of the long-term price lifts the chip {v['hbm_spot_over_long_term']:.1f}x, more than any node. "
                f"The wafer prices of 3 nm and the LPDDR5X and DDR5 prices per GB are assumed and not source-checked.")
    K["r13"] = (f" INV-29 (R4, series-system failure model with one public anchor, 419 unexpected interruptions in 54 days on 16,384 GPUs, arXiv 2407.21783, applied as an assumed 0.25x to 4x): a failure adds "
                f"{pc(cap[0], 'middle'):.4f}% to the cost per successful task of the three-chip capacity-first design (up to {max(pc(r, 'high') for r in cap):.2f}% at the pessimistic end) and {min(pc(r, 'middle') for r in spd):.2f}% to {max(pc(r, 'middle') for r in spd):.2f}% for the 280-chip speed-first design "
                f"(up to {max(pc(r, 'high') for r in spd):.1f}%). The larger effect is the blast radius: a failed instance takes down {min(r['sessions_disturbed_per_failure'] for r in cap):.0f} to {max(r['sessions_disturbed_per_failure'] for r in cap):.0f} sessions on the capacity-first design and "
                f"{min(r['sessions_disturbed_per_failure'] for r in spd):.0f} to {max(r['sessions_disturbed_per_failure'] for r in spd):.0f} on the speed-first, so bring-up has to show the resume path (recompute or fetch a parked copy of the KV) and the repair time, not only the failure rate. "
                f"No failure data exists for the proposed chip; the rate is borrowed.")
    return K


K29 = _inv29()



def _inv33():
    """Figures of INV-33 (DRAM supply outlook, RQ-27) for rows 3, 4 and 12, read from `inv33_dram_supply_outlook.json`. Empty when the file is not there.
    Each block stays at 70 words or fewer."""
    path = os.path.join(ROOT, "results", "investigation", "inv33_dram_supply_outlook.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    P, V, H = o["prices"], o["verdict"], o["die_cost"]["held_by_year"]
    q = lambda t: f"{int(t)} Q{round((t - int(t)) * 4) + 1}"                                         # noqa: E731
    base = "INV-33 (RQ-27, web sources read 6 Dec 2026; analyst forecasts and company guidance, not measurements): "
    K = {}
    K["r3"] = (" " + base + f"analysts put the first fall in DDR5 contract prices between {q(V['analyst_first_relief_commodity'][0])} and {q(V['analyst_first_relief_commodity'][2])}, and the makers guide tight supply through 2028 or longer. "
               f"HBM for 2027 is almost all contracted (Micron: the vast majority; SK hynix: over half of 2027 and 2028 capacity), so a first chip should not plan on an HBM allocation in 2027; LPDDR5X has no end date of its own in any source found.")
    K["r4"] = (" " + base + f"LPDDR5X is about ${P['lpddr5x']['2026']['values'][1]:.0f} a GB in late 2026 (${P['lpddr5x']['2026']['values'][0]:.0f} to ${P['lpddr5x']['2026']['values'][2]:.0f}); "
               f"a pool of it for parked KV costs more than twice what was assumed, and its 2027 middle case is ${P['lpddr5x']['2027']['values'][1]:.0f} a GB.")
    mt = {(r["year"], r["corner"], r["design"]): r["memory_usd"] for r in o["die_cost"]["memory_terms"]}
    Y = o["die_cost"]["years"]
    mid = {y: Y[y]["anchor_fixed"]["memory_choice_same_corner"]["hbm_middle_lpddr_middle"] for y in ("2026", "2027")}
    K["r12"] = (" " + base + f"memory price ranges decide the cost case. In 2026 the memory of a 256 GB LPDDR5X chip costs ${mt[(2026, 'low', 'lp8')]:,.0f} to ${mt[(2026, 'high', 'lp8')]:,.0f} and a four-stack chip's ${mt[(2026, 'low', 'hbm-4')]:,.0f} to ${mt[(2026, 'high', 'hbm-4')]:,.0f}, "
                f"so at middle prices the LPDDR5X chip costs {mid['2026']:.1f}x ({mid['2027']:.1f}x in 2027) the four-stack chip per task, and {min(h['memory_distance_min'] for h in H.values()):.1f}x to {max(h['memory_distance_max'] for h in H.values()):.0f}x over all price pairs 2026 to 2028. "
                f"The node moves it by at most {max(h['node_max'] for h in H.values()):.2f}x (RQ-21 holds).")
    return K


K33 = _inv33()


def _inv35():
    """Figures of INV-35 (INV-26's no-HBM comparison repriced with INV-33's memory tables) for rows 3 and 12, read from `inv35_nohbm_repriced.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv35_nohbm_repriced.json")
    if not os.path.exists(path):
        return {}
    S = json.load(open(path))["summary"]
    ra = lambda a: f"{a[0]:.1f}x to {a[1]:.1f}x"                                                    # noqa: E731
    g8 = [min(S["2026_8b_over_gpu"][0], S["2027_8b_over_gpu"][0]), max(S["2026_8b_over_gpu"][1], S["2027_8b_over_gpu"][1])]
    h8 = [min(S["2026_8b_over_hbm"][0], S["2027_8b_over_hbm"][0]), max(S["2026_8b_over_hbm"][1], S["2027_8b_over_hbm"][1])]
    f7 = [min(S["2026_70b_fp8_over_gpu"][0], S["2027_70b_fp8_over_gpu"][0]), max(S["2026_70b_fp8_over_gpu"][1], S["2027_70b_fp8_over_gpu"][1])]
    base = "INV-35 (R4, INV-26's simulated capacities priced with INV-33's 2026 and 2027 memory tables at the low, middle and high corner; no new simulator runs): "
    K = {}
    K["r3"] = (" " + base + f"at 8B the best no-HBM chip costs {ra(h8)} the four-stack chip and {ra(g8)} the best GPU; at 70B in FP8, {ra(f7)} the best GPU. "
               f"No no-HBM design beats the best GPU at any price in the tables ({S['cells_with_both']} cells; lowest ratio {S['min_no_hbm_over_gpu']:.1f}x).")
    K["r12"] = (" " + base + f"with sourced memory prices the case for a chip without HBM is weaker than at the simulator's price rule: the cheapest no-HBM design stays {S['min_no_hbm_over_gpu']:.1f}x or more above the best GPU, and the four-stack chip stays cheaper than the no-HBM design "
                f"{'in every cell' if S['memory_choice_holds'] else 'in most cells'}.")
    return K


K35 = _inv35()


def _inv40():
    """Figures of INV-40 (INV-20's speed-first against capacity-first map repriced with INV-33's memory tables) for rows 1, 3 and 12, read from `inv40_inv20_repriced.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv40_inv20_repriced.json")
    if not os.path.exists(path):
        return {}
    R = json.load(open(path))
    S = R["sizes"]["70b"]["summary"]
    cells = R["sizes"]["70b"]["cells"]
    n = S["rule"]["cells"]
    x = lambda v: f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"             # noqa: E731
    mid, m27, hi = S["2026|middle"], S["2027|middle"], S["2026|high"]
    fl = [c for c in cells if not c["at"]["2026|high"]["capacity_cheaper"]]
    fl_r = [c["at"]["2026|high"]["ratio"] for c in fl]
    p = R["usd_per_device_hour"]
    ex = next(r for r in R["inv24"] if r["size"] == "70b" and r["preset"] == "agent-timed-public-interactive-first10")
    exr = [ex["at"][k]["ratio"] for k in ex["at"]]
    base = ("INV-40 (R4, INV-20's and INV-24's measured capacities priced with INV-33's 2026 and 2027 HBM3e tables at the low, middle and high corner; the four-stack chip against the one-stack SRAM chip, H100 anchored at $3.00 an hour; no new simulator runs): ")
    K = {}
    K["main"] = (base + f"capacity-first is cheaper per successful task in {mid['capacity_cheaper_cells']} of {n} cells of the 70B map at 2026 middle prices ({x(mid['ratio_min'])} to {x(mid['ratio_max'])} dearer for speed-first, against {x(S['rule']['ratio_min'])} to {x(S['rule']['ratio_max'])} at the simulator's price rule) and at 2027 middle prices ({x(m27['ratio_min'])} to {x(m27['ratio_max'])}). "
                 f"At the high corner (HBM3e ${R['memory_tables']['2026']['hbm3e'][2]:.2f} a GB, the reported spot price of a stack) it is cheaper in {hi['capacity_cheaper_cells']} of {n}: the {len(fl)} coding-shape cells at 2%, 10%, 50%, 70% and 90% tool share fall to {x(min(fl_r))} to {x(max(fl_r))}, so speed-first is cheaper there by up to {round((1 - min(fl_r)) * 100)}%, because four HBM stacks make the capacity-first hour {p['2026|high']['capacity'] / p['2026|high']['speed']:.2f}x the speed-first hour against {R['rule_usd_per_device_hour']['capacity'] / R['rule_usd_per_device_hour']['speed']:.2f}x at the rule. "
                 f"The reasoning column stays {x(min(c['at']['2026|high']['ratio'] for c in cells if c['t'] == 1.0))} or more. On short interactive turns at 70B speed-first costs {x(min(exr))} to {x(max(exr))} of capacity-first across the six price points (assuming 10 s for a first call). ")
    K["r1"] = " " + K["main"]
    K["r3"] = " " + K["main"]
    K["r12"] = (" " + base + f"the build case for a capacity-first chip against a speed-first chip covers {mid['capacity_cheaper_cells']} of {n} cells at 2026 and 2027 middle memory prices and {hi['capacity_cheaper_cells']} of {n} at the reported spot price of HBM, where speed-first wins the coding corner by up to {round((1 - min(c['at']['2026|high']['ratio'] for c in R['sizes']['70b']['cells'] if not c['at']['2026|high']['capacity_cheaper'])) * 100)}%.")
    return K


K40 = _inv40()


def _inv36():
    """Figures of INV-36 (INV-08's design points re-run with INV-19's bracketing probe) for rows 3, 4, 10 and 12, read from `inv36_inv08_bracketed.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv36_inv08_bracketed.json")
    if not os.path.exists(path):
        return {}
    R = json.load(open(path))
    cells, F = R["cells"], {f["id"]: f for f in R["findings"]}
    pp = {(r["model"], r["preset"], r["placement"]): r for r in R["per_placement"]}
    four = lambda c, k: c[k]["generic"]["hbm-4"] / c[k]["best_gpu"] - 1                     # noqa: E731
    pc = lambda v: f"{abs(v) * 100:.0f}%"                                                       # noqa: E731
    NAMES36 = {"llama3-8b": "Llama-3-8B", "llama3-70b": "Llama-3-70B", "mixtral-8x7b": "Mixtral-8x7B"}
    cheap_r = [c for c in cells if four(c, "rule") < 0]
    cheap_h = [c for c in cells if four(c, "headline") < 0]
    d70 = [c for c in cells if c["model"] == "llama3-70b"]
    srm_r = [c["rule"]["sram_to_gpu"] for c in cells]
    srm_h = [c["headline"]["sram_to_gpu"] for c in cells]
    held = {pl: pp[("llama3-70b", "agent-measured", pl)]["sessions_in_progress"] for pl in ("sram-only", "sram+hbm-kv", "sram+lpddr-kv", "hbm-4", "b200", "h100")}
    kv = R["kv_placement_effect"]
    sg = R["decision_figures"]["sessions_per_chip_gpu"]
    mix = R["decision_figures"]["mixtral_over_70b_agent"]
    m = R["meta"]
    S = R.get("seeds")

    def seeds_of(basis):
        bs = [(c, c["basis"][basis]) for c in S["cells"] if basis in c["basis"]]
        mean = {(c["model"], c["preset"]): b["four_stack_vs_best_gpu"]["mean"] for c, b in bs}
        return {"cheaper": [c for c, b in bs if b["verdict"] == "cheaper"], "dearer": [c for c, b in bs if b["verdict"] == "dearer"],
                "unsettled": [c for c, b in bs if b["verdict"] == "not settled"], "lo": min(mean.values()), "hi": max(mean.values()), "mean": mean,
                "cv": max(b["four_stack_vs_best_gpu"]["cv"] for _, b in bs), "width": max(b["bracket_width_max"] for _, b in bs),
                "sram": [b["sram_to_best_gpu"]["mean"] for _, b in bs if b["sram_to_best_gpu"]]}
    rngp = lambda xs: pc(min(xs)) if pc(min(xs)) == pc(max(xs)) else f"{pc(min(xs))} to {pc(max(xs))}"    # noqa: E731
    names = lambda cs: ", ".join(sorted({NAMES36[c["model"]] for c in cs})) or "none"                  # noqa: E731
    base = (f"INV-36 (R4, INV-08's design points with INV-19's bracketing capacity probe: the largest session count that meets the latency target, a measured run on each side; {m['n_brackets']} brackets, one seed; "
            "cost at the simulator's price rule and at INV-33's 2026 middle memory prices): ")
    if S:
        sr, sh = seeds_of("rule"), seeds_of("headline")
        ns = len(S["seeds"])
        base3 = (f"INV-36 with INV-38's seeds (R4, INV-08's design points with INV-19's bracketing capacity probe: the largest session count that meets the latency target, a measured run on each side; {m['n_brackets']} brackets at seed 1, "
                f"then seeds 2 and 3 for all {S['tables']['configurations_compared']} configurations (INV-38, INV-41, INV-44, INV-45); cost at the simulator's price rule and at INV-33's 2026 middle memory prices; means are over {ns} seeds): ")
    else:
        base3 = base
    K = {}
    if S:
        mr = sr["mean"]
        lead = (f"the four-stack HBM3e chip is not the cheapest per successful task in every cell, and which cells it wins depends on the price basis more than on the seed. At the simulator's rule it is {pc(min(sr['lo'], 0))} cheaper to {pc(sr['hi'])} dearer than the best GPU: "
                f"cheaper at every seed in {len(sr['cheaper'])} of 6 cells ({names(sr['cheaper'])}, by {pc(max(mr[(c['model'], c['preset'])] for c in sr['cheaper']))} to {pc(min(mr[(c['model'], c['preset'])] for c in sr['cheaper']))}) and dearer at every seed in {len(sr['dearer'])} ({names(sr['dearer'])}), "
                f"where a B200 costs {rngp([1 - 1 / (1 + mr[(c['model'], c['preset'])]) for c in sr['dearer']])} less"
                + (f"; the sign is not settled in {len(sr['unsettled'])} ({'; '.join(NAMES36[c['model']] + ' ' + c['preset'] for c in sr['unsettled'])})" if sr["unsettled"] else "; the sign is settled in all 6 cells")
                + f". The seed-to-seed coefficient of variation of the ratio is at most {sr['cv'] * 100:.1f}%, but one bracket is up to {sr['width'] * 100:.0f}% wide, so a gap under that is not resolved by more seeds (Llama-3-70B `agent`: a mean of {mr[('llama3-70b', 'agent')] * 100:+.0f}%). "
                f"At INV-33's 2026 middle prices it is cheaper at every seed in {len(sh['cheaper'])} of 6 cells ({names(sh['cheaper'])}, by {pc(max((-sh['mean'][(c['model'], c['preset'])] for c in sh['cheaper']), default=0))} at most), dearer at every seed in {len(sh['dearer'])} and not settled in {len(sh['unsettled'])}. ")
        srm_note = f"; mean of {ns} seeds {min(sr['sram']):.1f}x to {max(sr['sram']):.1f}x at the rule" if sr["sram"] else ""
        if sr["sram"] and sh["sram"]:
            srm_r, srm_h, srm_note = sr["sram"], sh["sram"], f", mean of {ns} seeds"
    else:
        lead = (f"the four-stack HBM3e chip is not the cheapest per successful task in every cell. At the simulator's rule it is {pc(min(four(c, 'rule') for c in cells))} cheaper to {pc(max(four(c, 'rule') for c in cells))} dearer than the best GPU, cheaper in {len(cheap_r)} of 6 cells "
                f"({', '.join(sorted({NAMES36[c['model']] for c in cheap_r}))}, by {pc(max(four(c, 'rule') for c in cheap_r))} to {pc(min(four(c, 'rule') for c in cheap_r))}, inside the 28% seed noise of INV-19) and dearer in both 70B cells, where a B200 costs {pc(1 - 1 / (1 + four(d70[0], 'rule')))} and {pc(1 - 1 / (1 + four(d70[1], 'rule')))} less; at INV-33's 2026 middle prices it is cheaper in {len(cheap_h)} of 6 cells, by {pc(min(four(c, 'headline') for c in cheap_h))} at most. ")
        srm_note = ""
    K["r3"] = (base3 + lead +
               f"With DRAM cost doubled the four-stack chip against the best GPU is {F['F1b']['new'].replace('four-stack chip against the best GPU, ', '')}, so the lead rests on an assumed price rule. "
               f"The best placement with on-chip SRAM costs {min(srm_r):.1f}x to {max(srm_r):.1f}x the best GPU at the rule ({min(srm_h):.1f}x to {max(srm_h):.1f}x at INV-33 prices{srm_note}), so no SRAM placement beats the GPUs. "
               f"A 0.25 GiB SRAM cache in front of one HBM stack costs, as a multiple of an H100's cost per task at the simulator's rule, {F['F3b']['new'].replace('over the cells with a result, ', '').replace(' an H100 (simulator rule)', '')}. "
               f"On the 65,000-token trace at 70B the measured sessions in progress at the latency target (seed 1) are {held['sram+hbm-kv']:.0f} (SRAM weights, KV in HBM), {held['sram-only']:.0f} (all SRAM) and {held['hbm-4']:.0f}, {held['b200']:.0f} and {held['h100']:.0f} for the four-stack chip, B200 and H100. "
               "INV-08's ideal-pipeline bound (R4, extrapolated capacity, not measured with the probe) puts the SRAM systems at 0.21x (70B, long context) and 0.31x (Mixtral) of the best GPU's cost and at 0.97x for 70B on the shorter trace, so the all-SRAM result is a floor, not a verdict. "
               "With micro-batch pipelining across stages (INV-10, extrapolated capacity) the best all-SRAM placement per cell closes 1% to 35% of the gap to that bound and no cell's cheapest placement differs from the unpipelined case. The bound needs several times the sequences in flight (a pipeline re-reads each stage's weights per micro-batch) and the all-SRAM systems are limited by the KV that fits in SRAM. If extra sessions could fill the pipeline bubbles (assumed, an upper estimate) SRAM plus attached HBM would win two long-context cells. ")
    k3 = ((S or {}).get("tables") or {}).get("kv_placement_effect")
    if k3:
        kvtxt = (f"Parking the KV to host DRAM changed cost by a median {(k3['park-host']['median_mean'] - 1) * 100:+.1f}% (mean of the {len(k3['park-host']['per_seed'])} seeds' medians; {(k3['park-host']['median_min'] - 1) * 100:+.1f}% to {(k3['park-host']['median_max'] - 1) * 100:+.1f}% across seeds; "
                 f"{k3['park-host']['pairs']} matched pairs, single pairs {(k3['park-host']['min'] - 1) * 100:+.0f}% to {(k3['park-host']['max'] - 1) * 100:+.0f}%) and to an LPDDR5X pool {(k3['park-lpddr']['median_mean'] - 1) * 100:+.1f}% "
                 f"({(k3['park-lpddr']['median_min'] - 1) * 100:+.1f}% to {(k3['park-lpddr']['median_max'] - 1) * 100:+.1f}% across seeds; {k3['park-lpddr']['pairs']} pairs): the parking tier is a small effect on the median, but single placements move by tens of percent. ")
    elif kv:
        kvtxt = (f"Parking the KV to host DRAM changed cost by a median {(kv['park-host']['median'] - 1) * 100:+.1f}% ({kv['park-host']['pairs']} matched pairs, {round((kv['park-host']['min'] - 1) * 100) + 0:+d}% to {(kv['park-host']['max'] - 1) * 100:+.0f}%) and to an LPDDR5X pool {(kv['park-lpddr']['median'] - 1) * 100:+.1f}% ({kv['park-lpddr']['pairs']} pairs): the parking tier barely matters. ")
    else:
        kvtxt = ""
    K["r4"] = (base + f"sessions per chip at the latency target (seed 1): Llama-3-8B {sg['llama3-8b|agent|h100']:.1f} per H100 on the assumed trace and {sg['llama3-8b|agent-measured|h100']:.1f} on the 65,000-token trace; 70B {sg['llama3-70b|agent|h100']:.1f} per H100 and {sg['llama3-70b|agent|b200']:.1f} per B200 on the assumed trace. " + kvtxt)
    kvs = pp[("llama3-8b", "agent", "sram-only")]["usd_per_task_rule"]
    kvh = pp[("llama3-8b", "agent", "sram+hbm-kv")]["usd_per_task_rule"]
    K["kv_sram"] = f"KV in SRAM limits the all-SRAM placements: Llama-3-8B costs ${kvs:.2f} per task at the simulator's rule with KV in SRAM against ${kvh:.4f} with KV in attached HBM (INV-36, assumed trace). "
    K["r10"] = (base + "Mixtral-8x7B costs " + " and ".join(f"{v:.2f}x of the dense 70B per task on {'the four-stack chip' if k == 'hbm-4' else 'B200'}" for k, v in mix.items()) + " (`agent`).")
    flat = F["F5"]["new"]
    K["r12"] = (base3 + f"the four-stack chip's cost lead over the best of H100 and B200 is not robust: {F['F1']['new']}. With DRAM cost doubled the four-stack chip against the best GPU is {F['F1b']['new'].replace('four-stack chip against the best GPU, ', '')}; {flat}. "
                + (f"A B200 costs less than the four-stack chip at every seed in {len(sh['dearer'])} of 6 cells at INV-33's prices and in {len(sr['dearer'])} at the simulator's rule. " if S else "A B200 serves both 70B cells more cheaply than the four-stack chip at both price sets. ") +
                "Not a basis for a build decision. No placement with SRAM beats the GPUs (best SRAM placement over the best GPU "
                f"{min(srm_r):.1f}x to {max(srm_r):.1f}x at the rule); INV-10's pipeline-overlap model did not change that, and only under an assumed bubble-filling upper estimate does SRAM plus attached HBM undercut the GPUs, in two long-context cells (extrapolated capacity, not measured with the probe). ")
    return K


K36 = _inv36()
def _inv37():
    """Figures of INV-37 (host-CPU starvation, RQ-28) for rows 9 and 11, read from `inv37_host_cpu.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv37_host_cpu.json")
    if not os.path.exists(path):
        return {}
    S = json.load(open(path))["summary"]
    A = S["answer"]
    m, ak, nb, sp = A["main64"], A["all_keep_at"], A["need_by_size"], A["main_split"]
    n = A["n_cells"]
    top = lambda v: max(S["by_variant"][v], key=int)                                            # noqa: E731
    keep = lambda v: S["by_variant"][v][top(v)]["keep"]                                         # noqa: E731
    base = ("INV-37 (RQ-28, R4: INV-25's capacity runs repeated with a shared pool of host cores for tokenising, prefix hashing, the scheduler, detokenising and grammar masks; "
            "the unit costs are inputs, several assumed): ")
    K = {}
    K["r9"] = (" " + base + f"serving work needs {ak['main']} host cores per 8 accelerators to keep every one of {n} cells at INV-25's capacity ({ak['main'] / 8:g} per accelerator; "
               f"Llama-3-70B {nb['main']['70b']['max']}, Mixtral-8x7B {nb['main']['mixtral']['max']}, Llama-3-8B {nb['main']['8b']['max']}), against a busy {m['per_accel_p99_max']:.2f} cores per accelerator at most in the busiest second. "
               f"Tools on the same host change the answer: with each tool call holding a core for half its wait (assumed), {keep('tools')} of {n} cells keep capacity at {top('tools')} cores per 8 accelerators. "
               f"The host core count belongs in the system specification, with the tool placement it assumes.")
    K["r11"] = (" " + base + f"host work is at most {m['cp_share_max'] * 100:.2f}% of task time at {top('main')} cores per 8 accelerators, so the contradiction line of 10% is not reached in any of {n} cells. "
                f"What matters is overlap: issued one step ahead the work is hidden, but when each step waits for it, {keep('sync')} of {n} cells keep capacity at {top('sync')} cores per 8 accelerators and more cores do not help. "
                f"Moving grammar masks or detokenising onto the accelerator would remove at most {sp.get('mask', 0) * 100:.0f}% of the host work (tokenising and hashing prompts is {sp.get('call', 0) * 100:.0f}%), "
                f"which is not a reason for it; the interface should let the host queue the next step while one runs.")
    return K


K37 = _inv37()


def _inv26():
    """Figures of INV-26 (capacity-first without HBM, RQ-19) for rows 3, 4 and 12, read from `inv26_memory_without_hbm.json`. Empty when the file is not there.
    Each sentence block stays under the 70-word paragraph rule."""
    path = os.path.join(ROOT, "results", "investigation", "inv26_memory_without_hbm.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    V = o["verdict"]
    c8 = [c for c in V["cells"] if c["size"] == "8b"]
    f8 = V["fp8_70b"]
    x = lambda v: f"{v:.1f}x"                                                                       # noqa: E731
    rg = lambda xs: f"{x(min(xs))} to {x(max(xs))}"                                                 # noqa: E731
    rows = o["rows"]
    bw = [r for r in rows if r.get("binding") and r["status"] == "bracketed" and r["design"].split("-tp")[0].split("-fp8")[0] in ("lp2", "lp4", "lp8", "ddr5-8", "lp4-sram")]
    bwn = len([r for r in bw if r["binding"].get("named") == "memory bandwidth"])
    base = "INV-26 (R4, 70B and 8B, two workloads, one seed): "
    K = {}
    K["r3"] = (" " + base + f"weights in LPDDR5X or DDR5 instead of HBM do not pay. At the simulator's price rule, at 8B the best no-HBM chip costs {rg([c['no_hbm_over_hbm'] for c in c8])} the four-stack chip and {rg([c['no_hbm_over_gpu'] for c in c8])} the best GPU. "
               f"At 70B no BF16 design meets the 30 ms target; in FP8 only eight 8-channel LPDDR5X chips per instance do, at {rg([f['no_hbm_over_gpu'] for f in f8])} the best GPU at that rule.")
    K["r4"] = (" " + base + f"KV capacity does not limit a chip without HBM (64 to 512 GB per chip beside the weights); doubling memory bandwidth is the doubling that regains the latency target in {bwn} of {len(bw)} bracketed cells.")
    K["r12"] = (" " + base + f"without HBM the build case fails: no cell beats the best GPU, and the design loses to the speed-first design on the interactive workload at both sizes. "
                f"What this implies for a design without HBM: not an interactive 70B-class chip on LPDDR5X or DDR5; an 8B-class chip, at {rg([c['no_hbm_over_gpu'] for c in c8])} the best GPU at the simulator's price rule, or secure HBM first.")
    return K


K26 = _inv26()


def _inv26b():
    """Figures of INV-26b (the rented GB10 run scored against the prediction committed before it) for rows 3 and 8, read from `inv26b_gb10_score.json`.
    Empty when the file is not there. Each block stays under the 70-word paragraph rule."""
    path = os.path.join(ROOT, "results", "investigation", "inv26b_gb10_score.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    cells = [c for c in o["cells"] if c["state"] == "scored"]
    pc = o["position_counts"]
    n = len(cells)
    kv = pc["kv_capacity_sessions"]
    sp = pc["tokens_per_s_per_user"]
    err = lambda st, cf, k: [c["metrics"]["tokens_per_s_per_user"]["error_pct"] for c in cells if c["stage"] == st and c["config"] == cf and c["concurrency"] in k]   # noqa: E731
    fb = [abs(v) for v in err("8b-fp8", "baseline", (4, 8, 16))]
    fp = [abs(v) for v in err("8b-fp8", "prefix_cache", (4, 8, 16))]
    kvmax = max(abs(c["metrics"]["kv_capacity_sessions"]["error_pct"]) for c in cells)
    en = pc["j_per_task_gpu_dynamic"]
    assert n == 16 and kv["inside"] == n and min(fb) > 30, "INV-26b: the score changed; the row text needs redrawing"
    base = "INV-26b (R1-hardware, rented DGX Spark, GB10, 273 GB/s LPDDR5X, Llama-3-8B, two repeats): "
    K = {}
    K["r3"] = (" " + base + f"against the prediction committed before the run, KV capacity was inside 10% in {kv['inside']} of {n} cells (largest error {kvmax:.1f}%). Per-user speed at one session was near the 273 GB/s roofline. "
               f"Energy is the GPU domain only, a lower bound, and above the prediction in {en['above']} of {n} cells. 70B was not run.")
    K["r8"] = (" " + base + f"per-user speed was inside 10% in {sp['inside']} of {n} cells, above in {sp['above']} and below in {sp['below']}. With FP8 and a prefix cache it was within {min(fp):.1f}% to {max(fp):.1f}% at 4 to 16 sessions; without the cache FP8 was {min(fb):.0f}% to {max(fb):.0f}% below, "
               f"well under the roofline, likely from prefill (not isolated).")
    return K


K26B = _inv26b()


def _inv27():
    """Figures of INV-27 (physical feasibility, RQ-23 to RQ-25) for rows 3, 9 and 12, read from `inv27_physical_feasibility.json`. Empty when the file is not there.
    Each block is a first estimate and stays at 70 words or fewer."""
    path = os.path.join(ROOT, "results", "investigation", "inv27_physical_feasibility.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    D = {d["key"]: d for d in o["designs"]}
    pk = [r for r in o["packages"] if r["iface"] == "LPDDR5X x64 packages" and r["soc_mm"] == 70 and "vertical" in r["variant"]][0]
    big = [r for r in o["on_package"] if r["design"].startswith("610")][0]
    sens = [x for x in o["sensitivity"] if x.get("case") in ("none", "high") and x.get("size") == "8b" and x.get("workload") == "interactive"]
    lo, hi = min(x["lp8_over_gpu"] for x in sens), max(x["lp8_over_gpu"] for x in sens)
    base = "INV-27 (first estimate, pending the owner's board review): "
    K = {}
    K["r3"] = (" " + base + f"only the 4-channel LPDDR5X chip (8 packages on one die, 0.61 TB/s, 128 GB) builds on one package. The 8-channel chip needs two dies, a pad-limited die of about {big['die_mm2']:.0f} mm2, "
               f"or a 70 mm board package with {pk['packages']} packages at 8,533 MT/s ({pk['bw_gbs'] / 1000:.2f} TB/s).")
    K["r9"] = (" " + base + f"a 45 kW air rack holds {D['hbm-4']['devices_per_air_rack']} four-stack chips or {D['lp8']['devices_per_air_rack']} 8-channel LPDDR5X chips; a 250 kW liquid rack {D['hbm-4']['devices_per_liquid_rack']} and {D['lp8']['devices_per_liquid_rack']}. "
               f"Core current is about {D['lp8']['core_current_a']:.0f} A ({D['lp8']['vrm_phases']} phases), {D['b200']['core_current_a']:.0f} A for B200 ({D['b200']['vrm_phases']}).")
    K["r12"] = (" " + base + f"facility cost of $10,700 to $20,000 per kW leaves 8-channel LPDDR5X at {lo:.2f}x to {hi:.2f}x the best GPU (8B interactive). Interposer and HBM supply are the gating items at small volume (judgement from public statements).")
    return K


K27 = _inv27()


def _inv27b():
    """Figures of INV-27b (routing layers and core power delivery with load steps) for rows 3 and 6, read from `inv27b_routing_and_power.json`. Empty when the file is not there.
    Each block is a first estimate and stays at 70 words or fewer."""
    path = os.path.join(ROOT, "results", "investigation", "inv27b_routing_and_power.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    lp16 = [r for r in o["routing"] if r["name"] == "LPDDR5X, 16 packages at 70 mm"][0]
    lat, vert = lp16["stack"]["3/3 lateral 12 V"], lp16["stack"]["3/3 vertical 48 V"]
    g = [x for x in o["gating"] if x["key"] == "lp8"][0]
    base = "INV-27b (first estimate, pending the owner's board review): "
    K = {}
    K["r3"] = (" " + base + f"routing does not cap the package counts outside a CEM card: 16 LPDDR5X packages need {lp16['escape']['3/3']['memory_layers']} memory layers, "
               f"a board of {lat['total']} layers and {lat['thickness_mm']} mm with 12 V delivery or {vert['total']} layers and {vert['thickness_mm']} mm with vertical 48 V.")
    K["r6"] = (" " + base + f"waking all tiles from a parked state is a {g['dI_a']} A design-limit envelope step on the 8-channel chip (INV-32 gives the steps the workload makes). An assumed 12 V regulator falls 15 times slower than it rises, "
               f"so wake and release must be staged: {g['staged_wake_us']:.0f} µs and {g['staged_release_us']:.0f} µs, {g['cost_pct_of_token']}% of a 30 ms token.")
    return K


K27B = _inv27b()


def _inv32():
    """Figures of INV-32 (end of prefill as a load release, RQ-26) for rows 6 and 9, read from `inv32_load_release.json`. Empty when the file is not there.
    Each block stays at 70 words or fewer."""
    path = os.path.join(ROOT, "results", "investigation", "inv32_load_release.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    h = o["headline"]["by_design"]["capacity"]
    s = o["headline"]["by_design"]["speed"]
    K = {}
    K["r6"] = (f" INV-32 (R4, first-order power model on simulated steps): the end of prefill is the largest and most frequent workload release: {h['pd_capacity_p50'][0]:.0f} to {h['pd_capacity_p50'][1]:.0f} A on the capacity-first chip, "
               f"{h['pd_over_di'][0]:.1f} to {h['pd_over_di'][1]:.1f} times the decode-to-idle release at a tool wait, but {h['pd_share_of_envelope'][0] * 100:.0f}% of INV-27b's envelope. Stage it as well as the tool-wait release: an assumed 12 V regulator takes {h['free_release_class_a']:.0f} A unstaged.")
    lock = [v for k, v in o["lockstep"].items() if k.endswith("70b|capacity")]
    n = lock[0]["chips"] if lock else 3
    K["r9"] = (f" INV-32: chips of one tensor-parallel instance step together, so their shared input bus sees the end of prefill summed over the chips: {n} chips x {lock[0]['chip_step_p50_a']:.0f} A on the capacity-first 70B instance; "
               f"the pipelined speed-first instance is not in lockstep ({s['pd_capacity_p50'][0]:.0f} to {s['pd_capacity_p50'][1]:.0f} A a chip).") if lock else ""
    return K


K32 = _inv32()


def _inv42():
    """Figures of INV-42 (memory-rail releases and rack-level swings, RQ-29) for rows 6 and 9, read from `inv42_memory_rail_rack_swings.json`. Empty when the file is not there.
    Each block stays at 60 words or fewer."""
    path = os.path.join(ROOT, "results", "investigation", "inv42_memory_rail_rack_swings.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    rows = o["verdict"]["rows"]
    cap = [r for r in rows if r["cell"].endswith("|capacity")]
    d2i = [r for r in rows if r["d2i_core_w"] is not None]
    rk, mit = o["rack"], o["mitigations"]
    p43 = os.path.join(ROOT, "results", "investigation", "inv43_memory_staging_speed_rack_draws.json")
    if os.path.exists(p43):                                   # INV-43 redoes the rack and the mitigations with a session draw per instance
        o3 = json.load(open(p43))
        rk, mit = o3["rack"], o3["mitigations"]
    des = [rk[s]["desync"]["8"]["swing_1s_pct_rack"] for s in ("70b", "8b")]
    al = [rk[s]["aligned"][f"k8_M{rk[s]['instances']}"]["swing_1s_pct_rack"] for s in ("70b", "8b")]
    sp = [mit[s]["staggered_starts"][3] for s in ("70b", "8b")]
    K = {}
    K["r6"] = (f" INV-42 (R4): on the memory rail the tool-wait release is the larger one, {min(r['d2i_mem_w'] for r in d2i):.0f} to {max(r['d2i_mem_w'] for r in d2i):.0f} W against {min(r['d2i_core_w'] for r in d2i):.0f} to {max(r['d2i_core_w'] for r in d2i):.0f} W on the core rail; "
               f"the end of prefill is the smaller at the capacity count ({min(r['pd_mem_w'] for r in cap):.0f} to {max(r['pd_mem_w'] for r in cap):.0f} W against {min(r['pd_core_w'] for r in cap):.0f} to {max(r['pd_core_w'] for r in cap):.0f} W). Memory steps are no more frequent.")
    K["r9"] = (f" INV-42 (R4): a 71-chip rack of desynchronised sessions swings {min(des):.1f}% to {max(des):.1f}% of its 44.4 kW in a second; every instance starting prefill together swings it {min(al):.0f}% to {max(al):.0f}%, "
               f"{max(s_['swing_1s_pct_rack'] for s_ in sp):.0f}% or less if the starts are spread over {sp[0]['spread_s']:.0f} s, at a mean {sp[0]['added_first_token_s_mean']:.0f} s added to the first token.")
    return K


K42 = _inv42()


def _inv43():
    """Figures of INV-43 (memory-rail regulator staging, the speed-first rack) for rows 6 and 9, read from `inv43_memory_staging_speed_rack_draws.json`. Empty when the file is not there.
    Each block stays at 60 words or fewer."""
    path = os.path.join(ROOT, "results", "investigation", "inv43_memory_staging_speed_rack_draws.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    st = {(r["event"], r["stat"], r["rail"], r["cls"]): r for r in o["staging"]["rows"]}
    one, io = st[("decode_to_idle_wait", "largest seen", "single 1.1 V supply", "A")], st[("decode_to_idle_wait", "largest seen", "VDDQL 0.4 V", "A")]
    sp = o["speed"]["cases"]
    al = [v["swing_1s_pct_rack"] for s in sp.values() for v in s["aligned"].values()]
    K = {}
    K["r6"] = (f" INV-43 (R4): the memory rail's tool-wait release ({one['step_a']:.0f} A on one 1.1 V supply) needs a staged ramp of {one['staged_us']:.1f} microseconds at an assumed 12 V regulator and none at a faster one; "
               f"a separate 0.4 V Tx driver supply (VDDQL, {io['step_a']:.0f} A) needs {io['staged_us']:.1f} microseconds. VDDC, VDDQ 1.1 V and VDDQL 0.4 V are cited from a secondary summary of JESD238A; VPP and the tolerance are assumed.")
    K["r9"] = (f" INV-43: with a session draw per instance the aligned rack's swing after two minutes falls to {min(v['new']['swing_after_2min_pct_rack'] for s in o['all_hit'].values() for v in s.values()):.1f}% to "
               f"{max(v['new']['swing_after_2min_pct_rack'] for s in o['all_hit'].values() for v in s.values()):.1f}% of 44.4 kW. A speed-first rack is one instance in step: {min(al):.0f}% to {max(al):.0f}% of its {o['speed']['rack_kw']:.1f} kW.")
    return K


K43 = _inv43()


def _inv46():
    """Figures of INV-46 (what it costs a speed-first rack to bring its swing to capacity-first's level) for row 9, read from `inv46_speed_rack_mitigation.json`. Empty when the file is not there.
    The block stays at 60 words or fewer."""
    path = os.path.join(ROOT, "results", "investigation", "inv46_speed_rack_mitigation.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    s7, s8 = o["sizing"]["70b"], o["sizing"]["8b"]
    ch = sum(len(v["winner_changes"]) for v in o["inv40"].values())
    K = {}
    K["r9"] = (f" INV-46: a power store brings a speed-first rack to {o['target_pct']}% of its {o['rack_kw']:.1f} kW a second, {s7['joules_per_chip']['mean']:.0f} J a chip (70B) to {s8['joules_per_chip']['mean']:.0f} J (8B), "
               f"about ${o['mitigations']['70b']['store']['capex_usd_rack']:.0f} to ${o['mitigations']['8b']['store']['capex_usd_rack']:.0f} a rack (one price source); no INV-40 cell changes winner ({ch} changes).")
    return K


K46 = _inv46()


def _inv48():
    """Figures of INV-48 (a hybrid design point: SRAM weights with a DRAM KV tier) for rows 9 and 12, read from `inv48_hybrid_sram_kv.json`. Empty when the file is not there."""
    path = os.path.join(ROOT, "results", "investigation", "inv48_hybrid_sram_kv.json")
    if not os.path.exists(path):
        return {}
    o = json.load(open(path))
    cl = {c["cell"]: c["at"]["2026|middle"] for c in o["cells"]}
    c2, c9 = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share"
    K = {}
    K["r9"] = (f" INV-48: sized by SRAM capacity (embedding table in the DRAM tier) the speed-first chip needs {o['chips']['hyb-hbm1']['70b']} chips at 70B instead of {o['chips']['speed']['70b']} and {o['chips']['hyb-hbm1']['8b']} at 8B instead of {o['chips']['speed']['8b']}; "
               f"{o['trace']['70b/hyb-hbm1/5us']['allreduce_latency_ms'] / o['trace']['70b/hyb-hbm1/5us']['step_mixed_ms'] * 100:.0f}% of its 70B step is all-reduce latency at 5 microseconds a ring step.")
    K["r12"] = (f" INV-48 (R4, RQ-31): SRAM weights with the KV in a DRAM tier is the speed-first chip. Against capacity-first at 2026 middle prices the hybrid is {cl[c2]['hyb-hbm1']['ratio_to_capacity']:.2f}x in the 70B coding corner at 2% tool share and "
                f"{cl[c9]['hyb-hbm1']['ratio_to_capacity']:.2f}x at 90% ({cl[c9]['hyb-hbm2']['ratio_to_capacity']:.2f}x with two HBM stacks); with a 1 microsecond link step {cl[c2]['hyb-hbm1-l1']['ratio_to_capacity']:.2f}x at 2%. "
                f"Reasoning and 8B cells stay {cl['70B shape t=1, 2% tool share']['hyb-hbm1']['ratio_to_capacity']:.1f}x or more.")
    p49 = os.path.join(os.path.dirname(path), "inv49_link_latency_default.json")
    if os.path.exists(p49):
        d49 = json.load(open(p49))
        st = d49["step_us"]["scale-up-switch"]
        k49 = d49["knees"]
        c49 = d49["cost"][c2]["2026|middle"]
        K["r9"] += (f" INV-49: the chip-to-chip latency is one evidenced default per link class; for a scale-up switch {st['middle']:g} microseconds per ring step (low {st['low']:g}, high {st['high']:g}; measured all-reduce times of 2.3 to 11.0 microseconds on 4 to 8 GPUs), "
                    f"in place of 5 microseconds; one 70B session alone on the speed-first chip decodes at {k49['middle']['speed']['alone_tok_s']:.0f} tokens a second against {k49['5us']['speed']['alone_tok_s']:.0f} at 5.")
        K["r12"] += (f" INV-49 at the {st['middle']:g} microsecond default: speed-first {c49['middle']['speed']['ratio_to_capacity']:.2f}x and the hybrid {c49['middle']['hyb-hbm1']['ratio_to_capacity']:.2f}x of capacity-first in the 70B coding corner at 2% tool share "
                     f"({c49['5us']['speed']['ratio_to_capacity']:.2f}x and {c49['5us']['hyb-hbm1']['ratio_to_capacity']:.2f}x at 5 microseconds).")
    p51 = os.path.join(os.path.dirname(path), "inv51_multichip_external_ram.json")
    if os.path.exists(p51):
        o51 = json.load(open(p51))["cells"]
        r = lambda cell, d: o51[cell]["mid"][d]["ratio_to_capacity_2026_middle"]
        c3 = "70B `agent-measured` preset"
        K["r9"] += (f" INV-51 (R4): a many-chip design with the weights and the KV in external DRAM (LPDDR5X with 8 channels, FP8 weights, the 0.4 microsecond default link) is cheapest at 16 chips for 70B; at the old 5 microseconds a ring step it was link-bound "
                    f"({o51[c2]['5us']['lp8-n16']['seeds']['1']['sessions']:.0f} sessions on 16 chips against {o51[c2]['mid']['lp8-n16']['seeds']['1']['sessions']:.0f}); DRAM bandwidth is the limit, not capacity or the link.")
        K["r12"] += (f" INV-51 (R4, 2026 middle prices, default link): 16 LPDDR5X chips with the weights and KV in DRAM cost {r(c2, 'lp8-n16'):.2f}x capacity-first with BF16 weights in the 70B coding corner at 2% tool share, {r(c3, 'lp8-n16'):.2f}x in the measured agent preset, "
                     f"{r('70B shape t=1, 2% tool share', 'lp8-n16'):.1f}x in reasoning, and {r(c9, 'lp8-n16'):.2f}x at 90% tool share, the one cell where they win against the HBM chips (a B200 with the KV parked in host memory is cheaper there); a GDDR6 many-chip design lands within 15% of them.")
    return K


K48 = _inv48()


def _inv50():
    """INV-50 sentences for decisions 9 and 12 (read from the result file; empty if it is absent)."""
    p50 = os.path.join(ROOT, "results", "investigation", "inv50_decode_beside_gpus.json")
    K = {}
    if not os.path.exists(p50):
        return K
    o = json.load(open(p50))
    V = o["verdicts"]
    cells = list(V)
    ra = [V[c][ch]["res_vs_alone"][0] for c in cells for ch in ("hyb", "lp16") if V[c][ch]["res_vs_alone"][0]]
    sr = [V[c][ch]["stl_vs_res"][0] for c in cells for ch in ("hyb", "lp16", "cap") if V[c][ch]["stl_vs_res"][0]]
    sa = [V[c][ch]["self_vs_alone"][0] for c in cells for ch in ("hyb", "lp16") if V[c][ch]["self_vs_alone"][0]]
    cod = o["cells"]["70B shape t=0, 2% tool share"]["chips"]["hyb"]
    K["r12"] = (f" INV-50 (R4, 2026 middle prices): a decode pool of the many-chip designs beside B200 GPUs that do the prefill costs {min(ra):.2f}x to {max(ra):.2f}x of the same chips doing their own prefill when the tool results stay on the decode pool, "
                f"and {min(sr):.1f}x to {max(sr):.0f}x as much when every step goes back through the GPU pool; it beats no single design in any cell run, and a system that could run either way (a prefill group of the same chips) costs {min(sa):.2f}x to {max(sa):.2f}x of the chips alone, so the lab does not recommend building it configurable.")
    K["r9"] = (f" INV-50: the KV hand-off from a GPU prefill pool to many-chip decode over 400G Ethernet is {cod['gpu-res']['seeds']['1']['link_gb_per_task']:.1f} GB a task when the tool results stay on the decode pool (the first call only) and "
               f"{cod['gpu-stl']['seeds']['1']['link_gb_per_task']:.0f} GB when every step is sent back; the chip-to-chip links the split already needs carry far more than the first demands, so a configurable system could reuse them for volume, but the ports on every chip cost 5% to 32% of a chip's idle power at full rate (an assumed 20% in a low-power state).")
    return K


K50 = _inv50()


def _inv52():
    """INV-52 sentences for decisions 9 and 12 (read from the result file; empty if it is absent)."""
    p52 = os.path.join(ROOT, "results", "investigation", "inv52_sram_fp8.json")
    K = {}
    if not os.path.exists(p52):
        return K
    o = json.load(open(p52))
    c = o["cells"]
    r = lambda cell, d, lv="mid": c[cell][lv][d]["ratio_to_capfp8_2026_middle"]
    cod, rea, c9, mea = "70B shape t=0, 2% tool share", "70B shape t=1, 2% tool share", "70B shape t=0, 90% tool share", "70B `agent-measured` preset"
    z = o["sizing"]
    K["r9"] = (f" INV-52 (R4): at 8-bit weights the SRAM-weights many-chip designs need {z['llama3-70b|fp8']['speed']['chips']} chips a copy at 70B for speed-first and {z['llama3-70b|fp8']['hybrid']['chips']} for the hybrid "
               f"(280 and 160 at 16-bit), and serve one user {c[cod]['mid']['spd-fp8']['seeds']['1']['tok_s_user']:.0f} tokens a second against {c[cod]['mid']['cap-fp8']['seeds']['1']['tok_s_user']:.0f} for capacity-first at 8-bit weights.")
    K["r12"] = (f" INV-52 (R4, 2026 middle prices, 0.4 microsecond link, each against capacity-first at 8-bit weights): speed-first over {z['llama3-70b|fp8']['speed']['chips']} chips a copy costs {r(cod, 'spd-fp8'):.2f}x and the hybrid over {z['llama3-70b|fp8']['hybrid']['chips']} costs {r(cod, 'hyb-fp8'):.2f}x "
                f"in the 70B coding corner at 2% tool share (three seeds), {r(mea, 'spd-fp8'):.2f}x and {r(mea, 'hyb-fp8'):.2f}x on the measured agent trace, {r(c9, 'spd-fp8'):.2f}x and {r(c9, 'hyb-fp8'):.2f}x at 90% tool share, {r(rea, 'spd-fp8'):.1f}x and {r(rea, 'hyb-fp8'):.1f}x in reasoning: "
                f"at 8 bits capacity-first is the cheapest of the three many-chip forms in every workload run, and the 16-bit result that the SRAM designs beat it in coding does not carry over (8-bit weights cut capacity-first's cost to {c[cod]['mid']['cap-fp8']['gmean_usd_2026_middle'] / c[cod]['mid']['capacity']['gmean_usd_2026_middle']:.2f}x of its 16-bit value, speed-first's to "
                f"{c[cod]['mid']['spd-fp8']['gmean_usd_2026_middle'] / c[cod]['mid']['speed']['gmean_usd_2026_middle']:.2f}x).")
    return K


K52 = _inv52()


def _inv54():
    """INV-54 sentences for decisions 9 and 12 (read from the result file; empty if it is absent)."""
    p54 = os.path.join(ROOT, "results", "investigation", "inv54_4bit_weights.json")
    K = {}
    if not os.path.exists(p54):
        return K
    o = json.load(open(p54))
    c = o["cells"]
    r = lambda cell, d: c[cell]["mid"][d]["ratio_to_capfp4_2026_middle"]
    cod, rea, c9, mea = "70B shape t=0, 2% tool share", "70B shape t=1, 2% tool share", "70B shape t=0, 90% tool share", "70B `agent-measured` preset"
    z = o["sizing"]
    K["r9"] = (f" INV-54 (R4): at 4-bit weights (4.25 bits, block-scaled) with the 8-bit KV cache the SRAM-weights designs need {z['llama3-70b|fp4']['speed']['chips']} chips a copy at 70B for both speed-first and the hybrid ({z['llama3-70b|fp8']['speed']['chips']} and {z['llama3-70b|fp8']['hybrid']['chips']} at 8-bit), "
               f"and serve one user {c[cod]['mid']['spd-fp4']['seeds']['1']['tok_s_user']:.0f} tokens a second against {c[cod]['mid']['cap-fp4']['seeds']['1']['tok_s_user']:.0f} for capacity-first at 4-bit weights.")
    K["r12"] = (f" INV-54 (R4, 2026 middle prices, 0.4 microsecond link, each against capacity-first at 4-bit weights, 8-bit KV cache): speed-first costs {r(cod, 'spd-fp4'):.2f}x and the hybrid {r(cod, 'hyb-fp4'):.2f}x in the 70B coding corner at 2% tool share (three seeds), "
                f"{r(mea, 'spd-fp4'):.2f}x and {r(mea, 'hyb-fp4'):.2f}x on the measured agent trace, {r(c9, 'spd-fp4'):.2f}x and {r(c9, 'hyb-fp4'):.2f}x at 90% tool share, {r(rea, 'spd-fp4'):.1f}x and {r(rea, 'hyb-fp4'):.1f}x in reasoning; "
                "the ranking of INV-52 does not change at 4 bits: capacity-first is the cheapest design in every workload run. Quality at 4 bits is not simulated.")
    return K


K54 = _inv54()


ROWS = [
    dict(id=1, decision="What the workload looks like to the chip",
         answers_with="INV-01 trace generator; INV-03 statistics of recorded sessions (measured interactive, sub-agent, unattended and hardware-design classes); INV-11 statistics of three published trajectory datasets (second source); INV-23 statistics of TraceLab, a timed public corpus (third source)",
         rungs=["trace"],
         current_answer="Input dominates: whole-context input to output ratio 340 to 520 to 1; 97% to 98.5% of the input of later steps is a cached prefix "
                        "(median step 99.6%); the first call already carries 37,000 to 65,000 tokens; total tool wait over total model time is 1.1 "
                        "(interactive), 5.1 (sub-agent), 7.1 (unattended, 8 sessions); 72% of interactive sessions fan out, but only 2.8% of steps do "
                        "and by 1.19 calls (sequential, not wide). Method: statistics of 33 sessions and 783 sub-agent files of one author's coding "
                        "agent on one provider (trace statistics, not a ladder rung); the provider's cache hit rate is a lower bound. "
                        "Second source (INV-11, trace statistics of 4,497 sampled trajectories from three published datasets: SWE-agent with Llama 3, "
                        "SWE-agent with Claude Sonnet, OpenHands with Qwen3-Coder; tokens counted with one open tokenizer): the shape holds, the scale does not. "
                        "96.9% of later-step input is the previous step's whole input (an upper bound on exact-prefix reuse, derived, not measured; 95.5% to 97.6% by dataset), "
                        "whole input to output is 118 to 1 (86 to 135) against 340 to 411 to 1, the first call carries a median 2,000 tokens against 15,000 to 65,000, "
                        "and the median input at step 51 or later is 43,000 against 173,000 to 327,000: benchmark tasks run in a context 5 to 10 times smaller. "
                        "These scaffolds issue one call per step (0% parallel) and spawn no sub-agents, so they say nothing on fan-out. "
                        "None of those three datasets has timestamps. "
                        "Three workloads (INV-13, R4, the decisive cells of INV-06, INV-08, INV-09 and INV-12 on the assumed trace, the measured one and the public-trace preset, whose tool waits are borrowed from the measured author): 22 of 29 findings keep their sign and winner on all three "
                        "(prefix caching, speculation, FP8 KV, idle gating and the `all` stack gain on every workload; swap loses on the SRAM chip with 70B on every workload; the four-HBM-stack chip is the cheapest generic design for 70B and Mixtral at the simulator's price rule (against the best GPU it is cheaper only in some cells; decision 3) and no SRAM placement beats the best GPU on any; tool execution is 88%, 55% and 87% of task time on the best stack; the host-scheduling exposed share at a 200 µs base stays under 5%). "
                        "What changes with the workload: the size of the prefix-caching gain (cost per successful task -63%, -42%, -29%), which tool-wait KV policy is best alone (keep, adaptive, keep), the extra energy the policy adds on a prefix cache (5%, 22%, 5%) and the cheapest 8B placement (B200 on the measured workload)."
                        + " " + K["r1"]
                        + (" Third source, with timings (INV-23, trace statistics of TraceLab v0.0.2, arXiv 2606.30560, CC BY 4.0: {n_claude:,} Claude Code sessions ({n_i:,} interactive, {n_u:,} unattended) and {n_codex:,} Codex sessions of {users} users, October 2025 to July 2026; "
                           "tool wait is the wall time from tool call to result, model time the client's view; aggregates only): the long tool tail holds (p99 tool wait {p99i} s interactive and {p99u} s unattended against medians of {p50i} s and {p50u} s) "
                           "but the high tool share does not: tool wait is {ci}% of task time in Claude interactive, {cu}% unattended ({cl}% in sessions of 50 or more steps) and {xi}% and {xu}% in Codex, against {ai}% (interactive), {asub}% (sub-agent) and {aun}% (8 unattended sessions) "
                           "for the author through the same code, so the 88% and 87% of the assumed trace and of the public preset with borrowed waits are above anything TraceLab measures, and the 55% of the author's measured workload is nearest to its interactive figure. The shape holds (token-weighted cached share {cs_lo}% to {cs_hi}%), the first call is smaller ({first},000 tokens against 65,000), "
                           "interactive model time is longer ({mti} s against {mta} s) and sub-agent calls are rarer ({fan}% of interactive steps against {afan}%). Call length by model: the author's 3.2 s against 4.8 s gap is the model "
                           "(Opus 5.5 sub-agent against interactive calls: model time {opus_sub_mt}, output {opus_sub_out}; Sonnet 5.5 sub-agent against one-brief: {son_mt}; Opus against Sonnet in the same unattended class: {tier_mt} on model time), "
                           "while in TraceLab unattended Opus calls have {tl_out} output and {tl_mt} model time against interactive ones (Sonnet {tl_son}, Codex gpt-5.5 {tl_cx} on output): unattended calls are somewhat simpler there for Opus, not for every model. "
                           "The timed presets (`agent-timed-public*`) have run in INV-24 (usage mix) and INV-25 (bottleneck analysis).".format(**K23) if K23 else "")
                        + K24.get("r1", "") + K40.get("r1", ""),
         sources=["results/investigation/inv24_usage_mix.md", "results/investigation/inv03_real_traces.md", "results/investigation/inv03_trace_stats.json", "model/agent_traces.py (INV-01)",
                  "results/investigation/inv11_public_traces.md", "results/investigation/inv11_public_traces.json (preset fit_params.agent_public)",
                  "results/investigation/inv23_timed_public_traces.md", "results/investigation/inv23_timed_public_traces.json (presets agent-timed-public*)",
                  "results/investigation/inv15_speed_vs_capacity.md"],
         confidence="partial", next_step="Fan-out is still one author's measurement, and the unattended class is two populations that disagree (TraceLab's 4,030 unattended Claude sessions mix sub-agent files, headless runs and short tasks; "
                   "p90 tool wait 4 s against 170 s for the author's 783 sub-agent files): a source that labels sub-agent sessions would settle it.",
         rqs=["RQ-5", "RQ-13", "RQ-14", "RQ-15", "RQ-16"]),
    dict(id=2, decision="The metric: cost and energy per successful task",
         answers_with="Per-task metrics of the system simulator (`agent_metrics.py`): latency split into model, queue and tool time; energy per task with static power shared by latency; "
                      "cost per successful task from device-seconds and an assumed price per device-hour; success from an assumed parse-failure and retry model",
         rungs=["R4"],
         current_answer="The metric exists and is used by every system result. Why it matters (R4, Llama-3-8B, assumed `agent` trace, 16 sessions at 0.1 sessions/s): the illustrative SRAM chip is "
                        "about 4x faster per user than an H100 (899 against 219 tokens/s/user, all levers) yet costs 2.3x more per successful task ($0.160 against $0.071) "
                        "because 127 s of a 142 s task is tool waiting and 89% of its energy is the static power of 16 chips that wait. Per-call speed is the wrong target on its own. "
                        "Inputs that are assumptions: parse-failure probability 0.05, price per device-hour, SLOs (2 s TTFT, 30 ms TPOT)."
                        " INV-04b (R1-GPU): First measurement (R1-GPU, INV-04, Colab L4, Llama-3.2-1B, vLLM 0.34.0, one repeat, synthetic scaled workload): energy per task read from the GPU's energy counter, idle-inclusive, tool waits (capped at 5 s) inside the window. A lever that changes the amount of output changes what a task is: structured output cut the output tokens per task by 49% to 55% because the model stops when the JSON is complete, so its -25% energy per task was not a speed-up, and the all-levers stack's -57% to -59% includes that effect. Energy per task is therefore reported with the output tokens per task and with the energy per output token (the analysis now flags any lever that moves the output by more than 5%). Prefix caching, which leaves the output unchanged, cut energy per task by 15% (concurrency 2) to 36% (concurrency 8); the simulator's sign agreed in 7 of 9 comparable rows, the two that differ being the n-gram speculation rows (repeated in INV-22b and INV-22c with the same sign).",
         sources=["Disaggregated_Inference_Sim src/disagg_sim/agent_metrics.py", "results/investigation/inv02_system_levers.md", "results/investigation/inv04_gpu_energy_l4.md"],
         confidence="partial", next_step="Replace the assumed parse-failure probability with a rate measured on a GPU run (INV-04 harness); add a measured price basis. Next: add output validity to the harness before the next structured run (the first run parsed nothing, so it gives no parse-failure rate).",
         rqs=["RQ-7"]),
    dict(id=3, decision="Where the weights live",
         answers_with="INV-08 memory-hierarchy sweep: seven weight placements of one generic chip family (all weights in SRAM over N chips, SRAM as a cache over HBM3e or LPDDR5X, HBM3e only) on three models and two workloads, against H100 and B200 on the same software stack; INV-05 node table for energies",
         rungs=["R4"],
         current_answer=K36.get("r3", "")
                        + " " + K["r3"] + K24.get("r3", "") + K26.get("r3", "") + K26B.get("r3", "") + K27.get("r3", "") + K27B.get("r3", "") + K33.get("r3", "") + K35.get("r3", "") + K40.get("r3", ""),
         sources=["results/investigation/inv33_dram_supply_outlook.md", "results/investigation/inv27b_routing_and_power.md", "results/investigation/inv27_physical_feasibility.md", "results/investigation/inv26_memory_without_hbm.md", "results/investigation/inv24_usage_mix.md", "results/investigation/inv08_memory_hierarchy.md", "results/investigation/inv08_memory_hierarchy.json", "Disaggregated_Inference_Sim examples/memory_hierarchy.json", "results/investigation/inv10_pipeline_overlap.md", "results/investigation/inv10_pipeline_overlap.json",
                  "results/investigation/inv15_speed_vs_capacity.md", "results/investigation/inv16_model_churn.md"],
         confidence="assumed", next_step="Measure a pipelined multi-chip system, or saturation runs with many more sessions, to settle whether the pipeline bubbles can be filled; replace the price rule with quotes; run BF16 and FP8 weights in the same cells (FP8 ran in INV-26's 70B cells; BF16 and FP8 were not compared in one cell).",
         rqs=["RQ-11", "RQ-15", "RQ-19", "RQ-27"]),
    dict(id=4, decision="Where the KV lives, and how much per session",
         answers_with="INV-08 memory-hierarchy sweep (KV in SRAM, in the DRAM tier of the weights, parked to host DRAM or a local LPDDR5X pool for tool waits); INV-02 and INV-06 KV policies",
         rungs=["R4"],
         current_answer="KV per token at FP8 is 65.5 kB (Llama-3-8B, Mixtral-8x7B) and 164 kB (Llama-3-70B): a 65,000-token context is 4.3 GB and 10.7 GB. "
                        + K36.get("kv_sram", "") + "Host memory for parking is assumed unlimited and each chip has its own link. "
                        + K36.get("r4", "") + K["r4"] + K24.get("r4", "") + K26.get("r4", "") + K33.get("r4", ""),
         sources=["results/investigation/inv48_hybrid_sram_kv.md", "results/investigation/inv33_dram_supply_outlook.md", "results/investigation/inv27_physical_feasibility.md", "results/investigation/inv26_memory_without_hbm.md", "results/investigation/inv24_usage_mix.md", "results/investigation/inv08_memory_hierarchy.md", "results/investigation/inv02_system_levers.md", "results/investigation/inv06_screening.md", "results/investigation/inv16_model_churn.md"],
         confidence="partial", next_step="A finite parking tier with eviction.",
         rqs=["RQ-2", "RQ-5", "RQ-6", "RQ-15", "RQ-19", "RQ-27"]),
    dict(id=5, decision="Which levers go in silicon and which stay in software",
         answers_with="INV-06 screening: every simulator lever ranked, sensitivity to the uncertain inputs, routed to the rung that verifies it",
         rungs=["R4"],
         current_answer="Software levers (verify on a GPU): prefix caching, chunked prefill, speculative decoding, FP8 KV, structured output. Silicon candidates, in order: idle power "
                        "through tool waits, KV park and resume, the token-mask datapath. Method: one-at-a-time and stacked sweep, 2,124 runs, 12 cells, geometric mean of the per-cell ratios (the median is in the JSON; R4, INV-06). "
                        f"Prefix caching alone: -{SC['prefix_cost']} cost per successful task (range -{SC['prefix_lo']} to -{SC['prefix_hi']}); the tool-wait KV policy adds a geometric mean of {SC['adaptive_m']} (adaptive), {SC['keep_m']} (keep) and {SC['swap_m']} (swap) of energy per task on top of a prefix cache (the median cell is {SC['adaptive_med']} for adaptive: the distribution across cells is skewed); "
                        "the token-mask datapath is worth 1% to 4% of energy per task at system level and rests on the assumed parse-failure probability; the LM-head skip about 1%. "
                        f"INV-13 (R4, 6 cells per workload, geometric mean) repeats eight levers (prefix, keep, swap, adaptive, speculation, FP8 KV, idle gating, the `all` stack) on a third workload: each keeps its sign, prefix caching's cost gain is -{SC['p13'][0]}, -{SC['p13'][1]} and -{SC['p13'][2]} on the assumed, measured and public-trace workloads, and the best single tool-wait policy is {SC['pol'][0]}, {SC['pol'][1]} and {SC['pol'][2]}, so the choice between policies is not settled by this screen (the same winners on medians and on geometric means).",
         sources=["results/investigation/inv06_screening.md", "results/investigation/inv06_screening.json", "results/investigation/inv06_gpu_predictions.json"],
         confidence="partial", next_step="Run the GPU verification set (owner: Colab T4 or L4, notebooks/gpu_power_colab.ipynb); measure the idle-gating mechanism on the engine.",
         rqs=["RQ-3", "RQ-4"]),
    dict(id=6, decision="Power through tool waits",
         answers_with="Idle-gating lever and the idle-power axis of the INV-06 screening; engine idle power on the board (R1, not yet run)",
         rungs=["R4"],
         current_answer="Idle power dominates a chip that waits: 89% of the energy of the illustrative SRAM chip's task is static (R4, INV-02). Clock enables and power gating through waits are "
                        "never worse and save 1% of energy per task on H100 and B200 but 5% to 12% on the SRAM chip and up to 31% with tool waits x4 (R4, INV-06). The saving rests on an assumed "
                        "50% of static power while idle (range 25% to 75%, no source); wake latency is not modelled. "
                        "On the public-trace workload (INV-13, R4, tool waits borrowed from the measured author) the saving is larger: " + SC["ig_pub"] + " of energy per task (geometric mean over 6 cells), " + SC["ig_sram"] + " on the SRAM chip, " + SC["ig_h100"] + " on H100 and " + SC["ig_b200"] + " on B200, because tool waits are a larger share of the task there."
                        " INV-04b (R1-GPU): First measurement (R1-GPU, L4, one repeat, tool waits capped at 5 s): the GPU idles at 28.8 to 32.9 W with the model loaded (40% to 46% of its 72 W limit, 60 s with no request in flight), and idle power is 45% to 73% of the energy of a task (energy of the window minus active energy, active meaning the measured idle power subtracted over the window): 45% to 51% for the baseline at concurrency 8 and 2, 65% to 73% with all levers on. The pool that gating could draw on is large on a real GPU too, as the simulator found for the SRAM chip (89%). The 50% saving of that pool when gated is still an assumption: no gating was applied, and idle power was not measured between the steps of a busy session."
                        + K24.get("r6", "") + K27B.get("r6", "") + K32.get("r6", "") + K42.get("r6", "") + K43.get("r6", ""),
         sources=["results/investigation/inv32_load_release.md", "results/investigation/inv42_memory_rail_rack_swings.md", "results/investigation/inv43_memory_staging_speed_rack_draws.md", "results/investigation/inv27b_routing_and_power.md", "results/investigation/inv06_screening.md", "results/investigation/inv02_system_levers.md", "results/investigation/inv04_gpu_energy_l4.md", "results/investigation/inv24_usage_mix.md"],
         confidence="assumed", next_step="Measure the engine's idle power with and without clock and block-RAM enables on the board (R1), including the wake cost; sweep static power in INV-08's cost chart. Next: measure idle power in the gaps between a session's steps while other sessions run (the 20 Hz power log against request timestamps).",
         rqs=["RQ-9", "RQ-15", "RQ-26", "RQ-29"]),
    dict(id=7, decision="Number formats and accuracy",
         answers_with="Weight and activation precision on the engine (Q8.8, w8a8: R2/R3); KV format in the system simulator (R4); accuracy by next-token agreement (not simulated at system level)",
         rungs=["R4"],
         current_answer="FP8 KV gives a 13% lower task latency and 6% lower energy per task (geometric mean over 12 cells), not robust across the simulation study's inputs (R4, INV-06); INT4 KV 17% and 7%, simulation only. "
                        "The simulator carries no accuracy: the accuracy cost of a format is not answered here.",
         sources=["results/investigation/inv06_screening.md", "results/investigation/inv02_system_levers.md"],
         confidence="partial", next_step="Next-token agreement of the KV and weight formats on the engine's golden model (RQ-1, RQ-2); a perplexity check on a GPU run.",
         rqs=["RQ-1", "RQ-2"]),
    dict(id=8, decision="Compute against bandwidth, separate prefill and decode, speculative-decoding support",
         answers_with="System simulator: disaggregation, chunked prefill, speculative decoding and concurrency levers; roofline device models; the engine's cycle structure (R2/R3)",
         rungs=["R2", "R3", "R4"],
         current_answer="Disaggregation without a prefix cache loses on agent workloads (task latency 20% worse, energy 9% worse, cost 7% worse, geometric mean over 12 cells; R4, INV-06, not robust); chunked prefill gains 7% "
                        "latency and 4% cost; speculative decoding with an MTP head gains 24% latency and 22% cost at an assumed acceptance of 0.7 (energy gain 10%, sign not robust); "
                        "offered load x3 raises tokens/s/device by 16% and cuts tokens/s/user by 7%. Speculation needs weight reuse that the built engine (one multiply-accumulate unit) does not give (R3)."
                        " INV-04b (R1-GPU): First GPU measurement (R1-GPU, L4, 1B model, one repeat): chunked prefill changed energy per task by +2.6% (concurrency 2) and -4.7% (concurrency 8) and fp8 KV cache by +0.1% and -7.8%, within what one repeat cannot separate; prefix caching cut it by 15% to 36%. N-gram speculation accepted 62% of drafted tokens (mean acceptance length 3.5 of at most 5, from the server log) and cut energy per task by 25% to 33% with tokens/s/user +127% to +207% on synthetic prompts that repeat about twice as much as typical source code: the simulator's committed prediction (+7% to +10% energy per task, tokens/s/user -3% to -6%, from a draft head that costs compute at an assumed acceptance of 0.5) has the wrong sign, and even at its acceptance of 0.7 it gives -1% to -6% and +37% to +39%. The prediction's drafter model is the larger part of the miss (an n-gram lookup costs no compute); whether the measured acceptance holds on real tool results is not known; a run with a non-repeating prompt generator is INV-22b below. Speculation by draft head and by n-gram lookup are different mechanisms for the engine: the lookup needs no weight reuse, only a match against the context and a verify step."
                        + (f" INV-22 (R4, calibrated on that one run): a simulator drafter of the n-gram kind (no draft compute, a CPU search of the context, acceptance a function of the repeated-4-gram share of the context, fitted to the run's server log) gives {K22['l4']} energy per task against the measured {K22['meas']}, errors of {K22['err']} points; it is a consistency check on the same run, not a prediction, and it overstates speed at concurrency 8 (tokens/s/user {K22['tok8']}). "
                           f"On the twelve screen cells at a share of {K22['cen']} (no share was measured on any agent trace) the lookup changes energy per task by {K22['power']} on the calibrated curve and {K22['linear']} on a proportional one, the draft head by {K22['head']}; the lookup is ahead of the head in {K22['beats']} of {K22['n']} cells on the calibrated curve and costs energy in every cell when nothing repeats ({K22['zero']}); its assumed CPU search cost decides the result on the fastest chip." if K22 else "")
                        + (f" INV-22b (R1-GPU, Colab L4, Llama-3.2-1B, vLLM 0.34.0, concurrency 8, 24 sessions, three repeats, version-2 prompts, outputs forced to their planned length): scored against the INV-22 prediction committed before the run, n-gram speculation changed energy per task by {K22B['j']} against a predicted {K22B['j_rng']} (repeats {K22B['j_reps']}; {K22B['j_pp']} points past the range edge, a larger saving than predicted), task latency p50 by {K22B['lat']} against {K22B['lat_rng']} ({K22B['lat_pos']} the range on the mean; per repeat {K22B['lat_reps']}) and tokens/s/user by {K22B['tp']} against {K22B['tp_rng']} ({K22B['tp_pp']} points above). Mean acceptance length was {K22B['acc']} per verify step ({K22B['acc_lines']} as the mean of the server log's lines; {K22B['draft']} of drafted tokens accepted) against a predicted {K22B['acc_rng']}: the acceptance curve of INV-22 is not confirmed and is not re-fitted. "
                           f"The cause is not the prompts: their repeated-4-gram share fell to {K22B['share2']} (from {K22B['share1']} in the first run) while acceptance rose from {K22B['acc1']} to {K22B['acc']}, and the calibrated curve would need a share of {K22B['implied']}. What matched was therefore text outside the prompts as built, probably the model's own forced-length output (a 1B model at temperature 0 past its natural stop loops or copies; the harness builds each later step's context from that output); the run stored no output, so this is not measured. "
                           "Settled: with outputs forced to length, an n-gram drafter saved energy and time on this GPU by more than the simulator predicted. Not settled: acceptance on a larger model, or on a chip with a slower or faster CPU search; no figure from this run is a figure for an agent." if K22B else "")
                        + (f" INV-22c (R1-GPU for the first part, trace replay for the second): the natural-stop repeat of the same L4 job changed nothing ({K22C['stopped']} of {K22C['reqs']} baseline requests stopped early; energy per task {K22C['j']}; mean acceptance length {K22C['acc_l4']}), so the early-stop explanation is ruled out; the repetition is the 1B model's own output at temperature 0 ({K22C['self']} of its 4-token windows repeat an earlier window of the same output, and {K22C['loop8']} of requests hold one 4-gram at least 8 times). The L4 n-gram gain therefore came mainly from a 1B model repeating itself on synthetic prompts. Replayed on {K22C['turns']} recorded assistant turns from {K22C['n_traj']:,} public agent trajectories (three datasets, written by other models, software repair only), an n-gram drafter of the vLLM kind (draft 4, match 2 to 4 tokens, most recent occurrence) has a mean acceptance length of {K22C['acc']} on drafting steps ({K22C['acc_rng']} by dataset) against {K22C['acc_l4']} on the L4. That is {K22C['tps']} tokens per forward step ({K22C['tps_rng']}), a saving of about {K22C['save']} of the decode steps before verify and search costs, against about {K22C['save_l4']} on the L4. The lookup share of the output windows is {K22C['look']} against {K22C['look_l4']}, and only {K22C['loops_real']} of real turns loop in the same sense. For a chip design: a lookup engine is worth having as a cheap block, not as the reason to choose a chip. The gain sits in the call part of a turn (commands, paths and arguments quoted from earlier text: {K22C['call_tps']} tokens per step) and not in free prose ({K22C['text_tps']}). The INV-22 acceptance curve does not transfer to real text and is not re-fitted: at the real context's repeated-4-gram share the curve gives about 3.8 and the replay 2.7 to 3.1. The replay is exact on recorded text and not a prediction for the serving model's own sampling." if K22C else "")
                        + (" " + K25["r8"] if K25 else "") + K26B.get("r8", ""),
         sources=["results/investigation/inv06_screening.md", "results/investigation/inv02_system_levers.md", "results/investigation/inv04_gpu_energy_l4.md", "results/investigation/inv22_ngram_drafter.md", "results/investigation/inv22b_respec_score.md", "results/investigation/inv22c_lookup_real_text.md"],
         confidence="partial", next_step="GPU check of speculative decoding and chunked prefill; INV-08 compares compute-rich and bandwidth-rich chips on the same stack. Next: the replay needs the serving model's own text (a larger model on agent prompts with the harness's outputs stored), tool definitions in the context, and the engine's match rule checked against the vLLM source; a real-agent GPU run would replace the synthetic prompts. Until then the INV-22 acceptance curve stays unconfirmed.",
         rqs=["RQ-7", "RQ-8", "RQ-10", "RQ-12", "RQ-17"]),
    dict(id=9, decision="Scale-out: chips per model, links, host link",
         answers_with="INV-08 capacity rule (smallest tensor x pipeline split whose heaviest stage fits 65% of its chips' weight memory) and the simulator's scale-up link model (all-reduce, stage hops, all-to-all)",
         rungs=["R4"],
         current_answer="Chips per model from the rule: Llama-3-8B 1 (H100, B200, four-stack chip), 2 (one HBM stack), 24 (1 GiB SRAM per chip, KV in HBM), 32 (SRAM only); 70B 4 H100, 2 B200, 3 four-stack chips, 280 or 560 SRAM chips; Mixtral-8x7B 2, 1, 2, 112 or 192. "
                        "The embedding table (first stage) and LM head (last) set the split, which can double an SRAM placement's chips. The chip-to-chip link is the NVLink 5 preset (900 GB/s one way) and the host link PCIe Gen5 x16 per chip, both illustrative and not varied; link time is not broken out. INV-10 (R4) models the activation hop between stages (tokens per micro-batch x hidden x 2 bytes over the chip-to-chip link) and shows that, with pipelining modelled, the stage count of an all-SRAM instance (4 to 80) sets how many sequences must be in flight to keep its chips busy: the stage busy fraction is 2% to 33% across the runs. R4, INV-08 and INV-10. "
                        + K["r9"]
                        + (" " + K25["r9"] if K25 else "") + K27.get("r9", "") + K32.get("r9", "") + K37.get("r9", "") + K42.get("r9", "") + K43.get("r9", "") + K46.get("r9", "") + K48.get("r9", "") + K50.get("r9", "") + K52.get("r9", "") + K54.get("r9", ""),
         sources=["results/investigation/inv48_hybrid_sram_kv.md", "results/investigation/inv37_host_cpu.md", "results/investigation/inv32_load_release.md", "results/investigation/inv42_memory_rail_rack_swings.md", "results/investigation/inv43_memory_staging_speed_rack_draws.md", "results/investigation/inv27_physical_feasibility.md", "results/investigation/inv08_memory_hierarchy.md", "Disaggregated_Inference_Sim examples/memory_hierarchy.json (chips_per_model)", "results/investigation/inv10_pipeline_overlap.md"],
         confidence="assumed", next_step="Vary link bandwidth and latency; report the share of step time in communication (INV-10 charges one activation hop per stage boundary and per-stage busy time, but does not vary the link).",
         rqs=["RQ-17", "RQ-26", "RQ-28", "RQ-29"]),
    dict(id=10, decision="Model mix: dense or mixture-of-experts",
         answers_with="INV-08 sweep on Mixtral-8x7B (8 experts, top-2, 46.7B parameters, 12.9B active; arXiv:2401.04088) next to Llama-3-8B and 70B; expert parallelism over the tensor group",
         rungs=["R4"],
         current_answer="Mixtral-8x7B needs 0.4x the SRAM chips of the dense 70B (112 against 280, INV-08). By the simulator's expert-touch rule a batch of 16 or more touches 7.9 of 8 experts per layer, so decode reads nearly all 46.7B weights: the saving is in compute and KV, not weight traffic. "
                        "Expert imbalance 1.2 (busiest chip over the mean) is an assumption, range 1.0 to 1.6, not varied. R4; one MoE model. "
                        + " " + K36.get("r10", "") + " " + K["r10"],
         sources=["results/investigation/inv08_memory_hierarchy.md", "Disaggregated_Inference_Sim examples/memory_hierarchy.json", "results/investigation/inv16_model_churn.md"],
         confidence="partial", next_step="Vary the imbalance; add a finer-grained MoE (many small experts); measure the router on a GPU.",
         rqs=[]),
    dict(id=11, decision="Who schedules: on-chip runtime or host",
         answers_with="INV-12: an opt-in scheduling-placement model in the system simulator (host, on-chip, or host one step ahead; round trip, host scheduler time and the prefix-cache and KV-policy decision events), swept over H100, the four-HBM-stack chip and the SRAM chip, Llama-3-8B and 70B, the two agent workloads",
         rungs=["R4"],
         current_answer="The host can schedule at the step times of these agent workloads (5 to 24 ms, small batches): a host round trip of 2 to 50 µs adds 0.1% to 1.1% of device busy time; host scheduler computation is what costs, 200 µs per decision adds 0.9% to 3.5% (at most 4.2% in any run) and 2 ms adds 8% to 27% "
                        "(task latency p50 about +11%, cost per successful task about +13%) when every step waits; a host that decides one step ahead hides all but 0.04%, and an on-chip decision of 200 cycles adds under 0.005% (R4, INV-12, 480 runs, 24 cells, one seed). "
                        "Break-even: host scheduling costs more than 5% of decode time when the step is shorter than 20 times the decision time (0.5 to 1.4 ms for a 20 to 70 µs decision, 4 to 5 ms for 200 to 250 µs, 40 ms for 2 ms), without overlap. "
                        "The prefix-cache hit check and the KV-policy choice fit inside a tool wait (at most about 2 ms against a 0.04 to 0.9 s median wait, trace INV-03) and can stay on the host; the per-step sampled-token and stop handling, and batch formation if steps fall below that rule, belong on the chip. "
                        "INV-13 (R4) repeated the 200 µs host-base cells on the public-trace workload: the exposed share is 1.1% to 4.3% (median 2.5%) against 1.0% to 3.4% and 0.8% to 3.3% on the other two, still under 5%; one step ahead and on-chip stay under 0.02%. "
                        "Caveat: step times are the simulator's cost model, host scheduler times and the linear decision-time form are assumptions, one seed, nothing measured on hardware; a decode step under 1 ms moves the answer to on-chip or overlapped."
                        + (" " + K25["r11"] if K25 else "") + K37.get("r11", ""),
         sources=["results/investigation/inv37_host_cpu.md", "results/investigation/inv12_who_schedules.md", "results/investigation/inv12_who_schedules.json", "results/investigation/inv12_sched_placement_raw.json",
                  "results/investigation/inv02_system_levers.md", "results/investigation/inv03_real_traces.md"],
         confidence="partial", next_step="Time the host-API round trip on the board (REQ-INV-11) to place the 2 to 50 µs range; measure a decode step under 1 ms on the engine; second seed; check on a GPU server that a one-step-ahead scheduler hides the decision at the batch sizes of agent sessions.",
         rqs=["RQ-17", "RQ-28"]),
    dict(id=12, decision="Is it worth building: cost per successful task against a GPU baseline",
         answers_with="INV-36 cost per successful task at a bracketed capacity (the design points of INV-08) for the generic chip family against H100 and B200; capital cost by a stated rule (die area, DRAM, package; an H100 set to $3.00 per hour) and by INV-33's memory prices",
         rungs=["R4"],
         current_answer=K36.get("r12", "")
                        + K["r12a"]
                        + K["r12b"] + K24.get("r12", "") + K26.get("r12", "") + K27.get("r12", "") + K28.get("r12", "") + K29.get("r12", "") + K33.get("r12", "") + K35.get("r12", "") + K40.get("r12", "") + K48.get("r12", "") + K50.get("r12", "") + K52.get("r12", "") + K54.get("r12", ""),
         sources=["results/investigation/inv33_dram_supply_outlook.md", "results/investigation/inv27_physical_feasibility.md", "results/investigation/inv26_memory_without_hbm.md", "results/investigation/inv24_usage_mix.md", "results/investigation/inv08_memory_hierarchy.md", "results/investigation/inv08_memory_hierarchy.json", "results/investigation/inv10_pipeline_overlap.md",
                  "results/investigation/inv15_speed_vs_capacity.md", "results/investigation/inv17_value_of_latency.md", "results/investigation/inv20_crossover_map.md",
                  "results/investigation/inv28_agentic_scenario.md", "results/investigation/inv29_die_cost.md"],
         confidence="assumed", next_step="Quotes or published prices for die, HBM and LPDDR; a measured cost basis; a measured value of an agent-hour (INV-17 brackets it at $5 to $200 an hour, assumed); measure the sessions in progress a speed-first cluster holds at the latency target (the cost per task assumes it is kept that full) before reopening SRAM placements.",
         rqs=["RQ-15", "RQ-19", "RQ-21", "RQ-22", "RQ-27"]),
    dict(id=13, decision="Verification and bring-up",
         answers_with="Bit-exact engine against the golden model (R2); cycles per stage in simulation (R2); the engine on the board (R1); the confirmation loop and device calibration (INV-07)",
         rungs=["R2"],
         current_answer="The built engine (2 layers, d_model 64) is bit-exact against its golden model and its R2 cycle counts are logged per stage; R3 reproduces them (REQ-INV-5). The board run (R1) and "
                        "any scaled configuration have not been run, so nothing measured on hardware stands behind a system-level figure. INV-07 prepares a device-calibration suite for GPUs; no measurement exists."
                        + K28.get("r13", "") + K29.get("r13", ""),
         sources=["results/investigation/inv01_probe_stages.json", "results/investigation/inv01_model_check.json", "docs/investigation.md (Device calibration and the confirmation loop)",
                  "results/investigation/inv28_agentic_scenario.md", "results/investigation/inv29_dependability.md"],
         confidence="partial", next_step="R1 board run of the built engine (REQ-PERF-1); scaled RTL configurations for REQ-INV-10; the owner's GPU runs.",
         rqs=["RQ-22"]),
    dict(id=14, decision="How tool calls flow through the system", answers_with="INV-09", rungs=[], current_answer="INV-09", sources=[], confidence="not started",
         next_step="INV-09", rqs=[]),
]


def row14(rows):
    """Row 14 is INV-09's: read its `design_decisions_row14.json` (its own keys) and map it onto this schema."""
    path = os.path.join(ROOT, "results", "investigation", "design_decisions_row14.json")
    if not os.path.exists(path):
        return
    r = json.load(open(path))
    row = [x for x in rows if x["id"] == 14][0]
    row.update(decision=r["decision"], answers_with="INV-09 tool-call statistics from real agent sessions, and the tool-calling levers of the system simulator: " + "; ".join(r["options_considered"]),
               rungs=["R4", "trace"], current_answer=r["finding"] + " Recommendation: " + r["recommendation"] + " Assumptions: " + "; ".join(r["assumptions"]) + ".",
               sources=r["evidence"], confidence="partial",
               next_step="Verify on a GPU: " + r["verify_on"]["gpu"] + "; on the engine: " + r["verify_on"]["rtl"] + "; simulation only for now: " + r["verify_on"]["simulation_only"] + ".")


def render(rows):
    lines = ["| # | Decision | What answers it, and on which rung | Current answer | Confidence | Next step | RQs |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        rung = ", ".join(r["rungs"]) if r["rungs"] else "none yet"
        lines.append(f"| {r['id']} | {r['decision']} | {r['answers_with']} (rung: {rung}) | {r['current_answer']} | {r['confidence']} | {r['next_step']} | "
                     f"{', '.join(r['rqs']) if r['rqs'] else 'none'} |")
    return "\n".join(lines)


# Plain-words opening of each long answer (readability pass): the first two sentences are what the site shows; the rest, with every figure and id, follows unchanged.
PLAIN_HEAD = {1: 'Input dominates: each step sends 340 to 520 tokens of context for every token it generates, and 97% to 98.5% of the input of later steps is a cached prefix. Total tool wait over model time is 1.1 (interactive), 5.1 (sub-agent) and 7.1 (unattended, 8 sessions); 72% of interactive sessions start sub-agents, but only 2.8% of steps do, and by 1.19 calls, so the work is mostly one thing at a time.', 3: "The four-stack HBM chip is not the cheapest everywhere: against the best of an H100 and a B200 it is 25% cheaper to 76% dearer at the simulator's price rule, and cheaper at every seed in 4 of 6 cases. At 2026 middle memory prices it is cheaper at every seed in only 1 of 6 cases, so which cases it wins depends on the price basis more than on the seed.", 5: 'Prefix caching, chunked prefill, speculative decoding, FP8 KV and structured output are software levers to verify on a GPU; idle power through tool waits, KV park and resume and the token-mask datapath are the silicon candidates, in that order. Prefix caching alone cuts cost per successful task by 50% (range 16% to 73%), and the tool-wait KV policy adds a further 15% (adaptive), 14% (keep) or 12% (swap) of energy per task on top of a prefix cache.', 6: "Idle power dominates a chip that waits: 89% of the energy of the illustrative SRAM chip's task is static power, so clock enables and power gating pay most on chips that keep weights in SRAM. Gating is never worse and saves 1% of energy per task on H100 and B200 but 5% to 12% on the SRAM chip, resting on an assumed 50% of static power while idle (range 25% to 75%, no source).", 7: 'An FP8 KV cache gives 13% lower task latency and 6% lower energy per task (geometric mean over 12 cells), but not in every case; INT4 KV gives 17% and 7%, in simulation only. The simulator carries no accuracy, so the accuracy cost of a format is not answered here.', 8: 'Splitting prefill from decode without a prefix cache loses on agent workloads: task latency 20% worse, energy 9% worse and cost 7% worse (geometric mean over 12 cells, not robust). Chunked prefill gains 7% latency and 4% cost, and speculative decoding with an MTP head gains 24% latency and 22% cost at an assumed acceptance of 0.7.', 9: "Chips per model come from a sizing rule: for Llama-3-8B 1 (H100, B200, four-stack chip), 2 (one HBM stack), 24 (1 GiB SRAM per chip, KV in HBM) or 32 (SRAM only); for 70B 4 H100, 2 B200, 3 four-stack chips, or 280 or 560 SRAM chips. The embedding table and LM head set the split, which can double an SRAM placement's chips.", 10: 'Mixtral-8x7B needs 0.4 times the SRAM chips of the dense 70B (112 against 280), but the saving is in compute and KV, not weight traffic: a batch of 16 or more touches 7.9 of 8 experts per layer, so decode reads nearly all 46.7B weights. Expert imbalance of 1.2 (busiest chip over the mean) is an assumption, range 1.0 to 1.6, and only one mixture-of-experts model was run.', 12: "The four-stack HBM chip's cost lead over the best of an H100 and a B200 is not robust: at the simulator's price rule it is 25% cheaper to 76% dearer, cheaper at every seed in 4 of 6 cases, dearer at every seed in 1 and not settled in 1. At 2026 middle memory prices it is 6% cheaper to 120% dearer and cheaper at every seed in only 1 of 6 cases.", 14: 'The tool itself is 82% of task time on the best software stack; the model-side tool levers together shorten task latency p50 by 4% (range 2% to 14% over 8 cells) and cut energy by 2% and cost by 3%. Run tool calls in parallel where the harness allows, and keep the host round trip per call under 5 ms; do not spend device area on jump-forward on these traces.'}


def main():
    row14(ROWS)
    for r in ROWS:
        h = PLAIN_HEAD.get(r["id"])
        if h and not r["current_answer"].startswith(h):
            r["current_answer"] = h + " " + r["current_answer"]
    for r in ROWS:                                         # provenance of superseded figures: in the JSON, never shown on the site
        if K.get("history", {}).get(r["id"]):
            r["history"] = K["history"][r["id"]]
    data = {**SCHEMA, "title": "Design decisions of a token-in, token-out inference system for agent workloads (INV-08)", "rows": ROWS}
    with open(OUT, "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    doc = open(DOC).read()
    block = f"{START}\n{render(ROWS)}\n{END}"
    if START in doc:
        doc = re.sub(re.escape(START) + ".*?" + re.escape(END), lambda m: block, doc, flags=re.S)
    else:
        raise SystemExit("markers not in docs/investigation.md: add the section first")
    open(DOC, "w").write(doc)


if __name__ == "__main__":
    main()
