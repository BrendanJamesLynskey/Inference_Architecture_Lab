"""Approaches in the field (site-10): six classes of design bet for agentic inference, placed on this lab's own results.

The page names classes, never companies. Every figure is read from the lab's result files by this module (nothing is typed in):

  results/investigation/inv20_crossover_map.json   speed-first and capacity-first designs, Llama-3-70B, measured capacity
  results/investigation/inv36_inv08_bracketed.json       the SRAM placements, H100 and B200 (mean of three seeds, measured capacity, simulator price rule)
  results/investigation/inv02_agentic.json               one task's time and energy on H100, B200 and the illustrative SRAM chip
  results/investigation/inv06_screening.md               idle gating and disaggregation by system (parsed from its table)
  inv08/inv02/inv03/inv04/inv19 write-ups               a few sentences quoted word for word, each checked to be in its file

  entry()   the page as build.py's `bodies` expects it: (title, description, body, script flag)
  check_map(html)  re-reads the map and the task chart it drew and asserts every marker and bar equals the JSON

`quote()` fails the build if the sentence it prints is not in the file it names; `calc()` (from arch.py) registers every
number computed here so that the site's number trace covers the page. Python standard library only.
"""
import re
from html import escape

import arch
import crossover
import entrant
from arch import J, blob, calc, tag
import refs
import repriced
from mdlite import read

INV = "results/investigation"
M20 = f"{INV}/inv20_crossover_map.json"
M8 = f"{INV}/inv08_memory_hierarchy.json"
M36 = f"{INV}/inv36_inv08_bracketed.json"
I2 = f"{INV}/inv02_agentic.json"
S6 = f"{INV}/inv06_screening.md"
MD2 = f"{INV}/inv02_system_levers.md"
MD8 = f"{INV}/inv08_memory_hierarchy.md"
MD36 = f"{INV}/inv36_inv08_bracketed.md"
MD4 = f"{INV}/inv04_gpu_energy_l4.md"
MD3 = f"{INV}/inv03_real_traces.md"
MD19 = f"{INV}/inv19_probe_audit.md"
M48 = f"{INV}/inv48_hybrid_sram_kv.json"
M49 = f"{INV}/inv49_link_latency_default.json"
PRESET = "agent-measured"
MODEL = "llama3-70b"


# ----------------------------------------------------------------------------------------------------------------------
# Reading the results
# ----------------------------------------------------------------------------------------------------------------------
def quote(path, text):
    """A sentence printed word for word: the build fails if it is not in the file."""
    if text not in read(path):
        raise SystemExit(f"approaches.py: {text!r} is not in {path}")
    return calc(text, path) if re.search(r"\d", text) else text


def n(v, nd=0, why=None):
    return calc(f"{v:,.{nd}f}", why or "from " + M20)


def usd(v, nd=3, why=None):
    return calc(f"${v:,.{nd}f}", why or "cost per successful task, " + M20)


def pct(v, nd=0, why=None):
    return calc(f"{v * 100:.{nd}f}%", why or "from " + M20)


def times(v, nd=None, why=None):
    nd = (1 if v < 10 else 0) if nd is None else nd
    return calc(f"{v:,.{nd}f}x", why or "ratio of two figures in " + M20)


def r48(cell, design, key="2026|middle"):
    """INV-48: a design's cost ratio to capacity-first (geometric mean of the seeds run) in a cell of the INV-40 map."""
    c = [x for x in J(M48)["cells"] if x["cell"] == cell][0]
    return c["at"][key][design]["ratio_to_capacity"]


def r49(cell, design, level="middle", price="2026|middle"):
    """INV-49: a design's cost ratio to capacity-first at the lab's default link latency (``level``; geometric mean of the seeds run) in a re-run cell."""
    return J(M49)["cost"][cell][price][level][design]["ratio_to_capacity"]


def n49(cell, design, level="middle"):
    return J(M49)["cost"][cell][price_mid][level][design]["n_seeds"]


price_mid = "2026|middle"
STEP49 = J(M49)["step_us"]["scale-up-switch"]["middle"]


def row36(placement, preset=PRESET, model=MODEL):
    """The bracketed design point of a placement (INV-36): cost at the simulator's price rule (INV-20's basis), unloaded task latency, devices."""
    rows = [r for r in J(M36)["per_placement"] if r["model"] == model and r["preset"] == preset and r["placement"] == placement]
    if len(rows) != 1 or rows[0]["usd_per_task_rule"] is None:
        raise SystemExit(f"approaches.py: {len(rows)} usable rows for {model}/{preset}/{placement} in {M36}")
    r = rows[0]
    out = dict(r, usd_per_task=r["usd_per_task_rule"], lat=r["latency_p50_light_s"], lat_lo=None, lat_hi=None, cost_lo=None, cost_hi=None, nseeds=1)
    t3 = [x for x in J(M36)["seeds"]["tables"]["per_placement"] if (x["model"], x["preset"], x["placement"]) == (model, preset, placement) and "rule" in x]
    if t3:                                     # INV-41: the marker is the mean of three seeds; INV-44: so is its task latency (light-load run at every seed)
        rr = t3[0]["rule"]
        out.update(usd_per_task=rr["mean"], cost_lo=rr["min"], cost_hi=rr["max"], nseeds=len(rr["per_seed"]))
        lt = t3[0].get("latency_p50_light_s")
        if lt:
            out.update(lat=lt["mean"], lat_lo=lt["min"], lat_hi=lt["max"])
    return out


def kv36():
    """The KV-parking effect at three seeds (INV-41): the median is the mean of the seeds' medians."""
    return {k: dict(v, median=v["median_mean"]) for k, v in J(M36)["seeds"]["tables"]["kv_placement_effect"].items()}


def row02(system, lever="all", model="llama3-8b", preset="agent"):
    rows = [r for r in J(I2)["lever_table"] if r["model"] == model and r["system"] == system and r["lever"] == lever and r["preset"] == preset]
    if len(rows) != 1:
        raise SystemExit(f"approaches.py: {len(rows)} rows for {model}/{system}/{lever}/{preset} in {I2}")
    return rows[0]


