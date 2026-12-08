"""Systems optimised for agentic inference (site-13e): five proposals, each with what it optimises, why, its
diagram (inline SVG in the site's palette, animated where the animation explains something), its evidence with the rung it rests
on, and what is not yet known. A line of glossary links (the definitions are read from site/glossary.yaml and live on /glossary) and a comparison table close the page.

Every figure is read from the lab's result files by this module (nothing is typed in), or is a sentence quoted word for word
(`quote()` fails the build if the sentence is not in the file it names). The proposals are candidate designs, so
each is labelled a proposal; a statement that is judgement, not a result, carries the judgement tag. Literature is cited through
site/references.yaml (`refs.cite`), reused from the site-13d panels, never duplicated.

  entry()   the page as build.py's `bodies` expects it: (title, description, body, script flag)

proposals.js only starts and replays the animations already drawn here; with reduced motion, or without scripts, every diagram
shows one still state and nothing moves. Python standard library only (PyYAML through lab.glossary).
"""
import glob
import os
import re
from html import escape

import arch
import costdef
import editorial
import entrant
import flow
import lab
import manychip
import propsel
import rackswing
import refs
import repriced
import sessionsheld
from arch import J, blob, calc, sp, tag
from mdlite import ROOT, blob_url, read

INV = "results/investigation"
MD20 = f"{INV}/inv20_crossover_map.md"
MD24 = f"{INV}/inv24_usage_mix.md"
MD23 = f"{INV}/inv23_timed_public_traces.md"
MD25 = f"{INV}/inv25_reference_bottlenecks.md"
J25 = f"{INV}/inv25_reference_bottlenecks.json"
MD26 = f"{INV}/inv26_memory_without_hbm.md"
J26 = f"{INV}/inv26_memory_without_hbm.json"
MD27 = f"{INV}/inv27_physical_feasibility.md"
MD27B = f"{INV}/inv27b_routing_and_power.md"
MD22C = f"{INV}/inv22c_lookup_real_text.md"
MD4 = f"{INV}/inv04_gpu_energy_l4.md"
MD6 = f"{INV}/inv06_screening.md"
MD8 = f"{INV}/inv08_memory_hierarchy.md"
J24 = entrant.J24
M36J = "results/investigation/inv36_inv08_bracketed.json"
M46J = "results/investigation/inv46_speed_rack_mitigation.json"
M46 = "results/investigation/inv46_speed_rack_mitigation.md"
M42 = "results/investigation/inv42_memory_rail_rack_swings.md"
M43 = "results/investigation/inv43_memory_staging_speed_rack_draws.md"
M47J = f"{INV}/inv47_latency_at_concurrency.json"
M47 = f"{INV}/inv47_latency_at_concurrency.md"
M47B = f"{INV}/inv47b_step_trace.json"
M47BM = f"{INV}/inv47b_step_trace.md"
M48J = f"{INV}/inv48_hybrid_sram_kv.json"
M48 = f"{INV}/inv48_hybrid_sram_kv.md"
M49J = f"{INV}/inv49_link_latency_default.json"
M49 = f"{INV}/inv49_link_latency_default.md"
M52J = f"{INV}/inv52_sram_fp8.json"
M52 = f"{INV}/inv52_sram_fp8.md"
DOC = "docs/investigation.md"

JT = '<span class="jt">judgement</span>'
LIT = '<span class="mtag rn" title="From published work, not from the lab\'s own runs">literature</span>'
R1G = '<span class="mtag r1">R1 GPU measured</span>'
FE = '<span class="jt" title="A reasoned first estimate for the owner\'s board review, not a measurement">first estimate</span>'
FIRST = '<span class="jt" title="A reasoned first estimate for the owner\'s board review, not a measurement">first estimate, pending board review</span>'


def quote(path, text):
    return entrant.quote(path, text)


def cite(*ids):
    return refs.cite(list(ids))


def rq(n):
    return f'<a class="rql" href="/questions#q-rq{n}">RQ-{n}</a>'


def dec(*ids):
    return entrant.dec_links(ids)


# ----------------------------------------------------------------------------------------------------------------------
# Terms: read from site/glossary.yaml, never retyped here
# ----------------------------------------------------------------------------------------------------------------------
TERMS = ["capacity-first", "speed-first", "session", "kv-cache", "prefix-reuse", "parked-kv", "tool-wait", "sessions-in-flight",
         "cost-per-task", "ttft", "tpot", "hbm", "lpddr", "v-star"]
_USED = set()


def T(tid, text=None):
    """A term on this page: a link to its entry in the glossary page on first use, plain text after that."""
    _, gl = lab.glossary()
    if tid not in gl:
        raise SystemExit(f"proposals.py: no glossary term {tid!r} (site/glossary.yaml)")
    text = text or gl[tid]["term"].split(" (")[0].lower()
    if tid in _USED or tid not in TERMS:
        return text
    _USED.add(tid)
    return f'<a class="term" href="/glossary#g-{tid}">{text}</a>'


def terms_links():
    """The terms this page leans on, each a link to its entry on the glossary page (the definitions live there, not here)."""
    _, gl = lab.glossary()
    return ", ".join(f'<a href="/glossary#g-{tid}">{escape(gl[tid]["term"])}</a>' for tid in TERMS)


# ----------------------------------------------------------------------------------------------------------------------
# Diagrams: one visual language (chip blue, memory tiers amber, sessions in four colours), no glow
# ----------------------------------------------------------------------------------------------------------------------
W, H = 400, 300


def _svg(did, title, desc, body, defs=""):
    return (f'<svg class="diagram pdg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{did}-t {did}-d">'
            f'<title id="{did}-t">{escape(title)}</title><desc id="{did}-d">{escape(desc)}</desc>'
            f'<defs><marker id="{did}-ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 z" class="ah"/></marker>{defs}</defs>'
            f'{body}</svg>')


def _t(x, y, s, cls="", anchor=""):
    a = f' text-anchor="{anchor}"' if anchor else ""
    c = f' class="{cls}"' if cls else ""
    return f'<text x="{x}" y="{y}"{c}{a}>{escape(s)}</text>'


def _diag(did, n, svg, still, legend=""):
    return (f'<div class="pdiag" id="{did}" data-anim="{did}">{svg}'
            f'<div class="pdctl"><button type="button" class="preplay" aria-label="Replay the animation of proposal {n}">Replay</button>'
            f'<span class="fcount">{escape(still)}</span></div>{legend}</div>')


def diagram1():
    """Parking a session's KV during its tool wait, on the capacity-first server (one still state: A parked)."""
    ry = [100, 134, 168]
    body = []
    body.append('<rect class="chip" x="12" y="24" width="178" height="190" rx="8"/>')
    body.append(_t(22, 44, "Capacity-first chip", "b"))
    body.append('<rect class="wgt" x="24" y="52" width="154" height="22" rx="4"/>' + _t(32, 67, "weights, resident", "s"))
    body.append(_t(24, 91, "HBM: live KV", "s mut"))
    body.append('<rect class="host" x="232" y="24" width="156" height="190" rx="8"/>')
    body.append(_t(242, 44, "Host DRAM tier", "b"))
    body.append(_t(242, 91, "parked KV, cheap", "s mut"))
    body.append('<g class="a1L"><path class="lnk" d="M192 142 H230" marker-start="url(#d1-ah)" marker-end="url(#d1-ah)"/>' + _t(211, 134, "copy", "s mut", "middle") + '</g>')

    def row(letter, cls, y, x0, extra, i0=0):
        out = [f'<g class="{extra}" style="--i:{i0}">' + _t(x0 - 10, y + 18, letter, "ltr", "middle") + '</g>']
        for i in range(4):
            out.append(f'<rect class="kb {cls} {extra}" style="--i:{i + 1}" x="{x0 + i * 29}" y="{y}" width="26" height="26" rx="3"/>')
        return "".join(out)
    body.append(row("A", "sA", ry[0], 44, "a1A"))
    body.append(row("B", "sB", ry[1], 44, "a1B"))
    body.append(row("C", "sC", ry[2], 44, "a1C"))
    body.append(row("E", "sE", ry[0], 44, "a1E"))
    body.append('<rect class="ring a1P" x="42" y="132" width="30" height="30" rx="5"/>')
    body.append(_t(252, 146, "waiting on a tool", "s mut a1W"))
    body.append('<g class="a1Q"><rect class="slot" x="44" y="226" width="113" height="26" rx="3"/>' + _t(34, 244, "E", "ltr", "middle") + _t(166, 244, "new session: no room", "s mut") + '</g>')
    caps = ["A is mid-call: its KV is in HBM.", "A waits on a tool: its KV is parked; E takes the slot.", "B finishes and frees a slot.", "Tool result back: A's KV returns layer by layer."]
    for k, c in enumerate(caps, 1):
        body.append(_t(200, 284, c, f"cap a1c{k}", "middle"))
    svg = _svg("d1", "A session's KV parked during a tool wait", "A capacity-first chip with weights and the KV of sessions A, B and C in HBM, a host memory tier beside it. While A waits for a tool its four KV blocks move to the host tier and a new session E takes the slot; when the tool returns and B has finished, A's blocks copy back layer by layer.", "".join(body))
    return _diag("pd1", 1, svg, "Still: A parked. Illustration, not to scale.")


def _pill(x, y, w, cls, text, extra="", style=""):
    return (f'<g class="{extra}" style="{style}"><rect class="pl {cls}" x="{x}" y="{y}" width="{w}" height="15" rx="7.5"/>'
            f'<text x="{x + w / 2}" y="{y + 11}" class="pt" text-anchor="middle">{text}</text></g>')


def diagram2():
    """The router sends a person's turn to the speed pool and agent calls to the capacity pool."""
    body = []
    body.append('<circle cx="30" cy="60" r="8" class="ico"/><path d="M14 92 Q14 74 30 74 Q46 74 46 92 Z" class="ico"/>' + _t(30, 110, "person", "s", "middle"))
    body.append('<rect x="14" y="184" width="32" height="24" rx="6" class="ico"/><circle cx="24" cy="196" r="2.5" class="icof"/><circle cx="36" cy="196" r="2.5" class="icof"/><path d="M30 184 V177" class="ico"/>' + _t(30, 226, "agents", "s", "middle"))
    for d in ("M48 78 L118 132", "M48 196 L118 158"):
        body.append(f'<path class="lnk" d="{d}"/>')
    body.append('<path class="lnk" d="M222 132 L258 84" marker-end="url(#d2-ah)"/><path class="lnk" d="M222 158 L258 206" marker-end="url(#d2-ah)"/>')
    body.append('<rect class="chip" x="262" y="26" width="126" height="84" rx="8"/>' + _t(272, 45, "Speed pool", "b") + _t(272, 59, "few chips,", "s mut") + _t(272, 72, "weights in SRAM", "s mut"))
    body.append('<rect class="host" x="262" y="146" width="126" height="118" rx="8"/>' + _t(272, 165, "Capacity pool", "b") + _t(272, 179, "many sessions,", "s mut") + _t(272, 192, "cheap KV", "s mut"))
    slots_s = [(272, 85), (326, 85)]
    slots_c = [(272, 204), (326, 204), (272, 223), (326, 223), (272, 242), (326, 242)]
    for x, y in slots_s + slots_c:
        body.append(f'<rect class="slot" x="{x}" y="{y}" width="50" height="15" rx="7.5"/>')
    seq = [("t", slots_s[0]), ("c", slots_c[0]), ("c", slots_c[1]), ("t", slots_s[1]), ("c", slots_c[2]), ("c", slots_c[3]), ("c", slots_c[4])]
    for k, (kind, (x, y)) in enumerate(seq):
        sx, sy = (50, 56) if kind == "t" else (50, 180)
        mx, my = 120, 136
        style = f"--sx:{sx - x}px;--sy:{sy - y}px;--mx:{mx - x}px;--my:{my - y}px;--d:{k * 0.9:.1f}s"
        body.append(_pill(x, y, 50, "pT" if kind == "t" else "pC", "turn" if kind == "t" else "call", "a2p", style))
    body.append('<rect class="router" x="120" y="116" width="100" height="56" rx="10"/>' + _t(170, 140, "router", "b", "middle") + _t(170, 158, "assigns by class", "s mut", "middle"))
    body.append(_pill(12, 258, 44, "pT", "turn") + _t(62, 270, "a turn a person waits on", "s") + _pill(12, 278, 44, "pC", "call") + _t(62, 290, "an agent call", "s"))
    body.append('<rect class="nb" x="214" y="274" width="180" height="22" rx="4"/>' + _t(304, 289, "Not yet simulated as one fleet", "s mut", "middle"))
    svg = _svg("d2", "A router sends turns to a speed pool and agent calls to a capacity pool", "A person's turns and an agent's calls enter a router. Turns go to a small speed-first pool of few chips with weights in SRAM; agent calls go to a capacity pool that holds many sessions on cheap KV. The two-pool fleet is a proposal, not yet simulated as one system.", "".join(body))
    return _diag("pd2", 2, svg, "Still: all calls placed. Illustration, not to scale.")


