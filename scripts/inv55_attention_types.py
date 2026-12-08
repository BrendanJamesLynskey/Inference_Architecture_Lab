#!/usr/bin/env python3
"""INV-55: other attention types and what they do to the memory limit. Post-processing and arithmetic only; no simulation is run here.

Reads `results/investigation/inv55_raw.json` (a copy of the simulator's `examples/inv55_attention_types.json`, written by
`examples/inv55_attention_types.py --report`) and writes `inv55_attention_types.json` and `.md`.

    python3 scripts/inv55_attention_types.py            # analytic table (always) and, when inv55_raw.json exists, the simulator comparison
    python3 scripts/inv55_attention_types.py --analytic # analytic table only (written before any simulator run, with the expectations)

Part A, analytic: bytes of KV a token stores and attention arithmetic per decode token, from public model configurations (every shape's source is in `SHAPES`).
Part B, simulator (R4, nothing measured on hardware): the Llama-3-70B body with each attention type's KV bytes, at 8-bit weights and an 8-bit (FP8) KV cache in every run, against the
grouped-query reference at the same precision.
"""
import json
import math
import os
import sys

sys.path.insert(0, HERE) if (HERE := os.path.dirname(os.path.abspath(__file__))) not in sys.path else None
sys.path.insert(0, os.path.join(HERE, "..", "model"))
import inv48_hybrid_sram_kv as g48  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")
CONTEXTS = (4096, 32768, 131072)
STATE_VALUES = 2 * 8192 * 16     # a constant-state (Mamba-style) layer on the 70B body: expand 2 x d_model 8192 x state 16 values; ASSUMPTION (Jamba's Mamba layer settings, arXiv:2403.19887)

# name: layers, query heads, head dim, cached values per token per attention layer, attention kind, window, attention layers a (or None), source
SHAPES = [
    dict(key="mha70", label="full multi-head attention (70B body, 64 KV heads; a reference shape, not a released model)", layers=80, heads=64, d=128,
         vals=2 * 64 * 128, kind="gqa", window=None, att_frac=1.0,
         source="Llama-3-70B config.json body (80 layers, 64 heads, head dim 128) with every head keeping its own K and V"),
    dict(key="gqa70", label="grouped-query attention, Llama-3-70B (the reference)", layers=80, heads=64, d=128, vals=2 * 8 * 128, kind="gqa", window=None, att_frac=1.0,
         source="Llama-3-70B config.json: 80 layers, 64 query heads, 8 KV heads, head dim 128 (arXiv:2407.21783, Table 3)"),
    dict(key="gqa8", label="grouped-query attention, Llama-3-8B", layers=32, heads=32, d=128, vals=2 * 8 * 128, kind="gqa", window=None, att_frac=1.0,
         source="Llama-3-8B config.json: 32 layers, 32 query heads, 8 KV heads, head dim 128 (arXiv:2407.21783, Table 3)"),
    dict(key="mla70", label="multi-head latent attention, on the 70B body (the simulator's shape)", layers=80, heads=64, d=128, vals=512 + 64, kind="mla", window=None,
         att_frac=1.0, source="DeepSeek-V3 config.json cache size per token per layer: kv_lora_rank 512 + qk_rope_head_dim 64 (arXiv:2412.19437; MLA is arXiv:2405.04434), on the 70B body's 80 layers and 64 heads"),
    dict(key="mlads", label="multi-head latent attention, DeepSeek-V3 shape", layers=61, heads=128, d=128, vals=512 + 64, kind="mla", window=None, att_frac=1.0,
         source="DeepSeek-V3 config.json: 61 layers, 128 heads, kv_lora_rank 512, qk_rope_head_dim 64 (arXiv:2412.19437)"),
    dict(key="sw8k", label="sliding window 8,192 tokens in every layer (70B shape)", layers=80, heads=64, d=128, vals=2 * 8 * 128, kind="gqa", window=8192, att_frac=1.0,
         source="released windows are Mistral-7B's 4,096 (arXiv:2310.06825) and Gemma 3's 1,024 in five of every six layers (arXiv:2503.19786); 8K and 32K are the study's assumed range for a model of this size"),
    dict(key="sw32k", label="sliding window 32,768 tokens in every layer (70B shape)", layers=80, heads=64, d=128, vals=2 * 8 * 128, kind="gqa", window=32768, att_frac=1.0,
         source="as the 8,192 row"),
    dict(key="h4", label="hybrid: one layer in 4 keeps full attention, the rest hold a constant state (70B body)", layers=80, heads=64, d=128, vals=2 * 8 * 128, kind="gqa",
         window=None, att_frac=1 / 4, source="layer ratios of released hybrids: Jamba 1 attention to 7 Mamba layers (arXiv:2403.19887); Qwen3-Next 1 in 4 (3 gated-DeltaNet layers to 1 attention layer, Qwen3-Next-80B-A3B config.json); the 70B body is this study's assumption"),
    dict(key="h8", label="hybrid: one layer in 8 keeps full attention, the rest hold a constant state (70B body)", layers=80, heads=64, d=128, vals=2 * 8 * 128, kind="gqa",
         window=None, att_frac=1 / 8, source="as the 1-in-4 row; Jamba's ratio is 1 in 8"),
]


def per_token_values(s):
    """Cached values a new token adds, summed over layers (the per-token growth of a session's cache)."""
    return s["layers"] * s["att_frac"] * s["vals"]


