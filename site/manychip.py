"""Many chips joined by fast links (INV-47b, INV-48, INV-49, INV-51, INV-50 when it lands): the page /many-chips.

The page follows the site's lead pattern (APPEAL-FIX-3, 8 Dec): headline, a short answer, five key rows, one hero chart (hardware cost per task against capacity-first,
with a phone drawing), then closed drawers with plain labels: why the model is split (the token walk), how link time sets one user's speed, cost by workload and where the
weights live, why a builder would prefer capacity-first, what it needs from the hardware, prefill and decode (the hand-off animation and the dataflow sketch), what is not
known, and a Sources drawer that holds every results-file path the chart captions used to carry. Every figure is
read from the results JSON and registered through `arch.calc`, so the number trace covers it, and the link basis (microseconds a ring step)
stands beside every cost or speed. Nothing here is simulated or measured by this file.

  entry()   the page: (title, description, body, script)

Sources: inv47b_step_trace.json (where one token's time goes), inv49_link_latency_default.json (the evidenced link default and the costs at it),
inv48_hybrid_sram_kv.json (the hybrid and its KV tier), inv51_multichip_external_ram.json (weights in DRAM on each chip), links_arithmetic.json
(the all-reduce count), inv50_*.json (disaggregation, read at build time if present), the screening table (chunked prefill, same-device split)
and inv03_trace_stats.json (the size of a tool result). Standard library only.
"""
import costdef
import glob
import json
import math
import os
from html import escape

import anim
import editorial
from arch import J, blob, calc, tag
from charts import wrap
from mdlite import ROOT, inline

INV = "results/investigation"
J47, M47 = f"{INV}/inv47b_step_trace.json", f"{INV}/inv47b_step_trace.md"
J49, M49 = f"{INV}/inv49_link_latency_default.json", f"{INV}/inv49_link_latency_default.md"
J48, M48 = f"{INV}/inv48_hybrid_sram_kv.json", f"{INV}/inv48_hybrid_sram_kv.md"
J51, M51 = f"{INV}/inv51_multichip_external_ram.json", f"{INV}/inv51_multichip_external_ram.md"
J52, M52 = f"{INV}/inv52_sram_fp8.json", f"{INV}/inv52_sram_fp8.md"
J54, M54 = f"{INV}/inv54_4bit_weights.json", f"{INV}/inv54_4bit_weights.md"
J53, M53 = f"{INV}/inv53_speculative.json", f"{INV}/inv53_speculative.md"
JL, ML = f"{INV}/links_arithmetic.json", f"{INV}/links_arithmetic.md"
J03 = f"{INV}/inv03_trace_stats.json"
DER = '<span class="mtag rn" title="Arithmetic on the lab\'s inputs and published link figures; nothing is simulated or measured here">derived</span>'
PROP = '<span class="jt">design proposal</span>'

# the five workloads, in the order of the table: (label, INV-49 cell, INV-51 cell, short name)
CELLS = [("Coding agent, short tool waits (70B)", "70B shape t=0, 2% tool share", "70B shape t=0, 2% tool share", "coding"),
         ("Agents mostly waiting on tools (90%) (70B)", "70B shape t=0, 90% tool share", "70B shape t=0, 90% tool share", "coding90"),
         ("Real agent sessions (measured trace) (70B)", "70B `agent-measured` preset", "70B `agent-measured` preset", "measured"),
         ("Reasoning: long answers (70B)", "70B shape t=1, 2% tool share", "70B shape t=1, 2% tool share", "reasoning"),
         ("Small model (8B), coding agent", "8B shape t=0, 2% tool share", "8B shape t=0, 2% tool share", "8b")]
NOISE = 0.28


def P(text):
    """A paragraph or list text: every number in it is registered as read from the results files named on the page."""
    return calc(text, "read from the results JSON named in the page's drawers (INV-47b, INV-48, INV-49, INV-51, INV-03, links arithmetic)")


def g(term, text):
    return f'<a href="/glossary#g-{term}">{text}</a>'


BG = {'split': [('Parallelism', 'https://llm-inference-explained.vercel.app/learn/09-parallelism'), ('Tensor, pipeline and expert parallelism', 'https://inference-tradeoffs-explained.vercel.app/learn/08-tp-pp-ep')], 'link': [('The KV cache', 'https://llm-inference-explained.vercel.app/learn/02-kv-cache'), ('The roofline', 'https://llm-inference-explained.vercel.app/learn/03-roofline'), ('Batching', 'https://llm-inference-explained.vercel.app/learn/04-batching')], 'cost': [('Power and energy', 'https://inference-tradeoffs-explained.vercel.app/learn/11-power-and-energy'), ('Hardware and cost', 'https://inference-tradeoffs-explained.vercel.app/learn/12-hardware-and-cost')], 'pd': [('Why disaggregate', 'https://llm-inference-explained.vercel.app/learn/11-why-disaggregate'), ('Moving the KV cache', 'https://llm-inference-explained.vercel.app/learn/12-moving-the-kv-cache'), ('Disaggregation', 'https://inference-tradeoffs-explained.vercel.app/learn/04-disaggregation'), ('Heterogeneous pools', 'https://inference-tradeoffs-explained.vercel.app/learn/05-heterogeneous-pools'), ('KV hand-off and compression', 'https://inference-tradeoffs-explained.vercel.app/learn/06-kv-handoff-and-compression'), ('Batching and chunked prefill', 'https://inference-tradeoffs-explained.vercel.app/learn/01-batching-and-chunked-prefill')]}


def bg(key):
    return '<p class="src bg">Background, step by step: ' + " \u00b7 ".join(f'<a href="{u}">{t}</a>' for t, u in BG[key]) + ".</p>"


def fx(x, nd=2):
    return f"{x:.{nd}f}x" if x < 10 else f"{x:.1f}x" if x < 100 else f"{x:.0f}x"


# ------------------------------------------------------------------------------------------------ data


def share_waiting(T, d, us):
    """Share of one session's time per token spent waiting on link latency when the ring step is `us` microseconds (INV-47b's terms: the all-reduce
    latency term is linear in the step, everything else is unchanged)."""
    t = T["terms"][f"70b/{d}"]
    ar5, step5 = t["allreduce_latency_ms"], t["step_mixed_ms"]
    ar = ar5 * us / t["link_latency_us"]
    return ar / (step5 - ar5 + ar)


def sram_precision():
    """The SRAM-weights designs (INV-48, INV-49, INV-40's cells) hold BF16 weights: read from INV-48's write-up, which states it."""
    txt = open(os.path.join(ROOT, M48), encoding="utf-8").read()
    assert "Weights are BF16" in txt, "INV-48 no longer states the SRAM designs' weight precision"
    return "16-bit"


def dram_precision(cell51):
    """INV-51's DRAM design holds 8-bit weights at 70B and 16-bit at 8B: it has an 8-bit capacity-first reference exactly where it holds 8-bit weights."""
    return "8-bit" if cell51["capacity"].get("ratio_to_capfp8_2026_middle") is not None else "16-bit"


def same_precision(design, design_prec, ref, ref_prec, value):
    """Every ratio on the page goes through here: the design and the capacity-first reference it is divided by must hold the same weight precision."""
    assert design_prec == ref_prec, f"{design} ({design_prec}) is compared with {ref} ({ref_prec})"
    return value


def workload_rows():
    """Per workload: the many-chip designs' cost against capacity-first at the SAME weight precision, seeds, one-user speed against the same reference, and the binding limit."""
    D49, D51 = J(J49), J(J51)
    out = []
    for label, c49, c51, key in CELLS:
        mid = D49["cost"][c49]["2026|middle"]["middle"]
        sram = mid["speed"]
        cell = D51["cells"][c51]["mid"]
        names = [k for k in cell if k.startswith("lp8-n")]
        best = min(names, key=lambda k: cell[k]["ratio_to_capacity_2026_middle"]) if key == "8b" else "lp8-n16"
        dr = cell[best]
        seeds = dr["seeds"]
        sp, dp = sram_precision(), dram_precision(cell)
        dref = "cap-fp8" if dp == "8-bit" else "capacity"
        r_sram = same_precision("SRAM weights", sp, "capacity-first BF16", "16-bit", sram["ratio_to_capacity"])
        r_dram = same_precision("DRAM weights", dp, "capacity-first " + ("FP8" if dp == "8-bit" else "BF16"), "8-bit" if dref == "cap-fp8" else "16-bit",
                                dr["ratio_to_capfp8_2026_middle"] if dp == "8-bit" else dr["ratio_to_capacity_2026_middle"])
        avg = lambda recs: sum(x["tok_s_user"] for x in recs) / len(recs)   # noqa: E731
        bind = [b for b in D51["binding"] if b["key"].startswith(f"{c51}|1|{best}-mid")]
        out.append(dict(label=label, key=key, sram=r_sram, sram_prec=sp, sram_seeds=sram["n_seeds"], dram=r_dram, dram_prec=dp, dram_vs_bf16=dr["ratio_to_capacity_2026_middle"], dram_seeds=len(dr["seeds"]),
                        dram_design=best, dram_chips=seeds["1"]["chips_per_instance"],
                        sram_speed=avg(list(cell["speed"]["seeds"].values())), sram_ref_speed=avg(list(cell["capacity"]["seeds"].values())),
                        dram_speed=avg(list(seeds.values())), dram_ref_speed=avg(list(cell[dref]["seeds"].values())), bind=(bind[0]["named"] if bind else None)))
    return out


