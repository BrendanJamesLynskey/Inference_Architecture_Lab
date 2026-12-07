#!/usr/bin/env python3
"""LINKS (RQ-30): are high-speed chip-to-chip links required? The arithmetic, from stated inputs.

Arithmetic only: no simulation is run and nothing is measured. Every figure is computed here from the inputs below, each marked with where it comes from
(the lab's results, a published specification, or an assumption), and written to `links_arithmetic.json` and `.md`, which the /hardware section reads.

    python3 scripts/links_arithmetic.py

Rung: derived (arithmetic on the lab's inputs). The per-hop latencies of each link class are assumptions, not published figures: the all-reduce latency of a
real part is not in any source the lab read, so the section shows what a latency would have to be, and the table of link classes shows what happens at the assumed one.
"""
import json
import math
import os

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "links_arithmetic.json")
OUT_MD = os.path.join(RES, "links_arithmetic.md")

# ---------------------------------------------------------------------------------------------------------------------------- inputs
TOKEN_S = 0.030                    # decode latency target per token (lab, assumed)
FIRST_S = 2.0                      # first-token target (lab, assumed)
COMM_SHARE = 0.10                  # most of a token the links may take (assumption)
RULE = 0.65                        # the lab's rule: the heaviest stage within 65% of weight memory (decision 9, INV-08)
CHUNK = 2048                       # prefill chunk, tokens (assumption)
UTIL = 0.5                         # share of peak compute reached in prefill (assumption)
PEAK = 1000e12                     # logic die, BF16 FLOP/s (lab, INV-08)
CYCLE_S = 15.0                     # an agent call cycle: about 8 s of model time plus the tool wait (INV-23: model time 8.1 s, tool share 46%)
PCIE5 = 64e9                       # PCIe Gen5 x16 per direction, bytes/s (arithmetic: 32 GT/s x 16 / 8; lab's host link)

MODEL = {   # d_model, layers, weights GB at BF16 and FP8 (the lab's table), KV bytes per token at FP8 (decision 4), parameters (billions)
    "8b": dict(name="Llama-3-8B", d=4096, layers=32, bf16=16.1, fp8=8.0, kv=65536, params=8.03e9),
    "70b": dict(name="Llama-3-70B", d=8192, layers=80, bf16=141.1, fp8=70.6, kv=163840, params=70.6e9, kv_heads=8),
    "mixtral": dict(name="Mixtral-8x7B", d=4096, layers=32, bf16=93.4, fp8=46.7, kv=65536, params=46.7e9),
}
CHIPS = {   # name: memory GB, bandwidth bytes/s (lab, INV-08 and INV-27)
    "hbm4": dict(label="Four-stack HBM chip (capacity-first)", mem=96.0, bw=4.8e12),
    "hbm1": dict(label="One-stack HBM chip", mem=24.0, bw=1.2e12),
    "lp8": dict(label="LPDDR5X chip, 8 channels", mem=256.0, bw=1.09e12),
    "lp4": dict(label="LPDDR5X chip, 4 channels", mem=128.0, bw=0.61e12),
}
SRAM_CHIPS = {"8b": (24, 32), "70b": (280, 560), "mixtral": (112, 192)}     # BF16 chip counts from the lab's rule (decision 9, INV-08)
SRAM_BW = 40e12                    # bytes/s of one 1 GiB SRAM chip (lab, INV-08: 40 TB/s per GiB)
SRAM_STAGES_70B = 40               # pipeline stages of the 70B instance (INV-18)
LP8_CHIPS_70B = 8                  # chips per instance the lab found for 70B on the 8-channel LPDDR5X chip (INV-26)

# link classes: one-way bytes/s per chip and an assumed latency of one small, synchronised all-reduce step (not a wire hop)
CLASSES = [
    dict(id="d2d", label="In package, die to die (UCIe-class x64 module)", bw=256e9, alpha=0.5e-6, basis="256 GB/s: 64 lanes x 32 GT/s (arithmetic); latency assumed"),
    dict(id="preset", label="Lab preset: 900 GB/s a chip", bw=900e9, alpha=8e-6, basis="the lab's scale-up preset, illustrative and not varied (decision 9); latency assumed"),
    dict(id="serdes", label="Board SerDes, 8 lanes at 112G", bw=100e9, alpha=3e-6, basis="about 12.5 GB/s a lane after coding (arithmetic); latency assumed"),
    dict(id="eth800", label="Ethernet scale-up, 800G port", bw=100e9, alpha=10e-6, basis="800 Gb/s = 100 GB/s (arithmetic); latency assumed"),
    dict(id="eth400", label="Ethernet, 400G port", bw=50e9, alpha=10e-6, basis="400 Gb/s = 50 GB/s (arithmetic); latency assumed"),
]
BATCHES = (1, 16, 64)


