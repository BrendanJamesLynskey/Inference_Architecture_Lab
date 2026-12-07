#!/usr/bin/env python3
"""INV-47b: why is one session not faster on the speed-first chip? The decode step of one session split into its terms, for the speed-first chip, the
capacity-first chip and a B200 node, and the same designs with a shorter link latency per step.

Reads three copies of the simulator's outputs in `results/investigation/` (written by `Disaggregated_Inference_Sim/examples/inv47b_step_trace.py` and
`latency_at_concurrency.py`, the second run with INV47B_LINK_US=1) and INV-47's own `inv47_raw.json`; writes `inv47b_step_trace.json` and `.md`. Post-processing only.

    python3 scripts/inv47b_step_trace.py

Rung R4 (system-level simulation; nothing measured on hardware). The terms are the simulator's own arithmetic re-derived outside it and checked to add up to its
step seconds (sim test `tests/test_inv47b_step_trace.py`).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv47_latency_at_concurrency as I47  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
RAW_TRACE = os.path.join(RES, "inv47b_raw_trace.json")
RAW_SWEEP = os.path.join(RES, "inv47b_raw_sweep.json")
RAW_LINK = os.path.join(RES, "inv47b_raw_link1us.json")
OUT_JSON = os.path.join(RES, "inv47b_step_trace.json")
OUT_MD = os.path.join(RES, "inv47b_step_trace.md")

DES = ("capacity", "speed", "b200")
SIZES = ("70b", "8b")
LATS = (5.0, 2.0, 1.0, 0.5, 0.2)
MEASURED_AR_US = (2.3, 3.0)          # reported best-case 8-byte all-reduce between eight NVLink GPUs (Nov 2025 developer-forum measurement), microseconds
TERMS = (("roofline_ms", "chip's own work: weights and KV read, arithmetic"), ("allreduce_latency_ms", "tensor-parallel all-reduces: latency"),
         ("allreduce_bandwidth_ms", "tensor-parallel all-reduces: data"), ("hops_ms", "hops between pipeline stages"), ("step_overhead_ms", "scheduler and launch, per step"))


def ld(p):
    with open(p) as f:
        return json.load(f)


def crossover_us(a, b):
    """Per-step link latency at which design a's step equals design b's (the steps are linear in it); None when they never meet."""
    ka, kb = a["allreduce_latency_ms"] / a["link_latency_us"], b["allreduce_latency_ms"] / b["link_latency_us"]
    fa, fb = a["step_mixed_ms"] - a["allreduce_latency_ms"], b["step_mixed_ms"] - b["allreduce_latency_ms"]
    return (fb - fa) / (ka - kb) if ka != kb else None


def floors(t):
    """What the lab's own chip parameters allow for one token: the roofline and the per-step overhead as simulated, hops as simulated, and the all-reduces at the
    published 8-byte latency (``MEASURED_AR_US``) in place of the ring formula."""
    n = t["allreduces_per_token"]
    return {"allreduces_per_token": n, "ring_formula_us_each": t["allreduce_us_each"],
            "ms_at_measured": [t["roofline_ms"] + t["hops_ms"] + t["step_overhead_ms"] + n * us * 1e-3 for us in MEASURED_AR_US],
            "tok_s_at_measured": [1000 / (t["roofline_ms"] + t["hops_ms"] + t["step_overhead_ms"] + n * us * 1e-3) for us in MEASURED_AR_US],
            "tok_s_without_overhead": [1000 / (t["roofline_ms"] + t["hops_ms"] + n * us * 1e-3) for us in MEASURED_AR_US]}


def build():
    tr, sw = ld(RAW_TRACE), ld(RAW_SWEEP)
    raw1 = ld(RAW_LINK)
    D1 = I47.build(raw1)
    D0 = I47.build(ld(os.path.join(RES, "inv47_raw.json")))
    out = {"meta": {"rung": "R4 (system-level simulation; nothing measured on hardware)", "source": ["inv47b_raw_trace.json", "inv47b_raw_sweep.json", "inv47b_raw_link1us.json", "inv47_raw.json"],
                    "measured_all_reduce_us": list(MEASURED_AR_US), "link_default_us": 5.0},
           "terms": tr, "sweep": sw, "floors": {k: floors(v) for k, v in tr.items()},
           "crossover_us": {f"{z}|{o}": crossover_us(tr[f"{z}/speed"], tr[f"{z}/{o}"]) for z in SIZES for o in ("capacity", "b200")},
           "alone_tok_s": {f"{z}|{d}|{us:g}": sw[f"{z}/{d}/{us:g}us"]["tok_s_user_p50"] for z in SIZES for d in DES for us in LATS},
           "burst_default": {}, "burst_1us": {}, "cells_1us": D1["cells"], "findings_1us": D1["findings"], "findings_default": D0["findings"]}
    for z in SIZES:
        for sc in I47.SCEN:
            for d in DES:
                for tag, D in (("burst_default", D0), ("burst_1us", D1)):
                    c = D["cells"].get(f"{z}|{sc}|{d}")
                    if not c:
                        continue
                    k = c.get("at_knee") or {}
                    out[tag][f"{z}|{sc}|{d}"] = {"alone_tok_s": c["alone"]["tok_s_user"], "knee_sessions": k.get("sessions"), "devices": k.get("devices"),
                                                 "sessions_per_usd_hour": k.get("sessions_per_usd_hour"), "sessions_per_kw": k.get("sessions_per_kw"), "usd_per_task": k.get("usd_per_task"),
                                                 "kj_per_task": k.get("kj_per_task"), "tok_s_at_128": c["at_count"]["128"]["tok_s_user"], "ttft_later_p90_at_128": c["at_count"]["128"]["ttft_later_p90_s"],
                                                 "seeds": len(c["seeds"]), "knee_n": c["knee_n"]}
    for tag in ("burst_default", "burst_1us"):
        ratios = {}
        for z in SIZES:
            for sc in I47.SCEN:
                cs = {d: out[tag][f"{z}|{sc}|{d}"]["usd_per_task"] for d in DES}
                ratios[f"{z}|{sc}"] = cs["speed"] / min(cs.values())
        out[tag + "_speed_cost_ratio"] = ratios
        out[tag + "_cheapest_per_task"] = {k: min(DES, key=lambda d, z=z, sc=sc: out[tag][f"{z}|{sc}|{d}"]["usd_per_task"]) for k in ratios for z, sc in [k.split("|")]}
        out[tag + "_most_per_dollar"] = {k: max(DES, key=lambda d, z=z, sc=sc: out[tag][f"{z}|{sc}|{d}"]["sessions_per_usd_hour"]) for k in ratios for z, sc in [k.split("|")]}
    return out


def f(x, nd=1):
    return "n/a" if x is None else f"{x:,.{nd}f}"


def render(D):
    tr, fl, co = D["terms"], D["floors"], D["crossover_us"]
    sp, cp, bp = tr["70b/speed"], tr["70b/capacity"], tr["70b/b200"]
    out = []
    A = out.append
    A("# INV-47b: why one session is not faster on the speed-first chip (decoder lane, 7 Dec 2026)\n")
    A("Rung R4 (system-level simulation; nothing measured on hardware). Simulator: `examples/inv47b_step_trace.py` (the terms, checked to add up to the step) and "
      "`examples/latency_at_concurrency.py` run with `INV47B_LINK_US=1` (the bursts); post-processing: `scripts/inv47b_step_trace.py`.\n")
    A("## Result\n")
    A(f"- **In the model, {100 * sp['allreduce_latency_ms'] / sp['step_mixed_ms']:.0f}% of the speed-first chip's {sp['step_mixed_ms']:.1f} ms per token at 70B is waiting, not work.** "
      f"The weights are in SRAM, so the chip's own work (reading its share of the weights and the context, and the arithmetic) is {sp['roofline_ms']:.2f} ms, against {cp['roofline_ms']:.1f} ms on the capacity-first chip and {bp['roofline_ms']:.1f} ms on a B200 node: "
      f"{cp['roofline_ms'] / sp['roofline_ms']:.0f}x and {bp['roofline_ms'] / sp['roofline_ms']:.0f}x less. What fills the step is {sp['allreduce_latency_ms']:.1f} ms of latency in the "
      f"{sp['allreduces_per_token']} all-reduces a token needs (two per layer, each across the {sp['tp']} chips that share a layer), at {sp['allreduce_us_each']:.0f} microseconds each, plus {sp['step_overhead_ms']:.1f} ms of scheduler and launch time.")
    A(f"- **That all-reduce time is one assumed number, not the SRAM design.** The simulator charges a ring all-reduce `2 x (chips - 1) x link latency`, with the link's latency set at 5 microseconds a step (the NVLink 5 preset, labelled illustrative and not varied in INV-10 or INV-18). "
      f"Across {sp['tp']} chips that is {sp['allreduce_us_each']:.0f} microseconds an all-reduce. A reported best-case measurement of an 8-byte all-reduce across eight NVLink GPUs is {MEASURED_AR_US[0]} to {MEASURED_AR_US[1]} microseconds in all, "
      f"about {sp['allreduce_us_each'] / MEASURED_AR_US[1]:.0f} to {sp['allreduce_us_each'] / MEASURED_AR_US[0]:.0f} times less. The same assumption costs the B200 node {bp['allreduce_latency_ms']:.1f} ms of its {bp['step_mixed_ms']:.1f} ms and the capacity-first chip {cp['allreduce_latency_ms']:.1f} of {cp['step_mixed_ms']:.1f} ms, "
      "because they split a layer over 2 or 3 chips, not 7.")
    A(f"- **The answer flips at about {co['70b|b200']:.1f} microseconds a step.** Below that the speed-first chip is faster for one user than the B200 node; above it, slower. At the 5 microsecond default INV-47 reported 92 against 127 tokens per second at 70B; "
      f"at 1 microsecond a step (five times lower, and still about {1 / (MEASURED_AR_US[1] / (2 * (sp['tp'] - 1)) / 1.0) :.0f} times the per-step latency the reported measurement implies) it is {D['alone_tok_s']['70b|speed|1']:.0f} against {D['alone_tok_s']['70b|b200|1']:.0f} (B200) and {D['alone_tok_s']['70b|capacity|1']:.0f} (capacity-first); "
      f"at 8B {D['alone_tok_s']['8b|speed|1']:.0f} against {D['alone_tok_s']['8b|b200|1']:.0f} and {D['alone_tok_s']['8b|capacity|1']:.0f}.")
    A("- **Verdict: the INV-47 line \"speed-first alone is no faster\" is a result of that parameter, not a property of the design.** It is kept at the default and shown with its reason; "
      "the lab does not know the chip-to-chip latency of a chip that does not exist, and the sweep below says how much the answer depends on it. "
      f"What the model supports without the parameter: the speed-first chip's own work per token is {cp['roofline_ms'] / sp['roofline_ms']:.0f}x less than the capacity-first chip's; "
      "whether that shows up for one user depends on how many all-reduces each token needs and how long each takes, so a design with fewer chips per layer, or a faster collective, keeps the gain.")
    A("\n## Where the time goes, one session alone (median step of INV-47's single-session run, ms)\n")
    A("| Size | Design | Chips (tp x pp) | Context | Chip's own work | All-reduce latency | All-reduce data | Stage hops | Scheduler and launch | Step | Run's median time per token | Tokens per second |")
    A("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for z in SIZES:
        for d in DES:
            t = tr[f"{z}/{d}"]
            A(f"| {I47.MODEL[z]} | {I47.SHORT[d]} | {t['chips']} ({t['tp']} x {t['pp']}) | {t['ctx']:,} | {t['roofline_ms']:.3f} | {t['allreduce_latency_ms']:.3f} | {t['allreduce_bandwidth_ms']:.3f} | {t['hops_ms']:.3f} | {t['step_overhead_ms']:.3f} | "
              f"{t['step_mixed_ms']:.3f} | {t['tpot_ms_p50']:.3f} | {t['tok_s_user_p50']:.1f} |")
    A("\nThe terms are the arithmetic of `CostModel._parallel` and `_parallel_overlap` (hardware.py) re-derived in the example and required to add up to the step (it raises otherwise); "
      "the run's median time per token equals the step to six places, so nothing else (queueing, host work, sampling) is on one session's path in this model. "
      "Context is the median context of the decode steps of the run: a long agent prompt, which is why the capacity-first and B200 designs read 5.8 to 6.4 ms of KV and weights a token.\n")
    A("## Each term against the lab's own parameters\n")
    dv = sp["device"]
    A(f"- **Chip's own work, speed-first, 70B.** {sp['weights_gb_total']:.0f} GB of FP8 weights over {sp['chips']} chips is {sp['weights_gb_per_chip']:.2f} GB a chip. A stage's chips read their share in parallel at {dv['sram_bw_tb_s']:.0f} TB/s x {dv['bw_eff']} each, "
      f"{sp['weights_gb_per_chip'] * 1e3 / (dv['sram_bw_tb_s'] * dv['bw_eff']):.1f} microseconds a stage, {sp['pp']} stages in turn: {sp['weights_gb_per_chip'] * 1e3 / (dv['sram_bw_tb_s'] * dv['bw_eff']) * sp['pp'] / 1e3:.2f} ms. "
      f"The context ({sp['kv_gb_read_per_token']:.1f} GB of KV at {sp['ctx']:,} tokens) is in the HBM tier at {dv['mem_bw_tb_s']:.1f} TB/s a chip and is read alongside, so it adds {sp['roofline_ms'] - sp['weights_gb_per_chip'] * 1e3 / (dv['sram_bw_tb_s'] * dv['bw_eff']) * sp['pp'] / 1e3:.2f} ms. "
      f"Arithmetic: {sp['flops_per_token_g']:.0f} GFLOP a token against {sp['of_which_compute_ms']:.3f} ms of compute: not a limit. The term matches the parameters.")
    A(f"- **Chip's own work, capacity-first and B200, 70B.** {cp['weights_gb_total']:.0f} GB of weights and {cp['kv_gb_read_per_token']:.1f} GB of KV over {cp['chips']} chips at {cp['device']['mem_bw_tb_s']:.1f} TB/s x {cp['device']['bw_eff']} (capacity-first) "
      f"and {bp['chips']} chips at {bp['device']['mem_bw_tb_s']:.1f} TB/s (B200): {cp['roofline_ms']:.1f} and {bp['roofline_ms']:.1f} ms, memory-bound. The term matches the parameters.")
    A(f"- **All-reduce latency.** {sp['allreduces_per_token']} per token (two per layer, {sp['layers_per_stage']} layers a stage, {sp['pp']} stages; the count does not depend on the split) x {sp['allreduce_us_each']:.1f} microseconds = {sp['allreduce_latency_ms']:.2f} ms. "
      f"The count is standard for tensor parallelism (two per layer); the {sp['allreduce_us_each']:.0f} microseconds each is the ring formula at 5 microseconds a step, **the term out of line with the reported measurement ({MEASURED_AR_US[0]} to {MEASURED_AR_US[1]} microseconds in all for 8 GPUs)**. "
      "A ring is also not what a latency-bound collective of a few kilobytes uses on a purpose-built chip; the formula is kept because the simulator's other results use it.")
    A(f"- **Stage hops.** {sp['pp'] - 1} x (activation bytes over the link + 5 microseconds) = {sp['hops_ms']:.3f} ms: small.")
    A(f"- **Scheduler and launch.** {sp['step_overhead_ms']:.1f} ms a step is the simulator's default for a GPU engine (scheduler plus kernel launch). It is {100 * sp['step_overhead_ms'] / sp['step_mixed_ms']:.0f}% of the speed-first step here and would be a larger share once the all-reduce is fixed; a chip with a hardware scheduler would have less. Not changed.")
    A("- **Sampling and host round trip.** Not in the step: the simulator charges no sampling time and, with the host-CPU model off (INV-37's opt-in), no host round trip; one session's time per token equals the step.")
    fa = fl["70b/speed"]
    A(f"- **A floor from the lab's chip parameters.** With the roofline, hops and scheduler as simulated and the all-reduces at the reported latency, the speed-first chip's step is {fa['ms_at_measured'][1]:.2f} to {fa['ms_at_measured'][0]:.2f} ms, "
      f"{fa['tok_s_at_measured'][1]:.0f} to {fa['tok_s_at_measured'][0]:.0f} tokens per second at 70B, {fa['tok_s_without_overhead'][1]:.0f} to {fa['tok_s_without_overhead'][0]:.0f} if the 0.5 ms scheduler term were also removed. "
      "This is a floor from the lab's own parameters and one reported measurement, not a validation of the model.\n")
    A("## One session alone against the link latency per step (tokens per second)\n")
    A("| Size | Design | " + " | ".join(f"{us:g} us" for us in LATS) + " |")
    A("|---|---|" + "---|" * len(LATS))
    for z in SIZES:
        for d in DES:
            A(f"| {I47.MODEL[z]} | {I47.SHORT[d]} | " + " | ".join(f"{D['alone_tok_s'][f'{z}|{d}|{us:g}']:.0f}" for us in LATS) + " |")
    A(f"\nOnly the latency of the scale-up link changes (bandwidth, every other term and the chip counts are as in INV-47). The B200 and capacity-first columns move less because they split a layer over 2 or 3 chips. "
      f"The speed-first chip passes the B200 node at {co['70b|b200']:.1f} microseconds a step at 70B and {co['8b|b200']:.1f} at 8B, and the capacity-first chip at {co['70b|capacity']:.1f} and {co['8b|capacity']:.1f}.\n")
    A("## INV-47's bursts with the link at 1 microsecond a step (speed-first, capacity-first, B200; the H100 and LPDDR5X designs are not on this link and are not re-run)\n")
    A("`latency_at_concurrency.py` with `INV47B_LINK_US=1`: the same jobs as INV-47 for the three designs on the NVLink 5 preset, FP8 weights, the same knee rule, with the link latency per step 1 microsecond in place of 5. "
      "The default run is INV-47's, unchanged; both are shown.\n")
    A("| Cell | Design | Link per step | Seeds | Alone, tokens per second | Sessions at the knee | Chips | Sessions per dollar-hour | Sessions per kW | Cost per task | Tokens per second at 128 offered | First token at 128 (s, 90th percentile) |")
    A("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for z in SIZES:
        for sc in I47.SCEN:
            for d in DES:
                for tag, lab in (("burst_default", "5 us"), ("burst_1us", "1 us")):
                    r = D[tag].get(f"{z}|{sc}|{d}")
                    if not r:
                        continue
                    A(f"| {I47.MODEL[z]}, {sc} | {I47.SHORT[d]} | {lab} | {r['seeds']} | {r['alone_tok_s']:.0f} | {f(r['knee_sessions'], 0)} | {f(r['devices'], 0)} | {f(r['sessions_per_usd_hour'], 2)} | {f(r['sessions_per_kw'], 1)} | "
                      f"{('$' + format(r['usd_per_task'], '.4f')) if r['usd_per_task'] else 'n/a'} | {r['tok_s_at_128']:.0f} | {r['ttft_later_p90_at_128']:.2f} |")
    r0, r1 = D["burst_default_speed_cost_ratio"], D["burst_1us_speed_cost_ratio"]
    n_cheap = sum(1 for v in D["burst_1us_cheapest_per_task"].values() if v == "capacity")
    n_dol = sum(1 for v in D["burst_1us_most_per_dollar"].values() if v == "capacity")
    s70 = D["burst_1us"]["70b|AGS-1I|speed"]
    A(f"\nSeeds is the number of seeds that finished for the cell (three for every row). Sessions at the knee are the measured sessions in flight (the average over the window at the peak), which understates the burst for a design that finishes turns quickly, so the tokens per second and first token at the same 128 offered turns are the cleaner comparison of speed under load.\n")
    A("**Reading the bursts.** With the link at 1 microsecond a step: (1) one session alone is fastest on speed-first in all four cells (70B: "
      f"{D['alone_tok_s']['70b|speed|1']:.0f} against {D['alone_tok_s']['70b|b200|1']:.0f} on B200 and {D['alone_tok_s']['70b|capacity|1']:.0f} on capacity-first); "
      f"(2) at 128 offered interactive turns at 70B speed-first gives {s70['tok_s_at_128']:.0f} tokens per second and a {s70['ttft_later_p90_at_128']:.2f} s first token, against {D['burst_default']['70b|AGS-1I|speed']['tok_s_at_128']:.0f} and {D['burst_default']['70b|AGS-1I|speed']['ttft_later_p90_at_128']:.2f} s at the default; "
      f"(3) its cost per successful task falls from {min(r0.values()):.1f}x to {max(r0.values()):.1f}x the cheapest design's to {min(r1.values()):.1f}x to {max(r1.values()):.1f}x, and its sessions per dollar-hour at 70B interactive turns from {D['burst_default']['70b|AGS-1I|speed']['sessions_per_usd_hour']:.2f} to {s70['sessions_per_usd_hour']:.2f}; "
      f"(4) capacity-first is still the cheapest per task in {n_cheap} of 4 cells and holds the most sessions per dollar-hour in {n_dol} of 4 (B200 at 70B interactive turns, as before), so INV-47's cost conclusions stand and its per-user-speed conclusion does not.\n")
    A("## Limits\n")
    A("- The 1 microsecond figure is a choice inside the range the sweep covers, not a measurement of any chip; the reported measurement implies about 0.2 microseconds a step for eight chips, and the sweep's last column is that case.")
    A("- A ring all-reduce is kept in the model; a one-shot or tree collective changes the count of steps (a few, not 12) and would lower the term further. The pipeline's hop latency is also left at 5 microseconds (its term is 0.08 ms).")
    A("- The 0.5 ms scheduler and launch term is the simulator's GPU default; it is untouched and is the next-largest term once the all-reduce is reduced.")
    A("- The cluster shape (7 chips a layer, 16 stages) is INV-08's rule for the fewest chips that hold the weights, not a latency optimum; a shape chosen for one user's speed would use fewer chips a layer. Not searched here.")
    A("- The reported measurement is a best case with tuned settings on GPUs, for a payload of 8 bytes; activations here are 16 KB a token at 70B, which adds a little. Rung R4: nothing here is measured on a chip.")
    A("- The simulator's default is unchanged, so INV-10, INV-18, INV-21 and every earlier result that used 5 microseconds a step stands as run; those with many chips a layer (the speed-first chip) are the ones that move if it is lowered.")
    return "\n".join(out) + "\n"


def main():
    D = build()
    with open(OUT_JSON, "w") as fh:
        json.dump(D, fh, indent=1, sort_keys=True)
        fh.write("\n")
    with open(OUT_MD, "w") as fh:
        fh.write(render(D))


if __name__ == "__main__":
    main()