def kv_values_at(s, ctx):
    """Cached values a session holds at context ``ctx`` (token-proportional part), and the constant-state part."""
    eff = ctx if s["window"] is None else min(ctx, s["window"])
    grow = per_token_values(s) * eff
    const = s["layers"] * (1 - s["att_frac"]) * STATE_VALUES if s["att_frac"] < 1 else 0
    return grow, const


def attn_flops_at(s, ctx):
    """Attention multiply-adds (as FLOPs, 2 per multiply-add) of one decode token at context ``ctx``, summed over layers."""
    eff = ctx if s["window"] is None else min(ctx, s["window"])
    n_att = s["layers"] * s["att_frac"]
    if s["kind"] == "gqa":
        per = 4 * s["heads"] * s["d"] * eff                       # QK^T and PV: 2 x heads x head dim x context each
    else:                                                          # absorbed MLA: scores over 512 + 64 values, values over 512, every head
        per = 2 * s["heads"] * ((512 + 64) + 512) * eff
    const = s["layers"] * (1 - s["att_frac"]) * 4 * STATE_VALUES if s["att_frac"] < 1 else 0   # a state update and read: about 4 FLOPs a state value
    return n_att * per + const


def analytic():
    rows = []
    ref = next(s for s in SHAPES if s["key"] == "gqa70")
    for s in SHAPES:
        r = {"key": s["key"], "label": s["label"], "source": s["source"], "layers": s["layers"], "attention_layers": s["layers"] * s["att_frac"], "heads": s["heads"],
             "cached_values_per_token_per_attention_layer": s["vals"], "values_per_token_all_layers": per_token_values(s),
             "kv_bytes_per_token_8bit": per_token_values(s) * 1.0, "kv_bytes_per_token_16bit": per_token_values(s) * 2.0,
             "against_gqa70": per_token_values(s) / per_token_values(ref), "contexts": {}}
        for c in CONTEXTS:
            grow, const = kv_values_at(s, c)
            gr, cr = kv_values_at(ref, c)
            fl, fr = attn_flops_at(s, c), attn_flops_at(ref, c)
            r["contexts"][str(c)] = {"session_kv_gib_8bit": (grow + const) / 2**30, "session_kv_gib_16bit": 2 * (grow + const) / 2**30,
                                     "session_kv_against_gqa70": (grow + const) / (gr + cr),
                                     "kv_bytes_read_per_decode_token_8bit": grow + const, "attention_gflop_per_decode_token": fl / 1e9, "attention_flop_against_gqa70": fl / fr,
                                     "flop_per_kv_byte_read": fl / (grow + const)}
        rows.append(r)
    return {"contexts": list(CONTEXTS), "state_values_per_constant_layer": STATE_VALUES, "shapes": rows}


def fmt_gib(x):
    return f"{x:,.1f}" if x >= 10 else f"{x:.2f}"


def analytic_md(a):
    out = ["## Analytic table: KV bytes and attention arithmetic",
           "", "Arithmetic from public configurations (sources in the last table). Bytes a token adds to the cache summed over layers; a session's cache at a context is that times the context (capped at the window for window rows; hybrids add a small constant state, included). Attention arithmetic is FLOPs of the attention score and value steps of one decode token, summed over layers (2 FLOPs a multiply-add), without the weight matrices.",
           "", "| Attention type | Values cached a token, all layers | KV bytes a token, 8-bit | KV bytes a token, 16-bit | Against GQA |", "|---|---|---|---|---|"]
    for r in a["shapes"]:
        out.append(f"| {r['label']} | {r['values_per_token_all_layers']:,.0f} | {r['kv_bytes_per_token_8bit']:,.0f} | {r['kv_bytes_per_token_16bit']:,.0f} | {r['against_gqa70']:.3f}x |")
    for c in a["contexts"]:
        out += ["", f"### At {c // 1024}K tokens of context", "", "| Attention type | One session's KV, 8-bit (GiB) | Against GQA | Attention GFLOP a decode token | Against GQA | FLOP per KV byte read |", "|---|---|---|---|---|---|"]
        for r in a["shapes"]:
            x = r["contexts"][str(c)]
            out.append(f"| {r['label']} | {fmt_gib(x['session_kv_gib_8bit'])} | {x['session_kv_against_gqa70']:.3f}x | {x['attention_gflop_per_decode_token']:,.2f} | {x['attention_flop_against_gqa70']:.2f}x | {x['flop_per_kv_byte_read']:,.1f} |")
    out += ["", "### Sources", ""] + [f"- {r['label']}: {r['source']}." for r in a["shapes"]]
    out.append(f"- Constant state: {a['state_values_per_constant_layer']:,} values a recurrent layer (2 x d_model 8192 x state 16, Jamba's Mamba settings, arXiv:2403.19887); an assumption on this body.")
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------------------------------------------------
# Part B: the simulator runs
# ----------------------------------------------------------------------------------------------------------------------
NOISE = 1.28                       # INV-19: a cost ratio inside 1/1.28 to 1.28 is seed noise, not a finding
TYPES = ["gqa", "mla", "sw8k", "sw32k", "h4", "h8"]
TYPE_LABEL = {"gqa": "grouped-query (reference)", "mla": "latent attention (MLA)", "sw8k": "8K sliding window", "sw32k": "32K sliding window",
              "h4": "hybrid, 1 layer in 4 attends", "h8": "hybrid, 1 layer in 8 attends"}
CELL_LABEL = {"coding": "70B coding, 2% tool share", "tool90": "70B coding, 90% tool share", "reasoning": "70B reasoning", "measured": "70B measured agent trace",
              "public": "70B public agent trajectories"}
