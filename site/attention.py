"""Other attention types and the memory limit (INV-55): a section on /levers/kv-precision, the lever page about KV size.

Every figure is read from results/investigation/inv55_attention_types.json and registered through `arch.calc`, so the build's number trace covers it; the title and the
answer assert the claims they make, so a changed result fails the build instead of leaving a stale sentence.

  section()   the section: a conclusion title, the answer, one chart (cost per task against grouped-query attention, 1.0 line), then closed drawers
  inject()    put the section after the lever page's "Other levers" navigation (build.py calls it for levers/kv-precision.html only)

Standard library only."""
import re
from html import escape

import heroes
import refs
from arch import J, blob, calc, tag
from heroes import hchart, legend

INV = "results/investigation"
JD, MD = f"{INV}/inv55_attention_types.json", f"{INV}/inv55_attention_types.md"
JUDG = '<span class="mtag rn">judgement</span>'
NAME = {"mla": "Latent attention (MLA)", "sw8k": "8K sliding window", "sw32k": "32K sliding window", "h4": "Hybrid, 1 layer in 4 attends", "h8": "Hybrid, 1 layer in 8 attends",
        "gqa": "Grouped-query (the reference)"}
ORDER = ["mla", "sw8k", "sw32k", "h4", "h8"]
CASE = {"coding": "70B coding, 2% tool share", "tool90": "70B coding, 90% tool share", "reasoning": "70B reasoning", "measured": "70B measured agent trace", "public": "70B public agent trajectories"}
CASES = ["coding", "measured", "public", "reasoning", "tool90"]


def c(s):
    return calc(s, f"computed from {JD}")


def xr(x):
    return f"{x:.2f}x" if x < 10 else f"{x:.1f}x"


