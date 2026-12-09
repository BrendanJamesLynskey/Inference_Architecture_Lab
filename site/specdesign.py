"""Speculative decoding on the like-for-like designs (INV-53): a section on /levers/speculative.

Every figure is read from results/investigation/inv53_speculative.json and registered through `arch.calc`, so the build's number trace covers it; the title and the answer are written by
`scripts/inv53_narrative.py` from the same file and re-asserted here, so a changed result fails the build instead of leaving a stale sentence.

  section()   the section: a conclusion title, Question and Answer, one chart (cost per task against capacity-first at the same setting, no-speculation bar behind, 1.0 line), a closed drawer
  inject()    put the section after the lever page's "Other levers" navigation (build.py calls it for levers/speculative.html only)

Standard library only."""
from html import escape

import heroes
from arch import J, blob, calc, tag
from heroes import hchart, legend

INV = "results/investigation"
JD, MD = f"{INV}/inv53_speculative.json", f"{INV}/inv53_speculative.md"
CODING, MEAS, C90, REA, E8 = ("70B shape t=0, 2% tool share", "70B `agent-measured` preset", "70B shape t=0, 90% tool share", "70B shape t=1, 2% tool share", "8B shape t=0, 2% tool share")
NAME = {CODING: "Coding agent, short tool waits (70B)", MEAS: "Real agent sessions (measured trace)", C90: "Agents mostly waiting on tools (90%)", REA: "Reasoning: long answers (70B)", E8: "Small model (8B), coding agent"}
CELLS = (CODING, MEAS, C90, REA, E8)
KIND = {"spd": "Speed-first, SRAM weights", "hyb": "Hybrid, SRAM weights", "cap": "Capacity-first, HBM"}


def c(s):
    return calc(s, f"computed from {JD}")


def xr(x):
    return f"{x:.1f}x" if x >= 9.95 else f"{x:.2f}x"


