# Why the engine's outputs differed from the golden model under Verilator (brief RTL-X, 6 Dec 2026)

Verilator 5.020 (`--binary --timing`), iverilog 12, `rtl/decoder` of this lab, `tb/decoder/tb_engine_compare.sv`. Numbers are
in [`rtlx_verilator_mismatch.json`](rtlx_verilator_mismatch.json); scripts are `scripts/rtlx_verilator_compare.py` (one
configuration, any seed), `scripts/rtlx_configs.py` (the eight resized configurations against iverilog and the golden model)
and `scripts/verilator_lint.sh` (lint with the flags the engine needs).

## Result in one paragraph

The engine does not read uninitialised state at the built size. The mismatch came from Verilator: the RTL assigns arrays with
non-blocking assignments inside `for` loops, and Verilator 5.020 only handles that when it unrolls the loop. With the default
unroll limit it reports `BLKLOOPINIT` ("Unsupported: Delayed assignment to array inside for loops") and, with the warning
silenced by `-Wno-BLKLOOPINIT`, builds a simulator that writes the wrong array elements. The course's Verilator build used
that waiver. Building with `--unroll-count 1024 --unroll-stmts 1000000` removes the warning, and the Verilator outputs then
equal the golden model and iverilog bit for bit, with every initial state tried (`--x-initial 0`, and `unique` with
`+verilator+rand+reset+2` seeds 1 and 2). Cause class: **(c) Verilator-specific semantics**, fixed by a build flag with a lint
script that fails when the flag is missing. No power-up (FPGA) risk follows from this cause. A second, smaller finding (class
(c), a signed-to-unsigned port extension) is fixed with a no-op cast in the RTL. The resized configurations that do not match
(`d32_*`, `ffn512`) differ for a third reason: the engine is only 64 wide there or the weight-load address map cannot fill the
memory (class (b), a configuration limit); they are listed below.

## Reproduction (before)

Built size, 128 tokens (one per position, `inv01_probe.make_long_commands`), random weights seed 1, 92 tokens that the
golden model compares (the same 92 as in the W4 report). Verilator with `-Wno-BLKLOOPINIT`, default unroll limit:

| init | output tokens equal to the golden model |
|---|---|
| `--x-initial 0` | 9 of 92 |
| unique, seed 1 | 3 of 92 |
| unique, seed 2 | 5 of 92 |

9 of 92 with zeroed state is the W4 figure; the other two show the dependence on the seed. The dependence on the seed is a
consequence of the wrong array writes (stale elements are read), not of an uninitialised read in the design: it vanishes
when the loops are unrolled (below).

Lint with `-Wall` shows no latch, multi-driven net, width-sign or `case default` finding that explains this; the only
state-related findings are the five `BLKLOOPINIT` sites (below) and out-of-range widths at the resized configurations.

## How the cause was found

1. Bisect by stage. `tb_engine_compare.sv` dumps the embedding, both layer outputs, the final LayerNorm and the logits for
   each token. At token 0 the embedding matched and `layer0[0]` already differed (gold 319, Verilator 383), so the fault was
   inside layer 0 (attention or feed-forward), not in the sampler or LM head.
2. `verilator --lint-only` without `-Wno-BLKLOOPINIT` fails with five `%Error-BLKLOOPINIT` sites:
   `multi_head_attention_stream.sv:321` (`head_probs[sm_head_idx][t] <= sm_probs_out[t]`), `softmax_unit.sv:275-276`
   (`shifted[i]`, `exp_vals[i]`), `feed_forward_stream.sv:114` and `:159` (`hidden[i] <= 0`). Verilator turns a delayed
   array assignment into one shadow write per statement, so in a loop it keeps one element instead of all.
3. Test: add `--unroll-count 1024 --unroll-stmts 1000000`. The warning disappears (a lint with the flag shows no
   `BLKLOOPINIT`) and the first four tokens, then 24 tokens at two cases, match the golden model (0 mismatches). With the
   unroll count at 128 some sites remain, at 512 none: the largest loop at the built size is `D_FF` (256).
4. Rule out the testbench. The testbench's stimulus uses `<=` in an `initial` block, which Verilator 5.020 runs as a
   blocking assignment (`INITIALDLY`; the W4 report notes it). With the loops fixed, the outputs match with and without
   rewriting those assignments to `<= #1`, across seeds, so the testbench race does not change outputs. It can shift a cycle
   count by one; the unmodified testbenches are not changed here (they are used by other recorded results).

## Fix

- **Build flags** `--unroll-count 1024 --unroll-stmts 1000000` for Verilator, and no `-Wno-BLKLOOPINIT`.
  `scripts/verilator_lint.sh` lints with them and fails if `BLKLOOPINIT` appears (the unroll count must be at least the
  largest loop bound: `D_FF`, 512 at the `ffn512` size; raise it for larger resizing).
- **RTL, three lines, no change at the built size.** `transformer_decoder_stream.sv` (u_ln1, u_ln2) and `token_engine.sv`
  (u_lnf) connect a `D_MODEL * 16`-bit signed packed vector to the LayerNorm's fixed 1024-bit unsigned ports. iverilog and
  Verilator extend that differently when `D_MODEL` is below 64, so the two simulators disagreed in the first layer at
  `d_model` 32. The connections are now `1024'(unsigned'(x))`, an explicit zero extension, which is the identity at 64 and
  makes both simulators agree. iverilog dumps for the built size are byte-identical before and after (`cmp` on the 128-token
  run). Vivado has not been re-run: the cast is a constant width conversion and adds no logic at the built size; the lab's
  OOC flow is not re-run here.

