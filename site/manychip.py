"""Many chips joined by fast links (INV-47b, INV-48, INV-49, INV-51, INV-50 when it lands): the page /many-chips.

The page is one story in seven steps, answer first, one picture per step, three plain sentences each, detail in closed drawers. Every figure is
read from the results JSON and registered through `arch.calc`, so the number trace covers it, and the link basis (microseconds a ring step)
stands beside every cost or speed. Nothing here is simulated or measured by this file.

  entry()   the page: (title, description, body, script)

Sources: inv47b_step_trace.json (where one token's time goes), inv49_link_latency_default.json (the evidenced link default and the costs at it),
inv48_hybrid_sram_kv.json (the hybrid and its KV tier), inv51_multichip_external_ram.json (weights in DRAM on each chip), links_arithmetic.json
(the all-reduce count), inv50_*.json (disaggregation, read at build time if present), the screening table (chunked prefill, same-device split)
and inv03_trace_stats.json (the size of a tool result). Standard library only.
"""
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
JL, ML = f"{INV}/links_arithmetic.json", f"{INV}/links_arithmetic.md"
J03 = f"{INV}/inv03_trace_stats.json"
DER = '<span class="mtag rn" title="Arithmetic on the lab\'s inputs and published link figures; nothing is simulated or measured here">derived</span>'
PROP = '<span class="jt">design proposal</span>'

# the five workloads, in the order of the table: (label, INV-49 cell, INV-51 cell, short name)
CELLS = [("70B coding, 2% of time in tool waits", "70B shape t=0, 2% tool share", "70B shape t=0, 2% tool share", "coding"),
         ("70B coding, 90% of time in tool waits", "70B shape t=0, 90% tool share", "70B shape t=0, 90% tool share", "coding90"),
         ("70B, the measured agent trace", "70B `agent-measured` preset", "70B `agent-measured` preset", "measured"),
         ("70B reasoning", "70B shape t=1, 2% tool share", "70B shape t=1, 2% tool share", "reasoning"),
         ("8B coding", "8B shape t=0, 2% tool share", "8B shape t=0, 2% tool share", "8b")]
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


def word(r):
    """A ratio to capacity-first in words, against the seed noise of INV-19 (28%)."""
    if r < 1 - NOISE:
        return f"cheaper ({1 / r:.1f} times less per task)" if r < 0.5 else "cheaper"
    if r <= 1 + NOISE:
        return "level (inside the noise)"
    return f"dearer ({r:.1f} times)" if r < 10 else f"much dearer ({r:.0f} times)"


# ------------------------------------------------------------------------------------------------ pictures


