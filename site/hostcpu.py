"""Host-CPU starvation in agent serving (INV-37, RQ-28): a section for /hardware and the figures the RQ-28 card on /questions quotes. Every figure
is read from results/investigation/inv37_host_cpu.json and registered through `arch.calc`, so the number trace covers it.

  host_html()   the section: answer first, the cores-needed figure, then closed drawers (by workload and model, unit costs and sources, published work, limits)
  card_facts()  the figures the RQ-28 card quotes

Standard library only.
"""
import math
from html import escape

import refs
from arch import J, blob, calc, tag
from charts import wrap

INV = "results/investigation"
JD, MD = f"{INV}/inv37_host_cpu.json", f"{INV}/inv37_host_cpu.md"
SIZE = {"70b": "Llama-3-70B", "8b": "Llama-3-8B", "mixtral": "Mixtral-8x7B"}
WL = {"interactive": "interactive (author, measured)", "subagent": "sub-agent (author, measured)", "timed-interactive": "timed public, interactive",
      "timed-unattended": "timed public, unattended", "public": "public trajectories", "reasoning": "reasoning-heavy shape"}
ROWS = [("main", "Serving work only, overlapped", "hco"),
        ("allmask", "Every token under a grammar mask", "hco"),
        ("x4", "Every unit cost four times larger", "hcb"),
        ("sync", "No overlap: each step waits for its host work", "hcb"),
        ("stress", "Every token masked, no overlap, costs x4", "hcb"),
        ("tools", "Tools on the same host (assumed)", "hcb")]


def c(s, path=MD):
    return calc(s, f"computed from {path}")


def per_accel(n):
    return f"{n / 8:g}"


def card_facts():
    A = J(JD)["summary"]["answer"]
    nb, ak = A["need_by_size"], A["all_keep_at"]
    return {"n": A["n_cells"], "cp_max": A["main64"]["cp_share_max"], "work_max": A["main64"]["work_share_max"], "over": A["main64"]["over10_cp"] + A["main64"]["over10_work"],
            "main_keep": ak["main"], "need70": nb["main"]["70b"]["max"], "need8": nb["main"]["8b"]["max"], "needmx": nb["main"]["mixtral"]["max"],
            "tools_keep": ak.get("tools"), "tools_cells": J(JD)["summary"]["by_variant"]["tools"], "mask_share": A["main_split"].get("mask", 0), "call_share": A["main_split"].get("call", 0),
            "p99_max": A["main64"]["per_accel_p99_max"]}


def need_row(S, v):
    """(cores per 8 accelerators needed by every cell, or None, largest count tested, cells keeping capacity at that count)."""
    byn = S["by_variant"][v]
    top = max(byn, key=int)
    return S["answer"]["all_keep_at"].get(v), int(top), byn[top]["keep_all"]


def figure_svg(S):
    W, L, R, T, rh = 640, 250, 70, 26, 34
    ticks = [4, 8, 16, 32, 64, 128, 256]
    x0, x1 = L, W - R

    def px(n):
        return x0 + (math.log2(n) - 2) / (math.log2(256) - 2) * (x1 - x0)
    H = T + len(ROWS) * rh + 10
    s = [f'<svg class="chart sbar hcsvg" viewBox="0 0 {W} {H}" role="img" aria-label="Host cores per 8 accelerators needed to keep INV-25\'s capacity in every cell, by what the host does">']
    for t in ticks:
        s.append(f'<line class="grid" x1="{px(t):.1f}" x2="{px(t):.1f}" y1="{T - 6}" y2="{H - 8}"/><text class="lab" x="{px(t):.1f}" y="{T - 10}" text-anchor="middle">{c(str(t))}</text>')
    for i, (v, lab, cls) in enumerate(ROWS):
        y = T + i * rh
        keep, top, nkeep = need_row(S, v)
        s.append(f'<text class="lab" x="{L - 8}" y="{y + 17}" text-anchor="end">{escape(lab)}</text>')
        if keep is not None:
            w = px(keep) - x0
            tip = f"{lab}: every cell keeps capacity from {keep} cores per 8 accelerators"
            s.append(f'<rect class="seg {cls}" x="{x0}" y="{y + 4}" width="{max(w, 2):.1f}" height="20" data-cores="{keep}"><title>{escape(tip)}</title></rect>')
            s.append(f'<text class="val" x="{x0 + max(w, 2) + 6:.1f}" y="{y + 19}">{c(str(keep))}</text>')
        else:
            w = px(top) - x0
            tip = f"{lab}: not every cell keeps capacity even at {top} cores per 8 accelerators ({nkeep} of {S['answer']['n_cells']} do)"
            s.append(f'<rect class="seg stat" x="{x0}" y="{y + 4}" width="{w:.1f}" height="20"><title>{escape(tip)}</title></rect>')
            s.append(f'<text class="val" x="{x0 + w + 6:.1f}" y="{y + 19}">{c(f"over {top}")}</text>')
    s.append("</svg>")
    return "".join(s)


