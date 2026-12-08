"""What an architect needs to know: the home page's lead section, the tool-call and memory-hierarchy evidence sections, the
two design-decision pages (/levers/tool-calls, /levers/memory-hierarchy) and the method page's subsections for INV-08, INV-09
and the design-decisions file.

Reads results/investigation/design_decisions.json (the one source of the 14 decisions: nothing here copies it),
inv08_memory_hierarchy.json, inv09_tool_calling.json and inv09_tool_call_stats.json. Every figure is computed here from
those files (and registered in CALC), or is text that must itself occur in them: `trace_check()` fails the build when a
number in the new sections is in none of the four files, is not registered as computed from them, and is not listed with a
reason in site/arch_allow.txt. Blocks lifted word for word from the INV-09 write-up (routing table, assumptions) are checked
against that write-up instead.

  decisions()      the design-decision rows, counts and summary line
  parts()          placeholders for site/src/home.html
  method_parts()   placeholders for site/src/method.html
  pages(doc)       the two family pages, as lab.lever_pages() returns pages
  trace_check(pages)  list of errors; also asserts that the confidence counts on the home page equal the JSON
"""
import json
import math
import os
import re
from collections import Counter
from html import escape, unescape

import yaml

import sections as site_sections

from mdlite import ROOT, blob_url, blocks, inline, read, sections, table_html, tables

INV = "results/investigation"
DD = f"{INV}/design_decisions.json"
M8 = f"{INV}/inv08_memory_hierarchy.json"
M36 = f"{INV}/inv36_inv08_bracketed.json"
T9 = f"{INV}/inv09_tool_calling.json"
S9 = f"{INV}/inv09_tool_call_stats.json"
M9MD = f"{INV}/inv09_tool_calling.md"
M15 = f"{INV}/inv15_speed_vs_capacity.json"
M20 = f"{INV}/inv20_crossover_map.json"
M21 = f"{INV}/inv21_coding_corner.json"
M40 = f"{INV}/inv40_inv20_repriced.json"
JSONS = [DD, M8, M36, T9, S9, M15, M20, M21, M40]
NUM = re.compile(r"\d+(?:[.,]\d+)*")
CALC = {}          # number text -> how it is computed from the four files
LIFTED = []        # (name, html, md source) blocks that are the write-up's own text
PARTS = []         # (name, html) every new block the number trace covers
_J = {}


def J(rel):
    if rel not in _J:
        _J[rel] = json.load(open(os.path.join(ROOT, rel), encoding="utf-8"))
    return _J[rel]


def blob(path, text=None):
    if not os.path.exists(os.path.join(ROOT, path.rstrip("/"))):
        raise SystemExit(f"evidence path does not exist: {path}")
    return f'<a href="{blob_url(path)}">{text or "<code>" + escape(path) + "</code>"}</a>'


def calc(s, why):
    """Register every number of a computed string; return the string."""
    for t in NUM.findall(s):
        CALC[norm(t)] = why
        site_sections.derived(norm(t), why)
    return s


def norm(t):
    t = t.replace(",", "")
    return str(int(t)) if t.isdigit() else t


def sp(v, nd=0, why="from the results JSON"):
    """Signed percentage of a fraction, as the write-up prints it (+4%, -0%)."""
    s = f"{v * 100:+.{nd}f}%"
    return calc(s, why).replace("-", "−") if False else calc(s, why)


def pc(v, nd=0, why="from the results JSON"):
    return calc(f"{v * 100:.{nd}f}%", why)


def usd(v, nd=4):
    return calc(f"${v:.{nd}f}", "cost per successful task, " + M8)


def secs(v, nd=0):
    return calc(f"{v:,.{nd}f}", "seconds on the critical path, " + T9)


def tag(rung):
    lab = {"R1": "R1 board", "R2": "R2 RTL simulation", "R3": "R3 model", "R4": "R4 system sim", "trace": "trace statistics", "GPU": "GPU"}.get(rung, rung)
    cls = {"R1": "r1", "R2": "r2", "R3": "r3", "R4": "r4"}.get(rung, "rn")
    return f'<span class="mtag {cls}">{lab}</span>'


# ======================================================================================================================
# The 14 decisions
# ======================================================================================================================
CONF = ["answered", "partial", "assumed", "not started"]
CONF_CLS = {"answered": "met", "partial": "part", "assumed": "not", "not started": "pend"}
# where each decision's evidence is shown (home sections, lever or family pages, the method page); every id must be here
EVIDENCE = {
    1: [("the workload section", "/#workload"), ("speed-first or capacity-first", "/levers/speed-vs-capacity")],
    2: [("the method page, metrics", "/method#metrics"), ("the screen", "/#screen")],
    3: [("the memory hierarchy page", "/levers/memory-hierarchy"), ("speed-first or capacity-first", "/levers/speed-vs-capacity")],
    4: [("the memory hierarchy page", "/levers/memory-hierarchy"), ("park and resume", "/levers/park-resume"), ("speed-first or capacity-first", "/levers/speed-vs-capacity")],
    5: [("the screen", "/#screen"), ("the lever table", "/method#levers-rungs")],
    6: [("idle power", "/levers/idle-power"), ("the screen", "/#screen")],
    7: [("number formats", "/levers/precision"), ("the screen", "/#screen")],
    8: [("the screen", "/#screen"), ("disaggregation", "/levers/disaggregation")],
    9: [("the memory hierarchy page", "/levers/memory-hierarchy")],
    10: [("the memory hierarchy page", "/levers/memory-hierarchy")],
    11: [("research questions", "/method#questions")],
    12: [("the memory hierarchy page", "/levers/memory-hierarchy"), ("speed-first or capacity-first", "/levers/speed-vs-capacity")],
    13: [("verification on the test engine", "/instrument#verification"), ("calibration of the engine model", "/method#calibration")],
    14: [("the tool calls page", "/levers/tool-calls")],
}


def decisions():
    d = J(DD)
    assert d["schema"] == "design_decisions_v1", "design_decisions.json schema changed"
    rows = d["rows"]
    assert [r["id"] for r in rows] == list(range(1, len(rows) + 1))
    assert all(r["confidence"] in CONF for r in rows), "design_decisions.json: unknown confidence value"
    assert set(EVIDENCE) == {r["id"] for r in rows}, "site/arch.py EVIDENCE has no entry for some decision id"
    return d


def counts():
    c = Counter(r["confidence"] for r in decisions()["rows"])
    return {k: c.get(k, 0) for k in CONF}


def summary_line():
    """The tally, kept as the subtitle under the architect list (the build checks it against the JSON)."""
    c = counts()
    n = sum(c.values())
    return calc(f'{n} decisions: ' + ", ".join(f"{c[k]} {k}" for k in CONF), DD + ", counted")


def summary_claim():
    """The architect page's h1: a claim, with the counts in words."""
    c = counts()
    n = sum(c.values())
    if c["answered"] or c["not started"]:
        return summary_line()
    return calc(f'Of {n} design decisions, {c["partial"]} have a partial answer and {c["assumed"]} rest on an assumption', DD + ", counted")


def sentences(text, n=2):
    parts = re.split(r"(?<=\.)\s+(?=[A-Z0-9`])", text.strip())
    return " ".join(parts[:n]), " ".join(parts[n:])


def decision_row(r):
    head, rest = sentences(r["current_answer"])
    rungs = ", ".join(tag(x) for x in r["rungs"]) if r["rungs"] else '<span class="nym">no rung has run</span>'
    ev = ", ".join(f'<a href="{h}">{escape(t)}</a>' for t, h in EVIDENCE[r["id"]])
    more = f'<p class="dmore"><b>Method, numbers and caveats.</b> {inline(rest)}</p>' if rest else ""
    return (f'<details class="decision" id="d{r["id"]}"><summary><span class="dnum">{r["id"]}</span><span class="dq">{escape(r["decision"])}</span>'
            f'<span class="st {CONF_CLS[r["confidence"]]}">{escape(r["confidence"].capitalize())}</span></summary>'
            f'<p class="dans"><b>Current answer.</b> {inline(head)}</p>{more}'
            f'<p class="dmeta"><b>Rung:</b> {rungs}</p>'
            f'<p class="dnext"><b>Next step.</b> {inline(r["next_step"])}</p>'
            f'<p class="dev"><b>Evidence:</b> {ev}. Sources: {escape("; ".join(r["sources"]))}.</p></details>')


