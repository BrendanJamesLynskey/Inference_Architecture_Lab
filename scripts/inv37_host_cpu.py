#!/usr/bin/env python3
"""INV-37 (RQ-28): when does the host CPU, not the accelerator, limit an agent-serving node, and how many host cores per accelerator does an
agentic workload need? Post-processing only; no simulation is run here.

Reads `inv37_raw.json` (a copy of the simulator's `examples/host_cpu_starvation.json`, written by `examples/host_cpu_starvation.py --report`): for
every INV-25 cell with a capacity count, the INV-25 run (no host model) and the same run with the host-CPU resource on, at 4 to 64 host cores per
8 accelerators and in six variants (see `VARIANTS`). Writes `inv37_host_cpu.json` and `.md`.

    python3 scripts/inv37_host_cpu.py

Rung R4 (system-level simulation; nothing measured on hardware). The unit costs are inputs with a source or the word ASSUMPTION in `COSTS`;
none was calibrated. Every number in the write-up is computed here from the raw file.
"""
import json
import math
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
RAW = os.path.join(RES, "inv37_raw.json")
OUT_JSON = os.path.join(RES, "inv37_host_cpu.json")
OUT_MD = os.path.join(RES, "inv37_host_cpu.md")
SLO = 0.90                         # the share of calls that must meet the target (INV-19's bracketing probe)
OK_SLO_DROP = 0.01                 # a run "keeps capacity" if its share of calls meeting the target falls by at most this (1 point) ...
OK_TASK_UP = 0.02                  # ... and its mean task time rises by at most 2% ... (both against the cell's own run with the most host cores, main variant)
OK_STALL = 0.01                    # ... and the device waits for the host at most 1% of its time
CONTRADICT = 0.10                  # RQ-28: host work above 10% of task time
SIZE = {"70b": "Llama-3-70B", "8b": "Llama-3-8B", "mixtral": "Mixtral-8x7B"}
WL = {"interactive": "interactive (author, measured)", "subagent": "sub-agent (author, measured)", "timed-interactive": "timed public, interactive",
      "timed-unattended": "timed public, unattended", "public": "public trajectories", "reasoning": "reasoning-heavy shape"}
VARIANT_TEXT = {
    "main": "masks on the calls the trace marks as structured; work overlapped with the device step; tools on other machines",
    "allmask": "as main, with every emitted token under a grammar mask (worst case of structured output)",
    "tools": "as main, with each tool call occupying one core of the same host for half of its wait (ASSUMPTION)",
    "sync": "as main, without overlap: each engine step waits for its host work (vLLM V0 style)",
    "x4": "as main, with tokenise, detokenise, mask and scheduler base costs all four times larger",
    "stress": "every token masked, no overlap, all unit costs x4: the worst combination tested",
}
# Unit costs: value, source or assumption. Sources are in site/references.yaml and the write-up's literature table.
COSTS = [
    ("tokenise", "1.0 µs per prompt token", "tokbench (Apple M3 Max, one thread): Hugging Face tokenizers 8 MB/s and tiktoken 27 MB/s encode, about 0.5 and 0.15 µs per token at an assumed 4 bytes per token; 1.0 µs is used, twice the slower library, for a server core and Python overhead", "project benchmark, margin ASSUMED"),
    ("prefix hash", "0.154 µs per prompt token", "measured in this session: SHA-256 of a pickled (parent hash, 16 token ids) block, 2.47 µs per block, Python 3.12 on an Intel i7-3770 at 3.4 GHz (a 2012 CPU: a current core is faster); vLLM's default hash is SHA-256", "measured here"),
    ("call base", "100 µs per call", "request parsing, tool-call JSON, bookkeeping; no source", "ASSUMPTION"),
    ("scheduler step", "200 µs + 1 µs per sequence", "INV-12's host-scheduler case (itself an assumption); no published per-step scheduler time was found", "ASSUMPTION"),
    ("detokenise and stream", "10 µs per emitted token", "no published figure for the whole path found: tokbench's raw decode is 17 ns (tiktoken) to 78 ns (tokenizers) per token, and vLLM's blog says output processing (de-tokenising, string matching) is slow without giving a time; the 10 µs covers incremental decoding, stop-string matching and the streamed response", "ASSUMPTION"),
    ("grammar mask", "40 µs per constrained token", "XGrammar: under 40 µs per token for JSON Schema and JSON CFG, under 200 µs for XML and a Python DSL (Llama-3.1 vocabulary, Ryzen 9 7950X); llguidance: about 50 µs of single-core CPU time per token at a 128k vocabulary; the masks of a step are computed over up to 16 threads", "project claims"),
    ("tool on the host", "1 core for 50% of each tool wait", "a CPU-centric characterisation of agent tools finds tool processing 25% to 88% of end-to-end latency on its workloads, with throughput saturating at batch 128 from core over-subscription; the 50% is chosen inside that range", "ASSUMPTION"),
]