def table(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def facts():
    D = J(JD)
    pr = D["precision"]
    assert pr and all(v["weight_format"] == "fp8" and v["kv_format"] == "fp8" and v["kv_bytes"] == 1.0 and v["weight_bytes"] == 1.0 for v in pr.values()), f"{JD}: the built job configuration no longer reads 8-bit weights and an 8-bit KV cache"
    return D, D["summary"]


def main_rows(S):
    rows = []
    for cell in CELLS:
        row = [NAME[cell]]
        for key in ("none", "main"):
            for kind in ("spd", "hyb"):
                x = S[key].get(cell, {}).get(kind)
                row.append("not run" if not x else f"{c(xr(x['ratio']))} ({c(str(x['n']))} seed{'s' if x['n'] > 1 else ''})")
        rows.append(row)
    return rows


def section():
    D, S = facts()
    title, ans = D["site_title"], D["site_answer"]
    lead = '<p class="lead qline"><b>Question.</b> Does speculative decoding change which design is cheapest per task, or how much faster the many-chip designs serve one user?</p>'
    groups = []
    for cell in CELLS:
        bars = []
        for kind, cls in (("spd", "c1"), ("hyb", "c2")):
            m, n = S["bestvbest"].get(cell, {}).get(kind), S["none_s1"].get(cell, {}).get(kind)
            if m and n:
                bars.append(dict(v=n, shown=xr(n), cls=cls + " lt"))
                bars.append(dict(v=m["ratio"], shown=xr(m["ratio"]), cls=cls))
        groups.append((NAME[cell], bars))
    chart = hchart(groups, 0, 12, "Cost per task of the two many-chip designs divided by capacity-first, each design at its best draft-head setting, five workloads", ref=1.0, ref_label="1.0 = same cost as capacity-first",
                   ticks=[(0, "0"), (1.0, "1x"), (5.0, "5x"), (10.0, "10x")])
    fig = heroes.fig(D["site_fig_title"], chart,
                     f'{tag("R4")} Dark bars: cost per task, 2026 middle prices, 8-bit weights and an 8-bit KV cache, with a draft head on the target\'s own chips at its cheapest setting run (drafted tokens 2, 4 or 8; acceptance 0.5, 0.7 or 0.9, an assumption), divided by capacity-first at its own cheapest setting. '
                     'Each design has a light bar (no speculation) above its dark bar (with the draft head); speed-first first, then the hybrid. Seed 1. Right of the line: dearer.',
                     legend([("c1 lt", "speed-first, no speculation"), ("c1", "speed-first, draft head"), ("c2 lt", "hybrid, no speculation"), ("c2", "hybrid, draft head")]), fid="specdesign-fig")
    sp = S["speed_gap"]
    cut, pl, px = D["cutoff"], D["placement"], S["proxy_own"][CODING]
    x1 = lambda k: cut[k]["by_ctx"]["4096"]["crossing_b"]   # noqa: E731
    cap_s = S["cap_main_usd_seeds"]
    drawer = (f'<details class="drawer" id="specdesign-detail"><summary>Tables, the cross-check, the batch cutoff, where the draft runs, and limits</summary>'
              '<p>Same setting for every design (draft head on its own chips, 4 drafted tokens, acceptance 0.7), against capacity-first at the same setting; in 70B coding five seeds, elsewhere one.</p>'
              + table(["Workload", "Speed-first, no speculation", "Hybrid, no speculation", "Speed-first, with draft head", "Hybrid, with draft head"], main_rows(S), "Cost per task against capacity-first at the same setting")
              + f'<p>With speculation on, one seed\'s cost per task moves a lot: capacity-first at this setting costs {c("$" + format(min(cap_s.values()), ".4f"))} to {c("$" + format(max(cap_s.values()), ".4f"))} a task over five seeds with about the same sessions at the target, '
                f'so the ratios above are not settled to the 28% noise band of INV-19. A steadier cross-check, light-load task latency over the sessions that meet the target against the design\'s own cost without speculation (70B coding, three seeds): '
                f'capacity-first {c(xr(px["cap"]["ratio"]))}, speed-first {c(xr(px["spd"]["ratio"]))}, hybrid {c(xr(px["hyb"]["ratio"]))}. Capacity-first gains the most.</p>'
              f'<p>One user at light load, 70B coding: capacity-first {c(xr(S["speed_gain_cap"]))} faster with the draft head, speed-first {c(xr(sp["spd"]["gain"]))}, hybrid {c(xr(sp["hyb"]["gain"]))}; '
              f'the speed gap to capacity-first goes from {c(xr(sp["spd"]["none"]))} to {c(xr(sp["spd"]["main"]))} (speed-first) and {c(xr(sp["hyb"]["none"]))} to {c(xr(sp["hyb"]["main"]))} (hybrid). The first token is unchanged.</p>'
              f'<p>Batch cutoff (arithmetic on one decode step, 4,096 tokens of context a row): a draft head stops paying on capacity-first at {c(str(x1("70b|cap-fp8-hd4a70-mid")))} rows and does not stop within 256 rows on the many-chip designs; '
              f'prompt lookup stops at {c(str(x1("70b|hyb-fp8-lk279-mid")))} rows on the hybrid; a separate draft model stops at {c(str(x1("70b|cap-fp8-sm4a70-mid")))} rows on capacity-first and {c(str(x1("70b|spd-fp8-sm4a70-mid")))} on speed-first. The cost-per-task runs have no cutoff.</p>'
              f'<p>Where the draft runs: a head on the target\'s own chips is the best of three. A separate 8B draft spread over the same chips costs more per task than the head on every design. '
              f'A draft on one extra chip is arithmetic, not a simulation: it gives {c(xr(pl["cap|b1"]["extra_chip"]["0.4"]["factor"]))} of one row\'s speed on capacity-first against {c(xr(pl["cap|b1"]["head_factor"]))} for the head, and {c(xr(pl["spd|b1"]["extra_chip"]["0.4"]["factor"]))} on speed-first, '
              'whatever the round trip (0.4 to 50 microseconds): its four passes over the draft weights outlast the verify pass.</p>'
              '<p>Acceptance per drafted token (0.5, 0.7, 0.9) is an assumption; only the two prompt-lookup yields are measured (INV-22, INV-22c). Output quality is not simulated. '
              'The 8B capacity-first main-point bracket is out of line with its neighbours (39 sessions against 88 to 90), so the 8B main-point ratio is read against it.</p>'
              f'<p>{tag("R4")} Both weights and the KV cache are 8-bit, read from the built jobs. Full tables, the head-draft grid, expectations and what missed: {blob(MD)}.</p></details>')
    return f'<section class="keyfind" id="specdesign" data-name="Speculation on the designs"><div class="wrap"><h2>{c(title)}</h2>{lead}<p class="answer"><b>Answer.</b> {c(ans)}</p>{fig}{drawer}</div></section>'


def inject(path, body):
    """Put the section on the speculative-decoding lever page, after its first navigation strip."""
    if path != "levers/speculative.html":
        return body
    sec = section()
    k = body.find('<nav class="lnav" aria-label="Other levers">')
    j = body.find("</nav>", k) + len("</nav>")
    if k < 0 or j < 6:
        raise SystemExit("specdesign.py: levers/speculative.html has no 'Other levers' navigation to put the section after")
    return body[:j] + sec + body[j:]