def gain_by_system(lever):
    """The INV-06 'Energy-per-task gain by system' row of a lever: {system: fraction} parsed from the report's table."""
    md = read(S6)
    sec = md.split("## Energy-per-task gain by system", 1)[1].split("\n## ", 1)[0]
    m = re.search(r"^\| `" + re.escape(lever) + r"` \| ([+-]\d+)% \| ([+-]\d+)% \| ([+-]\d+)% \|$", sec, re.M)
    if not m:
        raise SystemExit(f"approaches.py: no row for {lever} in the energy-per-task table of {S6}")
    return dict(zip(("h100", "b200", "sram-asic"), (int(x) / 100 for x in m.groups())))


def latency_row(lever):
    """The INV-06 ranking row of a lever: (task latency, energy, cost) cells as printed."""
    m = re.search(r"^\| \d+ \| `" + re.escape(lever) + r"` \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", read(S6), re.M)
    if not m:
        raise SystemExit(f"approaches.py: no ranking row for {lever} in {S6}")
    return [x.strip() for x in m.groups()]


def D(size="70b"):
    return crossover.D(size)


# ----------------------------------------------------------------------------------------------------------------------
# The map: cost per successful task against task latency
# ----------------------------------------------------------------------------------------------------------------------
W, H, L, R, T, B = 600, 420, 62, 16, 16, 52
XMIN, XMAX = 100.0, 500.0
YMIN, YMAX = 0.05, 2.0
CLS_CLASS = {1: "c1", 2: "c2", 3: "c3", 4: "c4", 5: "c5", 6: "c6"}


def px(lat):
    return L + (lat - XMIN) / (XMAX - XMIN) * (W - L - R)


def py(cost):
    import math
    return T + (1 - (math.log(cost) - math.log(YMIN)) / (math.log(YMAX) - math.log(YMIN))) * (H - T - B)


def points():
    """Every marker of the map, from the two result files. cls is the design-bet class the design stands for."""
    p20 = D("70b")["presets"][PRESET]
    pts = [
        dict(id="spd20", cls=3, src="INV-20", solid=True, name=f"speed-first design (SRAM weights over {calc(str(p20['chips_per_instance_speed']), 'chips per instance, ' + M20)} chips, KV in HBM)", cost=p20["usd_speed"], lat=p20["lat_speed_s"]),
        dict(id="cap20", cls=4, src="INV-20", solid=True, name="capacity-first design (four HBM stacks per chip)", cost=p20["usd_capacity"], lat=p20["lat_capacity_s"]),
    ]
    for pid, cls, placement, name in (("sramonly36", 1, "sram-only", "all weights and KV in SRAM over many chips"), ("sramhbm36", 3, "sram+hbm-kv", "SRAM weights, KV in HBM, no pipeline overlap"),
                                      ("sramlp36", 5, "sram+lpddr-kv", "SRAM weights, KV in an LPDDR5X pool"), ("b20036", 4, "b200", "B200"), ("h10036", 4, "h100", "H100")):
        r = row36(placement)
        pts.append(dict(id=pid, cls=cls, src="INV-36", solid=True, name=name, cost=r["usd_per_task"], lat=r["lat"], devices=r["devices"], lo=r["cost_lo"], hi=r["cost_hi"], llo=r["lat_lo"], lhi=r["lat_hi"]))
    return pts