# Published reports of GPU idle time from CPU-side overhead (what the literature says; project and vendor claims are marked). Every figure is the source's own.
LIT = [
    ("vLLM V0, Llama 3 8B on one H100", "the HTTP API server took 33% of execution time, scheduling (including gathering the last step's results and preparing inputs) 29% and the GPU 38%; multi-step scheduling gave +28% throughput for Llama 70B on 4 H100", "vLLM project blog, 5 Sep 2024", "project claim", "vllmperf"),
    ("vLLM V1", "CPU overhead \"becomes increasingly pronounced\" as GPUs get faster, GPU execution of Llama-8B on an H100 can be about 5 ms a step; the API server, detokenisation and the scheduler loop run in separate processes; up to 1.7x throughput over V0", "vLLM project blog, 27 Jan 2025", "project claim", "vllmv1"),
    ("SGLang v0.4", "an unoptimised inference engine can spend as much as half of its time on CPU overhead; the zero-overhead scheduler overlaps CPU scheduling with GPU work for 1.1x throughput, most on small models and large tensor parallelism", "LMSYS blog, 4 Dec 2024", "project claim", "sglang04"),
    ("Multi-GPU serving, CPU allocation", "GPUs are idle because CPUs fail to keep them busy; adding CPU resources reduces time to first token 1.47x to 7.11x across configurations; tokenisation slows under tight CPU limits", "arXiv 2603.22774 (abstract)", "paper, abstract only", "cpuslow"),
    ("Agentic tools on the host CPU", "tool processing takes up to 88% of end-to-end latency (SWE-Agent bash and Python 25% to 65%); throughput saturates at batch 128 from core over-subscription on a 64-core and a 72-core host with one GPU each", "arXiv 2511.00739 v3, sections 3.2 and 3.3", "paper", "cpuagent"),
    ("Grammar masks", "XGrammar: under 40 µs per token for JSON Schema and JSON CFG, under 200 µs for XML and a Python DSL (Llama-3.1-8B, Ryzen 9 7950X), overlapped with GPU inference; llguidance: about 50 µs of single-core CPU time per token at a 128k vocabulary", "arXiv 2411.15100 section 4.1; llguidance README", "project claims", "xgrammar, llguidance"),
    ("Tokenising", "single-thread encode median 8 MB/s (Hugging Face tokenizers) and 27 MB/s (tiktoken) on an Apple M3 Max; decode 78 ns and 16.9 ns per token", "tokbench", "project benchmark, one machine", "tokbench"),
    ("Prefix hashing", "vLLM hashes each block of the prompt, SHA-256 by default since v0.11 and xxHash on request; the documentation gives no cost", "vLLM prefix caching design", "project documentation", "vllmprefix"),
]


def ld():
    return json.load(open(RAW))


def lat(r):
    return (r.get("inv25") or {}).get("task_s", {}).get("latency")