def speed_note():
    import entrant
    return entrant.exception_note()


def architect_section():
    d = decisions()
    badges = "".join(f'<dt><span class="st {CONF_CLS[k]}">{escape(k.capitalize())}</span></dt><dd>{escape(v)}</dd>' for k, v in d["confidence"].items())
    rows = "".join(decision_row(r) for r in d["rows"])
    html = (f'<p class="lead">The decisions an architect of a token-in, token-out inference system for agent workloads takes before tape-out, and what this project\'s evidence currently says about each. '
            f'A decision is answered only where a result at the rung that can settle it exists; most rest on a simulation or on an input nobody has measured, and the badge says which.</p>'
            f'<p class="dsum" id="dsum"><b>{summary_line()}.</b> Counted from {blob(DD)}.</p>'
            f'{speed_note()}<div class="dlist">{rows}</div>'
            f'<details class="drawer" id="d-badges"><summary>What the badges mean</summary><dl class="dbadges">{badges}</dl></details>')
    PARTS.append(("architect section", html))
    return html


# ======================================================================================================================
# Stacked bars and the cost chart (inline SVG, house tokens)
# ======================================================================================================================
SEG = [("tool_exec", "tool running", "tool"), ("model_decode", "model decode", "dec"), ("tool_call_decode", "tool-call decode", "tcd"),
       ("result_prefill", "result prefill", "pre"), ("queue", "queueing", "que"), ("prefill_first", "first prefill", "pf"), ("host_round_trip", "host round trip", "hrt")]
BARS = {
    "base:serial": "bare baseline, serial calls", "base:all-tool-levers": "bare baseline, all tool levers",
    "all:serial": "best stack, serial calls (before)", "all:all-tool-levers": "best stack, all tool levers (after)",
}


def stacked(keys, scale, label):
    dec = J(T9)["decomposition"]
    W, L, R, bh, gap, T = 640, 190, 64, 30, 18, 8
    iw = W - L - R
    H = T + len(keys) * (bh + gap) + 8
    s = [f'<svg class="chart sbar" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(label)}">']
    for i, k in enumerate(keys):
        y = T + i * (bh + gap)
        x = L
        s.append(f'<text x="{L - 8}" y="{y + bh / 2 + 4}" text-anchor="end">{escape(BARS[k])}</text>')
        for key, nm, cls in SEG:
            v = dec[k][key]
            w = iw * v / scale
            if w <= 0:
                continue
            s.append(f'<rect class="seg {cls}" x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bh}"><title>{nm}: {secs(v, 1)} s</title></rect>')
            if w >= 34:
                s.append(f'<text class="segv {cls}" x="{x + w / 2:.1f}" y="{y + bh / 2 + 4}" text-anchor="middle">{secs(v)}</text>')
            x += w
        s.append(f'<text class="val" x="{x + 6:.1f}" y="{y + bh / 2 + 4}">{secs(dec[k]["latency"])} s</text>')
    s.append("</svg>")
    legend = "".join(f'<span><span class="sw seg {c}"></span> {n}</span>' for _, n, c in SEG)
    return f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways on a narrow screen">{"".join(s)}</div><p class="legend sblegend">{legend}</p>'


def decomposition_table(keys):
    dec = J(T9)["decomposition"]
    hdr = ["Configuration"] + [nm.capitalize() for _, nm, _ in SEG] + ["Total"]
    rows = [[BARS.get(k, k)] + [secs(dec[k][key], 1) for key, _, _ in SEG] + [secs(dec[k]["latency"], 1)] for k in keys]
    return table_html(hdr, rows, "Latency decomposition, seconds per task")


def tool_numbers():
    t = J(T9)
    dec, lv = t["decomposition"], t["levers"]
    best = dec["all:parallel"]
    n = {"tool_share": best["tool_exec"] / best["latency"], "tool_s": best["tool_exec"], "total_s": best["latency"],
         "decode_share": (best["model_decode"] + best["tool_call_decode"]) / best["latency"], "result_s": best["result_prefill"],
         "queue_s": best["queue"], "first_s": best["prefill_first"], "dec_s": best["model_decode"], "tcd_s": best["tool_call_decode"],
         "base_tool_s": dec["base:parallel"]["tool_exec"], "base_total_s": dec["base:parallel"]["latency"]}
    n["base_share"] = n["base_tool_s"] / n["base_total_s"]
    return n, lv


def lm(lv, key, metric):
    return lv[key]["metrics"][metric]


def med(lv, key, metric):
    return lm(lv, key, metric)["median"]


SYSTEM_LEVERS = ["parallel-calls", "early-dispatch", "jump-forward", "resume-priority", "wait-hint", "host-1ms", "host-5ms", "host-20ms"]
METRICS = ["latency_p50", "latency_p95", "energy_per_task", "cost_per_task"]


def robust_all(lv, key):
    return all(lm(lv, key, m)["robust_positive"] for m in METRICS)


def lever_name(k):
    return {"parallel-calls": "Parallel calls", "early-dispatch": "Early dispatch", "early-dispatch+partial50": "Early dispatch, half of a call's tokens can start the tool (assumption)",
            "jump-forward": "Jump-forward of schema tokens (measured share)", "jump-forward-50pct": "Jump-forward, half the call is schema (hypothetical)",
            "result-cap": "Cap a tool result at 2,000 tokens (workload change)", "result-ratio": "Halve every tool result after the first step (workload change)",
            "chunked-prefill": "Chunked prefill", "host-1ms": "Host round trip 1 ms per call", "host-5ms": "Host round trip 5 ms per call", "host-20ms": "Host round trip 20 ms per call",
            "system-levers": "All system levers together", "system-levers+cap": "System levers and the result cap", "all-tool-levers": "All tool levers together",
            "resume-priority": "Resume priority", "wait-hint": "Per-category wait hint"}[k]


def rng(lv, key, metric):
    m = lm(lv, key, metric)
    return f'{sp(m["median"])} [{sp(m["min"])}, {sp(m["max"])}]'


def lever_table(stack):
    t = J(T9)
    lv = t["levers"]
    keys = [k[len(stack) + 1:] for k in lv if k.startswith(stack + ":")]
    order = ["parallel-calls", "early-dispatch", "early-dispatch+partial50", "jump-forward", "jump-forward-50pct", "result-cap", "result-ratio", "chunked-prefill",
             "host-1ms", "host-5ms", "host-20ms", "system-levers", "system-levers+cap", "all-tool-levers", "resume-priority", "wait-hint"]
    keys = [k for k in order if k in keys]
    rows = []
    for k in keys:
        full = f"{stack}:{k}"
        rows.append([lever_name(k), lv[full]["baseline"]] + [rng(lv, full, m) for m in METRICS] + ["yes, better on all four" if robust_all(lv, full) else "no"])
    hdr = ["Lever", "Against", "Latency p50", "Latency p95", "Energy per task", "Cost per task", "Robust (sign holds, over 0.5%, all four metrics and the sensitivity points)"]
    return table_html(hdr, rows, f"Tool levers on the {'best stack' if stack == 'all' else 'bare baseline'}")


