#!/usr/bin/env python3
"""INV-55: other attention types and what they do to the memory limit. Post-processing and arithmetic only; no simulation is run here.

Reads `results/investigation/inv55_raw.json` (a copy of the simulator's `examples/inv55_attention_types.json`, written by
`examples/inv55_attention_types.py --report`) and writes `inv55_attention_types.json` and `.md`.

    python3 scripts/inv55_attention_types.py            # analytic table (always) and, when inv55_raw.json exists, the simulator comparison
    python3 scripts/inv55_attention_types.py --analytic # analytic table only (written before any simulator run, with the expectations)

Part A, analytic: bytes of KV a token stores and attention arithmetic per decode token, from public model configurations (every shape's source is in `SHAPES`).
Part B, simulator (R4, nothing measured on hardware): the Llama-3-70B body with each attention type's KV bytes, at 8-bit weights and 8-bit KV in every run, against the
grouped-query reference at the same precision.
"""
import json
import math
import os
import sys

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
         source="window range from the lab's book notes, section 3.3; the released windows are Mistral-7B's 4,096 (arXiv:2310.06825) and Gemma 3's 1,024 in five of every six layers (arXiv:2503.19786); 8K and 32K are the study's assumed range"),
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


def index(raw):
    ix = {}
    for r in raw["rows"]:
        ix[(r["cell_key"], r["base"], r["variant"], r["seed"])] = r
    return ix


def cmp_block(ix, cell, base, variant):
    """Cost per task of (cell, base, variant) against the grouped-query run of the same base, cell and seed (same precision); None if no reference."""
    seeds = sorted(s for (c, b, v, s) in ix if (c, b, v) == (cell, base, variant))
    ratios, rows = [], []
    for s in seeds:
        r, ref = ix[(cell, base, variant, s)], ix.get((cell, base, "gqa", s))
        if ref is None or r.get("usd_per_task") is None or ref.get("usd_per_task") is None:
            continue
        ratios.append(r["usd_per_task"] / ref["usd_per_task"])
        rows.append((s, r, ref))
    if not ratios:
        return None
    r1, ref1 = rows[0][1], rows[0][2]
    return {"seeds": len(ratios), "cost_ratio": gm(ratios), "ratio_min": min(ratios), "ratio_max": max(ratios), "usd_per_task": gm([r["usd_per_task"] for _, r, _ in rows]),
            "usd_per_task_reference": gm([f["usd_per_task"] for _, _, f in rows]), "sessions": gm([r["sessions_in_progress"] for _, r, _ in rows]),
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
            refs[f"{cell}|{base}"] = {"usd_per_task": r["usd_per_task"], "sessions": r["sessions_in_progress"], "chips_per_instance": r.get("chips_per_instance"),
                                      "tok_s_user": r.get("light_tok_s_user_p50"), "ttft_p50_s": r.get("light_ttft_p50_s")}
    return {"comparisons": out, "references": refs}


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
    return {"base": base, "gains": gains, "named": best if gains[best] >= 0.02 else None, "regains_target": regain}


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
        row = [TYPE_LABEL[v]]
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


def main_b():
    raw = load_raw()
    a = analytic()
    sim = simulate(raw)
    bind = {}
    for k, v in raw.get("binding", {}).items():
        if k.split("|")[0] not in CELL_OF:
            continue                                        # the 8B rows of INV-52's doubling runs
        cell, base, variant, seed = parse_key(k)
        bind[f"{cell}|{base}|{variant}|{seed}"] = dict(binding_limit(v), cell=cell, base=base, variant=variant, seed=seed, first_failing_sessions=v["hi"])
    out = {"meta": {"rung": "R4 (system-level simulation; nothing measured on a chip or a GPU)", "noise_band": NOISE, "multiples": raw["meta"]["multiples"], "n_max": raw["meta"]["n_max"],
                    "weights": "8-bit (FP8) in every run; KV 8-bit (INV-06's stack); each attention type is compared with the grouped-query run of the same design, case, seed and precision"},
           "analytic": a, "simulation": sim, "binding": bind}
    json.dump(out, open(os.path.join(RES, "inv55_attention_types.json"), "w"), indent=1, sort_keys=True)
    return out


if __name__ == "__main__":
    a = analytic()
    if "--analytic" in sys.argv[1:]:
        print(analytic_md(a))
        json.dump(a, open(os.path.join(RES, "inv55_analytic.json"), "w"), indent=1, sort_keys=True)
        sys.exit(0)
    main_b()
