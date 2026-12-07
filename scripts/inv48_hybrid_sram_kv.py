#!/usr/bin/env python3
"""INV-48 (RQ-31): a hybrid design point, SRAM-resident weights with a DRAM tier for the KV, on the capacity-first against speed-first map.

Stage 1 (committed before any run): the expectations below. Later stages add the analysis; the expectations text is kept unchanged.
"""
import os

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "investigation")
OUT_MD = os.path.join(RES, "inv48_hybrid_sram_kv.md")

EXPECTATIONS = [
    "E1. The hybrid is not a fifth design point on the simulator's own terms: the lab's speed-first chip (INV-08 placement `sram+hbm-kv`, 1 GiB SRAM per chip, one 24 GB HBM3e stack) already holds the weights in SRAM over N chips and the KV in the attached HBM, and attention already reads the KV from that tier. What differs is the sizing: INV-08's capacity rule counts the embedding table and the LM head in the heaviest stage, which sets 280 chips for Llama-3-70B (BF16 weights), against about 160 if the weights are sized by SRAM capacity with the embedding table in the DRAM tier. The new things to measure are that chip count and the KV tier itself (an LPDDR5X pool, one, two and four HBM stacks per chip).",
    "E2. Cost per successful task, 70B at the 2026 middle price: the hybrid with one HBM stack lands within 15% of the lab's speed-first in every cell, because at long context the cost is set by KV bandwidth per dollar, which scales with chip count, so fewer chips hold proportionally fewer sessions. It does not win any reasoning cell (t = 1) or any 8B cell against capacity-first (the gap there is 3x to 40x; no sizing change closes it). In the two coding corners (t = 0, 2% and 90% tool share), where speed-first is 1.15x and 1.17x capacity-first, the hybrid ends between 0.85x and 1.25x: inside the 28% seed noise of INV-19, not a clean win.",
    "E3. The LPDDR5X variant (64 GB, 0.6 TB/s per chip) is 1.0x to 1.6x dearer per task than the HBM variant at 70B and loses every 70B cell to capacity-first (halved KV bandwidth, a cheaper chip does not pay back). On 8B the LPDDR variant is within 25% of the HBM variant.",
    "E4. Speed: the hybrid keeps at least 80% of speed-first's per-user tokens per second at light load (same SRAM weight reads, same KV tier, fewer stages), and its time to first token is no worse than speed-first's. Sessions in flight at the target are about the chip count's share of speed-first's (160 over 280 at 70B).",
    "E5. To win the 70B coding corner outside the noise (cost 0.78x of capacity-first or less) the KV tier would need about twice the HBM stack's bandwidth per chip (two stacks, 2.4 TB/s), and four stacks make it worse again on cost because the stacks are the dearest part of the chip. Nothing in the reasoning column is reachable by a KV tier change: the cost there is the 45x gap in sessions held, not the tier.",
    "E6. Parking and rack swing: the hybrid keeps the speed-first chip (53 W idle, same SRAM and logic), so its power swing as a share of provisioned power is the speed-first rack's (about 10 to 12%, INV-43/46) and does not shrink with the chip count; parking KV to host over tool waits changes cost by under 1% (as INV-45 found for the 108 configurations), because the tier is local to the chip. Neither is run again in full: both are read from INV-45 and INV-46's chip-level results, and a parking pair is run on two cells as a check.",
]

if __name__ == "__main__":
    with open(OUT_MD, "w") as f:
        f.write("# INV-48: a hybrid design point, SRAM-resident weights with a DRAM KV tier (RQ-31)\n\n## Expectations (committed before any run)\n\n" + "\n\n".join(EXPECTATIONS) + "\n")