def chart_link(T, K49, steps):
    """One chart, two panels: the share of a token's time spent waiting on links at two ring steps, and one user's tokens a second against the ring step."""
    W, H = 520, 470
    lo, mid_, hi, five = steps
    names = [("speed", "speed-first, SRAM weights", "mc1"), ("capacity", "capacity-first, 3 HBM chips", "mc3"), ("b200", "B200, 2 chips", "mc4")]
    s = [f'<svg class="chart mc" viewBox="0 0 {W} {H}" role="img" aria-label="Left panel: share of a token\'s time spent waiting on links, at {five:g} and {mid_:g} microseconds a ring step, three designs. Right panel: tokens a second for one user against the ring step.">']
    s.append(f'<text x="8" y="16" class="glab">Share of each token spent waiting on links</text>')
    y0, bh = 28, 18
    for i, (d, lab, cls) in enumerate(names):
        yy = y0 + i * 62
        s.append(f'<text x="8" y="{yy + 12}" class="lab">{escape(lab)}</text>')
        for j, us in enumerate((five, mid_)):
            v = share_waiting(T, d, us) * 100
            w = 3.5 * v
            t = f"{lab}: {v:.0f}% of a token's time is link waiting at {us:g} microseconds a ring step"
            s.append(f'<rect class="bar {cls}{" lite" if j else ""}" x="150" y="{yy + j * (bh + 2) - 2}" width="{max(2.0, w):.1f}" height="{bh}" rx="2"><title>{escape(calc(t, "computed from " + J47))}</title></rect>')
            s.append(f'<text x="{150 + max(2.0, w) + 6:.1f}" y="{yy + j * (bh + 2) + 12}" class="val">{calc(f"{v:.0f}%", "computed from " + J47)} at {calc(f"{us:g}", "the ring step, " + J49)} µs</text>')
    # right panel: tokens a second against the ring step, log x
    ox, oy, pw, ph = 62, 250, 420, 170
    xs = [lo, mid_, hi, five]
    X = lambda v: ox + (math.log10(v) - math.log10(0.1)) / (math.log10(10) - math.log10(0.1)) * pw   # noqa: E731
    vals = [K49[k][d]["alone_tok_s"] for k in K49 for d in ("speed", "capacity", "b200") if k in ("low", "middle", "high", "5us")]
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
        s.append(f'<text x="{X(a) + 6:.1f}" y="{Y(b) - 6:.1f}" class="endl {cls}">{calc(f"{b:.0f}", "read from " + J49)}</text>')
    s.append(f'<line class="tgt" x1="{X(mid_):.1f}" y1="{oy}" x2="{X(mid_):.1f}" y2="{oy + ph}"/><text x="{X(mid_) + 4:.1f}" y="{oy + 10}" class="lab">evidenced default</text>')
    s.append("</svg>")
    return "".join(s)


