"""The agentic scenario AGS-1 on the site (INV-28): a section for /levers/speed-vs-capacity ("Scored the way agents are used") and the numbers behind it.
Every figure is read from results/investigation/inv28_agentic_scenario.json and registered through `arch.calc`, so the number trace covers it.

  section(n)   the section, numbered n, with the rank chart and two closed drawers (table, rules)

Standard library only.
"""
from html import escape

import refs
from arch import J, blob, calc, tag
from charts import wrap

INV = "results/investigation"
JG, MG = f"{INV}/inv28_agentic_scenario.json", f"{INV}/inv28_agentic_scenario.md"
SPEC = "docs/agentic_scenario.md"
SHORT = {"capacity": "Capacity", "speed": "Speed", "h100": "H100", "b200": "B200", "lp8": "LPDDR5X", "lp8-tp8": "LPDDR5X x8", "lp8-tp8-fp8": "LPDDR5X FP8", "gb10": "GB10"}
FULL = {"capacity": "capacity-first (4 HBM3e stacks)", "speed": "speed-first (SRAM + HBM)", "h100": "H100 node", "b200": "B200 node", "lp8": "no HBM, LPDDR5X x8",
        "lp8-tp8": "no HBM, LPDDR5X x8, 8 chips per instance", "lp8-tp8-fp8": "no HBM, LPDDR5X x8, 8 chips, FP8 weights", "gb10": "GB10 box"}
CLS = {"capacity": "ds1", "speed": "ds2", "h100": "ds3", "b200": "ds4", "lp8": "ds5", "lp8-tp8": "ds5", "lp8-tp8-fp8": "ds5", "gb10": "ds6"}
MODEL = {"70b": "Llama-3-70B", "8b": "Llama-3-8B"}
SCEN = {"AGS-1I": "interactive turns", "AGS-1U": "unattended sessions"}


def c(s):
    return calc(s, f"computed from {JG}")


def usd(x):
    return f"${x:.4f}" if x < 0.1 else f"${x:.3f}" if x < 1 else f"${x:.2f}"


