"""The end of prefill as a load release (INV-32, RQ-26): the section of /hardware and the card of /questions.

Every figure is read from results/investigation/inv32_load_release.json and registered through `arch.calc`, so the number trace covers it.

  release_html()      the /hardware section: answer first, one graphic (the steps the workload makes against what an unstaged regulator takes), a closed drawer
  card_numbers()      the figures the /questions card uses
"""
from html import escape

from arch import J, blob, calc, tag
from charts import wrap

INV = "results/investigation"
JR = f"{INV}/inv32_load_release.json"
MR = f"{INV}/inv32_load_release.md"
SZ = {"70b": "70B", "8b": "8B"}
WLS = {"measured": "measured interactive", "tracelab": "TraceLab interactive"}
NAMEZ = {"capacity": "capacity-first", "speed": "speed-first"}


def c(s):
    return calc(s, f"computed from {JR}")


def a0(v):
    return c(f"{v:,.0f} A")


def card_numbers():
    R = J(JR)
    H = R["headline"]["by_design"]
    C, S = H["capacity"], H["speed"]
    return R, C, S


def _val(R, design, key):
    """Median over the four cells of a design of one verdict-cell field."""
    xs = sorted(v[key] for v in R["verdict_cells"] if v["design"] == design and v[key] is not None)
    return xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2


def release_svg(R):
    """Horizontal bars, in amperes per chip: for each chip the three steps the workload makes (decode to idle at a tool wait, prefill to decode, wake into prefill after a wait; medians of the
    four cells) and INV-27b's envelope; a line at what a 12 V regulator takes unstaged."""
    mit = R["mitigations"]
    W, L, Rm, rh, top = 640, 200, 70, 24, 26
    vmax = 760.0
    X = lambda v: L + (W - L - Rm) * v / vmax   # noqa: E731
    rows = []
    for d in ("capacity", "speed"):
        rows.append((f"{NAMEZ[d].capitalize()}: tool-wait drop", _val(R, d, "di_wait_p50_light_a"), "c1", d))
        rows.append((f"{NAMEZ[d].capitalize()}: end of prefill", _val(R, d, "pd_p50_capacity_a"), "c2", d))
        rows.append((f"{NAMEZ[d].capitalize()}: wake into prefill", _val(R, d, "wake_prefill_p50_light_a"), "c3", d))
        rows.append((f"{NAMEZ[d].capitalize()}: INV-27b envelope", float(mit[d]["envelope_step_a"]), "env", d))
    H = top + len(rows) * rh + 8 * 1 + 40
    s = [f'<svg class="chart rl" viewBox="0 0 {W} {H}" role="img" aria-label="Steps of core current per chip: decode to idle, end of prefill and wake into prefill, against the envelope of INV-27b and what an unstaged, assumed 12 V regulator takes">']
    for t in (0, 100, 200, 300, 400, 500, 600, 700):
        s.append(f'<line class="grid" x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{top - 8}" y2="{H - 34}"/><text x="{X(t):.1f}" y="{H - 20}" text-anchor="middle" class="lab">{t}</text>')
    s.append(f'<text x="{X(380):.1f}" y="{H - 5}" text-anchor="middle" class="lab">core-current step per chip, amperes at 0.75 V (median of four cells)</text>')
    y = top
    for i, (lab, v, cls, d) in enumerate(rows):
        yy = y + i * rh + (6 if i >= 4 else 0)
        s.append(f'<text x="{L - 8}" y="{yy + 15}" text-anchor="end" class="lab">{escape(lab)}</text>')
        s.append(f'<rect class="bar {cls}" x="{L}" y="{yy + 3}" width="{max(2.0, X(v) - L):.1f}" height="16" rx="2"><title>{escape(c(f"{lab}: {v:,.0f} A"))}</title></rect>')
        s.append(f'<text x="{X(v) + 6:.1f}" y="{yy + 15}" class="val">{c(f"{v:,.0f}")}</text>')
    for d, dash in (("capacity", ""), ("speed", " dash")):
        g = mit[d]["free_step_a"]["A"]["release"]
        yy0 = top + (0 if d == "capacity" else 4 * rh + 6)
        s.append(f'<line class="unst{dash}" x1="{X(g):.1f}" x2="{X(g):.1f}" y1="{yy0}" y2="{yy0 + 4 * rh}"/>')
    s.append("</svg>")
    return "".join(s)