def table(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def need_cell(cell, v):
    n = cell["need"].get(v)
    if not n:
        return "not run"
    if n["cores_per_node"] is not None:
        return c(str(n["cores_per_node"]))
    return c(f"over {max(n['tested'])}")


def host_html():
    R = J(JD)
    S = R["summary"]
    A = S["answer"]
    m, ak, nb = A["main64"], A["all_keep_at"], A["need_by_size"]
    n = A["n_cells"]
    tk = S["by_variant"]["tools"]
    tk_top = max(tk, key=int)
    refl = refs.cite(["vllmperf", "sglang04", "cpuslow", "cpuagent"])
    fig = (f'<figure class="fig" id="host-fig"><figcaption><b>Host cores per 8 accelerators needed to keep INV-25\'s capacity in all {c(str(n))} cells</b></figcaption>'
           f'{wrap(figure_svg(S), "Host cores per 8 accelerators needed, by what the host does")}'
           '<p class="legend"><span><span class="sw seg hco"></span> serving work only</span><span><span class="sw seg hcb"></span> a stressed host: costs x4, no overlap, or tools on the host</span>'
           '<span><span class="sw seg stat"></span> not every cell keeps capacity at the largest count tested</span></p>'
           f'<p class="src">{tag("R4")} INV-37, {blob(JD)}: each run is INV-25\'s capacity run repeated with a shared pool of host cores (tokenise, hash, schedule, detokenise, mask); a cell keeps capacity if calls meeting the target fall by at most 1 point and tasks lengthen by at most 2% against its 64-core run.</p></figure>')
    text = (f'<p>Serving work is a small load: {c(f"{m["work_s_per_task_min"]:.2f}")} to {c(f"{m["work_s_per_task_max"]:.1f}")} core-seconds a task, at most {c(f"{m["per_accel_p99_max"]:.2f}")} busy cores per accelerator in the busiest second, and at most '
            f'{c(f"{m["cp_share_max"] * 100:.2f}%")} of a task\'s time on a normal node, so {c(str(m["over10_cp"]))} of {c(str(n))} cells reach the 10% line. All {c(str(n))} cells keep capacity from {c(str(ak["main"]))} cores per 8 accelerators '
            f'({c(per_accel(ak["main"]))} per accelerator): Llama-3-70B needs {c(str(nb["main"]["70b"]["max"]))}, Mixtral-8x7B {c(str(nb["main"]["mixtral"]["max"]))} and Llama-3-8B {c(str(nb["main"]["8b"]["max"]))}, '
            f'because a small model takes many short steps. Tokenising and hashing the long prompts is {c(f"{A["main_split"]["call"] * 100:.0f}%")} of the work and grammar masks {c(f"{A["main_split"]["mask"] * 100:.0f}%")}, so structured output is not what binds {refl}.</p>'
            f'<p>The host binds when it is made to. With no overlap between host work and the device step, {c(str(S["by_variant"]["sync"][max(S["by_variant"]["sync"], key=int)]["keep_all"]))} of {c(str(n))} cells keep capacity and more cores do not help; the work is serial. '
            f'With tools on the same host the need is set by the tools, not serving: at {c(tk_top)} cores per 8 accelerators {c(str(tk[tk_top]["keep_all"]))} of {c(str(n))} cells keep capacity.</p>')
    # drawer: by workload and model
    rows = []
    for ce in sorted(R["cells"], key=lambda x: (x["size"], x["workload"], x["system"])):
        rows.append([f'{SIZE[ce["size"]]}, {WL[ce["workload"]]}, {ce["system"].upper() if ce["system"] == "h100" else "B200"}', c(str(ce["sessions"]))] + [need_cell(ce, v) for v in ("main", "allmask", "x4", "sync", "stress", "tools")])
    t1 = table(["Cell (system)", "Sessions in the simulated slice", "Serving only", "Every token masked", "Costs x4", "No overlap", "Masked, no overlap, x4", "Tools on host"], rows, "Cores per 8 accelerators needed, by cell")
    t2 = table(["Work", "Value used", "Source or assumption", "Kind"], [[escape(a), escape(b), escape(cc), escape(d)] for a, b, cc, d in R["costs"]], "Unit costs")
    drawers = (f'<details class="drawer" id="host-cells"><summary>Cores per 8 accelerators needed in every cell, by what the host does</summary>{t1}'
               f'<p class="src">The smallest tested count from which every larger tested count keeps capacity; "over N" means none up to N did. Four to 64 cores were run for serving work, fewer for the stressed cases; larger counts were run only where a cell still lost capacity. {blob(MD)}.</p></details>'
               f'<details class="drawer" id="host-costs"><summary>The unit costs, each with its source or the word assumption</summary>{t2}'
               f'<p class="src">No source gives a time for the whole detokenise-and-stream path or for a scheduler step; both are assumptions, and the x4 column shows how far the answer moves if they are low.</p></details>'
               + refs.panel_drawer("rq28", "What published work says about host-CPU starvation"))
    return (f'<section id="host-cpu" data-name="host CPU starvation"><div class="wrap"><h2>The host CPU limits agent serving only when its work is not overlapped or tools share it</h2>'
            f'<p class="lead qline"><b>Question.</b> When does the host CPU, not the accelerator, limit an agent-serving node, and how many host cores per accelerator does an agentic workload need?</p>'
            f'{text}{fig}{drawers}</div></section>')