def tools_headlines():
    n, lv = tool_numbers()
    # none of the system-side levers (those the system can do without changing the workload, at the measured jumpable share) is robust
    for k in SYSTEM_LEVERS + ["system-levers", "all-tool-levers"]:
        assert not robust_all(lv, "all:" + k), f"INV-09: {k} is robust on the best stack; the headline 'none is robust' no longer holds"
    a = "all:all-tool-levers"
    assert all(abs(med(lv, f"all:host-{k}ms", "latency_p50")) < 0.01 for k in (1, 5, 20))
    h1 = (f'<div class="finding"><h3>With all of the lab\'s modelled software levers on (the best software stack), the tool\'s own running time is {pc(n["tool_share"], 1)} of a task\'s time.</h3>'
          f'<p>The tool runs for {secs(n["tool_s"])} s of {secs(n["total_s"])} s on the critical path. Model decode ({secs(n["dec_s"])} s) and tool-call decode ({secs(n["tcd_s"])} s) together are {pc(n["decode_share"])}; '
          f'result prefill is {secs(n["result_s"], 1)} s, queueing {secs(n["queue_s"], 1)} s, first prefill {secs(n["first_s"], 1)} s.</p>'
          f'<p class="src"><b>Method.</b> {tag("R4")} critical-path decomposition, mean over 8 cells (Llama-3-8B and 70B on an H100 and on the illustrative SRAM chip, two workloads) and 2 seeds; '
          f'tool durations drawn from per-category lognormals fitted to {tag("R1")} measured tool waits in the author\'s interactive sessions. Nothing was run on hardware.</p>'
          f'<p class="caveat"><b>Caveat.</b> One author\'s sessions, shell-dominated: the mean is carried by a tail of long shell waits. On the bare baseline the same tool time is {secs(n["base_tool_s"])} s of {secs(n["base_total_s"])} s ({pc(n["base_share"])}), because the model side is far slower there.</p></div>')
    h2 = (f'<div class="finding"><h3>All the system-side tool changes together shorten the median task by about {pc(med(lv, a, "latency_p50"))}, and none of them is robust at the measured share of schema tokens.</h3>'
          f'<p>All of them together, on the best stack: task latency p50 {rng(lv, a, "latency_p50")}, p95 {sp(med(lv, a, "latency_p95"))}, energy {sp(med(lv, a, "energy_per_task"))}, cost {sp(med(lv, a, "cost_per_task"))}. '
          f'Alone, each is within a few percent: parallel calls {sp(med(lv, "all:parallel-calls", "latency_p50"))}, early dispatch {sp(med(lv, "all:early-dispatch", "latency_p50"))}, jump-forward of schema tokens {sp(med(lv, "all:jump-forward", "latency_p50"))}, '
          f'resume priority {sp(med(lv, "all:resume-priority", "latency_p50"))}, a per-category wait hint {sp(med(lv, "all:wait-hint", "latency_p50"))}; a host round trip of 1, 5 or 20 ms per call changes it by less than {calc("1%", T9)}.</p>'
          f'<p class="src"><b>Method.</b> {tag("R4")} each lever alone and stacked, gain against the same cell\'s baseline (positive is better), median [lowest, highest] over 8 cells; robust means the sign holds in every cell, every gain is over 0.5% and it holds under the sensitivity points (tool duration x0.25 and x4, parallel-step share, jumpable share).</p>'
          f'<p class="caveat"><b>Caveat.</b> The levers shorten what the model side does around a tool call; the simulator has no lever that shortens the tool. Two seeds is a small sample, so gains of one or two percent between cells are noise. Early dispatch and jump-forward gain more only under assumptions the traces do not support: '
          f'{sp(med(lv, "all:early-dispatch+partial50", "latency_p50"))} if half of a call\'s tokens can start the tool early (an assumption), {sp(med(lv, "all:jump-forward-50pct", "latency_p50"))} if half of a call were schema (hypothetical).</p></div>')
    r = "all:result-ratio"
    h3 = (f'<div class="finding"><h3>Halving tool results helps most, but it changes the workload and its accuracy risk is not modelled.</h3>'
          f'<p>Halving every result after the first step: task latency p50 {sp(med(lv, "base:result-ratio", "latency_p50"))}, energy {sp(med(lv, "base:result-ratio", "energy_per_task"))}, cost {sp(med(lv, "base:result-ratio", "cost_per_task"))} on the bare baseline; '
          f'{sp(med(lv, r, "latency_p50"))}, {sp(med(lv, r, "energy_per_task"))} and {sp(med(lv, r, "cost_per_task"))} on the best stack. Capping a result at 2,000 tokens: {sp(med(lv, "base:result-cap", "latency_p50"))} on the baseline, {sp(med(lv, "all:result-cap", "latency_p50"))} on the stack.</p>'
          f'<p class="src"><b>Method.</b> {tag("R4")} as above; the ratio and the cap are round numbers chosen for the screen (assumptions).</p>'
          f'<p class="caveat"><b>Caveat.</b> The information removed may be what the agent needs, and no accuracy model is attempted: this is a change to the workload, not to the system.</p></div>')
    return h1, h2, h3


def tools_section():
    h1, h2, h3 = tools_headlines()
    fig = (f'<figure class="fig"><figcaption><b>Where a task\'s time goes on the best software stack, before and after all the tool levers</b> (seconds per task)</figcaption>'
           f'{stacked(["all:serial", "all:all-tool-levers"], 400, "Stacked bars of task latency by component, best stack, before and after the tool levers")}'
           f'<p class="src">{tag("R4")} mean over 8 cells and 2 seeds, critical path. The tool running is the grey segment; the levers shorten the others. The headline gain above is a different statistic (the median over cells of the p50 gain). '
           f'Source: {blob(T9)}.</p></figure>')
    html = (f'<p class="lead">Between two model calls an agent waits for a tool. INV-09 asks what a token-in, token-out inference system can do about that wait and about the call and result around it, with tool-call statistics measured on one author\'s sessions ({tag("R1")}) driving the simulator ({tag("R4")}).</p>'
            f'{h1}{fig}{h2}{h3}'
            f'<p>Per-lever tables, the sensitivity points, what each lever assumes and the rung that can verify each one are on <a href="/levers/tool-calls">the tool calls page</a>.</p>')
    PARTS.append(("tools section", html))
    return html


# ---- memory hierarchy ------------------------------------------------------------------------------------------------
MODELS = [("llama3-8b", "Llama-3-8B"), ("mixtral-8x7b", "Mixtral-8x7B (mixture of experts)"), ("llama3-70b", "Llama-3-70B")]
PRESET = {"agent": "assumed coding agent", "agent-measured": "real agent sessions (measured trace)"}
PLACE = [("sram-only", "sram-only"), ("sram+hbm-kv", "sram+hbm-kv"), ("sram+lpddr-kv", "sram+lpddr-kv"), ("sram-cache+hbm", "sram-cache+hbm"),
         ("hbm-1", "hbm-1"), ("hbm-4", "hbm-4"), ("h100", "H100"), ("b200", "B200")]


def cells():
    m = J(M8)
    return {(c["model"], c["preset"]): c for c in m["cells"]}


def cells36():
    return {(c["model"], c["preset"]): c for c in J(M36)["cells"]}


def four36(c, k):
    """The four-stack chip's cost per successful task over the best GPU's, minus 1, at price set k ("rule" or "headline")."""
    return c[k]["generic"]["hbm-4"] / c[k]["best_gpu"] - 1


def sens36(case):
    """INV-41: per cell, the four-stack chip over the best GPU (minus 1) under a sensitivity case, mean of the three seeds."""
    return [s["four_stack_to_baseline"]["mean"] - 1 for s in J(M36)["seeds"]["tables"]["sensitivity"] if s["case"] == case]


def seeds36(basis):
    """INV-38: per cell, the four-stack chip over the best GPU (minus 1) at every seed of the three, at price set `basis`."""
    out = {}
    for c in J(M36)["seeds"]["cells"]:
        b = c["basis"][basis]
        out[(c["model"], c["preset"])] = {"mean": b["four_stack_vs_best_gpu"]["mean"], "min": b["four_stack_vs_best_gpu"]["min"], "max": b["four_stack_vs_best_gpu"]["max"],
                                          "cv": b["four_stack_vs_best_gpu"]["cv"], "verdict": b["verdict"], "width": b["bracket_width_max"], "sram": b["sram_to_best_gpu"],
                                          "four_cost": b["four_stack_cost"], "gpu_cost": b["best_gpu_cost"], "gpu_names": sorted({q["best_gpu_name"] for q in b["per_seed"]})}
    return out