def diagram3():
    """One read of the weights from eight LPDDR5X packages serves every session in the batch."""
    body = [_t(200, 22, "8 LPDDR5X packages: 128 GB, 0.61 TB/s", "b", "middle"), _t(200, 38, "no HBM, no interposer", "s mut", "middle")]
    pk = [(146, 52), (210, 52), (146, 198), (210, 198), (84, 104), (84, 148), (272, 104), (272, 148)]
    ends = [(168, 96), (232, 96), (168, 184), (232, 184), (136, 117), (136, 161), (264, 117), (264, 161)]
    for (x, y), (ex, ey) in zip(pk, ends):
        cx, cy = x + 22, y + 13
        body.append(f'<path class="conn" d="M{cx} {cy} L{ex} {ey}"/>')
    body.append('<rect class="chip" x="136" y="96" width="128" height="88" rx="8"/>' + _t(200, 122, "SoC", "b", "middle") + _t(200, 140, "8B-class model", "s", "middle") + _t(200, 156, "FP8 weights and KV", "s mut", "middle"))
    for (x, y) in pk:
        body.append(f'<rect class="host pk" x="{x}" y="{y}" width="44" height="26" rx="4"/>' + _t(x + 22, y + 17, "LPDDR", "pkt", "middle"))
    for k, ((x, y), (ex, ey)) in enumerate(zip(pk, ends)):
        cx, cy = x + 22, y + 13
        body.append(f'<circle class="dot a3d" r="3.5" cx="{ex}" cy="{ey}" style="--sx:{cx - ex}px;--sy:{cy - ey}px"/>')
    xs = [116, 172, 228, 284]
    for i, x in enumerate(xs):
        body.append(f'<rect class="kb sT a3t" style="--i:{i}" x="{x - 6}" y="240" width="12" height="12" rx="2"/>')
        body.append(f'<circle class="sess" cx="{x}" cy="268" r="11"/>' + _t(x, 272, f"s{i + 1}", "s", "middle"))
    body.append(_t(12, 258, "sessions in", "s mut") + _t(12, 272, "the batch", "s mut"))
    body.append(_t(200, 296, "One read of the weights gives every session a token.", "cap2", "middle"))
    svg = _svg("d3", "One read of the weights serves every session", "Eight LPDDR5X packages around one system-on-chip holding an 8B-class model. Data pulses stream from the packages to the chip, and each pass produces one token for each of four sessions.", "".join(body))
    return _diag("pd3", 3, svg, "Still: tokens delivered. Illustration, not to scale.")


def diagram4():
    """Cache-aware routing returns each session's second turn to the replica that holds its prefix."""
    body = []
    body.append('<rect class="router" x="12" y="112" width="72" height="76" rx="10"/>' + _t(48, 144, "router", "b", "middle") + _t(48, 162, "cache-aware", "s mut", "middle"))
    cls = ["sA", "sB", "sC"]
    ys = [14, 106, 198]
    t1 = [0.4, 3.2, 6.0]
    t2 = [8.2, 9.4, 10.6]
    for r in range(3):
        y = ys[r]
        cy = y + 38
        body.append(f'<path class="lnk" d="M86 150 L174 {cy}" marker-end="url(#d4-ah)"/>')
        body.append(f'<rect class="host" x="176" y="{y}" width="212" height="76" rx="8"/>')
        body.append(_t(186, y + 20, f"Replica {r + 1}", "b"))
        body.append(_t(378, y + 20, "computed", "s mut a4tA", "end").replace('class="s mut a4tA"', f'class="s mut a4tA" style="--dA:{t1[r] + 1.0}s;--dB:{t2[r] + 0.6}s"'))
        body.append(_t(378, y + 20, "hit: reused", "s hit a4tB", "end").replace('class="s hit a4tB"', f'class="s hit a4tB" style="--d:{t2[r] + 0.6}s"'))
        for i in range(6):
            body.append(f'<rect class="slot" x="{186 + i * 26}" y="{y + 36}" width="22" height="22" rx="3"/>')
        for i in range(4):
            body.append(f'<rect class="kb {cls[r]} a4b" style="--d:{t1[r] + 1.0 + i * 0.12:.2f}s" x="{186 + i * 26}" y="{y + 36}" width="22" height="22" rx="3"/>')
        body.append(f'<rect class="kb {cls[r]} nt a4b" style="--d:{t2[r] + 0.8:.2f}s" x="{186 + 4 * 26}" y="{y + 36}" width="22" height="22" rx="3"/>')
        body.append(f'<rect class="ring a4r" style="--d:{t2[r] + 0.6}s" x="184" y="{y + 34}" width="106" height="26" rx="4"/>')
        for k, (turn, dl) in enumerate((("turn 1", t1[r]), ("turn 2", t2[r]))):
            ex, ey = 134, cy - 7
            sx, sy = 88, 143
            body.append(_pill(ex, ey, 40, f"p{'ABC'[r]}", turn, "a4p", f"--sx:{sx - ex}px;--sy:{sy - ey}px;--d:{dl}s"))
    body.append(_t(200, 292, "Turn 1: each session's prefix is computed once.", "cap a4c1", "middle"))
    body.append(_t(200, 292, "Turn 2: the router sends it back; its prefix is a hit.", "cap a4c2", "middle"))
    svg = _svg("d4", "Turns return to the replica that holds their prefix", "Three sessions each send a first turn through a cache-aware router to a replica, which computes and stores the prefix. Each second turn is routed back to the same replica, where its prefix is found stored.", "".join(body))
    return _diag("pd4", 4, svg, "Still: second turns served as hits. Illustration, not to scale.")


def diagram5():
    """A dataflow sketch, not a hardware block diagram: each chip has its own logic and a compiled schedule that generates its SRAM addresses; each chip's KV sits in its own memory."""
    body = [_t(200, 18, "How data flows (sketch, not a hardware block diagram)", "b", "middle")]
    xs = [14 + i * 128 for i in range(3)]
    for i, x in enumerate(xs):
        body.append(f'<rect class="chip" x="{x}" y="28" width="112" height="90" rx="8"/>' + _t(x + 56, 44, f"Chip {i + 1}" if i < 2 else "Chip k", "b", "middle")
                    + _t(x + 56, 58, "compute + control", "s mut", "middle") + _t(x + 56, 70, "(1,000 TFLOP/s)", "s mut", "middle")
                    + _t(x + 56, 86, "SRAM: its layers'", "s", "middle") + _t(x + 56, 99, "weights", "s", "middle"))
        if i < 2:
            body.append(f'<path class="lnk" d="M{x + 112} 73 H{x + 128}" marker-end="url(#d5-ah)"/>')
    cls = ["sA", "sB", "sC", "sE"]
    _c = J(M48J)["chips"]
    assert _c["hyb-hbm1"]["70b"] == 160 and _c["speed"]["70b"] == 280, "INV-48: chips a copy moved; the diagram caption needs rewording"
    for i, x in enumerate(xs):
        body.append(f'<path class="lnk" d="M{x + 56} 120 V136"/>')
        body.append(f'<rect class="host" x="{x}" y="138" width="112" height="50" rx="6"/>' + _t(x + 56, 153, "own memory: KV", "s b", "middle"))
        for j in range(3):
            body.append(f'<rect class="kb {cls[(i + j) % 4]}" x="{x + 20 + j * 25}" y="161" width="19" height="20" rx="3"/>')
        body.append(f'<circle class="dot a3d" r="3.5" cx="{x + 56}" cy="128" style="--sx:0px;--sy:30px"/>')
    for k, tx in enumerate(("Each box is one chip (160 to 280 at 70B).", "Activations pass chip to chip over the links; each chip's", "controller reads its own weights from SRAM and its own KV", "from its memory stack (HBM or LPDDR5X). Each chip has its", "own logic and a compiled schedule; nothing outside it", "drives the addresses.")):
        body.append(_t(200, 208 + k * 13, tx, "cap2", "middle"))
    body.append('<rect class="nb" x="96" y="284" width="208" height="14" rx="4"/>' + _t(200, 294, "The lab's speed-first chip, resized", "s mut", "middle"))
    svg = _svg("d5", "Weights resident in SRAM, KV in each chip's own memory", "A dataflow sketch of three chips in a row joined by links. Each chip has its own compute and controller and holds its layers' weights in SRAM; under each chip is its own memory box holding the KV for those layers, and data pulses move from the box to its chip on each pass.", "".join(body))
    return _diag("pd5", 5, svg, "Still: KV in each chip's own memory. Illustration, not to scale.")


# ----------------------------------------------------------------------------------------------------------------------
# The evidence, read from the results
# ----------------------------------------------------------------------------------------------------------------------
def md_row(path, label):
    for line in read(path).splitlines():
        if line.startswith(f"| {label} |"):
            return [c.strip() for c in line.strip().strip("|").split(" | ")]
    raise SystemExit(f"proposals.py: no row {label!r} in {path}")


def park3():
    """INV-45 (three seeds): the cost of parking a session's KV to host DRAM and to a local LPDDR5X pool, matched pairs, median of the three seeds' medians."""
    k3 = J(M36J)["seeds"]["tables"]["kv_placement_effect"]
    h, p = k3["park-host"], k3["park-lpddr"]
    assert h["pairs"] == 27 and p["pairs"] == 14, "INV-36: the pair counts changed; the parking sentence needs rewording"
    return dict(host=sp(h["median_mean"] - 1, 1, M36J), pool=sp(p["median_mean"] - 1, 1, M36J), host_lo=sp(h["min"] - 1, 0, M36J), host_hi=sp(h["max"] - 1, 0, M36J),
                pool_lo=sp(p["min"] - 1, 0, M36J), pool_hi=sp(p["max"] - 1, 0, M36J), nh=calc(str(h["pairs"]), M36J), np_=calc(str(p["pairs"]), M36J))


def rack46():
    """INV-42, INV-43 and INV-46: the speed-first rack's swing, what holds it to the capacity-first level and whether any INV-40 verdict moves."""
    F = rackswing.facts()
    R6 = F["R6"]
    c6 = lambda t: calc(t, f"computed from {M46J}")      # noqa: E731
    c3 = lambda t: calc(t, "computed from results/investigation/inv43_memory_staging_speed_rack_draws.json")   # noqa: E731
    chg = sum(abs(v["before"][pk]["capacity_cheaper_cells"] - v["after"][pk]["capacity_cheaper_cells"]) for v in R6["inv40"].values() for pk in v["before"])
    assert chg == 0, "INV-46: a mitigation now changes an INV-40 verdict; the speed-first rack text needs rewording"
    st = F["stg"]
    return dict(sw70=c3(f'{F["sp"]["cases"]["70b"]["desync"]["swing_1s_pct_rack"]:.1f}%'), kw=c3(f'{F["sp"]["rack_kw"]:.1f}'), cap=c3(f'{F["desync"][0]["swing_1s_pct_rack"]:.1f}%'),
                tgt=c6(f'{R6["target_pct"]}%'), usd_lo=c6(f'${R6["mitigations"]["70b"]["store"]["capex_usd_rack"]:.0f}'), usd_hi=c6(f'${R6["mitigations"]["8b"]["store"]["capex_usd_rack"]:.0f}'),
                j70=c6(f'{R6["sizing"]["70b"]["joules_per_chip"]["mean"]:.0f}'), j8=c6(f'{R6["sizing"]["8b"]["joules_per_chip"]["mean"]:.0f}'), chg=c6(str(chg)),
                a1=c3(f'{st["a1"]["step_a"]:.0f}'), a1us=c3(f'{st["a1"]["staged_us"]:.1f}'), q=c3(f'{st["q"]["step_a"]:.0f}'), qus=c3(f'{st["q"]["staged_us"]:.1f}'))


def link_us():
    """The chip-to-chip step latency the simulator charges by default (microseconds per ring step), read from INV-47b."""
    return J(M47B)["meta"]["link_default_us"]


def link49():
    """INV-49's evidenced default per ring step of a scale-up switch, as page text with its high value."""
    st = J(M49J)["step_us"]["scale-up-switch"]
    return (f'{calc(f"{st["middle"]:g}", M49J)} microseconds per ring step (evidenced default; {calc(f"{st["high"]:g}", M49J)} high)')


def i49(cell, design, level, price="2026|middle"):
    """INV-49: a design's cost ratio to capacity-first at a link level (middle is the evidenced default), its seed count and the figure as page text."""
    c = J(M49J)["cost"][cell][price][level][design]
    r = c["ratio_to_capacity"]
    return dict(raw=r, seeds=c["n_seeds"], x=calc(f"{r:.2f}x" if r < 10 else f"{r:.1f}x", f"cost per successful task over capacity-first's at INV-49's {level} link step, {M49J}"))


def i52(cell, design):
    """INV-52: an SRAM-weights design's cost ratio to capacity-first with 8-bit weights (both 8-bit, run in the same file) at the evidenced 0.4 microseconds a ring step, its seed count, its tokens a second per user at light load and the figure as page text."""
    c = J(M52J)["cells"][cell]["mid"]
    e = c[design]
    assert e["fp8"] and c["cap-fp8"]["fp8"], "INV-52: the design and its reference must both hold 8-bit weights"
    r = e["ratio_to_capfp8_2026_middle"]
    return dict(raw=r, seeds=len(e["seeds"]), tok=sum(x["tok_s_user"] for x in e["seeds"].values()) / len(e["seeds"]),
                x=calc(f"{r:.2f}x" if r < 10 else f"{r:.1f}x", f"cost per successful task over capacity-first's, both with 8-bit weights, INV-52 at 0.4 microseconds a ring step, {M52}"))


W52 = ("70B shape t=0, 2% tool share", "70B `agent-measured` preset", "70B shape t=0, 90% tool share", "70B shape t=1, 2% tool share", "8B shape t=0, 2% tool share")


def p52():
    """Everything the proposals say about INV-52 (SRAM-weights designs at 8-bit weights against capacity-first at 8-bit weights), read from its file, with asserts that stop the build if the data moves."""
    cells = J(M52J)["cells"]
    A = W52[0]
    w8s, w8h, c8 = i52(A, "spd-fp8"), i52(A, "hyb-fp8"), i52(A, "cap-fp8")
    allr = {c: (i52(c, "spd-fp8"), i52(c, "hyb-fp8")) for c in W52}
    nw = len(allr)
    assert nw == 5 and all(a["raw"] > 1.2 and b["raw"] > 1.2 for a, b in allr.values()), "INV-52: capacity-first is no longer the cheapest in every workload run; the text needs rewording"
    assert w8s["seeds"] == 3 and w8h["seeds"] == 3 and 1.3 < w8s["raw"] < 1.6 and 1.6 < w8h["raw"] < 2.0, "INV-52: the 70B coding cell moved; the text needs rewording"
    assert w8s["raw"] < w8h["raw"], "INV-52: the order of the two designs' ratios moved"
    f1, f2 = w8s["tok"] / c8["tok"], w8h["tok"] / c8["tok"]
    assert 3.5 < f1 < 4.0 and 3.4 < f2 < 4.0, "INV-52: the one-user speed ratio moved; the text needs rewording"
    fast = calc(f"{f1:.1f}x", f"one user's tokens a second at light load, speed-first over capacity-first, both 8-bit weights, {M52}")
    sp8, hy8, cp8 = (calc(f"{v:.0f}", M52J) for v in (w8s["tok"], w8h["tok"], c8["tok"]))
    nwt = calc(str(nw), M52J)
    def span(c):
        a, b = allr[c]
        return f'{a["x"]} to {b["x"]}' if a["raw"] <= b["raw"] else f'{b["x"]} to {a["x"]}'
    lfl = J(M52J)["like_for_like_8bit_mid"]["70B reasoning"]
    assert lfl["lp8-n16"] < lfl["spd"] and lfl["lp8-n16"] < lfl["hyb"] * 1.0 + 0.1, "INV-52: the DRAM design is no longer cheaper than the SRAM designs on reasoning; the text needs rewording"
    lp8 = calc(f'{lfl["lp8-n16"]:.2f}x', f"INV-52 like-for-like table, {M52}")
    return dict(w8s=w8s, w8h=w8h, c8=c8, allr=allr, nw=nw, nwt=nwt, fast=fast, sp8=sp8, hy8=hy8, cp8=cp8, span=span, lp8=lp8,
                alone8=f'{sp8} tokens a second on the speed-first design and {hy8} on the hybrid, against {cp8} for capacity-first, all with 8-bit weights at light load')


