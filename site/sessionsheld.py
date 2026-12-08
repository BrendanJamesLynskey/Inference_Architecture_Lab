"""Sessions held when waiting sessions' KV is parked in host memory (INV-56): the key row and a closed drawer on proposal 2 of /proposals, and a short section on /levers/park-resume.

Every figure is read from results/investigation/inv56_sessions_held.json and registered through `arch.calc`, so the build's number trace covers it; the claims in the row, the title and the
chart are asserted, so a changed result fails the build instead of leaving a stale sentence.

  facts()        the figures, with asserts on the claims the text makes
  key_row()      (big number, label, rung) for proposal 2's second key row
  drawer()       the closed drawer on the proposal 2 card
  section()      the section on /levers/park-resume: a conclusion title, the answer, one small chart (parked over kept, 1.0 line), a closed drawer
  inject()       put the section after the lever page's "Other levers" navigation (build.py calls it for levers/park-resume.html only)

Standard library only."""
from html import escape

import heroes
from arch import J, blob, calc, tag
from heroes import hchart, legend

INV = "results/investigation"
JD, MD = f"{INV}/inv56_sessions_held.json", f"{INV}/inv56_sessions_held.md"
C2, C50, MEAS, C90 = "70B shape t=0, 2% tool share", "70B shape t=0, 50% tool share", "70B `agent-measured` preset", "70B shape t=0, 90% tool share"
NAME = {C2: "Coding agent, short tool waits (2% waiting)", C50: "Coding agent, 50% waiting", MEAS: "Real agent sessions (measured trace)", C90: "Agents mostly waiting on tools (90%)"}
LINKTXT = {"slow": "16 GB/s a chip", "def": "64 GB/s a chip (default)", "fast": "256 GB/s a chip (assumed)"}


def c(s):
    return calc(s, f"computed from {JD}")


def xr(x):
    return f"{x:.1f}x" if x >= 1.95 or x < 0.95 else f"{x:.2f}x"


def facts():
    D = J(JD)
    cc = D["meta"]["config_check"]
    assert (cc["weight_format"], cc["kv_format_in_job_config"]) == ("fp8", "fp8"), f"{JD}: the precision of the runs changed; the 8-bit statements need rewording"
    C = D["cells"]
    d90, d50, dm, d2 = (C[k]["parked"]["def"] for k in (C90, C50, MEAS, C2))
    assert d90["n_seeds"] == 3 and 1.8 < d90["ratio_min"] and d90["ratio_max"] < 2.4, f"{JD}: the 90% ratio moved; reword the row"
    for d in (d50, dm, d2):
        assert 1 / 1.28 <= d["ratio_min"] and d["ratio_max"] <= 1.28, f"{JD}: a lower tool share now shows a gain or a loss outside the noise band; reword the row"
    p90 = C[C90]["parked"]
    assert p90["slow"]["ratio_gm"] < p90["def"]["seeds"]["1"]["ratio_to_native"] < p90["fast"]["ratio_gm"], f"{JD}: the ratio no longer rises with the host link"
    hm = C[C90]["host_memory_seed1_default"]
    assert 500 < hm["gb_per_instance"] < 1500, f"{JD}: the host memory estimate moved; reword the row"
    b = D["binding"]
    nat, par = b[f"{C90}|1|cap-fp8-mid"]["regained_by"], b[f"{C90}|1|cap-fp8-park-def-mid"]["regained_by"]
    assert "kvcap" in nat and "kvcap" not in par, f"{JD}: the first limit no longer moves away from KV capacity at 90%; reword the text"
    return dict(D=D, C=C, d90=d90, d50=d50, dm=dm, d2=d2, hm=hm, p90=p90)


def key_row():
    f = facts()
    d90, hm = f["d90"], f["hm"]
    big = c(f"{d90['ratio_gm']:.1f}x")
    label = ('the sessions its HBM holds, by parking the KV of sessions waiting on tools in host memory, when agents wait on tools 90% of the time (70B coding agent). '
             f'No gain at 50% or less; needs {c(f"{hm["gb_per_instance"] / 1000:.1f}")} TB of host memory')
    return big, label, tag("R4")


