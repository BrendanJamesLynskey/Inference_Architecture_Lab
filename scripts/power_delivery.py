#!/usr/bin/env python3
"""Power delivery for agent loads: the provisioning arithmetic behind /power (COVERAGE, 7 Dec 2026).

Reads `results/investigation/inv27b_routing_and_power.json` (the design points' average, limit and peak core current, the wake step and
the staged ramps) and `inv32_load_release.json` (the end-of-prefill release), and writes `power_delivery.json` and `power_delivery.md`.
Post-processing only: no simulation is run here; nothing is measured on hardware (rung: judgement on R4 inputs).

    python3 scripts/power_delivery.py

What it adds to INV-27b and INV-32 is arithmetic on their figures: how far the peak and the limit sit above the average current (the gap
a supply is provisioned against), the excursion between the limit and the peak, and where the workload's own largest steps sit against
what an unstaged 12 V regulator takes. It also records, with the page, date and quote, the one external paper the /power page quotes
figures from, which was read directly (not from a search summary).
"""
import json
import os

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "investigation")
SRC27B = os.path.join(RES, "inv27b_routing_and_power.json")
SRC32 = os.path.join(RES, "inv32_load_release.json")
OUT_JSON = os.path.join(RES, "power_delivery.json")
OUT_MD = os.path.join(RES, "power_delivery.md")

# One external paper whose figures the page quotes. Read directly on 7 December 2026 (the PDF text, not a search summary).
PAPER = {
    "title": "Exploration of LLM Workload Reliability based on di/dt Effects and Voltage Droops",
    "venue": "2026 IEEE International Symposium on High-Performance Computer Architecture (HPCA)",
    "url": "https://utw10244.utweb.utexas.edu/pubs/jiang_hpca26.pdf",
    "read": "2026-12-07",
    "quotes": [
        "many workloads generate oscillatory patterns in the MHz range",
        "operating at a resonant frequency induces voltage droops up to 2× larger than conventional workloads",
        "real LLM workloads operating even near these frequencies generate significant voltage droops greater than 100mV",
        "we propose a kernel staggering technique that mitigates this threat by shifting power oscillation frequencies away from resonance frequency",
    ],
    "scope": "A GPU study: its figures describe a GPU's power delivery network, not this lab's chips. The lab's own window is the 45 mV tolerance band of INV-27b.",
}

LAYERS = [
    ("firmware power cap", "milliseconds", "energy and heat over many steps", "cannot see a microsecond over-current"),
    ("scheduler pre-emption", "before the event", "a large prefill or a wake the scheduler already knows is coming", "a wrong prediction wastes headroom only"),
    ("regulator telemetry and fast over-current alert", "microseconds", "rail current over the limit", "coarse: the whole chip slows"),
    ("on-die current estimate and dispatch throttling", "tens to hundreds of cycles", "the current a burst of activity will draw", "model error"),
    ("on-die droop detector with adaptive clocking", "nanoseconds", "the voltage droop itself", "needs per-die calibration"),
]


def build():
    a = json.load(open(SRC27B))
    b = json.load(open(SRC32))
    designs = []
    for p in a["power"]:
        g = next(x for x in a["gating"] if x["key"] == p["key"])
        avg, lim, pk = p["core_current_avg_a"], p["core_current_limit_a"], p["core_current_peak_a"]
        designs.append({"key": p["key"], "name": p["name"], "avg_a": avg, "limit_a": lim, "peak_a": pk,
                        "limit_over_avg": round(lim / avg, 1), "peak_over_avg": round(pk / avg, 1), "peak_over_limit": round(pk / lim, 2),
                        "excursion_a": pk - lim, "wake_step_a": p["dI_wake_a"], "staged_wake_us": g["staged_wake_us"],
                        "staged_release_us": g["staged_release_us"], "staging_cost_pct_of_token": g["cost_pct_of_token"]})
    cap = b["headline"]["by_design"]["capacity"]
    prefill = {"envelope_a": cap["envelope_a"], "end_of_prefill_a": cap["pd_capacity_p50"], "tool_wait_release_a": cap["di_light_p50"],
               "wake_into_prefill_a": cap["wake_light_p50"], "unstaged_release_a": cap["free_release_class_a"], "unstaged_wake_a": cap["free_wake_class_a"],
               "end_of_prefill_over_unstaged": [round(x / cap["free_release_class_a"], 2) for x in cap["pd_capacity_p50"]],
               "end_of_prefill_over_tool_wait": cap["pd_over_di"], "end_of_prefill_share_of_envelope": cap["pd_share_of_envelope"]}
    window = a["constants"]["tob_mv"]
    return {"schema": "power_delivery/1", "rung": "judgement on R4 inputs (INV-27b design points, INV-32 simulated steps); nothing measured on hardware",
            "sources": ["results/investigation/inv27b_routing_and_power.json", "results/investigation/inv32_load_release.json"],
            "designs": designs, "prefill": prefill, "window_mv": window, "paper": PAPER, "layers": [dict(zip(("layer", "acts_in", "catches", "limit"), l)) for l in LAYERS],
            "paper_droop_over_window": round(100 / window, 1)}


