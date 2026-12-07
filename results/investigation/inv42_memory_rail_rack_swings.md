# INV-42: memory-rail releases and rack-level power swings (RQ-29, INV-32 follow-up)

Rung R4: the system-level simulator's step stream (INV-32's capacity-first chip, and new sub-agent runs) with a first-order power model on top; the rack is a sum of simulated instance traces placed at chosen start times; nothing is measured on hardware. Assumptions are numbered (M1 to M5 for the memory rails, R1 to R5 for the rack). Registered expectation (committed alone before any run): *Memory-rail steps are smaller than core-rail steps but more frequent; rack-level swings are damped by desynchronised sessions except when sub-agent fan-out aligns them. Contradicted if rack swings exceed 30% of rack power at a sub-agent fan-out of 8 or less.*

## Result

**RQ-29: held in part: the rack half held (desynchronised sessions damp the swing; alignment raises it) and its registered contradiction is met on the share of mean rack power and not met on the share of provisioned rack power; the memory-rail half contradicted (smaller at the end of prefill only, larger at a tool-wait release, not more frequent).** Memory rail: at the end of prefill it steps 40 to 64 W (median at the capacity count) against 111 to 114 W on the core rail, smaller in 8 of 8 cells; but at the decode-to-idle release at a tool wait the memory rail steps 70 to 83 W against 31 to 39 W on the core rail (larger in 7 of 7 cells with waits), because decode is what loads the memory and a wait removes it. Steps are not more frequent: memory steps of at least 5% of full scale come 0.07 to 0.56 times a second per chip, core steps 0.07 to 0.72, and the memory rail has fewer in 7 of 8 cells (both rails see the same transitions). Rack: with every instance desynchronised the largest 1 s swing is 8.58% of the mean rack power at 70B and 9.6% at 8B (2.22% and 2.34% of the 44.4 kW rack). A wave of 8 aligned sub-agent sessions on a loaded rack swings it by 43.7% of its mean power at 70B and 17.28% at 8B when spread one to an instance (9.12% and 3.92% of 44.4 kW), and by 9.72% and 10.12% when all 8 land on one instance. The registered limit of 30% at a fan-out of 8 or less: met on the share of mean rack power at 70B (43.7% with 8 sessions on 8 instances; 17.28% at 8B) and not met on the share of the provisioned 44.4 kW (9.12% at most). It is met because the loaded rack's mean power is low (about 11 kW of 44.4 kW at the board limit): the same swing in kilowatts is a smaller share of what the rack is provisioned for. The swing first passes 30% of mean rack power at 8 aligned sessions at 70B and 16 aligned sessions at 8B; of the provisioned rack power the largest swing in any tested wave is 17.1% at 70B and 6.6% at 8B. Every instance hit at once with 8 sessions each (184 sessions at 70B, 568 at 8B) swings the rack 23.8% and 25.8% of its 44.4 kW in 1 s; one session on every instance (23 at 70B, 71 at 8B) 23.8% and 25.8%.

## Runs

