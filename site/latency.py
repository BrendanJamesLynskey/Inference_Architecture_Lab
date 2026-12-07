"""Latency as sessions rise (INV-47): a section for /levers/speed-vs-capacity and the numbers behind it. Every figure is read from
results/investigation/inv47_latency_at_concurrency.json and registered through `arch.calc`, so the number trace covers it.

  section(n)   the section, numbered n: the answer, one chart per model, a closed drawer with the knee table, and the next question

Standard library only.
"""
import math
from html import escape

import refs  # noqa: F401  (kept so the module loads the same way as its neighbours)
from arch import J, blob, calc, tag
from charts import wrap

INV = "results/investigation"
JG, MG = f"{INV}/inv47_latency_at_concurrency.json", f"{INV}/inv47_latency_at_concurrency.md"
JT, MT = f"{INV}/inv47b_step_trace.json", f"{INV}/inv47b_step_trace.md"
J49, M49 = f"{INV}/inv49_link_latency_default.json", f"{INV}/inv49_link_latency_default.md"
MODEL = {"8b": "Llama-3-8B", "70b": "Llama-3-70B"}
SCEN = {"AGS-1I": "interactive turns", "AGS-1U": "unattended sessions"}
ORDER = ["capacity", "speed", "h100", "b200", "lp8"]
SHORT = {"capacity": "capacity-first", "speed": "speed-first", "h100": "H100", "b200": "B200", "lp8": "LPDDR5X"}
FULL = {"capacity": "capacity-first (4 HBM3e stacks)", "speed": "speed-first (SRAM + HBM)", "h100": "H100 node", "b200": "B200 node", "lp8": "LPDDR5X appliance, 8 chips per instance"}
CLS = {"capacity": "ds1", "speed": "ds2", "h100": "ds3", "b200": "ds4", "lp8": "ds5"}
ROWS = [("tpot_ms_p50", "ms per token, median", 30.0), ("ttft_later_p90_s", "first token, later calls, 90th percentile (s)", 2.0)]


def c(s):
    return calc(s, f"computed from {JG}")


def usd(x):
    return f"${x:.4f}" if x < 0.1 else f"${x:.3f}" if x < 1 else f"${x:.2f}"


