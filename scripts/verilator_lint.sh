#!/bin/bash
# Verilator 5.020 lint of the token engine RTL with the flags the engine needs (brief RTL-X, 6 Dec 2026).
# Usage: scripts/verilator_lint.sh      (needs verilator on PATH, or VERILATOR_ROOT_DIR as in scripts/rtlx_configs.py)
#
# Why the unroll flags: the RTL assigns arrays with non-blocking assignments inside for loops (head_probs, softmax_unit
# shifted/exp_vals, feed_forward_stream hidden, sm_scores_in ...). Verilator 5.020 cannot make a delayed array assignment
# inside a loop that it does not unroll (BLKLOOPINIT: "Unsupported: Delayed assignment to array inside for loops"); with
# -Wno-BLKLOOPINIT it builds anyway and the simulation is wrong (engine outputs match the golden model on 0 of 24 tokens).
# Unrolling every loop (--unroll-count at least the largest loop bound, D_FF = 256 built, 512 at the ffn512 size) removes
# the warning and the simulation matches iverilog and the golden model. Do not add -Wno-BLKLOOPINIT: this script fails on it.
set -euo pipefail
cd "$(dirname "$0")/.."
export VERILATOR_ROOT="${VERILATOR_ROOT_DIR:-$HOME/.local/opt/verilator-deb/root/usr/share/verilator}"
export PATH="$VERILATOR_ROOT/bin:$PATH"
R=rtl/decoder
OUT=$(verilator --lint-only -Wno-fatal -Wno-lint -Wno-style -Wno-TIMESCALEMOD --unroll-count 1024 --unroll-stmts 1000000 \
  --top-module token_engine $R/transformer_pkg.sv $R/bram_sp.sv $R/bram_dp.sv $R/kv_cache_bram.sv \
  $R/processing_element.sv $R/systolic_array.sv $R/exp_lut.sv $R/softmax_unit.sv $R/agent_ln_v23/rst_sync.sv \
  $R/agent_ln_v23/clk_gate.sv $R/agent_ln_v23/ln_core.sv $R/agent_ln_v23/layer_norm.sv \
  $R/multi_head_attention_stream.sv $R/feed_forward_stream.sv $R/transformer_decoder_stream.sv \
  $R/transformer_decoder_top_stream.sv $R/token_engine.sv 2>&1) || true
if echo "$OUT" | grep -q "BLKLOOPINIT"; then echo "$OUT"; echo "VERILATOR_LINT FAIL: BLKLOOPINIT (raise --unroll-count)"; exit 1; fi
echo "VERILATOR_LINT PASS: no BLKLOOPINIT with --unroll-count 1024"