def gm(xs):
    xs = [x for x in xs if x and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def run_metrics(base, r):
    h = r["inv37"]
    busy = sum(h["busy_core_s"].values())
    L = lat(r)
    return dict(
        slo=r["slo_attainment"], slo_base=base["slo_attainment"], slo_drop=base["slo_attainment"] - r["slo_attainment"],
        meets=r["slo_attainment"] >= SLO, task_s=L, task_s_base=lat(base), task_up=L / lat(base) - 1 if L and lat(base) else None,
        stall_share=h["step_stall_share_of_device_time"], call_delay_ms=h["call_delay_mean_s"] * 1e3,
        host_cp_share=(h["task_host_s_critical_path"] / L) if h["task_host_s_critical_path"] is not None and L else None,
        work_s_per_task=busy / h["tasks"] if h["tasks"] else None, work_share=(busy / h["tasks"] / L) if h["tasks"] and L else None,
        util=h["core_utilisation"], cores=h["cores"], per_accel_mean=h["steady"]["per_node_mean"] / 8, per_accel_p99=h["steady"]["per_node_p99"] / 8,
        busy_split={k: v / busy for k, v in h["busy_core_s"].items()} if busy else {})


def keeps(m):
    """Against the cell's reference run (main variant, most cores): what starvation adds, apart from the unavoidable tokenising of a long prompt."""
    return m["ref_slo_drop"] <= OK_SLO_DROP + 1e-12 and m["ref_task_up"] <= OK_TASK_UP and m["stall_share"] <= OK_STALL


def build():
    D = ld()
    meta = D["meta"]
    cells = []
    for c in D["cells"]:
        base = c["base"]
        runs = {}
        for k, r in c["runs"].items():
            if r.get("inv37") and r.get("slo_attainment") is not None:
                v, n = k.split("|")
                runs.setdefault(v, {})[int(n)] = run_metrics(base, r)
        ref = runs["main"][max(runs["main"])] if runs.get("main") else None
        for v, byn in runs.items():
            for m in byn.values():
                m["ref_slo_drop"] = ref["slo"] - m["slo"] if ref else 0.0
                m["ref_task_up"] = m["task_s"] / ref["task_s"] - 1 if ref and ref["task_s"] and m["task_s"] else 0.0
        need = {}
        for v, byn in runs.items():
            ok = [n for n in sorted(byn) if keeps(byn[n])]
            tested = sorted(byn)
            # smallest tested core count from which every larger tested count also keeps capacity
            first = next((n for n in ok if all(m in ok for m in tested if m >= n)), None)
            need[v] = dict(cores_per_node=first, tested=tested, below=[n for n in tested if first is None or n < first])
        cells.append(dict(key=c["key"], size=c["size"], system=c["system"], workload=c["workload"], sessions=c["sessions"], runs=runs, need=need,
                          floor=dict(slo_drop=ref["slo_drop"], task_up=ref["task_up"], call_delay_ms=ref["call_delay_ms"]) if ref else None))
    R = dict(meta=meta, cells=cells, summary=summarise(cells, meta), costs=COSTS, literature=[list(x) for x in LIT])
    return R


def summarise(cells, meta):
    S = {"n_cells": len(cells), "by_variant": {}, "main_by_cores": {}, "demand": {}, "contradiction": {}}
    for v in VARIANT_TEXT:
        rows = [c for c in cells if v in c["runs"]]
        if not rows:
            continue
        counts = sorted({n for c in rows for n in c["runs"][v]})
        byn = {}
        for n in counts:
            ms = [c["runs"][v][n] for c in rows if n in c["runs"][v]]
            needs = [c["need"][v]["cores_per_node"] for c in rows]
            byn[n] = dict(cells=len(ms), keep=sum(1 for m in ms if keeps(m)), keep_all=sum(1 for x in needs if x is not None and x <= n), meets=sum(1 for m in ms if m["meets"]),
                          task_up_median=med([m["ref_task_up"] for m in ms]), task_up_max=max(m["ref_task_up"] for m in ms),
                          slo_drop_max=max(m["ref_slo_drop"] for m in ms), stall_max=max(m["stall_share"] for m in ms), stall_median=med([m["stall_share"] for m in ms]),
                          cp_share_median=med([m["host_cp_share"] for m in ms]), cp_share_max=max(m["host_cp_share"] for m in ms if m["host_cp_share"] is not None),
                          work_share_median=med([m["work_share"] for m in ms]), work_share_max=max(m["work_share"] for m in ms if m["work_share"] is not None),
                          over10_cp=sum(1 for m in ms if (m["host_cp_share"] or 0) > CONTRADICT), over10_work=sum(1 for m in ms if (m["work_share"] or 0) > CONTRADICT),
                          limited=[c["key"] for c in rows if n in c["runs"][v] and not keeps(c["runs"][v][n])])
        S["by_variant"][v] = byn
        need = [c["need"][v]["cores_per_node"] for c in rows]
        S.setdefault("need_by_variant", {})[v] = dict(cells=len(rows), none=sum(1 for x in need if x is None), max=max((x for x in need if x is not None), default=None),
                                                      median=med([x for x in need if x is not None]), by_cores={str(n): sum(1 for x in need if x == n) for n in counts})
    # demand: busy cores per accelerator (steady window) from the run with the most cores of each variant, by model and workload
    for v in ("main", "allmask", "tools"):
        d = {}
        for c in cells:
            if v not in c["runs"]:
                continue
            m = c["runs"][v][max(c["runs"][v])]
            d.setdefault((c["size"], c["workload"]), []).append((c["system"], m["per_accel_mean"], m["per_accel_p99"], m["work_s_per_task"], m["busy_split"]))
        S["demand"][v] = [dict(size=k[0], workload=k[1], systems={s: dict(mean=a, p99=b, work_s_per_task=w, split=sp) for s, a, b, w, sp in vs},
                               p99_max=max(b for _, _, b, _, _ in vs), mean_max=max(a for _, a, _, _, _ in vs)) for k, vs in sorted(d.items())]
    S["answer"] = answer(cells, S)
    return S


def smallest_all(byn, n):
    """Smallest tested core count at which all ``n`` cells keep capacity (a cell that keeps it at a smaller count is not run at a larger one), None if none."""
    return next((k for k in sorted(byn) if byn[k]["keep_all"] == n), None)


def answer(cells, S):
    """The figures the verdict and the site quote."""
    n = len(cells)
    A = {"n_cells": n, "all_keep_at": {v: smallest_all(byn, n) for v, byn in S["by_variant"].items()}}
    main64 = [c["runs"]["main"][64] for c in cells]
    A["main64"] = dict(cp_share_max=max(m["host_cp_share"] for m in main64), work_share_max=max(m["work_share"] for m in main64),
                       over10_cp=sum(1 for m in main64 if m["host_cp_share"] > CONTRADICT), over10_work=sum(1 for m in main64 if m["work_share"] > CONTRADICT),
                       per_accel_p99_max=max(m["per_accel_p99"] for m in main64), per_accel_mean_max=max(m["per_accel_mean"] for m in main64),
                       work_s_per_task_max=max(m["work_s_per_task"] for m in main64), work_s_per_task_min=min(m["work_s_per_task"] for m in main64))
    A["floor"] = dict(call_ms=[min(c["floor"]["call_delay_ms"] for c in cells), max(c["floor"]["call_delay_ms"] for c in cells)],
                      slo_drop_max=max(c["floor"]["slo_drop"] for c in cells), task_up_max=max(c["floor"]["task_up"] for c in cells))
    # busy-core split of the main variant at 64 cores, all cells (core-seconds weighted)
    tot = {}
    for m in main64:
        w = m["work_s_per_task"]
        for k, f in m["busy_split"].items():
            tot[k] = tot.get(k, 0.0) + f * w
    A["main_split"] = {k: v / sum(tot.values()) for k, v in tot.items()}
    A["need_by_size"] = {}
    for v in ("main", "allmask", "tools", "sync", "x4", "stress"):
        d = {}
        for size in ("70b", "8b", "mixtral"):
            xs = [c["need"][v]["cores_per_node"] if c["need"][v]["cores_per_node"] is not None else None for c in cells if c["size"] == size and v in c["need"]]
            if xs:
                d[size] = dict(cells=len(xs), none=sum(1 for x in xs if x is None), max=max((x for x in xs if x is not None), default=None),
                               tested_max=max(max(c["need"][v]["tested"]) for c in cells if c["size"] == size and v in c["need"]))
        A["need_by_size"][v] = d
    A["tools_demand_mean_max"] = max(c["runs"]["tools"][max(c["runs"]["tools"])]["per_accel_mean"] for c in cells if "tools" in c["runs"])
    return A


def pct(x, nd=1):
    return "n/a" if x is None else f"{x * 100:.{nd}f}%"


def fx(x, nd=3):
    return "n/a" if x is None else f"{x:.{nd}f}"


def answer_lines(S):
    A = S["answer"]
    n = A["n_cells"]
    m = A["main64"]
    ak = A["all_keep_at"]
    nb = A["need_by_size"]

    def per(x):
        return "n/a" if x is None else f"{x / 8:g}"
    L = [f"- **Contradiction test.** With the host cores of a normal node (64 per 8 accelerators), host work on a task's critical path is at most {pct(m['cp_share_max'], 2)} of task time and the core-seconds of host work per task are at most {pct(m['work_share_max'], 2)} of task time: {m['over10_cp']} of {n} cells exceed 10% on the first reading and {m['over10_work']} on the second. The contradiction condition is not met.",
         f"- **Light end.** The serving work (tokenise, hash, schedule, detokenise, mask) is {m['work_s_per_task_min']:.2f} to {m['work_s_per_task_max']:.1f} core-seconds per task, at most {m['per_accel_p99_max']:.2f} busy cores per accelerator in the busiest second (mean at most {m['per_accel_mean_max']:.2f}). The prompt costs {A['floor']['call_ms'][0]:.0f} to {A['floor']['call_ms'][1]:.0f} ms a call to tokenise and hash even on an idle host, which alone lowers the share of calls meeting the target by up to {A['floor']['slo_drop_max'] * 100:.1f} points against INV-25's run and lengthens tasks by at most {A['floor']['task_up_max'] * 100:.1f}%.",
         f"- **Where it first binds (main variant).** All {n} cells keep INV-25's capacity from {ak.get('main')} host cores per 8 accelerators ({per(ak.get('main'))} per accelerator). By model: Llama-3-70B {nb['main']['70b']['max']}, Mixtral-8x7B {nb['main']['mixtral']['max']}, Llama-3-8B {nb['main']['8b']['max']} cores per 8 accelerators at most; below that a small model's many short steps queue for the cores.",
         f"- **Structured output.** Masking every emitted token instead of the structured calls {'leaves' if ak.get('main') == ak.get('allmask') else 'changes'} the cores needed {'at' if ak.get('main') == ak.get('allmask') else 'from'} {ak.get('main')}{'' if ak.get('main') == ak.get('allmask') else ' to ' + str(ak.get('allmask'))} per 8 accelerators; masks are {A['main_split'].get('mask', 0) * 100:.0f}% of the host work, per-call tokenising and hashing {A['main_split'].get('call', 0) * 100:.0f}% and per-step work {A['main_split'].get('step', 0) * 100:.0f}%."]
    for v, txt in (("sync", "No overlap of host work with the device step"), ("x4", "Every unit cost four times larger"), ("stress", "Every token masked, no overlap and every cost four times larger"), ("tools", "Tool calls on the same host (one core for half of each wait, assumed)")):
        if v in ak:
            L.append(f"- **{txt}.** " + (f"All {n} cells keep capacity from {ak[v]} cores per 8 accelerators ({per(ak[v])} per accelerator)." if ak[v] else f"No tested core count keeps all {n} cells at capacity (largest tested {max(S['by_variant'][v])}); cells that keep it at the largest count tested: {S['by_variant'][v][max(S['by_variant'][v])]['keep_all']} of {n}."))
    return L


def verdict_lines(R):
    S = R["summary"]
    A = S["answer"]
    n = A["n_cells"]
    m, ak, nb, sp = A["main64"], A["all_keep_at"], A["need_by_size"], A["main_split"]
    tk = S["by_variant"]["tools"]
    big4 = [c["key"] for c in R["cells"] if c["size"] == "70b" and "main" in c["runs"] and 4 in c["runs"]["main"] and not keeps(c["runs"]["main"][4])]
    small4 = [c["key"] for c in R["cells"] if c["size"] == "8b" and "main" in c["runs"] and 4 in c["runs"]["main"] and not keeps(c["runs"]["main"][4])]
    top = lambda v: max(S["by_variant"][v], key=int)                                             # noqa: E731
    tools_need = [c["need"]["tools"]["cores_per_node"] for c in R["cells"] if "tools" in c["need"]]
    tools_lo, tools_hi = min(x for x in tools_need if x is not None), max(x for x in tools_need if x is not None)
    tools_never = sum(1 for x in tools_need if x is None)
    unmet = max(S["by_variant"]["x4"][top("x4")]["limited"], key=len) if S["by_variant"]["x4"][top("x4")]["limited"] else ""
    return [
        "## Verdict on RQ-28: held in part", "",
        f"- **Light end: held.** At 64 cores per 8 accelerators host work is at most {pct(m['cp_share_max'], 2)} of a task's time on its critical path and {pct(m['work_share_max'], 2)} as core-seconds; no cell of {n} reaches the 10% line, so the contradiction condition is not met.",
        f"- **Small models at high concurrency: held, but not through structured output.** {len(small4)} of the {sum(1 for c in R['cells'] if c['size'] == '8b')} Llama-3-8B cells lose capacity at 4 cores per 8 accelerators, against {len(big4)} of the {sum(1 for c in R['cells'] if c['size'] == '70b')} Llama-3-70B cells. Grammar masks are {sp.get('mask', 0) * 100:.0f}% of the host work and masking every token instead of the structured calls {'leaves the need unchanged' if ak.get('main') == ak.get('allmask') else 'changes the need'} ({ak.get('main')} and {ak.get('allmask')} cores per 8 accelerators); per-call tokenising and hashing of the long prompts is {sp.get('call', 0) * 100:.0f}%. The small model binds because its steps are short and its engines many.",
        f"- **Tools on the same host: held, and the largest effect.** With one core for half of each tool wait (assumed), cells need between {tools_lo} and {tools_hi} cores per 8 accelerators ({tools_lo / 8:g} to {tools_hi / 8:g} per accelerator) and {tools_never} of {n} still lose capacity at {top('tools')}. The need follows the number of tool calls in flight, not the serving work.",
        f"- **Not predicted: host work that is not overlapped.** If each step waits for its scheduler, detokenise and mask work, {S['by_variant']['sync'][top('sync')]['keep_all']} of {n} cells keep capacity at {top('sync')} cores per 8 accelerators and doubling the cores changes nothing, because the work is serial. Issuing the next step's host work while a step runs removes it.",
        f"- **Not predicted: per-call work is a latency floor.** Tokenising and hashing a prompt runs on one core before prefill ({A['floor']['call_ms'][0]:.0f} to {A['floor']['call_ms'][1]:.0f} ms at the assumed costs); at four times the cost it cannot be sped up by cores and "
        f"{n - S['by_variant']['x4'][top('x4')]['keep_all']} of {n} cells still lose capacity at {top('x4')} cores per 8 accelerators.",
        "", "## What a chip designer should take from it", "",
        f"- Put the host in the system specification: {ak.get('main')} cores per 8 accelerators ({ak.get('main', 0) / 8:g} per accelerator) covers serving work for every workload and model tested; Llama-3-70B and Mixtral-8x7B need {nb['main']['70b']['max']} and {nb['main']['mixtral']['max']}. Add the cores the tools use if they share the host, or give them their own.",
        "- Let the host queue the next step while one runs (a submission queue at least two deep): that is what keeps host work off the device's critical path, and without it no core count helps.",
        f"- Masks and detokenisation on the accelerator would remove at most {(sp.get('mask', 0) + 0) * 100:.0f}% of the host work (masks) and part of the per-step {sp.get('step', 0) * 100:.0f}%; the larger part, tokenising and hashing, stays on the host. The host-starvation case for moving them is weak at these costs.",
        "- Keep the host-link and core count in the same table as the memory choice: the host binds first on a small model with few cores, not on a large one.",
        "", "## Limits", "",
        "- Every unit cost is an input. Detokenise-and-stream (10 µs a token), the scheduler step (200 µs and 1 µs a sequence) and the tool core share (half of each wait, one core) are assumptions; the x4 and tools variants show the spread, not a bound.",
        "- One run per cell, core count and variant, at INV-25's capacity count (which was found without a host model): a run that misses says capacity is lower there, not by how much. One seed.",
        "- A step's host work is issued from the previous step's batch, so a change of batch between steps is approximated. Kernel-launch cost, tensor-parallel broadcast and NUMA effects are not modelled; the CPU-induced slowdowns reported for multi-GPU serving (arXiv 2603.22774) include them.",
        "- Per-second busy cores for the tools variant are not shown: a tool holds its core for seconds, and the per-second counter credits a hold to the second it ends. The means are unaffected.",
        "- The simulated slice has 2 to 8 accelerators and gets its share of the node's cores (as few as 1 core at 4 per 8 accelerators); the node is taken as that slice repeated.", ""]


def md(R):
    S, meta = R["summary"], R["meta"]
    L = ["# INV-37: host-CPU starvation in agent serving (RQ-28)", "",
         "Rung R4 (the system-level simulator with an opt-in host-CPU resource; nothing measured on hardware). Post-processing of `inv37_raw.json`, written by "
         "`examples/host_cpu_starvation.py` in the simulator repository, by `scripts/inv37_host_cpu.py`. 6 Dec 2026.", "",
         "**Expectation (written before the runs, `docs/investigation.md`):** Holds at the light end: per-token host work (masks, detokenisation) and per-call work "
         "(tokenising long prompts, prefix hashing) are small per call but scale with sessions; expected to bind only with structured output on small models at high "
         "concurrency, and when tools run on the same host. Contradicted if host work exceeds 10% of task time in most INV-25 cells at their capacity.", "",
         "## Answer", "", *answer_lines(S), "",
         "## Method", "",
         f"Each run is INV-25's run (or INV-30's timed-preset run) at the capacity count of its cell ({S['n_cells']} cells: Llama-3-70B, Llama-3-8B and Mixtral-8x7B on 8 x H100 and "
         "8 x B200, six workloads; same seed, software stack and KV policy), repeated with the host model on. The host is a pool of cores shared by every engine of the "
         "node: 4, 8, 16, 32 or 64 cores per 8 accelerators (the simulated slice of two instances gets its share, between 1 and 32 cores). Four kinds of work queue for them: "
         "per call, the tokenising of the whole prompt and the hashing of its prefix blocks before the request can reach an engine; per step, the scheduler and the "
         "detokenising of each emitted token on one core; per step, a grammar mask for each constrained token over up to 16 cores; and, in the tools variant, each tool "
         "call on a core for half of its wait. With overlap the work for the next step is issued when a step starts and only what is still running at its end stalls the "
         "device; the first step after an idle gap waits in full. The latency target is unchanged (a run \"meets\" it at 90% of calls inside the first-token and per-token "
         "targets). Capacity is not re-searched: one run per cell, core count and variant, so a run that misses says capacity is lower, not by how much.", "",
         "A run **keeps capacity** if its share of calls meeting the target falls by at most 1 point and its mean task time rises by at most 2% against the same cell's run "
         "with 64 cores per 8 accelerators (main variant), and the device waits for the host at most 1% of its time. The 64-core run itself differs from INV-25's by the "
         "unavoidable tokenising and hashing of each prompt (section 0). Cores needed is the smallest tested count from which every larger tested count keeps capacity.", "",
         "## What the literature reports", "", "| Subject | Reported | Source | Kind |", "|---|---|---|---|"]
    for a, b, c, d, _ in LIT:
        L.append(f"| {a} | {b} | {c} | {d} |")
    L += ["", "No source gives how many host cores per accelerator an agentic workload needs; the closest are the two CPU-allocation papers, whose configurations are not those of this study.", "",
          "## Unit costs", "", "| Work | Value used | Source or assumption | Kind |", "|---|---|---|---|"]
    for a, b, c, d in COSTS:
        L.append(f"| {a} | {b} | {c} | {d} |")
    L += ["", "Every value is an input; the simulator does not calibrate them. The x4 variant uses 4.0 µs a prompt token, 40 µs a detokenised token, 160 µs a masked token and an 800 µs scheduler base; the tools variant gives each tool call one core for 50% of its wait. Sections 1 to 4 below show how far the answer moves when they move.", ""]
    L += ["", "## 1. Does host work exceed 10% of task time? (the contradiction test)", "",
          "Two readings of \"host work\": the host time that sits on a task's critical path (the stalls its calls and steps waited for a core, over its wall time), and the core-seconds "
          "of host work per task over its wall time.", "",
          "| Variant | Cores per 8 accelerators | Cells | Critical-path share: median, max | Cells over 10% | Core-seconds per task over task time: median, max | Cells over 10% |", "|---|---|---|---|---|---|---|"]
    for v, byn in S["by_variant"].items():
        for n, b in byn.items():
            L.append(f"| {v} | {n} | {b['cells']} | {pct(b['cp_share_median'], 2)}, {pct(b['cp_share_max'], 2)} | {b['over10_cp']} | {pct(b['work_share_median'], 2)}, {pct(b['work_share_max'], 2)} | {b['over10_work']} |")
    L += ["", "## 2. Where the host binds: cells that lose capacity", "",
          "| Variant | Cores per 8 accelerators | Cells run | Keep capacity (of those run) | Cells that keep it at this count or fewer cores (of all) | Meet the 90% target (of those run) | Largest drop in calls meeting the target against the cell's 64-core run (points) | Task time up against the 64-core run: median, max | Device waits for host: median, max |", "|---|---|---|---|---|---|---|---|---|"]
    for v, byn in S["by_variant"].items():
        for n, b in byn.items():
            L.append(f"| {v} | {n} | {b['cells']} | {b['keep']} | {b['keep_all']} | {b['meets']} | {b['slo_drop_max'] * 100:.1f} | {pct(b['task_up_median'])}, {pct(b['task_up_max'])} | {pct(b['stall_median'], 2)}, {pct(b['stall_max'], 2)} |")
    L += ["", "Cells that do not keep capacity, by variant and core count:", ""]
    for v, byn in S["by_variant"].items():
        for n, b in byn.items():
            if b["limited"]:
                L.append(f"- {v}, {n} cores: " + ", ".join(k.replace("|park-host", "") for k in b["limited"]))
    L += ["", "## 3. Cores needed per accelerator", "", "| Variant | Cells | Needs no more than (cores per 8 accelerators) | Cells by cores needed | Cells that never keep capacity in the tested range |", "|---|---|---|---|---|"]
    for v, x in S["need_by_variant"].items():
        L.append(f"| {v} | {x['cells']} | {x['max'] if x['max'] is not None else 'n/a'} | " + ", ".join(f"{k}: {n}" for k, n in x["by_cores"].items()) + f" | {x['none']} |")
    L += ["", "Cores needed by workload and model, main variant and the variants that raise the demand (cores per 8 accelerators; the largest over the two systems):", "",
          "| Model | Workload | main | allmask | tools | sync | x4 | stress |", "|---|---|---|---|---|---|---|---|"]
    keyc = {}
    for c in R["cells"]:
        keyc.setdefault((c["size"], c["workload"]), []).append(c)
    for (size, wl), cs in sorted(keyc.items()):
        row = []
        for v in ("main", "allmask", "tools", "sync", "x4", "stress"):
            xs = [c["need"][v]["cores_per_node"] if v in c["need"] and c["need"][v]["cores_per_node"] is not None else (">%d" % max(c["need"][v]["tested"]) if v in c["need"] else None) for c in cs]
            xs = [x for x in xs if x is not None]
            if not xs:
                row.append("not run")
            elif any(isinstance(x, str) for x in xs):
                row.append(next(x for x in xs if isinstance(x, str)))
            else:
                row.append(f"{max(xs)}")
        L.append(f"| {SIZE[size]} | {WL[wl]} | " + " | ".join(row) + " |")
    L += ["", "## 4. The demand itself: busy host cores per accelerator at capacity", "",
          "Busy cores in the steady window of the run with the most cores (so with no starvation), per accelerator: the mean, and the busiest second (p99 of the per-second busy cores).", "",
          "| Variant | Model | Workload | Mean busy cores per accelerator (H100, B200) | Busiest second (H100, B200) | Core-seconds per task (H100, B200) | Share of host work: calls, steps, masks, tools (H100) |", "|---|---|---|---|---|---|---|"]
    for v, rows in S["demand"].items():
        for r in rows:
            s = r["systems"]
            hh, bb = s.get("h100"), s.get("b200")

            def two(f):
                return ", ".join(fx(f(x), 3) if x else "n/a" for x in (hh, bb))
            if v == "tools":
                two_p = lambda f: "n/a (long holds)"                      # noqa: E731
            else:
                two_p = two
            sp = hh["split"] if hh else bb["split"]
            L.append(f"| {v} | {SIZE[r['size']]} | {WL[r['workload']]} | {two(lambda x: x['mean'])} | {two_p(lambda x: x['p99'])} | {two(lambda x: x['work_s_per_task'] and round(x['work_s_per_task'], 2))} | "
                     + ", ".join(f"{sp.get(k, 0) * 100:.0f}%" for k in ("call", "step", "mask", "tool")) + " |")
    L += [""] + verdict_lines(R)
    return "\n".join(L)


def main():
    R = build()
    json.dump(R, open(OUT_JSON, "w"), indent=1, sort_keys=True, default=str)
    open(OUT_MD, "w").write(md(R))
    print(f"{R['summary']['n_cells']} cells -> {OUT_JSON}, {OUT_MD}")


if __name__ == "__main__":
    main()