def table(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def comp(D, case, base, v):
    return D["simulation"]["comparisons"].get(f"{case}|{base}|{v}")


def must(D, case, base, v):
    x = comp(D, case, base, v)
    assert x is not None, f"{JD}: the run {case}|{base}|{v} is missing"
    return x


def cost_cell(x):
    if x is None:
        return "not run"
    rng = f", {c(xr(x['ratio_min']))} to {c(xr(x['ratio_max']))}" if x["seeds"] > 1 else ""
    return f"{c(xr(x['cost_ratio']))} ({c(str(x['seeds']))} seed{'s' if x['seeds'] > 1 else ''}{rng})"


def analytic_table(D):
    A = D["analytic"]
    rows = []
    for r in A["shapes"]:
        x4, x32, x128 = (r["contexts"][k] for k in ("4096", "32768", "131072"))
        rows.append([escape(r["label"]), c(f'{r["kv_bytes_per_token_8bit"]:,.0f}'), c(f'{x4["session_kv_gib_8bit"]:.2f}'), c(f'{x32["session_kv_gib_8bit"]:.2f}'), c(f'{x128["session_kv_gib_8bit"]:.1f}'),
                     c(f'{x4["attention_flop_against_gqa70"]:.2f}x'), c(f'{x128["attention_flop_against_gqa70"]:.2f}x')])
    t = table(["Attention type", "KV bytes a token (8-bit)", "One session at 4K (GiB)", "At 32K (GiB)", "At 128K (GiB)", "Attention FLOPs against GQA, 4K", "128K"], rows, "KV bytes and attention arithmetic of each attention type")
    srcs = "".join(f"<li>{escape(r['label'])}: {escape(r['source'])}.</li>" for r in A["shapes"])
    return t, f"<ul class=\"src\">{srcs}</ul>"


def cases_table(D, base, variants):
    rows = []
    for v in variants:
        row = [NAME[v[:-2] if v.endswith("_b") else v]]
        for cs in CASES:
            row.append(cost_cell(comp(D, cs, base, v)))
        rows.append(row)
    return table(["Attention type"] + [CASE[x] for x in CASES], rows, "Cost per task against grouped-query attention, by case")


def section():
    D = J(JD)
    cap = {v: must(D, "coding", "cap", v) for v in ORDER}
    spd = {v: comp(D, "coding", "spd", v) for v in ORDER}
    S = D["simulation"]["speed_over_capacity"]
    cap_big = [x["cost_ratio"] for x in cap.values() if x["kv_scale"] < 0.6]
    lo, hi = min(cap_big), max(cap_big)
    assert hi < 0.8 and lo > 0.2, f"{JD}: the capacity-first coding ratios moved; reword the title"
    saves_lo, saves_hi = round((1 - hi) * 100), round((1 - lo) * 100)
    meas = [must(D, "measured", "cap", v)["cost_ratio"] for v in ORDER]
    b = D["binding"]
    cap_bind = [x for x in b.values() if x["base"] == "cap" and x["variant"] != "gqa"]
    assert cap_bind and all(x["named"] == "flops" and x["gains"]["kvcap"] < 0.02 for x in cap_bind), f"{JD}: the limit after a smaller KV is no longer compute with no memory-capacity gain; reword the title"
    sg, sm = S["coding|gqa"], S["coding|mla"]
    assert sg["ratio"] > 1.28 and sm["ratio"] < 1.28 and sm["seeds"] == 3, f"{JD}: the speed-first over capacity-first ratios moved; reword the answer"
    others = [z["ratio"] for k, z in S.items() if k.split("|")[1] in ORDER and k.split("|")[0] != "coding"]
    assert others and min(others) > 1 / 1.28, f"{JD}: a case puts the many-chip design clearly below capacity-first; reword the answer"
    title = c(f"A smaller KV cache from another attention type cuts the hardware cost of a task by {saves_lo}% to {saves_hi}% on the same chips, and then compute, not memory, is the first limit")
    lead = '<p class="lead qline"><b>Question.</b> Do other attention types, which keep a smaller KV cache than grouped-query attention, change the finding that memory is the first limit?</p>'
    ans = (f'<p class="answer"><b>Answer.</b> Partly. On the same chips they cut a task\'s cost to {c(xr(lo))} to {c(xr(hi))} of grouped-query in 70B coding and make compute, not memory, the first limit; '
           f'capacity-first stays cheapest or level with the many-chip design (coding: {c(xr(sg["ratio"]))} apart, {c(xr(sm["ratio"]))} with latent attention). Quality needs training; this study measures cost only.</p>')
    groups = []
    for v in ORDER:
        bars = [dict(v=cap[v]["cost_ratio"], shown=f"{cap[v]['cost_ratio']:.2f}x", cls="c1")]
        if spd[v]:
            bars.append(dict(v=spd[v]["cost_ratio"], shown=f"{spd[v]['cost_ratio']:.2f}x", cls="c2"))
        groups.append((NAME[v], bars))
    chart = hchart(groups, 0, 1.2, "Cost per successful task against grouped-query attention, two designs, 70B coding", ref=1.0, ref_label="1.0 = grouped-query, same design",
                   ticks=[(0, "0"), (0.5, "0.5x"), (1.0, "1.0x")])
    fig = heroes.fig("Another attention type cuts a task's hardware cost to between a third and three quarters of grouped-query's on the same chips",
                     chart, f'{tag("R4")} Bars: hardware cost per successful task (2026 middle memory prices) divided by the same design\'s cost with grouped-query attention, 70B coding at 2% tool share, 8-bit weights and 8-bit KV, '
                     'success meaning 90% of model calls inside 2 s to the first token and 30 ms a token. Below the line: cheaper. Capacity-first: three seeds. Speed-first: three seeds for latent attention and the 1-in-8 hybrid, one for the 8K window; not run for the others.',
                     legend([("c1", "capacity-first, 3 HBM chips"), ("c2", "speed-first, 112 SRAM chips")]), fid="attn-fig")
    t_an, src_an = analytic_table(D)
    mc = {k: v['context']['mean_context_read_weighted'] for k, v in D['meta']['multiples'].items()}
    sp_rows = []
    sg_row = ["Grouped-query (the reference)", "1.00x", c(f"{sg['ratio']:.2f}x") + f" ({c(str(sg['seeds']))} seeds, {c(xr(sg['min']))} to {c(xr(sg['max']))})"]
    sp_rows.append(sg_row)
    for v in ORDER:
        z = S.get(f"coding|{v}")
        if spd[v] and z:
            sp_rows.append([NAME[v], cost_cell(spd[v]), f"{c(xr(z['ratio']))} ({c(str(z['seeds']))} seed{'s' if z['seeds'] > 1 else ''})"])
    t_sp = table(["Attention type", "Speed-first cost against its own grouped-query run", "Speed-first over capacity-first, same type"], sp_rows, "Speed-first against capacity-first by attention type")
    oc_rows = []
    for ck in ("coding", "measured", "reasoning"):
        row = [CASE[ck]]
        for v in ("gqa", "mla", "h8"):
            z = S.get(f"{ck}|{v}")
            row.append(f"{c(xr(z['ratio']))} ({c(str(z['seeds']))} seed{'s' if z['seeds'] > 1 else ''})" if z else "not run")
        oc_rows.append(row)
    t_sp += table(["Case", "Grouped-query", "Latent attention", "Hybrid, 1 layer in 8"], oc_rows, "Speed-first over capacity-first by case")
    bind_rows = []
    for k in sorted(b):
        x = b[k]
        if x["base"] != "cap" or x["cell"] not in ("coding", "measured", "reasoning"):
            continue
        g = x["gains"]
        bind_rows.append([f"{CASE[x['cell']]}, {NAME[x['variant']]}", c(f"{x['slo_base'] * 100:.1f}%"), c(f"{(x['slo_base'] + g['kvcap']) * 100:.1f}%"), c(f"{(x['slo_base'] + g['bw']) * 100:.1f}%"), c(f"{(x['slo_base'] + g['flops']) * 100:.1f}%")])
    t_b = table(["Case and attention type (capacity-first)", "Calls inside the target at the first failing load", "Memory capacity doubled", "Memory bandwidth doubled", "Compute doubled"], bind_rows, "Doubling test, capacity-first")
    drawers = (
        f'<details class="drawer" id="attn-table"><summary>KV bytes and attention arithmetic of each type, from the public configurations</summary>{t_an}{src_an}'
        f'<p class="src">A window caps a session\'s KV at its length; the table is the arithmetic of a session at 4K, 32K and 128K tokens. Latent attention does about {c("4.25")} times the multiply-adds of grouped-query per cached value (absorbed form) on the 70B body; a window or hybrid does its share of the KV. Source: {blob(MD)}.</p></details>'
        f'<details class="drawer" id="attn-cases"><summary>Capacity-first in every case, KV bytes and arithmetic (cost per task against grouped-query)</summary>{cases_table(D, "cap", ORDER)}'
        f'<p class="src">Seed 1 except 70B coding (three seeds). Mean context a decode token reads: measured agent trace {c(f"{mc['measured']:,.0f}")} tokens, public {c(f"{mc['public']:,.0f}")}, reasoning {c(f"{mc['reasoning']:,.0f}")}, coding {c(f"{mc['coding']:,.0f}")}. Source: {blob(MD)}.</p></details>'
        f'<details class="drawer" id="attn-speed"><summary>Many chips against capacity-first: the cost gap closes</summary>{t_sp}'
        f'<p class="src">Speed-first is 112 chips with 1 GiB of SRAM each and the KV in HBM. Cost over capacity-first at the same attention type, first for 70B coding by type and then for three cases. One user still gets about four to five times the tokens a second of capacity-first. Source: {blob(MD)}.</p></details>'
        f'<details class="drawer" id="attn-limit"><summary>What binds once the KV is smaller: doubling one resource at the first failing load</summary>{t_b}'
        f'<p class="src">The share of model calls inside the target at the first load that missed it, then with one resource of the device doubled. 90% is the target. Source: {blob(JD)}.</p></details>'
        f'<details class="drawer" id="attn-method"><summary>Method, sources and what this does not show</summary>'
        f'<p>{tag("R4")} The system simulator with two options added for this study (KV bytes and attention arithmetic per type, off by default), at 8-bit weights and 8-bit KV in every run, each type against the grouped-query run of the same design, case and seed.</p>'
        '<p>A window\'s KV multiple is the workload\'s mean of min(context, window) over context; a hybrid\'s is its attention fraction plus a small constant state (an assumption on this body).</p>'
        '<p>No attention type was measured on a chip or a GPU, none was trained, and the quality these models give up or keep is not part of the result. '
        f'Full method and limits: {blob(MD)}.</p></details>')
    return (f'<section class="keyfind" id="attention-types" data-name="Other attention types"><div class="wrap"><h2>{title}</h2>{lead}{ans}{fig}{drawers}</div></section>')


def inject(path, body):
    """Put the section on the KV precision lever page, after its first navigation strip."""
    if path != "levers/kv-precision.html":
        return body
    sec = section()
    k = body.find('<nav class="lnav" aria-label="Other levers">')
    j = body.find("</nav>", k) + len("</nav>")
    if k < 0 or j < 6:
        raise SystemExit("attention.py: levers/kv-precision.html has no 'Other levers' navigation to put the section after")
    return body[:j] + sec + body[j:]