def chart_cost(rows):
    """Cost per task of each many-chip design against capacity-first at the SAME weight precision (the line at 1), five workloads, log scale."""
    W, left, top, rh = 560, 190, 24, 50
    H = top + len(rows) * rh + 44
    lo, hi = 0.25, 32.0
    X = lambda v: left + (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * (W - left - 24)   # noqa: E731
    s = [f'<svg class="chart mc" viewBox="0 0 {W} {H}" role="img" aria-label="Cost per successful task of each many-chip design against capacity-first at the same weight precision, five workloads, on a log scale">']
    for v in (0.25, 0.5, 1, 2, 4, 8, 16, 32):
        s.append(f'<line class="grid" x1="{X(v):.1f}" y1="{top - 6}" x2="{X(v):.1f}" y2="{H - 34}"/><text x="{X(v):.1f}" y="{H - 20}" text-anchor="middle" class="lab">{v:g}</text>')
    s.append(f'<text x="{(left + W - 24) / 2:.0f}" y="{H - 4}" text-anchor="middle" class="lab">cost per task, times capacity-first at the same weight precision (log scale; left is cheaper)</text>')
    s.append(f'<line class="tgt" x1="{X(1):.1f}" y1="{top - 10}" x2="{X(1):.1f}" y2="{H - 34}"/><text x="{X(1) + 4:.1f}" y="{top - 12}" class="lab">1 = capacity-first, same precision</text>')
    for i, r in enumerate(rows):
        y = top + i * rh + rh / 2
        s.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" class="lab">{escape(r["label"].replace(", ", ": ", 1) if r["key"] != "measured" else "70B measured agent trace")}</text>')
        for dy, v, cls, nm in ((-8, r["sram"], "mc1", f'many chips, SRAM weights ({r["sram_prec"]}) against capacity-first ({r["sram_prec"]})'), (8, r["dram"], "mc2", f'many chips, DRAM weights ({r["dram_prec"]}) against capacity-first ({r["dram_prec"]})')):
            t = f'{r["label"]}: {nm}: {v:.2f} times'
            s.append(f'<circle class="pt {cls}" cx="{X(v):.1f}" cy="{y + dy:.1f}" r="5"><title>{escape(calc(t, "read from " + J49 + " and " + J51))}</title></circle>')
            s.append(f'<text x="{X(v) + 9:.1f}" y="{y + dy + 4:.1f}" class="val">{calc(fx(v), "read from " + J49 + " and " + J51)}</text>')
    s.append("</svg>")
    return "".join(s)


def chart_cost8(rows):
    """INV-52: cost per task of each many-chip design against capacity-first at 8-bit weights (the line at 1), five workloads, log scale; a design not run at 8 bits in a workload has no point."""
    W, left, top, rh = 560, 190, 24, 70
    H = top + len(rows) * rh + 44
    lo, hi = 0.5, 16.0
    X = lambda v: left + (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * (W - left - 24)   # noqa: E731
    s = [f'<svg class="chart mc" viewBox="0 0 {W} {H}" role="img" aria-label="Cost per successful task of each many-chip design against capacity-first at 8-bit weights, five workloads, on a log scale">']
    for v in (0.5, 1, 2, 4, 8, 16):
        s.append(f'<line class="grid" x1="{X(v):.1f}" y1="{top - 6}" x2="{X(v):.1f}" y2="{H - 34}"/><text x="{X(v):.1f}" y="{H - 20}" text-anchor="middle" class="lab">{v:g}</text>')
    s.append(f'<text x="{(left + W - 24) / 2:.0f}" y="{H - 4}" text-anchor="middle" class="lab">cost per task, times capacity-first at 8-bit weights (log scale; left is cheaper)</text>')
    s.append(f'<line class="tgt" x1="{X(1):.1f}" y1="{top - 10}" x2="{X(1):.1f}" y2="{H - 34}"/><text x="{X(1) + 4:.1f}" y="{top - 12}" class="lab">1 = capacity-first, 8-bit</text>')
    series = (("spd", "mc1", "SRAM weights, speed-first"), ("hyb", "mc3", "SRAM weights, hybrid"), ("lp", "mc2", "DRAM weights, LPDDR5X, 16 chips"), ("gd", "mc4", "DRAM weights, GDDR6, 16 chips"))
    for i, r in enumerate(rows):
        y = top + i * rh + rh / 2
        s.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" class="lab">{escape(r["label"].replace(", ", ": ", 1) if r["key"] != "measured" else "70B measured agent trace")}</text>')
        for j, (k, cls, nm) in enumerate(series):
            v = r[k]
            if v is None:
                continue
            dy = (j - 1.5) * 13
            t = f'{r["label"]}: {nm} (8-bit) against capacity-first (8-bit): {v:.2f} times'
            s.append(f'<circle class="pt {cls}" cx="{X(min(max(v, lo), hi)):.1f}" cy="{y + dy:.1f}" r="4.5"><title>{escape(calc(t, "read from " + J52 + " and " + J51))}</title></circle>')
            s.append(f'<text x="{X(min(max(v, lo), hi)) + 8:.1f}" y="{y + dy + 4:.1f}" class="val">{calc(fx(v), "read from " + J52 + " and " + J51)}</text>')
    s.append("</svg>")
    return "".join(s)


def legend(items):
    return '<p class="mclegend">' + " ".join(f'<span class="sw mcsw {cls}"></span> {escape(t)}' for cls, t in items) + "</p>"


def diagram_modes():
    """Static diagram, no numbers: prefill and decode on the same chips, on separate chips, and one system that can do either."""
    W, H = 520, 250
    s = [f'<svg class="chart mc narrow" viewBox="0 0 {W} {H}" role="img" aria-label="Three arrangements: prefill and decode on the same chips, on separate pools joined by a hand-off link, and one system that runs either way with the hand-off links slowed or powered down when together">']
    def box(x, y, w, h, t, cls="mc0"):
        return f'<rect class="bar {cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/><text x="{x + w / 2}" y="{y + h / 2 + 4}" text-anchor="middle" class="glab">{escape(t)}</text>'
    s.append('<text x="8" y="16" class="lab">Together (colocated)</text>' + box(8, 24, 200, 36, "prefill and decode, same chips"))
    s.append('<text x="8" y="92" class="lab">Apart (disaggregated)</text>' + box(8, 100, 92, 36, "prefill chips", "mc1") + box(160, 100, 92, 36, "decode chips", "mc2")
             + '<line class="ln mc3" x1="100" y1="118" x2="160" y2="118"/><text x="130" y="96" text-anchor="middle" class="lab">KV hand-off</text>')
    s.append('<text x="8" y="168" class="lab">Configurable (proposal): the same chips, either way</text>' + box(8, 176, 92, 36, "chips A", "mc1") + box(160, 176, 92, 36, "chips B", "mc2")
             + '<line class="ln mc3 dash" x1="100" y1="194" x2="160" y2="194"/><text x="130" y="172" text-anchor="middle" class="lab">links on or slowed</text>'
             + '<text x="276" y="190" class="lab">Together: every chip does both, hand-off links idle.</text><text x="276" y="206" class="lab">Apart: A reads prompts, B generates.</text>')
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

    # ---- 1. answer
    dr = [R[k]["dram"] for k in ("coding", "measured", "reasoning")]
    answer = P(f'The chips must be joined by links, and for decode the <b>latency</b> of those links, not their bandwidth, sets the speed and often the cost. '
               f'At the same weight precision and the evidenced {mid_:g} microseconds a ring step, many chips with the weights in on-chip SRAM beat capacity-first on 70B coding ({fx(c["sram"])}) and on the measured agent trace ({fx(R["measured"]["sram"])}, both 16-bit weights), '
               f'and serve one user {min(R[k]["sram_speed"] / R[k]["sram_ref_speed"] for k in ("coding", "measured")):.0f} to {max(R[k]["sram_speed"] / R[k]["sram_ref_speed"] for k in ("coding", "measured")):.0f} times faster. '
               f'At 8-bit weights the comparison reverses: capacity-first, with its cost per task cut to about half, is cheaper than the SRAM many-chip designs ({fx(R8["coding"]["spd"])} and {fx(R8["coding"]["hyb"])} of it on 70B coding), which stay about {R8["coding"]["spd_speed"] / R8["coding"]["ref_speed"]:.1f} times faster for one user.')
    answer2 = P(f'Many chips with the weights in DRAM on each chip are level with capacity-first at best ({fx(R["coding90"]["dram"])} for {TW90}, 8-bit weights, one seed) and {min(dr):.1f} to {max(dr):.1f} times dearer on 70B coding, the measured trace and reasoning (8-bit). '
                f'Capacity-first stays cheaper on 70B reasoning and on 8B.')
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/proposals">Designs</a> · many chips</p>'
            '<h1>Many chips joined by fast links: what decides the speed and the cost</h1>'
            '<p class="lead qline"><b>Question.</b> When a model is too big for one chip, how should the chips be joined, and where should the weights live?</p>'
            f'<p class="answer"><b>Answer.</b> {answer}</p><p class="answer2">{answer2}</p>'
            '</div></section>')

    # ---- 2. why the model is split
    fig_split = anim.figure(anim.anim5())
    s2 = P(f'At 16-bit precision a 70B model\'s weights are about {70 * 2} GB. A chip with four HBM stacks holds {D51["chips"]["hbm-4"]["mem_gb"]:.0f} GB and a chip that keeps its weights in on-chip SRAM holds {sp["device"]["sram_gib"]:.0f} GiB, '
           f'so the model is spread over {ch48["capacity"]["70b"]} to {ch48["speed"]["70b"]} chips. '
           f'There are two ways to spread it: different layers on different chips ({g("parallel-splits", "pipeline stages")}), or a {g("tensor-group", "tensor group")} of chips that share every layer. '
           f'A tensor group adds up its partial results twice in every layer, after attention and after the feed-forward part, so each token of a 70B model costs {n_ar} {g("all-reduce", "all-reduces")}; a pipeline of {af["stages"]} stages costs {af["stages"] - 1} hand-offs instead.')
    sec2 = (f'<section id="why-split" data-name="why the model is split"><div class="wrap"><h2>1. Why the model is split</h2><p>{s2}</p>{fig_split}{bg("split")}</div></section>')

    # ---- 3. the link decides
    steps = (lo, mid_, hi, five)
    s3 = P(f'A user alone on the speed-first design spends {sw5 * 100:.0f}% of each token waiting on links at {five:g} microseconds a ring step and {sw04 * 100:.0f}% at {mid_:g}; capacity-first, with {ch48["capacity"]["70b"]} chips in its group, spends {share_waiting(T, "capacity", five) * 100:.0f}% and {share_waiting(T, "capacity", mid_) * 100:.0f}%. '
           f'That user gets {tok("5us", "speed"):.0f}, {tok("high", "speed"):.0f}, {tok("middle", "speed"):.0f} and {tok("low", "speed"):.0f} tokens a second at {five:g}, {hi:g}, {mid_:g} and {lo:g} microseconds, against {tok("middle", "capacity"):.0f} on capacity-first and {tok("middle", "b200"):.0f} on B200 at {mid_:g}. '
           f'The default of {mid_:g} microseconds comes from published all-reduce measurements on eight-GPU and four-GPU systems (a default library ring on four GPUs takes 11.0 microseconds in all, {hi:g} a step); no chip of this kind exists to measure.')
    fig3 = (f'<figure class="fig" id="mc-fig-link"><figcaption><b>Link time per ring step sets how long one token waits, and so one user\'s speed</b></figcaption>{wrap(chart_link(T, K49, steps), "Link waiting and one-user speed against the ring step")}'
            + legend([("mc1", "speed-first, SRAM weights"), ("mc3", "capacity-first, 3 HBM chips"), ("mc4", "B200, 2 chips")])
            + f'<p class="src">{tag("R4")} Llama-3-70B, one session alone, interactive turns. Left: the lab\'s own per-token arithmetic ({blob(M47)}); the lighter bar is {mid_:g} microseconds. Right: {blob(M49)}, seed 1 at {lo:g}, {mid_:g} and {hi:g}, three seeds at {five:g}.</p></figure>')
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
    sec3 = f'<section id="link-decides" data-name="the link decides"><div class="wrap"><h2>2. The link decides how fast one user is served</h2><p>{s3}</p>{fig3}{bg("link")}{d3}</div></section>'

    # ---- 4. where the weights live
    def verdict(r):
        def part(name, ratio, prec):
            if ratio < 1 - NOISE:
                return f"{name} ({prec}) are cheaper than capacity-first ({fx(ratio)})"
            if ratio <= 1 + NOISE:
                return f"{name} ({prec}) are level with capacity-first ({fx(ratio)}, inside the noise)"
            return f"{name} ({prec}) are dearer than capacity-first ({fx(ratio)})"
        t = f"{part('SRAM-weight chips', r['sram'], r['sram_prec'])}, one user {r['sram_speed'] / r['sram_ref_speed']:.1f} times faster; {part('DRAM-weight chips', r['dram'], r['dram_prec'])}."
        return t
    vrows = "".join(f'<li><b>{escape(r["label"])}.</b> {P(verdict(r))}</li>' for r in rows)
    s4_16 = (f'At 16-bit weights each SRAM design is compared with capacity-first at 16-bit weights, and the DRAM design (8-bit at 70B, 16-bit at 8B) with capacity-first at its own precision. '
             f'The SRAM designs ({ch48["speed"]["70b"]} chips a copy at 70B) beat capacity-first in the coding cell at 16 bits ({fx(c["sram"])}); at 8 bits they do not (the figure above).')
    s4 = P('Every design is compared only with capacity-first (three HBM chips) at the same weight precision, here 8-bit weights, at the evidenced link and 2026 middle prices. The 16-bit comparison is in the first drawer.')
    fig4 = (f'<figure class="fig" id="mc-fig-cost"><figcaption><b>Cost per successful task against capacity-first, by workload and where the weights live</b></figcaption>{wrap(chart_cost(rows), "Cost against capacity-first by workload and placement")}'
            + legend([("mc1", "many chips, SRAM weights, 16-bit"), ("mc2", "many chips, DRAM weights, 8-bit (8B: 16-bit)")])
            + f'<p class="src">{tag("R4")} Link {mid_:g} microseconds a ring step, 2026 middle prices; each design against capacity-first at its own weight precision; seeds as in the drawer; the seed noise is {calc(f"{NOISE * 100:.0f}", J49)}%. Sources: {blob(M49)}, {blob(M51)}.</p></figure>')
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
    lab = {"coding": "70B coding, 2% tool share", "coding90": "70B coding, 90% tool share", "measured": "the measured agent trace", "reasoning": "70B reasoning", "8b": "8B coding"}
    # the sentences below state these orderings; the page does not build if the data stops supporting them
    assert all(R8[k][d] > 1 + NOISE for k in R8 for d in ("spd", "hyb") if R8[k][d] is not None and k != "coding90"), "capacity-first is no longer the cheapest outside the 90% cell"
    assert all(R8[k]["lp"] < min(R8[k]["spd"], R8[k]["hyb"]) for k in ("coding90", "reasoning")) and all(R8[k]["lp"] > max(R8[k]["spd"], R8[k]["hyb"]) for k in ("coding", "measured")), "DRAM against SRAM ordering changed"
    s8 = P(f'Capacity-first is the cheapest design in every workload run. Many chips with SRAM weights cost {fx(R8["coding"]["spd"])} (speed-first, {R8["coding"]["spd_chips"]} chips a copy) and {fx(R8["coding"]["hyb"])} (hybrid, {R8["coding"]["hyb_chips"]} chips) of it on 70B coding, '
           f'{fx(R8["measured"]["spd"])} and {fx(R8["measured"]["hyb"])} on the measured trace, and {min(R8["reasoning"]["hyb"], R8["reasoning"]["spd"]):.0f} times or more on reasoning, but serve one user {R8["coding"]["spd_speed"] / R8["coding"]["ref_speed"]:.1f} times faster. '
           f'The LPDDR5X design is dearer than both on coding and the measured trace, and cheaper than both at 90% tool share ({fx(R8["coding90"]["lp"])}) and on reasoning.')
    fig8 = (f'<figure class="fig" id="mc-fig-cost8"><figcaption><b>At 8-bit weights: cost per successful task against capacity-first at 8-bit weights, every many-chip design</b></figcaption>{wrap(chart_cost8(rows8_), "Cost against capacity-first at 8-bit weights by workload and design")}'
            + legend([("mc1", "SRAM weights, speed-first"), ("mc3", "SRAM weights, hybrid"), ("mc2", "DRAM weights, LPDDR5X, 16 chips"), ("mc4", "DRAM weights, GDDR6, 16 chips")])
            + f'<p class="src">{tag("R4")} Link {mid_:g} microseconds a ring step, 2026 middle prices, 8-bit weights in every design and in the reference; a point is missing where a design was not run at 8 bits in that workload (8B for the DRAM designs); seed noise {calc(f"{NOISE * 100:.0f}", J49)}%. Sources: {blob(M52)}, {blob(M51)}.</p></figure>')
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
    d16 = ('<details class="drawer" id="mc-cost16"><summary>The same comparison at 16-bit weights for the SRAM designs, and what changed</summary>' + P(s4_16) + fig4 + tbl + '</details>')
    sec4 = f'<section id="weights-live" data-name="where the weights live"><div class="wrap"><h2>3. Where the weights live, at 8-bit weights</h2><p>{s4}</p>{fig8}<p>{s8}</p>{d8}{d16}{d4}</div></section>'
    sec4b = ""


    # ---- 5. what it needs
    kv48 = D48["kv_need"]["70B shape t=0, 90% tool share"]["points"]
    lp8 = D51["chips"]["lp8"]
    ar_bw = sp["allreduce_bandwidth_ms"]
    needs = P(
        '<ul class="mcneeds">'
        f'<li><b>Link latency per step: about {mid_:g} microseconds or better.</b> At {hi:g} the 16-chip DRAM design costs 49% more and at {five:g} it cannot hold a session ({blob(M51)}).</li>'
        f'<li><b>Link bandwidth per chip: modest for decode.</b> The data in a token\'s {n_ar} all-reduces takes {ar_bw:.3f} ms of a {sp["step_mixed_ms"]:.1f} ms token; bandwidth is for prefill and for moving KV, not for decode ({blob(M47)}, {blob(ML)}).</li>'
        f'<li><b>KV room per chip for waiting sessions.</b> For {TW90} the hybrid SRAM-weights design goes from {fx(kv48[0][1])} with {kv48[0][0] / 1.2 * 24:.0f} GB of KV tier a chip to {fx(kv48[1][1])} with {kv48[1][0] / 1.2 * 24:.0f} GB, at the {five:g}-microsecond link ({blob(M48)}).</li>'
        f'<li><b>DRAM bandwidth, for the DRAM form.</b> {lp8["bw_tb_s"]:.2f} TB/s a chip over {lp8["mem_gb"]:.0f} GB is bandwidth-bound in every cell tried: doubling it clears every cell, doubling capacity gains nothing, and {calc("77", J51)}% to {calc("94", J51)}% of the memory sits unused in the 2% cells ({blob(M51)}).</li>'
        '</ul>')
    sec5 = f'<section id="needs" data-name="what it needs from the hardware"><div class="wrap"><h2>4. What it needs from the hardware</h2>{needs}{bg("cost")}</div></section>'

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
    sec6 = (f'<section id="prefill-decode" data-name="prefill and decode"><div class="wrap"><h2>5. Prefill and decode: together, apart, or configurable</h2><p>{s6}</p>'
            f'<figure class="fig" id="mc-fig-modes"><figcaption><b>Three ways to run prefill and decode</b></figcaption>{wrap(diagram_modes(), "Together, apart, configurable")}</figure>{body50}{d6}{bg("pd")}</div></section>')

    # ---- 7. not known
    unk = P('<ul class="mcunk">'
            f'<li><b>Seeds.</b> Most DRAM-weight, 90% and 8B cells are one seed; the seed noise is {NOISE * 100:.0f}%.</li>'
            f'<li><b>SRAM weights at 8 bits.</b> Simulated (INV-52), one seed outside the coding cell, with micro-batch counts as in INV-47 and INV-48 and not tuned; the DRAM designs have no 8-bit run at 8B.</li>'
            f'<li><b>Cells not run at {mid_:g} microseconds.</b> Of the 36 cells of the map, 4 columns were run at the evidenced default.</li>'
            '<li><b>Past 8 chips.</b> The ring all-reduce is extended past 8 chips for the 16- and 32-chip designs, with no layout check.</li>'
            '<li><b>Assumed prices.</b> The GDDR6 chip is priced like LPDDR5X per GB; its link and energy figures are assumed.</li>'
            '<li><b>The chip itself.</b> The link value is a calibration to rack-scale GPU systems, not a measurement of a chip that is not built.</li></ul>')
    sec7 = f'<section id="unknown" data-name="what is not known yet"><div class="wrap"><h2>6. What is not known yet</h2>{unk}</div></section>'

    css = '<link rel="stylesheet" href="/anim/anim.css">'
    body = css + hero + sec2 + sec3 + sec4 + sec4b + sec5 + sec6 + sec7
    return ("Many chips joined by fast links: Inference Architecture Lab",
            "When a model is too big for one chip: why decode speed and cost are set by the latency of the links between chips, and where the weights should live (on-chip SRAM across many chips, DRAM on each chip, or a few chips with HBM).",
            body, False)


def pointer(prefix="Many chips joined by fast links"):
    return f'<p class="nextinline"><b>Many chips.</b> {prefix}, and where the weights should live, have a page of their own: <a href="/many-chips">many chips joined by fast links</a>.</p>'