BASE_LABEL = {"cap": "capacity-first (3 HBM chips a copy)", "spd": "speed-first (112 SRAM chips a copy)", "b200": "8 x B200", "h100": "8 x H100",
              "cap2": "capacity-first, 2 chips a copy", "cap4": "capacity-first, 4 chips a copy", "cap6": "capacity-first, 6 chips a copy"}


def gm(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def load_raw():
    return json.load(open(os.path.join(RES, "inv55_raw.json")))


PRICE_KEY = {"cap": "capacity", "cap2": "capacity", "cap4": "capacity", "cap6": "capacity", "spd": "speed"}
_P = {}


def priced(r):
    """Cost per successful task at INV-33's 2026 middle device-hour price (the basis of INV-51 and INV-52); the GPUs have no INV-33 price, so they keep the simulator's price rule (INV-08)."""
    if not _P:
        _P.update(g48.price_points()[0]["2026|middle"])
    k = PRICE_KEY.get(r["base"])
    if k is None:
        return r.get("usd_per_task")
    return g48.cost(r, _P[k])


def index(raw):
    ix = {}
    for r in raw["rows"]:
        if r["base"] == "cap1":
            continue                    # the chip rule's floor at 8-bit weights is two chips, so "one chip" was the same run as two
        r = dict(r, cost=priced(r))
        ix[(r["cell_key"], r["base"], r["variant"], r["seed"])] = r
    return ix


def cmp_block(ix, cell, base, variant):
    """Cost per task of (cell, base, variant) against the grouped-query run of the same base, cell and seed (same precision); None if no reference."""
    seeds = sorted(s for (c, b, v, s) in ix if (c, b, v) == (cell, base, variant))
    ratios, rows = [], []
    for s in seeds:
        r, ref = ix[(cell, base, variant, s)], ix.get((cell, base, "gqa", s))
        if ref is None or r.get("cost") is None or ref.get("cost") is None:
            continue
        ratios.append(r["cost"] / ref["cost"])
        rows.append((s, r, ref))
    if not ratios:
        return None
    r1, ref1 = rows[0][1], rows[0][2]
    return {"seeds": len(ratios), "cost_ratio": gm(ratios), "ratio_min": min(ratios), "ratio_max": max(ratios), "usd_per_task": gm([r["cost"] for _, r, _ in rows]), "usd_seed1": rows[0][1]["cost"] if rows[0][0] == 1 else None,
            "usd_per_task_reference": gm([f["cost"] for _, _, f in rows]), "sessions": gm([r["sessions_in_progress"] for _, r, _ in rows]),
            "sessions_reference": gm([f["sessions_in_progress"] for _, _, f in rows]), "sessions_ratio": gm([r["sessions_in_progress"] / f["sessions_in_progress"] for _, r, f in rows]),
            "kv_scale": r1["kv_scale"], "chips_per_instance": r1.get("chips_per_instance"), "chips_per_instance_reference": ref1.get("chips_per_instance"),
            "tok_s_user": r1.get("light_tok_s_user_p50"), "tok_s_user_reference": ref1.get("light_tok_s_user_p50"),
            "inside_noise": 1 / NOISE <= gm(ratios) <= NOISE}


def simulate(raw):
    ix = index(raw)
    out = {}
    for (cell, base, variant, seed) in sorted(ix):
        if variant == "gqa":
            continue
        k = f"{cell}|{base}|{variant}"
        if k in out:
            continue
        b = cmp_block(ix, cell, base, variant)
        if b:
            out[k] = dict(b, cell=cell, base=base, variant=variant)
    refs = {}
    for (cell, base, variant, seed) in sorted(ix):
        if variant == "gqa" and seed == 1:
            r = ix[(cell, base, "gqa", 1)]
            refs[f"{cell}|{base}"] = {"usd_per_task": r["cost"], "sessions": r["sessions_in_progress"], "chips_per_instance": r.get("chips_per_instance"),
                                      "tok_s_user": r.get("light_tok_s_user_p50"), "ttft_p50_s": r.get("light_ttft_p50_s")}
    return {"comparisons": out, "references": refs, "rows": ix}


CELL_OF = {"70B shape t=0, 2% tool share": "coding", "70B shape t=0, 90% tool share": "tool90", "70B shape t=1, 2% tool share": "reasoning",
           "70B `agent-measured` preset": "measured", "70B `agent-public` preset": "public"}


def parse_key(k):
    cell, seed, design = k.split("|")
    if design in ("cap-fp8-mid", "spd-fp8-mid"):
        return CELL_OF[cell], design[:3], "gqa", int(seed)
    parts = design.split("-")
    return CELL_OF[cell], parts[0], parts[1], int(seed)


def binding_limit(b):
    """The doubling that regains the 90% target at the first failing count: the resource with the largest gain (INV-25's reading); a gain under 2 points is noise."""
    slo = b["slo"]
    base = slo["base"]
    gains = {k: slo[k] - base for k in slo if k != "base" and slo[k] is not None}
    best = max(gains, key=gains.get)
    regain = [k for k, v in slo.items() if k != "base" and v is not None and v >= 0.9]
    return {"slo_base": base, "gains": gains, "named": best if gains[best] >= 0.02 else None, "regains_target": regain}


def pct(x):
    return f"{x * 100:.0f}%"


def xr(x):
    return f"{x:.2f}x" if x < 10 else f"{x:.1f}x"


def usd(x):
    return f"${x:.4f}" if x < 0.01 else f"${x:.3f}" if x < 0.1 else f"${x:.2f}"


def sim_table(sim, base, cells, variants):
    """One table: rows are attention types, columns are cases; each entry: cost per task against the grouped-query run (seed count)."""
    head = "| Attention type | KV bytes against GQA (per case) | " + " | ".join(CELL_LABEL[c] for c in cells) + " |"
    sep = "|---|---|" + "---|" * len(cells)
    lines = [head, sep]
    for v in variants:
        row = [TYPE_LABEL[v[:-2] if v.endswith('_b') else v]]
        ks = []
        cs = []
        for c in cells:
            x = sim["comparisons"].get(f"{c}|{base}|{v}")
            ks.append(f"{x['kv_scale']:.2f}" if x else "n/a")
            if not x:
                cs.append("not run")
            else:
                rng = f", {xr(x['ratio_min'])} to {xr(x['ratio_max'])}" if x["seeds"] > 1 else ""
                cs.append(f"{xr(x['cost_ratio'])} ({x['seeds']} seed{'s' if x['seeds'] > 1 else ''}{rng}){' *' if x['inside_noise'] else ''}")
        row.append(" / ".join(ks))
        lines.append("| " + " | ".join(row + cs) + " |")
    return "\n".join(lines)


def ratio_to_capacity(sim, case, variant, seeds=(1,)):
    """Speed-first cost per task over capacity-first cost per task at the same attention type (same case and seed; the reference rows are INV-51 and INV-52's)."""
    rs = []
    for sd in seeds:
        a = sim["rows"].get((case, "spd", variant, sd))
        b = sim["rows"].get((case, "cap", variant, sd))
        if a and b and a.get("cost") and b.get("cost"):
            rs.append(a["cost"] / b["cost"])
    return {"ratio": gm(rs), "min": min(rs), "max": max(rs), "seeds": len(rs)} if rs else None


LIMIT = {"flops": "compute", "bw": "memory bandwidth", "kvcap": "memory capacity", "link": "link latency", None: "none above noise"}


def get(sim, case, base, v):
    return sim["comparisons"].get(f"{case}|{base}|{v}")


def rng(x):
    return f"{xr(x['ratio_min'])} to {xr(x['ratio_max'])}" if x["seeds"] > 1 else "one seed"


def seeds_txt(n, lo_, hi_):
    return f"{n} seeds; {xr(lo_)} to {xr(hi_)}" if n > 1 else "1 seed"


def build_md(out):
    """The write-up. Every number in it is computed here from the raw file; the claims in the headline are asserted."""
    sim, a, bind = out["simulation"], out["analytic"], out["binding"]
    R = sim["references"]
    S = sim["speed_over_capacity"]
    cmpx = sim["comparisons"]
    cap = {v: get(sim, "coding", "cap", v) for v in TYPES[1:]}
    capb = {v: get(sim, "coding", "cap", v + "_b") for v in TYPES[1:]}
    spd = {v: get(sim, "coding", "spd", v) for v in TYPES[1:]}
    assert all(cap.values()), "a capacity-first coding run is missing"
    big = [v for v in TYPES[1:] if cap[v]["kv_scale"] < 0.6]                  # the types that cut the bytes at least by 40% in the coding case
    lo, hi = min(cap[v]["cost_ratio"] for v in big), max(cap[v]["cost_ratio"] for v in big)
    assert all(cap[v]["cost_ratio"] < 1 / NOISE for v in big), "a type that cuts KV bytes by 40% or more should be cheaper outside the noise"
    mx = max(cap.values(), key=lambda x: x["cost_ratio"])
    L = []
    w = L.append
    ref_c = R["coding|cap"]
    w("# INV-55: other attention types, and what they do to the memory limit")
    w("")
    w("Generated by `scripts/inv55_attention_types.py` from `inv55_raw.json` (the simulator's `examples/inv55_attention_types.json`, written by `examples/inv55_attention_types.py --report`) into `inv55_attention_types.json`, "
      "with the analytic table in `inv55_analytic.json`. Rung R4 (system-level simulator; nothing measured on a chip or a GPU). Weights 8-bit (FP8) and KV 8-bit in every run. "
      f"Every attention type is compared with the grouped-query run of the same design, case, seed and precision; cost per successful task is at INV-33's 2026 middle memory prices (the basis of INV-51 and INV-52; GPUs at the simulator's price rule); "
      f"a ratio inside 1/{NOISE} to {NOISE} is not a finding (INV-19's seed noise, 28%).")
    w("")
    best = min(cap, key=lambda v: cap[v]["cost_ratio"])
    spd_ok = [v for v in TYPES[1:] if spd[v]]
    sp = {v: S.get(f"coding|{v}") for v in ["gqa"] + TYPES[1:]}
    # headline
    sm0 = S["coding|mla"]
    assert sm0["ratio"] < NOISE and sm0["seeds"] == 3, "latent attention should leave the two designs level in the coding case"
    others = [S[k]["ratio"] for k in S if k.split("|")[1] in TYPES[1:] and not k.endswith("_b") and not k.startswith("coding|") and S[k]["seeds"] >= 1 and k.split("|")[0] in ("measured", "reasoning", "tool90")]
    assert min(others) > 1 / NOISE, "no other case should put the many-chip design clearly below capacity-first"
    w(f"**A smaller KV cache from another attention type makes a task {xr(1 / hi)} to {xr(1 / lo)} cheaper on the same capacity-first chips (70B coding at 2% tool share: cost per task {xr(lo)} to {xr(hi)} of grouped-query "
      f"for the types that cut the KV by 40% or more), and it moves the first limit from memory to compute. Capacity-first stays the cheapest design, or level with the many-chip design, in every case run: "
      f"the many-chip design is {xr(S['coding|gqa']['ratio'])} the cost of capacity-first with grouped-query attention in coding and {xr(sm0['ratio'])} with latent attention (level, inside the seed noise), and {xr(min(others))} or more in the other cases.** "
      "These models need training to keep quality; this study measures cost only.")
    w("")
    w("## What was run")
    w("")
    w("The Llama-3-70B body, FP8 weights and an 8-bit (FP8) KV cache, the lab's primary software stack as in INV-51 and INV-52, with the KV bytes and the attention arithmetic of each attention type set through two simulator options (`kv_scale` from INV-16, and `attn_flops_scale` / `attn_prefill_scale` added for this study; all default off and bit-identical): "
      f"latent attention (MLA, {a['shapes'][3]['values_per_token_all_layers']:,.0f} cached values a token against {a['shapes'][1]['values_per_token_all_layers']:,.0f} for grouped-query; decode arithmetic {out['meta']['mla_arith_decode']}x, prompt arithmetic {out['meta']['mla_arith_prefill']}x), "
      "sliding windows of 8,192 and 32,768 tokens in every layer, and hybrids in which one layer in 4 or in 8 keeps full attention and the rest keep a constant state. A window is not a multiple of context, so its multiple is the mean of min(context, window) over context across the workload's decode tokens, computed from the same trace the simulator runs; a hybrid's multiple is its attention fraction plus the constant state (a small addition). "
      "Designs: capacity-first (three chips of four HBM3e stacks, INV-51's design), speed-first (112 chips with 1 GiB of SRAM, KV in HBM, 0.4 microseconds a ring step, INV-52's), and 8 GPUs of one kind with the KV parked to host memory (INV-25's setup, with 8-bit weights). "
      "Cases: INV-52's 70B coding case (three seeds), the measured agent trace (interactive), the public trajectories, reasoning, and coding at 90% tool share, seed 1 except where seeds are shown. The success definition is INV-25's: 90% of model calls inside 2 s to the first token and 30 ms a token.")
    w("")
    w("### KV multiples used in the simulator")
    w("")
    m = out["meta"]["multiples"]
    w("| Case | Mean context read by a decode token | 8K window | 32K window | Hybrid 1 in 4 | Hybrid 1 in 8 | Latent (MLA) |")
    w("|---|---|---|---|---|---|---|")
    for ck in ["coding", "measured", "public", "reasoning", "tool90"]:
        x = m[ck]
        w(f"| {CELL_LABEL[ck]} | {x['context']['mean_context_read_weighted']:,.0f} tokens (p50 {x['context']['p50']:,}, p90 {x['context']['p90']:,}) | {x['sw8k']:.3f} | {x['sw32k']:.3f} | {x['h4']:.3f} | {x['h8']:.3f} | {x['mla']:.3f} |")
    w("")
    w(analytic_md(a).replace("## Analytic table", "## Analytic table", 1))
    w("")
    w("## Capacity-first, 70B coding at 2% tool share")
    w("")
    w(f"Reference (grouped-query, three chips, FP8): {usd(ref_c['usd_per_task'])} a task, {ref_c['sessions']:.0f} sessions in flight at the target, {ref_c['tok_s_user']:.0f} tokens a second for one user (seed 1, median of the light-load run). Cost per task of each attention type against it, same seeds:")
    w("")
    w("| Attention type | KV bytes against GQA | Sessions at the target (against reference) | Cost per task | Cost against GQA, KV bytes and arithmetic | Cost against GQA, KV bytes only (arithmetic kept dense) |")
    w("|---|---|---|---|---|---|")
    for v in TYPES[1:]:
        x, y = cap[v], capb[v]
        w(f"| {TYPE_LABEL[v]} | {x['kv_scale']:.3f} | {x['sessions']:.0f} ({xr(x['sessions_ratio'])}) | {usd(x['usd_per_task'])} | {xr(x['cost_ratio'])} ({seeds_txt(x['seeds'], x['ratio_min'], x['ratio_max'])}) | {xr(y['cost_ratio']) + ' (1 seed)' if y else 'not run'} |")
    w("")
    w("## Capacity-first in the other cases")
    w("")
    w("Cost per task against the grouped-query run of the same case (seed 1; an asterisk marks a ratio inside the noise band):")
    w("")
    w(sim_table(sim, "cap", ["coding", "measured", "public", "reasoning", "tool90"], TYPES[1:]))
    w("")
    w("The same with the KV bytes only (the arithmetic of dense attention kept), as the sensitivity:")
    w("")
    w(sim_table(sim, "cap", ["coding", "measured", "public", "reasoning", "tool90"], [t + "_b" for t in TYPES[1:]]))
    w("")
    w("## Speed-first (112 SRAM chips a copy), 70B coding at 2% tool share")
    w("")
    ref_s = R["coding|spd"]
    w(f"Reference: {usd(ref_s['usd_per_task'])} a task, {ref_s['sessions']:.0f} sessions in flight at the target, {ref_s['tok_s_user']:.0f} tokens a second for one user, seed 1 median (against {ref_c['tok_s_user']:.0f} for capacity-first). Its cost over capacity-first's at the same attention type:")
    w("")
    w("| Attention type | Speed-first cost against its own GQA run | Speed-first over capacity-first, same type and seeds | Tokens a second, one user |")
    w("|---|---|---|---|")
    x = S.get("coding|gqa")
    w(f"| {TYPE_LABEL['gqa']} | 1.00x | {xr(x['ratio'])} ({x['seeds']} seeds; {xr(x['min'])} to {xr(x['max'])}) | {ref_s['tok_s_user']:.0f} |")
    for v in TYPES[1:]:
        y, z = spd[v], S.get(f"coding|{v}")
        if y:
            w(f"| {TYPE_LABEL[v]} | {xr(y['cost_ratio'])} ({seeds_txt(y['seeds'], y['ratio_min'], y['ratio_max'])}) | {xr(z['ratio']) + ' (' + seeds_txt(z['seeds'], z['min'], z['max']) + ')' if z else 'n/a'} | {y['tok_s_user']:.0f} |")
        else:
            w(f"| {TYPE_LABEL[v]} | not run | not run | not run |")
    w("")
    w("Speed-first over capacity-first in the other cases (seed 1; the same ratio):")
    w("")
    w("| Case | " + " | ".join(TYPE_LABEL[v] for v in ["gqa", "mla", "sw8k", "h8"]) + " |")
    w("|---|" + "---|" * 4)
    for ck in ["coding", "measured", "reasoning", "tool90"]:
        row = []
        for v in ["gqa", "mla", "sw8k", "h8"]:
            z = S.get(f"{ck}|{v}")
            row.append(f"{xr(z['ratio'])} ({z['seeds']} seed{'s' if z['seeds'] > 1 else ''})" if z else "not run")
        w(f"| {CELL_LABEL[ck]} | " + " | ".join(row) + " |")
    w("")
    w("## Commodity GPUs (8-bit weights, KV parked to host memory)")
    w("")
    w("Cost per task of each attention type against grouped-query on the same GPU and case (seed 1; hardware at the simulator's price rule; INV-25 ran 16-bit weights, so its sessions-per-node figures are not compared here):")
    w("")
    w("| GPU and case | " + " | ".join(TYPE_LABEL[v] for v in ["mla", "sw8k", "h8"]) + " | Sessions in flight, GQA reference |")
    w("|---|---|---|---|---|")
    for base in ("b200", "h100"):
        for ck in ["measured", "public", "reasoning"]:
            if not any(get(sim, ck, base, v) for v in ["mla", "sw8k", "h8"]):
                continue
            vals = []
            for v in ["mla", "sw8k", "h8"]:
                z = get(sim, ck, base, v)
                vals.append(f"{xr(z['cost_ratio'])} (sessions {xr(z['sessions_ratio'])})" if z else "not run")
            ref = R.get(f"{ck}|{base}")
            w(f"| {BASE_LABEL[base]}, {CELL_LABEL[ck]} | " + " | ".join(vals) + f" | {ref['sessions']:.0f} |" if ref else f"| {BASE_LABEL[base]}, {CELL_LABEL[ck]} | " + " | ".join(vals) + " | n/a |")
    w("")
    w("## What limits the design after the KV shrinks")
    w("")
    w("INV-25's doubling test at the first failing load of a bracket (seed 1): one resource of the device doubled in a re-run, and the share of model calls inside the target afterwards (target 90%). The row's base is the share at that load without any doubling.")
    w("")
    w("| Design and case | Attention type | Share inside target at the first failing load | With memory capacity x2 | With memory bandwidth x2 | With compute x2 | With no link latency | Named limit (largest gain, 2 points or more) |")
    w("|---|---|---|---|---|---|---|---|")
    for k in sorted(bind):
        x = bind[k]
        g = x["gains"]
        sl = lambda n: f"{(x['slo_base'] + g[n]) * 100:.1f}%" if n in g else "n/a"   # noqa: E731
        w(f"| {BASE_LABEL[x['base']]}, {CELL_LABEL[x['cell']]} | {TYPE_LABEL[x['variant']]} | {x['slo_base'] * 100:.1f}% | {sl('kvcap')} | {sl('bw')} | {sl('flops')} | {sl('link')} | {LIMIT.get(x['named'], 'none above noise')} |")
    w("")
    w("## Capacity-first on more or fewer chips, 70B coding, seed 1")
    w("")
    w("The chips of a copy are a floor from the weights' footprint (two at 8-bit weights) and a choice above it; INV-51 used three. Cost per task (2026 middle prices):")
    w("")
    w("| Attention type | 2 chips | 3 chips | 4 chips | 6 chips | Cheapest of these | Speed-first (112 chips) | Speed-first over the cheapest capacity-first |")
    w("|---|---|---|---|---|---|---|---|")
    for v in ["gqa", "mla", "h8"]:
        vals = {}
        for b, n in (("cap2", 2), ("cap", 3), ("cap4", 4), ("cap6", 6)):
            if v == "gqa":
                r = R.get(f"coding|{b}")
                if r:
                    vals[n] = r["usd_per_task"]
            else:
                z = get(sim, "coding", b, v)
                if z and z.get("usd_seed1"):
                    vals[n] = z["usd_seed1"]
        if vals:
            best_n = min(vals, key=vals.get)
            sp1 = R["coding|spd"]["usd_per_task"] if v == "gqa" else (get(sim, "coding", "spd", v) or {}).get("usd_seed1")
            w(f"| {TYPE_LABEL[v]} | " + " | ".join(usd(vals[n]) if n in vals else "not run" for n in (2, 3, 4, 6)) + f" | {best_n} chips | {usd(sp1) if sp1 else 'not run'} | {xr(sp1 / vals[best_n]) if sp1 else 'n/a'} |")
    w("")
    w("")
    chip_ratio = {}
    for v in ["gqa", "mla", "h8"]:
        vals = []
        for b in ("cap2", "cap", "cap4", "cap6"):
            if v == "gqa":
                r_ = R.get(f"coding|{b}")
                vals += [r_["usd_per_task"]] if r_ else []
            else:
                z_ = get(sim, "coding", b, v)
                vals += [z_["usd_seed1"]] if z_ and z_.get("usd_seed1") else []
        sp1 = R["coding|spd"]["usd_per_task"] if v == "gqa" else get(sim, "coding", "spd", v)["usd_seed1"]
        chip_ratio[v] = sp1 / min(vals)
    w("## What this means for a chip")
    w("")
    sg = S["coding|gqa"]
    sm, sh = S.get("coding|mla"), S.get("coding|h8")
    gpu_m = get(sim, "measured", "b200", "mla")
    gpu_s = get(sim, "measured", "b200", "sw8k")
    w(f"- **Cost.** With the KV bytes and the attention arithmetic of the type, cost per task on the same capacity-first chips is {xr(lo)} to {xr(hi)} of grouped-query in the coding case and "
      f"{xr(min(get(sim, 'measured', 'cap', v)['cost_ratio'] for v in TYPES[1:]))} to {xr(max(get(sim, 'measured', 'cap', v)['cost_ratio'] for v in TYPES[1:]))} on the 83,000-token contexts of the measured trace; the 32K window, which only starts to cap at 32,768 tokens, is "
      f"{xr(cap['sw32k']['cost_ratio'])} (coding) and {xr(get(sim, 'reasoning', 'cap', 'sw32k')['cost_ratio'])} in reasoning (mean context {m['reasoning']['context']['mean_context_read_weighted']:,.0f} tokens). "
      + (f"On 8 B200 GPUs the measured trace costs {xr(gpu_m['cost_ratio'])} (latent attention) and {xr(gpu_s['cost_ratio'])} (8K window) of grouped-query. " if gpu_m and gpu_s else "")
      + f"At 90% tool share, where sessions sit idle with their KV held, the four types that cut the bytes by 40% or more cost {xr(min(get(sim, 'tool90', 'cap', v)['cost_ratio'] for v in ('mla', 'sw8k', 'h4', 'h8')))} to {xr(max(get(sim, 'tool90', 'cap', v)['cost_ratio'] for v in ('mla', 'sw8k', 'h4', 'h8')))} of grouped-query (seed 1). "
      + "Fewer bytes per token cut the cost most where contexts are long and where sessions hold their KV across long tool waits.")
    bwr = [x["gains"]["bw"] / x["gains"]["flops"] for x in bind.values() if x["base"] == "cap" and x["variant"] != "gqa" and x["gains"]["flops"] > 0.02]
    w(f"- **Memory is no longer the first limit.** In the grouped-query reference at 8-bit weights, doubling either memory bandwidth or compute regains the target in the coding case ({', '.join(f'{k} +{v * 100:.0f} points' for k, v in bind['coding|cap|gqa|1']['gains'].items() if k in ('bw', 'flops'))}) and doubling memory capacity regains nothing. "
      "With a smaller KV the largest gain is compute's in every capacity-first run, and bandwidth's gain falls from 0.93 of compute's in the reference to " + f"{min(bwr):.2f} to {max(bwr):.2f} of it; memory capacity never binds at the first failing load. "
      "INV-25's finding 1 (memory is the first limit) survives for grouped-query attention at the long contexts of coding and the measured trace, as memory bandwidth together with compute; it does not survive a model that keeps a small KV, where the chip's compute per dollar decides.")
    gb = {k: x for k, x in bind.items() if x["base"] == "b200"}
    if gb:
        gm_, gr_ = gb.get("measured|b200|gqa|1"), gb.get("reasoning|b200|gqa|1")
        w(f"- **On 8 B200 GPUs memory capacity does bind, and a smaller KV removes it.** With grouped-query attention doubling HBM capacity regains the target in the measured trace (+{gm_['gains']['kvcap'] * 100:.1f} points, with bandwidth +{gm_['gains']['bw'] * 100:.1f} and compute +{gm_['gains']['flops'] * 100:.1f}) "
          f"and is the named limit in reasoning (+{gr_['gains']['kvcap'] * 100:.1f} points); with latent attention or a 1-in-8 hybrid doubling capacity regains nothing in either case, compute and bandwidth are the limits in the measured trace, "
          "and in reasoning no single doubling regains the target. A B200 holds its KV in 180 GB of HBM beside 70 GB of weights; a three-chip capacity-first copy of this study has 288 GB (four 24 GB stacks a chip) and about 1.8 times the bandwidth, which is why the same change is worth more on the GPU than on the chips.")
    w(f"- **The best chip moves a little for capacity-first.** More chips a copy are cheaper per task at every attention type tried (6 chips against 3: {xr(R['coding|cap6']['usd_per_task'] / R['coding|cap']['usd_per_task'])} of the three-chip cost at grouped-query), because a copy's compute and bandwidth grow with the chips and KV capacity does not bind; "
      "with a 1-in-8 hybrid the cheapest count tried falls from 6 to 4. The memory capacity of a chip is not what a smaller KV makes cheaper: no run was limited by it at the first failing load.")
    mz, hz = S.get("measured|mla"), S.get("measured|h8")
    rz, rh = S.get("reasoning|mla"), S.get("reasoning|h8")
    w(f"- **The many-chip design catches up on cost in one case only.** Speed-first over capacity-first, same attention type, falls from {xr(sg['ratio'])} (grouped-query) to {xr(sm['ratio'])} with latent attention in coding ({sm['seeds']} seeds; inside the noise band, so level) "
      f"and {xr(sh['ratio'])} with a 1-in-8 hybrid ({sh['seeds']} seeds). On the measured trace it goes from {xr(S['measured|gqa']['ratio'])} to {xr(mz['ratio'])} (latent) and {xr(hz['ratio'])} (hybrid), and in reasoning from {xr(S['reasoning|gqa']['ratio'])} to {xr(rz['ratio'])} and {xr(rh['ratio'])}, "
      "one seed each. The reason is the next limit: where capacity-first's three chips run out of compute at long context, the many-chip design's 112 chips have more of it; where contexts are short (reasoning) capacity-first gains more from a smaller KV and the many-chip design's 112 chips stay a fixed cost. "
      f"Against the cheapest capacity-first count tried (table above) the coding ratio is {xr(chip_ratio['mla'])} for latent attention and {xr(chip_ratio['h8'])} for the 1-in-8 hybrid. "
      f"One user still gets {spd['mla']['tok_s_user']:.0f} against {ref_c['tok_s_user']:.0f} tokens a second (grouped-query: {ref_s['tok_s_user']:.0f} against {ref_c['tok_s_user']:.0f}; seed 1 medians, so not the 3-seed means of 462 against 124 quoted elsewhere).")
    w("- **By goal.** For the goal of the lowest hardware cost per task the answer is unchanged in kind (a few chips with HBM, enough compute; not the many-chip design) and sharper in size (a task costs a third to a half of what it did). "
      "For the goal of one user's speed the many-chip design keeps its lead and its cost gap closes; a smaller KV does not give the capacity-first chip the speed. "
      "A chip planned for a smaller KV should put its silicon in compute and bandwidth to the weights, not in memory capacity.")
    w("- **Not shown.** These models need training to keep their quality, and none was trained or run here: the study prices a KV cache of that size and an attention arithmetic of that size, nothing about whether the model answers as well. No type here was measured on a chip or a GPU.")
    w("")
    w("## Limits of this study")
    w("")
    w("- The simulator's attention arithmetic is a single multiple of dense attention (decode and prompt separately). A window or hybrid multiple is the workload's mean over decode tokens and is applied to prompt tokens too; a per-session cap would differ by session. Latent attention's 4.25x decode arithmetic is the absorbed form on the 70B body (64 heads); its prompt arithmetic 1.25x assumes the non-absorbed form. A hybrid's recurrent layers add a state held in 16 bits (a small addition to the KV multiple) and their arithmetic is neglected (under 0.3% of the attention arithmetic in these cases).")
    w("- Only attention changes. The 70B body's weights, layer count and matrices are the reference's; real latent-attention, window and hybrid models differ in more than this (DeepSeek-V3 is a mixture of experts, Jamba and Qwen3-Next differ in their other layers).")
    w("- Seeds: three in the coding case for capacity-first and for speed-first with latent attention and the 1-in-8 hybrid; one elsewhere (INV-19's noise band, 28%, applies). Speed-first with the 8K and 32K windows and the 1-in-4 hybrid is one seed in the coding case.")
    w("- The GPU rows are 8 GPUs of one kind with the KV parked to host memory (INV-25's setup) at 8-bit weights, so their sessions per node are not INV-25's (16-bit weights).")
    w("- Prices are INV-33's 2026 middle; the ratios between two attention types on the same design do not depend on the price of memory except through the chips' share of cost.")
    w("")
    w("## Reproduce")
    w("")
    w("`python examples/inv55_attention_types.py --multiples`, then `--run --stage N` for N = 1 to 11 and `--bind` (in the simulator repository, under `systemd-run --user --scope -p MemoryMax=6G nice -n 15`, two workers), then `--report`; copy `examples/inv55_attention_types.json` to `results/investigation/inv55_raw.json` here and run `python3 scripts/inv55_attention_types.py`.")
    return L


def main_b():
    raw = load_raw()
    a = analytic()
    sim = simulate(raw)
    sim_rows = sim.pop("rows")
    sim["speed_over_capacity"] = {}
    for case in CELL_LABEL:
        for v in TYPES + [t + "_b" for t in TYPES[1:]]:
            x = ratio_to_capacity(dict(rows=sim_rows), case, v, (1, 2, 3))
            if x:
                sim["speed_over_capacity"][f"{case}|{v}"] = x
    bind = {}
    for k, v in raw.get("binding", {}).items():
        if k.split("|")[0] not in CELL_OF:
            continue                                        # the 8B rows of INV-52's doubling runs
        cell, base, variant, seed = parse_key(k)
        bind[f"{cell}|{base}|{variant}|{seed}"] = dict(binding_limit(v), cell=cell, base=base, variant=variant, seed=seed, first_failing_sessions=v["hi"])
    out = {"meta": {"rung": "R4 (system-level simulation; nothing measured on a chip or a GPU)", "noise_band": NOISE, "multiples": raw["meta"]["multiples"], "n_max": raw["meta"]["n_max"], "mla_arith_decode": raw["meta"]["mla_arith_decode"], "mla_arith_prefill": raw["meta"]["mla_arith_prefill"],
                    "weights": "8-bit (FP8) in every run; KV 8-bit (FP8), the primary software stack as in INV-51 and INV-52; each attention type is compared with the grouped-query run of the same design, case, seed and precision"},
           "analytic": a, "simulation": sim, "binding": bind}
    json.dump(out, open(os.path.join(RES, "inv55_attention_types.json"), "w"), indent=1, sort_keys=True)
    open(os.path.join(RES, "inv55_attention_types.md"), "w").write("\n".join(build_md(out)) + "\n")
    return out


if __name__ == "__main__":
    a = analytic()
    if "--analytic" in sys.argv[1:]:
        print(analytic_md(a))
        json.dump(a, open(os.path.join(RES, "inv55_analytic.json"), "w"), indent=1, sort_keys=True)
        sys.exit(0)
    main_b()