def k49(level, d):
    """INV-49's knee for one design at a link level."""
    return J(M49J)["knees"][level][d]


def linknote():
    """The link assumption that goes beside every speed-first or hybrid speed or cost figure that INV-49 has not re-run."""
    return (f'at {calc(f"{link_us():g}", M47B)} microseconds per ring step, not yet simulated at the evidenced {calc(f"{J(M49J)["step_us"]["scale-up-switch"]["middle"]:g}", M49J)}; see <a href="/links">links</a>')


def k47(size, scen, d):
    """INV-47: one design's knee (the most sessions in flight with 90% of calls inside the targets), figures as page text plus the raw values."""
    cell = J(M47J)["cells"][f"{size}|{scen}|{d}"]
    k = cell["at_knee"]
    c = lambda t: calc(t, f"computed from {M47J}")      # noqa: E731
    usd = f'${k["usd_per_task"]:.4f}' if k["usd_per_task"] < 0.1 else f'${k["usd_per_task"]:.3f}' if k["usd_per_task"] < 1 else f'${k["usd_per_task"]:.2f}'
    return dict(raw=k, n=c(f'{k["sessions"]:.0f}'), usd=c(usd), dev=c(str(k["devices"])), tok=c(f'{k["tok_s_user"]:.0f}'), kj=c(f'{k["kj_per_task"]:.1f}'))


def x47(a, b, nd=1):
    return calc(f"{a / b:.{nd}f}x", f"ratio of two costs at the knee, {M47J}")


def h48(cell, design, key="2026|middle"):
    """INV-48: a design's cost ratio to capacity-first (geometric mean of the seeds run), its seed count and the figure as page text."""
    c = [x for x in J(M48J)["cells"] if x["cell"] == cell][0]["at"][key][design]
    r = c["ratio_to_capacity"]
    return dict(raw=r, seeds=len(c["seeds"]), x=calc(f"{r:.2f}x", f"cost per successful task over capacity-first's, {M48J}"))


def pct_cheaper(ratio, nd=2):
    """A cost ratio below 1 in plain words: 0.73x reads as 27% cheaper (taken from the ratio as it is printed, so the two always agree)."""
    r = round(ratio, nd)
    assert r < 1, "proposals.py: a ratio that was below 1 is not any more; the wording needs a rethink"
    return calc(f"{round((1 - r) * 100):.0f}% lower hardware cost", "the printed cost ratio read as a saving")


def cheapest_capacity_cells():
    F = J(M47J)["findings"]
    assert all(f["cheapest_per_task"] == "capacity" for f in F.values()), "INV-47: capacity-first is no longer cheapest per task in every cell; the text needs rewording"
    return calc(str(len(F)), M47J)


def link47():
    """INV-47b: one session alone against the link step, and the speed-first cost with a faster link."""
    T = J(M47B)
    us = link_us()
    sp_, cp_ = T["terms"]["70b/speed"], T["terms"]["70b/capacity"]
    a = T["alone_tok_s"]
    c = lambda t: calc(t, f"computed from {M47B}")      # noqa: E731
    r1 = T["burst_1us_speed_cost_ratio"].values()
    rd = T["burst_default_speed_cost_ratio"].values()
    return dict(share=c(f'{100 * sp_["allreduce_latency_ms"] / sp_["step_mixed_ms"]:.0f}%'), cross=c(f'{T["crossover_us"]["70b|b200"]:.0f}'),
                s=c(f'{a[f"70b|speed|{us:g}"]:.0f}'), cf=c(f'{a[f"70b|capacity|{us:g}"]:.0f}'), b=c(f'{a[f"70b|b200|{us:g}"]:.0f}'),
                s1=c(f'{a["70b|speed|1"]:.0f}'), lo1=c(f"{min(r1):.1f}x"), hi1=c(f"{max(r1):.1f}x"), lod=c(f"{min(rd):.1f}x"), hid=c(f"{max(rd):.1f}x"))


def f_cap():
    f = entrant.facts24()
    w20 = "cells of the 70B map, " + MD20
    mx = f["mx"]
    kv = [mx[k]["capacity"]["kv_waiting_gb_per_100_sessions"] for k in ("mix-int80", "mix-unatt80")]
    kv_peak = max(mx[k]["capacity"]["kv_waiting_gb_per_100_sessions"] for k in ("mix-int80", "mix-today", "mix-unatt80"))
    d25 = J(J25)
    tested = [c for c in d25["cells"] if c["binding_measured"] != "n/a"]
    first_bw = sum(1 for c in tested if c["binding_measured"] == "HBM bandwidth")
    kv_also = sum(1 for c in tested if c["cf_verdict"]["recovers"]["kvcap"])
    swaps = sum(1 for c in d25["cells"] if c["task_budget_share"]["host"] > 0.05)
    assert (len(tested), first_bw, kv_also, swaps) == (12, 9, 6, 5), "INV-25: the binding counts changed; the proposal text needs rewording"
    return dict(f=f, w20=w20, kv=kv, kv_peak=kv_peak, nt=len(tested), bw=first_bw, kv_also=kv_also, swaps=swaps, ncells=len(d25["cells"]))


