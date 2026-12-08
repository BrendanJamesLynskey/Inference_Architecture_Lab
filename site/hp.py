"""The quantitative method (INV-29): the lab's evidence in the frame of Hennessy and Patterson's "Computer Architecture: A
Quantitative Approach", 6th ed.: rooflines (4.10, ch. 7), Amdahl bounds (1.9), die cost and yield (1.6), dependability (1.7),
summary statistics (1.8) and fallacies and pitfalls (1.11, 1.12). Every figure is read from results/investigation/inv29_*.json
(and the files they cite) and registered through `arch.calc`, so the number trace covers it.

  roofline_html(slot)      the roofline small multiples, the table of phases and the KV resume table (for /hardware and a lever page)
  amdahl_html()            the Amdahl chart and table (for /what-pays)
  amdahl_cells(lever)      the two Amdahl cells of the lever table: baseline bound and bound after the stack
  die_cost_html()          the die-cost and yield section (for /levers/speed-vs-capacity)
  dependability_html()     the dependability section (for /hardware)
  pitfalls_entry()         the /pitfalls page as build.py's `bodies` expects it
  method_note()            the paragraph for /method

Standard library only.
"""
import math
from html import escape

import refs
from arch import J, blob, calc, tag
from charts import wrap

INV = "results/investigation"
JR, MR = f"{INV}/inv29_roofline.json", f"{INV}/inv29_roofline.md"
JA, MA = f"{INV}/inv29_amdahl.json", f"{INV}/inv29_amdahl.md"
JD, MD = f"{INV}/inv29_die_cost.json", f"{INV}/inv29_die_cost.md"
JF, MF = f"{INV}/inv29_dependability.json", f"{INV}/inv29_dependability.md"
JS, MS = f"{INV}/inv29_summary_audit.json", f"{INV}/inv29_summary_audit.md"
J35 = f"{INV}/inv35_nohbm_repriced.json"
HPREF = "Hennessy and Patterson, <i>Computer Architecture: A Quantitative Approach</i>, 6th ed."


def c(s, path):
    return calc(s, f"computed from {path}")


def fx(v, d=1, path=JA):
    return "unbounded" if v is None or v == math.inf else c(f"over 100x" if v > 100 else f"{v:.{d}f}x", path)


def pc(v, d=0, path=JA):
    return c(f"{v * 100:.{d}f}%", path)


# ======================================================================================================================
# Roofline
# ======================================================================================================================
SHORT = {"b200": "Best GPU (B200), 70B", "cap": "Capacity-first, 70B", "speed": "Speed-first, 70B", "lp8": "No HBM, LPDDR5X x8, 70B", "lp4": "No HBM, LPDDR5X x4, 70B",
         "ddr5": "No HBM, DDR5 x8, 70B", "gb10": "DGX Spark GB10, 8B (measured)", "l4": "NVIDIA L4, 1B (measured)"}
PW, PH = 232, 214
ML, MB, MT, MR_ = 38, 26, 24, 8
XLO, XHI, YLO, YHI = math.log10(0.3), math.log10(5000), math.log10(0.1), math.log10(3000)


def _x(oi, ox):
    return ox + ML + (math.log10(max(oi, 1e-9)) - XLO) / (XHI - XLO) * (PW - ML - MR_)


def _y(tf, oy):
    return oy + MT + (1 - (math.log10(max(tf, 1e-9)) - YLO) / (YHI - YLO)) * (PH - MT - MB)


