# INV-47b: why one session is not faster on the speed-first chip (decoder lane, 7 Dec 2026)

Rung R4 (system-level simulation; nothing measured on hardware). Simulator: `examples/inv47b_step_trace.py` (the terms, checked to add up to the step) and `examples/latency_at_concurrency.py` run with `INV47B_LINK_US=1` (the bursts); post-processing: `scripts/inv47b_step_trace.py`.

## Result

- **In the model, 88% of the speed-first chip's 10.9 ms per token at 70B is waiting, not work.** The weights are in SRAM, so the chip's own work (reading its share of the weights and the context, and the arithmetic) is 0.67 ms, against 6.4 ms on the capacity-first chip and 5.8 ms on a B200 node: 10x and 9x less. What fills the step is 9.6 ms of latency in the 160 all-reduces a token needs (two per layer, each across the 7 chips that share a layer), at 60 microseconds each, plus 0.5 ms of scheduler and launch time.
- **That all-reduce time is one assumed number, not the SRAM design.** The simulator charges a ring all-reduce `2 x (chips - 1) x link latency`, with the link's latency set at 5 microseconds a step (the NVLink 5 preset, labelled illustrative and not varied in INV-10 or INV-18). Across 7 chips that is 60 microseconds an all-reduce. A reported best-case measurement of an 8-byte all-reduce across eight NVLink GPUs is 2.3 to 3.0 microseconds in all, about 20 to 26 times less. The same assumption costs the B200 node 1.6 ms of its 7.9 ms and the capacity-first chip 3.2 of 10.1 ms, because they split a layer over 2 or 3 chips, not 7.
- **The answer flips at about 3.1 microseconds a step.** Below that the speed-first chip is faster for one user than the B200 node; above it, slower. At the 5 microsecond default INV-47 reported 92 against 127 tokens per second at 70B; at 1 microsecond a step (five times lower, and still about 4 times the per-step latency the reported measurement implies) it is 321 against 151 (B200) and 132 (capacity-first); at 8B 719 against 512 and 342.
- **Verdict: the INV-47 line "speed-first alone is no faster" is a result of that parameter, not a property of the design.** It is kept at the default and shown with its reason; the lab does not know the chip-to-chip latency of a chip that does not exist, and the sweep below says how much the answer depends on it. What the model supports without the parameter: the speed-first chip's own work per token is 10x less than the capacity-first chip's; whether that shows up for one user depends on how many all-reduces each token needs and how long each takes, so a design with fewer chips per layer, or a faster collective, keeps the gain.

## Where the time goes, one session alone (median step of INV-47's single-session run, ms)

| Size | Design | Chips (tp x pp) | Context | Chip's own work | All-reduce latency | All-reduce data | Stage hops | Scheduler and launch | Step | Run's median time per token | Tokens per second |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Llama-3-70B | capacity-first | 3 (3 x 1) | 27,544 | 6.425 | 3.200 | 0.004 | 0.000 | 0.500 | 10.129 | 10.129 | 98.7 |
| Llama-3-70B | speed-first | 112 (7 x 16) | 27,544 | 0.672 | 9.600 | 0.005 | 0.075 | 0.500 | 10.852 | 10.852 | 92.2 |
| Llama-3-70B | B200 | 2 (2 x 1) | 27,544 | 5.782 | 1.600 | 0.003 | 0.000 | 0.500 | 7.885 | 7.885 | 126.8 |
| Llama-3-8B | capacity-first | 1 (1 x 1) | 27,544 | 2.424 | 0.000 | 0.000 | 0.000 | 0.500 | 2.924 | 2.924 | 341.9 |
| Llama-3-8B | speed-first | 10 (5 x 2) | 27,544 | 0.376 | 2.560 | 0.001 | 0.005 | 0.500 | 3.442 | 3.442 | 290.5 |
| Llama-3-8B | B200 | 1 (1 x 1) | 27,544 | 1.455 | 0.000 | 0.000 | 0.000 | 0.500 | 1.955 | 1.955 | 511.6 |

The terms are the arithmetic of `CostModel._parallel` and `_parallel_overlap` (hardware.py) re-derived in the example and required to add up to the step (it raises otherwise); the run's median time per token equals the step to six places, so nothing else (queueing, host work, sampling) is on one session's path in this model. Context is the median context of the decode steps of the run: a long agent prompt, which is why the capacity-first and B200 designs read 5.8 to 6.4 ms of KV and weights a token.

## Each term against the lab's own parameters