def release_html():
    R, C, S = card_numbers()
    mit = R["mitigations"]
    gC, gS = mit["capacity"]["free_step_a"]["A"]["release"], mit["speed"]["free_step_a"]["A"]["release"]
    lead = ("An assumed 12 V regulator falls far more slowly than it rises, so a large drop in load current has to be staged. The largest drop the workload makes is the end of prefill, not the wait for a tool; "
            "it is also well below the design-limit envelope the staging was sized on.")
    stg = [mit[d]["staged"][f"{s} class A"] for d in ("capacity", "speed") for s in ("70b", "8b")]
    tp = [mit[d]["taper"][s] for d in ("capacity", "speed") for s in ("70b", "8b")]
    fl = [mit[d]["floor"][s] for d in ("capacity", "speed") for s in ("70b", "8b")]
    text = (f'<p><b>Yes, among the load steps the workload makes.</b> On the capacity-first chip the end of prefill drops the core current by {c(f"{C["pd_capacity_p50"][0]:,.0f}")} to {c(f"{C["pd_capacity_p50"][1]:,.0f}")} A, '
            f'{c(f"{C["pd_over_di"][0]:.1f}")} to {c(f"{C["pd_over_di"][1]:.1f}")} times the {c(f"{C["di_light_p50"][0]:,.0f}")} to {c(f"{C["di_light_p50"][1]:,.0f}")} A of the drop when the chip goes idle at a tool wait, and it happens '
            f'{c(f"{C["rate_ratio"][0]:.1f}")} to {c(f"{C["rate_ratio"][1]:,.0f}")} times as often (once per model call against once per wait that empties the chip). On the speed-first chip the step is smaller, {c(f"{S["pd_capacity_p50"][0]:,.0f}")} to {c(f"{S["pd_capacity_p50"][1]:,.0f}")} A, '
            f'because its static power is so large that decode draws what an idle chip draws. An assumed 12 V regulator takes {c(f"{gC:,.0f}")} A of release unstaged on the capacity-first chip, so the end of prefill needs staging and the tool wait does not.</p>'
            f'<p><b>No, against the figure the staging was sized on.</b> INV-27b\'s envelope of {c(f"{C["envelope_a"]:,.0f}")} A is the whole range from parked tiles to 1.3 times the limit current, a design limit and not a step the workload makes. The simulated end of prefill is {c(f"{C["pd_share_of_envelope"][0] * 100:.0f}%")} of it on the capacity-first chip '
            f'and {c(f"{S["pd_share_of_envelope"][0] * 100:.0f}%")} to {c(f"{S["pd_share_of_envelope"][1] * 100:.0f}%")} on the speed-first chip, in all {c(str(R["headline"]["cells"]))} cells, because the simulator\'s compute runs at 55% of peak. '
            f'The largest single step is the wake into prefill after a wait, {c(f"{C["wake_light_p50"][0]:,.0f}")} to {c(f"{C["wake_light_p50"][1]:,.0f}")} A.</p>'
            f'<p><b>What it costs to stage.</b> Ramping the arrays down over {c(f"{min(x["staged_us"] for x in stg):.1f}")} to {c(f"{max(x["staged_us"] for x in stg):.1f}")} µs costs about {c(f"{max(x["energy_mj"] for x in stg):.2f}")} mJ a release; a scheduler taper costs '
            f'{c(f"{min(x["extra_latency_ms"] for x in tp):.0f}")} to {c(f"{max(x["extra_latency_ms"] for x in tp):.0f}")} ms to the finishing request; holding a current floor costs {c(f"{min(x["extra_pct_of_decode_chip_power"] for x in fl):.0f}%")} to {c(f"{max(x["extra_pct_of_decode_chip_power"] for x in fl):.0f}%")} of decode power. '
            f'Chunked prefill puts nothing near the megahertz anti-resonance of the power network: step rates are a few hertz to a few hundred.</p>')
    fig = (f'<figure class="fig" id="release-fig"><figcaption><b>The steps in core current the workload makes, against the envelope and against what an unstaged 12 V regulator takes</b></figcaption>'
           f'{wrap(release_svg(R), "Core-current steps per chip, scrolls sideways on a narrow screen")}'
           '<p class="legend xleg"><span><span class="sw rl1"></span> decode to idle at a tool wait</span><span><span class="sw rl2"></span> end of prefill, to decode</span><span><span class="sw rl3"></span> wake into prefill after a wait</span>'
           '<span><span class="sw rl4"></span> INV-27b envelope</span><span><span class="sw rl5"></span> unstaged release an assumed 12 V regulator takes (solid: capacity-first; dashed: speed-first)</span></p>'
           f'<p class="src">{tag("R4")} the simulator\'s step log at the capacity count of INV-26 and INV-28 (Llama-3-70B and 8B, measured and TraceLab workloads), with the first-order power-delivery model of INV-27b on top; first estimate, nothing measured on a board. Source: {blob(MR)}.</p></figure>')
    rows = []
    for v in R["verdict_cells"]:
        rows.append(f'<tr><th scope="row">{escape(WLS[v["workload"]])}, {SZ[v["size"]]}, {NAMEZ[v["design"]]}</th><td>{c(f"{v["pd_p50_capacity_a"]:,.0f}")}</td><td>{c(f"{v["pd_max_capacity_a"]:,.0f}")}</td>'
                    f'<td>{c(f"{v["di_wait_p50_light_a"]:,.1f}")}</td><td>{c(f"{v["wake_prefill_p50_light_a"]:,.0f}")}</td><td>{c(f"{v["pd_per_s_capacity"]:.2g}")}</td><td>{c(f"{v["pd_share_of_envelope_capacity"] * 100:.0f}%")}</td></tr>')
    table = ('<div class="tw" tabindex="0" role="region" aria-label="Release steps per cell, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Cell</th><th scope="col">End of prefill, median (A)</th><th scope="col">Largest (A)</th>'
             '<th scope="col">Decode to idle at a wait, light load (A)</th><th scope="col">Wake into prefill (A)</th><th scope="col">End-of-prefill events per second per chip</th><th scope="col">End of prefill over INV-27b envelope</th></tr></thead><tbody>'
             + "".join(rows) + '</tbody></table></div>')
    brk = [v for k, v in R["headline"]["f_equal_step_and_release"].items() if k.startswith("capacity") and isinstance(v, float)]
    drawer = (f'<details class="drawer" id="release-table"><summary>The numbers behind it: steps per cell, the assumptions that move them</summary>{table}'
              f'<p class="src">Core current is the idle power plus the core-rail share of each step\'s dynamic energy, over 0.75 V; one assumed share of memory energy on the core rail (0.3 for the capacity-first chip, 0.5 for the speed-first chip) moves the decode-to-idle step most: '
              f'above {c(f"{min(brk):.2f}")} the release at a tool wait is the larger one. The pipelined speed-first instance is modelled as one step-averaged block. Nine numbered assumptions and the limits: {blob(MR)}.</p></details>')
    return (f'<section id="release" data-name="the end of prefill as a load release"><div class="wrap"><h2>The end of prefill is the largest release the workload makes, and a regulator needs it staged</h2>'
            f'<p class="lead">{lead}</p>{text}{fig}{drawer}</div></section>')