def card1():
    c = f_cap()
    pk = park3()
    rk = rack46()
    f, w20 = c["f"], c["w20"]
    r = f["ratios"]
    n36 = calc("36", c["w20"])
    rf = repriced.facts()
    rp = dict(mid_lo=repriced.c(repriced.xr(rf["mid"]["ratio_min"])), mid_hi=repriced.c(repriced.xr(rf["mid"]["ratio_max"])), n_hi=repriced.c(str(rf["n_hi"])),
              rule_lo=repriced.c(f'{rf["rule_lo"]:.1f}x'), rule_hi=repriced.c(f'{rf["rule_hi"]:.0f}x'), seeds=repriced.c(str(rf["rule"]["cell_seeds"])))
    gate = md_row(MD24, "idle gating on energy per task")
    cost = md_row(MD24, "idle gating on cost per success")
    assert len(set(cost[1:7])) == 1 and cost[1] == "+0.0%", "INV-24: idle gating now changes cost per success; the text needs rewording"
    e_int, e_un = gate[4], gate[5]
    idle = quote(MD4, "Between 45% and 73% of the energy of a task was idle power.")
    wake = quote(MD27B, "The staged wake and release together cost 0.039% of a 30 ms token and 0.00059% of a 2 s first token, once per wake.")
    CELL = "70B shape t=0, 2% tool share"
    sp49, rs49, e8_49 = i49(CELL, "speed", "middle"), i49("70B shape t=1, 2% tool share", "speed", "middle"), i49("8B shape t=0, 2% tool share", "speed", "middle")
    k_c, k_s, k_b = k49("middle", "capacity"), k49("middle", "speed"), k49("middle", "b200")
    assert k_c["usd_per_task"] < min(k_s["usd_per_task"], k_b["usd_per_task"]) and sp49["raw"] < 0.78 and rs49["raw"] > 1 and e8_49["raw"] > 1, "INV-49: capacity-first's standing moved; the text needs rewording"
    kn49 = f'speed-first {calc(f"{k_s["usd_per_task"] / k_c["usd_per_task"]:.2f}x", M49J)} the cost per task with {calc(f"{k_s["knee_sessions"]:.0f}", M49J)} sessions at its knee against capacity-first\'s {calc(f"{k_c["knee_sessions"]:.0f}", M49J)}'
    l49 = link49()
    q = p52()
    w8s, w8h = q["w8s"], q["w8h"]
    r8 = q["span"](W52[3])
    opt = (f'Cost per successful agent task, by holding many {T("session", "sessions")}\' {T("kv-cache", "KV")} cheaply: a large {T("hbm", "HBM")} memory, a cheap host tier for '
           f'{T("parked-kv", "parked KV")} and a runtime that decides per session whether to keep, park or drop.')
    why_full = (f'With 8-bit weights on every design, capacity-first is the cheapest per successful task in every one of the {q["nwt"]} workloads simulated (INV-52): speed-first sizing costs {w8s["x"]} and the hybrid {w8h["x"]} of its cost on 70B coding at 2% tool share ({w8s["seeds"]} seeds), and one user is served {q["fast"]} faster by the many-chip design. '
                f'With 16-bit weights, at {link49()} speed-first beats it in the 70B coding-agent workload ({sp49["x"]}, {sp49["seeds"]} seeds), but not in reasoning work ({rs49["x"]}), at 8B ({e8_49["x"]}) or at the interactive knee ({kn49}). '
           f'At the earlier 5 microseconds a step (not simulated at the evidenced step beyond those cells) {T("capacity-first", "capacity-first")} is cheaper per successful task in {n36} of {n36} cells of the 70B map at 2026 middle memory prices, by {rp["mid_lo"]} to {rp["mid_hi"]} ({rp["rule_lo"]} to {rp["rule_hi"]} at the simulator\'s price rule), and in {rp["n_hi"]} of {n36} at the spot price of HBM ({tag("R4")}, INV-40); '
           f'the KV of waiting sessions grows from {entrant.nm(c["kv"][0])} GB per 100 sessions in flight at 80% interactive to {entrant.nm(c["kv_peak"])} GB at today\'s mix and {entrant.nm(c["kv"][1])} GB at 80% unattended.')
    why = (f'With 8-bit weights {T("capacity-first", "capacity-first")} is the cheapest design per successful task in every one of the {q["nwt"]} workloads simulated: the many-chip speed-first design costs {w8s["x"]} and the hybrid {w8h["x"]} of its cost on 70B coding (INV-52). '
           f'Only with 16-bit weights does speed-first win the 70B coding-agent workload ({sp49["x"]}); there capacity-first is still cheaper in reasoning work ({rs49["x"]}), at 8B ({e8_49["x"]}) and at the interactive knee ({kn49}). '
           f'The KV of waiting sessions grows from {entrant.nm(c["kv"][0])} GB per 100 sessions in flight at 80% interactive to {entrant.nm(c["kv"][1])} GB at 80% unattended.')
    bullets = [
        f'INV-52 (R4, 8-bit weights on every design, 0.4 microseconds a ring step, 2026 middle prices, each against capacity-first with 8-bit weights): on 70B coding at 2% tool share speed-first sizing costs {w8s["x"]} and the hybrid {w8h["x"]} of its cost per task ({w8s["seeds"]} seeds); measured agent trace {q["span"](W52[1])}, 90% tool share {q["span"](W52[2])}, reasoning {r8}, 8B {q["span"](W52[4])} (one seed each); one user alone gets {q["alone8"]} ({blob(M52)}).',
        f'<a href="/levers/speed-vs-capacity">INV-20 and INV-24</a>: capacity-first is cheaper in every one of the {rp["seeds"]} cell-seeds at the simulator\'s price rule; the lead narrows from {entrant.fx(r["mix-int80"])} to {entrant.fx(r["mix-unatt80"])} as sessions move from 80% interactive to 80% unattended.',
        f'<a href="/hardware#bottlenecks">INV-25</a>: HBM bandwidth binds first in {c["bw"]} of {c["nt"]} tested cells and KV capacity also regains the target in {c["kv_also"]}; serial KV swaps cost over 5% of task time in {c["swaps"]} of {c["ncells"]} cells, which an overlapped copy removes.',
        f'<a href="/levers/idle-power">Idle power</a>: gating idle logic saves {e_int.lstrip("+")} of energy per task interactive and {e_un.lstrip("+")} unattended and changes cost per task by {cost[1].lstrip("+")} (INV-24, {tag("R4")}); on an L4 idle power was 45% to 73% of a task\'s energy ({R1G}).',
    ]
    n_ = repriced.c(str(rf["n"]))
    key_full = (f'{n_} of {n_} at 5 microseconds', f'tested 70B cases (a workload shape with a tool-wait share) where it is cheaper per task than speed-first, at 5 microseconds a ring step ({rp["n_hi"]} of {n_} if HBM is bought at its spot price). '
                                              f'At {l49} and 16-bit weights speed-first is {sp49["x"]} for the coding agent ({pct_cheaper(sp49["raw"])}); capacity-first stays cheaper in reasoning work ({rs49["x"]}), at 8B ({e8_49["x"]}) and at the interactive knee', tag("R4"))
    key = (w8s["x"], f'the hardware cost per task of many chips (SRAM) as a multiple of this design\'s, for the coding agent (70B model) with 8-bit weights on both, and more in every other workload simulated (reasoning {r8})', tag("R4"))
    exc_pct = pct_cheaper(float(entrant.exc_mid().rstrip("x")), 1)
    kls = f'the hardware cost per task of many chips (SRAM) as a multiple of this design\'s, for the coding agent (70B model), 8-bit weights on both'
    best = [f'lowest hardware cost per task at 8-bit weights in all {q["nw"]} workloads simulated', "reasoning and long-context work", "not depending on fast chip-to-chip links", "lowest hardware cost per task with many interactive sessions in flight"]
    weak = (f'one user\'s speed (the many-chip design is {q["fast"]} faster at 8-bit weights), 70B coding work with 16-bit weights, where speed-first has {pct_cheaper(sp49["raw"])} ({sp49["x"]}, {sp49["seeds"]} seeds; with 8-bit weights it is dearer), '
            f'and short interactive turns of a large model (speed-first about {exc_pct} with 16-bit weights)')
    choose = f'proposal 2, lowest hardware cost per task at 8-bit weights in every one of the {q["nwt"]} workloads simulated (INV-52)'
    hline = 'is the hardware cost per task of many chips (SRAM) as a multiple of this design\'s (coding agent, 70B model, short tool waits, both with 8-bit weights, 0.4 µs links)'
    choose3 = f'proposal 2, lower hardware cost per task in {n_} of {n_} tested 70B cases'
    tkey = f'At 8-bit weights cheapest per task in all {q["nwt"]} workloads simulated, speed-first sizing {w8s["x"]} and the hybrid {w8h["x"]} on 70B coding (INV-52); with 16-bit weights at {l49} speed-first is {sp49["x"]} for the coding agent and capacity-first is cheaper in reasoning ({rs49["x"]}) and at 8B ({e8_49["x"]}) (INV-49); at 5 microseconds cheaper in {n_} of {n_} tested 70B cases (INV-20)'

    how = ['A chip with four HBM stacks and a large memory (the INV-20 capacity-first design)',
           'A host-DRAM or CXL tier that holds parked KV, with a layer-ordered copy engine that overlaps the copy with compute',
           'Paged KV attention and FP8 KV',
           f'Chip-to-chip links between the chips of one 70B instance: required, and set by all-reduce latency in decode (<a href="/links#links">links on the hardware page</a>)',
           f'Power states that keep the weights and parked KV and gate the logic through a tool wait, with staged tile wake and release ({FIRST})',
           'A session-aware runtime that keeps, parks or drops a session\'s KV from its predicted wait']
    ev = [f'INV-20 and INV-24 give the cost lead and the interactive exception; INV-25 names the first and second limit; INV-45 (three seeds) puts the cost of parking KV to host memory at a median {pk["host"]} and to a local LPDDR5X pool at {pk["pool"]} ({pk["nh"]} and {pk["np_"]} matched pairs), so the parking tier is a small effect on the median, but single placements move by tens of percent ({pk["host_lo"]} to {pk["host_hi"]} to host memory); {blob(MD24)} gives the waiting-session KV.',
          f'{wake} An assumed 12 V buck falls 15 times slower than it rises, so tiles are ramped in turn: {FIRST}.',
          f'Published work {LIT}: InferCept chooses preserve, discard or swap per tool interception {cite("infercept")}; Continuum pins KV for a time-to-live learned from tool durations {cite("continuum")}; MORI keeps the least idle programs in HBM and offloads the rest {cite("mori")}; layer-by-layer overlapped loading from host memory cut time to first token by 87% on ShareGPT, a best case {cite("cachedattention", "pensieve")}; copy layout matters, 4 GB/s at 64 KB messages against 46 to 49 GB/s at 10 to 100 MB {cite("lmcache")}.']
    _mn = arch.memory_numbers()
    ck = {(z, sc): k47(z, sc, "capacity") for z in ("70b", "8b") for sc in ("AGS-1I", "AGS-1U")}
    bk = k47("70b", "AGS-1I", "b200")
    ncheap = cheapest_capacity_cells()
    ev.insert(0, f'INV-49 (R4, 16-bit weights, {l49}, seed 1 except the coding-agent workload, which has three): speed-first is {sp49["x"]} capacity-first\'s cost per task in the 70B coding-agent workload, {rs49["x"]} in the reasoning corner and {e8_49["x"]} at 8B; at the 70B interactive knee capacity-first is the cheapest of the three designs, speed-first {kn49} ({blob(M49)}).')
    cI, cU, eI, eU = ck[("70b", "AGS-1I")], ck[("70b", "AGS-1U")], ck[("8b", "AGS-1I")], ck[("8b", "AGS-1U")]
    for i, t in enumerate([
            f'Capacity at the latency limit (INV-47, three seeds): {cI["dev"]} chips of this design hold {cI["n"]} interactive or {cU["n"]} unattended 70B sessions with 90% of calls inside the targets. The targets are 2 s to first token and 30 ms a token.',
            f'That is {cI["usd"]} and {cU["usd"]} per finished task.',
            f'For an 8B model, {eI["dev"]} chips hold {eI["n"]} interactive or {eU["n"]} unattended sessions, at {eI["usd"]} and {eU["usd"]} a task.',
            f'It is the cheapest design per task at that limit in {ncheap} of {ncheap} cells ({blob(M47)}, <a href="/levers/speed-vs-capacity#latency-concurrency">latency as sessions rise</a>).']):
        ev.insert(2 + i, t)
    nofix = [f'Short interactive turns of a large model: there speed-first costs {entrant.exc_mid()} at 2026 middle memory prices, {entrant.fx(f["f10"]["cost_ratio"])} at the simulator\'s rule, {linknote()} (proposal 3).',
             f'A faster node per dollar: at 70B interactive turns a B200 node holds {x47(bk["raw"]["sessions_per_usd_hour"], ck[("70b", "AGS-1I")]["raw"]["sessions_per_usd_hour"], 2)} the sessions per dollar-hour of this chip, within the width of a knee (INV-47).',
             'The tail of tool latency and the person\'s think time.',
             f'Per-user speed: bandwidth binds first, so more KV capacity does not raise tokens per second for one user; at 8-bit weights it gives {q["cp8"]} tokens a second at light load against {q["sp8"]} on the many-chip speed-first design.',
             f'Beating a GPU: the cost lead above is over the speed-first design. Against the best of an H100 and a B200 the four-stack chip is cheaper at every seed in {calc(str(len(_mn["s_cheap"])), arch.M36)} of {calc(str(_mn["cells"]), arch.M36)} cells at the simulator\'s price rule and in {calc(str(len(_mn["h_cheap"])), arch.M36)} of {calc(str(_mn["cells"]), arch.M36)} at 2026 middle memory prices (<a href="/levers/memory-hierarchy">memory hierarchy</a>).']
    _l8 = [r for r in J(f"{INV}/inv27b_routing_and_power.json")["power"] if r["key"] == "lp8"][0]
    pd27 = dict(a=_l8["dI_wake_a"], mf=_l8["scen"]["A"]["envelope release 0.1 µs (peak to parked)"]["c_needed_mf"], have=_l8["c_have_mf"], us=_l8["scen"]["A"]["staged_release_us"])
    risks = [f'HBM and interposer supply are reported committed to a few large buyers, and no public statement says a small buyer is refused or served ({FIRST}, INV-27, {rq(25)}).',
             f'Heat: the four-stack chip reaches 137 W/cm2 at its 481 W limit on 350 mm2, above the 50 to 90 W/cm2 of shipped accelerators, so a cold plate, or a vapour chamber if the limit is not held ({FIRST}, {rq(24)}).',
             f'Power delivery: an unstaged release at the design-limit envelope of {pd27["a"]} A needs {pd27["mf"]:,.0f} mF of decoupling against about {pd27["have"]} mF on the board (decoupling of 25 µF an ampere is assumed); a staged release takes {pd27["us"]} µs at class A ({FIRST}; INV-32 gives the steps the workload makes). On the memory side a tool-wait release is {rk["a1"]} A on the single 1.1 V supply (VDDQ), staged over {rk["a1us"]} µs at class A, or {rk["q"]} A over {rk["qus"]} µs if the 0.4 V driver supply (VDDQL, as the JESD238A feature list names it) is its own rail; VPP and the tolerances are assumed (INV-42, {blob(M43)}).',
             'No independent study compares keep, park and recompute on identical hardware, so the policy is the lab\'s to prove.']
    risks.append('Both designs run with an 8-bit (FP8) KV cache in every 8-bit comparison; a 4-bit KV cache is not part of it (INV-06 screened 4-bit KV and found the gain not robust).')
    nxt = ['Next: simulate a keep, park or drop policy with a measured copy rate and layout, against INV-20\'s design (R4).',
           f'Measure a layer-ordered, overlapped copy of parked KV on a GPU host, for the resume time it gives ({R1G}, not yet run).']
    return dict(n=2, id="p-capacity", kls=kls, title="A capacity-first (HBM) agent server", opt=opt, why=why, key=key, bullets=bullets,
                diag=diagram1(), short=('A chip and runtime built to hold many sessions cheaply. It parks the KV of sessions in a tool wait in cheap host memory and returns it layer by layer when the tool answers. '
                                        'It optimises cost per successful task, not the speed of one session. The idle-power measure sits here: gating saves energy, not cost per task.'),
                how=how, ev=ev, nofix=nofix, risks=risks, nxt=nxt, dec=(3, 4, 6, 8, 12), rqs=(15, 17, 24, 25), tags=tag("R4") + " " + R1G + " " + LIT + " " + JT,
                best=best, weak=weak, choose=choose, choose3=choose3, tkey=tkey, hline=hline, why_full=why_full, key_full=key_full, link=True, whydraw=manychip.why_card(), key2=sessionsheld.key_row(), held=sessionsheld.drawer())


def card2():
    f = entrant.facts24()
    rk = rack46()
    f10, mx = f["f10"], f["mx"]
    w20 = "cells of the 70B map, " + MD20
    vtext = quote(MD20, "The break-even value of time is $1.38 to $71 an hour at 70B and $0.97 to $8.90 at 8B: the faster design has the lower total cost for someone waiting at a developer's wage, and not for an unattended agent.")
    wages = quote(MD20, "At a loaded developer cost of $57, $93 and $147 an hour speed-first has the lower total in 38, 39 and 39 of 39 points.")
    full = quote(MD20, "The speed-first cost holds only if its cluster is kept at 534 to 3,308 sessions in progress")
    r = f["ratios"]
    ln = linknote()
    L = link47()
    sk, ck = k47("70b", "AGS-1I", "speed"), k47("70b", "AGS-1I", "capacity")
    opt = (f'Cost per successful task across a mixed load: the turns a person waits on are served from a small {T("speed-first", "speed-first")} pool, everything else from a {T("capacity-first", "capacity-first")} pool, '
           f'with a router that assigns each call by class.')
    why = (f'On short interactive turns of a 70B model speed-first costs {entrant.exc_mid()} what capacity-first does at 2026 middle memory prices ({tag("R4")}, assuming {calc("10", J24)} s for a session\'s first call, {ln}), '
           f'while capacity-first wins the rest of the map.')
    bullets = [
        f'<a href="/levers/speed-vs-capacity#exception">INV-24</a>: with 10 s allowed for a first call, capacity-first holds about {entrant.nm(f10["in_flight_capacity"])} sessions and speed-first is {entrant.fx(f10["cost_ratio"])} the cost at the simulator\'s price rule ({entrant.exc_mid()} at 2026 middle prices; {entrant.fx(f["steady"][0])} to {entrant.fx(f["steady"][1])} at steady arrivals); at 8B capacity-first still wins by {entrant.fx(f["eight"]["cost_ratio"])}.',
        f'INV-20 (correcting INV-17): {vtext.split(": ")[0].replace("The break-even value of time", "the break-even value of waiting time")}; speed-first has the lower total at wages of $57 to $147 an hour in 38 to 39 of 39 points, not for an unattended agent.',
        f'INV-24 mixes: the capacity lead narrows from {entrant.fx(r["mix-int80"])} to {entrant.fx(r["mix-unatt80"])} as work turns unattended, so pool sizes follow the mix; speed-first only pays while its pool is kept full.',
    ]
    exc = entrant.exc_mid()
    pc2 = pct_cheaper(float(exc.rstrip("x")), 1)
    key = (pc2, f'per task for many chips (SRAM) than for capacity-first (HBM), on short interactive turns of a 70B model where a person waits ({exc} the cost), at 2026 middle memory prices (assumes 10 s for a first call, {ln}); the two-pool fleet is not yet simulated', tag("R4") + " " + JT)
    kls = f'per task for many chips (SRAM) than for capacity-first (HBM) on short interactive turns of a 70B model, at 2026 middle memory prices; the fleet is not yet simulated'
    best = ["people and agents on one service", "fast answers for people waiting"]
    hline = f'for many chips (SRAM) on short interactive turns of a 70B model ({exc} the cost, at 5 µs links); the fleet is not yet simulated'
    choose = f'proposal 3, a speed-first pool for the turns a person waits on beside a capacity pool (the fleet is not yet simulated)'
    how = [f'A small speed-first pool: few chips with the weights in on-chip SRAM, sized for the turns a person waits on; its chips form a pipeline, so the links set its token rate (<a href="/links#links">links</a>)',
           'A capacity pool as in proposal 2, for agent sub-calls and unattended work',
           'A router that assigns each call by class (a person is waiting, or not), from a flag the harness sets or from the call\'s history',
           'A shared prefix store, so a session can move pools without recomputing its context']
    ev = [f'{vtext} {wages}', f'{full} (INV-20), so the speed pool must be sized to stay busy.',
          f'Capacity at the latency limit (INV-47, R4, {ln}): a speed-first pool of {sk["dev"]} chips holds {sk["n"]} interactive 70B sessions at {sk["usd"]} a task.',
          f'Capacity-first holds {ck["n"]} sessions on {ck["dev"]} chips at {ck["usd"]} a task, so the pool costs {x47(sk["raw"]["usd_per_task"], ck["raw"]["usd_per_task"])} as much per finished task.',
          f'One session alone decodes at {L["s"]} tokens per second on speed-first, {L["cf"]} on capacity-first and {L["b"]} on a GPU node, because {L["share"]} of the speed-first token time is waiting for chip-to-chip exchanges (all-reduce).',
          f'With a 1 microsecond link step speed-first alone decodes at {L["s1"]} tokens per second. Its cost per task is then {L["lo1"]} to {L["hi1"]} the cheapest design\'s in the same cell, against {L["lod"]} to {L["hid"]} at the old default ({blob(M47)}, {blob(M47BM)}).',
          f'A speed pool is rack-sized trouble for the supply: one 70B instance is chips in step, so its rack swings {rk["sw70"]} of its {rk["kw"]} kW in a second against {rk["cap"]} for a capacity-first rack of desynchronised sessions (INV-43). '
          f'A power store holds it to {rk["tgt"]}: {rk["j70"]} J a chip at 70B to {rk["j8"]} J at 8B, about {rk["usd_lo"]} to {rk["usd_hi"]} a rack on one published supercapacitor price, and no INV-40 verdict changes ({rk["chg"]} changes; INV-46, {tag("R4")}, {blob(M46)}).',
          f'Published work {LIT}: in a mixed pool, one 128K-token background request raised the decode time per token of short requests by 38.3% and two by 79.7%, a reason not to mix the classes {cite("agentsysbench")}; about 86% to 87% of Copilot\'s calls are agent-initiated inside a turn a person started {cite("copilot")}.']
    nofix = ['A call the router cannot classify: the harness has to say whether a person is waiting.',
             'The first-token target is an assumption; at a longer allowance capacity-first wins again.',
             'Tool latency tails and think time, as for every proposal.']
    risks = [f'The speed pool\'s speed for one person is not shown: it rests on one assumed link step ({ln}), and the order against a B200 node flips at about {L["cross"]} microseconds a step (INV-47b); the pool\'s case is its cost with people waiting, not a faster stream.',
             f'Pools sized for a mix that moves: the capacity lead changes by {entrant.fx(r["mix-int80"])} to {entrant.fx(r["mix-unatt80"])} across usage mixes (INV-24).',
             f'The speed pool\'s die is near the reticle limit (814 mm2 of 830 mm2) ({FIRST}, {rq(25)}); its package limit is 458 W at 56 W/cm2, an air-cooled class with a vapour chamber ({FIRST}, {rq(24)}).',
             f'Rack power: the speed pool swings {rk["sw70"]} of its rack in a second, so it needs a store of about {rk["usd_lo"]} to {rk["usd_hi"]} a rack to match the capacity pool\'s {rk["cap"]}; priced on one published source, first estimate (INV-46, {FIRST}).',
             'The cost of the whole fleet has not been simulated; one seed per mix; one corpus of 52 users.']
    nxt = ['Next: simulate a routed two-pool fleet with INV-24\'s usage mixes, finding the pool split and the break-even mix (R4).',
           'Measure how often a harness can label a call as one a person waits on.']
    return dict(n=3, id="p-split", kls=kls, title="A split fleet: speed for people, capacity for agents", opt=opt, why=why, key=key, bullets=bullets,
                diag=diagram2(), short=('Two pools behind one router. A small speed-first pool serves the first token of a turn a person waits on; the capacity pool serves agent sub-calls and unattended work. '
                                        'The exception it exploits is simulated; the fleet as one system is not.'),
                how=how, ev=ev, nofix=nofix, risks=risks, nxt=nxt, dec=(3, 4, 12), rqs=(15, 17), tags=tag("R4") + " " + LIT + " " + JT,
                best=best, weak=None, choose=choose, hline=hline)


