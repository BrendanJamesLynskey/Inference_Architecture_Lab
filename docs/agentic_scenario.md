# The agentic scenario (AGS-1): a fixed workload, fixed rules and one reported metric (INV-28, 6 Dec 2026)

**Status.** Draft rules, written before any run (prediction committed first: `results/investigation/inv28_prediction_2026-12-06.json`). Rung R4 (system-level simulation); nothing here is measured on hardware.

## Why a scenario

Public inference benchmarks (MLPerf Inference, arXiv 1911.02549) fix a workload, a quality target and a latency rule, then report one figure: the Server scenario reports the highest Poisson arrival rate at which the latency bound holds at the 99th percentile. The bounds for language models are per request (TTFT and TPOT). An agent task is a chain of calls with tool waits between them, and a shared prefix reused across calls. AGS-1 keeps the MLPerf structure and changes the unit of account to the task. For comparison, MLPerf's published language-model bounds (inference rules, read 6 Dec 2026) are: Llama 3.1 8B 2,000 ms / 100 ms (conversational) and 500 ms / 30 ms (interactive); Llama 2 70B 2,000 ms / 200 ms and 450 ms / 40 ms; Llama 3.1 405B 6,000 ms / 175 ms and 4,500 ms / 80 ms (TTFT / TPOT). AGS-1's 2 s and 30 ms sit at the strict end of the conversational class for TPOT.

## Two scenarios, one metric each

| id | workload (simulator preset) | a simulated session is | per-call latency rule | task rule |
|---|---|---|---|---|
| AGS-1I (interactive) | TraceLab interactive turns, `agent-timed-public-interactive-first10` | one human turn, about 5 model calls | TTFT 2 s on every call except the first call of a session (10 s: a cold prefix), TPOT 30 ms; 90% of calls inside | the turn finishes (success) |
| AGS-1U (unattended) | TraceLab unattended sessions of 50 or more steps, `agent-timed-public-unattended` | a whole session, tens of calls | TTFT 2 s, TPOT 30 ms; 90% of calls inside | success, and the median task time under load at most 1.25 times the median at light load (the task deadline) |

Both workloads come from the independently timed presets of INV-24 (TraceLab tool-wait quantiles, token counts, prefix reuse). No mix is scored: the share of interactive sessions changes with the usage mix, and INV-24 covers that. Interactive turns and unattended sessions are two scenarios in the way MLPerf's Server and Offline are.

## Rules

1. **Quality gate.** A task counts only when every step completes (the simulator's success model: a step fails on rejection or when a request cannot be placed). Cost and energy are divided by successful tasks only.
2. **Load.** Sessions arrive in a burst (INV-19's probe): n sessions at 3 per second up to 40 sessions, in proportion above. The reported session count is the sessions in progress in the steady window.
3. **Search.** Start at 40 sessions; double while the rules hold (at most 2,560), halve while they fail (at least 4); then bisect on the integer count until the largest passing and the smallest failing count are within 10%. The score is taken at the largest passing count, a measured run (no extrapolation). A design with no passing count is "no-pass"; a design that passes at 2,560 is "unbracketed" and its figure is an upper bound on cost.
4. **Tool waits.** Wall time includes every tool wait. The cluster is held while a session waits, so its price is charged for the whole task time (Little's law: tasks per second is sessions in progress over mean task time), and idle power is charged for the whole task time. KV kept or parked during a wait is part of the design under test.
5. **Reported metric.** Cost per successful task, and energy per successful task, at the largest session count that meets rules 1 to 3. Constraints reported with it: sessions in progress, accelerators, the binding limit (INV-25's doubling test at the first failing count: memory capacity, memory bandwidth or compute), and the share of calls inside the latency rule.
6. **Secondary figures.** Output tokens per second per accelerator at that count, and tokens per second per user (median of per-call decode rates). The tokens-per-second-only ranking is by tokens per second per accelerator.
7. **Stack and models.** INV-06's software stack (prefix caching, adaptive tool-wait KV policy, chunked prefill, FP8 KV); BF16 weights unless a row says FP8; Llama-3-8B and Llama-3-70B shapes; seed 1.
8. **Price and energy.** The simulator's price rule (INV-08; H100 $3.00 and B200 $5.00 per device-hour; the other chips by relative cost), $0.08 per kWh, PUE 1.3. A single-box preset (GB10) is priced at an assumed $4,000 over three years of 8,760 hours ($0.152 per hour). All are assumptions and are marked in the results.
9. **Reproduction.** `python examples/agentic_scenario.py --wait` in `Disaggregated_Inference_Sim` (caches committed, so a repeat simulates nothing), then `python scripts/inv28_agentic_scenario.py` in this lab.

## Limits

One seed; the deadline factor 1.25 and the 10 s first call are assumptions; the 90% attainment test is the lab's, not MLPerf's 99%; bursts are transients (INV-19 limits apply); no GPU cell uses speculation.