- **Chip's own work, speed-first, 70B.** 70 GB of FP8 weights over 112 chips is 0.62 GB a chip. A stage's chips read their share in parallel at 40 TB/s x 0.8 each, 19.4 microseconds a stage, 16 stages in turn: 0.31 ms. The context (4.5 GB of KV at 27,544 tokens) is in the HBM tier at 1.2 TB/s a chip and is read alongside, so it adds 0.36 ms. Arithmetic: 211 GFLOP a token against 0.027 ms of compute: not a limit. The term matches the parameters.
- **Chip's own work, capacity-first and B200, 70B.** 70 GB of weights and 4.5 GB of KV over 3 chips at 4.8 TB/s x 0.8 (capacity-first) and 2 chips at 8.0 TB/s (B200): 6.4 and 5.8 ms, memory-bound. The term matches the parameters.
- **All-reduce latency.** 160 per token (two per layer, 5 layers a stage, 16 stages; the count does not depend on the split) x 60.0 microseconds = 9.60 ms. The count is standard for tensor parallelism (two per layer); the 60 microseconds each is the ring formula at 5 microseconds a step, **the term out of line with the reported measurement (2.3 to 3.0 microseconds in all for 8 GPUs)**. A ring is also not what a latency-bound collective of a few kilobytes uses on a purpose-built chip; the formula is kept because the simulator's other results use it.
- **Stage hops.** 15 x (activation bytes over the link + 5 microseconds) = 0.075 ms: small.
- **Scheduler and launch.** 0.5 ms a step is the simulator's default for a GPU engine (scheduler plus kernel launch). It is 5% of the speed-first step here and would be a larger share once the all-reduce is fixed; a chip with a hardware scheduler would have less. Not changed.
- **Sampling and host round trip.** Not in the step: the simulator charges no sampling time and, with the host-CPU model off (INV-37's opt-in), no host round trip; one session's time per token equals the step.
- **A floor from the lab's chip parameters.** With the roofline, hops and scheduler as simulated and the all-reduces at the reported latency, the speed-first chip's step is 1.73 to 1.61 ms, 579 to 619 tokens per second at 70B, 815 to 897 if the 0.5 ms scheduler term were also removed. This is a floor from the lab's own parameters and one reported measurement, not a validation of the model.

## One session alone against the link latency per step (tokens per second)

| Size | Design | 5 us | 2 us | 1 us | 0.5 us | 0.2 us |
|---|---|---|---|---|---|---|
| Llama-3-70B | capacity-first | 99 | 122 | 132 | 138 | 142 |
| Llama-3-70B | speed-first | 92 | 198 | 321 | 466 | 639 |
| Llama-3-70B | B200 | 127 | 144 | 151 | 155 | 157 |
| Llama-3-8B | capacity-first | 342 | 342 | 342 | 342 | 342 |
| Llama-3-8B | speed-first | 291 | 525 | 719 | 882 | 1021 |
| Llama-3-8B | B200 | 512 | 512 | 512 | 512 | 512 |

Only the latency of the scale-up link changes (bandwidth, every other term and the chip counts are as in INV-47). The B200 and capacity-first columns move less because they split a layer over 2 or 3 chips. The speed-first chip passes the B200 node at 3.1 microseconds a step at 70B and 2.1 at 8B, and the capacity-first chip at 4.4 and 4.0.

## INV-47's bursts with the link at 1 microsecond a step (speed-first, capacity-first, B200; the H100 and LPDDR5X designs are not on this link and are not re-run)

`latency_at_concurrency.py` with `INV47B_LINK_US=1`: the same jobs as INV-47 for the three designs on the NVLink 5 preset, FP8 weights, the same knee rule, with the link latency per step 1 microsecond in place of 5. The default run is INV-47's, unchanged; both are shown.

| Cell | Design | Link per step | Seeds | Alone, tokens per second | Sessions at the knee | Chips | Sessions per dollar-hour | Sessions per kW | Cost per task | Tokens per second at 128 offered | First token at 128 (s, 90th percentile) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Llama-3-70B, AGS-1I | capacity-first | 5 us | 3 | 99 | 36 | 6 | 2.82 | 41.9 | $0.0122 | 29 | 2.60 |
| Llama-3-70B, AGS-1I | capacity-first | 1 us | 3 | 132 | 37 | 6 | 2.91 | 41.6 | $0.0108 | 32 | 2.77 |
| Llama-3-70B, AGS-1I | speed-first | 5 us | 3 | 92 | 229 | 224 | 0.65 | 18.2 | $0.0770 | 55 | 0.28 |
| Llama-3-70B, AGS-1I | speed-first | 1 us | 3 | 321 | 496 | 224 | 1.41 | 36.5 | $0.0214 | 208 | 0.09 |
| Llama-3-70B, AGS-1I | B200 | 5 us | 3 | 127 | 62 | 4 | 3.08 | 46.6 | $0.0137 | 34 | 1.53 |
| Llama-3-70B, AGS-1I | B200 | 1 us | 3 | 151 | 64 | 4 | 3.20 | 45.8 | $0.0130 | 35 | 1.64 |
| Llama-3-70B, AGS-1U | capacity-first | 5 us | 3 | 100 | 32 | 6 | 2.50 | 38.0 | $0.0916 | 7 | 224.32 |
| Llama-3-70B, AGS-1U | capacity-first | 1 us | 3 | 135 | 26 | 6 | 2.06 | 29.3 | $0.0967 | 7 | 220.64 |
| Llama-3-70B, AGS-1U | speed-first | 5 us | 3 | 94 | 80 | 224 | 0.23 | 6.3 | $0.9959 | 57 | 0.07 |
| Llama-3-70B, AGS-1U | speed-first | 1 us | 3 | 351 | 224 | 224 | 0.64 | 15.6 | $0.2564 | 214 | 0.02 |
| Llama-3-70B, AGS-1U | B200 | 5 us | 3 | 129 | 25 | 4 | 1.24 | 18.8 | $0.1698 | 24 | 16.22 |
| Llama-3-70B, AGS-1U | B200 | 1 us | 3 | 155 | 24 | 4 | 1.22 | 17.7 | $0.1641 | 25 | 13.82 |
| Llama-3-8B, AGS-1I | capacity-first | 5 us | 3 | 342 | 93 | 2 | 21.90 | 351.9 | $0.0020 | 40 | 0.88 |
| Llama-3-8B, AGS-1I | capacity-first | 1 us | 3 | 342 | 93 | 2 | 21.90 | 351.9 | $0.0020 | 40 | 0.88 |
| Llama-3-8B, AGS-1I | speed-first | 5 us | 3 | 291 | 251 | 20 | 8.01 | 201.3 | $0.0055 | 78 | 0.13 |
| Llama-3-8B, AGS-1I | speed-first | 1 us | 3 | 719 | 277 | 20 | 8.83 | 216.4 | $0.0046 | 121 | 0.09 |
| Llama-3-8B, AGS-1I | B200 | 5 us | 3 | 512 | 169 | 2 | 16.89 | 311.0 | $0.0025 | 62 | 0.38 |
| Llama-3-8B, AGS-1I | B200 | 1 us | 3 | 512 | 169 | 2 | 16.89 | 311.0 | $0.0025 | 62 | 0.38 |
| Llama-3-8B, AGS-1U | capacity-first | 5 us | 3 | 365 | 29 | 2 | 6.75 | 109.4 | $0.0235 | 16 | 87.63 |
| Llama-3-8B, AGS-1U | capacity-first | 1 us | 3 | 365 | 29 | 2 | 6.75 | 109.4 | $0.0235 | 16 | 87.63 |
| Llama-3-8B, AGS-1U | speed-first | 5 us | 3 | 304 | 37 | 20 | 1.17 | 31.0 | $0.1374 | 68 | 0.04 |
| Llama-3-8B, AGS-1U | speed-first | 1 us | 3 | 805 | 53 | 20 | 1.68 | 42.5 | $0.0816 | 109 | 0.03 |
| Llama-3-8B, AGS-1U | B200 | 5 us | 3 | 542 | 30 | 2 | 2.95 | 55.1 | $0.0507 | 35 | 0.61 |
| Llama-3-8B, AGS-1U | B200 | 1 us | 3 | 542 | 30 | 2 | 2.95 | 55.1 | $0.0507 | 35 | 0.61 |

Seeds is the number of seeds that finished for the cell (three for every row). Sessions at the knee are the measured sessions in flight (the average over the window at the peak), which understates the burst for a design that finishes turns quickly, so the tokens per second and first token at the same 128 offered turns are the cleaner comparison of speed under load.

**Reading the bursts.** With the link at 1 microsecond a step: (1) one session alone is fastest on speed-first in all four cells (70B: 321 against 151 on B200 and 132 on capacity-first); (2) at 128 offered interactive turns at 70B speed-first gives 208 tokens per second and a 0.09 s first token, against 55 and 0.28 s at the default; (3) its cost per successful task falls from 2.8x to 10.9x the cheapest design's to 2.0x to 3.5x, and its sessions per dollar-hour at 70B interactive turns from 0.65 to 1.41; (4) capacity-first is still the cheapest per task in 4 of 4 cells and holds the most sessions per dollar-hour in 3 of 4 (B200 at 70B interactive turns, as before), so INV-47's cost conclusions stand and its per-user-speed conclusion does not.

## Limits

- The 1 microsecond figure is a choice inside the range the sweep covers, not a measurement of any chip; the reported measurement implies about 0.2 microseconds a step for eight chips, and the sweep's last column is that case.
- A ring all-reduce is kept in the model; a one-shot or tree collective changes the count of steps (a few, not 12) and would lower the term further. The pipeline's hop latency is also left at 5 microseconds (its term is 0.08 ms).
- The 0.5 ms scheduler and launch term is the simulator's GPU default; it is untouched and is the next-largest term once the all-reduce is reduced.
- The cluster shape (7 chips a layer, 16 stages) is INV-08's rule for the fewest chips that hold the weights, not a latency optimum; a shape chosen for one user's speed would use fewer chips a layer. Not searched here.
- The reported measurement is a best case with tuned settings on GPUs, for a payload of 8 bytes; activations here are 16 KB a token at 70B, which adds a little. Rung R4: nothing here is measured on a chip.
- The simulator's default is unchanged, so INV-10, INV-18, INV-21 and every earlier result that used 5 microseconds a step stands as run; those with many chips a layer (the speed-first chip) are the ones that move if it is lowered.