def ring(n):
    return 2 * (n - 1) / n


def chips_for(w_gb, chip):
    return math.ceil(w_gb / (RULE * CHIPS[chip]["mem"]))


def build():
    d = {"inputs": dict(token_ms=TOKEN_S * 1e3, first_s=FIRST_S, comm_share=COMM_SHARE, rule=RULE, chunk=CHUNK, util=UTIL, cycle_s=CYCLE_S),
         "models": {k: dict(v) for k, v in MODEL.items()}, "chips": CHIPS, "classes": CLASSES}
    m70, m8, mx = MODEL["70b"], MODEL["8b"], MODEL["mixtral"]

    # 1. does it fit one package? chips by the lab's rule, FP8 and BF16
    fit = {}
    for ck in ("hbm4", "hbm1"):
        fit[ck] = {mk: dict(bf16=chips_for(m["bf16"], ck), fp8=chips_for(m["fp8"], ck)) for mk, m in MODEL.items()}
    lp = {}
    for ck in ("lp8", "lp4"):
        c = CHIPS[ck]
        lp[ck] = {mk: dict(cap_chips=chips_for(m["fp8"], ck), weights_ms=m["fp8"] * 1e9 / c["bw"] * 1e3, speed_chips=math.ceil(m["fp8"] * 1e9 / (c["bw"] * TOKEN_S))) for mk, m in MODEL.items()}
    d["fit"] = dict(rule=fit, lpddr=lp, sram=SRAM_CHIPS, lp8_chips_70b=LP8_CHIPS_70B, sram_stages_70b=SRAM_STAGES_70B,
                    weights_ms_70b_four_stack_chip=m70["fp8"] * 1e9 / CHIPS["hbm4"]["bw"] * 1e3)

    # 2. tensor parallelism: all-reduces per decode step and what each must carry
    ar = {"70b": 2 * m70["layers"], "8b": 2 * m8["layers"], "mixtral": 2 * mx["layers"]}
    budget = {"70b": COMM_SHARE * TOKEN_S / ar["70b"], "8b": COMM_SHARE * TOKEN_S / ar["8b"], "mixtral": COMM_SHARE * TOKEN_S / (2 * ar["mixtral"])}
    msg = {B: B * m70["d"] * 2 for B in (1, 16, 64, 256)}
    tp = {"allreduces": ar, "budget_us": {k: v * 1e6 for k, v in budget.items()}, "message_b": msg, "rows": []}
    for B in (1, 16, 64, 256):
        per_chip = {n: msg[B] * ring(n) for n in (2, 4, 8)}
        tp["rows"].append(dict(batch=B, message_b=msg[B], per_chip_b={str(n): v for n, v in per_chip.items()}, step_b={str(n): v * ar["70b"] for n, v in per_chip.items()},
                               rate_gbs_n4=per_chip[4] * ar["70b"] / (COMM_SHARE * TOKEN_S) / 1e9))
    cls_rows = []
    for c in CLASSES:
        row = dict(id=c["id"], label=c["label"], bw_gbs=c["bw"] / 1e9, alpha_us=c["alpha"] * 1e6, basis=c["basis"], by_batch={})
        for B in BATCHES:
            t = ar["70b"] * (c["alpha"] + msg[B] * ring(4) / c["bw"])
            row["by_batch"][str(B)] = dict(ms=t * 1e3, share=t / TOKEN_S)
        cls_rows.append(row)
    tp["classes"] = cls_rows
    d["tp"] = tp

    # 3. prefill (bandwidth) and decode ceiling
    pre = {}
    for n, tag in ((3, "bf16"), (2, "fp8")):
        w = m70[tag if tag == "bf16" else "fp8"] * 1e9
        per_tok = ar["70b"] * m70["d"] * 2 * ring(n)
        comp = 2 * (w / (2 if tag == "bf16" else 1)) / n / (UTIL * PEAK)      # 2 FLOP per parameter per token, split over n chips
        pre[tag] = dict(chips=n, bytes_per_token=per_tok, compute_us=comp * 1e6, overlapped_gbs=per_tok / comp / 1e9, unoverlapped_gbs=per_tok / (COMM_SHARE * comp) / 1e9,
                        chunk_bytes_gb=per_tok * CHUNK / 1e9, chunk_compute_s=comp * CHUNK)
    d["prefill"] = pre
    cho = []
    for n in (1, 2, 4, 8):
        mem_ms = (m70["fp8"] + 10.65) / n / (CHIPS["hbm4"]["bw"] / 1e9) * 1e3
        row = dict(chips=n, memory_ms=mem_ms)
        for a_us in (3, 8):
            comm = 0.0 if n == 1 else ar["70b"] * a_us * 1e-6 * 1e3
            row[f"tokens_s_alpha{a_us}"] = 1e3 / (mem_ms + comm)
            row[f"comm_ms_alpha{a_us}"] = comm
        cho.append(row)
    d["chosen"] = dict(rows=cho, ceiling_tokens_s={str(a): 1 / (ar["70b"] * a * 1e-6) for a in (3, 8)}, kv_gb_one_session=10.65)

    # 4. pipeline hops and mixture-of-experts all-to-all
    act = m70["d"] * 2
    hops = SRAM_STAGES_70B - 1
    d["pipeline"] = dict(act_kib=act / 1024, hop64_mb=64 * act / 1e6, stage80_hops=80 - 1, ms_at_25gbs=79 * 64 * act / 25e9 * 1e3, ms_at_100gbs=79 * 64 * act / 100e9 * 1e3,
                         prefill_hop_mb=CHUNK * act / 1e6, prefill_hop_ms_at_100gbs=CHUNK * act / 100e9 * 1e3, hops_40=hops)
    a2a = (64 / 2) * 2 * mx["d"] * 2 * (1 / 2)      # per chip per all-to-all at B=64 over 2 chips: (B/N) x 2 copies x d x 2 B x (N-1)/N
    d["moe"] = dict(per_alltoall_kb=a2a / 1e3, step_mb=a2a * 64 / 1e6, step_mb_imbalanced=a2a * 64 * 1.2 / 1e6, collectives=128, alltoalls=64)

    # 5. the speed-first (SRAM) stage
    chips_per_stage = 7
    stage_w = m70["fp8"] * 1e9 / SRAM_STAGES_70B / chips_per_stage
    stage_compute_us = stage_w / SRAM_BW * 1e6
    cases = []
    for lbl, bw, alpha in (("450 GB/s, 2 us", 450e9, 2e-6), ("900 GB/s, 8 us", 900e9, 8e-6), ("100 GB/s, 3 us", 100e9, 3e-6)):
        one = alpha + 64 * m70["d"] * 2 * ring(chips_per_stage) / bw
        cases.append(dict(label=lbl, bw_gbs=bw / 1e9, alpha_us=alpha * 1e6, allreduce_us=one * 1e6, four_us=4 * one * 1e6))
    d["sram_stage"] = dict(chips_per_stage=chips_per_stage, stages=SRAM_STAGES_70B, stage_compute_us=stage_compute_us, allreduces_per_stage=4, cases=cases,
                           ratio_low=min(c["four_us"] for c in cases) / stage_compute_us, ratio_high=max(c["four_us"] for c in cases) / stage_compute_us)

    # 6. disaggregated prefill and decode: KV hand-off
    kvb = {mk: MODEL[mk]["kv"] for mk in MODEL}
    sizes = {mk: {str(n): kvb[mk] * n / 1e9 for n in (27000, 65000, 1950)} for mk in MODEL}
    kv65 = sizes["70b"]["65000"]
    def pre_flops(n):
        return 2 * m70["params"] * n + 2 * m70["layers"] * m70["d"] * n * n
    pre_s_1chip = pre_flops(65000) / (UTIL * PEAK)
    pre_s_3 = pre_s_1chip / 3
    dis = dict(kv_gb=sizes, prefill_flop_65k=pre_flops(65000), prefill_s_1chip_65k=pre_s_1chip, prefill_s_3chips_65k=pre_s_3,
               prefill_chips_for_2s=math.ceil(pre_s_1chip / FIRST_S), prefill_s_1chip_27k=pre_flops(27000) / (UTIL * PEAK))
    dis["rows"] = [
        dict(method="Streamed layer by layer during prefill, prefill on a 3-chip instance", budget_s=pre_s_3, rate_gbs=kv65 / pre_s_3, per_chip_gbs=kv65 / pre_s_3 / 3),
        dict(method="Streamed from a prefill pool that finishes in 2 s", budget_s=FIRST_S, rate_gbs=kv65 / FIRST_S, per_chip_gbs=kv65 / FIRST_S / 3),
        dict(method="Whole KV moved after prefill, within 10% of a 2 s first token", budget_s=0.1 * FIRST_S, rate_gbs=kv65 / (0.1 * FIRST_S), per_chip_gbs=kv65 / (0.1 * FIRST_S) / 3),
        dict(method="Whole KV moved after prefill, within 25% of a 2 s first token", budget_s=0.25 * FIRST_S, rate_gbs=kv65 / (0.25 * FIRST_S), per_chip_gbs=kv65 / (0.25 * FIRST_S) / 3),
    ]
    sessions = 16                                                          # sessions a 3-chip four-stack 70B instance holds on the 65,000-token trace (INV-08)
    park_each_way_s = kv65 / 3 * 1e9 / PCIE5
    dis.update(park_each_way_ms=park_each_way_s * 1e3, one_400g_s=kv65 / 50, gen5_s=kv65 * 1e9 / PCIE5, gen6_s=kv65 * 1e9 / 128e9,
               standing_kept_gbs=sessions * sizes["70b"]["1950"] / CYCLE_S, standing_reloaded_gbs=sessions * kv65 / CYCLE_S, standing_reloaded_5s_gbs=sessions * kv65 / 5,
               sessions=sessions, ingest_share_hbm4=kv65 / 0.2 * 1e9 / CHIPS["hbm4"]["bw"], ingest_share_lp8=kv65 / 0.2 * 1e9 / CHIPS["lp8"]["bw"],
               energy_j_per_transfer=kv65 * 8e9 * 5e-12)
    d["disagg"] = dis

    # 7. the cost of a link on the chip (lab's 5 pJ/bit; public 112G figures are lower)
    lanes = math.ceil(450e9 * 8 / 100e9)
    d["link_cost"] = dict(gbs=450, lanes_112g=lanes, signal_balls=lanes * 4, balls_with_ground=lanes * 8, power_w_5pj=2 * 450e9 * 8 * 5e-12, power_w_15pj=2 * 450e9 * 8 * 1.5e-12,
                          lp8_interface_w=1.09e12 * 8 * 5e-12, gb10_balls=2970)
    return d