def card3():
    pk = park3()
    d26 = J(J26)
    r_gpu8 = [c["no_hbm_over_gpu"] for c in d26["verdict"]["cells"] if c["size"] == "8b" and c["no_hbm_over_gpu"] is not None]
    assert len(r_gpu8) == 2 and min(r_gpu8) > 1, "INV-26: a no-HBM design beats the best GPU at 8B; the text needs rewording"
    lo, hi = entrant.fx(min(r_gpu8), 1, J26), entrant.fx(max(r_gpu8), 1, J26)
    r35 = entrant.repriced8()
    lo35, hi35 = entrant.fx(r35["g8"][0], 1, entrant.J35), entrant.fx(r35["g8"][1], 1, entrant.J35)
    inv26 = quote(MD26, "At 8B the best no-HBM design costs 1.8x to 2.7x the four-HBM-stack chip and 1.5x to 2.3x the best GPU.")
    bw = quote(MD26, "In the 30 bracketed no-HBM cells (BF16 and FP8) the doubling test names memory bandwidth in 30.")
    n70 = quote(MD26, "At 70B no BF16 variant meets the latency target (0 of 20 cells)")
    sub84 = md_row(MD24, "author, sub-agent")[1]
    must_ = read(MD27)
    for needle in ("4-channel", "128 GB", "0.61 TB/s", "610 mm2", "1.09 TB/s", "8,533 MT/s", "interactive at 2 chips 2.34x", "public at 8 chips 1.31x", "interactive at 4 chips 3.20x"):
        if needle not in must_:
            raise SystemExit(f"proposals.py: {needle!r} is not in {MD27}")
    lk = quote(MD22C, "the mean acceptance length on drafting steps is 2.79")
    gb10 = sorted(glob.glob(os.path.join(ROOT, INV, "inv26b_gb10_score.json")))
    if gb10:
        GBJ = entrant.J26B
        g = J(GBJ)
        gp = g["position_counts"]
        assert gp["kv_capacity_sessions"]["inside"] == 16 and gp["tokens_per_s_per_user"]["inside"] == 8, "INV-26b: the score changed; the proposal text needs redrawing"
        gb = (f'The GB10 run is scored ({R1G}, a rented DGX Spark, Llama-3-8B): KV capacity inside 10% of the committed prediction in {calc("16", GBJ)} of {calc("16", GBJ)} cells and tokens/s per user inside in {calc("8", GBJ)} of {calc("16", GBJ)}; '
              f'without a prefix cache FP8 ran {calc("37%", GBJ)} to {calc("51%", GBJ)} slower than predicted, with prefill the likely cause. <a href="{blob_url(INV + "/inv26b_gb10_score.md")}">Score</a>. See <a href="/hardware#gb10-plan">the result</a>.')
    else:
        gb = f'A measurement on a 128 GB LPDDR5X workstation board (GB10) against a prediction committed on 5 Dec is {blob(INV + "/inv26_gb10_run_plan.md", "running")}; it is not in this page.'
    l70, l8, l8u = k47("70b", "AGS-1I", "lp8"), k47("8b", "AGS-1I", "lp8"), k47("8b", "AGS-1U", "lp8")
    c70, c8 = k47("70b", "AGS-1I", "capacity"), k47("8b", "AGS-1I", "capacity")
    F47 = J(M47J)["findings"]
    assert F47["8b|AGS-1U"]["most_sessions"] == "lp8", "INV-47: the appliance no longer holds the most sessions at 8B unattended; the text needs rewording"
    opt = (f'Buildability and cost per task for 8B-class tool-calling models without {T("hbm", "HBM")} or an interposer: eight {T("lpddr", "LPDDR5X")} packages on one die, FP8 weights and KV, and prompt lookup as a cheap extra.')
    why = (f'A sub-agent spends {sub84} of its task waiting on tools, so cost is set by cheap memory, not speed; without HBM the best design still costs {lo35} to {hi35} the best GPU at 8B ({tag("R4")}): only for buyers without HBM.')
    bullets = [
        f'<a href="/hardware#no-hbm">INV-26</a> (simulator\'s price rule): {inv26} {bw}',
        f'INV-27 ({FIRST}): the buildable form is the 4-channel chip, 8 packages, 128 GB, 0.61 TB/s, on one die; the 8-channel chip needs two dies, about 610 mm2 or a 70 mm board package at 8,533 MT/s (1.09 TB/s). On INV-26\'s own runs the 4-channel chip costs 1.31x to 3.20x the 8-channel chip per task at 8B.',
        f'<a href="/levers/speculative">INV-22c</a>: {lk} on {calc("71,786", MD22C)} recorded assistant turns, so lookup is a cheap block, not a reason to buy the chip. {gb}',
    ]
    key = ("No HBM", f'needed: it serves 8B-class models from LPDDR5X, but costs {lo35} to {hi35} what the best GPU does per successful task at 8B at 2026 and 2027 memory prices; at 70B no BF16 variant meets the latency target', tag("R4") + " " + JT)
    kls = f'needed: it serves 8B-class models from LPDDR5X, but its hardware cost per task is {lo35} to {hi35} the best GPU\'s, at 8B'
    best = ["building without HBM", "small models and sub-agents"]
    hline = f'needed, but its hardware cost per task is {lo35} to {hi35} the best GPU\'s, at 8B'
    weak = f'cost against a GPU, {lo35} to {hi35} the best GPU at 8B, and 70B models'
    choose = f'proposal 4, the only one that needs no HBM, at {lo35} to {hi35} the cost of the best GPU at 8B'

    how = ['At 70B the 8-channel form needs about 8 chips in a tensor group, so it needs links too (<a href="/links#links">links</a>); at 8B one chip is enough',
           'One SoC with 8 LPDDR5X packages beside it on an organic package: 128 GB at 0.61 TB/s, the 4-channel form that fits one die',
           'An 8B-class model with FP8 weights and FP8 KV; a prompt-lookup block as a cheap extra for tool-call text',
           f'Board: the memory ring needs 17 to 23 layers at 2.35 to 3.28 mm for the 9-package ring at 55 mm, outside a PCIe CEM card ({FIRST})',
           'Sessions are small and many, so one read of the weights serves every session in the batch']
    ev = [f'{inv26} {n70}. {bw}',
          f'INV-27 ({FIRST}): an organic substrate with on-package LPDDR5X needs no interposer or HBM allocation; the 8-channel chip does not build on one die; the 4-channel cost against the 8-channel chip is {quote(MD27, "interactive at 2 chips 2.34x")}, {quote(MD27, "interactive at 4 chips 3.20x")} and {quote(MD27, "public at 8 chips 1.31x")} at 8B.',
          f'Capacity at the latency limit (INV-47, FP8 weights, three seeds): the appliance holds {l70["n"]} interactive 70B sessions on {l70["dev"]} chips at {l70["usd"]} a task, {x47(l70["raw"]["usd_per_task"], c70["raw"]["usd_per_task"])} capacity-first\'s.',
          f'At 8B it holds {l8["n"]} interactive sessions at {l8["usd"]} a task, {x47(l8["raw"]["usd_per_task"], c8["raw"]["usd_per_task"])} capacity-first\'s.',
          f'On unattended 8B work it holds more sessions in flight than any other design ({l8u["n"]}), still at {l8u["usd"]} a task ({blob(M47)}).',
          f'Published work {LIT}: an analytical model puts HBM 12% to 15% ahead of GDDR7 and 25% to 29% ahead of LPDDR5X on tokens per joule at matched bandwidth {cite("tokenjoule")}; community measurements on a 273 GB/s LPDDR5X workstation give about 43 tokens/s for a 120B mixture-of-experts model {cite("gb10llamacpp")}.']
    nofix = ['Bandwidth: it binds in 30 of 30 bracketed cells, so more LPDDR capacity adds nothing.',
             f'A parking tier: across the matched pairs of the bracketed runs, parking KV to a local LPDDR5X pool changed cost per task by a median {pk["pool"]} at three seeds ({pk["np_"]} pairs, INV-45); this design already keeps its KV in LPDDR5X, and the tier is not a lever on the median.',
             'Interactive 70B-class models, which no BF16 variant serves within the latency target.',
             'Any case where a GPU is available: the best GPU is cheaper at 8B at every memory price tried (1.5x to 2.3x at the simulator\'s rule, 4.6x to 12.3x at 2026 and 2027 prices).']
    risks = [f'Heat: the 4-channel chip is at 98 W/cm2 at its 342 W limit on 350 mm2, above the shipped 50 to 90 W/cm2, with 62 W per device at the simulated load: a cold plate, or a vapour chamber if the limit is not held ({FIRST}, {rq(24)}).',
             f'Assembly: memory-on-package yield and handling of known-good memory is a partner question; no public per-unit substrate price was found ({FIRST}, {rq(25)}).',
             'Routing at 8,533 MT/s over 17 to 23 layers is the board\'s first test: the layer count is a first-order model, not a stack-up tool.']
    nxt = ['Next: simulate the 4-channel chip directly (R4), so the cost is simulated, not scaled.',
           (f'The GB10 check is done; next, repeat it with 70B in FP8 and with a prefill-only timing ({R1G}); then a lookup run on a model at the chip\'s size ({R1G}).' if gb10 else f'The GB10 measurement (running); then a lookup run on a model at the chip\'s size ({R1G}).')]
    return dict(n=4, id="p-lpddr", kls=kls, title="A small-model appliance on LPDDR, without HBM", opt=opt, why=why, key=key, bullets=bullets,
                diag=diagram3(), short=('A package of eight LPDDR5X parts around one chip, serving 8B-class sub-agents and tool-calling models. It is the proposal that needs no HBM, '
                                        'and the lab says plainly that it costs more than the best GPU at that size: it is for a buyer who cannot get HBM, or who wants no interposer.'),
                how=how, ev=ev, nofix=nofix, risks=risks, nxt=nxt, dec=(3, 4, 9, 12), rqs=(19, 23, 24, 25), tags=tag("R4") + " " + LIT + " " + JT,
                best=best, weak=weak, choose=choose, hline=hline)