def map_svg():
    import math
    pts = points()
    s = [f'<svg class="chart apmap" id="ap-map" viewBox="0 0 {W} {H}" role="img" aria-label="Cost per successful task against task latency, Llama-3-70B, measured trace: each class of design bet where the lab places it">']
    # grid and axes
    for y in (0.05, 0.1, 0.2, 0.5, 1.0, 2.0):
        s.append(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{py(y):.1f}" y2="{py(y):.1f}"/><text class="lab" x="{L - 6}" y="{py(y) + 4:.1f}" text-anchor="end">${calc(f"{y:g}", "axis tick of the cost axis")}</text>')
    for x in (100, 200, 300, 400, 500):
        s.append(f'<line class="grid" x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{T}" y2="{H - B}"/><text class="lab" x="{px(x):.1f}" y="{H - B + 16}" text-anchor="middle">{calc(str(x), "axis tick of the latency axis")}</text>')
    s.append(f'<text class="lab ax" x="{(L + W - R) / 2:.1f}" y="{H - 10}" text-anchor="middle">task latency, seconds (faster to the left)</text>')
    s.append(f'<text class="lab ax" transform="translate(14 {(T + H - B) / 2:.1f}) rotate(-90)" text-anchor="middle">cost per successful task, dollars (cheaper below)</text>')
    # the two classes the lab has no point for
    s.append(f'<g class="note" data-class="2"><rect class="nbox" x="{px(225):.1f}" y="{py(1.9):.1f}" width="{px(425) - px(225):.1f}" height="44" rx="6"/>'
             f'<text class="nt" x="{px(225) + 8:.1f}" y="{py(1.9) + 17:.1f}"><tspan class="cn c2">2</tspan> hard-wired to one model:</text><text class="nt" x="{px(225) + 8:.1f}" y="{py(1.9) + 34:.1f}">not modelled, no point</text></g>')
    s.append(f'<g class="note" data-class="6"><rect class="nbox" x="{px(225):.1f}" y="{py(1.9) + 54:.1f}" width="{px(425) - px(225):.1f}" height="44" rx="6"/>'
             f'<text class="nt" x="{px(225) + 8:.1f}" y="{py(1.9) + 71:.1f}"><tspan class="cn c6">6</tspan> tiered KV outside the chip:</text><text class="nt" x="{px(225) + 8:.1f}" y="{py(1.9) + 88:.1f}">moves any point, not a point</text></g>')
    for p in pts:
        x, y = px(p["lat"]), py(p["cost"])
        if p.get("llo") is not None:          # INV-44: range of the three seeds' task latency (a horizontal line from the fastest to the slowest seed)
            s.append(f'<line class="eb" data-class="{p["cls"]}" data-id="{p["id"]}" x1="{px(p["llo"]):.1f}" x2="{px(p["lhi"]):.1f}" y1="{y:.1f}" y2="{y:.1f}" stroke="currentColor" stroke-width="2" opacity=".55"/>')
        if p.get("lo") is not None:           # range of the three seeds (a line from the cheapest to the dearest seed)
            s.append(f'<line class="eb" data-class="{p["cls"]}" data-id="{p["id"]}" x1="{x:.1f}" x2="{x:.1f}" y1="{py(p["lo"]):.1f}" y2="{py(p["hi"]):.1f}" stroke="currentColor" stroke-width="2" opacity=".55"/>')
        s.append(f'<g class="mk {"solid" if p["solid"] else "hollow"} {CLS_CLASS[p["cls"]]}" data-class="{p["cls"]}" data-id="{p["id"]}" data-src="{p["src"]}" data-cost="{p["cost"]:.6f}" data-lat="{p["lat"]:.4f}" transform="translate({x:.1f} {y:.1f})">'
                 f'<title>{escape(p["name"])}: ${calc(f"{p['cost']:.3f}", "cost per successful task, " + (M20 if p["src"] == "INV-20" else M36))} per successful task, task latency {calc(f"{p['lat']:.0f}", "task latency p50, " + (M20 if p["src"] == "INV-20" else M36))} s</title><circle r="11"/><text y="4.5" text-anchor="middle">{p["cls"]}</text></g>')
        short = {"b20036": "B200", "h10036": "H100"}.get(p["id"])
        if short:
            s.append(f'<text class="mlab" data-class="{p["cls"]}" x="{x:.1f}" y="{y + 25:.1f}" text-anchor="middle">{short}</text>')
    s.append("</svg>")
    return "".join(s)


def map_legend():
    pts = {p["id"]: p for p in points()}
    p20 = D("70b")["presets"][PRESET]
    lines = {
        1: f'SRAM-first: {escape(pts["sramonly36"]["name"])}; {n(pts["sramonly36"]["devices"], 0, M36)} devices, {usd(pts["sramonly36"]["cost"], 2, M36)} a task (INV-36).',
        2: 'Hard-wired to one model: no model in the lab, so no point.',
        3: f'Hybrid: SRAM weights with HBM for the KV. {usd(pts["spd20"]["cost"])} a task and {n(pts["spd20"]["lat"], 0, M20)} s with pipeline overlap (INV-20); {usd(pts["sramhbm36"]["cost"], 2, M36)} without it (INV-36).',
        4: f'HBM capacity-first: {usd(pts["cap20"]["cost"])} a task and {n(pts["cap20"]["lat"], 0, M20)} s (INV-20); H100 {usd(pts["h10036"]["cost"], 2, M36)} and B200 {usd(pts["b20036"]["cost"], 2, M36)} (INV-36).',
        5: f'Large DRAM: only as KV memory beside SRAM weights, {usd(pts["sramlp36"]["cost"], 2, M36)} a task (INV-36). No card with weights in DRAM.',
    }
    host = kv36()["park-host"]["median"] - 1
    lines[6] = f'Tiered KV outside the chip: a shift of any design, by {pct(host, 1, M36)} in cost at the median for host memory (INV-36), not a point.'
    assert abs(p20["usd_speed"] / p20["usd_capacity"] - p20["cost_ratio"]) < 0.2, "INV-20 preset cost ratio no longer matches its two costs"
    lines = {k: re.sub(r" \(INV-\d+\)", "", v) for k, v in lines.items()}       # the evidence ids sit in the method drawer and the figure source
    return "".join(f'<li data-cap="{k}"><span class="cn {CLS_CLASS[k]}">{k}</span> {v}</li>' for k, v in lines.items())


# ----------------------------------------------------------------------------------------------------------------------
# One task, class by class
# ----------------------------------------------------------------------------------------------------------------------
TL_MAX = 300.0
TW, TL_L, TL_R, TBH, TGAP = 620, 200, 90, 24, 12


def tl_rows():
    """Rows of the task chart: (group, class, label, parts{model, queue, tool}, extra text or None, modelled)."""
    rows = []
    for system, label in (("sram-asic", "SRAM-first: {} SRAM chips"), ("h100", "HBM: {} H100"), ("b200", "HBM: {} B200")):
        r = row02(system)
        label = label.format(calc(str(r["devices"]), "devices of the system in " + I2))
        t = r["trace"]
        es = t["energy_split_j"]
        static = es["static_mean"] / (es["static_mean"] + es["dynamic_mean"])
        rows.append(dict(group="8b", cls=1 if system == "sram-asic" else 4, label=label, system=system, model=t["model_s"]["p50"], queue=t["queue_s"]["p50"], tool=t["tool_s"]["p50"],
                         kj=t["energy_j"]["p50"] / 1000, static=static, devices=r["devices"], idle_w=J(I2)["systems"][system]["idle_w"]))
    p = D("70b")["presets"][PRESET]
    for key, cls, label in (("speed", 3, "Hybrid: SRAM + HBM KV"), ("capacity", 4, "HBM: four stacks per chip")):
        sp = p["time_split_" + key + "_s"]
        rows.append(dict(group="70b", cls=cls, label=label, system=key, model=sp["prefill"] + sp["decode"], queue=sp["queue"], tool=sp["tool"], kj=None, static=None))
    return rows


def tl_svg():
    rows = tl_rows()
    groups = {"8b": "Small model (8B), assumed coding agent, every lever on, median task (INV-02)", "70b": "70B model, real agent sessions (measured trace), light load (INV-20)"}
    nm = [("none2", 2, "Hard-wired to one model: not modelled"), ("none5", 5, "Large DRAM: partly modelled, as the KV tier only"), ("none6", 6, "Tiered KV: the wait is unchanged, the KV leaves the chip")]
    x0, x1 = TL_L, TW - TL_R
    sc = (x1 - x0) / TL_MAX
    y = 8
    s = [f'<svg class="chart sbar aptl" id="ap-tl" data-x0="{x0}" data-x1="{x1}" data-max="{TL_MAX:g}" viewBox="0 0 {TW} {{HH}}" role="img" aria-label="One agent task, drawn for each class: model work, queueing and tool wait on a common seconds scale">']
    s.append(f'<defs><clipPath id="ap-tl-clip"><rect id="ap-tl-clip-r" x="0" y="0" width="{TW}" height="{{HH}}"/></clipPath>'
             '<pattern id="ap-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" class="hbg"/><line x1="0" y1="0" x2="0" y2="6" class="hln"/></pattern></defs>')
    for t in range(0, int(TL_MAX) + 1, 50):
        s.append(f'<line class="grid" x1="{x0 + t * sc:.1f}" x2="{x0 + t * sc:.1f}" y1="0" y2="{{AXY}}"/>')
    bars = []
    last_group = None
    for r in rows:
        if r["group"] != last_group:
            last_group = r["group"]
            s.append(f'<text class="gt" x="4" y="{y + 12}">{groups[r["group"]]}</text>')
            y += 22
        total = r["model"] + r["queue"] + r["tool"]
        label = f'<tspan class="cn {CLS_CLASS[r["cls"]]}">{r["cls"]}</tspan> {r["label"]}'
        s.append(f'<text class="rl" x="{x0 - 8}" y="{y + TBH / 2 + 4}" text-anchor="end">{label}</text>')
        xx = x0
        g = [f'<g class="tlrow" data-class="{r["cls"]}" data-system="{r["system"]}" data-model="{r["model"]:.4f}" data-queue="{r["queue"]:.4f}" data-tool="{r["tool"]:.4f}">']
        for key, cls, nm_ in (("model", "dec", "model work"), ("queue", "que", "queueing"), ("tool", "tool", "tool wait")):
            w = r[key] * sc
            g.append(f'<rect class="seg {cls}" x="{xx:.1f}" y="{y}" width="{max(w, 0.6):.1f}" height="{TBH}"><title>{nm_}: {calc(f"{r[key]:.1f}", "seconds of one part of a task, " + (I2 if r["group"] == "8b" else M20))} s</title></rect>')
            if r["static"] is not None and key == "tool":
                g.append(f'<rect class="seg stat" x="{xx:.1f}" y="{y + TBH - 7}" width="{w:.1f}" height="7"><title>static power drawn through the wait: {calc(f"{r['static'] * 100:.0f}", "static share of task energy, " + I2)}% of the task\'s energy</title></rect>')
            xx += w
        g.append("</g>")
        bars.append("".join(g))
        extra = f'{n(total, 0, "sum of the three parts")} s'
        s.append(f'<text class="val" x="{xx + 6:.1f}" y="{y + TBH / 2 + 4}">{extra}</text>')
        if r["kj"] is not None:
            s.append(f'<text class="sub" x="{x0}" y="{y + TBH + 11}">{calc(f"{r["kj"]:.1f}", "energy per task, " + I2)} kJ a task, {calc(f"{r["static"] * 100:.0f}", "static share of the task energy, " + I2)}% of it static power</text>')
            y += TBH + 22
        else:
            y += TBH + TGAP
    y += 6
    s.append(f'<text class="gt" x="4" y="{y + 12}">No model of the whole class in the lab</text>')
    y += 22
    for pid, cls, text in nm:
        s.append(f'<text class="rl" x="{x0 - 8}" y="{y + TBH / 2 + 4}" text-anchor="end"><tspan class="cn {CLS_CLASS[cls]}">{cls}</tspan> {text.split(":")[0]}</text>')
        s.append(f'<g class="tlrow none" data-class="{cls}"><rect class="nobar" x="{x0}" y="{y}" width="{x1 - x0}" height="{TBH}" rx="4"/><text class="nt" x="{x0 + 8}" y="{y + TBH / 2 + 4}">{text.split(": ", 1)[1]}</text></g>')
        y += TBH + TGAP
    axy = y
    for t in range(0, int(TL_MAX) + 1, 50):
        s.append(f'<text class="lab" x="{x0 + t * sc:.1f}" y="{axy + 14}" text-anchor="middle">{calc(str(t), "time axis tick")}</text>')
    s.append(f'<text class="lab ax" x="{(x0 + x1) / 2:.1f}" y="{axy + 32}" text-anchor="middle">seconds into the task</text>')
    s.append('<g clip-path="url(#ap-tl-clip)" id="ap-tl-bars">' + "".join(bars) + "</g>")
    s.append(f'<line id="ap-tl-now" class="cursor" x1="{x1}" x2="{x1}" y1="0" y2="{axy}"/>')
    hh = axy + 40
    s.append("</svg>")
    return "".join(s).replace("{HH}", str(hh)).replace("{AXY}", str(axy)), rows


def tl_figure():
    svg, rows = tl_svg()
    legend = ('<p class="legend sblegend"><span><span class="sw seg dec"></span> model work (prefill and decode)</span><span><span class="sw seg que"></span> queueing</span>'
              '<span><span class="sw seg tool"></span> tool wait</span><span><span class="sw seg stat"></span> static power drawn through the wait</span></p>')
    ctl = ('<div class="controls apctl" role="group" aria-label="Task chart controls"><button type="button" class="play" id="ap-tl-play" aria-pressed="false">Play</button>'
           '<button type="button" id="ap-tl-reset">Show all</button>'
           '<label class="sr" for="ap-tl-t">Seconds into the task</label><input type="range" id="ap-tl-t" min="0" max="1000" value="1000" aria-describedby="ap-tl-out"><output class="fcount" id="ap-tl-out" for="ap-tl-t"></output></div>')
    r2 = {r["system"]: r for r in rows if r["group"] == "8b"}
    src = (f'<p class="src">{tag("R4")} {blob(I2)}: median of each part of a task, small model (8B), assumed coding agent, all levers on; INV-20 ({blob(M20)}): time split along the critical path, Llama-3-70B, measured trace, light load. '
           f'The tool wait is the same on every design in a group; the bar is the sum of the three medians.</p>')
    return (f'<figure class="fig"><figcaption><b>One agent task, one bar per class: model work, queueing and tool wait</b></figcaption>{ctl}'
            f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="One agent task for each class, scrolls sideways on a narrow screen">{svg}</div>{legend}{src}</figure>'), rows


# ----------------------------------------------------------------------------------------------------------------------
# The six classes
# ----------------------------------------------------------------------------------------------------------------------
JT = '<span class="jt">judgement</span>'


def classes():
    p = D("70b")["presets"][PRESET]
    s20 = D("70b")["summary"]
    s20_8 = D("8b")["summary"]
    host, lp = kv36()["park-host"], kv36()["park-lpddr"]
    sram_only = row36("sram-only")
    hbm4 = row36("hbm-4")
    sram_h = row36("sram+hbm-kv")
    sram_l = row36("sram+lpddr-kv")
    b200, h100 = row36("b200"), row36("h100")
    dram2 = arch.sens36("DRAM cost x2")  # mean of three seeds per cell, as on the memory hierarchy page
    r_sram, r_h100 = row02("sram-asic"), row02("h100")
    g_idle = gain_by_system("idle-gate")
    g_dis = gain_by_system("disagg")
    dis = latency_row("disagg")
    dis_lat = int(re.match(r"([+-]\d+)%", dis[0]).group(1))
    assert dis_lat < 0, "INV-06: disaggregation no longer loses task latency; the text needs rewording"
    cl = []

    # 1
    cl.append(dict(
        n=1, name="SRAM-first or wafer-scale", status="R4", head="modelled as many small SRAM chips; a wafer is not",
        opt="Speed for one user: every weight (and the KV) sits in on-chip SRAM, so a decoded token never waits for DRAM.",
        place=(f'On the illustrative SRAM chip design (simulated) (small model (8B), assumed coding agent, every lever on) a user decodes at {n(r_sram["tok_s_user_p50"], 0, I2)} tokens a second against {n(r_h100["tok_s_user_p50"], 0, I2)} on an H100 '
               f'({times(r_sram["tok_s_user_p50"] / r_h100["tok_s_user_p50"], 1, I2)}), yet a task costs {usd(r_sram["trace"]["usd_per_successful_task"], 3, I2)} against {usd(r_h100["trace"]["usd_per_successful_task"], 3, I2)} because '
               f'{n(r_sram["trace"]["tool_s"]["p50"], 0, I2)} s of its {n(r_sram["trace"]["latency_s"]["p50"], 0, I2)} s are tool waiting ({tag("R4")}, INV-02, {blob(I2)}). '
               f'At 70B with all weights and KV in SRAM over {n(sram_only["devices"], 0, M36)} chips the task cost {usd(sram_only["usd_per_task"], 2, M36)} against {usd(hbm4["usd_per_task"], 2, M36)} for the four-stack chip, {n(sram_only["lat"], 0, M36)} s against {n(hbm4["lat"], 0, M36)} s ({tag("R4")}, INV-36, mean of three seeds, measured capacity; the SRAM cost is a floor on what pipelining could save, because the simulator does not overlap pipeline stages).'),
        need=(f'In the lab\'s map the faster design is dearer in every cell at the simulator\'s price rule and at 2026 middle memory prices ({repriced.c(str(repriced.facts()["n_hi"]))} of {repriced.c("36")} at HBM spot price), and for short interactive turns of a 70B model, where a person waits for the first token, it is cheaper ({entrant.exc_mid()} the cost at 2026 middle prices, {entrant.fx(entrant.facts24()["f10"]["cost_ratio"])} at the simulator\'s rule, INV-24, an assumed 10 s for a first call); so it wins where someone is waiting: the break-even value of time is {crossover.dol(s20["v_star_min"])} to {crossover.dol(s20["v_star_max"])} an hour at 70B (INV-20). '
              f'It needs its cluster kept full ({n(s20["in_progress_speed_min"], 0)} to {n(s20["in_progress_speed_max"], 0)} sessions in progress, against {n(s20["in_progress_capacity_min"], 0)} to {n(s20["in_progress_capacity_max"], 0)} for the capacity-first chip) and low static power through waits: idle gating saves '
              f'{pct(g_idle["sram-asic"])} of a task\'s energy on the SRAM chip and {pct(g_idle["h100"])} on an H100 (INV-06); the one GPU measured, an L4, idled at {quote(MD4, "28.8 to 32.9 W")} with the model loaded (INV-04b). {JT}'),
        no=("A wafer-scale part: the lab's family is many 1 GiB chips on a chip-to-chip link, so the on-wafer fabric, defect handling and power delivery are not modelled. Pipeline overlap is only partly tested (INV-10, INV-18). "
            "A wafer holding several models, or weights streamed in from outside, is not modelled."),
    ))
    # 2
    cl.append(dict(
        n=2, name="Model-specific or hard-wired", status=None, head="no device model in the lab",
        opt="The lowest energy and latency for one model family, by fixing it in silicon.",
        place=("The lab has no model of a device fixed to one model: its cost model takes the model's weights and KV as inputs, and no result here prices a fixed model's lifetime. "
               f'The nearest evidence is on model change: with the KV per token shrunk to 1/16 of dense at one cell the speed-first design stays dearer ({blob(M20)}, KV ladder), '
               f'which says how much a change of model family could move the answer, not what a fixed device costs. {JT}'),
        need=("It would need the model to stay in use for the life of the part, and an answer to how often agent workloads change the model family; no result here measures either. " + JT),
        no="Everything about the class: a fixed-function device model, its tool-wait power, its life against model releases, and its cost per task.",
    ))
    # 3
    cl.append(dict(
        n=3, name="Hybrid split", status="R4", head="modelled in part: SRAM and HBM together, not different parts for prefill and decode",
        opt="Speed in decode from SRAM, with HBM kept for the context and KV, and prefill on a part built for it.",
        place=(f'The lab\'s speed-first design (SRAM weights over {n(p["chips_per_instance_speed"], 0)} chips per instance, KV in HBM) costs {usd(p["usd_speed"])} a task against {usd(p["usd_capacity"])} for capacity-first on the measured trace, '
               f'{times(p["cost_ratio"], 1)} dearer, and finishes the task {pct(1 - p["latency_ratio"])} sooner at light load ({tag("R4")}, INV-20). Over all {n(s20["cells"])} cells of the 70B map the gap is {times(s20["cost_ratio_min"], 1)} to {times(s20["cost_ratio_max"], 0)} dearer at the simulator\'s rule ({repriced.c(repriced.xr(repriced.facts()["mid"]["ratio_min"]))} to {repriced.c(repriced.xr(repriced.facts()["mid"]["ratio_max"]))} at 2026 middle memory prices) and the tasks are always faster. '
               f'Those ratios are at the simulator\'s earlier link latency of {calc("5", "the simulator\'s earlier default per ring step, microseconds")} microseconds a ring step; at the default of INV-49 ({calc(f"{STEP49:g}", M49)} microseconds a step, a measured all-reduce) and 16-bit weights the coding corner is {times(r49("70B shape t=0, 2% tool share", "speed"), 2, M49)} and the measured trace {times(r49("70B `agent-measured` preset", "speed"), 2, M49)} of capacity-first, and the reasoning corner {times(r49("70B shape t=1, 2% tool share", "speed"), 1, M49)} ({tag("R4")}, INV-49; the other map cells have no run at this default). '
               f'Splitting prefill from decode on identical devices made the median agent task {calc(f"{-dis_lat}%", "INV-06 ranking row of disagg, " + S6)} slower (geometric mean over 12 cells; {tag("R4")}, INV-06, rank 23; the screen marks it not robust, because the sign changes in some scenarios).'),
        need=(f'INV-48 sized the same chip by SRAM capacity ({n(J(M48)["chips"]["hyb-hbm1"]["70b"], 0, M48)} chips at 70B instead of {n(J(M48)["chips"]["speed"]["70b"], 0, M48)}) and varied its KV tier. At the default link latency of INV-49 ({calc(f"{STEP49:g}", M49)} microseconds a ring step) the hybrid with one HBM stack and 16-bit weights is {times(r49("70B shape t=0, 2% tool share", "hyb-hbm1"), 2, M49)} of capacity-first in the 70B coding corner at 2% tool share ({n49("70B shape t=0, 2% tool share", "hyb-hbm1")} seeds), {times(r49("70B shape t=0, 90% tool share", "hyb-hbm1"), 2, M49)} at 90% and {times(r49("70B `agent-measured` preset", "hyb-hbm1"), 2, M49)} on the measured trace; the 70B reasoning corner stays {times(r49("70B shape t=1, 2% tool share", "hyb-hbm1"), 1, M49)}. '
              f'At 5 microseconds a step it was {times(r48("70B shape t=0, 2% tool share", "hyb-hbm1"), 2, M48)} at 2% and {times(r48("70B shape t=0, 90% tool share", "hyb-hbm1"), 2, M48)} at 90%, and {times(r48("70B shape t=0, 90% tool share", "hyb-hbm2"), 2, M48)} at 90% with two HBM stacks: KV capacity per chip, not bandwidth, decided that corner (R4, INV-49, INV-48). '
              f'To win on cost it must run its decode part nearly full of sessions and put prefill where the prefix cache is: the split lost on identical devices because agent calls reuse a long cached prefix. '
              f'A cost win also needs a price per hour far under the lab\'s rule: parity at {pct(s20["parity_price_fraction_min"])} to {pct(s20["parity_price_fraction_max"])} of it. {JT}'),
        no="Prefill on a different kind of device from decode (the lab splits identical devices only); a link between the two parts other than the lab's one preset; the HBM part's own cost and supply.",
    ))
    # 4
    cl.append(dict(
        n=4, name="HBM capacity-first", status="R4", head="modelled; the reference",
        opt="Cost per task: weights and KV in HBM, many sessions per chip, the GPU as the baseline.",
        place=(f'In the lab\'s map the four-stack capacity-first design is the cheaper one in all {n(s20["cost_capacity_wins"])} of {n(s20["cells"])} 70B cells and all {n(s20_8["cost_capacity_wins"])} 8B cells run, by {times(s20["cost_ratio_min"], 1)} to {times(s20["cost_ratio_max"], 0)} (INV-20, {tag("R4")}). '
               f'On the measured trace it costs {usd(p["usd_capacity"])} a task with {n(p["in_progress_capacity"], 0)} sessions in progress (INV-20, two seeds; INV-36\'s three-seed mean for the same chip is higher, and a speed-first over capacity-first cost ratio moves by up to 28% between seeds, INV-19). Against an H100 and a B200 on the same trace the mean of three seeds gave {usd(hbm4["usd_per_task"], 3, M36)} for the four-stack chip against {usd(h100["usd_per_task"], 3, M36)} and {usd(b200["usd_per_task"], 3, M36)} '
               f'(INV-36): at 70B the B200 is the cheaper of the three; on the dense `agent` preset the bracketed probe gives the four-stack chip {quote(MD19, "$0.0554")} and the B200 {quote(MD19, "$0.0613")} a task, within seed noise (INV-19). The cost lead over the GPUs does not hold for short interactive turns of a 70B model, where capacity-first cannot meet a 2 s first token and speed-first costs {entrant.fx(entrant.facts24()["f10"]["cost_ratio"])} as much at the simulator\'s price rule ({entrant.exc_mid()} at 2026 middle memory prices) (INV-24, {tag("R4")}).'),
        need=(f'Any cost lead over the GPUs rests on an assumed price rule: with DRAM cost doubled the four-stack chip is {pct(min(dram2), 0, M36)} to {pct(max(dram2), 0, M36)} dearer than the best GPU in every cell (INV-36); to hold a lead, a design needs the most sessions per chip that meet the latency target, '
              f'which is set by HBM capacity for KV. {JT}'),
        no="Real HBM prices and supply; a GPU baseline measured at agent scale (the lab has one small GPU, an L4, for mechanisms only, INV-04b); the price per hour is a rule, not a quote.",
    ))
    # 5
    cl.append(dict(
        n=5, name="Large-DRAM capacity-first", status="R4", head="partly: LPDDR as a KV tier, not as the weight store",
        opt="Memory per card: LPDDR or stacked DRAM in the hundreds of gigabytes, KV pools shared over CXL or similar.",
        place=(f'The lab\'s device family has an LPDDR5X pool of {quote(MD8, "64 GB, 0.6 TB/s")} against {quote(MD8, "96 GB, 4.8 TB/s")} for four HBM stacks (INV-08), used for KV beside SRAM weights: {usd(sram_l["usd_per_task"], 2, M36)} a task against {usd(sram_h["usd_per_task"], 2, M36)} with HBM for the KV on the measured trace (INV-36) ({tag("R4")}). '
               f'As a local parking tier it changed cost by a median {pct(lp["median"] - 1, 1, M36)} over {n(lp["pairs"], 0, M36)} matched pairs (INV-36).'),
        need=(f'Its bandwidth per chip is one eighth of four HBM stacks ({calc("0.6", MD8)} against {calc("4.8", MD8)} TB/s), so it must win by holding many sessions per card and by the KV tier, not by speed. {JT}'),
        no="A card with the weights in LPDDR; stacked DRAM; a CXL pool and its latency; the pool's price (the lab's price rule has one LPDDR term and no source)."))
    # 6
    cl.append(dict(
        n=6, name="Tiered KV outside the accelerator", status="R4", head="modelled to host memory and LPDDR; DPU-attached and storage tiers are not",
        opt="Parked context leaves the chip during a tool wait, so a chip serves more sessions than its memory holds.",
        place=(f'Parking the KV to host memory over PCIe Gen5 changed cost per task by a median {pct(host["median"] - 1, 1, M36)} ({n(host["pairs"], 0, M36)} matched pairs, range {pct(host["min"] - 1, 0, M36)} to {pct(host["max"] - 1, 0, M36)}; {tag("R4")}, INV-36). '
               f'On the measured trace, {quote(MD2, "pinning gives only -20% while swapping gives -51%")} in task latency (INV-02), and the swap lever is not robust across INV-06\'s cells.'),
        need=(f'The resume must be cheaper than recomputing the prefix: {quote(MD2, "171 of 289 kept contexts were dropped to make room")} on 70B with four H100s, so most resumes recomputed. A faster tier helps only if the wait is long and the context is large. {JT}'),
        no="A DPU-attached tier or storage; link contention (the lab gives each chip its own link and unlimited host memory); the tier's cost and power; park-and-resume measured on a board (REQ-INV not yet run)."))
    return cl


# ----------------------------------------------------------------------------------------------------------------------
# What to ask a vendor
# ----------------------------------------------------------------------------------------------------------------------
def questions():
    s20 = D("70b")["summary"]
    shapes = D("70b")["shape"]
    coding, reason = shapes[0], shapes[-1]
    h100, sram = row02("h100"), row02("sram-asic")
    ten = lambda r: r["devices"] * J(I2)["systems"][r["system"]]["idle_w"] * 10 / 1000       # noqa: E731  kJ over a 10 s wait
    host = kv36()["park-host"]["median"] - 1
    eff = J(I2)["effects"]["llama3-8b|h100|agent"]["prefix"]["trace.usd_per_success"]
    g = gain_by_system("idle-gate")
    return [
        ("Sessions in flight behind the cost per task?",
         f'Speed-first only keeps its quoted cost if it serves {n(s20["in_progress_speed_min"], 0)} to {n(s20["in_progress_speed_max"], 0)} sessions at once (capacity-first: {n(s20["in_progress_capacity_min"], 0)} to {n(s20["in_progress_capacity_max"], 0)}), so ask how many simultaneous sessions the quoted cost assumes (R4, INV-20).'),
        ("Which workload shape does the claim assume?",
         f'The gap is {times(coding["cost_ratio_min"], 1)} to {times(coding["cost_ratio_max"], 1)} in the coding corner on the map\'s instance model (2.1x to 6.5x on INV-21\'s per-stage model), {times(reason["cost_ratio_min"], 0)} to {times(reason["cost_ratio_max"], 0)} in the reasoning corner (R4, INV-20).'),
        ("Power during a 10 s tool wait?",
         f'Gating the idle chips saves {pct(g["sram-asic"])} of task energy on the SRAM chip and {pct(g["h100"])} on an H100; during a 10 s wait the chips use {n(ten(sram), 1, I2)} kJ on {sram["devices"]} SRAM chips and {n(ten(h100), 1, I2)} kJ on {h100["devices"]} H100 (assumed idle watts) (R4: INV-02, INV-06).'),
        ("Where does parked KV live, and what does resume cost?",
         f'Host memory added a median {pct(host, 1, M36)} to cost; on 70B most resumes recomputed (R4: INV-36, INV-02).'),
        ("Is prefix reuse supported across tool waits?",
         f'{quote(MD3, "98.5%")} of interactive input is cached prefix (trace: INV-03); caching cut cost per task by {pct(-eff)} on one 8B configuration (R4: INV-02), and by 50% over twelve cells of the simulation study (INV-06).'),
        ("Draft head or lookup drafter?",
         f'An n-gram lookup accepted {quote(MD4, "62%")}, cutting energy {quote(MD4, "25% to 33%")}; the draft-head prediction had the wrong sign, but the L4\'s 1B model repeated itself on synthetic prompts (R1-GPU: INV-04b); on real agent turns acceptance is lower (2.79 tokens against 3.80, INV-22c).'),
    ]


# ----------------------------------------------------------------------------------------------------------------------
# The page
# ----------------------------------------------------------------------------------------------------------------------
def class_drawer(c):
    st = tag(c["status"]) if c["status"] else '<span class="mtag rn">not modelled</span>'
    return (f'<details class="drawer classd" id="class-{c["n"]}"><summary><span class="cn {CLS_CLASS[c["n"]]}">{c["n"]}</span> <b>{escape(c["name"])}</b> {st} <span class="chead">{escape(c["head"])}</span></summary>'
            f'<dl class="rec"><dt>What it optimises</dt><dd>{c["opt"]}</dd><dt>Where the lab puts it</dt><dd>{c["place"]}</dd>'
            f'<dt>What it needs to win on agent work</dt><dd>{c["need"]}</dd><dt>What the lab has not tested</dt><dd>{c["no"]}</dd></dl></details>')


def question_cards():
    items = "".join(f'<li class="lcard qcard"><b>{escape(q)}</b><span class="lshort">{a}</span></li>' for q, a in questions())
    return f'<ul class="lgrid qgrid">{items}</ul>'


def method_drawer():
    return (f'<details class="drawer" id="method-approaches"><summary>How the classes were placed, and what the page does not claim</summary>'
            f'<p><b>Classes, not companies.</b> A class is a design bet (where the weights and the KV live, and what the chip is built to be fast at). The lab models a device family, not any real part: its numbers describe the bet under the lab\'s assumptions, and no real product is placed.</p>'
            f'<p><b>Two sets of markers.</b> Every marker is a measured capacity (INV-19\'s bracketing probe: the most sessions that meet the latency target, a run on each side) and the task latency of the unloaded system, at the lab\'s price rule. '
            f'The two INV-20 markers ({blob(M20)}) are the means of two seeds; the others ({blob(M36)}) are the means of three seeds (the short vertical line through a marker spans the seed with the lowest cost to the seed with the highest), with the task latency of the unloaded system also the mean of three seeds (the short horizontal line spans the fastest to the slowest seed). A session count near the threshold can flip between seeds and a bracket is up to 12% wide, so a gap under about 12% between two markers is not a finding. {tag("R4")}</p>'
            f'<p><b>Judgement.</b> A line marked judgement is the page\'s reading of the lab\'s numbers, not a result. The lab\'s cost rests on an assumed price per hour for every device ({quote(MD8, "an assumption, no source")}), '
            f'the workload is one author\'s coding agent plus assumed traces, and nothing here was measured on a chip or at agent scale on a GPU ({tag("R4")}).</p>'
            f'<p><b>Sources.</b> {blob(M20)}, {blob(M36)}, {blob(M8)}, {blob(I2)}, {blob(S6)}, {blob(MD2)}, {blob(MD4)}, {blob(MD3)}, {blob(MD19)}.</p></details>')


def body():
    p = D("70b")["presets"][PRESET]
    cls = classes()
    fig_map = (f'<figure class="fig"><figcaption><b>The speed-first (SRAM) design finishes sooner but costs more per task</b></figcaption>'
               f'<div class="controls apctl" role="group" aria-label="Map reveal controls"><button type="button" class="play" id="ap-play" aria-pressed="false">Play</button><button type="button" id="ap-step">Step</button><button type="button" id="ap-all">Show all</button>'
               f'<span class="fcount" id="ap-count">6 of 6 classes shown</span></div>'
               f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="Map of the field, scrolls sideways on a narrow screen">{map_svg()}</div>'
               f'<ol class="apleg" id="ap-leg">{map_legend()}</ol>'
               f'<p class="legend xleg"><span><span class="sw mks"></span> solid: mean of three simulation runs, line: their spread; other markers: single runs</span></p>'
               f'<p class="src">{tag("R4")} Cost per successful task against median task time; 70B model, real agent sessions, light load. Nothing was measured on a chip. Sources: {blob(M20, 'crossover map')}, {blob(M36, 'bracketed run')}.</p></figure>')
    fig_tl, rows = tl_figure()
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/#architect">Design decisions</a> 3, 4, 6, 8, 12</p>'
            '<h1>Approaches in the field</h1>'
            '<p class="lead">Six classes of design bet for agentic inference, placed on this lab\'s own simulated results. Classes, not companies; where the lab has no model, the page says so.</p>'
            '<nav class="lnav" aria-label="Other pages"><a href="/levers/speed-vs-capacity">Speed-first or capacity-first →</a><a href="/proposals">Systems to build →</a></nav></div></section>')
    sec_map = (f'<section id="map"><div class="wrap"><h2>1. The field on one map</h2>'
               f'<p>Each class sits where the lab\'s simulations put it. {n(sum(1 for c in cls if c["status"] and "partly" not in c["head"] and "in part" not in c["head"]), 0, "count of classes with a model, from the class list")} have a model, '
               f'{n(sum(1 for c in cls if c["status"] and ("partly" in c["head"] or "in part" in c["head"])), 0, "count of classes with a partial model, from the class list")} have part of one, and one has none.</p>{fig_map}</div></section>')
    shares8 = [r["tool"] / (r["model"] + r["queue"] + r["tool"]) for r in rows if r["group"] == "8b"]
    shares70 = [r["tool"] / (r["model"] + r["queue"] + r["tool"]) for r in rows if r["group"] == "70b"]
    sec_tl = (f'<section id="task"><div class="wrap"><h2>2. One task, six bets</h2>'
              f'<p>Waiting is {pct(min(shares8))} to {pct(max(shares8))} of the 8B task and {pct(min(shares70))} to {pct(max(shares70))} of the 70B task on real agent sessions. Faster model work shortens only the rest, while idle power runs through every wait.</p>{fig_tl}</div></section>')
    sec_cl = (f'<section id="classes"><div class="wrap"><h2>3. The six classes</h2><p>Each class: what it optimises, where the lab places it, what it needs, what is untested.</p>'
              + "".join(class_drawer(c) for c in cls) + refs.panel_drawer("approaches") + '</div></section>')
    sec_q = (f'<section id="ask"><div class="wrap"><h2>4. What to ask a vendor</h2><p>Each question comes with the lab result that makes it matter.</p>{question_cards()}{method_drawer()}</div></section>')
    html = hero + sec_map + sec_tl + sec_cl + sec_q
    check_map(html)
    arch.PARTS.append(("approaches page", html))
    return html


def check_map(html):
    """Assert that the SVGs drew what the JSON says: every marker's cost and latency, every bar's three parts."""
    seen = 0
    pts = {p["id"]: p for p in points()}
    for m in re.finditer(r'<g class="mk [^"]*" data-class="(\d)" data-id="([^"]+)" data-src="([^"]+)" data-cost="([^"]+)" data-lat="([^"]+)"', html):
        cls, pid, src, cost, lat = m.groups()
        p = pts[pid]
        assert int(cls) == p["cls"] and src == p["src"] and abs(float(cost) - p["cost"]) < 1e-5 and abs(float(lat) - p["lat"]) < 1e-3, f"approaches map: marker {pid} differs from its JSON"
        seen += 1
    assert seen == len(pts), f"approaches map: {seen} markers drawn, {len(pts)} expected"
    rows = {(r["group"], r["system"]): r for r in tl_rows()}
    got = 0
    for m in re.finditer(r'<g class="tlrow" data-class="(\d)" data-system="([^"]+)" data-model="([^"]+)" data-queue="([^"]+)" data-tool="([^"]+)"', html):
        cls, system, a, b, c = m.groups()
        r = next(r for r in tl_rows() if r["system"] == system and r["cls"] == int(cls))
        assert abs(float(a) - r["model"]) < 1e-3 and abs(float(b) - r["queue"]) < 1e-3 and abs(float(c) - r["tool"]) < 1e-3, f"approaches task chart: row {system} differs from its JSON"
        got += 1
    assert got == len(tl_rows()), f"approaches task chart: {got} rows drawn, {len(tl_rows())} expected"


def entry():
    return ("Approaches in the field: Inference Architecture Lab",
            "Six classes of design bet for agentic inference, compared without naming companies and placed on the lab's own simulated results: a map, one task drawn for each class, and six questions to ask a vendor.",
            body(), False)