def memory_numbers():
    """The four-stack chip against the best GPU, from INV-36's bracketed capacities (INV-08's design points)."""
    cs = J(M36)["cells"]
    rule = [four36(c, "rule") for c in cs]
    head = [four36(c, "headline") for c in cs]
    n = {"cells": len(cs), "wins": sum(1 for v in rule if v < 0), "wins_head": sum(1 for v in head if v < 0)}
    cheap = [-v for v in rule if v < 0]
    n["lo"], n["hi"] = min(cheap), max(cheap)
    n["rule_lo"], n["rule_hi"] = min(rule), max(rule)
    n["head_hi"] = max(-v for v in head if v < 0)
    dear = [v for v in head if v >= 0]
    n["head_dear_lo"], n["head_dear_hi"] = min(dear), max(dear)
    d70 = [c for c in cs if c["model"] == "llama3-70b"]
    assert all(c["rule"]["best_gpu_name"] == "b200" and four36(c, "rule") > 0 for c in d70), "INV-36: a 70B cell is no longer dearer on the four-stack chip than on B200"
    n["d70"] = sorted(four36(c, "rule") for c in d70)
    n["noise"] = 0.28
    sr, sh = seeds36("rule"), seeds36("headline")
    n["seeds"] = len(J(M36)["seeds"]["seeds"])
    n["s_cheap"] = sorted(-v["mean"] for v in sr.values() if v["verdict"] == "cheaper")
    n["s_dear"] = sorted(v["mean"] for v in sr.values() if v["verdict"] == "dearer")
    n["s_tie"] = [k for k, v in sr.items() if v["verdict"] == "not settled"]
    n["tie"] = sr[n["s_tie"][0]] if n["s_tie"] else None
    n["h_cheap"] = sorted(-v["mean"] for v in sh.values() if v["verdict"] == "cheaper")
    n["h_dear"] = sorted(v["mean"] for v in sh.values() if v["verdict"] == "dearer")
    n["h_tie"] = [k for k, v in sh.items() if v["verdict"] == "not settled"]
    n["s_cv"] = max(v["cv"] for v in list(sr.values()) + list(sh.values()))
    n["s_width"] = max(v["width"] for v in list(sr.values()) + list(sh.values()))
    n["s_sram"] = [v["sram"]["mean"] for v in sr.values() if v["sram"]]
    n["h_sram"] = [v["sram"]["mean"] for v in sh.values() if v["sram"]]
    for key, case in (("dram", "DRAM cost x2"), ("h100", "generic chips priced as an H100 ($3.00/h)"), ("logic", "logic area x2 (700 mm2)")):
        v = sens36(case)
        n[key + "_lo"], n[key + "_hi"] = min(v), max(v)
    return n


def srange(a, b, why=M36):
    return calc(f"{abs(round(a * 100)):d}% to {abs(round(b * 100)):d}%", "from " + why)


def x(v, nd=2, why=M8):
    return calc(f"{v:.{nd}f}x", "ratio, " + why)


def srange2(a, b, why):
    return calc(f"{a * 100:+.0f}% to {b * 100:+.0f}%", "from " + why)


def memory_headlines():
    n = memory_numbers()
    m = J(M8)
    m36 = J(M36)
    c36 = cells36()
    assert n["seeds"] == 3 and len(n["s_cheap"]) == 4 and len(n["s_dear"]) == 1 and len(n["s_tie"]) == 1 and n["tie"]["min"] < 0 < n["tie"]["max"], "INV-38: the settled cells at the rule changed; the headline needs rewording"
    assert len(n["h_cheap"]) == 1 and len(n["h_dear"]) == 4 and len(n["h_tie"]) == 1, "INV-38: the settled cells at INV-33 prices changed; the headline needs rewording"
    assert n["s_cv"] < n["noise"] and n["s_width"] < n["noise"], "INV-38: the seed spread reached INV-19's; the headline needs rewording"
    assert n["dram_lo"] > 0 and all(s["sign_settled"] for s in J(M36)["seeds"]["tables"]["sensitivity"] if s["case"] in ("DRAM cost x2", "generic chips priced as an H100 ($3.00/h)")), "INV-41: the four-stack chip is cheaper than the best GPU in a cell when DRAM cost doubles, or the sign is unsettled"
    assert all(c["ideal_pipeline_sram_to_best_gpu"] < c["sram_to_best_gpu"] + 1e-9 for c in m["cells"])
    pl = {(r["model"], r["preset"], r["placement"]): r for r in m36["per_placement"]}
    held = {k: pl[("llama3-70b", "agent-measured", k)]["sessions_in_progress"] for k in ("sram+hbm-kv", "sram+lpddr-kv", "sram-only", "hbm-4", "b200", "h100")}
    head_dear = srange2(n["head_dear_lo"], n["head_dear_hi"], M36)
    t = n["tie"]
    h1 = (f'<div class="finding"><h3>The four-stack HBM chip has a lower hardware cost per task than the best GPU only if memory is priced as the simulator assumes; at 2026 memory prices it does in only {calc(str(len(n["h_cheap"])), M36)} of {calc(str(n["cells"]), M36)} cases.</h3>'
          f'<p>On cost per successful task, at the simulator\'s price rule, a chip with four HBM3e stacks and no SRAM is cheaper than the best of an H100 and a B200 at every one of {calc(str(n["seeds"]), M36)} seeds in {calc(str(len(n["s_cheap"])), M36)} of {calc(str(n["cells"]), M36)} cells ({srange(min(n["s_cheap"]), max(n["s_cheap"]))} cheaper on the mean of the seeds; Llama-3-8B and Mixtral-8x7B on both workloads) '
          f'and dearer at every seed in the Llama-3-70B measured-trace cell ({sp(n["s_dear"][0], 0, M36)}; a B200 is the cheapest there). '
          f'Llama-3-70B on the assumed trace is a tie: {sp(t["mean"], 0, M36)} on the mean, {sp(t["min"], 1, M36)} to {sp(t["max"], 1, M36)} across the seeds, so its sign is not settled. '
          f'The ratio varies by at most {pc(n["s_cv"], 1, M36)} (coefficient of variation) from seed to seed, but one measurement is a bracket up to {pc(n["s_width"], 0, M36)} wide, so a gap under that is not resolved by more seeds. '
          f'At INV-33\'s 2026 middle memory prices the chip is cheaper at every seed in {calc(str(len(n["h_cheap"])), M36)} of {calc(str(n["cells"]), M36)} cells (by {pc(max(n["h_cheap"]), 0, M36)} at most), dearer at every seed in {calc(str(len(n["h_dear"])), M36)} ({srange(min(n["h_dear"]), max(n["h_dear"]))}) and not settled in one (Mixtral-8x7B on the assumed trace, within about a point of a tie). '
          f'The price of each chip at the rule is worked out from die area and memory (an assumption with no source, not a quote). When DRAM cost doubles, the same chip is {srange2(n["dram_lo"], n["dram_hi"], M36)} against the best GPU in every cell (mean of three seeds, sign settled in every cell); priced as an H100 ($3.00 per hour) it is {srange2(n["h100_lo"], n["h100_hi"], M36)}; '
          f'with the logic allowance doubled, {srange2(n["logic_lo"], n["logic_hi"], M36)}. This is not a basis for a build decision.</p>'
          f'<p class="src"><b>Method.</b> {tag("R4")} INV-36 measured the design points of INV-08 with INV-19\'s bracketing capacity probe (the largest session count that meets the latency target, a measured run on each side; {calc(str(m36["meta"]["n_brackets"]), M36)} brackets and {calc(f"{m36["meta"]["new_runs_in_cache"]:,}", M36)} simulator runs at seed 1); '
          f'INV-38 repeated the four-stack chip, H100, B200 and the best SRAM placement of each cell at two more seeds ({calc(str(sum(r["brackets"] for r in m36["seeds"]["runs"].values())), M36)} brackets, {calc(f"{sum(r["new_runs"] for r in m36["seeds"]["runs"].values()):,}", M36)} runs); INV-41 repeated the sensitivities, the robustness table, the KV-parking effect and the placement costs at the same two seeds and ran the second configuration of the SRAM-weight placements at seed 1; INV-44 and INV-45 cover the SRAM-weight placements of Llama-3-8B and Mixtral-8x7B (both shortlisted configurations) and the placements that met the target at no count, at seeds 2 and 3. '
          f'Against H100 and B200 on the same software stack; cost is capital over sustained tasks per second plus electricity, with capital from the simulator\'s price rule (INV-08) or from INV-33\'s 2026 middle memory prices through INV-29\'s die-cost model. Nothing was measured on a chip.</p>'
          f'<p class="caveat"><b>Caveat.</b> Three seeds for the four-stack chip against the GPUs, its sensitivities, the robustness table, the KV effect, the placement chart and the cells table; the session counts are seed 1; the price rule, die areas and static power are assumptions; the chip is a generic illustrative family, not a product. The second shortlisted configuration of the SRAM-weight placements, run at seed 1 in INV-41, left the order of the placements by cost unchanged and made the all-SRAM placement 7% to 41% cheaper in three cells; every point of the placement chart is the mean of three seeds.</p></div>')
    h2 = (f'<div class="finding"><h3>No placement with SRAM beats the best GPU as simulated; the ideal-pipeline figures are a bound, not a model.</h3>'
          f'<p>The best placement that has on-chip SRAM costs {x(min(n["s_sram"]), 1, M36)} to {x(max(n["s_sram"]), 1, M36)} the best GPU at the simulator\'s rule and {x(min(n["h_sram"]), 1, M36)} to {x(max(n["h_sram"]), 1, M36)} at INV-33\'s 2026 middle prices (mean of three seeds), never near 1. '
          f'On the 65,000-token trace at 70B the SRAM placements hold the latency target at more sessions in progress than the GPUs: {calc(f"{held["sram+hbm-kv"]:.0f}", M36)} (SRAM weights, KV in HBM), {calc(f"{held["sram+lpddr-kv"]:.0f}", M36)} (SRAM weights, KV in LPDDR5X) and {calc(f"{held["sram-only"]:.0f}", M36)} (all SRAM), against {calc(f"{held["hbm-4"]:.0f}", M36)}, {calc(f"{held["b200"]:.0f}", M36)} and {calc(f"{held["h100"]:.0f}", M36)} for the four-stack chip, B200 and H100, but they cost more per task. '
          f'INV-08\'s ideal-pipeline bound, with busy time divided by the stage count as if successive steps overlapped, puts the same SRAM placements at {x(c08("llama3-70b", "agent-measured")["ideal_pipeline_sram_to_best_gpu"])} (Llama-3-70B), {x(c08("mixtral-8x7b", "agent-measured")["ideal_pipeline_sram_to_best_gpu"])} (Mixtral-8x7B) and {x(c08("llama3-70b", "agent")["ideal_pipeline_sram_to_best_gpu"])} (Llama-3-70B on the assumed trace) of the best GPU. '
          f'That bound uses the capacity INV-08 estimated by the utilisation law and was not measured with the bracketing probe; it says how much pipeline overlap could give, not what a real pipelined SRAM system would cost.</p>'
          f'<p class="src"><b>Method.</b> {tag("R4")} the SRAM cost ratios and session counts are INV-36\'s bracketed runs ({blob(M36)}); the ideal-pipeline column is INV-08\'s extrapolated-capacity run ({blob(M8)}), whose second score divides busy device-seconds by the pipeline depth. That removes every cost of an unoverlapped pipeline at once, so it is an upper limit on the gain.</p>'
          f'<p class="caveat"><b>Caveat.</b> The simulator runs one step at a time per instance, so a deep pipeline keeps one stage busy. The embedding in the first stage and the LM head in the last can double the chips an SRAM placement needs; the bound removes both costs at once.</p></div>')
    k3 = m36["seeds"]["tables"]["kv_placement_effect"]
    ph, pl_ = k3["park-host"], k3["park-lpddr"]
    h3 = (f'<div class="finding"><h3>The KV parking tier barely moves the median, but single placements can move by tens of percent.</h3>'
          f'<p>Parking a session\'s KV to host DRAM during a tool wait changes cost per task by a median {sp(ph["median_mean"] - 1, 1, M36)} (mean of the three seeds\' medians, {sp(ph["median_min"] - 1, 1, M36)} to {sp(ph["median_max"] - 1, 1, M36)} across seeds; {calc(str(ph["pairs"]), M36)} matched pairs, single pairs {sp(ph["min"] - 1, 0, M36)} to {sp(ph["max"] - 1, 0, M36)}); '
          f'parking to a local LPDDR5X pool changes it by {sp(pl_["median_mean"] - 1, 1, M36)} ({sp(pl_["median_min"] - 1, 1, M36)} to {sp(pl_["median_max"] - 1, 1, M36)} across seeds; {calc(str(pl_["pairs"]), M36)} pairs, single pairs {sp(pl_["min"] - 1, 0, M36)} to {sp(pl_["max"] - 1, 0, M36)}). KV in SRAM is what limits the all-SRAM placements, not where it parks.</p>'
          f'<p class="src"><b>Method.</b> {tag("R4")} matched pairs of the same weight placement, size, model and workload, with and without the parking tier, from INV-36\'s bracketed runs at three seeds; pairs exist where both configurations of a placement were run at every seed.</p>'
          f'<p class="caveat"><b>Caveat.</b> Prefix caching and the adaptive policy are on, host memory is unlimited and every chip has its own link.</p></div>')
    return h1, h2, h3


