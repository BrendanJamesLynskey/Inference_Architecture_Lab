# INV-37: host-CPU starvation in agent serving (RQ-28)

Rung R4 (the system-level simulator with an opt-in host-CPU resource; nothing measured on hardware). Post-processing of `inv37_raw.json`, written by `examples/host_cpu_starvation.py` in the simulator repository, by `scripts/inv37_host_cpu.py`. 6 Dec 2026.

**Expectation (written before the runs, `docs/investigation.md`):** Holds at the light end: per-token host work (masks, detokenisation) and per-call work (tokenising long prompts, prefix hashing) are small per call but scale with sessions; expected to bind only with structured output on small models at high concurrency, and when tools run on the same host. Contradicted if host work exceeds 10% of task time in most INV-25 cells at their capacity.

## Answer

- **Contradiction test.** With the host cores of a normal node (64 per 8 accelerators), host work on a task's critical path is at most 0.47% of task time and the core-seconds of host work per task are at most 0.83% of task time: 0 of 26 cells exceed 10% on the first reading and 0 on the second. The contradiction condition is not met.
- **Light end.** The serving work (tokenise, hash, schedule, detokenise, mask) is 0.24 to 7.5 core-seconds per task, at most 0.78 busy cores per accelerator in the busiest second (mean at most 0.52). The prompt costs 12 to 98 ms a call to tokenise and hash even on an idle host, which alone lowers the share of calls meeting the target by up to 4.5 points against INV-25's run and lengthens tasks by at most 1.8%.
- **Where it first binds (main variant).** All 26 cells keep INV-25's capacity from 16 host cores per 8 accelerators (2 per accelerator). By model: Llama-3-70B 4, Mixtral-8x7B 8, Llama-3-8B 16 cores per 8 accelerators at most; below that a small model's many short steps queue for the cores.
- **Structured output.** Masking every emitted token instead of the structured calls leaves the cores needed at 16 per 8 accelerators; masks are 18% of the host work, per-call tokenising and hashing 57% and per-step work 25%.
- **No overlap of host work with the device step.** No tested core count keeps all 26 cells at capacity (largest tested 16); cells that keep it at the largest count tested: 2 of 26.
- **Every unit cost four times larger.** No tested core count keeps all 26 cells at capacity (largest tested 64); cells that keep it at the largest count tested: 20 of 26.
- **Every token masked, no overlap and every cost four times larger.** No tested core count keeps all 26 cells at capacity (largest tested 64); cells that keep it at the largest count tested: 0 of 26.
- **Tool calls on the same host (one core for half of each wait, assumed).** No tested core count keeps all 26 cells at capacity (largest tested 256); cells that keep it at the largest count tested: 25 of 26.

## Method

Each run is INV-25's run (or INV-30's timed-preset run) at the capacity count of its cell (26 cells: Llama-3-70B, Llama-3-8B and Mixtral-8x7B on 8 x H100 and 8 x B200, six workloads; same seed, software stack and KV policy), repeated with the host model on. The host is a pool of cores shared by every engine of the node: 4, 8, 16, 32 or 64 cores per 8 accelerators (the simulated slice of two instances gets its share, between 1 and 32 cores). Four kinds of work queue for them: per call, the tokenising of the whole prompt and the hashing of its prefix blocks before the request can reach an engine; per step, the scheduler and the detokenising of each emitted token on one core; per step, a grammar mask for each constrained token over up to 16 cores; and, in the tools variant, each tool call on a core for half of its wait. With overlap the work for the next step is issued when a step starts and only what is still running at its end stalls the device; the first step after an idle gap waits in full. The latency target is unchanged (a run "meets" it at 90% of calls inside the first-token and per-token targets). Capacity is not re-searched: one run per cell, core count and variant, so a run that misses says capacity is lower, not by how much.

A run **keeps capacity** if its share of calls meeting the target falls by at most 1 point and its mean task time rises by at most 2% against the same cell's run with 64 cores per 8 accelerators (main variant), and the device waits for the host at most 1% of its time. The 64-core run itself differs from INV-25's by the unavoidable tokenising and hashing of each prompt (section 0). Cores needed is the smallest tested count from which every larger tested count keeps capacity.