154 simulator runs were made; 44 are kept (18 steady runs: 70B and 8B, three arrival rates, three seeds; 26 fan-out bursts: k = 4 and 8 sessions per instance with five rotations of the preset's parent-task order each, k = 1 with three rotations, both instances of a run logged for k = 4 and 8). 110 were discarded: the first 100 bursts (seeds 1 to 10) were the same session draw ten times over, because the run's seed changes arrival times and not which tasks a burst takes, so a rack of copies stayed in lock-step for ever; rotating the task order made the draws distinct. A pair of sessions (k = 1 with n = 2) goes to one instance (prefix-aware routing), so k = 1 is run as a single session. The raw logs of the kept runs are `inv42_raw.json`; the logger is `Disaggregated_Inference_Sim/examples/rack_swings.py` (additive, read-only, defaults of the simulator untouched).

## 1. Memory-rail current per phase (cost model)

Memory-side power at full bandwidth of the capacity-first chip (4 HBM3e stacks, 4.8 TB/s, 33.6 pJ per byte, DRAM-side share 0.7): 113 W; standing power 28 W (M3); memory rail at 1.1 V (M1): standing 26 A, full-scale 128 A; the core rail's full-scale is its board-limit current, 426 A.

| model | phase | core rail A (0.75 V) | memory rail A (1.1 V) | of which IO rail A | step ms | bound |
|---|---|---|---|---|---|---|
| 70b | prefill, 907 new tokens | 279.9 | 35.5 | 3.9 | 105.73 | compute |
| 70b | prefill, 2,048-token chunk | 277.0 | 30.0 | 1.8 | 238.11 | compute |
| 70b | decode, 1 sequence | 120.8 | 104.6 | 31.6 | 13.14 | memory |
| 70b | decode, batch that fits | 138.6 | 106.0 | 32.1 | 22.81 | memory |
| 70b | mixed step, 2,048-token chunk + batch that fits | 279.2 | 33.5 | 3.1 | 240.2 | compute |
| 70b | idle, clocked | 69.3 | 25.7 | 0.0 | n/a | n/a |
| 70b | idle, tiles parked | 21.3 | 25.7 | 0.0 | n/a | n/a |
| 8b | prefill, 907 new tokens | 277.9 | 34.6 | 3.6 | 42.54 | compute |
| 8b | prefill, 2,048-token chunk | 276.1 | 29.7 | 1.6 | 95.43 | compute |
| 8b | decode, 1 sequence | 117.7 | 99.7 | 29.6 | 5.09 | memory |
| 8b | decode, batch that fits | 131.1 | 106.0 | 32.1 | 22.84 | memory |
| 8b | mixed step, 2,048-token chunk + batch that fits | 285.9 | 45.3 | 7.8 | 96.69 | compute |
| 8b | idle, clocked | 69.3 | 25.7 | 0.0 | n/a | n/a |
| 8b | idle, tiles parked | 21.3 | 25.7 | 0.0 | n/a | n/a |


LPDDR5X, 8 channels at full bandwidth (1.2288 TB/s, 49.2 W at 40 pJ per byte, INV-05): VDD2H (1.05 V) 21.1 A; VDD2L (0.90 V) 10.9 A; VDDQ (0.50 V) 34.4 A. rail power shares 45% / 20% / 35% are an assumption (no source); the point is the current: the 0.5 V IO rail carries more amps per watt than the 1.05 V rail.

## 2. Step sizes and rates per INV-32 cell (capacity-first chip)

A step is a transition between consecutive logged rows (and into and out of idle gaps), as in INV-32. Sizes are medians in watts so the two rails compare in one unit (core = amps x 0.75 V, memory = amps x 1.1 V); frequency counts transitions of at least 5% of the rail's own full-scale current, per second per chip (M5).

| cell | end of prefill, core W | end of prefill, memory W | decode to idle (wait), core W | decode to idle (wait), memory W | core steps >= 5% FS per s | memory steps >= 5% FS per s |
|---|---|---|---|---|---|---|
| measured 70b capacity capacity | 111 | 44 | 33 | 71 | 0.36 | 0.27 |
| measured 70b capacity light | 114 | 54 | 33 | 71 | 0.26 | 0.22 |
| measured 8b capacity capacity | 113 | 40 | 39 | 83 | 0.72 | 0.50 |
| measured 8b capacity light | 116 | 61 | 38 | 83 | 0.62 | 0.51 |
| tracelab 70b capacity capacity | 114 | 64 | n/a | n/a | 0.07 | 0.07 |
| tracelab 70b capacity light | 114 | 51 | 31 | 70 | 0.22 | 0.20 |
| tracelab 8b capacity capacity | 114 | 64 | 38 | 83 | 0.59 | 0.56 |
| tracelab 8b capacity light | 119 | 67 | 37 | 81 | 0.34 | 0.29 |


Sub-agent preset (steady runs, one seed, 70B and 8B; INV-42's own):

| run | end of prefill, core W | end of prefill, memory W | decode to idle, core W | decode to idle, memory W | core steps per s | memory steps per s |
|---|---|---|---|---|---|---|
| 70b|subagent steady (rate 0.1/s) | 113 | 50 | 33 | 71 | 0.22 | 0.18 |
| 8b|subagent steady (rate 0.1/s) | 116 | 65 | 39 | 83 | 0.38 | 0.32 |


## 3. Rack-level swings

A rack of 71 chips (23 instances of 3 chips at 70B; 71 of 1 chip at 8B). Swing is the largest max-minus-min over any 1 s of the 10 ms rack power (R5), shown two ways: as a share of the mean rack power of the 600 s window (what the power shelf is carrying at the time) and as a share of the rack's 44.4 kW board-limit power (what the rack is provisioned for); mean of 5 random placements. In an 'aligned' case M instances each start k sub-agent sessions at the same instant (R3) from idle; the other instances run desynchronised steady load of about 12 sessions each. F = k x M is the sessions one wave aligns.

Desynchronised reference (every instance steady, random offsets, sessions in progress as simulated):

| model | sessions in progress per instance | mean rack kW | 1 s swing, % of mean | 1 s swing, % of 44.4 kW | largest 0.1 s step, % of mean | 0.1 to 20 Hz rms, % of mean |
|---|---|---|---|---|---|---|
| 70b | 11.0 | 11.49 | 9.28 | 2.42 | 4.44 | 1.4 |
| 70b | 12.1 | 11.57 | 8.58 | 2.22 | 4.1 | 1.37 |
| 70b | 12.9 | 11.6 | 9.52 | 2.5 | 4.56 | 1.53 |
| 8b | 10.4 | 10.65 | 11.46 | 2.74 | 4.4 | 2.33 |
| 8b | 11.7 | 10.83 | 9.6 | 2.34 | 3.66 | 1.86 |
| 8b | 12.1 | 10.89 | 10.62 | 2.6 | 4.38 | 1.96 |


Fan-out table: the largest swing over the placements of F aligned sessions (k x M = F), other instances loaded; 'idle' column: the rack otherwise idle (its mean power is the idle floor plus the wave):

| model | F aligned sessions | worst placement for the share of mean | 1 s swing, % of mean | 1 s swing, % of 44.4 kW (worst placement) | rack otherwise idle: swing % of 44.4 kW |
|---|---|---|---|---|---|
| 70b | 1 | k=1, M=1 | 10.06 | 2.56 | 1.28 (mean 3.66 kW) |
| 70b | 2 | k=1, M=2 | 11.28 | 2.78 | 2.24 (mean 3.74 kW) |
| 70b | 4 | k=1, M=4 | 21.12 | 4.94 | 4.12 (mean 3.85 kW) |
| 70b | 8 | k=1, M=8 | 43.7 | 9.12 | 8.3 (mean 4.09 kW) |
| 70b | 16 | k=1, M=16 | 107.22 | 16.94 |  |
| 70b | 32 | k=4, M=8 | 37.32 | 8.98 |  |
| 70b | 64 | k=4, M=16 | 74.4 | 16.76 |  |
| 70b | 128 | k=8, M=16 | 67.6 | 17.1 |  |
| 8b | 1 | k=1, M=1 | 10.88 | 2.64 | 0.44 (mean 3.71 kW) |
| 8b | 2 | k=1, M=2 | 10.5 | 2.5 | 0.78 (mean 3.72 kW) |
| 8b | 4 | k=1, M=4 | 11.04 | 2.64 | 1.5 (mean 3.74 kW) |
| 8b | 8 | k=1, M=8 | 17.28 | 3.92 | 2.9 (mean 3.78 kW) |
| 8b | 16 | k=1, M=16 | 31.12 | 6.56 |  |
| 8b | 32 | k=4, M=8 | 17.12 | 4.06 |  |
| 8b | 64 | k=4, M=16 | 28.84 | 6.54 |  |
| 8b | 128 | k=8, M=16 | 27.84 | 6.6 |  |


Every instance hit at once (the worst case; M = all), by k:

| model | k per instance | instances hit | sessions aligned | mean rack kW | 1 s swing, % of mean | 1 s swing, % of 44.4 kW | of which: first minute, % of 44.4 kW | after two minutes, % of 44.4 kW | largest 0.1 s step, % of mean | 0.1 to 20 Hz rms, % of mean |
|---|---|---|---|---|---|---|---|---|---|---|
| 70b | 1 | 23 | 23 | 4.97 | 212.58 | 23.8 | 23.8 | 12.5 | 211.98 | 9.18 |
| 70b | 4 | 23 | 92 | 9.32 | 113.24 | 23.8 | 23.8 | 7.76 | 112.0 | 4.92 |
| 70b | 8 | 23 | 184 | 10.9 | 96.86 | 23.8 | 23.8 | 6.12 | 95.8 | 3.44 |
| 8b | 1 | 71 | 71 | 4.56 | 251.62 | 25.8 | 25.8 | 11.56 | 251.02 | 12.33 |
| 8b | 4 | 71 | 284 | 7.53 | 152.14 | 25.8 | 25.8 | 9.38 | 150.52 | 9.5 |
| 8b | 8 | 71 | 568 | 9.87 | 116.18 | 25.8 | 25.8 | 8.66 | 114.8 | 6.73 |


Swing in 1 s, % of mean rack power, by k (rows) and instances hit M (columns):

70b:

| k \ M | 1 | 2 | 3 | 4 | 6 | 8 | 11 | 16 | 23 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.06 | 11.28 | 17.76 | 21.12 | 31.94 | 43.7 | 63.48 | 107.22 | 212.58 |
| 4 | 9.58 | 12.06 | 15.7 | 19.3 | 27.76 | 37.32 | 50.32 | 74.4 | 113.24 |
| 8 | 9.72 | 11.58 | 15.16 | 19.26 | 26.12 | 34.48 | 47.86 | 67.6 | 96.86 |


8b:

| k \ M | 1 | 2 | 3 | 4 | 6 | 8 | 16 | 35 | 71 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.88 | 10.5 | 12.24 | 11.04 | 13.1 | 17.28 | 31.12 | 76.64 | 251.62 |
| 4 | 10.92 | 11.02 | 11.02 | 11.8 | 13.2 | 17.12 | 28.84 | 64.52 | 152.14 |
| 8 | 10.12 | 10.16 | 11.38 | 10.2 | 12.14 | 15.9 | 27.84 | 56.76 | 116.18 |


## 4. Published concerns and how this compares

| source | training or inference | what it says (as read) | link |
|---|---|---|---|
| Choukse et al., Power Stabilization for AI Training Datacenters, arXiv:2508.14318 (Microsoft, NVIDIA and others), 2025 | training | Synchronous training alternates compute and communication phases; swing amplitude grows with job size ('tens or hundreds of megawatts' at scale; 'tens of megawatts within a single datacenter'). Example critical range 0.1 to 20 Hz; observed AI-workload spectrum concentrated at 0.2 to 3 Hz; a utility spectral cap of 20% of total harmonic energy in the critical range; ramp limits in MW per second (no numbers given). GB200 power-floor smoothing: floor at most 90% of TDP, and 90% floor costs 10.5% total energy overhead in simulation; software smoothing 'down to under 5%' performance overhead; a 10 MW dynamic range on a 100 MW job (10%) cannot be met by GPU smoothing alone. | https://arxiv.org/abs/2508.14318 |
| Jensen et al., EasyRider: Mitigating Power Transients in Datacenter-Scale Training Workloads, arXiv:2604.15522, 2026 | training | GPU power can swing 'from peak to idle within milliseconds' in thousands of tightly synchronised GPUs; a rack-scale energy-storage architecture (10 kW, 400 V DC prototype) keeps rack power within grid requirements without changing training frameworks. The search summary gave a 50,000-GPU job swinging from about 35 MW to about 7 MW; that figure was not confirmed from the paper's text and is not used in any number here. | https://arxiv.org/abs/2604.15522 |
| NVIDIA, How New GB300 NVL72 Features Provide Steady Power for AI (developer blog), 2025 | training (Megatron LLM test), vendor-reported | Power shelves hold 65 joules per GPU of energy storage; peak grid demand 'reduced by 30%' (up to 30%) when training the Megatron LLM; power cap on ramp-up, a burner mode that holds floor power and tapers at a rate consistent with the grid; floor values, idle time and ramp rate configurable. The text gives no numbers for floors or ramp rates (they are in images) and no energy overhead. | https://developer.nvidia.com/blog/how-new-gb300-nvl72-features-provide-steady-power-for-ai |
| Li et al., The Unseen AI Disruptions for Power Grids: LLM-Induced Transients, arXiv:2409.11416, 2024 | training and inference (qualitative) | Training can move 'from cold start to peak load with over tens of Megawatts'; distribution-grid ramping is 'typically limited to few Megawatts' on a minute scale. Inference is described as the least power-intensive phase but with sharp, unpredictable swings from near-idle to intense computation, driven by user behaviour. | https://arxiv.org/abs/2409.11416 |
| Voltage Regulation in Distribution Systems with Data Center Loads, arXiv:2507.06416, 2025 | inference (measured, Llama 3.1 70B on 8 x A100) | Measured inference power on one node scaled to a site of about 280 kW peak; ramps of 10% to 20% dominate; sharp dips followed by large up-ramps 'sometimes within a second'; the scaled loads were assigned at random to buses (no correlation between sites modelled). | https://arxiv.org/abs/2507.06416 |
| Wilkins, Kazhamiaka, Rajagopal, From Servers to Sites: Compositional Power Trace Generation of LLM Inference for Infrastructure Planning, arXiv:2603.18383, 2026 | inference (model learnt from measured traces) | Inference power as workload-driven transitions between GPU states (prefill, decode, idle) plus configuration-specific power distributions; traces are aggregated from servers to rack, row and facility level; median absolute energy error below 5% for most configurations. The numbers on swings were in the paper body, not read. | https://arxiv.org/abs/2603.18383 |
| Micron LPDDR5X datasheets (Micron 315b/441b families) and Synopsys, What Designers Need to Know About HBM3 | memory rails | LPDDR5X: VDD2H 1.05 V typical (1.01 to 1.12 V), VDD2L 0.90 V typical (or equal to VDD2H), VDDQ 0.50 V typical (0.45 V option). HBM3: core voltage 1.1 V (HBM2E 1.2 V), IO signalling swing 400 mV (HBM2E 1.2 V); the VDDQ and VPP supply values were not found. | https://www.synopsys.com/designware-ip/technical-bulletin/hbm3-ip-dwtb.html |


Comparison with published concerns. The swings the papers cite come from training: a synchronous job whose every GPU computes and then communicates in step, so the whole job is one aligned instance (the 'every instance hit at once' case here, with a barrier that repeats every iteration). Their critical range is 0.1 to 20 Hz (arXiv:2508.14318: an example range, with the observed spectrum between 0.2 and 3 Hz) and the amounts are megawatts at 10,000 GPUs and more. Inference has no barrier across a fleet: the simulated desynchronised rack is the contrast. In the aligned case the first-minute swing is 23.8% (70B) and 25.8% (8B) of the 44.4 kW rack and after two minutes 6.12% and 8.66%; the later figure is an upper bound, because the ten simulated session draws are shared out over the instances and instances that share a draw stay in step, which independent real sessions would not. Measured inference papers (arXiv:2507.06416, arXiv:2409.11416) report ramps of 10% to 20% and spikes from near idle at one node, and the one that scales to a site assigns loads to buses at random. No published rack-level inference measurement was found; the rack here is simulated.

## 5. Mitigations and what they cost

Case: 70b, k = 8, all 23 instances aligned (baseline 1 s swing 97.8% of mean, 23.8% of 44.4 kW; 10.79 kW mean).

Firmware ramp-down limit (a burner holds the draw up and lets it fall at a set rate; ramp-up unrestricted):

| ramp-down limit, % of mean per s | 1 s swing, % | 1 s swing, % of 44.4 kW | extra energy, % |
|---|---|---|---|
| 50 | 97.4 | 23.8 | 0.37 |
| 20 | 96.9 | 23.8 | 0.95 |
| 10 | 96.1 | 23.8 | 1.78 |
| 5 | 94.7 | 23.8 | 3.21 |
| 2 | 91.9 | 23.8 | 6.35 |


Firmware power floor (held at a share of the last 10 s peak):

| floor, % of 10 s peak | 1 s swing, % | 1 s swing, % of 44.4 kW | extra energy, % |
|---|---|---|---|
| 50 | 97.8 | 23.8 | 0.0 |
| 70 | 97.7 | 23.8 | 0.04 |
| 90 | 94.5 | 23.8 | 3.46 |


Staggered starts (the aligned instances' starts spread uniformly over a window):

| spread s | 1 s swing, % | 1 s swing, % of 44.4 kW | added first-token wait, mean s (max s) |
|---|---|---|---|
| 0.0 | 97.6 | 23.8 | 0.0 (0.0) |
| 1.0 | 96.83 | 23.8 | 0.5 (1.0) |
| 5.0 | 30.7 | 7.57 | 2.5 (5.0) |
| 20.0 | 17.07 | 4.1 | 10.0 (20.0) |
| 60.0 | 15.87 | 3.77 | 30.0 (60.0) |


Cap on the rise of the rack's draw (power-cap ramp-up: the start step of the wave, spread over the time the cap needs):

| cap, % of 44.4 kW per s | ramp time of the start step s | added first-token wait, mean s |
|---|---|---|
| 20 | 1.2 | 0.6 |
| 10 | 2.4 | 1.2 |
| 5 | 4.8 | 2.4 |
| 2 | 11.9 | 6.0 |


Rack energy storage to hold the grid-side draw at a first-order low-pass of the rack's draw:

| low-pass time constant s | storage per chip J | times NVIDIA GB300 NVL72's 65 J per GPU |
|---|---|---|
| 1.0 | 157.0 | 2.4 |
| 5.0 | 778.0 | 12.0 |
| 10.0 | 1527.0 | 23.5 |
| 30.0 | 3503.0 | 53.9 |


Case: 8b, k = 8, all 71 instances aligned (baseline 1 s swing 116.4% of mean, 25.8% of 44.4 kW; 9.85 kW mean).

Firmware ramp-down limit (a burner holds the draw up and lets it fall at a set rate; ramp-up unrestricted):

| ramp-down limit, % of mean per s | 1 s swing, % | 1 s swing, % of 44.4 kW | extra energy, % |
|---|---|---|---|
| 50 | 115.7 | 25.8 | 0.6 |
| 20 | 114.6 | 25.8 | 1.52 |
| 10 | 113.1 | 25.8 | 2.91 |
| 5 | 110.6 | 25.8 | 5.23 |
| 2 | 105.8 | 25.8 | 9.94 |


Firmware power floor (held at a share of the last 10 s peak):

| floor, % of 10 s peak | 1 s swing, % | 1 s swing, % of 44.4 kW | extra energy, % |
|---|---|---|---|
| 50 | 116.4 | 25.8 | 0.0 |
| 70 | 115.9 | 25.8 | 0.41 |
| 90 | 109.0 | 25.8 | 6.78 |


Staggered starts (the aligned instances' starts spread uniformly over a window):

| spread s | 1 s swing, % | 1 s swing, % of 44.4 kW | added first-token wait, mean s (max s) |
|---|---|---|---|
| 0.0 | 115.57 | 25.8 | 0.0 (0.0) |
| 1.0 | 114.3 | 25.53 | 0.5 (1.0) |
| 5.0 | 33.47 | 7.4 | 2.5 (5.0) |
| 20.0 | 14.77 | 3.27 | 10.0 (20.0) |
| 60.0 | 13.57 | 2.97 | 30.0 (60.0) |


Cap on the rise of the rack's draw (power-cap ramp-up: the start step of the wave, spread over the time the cap needs):

| cap, % of 44.4 kW per s | ramp time of the start step s | added first-token wait, mean s |
|---|---|---|
| 20 | 1.3 | 0.6 |
| 10 | 2.6 | 1.3 |
| 5 | 5.2 | 2.6 |
| 2 | 12.9 | 6.4 |


Rack energy storage to hold the grid-side draw at a first-order low-pass of the rack's draw:

| low-pass time constant s | storage per chip J | times NVIDIA GB300 NVL72's 65 J per GPU |
|---|---|---|
| 1.0 | 164.0 | 2.5 |
| 5.0 | 787.0 | 12.1 |
| 10.0 | 1324.0 | 20.4 |
| 30.0 | 3459.0 | 53.2 |


Reading the tables (70B, all 23 instances aligned at k = 8, baseline 1 s swing 97.8% of mean): a ramp-down limit of 10% of mean power per second leaves 96.1% at 1.78% extra energy (a limit of 2% a second: 91.9% at 6.35%), and a power floor at 90% of the 10 s peak leaves 94.5% at 3.46% extra energy (published for GPUs: a 90% floor costs 10.5% total energy in simulation, arXiv:2508.14318). Neither limits the rise at the start of a wave: that needs a cap on the rise of the draw (a cap of 5% of the rack per second turns the start step into a 4.8 s ramp and adds a mean 2.4 s to the first token) or a start spread. Spreading the starts over 5 s leaves 30.7% at an added mean first-token wait of 2.5 s, and over 20 s leaves 17.07% at 10.0 s: against a 2 s first-token target (INV-13) a spread of more than a second or two is paid in first-token time. A rack store that holds the grid-side draw to a 10 s low-pass needs 1527 J per chip, 23.5 times the 65 J per GPU in NVIDIA's GB300 NVL72 power shelf (vendor-reported, a training load). The cheapest lever is not to align: waves come from an orchestrator that fans out sub-agents together, or a scheduler that admits a prefill batch to every instance at once; offsetting the fan-outs costs the wait shown.

## Assumptions (reply by number)

- **M1** Memory rails of the capacity-first chip: the DRAM-side share (1 - F = 0.7, INV-32 C2) of the simulator's 33.6 pJ per HBM3e byte, over one memory supply at 1.1 V (HBM3 core voltage: Synopsys HBM3 bulletin). The JEDEC HBM3 rail table (VDDC, VDDQ, VPP) was not read; a different VDDQ changes the IO-rail current in proportion (basis: simulator, Synopsys; if wrong: A 0.4 V IO supply would make the IO rail's current 2.75 times the figure shown)
- **M2** The IO supplies (VDDQ 1.1 V, with the transmit drivers on VDDQL 0.4 V; JESD238A) carry 40% of the memory-rail dynamic power; the DRAM core supply (VDDC 1.1 V) the other 60% (basis: judgement, no source; if wrong: Splits the same total differently; the memory-rail total and the rack figures do not change)
- **M3** Standing power of the DRAM (refresh, standby, PHY clocking) is 25% of the memory-rail power at full bandwidth, always on (the KV cache is held through tool waits, so the memory rail does not park); in a rack total it is carved out of the chip's idle power (it is not added) (basis: judgement, no source; if wrong: A standing share of 10% makes every memory-rail release larger by the same watts and the chip idle unchanged; 40% shrinks the memory rail's relative step)
- **M4** The memory rail follows bandwidth: its power in a step is the standing power plus the DRAM-side memory energy of the step over the chip's busy seconds; in gaps over 100 µs it is the standing power (basis: simulator, INV-32 C5; if wrong: A DRAM that power-downs between bursts would have a lower floor and larger steps)
- **M5** A step is counted when it is at least 5% of the rail's full-scale current (core: the board-limit current, 426 A; memory: standing plus full-bandwidth current), so both rails are counted against their own size (basis: judgement; if wrong: Another threshold moves both counts; the comparison at 2% and 10% is in the json)
- **R1** A rack is 71 four-stack chips (INV-27's 45 kW air rack: 44.4 kW at the board limit); instances of 3 chips at 70B (23 instances) and 1 chip at 8B (71 instances); the rack power is the chips' power only (host, fans, network and conversion losses are not added, which makes every percentage of rack power an upper figure) (basis: INV-27, INV-32; if wrong: Adding 20% of flat non-chip power lowers every rack swing by a sixth)
- **R2** One logged instance stands for every instance of the rack, and each takes a different seed's trace at a chosen start time: the traces are the simulator's own, the sum of them is built here (basis: simulator, judgement; if wrong: Instances of one rack that share a load balancer are correlated at the start of a fan-out as the aligned case builds in, and correlated by queue state at other times, which this does not model)
- **R3** Fan-out of k: an orchestrator starts k sub-agent sessions at the same instant and they land on one instance (affinity), so they prefill together; M instances of the rack are hit at the same instant by M such orchestrators. Desynchronised: the same sessions arrive by a Poisson process (steady runs), each instance placed at a random time offset (basis: judgement; if wrong: Spreading the k sessions over k instances gives k times the instances at one session each: the sum is similar (compare k = 1 with M = 8 against k = 8 with M = 1 in the json))
- **R4** Chip power is the idle power (52 W, INV-27b) plus the step's dynamic power from the simulator's own compute and memory energy over the step's busy seconds; between steps separated by more than 100 µs the chip is at clocked idle (52 W); tile parking is not applied at rack level (it would raise every swing by up to 36 W per chip: INV-32 C5) (basis: INV-32 C1, C5; if wrong: Parking tiles after 10 ms of idle widens the idle-to-busy swing and raises the swing share of rack power)
- **R5** Swing is the largest max-minus-min of the rack power over any 1 s window of the 10 ms series, shown over the mean rack power of the 600 s window and over the rack's 44.4 kW board-limit power; 'first minute' and 'after two minutes' restrict the windows by their start time (basis: judgement; if wrong: A 0.1 s window gives smaller swings, a 10 s window larger ones)

## Limits

- First-order and simulated: the rack is a sum of copies of one logged instance (R2); no rack was simulated, and nothing was measured on a board or a rack. Instances that share a load balancer correlate in ways this does not model.
- Capacity-first chip only (HBM, 3 chips per instance at 70B, 1 at 8B). The speed-first pipelined instance is step-averaged in the simulator (INV-32 C3) and is not in the rack model. LPDDR5X rails are analytic (full-bandwidth current), not simulated.
- Standing memory power, the IO-rail share and the memory rail voltage are assumptions (M1 to M3); the HBM3 VPP value and the HBM rail tolerances were not found (VDDC and VDDQ 1.1 V and VDDQL 0.4 V are cited from JESD238A in INV-43). Memory-rail current is a model value, not a measurement.
- Sub-agent sessions in the simulator last tens of minutes (the INV-03 class's tool waits); the rack window is 600 s. Seeds 1 to 3 per cell; rack placements are random draws (seed fixed).
- The rack percentages are of chip power only (R1), so they overstate the share of a whole rack that includes host, fans and network.
- Tile parking at rack level (R4) and the speed-first design are not run; both would raise the swings.