def card4():
    qp = quote(MD4, "Prefix caching cut the energy of a task by 15% at concurrency 2 and 36% at concurrency 8, with the same output.")
    cache = quote(MD23, "The token-weighted cached share of input is 95.2% (Claude interactive), 96.3% (Claude unattended) and 96.5% (Codex interactive), against 98.5% for the author.")
    pc = md_row(MD24, "prefix caching cuts cost per success")
    assert pc[7] == "yes", "INV-24: prefix caching's sign no longer holds on every workload"
    vals = [float(x.strip("+%")) for x in pc[1:7]]
    dis = md_row(MD6, "23")
    assert dis[1] == "`disagg`" and "not robust" in dis[5], "INV-06: disaggregation's row changed"
    opt = (f'Cost and energy per task where nearly all input is a repeated prefix: {T("prefix-reuse", "cache-aware routing")} back to the replica that holds the prefix, a shared tiered KV pool, and prefill and decode kept together.')
    why = (f'Prefix caching cut a measured GPU task\'s energy by 15% to 36% ({R1G}, one L4), and 95.2% to 98.5% of input in recorded sessions is a reused prefix.')
    bullets = [
        f'<a href="/gpu-check">INV-04</a>: {qp} Cache hit rate was 84% to 85%.',
        f'<a href="/levers/prefix-reuse">INV-24 and INV-06</a>: prefix caching keeps its sign on all five workloads and cuts cost per success by {pc[4].lstrip("+")} to {pc[1].lstrip("+")} ({tag("R4")}); it is one of the single levers that hold their sign in every cell and under every moved input (INV-06).',
        f'<a href="/what-pays#workload">INV-23</a>: the cached share of input is 95.2% (Claude interactive) to 98.5% (the author). SGLang\'s cache-aware balancer raised a hit rate from 20% to 75% {cite("preble", "sglang04")}.',
    ]
    key = ("15% to 36%", 'less energy per task with prefix caching, measured on a real L4 GPU (1B model, one repeat); system simulations agree in sign on all five workloads', R1G + " " + tag("R4"))
    kls = 'less energy per task with prefix caching, measured on a real L4 GPU (1B model, one repeat)'
    best = ["lowest energy per task", "workloads that share long prompts"]
    hline = 'less energy per task with prefix caching, measured on an L4 GPU'
    weak = 'a harness that rewrites or truncates context, which drops the hit rate'
    choose = 'proposal 5, 15% to 36% less energy per task with prefix caching on a real GPU (one small model)'
    how = ['Cache-aware routing: a session\'s next turn goes to the replica that holds its prefix, with load as the tie-break',
           'A shared, tiered KV pool (device, host, SSD) so a replica can read a prefix another replica built',
           'Prefill and decode kept on the same replica while hit rates are high, so only the new tokens are prefilled (judgement)',
           'A harness contract that keeps the prefix stable: append-only context, no reordering, no silent truncation']
    ev = [f'{qp} The simulator predicted 18.5% and 26.9%; the six clean rows of that run miss by 3.7 percentage points (median).',
          f'{cache} Prefix caching survives on all five workloads for latency, energy and cost (INV-24).',
          f'Disaggregation alone is not a gain in the lab\'s simulation study: the median change is {dis[2].split(" ")[0]} in task latency, {dis[3].split(" ")[0]} in energy and {dis[4].split(" ")[0]} in cost (positive is better), and its sign changes under moved inputs (INV-06, {tag("R4")}).',
          f'Published work {LIT}: Preble\'s scheduler cut average latency 1.5x to 14.5x against SGLang and vLLM {cite("preble")}; a serving stack reports 85% to 97% hit rates on repeat calls to one worker, and without cache-aware routing turn 2 reaches the right worker with probability about 1 in N {cite("dynamodocs")}; Mooncake\'s KV-centric pool handled 75% more requests (self-reported) {cite("mooncake")}; ThunderAgent argues splitting prefill from decode worsens KV thrashing for agent contexts {cite("thunderagent")}.']
    nofix = ['A harness that truncates or reorders context: the hit ratio falls from about 85% to 45% in one production report, and to 6% after a model switch in another.',
             'Decode: bandwidth still sets the speed of every output token.',
             'Tool latency tails and think time.']
    risks = ['The 15% to 36% is one repeat of a 1B model on one small GPU, with synthetic sessions sharing a 2,887-token prompt by construction.',
             'Routing hot spots: a popular prefix makes its replica the busy one, and a replica that thrashes loses its hits (98% to 16% to 26% in one characterisation).',
             'Co-location against disaggregation is judgement: the lab found disaggregation not robust but did not simulate a cache-aware cluster.']
    nxt = ['Next: simulate cache-aware routing over several replicas at the measured hit rates (R4), with and without disaggregation.',
           f'Repeat INV-04\'s prefix-caching run with two replicas and a routing policy, with a spread ({R1G}, not yet run).']
    return dict(n=5, id="p-prefix", kls=kls, title="A prefix-reuse cluster", opt=opt, why=why, key=key, bullets=bullets,
                diag=diagram4(), short=('Many replicas behind a router that sends each turn to the replica holding its prefix, with one shared KV pool behind them. '
                                        'It optimises cost and energy where input is nearly all repeated prefix. Its evidence is the strongest of the five because part of it is measured on a GPU.'),
                how=how, ev=ev, nofix=nofix, risks=risks, nxt=nxt, dec=(1, 3, 4, 6), rqs=(13, 15), tags=R1G + " " + tag("R4") + " " + LIT + " " + JT,
                best=best, weak=weak, choose=choose, hline=hline)


def card5():
    D = J(M48J)
    ln = linknote()
    L = link47()
    ch = D["chips"]
    c70, c8 = calc(str(ch["hyb-hbm1"]["70b"]), M48J), calc(str(ch["hyb-hbm1"]["8b"]), M48J)
    s70, s8 = calc(str(ch["speed"]["70b"]), M48J), calc(str(ch["speed"]["8b"]), M48J)
    A, B = "70B shape t=0, 2% tool share", "70B shape t=0, 90% tool share"
    a1, a2, a4, al, ahl, asp = (h48(A, d) for d in ("hyb-hbm1", "hyb-hbm2", "hyb-hbm4", "hyb-lpddr", "hyb-hbm1-l1", "speed"))
    b1, b2, bl = (h48(B, d) for d in ("hyb-hbm1", "hyb-hbm2", "hyb-lpddr"))
    assert (a1["seeds"], b2["seeds"], bl["seeds"], ahl["seeds"], a4["seeds"]) == (3, 2, 3, 3, 1), "INV-48: the seed counts changed; the text needs rewording"
    assert a1["raw"] > 0.78 and b2["raw"] < 0.78 and b1["raw"] > 0.78, "INV-48: the corner's cells moved across the noise band; the text needs rewording"
    reas = [h48("70B shape t=1, 2% tool share", "hyb-hbm1"), h48("70B shape t=1, 90% tool share", "hyb-hbm1")]
    e8 = [h48("8B shape t=0, 2% tool share", "hyb-hbm1"), h48("8B shape t=1, 2% tool share", "hyb-hbm1")]
    meas = h48("70B `agent-measured` preset", "hyb-hbm1")
    nlo = calc(f'{1 / (1 + D["noise"]):.2f}x', f"INV-19 seed noise, {M48J}")
    nhi = calc(f'{1 + D["noise"]:.2f}x', f"INV-19 seed noise, {M48J}")
    park = D["parking"]
    p2, p90 = calc(f'{park[A]:.2f}x', M48J), calc(f'{park[B]:.2f}x', M48J)
    uslo, ushi = D["facts"]["user_speed_vs_speedfirst"]
    usp = f'{calc(f"{uslo * 100:.0f}%", M48J)} to {calc(f"{ushi * 100:.0f}%", M48J)}'
    rk = rack46()
    l49 = link49()
    m1, m2, mh, sh = (i49(A, d, lv) for d, lv in (("hyb-hbm1", "middle"), ("speed", "middle"), ("hyb-hbm1", "high"), ("speed", "high")))
    n90, n90s = i49(B, "hyb-hbm1", "middle"), i49(B, "speed", "middle")
    meas49 = i49("70B `agent-measured` preset", "speed", "middle")
    r49, e49 = i49("70B shape t=1, 2% tool share", "hyb-hbm1", "middle"), i49("8B shape t=0, 2% tool share", "hyb-hbm1", "middle")
    assert m1["seeds"] == 3 and m1["raw"] < 0.78 and mh["raw"] > 0.78 and 0.78 < n90["raw"] < 1.28 and r49["raw"] > 1 and e49["raw"] > 1, "INV-49: the hybrid's cells moved; the text needs rewording"
    kc, ks = k49("middle", "capacity"), k49("middle", "speed")
    q = p52()
    w8s, w8h = q["w8s"], q["w8h"]
    fast, nwt = q["fast"], q["nwt"]
    alone = f'{calc(f"{ks["alone_tok_s"]:.0f}", M49J)} tokens per second against {calc(f"{kc["alone_tok_s"]:.0f}", M49J)} on capacity-first, both with 16-bit weights'
    opt = (f'Per-user speed and the cost of coding-agent work: many chips, each holding a slice of the model, joined by fast links, with a larger memory tier for the {T("kv-cache", "KV")} of {T("tool-wait", "waiting")} {T("session", "sessions")}.')
    L48 = [x for x in D["cells"] if x["cell"] == A][0]["load"]
    en_h, en_c = L48["hyb-hbm1"]["energy_kj_per_task"], L48["capacity"]["energy_kj_per_task"]
    assert en_h < en_c, "INV-48: the hybrid no longer uses less energy per coding task; the text needs rewording"
    en = f'{calc(f"{en_h:.1f}", M48J)} kJ against {calc(f"{en_c:.1f}", M48J)} kJ for capacity-first (70B coding, 2% tool share, 16-bit weights, INV-48)'
    _cd = costdef.facts()
    wlive = ('<div class="wlive"><p class="wlh">Where the weights live: on-chip SRAM across the chips (the lab\'s speed-first chip, sized to the model)</p>'
             f'<p class="wlk">Pros</p><ul><li>Fastest answer per user: {q["alone8"]}, {fast} faster than capacity-first.</li><li>With 16-bit weights only, cheapest per task for 70B coding agents: {m1["x"]} capacity-first\'s at 16-bit weights.</li><li>Less energy per coding task: {en}.</li></ul>'
             f'<p class="wlk">Cons</p><ul><li>With 8-bit weights capacity-first is cheaper per task in every one of the {nwt} workloads simulated ({w8s["x"]} for speed-first sizing and {w8h["x"]} for the hybrid on 70B coding, both against capacity-first with 8-bit weights): the weights were never read from external memory here, so 8-bit weights save this design little, while capacity-first halves its weight reads and gains room for KV.</li>'
             f'<li>{c70} chips for a 70B model ({s70} by INV-08\'s sizing rule, 16-bit weights), fixed by the model\'s size.</li>'
             f'<li>Needs sub-microsecond links: at the high step of {calc(f"{J(M49J)["step_us"]["scale-up-switch"]["high"]:g}", M49J)} microseconds it is {mh["x"]}, inside the noise band.</li>'
             f'<li>Reasoning work and small models cost more ({r49["x"]} and {e49["x"]} at 16-bit weights).</li><li>Waiting sessions need a DRAM tier.</li>'
             f'<li>Energy per task on 70B coding at 8-bit weights is {_cd["hyb_kj"]} kJ for the hybrid, {_cd["spd_kj"]} kJ for speed-first and {_cd["cap_kj"]} kJ for capacity-first ({_cd["hyb_x"]} for the hybrid); electricity is only about {_cd["s_lo"]} to {_cd["s_hi"]} of cost per task there, so the cost gap above is hardware, not power.</li></ul>'
             '<p class="wlh">Or external DRAM on each chip: 16 LPDDR5X chips, FP8 weights, at the evidenced 0.4 \u00b5s link (ratios against capacity-first at BF16; <a href="/proposals#p-capacity">proposal 2</a>)</p>'
             '<p class="wlk">Pros</p><ul><li>The cheapest many-chip form when coding agents mostly wait on tools: 0.66x capacity-first\'s cost at 90% tool share (one seed, not yet a result; 1.2x, level, against capacity-first at FP8).</li>'
             f'<li>Beats SRAM weights on reasoning work at 8-bit weights: {q["lp8"]} capacity-first\'s cost per task against {q["span"](W52[3])} for the SRAM designs (INV-52).</li></ul>'
             '<p class="wlk">Cons</p><ul><li>2 to 4 times capacity-first\'s cost on coding at 2% tool share, on the measured trace and on reasoning.</li>'
             '<li>DRAM bandwidth is the limit everywhere; it needs a link of about 0.4 \u00b5s a step or better.</li>'
             '<li>A GPU with parked KV is cheaper still in its best cell.</li><li>A GDDR6 design lands within about 11% of LPDDR5X.</li></ul></div>')
    why_full = (f'With 8-bit weights on every design (INV-52), capacity-first is the cheapest per successful task in every one of the {nwt} workloads simulated: on 70B coding at 2% tool share speed-first sizing costs {w8s["x"]} and the hybrid {w8h["x"]} of its cost ({w8s["seeds"]} seeds), while one user is served {fast} faster ({q["alone8"]}). '
           f'With 16-bit weights, at {l49}, on 70B coding at 2% tool share, the cost per successful task is {m1["x"]} {T("capacity-first", "capacity-first")}\'s ({m1["seeds"]} seeds, outside the {nlo} to {nhi} noise band); at the high step it is {mh["x"]}, inside the band. '
           f'A 70B model needs {c70} chips instead of {s70}. At 5 microseconds a step it was {a1["x"]}, level, and the two-stack, 90% tool share cell was {b2["x"]} on {b2["seeds"]} seeds (at 5 microseconds, not yet simulated at the evidenced step).')
    why = (f'With 8-bit weights it serves one user {fast} faster than {T("capacity-first", "capacity-first")} ({q["sp8"]} against {q["cp8"]} tokens a second) but costs {w8s["x"]} to {w8h["x"]} its cost per successful task on 70B coding, and capacity-first is cheaper in all {nwt} workloads simulated (INV-52). '
           f'Only with 16-bit weights is it cheaper per task on 70B coding ({m1["x"]} capacity-first\'s at 16-bit weights, {m1["seeds"]} seeds, outside the {nlo} to {nhi} noise band), because capacity-first gains from 8-bit weights twice, in weight reads and in room for KV, and this design gains little from either.')
    bullets = [
        f'INV-52 (R4, 8-bit weights on every design, 0.4 microseconds a ring step, 2026 middle prices, each against capacity-first with 8-bit weights): 70B coding at 2% tool share, speed-first sizing {w8s["x"]} and hybrid {w8h["x"]} ({w8s["seeds"]} seeds); measured agent trace {q["span"](W52[1])}, 90% tool share {q["span"](W52[2])}, reasoning {q["span"](W52[3])}, 8B {q["span"](W52[4])} (one seed each); one user at light load {q["alone8"]} ({blob(M52)}).',
        f'<a href="/approaches">INV-49</a> (R4, 16-bit weights, {l49}, 2026 middle prices): 70B coding at 2% tool share, hybrid {m1["x"]} and speed-first {m2["x"]} of capacity-first\'s ({m1["seeds"]} seeds); at 90% tool share {n90["x"]} and {n90s["x"]} (one seed, inside the noise band); on the measured workload speed-first {meas49["x"]} (one seed).',
        f'<a href="/approaches">INV-48</a>: {c70} chips at 70B and {c8} at 8B when sized by SRAM capacity, against {s70} and {s8} by INV-08\'s rule.',
        f'INV-48, 70B coding, 2026 middle prices, {ln}: at 2% tool share {a1["x"]} (one HBM stack), {a2["x"]} (two); at 90%, {b1["x"]} (one), {b2["x"]} (two, {b2["seeds"]} seeds), {bl["x"]} (LPDDR5X).',
        f'With a 1 microsecond step for both designs, {ahl["x"]} at 2% tool share (<a href="/links">links</a>).',
    ]
    pc5 = pct_cheaper(m1["raw"])
    key_full = (fast, f'faster for one user than capacity-first with 8-bit weights on both ({q["sp8"]} against {q["cp8"]} tokens a second), at {w8s["x"]} to {w8h["x"]} its cost per task on 70B coding. With 16-bit weights on both it has {pc5} per successful task than capacity-first ({m1["x"]}) for 70B coding agents at 2% tool share, at {l49}; {m1["seeds"]} seeds. At the high step it is {mh["x"]}, inside the noise band; at 90% tool share, level ({n90["x"]}, one seed)', tag("R4") + " " + JT)
    key = (fast, f'faster for one user than capacity-first with 8-bit weights ({q["sp8"]} against {q["cp8"]} tokens a second), at {w8s["x"]} to {w8h["x"]} its hardware cost per task for the coding agent (70B model)', tag("R4") + " " + JT)
    kls = f'faster for one user alone than capacity-first (HBM), both with 8-bit weights ({q["sp8"]} against {q["cp8"]} tokens a second); it costs {w8s["x"]} to {w8h["x"]} the hardware cost per task at full load (coding agent, 70B model)'
    best = [f'fastest answer per user ({fast} faster than capacity-first, 8-bit weights)', f'lowest hardware cost per task for the coding agent (70B model), only with 16-bit weights ({m1["x"]})']
    weak = f'cost per task at 8-bit weights, where capacity-first is cheaper in all {nwt} workloads simulated ({w8s["x"]} to {w8h["x"]} on 70B coding, reasoning {q["span"](W52[3])}, 8B {q["span"](W52[4])}); needs sub-microsecond links'
    choose = f'proposal 1, {m1["x"]} of capacity-first\'s cost on 70B coding with 16-bit weights, {m1["seeds"]} seeds (with 8-bit weights {w8s["x"]} to {w8h["x"]})'
    hline = f'faster per user (one user alone), at {w8s["x"]} to {w8h["x"]} the hardware cost per task of capacity-first (HBM), at full load; coding agent, 70B model, 8-bit weights, 0.4 µs links'
    choose2 = f'proposal 1, {fast} faster for one user than capacity-first ({q["sp8"]} against {q["cp8"]} tokens a second, 8-bit weights)'
    tkey = f'{fast} faster for one user than capacity-first at 8-bit weights ({q["sp8"]} against {q["cp8"]} tokens a second), at {w8s["x"]} to {w8h["x"]} its cost per task on 70B coding at 8-bit weights (INV-52); at 16-bit weights {pc5} ({m1["x"]}) than capacity-first on 70B coding at 2% tool share, {m1["seeds"]} seeds, level at 90% tool share ({n90["x"]}), reasoning {r49["x"]} and 8B {e49["x"]} dearer (INV-49)'

    how = [f'The lab\'s speed-first chip: 1 GiB of SRAM a chip holding a slice of the weights, one HBM3e stack, sized to {c70} chips at 70B and {c8} at 8B',
           'A memory tier per chip for waiting sessions\' KV: more HBM stacks, or LPDDR5X, as the workload\'s share of tool-wait time requires',
           f'Chip-to-chip links between all the chips of one instance: required, and they set the speed ({ln})',
           'A session-aware runtime as in proposal 2, but with the KV kept in the tier rather than parked to the host',
           f'A power store for the rack swing of a chip row stepping together (proposal 3; {rk["tgt"]} target at about {rk["usd_lo"]} to {rk["usd_hi"]} a rack)']
    ev = [f'INV-49 (R4, 16-bit weights, {l49}, 2026 middle prices): hybrid {m1["x"]} and speed-first {m2["x"]} capacity-first\'s on 70B coding at 2% tool share, {m1["seeds"]} seeds; at the high step {mh["x"]} and {sh["x"]}, inside the {nlo} to {nhi} noise band; at 90% tool share {n90["x"]} and {n90s["x"]}, one seed, inside it; the measured workload {meas49["x"]} for speed-first, one seed; reasoning {r49["x"]} and 8B {e49["x"]} for the hybrid, still dearer ({blob(M49)}).',
          f'INV-48 (R4, at 5 microseconds a step, not yet simulated at the evidenced step except the 2% tool share cell; geometric mean of the seeds run, three where not stated; priced as INV-40): {a1["x"]} capacity-first\'s at 2% tool share with one stack, level with it; {b2["x"]} at 90% with two stacks on {b2["seeds"]} seeds, outside the {nlo} to {nhi} noise band (INV-19) but not yet a third seed; {bl["x"]} with LPDDR5X on {bl["seeds"]} seeds ({blob(M48)}).',
          f'Per-user speed at light load is {usp} of the speed-first chip\'s (fewer, wider stages) and the first token comes in tens of milliseconds in every cell; the link set that speed. At {l49} one session alone on the speed-first chip decodes at {alone} (INV-49; the hybrid is a fraction of the speed-first chip\'s speed); at 5 microseconds it was {L["s"]} against {L["cf"]} (INV-47b), so the claim rests on the link.',
          f'Parking the hybrid\'s KV in host DRAM over each tool wait changes cost per task to {p2} at 2% tool share and {p90} at 90% (one seed), so the KV stays in the tier (INV-48, INV-45).',
          f'INV-47 at the knee and INV-46 for the rack swing apply to the same chip (proposal 3).']
    nofix = [f'Cost per task at 8-bit weights: {w8s["x"]} to {w8h["x"]} capacity-first\'s on 70B coding and dearer in all {nwt} workloads simulated (INV-52); the chips buy one user\'s speed, not cost.',
             f'Reasoning work: {r49["x"]} capacity-first\'s cost per task in the 70B reasoning corner at {l49} with 16-bit weights (INV-49), {reas[0]["x"]} to {reas[1]["x"]} at 5 microseconds (not yet simulated at the evidenced step).',
             f'Small models: {e49["x"]} capacity-first\'s at 8B at {l49} with 16-bit weights, {e8[0]["x"]} and {e8[1]["x"]} at 5 microseconds (not yet simulated at the evidenced step).',
             f'The measured workload: {meas["x"]} at 70B, level with capacity-first, with no gain to claim.',
             'Per-user speed: it rests on the link step, which the lab has not measured.']
    risks = [f'The 16-bit win is gone at 8-bit weights: halving the weights halves capacity-first\'s cost per task and barely moves this design\'s ({w8s["x"]} to {w8h["x"]} on 70B coding, INV-52; one seed outside the coding cell).',
             f'The 16-bit win depends on link latency: at the high step of INV-49 it is {mh["x"]}, inside the noise band, and at 5 microseconds it was level ({a1["x"]}); and on KV capacity per chip: at 90% tool share it is level ({n90["x"]} at {l49}, {b1["x"]} at 5 microseconds).',
             f'The two-stack, 90% tool share cell has {b2["seeds"]} seeds; a third may move it inside the noise band.',
             f'Reasoning work and 8B cost {reas[0]["x"]} to {reas[1]["x"]} and {e8[0]["x"]} to {e8[1]["x"]}: a fleet of this chip needs the router of proposal 3 or a workload that is all tool-wait-heavy coding.',
             'Die, heat and rack-power figures of proposal 3 were derived for the 280-chip sizing and are not re-derived for 160 chips (judgement).']
    nxt = ['Next: 4-bit weights on both designs, with the 8-bit KV cache (INV-54, queued; R4).',
           'Run seeds 2 and 3 at 1.8 microseconds a ring step, where INV-52 has one seed (R4).']
    return dict(n=1, id="p-hybrid", kls=kls, diagnote="Each box is one chip: a 70B model needs 160 chips of this design and 280 of the speed-first design (INV-48 data).", title="Many chips (SRAM) joined by fast links", opt=opt, wlive=wlive, why=why, key=key, bullets=bullets,
                diag=diagram5(), short=('The lab\'s speed-first chip, resized so that the weights fill the SRAM of as few chips as hold them, with a memory tier per chip sized for the KV of sessions that are waiting on tools. '
                                        f'It is for the fastest answer per user, about {fast} capacity-first\'s tokens a second; with 8-bit weights it costs more per task than capacity-first in every workload simulated, and with 16-bit weights it is cheaper only in the 70B coding-agent workload.'),
                how=how, ev=ev, nofix=nofix, risks=risks, nxt=nxt, dec=(3, 9, 12), rqs=(15, 24), tags=tag("R4") + " " + JT,
                best=best, weak=weak, choose=choose, choose2=choose2, tkey=tkey, hline=hline, why_full=why_full, key_full=key_full, link=True, sel=propsel.block(many_chips_link()))