def md(d):
    L = ["# LINKS (RQ-30): are chip-to-chip links required?\n",
         "Arithmetic from stated inputs, generated by `scripts/links_arithmetic.py`; nothing is simulated or measured. The latency of each link class is an assumption: see the script.\n",
         "## Chips forced by the lab's 65% rule (weights over 0.65 x memory)\n", "| chip | Llama-3-8B BF16 / FP8 | Llama-3-70B BF16 / FP8 | Mixtral-8x7B BF16 / FP8 |", "|---|---|---|---|"]
    for ck, rows in d["fit"]["rule"].items():
        L.append(f"| {CHIPS[ck]['label']} | " + " | ".join(f"{rows[m]['bf16']} / {rows[m]['fp8']}" for m in ("8b", "70b", "mixtral")) + " |")
    L += ["", "## Decode: share of a 30 ms token spent in all-reduces (70B, 4 chips, 160 all-reduces)\n", "| link class | GB/s | assumed latency (us) | batch 1 | batch 16 | batch 64 |", "|---|---|---|---|---|---|"]
    for r in d["tp"]["classes"]:
        L.append(f"| {r['label']} | {r['bw_gbs']:.0f} | {r['alpha_us']:g} | " + " | ".join(f"{r['by_batch'][str(b)]['ms']:.2f} ms ({r['by_batch'][str(b)]['share'] * 100:.1f}%)" for b in BATCHES) + " |")
    L += ["", "## Prefill", ""]
    for k, p in d["prefill"].items():
        L.append(f"- {k}: {p['chips']} chips, {p['bytes_per_token'] / 1e6:.2f} MB a token a chip, compute {p['compute_us']:.0f} us a token; {p['overlapped_gbs']:.0f} GB/s overlapped, {p['unoverlapped_gbs']:.0f} GB/s not overlapped.")
    L += ["", "## KV hand-off (70B, 65,000 tokens)", ""]
    for r in d["disagg"]["rows"]:
        L.append(f"- {r['method']}: {r['rate_gbs']:.1f} GB/s into the decode instance.")
    L.append("")
    return "\n".join(L)


def main():
    d = build()
    with open(OUT_JSON, "w") as f:
        json.dump(d, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(OUT_MD, "w") as f:
        f.write(md(d))
    print("wrote", OUT_JSON, OUT_MD)


if __name__ == "__main__":
    main()
