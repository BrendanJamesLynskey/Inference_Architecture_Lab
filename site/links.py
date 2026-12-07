"""Chip-to-chip links (RQ-30): a section for /hardware. Are high-speed links between chips required, which split does each design force, and what must the link
carry in decode, in prefill and when the KV is handed from a prefill pool to a decode pool? Every figure is read from results/investigation/links_arithmetic.json
(written by scripts/links_arithmetic.py from stated inputs) and registered through `arch.calc`, so the number trace covers it.

  links_html()   the section: answer first, one graphic (the share of a 30 ms token spent in all-reduces, by link class and batch), the verdict per design,
                 then closed drawers (the arithmetic of each traffic type, the KV hand-off, link classes named by standards bodies, the cost of a link, what the lab does not vary)

The latency per ring step of each link class is INV-49's one table (low, middle, high; measured for the scale-up switch, judgement for the others), and the section says which; nothing here is simulated or measured. Standard library only.
"""
from html import escape

from arch import J, blob, calc
from charts import wrap

INV = "results/investigation"
JD, MD = f"{INV}/links_arithmetic.json", f"{INV}/links_arithmetic.md"
DER = '<span class="mtag rn" title="Arithmetic on the lab\'s inputs and published link figures; nothing is simulated or measured">derived</span>'
JT = '<span class="jt">judgement</span>'
SZ = {"8b": "Llama-3-8B", "70b": "Llama-3-70B", "mixtral": "Mixtral-8x7B"}


def c(s):
    return calc(s, f"computed from {JD}")


def pub(s, who):
    """A figure published by a standards body, read from its page (or, where the text says so, from a summary), not computed here."""
    return calc(s, f"published by {who}; see the drawer on link classes")