def c08(model, preset):
    return cells()[(model, preset)]


def cost_chart():
    per = {}
    for r in J(M36)["seeds"]["tables"]["per_placement"]:          # INV-44: the mean of three seeds for every placement (no placement is seed 1 only)
        if "rule" in r:
            per[(r["preset"], r["model"], r["placement"])] = r["rule"]["mean"]
    one = {(r["preset"], r["model"], r["placement"]) for r in J(M36)["per_placement"] if r["usd_per_task_rule"] is not None}
    assert one <= set(per), f"INV-44: placements with a seed-1 cost and no three-seed cost: {sorted(one - set(per))}"
    panels = []
    allv = [v for v in per.values()]
    lo, hi = math.floor(math.log10(min(allv))), math.ceil(math.log10(max(allv)))
    W, H, L, R, T, B = 450, 300, 54, 120, 22, 48
    iw, ih = W - L - R, H - T - B
    px = lambda i: L + iw * (i / (len(MODELS) - 1))
    py = lambda v: T + ih * (1 - (math.log10(v) - lo) / (hi - lo))
    for preset in ("agent", "agent-measured"):
        s = [f'<svg class="chart cost" viewBox="0 0 {W} {H}" role="img" aria-label="Cost per successful task against model size, per placement, {PRESET[preset]}">']
        s.append(f'<text class="ptitle" x="{L}" y="12">{PRESET[preset][0].upper() + PRESET[preset][1:]}</text>')
        for e in range(lo, hi + 1):
            v = 10.0 ** e
            lab = f"${v:g}"
            calc(lab, "axis tick of the cost chart")
            s.append(f'<line x1="{L}" x2="{L + iw}" y1="{py(v):.1f}" y2="{py(v):.1f}" class="grid"/><text x="{L - 6}" y="{py(v) + 4:.1f}" text-anchor="end" class="lab">{lab}</text>')
        for i, (mk, mn) in enumerate(MODELS):
            s.append(f'<text x="{px(i):.1f}" y="{T + ih + 16}" text-anchor="{"start" if i == 0 else "middle" if i == 1 else "end"}" class="lab">{escape(mn.split(" (")[0])}</text>')
        s.append(f'<text x="{L + iw / 2}" y="{H - 6}" text-anchor="middle" class="lab">model, in order of total parameters</text>')
        s.append(f'<line x1="{L}" x2="{L + iw}" y1="{T + ih}" y2="{T + ih}" class="axis"/><line x1="{L}" x2="{L}" y1="{T}" y2="{T + ih}" class="axis"/>')
        ends = []
        for pk, pn in PLACE:
            pts = [(i, per[(preset, mk, pk)]) for i, (mk, _) in enumerate(MODELS) if (preset, mk, pk) in per]
            if not pts:
                continue
            d = " ".join(f"{'M' if j == 0 else 'L'}{px(i):.1f},{py(v):.1f}" for j, (i, v) in enumerate(pts))
            cls = "p-" + re.sub(r"[^a-z0-9]", "", pk)
            s.append(f'<path d="{d}" class="ln pl {cls}"/>')
            for i, v in pts:
                s.append(f'<circle cx="{px(i):.1f}" cy="{py(v):.1f}" r="3" class="pt {cls}"><title>{escape(pn)}, {escape(MODELS[i][1])}: {usd(v)}</title></circle>')
            ends.append([py(pts[-1][1]), pn, cls, px(pts[-1][0]), py(pts[-1][1])])
        # Labels sit in one column right of the plot, in the order of the lines' end heights, 13 px apart; a thin dotted
        # leader joins each line's last point to its label, so a line that stops early (no configuration at 70B)
        # is labelled where it ends without the label lying across the lines that go on.
        ends.sort()
        for j in range(1, len(ends)):
            if ends[j][0] - ends[j - 1][0] < 13:
                ends[j][0] = ends[j - 1][0] + 13
        over = ends[-1][0] - (T + ih - 2)
        if over > 0:
            for e in ends:
                e[0] -= over
        for yv, pn, cls, xv, yend in ends:
            s.append(f'<polyline points="{xv + 4:.1f},{yend:.1f} {L + iw + 8:.1f},{yend:.1f} {L + iw + 14:.1f},{yv:.1f}" class="leader {cls}"/>')
            s.append(f'<text x="{L + iw + 17:.1f}" y="{yv + 4:.1f}" class="lab endl {cls}">{escape(pn)}</text>')
        s.append("</svg>")
        panels.append(f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="Cost per successful task, {PRESET[preset]}, scrolls sideways on a narrow screen">{"".join(s)}</div>')
    note = ("A placement with no point at a model has no shortlisted configuration that meets the latency target within 640 chips per instance. "
            "H100 and B200 are dashed; every other line is a generic illustrative chip whose price follows an assumed rule.")
    return f'<div class="grid2">{panels[0]}{panels[1]}</div><p class="src">{note}</p>'


def memory_table():
    cs = J(M36)["cells"]
    mn = dict(MODELS)
    rows = []
    sr, sh = seeds36("rule"), seeds36("headline")
    for c in cs:
        r, h = c["rule"], c["headline"]
        k = (c["model"], c["preset"])
        gpu = "/".join(g.upper() for g in sr[k]["gpu_names"])
        c8 = cells()[(c["model"], c["preset"])]
        rows.append([mn[c["model"]].split(" (")[0], PRESET[c["preset"]], calc(f'${sr[k]["four_cost"]["mean"]:.4f}', "cost per successful task, mean of three seeds, " + M36), f'{calc(f"${sr[k]["gpu_cost"]["mean"]:.4f}", "cost per successful task, mean of three seeds, " + M36)} ({gpu})',
                     f'{sp(sr[k]["mean"], 0, M36)} ({sp(sr[k]["min"], 0, M36)} to {sp(sr[k]["max"], 0, M36)})', f'{sp(sh[k]["mean"], 0, M36)} ({sp(sh[k]["min"], 0, M36)} to {sp(sh[k]["max"], 0, M36)})',
                     f'{sr[k]["verdict"]}; {sh[k]["verdict"]}',
                     f'{x(sr[k]["sram"]["mean"], 2, M36)} ({r["best_sram"]})', x(c8["ideal_pipeline_sram_to_best_gpu"])])
    hdr = ["Model", "Workload", "Four-stack chip, cost per successful task, mean of 3 seeds", "Best of H100, B200, mean of 3 seeds", "Four-stack chip against it, simulator's price rule: mean of 3 seeds (range)", "Same, INV-33 2026 middle memory prices", "Sign at every seed: price rule; INV-33 prices",
           "Best SRAM placement over best GPU, price rule, mean of 3 seeds", "Ideal-pipeline bound (INV-08's run)"]
    return table_html(hdr, rows, "Cost per successful task, the four-stack chip against the best GPU")


ROBUST_CASES = ["reference", "DRAM cost x2", "generic chips priced as an H100 ($3.00/h)", "logic area x2 (700 mm2)", "SRAM free", "5 nm cost and area", "electricity $0.15/kWh"]


def robustness_table():
    sens = J(M36)["sensitivity"]
    keys = [(mk, p) for mk, _ in MODELS for p in ("agent", "agent-measured")]
    hdr = ["Case"] + [f"{dict(MODELS)[mk].split(' (')[0]}, {PRESET[p]}" for mk, p in keys]
    rows = []
    for case in ROBUST_CASES:
        r = [case]
        for k in keys:
            s_ = [q for q in sens if q["case"] == case and (q["model"], q["preset"]) == k]
            r.append(f'{calc(f"{s_[0]["generic_to_baseline"]:.2f}", M36)} ({s_[0]["best_generic"] if "best_generic" in s_[0] else s_[0]["winner"]})' if s_ else "n/a")
        rows.append(r)
    return table_html(hdr, rows, "Best generic chip over the best GPU, per case")


def memory_prices_table():
    rob = J(M36)["robustness"]
    keys = [(mk, p) for mk, _ in MODELS for p in ("agent", "agent-measured")]
    hdr = ["INV-33 memory prices"] + [f"{dict(MODELS)[mk].split(' (')[0]}, {PRESET[p]}" for mk, p in keys]
    rows = []
    for year in (2026, 2027):
        for corner in ("low", "middle", "high"):
            r = [f"{year}, {corner}"]
            for k in keys:
                q = [z for z in rob if z["year"] == year and z["corner"] == corner and (z["model"], z["preset"]) == k]
                r.append(sp(q[0]["four_stack_vs_best_gpu"], 0, M36) if q else "n/a")
            rows.append(r)
    return table_html(hdr, rows, "The four-stack chip against the best GPU at INV-33's memory prices")


def memory_section():
    h1, h2, h3 = memory_headlines()
    fig = (f'<figure class="fig"><figcaption><b>Cost per successful task against model size, per weight placement</b> (best configuration of each placement, mean of three seeds, log scale)</figcaption>{cost_chart()}'
           f'<p class="src">{tag("R4")} INV-36, capital cost from an assumed price rule, at the measured capacity of each placement (a bracketed session count; the mean of three seeds). Drawn from {blob(M36)}.</p></figure>')
    html = (f'<p class="lead">Where should the weights and the KV cache live, and is a chip built for this worth building against a GPU? INV-08 swept one generic accelerator family across seven weight placements, three models and two workloads in the system simulator ({tag("R4")}), and INV-36 measured those design points with a bracketing capacity probe; nothing here was measured on a chip.</p>'
            f'{h1}{fig}{h2}{h3}'
            f'<p>The per-cell table, the sensitivity of the winner, every assumption and the answers to decisions 3, 4, 9, 10 and 12 are on <a href="/levers/memory-hierarchy">the memory hierarchy page</a>.</p>')
    PARTS.append(("memory section", html))
    return html


# ======================================================================================================================
# The two pages
# ======================================================================================================================
def md_block(md, title):
    _, secs_ = sections(read(md), 2)
    body = dict(secs_)
    for k in body:
        if k.startswith(title):
            return body[k]
    raise SystemExit(f"{md}: no section starting {title!r}")


def lifted(name, md, html):
    LIFTED.append((name, html, md))
    return html


def decision_rows_for(ids):
    return "".join(decision_row(r) for r in decisions()["rows"] if r["id"] in ids)


def tools_page():
    n, lv = tool_numbers()
    h1, h2, h3 = tools_headlines()
    routing = lifted("tool-calls routing", M9MD, blocks(md_block(M9MD, "Routing"), INV, "Routing"))
    assume = lifted("tool-calls assumptions", M9MD, blocks(md_block(M9MD, "What is simulated"), INV, "Levers") + blocks(md_block(M9MD, "Assumptions"), INV))
    notdone = lifted("tool-calls not done", M9MD, blocks(md_block(M9MD, "Not done"), INV))
    stats = J(S9)
    fig = stacked(list(BARS), 900, "Stacked bars of task latency by component, bare baseline and best stack, before and after the tool levers")
    html = (f'<section id="what"><div class="wrap"><h2>1. What the question is</h2><p>An agent spends most of a task waiting for tools. INV-09 takes the tool-call path of a token-in, token-out inference system for agent workloads apart: how often a step issues several calls, how much of a call is grammar rather than argument, how long a tool runs, how large its result is, and what each system-side change would give. '
            f'Statistics come from {tag("R1")} measured traces of one author\'s own sessions (aggregates only); the levers are run in the system simulator ({tag("R4")}). Design decision 14.</p></div></section>'
            f'<section id="findings"><div class="wrap"><h2>2. What it found</h2>{h1}{h2}{h3}</div></section>'
            f'<section id="where"><div class="wrap"><h2>3. Where the time goes</h2>'
            f'<figure class="fig"><figcaption><b>Task latency by component, seconds per task</b> (critical path)</figcaption>{fig}<p class="src">{tag("R4")} mean over 8 cells and 2 seeds. Scale is shared, so the bare baseline\'s model-side time is visible beside the best stack\'s.</p></figure>'
            f'{decomposition_table(["base:serial", "base:parallel", "base:all-tool-levers", "all:serial", "all:parallel", "all:all-tool-levers", "all:system-levers+cap"])}</div></section>'
            f'<section id="levers" class="keysec"><div class="wrap"><h2>4. Each lever, on the best stack and on the bare baseline</h2>'
            f'<p>Gain against the baseline named in the second column, median [lowest, highest] over 8 cells (2 models, 2 systems, 2 workloads), positive is better. {tag("R4")} two seeds, tool durations fitted to the interactive class and used for both workloads.</p>'
            f'<h3>On the best software stack</h3>{lever_table("all")}<h3>On the bare baseline</h3>{lever_table("base")}</div></section>'
            f'<section id="assume"><div class="wrap"><h2>5. What is simulated and what is assumed</h2><p class="src">From the INV-09 write-up, {blob(M9MD)}.</p>{assume}</div></section>'
            f'<section id="routing" class="keysec"><div class="wrap"><h2>6. Routing: the rung that can verify each lever</h2>{routing}</div></section>'
            f'<section id="decision"><div class="wrap"><h2>7. Design decision 14, and what is not done</h2><div class="dlist">{decision_rows_for({14})}</div>{notdone}'
            f'<p class="src">Evidence files: {blob(T9)}, {blob(S9)}, {blob(M9MD)}, {blob(INV + "/inv09_tool_call_stats.md")}.</p></div></section>')
    PARTS.append(("tool calls page (authored parts)", h1 + h2 + h3 + fig + decomposition_table(list(BARS)) + lever_table("all") + lever_table("base")))
    return html


def memory_page():
    m = J(M8)
    h1, h2, h3 = memory_headlines()
    capacity36 = {"name": "capacity (INV-36)", "value": "the largest number of concurrent sessions at which 90% of model calls meet the latency target, found by a bracketing probe (a measured run on each side, tolerance 10%); tasks per second follow from Little\'s law; seed 1, with seeds 2 and 3 for the costs, sessions per chip, sensitivities and robustness (INV-38, INV-41, INV-44, INV-45)", "label": f"measured by simulation; a count near the threshold can change between seeds (largest seed-to-seed spread of the four-stack chip\'s cost ratio over three seeds {pc(memory_numbers()['s_cv'], 1, M36)}; INV-19 found up to {pc(0.28, 0, M36)} in other cells)"}
    assum = "".join(f'<tr><th scope="row">{escape(a["name"])}</th><td>{escape(re.sub(r"(\d) us\b", "\\1 \u00b5s", a["value"]))}</td><td>{escape(a["label"])}</td></tr>' for a in [capacity36 if q["name"] == "capacity estimate" else q for q in m["meta"]["assumptions"]])
    assum_t = ('<div class="tw" tabindex="0" role="region" aria-label="Assumptions of INV-08, scrolls sideways"><table><thead><tr><th scope="col">Input</th><th scope="col">Value</th><th scope="col">Label</th></tr></thead><tbody>'
               + assum + "</tbody></table></div>")
    area = [r for r in m["area_cost"] if r["node_nm"] == 7]
    at = table_html(["Placement", "SRAM per chip (GiB)", "Die at 7 nm (mm2)", "Relative cost", "$ per hour"],
                    [[r["placement"], calc(f'{r["sram_gib"]:g}', M8), calc(f'{r["die_mm2"]:.0f}', M8), calc(f'{r["relative_cost"]:.2f}', M8), calc(f'${r["usd_per_hour"]:.2f}', M8)] for r in area], "Area and cost proxy at 7 nm")
    run = m["meta"]["runs"]
    html = (f'<section id="what"><div class="wrap"><h2>1. What the question is</h2><p>Where should the weights and the KV cache live, how many chips does a model need, does a mixture-of-experts model change the answer, and is a chip built for this worth building against a GPU? '
            f'INV-08 answers with one generic accelerator family, one software stack, three models and two workloads, in the system simulator ({tag("R4")}); it covers design decisions 3, 4, 9, 10 and 12. '
            f'{calc(f"{run["stage1"] + run["stage2"] + run["stage4_and_5"] + run["stage3"]:,}", M8)} simulated runs sweep the placements and fix the ideal-pipeline bound and the chips per model; INV-36 then measures the design points with INV-19\'s bracketing capacity probe ({calc(f"{J(M36)["meta"]["new_runs_in_cache"]:,}", M36)} further runs at seed 1; INV-38, INV-41, INV-44 and INV-45 repeat the design points at two more seeds), and the costs, sessions per chip and robustness below are INV-36\'s. Nothing was measured on a chip or a GPU.</p></div></section>'
            f'<section id="findings"><div class="wrap"><h2>2. What it found</h2>{h1}{cost_chart().join(["<figure class=\"fig\"><figcaption><b>Cost per successful task against model size, per weight placement</b> (best configuration of each, mean of three seeds, log scale)</figcaption>", "</figure>"])}{h2}{h3}</div></section>'
            f'<section id="cells" class="keysec"><div class="wrap"><h2>3. The four-stack chip against the best GPU, per cell</h2>{memory_table()}'
            f'<p class="src">{tag("R4")} cost per successful task at the bracketed capacity (INV-36, {blob(M36)}); the SRAM column is the best placement that has on-chip SRAM, which may be a small cache over HBM. The ideal-pipeline column is INV-08\'s bound at its extrapolated capacity ({blob(M8)}).</p></div></section>'
            f'<section id="robust"><div class="wrap"><h2>4. How robust the four-stack lead is</h2><p>Each cell is the cheapest generic-chip configuration over the cheapest of H100 and B200 at the simulator\'s price rule (below 1 the generic chip design, a simulated option and not a product, is cheaper), with its placement. Every case re-prices the bracketed runs.</p>{robustness_table()}'
            f'<p class="src">The full set of {len({s["case"] for s in J(M36)["sensitivity"]})} cases is in {blob(M36)}.</p>'
            f'<h3>At INV-33\'s memory prices</h3><p>The four-stack chip against the best GPU per task, with the memory of every chip priced from INV-33\'s tables and the die from INV-29\'s cost model (H100 $3.00 and B200 $5.00 an hour unchanged); negative is cheaper.</p>{memory_prices_table()}</div></section>'
            f'<section id="assume" class="keysec"><div class="wrap"><h2>5. Assumptions</h2><p>Every input below is an assumption, an illustrative preset or a published figure, as its label says. The price rule is the weakest: it has no source.</p>{assum_t}<h3>Area and cost proxy (assumed rule)</h3>{at}</div></section>'
            f'<section id="decision"><div class="wrap"><h2>6. The decisions this answers</h2>{speed_note()}<div class="dlist">{decision_rows_for({3, 4, 9, 10, 12})}</div>'
            f'<p class="src">Evidence files: {blob(M36)}, {blob(INV + "/inv36_inv08_bracketed.md")}, {blob(M8)}, {blob(INV + "/inv08_memory_hierarchy.md")}.</p></div></section>')
    PARTS.append(("memory page (authored parts)", h1 + h2 + h3 + cost_chart() + memory_table() + robustness_table() + memory_prices_table() + assum_t + at))
    return html


def family_doc():
    d = yaml.safe_load(read("docs/levers.yaml"))
    return d["families"]


H1 = {"speed-vs-capacity": "Capacity-first (HBM) has the lower hardware cost per task; many chips (SRAM) are faster per user"}   # SITE-CLARITY: the page title states the conclusion


def pages(doc):
    out = {}
    fams = doc["families"]
    for i, f in enumerate(fams):
        other = fams[(i + 1) % len(fams)]
        prev = fams[(i - 1) % len(fams)]
        head = (f'<section class="hero lhero"><div class="wrap"><p class="kicker"><a href="/#architect">What an architect needs to know</a> · Design decision{"s" if len(f["decisions"]) > 1 else ""} {", ".join(str(x_) for x_ in f["decisions"])}</p>'
                f'<h1>{escape(H1.get(f["slug"], f["name"]))}</h1><p class="lead">{escape(f["short"])}</p>'
                f'<nav class="lnav" aria-label="Previous and next summary page"><a href="/levers/{prev["slug"]}">← {escape(prev["name"])}</a><a href="/levers/{other["slug"]}">{escape(other["name"])} →</a><a href="/#levers">All levers</a><a href="/#architect">The 14 decisions</a></nav></div></section>')
        import crossover
        body = tools_page() if f["slug"] == "tool-calls" else crossover.page() if f["slug"] == "speed-vs-capacity" else memory_page()
        out[f"levers/{f['slug']}.html"] = {"title": f'{f["name"]}: Inference Architecture Lab', "desc": f["short"], "body": head + body, "script": False}
    return out


def family_grid(doc):
    items = "".join(f'<li class="lcard full"><a href="/levers/{f["slug"]}"><b>{escape(f["name"])}</b></a><span class="lshort">{escape(f["short"])}</span>'
                    f'<span class="lmoves">Design decision{"s" if len(f["decisions"]) > 1 else ""}: {", ".join(str(x_) for x_ in f["decisions"])}</span></li>' for f in doc["families"])
    return f'<h3>Design-decision pages</h3><p>Three pages answer a design decision rather than one lever; each shows its evidence, assumptions and what is not done.</p><ul class="lgrid">{items}</ul>'


# ======================================================================================================================
# Method page subsections
# ======================================================================================================================
def method_parts():
    m = J(M8)
    s = J(S9)
    schema = J(DD)
    run = m["meta"]["runs"]
    cap = m["meta"]["capacity"]
    inv08 = (f'<h3>The memory hierarchy (INV-08)</h3>'
             f'<p><b>Device family.</b> One generic accelerator on a logic die with on-chip SRAM, and no DRAM, one HBM3e stack, four stacks or an LPDDR5X pool, in seven weight placements (all weights in SRAM over several chips, SRAM as a cache over DRAM, DRAM only). '
             f'It is illustrative: its energies come from INV-05 and its bandwidths from INV-02\'s rules. H100 and B200 run the same software stack as comparisons. {tag("R4")}</p>'
             f'<p><b>Price rule.</b> Each chip\'s price per hour follows from its die area and memory through a stated rule, scaled so an H100 is $3.00 per hour. The rule has no source: it is an assumption, and the result that depends on it most (the four-stack chip\'s lead) reverses when it changes.</p>'
             f'<p><b>Capacity.</b> The sweep ran each placement once at a fixed load of {calc(f"{cap["probe_rate"]:g}", M8)} sessions per second and scaled the concurrent sessions by the utilisation law (busy time under {pc(cap["busy_limit"])}, KV pool under {pc(cap["kv_limit"])}, at most {calc(f"{cap["scale_cap"]:g}", M8)}x); that estimate fixes the chips per model and the ideal-pipeline bound. '
             f'The costs, sessions per chip and robustness on the memory hierarchy page are INV-36\'s: the same design points with INV-19\'s bracketing probe, which finds the largest session count that meets the latency target with a measured run on each side (tolerance 10%; seed 1, with seeds 2 and 3 for the four-stack chip, H100, B200 and the best SRAM placement). {tag("R4")}</p>'
             f'<p><b>Limits.</b> The simulator does not overlap successive steps across pipeline stages, so every all-SRAM figure is a floor; the ideal-pipeline re-scoring is a bound, not a model. One seed per point. Weights are in BF16; the link is one illustrative preset and was not varied; one mixture-of-experts model with an assumed expert imbalance. '
             f'The design is a screen, not a factorial: {calc(f"{run["stage1"]:,}", M8)} configuration runs, then {calc(f"{run["stage2"]:,}", M8)} runs of the best of each placement across five loads, {calc(f"{run["stage4_and_5"]:,}", M8)} capacity probes and {calc(f"{run["stage3"]:,}", M8)} probes with tool waits changed. Write-ups: {blob(INV + "/inv08_memory_hierarchy.md")} and {blob(INV + "/inv36_inv08_bracketed.md")}; page: <a href="/levers/memory-hierarchy">memory hierarchy</a>.</p>')
    inv09 = (f'<h3>Tool calls (INV-09)</h3>'
             f'<p><b>Trace statistics method.</b> A script (<code>model/tool_call_stats.py</code>) reads the author\'s own agent sessions and writes aggregates only: tool calls per step, the character classes of each call (argument values, keys, punctuation, tool name), the new input tokens appended on resume, and the duration of each tool call by coarse category. '
             f'Tokens are estimated from characters with a least-squares fit ({calc(f"{s["method"]["rho_tokens_per_char"]:.3f}", S9)} tokens per character, {calc(f"{s["method"]["fixed_tokens_per_step"]:.0f}", S9)} fixed tokens per step, fitted on {calc(f"{s["method"]["rho_calibration_steps"]:,}", S9)} steps); character shares are exact. {tag("R1")} for the measurements, one author on one provider; the estimate is labelled wherever it is used.</p>'
             f'<p><b>Privacy.</b> Numbers only. No content, paths, tool names or arguments are kept in any file of this repository; the per-session extracts stay in a private directory outside any repository.</p>'
             f'<p><b>The screen.</b> The fitted statistics drive the system simulator ({tag("R4")}): each tool-call lever is opt-in, tool waits are modelled from the fitted per-category durations, and every lever is run alone and stacked on the best software stack, in 8 cells (2 models, 2 systems, 2 workloads) with 2 seeds, then moved across stated sensitivity points. '
             f'Gain is against the same cell\'s baseline and positive is better; robust means the sign holds in every cell and every point and every gain is over 0.5%. Write-up: {blob(M9MD)}; page: <a href="/levers/tool-calls">tool calls</a>.</p>')
    sch = (f'<h3>The design-decisions file</h3>'
           f'<p>The home page\'s list is rendered at build time from {blob(DD)} and from nothing else. It holds a schema name (<code>{escape(schema["schema"])}</code>), a definition of each confidence value (answered, partial, assumed, not started), and one row per decision with its id, the decision as a question, '
           f'what answers it, the rungs it has reached (an empty list when nothing has run), the current answer in plain text with each figure\'s method and rung, its sources, its confidence, the next step and the research questions beneath it. The counts above the list are counted from the rows, and the build fails if the page disagrees with the file.</p>')
    return {"methodinv08": inv08, "methodinv09": inv09, "methoddd": sch}


def parts(doc):
    for p in method_parts().values():
        PARTS.append(("method subsection", p))
    import crossover
    return {"architect": architect_section(), "toolssection": tools_section(), "memorysection": memory_section(), "crossoversection": crossover.section(), "familygrid": family_grid(doc)}


# ======================================================================================================================
# The number trace and the counts assertion
# ======================================================================================================================
def raw_numbers(files):
    out = set()
    for f in files:
        out |= {norm(t) for t in NUM.findall(read(f))}
    return out


def visible(h):
    h = re.sub(r"(?is)<(script|style|title)\b.*?</\1>", " ", h)
    h = re.sub(r"<[^>]+>", " ", h)
    return unescape(h)


def allow():
    out = {}
    for line in read("site/arch_allow.txt").splitlines():
        body, _, why = line.partition("#")
        for t in body.split():
            out[norm(t)] = why.strip()
        if body.strip() and not why.strip():
            raise SystemExit("arch_allow.txt: every entry needs a reason after '#'")
    return out


def trace_check(index_html):
    errs = []
    ok = raw_numbers(JSONS) | set(CALC) | set(allow())
    seen = set()
    for name, h in PARTS:
        for t in {norm(t) for t in NUM.findall(visible(h))}:
            if t not in ok:
                errs.append(f"{name}: number {t} traces to no figure in design_decisions.json, inv08_*.json, inv09_*.json, inv15_*.json, inv20_*.json or inv21_*.json (add it to site/arch_allow.txt with a reason if it is structural)")
            seen.add(t)
    for name, h, md in LIFTED:
        okmd = raw_numbers([md]) | ok
        for t in {norm(t) for t in NUM.findall(visible(h))}:
            if t not in okmd:
                errs.append(f"{name}: number {t} is not in {md}")
    # the confidence counts on the home page equal the JSON
    m = re.search(r'<p class="dsum" id="dsum"><b>(\d+) decisions: ([^<]*)\.</b>', index_html)
    want = counts()
    if not m:
        errs.append("home page: the confidence summary line is missing")
    else:
        got = {k: int(v) for v, k in re.findall(r"(\d+) (answered|partial|assumed|not started)", m.group(2))}
        if got != want or int(m.group(1)) != sum(want.values()):
            errs.append(f"home page: confidence counts {got} differ from design_decisions.json {want}")
    rows = re.findall(r'<details class="decision" id="d(\d+)"><summary>.*?<span class="st (met|part|not|pend)">([^<]*)</span>', index_html)
    inv = {v: k for k, v in CONF_CLS.items()}
    page_counts = Counter(inv[c] for _, c, _ in rows)
    if {k: page_counts.get(k, 0) for k in CONF} != want or len(rows) != sum(want.values()):
        errs.append(f"home page: the {len(rows)} decision badges give {dict(page_counts)}, design_decisions.json gives {want}")
    return errs