def rows8():
    """The like-for-like table at 8 bits (INV-52): per workload, cost per task of each many-chip design against capacity-first at 8-bit weights, one seed count per entry,
    one-user speed against the same reference. The SRAM designs come from INV-52 (8-bit, with its own capacity-first 8-bit reference); the DRAM designs from INV-51 where
    it ran them at 8 bits (70B; at 8B it ran 16-bit weights, so there is no 8-bit DRAM entry). Every ratio goes through same_precision()."""
    D52, D51 = J(J52), J(J51)
    out = []
    for label, _c49, c, key in CELLS:
        s52 = D52["cells"][c]["mid"]
        ref = s52["cap-fp8"]
        spd, hyb = s52.get("spd-fp8"), s52.get("hyb-fp8")
        c51 = D51["cells"][c]["mid"]
        lp, gd = c51.get("lp8-n16"), c51.get("gd-n16")
        d8 = dram_precision(c51)
        sp = "8-bit" if spd and spd["fp8"] else "16-bit"
        avg = lambda e: sum(x["tok_s_user"] for x in e["seeds"].values()) / len(e["seeds"]) if e else None   # noqa: E731
        row = dict(label=label, key=key, ref_speed=avg(ref))
        for nm, e in (("spd", spd), ("hyb", hyb)):
            row[nm] = same_precision("SRAM weights", "8-bit" if e and e["fp8"] else "16-bit", "capacity-first FP8", "8-bit", e["ratio_to_capfp8_2026_middle"]) if e else None
            row[nm + "_seeds"] = len(e["seeds"]) if e else 0
            row[nm + "_speed"] = avg(e)
            row[nm + "_chips"] = e["seeds"]["1"]["chips_per_instance"] if e else None
        for nm, e in (("lp", lp), ("gd", gd)):
            row[nm] = same_precision("DRAM weights", d8, "capacity-first FP8", "8-bit", e["ratio_to_capfp8_2026_middle"]) if e and d8 == "8-bit" else None
            row[nm + "_seeds"] = len(e["seeds"]) if e else 0
        bind = [b for b in D52["binding"] if b["key"] == f"{c}|1|spd-fp8-mid"]
        row["bind"] = bind[0]["named"] if bind else None
        out.append(row)
    return out


def rows4():
    """The like-for-like table at 4-bit weights with the 8-bit KV cache (INV-54): per workload, cost per task of each design against capacity-first at 4-bit weights (same file), seed counts,
    one-user speed against the same reference. Every ratio goes through same_precision()."""
    D54 = J(J54)
    assert all(v["weight_format"] == "fp4" and v["kv_format"] == "fp8" and v["kv_bytes"] == 1.0 and v["weight_bytes"] == 0.53125 for v in D54["precision"].values()), "INV-54: the built job configuration no longer reads 4-bit weights and an 8-bit KV cache"
    out = []
    for label, _c49, c, key in CELLS:
        ce = D54["cells"][c]["mid"]
        ref = ce["cap-fp4"]
        avg = lambda e: sum(x["tok_s_user"] for x in e["seeds"].values()) / len(e["seeds"]) if e else None   # noqa: E731
        row = dict(label=label, key=key, ref_speed=avg(ref), ref_chips=next(iter(ref["seeds"].values()))["chips_per_instance"])
        for nm, d in (("spd", "spd-fp4"), ("hyb", "hyb-fp4"), ("lp", "lp8-fp4")):
            e = ce.get(d)
            row[nm] = same_precision("4-bit design", "4-bit" if e and e["fp4"] else "16-bit", "capacity-first 4-bit", "4-bit", e["ratio_to_capfp4_2026_middle"]) if e and e.get("ratio_to_capfp4_2026_middle") else None
            row[nm + "_seeds"] = len(e["seeds"]) if e else 0
            row[nm + "_speed"] = avg(e)
            row[nm + "_chips"] = e["seeds"]["1"]["chips_per_instance"] if e else None
        bind = [b for b in D54["binding"] if b["key"] == f"{c}|1|spd-fp4-mid"]
        row["bind"] = bind[0]["named"] if bind else None
        out.append(row)
    return out


def word(r):
    """A ratio to capacity-first in words, against the seed noise of INV-19 (28%)."""
    if r < 1 - NOISE:
        return f"cheaper ({1 / r:.1f} times less per task)" if r < 0.5 else "cheaper"
    if r <= 1 + NOISE:
        return "level (inside the noise)"
    return f"costs more ({r:.1f} times)" if r < 10 else f"costs much more ({r:.0f} times)"


# ------------------------------------------------------------------------------------------------ pictures


def chart_link(T, K49, steps, narrow=False):
    """One chart, two panels: the share of a token's time spent waiting on links at two ring steps, and one user's tokens a second against the ring step.
    `narrow` is the phone variant: 360 units wide (about 1:1 on a 375 px screen, so labels stay at 11 px or more), the design name above its bars."""
    lo, mid_, hi, five = steps
    names = [("speed", "speed-first, SRAM weights", "mc1"), ("capacity", "capacity-first, 3 HBM chips", "mc3"), ("b200", "B200, 2 chips", "mc4")]
    if narrow:
        W, H, k, bx, y0, grp, ox, pw, oy, ph = 360, 440, 2.0, 8, 30, 70, 38, 300, 290, 110
    else:
        W, H, k, bx, y0, grp, ox, pw, oy, ph = 520, 470, 3.5, 150, 28, 62, 62, 420, 250, 170
    s = [f'<svg class="chart mc{" narrow" if narrow else ""}" viewBox="0 0 {W} {H}" role="img" aria-label="Left panel: share of a token\'s time spent waiting on links, at {five:g} and {mid_:g} microseconds a ring step, three designs. Right panel: tokens a second for one user against the ring step.">']
    s.append(f'<text x="8" y="16" class="glab">Share of each token spent waiting on links</text>')
    bh = 16 if narrow else 18
    for i, (d, lab, cls) in enumerate(names):
        yy = y0 + i * grp
        s.append(f'<text x="8" y="{yy + 10}" class="lab">{escape(lab)}</text>' if narrow else f'<text x="8" y="{yy + 12}" class="lab">{escape(lab)}</text>')
        for j, us in enumerate((five, mid_)):
            v = share_waiting(T, d, us) * 100
            w = k * v
            by = yy + (16 if narrow else -2) + j * (bh + 2)
            t = f"{lab}: {v:.0f}% of a token's time is link waiting at {us:g} microseconds a ring step"
            s.append(f'<rect class="bar {cls}{" lite" if j else ""}" x="{bx}" y="{by}" width="{max(2.0, w):.1f}" height="{bh}" rx="2"><title>{escape(calc(t, "computed from " + J47))}</title></rect>')
            s.append(f'<text x="{bx + max(2.0, w) + 6:.1f}" y="{by + 13}" class="val">{calc(f"{v:.0f}%", "computed from " + J47)} at {calc(f"{us:g}", "the ring step, " + J49)} µs</text>')
    # right panel: tokens a second against the ring step, log x
    xs = [lo, mid_, hi, five]
    X = lambda v: ox + (math.log10(v) - math.log10(0.1)) / (math.log10(10) - math.log10(0.1)) * pw   # noqa: E731
    vals = [K49[kk][d]["alone_tok_s"] for kk in K49 for d in ("speed", "capacity", "b200") if kk in ("low", "middle", "high", "5us")]
    vmax = 10 ** math.ceil(math.log10(max(vals)))
    Y = lambda v: oy + ph - v / vmax * ph   # noqa: E731
    s.append(f'<text x="8" y="{oy - 14}" class="glab">One user alone: tokens a second against the ring step</text>')
    for v in (0, vmax / 2, vmax):
        s.append(f'<line class="grid" x1="{ox}" y1="{Y(v):.1f}" x2="{ox + pw}" y2="{Y(v):.1f}"/><text x="{ox - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" class="lab">{v:g}</text>')
    for e in (-1, 0, 1):
        s.append(f'<line class="grid" x1="{X(10 ** e):.1f}" y1="{oy}" x2="{X(10 ** e):.1f}" y2="{oy + ph}"/><text x="{X(10 ** e):.1f}" y="{oy + ph + 14}" text-anchor="middle" class="lab">{10 ** e:g}</text>')
    s.append(f'<text x="{ox + pw / 2}" y="{oy + ph + 32}" text-anchor="middle" class="lab">link time per ring step, microseconds (log scale)</text>')
    lv = {lo: "low", mid_: "middle", hi: "high", five: "5us"}
    for d, lab, cls in names:
        pts = [(us, K49[lv[us]][d]["alone_tok_s"]) for us in xs]
        s.append(f'<polyline class="ln {cls}" points="{" ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in pts)}"/>')
        for a, b in pts:
            s.append(f'<circle class="pt {cls}" cx="{X(a):.1f}" cy="{Y(b):.1f}" r="4"><title>{escape(calc(f"{lab}: {b:.0f} tokens a second for one user at {a:g} microseconds a ring step", "read from " + J49))}</title></circle>')
        a, b = pts[0]
        dy = 16 if cls == "mc3" else -6        # the capacity-first and B200 end values sit close together: one above its point, one below
        s.append(f'<text x="{X(a) + 6:.1f}" y="{Y(b) + dy:.1f}" class="endl {cls}">{calc(f"{b:.0f}", "read from " + J49)}</text>')
    s.append(f'<line class="tgt" x1="{X(mid_):.1f}" y1="{oy}" x2="{X(mid_):.1f}" y2="{oy + ph}"/><text x="{X(mid_) + 4:.1f}" y="{oy + 10}" class="lab">evidenced default</text>')
    s.append("</svg>")
    return "".join(s)