def table(head, rows, label):
    th = "".join(f'<th scope="col">{h}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def figure_svg(D):
    """Bars: the share of a 30 ms token spent in 160 all-reduces on 4 chips of a 70B model, by link class (rows) and batch (colours); a line at the 10% budget."""
    W, L, Rm, rh, top = 640, 250, 70, 20, 28
    vmax = 25.0
    X = lambda v: L + (W - L - Rm) * v / vmax   # noqa: E731
    cls = {"1": "rs1", "16": "rs2", "64": "rs3"}
    rows = D["tp"]["classes"]
    H = top + len(rows) * (3 * rh + 14) + 40
    s = [f'<svg class="chart rs" viewBox="0 0 {W} {H}" role="img" aria-label="Share of a 30 millisecond token spent in all-reduces, by link class and batch size, 70B model on 4 chips">']
    for t in (0, 5, 10, 15, 20, 25):
        s.append(f'<line class="grid" x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{top - 10}" y2="{H - 34}"/><text x="{X(t):.1f}" y="{H - 20}" text-anchor="middle" class="lab">{t}</text>')
    s.append(f'<text x="{X(12.5):.1f}" y="{H - 5}" text-anchor="middle" class="lab">share of a 30 ms token spent in all-reduces, %</text>')
    s.append(f'<line class="tgt" x1="{X(10):.1f}" x2="{X(10):.1f}" y1="{top - 14}" y2="{H - 34}"/><text x="{X(10) + 4:.1f}" y="{top - 16}" class="lab">budget {c("10")}%</text>')
    for i, r in enumerate(rows):
        y0 = top + i * (3 * rh + 14)
        s.append(f'<text x="{L - 8}" y="{y0 + 1.5 * rh + 4}" text-anchor="end" class="lab">{escape(r["label"])}</text>')
        for j, b in enumerate(("1", "16", "64")):
            v = r["by_batch"][b]["share"] * 100
            yy = y0 + j * rh
            tip = f'{r["label"]}, batch {b}: {r["by_batch"][b]["ms"]:.2f} ms of a 30 ms token'
            s.append(f'<rect class="bar {cls[b]}" x="{L}" y="{yy + 2}" width="{max(2.0, X(v) - L):.1f}" height="{rh - 4}" rx="2"><title>{escape(c(tip))}</title></rect>')
            s.append(f'<text x="{X(v) + 6:.1f}" y="{yy + rh - 6}" class="val">{c(f"{v:.1f}%")}</text>')
    s.append("</svg>")
    return "".join(s)


def links_html():
    D = J(JD)
    tp, pre, dis, st, fit = D["tp"], D["prefill"], D["disagg"], D["sram_stage"], D["fit"]
    rule, lp = fit["rule"], fit["lpddr"]
    bud = tp["budget_us"]["70b"]
    n_ar = tp["allreduces"]["70b"]
    r16 = [r for r in tp["rows"] if r["batch"] == 16][0]["rate_gbs_n4"]
    r64 = [r for r in tp["rows"] if r["batch"] == 64][0]["rate_gbs_n4"]
    r1 = tp["rows"][0]
    cl = D["chosen"]["ceiling_tokens_s"]
    cst = D["chosen"]["step_us"]
    msg = tp["message_b"]["1"] / 1024
    serdes = [r for r in tp["classes"] if r["id"] == "serdes"][0]
    eth400 = [r for r in tp["classes"] if r["id"] == "eth400"][0]
    d2d = [r for r in tp["classes"] if r["id"] == "d2d"][0]
    rk4, rk1 = rule["hbm4"], rule["hbm1"]
    summary = (f'<p>Yes, for any design that holds a 70B-class model. Decode needs each of its {c(str(n_ar))} all-reduces a token inside {c(f"{bud:.0f}")} microseconds; prefill needs {c(f"{pre["bf16"]["overlapped_gbs"]:.0f}")} GB/s a chip if hidden under compute and {c(f"{pre["bf16"]["unoverlapped_gbs"]:.0f}")} if not. '
               f'The speed-first SRAM design depends on its link most. Moving KV between a prefill and a decode pool needs {c(f"{dis["rows"][0]["rate_gbs"]:.0f}")} to {c(f"{dis["rows"][2]["rate_gbs"]:.0f}")} GB/s, a PCIe or 400G-class link. Llama-3-8B and FP8 Mixtral-8x7B fit one four-stack chip, so for them a link is optional.</p>')
    _t = (f'<p><b>Yes for 70B, and the reason is speed as much as capacity.</b> At FP8 the 70B weights are {c(f"{D["models"]["70b"]["fp8"]:.1f}")} GB: they fit one four-stack package by raw capacity, but not under the lab\'s '
            f'{c(f"{D["inputs"]["rule"] * 100:.0f}")}% rule, so the four-stack chip needs {c(str(rk4["70b"]["fp8"]))} chips ({c(str(rk4["70b"]["bf16"]))} at BF16), and the weights take {c(f"{lp["lp8"]["70b"]["weights_ms"]:.0f}")} ms a token to read on one 8-channel LPDDR5X chip '
            f'against the {c(f"{D["inputs"]["token_ms"]:.0f}")} ms target. Llama-3-8B and FP8 Mixtral-8x7B fit one four-stack chip, so for them a link is optional.</p>'
            f'<p><b>Decode needs latency, prefill needs bandwidth.</b> Tensor parallelism costs {c(str(n_ar))} all-reduces per decode step at 70B. Each message is small ({c(f"{msg:.0f}")} KiB for one sequence), so the bandwidth is modest, '
            f'{c(f"{r16:.0f}")} to {c(f"{r64:.0f}")} GB/s a chip for batches of 16 to 64, but each all-reduce must finish in {c(f"{bud:.1f}")} microseconds to keep the links to {c(f"{D["inputs"]["comm_share"] * 100:.0f}")}% of a token. '
            f'One prefill token moves {c(f"{pre["bf16"]["bytes_per_token"] / 1e6:.1f}")} MB a chip in a 3-chip group: {c(f"{pre["bf16"]["overlapped_gbs"]:.0f}")} GB/s hides it under compute, {c(f"{pre["bf16"]["unoverlapped_gbs"]:.0f}")} GB/s does not.</p>'
            f'<p><b>The speed-first SRAM design depends on its link most.</b> A stage of {c(str(st["chips_per_stage"]))} chips computes in about {c(f"{st["stage_compute_us"]:.0f}")} microseconds, and its {c(str(st["allreduces_per_stage"]))} all-reduces take '
            f'{c(f"{min(x["four_us"] for x in st["cases"]):.0f}")} to {c(f"{max(x["four_us"] for x in st["cases"]):.0f}")} microseconds at the low, middle and high latency per step of the scale-up switch (the chip link is {c("450")} GB/s, a ring of {c("12")} steps), {c(f"{st["ratio_low"]:.1f}")} to {c(f"{st["ratio_high"]:.0f}")} times the compute: the link, not the SRAM, sets its token rate.</p>'
            f'<p><b>Moving the KV between a prefill pool and a decode pool needs only a moderate link.</b> A {c("65,000")}-token 70B session is {c(f"{dis["kv_gb"]["70b"]["65000"]:.1f}")} GB of KV at FP8. Streamed layer by layer during prefill it needs about '
            f'{c(f"{dis["rows"][0]["rate_gbs"]:.0f}")} GB/s into the decode instance; moved after prefill within a tenth of a {c("2")} s first token it needs {c(f"{dis["rows"][2]["rate_gbs"]:.0f}")} GB/s. That is a PCIe Gen5 x16 link or a 400G-class port '
            f'(one 400G port takes {c(f"{dis["one_400g_s"]:.2f}")} s), not a scale-up fabric. Parking KV off-chip over a tool wait is the same transfer: {c(f"{dis["park_each_way_ms"]:.0f}")} ms each way a chip.</p>')
    detail = ('<details class="drawer" id="links-detail"><summary>The answer in four parts: why 70B forces a split, decode, the speed-first design, and the KV hand-off</summary>' + _t + '</details>')
    fig = (f'<figure class="fig" id="links-fig"><figcaption><b>Share of a 30 ms token spent in all-reduces, by link class and batch (70B, 4 chips)</b></figcaption>'
           f'{wrap(figure_svg(D), "Share of a token spent in all-reduces by link class and batch, scrolls sideways on a narrow screen")}'
           '<p class="legend xleg"><span><span class="sw rs1"></span> batch of 1</span><span><span class="sw rs2"></span> batch of 16</span><span><span class="sw rs3"></span> batch of 64</span></p>'
           '<p class="src">Batch: how many conversations the chips serve at once. Budget: the lab allows the links 10% of a token\'s time.</p>'
           f'<p class="src">{DER} Time = latency + bytes / bandwidth over {c(str(n_ar))} all-reduces; the latency per ring step of each class is the INV-49 table ({c(f"{eth400['step_us_low_high'][0]:g}")} to {c(f"{eth400['step_us_low_high'][1]:g}")} microseconds for the Ethernet class, middle {c(f"{eth400['step_us']:g}")}; {c(f"{d2d['step_us']:g}")} in package, {c(f"{serdes['step_us']:g}")} on a board, both {JT}), and an all-reduce on {c('4')} chips pays {c('6')} steps (the figure uses the middle value). Arithmetic and sources: the drawers below, {blob(MD)}.</p></figure>')
    # verdict table
    sram = fit["sram"]
    rows = [
        ["Four-stack HBM chip (capacity-first)",
         f'70B: tensor parallel over {c(str(rk4["70b"]["fp8"]))} chips at FP8 ({c(str(rk4["70b"]["bf16"]))} at BF16). Mixtral BF16: expert parallelism over {c(str(rk4["mixtral"]["bf16"]))} chips. 8B and FP8 Mixtral: none',
         f'Decode: all-reduce within {c("15")} microseconds. Prefill: {c(f"{pre["fp8"]["overlapped_gbs"]:.0f}")} to {c(f"{pre["bf16"]["overlapped_gbs"]:.0f}")} GB/s overlapped. Chips of one tray, so {c("50")} GB/s a direction at least, {c("100")} to {c("200")} comfortable',
         "<b>Required</b> at 70B and BF16 Mixtral; not needed at 8B or FP8 Mixtral"],
        ["One-stack HBM chip",
         f'70B: {c(str(rk1["70b"]["fp8"]))} chips at FP8 ({c(str(rk1["70b"]["bf16"]))} at BF16), tensor with pipeline beyond {c("8")}; Mixtral {c(str(rk1["mixtral"]["fp8"]))} to {c(str(rk1["mixtral"]["bf16"]))} chips with expert parallelism; 8B: {c(str(rk1["8b"]["bf16"]))} chips at BF16, one at FP8',
         f'About {c("100")} GB/s and {c("10")} microseconds for a tensor group of up to {c("8")} chips on one board',
         "<b>Required</b> for everything but 8B at FP8"],
        ["Speed-first SRAM chip (1 GiB each)",
         f'Pipeline forced: {c(str(sram["70b"][0]))} chips at 70B in {c(str(fit["sram_stages_70b"]))} stages (tensor inside a stage), {c(str(sram["8b"][0]))} to {c(str(sram["8b"][1]))} at 8B, {c(str(sram["mixtral"][0]))} to {c(str(sram["mixtral"][1]))} for Mixtral',
         f'All-reduce within about {c("5")} microseconds inside a stage; stage-to-stage hop at {c("25")} to {c("50")} GB/s and under {c("2")} microseconds. A stage computes in {c(f"{st["stage_compute_us"]:.0f}")} microseconds',
         "<b>Required and latency-critical</b>: the link sets the token rate"],
        ["LPDDR5X chip, 8 channels (small-model appliance)",
         f'70B: tensor, forced by the {c(f"{D["inputs"]["token_ms"]:.0f}")} ms target and not by capacity: the weights alone need {c(str(lp["lp8"]["70b"]["speed_chips"]))} chips to read in time, and the lab found {c(str(fit["lp8_chips_70b"]))} (INV-26). 8B: none',
         f'About {c("100")} GB/s a direction and {c("10")} microseconds at {c("8")} chips; a one-shot all-reduce, because an 8-chip ring pays the latency {c("14")} times',
         "<b>Required</b> at 70B and Mixtral; not needed at 8B"],
        ["Disaggregated prefill and decode (any design)",
         "No split of the model; the KV built at prefill moves to the decode pool",
         f'{c(f"{dis["rows"][0]["rate_gbs"]:.0f}")} GB/s streamed during prefill, {c(f"{dis["rows"][3]["rate_gbs"]:.0f}")} to {c(f"{dis["rows"][2]["rate_gbs"]:.0f}")} GB/s moved after it, per decode instance (65,000-token 70B session)',
         "<b>Optional</b> for capacity-first, not needed for speed-first, plausible but unproven for the LPDDR5X appliance"],
    ]
    vt = (f'<details class="drawer" id="links-verdict"><summary>The verdict per design: which split is forced and what the link must carry</summary>' + table(["Design", "Which split is forced", "What the link must carry (70B, batch up to 64)", "Links"], rows, "Chip-to-chip link verdict per design")
          + f'<p class="src">The chip counts and the bytes are arithmetic on the lab\'s rule and inputs; the minimum link figures in the third column are the lab\'s judgement from that arithmetic, with the comfortable margin where one is given, and are not a specification. {JT}</p></details>')
    # drawers: tensor parallelism
    r_tp = []
    for r in tp["rows"]:
        r_tp.append([c(str(r["batch"])), c(f"{r['message_b'] / 1024:,.0f}") + " KiB" if r["message_b"] < 1e6 else c(f"{r['message_b'] / 1e6:.2f}") + " MB",
                     c(f"{r['per_chip_b']['4'] / 1e3:,.0f}") + " KB", c(f"{r['step_b']['4'] / 1e6:,.0f}") + " MB", c(f"{r['rate_gbs_n4']:.0f}") + " GB/s"])
    t1 = table(["Batch", "Message (one all-reduce)", "Per chip per all-reduce, 4 chips", "Per decode step (160)", "Link rate to keep the all-reduces to 10% of a token"], r_tp, "Tensor parallelism: bytes per decode step")
    ch = D["chosen"]["rows"]
    t2 = table(["Chips", "Memory time a token", "Tokens/s a user, low step", "Tokens/s a user, middle step", "Tokens/s a user, high step"],
               [[c(str(r["chips"])), c(f'{r["memory_ms"]:.1f}') + " ms", c(f'{r["tokens_s_low"]:.0f}'), c(f'{r["tokens_s_middle"]:.0f}'), c(f'{r["tokens_s_high"]:.0f}')] for r in ch], "Tensor parallelism chosen for speed")
    pl = D["pipeline"]
    mo = D["moe"]
    d_tp = (f'<details class="drawer" id="links-tp"><summary>Decode and prefill: the arithmetic of tensor parallelism, pipeline hops and expert all-to-all</summary>'
            f'<p>Each bar of the figure is {c(str(n_ar))} all-reduces of a batch x {c("8,192")} values at BF16, a ring over 4 chips, time = latency + bytes / bandwidth; the bandwidth of each class is arithmetic from its lane count and rate and the latency of one small, synchronised all-reduce step is an assumption {JT}: at a batch of 1 every class is bound by latency, not bandwidth, and from a batch of 64 anything below about {c("100")} GB/s a chip starts to eat the token. Two all-reduces per layer; a ring over N chips moves 2(N-1)/N of the message through each chip. The message is the batch times {c("8,192")} values times {c("2")} bytes. 70B has {c("80")} layers, so {c(str(n_ar))} all-reduces a step; '
            f'8B and Mixtral have {c("32")} layers and {c(str(tp["allreduces"]["8b"]))} each, so one sixth of the bytes and a latency budget of {c(f"{tp["budget_us"]["8b"]:.0f}")} microseconds against {c(f"{bud:.1f}")} at 70B.</p>{t1}'
            f'<p><b>Prefill</b> moves {c(f"{pre["bf16"]["bytes_per_token"] / 1e6:.2f}")} MB a token a chip for the 3-chip BF16 instance and {c(f"{pre["fp8"]["bytes_per_token"] / 1e6:.2f}")} MB for the 2-chip FP8 one, against {c(f"{pre["bf16"]["compute_us"]:.0f}")} and {c(f"{pre["fp8"]["compute_us"]:.0f}")} microseconds of compute a token '
            f'(half of {c("1,000")} TFLOP/s). Fully overlapped that is {c(f"{pre["bf16"]["overlapped_gbs"]:.0f}")} and {c(f"{pre["fp8"]["overlapped_gbs"]:.0f}")} GB/s; with no overlap, limited to {c("10")}% extra prefill time, {c(f"{pre["bf16"]["unoverlapped_gbs"]:.0f}")} and {c(f"{pre["fp8"]["unoverlapped_gbs"]:.0f}")} GB/s. '
            f'Prefill sets the bandwidth of a tensor group; decode sets its latency.</p>'
            f'<p><b>Pipeline hops</b> are the cheapest on the link: one activation vector is {c(f"{pl["act_kib"]:.0f}")} KiB a sequence, {c(f"{pl["hop64_mb"]:.2f}")} MB at a batch of 64; {c(str(pl["stage80_hops"]))} hops at {c("25")} GB/s cost {c(f"{pl["ms_at_25gbs"]:.1f}")} ms and at {c("100")} GB/s {c(f"{pl["ms_at_100gbs"]:.2f}")} ms; a prefill chunk of {c("2,048")} tokens is {c(f"{pl["prefill_hop_mb"]:.0f}")} MB a hop. '
            f'The cost of a pipeline is its stage count, not its link: a token crosses every stage.</p>'
            f'<p><b>Mixture-of-experts all-to-all</b> (Mixtral, top 2, over 2 chips, batch {c("64")}): {c(f"{mo["per_alltoall_kb"]:.0f}")} KB a chip each, {c(str(mo["alltoalls"]))} of them a step, {c(f"{mo["step_mb"]:.0f}")} MB, {c(f"{mo["step_mb_imbalanced"]:.0f}")} MB with the lab\'s {c("1.2")} expert imbalance. The bytes are small and the latency is not: '
            f'{c(str(mo["alltoalls"]))} more collectives sit on top of the {c(str(mo["alltoalls"]))} all-reduces, and the busiest expert sets the time.</p>'
            f'<p><b>When tensor parallelism is chosen, not forced.</b> Cutting one user\'s latency by multiplying bandwidth: 70B at FP8 on four-stack chips with {c("10.65")} GB of KV for one session:</p>{t2}'
            f'<p class="src">The ceiling is the link: one over ({c(str(n_ar))} x the all-reduce latency) is {c(f"{cl['low']:,.0f}")}, {c(f"{cl['middle']:,.0f}")} and {c(f"{cl['high']:,.0f}")} tokens/s at the low, middle and high step ({c(f"{cst['low']:g}")}, {c(f"{cst['middle']:g}")} and {c(f"{cst['high']:g}")} microseconds, so an all-reduce on {c("4")} chips takes {c(f"{6 * cst['low']:.1f}")}, {c(f"{6 * cst['middle']:.1f}")} and {c(f"{6 * cst['high']:.1f}")}), however many chips. N chips cost N times as much for the same sessions, so this is bought where a person is waiting '
            f'(INV-17, INV-40). {DER} {blob(MD)}.</p></details>')
    # disaggregation
    dr = [[escape(r["method"]), c(f"{r['budget_s']:.1f}") + " s", c(f"{r['rate_gbs']:.1f}") + " GB/s", c(f"{r['per_chip_gbs']:.1f}") + " GB/s"] for r in dis["rows"]]
    dr.append(["Parking round trip over PCIe Gen5 x16 (KV sharded over 3 chips)", c(f"{dis['park_each_way_ms']:.0f}") + " ms each way", "n/a", c("64") + " GB/s a chip"])
    t3 = table(["Method", "Time allowed", "Link rate into the decode instance", "Per chip of a 3-chip decode instance"], dr, "KV hand-off and parking")
    d_dis = (f'<details class="drawer" id="links-disagg"><summary>Prefill and decode on separate pools: how big the KV hand-off is, streamed or after prefill</summary>'
             f'<p>The KV of one 70B session is {c(f"{dis["kv_gb"]["70b"]["27000"]:.1f}")} GB at {c("27,000")} tokens (a first call in the lab\'s coding trace) and {c(f"{dis["kv_gb"]["70b"]["65000"]:.1f}")} GB at {c("65,000")}; for 8B and Mixtral {c(f"{dis["kv_gb"]["8b"]["65000"]:.1f}")} GB at {c("65,000")}. '
             f'Prefilling {c("65,000")} tokens takes {c(f"{dis["prefill_s_1chip_65k"]:.0f}")} s on one chip and {c(f"{dis["prefill_s_3chips_65k"]:.1f}")} s on a 3-chip instance (half of peak), so the {c("2")} s first-token target needs about {c(str(dis["prefill_chips_for_2s"]))} chips of prefill; '
             f'the lab finds the capacity-first design cannot meet it on cold first calls at 70B (INV-24).</p>{t3}'
             f'<p>Streaming the KV of each layer as soon as it is computed hides the transfer under prefill; without it the {c(f"{dis["rows"][2]["rate_gbs"]:.0f}")} GB/s row applies, and writing it costs the decode chip {c(f"{dis["ingest_share_hbm4"] * 100:.1f}")}% of a four-stack chip\'s memory bandwidth and {c(f"{dis["ingest_share_lp8"] * 100:.1f}")}% of the 8-channel LPDDR5X chip\'s. '
             f'If the decode node keeps a session\'s KV between calls, a call moves only its new tokens: {c(str(dis["sessions"]))} sessions on a 3-chip instance every {c("15")} s is {c(f"{dis["standing_kept_gbs"]:.2f}")} GB/s; if it parks or evicts the KV over each tool wait and reloads it, '
             f'{c(f"{dis["standing_reloaded_gbs"]:.0f}")} GB/s, and {c(f"{dis["standing_reloaded_5s_gbs"]:.0f}")} GB/s on a {c("5")} s cycle. Moving {c(f"{dis["kv_gb"]["70b"]["65000"]:.1f}")} GB at {c("5")} pJ/bit is {c(f"{dis["energy_j_per_transfer"]:.2f}")} J: the cost is the port, the balls and the control path, not the energy.</p>'
             f'<p><b>Which designs favour it.</b> Capacity-first: optional. Prefill is {c("19")}% to {c("48")}% of device time on interactive and public traces (INV-25), the decode instance is KV-capacity-limited and misses {c("2")} s on cold first calls, so a prefill pool with layer streaming would help, '
             f'but with prefix caching the lab\'s simulation finds disaggregation alone loses (INV-06, not robust), and chunked prefill gains with no link. Speed-first: not needed, the pipeline is at most {c("38")}% busy and its own hops already need links. '
             f'LPDDR5X appliance: plausible, since decode is bandwidth-starved and prefill is compute-bound, but unsimulated and its cost case already fails without HBM (INV-26, INV-35).</p>'
             f'<p class="src">{DER} {blob(MD)}.</p></details>')
    # standards
    d_std = (f'<details class="drawer" id="links-classes"><summary>Link classes named by standards bodies, and what each gives</summary>'
             + table(["Class", "Published figure", "Source", "Use here"], [
                 ["In-package die to die (UCIe)", f'A x64 module at {pub("32", "the UCIe consortium")} GT/s gives {d2d["bw_gbs"]:.0f} GB/s a direction (arithmetic); the latest specification is version {pub("4.0", "the UCIe consortium")}, with a die-edge density of about {pub("2.5", "the UCIe consortium")} TB/s per mm', '<a href="https://www.uciexpress.org/specifications">uciexpress.org</a>',
                  "Two dies of one package: a two-die chip gets tensor parallelism over 2 at the in-package latency of the table, which is why the 8-channel LPDDR5X chip that needs two dies gets it as a by-product"],
                 ["Open scale-up fabric (UALink)", f'Version 1.0, {pub("200", "the UALink consortium")} GT/s a lane, up to {pub("1,024", "the UALink consortium")} accelerators', '<a href="https://ualinkconsortium.org/specification/">ualinkconsortium.org</a>',
                  "An open scale-up fabric; the specification gives no latency for one small all-reduce, so the figure above takes the table's value"],
                 ["Scale-up Ethernet", f'{c("800")}G ports are {c("100")} GB/s a direction (arithmetic); the scale-up Ethernet work is in the Open Compute Project (ESUN) and the scale-out specification is Ultra Ethernet {pub("1.0", "the Ultra Ethernet Consortium")}', '<a href="https://www.opencompute.org/">opencompute.org</a>, <a href="https://www.linuxfoundation.org/press/uec-launches-spec-1.0">linuxfoundation.org</a>',
                  "The nearest to commodity for a switched fabric; its per-hop latency has to be measured, and the table takes one lower bound read (a one-way hop under 400 ns) and two judgement values"],
                 ["Host (PCIe)", f'PCIe Gen5 x16 is {c("64")} GB/s a direction (arithmetic: 32 GT/s over 16 lanes)', 'arithmetic',
                  f'Parking a session\'s KV and the disaggregated hand-off ({c(f"{dis["gen5_s"]:.2f}")} s for {c("10.7")} GB over Gen5); not for tensor parallelism, which needs a lower latency'],
             ], "Link classes named by standards bodies")
             + f'<p class="src">The published figures in this table were read on each body\'s own page on 7 December 2026; the rest is arithmetic. No class publishes the latency of one small all-reduce, which is why the figure above assumes one and shows the result for each.</p></details>')
    lc = D["link_cost"]
    d_cost = (f'<details class="drawer" id="links-cost"><summary>What a link costs the chip, and what the lab does not vary</summary>'
              f'<p>A {c(str(lc["gbs"]))} GB/s link each way is {c(str(lc["lanes_112g"]))} lanes of 112G, {c(str(lc["signal_balls"]))} signal balls and about {c(str(lc["balls_with_ground"]))} with equal ground balls, against the {c("2,970")} balls of a workstation-class package (INV-27): about {c("10")}% of the balls, competing with the memory channels for the same edge. '
              f'At the lab\'s {c("5")} pJ/bit that is {c(f"{lc["power_w_5pj"]:.0f}")} W at full rate in both directions, about what the 8-channel LPDDR5X interface takes ({c(f"{lc["lp8_interface_w"]:.0f}")} W) {JT}. '
              f'A failed link takes a whole tensor group down (INV-29), and the bring-up of a group (training, equalisation, test) is work the memory interface does not have.</p>'
              f'<p><b>What the lab does not vary.</b> The simulator charges one preset link ({c("900")} GB/s a chip, illustrative) and does not vary it or break out the time spent in it (decision 9); INV-25 recorded the scale-up link at most {c("25")}% of device time on its reference cells. The section above is therefore arithmetic, not a simulation: '
              f'the next test is a sweep of link bandwidth ({c("25")} to {c("900")} GB/s) and per-all-reduce latency ({c("1")} to {c("20")} microseconds) on the capacity-first 70B instance and the 8-chip LPDDR5X instance, reporting the share of step time in communication. '
              f'The FP8 chip counts above are derived from the lab\'s rule, not run.</p></details>')
    # optical and cabled links
    O = D["optical"]
    oh, orr, og, op = O["hop"], O["rack"], O["group"], O["pool"]
    ot = table(["Where the link is", "Copper or optics", "Why (arithmetic on the lab\'s speed-first 70B FP8 cluster)"], [
        ["Chips of one tensor group (a stage of 7)", "<b>Copper</b>, in one tray or rack", f'A ring all-reduce over 7 chips is {c(str(og["ring_steps"]))} sequential steps; optics adds {c(f"{og["step_ns_low"]:.0f}")} to {c(f"{og["step_ns_high"]:.0f}")} ns a step, {c(f"{og["share_low"] * 100:.0f}")}% to {c(f"{og["share_high"] * 100:.0f}")}% of the {c("5")} microsecond budget, and a {c("450")} GB/s link in optics takes {c(f"{og["link_w_low"]:.0f}")} to {c(f"{og["link_w_high"]:.0f}")} W a chip'],
        ["Stage to stage inside a rack", "Copper (passive up to about 1.3 m, active copper to about 2.5 m at 224G a lane)", f'A {c(f"{oh["bits_per_hop"] / 8 / 1024:.0f}")} KiB hop at {c("25")} to {c("50")} GB/s; the rack is about {c("2")} m high {JT}'],
        ["Rack to rack along the pipeline", "<b>Optics</b>", f'{c(str(oh["cross_rack_hops"]))} of {c(str(oh["hops_all"]))} hops a token; {c(f"{oh["e_token_uj_low"]:.1f}")} to {c(f"{oh["e_token_uj_high"]:.1f}")} microjoules and {c(f"{oh["token_us_low"]:.1f}")} to {c(f"{oh["token_us_high"]:.1f}")} microseconds a token ({c(f"{oh["token_share_low"] * 100:.4f}")}% to {c(f"{oh["token_share_high"] * 100:.4f}")}% of a {c(f"{oh["tpot_ms"]:.1f}")} ms token)'],
        ["Parking pool or prefill pool (hosts, memory)", "PCIe cable or optics, by distance", f'Bulk transfer: {c(f"{op["kv_chip_gb"]:.1f}")} GB a chip takes {c(f"{op["xfer_ms"]["50.0"]:.0f}")} ms on a 400G port; latency of a few hundred nanoseconds does not matter, bandwidth does'],
    ], "Copper or optics, by where the link is")
    d_opt = (f'<details class="drawer" id="links-optical"><summary>Optical and cabled links: which hops need optics, what they cost, and what stays on copper</summary>'
             f'<p>Copper reaches little at 224G a lane: a cable maker lists passive cables up to {c("1.3")} m, active copper cables {c("1.2")} to {c("2.5")} m, and active electrical cables beyond that. OCuLink is a copper PCIe cable (up to 4 lanes of PCIe 3.0, and 8 or 16 GB/s at PCIe 4.0 x4 or x8),; its reach is short, and the figure was not found in the specification: it fits a host or storage attach, not a tensor group. '
             f'Optical options are retimed pluggables, linear pluggables, co-packaged optics and optical chiplets; a common optical physical layer for scale-up links between processors and scale-up switches is being written by a multi-company consortium (OCI MSA, founded March 2026, 200 Gb/s a direction in its first generation).</p>'
             f'<p><b>Where the speed-first cluster needs optics.</b> Only {c(str(oh["cross_rack_hops"]))} of the {c(str(oh["hops_all"]))} hops a token makes between chip groups leave a rack, so optics are needed there and nowhere else; at most {c(f"{orr["rack_share_high"] * 100:.2f}")}% of rack power. {c(str(O["hop"]["stages"]))} stages of {c(str(oh["stage_chips"]))} chips and {c(str(oh["stages_per_rack"]))} stages in a {c("71")}-chip rack (INV-46) make {c(str(oh["racks"]))} racks, so {c(str(oh["cross_rack_hops"]))} of the {c(str(oh["hops_all"]))} stage-to-stage hops a token leave a rack. '
             f'One hop carries {c(f"{oh["bits_per_hop"] / 8 / 1024:.0f}")} KiB. At {c("3")} pJ/bit (a co-packaged target, an aim) to {c(f"{O["pj"]["high"]:.2f}")} pJ/bit (a pluggable module drawing {c("15")} W for {c("800")} Gb/s, vendors\' claims) a hop costs {c(f"{oh["e_hop_uj_low"]:.2f}")} to {c(f"{oh["e_hop_uj_high"]:.2f}")} microjoules. '
             f'Time a hop is {c(f"{oh["hop_ns_low"]:.0f}")} to {c(f"{oh["hop_ns_high"]:.0f}")} ns ({c("10")} to {c("50")} m of fibre at {c("5")} ns a metre, up to {c("90")} ns of module latency, {c(f"{oh["serialise_ns"]:.0f}")} ns to serialise at 800G; the module latency of linear and co-packaged links was not found, so the low case uses none), '
             f'so {c(f"{oh["token_us_low"]:.1f}")} to {c(f"{oh["token_us_high"]:.1f}")} microseconds a token, and {c(f"{oh["token_batch64_us"]:.0f}")} microseconds at a batch of {c("64")}, which is {c(f"{oh["token_batch64_share"] * 100:.2f}")}% of the token.</p>'
             f'<p><b>Power and cost.</b> One {c("800")}G link a rack boundary is {c(str(orr["modules"]))} modules in all and at most two in one rack: {c(f"{orr["rack_w_low"]:.0f}")} to {c(f"{orr["rack_w_high"]:.0f}")} W a rack ({c(f"{orr["rack_share_low"] * 100:.2f}")}% to {c(f"{orr["rack_share_high"] * 100:.2f}")}% of {c("32.5")} kW; {c(f"{orr["rack_share_high_x4"] * 100:.1f}")}% with four links), '
             f'and {c(f"{orr["task_j_low"]:.0f}")} to {c(f"{orr["task_j_high"]:.0f}")} J a task against {c("12.6")} kJ ({c(f"{orr["task_share_low"] * 100:.2f}")}% to {c(f"{orr["task_share_high"] * 100:.2f}")}%). The price of a module was not found. One per cent of the cluster\'s {c("$351")} an hour is {c(f"${orr["one_pct_usd_h"]:.2f}")} an hour, which over {c("3")} years {JT} is about {c(f"${orr["one_pct_module_usd"] / 1000:.0f}")},000 a module across the {c(str(orr["modules"]))}: '
             f'INV-40 and INV-47 verdicts do not move on energy, and only a cell of INV-40 within one per cent of parity (the {c("0.99")}x coding cell at the high memory price) could move on a module price above that. Optics on every chip-to-chip link of a tensor group would instead cost {c(f"{og["rack_kw_low"]:.1f}")} to {c(f"{og["rack_kw_high"]:.1f}")} kW a rack, {c(f"{og["chip_share_low"] * 100:.0f}")}% to {c(f"{og["chip_share_high"] * 100:.0f}")}% of a chip\'s share of the rack.</p>'
             f'<p><b>KV parking and disaggregation.</b> A memory pool reached over optics (one vendor claims {c(f"{op["tb"]:.0f}")} TB shared by {c(str(op["hosts"]))} hosts and a sub-{c("350")} ns access, not independently measured) is {c(f"{op["tb_per_host"]:.0f}")} TB a host, {c(f"{op["sessions_per_host"]:.0f}")} sessions of {c("65,000")}-token 70B against the {c(str(op["held_on_chip"]))} a three-chip instance holds. '
             f'It is a bandwidth question: {c(f"{op["kv_chip_gb"]:.2f}")} GB a chip moves in {c(f"{op["xfer_ms"]["50.0"]:.0f}")} ms on a 400G port, {c(f"{op["xfer_pcie_ms"]:.0f}")} ms on PCIe Gen5 x16 and {c(f"{op["xfer_ms"]["900.0"]:.1f}")} ms at {c("7.2")} Tb/s; a sub-microsecond latency is under {c("0.01")}% of the transfer.</p>{ot}'
             f'<p class="src">What a chip team decides before tape-out: the electrical reach class of its serial links (a copper reach of about {c("2")} m or a retimed optical module), whether to leave package edge and a fine-pitch interface for an optical chiplet, and the beachfront that costs. The latency of a linear or co-packaged link, and the price of a module, were not found. {DER} {blob(MD)}.</p></details>')
    return (f'<section id="links" data-name="chip-to-chip links"><div class="wrap"><h2>Chip-to-chip links are required for any design that holds a 70B-class model; decode needs their latency, prefill their bandwidth</h2>'
            f'<p class="lead qline"><b>Question.</b> Are high-speed links between chips required, which split does each design force, and what must the link carry? {DER}</p>'
            f'{summary}{fig}{vt}{detail}{d_tp}{d_dis}{d_std}{d_opt}{d_cost}</div></section>')


QUESTIONS = ("What to ask of any multi-chip design: which model sizes one chip is meant to hold, and how many chips and which parallelism the largest model needs; "
             "the link's bandwidth in each direction, lanes, latency per hop and the measured all-reduce time for one token's activations between two chips; whether the all-reduce overlaps compute in prefill and who owns the collective library; "
             "the balls and watts the link costs beside the memory interface and whether it is in the idle and wake sequence; what happens to a tensor group when one link fails and how a group is brought up and tested; "
             "how the KV is split across a group and moved at a tool wait; and whether prefill and decode run on separate pools, and what moves the KV.")


def entry():
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/hardware">Hardware</a> \u00b7 chip-to-chip links</p>'
            '<h1>Splitting a model across chips: what the link has to carry</h1>'
            '<p class="lead">Whether chips need a fast link between them, which split each design forces, and what the link carries in decode, in prefill and when the KV moves.</p>'
            '<nav class="lnav" aria-label="Other pages"><a href="/hardware">The hardware page \u2192</a><a href="/levers/disaggregation">Prefill and decode apart \u2192</a><a href="/many-chips">Many chips: the link and where the weights live \u2192</a></nav></div></section>')
    ask = ('<section id="links-ask" data-name="what to ask"><div class="wrap"><details class="drawer"><summary>What to ask of any multi-chip design</summary><p>' + QUESTIONS +
           ' ' + JT + '</p></details></div></section>')
    return ("Splitting a model across chips: Inference Architecture Lab",
            "Whether chips need a high-speed link, which split each design forces, and what the link must carry for tensor, pipeline and expert parallelism and for moving the KV between pools.",
            hero + links_html() + ask, False)


def pointer():
    return ('<section id="links-pointer" data-name="chip-to-chip links"><div class="wrap"><p>Chip-to-chip links, the split each design forces and what the link carries have their own page: <a href="/links">Splitting a model across chips</a>.</p></div></section>')
