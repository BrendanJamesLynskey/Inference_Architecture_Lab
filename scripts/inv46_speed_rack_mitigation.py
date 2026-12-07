#!/usr/bin/env python3
"""INV-46 (INV-43 follow-up): what it costs a speed-first rack to bring its swing down to capacity-first's desynchronised level.

Stage 1 (committed before any run): the expectations below. Later stages add the analysis; the expectations text is kept unchanged.
"""
import os

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "investigation")
OUT_MD = os.path.join(RES, "inv46_speed_rack_mitigation.md")

EXPECTATIONS = [
    "E1. Staggering stage or tile phases across chips (a) will not change the 1 s swing: the swing of a pipelined instance is session load, which moves every stage at once, not the phase of each stage inside a token step. It only changes the kHz pulse sum, which INV-43 already put at 1.7% of mean when the stages are staggered. The per-chip pulse (141 to 332 A) is unchanged by rack-level staggering; only splitting one chip's tiles into n phase groups divides it by about n.",
    "E2. A per-instance energy store (b) is the cheapest way to bring 11.8% (70B) and 10.3% (8B) of provisioned power down to about 2.2% to 2.8%. Guess: 0.3 to 1.5 kJ per chip, tens of kJ to about 100 kJ per rack, tens to low hundreds of US dollars per rack, under 0.1% of a device-hour at the 2026 middle price.",
    "E3. A ramp-rate limit or power floor (c) costs far more energy than on the capacity-first chip (2.15% and 0.49%), because the speed-first chip sits near its 53 W idle most of the time and a floor lifts that idle. Guess: a floor high enough to cut the swing to 2.5% costs tens of percent extra energy; a ramp limit costs a few percent but adds latency (d) when sessions start.",
    "E4. No INV-40 cell changes winner at the 2026 and 2027 low and middle price points (the smallest ratio there is 1.07). The 5 coding cells at the 2026 high and 2027 high corners, where speed-first is cheaper by 1% to 20%, are the only ones that can flip, and only if the mitigation costs more than the margin; the store should not.",
]

if __name__ == "__main__":
    with open(OUT_MD, "w") as f:
        f.write("# INV-46: speed-first rack swing, staggered phases and the cost of each mitigation\n\n## Expectations (committed before any run)\n\n" + "\n\n".join(EXPECTATIONS) + "\n")