def chart(D):
    gs = D["groups"]
    PW, PH, ml, mt, mb = 300, 250, 34, 26, 30
    W, H = 2 * PW + 20, 2 * PH + 8
    s = [f'<svg class="chart ags" viewBox="0 0 {W} {H}" role="img" aria-label="Rank by tokens per second per accelerator against rank by cost per successful task, four cells">']
    for i, g in enumerate(gs):
        ox, oy = (i % 2) * (PW + 20), (i // 2) * PH
        n = max(max((r["rank_cost"] or 0) for r in g["rows"].values()), max((r["rank_tokens"] or 0) for r in g["rows"].values()), 2)
        iw, ih = PW - ml - 10, PH - mt - mb
        X = lambda k: ox + ml + (k - 0.5) / n * iw   # noqa: E731
        Y = lambda k: oy + mt + (k - 0.5) / n * ih   # noqa: E731
        s.append(f'<text x="{ox + ml}" y="{oy + 14}" class="glab">{MODEL[g["size"]]}, {SCEN[g["scenario"]]}</text>')
        s.append(f'<line class="diag" x1="{X(0.5):.1f}" y1="{Y(0.5):.1f}" x2="{X(n + 0.5):.1f}" y2="{Y(n + 0.5):.1f}"/>')
        for k in range(1, n + 1):
            s.append(f'<text x="{X(k):.1f}" y="{oy + PH - mb + 14}" text-anchor="middle" class="lab">{k}</text><text x="{ox + ml - 6}" y="{Y(k) + 4:.1f}" text-anchor="end" class="lab">{k}</text>')
        s.append(f'<text x="{ox + ml + iw / 2:.1f}" y="{oy + PH - 4}" text-anchor="middle" class="lab">rank by tokens/s per accelerator (1 = most)</text>')
        s.append(f'<text transform="translate({ox + 8} {oy + mt + ih / 2:.1f}) rotate(-90)" text-anchor="middle" class="lab">rank by cost per task (1 = cheapest)</text>')
        for d, r in g["rows"].items():
            if r.get("rank_cost") is None:
                continue
            x, y = X(r["rank_tokens"]), Y(r["rank_cost"])
            t = c(f'{FULL[d]}: rank {r["rank_cost"]} by cost per task ({usd(r["usd_per_task"])}), rank {r["rank_tokens"]} by tokens/s per accelerator ({r["tok_s_per_accelerator"]:.0f})')
            s.append(f'<circle class="pt {CLS[d]}" cx="{x:.1f}" cy="{y:.1f}" r="6"><title>{escape(t)}</title></circle><text x="{x - 9 if r["rank_tokens"] >= n - 1 else x + 8:.1f}" y="{y + 4:.1f}" text-anchor="{"end" if r["rank_tokens"] >= n - 1 else "start"}" class="ptl">{SHORT[d]}</text>')
    s.append("</svg>")
    return "".join(s)


def table(D):
    rows = []
    for g in D["groups"]:
        for d, r in g["rows"].items():
            head = f'<th scope="row">{MODEL[g["size"]]}, {SCEN[g["scenario"]]}: {FULL[d]}</th>'
            if "usd_per_task" not in r:
                rows.append(f'<tr>{head}<td colspan="6">no count of 4 or more sessions meets the rules</td></tr>')
                continue
            b = (r.get("binding") or {}).get("named", "n/a") if r["status"] == "bracketed" else "not bracketed"
            rows.append(f'<tr>{head}<td>{c(f"{r["sessions_in_progress"]:.0f}")}</td><td>{c(usd(r["usd_per_task"]))}</td><td>{c(f"{r["energy_kj"]:.1f}")}</td>'
                        f'<td>{c(f"{r["tok_s_per_accelerator"]:.0f}")}</td><td>{b}</td><td>{c(str(r["rank_cost"]))} and {c(str(r["rank_tokens"]))}</td></tr>')
    return ('<div class="tw" tabindex="0" role="region" aria-label="Scenario table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Cell and design</th><th scope="col">Sessions in progress</th>'
            '<th scope="col">Cost per successful task</th><th scope="col">Energy per task (kJ)</th><th scope="col">Tokens/s per accelerator</th><th scope="col">Binding limit</th>'
            '<th scope="col">Rank by cost and by tokens/s</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')


def section(sec_no, text_fn=None):
    D = J(JG)
    f = D["finding"]
    n = f["cells"]
    assert all(g["top_by_tokens"] == "b200" for g in D["groups"]), "the lead says B200 is first by tokens/s per accelerator in every cell"
    lead = (f'<p class="lead">Ranked by tokens per second per accelerator, B200 comes first in every cell, yet it is the cheapest per successful task in only {c(str(n - f["cells_top_by_tokens_differs_from_top_by_cost"]))} of {c(str(n))}. '
            f'The design with the fastest answer per user is the cheapest in {c(str(n - f["cells_top_by_user_speed_differs_from_top_by_cost"]))}.</p>')
    text = (f'<p>Each design is run at a rising number of simultaneous sessions until 90% of calls stop meeting the latency target; the cost is charged at the largest count that met it, with the tool waits counted as wall time. '
            f'In the unattended scenario the task deadline, not the per-call latency, sets the count of {c(str(f["unattended_designs_set_by_deadline"]))} of {c(str(f["unattended_passing_designs"]))} designs that pass. '
            f'The GB10 box and the 70B no-HBM chip at BF16 weights meet no count of four sessions or more.</p>')
    fig = (f'<figure class="fig" id="ags-fig"><figcaption><b>Rank by tokens per second against rank by cost per successful task (a point on the diagonal has the same rank in both)</b></figcaption>'
           f'{wrap(chart(D), "Rank chart, scrolls sideways on a narrow screen")}'
           f'<p class="src">{tag("R4")} the scenario AGS-1: the largest session count that meets the latency and task rules, a measured run on each side; tool waits count in wall time. Source: {blob(MG)}.</p></figure>')
    drawers = (f'<details class="drawer" id="ags-table"><summary>The table: sessions, cost, energy, tokens per second and binding limit, per design and cell</summary>{table(D)}'
               f'<p class="src">The binding limit is the resource whose doubling brings the share of calls inside the target back up at the first count that misses. A "no-pass" row never meets the rules at four sessions or more. Full method: {blob(MG)}.</p></details>'
               f'<details class="drawer" id="ags-rules"><summary>The scenario rules, in the form of an MLPerf scenario</summary>'
               f'<p>The workload, the latency rule, the quality gate and the one reported metric are fixed, as in MLPerf Inference {refs.cite(["mlperf"])}. Its published language-model bounds are per request ({refs.cite(["mlperfrules"])}); this scenario scores the task, tool waits included, and charges the held cluster and its idle power through them. Rules: {blob(SPEC)}.</p></details>')
    return (f'<section id="agentic-scenario" data-name="the agentic scenario"><div class="wrap"><h2>{sec_no}. Scored the way agents are used</h2>{lead}{text}{fig}{drawers}{refs.panel_drawer("ags")}</div></section>')
