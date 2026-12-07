# INV-49 expectations (committed before any run, 7 Dec 2026)

Question: what link latency per all-reduce ring step should the lab assume, and which verdicts move when it is the evidenced value in place of 5 microseconds.

Candidate scale-up (NVLink-class, switched) values per ring step: low 0.17, middle 0.4, high 1.8 microseconds (middle 0.4 = 2.4 microsecond all-reduce on 4 chips, 4.8 on 7 chips, 5.6 on 8; high 1.8 = the 11 microsecond default NCCL ring on 4 chips; low = the 2.3 microsecond tuned best case on 8 chips). The same three numbers apply to the speed-first, hybrid, capacity-first and B200 designs, which all use the NVLink 5 preset.

- E1 (INV-47 line "speed-first alone is no faster"): flips at all three values. INV-47b put the crossover with B200 at 3.1 microseconds a step and the high value is below it; expect speed-first 70B at 450 to 650 tokens/s at middle and low, about 220 at high, against 127 to 157 for B200 and capacity-first.
- E2 (INV-40 coding corner, 70B, t=0, 2% tool share, seed 1): speed-first over capacity-first cost per task, 1.18x at 5 microseconds and 0.81x at 1; expect about 0.65x low, 0.70x middle, 0.95x high (inside the 28% noise at high, so no verdict at high; capacity-first no longer cheaper at middle and low).
- E3 (reasoning column, 70B t=1): stays 8x or more dearer at every value (the cost is sessions per chip, not latency). Verdict unchanged.
- E4 (8B): stays 2x to 5x dearer at every value. Verdict unchanged.
- E5 (hybrid, 70B coding 2%): at or below 0.75x of capacity-first at middle and low, near 0.9x at high; at 90% tool share one stack stays level or worse at middle (KV capacity, not latency, decides), unchanged.
- E6 (INV-47 knees, AGS-1I 70B): speed-first sessions at the knee grow from 229 toward 500 or more at middle; capacity-first and B200 move by under 10%.
- E7 (links_arithmetic): its 8 microsecond preset all-reduce becomes 2.4 to 5.6 microseconds, its 0.5 microsecond in-package figure stays within its range; the claim "all-reduce at most 5 microseconds" for speed-first stays reachable at middle for 7 chips (4.8).