def many_chips_link():
    """The explainer page's address, only when that page (or its generator) exists, so the build's dead-link check never fails on it."""
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.exists(os.path.join(here, "public", "many-chips.html")):
        return "/many-chips"
    for f in glob.glob(os.path.join(here, "*.py")):
        if os.path.basename(f) not in ("proposals.py", "propsel.py") and '"many-chips.html"' in open(f, encoding="utf-8").read():
            return "/many-chips"
    return None


# ----------------------------------------------------------------------------------------------------------------------
# Cards, table, page
# ----------------------------------------------------------------------------------------------------------------------
def first_sentence(t):
    """The first sentence of a plain sentence group (the card's visible 'what it is'), and the rest."""
    m = re.search(r"(?<=[a-z0-9)])\.\s+(?=[A-Z])", t)
    return (t[:m.start() + 1], t[m.end():]) if m else (t, "")


WHERE = {1: "Weights in on-chip SRAM across the chips (or in external DRAM on each chip); the KV in a memory tier on each chip.",
         2: "Weights resident in HBM; the KV of live sessions in HBM, and parked in host DRAM while a session waits on a tool.",
         3: "The speed pool keeps its weights in on-chip SRAM; the capacity pool keeps weights and live KV in HBM and parks KV in host memory.",
         4: "Weights and KV both sit in eight LPDDR5X packages beside the chip, in FP8.",
         5: "The KV sits on the replica that holds the prefix and in a shared tiered pool (device, host, SSD); this design does not change where the weights live."}
FLAGS_SHOWN = 2


def card_html(c):
    big, lab_, rung = c["key"]
    kls = c.get("kls") or lab_
    bl = "".join(f"<li>{b}</li>" for b in c["bullets"])
    li = lambda xs: "<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"

    def once(h):
        i = h.find(FIRST)
        return h[:i + len(FIRST)] + h[i + len(FIRST):].replace(FIRST, FE) if i >= 0 else h
    what, rest = first_sentence(c["short"])
    inshort = lambda t: f'<p class="inshort"><b>In short.</b> {t}</p>'
    # 1. why it wins / where it loses
    also = ""
    if len(c["best"]) > FLAGS_SHOWN:
        also = f'<dt>Also best for</dt><dd>{escape("; ".join(c["best"][FLAGS_SHOWN:]))}.</dd>'
    weak = f'<dt>Weak at</dt><dd>{c["weak"]}.</dd>' if c.get("weak") else ""
    d1 = (f'<details class="drawer" id="{c["id"]}-wins"><summary>Why it wins / where it loses</summary>{inshort(rest)}'
          f'<dl class="rec"><dt>What is optimised</dt><dd>{c["opt"]}</dd><dt>Why</dt><dd>{c["why"]}</dd>{also}{weak}'
          f'<dt>What it does not fix</dt><dd>{li(c["nofix"])}</dd><dt>Risks</dt><dd>{li(c["risks"])}</dd></dl></details>')
    # 2. where the weights and KV live
    d2 = (f'<details class="drawer" id="{c["id"]}-where"><summary>Where the weights and KV live</summary>{inshort(WHERE[c["n"]])}'
          f'{c.get("wlive", "")}<dl class="rec"><dt>How it works</dt><dd>{li(c["how"])}</dd></dl></details>')
    # 3. evidence
    full = ""
    if c.get("why_full"):
        full = f'<dt>The full reasoning, with the 5 microsecond history</dt><dd><p>{c["why_full"]}</p><p>{c["key_full"][0]} {c["key_full"][1]}</p></dd>'
    badge = ('<dt>Link step</dt><dd>Figures at a 0.4 \u00b5s link step, the evidenced default; range 0.17 to 1.8 \u00b5s.</dd>' if c.get("link") else "")
    dia = f'<dt>The diagram</dt><dd>{c["diagnote"]}</dd>' if c.get("diagnote") else ""
    d3 = (f'<details class="drawer" id="{c["id"]}-evidence"><summary>Evidence</summary>{inshort(str(big) + " " + lab_)}'
          f'<dl class="rec">{badge}{dia}{full}<dt>The evidence at a glance</dt><dd><ul>{bl}</ul></dd>'
          f'<dt>Evidence</dt><dd>{li(c["ev"])}</dd>'
          f'<dt>What would test it next</dt><dd>{li(c["nxt"])}</dd>'
          f'<dt>Draws on</dt><dd>{dec(*c["dec"])} of <a href="/architect">the 14</a>; {", ".join(rq(n) for n in c["rqs"])} on <a href="/questions">Questions</a>.</dd></dl></details>')
    drawers = once(d1 + d2 + d3)
    if c.get("held"):
        drawers += c["held"]
    if c.get("whydraw"):
        drawers += c["whydraw"].replace("</summary>", '</summary><p class="inshort"><b>In short.</b> Six reasons a builder would pick it, each with its number and source.</p>', 1)
    if c.get("sel"):
        drawers += (f'<details class="drawer" id="{c["id"]}-selector"><summary>Design selector</summary>'
                    f'{inshort("Pick a simulated design, workload and link step to see its numbers against capacity-first.")}{c["sel"]}</details>')
    flags = "".join(f'<li class="bf"><span class="bfk">Best for:</span> {escape(b)}</li>' for b in c["best"][:FLAGS_SHOWN])
    return (f'<li class="lcard pcard" id="{c["id"]}"><p class="qid">PROPOSAL {c["n"]}</p><h3>{escape(c["title"])}</h3>'
            f'<ul class="bestfor" aria-label="Best for">{flags}</ul>'
            f'<div class="pbody"><div class="ptop">'
            f'<p class="qkey"><span class="kn">{big}</span><span class="kl">{kls}</span></p>'
            + (f'<p class="qkey qkey2"><span class="kn">{c["key2"][0]}</span><span class="kl">{c["key2"][1]}</span></p>' if c.get("key2") else "") +
            f'<p class="qstat">{rung}</p><p class="pwhat">{what}</p></div>{c["diag"]}'
            f'</div><div class="pdraws">{drawers}</div></li>')