def render(D):
    L = ["# Power delivery for agent loads: provisioning arithmetic (rung: judgement on R4 inputs)", "",
         "Generated by `scripts/power_delivery.py` from `inv27b_routing_and_power.json` and `inv32_load_release.json`. Arithmetic on those figures only; no simulation is run and nothing is measured on hardware. Read by the /power page.", "",
         "## Answer", "",
         "A supply sized for the average current is far too small, and one sized for the absolute peak is paid for in copper and capacitance the workload never uses. The design points below sit between the two: the limit current is a few times the average, and the peak the lab allows for a short time sits a further 30% above the limit.", "",
         "## Provisioning gap per design point (core rail, 0.75 V)", "",
         "| design | average A | limit A | peak A | limit over average | peak over average | peak over limit | excursion A (peak minus limit) | wake step A | staged wake us | staged release us | staging cost, % of a token |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in D["designs"]:
        L.append(f"| {d['name']} | {d['avg_a']} | {d['limit_a']} | {d['peak_a']} | {d['limit_over_avg']}x | {d['peak_over_avg']}x | {d['peak_over_limit']}x | {d['excursion_a']} | {d['wake_step_a']} | {d['staged_wake_us']} | {d['staged_release_us']} | {d['staging_cost_pct_of_token']} |")
    p = D["prefill"]
    L += ["", "## The workload's own largest steps (capacity-first chip, INV-32)", "",
          f"- End of prefill to decode: {p['end_of_prefill_a'][0]} to {p['end_of_prefill_a'][1]} A at the capacity count, against {p['tool_wait_release_a'][0]} to {p['tool_wait_release_a'][1]} A for the release at a tool wait: {p['end_of_prefill_over_tool_wait'][0]} to {p['end_of_prefill_over_tool_wait'][1]} times larger.",
          f"- An unstaged 12 V regulator takes {p['unstaged_release_a']} A of release and {p['unstaged_wake_a']} A of wake, so the end of prefill is {p['end_of_prefill_over_unstaged'][0]} to {p['end_of_prefill_over_unstaged'][1]} times what it takes.",
          f"- The wake into prefill after a wait is {p['wake_into_prefill_a'][0]} to {p['wake_into_prefill_a'][1]} A; the design envelope of INV-27b is {p['envelope_a']} A, which is a bound on the step, not a step the workload makes.", "",
          "## Layers of protection, slowest to fastest", "", "| layer | acts in | catches | limit |", "|---|---|---|---|"]
    for l in D["layers"]:
        L.append(f"| {l['layer']} | {l['acts_in']} | {l['catches']} | {l['limit']} |")
    L += ["", "Why more than one layer: energy and heat move over milliseconds to seconds, so a firmware cap is cheap and right, but it cannot see a microsecond event; a step faster than the regulator can slew has to be met by capacitance or by shaping the load upstream; and only a detector on the die acts in the nanoseconds in which the first droop forms. A fast layer alone throttles on harmless blips and cannot bound heat. Judgement, stated as practice for processors in public regulator design guides; not measured here.", "",
          "## One external paper, read directly", "",
          f"{D['paper']['title']}, {D['paper']['venue']}. URL: {D['paper']['url']}. Read on {D['paper']['read']} (the PDF's own text, not a search summary).", ""]
    L += [f"> {q}" for q in D["paper"]["quotes"]]
    L += ["", D["paper"]["scope"], f"A droop above 100 mV is {D['paper_droop_over_window']} times the lab's {D['window_mv']:.0f} mV window; the two are different chips, so this is a scale comparison, not a result.", ""]
    return "\n".join(L)


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(D))
    print("wrote", OUT_JSON, OUT_MD)


if __name__ == "__main__":
    main()
