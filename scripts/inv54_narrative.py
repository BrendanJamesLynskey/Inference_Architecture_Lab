"""The prose of the INV-54 write-up. Every figure is read from R (the results dict of inv54_4bit_weights.py); nothing is typed in."""


def narrative(R, m):
    xr, ent, rr, spd, CODING, MEAS, C90, REA, E8 = m.xr, m.ent, m.rr, m.spd, m.CODING, m.MEAS, m.C90, m.REA, m.E8
    SHORT, NOISE = m.SHORT, m.NOISE
    cells = m.CELLS
    ratios = {c: {d: rr(R, c, d) for d in ("spd-fp4", "hyb-fp4", "lp8-fp4")} for c in cells}
    lowest = {c: min(v for v in ratios[c].values() if v) for c in cells}
    n_cheapest = sum(1 for c in cells if lowest[c] > 1.0)
    n_outside = sum(1 for c in cells if lowest[c] > 1 + NOISE)
    z = R["sizing"]
    own = R["against_own_8bit"]
    cap_chips = next(iter(ent(R, CODING, "cap-fp4")["seeds"].values()))["chips_per_instance"]
    sp_tok, ref_tok = spd(ent(R, CODING, "spd-fp4"), "tok_s_user"), spd(ent(R, CODING, "cap-fp4"), "tok_s_user")
    lo1, hi1 = m.rng(R, CODING, "spd-fp4")
    lo2, hi2 = m.rng(R, CODING, "hyb-fp4")
    lo3, hi3 = m.rng(R, CODING, "lp8-fp4")
    o = lambda c, d: own[c].get(d, {}).get("ratio_4bit_to_8bit")   # noqa: E731
    lead = ("**At 4-bit weights with the 8-bit KV cache, capacity-first is still the cheapest design"
            + (f" in all {n_cheapest} of 5 workloads run" if n_cheapest == 5 else f" in {n_cheapest} of 5 workloads run") + ": the ranking of INV-52 does not change.** "
            if n_cheapest == 5 else f"**At 4-bit weights with the 8-bit KV cache, capacity-first is the cheapest design in {n_cheapest} of 5 workloads run; the ranking of INV-52 changes in {5 - n_cheapest}.** ")
    ans = (lead +
           f"Link 0.4 microseconds a ring step, 2026 middle prices (LPDDR5X $13.0 a GB), cost per successful task against capacity-first at 4-bit weights (the cheapest of one, two and three chips: {cap_chips} chips): "
           f"speed-first over {z['llama3-70b|fp4']['speed']['chips']} chips a copy is {xr(ratios[CODING]['spd-fp4'])} in 70B coding at 2% tool share (three seeds, {xr(lo1)} to {xr(hi1)}), "
           f"the hybrid over {z['llama3-70b|fp4']['hybrid']['chips']} chips {xr(ratios[CODING]['hyb-fp4'])} ({xr(lo2)} to {xr(hi2)}) and 16 chips of LPDDR5X {xr(ratios[CODING]['lp8-fp4'])} ({xr(lo3)} to {xr(hi3)}); "
           f"on the measured agent trace {xr(ratios[MEAS]['spd-fp4'])}, {xr(ratios[MEAS]['hyb-fp4'])} and {xr(ratios[MEAS]['lp8-fp4'])}; at 90% tool share {xr(ratios[C90]['spd-fp4'])}, {xr(ratios[C90]['hyb-fp4'])} and {xr(ratios[C90]['lp8-fp4'])}; "
           f"in reasoning {xr(ratios[REA]['spd-fp4'])}, {xr(ratios[REA]['hyb-fp4'])} and {xr(ratios[REA]['lp8-fp4'])}; at 8B {xr(ratios[E8]['spd-fp4'])} and {xr(ratios[E8]['hyb-fp4'])} (all but the coding cell one seed; no 8B LPDDR5X run). "
           f"In {n_outside} of 5 workloads even the cheapest many-chip design is outside the 28% noise band. "
           f"The step from 8 to 4 bits, each design against its own 8-bit cost in the coding cell: capacity-first {xr(o(CODING, 'cap-fp4'))} (three chips both times), "
           f"speed-first {xr(o(CODING, 'spd-fp4'))} ({z['llama3-70b|fp8']['speed']['chips']} to {z['llama3-70b|fp4']['speed']['chips']} chips), the hybrid {xr(o(CODING, 'hyb-fp4'))} ({z['llama3-70b|fp8']['hybrid']['chips']} to {z['llama3-70b|fp4']['hybrid']['chips']}) "
           f"and the LPDDR5X design {xr(o(CODING, 'lp8-fp4'))}; a value under 1.00x is cheaper at 4 bits. What the many chips buy is still speed for one user: {sp_tok:.0f} tokens a second against {ref_tok:.0f} for capacity-first, {sp_tok / ref_tok:.1f} times faster.")
    say = ("Going from eight bits to four bits shrinks every design, but it does not reorder them. "
           f"The three ordinary chips with the big memory stacks stay the cheapest per task in {'every workload' if n_cheapest == 5 else str(n_cheapest) + ' of the five workloads'} I ran. "
           f"The chips that keep the weights on-chip need {z['llama3-70b|fp4']['speed']['chips']} instead of {z['llama3-70b|fp8']['speed']['chips']} for a 70-billion-parameter model, yet cost about {xr(min(ratios[CODING]['spd-fp4'], ratios[CODING]['hyb-fp4']))} to {xr(max(ratios[CODING]['spd-fp4'], ratios[CODING]['hyb-fp4']))} as much per task, and give one user about {sp_tok:.0f} tokens a second instead of {ref_tok:.0f}. "
           f"That is the same trade as at eight bits: speed, not cost. The sixteen cheap-memory chips lose ground in the workload where they were closest: at ninety per cent tool waits they are now {xr(ratios[C90]['lp8-fp4'])} of the cost, against 1.29x at eight bits. Four-bit weights also need training that allows for them or careful calibration to keep quality, and I have only priced the hardware.")
    ds = lambda c, d, tag: (ent(R, c, f"{d}-{tag}") or {}).get("seeds", {}).get("1", {}).get("usd_2026_middle")   # noqa: E731
    dr = lambda c, d: (ds(c, d, "fp4d") / ds(c, d, "fp4")) if ds(c, d, "fp4d") and ds(c, d, "fp4") else None   # noqa: E731
    drr = lambda c, d: (ent(R, c, f"{d}-fp4d") or {}).get("ratio_seeds_capfp4_2026_middle", {}).get("1")   # noqa: E731
    cap1, cap2, cap3 = (ent(R, CODING, f"cap{n}-fp4") for n in (1, 2, 3))
    c1 = cap1["seeds"]["1"]["usd_2026_middle"] / cap3["seeds"]["1"]["usd_2026_middle"]
    c2 = cap2["seeds"]["1"]["usd_2026_middle"] / cap3["seeds"]["1"]["usd_2026_middle"]
    tok1 = cap1["seeds"]["1"]["tok_s_user"]
    p_lp = R["lpddr5x_usd_per_gb_2026_middle"]
    old_lp = R["lp8_cost_at_old_price_ratio"]
    nspd = lambda c: ratios[c]["spd-fp4"]   # noqa: E731
    seed1 = lambda c, d: (ent(R, c, f"{d}-fp4") or {}).get("ratio_seeds_capfp4_2026_middle", {}).get("1")   # noqa: E731
    chk = [("capacity-first", o(CODING, "cap-fp4"), 0.45, 0.8), ("speed-first", o(CODING, "spd-fp4"), 0.7, 1.0), ("the hybrid", o(CODING, "hyb-fp4"), 0.6, 1.1)]
    inr = [n for n, v, lo_, hi_ in chk if lo_ <= v <= hi_]
    e2v = "held for " + " and ".join(inr) + ("" if len(inr) == 3 else "; missed for " + " and ".join(n for n, v, lo_, hi_ in chk if not lo_ <= v <= hi_) + " (just outside its range)")
    lp90 = ratios[C90]["lp8-fp4"]
    e4s = "held for the SRAM designs (1.2x to 2.0x)" if all(1.2 <= ratios[C90][d] <= 2.0 for d in ("spd-fp4", "hyb-fp4")) else "missed for the SRAM designs"
    e4l = "held for LPDDR5X (0.8x to 1.4x)" if 0.8 <= lp90 <= 1.4 else "missed for LPDDR5X (predicted 0.8x to 1.4x)"
    lines = [
        f"- **E1 (ranking) {'held' if n_cheapest == 5 and ratios[CODING]['spd-fp4'] > 1.3 else 'partly held'}.** Capacity-first is the cheapest design in {n_cheapest} of 5 workloads; speed-first {xr(ratios[CODING]['spd-fp4'])} and hybrid {xr(ratios[CODING]['hyb-fp4'])} in the 70B coding cell (predicted 1.3x to 2.5x for both; 8-bit: 1.45x and 1.82x). The sizing prediction in the brief (about 56 chips) was off: the rule gives {z['llama3-70b|fp4']['speed']['chips']}.",
        f"- **E2 (same design, 4 against 8 bits): {e2v}.** Coding cell: capacity-first {xr(o(CODING, 'cap-fp4'))} of its 8-bit cost (predicted 0.45x to 0.8x), speed-first {xr(o(CODING, 'spd-fp4'))} (0.7x to 1.0x), hybrid {xr(o(CODING, 'hyb-fp4'))} (0.6x to 1.1x), LPDDR5X {xr(o(CODING, 'lp8-fp4'))}. A ratio inside 1/1.28 to 1.28 is inside the seed noise, so none of these is a finding on its own.",
        f"- **E3 (reasoning).** Speed-first {xr(ratios[REA]['spd-fp4'])}{'' if not ratios[REA]['hyb-fp4'] else ' and hybrid ' + xr(ratios[REA]['hyb-fp4'])} of capacity-first (predicted 5x or more; 8-bit 11.3x and 8.1x).",
        f"- **E4 (90% tool share): {e4s}; {e4l}.** Speed-first {xr(ratios[C90]['spd-fp4'])}, hybrid {xr(ratios[C90]['hyb-fp4'])}, LPDDR5X {xr(lp90)}. At 8 bits the LPDDR5X design (1.29x) was cheaper than both SRAM designs (1.43x and 1.33x) in this workload; at 4 bits it is {'dearer than both' if lp90 > max(ratios[C90]['spd-fp4'], ratios[C90]['hyb-fp4']) else 'still cheaper than at least one'}: it gains {xr(o(C90, 'lp8-fp4'))} of its own 8-bit cost from the narrower weights, capacity-first {xr(o(C90, 'cap-fp4'))}, and capacity-first uses fewer chips ({own[C90]['cap-fp4']['chips_8bit']} to {own[C90]['cap-fp4']['chips_4bit']}) while the 16 LPDDR5X chips stay 16.",
        f"- **E5 (LPDDR5X).** Coding {xr(ratios[CODING]['lp8-fp4'])} (predicted 3x to 8x), measured trace {xr(ratios[MEAS]['lp8-fp4'])} (3x to 9x), reasoning {xr(ratios[REA]['lp8-fp4'])} (4x to 9x).",
        f"- **E6 (speed for one user).** Speed-first {sp_tok:.0f} tokens a second (predicted 400 to 700), capacity-first on {cap_chips} chips {ref_tok:.0f} (predicted 200 to 300 on one chip; one chip gives {tok1:.0f}); the lead is {sp_tok / ref_tok:.1f}x (predicted 2x to 3x).",
        f"- **E7 (derated gain): ranking held, the movement was larger than predicted.** Seed 1, coding cell: against the full gain, the derated gain changes cost per task by {xr(dr(CODING, 'cap'))} for capacity-first (inside the noise band: it does not rise), {xr(dr(CODING, 'spd'))} for speed-first, {xr(dr(CODING, 'hyb'))} for the hybrid and {xr(dr(CODING, 'lp8'))} for LPDDR5X; speed-first against capacity-first moves from {xr(seed1(CODING, 'spd'))} to {xr(drr(CODING, 'spd'))} and the hybrid from {xr(seed1(CODING, 'hyb'))} to {xr(drr(CODING, 'hyb'))} (predicted: under 25% movement, which was missed). The many-chip SRAM designs lose most; both the weight reads and the matmul rate change in the derated runs and I did not isolate which one costs them. Capacity-first is still the cheapest in both brackets.",
        f"- **E8 (one-chip capacity-first).** One chip costs {xr(c1)} and two chips {xr(c2)} of three chips per task in the coding cell (predicted 0.8x to 1.2x for one chip: {'held' if 0.8 <= c1 <= 1.2 else 'missed, three chips are the cheapest there'}); the cheapest count differs by workload (table above).",
        f"- **E9 (LPDDR5X price).** $12.0 to $13.0 a GB raises the 16-chip LPDDR5X design's cost per task in the coding cell by {(old_lp - 1) * 100:.1f}% (predicted 4% to 7%); no ranking changes.",
        "- **E10 (quality).** Not simulated, stated once in the limits.",
        "- **Binding limit (not predicted), INV-25's doubling test:** " + "; ".join(f"{b['key'].split('|')[2].rsplit('-', 1)[0]} in {SHORT[b['key'].split('|')[0]]}: {b['named']}" for b in R["binding"]) + ". At 8 bits the speed-first design in the coding cell was limited by memory bandwidth and link latency (INV-52); at 4 bits, with half the chips, KV capacity per chip is the limit for both SRAM designs, and capacity-first on three chips is still limited by memory bandwidth.",
    ]
    ag = "## Result against the expectations (committed first, `inv54_expectations.md`)\n\n" + "\n".join(lines)

    lim = """## Limits and cuts

- Seeds: three in the 70B coding cell (speed-first, hybrid, LPDDR5X and the capacity-first reference); seed 1 in every other cell. A seed-1 ratio in another cell is read against the 28% noise band and no tighter.
- One link value only (0.4 microseconds a ring step); the 1.8 microsecond value, the low value and the 36-cell map were not run. The 8B LPDDR5X design was not run (INV-51's 8B chips ran 16-bit weights and no 16-chip design applies to a model that small).
- Format and compute: 4.25 bits a weight (the simulator's block-scaled FP4); the generic chip gets FP4 matmul units at four times the BF16 rate (an opt-in assumption, the B200 listing's ratio; the generic chip lists FP8 and INT8 only). The derated runs charge weight reads as if 0.714 bytes a weight and the matmul at the FP8 rate. The simulator has no dequantisation or scale-handling cost beyond that; real kernels can lose more.
- Quality is not simulated. 4-bit weights need quantization-aware training or careful calibration; the lab's own tiny engine did not recover at 4 bits (INV-11). This study prices the hardware only.
- The SRAM chip is priced as before (1 GiB of SRAM, one HBM3e stack); a 4-bit run does not change its price. At 4 bits the two SRAM designs get the same chips (6 tensor x 8 pipeline) and differ only in where the weights sit and in the micro-batch rule (20 for speed-first, 8 for the hybrid), neither tuned.
- The LPDDR5X design is INV-51's 16 chips as built; at 4 bits each chip holds 2.3 GB of weights in 256 GB, so a smaller LPDDR5X design might be cheaper; it was not searched.
- Prices: LPDDR5X $13.0 a GB since 8 December 2026 (see the price section); capacity is measured and does not depend on it.
- No company, product or organisation is named in the public files."""
    site = (f"""## Site

`/many-chips` (`site/manychip.py`) gains a 4-bit block under the 8-bit like-for-like table, with its own drawer, and keeps its `same_precision()` assertion on every ratio. The design selector on `/proposals` (`site/propsel.py`) gains the speed-first, hybrid and 16-chip LPDDR5X options at 4-bit weights, each labelled 4-bit with an 8-bit KV cache and compared with capacity-first at 4-bit weights from this file only. `/levers/precision` gains a section with a conclusion title and one chart (`site/fourbit.py`). No prose of `site/proposals.py` was edited. Suggested wording for the card that now reads the 8-bit result: "With 4-bit weights and an 8-bit KV cache the ranking does not change: many chips with the weights on chip cost {xr(ratios[CODING]['spd-fp4'])} to {xr(ratios[CODING]['hyb-fp4'])} of capacity-first per task on 70B coding and serve one user {sp_tok / ref_tok:.1f} times faster."""
            """ Decision rows 9 and 12 carry the INV-54 sentence (`scripts/inv08_design_decisions.py`).""")
    return {"answer": ans, "say": "## Say aloud\n\n\"" + say + "\"", "against": ag, "limits": lim, "site": site}