def chart(D, size):
    PW, PH, ml, mt, mb, mr = 300, 190, 46, 14, 34, 10
    W, H = 2 * PW + 20, 2 * PH + 40
    cells = D["cells"]
    xs = [r["n"] for k, cc in cells.items() if k.startswith(size) and not k.endswith("speed-bf16") for r in cc["curve"]]
    xlo, xhi = 10 ** math.floor(math.log10(min(xs))), 10 ** math.ceil(math.log10(max(xs)))
    s = [f'<svg class="chart lat" viewBox="0 0 {W} {H}" role="img" aria-label="{MODEL[size]}: median time per token and 90th-percentile time to first token against the sessions in the burst, five designs, interactive and unattended">']
    lx = 6
    for d in ORDER:                                            # legend
        s.append(f'<circle class="pt {CLS[d]}" cx="{lx + 5}" cy="10" r="5"/><text x="{lx + 14}" y="14" class="ptl">{SHORT[d]}</text>')
        lx += 22 + 7 * len(SHORT[d])
    s.append(f'<text x="{W - 4}" y="14" text-anchor="end" class="lab">triangle: knee</text>')
    for ri, (key, lab_, tgt) in enumerate(ROWS):
        vals = [r[key] for k, cc in cells.items() if k.startswith(size) and not k.endswith("speed-bf16") for r in cc["curve"] if r[key]]
        ylo, yhi = 10 ** math.floor(math.log10(min(vals + [tgt]))), 10 ** math.ceil(math.log10(max(vals + [tgt])))
        for ci, scen in enumerate(SCEN):
            ox, oy = ci * (PW + 20), 24 + ri * PH
            iw, ih = PW - ml - mr, PH - mt - mb
            X = lambda v: ox + ml + (math.log10(v) - math.log10(xlo)) / (math.log10(xhi) - math.log10(xlo)) * iw   # noqa: E731
            Y = lambda v: oy + mt + (1 - (math.log10(v) - math.log10(ylo)) / (math.log10(yhi) - math.log10(ylo))) * ih   # noqa: E731
            if ri == 0:
                s.append(f'<text x="{ox + ml}" y="{oy + 8}" class="glab">{SCEN[scen]}</text>')
            e = int(math.log10(xlo))
            while 10 ** e <= xhi:
                s.append(f'<line class="grid" x1="{X(10 ** e):.1f}" y1="{oy + mt}" x2="{X(10 ** e):.1f}" y2="{oy + mt + ih}"/><text x="{X(10 ** e):.1f}" y="{oy + mt + ih + 14}" text-anchor="middle" class="lab">{10 ** e:g}</text>')
                e += 1
            e = int(math.log10(ylo))
            while 10 ** e <= yhi:
                s.append(f'<line class="grid" x1="{ox + ml}" y1="{Y(10 ** e):.1f}" x2="{ox + ml + iw}" y2="{Y(10 ** e):.1f}"/><text x="{ox + ml - 5}" y="{Y(10 ** e) + 4:.1f}" text-anchor="end" class="lab">{10 ** e:g}</text>')
                e += 1
            s.append(f'<line class="tgt" x1="{ox + ml}" y1="{Y(tgt):.1f}" x2="{ox + ml + iw}" y2="{Y(tgt):.1f}"/><text x="{ox + ml + iw - 2}" y="{Y(tgt) - 3:.1f}" text-anchor="end" class="lab">{tgt:g} {"ms" if ri == 0 else "s"} target</text>')
            if ci == 0:
                s.append(f'<text transform="translate({ox + 9} {oy + mt + ih / 2:.1f}) rotate(-90)" text-anchor="middle" class="lab">{lab_}</text>')
            if ri == 1:
                s.append(f'<text x="{ox + ml + iw / 2:.1f}" y="{oy + PH - 2}" text-anchor="middle" class="lab">sessions in the burst</text>')
            for d in ORDER:
                cc = cells.get(f"{size}|{scen}|{d}")
                if not cc:
                    continue
                cur = [r for r in cc["curve"] if r[key]]
                if not cur:
                    continue
                pts = " ".join(f"{X(r['n']):.1f},{Y(r[key]):.1f}" for r in cur)
                t = c(f"{FULL[d]}, {MODEL[size]}, {SCEN[scen]}: {lab_} from {cur[0][key]:.2f} at {cur[0]['n']} sessions in the burst to {cur[-1][key]:.2f} at {cur[-1]['n']}")
                s.append(f'<polyline class="ln {CLS[d]}" points="{pts}"><title>{escape(t)}</title></polyline>')
                k = cc.get("at_knee")
                if k and k.get(key):
                    kx = sum(v for v in cc["knee_n"] if v) / len([v for v in cc["knee_n"] if v])
                    x, y = X(kx), Y(k[key])
                    s.append(f'<path class="kn {CLS[d]}" d="M{x - 5:.1f},{y - 4:.1f}L{x + 5:.1f},{y - 4:.1f}L{x:.1f},{y + 5:.1f}Z"><title>{escape(c(f"{FULL[d]} knee: {kx:.0f} sessions in the burst, {k['sessions']:.0f} in flight"))}</title></path>')
    s.append("</svg>")
    return "".join(s)


def kn(D, size, scen, d):
    cc = D["cells"].get(f"{size}|{scen}|{d}")
    return cc.get("at_knee") if cc else None


def table(D):
    rows = []
    for size in ("70b", "8b"):
        for scen in SCEN:
            for d in ORDER:
                cc = D["cells"].get(f"{size}|{scen}|{d}")
                k = kn(D, size, scen, d)
                head = f'<th scope="row">{MODEL[size]}, {SCEN[scen]}: {FULL[d]}</th>'
                if not k:
                    rows.append(f'<tr>{head}<td colspan="8">no count meets the target</td></tr>')
                    continue
                more = " or more" if any(s == "unbracketed" for s in cc["status"]) else ""
                rows.append(f'<tr>{head}<td>{c(str(k["devices"]))}</td><td>{c(f"{k["sessions"]:.0f}")}{more}</td><td>{c(f"{k["tpot_ms_p50"]:.1f}")}</td><td>{c(f"{k["ttft_later_p90_s"]:.2f}")}</td>'
                            f'<td>{c(f"{k["task_p50_s"]:.0f}")}</td><td>{c(usd(k["usd_per_task"]))}</td><td>{c(f"{k["kj_per_task"]:.1f}")}</td>'
                            f'<td>{c(f"{k["sessions_per_usd_hour"]:.2f}")} and {c(f"{k["sessions_per_kw"]:.1f}")}</td></tr>')
    return ('<div class="tw" tabindex="0" role="region" aria-label="Knee table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Cell and design</th><th scope="col">Accelerators</th>'
            '<th scope="col">Sessions in flight at the knee</th><th scope="col">ms per token, median</th><th scope="col">First token, 90th percentile (s)</th><th scope="col">Task time, median (s)</th>'
            '<th scope="col">Cost per successful task</th><th scope="col">Energy per task (kJ)</th><th scope="col">Sessions per dollar-hour and per kW</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')