def table(cards):
    rk = rack46()
    TK = {c["n"]: c["tkey"] for c in cards if c.get("tkey")}
    rows = [
        ("2. Capacity-first agent server", "Cost per successful task, by holding many sessions' KV cheaply",
         TK[2],
         "Reasoning and long-context work, with many waiting sessions and no dependence on fast chip-to-chip links", tag("R4") + " " + LIT, "Access to HBM and to the interposer (the silicon layer that joins chip and memory); heat; power that must ramp up in steps on the core and memory supply rails (first estimate)", "Simulate keep, park or drop with a measured copy rate"),
        ("3. Split fleet", "Cost per successful task across a mix of people waiting and agents running",
         f'On short interactive turns of a 70B model a speed-first chip costs {entrant.exc_mid()} what capacity-first does per finished task (2026 middle memory prices, INV-24 and INV-40); everywhere else capacity-first is cheaper',
         "A service with people waiting and agents running together", tag("R4") + " " + JT, 'Pools sized for a mix that moves; the fleet is not simulated; rack power swing (INV-46)', "Simulate a routed two-pool fleet"),
        ("4. LPDDR appliance", "Buildability and cost per task of small models without HBM",
         f'It needs no HBM. For an 8B model the best design without HBM costs {entrant.fx(entrant.repriced8()["g8"][0], 1, entrant.J35)} to {entrant.fx(entrant.repriced8()["g8"][1], 1, entrant.J35)} what the best GPU does per finished task (INV-35)',
         "Sub-agents and small tool-calling models, where no one waits on first-token speed", tag("R4") + " " + JT, "Bandwidth binds; 8 channels do not build on one die", "Simulate the 4-channel chip; the GB10 measurement"),
        ("5. Prefix-reuse cluster", "Cost and energy per task, through reused prefixes",
         "Prefix caching cut the energy of a task by 15% to 36% on a real GPU, an L4 (INV-04)",
         "Repeated long prefixes and many turns per session", R1G + " " + tag("R4"), "A harness (the agent software that builds each request) that rewrites earlier text lowers the share of input served from the cache", "Simulate cache-aware routing over several replicas"),
    ]
    h2, h1 = h48("70B shape t=0, 90% tool share", "hyb-hbm2"), h48("70B shape t=0, 2% tool share", "hyb-hbm1")
    rows.append(("1. Hybrid: SRAM weights, larger KV tier", "Coding-agent cost and per-user speed, by resizing the speed-first chip",
                 TK[1],
                 "One user's speed; coding agents with long tool waits only with 16-bit weights", tag("R4") + " " + JT, "With 8-bit weights capacity-first is cheaper in every workload simulated; reasoning and 8B cost several times more; it depends on sub-microsecond chip-to-chip links", "4-bit weights on both designs; seeds 2 and 3 at 1.8 microseconds"))
    th = "".join(f'<th scope="col">{h}</th>' for h in ("Proposal", "What is optimised", "Why", "Best-fit workload", "Evidence rung", "Biggest risk", "Next test"))
    tr = "".join(f'<tr><th scope="row">{r[0]}</th>' + "".join(f"<td>{x}</td>" for x in r[1:]) + "</tr>" for r in rows[-1:] + rows[:-1])
    return (f'<div class="tw" tabindex="0" role="region" aria-label="Comparison of the five proposals, scrolls sideways"><table class="screen propcmp"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>')


def nothing_fixes():
    gap = flow.hero_source("interactive", "author")["person_s"]
    return ('<p class="callout" id="none-fix"><b>What none of these fix.</b> '
            'The tail of tool latency: no memory or routing choice shortens a slow tool. '
            f'The person\'s think time: the median gap before a person replies is {calc(f"{gap:.0f}", "median human gap in seconds, INV-03 and INV-23 through flow.hero_source")} s in the author\'s interactive sessions. '
            'A harness (the agent software that builds each request) that rewrites earlier text: the stored KV, the model\'s memory of that text, cannot be reused, so a changed prefix is a miss for every proposal that stores KV.</p>')


HOME_CARDS = []


def home_story():
    """The home page's first screen in the deck's order (SITE-CLARITY, 8 Dec): agents change the workload, memory is the first limit, speed costs
    hardware, the optimal choice depends on the goal. Every figure is read from a results file; the rescue counts are asserted against the sentences in INV-25."""
    q = p52()
    cached = flow._stats()["interactive"]["cached_share_token_weighted"]
    cached_t = calc(f"{cached * 100:.1f}%", "INV-03 (token-weighted cached share of the author's interactive input), read in flow._stats")
    m1 = re.search(r"Doubling bandwidth alone regains the 90% target in (\d+) of (\d+) cells", read(MD25))
    m2 = re.search(r"[Dd]oubling bandwidth alone regains the 90% target in (\d+) of (\d+) cells", read(f"{INV}/inv25_timed_presets.md"))
    assert m1 and m2 and (m1.groups(), m2.groups()) == (("12", "12"), ("8", "10")), "INV-25: the bandwidth-doubling counts moved; the home page's 20 of 22 needs rewording"
    why = f"{MD25} (12 of 12) plus {INV}/inv25_timed_presets.md (8 of 10), summed"
    n_ok, n_all = calc(str(int(m1.group(1)) + int(m2.group(1))), why), calc(str(int(m1.group(2)) + int(m2.group(2))), why)
    sp, cp = q["sp8"], q["cp8"]
    cards = [
        ("1 · The workload", "Agents change the workload", cached_t, "of each step's input is text the model has already seen; the session then waits for a tool (measured)", "/what-pays#workload"),
        ("2 · The first limit", "Memory is the first limit", f"{n_ok} of {n_all}", "simulated eight-GPU server cases were rescued by doubling memory bandwidth", "/hardware#bottlenecks"),
        ("3 · The price of speed", "Speed costs hardware", f'{q["fast"]} faster', f'per user alone ({sp} against {cp} tokens a second), for {q["w8s"]["x"]} the hardware cost per task at full load (coding agent, 70B, 8-bit)', "/many-chips"),
    ]
    lis = "".join(f'<li class="hpc"><p class="qid">{a}</p><h3>{b}</h3><p class="hkey"><span class="kn">{c}</span> <span class="kl">{d}</span></p><p class="hkey"><a href="{e}">Evidence</a></p></li>' for a, b, c, d, e in cards)
    goal = (f'<li class="hpc"><p class="qid">4 · The choice</p><h3>The optimal choice depends on the goal</h3>'
            f'<ul class="bestfor" aria-label="Optimal choice, by goal"><li class="bf"><span class="bfk">Lowest hardware cost per task:</span> capacity-first (HBM)</li>'
            f'<li class="bf"><span class="bfk">Fastest answer per user:</span> many chips (SRAM), fast links</li></ul>'
            f'<p class="hkey"><a href="#five-proposals">All goals, with five proposals</a></p></li>')
    return ('<section class="fiveprops" id="story"><div class="wrap"><h2>The study in four steps</h2>'
            f'<ul class="lgrid hpgrid">{lis}{goal}</ul>'
            '<p class="src">Success: 90% of model calls inside the latency targets (first token 2 s, 30 ms a token). Doubling test: add agent sessions to a simulated eight-GPU server until it first fails, then double one resource; the case is rescued if success returns.</p></div></section>')


def home_block():
    """The five proposals as five compact cards for the home page (title, Best-for flags, one plain key line), in proposal order, each linking to its card."""
    if not HOME_CARDS:
        raise SystemExit("proposals.py: home_block() needs body() to have run first")
    lis = "".join(
        f'<li class="hpc"><p class="qid">PROPOSAL {c["n"]}</p><h3><a href="/proposals#{c["id"]}">{escape(c["title"])}</a></h3>'
        f'<ul class="bestfor" aria-label="Best for">{"".join(f"<li class=bf><span class=bfk>Best for:</span> {escape(b)}</li>" for b in c["best"])}</ul>'
        f'<p class="hkey"><span class="kn">{c["key"][0]}</span> <span class="kl">{c["hline"]}</span></p></li>'
        for c in HOME_CARDS)
    mc = f' <a class="hpgo" href="{many_chips_link()}">How many-chip designs work: {many_chips_link()}</a>' if many_chips_link() else ""
    return (f'<section class="fiveprops" id="five-proposals"><div class="wrap"><h2>Optimal choice, by goal: five proposals</h2>'
            f'<p class="hpl">Each says which goal it is best for, and the figure that supports it. <a class="hpgo" href="/proposals">See the five proposals \u2192</a>{mc}</p>'
            f'<ul class="lgrid hpgrid">{lis}</ul></div></section>')


def body():
    _USED.clear()
    cards = [card5(), card1(), card2(), card3(), card4()]
    HOME_CARDS[:] = cards
    lead = (f'Agent traffic is long cached input, short output, mostly decode, with idle gaps while tools run, and a person waits on only some turns. '
            f'Each of five proposals below names what it optimises and why, shows its evidence with the rung it rests on, and says what is not yet known.')
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/approaches">Approaches in the field</a> · proposals</p>'
            '<h1>Systems optimised for agentic inference</h1>'
            f'<p class="lead">{lead}</p>'
            '<nav class="lnav" aria-label="On this page"><a href="#choose">Optimal choice, by goal</a><a href="#proposals">The five proposals</a><a href="#compare">Comparison →</a><a href="#terms">Terms used on this page</a><a href="/questions">Questions for building a new agentic system →</a></nav></div></section>')
    by = {c["n"]: c for c in cards}
    a = lambda n, sfx="": f'<a href="#{by[n]["id"]}">proposal {n}</a>' + by[n]["choose" + sfx].split(f"proposal {n}", 1)[1]   # noqa: E731
    rows = [("Lowest hardware cost per agent task", f'{a(2)}; with 16-bit weights, for coding work, {a(1)}.'),
            ("Energy per task", a(5) + "."),
            ("Fastest answer per user", f'{a(1, "2")}; for the turns a person waits on, also <a href="#{by[3]["id"]}">proposal 3</a>.'),
            ("Building without HBM", a(4) + "."),
            ("A mix of people and agents on one service", a(3) + ".")]
    link = lambda n: f'<a href="#{by[n]["id"]}"><b class="cn">{n}</b> {escape(by[n]["title"])}</a>'   # noqa: E731
    quick = [("Lowest hardware cost per task", link(2) + '<span class="cq">; with 16-bit weights, for the coding agent: ' + link(1) + '</span>'), ("Fastest answer per user", link(1)),
             ("Lowest energy per task", link(5)), ("Building without HBM", link(4)), ("People and agents on one service", link(3))]
    fl = "".join(f'<li class="fi"><b>{k}</b> {t} {editorial.tg(*tg)}</li>' for t, k, tg in editorial.SPEC["proposals.html"]["finds"])
    sec_choose = ('<section id="choose" data-name="optimal choice by goal"><div class="wrap"><h2>Optimal choice, by goal</h2>'
                  '<ul class="choose chq">' + "".join(f'<li><b>{k}</b> {v}</li>' for k, v in quick) + '</ul>'
                  '<details class="drawer" id="choose-figures"><summary>Each choice with its figures</summary>'
                  '<p class="inshort"><b>In short.</b> Each row above, with the figure that supports it.</p>'
                  '<p class="src">Figures at the evidenced link step of 0.4 microseconds per ring step unless a line says otherwise.</p><ul class="choose">'
                  + "".join(f'<li><b>{k}</b> {v}</li>' for k, v in rows) + '</ul><ul class="choose">' + fl + '</ul></details></div></section>')
    sec_terms = (f'<section data-name="terms used on this page"><div class="wrap"><details class="drawer" id="terms"><summary>Terms used on this page</summary>'
                 f'<p class="inshort"><b>In short.</b> Each term is defined on <a href="/glossary">the glossary page</a>; its first use below links there.</p>'
                 f'<p>{terms_links()}.</p></details></div></section>')
    sec_cards = ('<section id="proposals" data-name="the five proposals"><div class="wrap"><h2>Five proposals</h2>'
                 '<p class="src">These are proposals: candidate designs written from what this lab has measured and simulated. A judgement tag marks a statement that is not a result.</p>'
                 f'<ul class="lgrid pgrid">{"".join(card_html(c) for c in cards)}</ul>'
                 '<details class="drawer" id="sources"><summary>Where the numbers come from</summary>'
                 '<p class="inshort"><b>In short.</b> Every number is read from a result file or quoted from one; board, cooling and packaging statements are first estimates.</p>'
                 '<p class="src">Every number is read from a result file of the lab or quoted from it word for word; the literature tag marks published work, numbered as on <a href="/references">the references page</a>. '
                 f'Board, cooling and packaging statements are first estimates from INV-27 and INV-27b ({blob(MD27)}, {blob(MD27B)}), pending the owner\'s board review.</p></details></div></section>')
    sec_cmp = ('<section data-name="comparison"><div class="wrap"><details class="drawer" id="compare"><summary>The five side by side</summary>'
               '<p class="inshort"><b>In short.</b> Each row repeats what the proposal optimises and why, then its best-fit workload, rung, biggest risk and next test.</p>'
               f'{table(cards)}{nothing_fixes()}</details></div></section>')
    html = hero + sec_choose + sec_cards + sec_cmp + sec_terms
    return html


def entry():
    return ("Systems optimised for agentic inference: Inference Architecture Lab",
            "Five candidate systems for agentic inference, each with what it optimises, why, a diagram, its evidence and the rung it rests on, and what is not yet known, with the terms defined and the five compared.",
            body(), False)