def _panel(d, meas, ox, oy, left, bottom):
    s = [f'<g class="rfp" data-design="{d["id"]}">']
    x0, x1, y0, y1 = _x(10 ** XLO, ox), _x(10 ** XHI, ox), _y(10 ** YLO, oy), _y(10 ** YHI, oy)
    for t in (1, 10, 100, 1000):
        xx = _x(t, ox)
        s.append(f'<line class="grid" x1="{xx:.1f}" x2="{xx:.1f}" y1="{y1:.1f}" y2="{y0:.1f}"/>')
        if bottom:
            s.append(f'<text x="{xx:.1f}" y="{y0 + 14:.1f}" text-anchor="middle" class="lab">{t}</text>')
    for t in (0.1, 1, 10, 100, 1000):
        yy = _y(t, oy)
        s.append(f'<line class="grid" x1="{x0:.1f}" x2="{x1:.1f}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        if left:
            s.append(f'<text x="{x0 - 4:.1f}" y="{yy + 4:.1f}" text-anchor="end" class="lab">{t:g}</text>')
    s.append(f'<line class="axis" x1="{x0:.1f}" x2="{x1:.1f}" y1="{y0:.1f}" y2="{y0:.1f}"/><line class="axis" x1="{x0:.1f}" x2="{x0:.1f}" y1="{y1:.1f}" y2="{y0:.1f}"/>')
    peak = d["peak_tflops"]
    for lvl, v in d["levels"].items():
        bw = v["bandwidth_tb_s"]
        ridge = peak / bw
        x_start = max(10 ** XLO, 10 ** YLO / bw)        # the slanted roof enters the plot where it crosses the lowest tick
        pts = [(x_start, bw * x_start), (ridge, peak), (10 ** XHI, peak)]
        s.append('<polyline class="roof" points="' + " ".join(f"{_x(a, ox):.1f},{_y(b, oy):.1f}" for a, b in pts) + '"/>')
    sh = {"prefill": ("sq", "pf"), "decode_1": ("ci", "d1"), "decode_fit": ("tr", "df")}
    for key, (shape, cls) in sh.items():
        p = d["phases"].get(key)
        if not p:
            continue
        px, py = _x(p["oi"], ox), _y(p["attainable_tflops"], oy)
        t = c(f'{key.replace("_", " ")}: {p["oi"]:.2f} FLOP per byte, {p["attainable_tflops"]:.1f} TFLOP/s', JR)
        if shape == "sq":
            s.append(f'<rect class="ph {cls}" x="{px - 4:.1f}" y="{py - 4:.1f}" width="8" height="8"><title>{escape(t)}</title></rect>')
        elif shape == "ci":
            s.append(f'<circle class="ph {cls}" cx="{px:.1f}" cy="{py:.1f}" r="4.5"><title>{escape(t)}</title></circle>')
        else:
            s.append(f'<polygon class="ph {cls}" points="{px:.1f},{py - 5.5:.1f} {px - 5:.1f},{py + 4:.1f} {px + 5:.1f},{py + 4:.1f}"><title>{escape(t)}</title></polygon>')
    for m in meas:
        px, py = _x(m["oi"], ox), _y(m["achieved_tflops"], oy)
        t = c(f'measured, {m["concurrency"]} sessions: {m["oi"]:.2f} FLOP per byte, {m["achieved_tflops"]:.2f} TFLOP/s', JR)
        s.append(f'<polygon class="ph meas" points="{px:.1f},{py - 6:.1f} {px + 6:.1f},{py:.1f} {px:.1f},{py + 6:.1f} {px - 6:.1f},{py:.1f}"><title>{escape(t)}</title></polygon>')
    s.append(f'<text class="ptitle" x="{ox + ML:.1f}" y="{oy + 14:.1f}">{escape(SHORT[d["id"]])}</text></g>')
    return "".join(s)


def roofline_svg():
    D = J(JR)
    cols = 4
    W, H = cols * PW, 2 * PH + 10
    s = [f'<svg class="chart rf" viewBox="0 0 {W} {H}" role="img" aria-label="Rooflines of eight design points: operational intensity in FLOP per byte against attainable TFLOP/s per chip, with prefill, decode of one sequence and decode at the batch that fits marked">']
    for i, d in enumerate(D["designs"]):
        r, col = divmod(i, cols)
        meas = [m for m in D["measured"] if m["design"] == d["id"]]
        s.append(_panel(d, meas, col * PW, r * PH, col == 0, r == 1))
    s.append(f'<text class="lab" x="{W / 2:.0f}" y="{H - 1}" text-anchor="middle">operational intensity, FLOP per byte read from memory (log scale); vertical axis: TFLOP/s per chip (log scale)</text>')
    s.append("</svg>")
    return "".join(s)


def roofline_html(slot="hw"):
    D = J(JR)
    des = {d["id"]: d for d in D["designs"]}
    cap, b2 = des["cap"], des["b200"]
    ridge_lo = min(min(d["ridge_flop_per_byte"].values()) for d in D["designs"] if d["kind"] == "sim" and d["id"] != "speed")
    ridge_hi = max(max(d["ridge_flop_per_byte"].values()) for d in D["designs"] if d["kind"] == "sim")
    d1 = [d["phases"]["decode_1"]["oi"] for d in D["designs"]]
    use = cap["phases"]["decode_1"]["attainable_tflops"] / (cap["peak_tflops"])
    meas = [m for m in D["measured"] if m["design"] == "gb10"]
    gb = D["designs"][6]
    frac = [m["achieved_tflops"] / (gb["levels"]["dram"]["bandwidth_tb_s"] * m["oi"]) for m in meas]
    fig = (f'<figure class="fig" id="roofline-fig"><figcaption><b>Where each phase of an agent step sits under each design\'s roof</b></figcaption>'
           f'{wrap(roofline_svg(), "Rooflines of the lab design points, scrolls sideways on a narrow screen")}'
           '<p class="legend xleg"><span><span class="sw rfsq"></span> prefill of a step\'s new input (907 tokens)</span><span><span class="sw rfci"></span> decode of one sequence</span>'
           '<span><span class="sw rftr"></span> decode at the batch that fits in memory</span><span><span class="sw rfdi"></span> measured decode (filled diamond)</span></p>'
           f'<p class="src">{tag("R4")} simulated points: the simulator\'s cost model at a 20,000-token context, BF16, compute at 55% of peak and bandwidth at 80% of it, per chip of the instance. '
           f'<span class="mtag r1">R1 GPU measured</span> diamonds: the DGX Spark GB10 (Llama-3-8B, 1 to 16 sessions) and the L4 (Llama-3.2-1B, 2 and 8 sessions); a lower bound on decode, because the rate includes time in prefill. Source: {blob(MR)}.</p></figure>')
    rows = []
    for d in D["designs"]:
        ph = d["phases"]
        r = ph["resume"]
        swap = "none: one memory pool" if r["swap_round_trip_s"] is None else c(f"{r['swap_round_trip_s']:.2f} s", JR)
        rows.append(f'<tr><th scope="row">{escape(SHORT[d["id"]])}</th><td>{c(f"{max(d["ridge_flop_per_byte"].values()):,.0f}", JR)}</td><td>{c(f"{ph["prefill"]["oi"]:,.0f}", JR)}</td><td>{c(f"{ph["decode_1"]["oi"]:.2f}", JR)}</td>'
                    f'<td>{"none" if "decode_fit" not in ph else c(str(ph["decode_fit"]["batch"]), JR) + " sessions, " + c(f"{ph["decode_fit"]["oi"]:.1f}", JR)}</td><td>{swap}</td><td>{c(f"{r["recompute_s"]:.2f} s", JR)}</td></tr>')
    table = ('<div class="tw" tabindex="0" role="region" aria-label="Roofline table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Design</th><th scope="col">Highest ridge (FLOP per byte)</th><th scope="col">Prefill OI</th><th scope="col">Decode, one sequence, OI</th>'
             '<th scope="col">Decode at the batch that fits: batch, OI</th><th scope="col">Resume: swap over the host link, round trip</th><th scope="col">Resume: recompute the context</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')
    why = (f'<p>Prefill of a step\'s new input is compute-bound everywhere: its intensity of {c(f"{cap["phases"]["prefill"]["oi"]:,.0f}", JR)} FLOP per byte is above every ridge of the simulated chips ({c(f"{ridge_lo:,.0f}", JR)} to {c(f"{ridge_hi:,.0f}", JR)}) except the DDR5 chip\'s. '
           f'Decode of one sequence has an intensity of about {c(f"{min(d1):.2f}", JR)} to {c(f"{max(d1):.2f}", JR)} FLOP per byte, so on the capacity-first chip it uses {pc(use, 1, JR)} of peak compute; '
           f'even at the batch that fits it stays under the ridge, so memory bandwidth is the roof of an agent decode. The measured GB10 decode reaches {c(f"{max(frac) * 100:.0f}%", JR)} of its bandwidth roof at one session, and less as sessions are added, because its rate includes time in prefill. '
           f'The resume of one session\'s context is cheaper by swap than by recompute wherever a host link exists ({c(f"{b2["phases"]["resume"]["swap_round_trip_s"]:.2f} s", JR)} against {c(f"{b2["phases"]["resume"]["recompute_s"]:.2f} s", JR)} on the B200), and a swap needs no compute.</p>')
    drawer = (f'<details class="drawer" id="roofline-table"><summary>The numbers behind the roofline: ridge, intensity and resume cost per design</summary>{table}'
              f'<p class="src">{HPREF}, 4.10 (the roofline model) and ch. 7. Ridge = compute at 55% of peak over bandwidth at 80% of peak. The model, its assumptions and limits: {blob(MR)}. Reading: the lower of the compute roof and the bandwidth roof bounds attainable performance {refs.cite(["roofline", "hp"])}.</p></details>')
    return (f'<section id="roofline" data-name="rooflines"><div class="wrap"><h2>Decode sits under the bandwidth roof on every design; prefill sits under the compute roof</h2>'
            f'<p class="lead">A roofline places each phase of an agent step by its operational intensity, the FLOP it does per byte it reads. Decode of one sequence does about one FLOP per byte, far left of every ridge.</p>{fig}{why}{drawer}</div></section>')


# ======================================================================================================================
# Amdahl
# ======================================================================================================================
LEVER_NAMES = {"prefix": "Prefix reuse", "chunked": "Chunked prefill", "kv-fp8": "FP8 KV cache", "adaptive": "Park and resume (adaptive)", "keep": "Park and resume (keep)",
               "swap": "Swap KV to host", "spec": "Speculative decoding", "kv-int4": "4-bit KV cache", "lm-head-last": "Skip the LM head on prompt tokens", "disagg": "Prefill and decode apart"}


def amdahl_cells(lever):
    """(baseline bound, bound after the stack) of one lever as text; 'n/a' where the lever is not one of the ten."""
    A = J(JA)
    if lever not in A["baseline"]:
        return "n/a", "n/a"
    b = A["baseline"][lever]["bound_time"]
    s = A["after_stack"].get(lever)
    base = f'{fx(b["gmean"])} ({fx(b["min"])} to {fx(b["max"])})'
    if s is None or s["in_stack"]:
        return base, "in the stack"
    sb = s["bound_time"]
    return base, f'{fx(sb["gmean"], 2)} ({fx(sb["min"], 2)} to {fx(sb["max"], 2)})'


def amdahl_svg():
    A = J(JA)
    order = ["prefix", "adaptive", "keep", "swap", "spec", "kv-int4", "kv-fp8", "chunked", "lm-head-last", "disagg"]
    L, R, rh, top = 190, 60, 28, 22
    W, Wp = 640, 640 - 190 - 60
    lo, hi = math.log10(0.6), math.log10(30)
    X = lambda v: L + (math.log10(v) - lo) / (hi - lo) * Wp   # noqa: E731
    H = top + len(order) * rh + 40
    s = [f'<svg class="chart am" viewBox="0 0 {W} {H}" role="img" aria-label="Simulated gain of each lever against its Amdahl bound, log scale">']
    for t in (1, 2, 5, 10, 30):
        s.append(f'<line class="grid" x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{top - 6}" y2="{H - 34}"/><text x="{X(t):.1f}" y="{H - 20}" text-anchor="middle" class="lab">{t}x</text>')
    for i, lv in enumerate(order):
        y = top + i * rh
        b = A["baseline"][lv]
        g = b["gain_time"]
        s.append(f'<text x="{L - 8}" y="{y + 17}" text-anchor="end" class="lab">{escape(LEVER_NAMES[lv])}</text>')
        x1, x2 = X(min(1, g["gmean"])), X(max(1, g["gmean"]))
        cls = "gain" if g["gmean"] >= 1 else "loss"
        s.append(f'<rect class="bar am-{cls}" x="{x1:.1f}" y="{y + 5}" width="{max(2, x2 - x1):.1f}" height="16" rx="2"><title>{escape(c(f'{LEVER_NAMES[lv]}: geometric-mean gain {g["gmean"]:.2f}x, {g["min"]:.2f}x to {g["max"]:.2f}x', JA))}</title></rect>')
        s.append(f'<line class="whisk" x1="{X(g["min"]):.1f}" x2="{X(g["max"]):.1f}" y1="{y + 13}" y2="{y + 13}"/>')
        bx = X(b["bound_time"]["gmean"])
        s.append(f'<line class="bnd" x1="{bx:.1f}" x2="{bx:.1f}" y1="{y + 2}" y2="{y + 24}"/>')
        sk = A["after_stack"].get(lv)
        if sk and not sk["in_stack"]:
            s.append(f'<circle class="bnd2" cx="{X(sk["bound_time"]["gmean"]):.1f}" cy="{y + 13}" r="4.5"/>')
        s.append(f'<text x="{x2 + 6 if g["gmean"] >= 1 else x1 - 6:.1f}" y="{y + 17}" text-anchor="{"start" if g["gmean"] >= 1 else "end"}" class="val">{c(f"{g["gmean"]:.2f}x", JA)}</text>')
    s.append("</svg>")
    return "".join(s)


def amdahl_html():
    A = J(JA)
    B = A["baseline"]
    tool = A["meta"]["tool_share_baseline"]
    spec = A["after_stack"]["spec"]["bound_time"]
    lm = A["after_stack"]["lm-head-last"]["bound_time"]
    fig = (f'<figure class="fig" id="amdahl-fig"><figcaption><b>Each lever\'s simulated gain in task time against its Amdahl bound</b></figcaption>'
           f'{wrap(amdahl_svg(), "Amdahl chart, scrolls sideways on a narrow screen")}'
           '<p class="legend xleg"><span><span class="sw amg"></span> geometric-mean gain over 12 cells, with the minimum to maximum range</span><span><span class="sw amb"></span> bound at the baseline (tool wait is the part no lever touches)</span>'
           '<span><span class="sw amc"></span> bound on a further gain after the stack, where the lever is not in it</span></p>'
           f'<p class="src">{tag("R4")} gain = baseline task time over the lever\'s, per cell (INV-02, 12 cells), summarised by the geometric mean; bounds from {blob(MA)}.</p></figure>')
    rows = []
    for lv in ["prefix", "adaptive", "keep", "swap", "spec", "kv-int4", "kv-fp8", "chunked", "lm-head-last", "disagg"]:
        b = B[lv]
        base, stack = amdahl_cells(lv)
        sob = b["share_of_bound_time"]
        rows.append(f'<tr><th scope="row">{escape(LEVER_NAMES[lv])}</th><td>{base}</td><td>{c(f"{b["gain_time"]["gmean"]:.2f}x", JA)} ({c(f"{b["gain_time"]["min"]:.2f}x", JA)} to {c(f"{b["gain_time"]["max"]:.2f}x", JA)})</td>'
                    f'<td>{"none" if sob is None else pc(sob, 0)}</td><td>{stack}</td></tr>')
    table = ('<div class="tw" tabindex="0" role="region" aria-label="Amdahl table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Lever</th><th scope="col">Amdahl bound, baseline</th><th scope="col">Simulated gain</th>'
             '<th scope="col">Share of the bound reached</th><th scope="col">Bound on a further gain after the stack</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')
    text = (f'<p>A lever that speeds up a share <i>p</i> of the task cannot gain more than 1 / (1 - <i>p</i>) {refs.cite(["hp"])}: if tools take half of a task, even an infinitely fast chip can at best halve its time. In the baseline the tool wait is {pc(min(x["tool_share"] for x in A["baseline_cells"].values()))} to '
            f'{pc(max(x["tool_share"] for x in A["baseline_cells"].values()))} of task time, so no lever is near its bound of {fx(B["prefix"]["bound_time"]["gmean"])} (geometric mean): the baseline is limited by queueing, not by what a lever can speed up. '
            f'Once the stack is on, what remains is decode and the tool wait: a lever touching decode alone can add at most {fx(spec["min"], 1)} to {fx(spec["max"], 1)}, one touching prefill alone {fx(lm["min"], 2)} to {fx(lm["max"], 2)}. '
            f'Energy has its own bound: at capacity load the static energy burnt in tool waits is {pc(0)}, so idle gating has nothing to touch there.</p>')
    drawer = (f'<details class="drawer" id="amdahl-table"><summary>The Amdahl table: bound, simulated gain and the share of the bound reached, per lever</summary>{table}'
              f'<p class="src">Share of the bound reached = the log of the gain over the log of the bound, averaged over the cells where the lever gains. A model-side lever is assigned every part of the task except the tool wait, so a narrow lever\'s true bound is lower. Energy bounds and the full method: {blob(MA)}.</p></details>')
    return (f'<section id="amdahl" data-name="Amdahl bounds"><div class="wrap"><h2>Amdahl: what each lever can still gain is set by the share of the task it touches</h2>{text}{fig}{drawer}</div></section>')


# ======================================================================================================================
# Die cost and yield
# ======================================================================================================================
def die_svg():
    D = J(JD)
    rows = [p for p in D["prices"] if p["size_7nm_mm2"] == 350.0 and p["feasible"]]
    parts = [("die_usd", "Good die", "d1"), ("test_usd", "Test", "d2"), ("memory_usd", "Memory", "d3"), ("package_usd", "Package", "d4"), ("board_usd", "Board", "d5")]
    L, R, bh, gap, top = 200, 70, 24, 10, 8
    W, vmax = 640, 2000.0
    H = top + len(rows) * (bh + gap) + 28
    iw = W - L - R
    s = [f'<svg class="chart dc" viewBox="0 0 {W} {H}" role="img" aria-label="Cost of one chip by node, split into die, test, memory, package and board">']
    for t in (0, 500, 1000, 1500, 2000):
        xx = L + iw * t / vmax
        s.append(f'<line class="grid" x1="{xx:.1f}" x2="{xx:.1f}" y1="{top - 2}" y2="{H - 26}"/><text x="{xx:.1f}" y="{H - 12}" text-anchor="middle" class="lab">{c(f"${t:,}", JD)}</text>')
    for i, p in enumerate(rows):
        y = top + i * (bh + gap)
        nm = {"hbm-4": "4 HBM3E stacks", "lp8": "LPDDR5X x8"}[p["design"]]
        s.append(f'<text x="{L - 8}" y="{y + bh / 2 + 4:.1f}" text-anchor="end" class="lab">{nm}, {p["node"]} nm</text>')
        x = L
        for key, name, cls in parts:
            w = iw * p[key] / vmax
            s.append(f'<rect class="bar {cls}" x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bh}"><title>{c(f"{name} ${p[key]:,.0f}", JD)}</title></rect>')
            x += w
        s.append(f'<text x="{x + 6:.1f}" y="{y + bh / 2 + 4:.1f}" class="val">{c(f"${p["chip_usd"]:,.0f}", JD)}</text>')
    s.append("</svg>")
    return "".join(s)


def die_cost_html():
    D = J(JD)
    V = D["verdict"]
    P = D["prices"]
    hbm7 = [p for p in P if p["design"] == "hbm-4" and p["node"] == "7" and p["size_7nm_mm2"] == 350.0][0]
    fig = (f'<figure class="fig" id="diecost-fig"><figcaption><b>What one chip costs to make, by node (350 mm2 of logic at 7 nm, middle inputs)</b></figcaption>'
           f'{wrap(die_svg(), "Chip cost by node, scrolls sideways on a narrow screen")}'
           '<p class="legend xleg"><span><span class="sw dc1"></span> good die</span><span><span class="sw dc2"></span> test</span><span><span class="sw dc3"></span> memory</span><span><span class="sw dc4"></span> package</span><span><span class="sw dc5"></span> board</span></p>'
           f'<p class="src">{tag("R4")} die cost and yield after {HPREF}, 1.6; inputs are ranges with a source or marked assumed; wafer prices are modelled estimates {refs.cite(["hp"])}. Source: {blob(MD)}.</p></figure>')
    rows = []
    for p in P:
        if not p["feasible"]:
            rows.append(f'<tr><th scope="row">{"4 HBM3E stacks" if p["design"] == "hbm-4" else "LPDDR5X x8"}, {p["node"]} nm</th><td>{c(f"{p["size_7nm_mm2"]:.0f}", JD)}</td><td colspan="4">{c(f"{p["area_mm2"]:.0f}", JD)} mm2 die: over the {c("858", JD)} mm2 reticle limit</td></tr>')
            continue
        rows.append(f'<tr><th scope="row">{"4 HBM3E stacks" if p["design"] == "hbm-4" else "LPDDR5X x8"}, {p["node"]} nm</th><td>{c(f"{p["size_7nm_mm2"]:.0f}", JD)}</td><td>{c(f"{p["area_mm2"]:.0f}", JD)} mm2, {c(f"{p["die_yield"] * 100:.0f}%", JD)} yield</td>'
                    f'<td>{c(f"${p["chip_usd"]:,.0f}", JD)} ({c(f"${p["chip_usd_low"]:,.0f}", JD)} to {c(f"${p["chip_usd_high"]:,.0f}", JD)})</td><td>{c(f"${p["price_per_hour"]:.2f}", JD)}</td>'
                    f'<td>{"n/a" if p["rule_price_per_hour"] is None else c(f"${p["rule_price_per_hour"]:.2f}", JD)}</td></tr>')
    table = ('<div class="tw" tabindex="0" role="region" aria-label="Chip cost table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Chip and node</th><th scope="col">Logic at 7 nm (mm2)</th><th scope="col">Die and yield</th>'
             '<th scope="col">Chip cost (low to high inputs)</th><th scope="col">Price per hour, die-cost model</th><th scope="col">Price per hour, price rule</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')
    text = (f'<p>The price rule of INV-08 charges a chip by die area and memory in relative units. A die-cost and yield model replaces it: dies per wafer, a negative-binomial yield, wafer cost per node, test, memory, package and board, every input a range with a source or marked assumed. '
            f'The node barely moves the cost per task: across 7, 5 and 3 nm it differs by {c(f"{V["node_effect_ratio"]["gmean"]:.2f}x", JD)} (at most {c(f"{V["node_effect_corners"]["max"]:.2f}x", JD)} with every input at a corner), against {c(f"{V["memory_choice_simulated"]["gmean"]:.1f}x", JD)} for the memory choice. '
            f'The die is {c(f"${hbm7["die_usd"]:,.0f}", JD)} of a {c(f"${hbm7["chip_usd"]:,.0f}", JD)} chip; HBM at its spot price raises the chip\'s cost per task by {c(f"{V["hbm_spot_over_long_term"]:.2f}x", JD)}, against {c(f"{V['memory_choice_simulated']['gmean']:.1f}x", JD)} for the choice between HBM at its 2026 middle price and LPDDR5X. '
            f'A 12 nm die of the same design would be over the reticle limit. The price rests on an H100 anchor at $3.00 an hour (assumed), so the model fixes relative prices, not the absolute level.</p>')
    drawer = (f'<details class="drawer" id="diecost-table"><summary>Chip cost, yield and price per hour by node and die size</summary>{table}'
              f'<p class="src">Inputs and sources: {blob(MD)}. Two die sizes: 350 mm2 is the lab\'s logic allowance, 700 mm2 doubles it and is priced without extra speed.</p></details>')
    return (f'<section id="die-cost" data-name="die cost and yield"><div class="wrap"><h2>A die-cost model: the process node moves the cost per task far less than the memory does</h2>'
            f'<p class="lead">RQ-21 asked what an older node delivers at a real price. With HBM, package and board most of a chip\'s cost, the node is a small term.</p>{text}{fig}{drawer}</div></section>')


# ======================================================================================================================
# Dependability
# ======================================================================================================================
def dependability_html():
    D = J(JF)
    a = D["meta"]["anchor"]
    rows = D["rows"]
    cap = [r for r in rows if r["design"] == "capacity-first" and r["workload"] == "agent"][0]
    spd = [r for r in rows if r["design"] == "speed-first" and r["workload"] == "agent"][0]
    fl = D["fleets"]
    t = ('<div class="tw" tabindex="0" role="region" aria-label="Dependability table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Design (70B, agent workload)</th><th scope="col">Chips per instance</th><th scope="col">Instance MTTF (hours)</th>'
         '<th scope="col">Sessions lost per failure</th><th scope="col">Extra cost per task, middle</th><th scope="col">Pessimistic</th></tr></thead><tbody>')
    for r in (cap, spd):
        t += (f'<tr><th scope="row">{r["design"].capitalize()}</th><td>{c(str(r["chips_per_instance"]), JF)}</td><td>{c(f"{r["instance_mttf_h"]:,.0f}", JF)}</td><td>{c(f"{r["sessions_per_instance"]:.0f}", JF)}</td>'
              f'<td>{c(f"{r["cases"]["middle"]["extra_cost_share"] * 100:.4f}%", JF)}</td><td>{c(f"{r["cases"]["high"]["extra_cost_share"] * 100:.2f}%", JF)}</td></tr>')
    t += "</tbody></table></div>"
    text = (f'<p>A failure costs an agent task its KV cache, one step to repeat and, where tool actions cannot be repeated, the task. One public rate anchors the model: {c(str(a["unexpected_interruptions"]), JF)} unexpected interruptions in {c(str(a["days"]), JF)} days on {c(f"{a["gpus"]:,}", JF)} GPUs '
            f'({HPREF}, 1.7, defines the terms; the run is {refs.cite(["llama3"])}), {c(f"{a["fit"]:,.0f}", JF)} FIT, an MTTF of {c(f"{a["mttf_chip_h"]:,.0f}", JF)} hours per chip. A fleet of {c(f"{fl[1]["chips"]:,}", JF)} chips sees a failure every {c(f"{fl[1]["interval_h"]:.0f}", JF)} hours; '
            f'the {c(f"{fl[2]["chips"]:,}", JF)}-chip cluster every {c(f"{fl[2]["interval_h"]:.1f}", JF)}. An instance of <i>n</i> chips fails when any chip does, so a {c(str(spd["chips_per_instance"]), JF)}-chip speed-first instance fails every {c(f"{spd["instance_mttf_h"]:,.0f}", JF)} hours and takes '
            f'{c(f"{spd["sessions_per_instance"]:.0f}", JF)} sessions with it, against {c(f"{cap["sessions_per_instance"]:.0f}", JF)} for a {c(str(cap["chips_per_instance"]), JF)}-chip instance. In cost the effect is small: {c(f"{cap["cases"]["middle"]["extra_cost_share"] * 100:.4f}%", JF)} and '
            f'{c(f"{spd["cases"]["middle"]["extra_cost_share"] * 100:.2f}%", JF)} of the cost per successful task.</p>')
    drawer = (f'<details class="drawer" id="dependability-table"><summary>The dependability model: inputs, both designs and the pessimistic case</summary>{t}'
              f'<p class="src">Middle case: the rate of the published run, a repair of 10 minutes, a restart that loses half a task, 5% of hit tasks not retryable (assumed). Pessimistic: four times the rate, a repair of one hour, 20% not retryable. {tag("R4")} task durations from INV-20; the failure rate is one public figure for a training job, carried over as an assumed range. {blob(MF)}.</p></details>')
    return (f'<section id="dependability" data-name="dependability"><div class="wrap"><h2>A failure is a blast-radius question more than a cost question</h2>{text}{drawer}</div></section>')


# ======================================================================================================================
# Fallacies and pitfalls
# ======================================================================================================================
def _gb10_curve():
    d = J(f"{INV}/inv26b_gb10_score.json")
    cur = [x for x in d["concurrency_curves"] if x["config"] == "baseline"][0]["points"]
    pu = {c_["concurrency"]: c_["binding"]["measured_tok_s_per_user"] for c_ in d["cells"] if c_["stage"] == "8b-bf16" and c_["config"] == "baseline"}
    return cur, pu


def pitfalls_items():
    A, D, Dd, F, R = J(JA), J(JD), J(JD), J(JF), J(JR)
    cur, pu = _gb10_curve()
    tot16 = [p for p in cur if p["concurrency"] == 16][0]["measured_vs_c1"]
    per16 = pu[16] / pu[1]
    X20 = J(f"{INV}/inv20_crossover_map.json")["sizes"]["70b"]["summary"]
    cap = [r for r in F["rows"] if r["design"] == "capacity-first" and r["workload"] == "agent"][0]
    spd = [r for r in F["rows"] if r["design"] == "speed-first" and r["workload"] == "agent"][0]
    des = {d["id"]: d for d in R["designs"]}
    V = D["verdict"]
    tool_lo = min(x["tool_share"] for x in A["baseline_cells"].values())
    tool_hi = max(x["tool_share"] for x in A["baseline_cells"].values())
    sh = A["stack_task_shares"]
    t_lo, t_hi = min(v["tool"] for v in sh.values()), max(v["tool"] for v in sh.values())
    audit = J(JS)
    mx = max(abs(r["gmean_energy_as_reduction"] - r["inv06_median_energy_reduction"]) for r in audit["levers"] if r["inv06_median_energy_reduction"] is not None)
    d1 = des["cap"]["phases"]["decode_1"]
    from mdlite import read
    if "names memory bandwidth in 30" not in read(f"{INV}/inv26_memory_without_hbm.md"):
        raise SystemExit("hp.py: INV-26's text no longer says the doubling test names memory bandwidth in 30 cells")
    v26 = J(f"{INV}/inv26_memory_without_hbm.json")["verdict"]
    S35 = J(J35)["summary"]
    p35lo = c(f"{S35['2026_8b_over_gpu'][0]:.1f}x", J35)
    p35hi = c(f"{max(S35['2026_8b_over_gpu'][1], S35['2027_8b_over_gpu'][1]):.1f}x", J35)
    gpu8 = [x["no_hbm_over_gpu"] for x in v26["cells"] if x["size"] == "8b" and x["no_hbm_over_gpu"]]
    pos = J(f"{INV}/inv26b_gb10_score.json")["position_counts"]
    kv_in, kv_n = pos["kv_capacity_sessions"]["inside"], sum(pos["kv_capacity_sessions"].values())
    sp_in, sp_n = pos["tokens_per_s_per_user"]["inside"], sum(pos["tokens_per_s_per_user"].values())
    l4 = J(f"{INV}/inv04_gpu_vs_prediction.json")["summary"]
    ridges = [max(d["ridge_flop_per_byte"].values()) for d in R["designs"] if d["kind"] == "sim"]
    ridges = [min(d["ridge_flop_per_byte"].values()) for d in R["designs"] if d["kind"] == "sim" and d["id"] != "speed"] + [max(ridges)]
    assert X20["cost_capacity_wins"] == X20["cells"] == X20["latency_speed_wins"], "INV-20: the speed-first chip no longer costs more in every case; the pitfall's claim needs rewording"
    return [
        dict(id="peak-tokens", kind="Pitfall", kn=c(f"{tot16:.1f}x", JS) + " throughput",
             claim=f"On a real GPU, 16 users together get {c(f'{tot16:.1f}', JS)} times the tokens per second of one user, but each gets only {c(f'{per16:.2f}', JS)} times their single-user speed.", title="Quoting peak tokens per second without a session count", num=c(f"{tot16:.1f}x", JS),
             line=f"On a measured DGX Spark, 16 sessions raise total tokens per second {c(f'{tot16:.1f}x', JS)} while each user's speed falls to {c(f'{per16:.2f}x', JS)} of its one-session value.",
             tag=("R1",), ev=f'<p>On the rented DGX Spark (Llama-3-8B, BF16) total throughput rose {c(f"{tot16:.1f}x", JS)} from one session to sixteen, and the speed each user saw fell from {c(f"{pu[1]:.1f}", JS)} to {c(f"{pu[16]:.1f}", JS)} tokens per second. A figure with no session count hides which one it is. See <a href="/hardware">the GB10 run</a>.</p>',
             lit=["tracelab", "aaagentperf"]),
        dict(id="per-user-speed", kind="Pitfall", kn=f"{c(str(X20['cost_capacity_wins']), JS)} of {c(str(X20['cells']), JS)} cost more",
             claim=f"The speed-first (SRAM) chip finishes sooner in {c(str(X20['latency_speed_wins']), JS)} of {c(str(X20['cells']), JS)} simulated 70B cases but costs more per task in all {c(str(X20['cost_capacity_wins']), JS)}.", title="Tokens per second per user as the only metric for agents", num=c(f"{X20['cost_capacity_wins']} of {X20['cells']}", JS),
             line=f"The speed-first design finishes tasks sooner in {c(str(X20['latency_speed_wins']), JS)} of {c(str(X20['cells']), JS)} map cells and costs more per successful task in {c(str(X20['cost_capacity_wins']), JS)} at the simulator's price rule.",
             tag=("R4",), ev=f'<p>In the 70B map the speed-first design shortens the task by {pc(1 - X20["latency_ratio_max"], 0, JS)} to {pc(1 - X20["latency_ratio_min"], 0, JS)} and costs {c(f"{X20["cost_ratio_min"]:.1f}x", JS)} to {c(f"{X20["cost_ratio_max"]:.0f}x", JS)} as much per successful task at the simulator\'s price rule. A buyer pays for finished tasks, not for tokens per second. See <a href="/levers/speed-vs-capacity">speed or capacity</a>.</p>',
             lit=["trtllmblog", "aaagentperf"]),
        dict(id="tool-waits", kind="Fallacy", kn=fx(A["after_stack"]["spec"]["bound_time"]["min"], 1) + " to " + fx(A["after_stack"]["spec"]["bound_time"]["max"], 1) + " cap",
             claim=f"Even if decoding were free, tool waits cap an agent task's speed-up at {c(f'{A['after_stack']['spec']['bound_time']['min']:.1f}', JA)} to {c(f'{A['after_stack']['spec']['bound_time']['max']:.1f}', JA)} times.", title="A faster model makes an agent task proportionally faster", num=fx(A["after_stack"]["spec"]["bound_time"]["min"], 1) + " to " + fx(A["after_stack"]["spec"]["bound_time"]["max"], 1),
             line=f"Tool waits are {pc(t_lo)} to {pc(t_hi)} of task time after the stack, so a decode-only lever is bounded between {fx(A['after_stack']['spec']['bound_time']['min'], 1)} and {fx(A['after_stack']['spec']['bound_time']['max'], 1)} across the cells ({fx(A['after_stack']['spec']['bound_time']['gmean'], 1)} geometric mean).",
             tag=("R4",), ev=f'<p>Amdahl\'s law {refs.cite(["hp"])}: a lever cannot gain more than 1 / (1 - <i>p</i>). In the baseline the tool wait is {pc(tool_lo)} to {pc(tool_hi)} of task time; after the stack, {pc(t_lo, 1)} to {pc(t_hi, 1)}. A lever that touches decode alone is bounded by {fx(A["after_stack"]["spec"]["bound_time"]["min"], 1)} to {fx(A["after_stack"]["spec"]["bound_time"]["max"], 1)}. See <a href="/what-pays#amdahl">the Amdahl table</a>.</p>',
             lit=["hp"]),
        dict(id="capacity", kind="Fallacy", kn=c("30 of 30", JS),
             claim=f"Cheap large memory in place of HBM left bandwidth, not capacity, the limit in {c('30', JS)} of {c('30', JS)} simulated cases.", title="More memory capacity always helps", num=c("30 of 30", JS),
             line="Without HBM, bandwidth bound every bracketed cell: capacity was never the limit.",
             tag=("R4",), ev=f'<p>Replacing HBM with 64 to 512 GB of LPDDR5X or DDR5 per chip left bandwidth as the limit in {c("30", JS)} of {c("30", JS)} bracketed cells, and the best such design cost {c(f"{min(gpu8):.1f}x", JS)} to {c(f"{max(gpu8):.1f}x", JS)} the best GPU at 8B at the simulator&#x27;s price rule ({p35lo} to {p35hi} at 2026 and 2027 memory prices). The roofline shows why: decode of one sequence does about {c(f"{d1["oi"]:.1f}", JR)} FLOP per byte. See <a href="/hardware#no-hbm">memory without HBM</a>.</p>',
             lit=["roofline"]),
        dict(id="decode-peak", kind="Pitfall", kn=pc(d1["attainable_tflops"] / des["cap"]["peak_tflops"], 1, JR) + " of peak",
             claim=f"Decoding one sequence uses {pc(d1['attainable_tflops'] / des['cap']['peak_tflops'], 1, JR)} of the capacity-first chip's peak arithmetic rate: it waits on memory.", title="Reading peak FLOP/s as the capability for decode", num=pc(d1["attainable_tflops"] / des["cap"]["peak_tflops"], 1, JR),
             line=f"On the capacity-first chip, decode of one sequence reaches {pc(d1['attainable_tflops'] / des['cap']['peak_tflops'], 1, JR)} of peak compute: the roof is memory bandwidth.",
             tag=("R4",), ev=f'<p>The roofline puts decode at {c(f"{d1["oi"]:.2f}", JR)} FLOP per byte against ridges of {c(f"{min(ridges):,.0f}", JR)} to {c(f"{max(ridges):,.0f}", JR)}, so the attainable rate is the bandwidth times {c(f"{d1["oi"]:.2f}", JR)}. A chip sold on peak TFLOP/s is sold on the phase that waits. See <a href="/hardware#roofline">the rooflines</a>.</p>',
             lit=["roofline", "hp"]),
        dict(id="ratios", kind="Pitfall", kn=c(f"{mx * 100:.0f} points", JS),
             claim=f"Averaging percentages instead of ratios shifted the lab's gains by up to {c(f'{mx * 100:.0f}', JS)} points.", title="Averaging ratios or percentages arithmetically", num=c(f"{mx * 100:.0f} points", JS),
             line=f"The lab's own tables once averaged percentages of unlike cases; they now use the geometric mean, which moves some gains by up to {c(f'{mx * 100:.0f}', JS)} points: average ratios with the geometric mean, not the arithmetic mean.",
             tag=("R4",), ev=f'<p>{HPREF}, 1.8: summarise ratios with the geometric mean and state the spread. The audit found an arithmetic mean of per-cell percentages in the speed-first map and replaced it; the geometric mean of INV-06\'s per-cell gains differs from the median per cent by up to {c(f"{mx * 100:.0f}", JS)} points on energy. See {blob(MS, "the audit")}.</p>',
             lit=["hp"]),
        dict(id="unchecked-sim", kind="Pitfall", kn=c(f"{kv_in} of {kv_n}", JS),
             claim=f"A prediction made before a real DGX Spark run held for memory capacity in {c(str(kv_in), JS)} of {c(str(kv_n), JS)} cases but for per-user speed in only {c(str(sp_in), JS)} of {c(str(sp_n), JS)}.", title="Trusting a simulator never checked against hardware", num=c(f"{kv_in} of {kv_n}", JS),
             line=f"A prediction committed before a rented DGX Spark run held for memory capacity in {c(f'{kv_in} of {kv_n}', JS)} cells and for per-user speed in {c(f'{sp_in} of {sp_n}', JS)}.",
             tag=("R1", "R4"), ev=f'<p>The simulator\'s GB10 prediction was committed before the run. It held for KV capacity in {c(str(kv_in), JS)} of {c(str(kv_n), JS)} cells and for tokens per second per user in {c(str(sp_in), JS)} of {c(str(sp_n), JS)}; the L4 run agreed in sign on {c(str(l4["sign_agrees"]), JS)} of {c(str(l4["sign_compared"]), JS)} comparable rows. A model is a hypothesis until its sign and size are scored on hardware. See <a href="/gpu-check">the GPU check</a>.</p>',
             lit=["hp"]),
        dict(id="node-first", kind="Pitfall", kn=c(f"{V['node_effect_ratio']['gmean']:.2f}x", JD) + " from node",
             claim=f"Moving from 7 nm to 3 nm changes hardware cost per task by {c(f'{V['node_effect_ratio']['gmean']:.2f}', JD)} times; the memory choice changes it {c(f'{V['memory_choice_simulated']['gmean']:.1f}', JD)} times.", title="Choosing the process node before the memory", num=c(f"{V['node_effect_ratio']['gmean']:.2f}x", JD),
             line=f"The node moves cost per task by {c(f'{V['node_effect_ratio']['gmean']:.2f}x', JD)}; the memory choice moves it {c(f'{V['memory_choice_simulated']['gmean']:.1f}x', JD)}.",
             tag=("R4",), ev=f'<p>With the die-cost model, a 3 nm die costs {c(f"{V["cost_3nm_over_7nm"]["gmean"]:.2f}x", JD)} the cost per task of a 7 nm die while its dynamic energy per operation falls to {c(f"{V["energy_3nm_over_7nm"]:.2f}x", JD)} (assumed). HBM at its spot price raises the chip\'s cost per task by {c(f"{V["hbm_spot_over_long_term"]:.2f}x", JD)}, against {c(f"{V['memory_choice_simulated']['gmean']:.1f}x", JD)} for the choice between HBM at its 2026 middle price and LPDDR5X. See <a href="/questions#rq21">RQ-21</a>.</p>',
             lit=["hp"]),
        dict(id="series", kind="Pitfall", kn=c(f"{spd['chips_per_instance'] // cap['chips_per_instance']}x", JF) + " as often",
             claim=f"A {c(str(spd['chips_per_instance']), JF)}-chip model instance fails {c(f'{spd['chips_per_instance'] / cap['chips_per_instance']:.0f}', JF)} times as often as a {c(str(cap['chips_per_instance']), JF)}-chip one, since any chip failing stops it.", title="Forgetting that an instance fails when any chip does", num=c(f"{spd['chips_per_instance'] // cap['chips_per_instance']}x", JF),
             line=f"A {c(str(spd['chips_per_instance']), JF)}-chip instance fails {c(f'{spd['chips_per_instance'] / cap['chips_per_instance']:.0f}x', JF)} as often as a three-chip one and takes {c(f'{spd['sessions_per_instance']:.0f}', JF)} sessions with it.",
             tag=("R4", "judg"), ev=f'<p>A series system fails when any part does {refs.cite(["hp"])}, so the instance rate is <i>n</i> times the chip rate. At the failure rate of a published training run {refs.cite(["llama3"])} the extra cost per task is {c(f"{cap["cases"]["middle"]["extra_cost_share"] * 100:.4f}%", JF)} for the three-chip design and {c(f"{spd["cases"]["middle"]["extra_cost_share"] * 100:.2f}%", JF)} for the 280-chip one: small in cost, but a failure takes every session on the instance with it. See <a href="/hardware#dependability">dependability</a>.</p>',
             lit=["llama3", "hp"]),
    ]


def pitfalls_figure():
    cur, pu = _gb10_curve()
    rows = []
    s = ['<svg class="chart" viewBox="0 0 560 150" role="img" aria-label="Measured on a DGX Spark: total throughput and each user\'s speed against the number of sessions">']
    left, vmax, bw = 180, 3.0, 300
    items = [("Total tokens per second", [(p["concurrency"], p["measured_vs_c1"]) for p in cur], "c2"),
             ("Each user's tokens per second", [(k, pu[k] / pu[1]) for k in (1, 4, 8, 16)], "c1")]
    y = 10
    for name, pts, cls in items:
        s.append(f'<text x="{left - 8}" y="{y + 28}" text-anchor="end" class="lab">{name}, 16 sessions</text>')
        v = pts[-1][1]
        s.append(f'<rect class="bar {cls}" x="{left}" y="{y + 10}" width="{bw * v / vmax:.1f}" height="26" rx="3"/>')
        s.append(f'<text x="{left + bw * v / vmax + 8:.1f}" y="{y + 28}" class="val">{c(f"{v:.2f}x", JS)}</text>')
        y += 52
    s.append(f'<line class="tgt" x1="{left + bw / vmax:.1f}" x2="{left + bw / vmax:.1f}" y1="4" y2="116"/><text x="{left + bw / vmax:.1f}" y="134" text-anchor="middle" class="lab">one session = 1.0x</text></svg>')
    return ('<figure class="fig"><figcaption><b>One run, two answers: throughput up, each user slower</b></figcaption>' + wrap("".join(s), "Measured DGX Spark throughput and per-user speed at 16 sessions against 1")
            + f'<p class="src"><span class="mtag r1">R1 GPU measured</span> Llama-3-8B, BF16, no prefix cache, on a rented DGX Spark, 16 sessions against 1 (INV-26b). Source: {blob(INV + "/inv26b_gb10_score.json")}.</p></figure>')


def pitfalls_body():
    items = pitfalls_items()
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/method">Method</a> · fallacies and pitfalls</p>'
            '<h1>Fallacies and pitfalls in judging a chip for agent workloads</h1>'
            '<p class="lead">Nine ways a number can mislead when a chip, or a system, is judged for agent work, each set against the lab\'s evidence.</p>'
            '<nav class="lnav" aria-label="Other pages"><a href="/method">The method →</a><a href="/references">References →</a></nav></div></section>')
    fig = pitfalls_figure()
    drawers = []
    for it in items:
        lit = ("<p><b>In the literature.</b> " + " ".join(refs.cite([x]) for x in it["lit"]) + "</p>") if it["lit"] else ""
        drawers.append(f'<details class="drawer pitfall" id="pf-{it["id"]}"><summary><span class="pfk">{it["kind"]}</span> {escape(it["title"])}</summary>'
                       f'<p class="pfline">{it["line"]}</p><p><b>The lab\'s evidence.</b></p>{it["ev"]}{lit}</details>')
    note = (f'<p class="src">The form follows {HPREF}, 1.11 and 1.12. Each item states a fallacy (a widely held belief the evidence contradicts) or a pitfall (a trap that is easy to fall into). Every figure states its rung; '
            f'the simulated ones are R4, and nothing here was measured on the lab\'s own chip designs.</p>')
    sec = f'<section id="items" data-name="the nine items"><div class="wrap"><h2>The nine items, each with the lab\'s evidence</h2>{fig}{"".join(drawers)}{refs.panel_drawer("pitfalls")}{note}</div></section>'
    return hero + sec