## What the literature reports

| Subject | Reported | Source | Kind |
|---|---|---|---|
| vLLM V0, Llama 3 8B on one H100 | the HTTP API server took 33% of execution time, scheduling (including gathering the last step's results and preparing inputs) 29% and the GPU 38%; multi-step scheduling gave +28% throughput for Llama 70B on 4 H100 | vLLM project blog, 5 Sep 2024 | project claim |
| vLLM V1 | CPU overhead "becomes increasingly pronounced" as GPUs get faster, GPU execution of Llama-8B on an H100 can be about 5 ms a step; the API server, detokenisation and the scheduler loop run in separate processes; up to 1.7x throughput over V0 | vLLM project blog, 27 Jan 2025 | project claim |
| SGLang v0.4 | an unoptimised inference engine can spend as much as half of its time on CPU overhead; the zero-overhead scheduler overlaps CPU scheduling with GPU work for 1.1x throughput, most on small models and large tensor parallelism | LMSYS blog, 4 Dec 2024 | project claim |
| Multi-GPU serving, CPU allocation | GPUs are idle because CPUs fail to keep them busy; adding CPU resources reduces time to first token 1.47x to 7.11x across configurations; tokenisation slows under tight CPU limits | arXiv 2603.22774 (abstract) | paper, abstract only |
| Agentic tools on the host CPU | tool processing takes up to 88% of end-to-end latency (SWE-Agent bash and Python 25% to 65%); throughput saturates at batch 128 from core over-subscription on a 64-core and a 72-core host with one GPU each | arXiv 2511.00739 v3, sections 3.2 and 3.3 | paper |
| Grammar masks | XGrammar: under 40 µs per token for JSON Schema and JSON CFG, under 200 µs for XML and a Python DSL (Llama-3.1-8B, Ryzen 9 7950X), overlapped with GPU inference; llguidance: about 50 µs of single-core CPU time per token at a 128k vocabulary | arXiv 2411.15100 section 4.1; llguidance README | project claims |
| Tokenising | single-thread encode median 8 MB/s (Hugging Face tokenizers) and 27 MB/s (tiktoken) on an Apple M3 Max; decode 78 ns and 16.9 ns per token | tokbench | project benchmark, one machine |
| Prefix hashing | vLLM hashes each block of the prompt, SHA-256 by default since v0.11 and xxHash on request; the documentation gives no cost | vLLM prefix caching design | project documentation |

No source gives how many host cores per accelerator an agentic workload needs; the closest are the two CPU-allocation papers, whose configurations are not those of this study.

## Unit costs

| Work | Value used | Source or assumption | Kind |
|---|---|---|---|
| tokenise | 1.0 µs per prompt token | tokbench (Apple M3 Max, one thread): Hugging Face tokenizers 8 MB/s and tiktoken 27 MB/s encode, about 0.5 and 0.15 µs per token at an assumed 4 bytes per token; 1.0 µs is used, twice the slower library, for a server core and Python overhead | project benchmark, margin ASSUMED |
| prefix hash | 0.154 µs per prompt token | measured in this session: SHA-256 of a pickled (parent hash, 16 token ids) block, 2.47 µs per block, Python 3.12 on an Intel i7-3770 at 3.4 GHz (a 2012 CPU: a current core is faster); vLLM's default hash is SHA-256 | measured here |
| call base | 100 µs per call | request parsing, tool-call JSON, bookkeeping; no source | ASSUMPTION |
| scheduler step | 200 µs + 1 µs per sequence | INV-12's host-scheduler case (itself an assumption); no published per-step scheduler time was found | ASSUMPTION |
| detokenise and stream | 10 µs per emitted token | no published figure for the whole path found: tokbench's raw decode is 17 ns (tiktoken) to 78 ns (tokenizers) per token, and vLLM's blog says output processing (de-tokenising, string matching) is slow without giving a time; the 10 µs covers incremental decoding, stop-string matching and the streamed response | ASSUMPTION |
| grammar mask | 40 µs per constrained token | XGrammar: under 40 µs per token for JSON Schema and JSON CFG, under 200 µs for XML and a Python DSL (Llama-3.1 vocabulary, Ryzen 9 7950X); llguidance: about 50 µs of single-core CPU time per token at a 128k vocabulary; the masks of a step are computed over up to 16 threads | project claims |
| tool on the host | 1 core for 50% of each tool wait | a CPU-centric characterisation of agent tools finds tool processing 25% to 88% of end-to-end latency on its workloads, with throughput saturating at batch 128 from core over-subscription; the 50% is chosen inside that range | ASSUMPTION |

Every value is an input; the simulator does not calibrate them. The x4 variant uses 4.0 µs a prompt token, 40 µs a detokenised token, 160 µs a masked token and an 800 µs scheduler base; the tools variant gives each tool call one core for 50% of its wait. Sections 1 to 4 below show how far the answer moves when they move.


## 1. Does host work exceed 10% of task time? (the contradiction test)

Two readings of "host work": the host time that sits on a task's critical path (the stalls its calls and steps waited for a core, over its wall time), and the core-seconds of host work per task over its wall time.

| Variant | Cores per 8 accelerators | Cells | Critical-path share: median, max | Cells over 10% | Core-seconds per task over task time: median, max | Cells over 10% |
|---|---|---|---|---|---|---|
| main | 4 | 26 | 0.46%, 8.87% | 0 | 0.39%, 0.81% | 0 |
| main | 8 | 26 | 0.28%, 1.13% | 0 | 0.40%, 0.83% | 0 |
| main | 16 | 26 | 0.23%, 0.47% | 0 | 0.40%, 0.83% | 0 |
| main | 32 | 26 | 0.23%, 0.47% | 0 | 0.40%, 0.83% | 0 |
| main | 64 | 26 | 0.23%, 0.47% | 0 | 0.40%, 0.83% | 0 |
| allmask | 4 | 26 | 1.06%, 24.47% | 1 | 0.40%, 0.82% | 0 |
| allmask | 8 | 26 | 0.29%, 5.03% | 0 | 0.40%, 0.84% | 0 |
| allmask | 16 | 26 | 0.23%, 0.47% | 0 | 0.40%, 0.84% | 0 |
| tools | 8 | 26 | 55.84%, 92.36% | 21 | 5.48%, 25.88% | 5 |
| tools | 16 | 26 | 25.81%, 89.02% | 16 | 7.64%, 27.49% | 9 |
| tools | 32 | 26 | 3.25%, 82.60% | 10 | 9.62%, 28.29% | 13 |
| tools | 64 | 26 | 0.42%, 69.61% | 4 | 13.90%, 29.52% | 15 |
| tools | 128 | 7 | 3.57%, 46.45% | 1 | 21.95%, 30.43% | 7 |
| tools | 256 | 4 | 0.24%, 13.60% | 1 | 23.11%, 32.17% | 4 |
| sync | 8 | 26 | 1.59%, 10.52% | 1 | 0.39%, 0.82% | 0 |
| sync | 16 | 24 | 1.41%, 10.50% | 1 | 0.39%, 0.82% | 0 |
| x4 | 4 | 26 | 4.39%, 58.06% | 11 | 1.40%, 2.81% | 0 |
| x4 | 8 | 26 | 1.49%, 30.14% | 3 | 1.44%, 3.08% | 0 |
| x4 | 16 | 14 | 1.48%, 4.60% | 0 | 2.16%, 3.12% | 0 |
| x4 | 32 | 8 | 1.34%, 2.74% | 0 | 2.16%, 2.57% | 0 |
| x4 | 64 | 7 | 1.21%, 2.74% | 0 | 2.16%, 2.50% | 0 |
| stress | 8 | 26 | 7.76%, 56.73% | 10 | 1.39%, 2.96% | 0 |
| stress | 16 | 26 | 5.12%, 38.15% | 5 | 1.41%, 3.05% | 0 |
| stress | 32 | 26 | 5.08%, 31.30% | 4 | 1.42%, 3.05% | 0 |
| stress | 64 | 26 | 5.08%, 30.99% | 4 | 1.42%, 3.05% | 0 |

## 2. Where the host binds: cells that lose capacity

| Variant | Cores per 8 accelerators | Cells run | Keep capacity (of those run) | Cells that keep it at this count or fewer cores (of all) | Meet the 90% target (of those run) | Largest drop in calls meeting the target against the cell's 64-core run (points) | Task time up against the 64-core run: median, max | Device waits for host: median, max |
|---|---|---|---|---|---|---|---|---|
| main | 4 | 26 | 15 | 15 | 16 | 23.2 | 0.1%, 11.4% | 0.50%, 13.00% |
| main | 8 | 26 | 24 | 24 | 22 | 3.7 | 0.0%, 1.1% | 0.00%, 0.92% |
| main | 16 | 26 | 26 | 26 | 23 | 0.0 | 0.0%, 0.7% | 0.00%, 0.00% |
| main | 32 | 26 | 26 | 26 | 23 | 0.0 | 0.0%, 0.1% | 0.00%, 0.00% |
| main | 64 | 26 | 26 | 26 | 23 | 0.0 | 0.0%, 0.0% | 0.00%, 0.00% |
| allmask | 4 | 26 | 14 | 14 | 15 | 23.4 | 1.2%, 37.6% | 0.71%, 12.84% |
| allmask | 8 | 26 | 23 | 23 | 22 | 4.2 | 0.0%, 6.0% | 0.00%, 1.63% |
| allmask | 16 | 26 | 26 | 26 | 23 | 0.0 | 0.0%, 0.5% | 0.00%, 0.01% |
| tools | 8 | 26 | 2 | 2 | 2 | 93.9 | 148.3%, 2997.3% | 47.27%, 95.37% |
| tools | 16 | 26 | 6 | 6 | 7 | 91.4 | 41.0%, 1445.1% | 20.56%, 88.94% |
| tools | 32 | 26 | 12 | 12 | 11 | 86.5 | 3.7%, 670.2% | 1.93%, 79.60% |
| tools | 64 | 26 | 19 | 19 | 17 | 78.9 | 0.0%, 285.2% | 0.00%, 60.44% |
| tools | 128 | 7 | 3 | 22 | 3 | 73.0 | 5.7%, 100.1% | 3.15%, 33.92% |
| tools | 256 | 4 | 3 | 25 | 3 | 32.0 | 0.0%, 19.2% | 0.00%, 7.73% |
| sync | 8 | 26 | 2 | 2 | 8 | 20.8 | 1.5%, 12.6% | 1.65%, 7.65% |
| sync | 16 | 24 | 0 | 2 | 12 | 14.3 | 1.2%, 12.5% | 1.61%, 6.58% |
| x4 | 4 | 26 | 6 | 6 | 9 | 89.8 | 6.0%, 183.6% | 4.36%, 58.88% |
| x4 | 8 | 26 | 12 | 12 | 13 | 79.6 | 1.4%, 52.6% | 0.23%, 30.94% |
| x4 | 16 | 14 | 6 | 18 | 9 | 9.7 | 0.7%, 5.3% | 0.05%, 3.58% |
| x4 | 32 | 8 | 1 | 19 | 5 | 9.9 | 1.0%, 3.9% | 0.00%, 0.81% |
| x4 | 64 | 7 | 1 | 20 | 4 | 10.3 | 0.9%, 3.9% | 0.00%, 0.81% |
| stress | 8 | 26 | 0 | 0 | 3 | 83.4 | 9.6%, 153.4% | 7.25%, 41.22% |
| stress | 16 | 26 | 0 | 0 | 5 | 59.5 | 5.6%, 68.6% | 5.66%, 26.57% |
| stress | 32 | 26 | 0 | 0 | 4 | 54.1 | 5.4%, 50.0% | 5.57%, 20.88% |
| stress | 64 | 26 | 0 | 0 | 4 | 54.1 | 5.4%, 49.2% | 5.56%, 21.15% |

Cells that do not keep capacity, by variant and core count:

- main, 4 cores: 8b|b200|interactive, 8b|b200|public, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|subagent, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public
- main, 8 cores: 8b|b200|interactive, 8b|b200|timed-unattended
- allmask, 4 cores: 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|subagent, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public
- allmask, 8 cores: 8b|b200|interactive, 8b|b200|reasoning, 8b|b200|timed-unattended
- tools, 8 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|reasoning, 70b|b200|subagent, 70b|b200|timed-unattended, 70b|h100|public, 70b|h100|reasoning, 70b|h100|subagent, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public
- tools, 16 cores: 70b|b200|public, 70b|b200|reasoning, 70b|b200|subagent, 70b|b200|timed-unattended, 70b|h100|public, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|public
- tools, 32 cores: 70b|b200|public, 70b|b200|reasoning, 70b|b200|subagent, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|public, 8b|h100|subagent, 8b|h100|timed-unattended, mixtral|b200|public, mixtral|h100|public
- tools, 64 cores: 8b|b200|public, 8b|b200|subagent, 8b|b200|timed-unattended, 8b|h100|public, 8b|h100|subagent, mixtral|b200|public, mixtral|h100|public
- tools, 128 cores: 8b|b200|public, 8b|b200|subagent, 8b|h100|public, mixtral|b200|public
- tools, 256 cores: 8b|b200|public
- sync, 8 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|reasoning, 70b|b200|timed-unattended, 70b|h100|interactive, 70b|h100|public, 70b|h100|reasoning, 70b|h100|subagent, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public
- sync, 16 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|reasoning, 70b|b200|timed-unattended, 70b|h100|interactive, 70b|h100|public, 70b|h100|reasoning, 70b|h100|subagent, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public
- x4, 4 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|subagent, 70b|b200|timed-unattended, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public
- x4, 8 cores: 70b|b200|interactive, 70b|b200|timed-unattended, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|subagent, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public
- x4, 16 cores: 70b|b200|interactive, 70b|b200|timed-unattended, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|timed-interactive, 8b|h100|public, 8b|h100|timed-unattended
- x4, 32 cores: 70b|b200|interactive, 70b|b200|timed-unattended, 8b|b200|public, 8b|b200|reasoning, 8b|b200|timed-interactive, 8b|h100|public, 8b|h100|timed-unattended
- x4, 64 cores: 70b|b200|interactive, 70b|b200|timed-unattended, 8b|b200|reasoning, 8b|b200|timed-interactive, 8b|h100|public, 8b|h100|timed-unattended
- stress, 8 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|reasoning, 70b|b200|subagent, 70b|b200|timed-unattended, 70b|h100|interactive, 70b|h100|public, 70b|h100|reasoning, 70b|h100|subagent, 70b|h100|timed-unattended, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public
- stress, 16 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|reasoning, 70b|b200|subagent, 70b|b200|timed-unattended, 70b|h100|interactive, 70b|h100|public, 70b|h100|reasoning, 70b|h100|subagent, 70b|h100|timed-unattended, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public
- stress, 32 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|reasoning, 70b|b200|subagent, 70b|b200|timed-unattended, 70b|h100|interactive, 70b|h100|public, 70b|h100|reasoning, 70b|h100|subagent, 70b|h100|timed-unattended, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public
- stress, 64 cores: 70b|b200|interactive, 70b|b200|public, 70b|b200|reasoning, 70b|b200|subagent, 70b|b200|timed-unattended, 70b|h100|interactive, 70b|h100|public, 70b|h100|reasoning, 70b|h100|subagent, 70b|h100|timed-unattended, 8b|b200|interactive, 8b|b200|public, 8b|b200|reasoning, 8b|b200|subagent, 8b|b200|timed-interactive, 8b|b200|timed-unattended, 8b|h100|interactive, 8b|h100|public, 8b|h100|reasoning, 8b|h100|subagent, 8b|h100|timed-interactive, 8b|h100|timed-unattended, mixtral|b200|interactive, mixtral|b200|public, mixtral|h100|interactive, mixtral|h100|public

## 3. Cores needed per accelerator

| Variant | Cells | Needs no more than (cores per 8 accelerators) | Cells by cores needed | Cells that never keep capacity in the tested range |
|---|---|---|---|---|
| main | 26 | 16 | 4: 15, 8: 9, 16: 2, 32: 0, 64: 0 | 0 |
| allmask | 26 | 16 | 4: 14, 8: 9, 16: 3 | 0 |
| tools | 26 | 256 | 8: 2, 16: 4, 32: 6, 64: 7, 128: 3, 256: 3 | 1 |
| sync | 26 | 8 | 8: 2, 16: 0 | 24 |
| x4 | 26 | 64 | 4: 6, 8: 6, 16: 6, 32: 1, 64: 1 | 6 |
| stress | 26 | n/a | 8: 0, 16: 0, 32: 0, 64: 0 | 26 |

Cores needed by workload and model, main variant and the variants that raise the demand (cores per 8 accelerators; the largest over the two systems):

| Model | Workload | main | allmask | tools | sync | x4 | stress |
|---|---|---|---|---|---|---|---|
| Llama-3-70B | interactive (author, measured) | 4 | 4 | 16 | >16 | >64 | >64 |
| Llama-3-70B | public trajectories | 4 | 4 | 64 | >16 | 8 | >64 |
| Llama-3-70B | reasoning-heavy shape | 4 | 4 | 64 | >16 | 4 | >64 |
| Llama-3-70B | sub-agent (author, measured) | 4 | 4 | 64 | >16 | 8 | >64 |
| Llama-3-70B | timed public, unattended | 4 | 4 | 32 | >16 | >64 | >64 |
| Llama-3-8B | interactive (author, measured) | 16 | 16 | 64 | >16 | 32 | >64 |
| Llama-3-8B | public trajectories | 8 | 8 | >256 | >16 | >64 | >64 |
| Llama-3-8B | reasoning-heavy shape | 4 | 16 | 64 | >16 | >64 | >64 |
| Llama-3-8B | sub-agent (author, measured) | 8 | 8 | 256 | >16 | 16 | >64 |
| Llama-3-8B | timed public, interactive | 8 | 8 | 64 | >16 | >64 | >64 |
| Llama-3-8B | timed public, unattended | 16 | 16 | 128 | >16 | >64 | >64 |
| Mixtral-8x7B | interactive (author, measured) | 8 | 8 | 32 | >16 | 16 | >64 |
| Mixtral-8x7B | public trajectories | 8 | 8 | 256 | >16 | 16 | >64 |

## 4. The demand itself: busy host cores per accelerator at capacity

Busy cores in the steady window of the run with the most cores (so with no starvation), per accelerator: the mean, and the busiest second (p99 of the per-second busy cores).

| Variant | Model | Workload | Mean busy cores per accelerator (H100, B200) | Busiest second (H100, B200) | Core-seconds per task (H100, B200) | Share of host work: calls, steps, masks, tools (H100) |
|---|---|---|---|---|---|---|
| main | Llama-3-70B | interactive (author, measured) | 0.007, 0.022 | 0.027, 0.092 | 2.760, 1.980 | 51%, 33%, 16%, 0% |
| main | Llama-3-70B | public trajectories | 0.023, 0.066 | 0.031, 0.085 | 1.440, 1.420 | 58%, 20%, 22%, 0% |
| main | Llama-3-70B | reasoning-heavy shape | 0.016, 0.060 | 0.019, 0.079 | 0.290, 0.260 | 13%, 87%, 0%, 0% |
| main | Llama-3-70B | sub-agent (author, measured) | 0.008, 0.024 | 0.031, 0.066 | 5.250, 4.770 | 45%, 36%, 19%, 0% |
| main | Llama-3-70B | timed public, unattended | 0.011, 0.041 | 0.028, 0.076 | 7.480, 6.630 | 60%, 25%, 14%, 0% |
| main | Llama-3-8B | interactive (author, measured) | 0.045, 0.126 | 0.179, 0.302 | 2.410, 1.770 | 55%, 29%, 16%, 0% |
| main | Llama-3-8B | public trajectories | 0.203, 0.524 | 0.285, 0.779 | 1.370, 1.300 | 61%, 16%, 23%, 0% |
| main | Llama-3-8B | reasoning-heavy shape | 0.117, 0.292 | 0.169, 0.434 | 0.280, 0.240 | 13%, 87%, 0%, 0% |
| main | Llama-3-8B | sub-agent (author, measured) | 0.052, 0.119 | 0.139, 0.244 | 4.960, 4.470 | 48%, 32%, 20%, 0% |
| main | Llama-3-8B | timed public, interactive | 0.062, 0.168 | 0.112, 0.216 | 0.620, 0.690 | 32%, 44%, 24%, 0% |
| main | Llama-3-8B | timed public, unattended | 0.096, 0.218 | 0.190, 0.376 | 6.600, 6.360 | 66%, 18%, 16%, 0% |
| main | Mixtral-8x7B | interactive (author, measured) | 0.025, 0.069 | 0.089, 0.152 | 2.190, 1.790 | 55%, 28%, 17%, 0% |
| main | Mixtral-8x7B | public trajectories | 0.073, 0.194 | 0.089, 0.234 | 1.380, 1.360 | 60%, 17%, 23%, 0% |
| allmask | Llama-3-70B | interactive (author, measured) | 0.007, 0.023 | 0.027, 0.093 | 2.800, 2.010 | 50%, 33%, 17%, 0% |
| allmask | Llama-3-70B | public trajectories | 0.023, 0.068 | 0.031, 0.086 | 1.460, 1.440 | 57%, 20%, 23%, 0% |
| allmask | Llama-3-70B | reasoning-heavy shape | 0.065, 0.254 | 0.080, 0.346 | 0.850, 0.820 | 4%, 30%, 66%, 0% |
| allmask | Llama-3-70B | sub-agent (author, measured) | 0.008, 0.024 | 0.031, 0.066 | 5.250, 4.770 | 45%, 36%, 19%, 0% |
| allmask | Llama-3-70B | timed public, unattended | 0.011, 0.041 | 0.028, 0.076 | 7.490, 6.640 | 60%, 25%, 15%, 0% |
| allmask | Llama-3-8B | interactive (author, measured) | 0.045, 0.129 | 0.179, 0.306 | 2.450, 1.810 | 54%, 29%, 18%, 0% |
| allmask | Llama-3-8B | public trajectories | 0.207, 0.532 | 0.292, 0.820 | 1.390, 1.320 | 60%, 16%, 24%, 0% |
| allmask | Llama-3-8B | reasoning-heavy shape | 0.477, 1.238 | 0.696, 1.823 | 0.850, 0.810 | 4%, 29%, 67%, 0% |
| allmask | Llama-3-8B | sub-agent (author, measured) | 0.052, 0.119 | 0.139, 0.244 | 4.960, 4.470 | 48%, 32%, 20%, 0% |
| allmask | Llama-3-8B | timed public, interactive | 0.064, 0.173 | 0.113, 0.222 | 0.670, 0.730 | 30%, 41%, 29%, 0% |
| allmask | Llama-3-8B | timed public, unattended | 0.096, 0.218 | 0.190, 0.377 | 6.620, 6.370 | 66%, 18%, 16%, 0% |
| allmask | Mixtral-8x7B | interactive (author, measured) | 0.026, 0.070 | 0.089, 0.153 | 2.220, 1.820 | 54%, 28%, 18%, 0% |
| allmask | Mixtral-8x7B | public trajectories | 0.075, 0.198 | 0.090, 0.239 | 1.400, 1.380 | 59%, 17%, 24%, 0% |
| tools | Llama-3-70B | interactive (author, measured) | 0.056, 0.240 | n/a (long holds) | 27.350, 23.080 | 5%, 3%, 2%, 90% |
| tools | Llama-3-70B | public trajectories | 1.778, 5.331 | n/a (long holds) | 81.560, 81.640 | 1%, 0%, 0%, 98% |
| tools | Llama-3-70B | reasoning-heavy shape | 0.885, 3.643 | n/a (long holds) | 14.290, 14.750 | 0%, 2%, 0%, 98% |
| tools | Llama-3-70B | sub-agent (author, measured) | 0.696, 2.317 | n/a (long holds) | 408.570, 419.960 | 1%, 0%, 0%, 99% |
| tools | Llama-3-70B | timed public, unattended | 0.257, 1.083 | n/a (long holds) | 194.730, 206.910 | 2%, 1%, 1%, 96% |
| tools | Llama-3-8B | interactive (author, measured) | 0.518, 1.509 | n/a (long holds) | 26.050, 23.330 | 5%, 3%, 2%, 91% |
| tools | Llama-3-8B | public trajectories | 16.208, 29.393 | n/a (long holds) | 80.860, 81.210 | 1%, 0%, 0%, 98% |
| tools | Llama-3-8B | reasoning-heavy shape | 2.342, 6.455 | n/a (long holds) | 4.580, 4.530 | 1%, 5%, 0%, 94% |
| tools | Llama-3-8B | sub-agent (author, measured) | 5.101, 13.392 | n/a (long holds) | 420.150, 425.360 | 1%, 0%, 0%, 99% |
| tools | Llama-3-8B | timed public, interactive | 0.522, 0.898 | n/a (long holds) | 16.100, 18.430 | 1%, 2%, 1%, 96% |
| tools | Llama-3-8B | timed public, unattended | 2.513, 6.083 | n/a (long holds) | 205.430, 203.200 | 2%, 1%, 1%, 97% |
| tools | Mixtral-8x7B | interactive (author, measured) | 0.274, 0.828 | n/a (long holds) | 23.530, 20.550 | 5%, 3%, 2%, 91% |
| tools | Mixtral-8x7B | public trajectories | 6.014, 16.155 | n/a (long holds) | 81.130, 80.960 | 1%, 0%, 0%, 98% |

## Verdict on RQ-28: held in part

- **Light end: held.** At 64 cores per 8 accelerators host work is at most 0.47% of a task's time on its critical path and 0.83% as core-seconds; no cell of 26 reaches the 10% line, so the contradiction condition is not met.
- **Small models at high concurrency: held, but not through structured output.** 9 of the 12 Llama-3-8B cells lose capacity at 4 cores per 8 accelerators, against 0 of the 10 Llama-3-70B cells. Grammar masks are 18% of the host work and masking every token instead of the structured calls leaves the need unchanged (16 and 16 cores per 8 accelerators); per-call tokenising and hashing of the long prompts is 57%. The small model binds because its steps are short and its engines many.
- **Tools on the same host: held, and the largest effect.** With one core for half of each tool wait (assumed), cells need between 8 and 256 cores per 8 accelerators (1 to 32 per accelerator) and 1 of 26 still lose capacity at 256. The need follows the number of tool calls in flight, not the serving work.
- **Not predicted: host work that is not overlapped.** If each step waits for its scheduler, detokenise and mask work, 2 of 26 cells keep capacity at 16 cores per 8 accelerators and doubling the cores changes nothing, because the work is serial. Issuing the next step's host work while a step runs removes it.
- **Not predicted: per-call work is a latency floor.** Tokenising and hashing a prompt runs on one core before prefill (12 to 98 ms at the assumed costs); at four times the cost it cannot be sped up by cores and 6 of 26 cells still lose capacity at 64 cores per 8 accelerators.

## What a chip designer should take from it

- Put the host in the system specification: 16 cores per 8 accelerators (2 per accelerator) covers serving work for every workload and model tested; Llama-3-70B and Mixtral-8x7B need 4 and 8. Add the cores the tools use if they share the host, or give them their own.
- Let the host queue the next step while one runs (a submission queue at least two deep): that is what keeps host work off the device's critical path, and without it no core count helps.
- Masks and detokenisation on the accelerator would remove at most 18% of the host work (masks) and part of the per-step 25%; the larger part, tokenising and hashing, stays on the host. The host-starvation case for moving them is weak at these costs.
- Keep the host-link and core count in the same table as the memory choice: the host binds first on a small model with few cores, not on a large one.

## Limits

- Every unit cost is an input. Detokenise-and-stream (10 µs a token), the scheduler step (200 µs and 1 µs a sequence) and the tool core share (half of each wait, one core) are assumptions; the x4 and tools variants show the spread, not a bound.
- One run per cell, core count and variant, at INV-25's capacity count (which was found without a host model): a run that misses says capacity is lower there, not by how much. One seed.
- A step's host work is issued from the previous step's batch, so a change of batch between steps is approximated. Kernel-launch cost, tensor-parallel broadcast and NUMA effects are not modelled; the CPU-induced slowdowns reported for multi-GPU serving (arXiv 2603.22774) include them.
- Per-second busy cores for the tools variant are not shown: a tool holds its core for seconds, and the per-second counter credits a hold to the second it ends. The means are unaffected.
- The simulated slice has 2 to 8 accelerators and gets its share of the node's cores (as few as 1 core at 4 per 8 accelerators); the node is taken as that slice repeated.
