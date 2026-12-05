#!/usr/bin/env python3
"""INV-29 task 1 (R3/R4): roofline data for the lab's design points. No simulation is run here.

For each design point (the best GPU, the capacity-first and speed-first chips of INV-20, the no-HBM chips of INV-26, the DGX Spark GB10
and the L4) it places the phases of one agent step by operational intensity (FLOP per byte read from memory) and attainable
performance under the simulator's cost model (`Disaggregated_Inference_Sim` `CostModel`: step time = the largest of compute time at
`flops_eff` of peak and each memory level's time at `bw_eff` of its bandwidth). Phases: prefill of a step's new input, decode of one
sequence, decode at the batch that fits in memory, and a KV swap against recomputing the context. Measured points: the GB10's decode (INV-26b) and
the L4's decode (INV-04), each at the model and concurrency of its run.

    python3 scripts/inv29_roofline.py        writes results/investigation/inv29_roofline.json and .md

The model shapes, device presets and efficiencies are the simulator's (`hardware.py`); a test cross-checks them when the simulator is
checked out beside this repository. Rung: R4 for simulated points, R1 (measured on a GPU) for the GB10 and L4 points.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "inv29_roofline.json")
OUT_MD = os.path.join(RES, "inv29_roofline.md")

TB, GB, GIB = 1e12, 1e9, 2 ** 30
FLOPS_EFF, BW_EFF, MEM_UTIL = 0.55, 0.80, 0.9      # the simulator's Accelerator defaults and CostModel.mem_util
CONTEXT = 20000       # tokens of context per session: INV-26's sessions end near 19,700 tokens
NEW_TOKENS = 907      # median new input tokens per agent step (INV-03, the author's interactive sessions)
COLD_CHUNK = 2048     # chunked-prefill budget, a cold start

MODELS = {   # d_model, layers, heads, kv heads, d_ff, vocab (public Llama shapes, the simulator's ModelSpec)
    "70B": dict(name="Llama-3-70B", L=80, d=8192, h=64, kv=8, ff=28672, vocab=128256),
    "8B": dict(name="Llama-3-8B", L=32, d=4096, h=32, kv=8, ff=14336, vocab=128256),
    "1B": dict(name="Llama-3.2-1B", L=16, d=2048, h=32, kv=8, ff=8192, vocab=128256),
}


def shape(m):
    hd = m["d"] // m["h"]
    per_layer = m["d"] * m["d"] * 2 + 2 * m["d"] * m["kv"] * hd + 3 * m["d"] * m["ff"]
    matmul = m["L"] * per_layer + m["vocab"] * m["d"]            # the layers and the LM head (the embedding lookup is not a matmul)
    return {"matmul_params": matmul, "w_bytes": 2.0 * matmul, "kv_per_token": 2 * m["L"] * m["kv"] * hd * 2.0, "attn_flops_per_token_ctx": 4 * m["L"] * m["d"]}


# design points: peak BF16 FLOP/s, memory levels (name, bytes/s, capacity bytes), host link, instance chips, model, kind
DESIGNS = [
    dict(id="b200", name="Best GPU (B200)", model="70B", kind="sim", chips=2, peak=2250 * TB, w_level="hbm", levels={"hbm": (8.0 * TB, 180 * GB)}, link=("PCIe Gen5 x16", 64 * GB),
         note="8 x B200 node, two chips per instance (INV-25)"),
    dict(id="cap", name="Capacity-first (4 HBM3e stacks)", model="70B", kind="sim", chips=3, peak=1000 * TB, w_level="hbm", levels={"hbm": (4.8 * TB, 96 * GB)}, link=("PCIe Gen5 x16", 64 * GB),
         note="INV-20's capacity-first chip, three chips per instance"),
    dict(id="speed", name="Speed-first (1 GiB SRAM + 1 HBM stack)", model="70B", kind="sim", chips=280, peak=1000 * TB, w_level="sram", levels={"sram": (40 * TB, 1 * GIB), "hbm": (1.2 * TB, 24 * GB)}, link=("PCIe Gen5 x16", 64 * GB),
         note="INV-20's speed-first chip, 280 chips per instance (weights in SRAM, KV in HBM)"),
    dict(id="lp8", name="No-HBM: LPDDR5X, 8 channels", model="70B", kind="sim", chips=8, peak=1000 * TB, w_level="dram", levels={"dram": (1.2288 * TB, 256 * GB)}, link=("PCIe Gen5 x16", 64 * GB),
         note="INV-26, eight chips per instance"),
    dict(id="lp4", name="No-HBM: LPDDR5X, 4 channels", model="70B", kind="sim", chips=8, peak=1000 * TB, w_level="dram", levels={"dram": (0.6144 * TB, 128 * GB)}, link=("PCIe Gen5 x16", 64 * GB),
         note="INV-26, eight chips per instance"),
    dict(id="ddr5", name="No-HBM: DDR5, 8 channels", model="70B", kind="sim", chips=8, peak=1000 * TB, w_level="dram", levels={"dram": (0.4096 * TB, 512 * GB)}, link=("PCIe Gen5 x16", 64 * GB),
         note="INV-26, eight chips per instance"),
    dict(id="gb10", name="DGX Spark GB10 (measured)", model="8B", kind="measured", chips=1, peak=125 * TB, w_level="dram", levels={"dram": (0.273 * TB, 128 * GB)}, link=None,
         note="Llama-3-8B BF16 on a rented DGX Spark (INV-26b); unified memory, so a KV park is a copy inside one pool"),
    dict(id="l4", name="NVIDIA L4 (measured)", model="1B", kind="measured", chips=1, peak=121 * TB, w_level="dram", levels={"dram": (0.3 * TB, 24 * GB)}, link=("PCIe Gen4 x16", 32 * GB),
         note="Llama-3.2-1B BF16 on a Colab L4 (INV-04)"),
]


def step(d, flops, w_bytes, kv_bytes):
    """Attainable performance of one step on a design under the cost model, per chip of the instance (the instance's FLOP and bytes shared equally by its chips); returns time, attainable TFLOP/s and the binding resource."""
    n = d["chips"]
    t_c = flops / (d["peak"] * FLOPS_EFF * n)
    kv_level = "hbm" if d["w_level"] == "sram" else d["w_level"]
    t_w = w_bytes / (d["levels"][d["w_level"]][0] * BW_EFF * n)
    t_k = kv_bytes / (d["levels"][kv_level][0] * BW_EFF * n)
    if kv_level == d["w_level"]:
        t_m = (w_bytes + kv_bytes) / (d["levels"][kv_level][0] * BW_EFF * n)
    else:
        t_m = max(t_w, t_k)          # two levels read in parallel
    t = max(t_c, t_m)
    bind = "compute" if t_c >= t_m else "memory bandwidth"
    return {"time_s": t, "flops": flops, "bytes": w_bytes + kv_bytes, "oi": flops / (w_bytes + kv_bytes), "attainable_tflops": flops / t / TB / n, "binding": bind}


def phase_points(d):
    m = MODELS[d["model"]]
    s = shape(m)
    P, W, KV, AF = s["matmul_params"], s["w_bytes"], s["kv_per_token"], s["attn_flops_per_token_ctx"]
    n = d["chips"]
    kv_level = "hbm" if d["w_level"] == "sram" else d["w_level"]
    cap = d["levels"][kv_level][1] * n * MEM_UTIL - (0 if d["w_level"] == "sram" else W)
    if d["w_level"] == "sram":
        cap = d["levels"]["hbm"][1] * n * MEM_UTIL
    b_fit = max(0, int(cap // (CONTEXT * KV)))
    out = {}
    for key, T in (("prefill", NEW_TOKENS), ("prefill_cold", COLD_CHUNK)):
        f = T * (2 * P + AF * CONTEXT)
        out[key] = dict(step(d, f, W, CONTEXT * KV + T * KV), tokens=T)
    f1 = 2 * P + AF * CONTEXT
    out["decode_1"] = dict(step(d, f1, W, CONTEXT * KV), batch=1)
    if b_fit >= 2:
        out["decode_fit"] = dict(step(d, b_fit * f1, W, b_fit * CONTEXT * KV), batch=b_fit)
    # a KV park and resume of one session's context: swap over the host link against recomputing it as a prefill
    kv_bytes = CONTEXT * KV
    rc = step(d, CONTEXT * (2 * P + AF * CONTEXT / 2), W, kv_bytes)
    swap = None if d["link"] is None else 2 * kv_bytes / (d["link"][1] * n)    # out and back
    out["resume"] = {"recompute_s": rc["time_s"], "swap_round_trip_s": swap, "kv_bytes": kv_bytes, "link": None if d["link"] is None else d["link"][0],
                     "cheaper": None if swap is None else ("swap" if swap < rc["time_s"] else "recompute")}
    out["b_fit"] = b_fit
    return out, s


def measured():
    """The measured decode points: achieved FLOP/s from the tokens per second the run delivered, at the run's own model and concurrency."""
    pts = []
    g = json.load(open(os.path.join(RES, "inv26b_gb10_score.json")))
    s8 = shape(MODELS["8B"])
    for c in g["cells"]:
        if c["stage"] != "8b-bf16" or c["config"] != "baseline":
            continue
        b = c["binding"]
        tok = b["measured_tok_s_per_user"]
        ctx = CONTEXT / 2
        flops_tok = 2 * s8["matmul_params"] + s8["attn_flops_per_token_ctx"] * ctx
        n = c["concurrency"]
        bytes_step = s8["w_bytes"] + n * ctx * s8["kv_per_token"]
        oi = n * flops_tok / bytes_step
        pts.append({"design": "gb10", "label": f"measured, {n} sessions", "concurrency": n, "oi": oi, "achieved_tflops": tok * n * flops_tok / TB,
                    "tokens_per_s_per_user": tok, "bandwidth_implied_gb_s": b.get("implied_bandwidth_gb_s_upper"), "source": "inv26b_gb10_score.json (cells, binding), stage 8b-bf16, baseline",
                    "note": "decode only, context taken as half the session's end length; the tokens per second per user include time in prefill, so the point is a lower bound on decode"})
    e = json.load(open(os.path.join(RES, "..", "gpu_power", "colab_l4_2026-12-04", "analysis", "inv04_gpu_energy.json")))
    s1 = shape(MODELS["1B"])
    ctx = 3400   # about half of the scaled trace's session length (system 2,887 + user 3,913 tokens, INV-04)
    for a in e["aggregate"]:
        if a["config"] != "baseline":
            continue
        n = a["concurrency"]
        tok = a["tokens_per_s_per_user"]["mean"]
        flops_tok = 2 * s1["matmul_params"] + s1["attn_flops_per_token_ctx"] * ctx
        oi = n * flops_tok / (s1["w_bytes"] + n * ctx * s1["kv_per_token"])
        pts.append({"design": "l4", "label": f"measured, {n} sessions", "concurrency": n, "oi": oi, "achieved_tflops": tok * n * flops_tok / TB,
                    "tokens_per_s_per_user": tok, "bandwidth_implied_gb_s": None, "source": "results/gpu_power/colab_l4_2026-12-04/analysis/inv04_gpu_energy.json (aggregate), baseline",
                    "note": "decode only, context taken as 3,400 tokens; a lower bound on decode (the rate includes time in prefill)"})
    return pts


def build():
    designs = []
    for d in DESIGNS:
        ph, s = phase_points(d)
        ridge = {}
        for lvl, (bw, cap) in d["levels"].items():
            ridge[lvl] = d["peak"] * FLOPS_EFF / (bw * BW_EFF)
        designs.append({"id": d["id"], "name": d["name"], "kind": d["kind"], "model": MODELS[d["model"]]["name"], "chips_per_instance": d["chips"], "note": d["note"],
                        "peak_tflops": d["peak"] / TB, "levels": {k: {"bandwidth_tb_s": v[0] / TB, "capacity_gb": v[1] / GB} for k, v in d["levels"].items()},
                        "weights_level": d["w_level"], "ridge_flop_per_byte": ridge, "phases": ph, "weights_gb": s["w_bytes"] / GB, "kv_bytes_per_token": s["kv_per_token"]})
    return {"schema": "inv29_roofline_v1",
            "meta": {"rung": "R4 for the simulated points (the simulator's cost model, nothing measured); R1 for the GB10 and L4 decode points",
                     "flops_eff": FLOPS_EFF, "bw_eff": BW_EFF, "mem_util": MEM_UTIL, "context_tokens": CONTEXT, "new_tokens_per_step": NEW_TOKENS, "cold_chunk_tokens": COLD_CHUNK,
                     "weights_precision": "BF16 weights and BF16 KV (the INV-25 stack's FP8 KV is not applied)",
                     "assumptions": ["session context 20,000 tokens (INV-26's sessions end near 19,700)", "new input per step 907 tokens: median of the author's interactive steps (INV-03)",
                                     "weights are read once per step; KV is read once per sequence in the step", "the batch that fits is the number of 20,000-token sessions whose KV fits in the memory left after the weights, at 90% of capacity",
                                     "a KV resume compares a round trip over the host link (each chip its own link) with recomputing the context as a prefill; no overlap with compute"]},
            "designs": designs, "measured": measured()}


def fx(x, d=1):
    return f"{x:,.{d}f}"


def render(D):
    L = ["# INV-29: rooflines of the lab's design points (H&P Ch. 4.10 and 7)", "",
         "Generated by `scripts/inv29_roofline.py` into `inv29_roofline.json`. " + D["meta"]["rung"] + ". The data is the simulator's cost model evaluated at one agent step: "
         f"a session context of {D['meta']['context_tokens']:,} tokens, {D['meta']['new_tokens_per_step']} new input tokens (the median step of the author's interactive sessions, INV-03), "
         f"compute at {D['meta']['flops_eff'] * 100:.0f}% of peak and memory bandwidth at {D['meta']['bw_eff'] * 100:.0f}% of peak (the simulator's defaults). {D['meta']['weights_precision']}.", "",
         "## Answer", "",
         "Prefill sits to the right of every ridge and is compute-bound; decode of one sequence has an operational intensity of about 1 FLOP per byte and is bandwidth-bound on every design; "
         "decode at the batch that fits moves right but stays under the ridge of the memory that holds the KV on every design, so memory bandwidth, not compute, is the roof an agent decode lives under. "
         "The measured GB10 and L4 decode points sit on the bandwidth roof.", "",
         "## Phases by design", "",
         "| Design | Model, chips | Ridge (FLOP/byte) | Prefill 907 tokens: OI, TFLOP/s, bound | Decode 1: OI, TFLOP/s | Decode at the batch that fits: batch, OI, TFLOP/s | Resume: swap, recompute (s) |", "|---|---|---|---|---|---|---|"]
    for d in D["designs"]:
        ph = d["phases"]
        ridge = ", ".join(f"{k} {fx(v, 0)}" for k, v in d["ridge_flop_per_byte"].items())
        pf, d1 = ph["prefill"], ph["decode_1"]
        df = ph.get("decode_fit")
        dfs = "n/a (the model leaves no room)" if not df else f"{df['batch']}, {fx(df['oi'])}, {fx(df['attainable_tflops'], 1)}"
        r = ph["resume"]
        sw = "n/a (one memory pool)" if r["swap_round_trip_s"] is None else f"{r['swap_round_trip_s']:.2f}"
        L.append(f"| {d['name']} | {d['model']}, {d['chips_per_instance']} | {ridge} | {fx(pf['oi'], 0)}, {fx(pf['attainable_tflops'], 0)}, {pf['binding']} | {fx(d1['oi'], 2)}, {fx(d1['attainable_tflops'], 1)} | {dfs} | {sw}, {r['recompute_s']:.2f} |")
    L += ["", "## Measured decode points", "", "| Design | Sessions | Operational intensity | Achieved TFLOP/s | Tokens per second per user | Implied bandwidth (GB/s) |", "|---|---|---|---|---|---|"]
    for m in D["measured"]:
        L.append(f"| {m['design']} | {m['concurrency']} | {fx(m['oi'], 2)} | {fx(m['achieved_tflops'], 3)} | {fx(m['tokens_per_s_per_user'], 1)} | {'n/a' if m['bandwidth_implied_gb_s'] is None else fx(m['bandwidth_implied_gb_s'], 0)} |")
    L += ["", "## Assumptions", ""] + [f"- {a}" for a in D["meta"]["assumptions"]]
    L += ["", "## Limits", "",
          "- The simulator treats tensor-parallel communication as free, and uses one efficiency for compute and one for bandwidth, so the simulated points are attainable-under-the-model, not measured.",
          "- The measured points use the run's decode rate, which includes time spent in prefill, so they are lower bounds on decode performance; the context used for their operational intensity is an estimate.",
          "- Mixture-of-experts, grouped-query variants and FP8 KV change the operational intensity; none is drawn."]
    return "\n".join(L) + "\n"


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(render(D))
    print("wrote", os.path.basename(OUT_JSON), os.path.basename(OUT_MD))


if __name__ == "__main__":
    main()