## After

Built size, same 128 tokens (golden model, 92 compared tokens), flags above plus the cast, every init:

| init | Verilator output tokens equal to golden | whole dump (all fields, 128 tokens) equal to iverilog | cycle counts equal to iverilog |
|---|---|---|---|
| `--x-initial 0` | 92 of 92 | 128 of 128 | 128 of 128 |
| unique, seed 1 | 92 of 92 | 128 of 128 | 128 of 128 |
| unique, seed 2 | 92 of 92 | 128 of 128 | 128 of 128 |

iverilog against the golden model: 92 of 92, 0 mismatched tokens, cycle counts unchanged (first token 119,626 clocks).
A 24-token agent command list (prefill, masks, top-k) matches the golden model and iverilog on all 24 tokens in all three
inits. `scripts/rtlx_verilator_compare.py --cases 1,2 --agent` gives 0 mismatches of 96 at both cases and both seeds.

The eight resized configurations (RTL with the size localparams changed as in `labs/p7_verilator_scaled/measure.py`, the
built-size random weights loaded, 24 agent tokens, each dump compared field by field with iverilog; the golden model exists
for the built size only):

| configuration | tokens identical to iverilog (all fields), inits 0 / seed 1 / seed 2 | cycles equal | note |
|---|---|---|---|
| built (64/4/256, ctx 128) | 24 / 24 / 24 | 24 of 24 | and golden 16 of 16 compared tokens |
| ffn128 | 24 / 24 / 24 | 24 of 24 | |
| h2 | 24 / 24 / 24 | 24 of 24 | |
| h8 | 24 / 24 / 24 | 24 of 24 | |
| ctx64 | 24 / 24 / 24 | 24 of 24 | |
| d32_h2_ff128 | 7 / 7 / 7 (the 7 prefill tokens) | 24 of 24 | not comparable, see below |
| d32_h4_ff128 | 7 / 7 / 7 | 24 of 24 | not comparable |
| ffn512 | 0 / 0 / 0 | 24 of 24 | not comparable |

Flags without the cast gave 0 identical tokens at the two d32 configurations (7 with the cast).

**Why the last three are not comparable (class (b), configuration limits, not a defect at the built size):**
- `d32_*`: `token_engine.sv` is 64 wide in the LM head: `tok_raddr = {v_cnt, j_cnt[5:0] + 1}` and
  `lnf_out[j_cnt[5:0] - 1]` index with six bits and the loop runs to 64, while `lnf_out` has 32 elements. The out-of-range
  read is undefined: Verilator returns an init-dependent value, iverilog another. The decoder layers now agree between the
  simulators; the final logits do not. Only the built `D_MODEL` of 64 is supported by the LayerNorm block (`VEC_LEN` must be
  64) and the LM head. Cycles are still equal, so the cycle claims of W4 for these configurations are unaffected; outputs
  from them are not valid.
- `ffn512`: the weight-load address map is fixed (`BASE_W1 = 0x4000`, `BASE_W2 = 0x8000`), so W1 (`64 x 512 = 0x8000`
  words) cannot be loaded; half of it is never written. iverilog shows it as `x` in `layer0` (80 dump lines contain `x`),
  Verilator as init-dependent values. Cycles are equal.
- On an FPGA, BRAM contents the load never writes are zero (or the INIT file); the finding concerns the resized simulation
  configurations, not the built design.

## Known gaps

- The unmodified testbenches still contain `<=` in an `initial` block (the `INITIALDLY` effect); I rewrote it only in
  the copies the scripts build. It matters for a cycle count (one clock) and not for outputs.
- The `BLKLOOPINIT` flag choice depends on the Verilator version (5.020 only was tried). A coding change that removes
  array assignments from loops (packed vectors, or a generate loop) would make the RTL independent of the flag; not done:
  it touches the timing-critical MHA and softmax code, so it needs a Vivado re-run.
- Vivado OOC was not re-run (the lab's README documents `scripts/synth_impl_ooc_top.tcl`, but the change at the built size is
  a no-op cast and a heavy Vivado slot was not needed to establish the cause).
- Random weights, one seed (1), one command list per configuration; golden model at the built size only.

## Follow-ups for the planner

1. The course's `labs/p7_verilator_scaled/measure.py` and `toggles.py` use `-Wno-BLKLOOPINIT`: add the unroll flags (and drop
   the waiver) so that output tokens, not only cycles, can be claimed from Verilator runs at the built size; the lessons that
   say "only cycles are claimed" (7.1, 7.4, 7.5, lab README, fixture note) and the "9 of 92" known gap can then change. The
   cycles in the fixture are unaffected (equal to iverilog on all 128 tokens in this brief too).
2. Outputs at `d32_*` and `ffn512` should stay unclaimed (cycle schedule only), with the reasons above.
3. A resizable `token_engine` (LM-head column width from `D_MODEL`, load map from `D_FF`) is the course's own follow-up 4.

## Regression after the change (iverilog, RTL with the cast)

- `python3 scripts/engine_vs_rtl.py --cases 1,2 --tokens 24 --agent`: `ENGINE_VS_RTL tokens=48 mismatches=0`.
- `scripts/run_stream_sim.sh`: 43,012 clocks at position 0, as on the unmodified RTL (the committed `results/stream_sim.log`
  is older and shows 42,900; not touched here).
- `python3 -m pytest model scripts -q`: 221 passed, 4 skipped.
- `scripts/verilator_lint.sh`: `VERILATOR_LINT PASS`.