def tbl(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def table_html(f):
    C = f["C"]
    rows = []
    for cell in (C2, C50, MEAS, C90):
        for lk in ("def", "slow", "fast"):
            p = C[cell]["parked"].get(lk)
            if not p:
                continue
            ns = sorted(p["seeds"])
            nat = ", ".join(c(f"{C[cell]['native'][s]['sessions']:.0f}") for s in ns)
            par = ", ".join(c(f"{p['seeds'][s]['sessions']:.0f}") for s in ns)
            rows.append([NAME[cell], LINKTXT[lk], nat, par, c(xr(p["ratio_gm"])) + f" ({c(str(p['n_seeds']))} seed{'s' if p['n_seeds'] > 1 else ''})"])
    return tbl(["Workload", "Host link", "Sessions held, KV kept in HBM", "Sessions held, KV parked", "Parked over kept"], rows, "Sessions held with the KV parked against kept in HBM")


def binding_html(f):
    D = f["D"]["binding"]
    rows = []
    for cell in (C2, C50, MEAS, C90):
        for design, nm in (("cap-fp8-mid", "KV kept in HBM"), ("cap-fp8-park-def-mid", "KV parked")):
            x = D[f"{cell}|1|{design}"]
            s = x["slo"]
            rows.append([NAME[cell], nm, c(f"{x['first_failing_n']}"), c(f"{s['base'] * 100:.0f}%"), c(f"{s['kvcap'] * 100:.0f}%"), c(f"{s['bw'] * 100:.0f}%"), c(f"{s['flops'] * 100:.0f}%")])
    return tbl(["Workload", "Design", "Sessions started at the first miss", "Calls inside the target", "Memory capacity doubled", "Memory bandwidth doubled", "Compute doubled"], rows, "Doubling test for kept and parked KV")


def method(f):
    hm = f["hm"]
    return (f'<p>{tag("R4")} The system simulator: capacity-first is three chips of four HBM3e stacks with 8-bit weights and an 8-bit KV cache (the job stack sets the KV format, checked in the run configuration). '
            'Sessions held is the number in progress at the largest session count that keeps 90% of model calls inside 2 s to the first token and 30 ms a token.</p>'
            '<p>Parked means the lab\'s policy that chooses per wait to keep the KV in HBM, copy it to host memory over the host link, or drop it and recompute. Kept means every wait keeps it in HBM, and the oldest contexts are dropped only when the pool is full. '
            'The simulator serialises the copy with compute, which is why a slow link costs sessions.</p>'
            f'<p>Host memory is an estimate: {c(f"{hm['parked_sessions']:.0f}")} parked sessions of about {c(f"{hm['mean_context_tokens_at_resume']:,.0f}")} tokens at {c("163,840")} bytes a token, {c(f"{hm['gb_per_instance']:,.0f}")} GB for each of two instances. '
            'The simulator neither limits nor prices host memory, so this note makes no cost claim.</p>'
            '<p>Not shown: a 16-bit KV cache, other host-memory sizes, a policy that knows each wait in advance. The 256 GB/s link is an assumption. '
            f'Full table, expectations and the misses: {blob(MD)}.</p>')


def drawer():
    f = facts()
    d90, d50, dm, d2, hm = f["d90"], f["d50"], f["dm"], f["d2"], f["hm"]
    ins = (f'<p class="inshort"><b>In short.</b> Agents spend most of their time waiting on tools, and only a session that is generating needs its KV in HBM, so the KV of waiting sessions can sit in host memory. '
           f'In the simulation that holds {c(xr(d90["ratio_gm"]))} the sessions when about 90% of the time is waiting, and nothing more at 50% or less.</p>')
    body = (f'<dl class="rec"><dt>The number</dt><dd>Sessions held at the latency target with the KV parked in host memory, divided by sessions held with the KV kept in HBM: {c(xr(d90["ratio_gm"]))} at 90% waiting '
            f'({c(xr(d90["ratio_min"]))} to {c(xr(d90["ratio_max"]))} over three seeds), {c(xr(d50["ratio_gm"]))} at 50%, {c(xr(dm["ratio_gm"]))} on real agent sessions and {c(xr(d2["ratio_gm"]))} at 2%; the last three are inside the 28% noise band, so no gain.</dd>'
            f'<dt>Table</dt><dd>{table_html(f)}</dd>'
            f'<dt>Why only at 90%</dt><dd>A session cannot be swapped while it generates (every token reads its whole KV at HBM speed), so parking happens per tool wait. The copy out and back must fit inside the wait; at 50% waiting it costs as much as it frees. '
            f'At 90% parking moves the first limit from KV capacity to memory bandwidth and compute (doubling test below).</dd>'
            f'<dt>What it depends on</dt><dd>The host link: at 90% waiting {c(xr(f["p90"]["slow"]["ratio_gm"]))} at 16 GB/s a chip, {c(xr(f["p90"]["def"]["seeds"]["1"]["ratio_to_native"]))} at 64 and {c(xr(f["p90"]["fast"]["ratio_gm"]))} at 256 (seed 1). '
            f'Host memory: about {c(f"{hm['gb_per_instance'] / 1000:.1f}")} TB for each three-chip instance. Long contexts and slow links push towards recompute.</dd>'
            f'<dt>What binds</dt><dd>{binding_html(f)}</dd><dt>Method and limits</dt><dd>{method(f)}</dd></dl>')
    return f'<details class="drawer" id="p-capacity-held"><summary>How many more sessions it holds than its HBM fits</summary>{ins}{body}</details>'


def section():
    f = facts()
    C, d90 = f["C"], f["d90"]
    title = c(f"Parking waiting sessions' KV in host memory lets the capacity-first chip hold about {d90['ratio_gm']:.0f} times the sessions its HBM fits, only when agents spend about 90% of their time waiting on tools")
    lead = '<p class="lead qline"><b>Question.</b> How many more sessions can a chip hold than its HBM fits, if the KV of sessions waiting on tools is parked in host memory?</p>'
    ans = (f'<p class="answer"><b>Answer.</b> About {c(f"{d90["ratio_gm"]:.1f}")} times at 90% waiting (70B coding agent, 8-bit weights, host link 64 GB/s a chip), and no more at 50% waiting or less, '
           f'because the copy to host memory and back costs as much as it frees. It needs about {c(f"{f["hm"]["gb_per_instance"] / 1000:.1f}")} TB of host memory for each three-chip instance.</p>')
    groups = []
    for cell in (C2, C50, MEAS, C90):
        p = C[cell]["parked"]["def"]
        groups.append((NAME[cell], [dict(v=p["ratio_gm"], shown=xr(p["ratio_gm"]), cls="c1", lo=p["ratio_min"] if p["n_seeds"] > 1 else None, hi=p["ratio_max"] if p["n_seeds"] > 1 else None)]))
    chart = hchart(groups, 0, 3, "Sessions held with the KV parked, divided by sessions held with the KV kept in HBM, four workloads", ref=1.0, ref_label="1.0 = same sessions as with the KV kept in HBM",
                   ticks=[(0, "0"), (1.0, "1x"), (2.0, "2x"), (3.0, "3x")])
    fig = heroes.fig("Only agents that spend most of their time waiting on tools hold more sessions when their KV is parked",
                     chart, f'{tag("R4")} Bars: sessions held at the latency target (90% of calls inside 2 s to the first token and 30 ms a token) with waiting sessions\' KV parked in host memory, divided by sessions held with the KV kept in HBM; '
                     '70B model, three chips, 8-bit weights, 64 GB/s host link a chip; 2% and 90% are the geometric mean of three seeds, the others one seed. Above the line: more sessions.',
                     legend([("c1", "capacity-first, KV parked")]), fid="held-fig")
    dr = (f'<details class="drawer" id="held-detail"><summary>Table, host link, what binds, host memory and limits</summary>{table_html(f)}{binding_html(f)}{method(f)}</details>')
    return f'<section class="keyfind" id="sessions-held" data-name="Sessions held"><div class="wrap"><h2>{title}</h2>{lead}{ans}{fig}{dr}</div></section>'


def inject(path, body):
    """Put the section on the park and resume lever page, after its first navigation strip."""
    if path != "levers/park-resume.html":
        return body
    sec = section()
    k = body.find('<nav class="lnav" aria-label="Other levers">')
    j = body.find("</nav>", k) + len("</nav>")
    if k < 0 or j < 6:
        raise SystemExit("sessionsheld.py: levers/park-resume.html has no 'Other levers' navigation to put the section after")
    return body[:j] + sec + body[j:]
