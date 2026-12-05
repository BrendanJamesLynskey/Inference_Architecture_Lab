#!/usr/bin/env python3
"""INV-29 task 4: dependability (H&P 1.7). A simple series-system model of what a device failure adds to the cost per successful task.
No simulation is run here beyond the committed INV-20 numbers.

Failure rate: one public datum, the Llama 3 pre-training run (arXiv 2407.21783, section on reliability): 419 unexpected job interruptions in a
54-day snapshot on 16,384 H100 GPUs. That gives a rate per GPU-hour that includes host, network and software causes; GPU and HBM3 causes were
a little over half of the interruptions. A training job restarts from a checkpoint, an inference instance from the prompt, so the rate
is carried over as an assumed range (0.25x to 4x), not as a measurement for inference.

Model. An instance of n chips fails when any chip does (a series system): MTTF_instance = MTTF_chip / n (H&P 1.7). A task of duration T on that
instance is hit with probability p = n x rate x T. A hit task either resumes (loses a step and the KV recompute) or restarts (loses on average half
its work), and a share of hit tasks cannot be retried because their tool actions are not idempotent (assumed). While the instance is repaired
(MTTR) its capacity is lost. Relative extra cost per successful task = rate x n x MTTR + p x (lost work + failed share).

    python3 scripts/inv29_dependability.py      writes inv29_dependability.json and .md

Rung R4 for the task durations and sessions (INV-20); the failure model is an assumption with one public anchor.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "inv29_dependability.json")
OUT_MD = os.path.join(RES, "inv29_dependability.md")

INTERRUPTIONS, GPUS, DAYS = 419, 16384, 54
RATE = INTERRUPTIONS / (GPUS * DAYS * 24.0)          # failures per chip-hour, from the Llama 3 run
RATE_SPREAD = (0.25, 1.0, 4.0)                       # assumed: an inference chip against a training chip
MTTR_H = (5 / 60, 10 / 60, 1.0)                      # assumed: reroute and restart, 5 minutes to 1 hour
LOST_RESTART, LOST_RESUME = 0.5, 0.02                # assumed: share of a hit task's work lost on a restart, and on a resume from the last step
NOT_RETRYABLE = (0.0, 0.05, 0.20)                    # assumed: share of hit tasks that cannot be retried (non-idempotent tool actions)
FLEETS = (8, 1000, 16384)                            # chips: one server, a fleet, the Llama 3 cluster


def fit(rate):
    return rate * 1e9


def design_rows():
    d = json.load(open(os.path.join(RES, "inv20_corrected_crossover.json")))
    pre = d["sizes"]["70b"]["presets"]
    rows = []
    for nm, key, chips_cap, chips_spd in (("agent", "agent", 3, 280), ("agent-measured", "agent-measured", 3, 280), ("agent-public", "agent-public", 3, 280)):
        p = pre[key]
        for des, chips, devices, prog, lat in (("capacity-first", chips_cap, 6, p["in_progress_capacity"], p["lat_capacity_s"]),
                                               ("speed-first", chips_spd, 560, p["in_progress_speed"], p["lat_speed_s"])):
            inst = devices // chips
            rows.append({"workload": nm, "design": des, "chips_per_instance": chips, "instances_simulated": inst, "sessions_per_instance": prog / inst, "task_latency_s": lat,
                         "cost_per_task_usd": (p["seeds"][0]["cost_capacity"] if des == "capacity-first" else p["seeds"][0]["cost_speed"])})
    return rows


def extra_cost(n, T_s, mttr_h, rate, lost, not_retry):
    p_hit = n * rate * T_s / 3600.0
    unavail = rate * n * mttr_h
    return {"p_hit": p_hit, "instance_mttf_h": 1.0 / (rate * n), "unavailable_share": unavail, "extra_cost_share": unavail + p_hit * (lost + not_retry)}


def build():
    rows = []
    for r in design_rows():
        out = dict(r)
        out["instance_mttf_h"] = 1.0 / (RATE * r["chips_per_instance"])
        out["p_task_hit"] = r["chips_per_instance"] * RATE * r["task_latency_s"] / 3600.0
        out["sessions_disturbed_per_failure"] = r["sessions_per_instance"]
        cases = {}
        for nm, (sp, mt, lost, nr) in {"low": (RATE_SPREAD[0], MTTR_H[0], LOST_RESUME, NOT_RETRYABLE[0]), "middle": (RATE_SPREAD[1], MTTR_H[1], LOST_RESTART, NOT_RETRYABLE[1]),
                                       "high": (RATE_SPREAD[2], MTTR_H[2], LOST_RESTART, NOT_RETRYABLE[2])}.items():
            cases[nm] = extra_cost(r["chips_per_instance"], r["task_latency_s"], mt, RATE * sp, lost, nr)
        out["cases"] = cases
        # the failure rate at which the extra cost reaches 1% of the cost per successful task (middle MTTR and loss), as a multiple of the Llama 3 rate
        base = extra_cost(r["chips_per_instance"], r["task_latency_s"], MTTR_H[1], RATE, LOST_RESTART, NOT_RETRYABLE[1])["extra_cost_share"]
        out["rate_multiple_for_1pct"] = 0.01 / base
        rows.append(out)
    fleets = [{"chips": n, "interval_h": 1.0 / (n * RATE), "per_day": 24.0 * n * RATE} for n in FLEETS]
    return {"schema": "inv29_dependability_v1",
            "meta": {"rung": "R4 task durations (INV-20) with an assumed failure model; one public anchor for the rate",
                     "anchor": {"source": "The Llama 3 Herd of Models, arXiv 2407.21783 (pre-training reliability, 54-day snapshot)", "unexpected_interruptions": INTERRUPTIONS, "gpus": GPUS, "days": DAYS,
                                "rate_per_chip_hour": RATE, "fit": fit(RATE), "mttf_chip_h": 1 / RATE, "mttf_chip_years": 1 / RATE / 8766,
                                "note": "all unexpected interruptions of a training job (GPU, HBM3, host, network, software); GPU and HBM3 causes were over half"},
                     "assumptions": {"rate_spread": RATE_SPREAD, "mttr_h": MTTR_H, "lost_work_restart": LOST_RESTART, "lost_work_resume": LOST_RESUME, "not_retryable": NOT_RETRYABLE}},
            "rows": rows, "fleets": fleets}


def pc(x, d=3):
    return f"{x * 100:.{d}f}%"


def render(D):
    a = D["meta"]["anchor"]
    rows = D["rows"]
    cap = [r for r in rows if r["design"] == "capacity-first"]
    spd = [r for r in rows if r["design"] == "speed-first"]
    capm, caph = [r["cases"]["middle"]["extra_cost_share"] for r in cap], [r["cases"]["high"]["extra_cost_share"] for r in cap]
    spdm, spdh = [r["cases"]["middle"]["extra_cost_share"] for r in spd], [r["cases"]["high"]["extra_cost_share"] for r in spd]
    cap0 = [r for r in cap if r["workload"] == "agent"][0]
    spd0 = [r for r in spd if r["workload"] == "agent"][0]
    L = ["# INV-29: dependability of an agent task (H&P 1.7)", "",
         "Generated by `scripts/inv29_dependability.py` from `inv20_corrected_crossover.json` into `inv29_dependability.json`. " + D["meta"]["rung"] + ".", "",
         "## Answer", "",
         f"At the failure rate of a published 16,384-GPU training run, a failure adds {pc(min(capm))} to {pc(max(capm))} to the cost per successful task of the three-chip capacity-first design in the middle case ({pc(max(caph), 2)} at the pessimistic end), "
         f"and {pc(min(spdm), 2)} to {pc(max(spdm), 2)} for the 280-chip speed-first design ({pc(max(spdh), 1)} at the pessimistic end). Capacity-first needs a failure rate {min(r['rate_multiple_for_1pct'] for r in rows if r['design'] == 'capacity-first'):,.0f} times higher to add 1%; speed-first {min(r['rate_multiple_for_1pct'] for r in rows if r['design'] == 'speed-first'):,.0f} times. "
         f"The larger effect is blast radius and availability. A chip fails every {a['mttf_chip_h']:,.0f} hours ({a['mttf_chip_years']:.1f} years, {a['fit']:,.0f} FIT); an instance of n chips fails n times as often (a series system), "
         f"so a 280-chip instance fails every {spd0['instance_mttf_h']:,.0f} hours and takes down about {spd0['sessions_per_instance']:,.0f} sessions at once, against {cap0['sessions_per_instance']:,.0f} for a three-chip instance.", "",
         "## What a failure means for a task", "",
         "- **Lost KV.** The sessions on the failed instance lose their cache; each resumes by recomputing its context as a prefill (INV-29 roofline: about 1 to 2 s per 20,000-token session on a GPU or the capacity-first chip) or by fetching a parked copy if one is off the instance.",
         "- **A retried step.** The model call in flight is repeated; the agent's state lives in the orchestrator, so a resume loses one step.",
         "- **A failed task.** A hit task that has already run tool actions that cannot be repeated (a deploy, a payment, a message) cannot simply be retried; the share is an assumption.", "",
         "## Failure rate", "",
         f"{a['unexpected_interruptions']} unexpected interruptions in {a['days']} days on {a['gpus']:,} GPUs (arXiv 2407.21783) is {a['rate_per_chip_hour']:.2e} per chip-hour, {a['fit']:,.0f} FIT (failures per billion hours), an MTTF of {a['mttf_chip_h']:,.0f} hours per chip. "
         "The figure covers every cause of a training job's unexpected restart, so it is applied to an inference chip as an assumed range of 0.25 to 4 times.", "",
         "| Fleet (chips) | Failure somewhere every (hours) | Failures per day |", "|---|---|---|"]
    for f in D["fleets"]:
        L.append(f"| {f['chips']:,} | {f['interval_h']:,.1f} | {f['per_day']:.2f} |")
    L += ["", "## Extra cost per successful task, by design (70B, INV-20's workloads)", "",
          "Low = rate 0.25x, repair 5 minutes, a resume, nothing unretryable; middle = rate 1x, repair 10 minutes, a restart, 5% unretryable; high = rate 4x, repair 1 hour, a restart, 20% unretryable.", "",
          "| Workload | Design | Chips per instance | Sessions per instance | Task latency (s) | Instance MTTF (h) | Share of tasks hit | Extra cost, low | middle | high | Rate multiple that adds 1% |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        c = r["cases"]
        L.append(f"| {r['workload']} | {r['design']} | {r['chips_per_instance']} | {r['sessions_per_instance']:.0f} | {r['task_latency_s']:.0f} | {r['instance_mttf_h']:,.0f} | {pc(r['p_task_hit'], 4)} | {pc(c['low']['extra_cost_share'], 4)} | {pc(c['middle']['extra_cost_share'], 4)} | {pc(c['high']['extra_cost_share'], 3)} | {r['rate_multiple_for_1pct']:,.0f}x |")
    L += ["", "## Limits", "",
          "- One public rate, from a training run on one GPU generation; an inference fleet's rate is not measured here. The spread of 0.25x to 4x, the repair times, the lost-work shares and the unretryable share are assumed.",
          "- Failures are independent and a chip failure takes its whole instance down; a spare chip, a hot standby or a parked KV copy would cut the cost further and are not modelled.",
          "- Unattended tasks of hours raise the share of tasks hit in proportion to their length; a task a thousand times longer than the ones here is hit a thousand times as often.",
          "- Cost of redundancy (spare capacity to meet an availability target) is not added; at these rates the extra cost is far below any plausible spare share."]
    return "\n".join(L) + "\n"


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(D))
    print("wrote", os.path.basename(OUT_JSON), os.path.basename(OUT_MD))


if __name__ == "__main__":
    main()
