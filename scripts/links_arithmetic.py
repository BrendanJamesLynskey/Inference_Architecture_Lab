#!/usr/bin/env python3
"""LINKS (RQ-30): are high-speed chip-to-chip links required? The arithmetic, from stated inputs.

Arithmetic only: no simulation is run and nothing is measured. Every figure is computed here from the inputs below, each marked with where it comes from
(the lab's results, a published specification, or an assumption), and written to `links_arithmetic.json` and `.md`, which the /hardware section reads.

    python3 scripts/links_arithmetic.py

Rung: derived (arithmetic on the lab's inputs). The latency per ring step of each link class is INV-49's table (LINK_STEP_US below, the same as the simulator's `hardware.LINK_LATENCY_US`):
measured for the scale-up switch from the sources named there, judgement for the other classes; the all-reduce latency of an unbuilt chip is not known, so low, middle and high are shown.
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

# INV-49: ONE evidenced link latency per ring step, per link class, as low / middle / high (microseconds). The same table is `hardware.LINK_LATENCY_US` in the simulator
# (Disaggregated_Inference_Sim, src/disagg_sim/hardware.py), and the simulator's ring all-reduce charges 2 (n - 1) steps, so a group of n chips pays 2 (n - 1) times the step:
# 4 chips 6 steps, 7 chips 12, 8 chips 14. Everything below states both the step and the all-reduce it makes. Sources (read 7 Dec 2026):
#   scale-up switch: low 0.17 = 2.3 us for an 8-byte all-reduce on 8 GPUs, a user's tuned best case (NVIDIA developer forum, 24 Nov 2025: "the minimum latency for the same 8-byte
#   test reaches about 2.3 us" on 8x H800 or H200; 14 steps); middle 0.4 = 2.37 us on 4 GB200 for a purpose-built low-latency kernel (arXiv 2607.16100, 17 Jul 2026, "from 11.0 us
#   for NCCL ring to 2.37 us"; 6 steps; the paper's speed-of-light bound is 1.404 us); high 1.8 = the 11.0 us of NCCL's ring on the same 4 GPUs (6 steps).
#   Ethernet scale-up: low 0.4 = "sub-400ns XPU-to-XPU communication latency, including the switch transit time" (a switch maker's release, 15 Jul 2025; a one-way hop);
#   middle and high are judgement. Board SerDes and in package: judgement (no source read gives a collective step time; UCIe's sub-2 ns is a link figure, and an L2 round trip on
#   a GB200 is 0.306 us in the same arXiv paper), bounded between the in-package round trip and the switch value.
LINK_STEP_US = {
    "scale-up-switch": (0.17, 0.4, 1.8),
    "ethernet-scale-up": (0.4, 0.8, 3.0),
    "board-serdes": (0.15, 0.35, 1.0),
    "in-package": (0.15, 0.25, 0.5),
}
LEVELS = ("low", "middle", "high")
REF_N = 4                          # the group of chips the class table is stated for; its ring pays 2 (4 - 1) = 6 steps


def allreduce_us(step_us: float, n: int) -> float:
    """Latency of one ring all-reduce on n chips: 2 (n - 1) steps."""
    return 2 * (n - 1) * step_us


# link classes: one-way bytes/s per chip and the INV-49 latency per ring step
CLASSES = [
    dict(id="d2d", label="In package, die to die (UCIe-class x64 module)", bw=256e9, cls="in-package", basis="256 GB/s: 64 lanes x 32 GT/s (arithmetic); latency judgement (INV-49)"),
    dict(id="preset", label="Scale-up switch, 900 GB/s a chip (NVLink class)", bw=900e9, cls="scale-up-switch", basis="the lab's scale-up preset bandwidth; latency measured (INV-49)"),
    dict(id="serdes", label="Board SerDes, 8 lanes at 112G", bw=100e9, cls="board-serdes", basis="about 12.5 GB/s a lane after coding (arithmetic); latency judgement (INV-49)"),
    dict(id="eth800", label="Ethernet scale-up, 800G port", bw=100e9, cls="ethernet-scale-up", basis="800 Gb/s = 100 GB/s (arithmetic); latency: lower bound read, rest judgement (INV-49)"),
    dict(id="eth400", label="Ethernet, 400G port", bw=50e9, cls="ethernet-scale-up", basis="400 Gb/s = 50 GB/s (arithmetic); latency as the 800G port (INV-49)"),
]
for _c in CLASSES:
    _c["step_us"] = LINK_STEP_US[_c["cls"]]
    _c["alpha"] = allreduce_us(_c["step_us"][1], REF_N) * 1e-6      # the middle value, one all-reduce on 4 chips
BATCHES = (1, 16, 64)

# ---------------------------------------------------------------------------------------------------------------------------- optical and cabled links (LINKS-OPT)
# Figures read on the pages named (7 Dec 2026); vendor figures are the vendors' own claims, not measurements. Unknowns are marked and not filled.
RACK_CHIPS = 71                    # chips of a speed-first rack: 10 stages of 7 chips and a spare (INV-46)
RACK_KW = 32.5                     # provisioned power of that rack, kW (INV-46)
SPEED_CHIPS_FP8 = 224              # speed-first 70B FP8 cluster (INV-47)
SPEED_TPOT_MS = 28.5               # median time per token of that cluster at its knee, interactive turns (INV-47)
SPEED_SESSIONS = 229               # sessions in flight at the knee (INV-47)
SPEED_TASK_S = 130.0               # median task time at the knee (INV-47)
SPEED_TASK_KJ = 12.6               # energy per successful task at the knee (INV-47)
SPEED_USD_H = 351.0                # cluster price per hour (INV-47)
COPPER_M = {"passive DAC at 224G a lane": (1.3, "up to 1.3 m, a cable maker's data sheet"), "active copper cable (ACC)": (2.5, "1.2 to 2.5 m, the same sheet"),
            "active electrical cable (AEC)": (None, "beyond 2.5 m, the same sheet gives no upper limit")}
PJ_CPO_AIM = 3.0                   # co-packaged optics target, pJ/bit (an EDA vendor's article: "aiming for 3 pJ/bit"); an aim, not a measurement
PJ_PLUG_NOW = 8.0                  # pluggable optics today, pJ/bit (the same article: "the current 8 pJ/bit")
W_CPO_800G = 5.5                   # co-packaged optics, W per 800G port (a switch-silicon vendor's claim, quoted on an APNIC blog page)
W_PLUG_800G = 15.0                 # equivalent pluggable module, W per 800G port (same claim)
W_PLUG_NVD = 30.0                  # pluggable, "often 30W per interface" (a GPU vendor's engineering blog, 18 Aug 2025; port speed not stated for that figure)
DSP_NS = (60.0, 90.0)              # latency removed per direction by taking the DSP out of a pluggable module (an operator's published paper)
FIBRE_NS_PER_M = 5.0               # light in glass, about 1/(c/1.47): physics, not a source
PORT_GBPS = 800.0                  # one optical port
INGROUP_LINK_GBS = 450.0           # the link the lab costs per chip (section 7 above)
FIBRE_PAIR_PJ = (PJ_CPO_AIM, W_PLUG_800G / PORT_GBPS * 1e3)   # low and high pJ/bit used below: 3 and 18.75 (15 W over 800 Gb/s)
POOL_TB, POOL_HOSTS = 32.0, 16     # an optically attached memory pool: 32 TB shared by 16 hosts (a vendor's claim, read in an arXiv abstract)
POOL_NS = 350.0                    # the vendor's sub-350 ns access target (search summary: not read on a page)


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
        row = dict(id=c["id"], label=c["label"], bw_gbs=c["bw"] / 1e9, alpha_us=c["alpha"] * 1e6, step_us=c["step_us"][1], step_us_low_high=[c["step_us"][0], c["step_us"][2]], basis=c["basis"], by_batch={})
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
        for lv, step in zip(LEVELS, LINK_STEP_US["scale-up-switch"]):
            comm = 0.0 if n == 1 else ar["70b"] * allreduce_us(step, n) * 1e-6 * 1e3
            row[f"tokens_s_{lv}"] = 1e3 / (mem_ms + comm)
            row[f"comm_ms_{lv}"] = comm
        cho.append(row)
    d["chosen"] = dict(rows=cho, ceiling_tokens_s={lv: 1 / (ar["70b"] * allreduce_us(st, REF_N) * 1e-6) for lv, st in zip(LEVELS, LINK_STEP_US["scale-up-switch"])}, step_us=dict(zip(LEVELS, LINK_STEP_US["scale-up-switch"])), ref_chips=REF_N, kv_gb_one_session=10.65)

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
    for lv, step in zip(LEVELS, LINK_STEP_US["scale-up-switch"]):
        bw = INGROUP_LINK_GBS * 1e9
        alpha = allreduce_us(step, chips_per_stage) * 1e-6
        one = alpha + 64 * m70["d"] * 2 * ring(chips_per_stage) / bw
        cases.append(dict(label=f"{lv}: {step:g} us a step, {allreduce_us(step, chips_per_stage):.1f} us an all-reduce on {chips_per_stage} chips", level=lv, step_us=step, bw_gbs=bw / 1e9, alpha_us=alpha * 1e6, allreduce_us=one * 1e6, four_us=4 * one * 1e6))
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

    # 8. optical and cabled links: which hops leave the rack, what optics adds in energy and time (LINKS-OPT)
    stage_chips = 7
    stages = SPEED_CHIPS_FP8 // stage_chips
    per_rack_stages = RACK_CHIPS // stage_chips
    racks = math.ceil(stages / per_rack_stages)
    cross = racks - 1
    bits_hop = m70["d"] * 2 * 8                       # one token's activation vector across one stage boundary, bits
    e_hop_j = [bits_hop * pj * 1e-12 for pj in FIBRE_PAIR_PJ]
    ser_ns = bits_hop / (PORT_GBPS * 1e9) * 1e9       # serialising it on one 800G port
    ser64_us = 64 * bits_hop / (PORT_GBPS * 1e9) * 1e6
    lo_ns = 10 * FIBRE_NS_PER_M + 0 + ser_ns          # 10 m of fibre, a linear or co-packaged link (module latency not read: lower bound 0), serialisation
    hi_ns = 50 * FIBRE_NS_PER_M + DSP_NS[1] + ser_ns  # 50 m of fibre, a DSP module at the high end of the paper's saving
    hop = dict(stage_chips=stage_chips, stages=stages, stages_per_rack=per_rack_stages, racks=racks, cross_rack_hops=cross, hops_all=stages - 1, bits_per_hop=bits_hop,
               e_hop_uj_low=e_hop_j[0] * 1e6, e_hop_uj_high=e_hop_j[1] * 1e6, e_token_uj_low=cross * e_hop_j[0] * 1e6, e_token_uj_high=cross * e_hop_j[1] * 1e6,
               serialise_ns=ser_ns, serialise_batch64_us=ser64_us, hop_ns_low=lo_ns, hop_ns_high=hi_ns, token_us_low=cross * lo_ns / 1e3, token_us_high=cross * hi_ns / 1e3,
               token_share_low=cross * lo_ns * 1e-9 / (SPEED_TPOT_MS * 1e-3), token_share_high=cross * hi_ns * 1e-9 / (SPEED_TPOT_MS * 1e-3),
               token_batch64_us=cross * (ser64_us + 50 * FIBRE_NS_PER_M / 1e3 + DSP_NS[1] / 1e3), tpot_ms=SPEED_TPOT_MS)
    hop["token_batch64_share"] = hop["token_batch64_us"] * 1e-6 / (SPEED_TPOT_MS * 1e-3)
    mods = 2 * cross                                   # one 800G link a boundary, a module at each end
    w_lo, w_hi = W_CPO_800G, W_PLUG_NVD
    rack = dict(modules=mods, modules_per_rack_max=2, w_low=mods * w_lo, w_high=mods * w_hi, rack_w_low=2 * w_lo, rack_w_high=2 * w_hi,
                rack_share_low=2 * w_lo / (RACK_KW * 1e3), rack_share_high=2 * w_hi / (RACK_KW * 1e3), rack_share_high_x4=8 * w_hi / (RACK_KW * 1e3),
                task_j_low=mods * w_lo * SPEED_TASK_S / SPEED_SESSIONS, task_j_high=mods * w_hi * SPEED_TASK_S / SPEED_SESSIONS, task_kj=SPEED_TASK_KJ)
    rack["task_share_low"] = rack["task_j_low"] / (SPEED_TASK_KJ * 1e3)
    rack["task_share_high"] = rack["task_j_high"] / (SPEED_TASK_KJ * 1e3)
    life_h = 3 * 365 * 24                              # assumption: a three-year life
    one_pct_usd_h = 0.01 * SPEED_USD_H
    rack.update(one_pct_usd_h=one_pct_usd_h, one_pct_module_usd=one_pct_usd_h / mods * life_h, life_h=life_h, usd_h=SPEED_USD_H)
    # optics inside a tensor group (7 chips): the ring has 2(N-1) steps, each across an optical link
    steps = int(2 * (stage_chips - 1))
    add_lo, add_hi = (2 * FIBRE_NS_PER_M + 0), (2 * FIBRE_NS_PER_M + DSP_NS[1])
    grp = dict(ring_steps=steps, step_ns_low=add_lo, step_ns_high=add_hi, allreduce_us_low=steps * add_lo / 1e3, allreduce_us_high=steps * add_hi / 1e3,
               budget_us=5.0, share_low=steps * add_lo / 1e3 / 5.0, share_high=steps * add_hi / 1e3 / 5.0,
               token_us_low=ar["70b"] * steps * add_lo / 1e3, token_us_high=ar["70b"] * steps * add_hi / 1e3,
               link_w_low=2 * INGROUP_LINK_GBS * 8e9 * FIBRE_PAIR_PJ[0] * 1e-12, link_w_high=2 * INGROUP_LINK_GBS * 8e9 * FIBRE_PAIR_PJ[1] * 1e-12, chip_w=RACK_KW * 1e3 / RACK_CHIPS)
    grp["chip_share_low"], grp["chip_share_high"] = grp["link_w_low"] / grp["chip_w"], grp["link_w_high"] / grp["chip_w"]
    grp["rack_kw_low"], grp["rack_kw_high"] = grp["link_w_low"] * RACK_CHIPS / 1e3, grp["link_w_high"] * RACK_CHIPS / 1e3
    # KV pool and disaggregation over optics: bulk transfer, so bandwidth decides and latency does not
    kv_chip_gb = kv65 / 3
    pool = dict(tb=POOL_TB, hosts=POOL_HOSTS, tb_per_host=POOL_TB / POOL_HOSTS, sessions_per_host=POOL_TB / POOL_HOSTS * 1e3 / kv65, sessions_pool=POOL_TB * 1e3 / kv65,
                held_on_chip=sessions, kv_gb=kv65, kv_chip_gb=kv_chip_gb, ns=POOL_NS)
    pool["xfer_ms"] = {str(g): kv_chip_gb / g * 1e3 for g in (50.0, 100.0, 900.0)}      # a 400G port, an 800G port, 7.2 Tb/s
    pool["xfer_pcie_ms"] = kv_chip_gb * 1e9 / PCIE5 * 1e3
    pool["latency_share_of_xfer_900"] = POOL_NS * 1e-9 / (kv_chip_gb / 900.0)
    d["optical"] = dict(copper={k: dict(max_m=v[0], note=v[1]) for k, v in COPPER_M.items()}, pj=dict(cpo_aim=PJ_CPO_AIM, plug_now=PJ_PLUG_NOW, low=FIBRE_PAIR_PJ[0], high=FIBRE_PAIR_PJ[1]),
                        w=dict(cpo_800g=W_CPO_800G, plug_800g=W_PLUG_800G, plug_30=W_PLUG_NVD), dsp_ns=list(DSP_NS), fibre_ns_per_m=FIBRE_NS_PER_M, hop=hop, rack=rack, group=grp, pool=pool)
    return d


def md(d):
    L = ["# LINKS (RQ-30): are chip-to-chip links required?\n",
         "Arithmetic from stated inputs, generated by `scripts/links_arithmetic.py`; nothing is simulated or measured. The latency per ring step of each link class is INV-49's table (LINK_STEP_US in the script, the same as the simulator's): measured for the scale-up switch, judgement for the others; an all-reduce on n chips pays 2 (n - 1) steps.\n",
         "## Chips forced by the lab's 65% rule (weights over 0.65 x memory)\n", "| chip | Llama-3-8B BF16 / FP8 | Llama-3-70B BF16 / FP8 | Mixtral-8x7B BF16 / FP8 |", "|---|---|---|---|"]
    for ck, rows in d["fit"]["rule"].items():
        L.append(f"| {CHIPS[ck]['label']} | " + " | ".join(f"{rows[m]['bf16']} / {rows[m]['fp8']}" for m in ("8b", "70b", "mixtral")) + " |")
    L += ["", "## Decode: share of a 30 ms token spent in all-reduces (70B, 4 chips, 160 all-reduces)\n", "| link class | GB/s | middle latency per ring step (us); all-reduce on 4 chips (us) | batch 1 | batch 16 | batch 64 |", "|---|---|---|---|---|---|"]
    for r in d["tp"]["classes"]:
        L.append(f"| {r['label']} | {r['bw_gbs']:.0f} | {r['step_us']:g}; {r['alpha_us']:g} | " + " | ".join(f"{r['by_batch'][str(b)]['ms']:.2f} ms ({r['by_batch'][str(b)]['share'] * 100:.1f}%)" for b in BATCHES) + " |")
    L += ["", "## Prefill", ""]
    for k, p in d["prefill"].items():
        L.append(f"- {k}: {p['chips']} chips, {p['bytes_per_token'] / 1e6:.2f} MB a token a chip, compute {p['compute_us']:.0f} us a token; {p['overlapped_gbs']:.0f} GB/s overlapped, {p['unoverlapped_gbs']:.0f} GB/s not overlapped.")
    L += ["", "## KV hand-off (70B, 65,000 tokens)", ""]
    for r in d["disagg"]["rows"]:
        L.append(f"- {r['method']}: {r['rate_gbs']:.1f} GB/s into the decode instance.")
    o = d["optical"]
    h, k, g, po = o["hop"], o["rack"], o["group"], o["pool"]
    L += ["", "## Optical and cabled links (70B FP8 speed-first cluster, 224 chips)", "",
          f"- Stages {h['stages']} of {h['stage_chips']} chips, {h['stages_per_rack']} stages a rack, {h['racks']} racks: {h['cross_rack_hops']} of {h['hops_all']} pipeline hops a token leave the rack.",
          f"- Energy: {h['e_hop_uj_low']:.2f} to {h['e_hop_uj_high']:.2f} uJ a hop ({o['pj']['low']:g} to {o['pj']['high']:.2f} pJ/bit), {h['e_token_uj_low']:.1f} to {h['e_token_uj_high']:.1f} uJ a token across the racks.",
          f"- Time: {h['hop_ns_low']:.0f} to {h['hop_ns_high']:.0f} ns a hop, {h['token_us_low']:.2f} to {h['token_us_high']:.2f} us a token ({h['token_share_low'] * 100:.4f}% to {h['token_share_high'] * 100:.4f}% of {h['tpot_ms']} ms); {h['token_batch64_us']:.0f} us at a batch of 64.",
          f"- Power: {k['rack_w_low']:.0f} to {k['rack_w_high']:.0f} W a rack ({k['rack_share_low'] * 100:.2f}% to {k['rack_share_high'] * 100:.2f}% of 32.5 kW); {k['task_j_low']:.0f} to {k['task_j_high']:.0f} J a task ({k['task_share_low'] * 100:.2f}% to {k['task_share_high'] * 100:.2f}% of 12.6 kJ).",
          f"- Optics inside a 7-chip tensor group: {g['allreduce_us_low']:.2f} to {g['allreduce_us_high']:.2f} us more an all-reduce ({g['share_low'] * 100:.0f}% to {g['share_high'] * 100:.0f}% of the 5 us budget), {g['link_w_low']:.0f} to {g['link_w_high']:.0f} W a chip.",
          f"- KV pool: {po['tb_per_host']:.0f} TB a host is {po['sessions_per_host']:.0f} sessions against {po['held_on_chip']} held on chip; {po['kv_chip_gb']:.2f} GB a chip moves in {po['xfer_ms']['50.0']:.0f} ms on a 400G port.", ""]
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
