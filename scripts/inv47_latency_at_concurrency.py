#!/usr/bin/env python3
"""INV-47: latency at concurrency for each design point (per-user decode speed, time to first token, task completion time as sessions rise).

Stage 1 (committed before any run): the expectations below. Later stages add the analysis; the expectations text is kept unchanged.
"""
import os

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "investigation")
OUT_MD = os.path.join(RES, "inv47_latency_at_concurrency.md")

EXPECTATIONS = [
    "E1. Per-user decode speed at one session separates the designs by memory bandwidth per sequence, and the speed-first (SRAM weights) design is the fastest at both sizes: at 70B about 2x to 4x the tokens per second per user of the four-stack HBM3e chip, the B200 and the H100 (median TPOT 5 to 12 ms against 18 to 30 ms), the LPDDR5X appliance the slowest (above 30 ms at 70B). The speed-first lead shrinks as sessions rise, but less than the HBM designs' speed falls, because its pipeline keeps every stage busy.",
    "E2. Every design has a knee, and the order of the knees in absolute sessions is speed-first (hundreds of sessions: it is a 140 to 560 chip cluster) far above the single-instance designs (a few to a few tens). Normalised by the price of the cluster, the order changes: the most sessions inside the target per dollar is B200 at 70B and the four-stack chip at 8B (the order of INV-28's cost per task), and speed-first is not the cheapest per session on either model.",
    "E3. Time to first token fails before decode speed does for the four-stack chip and the H100 on interactive turns at 70B (prefill queueing behind long cached prefixes, as INV-24 found), so their knee there is a first-token knee, with TPOT still under 30 ms at the knee. On unattended sessions the binding rule for the HBM chips is the task deadline of 1.25 times the light-load median, not the per-call rule.",
    "E4. The LPDDR5X appliance has a knee of only a few sessions per instance at 70B (a bandwidth wall: TPOT above 30 ms already at one session in most seeds, so it may fail the per-call rule at every count) and holds a useful knee only at 8B, where its cost per task is still 4x to 10x the four-stack chip's.",
    "E5. Task completion time (p50) is flat to about 1.2x its one-session value up to the knee and rises steeply after it; on interactive turns a five-call task is dominated by tool waits, so task time moves little (under 30%) between one session and the knee, while per-user decode speed and first-token time move more.",
    "E6. Energy per task at the knee (per-device static and dynamic power, idle charged through waits): the speed-first and LPDDR5X designs sit above the HBM designs per task because static power over many chips is charged for every task, as in INV-28. Speed-first's best use is where a person waits (interactive turns at 70B), where its per-user speed is 1.3x or more of any HBM design at the knee.",
    "E7. Seed spread: three seeds change a knee by at most one step of the session grid (a factor of 2), and the latency at a fixed count by under 15% (coefficient of variation) away from the knee; near the knee a single count can pass at one seed and fail at another.",
]

if __name__ == "__main__":
    with open(OUT_MD, "w") as f:
        f.write("# INV-47: latency at concurrency for each design point\n\n## Expectations (committed before any run)\n\n" + "\n\n".join(EXPECTATIONS) + "\n")