def trace_table(T):
    rows = []
    for d in ("capacity", "speed", "b200"):
        t = T["terms"][f"70b/{d}"]
        rows.append(f'<tr><th scope="row">{FULL[d] if d != "b200" else "B200 node"}</th><td>{c(f"{t["chips"]}")} ({c(str(t["tp"]))} x {c(str(t["pp"]))})</td><td>{c(f"{t["roofline_ms"]:.2f}")}</td>'
                    f'<td>{c(f"{t["allreduce_latency_ms"]:.2f}")}</td><td>{c(f"{t["hops_ms"]:.2f}")}</td><td>{c(f"{t["step_overhead_ms"]:.1f}")}</td><td>{c(f"{t["step_mixed_ms"]:.1f}")}</td><td>{c(f"{t["tok_s_user_p50"]:.0f}")}</td></tr>')
    t1 = ('<div class="tw" tabindex="0" role="region" aria-label="Where one session\'s time goes, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Design, Llama-3-70B</th><th scope="col">Chips (tensor x pipeline)</th>'
          '<th scope="col">Chip\'s own work (ms)</th><th scope="col">All-reduce waiting (ms)</th><th scope="col">Stage hops (ms)</th><th scope="col">Scheduler and launch (ms)</th><th scope="col">Time per token (ms)</th><th scope="col">Tokens per second</th></tr></thead><tbody>'
          + "".join(rows) + '</tbody></table></div>')
    lats = (5.0, 2.0, 1.0, 0.5, 0.2)
    rows = []
    for z in ("70b", "8b"):
        for d in ("capacity", "speed", "b200"):
            rows.append(f'<tr><th scope="row">{MODEL[z]}, {SHORT[d]}</th>' + "".join(f'<td>{c(f"{T["alone_tok_s"][f"{z}|{d}|{us:g}"]:.0f}")}</td>' for us in lats) + '</tr>')
    t2 = ('<div class="tw" tabindex="0" role="region" aria-label="One session alone against link latency, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Tokens per second, one session alone, with the link latency per step at</th>'
          + "".join(f'<th scope="col">{c(f"{us:g}")} microseconds</th>' for us in lats) + '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')
    return t1, t2


def trace_text(T):
    sp, cp, bp = T["terms"]["70b/speed"], T["terms"]["70b/capacity"], T["terms"]["70b/b200"]
    ar = T["meta"]["measured_all_reduce_us"]
    a1 = T["alone_tok_s"]
    return (f'<p>The reason is one assumed number, not the SRAM. {c(f"{100 * sp["allreduce_latency_ms"] / sp["step_mixed_ms"]:.0f}")}% of the speed-first chip\'s {c(f"{sp["step_mixed_ms"]:.1f}")} ms a token is waiting: each token needs {c(str(sp["allreduces_per_token"]))} all-reduces between the {c(str(sp["tp"]))} chips that share a layer, '
            f'and the model charges {c(f"{sp["allreduce_us_each"]:.0f}")} microseconds for each, from an assumed {c("5")} microseconds a link step. Its own work, reading the weights from SRAM and the arithmetic, is {c(f"{sp["roofline_ms"]:.1f}")} ms, against {c(f"{cp["roofline_ms"]:.1f}")} ms on capacity-first and {c(f"{bp["roofline_ms"]:.1f}")} ms on B200. '
            f'A reported best-case measurement of an all-reduce between eight GPUs is {c(f"{ar[0]}")} to {c(f"{ar[1]}")} microseconds in all. At {c("1")} microsecond a step speed-first would decode alone at {c(f"{a1["70b|speed|1"]:.0f}")} tokens per second at 70B against {c(f"{a1["70b|b200|1"]:.0f}")} on B200 and {c(f"{a1["70b|capacity|1"]:.0f}")} on capacity-first; the order flips at about {c(f"{T["crossover_us"]["70b|b200"]:.0f}")} microseconds. '
            f'With the link at {c("1")} microsecond a step the speed-first design\'s cost per successful task is {c(f"{min(T["burst_1us_speed_cost_ratio"].values()):.1f}")}x to {c(f"{max(T["burst_1us_speed_cost_ratio"].values()):.1f}")}x the cheapest design\'s, not the {c(f"{min(T["burst_default_speed_cost_ratio"].values()):.1f}")}x to {c(f"{max(T["burst_default_speed_cost_ratio"].values()):.1f}")}x above, and capacity-first is still the cheapest per task in every cell. '
            f'So the lab cannot yet say whether one user is served faster: it depends on the chip-to-chip latency of a chip that does not exist, and the number of chips that share a layer.</p>')