def chart_dots(rows, series, ticks, lo, hi, xlabel, xl_narrow, aria, ttl, src, narrow=False):
    """Hardware cost per task of each many-chip design divided by capacity-first's (the line at 1), one row a workload, log scale. rows: (label, [value or None per series]);
    series: (css class, name); a design without a value has no point. `narrow` is the phone variant: 360 units wide, the workload name above its dots, labels 12 px."""
    X = lambda v, a, b: a + (math.log10(min(max(v, lo), hi)) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * (b - a)   # noqa: E731
    m = len(series)
    if narrow:
        W, left, right, top = 360, 12, 48, 26
        heights = [22 + sum(v is not None for v in vals) * 15 + 6 for _, vals in rows]
        H = top + sum(heights) + 56
        x = lambda v: X(v, left, W - right)   # noqa: E731
    else:
        W, left, top = 560, 190, 24
        rh = 50 if m == 2 else 70
        H = top + len(rows) * rh + 44
        x = lambda v: X(v, left, W - 24)   # noqa: E731
    s = [f'<svg class="chart mc{" narrow" if narrow else ""}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(aria)}">']
    for v in ticks:
        s.append(f'<line class="grid" x1="{x(v):.1f}" y1="{top - 6}" x2="{x(v):.1f}" y2="{H - 34 if not narrow else H - 50}"/><text x="{x(v):.1f}" y="{H - 20 if not narrow else H - 36}" text-anchor="middle" class="lab">{v:g}</text>')
    if narrow:
        s.append(f'<text x="{W / 2:.0f}" y="{H - 18}" text-anchor="middle" class="lab">{escape(xl_narrow[0])}</text><text x="{W / 2:.0f}" y="{H - 3}" text-anchor="middle" class="lab">{escape(xl_narrow[1])}</text>')
    else:
        s.append(f'<text x="{(left + W - 24) / 2:.0f}" y="{H - 4}" text-anchor="middle" class="lab">{escape(" ".join(xlabel))}</text>')
    yb = H - 34 if not narrow else H - 50
    s.append(f'<line class="tgt" x1="{x(1):.1f}" y1="{top - 10}" x2="{x(1):.1f}" y2="{yb}"/><text x="{x(1) + 4:.1f}" y="{top - 12}" class="lab">1.0 = same cost as capacity-first</text>')
    cy = top
    for i, (label, vals) in enumerate(rows):
        if narrow:
            s.append(f'<text x="{left}" y="{cy + 12}" class="glab">{escape(label)}</text>')
            dy = cy + 22
            for j, v in enumerate(vals):
                if v is None:
                    continue
                cls, nm = series[j]
                s.append(f'<circle class="pt {cls}" cx="{x(v):.1f}" cy="{dy + 7:.1f}" r="5"><title>{escape(calc(ttl(label, nm, v), src))}</title></circle>')
                s.append(f'<text x="{x(v) + 9:.1f}" y="{dy + 11:.1f}" class="val">{calc(fx(v), src)}</text>')
                dy += 15
            cy += heights[i]
        else:
            y = top + i * rh + rh / 2
            s.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" class="lab">{escape(label)}</text>')
            for j, v in enumerate(vals):
                if v is None:
                    continue
                cls, nm = series[j]
                d = (j - (m - 1) / 2) * (16 if m == 2 else 13)
                s.append(f'<circle class="pt {cls}" cx="{x(v):.1f}" cy="{y + d:.1f}" r="{5 if m == 2 else 4.5}"><title>{escape(calc(ttl(label, nm, v), src))}</title></circle>')
                s.append(f'<text x="{x(v) + (9 if m == 2 else 8):.1f}" y="{y + d + 4:.1f}" class="val">{calc(fx(v), src)}</text>')
    s.append("</svg>")
    return "".join(s)


def wlabel(r):
    return r["label"].replace(", ", ": ", 1) if r["key"] != "measured" else "70B measured agent trace"


def chart_cost(rows, narrow=False):
    """Cost per task of each many-chip design against capacity-first at the SAME weight precision (the line at 1), five workloads, log scale."""
    ser = [("mc1", "SRAM"), ("mc2", "DRAM")]
    data = [(wlabel(r), [r["sram"], r["dram"]]) for r in rows]
    prec = {id(r): (r["sram_prec"], r["dram_prec"]) for r in rows}
    byl = {wlabel(r): r for r in rows}

    def ttl(label, nm, v):
        r = byl[label]
        sp_, dp_ = prec[id(r)]
        what = f'many chips, SRAM weights ({sp_}) against capacity-first ({sp_})' if nm == "SRAM" else f'many chips, DRAM weights ({dp_}) against capacity-first ({dp_})'
        return f'{r["label"]}: {what}: {v:.2f} times'
    return chart_dots(data, ser, (0.25, 0.5, 1, 2, 4, 8, 16, 32), 0.25, 32.0, ("hardware cost per task divided by capacity-first's, same weight precision", "(1 = same cost; log scale; left is lower)"), ("hardware cost per task divided by", "capacity-first's (1 = same cost; log scale)"),
                      "Cost per successful task of each many-chip design against capacity-first at the same weight precision, five workloads, on a log scale", ttl, "read from " + J49 + " and " + J51, narrow)


def chart_cost8(rows, narrow=False):
    """INV-52: cost per task of each many-chip design against capacity-first at 8-bit weights (the line at 1), five workloads, log scale; a design not run at 8 bits in a workload has no point."""
    keys = (("spd", "mc1", "SRAM weights, speed-first"), ("hyb", "mc3", "SRAM weights, hybrid"), ("lp", "mc2", "DRAM weights, LPDDR5X, 16 chips"), ("gd", "mc4", "DRAM weights, GDDR6, 16 chips"))
    ser = [(c, n) for _k, c, n in keys]
    data = [(wlabel(r), [r[k] for k, _c, _n in keys]) for r in rows]
    byl = {wlabel(r): r for r in rows}
    return chart_dots(data, ser, (0.5, 1, 2, 4, 8, 16), 0.5, 16.0, ("hardware cost per task divided by capacity-first's, 8-bit weights", "(1 = same cost; log scale; left is lower)"), ("hardware cost per task divided by", "capacity-first's (1 = same cost; log scale)"),
                      "Cost per successful task of each many-chip design against capacity-first at 8-bit weights, five workloads, on a log scale",
                      lambda label, nm, v: f'{byl[label]["label"]}: {nm} (8-bit) against capacity-first (8-bit): {v:.2f} times', "read from " + J52 + " and " + J51, narrow)


def legend(items):
    return '<p class="mclegend">' + " ".join(f'<span class="sw mcsw {cls}"></span> {escape(t)}' for cls, t in items) + "</p>"


def both(maker, label, *a):
    """A chart in its wide drawing (scrolls sideways inside its frame on a narrow screen) and its phone drawing (shown below 640 px)."""
    return f'<div class="only-wide">{wrap(maker(*a), label)}</div><div class="only-narrow">{maker(*a, True)}</div>'


def diagram_modes():
    """Static dataflow sketch, no numbers: prefill and decode on the same chips, on separate chips, and one system that can do either. 360 units wide, so it reads at 12 px on a phone."""
    W, H = 360, 262
    s = [f'<svg class="chart mc narrow modes" viewBox="0 0 {W} {H}" role="img" aria-label="Dataflow sketch of three arrangements: prefill and decode on the same chips, on separate pools joined by a hand-off link, and one system that runs either way with the hand-off links slowed or powered down when together">']

    def box(x, y, w, h, t, cls="mc0"):
        return f'<rect class="bar {cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/><text x="{x + w / 2}" y="{y + h / 2 + 4}" text-anchor="middle" class="glab">{escape(t)}</text>'
    s.append('<text x="8" y="16" class="glab">Together (colocated)</text>' + box(8, 24, 344, 34, "prefill and decode on the same chips"))
    s.append('<text x="8" y="84" class="glab">Apart (disaggregated)</text>' + box(8, 92, 120, 36, "prefill chips", "mc1") + box(232, 92, 120, 36, "decode chips", "mc2")
             + '<line class="ln mc3" x1="128" y1="110" x2="232" y2="110"/><text x="180" y="104" text-anchor="middle" class="lab">KV hand-off</text>')
    s.append('<text x="8" y="154" class="glab">Configurable (proposal): either way</text>' + box(8, 162, 120, 36, "chips A", "mc1") + box(232, 162, 120, 36, "chips B", "mc2")
             + '<line class="ln mc3 dash" x1="128" y1="180" x2="232" y2="180"/><text x="180" y="174" text-anchor="middle" class="lab">links on</text><text x="180" y="196" text-anchor="middle" class="lab">or slowed</text>'
             + '<text x="8" y="222" class="lab">Together: every chip does both, hand-off links idle.</text><text x="8" y="240" class="lab">Apart: A reads prompts, B generates.</text>')
    s.append("</svg>")
    return "".join(s)


# ------------------------------------------------------------------------------------------------ INV-50, read when it exists


def inv50():
    files = [f for f in sorted(glob.glob(os.path.join(ROOT, INV, "inv50_*.json"))) if not any(w in os.path.basename(f) for w in ("raw", "cache", "binding"))]
    if not files:
        return None
    rel = f"{INV}/{os.path.basename(files[0])}"
    D = J(rel)
    lines = D.get("text_answer") or D.get("verdicts") or []
    if isinstance(lines, dict):
        lines = [f"{k}: {v}" for k, v in lines.items()]
    lines = [str(x) for x in lines]
    # plain wording of two of the file's sentences; the assert stops the build if the file's sentences (and so their numbers) move
    plain = {"Beside GPUs, many-chip decode costs 0.92x to 1.40x of the same chips alone, and beats no single design.":
             "Beside GPUs, many-chip decode costs about the same as the same chips alone (0.92x to 1.40x, inside the noise), and beats no single design.",
             "Sending every tool result back to the GPUs puts 372 GB on the link per coding task, not 1.7, and costs 1.1x to 36x more.":
             "Sending every tool result back through the GPUs moves about 372 GB per coding task, against 1.7 GB when it is prefilled where the KV already sits, and costs 1.1x to 36x more."}
    assert all(k in lines for k in plain), "INV-50: the file's sentences changed; the plain wording in site/manychip.py needs rewording"
    return rel, [plain.get(x, x) for x in lines]


# ------------------------------------------------------------------------------------------------ the page


def entry():
    T, D49, D48, D51, DL = J(J47), J(J49), J(J48), J(J51), J(JL)
    K49 = D49["knees"]
    su = D49["step_us"]["scale-up-switch"]
    lo, mid_, hi, five = su["low"], su["middle"], su["high"], 5.0
    rows = workload_rows()
    R = {r["key"]: r for r in rows}
    rows8_ = rows8()
    R8 = {r["key"]: r for r in rows8_}
    D52 = J(J52)
    af = anim.anim5()["facts"]
    n_ar = DL["tp"]["allreduces"]["70b"]
    sp, cp = T["terms"]["70b/speed"], T["terms"]["70b/capacity"]
    ch48 = D48["chips"]
    sw5, sw04 = share_waiting(T, "speed", five), share_waiting(T, "speed", mid_)
    tok = lambda lv, d: K49[lv][d]["alone_tok_s"]   # noqa: E731
    cost_ratio = lambda r: fx(r)   # noqa: E731
    tr = J(J03)["classes"]["interactive"]
    first_in, new_in = tr["first_step_total_input"]["p50"], tr["new_input_tokens_per_step"]["p50"]
    dis_lat, dis_cost, ch_lat = editorial._sim("disagg", "lat"), editorial._sim("disagg", "cost"), editorial._sim("chunked", "lat")
    ch_cost = editorial._sim("chunked", "cost")
    c = R["coding"]
    TW90 = "coding agents that spend 90% of their time in tool waits"

    # ---- the lead: headline, short answer, key rows, one hero chart (brief APPEAL-FIX-3)
    dr = [R[k]["dram"] for k in ("coding", "measured", "reasoning")]
    allv = [v for r in rows8_ for v in (r["spd"], r["hyb"], r["lp"], r["gd"]) if v is not None]
    assert min(allv) > 1, "capacity-first is no longer the lowest hardware cost per task in every workload run; the hero chart's title needs rewording"
    answer = P(f'At 8-bit weights capacity-first (HBM), with three chips a copy, has the lowest hardware cost per task in every workload run. Many chips with the weights in on-chip SRAM serve one user alone '
               f'{R8["coding"]["spd_speed"] / R8["coding"]["ref_speed"]:.1f} times faster, for {fx(R8["coding"]["spd"])} and {fx(R8["coding"]["hyb"])} of its hardware cost per task at full load (coding agent, 70B model).')
    hero = ('<section class="hero lhero mchero" id="top"><div class="wrap"><p class="kicker"><a href="/proposals">Designs</a> · many chips</p>'
            '<h1>Many chips (SRAM) joined by fast links: faster per user, at more hardware cost per task</h1>'
            '<p class="lead qline"><b>Question.</b> When a model is too big for one chip, how should the chips be joined, and where should the weights live?</p>'
            f'<p class="answer"><b>Answer.</b> {answer}</p>'
            '</div></section>')
    rows_key = [
        (f'{R8["coding"]["spd_speed"] / R8["coding"]["ref_speed"]:.1f}x faster',
         f'One user alone, many chips (SRAM) against capacity-first: {R8["coding"]["spd_speed"]:.0f} against {R8["coding"]["ref_speed"]:.0f} tokens a second (coding agent, 70B model, 8-bit weights).'),
        (f'{fx(R8["coding"]["spd"])} and {fx(R8["coding"]["hyb"])}',
         'Hardware cost per task of the two SRAM designs against capacity-first (1x), at full load: as many sessions as meet the latency targets.'),
        (f'{fx(R["coding90"]["dram"])} to {max(dr):.1f}x',
         f'Weights in DRAM on each chip, against capacity-first: {fx(R["coding90"]["dram"])} for agents mostly waiting on tools (90%), {min(dr):.1f} to {max(dr):.1f} times as much for the coding agent (70B), real agent sessions (measured trace) and reasoning (8-bit).'),
        (f'{mid_:g} µs',
         f'The link time per ring step the designs assume. Its latency, not its bandwidth, sets decode speed: one user alone gets {tok("middle", "speed"):.0f} tokens a second at {mid_:g} µs and {tok("5us", "speed"):.0f} at {five:g} µs (speed-first, 70B).'),
        (f'{sw5 * 100:.0f}% to {sw04 * 100:.0f}%',
         f'of each token is spent waiting on links on the speed-first design, at {five:g} µs and {mid_:g} µs a ring step.')]
    keyrows = P('<ul class="keyfinds">' + "".join(f'<li><span class="kn">{k}</span><span class="kt">{t}</span></li>' for k, t in rows_key) + '</ul>')
    fig_hero = (f'<figure class="fig mcfig" id="mc-fig-cost8"><figcaption><b>{P(f"Capacity-first has the lowest hardware cost per task in all five workloads; the many-chip designs cost {fx(min(allv))} to {fx(max(allv))} as much")}</b></figcaption>'
                + both(chart_cost8, "Cost against capacity-first at 8-bit weights by workload and design", rows8_)
                + legend([("mc1", "SRAM weights, speed-first"), ("mc3", "SRAM weights, hybrid"), ("mc2", "DRAM weights, LPDDR5X, 16 chips"), ("mc4", "DRAM weights, GDDR6, 16 chips")])
                + P(f'<p class="src">{tag("R4")} Hardware cost per task divided by capacity-first\'s (1 = same cost), 8-bit weights, {mid_:g} µs a ring step, 2026 middle prices.</p>') + '</figure>')
    lead = f'<section class="keyfind" id="key-findings"><div class="wrap">{keyrows}{fig_hero}</div></section>'

    def drawer(did, summary, inner):
        return f'<details class="drawer detail" id="{did}"><summary>{summary}</summary>{inner}</details>'

    # ---- 2. why the model is split
    fig_split = anim.figure(anim.anim5(), paths=False)
    s2 = P(f'At 16-bit precision a 70B model\'s weights are about {70 * 2} GB. A chip with four HBM stacks holds {D51["chips"]["hbm-4"]["mem_gb"]:.0f} GB and a chip that keeps its weights in on-chip SRAM holds {sp["device"]["sram_gib"]:.0f} GiB, '
           f'so the model is spread over {ch48["capacity"]["70b"]} to {ch48["speed"]["70b"]} chips. '
           f'There are two ways to spread it: different layers on different chips ({g("parallel-splits", "pipeline stages")}), or a {g("tensor-group", "tensor group")} of chips that share every layer. '
           f'A tensor group adds up its partial results twice in every layer, after attention and after the feed-forward part, so each token of a 70B model costs {n_ar} {g("all-reduce", "all-reduces")}; a pipeline of {af["stages"]} stages costs {af["stages"] - 1} hand-offs instead.')
    sec2 = drawer("mc-split", "Why the model is split across chips: one token's path (animation)", f'<p>{s2}</p>{fig_split}{bg("split")}')

    # ---- 3. the link decides
    steps = (lo, mid_, hi, five)
    s3 = P(f'A user alone on the speed-first design spends {sw5 * 100:.0f}% of each token waiting on links at {five:g} microseconds a ring step and {sw04 * 100:.0f}% at {mid_:g}; capacity-first, with {ch48["capacity"]["70b"]} chips in its group, spends {share_waiting(T, "capacity", five) * 100:.0f}% and {share_waiting(T, "capacity", mid_) * 100:.0f}%. '
           f'That user gets {tok("5us", "speed"):.0f}, {tok("high", "speed"):.0f}, {tok("middle", "speed"):.0f} and {tok("low", "speed"):.0f} tokens a second at {five:g}, {hi:g}, {mid_:g} and {lo:g} microseconds, against {tok("middle", "capacity"):.0f} on capacity-first and {tok("middle", "b200"):.0f} on B200 at {mid_:g}. '
           f'The default of {mid_:g} microseconds comes from published all-reduce measurements on eight-GPU and four-GPU systems (a default library ring on four GPUs takes 11.0 microseconds in all, {hi:g} a step); no chip of this kind exists to measure.')
    fig3 = (f'<figure class="fig mcfig" id="mc-fig-link"><figcaption><b>Link time per ring step sets how long one token waits, and so one user\'s speed</b></figcaption>{both(chart_link, "Link waiting and one-user speed against the ring step", T, K49, steps)}'
            + legend([("mc1", "speed-first, SRAM weights"), ("mc3", "capacity-first, 3 HBM chips"), ("mc4", "B200, 2 chips")])
            + P(f'<p class="src">{tag("R4")} Llama-3-70B, one session alone, interactive turns; the lighter bar is {mid_:g} µs a ring step.</p>') + '</figure>')
    rows_ar = "".join(
        f'<tr><th scope="row">{escape(lab)}</th><td>{calc(f"{D49["step_us"][k]["low"]:g}", "read from " + J49)}</td><td>{calc(f"{D49["step_us"][k]["middle"]:g}", "read from " + J49)}</td><td>{calc(f"{D49["step_us"][k]["high"]:g}", "read from " + J49)}</td>'
        f'<td>{calc(f"{D49["allreduce_us"][k]["middle"]["4"]:g}", "read from " + J49)}</td><td>{basis}</td></tr>'
        for k, lab, basis in (("scale-up-switch", "Scale-up switch (the default)", "measured all-reduces on rack-scale GPU systems"), ("ethernet-scale-up", "Ethernet scale-up", "a lower bound read, the rest judgement"),
                              ("board-serdes", "Board SerDes", "judgement"), ("in-package", "In package", "judgement")))
    d3 = ('<details class="drawer" id="mc-link-basis"><summary>Where the link default comes from, by link class</summary>'
          '<div class="tw" tabindex="0" role="region" aria-label="Ring step by link class, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Link class</th><th scope="col">Low (µs a step)</th><th scope="col">Middle (default)</th><th scope="col">High</th>'
          f'<th scope="col">All-reduce on 4 chips at the middle value (µs)</th><th scope="col">Basis</th></tr></thead><tbody>{rows_ar}</tbody></table></div>'
          + P(f'<p class="src">An all-reduce on n chips takes 2 (n - 1) ring steps ({calc("4.8", "2 x 6 x 0.4, " + J49)} microseconds on 7 chips at the middle value). The scale-up switch row is calibrated to published all-reduce measurements on rack-scale GPU systems: '
              f'a best-case 8-byte all-reduce of about 2.3 microseconds in all across eight GPUs ({calc("0.17", J49)} a step), a tuned four-GPU measurement of 2.37 microseconds in all ({calc("0.4", J49)} a step) and a default library ring on four GPUs of 11.0 microseconds ({calc("1.8", J49)} a step); '
              f'the other rows have no measured collective step. {DER} Sources: {blob(M49)}, {blob(ML)}.</p>') + '</details>')
    sec3 = drawer("mc-link", "How link time sets one user's speed", f'<p>{s3}</p>{fig3}{bg("link")}{d3}')

    # ---- 4. where the weights live
    def verdict(r):
        def part(name, ratio, prec):
            if ratio < 1 - NOISE:
                return f"{name} ({prec}) cost less than capacity-first ({fx(ratio)})"
            if ratio <= 1 + NOISE:
                return f"{name} ({prec}) are level with capacity-first ({fx(ratio)}, inside the noise)"
            return f"{name} ({prec}) cost more than capacity-first ({fx(ratio)})"
        t = f"{part('SRAM-weight chips', r['sram'], r['sram_prec'])}, one user {r['sram_speed'] / r['sram_ref_speed']:.1f} times faster; {part('DRAM-weight chips', r['dram'], r['dram_prec'])}."
        return t
    vrows = "".join(f'<li><b>{escape(r["label"])}.</b> {P(verdict(r))}</li>' for r in rows)
    s4_16 = (f'At 16-bit weights each SRAM design is compared with capacity-first at 16-bit weights, and the DRAM design (8-bit at 70B, 16-bit at 8B) with capacity-first at its own precision. '
             f'The SRAM designs ({ch48["speed"]["70b"]} chips a copy at 70B) beat capacity-first for the coding agent at 16 bits ({fx(c["sram"])}); at 8 bits they do not (the chart at the top of the page).')
    s4 = P('Every design is compared only with capacity-first (three HBM chips) at the same weight precision, here 8-bit weights, at the evidenced link and 2026 middle prices. The 16-bit comparison is in a drawer below.')
    fig4 = (f'<figure class="fig mcfig" id="mc-fig-cost"><figcaption><b>Hardware cost per task divided by that of capacity-first (1 = same cost), by workload and where the weights live</b></figcaption>{both(chart_cost, "Cost against capacity-first by workload and placement", rows)}'
            + legend([("mc1", "many chips, SRAM weights, 16-bit"), ("mc2", "many chips, DRAM weights, 8-bit (8B: 16-bit)")])
            + P(f'<p class="src">{tag("R4")} Link {mid_:g} µs a ring step, 2026 middle prices; each design against capacity-first at its own weight precision; seed noise {NOISE * 100:.0f}%.</p>') + '</figure>')
    tbl = f'<ul class="mcverdict">{vrows}</ul>'
    drows = "".join(
        f'<tr><th scope="row">{escape(r["label"])}</th><td>{calc(fx(r["sram"]), "read from " + J49)} ({calc(str(r["sram_seeds"]), J49)} seed{"s" if r["sram_seeds"] > 1 else ""})</td><td>{calc(f"{r["sram_speed"]:.0f}", "read from " + J51)} against {calc(f"{r["sram_ref_speed"]:.0f}", "read from " + J51)}</td>'
        f'<td>{calc(fx(r["dram"]), "read from " + J51)} ({r["dram_prec"]}; {calc(str(r["dram_seeds"]), J51)} seed{"s" if r["dram_seeds"] > 1 else ""}; {calc(str(r["dram_chips"]), J51)} chips)</td><td>{calc(f"{r["dram_speed"]:.0f}", "read from " + J51)} against {calc(f"{r["dram_ref_speed"]:.0f}", "read from " + J51)}</td>'
        f'<td>{calc(fx(r["dram_vs_bf16"]), "read from " + J51)}</td><td>{escape(r["bind"] or "not isolated")}</td></tr>' for r in rows)
    d4 = ('<details class="drawer" id="mc-cost-table"><summary>The numbers per workload: cost, seeds, one-user speed and what limits the DRAM design</summary>'
          '<div class="tw" tabindex="0" role="region" aria-label="Cost, seeds, speed and binding limit, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Workload</th><th scope="col">SRAM weights (16-bit): cost against capacity-first 16-bit (seeds)</th><th scope="col">SRAM weights: one user, against capacity-first 16-bit (tokens a second)</th>'
          '<th scope="col">DRAM weights: cost against capacity-first at the same precision (seeds; chips)</th><th scope="col">DRAM weights: one user, against capacity-first at the same precision</th><th scope="col">For reference only, a different precision: DRAM weights against capacity-first 16-bit</th><th scope="col">What limits the DRAM design (doubling test)</th></tr></thead><tbody>'
          + drows + '</tbody></table></div>'
          + P(f'<p class="src">Cost against capacity-first (three HBM chips) at the same weight precision: 16-bit for the SRAM design, 8-bit for the DRAM design at 70B and 16-bit at 8B ({calc("1", J51)} by definition). SRAM weights: the speed-first chip over {ch48["speed"]["70b"]} chips at 70B (INV-49); DRAM weights: the best LPDDR5X design, 8 channels, '
              f'{c["dram_chips"]} chips at 70B, tensor split (INV-51); a GDDR6 many-chip design is within 11% of it. The binding limit is the resource whose doubling brings the share of calls inside the latency target back to 100% at the first failing count; '
              f'for the SRAM-weights chip the link and, at high tool share, KV room per chip are the limits (INV-48), and in reasoning the limit is not isolated. {DER} {blob(M49)}, {blob(M51)}, {blob(M48)}.</p>') + '</details>')

    # ---- 4b. at 8 bits
    lab = {"coding": "coding agent, short tool waits (70B)", "coding90": "agents mostly waiting on tools (90%) (70B)", "measured": "real agent sessions (measured trace)", "reasoning": "reasoning: long answers (70B)", "8b": "small model (8B), coding agent"}
    # the sentences below state these orderings; the page does not build if the data stops supporting them
    assert all(R8[k][d] > 1 + NOISE for k in R8 for d in ("spd", "hyb") if R8[k][d] is not None and k != "coding90"), "capacity-first is no longer the cheapest outside the 90% cell"
    assert all(R8[k]["lp"] < min(R8[k]["spd"], R8[k]["hyb"]) for k in ("coding90", "reasoning")) and all(R8[k]["lp"] > max(R8[k]["spd"], R8[k]["hyb"]) for k in ("coding", "measured")), "DRAM against SRAM ordering changed"
    _cd = costdef.facts()
    s8 = P(f'Capacity-first has the lowest hardware cost per task in every workload run. Electricity is only about {_cd["s_lo"]} to {_cd["s_hi"]} of cost per task for the coding agent (70B), and energy per task is close ({_cd["cap_kj"]} kJ against {_cd["spd_kj"]} kJ for speed-first; see energy). The LPDDR5X design costs more than both SRAM designs for the coding agent and real agent sessions (measured trace), and less than both for agents mostly waiting on tools (90%) ({fx(R8["coding90"]["lp"])}) and for reasoning.')
    cnt = lambda n: f'{n} seed' + ('s' if n > 1 else '')   # noqa: E731
    cell8 = lambda v, n: (calc(fx(v), "read from " + J52 + " and " + J51) + f' ({cnt(n)})') if v is not None else "not run at 8 bits"
    d8rows = "".join(f'<tr><th scope="row">{escape(r["label"])}</th><td>{cell8(r["spd"], r["spd_seeds"])}</td><td>{cell8(r["hyb"], r["hyb_seeds"])}</td><td>{cell8(r["lp"], r["lp_seeds"])}</td><td>{cell8(r["gd"], r["gd_seeds"])}</td>'
                     f'<td>{calc(f"{r["spd_speed"]:.0f}", "read from " + J52)} / {calc(f"{r["hyb_speed"]:.0f}", "read from " + J52)} against {calc(f"{r["ref_speed"]:.0f}", "read from " + J52)}</td><td>{escape(r["bind"] or "not isolated")}</td></tr>' for r in rows8_)
    d8 = ('<details class="drawer" id="mc-cost8-table"><summary>The 8-bit numbers per workload: cost, seeds, one-user speed and what limits the speed-first design</summary>'
          '<div class="tw" tabindex="0" role="region" aria-label="Cost at 8-bit weights, seeds, speed and binding limit, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Workload</th><th scope="col">Speed-first, SRAM weights</th><th scope="col">Hybrid, SRAM weights</th>'
          '<th scope="col">LPDDR5X, 16 chips</th><th scope="col">GDDR6, 16 chips</th><th scope="col">One user, tokens a second: speed-first / hybrid against capacity-first</th><th scope="col">What limits the speed-first design (doubling test)</th></tr></thead><tbody>'
          + d8rows + '</tbody></table></div>'
          + P(f'<p class="src">Cost per task against capacity-first at 8-bit weights ({calc("1", J52)} by definition), 2026 middle prices. SRAM designs: the speed-first chip over {R8["coding"]["spd_chips"]} chips and the hybrid over {R8["coding"]["hyb_chips"]} chips a copy at 70B (INV-52), '
              f'each with its own capacity-first 8-bit reference run in the same file; DRAM designs: INV-51. Ratios of a different precision are not shown. {DER} {blob(M52)}, {blob(M51)}.</p>') + '</details>')
    # ---- 4c. at 4 bits (INV-54)
    rows4_ = rows4()
    R4 = {r["key"]: r for r in rows4_}
    assert all(R4[k][d] > 1 + NOISE for k in R4 for d in ("spd", "hyb", "lp") if R4[k][d] is not None), "INV-54: capacity-first is no longer the cheapest in every workload at 4 bits; the sentence needs rewording"
    s44 = P(f'With 4-bit weights and the 8-bit KV cache (INV-54) the ranking does not change: capacity-first has the lowest hardware cost per task in every workload run, and every design is compared with capacity-first at 4-bit weights. '
            f'For the coding agent (70B) speed-first costs {fx(R4["coding"]["spd"])} and the hybrid {fx(R4["coding"]["hyb"])} of its cost per task, the LPDDR5X design {fx(R4["coding"]["lp"])}; '
            f'one user alone gets {R4["coding"]["spd_speed"]:.0f} tokens a second from speed-first against {R4["coding"]["ref_speed"]:.0f} from capacity-first. Quality at 4 bits is not simulated.')
    cell4 = lambda v, n: (calc(fx(v), "read from " + J54) + f' ({cnt(n)})') if v is not None else "not run"
    d4rows = "".join(f'<tr><th scope="row">{escape(r["label"])}</th><td>{cell4(r["spd"], r["spd_seeds"])}</td><td>{cell4(r["hyb"], r["hyb_seeds"])}</td><td>{cell4(r["lp"], r["lp_seeds"])}</td>'
                     f'<td>{calc(f"{r["spd_speed"]:.0f}", "read from " + J54)} against {calc(f"{r["ref_speed"]:.0f}", "read from " + J54)} ({calc(str(r["ref_chips"]), "read from " + J54)} chip{"s" if r["ref_chips"] != 1 else ""})</td><td>{escape(r["bind"] or "not isolated")}</td></tr>' for r in rows4_)
    d44 = ('<details class="drawer" id="mc-cost4-table"><summary>The 4-bit numbers per workload: cost, seeds, one-user speed and what limits the speed-first design</summary>'
           '<div class="tw" tabindex="0" role="region" aria-label="Cost at 4-bit weights, seeds, speed and binding limit, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Workload</th><th scope="col">Speed-first, SRAM weights</th><th scope="col">Hybrid, SRAM weights</th>'
           '<th scope="col">LPDDR5X, 16 chips</th><th scope="col">One user, tokens a second: speed-first against capacity-first (its chips)</th><th scope="col">What limits the speed-first design (doubling test)</th></tr></thead><tbody>'
           + d4rows + '</tbody></table></div>'
           + P(f'<p class="src">Cost per task against capacity-first at 4-bit weights ({calc("1", J54)} by definition), 2026 middle prices (LPDDR5X $13 a GB), 8-bit KV cache on every design. SRAM designs: {R4["coding"]["spd_chips"]} chips a copy at 70B; capacity-first on the cheapest of one, two and three chips in each workload; '
               f'the 8B LPDDR5X design was not run. Ratios of a different precision are not shown. {DER} {blob(M54)}.</p>') + '</details>')
    D53 = J(J53)
    S53 = D53["summary"]
    cod53 = "70B shape t=0, 2% tool share"
    assert all(v["weight_format"] == "fp8" and v["kv_format"] == "fp8" and v["kv_bytes"] == 1.0 for v in D53["precision"].values()), "INV-53: the built job configuration no longer reads 8-bit weights and an 8-bit KV cache"
    assert all(S53["bestvbest"][c][d]["ratio"] > 1 + NOISE for c in S53["bestvbest"] for d in ("spd", "hyb")), "INV-53: capacity-first is no longer the cheapest at its best setting in every workload; the sentence needs rewording"
    assert S53["speed_gap"]["spd"]["main"] > S53["speed_gap"]["spd"]["none"], "INV-53: the one-user speed gap no longer widens with speculation; the sentence needs rewording"
    s53 = P(f'With speculative decoding (INV-53: a draft head on each design\'s own chips, 8-bit weights and an 8-bit KV cache, acceptance an assumed value) the ranking does not change: with each design at its best setting capacity-first stays the cheapest, '
            f'speed-first costing {fx(S53["bestvbest"][cod53]["spd"]["ratio"])} and the hybrid {fx(S53["bestvbest"][cod53]["hyb"]["ratio"])} of it on the coding agent (70B, one seed), and the one-user speed gap of speed-first to capacity-first grows from {fx(S53["speed_gap"]["spd"]["none"], 1)} to {fx(S53["speed_gap"]["spd"]["main"], 1)}.')
    d16 = ('<details class="drawer" id="mc-cost16"><summary>The same comparison at 16-bit weights for the SRAM designs, and what changed</summary>' + P(s4_16) + fig4 + tbl + '</details>')
    sec4 = drawer("mc-weights", "Cost by workload and where the weights live", f'<p>{s4}</p><p>{s8}</p>{d8}<p>{s44}</p>{d44}<p>{s53}</p>{d16}{d4}')


    # ---- 5. what it needs
    kv48 = D48["kv_need"]["70B shape t=0, 90% tool share"]["points"]
    lp8 = D51["chips"]["lp8"]
    ar_bw = sp["allreduce_bandwidth_ms"]
    needs = P(
        '<ul class="mcneeds">'
        f'<li><b>Link latency per step: about {mid_:g} microseconds or better.</b> At {hi:g} the 16-chip DRAM design costs 49% more and at {five:g} it cannot hold a session ({blob(M51)}).</li>'
        f'<li><b>Link bandwidth per chip: modest for decode.</b> The data in a token\'s {n_ar} all-reduces takes {ar_bw:.3f} ms of a {sp["step_mixed_ms"]:.1f} ms token; bandwidth is for prefill and for moving KV, not for decode ({blob(M47)}, {blob(ML)}).</li>'
        f'<li><b>KV room per chip for waiting sessions.</b> For {TW90} the hybrid SRAM-weights design goes from {fx(kv48[0][1])} with {kv48[0][0] / 1.2 * 24:.0f} GB of KV tier a chip to {fx(kv48[1][1])} with {kv48[1][0] / 1.2 * 24:.0f} GB, at the {five:g}-microsecond link ({blob(M48)}).</li>'
        f'<li><b>DRAM bandwidth, for the DRAM form.</b> {lp8["bw_tb_s"]:.2f} TB/s a chip over {lp8["mem_gb"]:.0f} GB is bandwidth-bound in every workload tried: doubling it clears every one, doubling capacity gains nothing, and {calc("77", J51)}% to {calc("94", J51)}% of the memory sits unused in the workloads with 2% tool waits ({blob(M51)}).</li>'
        '</ul>')
    sec5 = drawer("mc-needs", "What the design needs from the hardware", f'{needs}{bg("cost")}')

    # ---- 6. prefill and decode
    i50 = inv50()
    if i50:
        rel, lines = i50
        body50 = '<ul class="mc50">' + "".join(f"<li>{inline(x)}</li>" for x in lines) + f'</ul><p class="src">Read from {blob(rel)} when the page is built.</p>' if lines else f'<p>The INV-50 results are in {blob(rel)}.</p>'
    else:
        body50 = '<p class="mc50wait"><b>Being tested (INV-50).</b> Prefill on GPUs and decode on many chips, with the KV handed over by layer or after prefill; this section fills from the results when they are in.</p>'
    s6 = P(f'On the same devices, splitting prefill and decode {dis_lat} and {dis_cost}, and the result swings between chips; chunking prefill into slices {ch_lat} and {ch_cost}. '
           f'The agent point is different: after the first call, each tool result is a small prefill ({tr["new_input_tokens_per_step"]["p50"]:.0f} new tokens at the median, against {first_in:,.0f} in the first call) appended to a KV that already sits on the decode chips. '
           f'A {PROP}: one system that runs together or apart on the same hardware, with the hand-off links slowed or powered down when it runs together.')
    d6 = (f'<details class="drawer" id="mc-handoff"><summary>What the hand-off has to carry</summary>'
          + P(f'<p>A 70B session\'s KV is {DL["disagg"]["kv_gb"]["70b"]["27000"]:.1f} GB at 27,000 tokens and {DL["disagg"]["kv_gb"]["70b"]["65000"]:.1f} GB at 65,000. Streamed layer by layer during a prefill that takes {DL["disagg"]["rows"][0]["budget_s"]:.1f} s, it needs {DL["disagg"]["rows"][0]["rate_gbs"]:.1f} GB/s '
              f'for the instance; moved whole after prefill within 25% of a 2 s first token it needs {DL["disagg"]["rows"][3]["rate_gbs"]:.0f} GB/s. {DER} Source: {blob(ML)}. The single-lever result is {blob(f"{INV}/inv06_screening.md")}.</p>') + '</details>')
    fig_hand = anim.figure(anim.anim6(), paths=False)
    sec6 = drawer("mc-prefill-decode", "Prefill and decode: together, apart or configurable (animation)",
                  f'<p>{s6}</p>{fig_hand}<figure class="fig mcfig" id="mc-fig-modes"><figcaption><b>Three ways to run prefill and decode</b></figcaption>{diagram_modes()}'
                  f'<p class="src">Dataflow sketch, not a hardware block diagram; it carries no numbers.</p></figure>{body50}{d6}{bg("pd")}')

    # ---- 7. not known
    unk = P('<ul class="mcunk">'
            f'<li><b>Seeds.</b> Most DRAM-weight, 90% and 8B workloads are one seed; the seed noise is {NOISE * 100:.0f}%.</li>'
            f'<li><b>SRAM weights at 8 bits.</b> Simulated (INV-52), one seed outside the coding-agent workload, with micro-batch counts as in INV-47 and INV-48 and not tuned; the DRAM designs have no 8-bit run at 8B.</li>'
            f'<li><b>Workloads not run at {mid_:g} microseconds.</b> Of the 36 workloads of the map, 4 columns were run at the evidenced default.</li>'
            '<li><b>Past 8 chips.</b> The ring all-reduce is extended past 8 chips for the 16- and 32-chip designs, with no layout check.</li>'
            '<li><b>Assumed prices.</b> The GDDR6 chip is priced like LPDDR5X per GB; its link and energy figures are assumed.</li>'
            '<li><b>The chip itself.</b> The link value is a calibration to rack-scale GPU systems, not a measurement of a chip that is not built.</li></ul>')
    sec7 = drawer("mc-unknown", "What is not known yet", unk)

    secw, _w = why_section()
    secw = drawer("why-capacity-first", "Why a builder would prefer capacity-first", secw)
    srcs = [("The 8-bit and 16-bit cost charts", [M52, M51, M49]), ("The link chart", [M47, M49]), ("The token walk", anim.anim5()["sources"]), ("The hand-off animation", anim.anim6()["sources"]),
            ("Why capacity-first", [M52, M51, M49, M47, f"{INV}/inv16_model_churn.md", f"{INV}/inv27_physical_feasibility.md"]), ("Prefill and decode", ([i50[0]] if i50 else []) + [ML])]
    sec8 = drawer("mc-sources", "Sources", '<ul class="mcsrc">' + "".join(f'<li><b>{t}:</b> ' + ", ".join(blob(x) for x in xs) + '</li>' for t, xs in srcs) + '</ul>')
    css = '<link rel="stylesheet" href="/anim/anim.css">'
    body = css + hero + lead + sec2 + sec3 + sec4 + secw + sec5 + sec6 + sec7 + sec8
    return ("Many chips (SRAM) joined by fast links: Inference Architecture Lab",
            "When a model is too big for one chip: why decode speed and cost are set by the latency of the links between chips, and where the weights should live (on-chip SRAM across many chips, DRAM on each chip, or a few chips with HBM).",
            body, False)


# ------------------------------------------------------------------------------------------------ why a builder would pick capacity-first


def why_facts():
    """Every figure of the 'why capacity-first' section and of the proposal-2 drawer, read from the results JSON, with asserts that stop the build if the data
    stops supporting a sentence. 8-bit weights unless a figure says otherwise."""
    D52, D49, D27M = J(J52), J(J49), open(os.path.join(ROOT, f"{INV}/inv27_physical_feasibility.md"), encoding="utf-8").read()
    R8 = {r["key"]: r for r in rows8()}
    spd = [R8[k]["spd"] for k in R8]
    hyb = [R8[k]["hyb"] for k in R8]
    lps = [R8[k][d] for k in R8 for d in ("lp", "gd") if R8[k][d] is not None]
    assert len(R8) == 5 and min(spd + hyb + lps) > 1 + NOISE * 0 and min(spd + hyb) > 1.2, "INV-52: capacity-first is no longer the cheapest in every workload run; the text needs rewording"
    cod = D52["cells"][CELLS[0][2]]
    tr = D52["cells"][CELLS[2][2]]
    avg = lambda e, k: sum(x[k] for x in e["seeds"].values()) / len(e["seeds"])   # noqa: E731
    cap, sp_, hy_ = cod["mid"]["cap-fp8"], cod["mid"]["spd-fp8"], cod["mid"]["hyb-fp8"]
    cap_b, sp_b, hy_b = cod["mid"]["capacity"], cod["mid"]["speed"], cod["mid"]["hyb-hbm1"]
    # one user's speed
    f_spd, f_hyb = avg(sp_, "tok_s_user") / avg(cap, "tok_s_user"), avg(hy_, "tok_s_user") / avg(cap, "tok_s_user")
    assert 3.5 < f_spd < 4.0 and 3.4 < f_hyb < 4.0, "INV-52: the one-user speed ratio moved"
    # the interactive knee (INV-47 via INV-49): capacity-first the cheapest, speed-first dearer
    kn = D49["knees"]["middle"]
    knee = kn["speed"]["usd_per_task"] / kn["capacity"]["usd_per_task"]
    assert kn["capacity"]["usd_per_task"] < min(kn["speed"]["usd_per_task"], kn["b200"]["usd_per_task"]) and 1.3 < knee < 1.6, "INV-49: the knee verdict moved"
    # links: 8-bit at 0.4 and 1.8 us (INV-52), 16-bit at 0.17, 0.4, 1.8 and 5 us (INV-49)
    hi = cod["hi"]
    c_lo, c_hi = cap["gmean_usd_2026_middle"], hi["cap-fp8"]["gmean_usd_2026_middle"]
    s_lo, s_hi = sp_["gmean_usd_2026_middle"], hi["spd-fp8"]["gmean_usd_2026_middle"]
    c_move, s_move = c_hi / c_lo - 1, s_hi / s_lo - 1
    assert abs(c_move) < 0.05 and s_move > 0.3, "INV-52: capacity-first's cost now moves with the link, or the SRAM design's no longer does"
    u_c8, u_s8 = avg(hi["cap-fp8"], "tok_s_user"), avg(hi["spd-fp8"], "tok_s_user")
    C49 = D49["cost"][CELLS[0][1]]["2026|middle"]
    c16 = {lv: C49[lv]["capacity"]["gmean"] for lv in ("low", "middle", "high", "5us")}
    s16 = {lv: C49[lv]["speed"]["gmean"] for lv in ("low", "middle", "high", "5us")}
    r16 = {lv: C49[lv]["speed"]["ratio_to_capacity"] for lv in ("low", "middle", "high", "5us")}
    c16_move, s16_move = c16["high"] / c16["low"] - 1, s16["high"] / s16["low"] - 1
    assert r16["low"] < 1 - NOISE and r16["5us"] > 1.1 and c16_move < 0.15 and s16_move > 0.4, "INV-49: the link sensitivity moved; the text needs rewording"
    assert hi["spd-fp8"]["ratio_to_capfp8_2026_middle"] > 1 + NOISE and hi["hyb-fp8"]["ratio_to_capfp8_2026_middle"] > 1 + NOISE, "INV-52: the SRAM designs are no longer dearer at 1.8 microseconds"
    # chips a copy
    chips = lambda e: e["seeds"]["1"]["chips_per_instance"]   # noqa: E731
    n_cap, n_spd, n_hyb = chips(cap), chips(sp_), chips(hy_)
    n_spd16, n_hyb16 = chips(sp_b), chips(hy_b)
    assert (n_cap, n_spd, n_hyb, n_spd16, n_hyb16) == (3, 112, 80, 280, 160), "INV-52: chips a copy moved"
    ch = J(f"{INV}/inv16_model_churn.json")["shapes"]
    moe = ch["moe-gqa"]["grid"]["cells"][0]["designs"]
    moe_cap, moe_spd = moe["capacity"]["chips_per_instance"], ch["moe-gqa"]["speed_chips_per_instance"]
    assert (moe_cap, moe_spd) == (6, 392) and ch["dense-gqa"]["speed_chips_per_instance"] == 280, "INV-16: chips per copy moved"
    # packaging
    assert "2.5D" in D27M and "committed to a few large buyers" in D27M and "814 mm2" in D27M and "no source states that a small buyer is refused" in D27M, "INV-27: the packaging text moved"
    # KV room: sessions per chip, 8 bits against 16 bits
    spc = lambda e: avg(e, "sessions_per_chip")   # noqa: E731
    k_cap, k_spd, k_hyb = spc(cap), spc(sp_), spc(hy_)
    k_cap16 = spc(cap_b)
    assert k_cap > 1.8 * k_cap16 and k_cap > 2 * max(k_spd, k_hyb), "INV-52: sessions per chip moved; the KV sentence needs rewording"
    half = cap["gmean_usd_2026_middle"] / cap_b["gmean_usd_2026_middle"]
    sp_move, hy_move = sp_["gmean_usd_2026_middle"] / sp_b["gmean_usd_2026_middle"], hy_["gmean_usd_2026_middle"] / hy_b["gmean_usd_2026_middle"]
    assert half < 0.5 and sp_move > 0.9 and hy_move > 1.2, "INV-52: the 8-bit gain no longer favours capacity-first"
    bind = {b["key"]: b["named"] for b in D52["binding"]}
    assert "KV" in (bind.get(f"{CELLS[0][2]}|1|hyb-fp8-mid") or ""), "INV-52: the hybrid's binding limit in coding is no longer KV capacity"
    return dict(spd=(min(spd), max(spd)), hyb=(min(hyb), max(hyb)), R8=R8, fast=f_spd, fast_h=f_hyb, tok=(avg(sp_, "tok_s_user"), avg(hy_, "tok_s_user"), avg(cap, "tok_s_user")),
                coding=(R8["coding"]["spd"], R8["coding"]["hyb"]), knee=knee, c_move=c_move, s_move=s_move, c_cost=(c_lo, c_hi), s_cost=(s_lo, s_hi), u_c8=u_c8, u_s8=u_s8,
                s_ratio_hi=(hi["spd-fp8"]["ratio_to_capfp8_2026_middle"], hi["hyb-fp8"]["ratio_to_capfp8_2026_middle"]), c16=c16, s16=s16, r16=r16, c16_move=c16_move, s16_move=s16_move,
                chips=(n_cap, n_spd, n_hyb, n_spd16, n_hyb16), moe=(moe_cap, moe_spd), kv=(k_cap, k_spd, k_hyb, k_cap16), half=half, sp_move=sp_move, hy_move=hy_move)


def why_section():
    """The section 'Why a builder would pick capacity-first': answer first, one bullet per reason with its number and source, then when speed-first is still right."""
    w = why_facts()
    R8 = w["R8"]
    mid_ = 0.4
    c = lambda t: P(t)   # noqa: E731
    lo, hi_ = w["spd"], w["hyb"]
    q = lambda n: f'<a class="rql" href="/questions#q-rq{n}">RQ-{n}</a>'   # noqa: E731
    answer = c(f'At 8-bit weights it has the lowest hardware cost per task in all five workloads run; it does not need fast chip-to-chip links; it takes {w["chips"][0]} chips a copy where the SRAM designs take {w["chips"][2]} to {w["chips"][1]}; '
               f'and it is built from a memory and packaging that already ship. What it gives up is one user\'s speed, alone on the system: {w["tok"][2]:.0f} tokens a second against {w["tok"][0]:.0f}.')
    items = [
        ('Lowest hardware cost per task at 8-bit weights, in every workload run.',
         f'Against capacity-first (1x), speed-first costs {fx(lo[0])} to {fx(lo[1])} and the hybrid {fx(hi_[0])} to {fx(hi_[1])} per task, and the DRAM many-chip designs {fx(min(x for r in R8.values() for x in (r["lp"], r["gd"]) if x is not None))} or more, '
         f'at {mid_:g} microseconds a ring step and 2026 middle prices (INV-52, INV-51; 70B coding, the measured trace, 90% tool share, reasoning and 8B).'),
        ('Robust across workloads.',
         f'The narrowest margin is 90% tool share ({fx(R8["coding90"]["hyb"])} to {fx(R8["coding90"]["spd"])}); reasoning is {fx(min(R8["reasoning"]["hyb"], R8["reasoning"]["spd"]))} to {fx(max(R8["reasoning"]["hyb"], R8["reasoning"]["spd"]))} and 8B coding {fx(R8["8b"]["hyb"])} to {fx(R8["8b"]["spd"])} (INV-52). '
         f'At the 70B interactive knee, 8-bit weights, speed-first costs {fx(w["knee"])} (INV-47, INV-49).'),
        ('No dependence on fast links.',
         f'From {mid_:g} to 1.8 microseconds a step, capacity-first\'s cost per task moves {abs(w["c_move"]) * 100:.0f}% and one user\'s speed goes from {w["tok"][2]:.0f} to {w["u_c8"]:.0f}; speed-first\'s cost rises {w["s_move"] * 100:.0f}% and its speed falls from {w["tok"][0]:.0f} to {w["u_s8"]:.0f}, and it stays dearer ({fx(w["s_ratio_hi"][0])}, hybrid {fx(w["s_ratio_hi"][1])}; INV-52, one seed at 1.8). '
         f'At 16-bit weights the speed-first result moves with the link: {fx(w["r16"]["low"])} of capacity-first at 0.17, {fx(w["r16"]["middle"])} at {mid_:g}, {fx(w["r16"]["high"])} at 1.8 and {fx(w["r16"]["5us"])} at 5 microseconds, while capacity-first\'s own cost rises {w["c16_move"] * 100:.0f}% from 0.17 to 1.8 and {(w["c16"]["5us"] / w["c16"]["low"] - 1) * 100:.0f}% at 5 (INV-49, INV-47b).'),
        ('Few chips a copy.',
         f'One 70B copy is {w["chips"][0]} chips, against {w["chips"][2]} for the hybrid and {w["chips"][1]} for speed-first ({w["chips"][4]} and {w["chips"][3]} at 16-bit weights). A larger mixture-of-experts shape (39B active) is {w["moe"][0]} chips against {w["moe"][1]} at 16-bit weights (INV-16): '
         f'a change of model changes capacity-first\'s copy by a few chips and the SRAM designs\' by over a hundred, so a fleet is not sized to one model for the chip\'s life ({q(18)} asks which parts of a chip can be fixed when models change).'),
        ('Known parts and packaging.',
         f'The memory is HBM on a 2.5D interposer, the capacity tier shipped accelerators use, on a 350 mm2 logic die; the speed-first chip is a die of 814 mm2 against a reticle limit of 830 mm2, in {w["chips"][1]} to {w["chips"][3]} copies (INV-27, a first estimate). '
         f'Supply of HBM and interposer slots is reported committed to a few large buyers, and no source says a small buyer is refused or served; that holds for both designs, each uses HBM.'),
        ('KV room for waiting agent sessions.',
         f'On 70B coding at 8-bit weights capacity-first holds {w["kv"][0]:.1f} sessions a chip against {w["kv"][1]:.1f} (speed-first) and {w["kv"][2]:.1f} (hybrid); halving the weights doubled its sessions a chip ({w["kv"][3]:.1f} to {w["kv"][0]:.1f}) and halved its cost per task ({w["half"]:.2f}x of its 16-bit cost), '
         f'while the SRAM designs\' cost per task changed to {w["sp_move"]:.2f}x and {w["hy_move"]:.2f}x of theirs (INV-52). The hybrid\'s binding limit in this cell is KV capacity.'),
    ]
    lis = "".join(f'<li><b>{t}</b> {c(x)}</li>' for t, x in items)
    short = c(f'<ul class="mcneeds"><li>Cost per task: {fx(lo[0])} to {fx(lo[1])} (speed-first) and {fx(hi_[0])} to {fx(hi_[1])} (hybrid) of capacity-first, in all five workloads, 8-bit weights.</li>'
              f'<li>Robust: the narrowest margin is {fx(R8["coding90"]["hyb"])}; reasoning is {fx(min(R8["reasoning"]["hyb"], R8["reasoning"]["spd"]))} or more.</li>'
              f'<li>Links: its cost moves {abs(w["c_move"]) * 100:.0f}% from 0.4 to 1.8 microseconds a step; speed-first\'s moves {w["s_move"] * 100:.0f}%.</li>'
              f'<li>Chips: {w["chips"][0]} a copy against {w["chips"][2]} to {w["chips"][1]}.</li>'
              '<li>Parts: HBM on a 2.5D interposer, no new packaging.</li>'
              f'<li>KV room: {w["kv"][0]:.1f} sessions a chip against {w["kv"][1]:.1f} and {w["kv"][2]:.1f}.</li></ul>')
    still = c(f'A product sold on one user\'s speed. At 8-bit weights the SRAM many-chip designs serve one user alone {w["tok"][0]:.0f} (speed-first) and {w["tok"][1]:.0f} (hybrid) tokens a second against {w["tok"][2]:.0f}, {w["fast"]:.1f} times faster, '
              f'for {fx(w["coding"][0])} to {fx(w["coding"][1])} the hardware cost per task at full load, for the coding agent (70B model). That premium is a price for latency, and capacity-first cannot buy it with more memory, because bandwidth binds first.')
    drawer = ('<details class="drawer" id="mc-why-detail"><summary>Each reason with its number, its workload and its source</summary>'
              f'<p class="inshort"><b>In short.</b> Six reasons, each read from the results files named below; every cost is per successful task against capacity-first at the same 8-bit weights unless a figure says 16-bit.</p><ul class="mcneeds">{lis}</ul>'
              f'<p class="src">{tag("R4")} Sources: {blob(M52)}, {blob(M51)}, {blob(M49)}, {blob(M47)}, {blob(f"{INV}/inv16_model_churn.md")}, {blob(f"{INV}/inv27_physical_feasibility.md")}.</p></details>')
    return (f'<p><b>Answer.</b> {answer}</p>{drawer}<p><b>When speed-first is still right.</b> {still}</p>'), w


def why_card():
    """The closed 'Why pick it' drawer on proposal 2: the six reasons in one line each, linking to the section."""
    w = why_facts()
    R8 = w["R8"]
    lo, hi_ = w["spd"], w["hyb"]
    li = [f'Lowest hardware cost per task at 8-bit weights in all five workloads run: speed-first {fx(lo[0])} to {fx(lo[1])}, hybrid {fx(hi_[0])} to {fx(hi_[1])} of its cost (INV-52).',
          f'Robust across workloads: the narrowest margin is {fx(R8["coding90"]["hyb"])} (90% tool share), reasoning {fx(min(R8["reasoning"]["hyb"], R8["reasoning"]["spd"]))} or more, the interactive knee {fx(w["knee"])} (INV-52, INV-47).',
          f'No dependence on fast links: its cost per task moves {abs(w["c_move"]) * 100:.0f}% from 0.4 to 1.8 microseconds a step, speed-first\'s {w["s_move"] * 100:.0f}% (INV-52, INV-49).',
          f'Few chips a copy: {w["chips"][0]} against {w["chips"][2]} to {w["chips"][1]} for one 70B copy, so a fleet survives a change of model.',
          'Known parts: HBM on a 2.5D interposer, no new packaging; supply to a small buyer is not shown either way (INV-27).',
          f'KV room for waiting agent sessions: {w["kv"][0]:.1f} sessions a chip against {w["kv"][1]:.1f} and {w["kv"][2]:.1f} at 8-bit weights (INV-52).']
    return ('<details class="drawer" id="p-capacity-why"><summary>Why pick it</summary>' + P("<ul>" + "".join(f"<li>{x}</li>" for x in li) + "</ul>")
            + f'<p class="src">Cost is hardware cost per task, coding agent (70B model) unless stated, 8-bit weights on every design. Speed-first is {w["fast"]:.1f} times faster for one user at {fx(w["coding"][0])} to {fx(w["coding"][1])} the cost per task. '
            'More in <a href="/many-chips#why-capacity-first">why a builder would pick capacity-first</a>.</p></details>')


def pointer(prefix="Many chips (SRAM) joined by fast links"):
    return f'<p class="nextinline"><b>Many chips.</b> {prefix}, and where the weights should live, have a page of their own: <a href="/many-chips">many chips joined by fast links</a>.</p>'