def pitfalls_findings():
    return [(it["claim"], it["kn"], it["tag"]) for it in pitfalls_items()]


def pitfalls_entry():
    return ("Fallacies and pitfalls: Inference Architecture Lab",
            "Nine fallacies and pitfalls in judging a chip for agent workloads, in the form of Hennessy and Patterson's quantitative method, each with the lab's evidence and the literature.",
            pitfalls_body(), False)


def method_note():
    D = J(JD)
    return (f'<section id="quantitative-method" data-name="the quantitative method"><div class="wrap"><h2>The quantitative method</h2>'
            f'<p>The lab follows the method of {HPREF} {refs.cite(["hp"])}: a roofline for each design (4.10, ch. 7), Amdahl bounds on every lever (1.9), a die-cost and yield model in place of an assumed price (1.6), '
            f'a dependability estimate (1.7), geometric means with their spread for every ratio across cells (1.8), and a list of fallacies and pitfalls (1.11 and 1.12). '
            f'Each result keeps its rung tag, and an input without a source is marked assumed. See <a href="/pitfalls">the fallacies and pitfalls</a>, <a href="/hardware#roofline">the rooflines</a>, '
            f'<a href="/what-pays#amdahl">the Amdahl bounds</a> and <a href="/levers/speed-vs-capacity#die-cost">the die-cost model</a>.</p></div></section>')