def section(n):
    D = J(JG)
    T = J(JT)
    F = D["findings"]
    cells = D["cells"]

    def lead_ratio(size, scen, key):
        ak = {d: kn(D, size, scen, d)[key] for d in ORDER if kn(D, size, scen, d)}
        r = sorted(ak, key=ak.get, reverse=True)
        return r[0], r[1], ak[r[0]] / ak[r[1]]

    D49 = J(J49)
    K49, S49 = D49["knees"], D49["step_us"]["scale-up-switch"]["middle"]
    n_cap = sum(1 for f in F.values() if f["most_per_dollar"] == "capacity")
    b_d = lead_ratio("70b", "AGS-1I", "sessions_per_usd_hour")
    sp_cost = [kn(D, z, sc, "speed")["usd_per_task"] / kn(D, z, sc, F[f"{z}|{sc}"]["cheapest_per_task"])["usd_per_task"] for z in MODEL for sc in SCEN]
    al = {z: {d: cells[f"{z}|AGS-1I|{d}"]["alone"]["tok_s_user"] for d in ORDER} for z in MODEL}
    c128 = lambda d, k: cells[f"70b|AGS-1I|{d}"]["at_count"]["128"][k]   # noqa: E731
    lead = (f'<p class="lead">Per dollar and per watt, capacity-first holds the most sessions inside the latency target in {c(str(n_cap))} of {c("4")} cells; B200 leads it by {c(f"{100 * (b_d[2] - 1):.0f}")}% at 70B interactive turns, within the width of a knee. '
            f'Speed-first holds the most sessions in total and keeps its speed as load rises, at {c(f"{min(sp_cost):.1f}")}x to {c(f"{max(sp_cost):.1f}")}x the cost per task.</p>')
    text = (f'<p>Each design is run from {c("1")} to {c("1,024")} sessions at once, three seeds, at FP8 weights. The knee is the largest count at which 90% of calls still meet {c("2")} s to the first token and {c("30")} ms a token; for unattended sessions the task must also stay within {c("1.25")} times its light-load time. '
            f'One session alone on speed-first decodes at {c(f"{K49["middle"]["speed"]["alone_tok_s"]:.0f}")} tokens per second at 70B against {c(f"{K49["middle"]["capacity"]["alone_tok_s"]:.0f}")} on capacity-first and {c(f"{K49["middle"]["b200"]["alone_tok_s"]:.0f}")} on B200, with the link at {c(f"{S49:g}")} microseconds a step ({tag("R4")}, INV-49). At the earlier {c("5")} microseconds it was {c(f"{K49["5us"]["speed"]["alone_tok_s"]:.0f}")} against {c(f"{K49["5us"]["capacity"]["alone_tok_s"]:.0f}")} and {c(f"{K49["5us"]["b200"]["alone_tok_s"]:.0f}")}: all-reduce waiting, not the SRAM weights, set it (drawer below). '
            f'Its advantage is under load: at a burst of {c("128")} interactive turns it still gives {c(f"{c128("speed", "tok_s_user"):.0f}")} tokens per second and a {c(f"{c128("speed", "ttft_later_p90_s"):.2f}")} s first token, where the other four designs are past their knees. '
            f'At the knee an interactive turn takes {c(f"{min(kn(D, "70b", "AGS-1I", d)["task_p50_s"] / cells[f"70b|AGS-1I|{d}"]["light"]["task_p50_s"] for d in ORDER):.1f}")}x to {c(f"{max(kn(D, "8b", "AGS-1I", d)["task_p50_s"] / cells[f"8b|AGS-1I|{d}"]["light"]["task_p50_s"] for d in ORDER):.1f}")}x its light-load time: the per-call target does not bound the turn.</p>')
    figs = "".join(f'<figure class="fig" id="lat-fig-{z}"><figcaption><b>{MODEL[z]} (FP8): median time per token and 90th-percentile first token against the sessions in the burst; the triangle is the knee</b></figcaption>'
                   f'{wrap(chart(D, z), MODEL[z] + " latency chart")}'
                   f'<p class="src">{tag("R4")} AGS-1 interactive turns and unattended sessions, mean of three seeds; the dashed line is the target. Source: {blob(MG)}.</p></figure>' for z in ("70b", "8b"))
    rows49 = []
    for lv, lab_ in (("5us", "5 microseconds (INV-47's grid)"), ("1us", "1 microsecond (INV-47b)"), ("high", f"high, {D49['step_us']['scale-up-switch']['high']:g} microseconds"), ("middle", f"middle, {S49:g} microseconds (the default)"), ("low", f"low, {D49['step_us']['scale-up-switch']['low']:g} microseconds")):
        for d in ("capacity", "speed", "b200"):
            r = K49[lv][d]
            rows49.append(f'<tr><th scope="row">{SHORT[d]}, {lab_}</th><td>{c(f"{r["alone_tok_s"]:.0f}")}</td><td>{c(f"{r["knee_sessions"]:.0f}")}</td><td>{c(f"{r["devices"]:.0f}")}</td><td>{c(usd(r["usd_per_task"]))}</td></tr>')
    drawer49 = ('<details class="drawer" id="lat-default"><summary>At the lab\'s default link latency: one session alone and the knee, 70B interactive turns</summary><div class="tw" tabindex="0" role="region" aria-label="Knee at the default link latency, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Design and link latency per ring step</th>'
                '<th scope="col">One session alone (tokens per second)</th><th scope="col">Sessions at the knee</th><th scope="col">Accelerators</th><th scope="col">Cost per successful task</th></tr></thead><tbody>' + "".join(rows49) + '</tbody></table></div>'
                f'<p class="src">{tag("R4")} 70B at FP8, interactive turns. Seed 1 for the three rows of each design at the default, low and high; three seeds for the 5 and 1 microsecond rows. At the default the speed-first design holds {c(f"{K49['middle']['speed']['knee_sessions']:.0f}")} sessions at the knee against {c(f"{K49['5us']['speed']['knee_sessions']:.0f}")} at 5 microseconds, at {c(f"{K49['middle']['speed']['usd_per_task'] / K49['middle']['capacity']['usd_per_task']:.2f}")}x the cost per task of capacity-first, which stays the cheapest. The charts and the knee table below are for 5 microseconds a step; unattended sessions, Llama-3-8B and the H100 and LPDDR5X designs have no run at the default. Source: {blob(M49)}.</p></details>')
    drawer = (f'<details class="drawer" id="lat-table"><summary>The table: sessions, latency, cost and energy at the knee, per design and cell</summary>{table(D)}'
              f'<p class="src">Sessions in flight are the measured average, which can be below the burst size for short turns. A knee is bracketed to within {c("12.5")}% of its count; the clusters differ in size, so sessions per dollar-hour and per kW are the comparison. Full method and every count: {blob(MG)}.</p></details>')
    t1, t2 = trace_table(T)
    drawer2 = (f'<details class="drawer" id="lat-trace"><summary>Why one session is not faster on the speed-first chip: where its time per token goes</summary>{trace_text(T)}{t1}{t2}'
               f'<p class="src">{tag("R4")} One session alone on interactive turns; the terms are the simulator\'s own step arithmetic, checked to add up to its step. Only the link latency changes in the second table. Source: {blob(MT)}.</p></details>')
    nextq = ('<p class="nextinline"><b>Many chips.</b> The link, the weights and where each design wins, in five minutes: <a href="/many-chips">many chips joined by fast links</a>.</p>'
             '<p class="nextinline"><b>Next question.</b> What is the first token and the stream per user worth to a person who waits for them, so that the speed-first design\'s flat latency can be priced against its cost per task?</p>')
    return (f'<section id="latency-concurrency" data-name="latency as sessions rise"><div class="wrap"><h2>{n}. Latency as sessions rise</h2>{lead}{text}{figs}{drawer49}{drawer}{drawer2}{nextq}</div></section>')
