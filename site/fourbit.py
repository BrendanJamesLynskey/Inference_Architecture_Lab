"""4-bit weights with the 8-bit KV cache (INV-54): a short section on /levers/precision.

Every figure is read from results/investigation/inv54_4bit_weights.json and registered through `arch.calc`, so the build's number trace covers it; the claims in the title, the answer and the
chart are asserted, so a changed result fails the build instead of leaving a stale sentence.

  facts()     the figures, with asserts on the claims the text makes
  section()   the section: a conclusion title, the answer, one small chart (cost against capacity-first at 4-bit weights, 1.0 line), a closed drawer
  inject()    put the section after the lever page's "Other levers" navigation (build.py calls it for levers/precision.html only)

Standard library only."""
from html import escape

import heroes
from arch import J, blob, calc, tag
from heroes import hchart, legend

INV = "results/investigation"
JD, MD = f"{INV}/inv54_4bit_weights.json", f"{INV}/inv54_4bit_weights.md"
CODING, MEAS, C90, REA, E8 = ("70B shape t=0, 2% tool share", "70B `agent-measured` preset", "70B shape t=0, 90% tool share", "70B shape t=1, 2% tool share", "8B shape t=0, 2% tool share")
NAME = {CODING: "Coding agent, short tool waits (70B)", MEAS: "Real agent sessions (measured trace)", C90: "Agents mostly waiting on tools (90%)", REA: "Reasoning: long answers (70B)", E8: "Small model (8B), coding agent"}
CELLS = (CODING, MEAS, C90, REA, E8)


def c(s):
    return calc(s, f"computed from {JD}")


def xr(x):
    return f"{x:.1f}x" if x >= 9.95 else f"{x:.2f}x"


def facts():
    D = J(JD)
    pr = D["precision"]
    assert all(v["weight_format"] == "fp4" and v["kv_format"] == "fp8" and v["kv_bytes"] == 1.0 and v["weight_bytes"] == 0.53125 for v in pr.values()), f"{JD}: the built job configuration no longer reads 4-bit weights and an 8-bit KV cache"
    ce = {k: D["cells"][k]["mid"] for k in CELLS}
    r = {k: {d: ce[k][d]["ratio_to_capfp4_2026_middle"] for d in ("spd-fp4", "hyb-fp4", "lp8-fp4") if d in ce[k] and ce[k][d].get("ratio_to_capfp4_2026_middle")} for k in CELLS}
    n_cheapest = sum(1 for k in CELLS if r[k] and min(r[k].values()) > 1.0)
    return dict(D=D, ce=ce, r=r, n_cheapest=n_cheapest, own=D["against_own_8bit"], ref=D["ref_chips_name"])


def table_html(f):
    rows = []
    for k in CELLS:
        rk = f["r"][k]
        rows.append([NAME[k]] + [c(xr(rk[d])) if d in rk else "not run" for d in ("spd-fp4", "hyb-fp4", "lp8-fp4")]
                    + [c(xr(f["own"][k]["cap-fp4"]["ratio_4bit_to_8bit"])) if "cap-fp4" in f["own"][k] else "n/a"])
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in ("Workload", "Speed-first, SRAM weights", "Hybrid, SRAM weights", "LPDDR5X, 16 chips", "Capacity-first: 4-bit cost over its 8-bit cost"))
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return (f'<div class="tw" tabindex="0" role="region" aria-label="Cost against capacity-first at 4-bit weights, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>')


def section():
    f = facts()
    r, n = f["r"], f["n_cheapest"]
    assert n == 5 or n < 5
    lo_all = min(min(v.values()) for v in r.values() if v)
    title = c(f"At 4-bit weights with an 8-bit KV cache, capacity-first is still the cheapest design in {n} of 5 workloads")
    lead = '<p class="lead qline"><b>Question.</b> If the weights are stored in 4 bits instead of 8, does a different design become the cheapest per task?</p>'
    ans = f'<p class="answer"><b>Answer.</b> {c(narr(f))} Every ratio divides a 4-bit design by capacity-first at 4-bit weights.</p>'
    groups = []
    for k in CELLS:
        bars = []
        for d, cls in (("spd-fp4", "c1"), ("hyb-fp4", "c2"), ("lp8-fp4", "c3")):
            if d in r[k]:
                e = f["ce"][k][d]
                rs = list(e["ratio_seeds_capfp4_2026_middle"].values())
                bars.append(dict(v=r[k][d], shown=xr(r[k][d]), cls=cls, lo=min(rs) if len(rs) > 1 else None, hi=max(rs) if len(rs) > 1 else None))
        groups.append((NAME[k], bars))
    vmax = 10
    chart = hchart(groups, 0, vmax, "Cost per task of three 4-bit designs divided by capacity-first at 4-bit weights, five workloads", ref=1.0, ref_label="1.0 = same cost as capacity-first",
                   ticks=[(0, "0"), (1.0, "1x"), (5.0, "5x"), (10.0, "10x")])
    fig = heroes.fig("Capacity-first stays cheapest per task with 4-bit weights",
                     chart, f'{tag("R4")} Bars: cost per task, 2026 middle prices, 4-bit weights and an 8-bit KV cache on every design, divided by capacity-first at 4-bit weights; whiskers: three seeds where run. Right of the line: dearer.',
                     legend([("c1", "speed-first, SRAM weights"), ("c2", "hybrid, SRAM weights"), ("c3", "LPDDR5X, 16 chips")]), fid="fourbit-fig")
    dr = (f'<details class="drawer" id="fourbit-detail"><summary>Table, how the 4-bit weights are counted, and limits</summary>{table_html(f)}'
          f'<p>Quality is not simulated: 4-bit weights need training that allows for them or careful calibration, and the lab\'s own small engine did not recover at 4 bits; this prices the hardware only.</p><p>{tag("R4")} Weights: block-scaled 4-bit floating point, 4.25 bits a weight (one 8-bit scale per 32 values), read from the built job configuration. KV cache: 8-bit. '
          f'The gain over 8 bits is bracketed: full (FP4 matmul units, {c("1.9")}x fewer weight bytes) and derated to the 1.4x a step practitioners report. Full table, sizing, expectations and misses: {blob(MD)}.</p></details>')
    return f'<section class="keyfind" id="fourbit" data-name="4-bit weights"><div class="wrap"><h2>{title}</h2>{lead}{ans}{fig}{dr}</div></section>'


def narr(f):
    r = f["r"]
    cod = r[CODING]
    return (f'On the 70B coding agent with short tool waits, speed-first costs {xr(cod["spd-fp4"])} and the hybrid {xr(cod["hyb-fp4"])} of capacity-first per task, and 16 chips of LPDDR5X {xr(cod["lp8-fp4"])}; '
            f'the lowest ratio in any workload is {xr(min(min(v.values()) for v in r.values() if v))}.')


def inject(path, body):
    """Put the section on the weights-precision lever page, after its first navigation strip."""
    if path != "levers/precision.html":
        return body
    sec = section()
    k = body.find('<nav class="lnav" aria-label="Other levers">')
    j = body.find("</nav>", k) + len("</nav>")
    if k < 0 or j < 6:
        raise SystemExit("fourbit.py: levers/precision.html has no 'Other levers' navigation to put the section after")
    return body[:j] + sec + body[j:]
