"""The DRAM supply outlook (INV-33, RQ-27): a section for /hardware. Every figure is read from results/investigation/inv33_dram_supply_outlook.json
(and the die-cost feed inside it) and registered through `arch.calc`, so the number trace covers it.

  dram_html()   the section: answer first, the timeline graphic, then closed drawers (forecasts, prices per GB, capacity ramps, what published work says)
  card_facts()  the figures the RQ-27 card on /questions quotes

Standard library only.
"""
from html import escape

import refs
from arch import J, blob, calc, tag
from charts import wrap

INV = "results/investigation"
JD, MD = f"{INV}/inv33_dram_supply_outlook.json", f"{INV}/inv33_dram_supply_outlook.md"
JT = '<span class="jt">judgement</span>'
SEG = {"DDR5 and commodity DRAM": "DDR5 (commodity DRAM)", "LPDDR5X": "LPDDR5X", "HBM": "HBM"}
CHECK = {"primary": "Primary document read", "secondary only": "Secondary only (primary not public)", "none found": "No source found"}
READ = {"page": "page read", "pdf": "document read", "summary": "search summary only"}


def c(s, path=JD):
    return calc(s, f"computed from {path}")


def ql(t):
    y = int(t)
    return f"{y} Q{round((t - y) * 4) + 1}"


def card_facts():
    D = J(JD)
    V, H, P = D["verdict"], D["die_cost"]["held_by_year"], D["prices"]
    return {"first": ql(V["analyst_first_relief_commodity"][0]), "last": ql(V["analyst_first_relief_commodity"][2]), "median": ql(V["analyst_first_relief_commodity"][1]),
            "lp26": P["lpddr5x"]["2026"]["values"][1], "node_max": max(h["node_max"] for h in H.values()),
            "mem_min": min(h["memory_distance_min"] for h in H.values()), "mem_max": max(h["memory_distance_max"] for h in H.values())}


# ----------------------------------------------------------------------------------------------------------------------
# Timeline: segment x year
# ----------------------------------------------------------------------------------------------------------------------
def timeline_svg(D):
    W, L, R, T0, rowh = 640, 150, 14, 30, 78
    x0, x1 = D["timeline"]["x0"], D["timeline"]["x1"]
    H = T0 + 3 * rowh + 14
    iw = W - L - R

    def px(t):
        return L + (min(max(t, x0), x1) - x0) / (x1 - x0) * iw
    s = [f'<svg class="chart dram" viewBox="0 0 {W} {H}" role="img" aria-label="Shortage and first relief by segment and year: the spread of analyst forecasts and the makers\' statements">']
    for yr in range(2026, 2031):
        x = px(yr)
        s.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{T0 - 4}" y2="{H - 12}"/><text class="lab" x="{x + 4:.1f}" y="{T0 - 10}">{c(str(yr))}</text>')
    S = D["spread"]
    dd = S["DDR5 and commodity DRAM"]
    for i, seg in enumerate(D["timeline"]["segments"]):
        y = T0 + i * rowh
        sp = S[seg]
        inferred = sp["analyst_n"] == 0
        a0, a1, am = (dd["analyst_first_relief_min"], dd["analyst_first_relief_max"], dd["analyst_first_relief_median"]) if inferred else (sp["analyst_first_relief_min"], sp["analyst_first_relief_max"], sp["analyst_first_relief_median"])
        cls = " inferred" if inferred else ""
        s.append(f'<text class="glab" x="{L - 8}" y="{y + 22}" text-anchor="end">{SEG[seg]}</text>')
        s.append(f'<rect class="drshort{cls}" x="{px(x0):.1f}" y="{y + 8}" width="{px(am) - px(x0):.1f}" height="22"><title>{SEG[seg]}: shortage to the median first relief</title></rect>')
        if a1 > a0:
            s.append(f'<rect class="drspread{cls}" x="{px(a0):.1f}" y="{y + 8}" width="{px(a1) - px(a0):.1f}" height="22"><title>{SEG[seg]}: spread of analysts\' first relief</title></rect>')
        co = [f for f in D["forecasts"] if f["segment"] == seg and f["type"] == "company guidance" and f["easing_year"] is not None]
        if co:
            lo, hi = min(f["easing_year"] for f in co), max(f["easing_year"] for f in co)
            s.append(f'<line class="drco" x1="{px(lo):.1f}" x2="{px(hi):.1f}" y1="{y + 50}" y2="{y + 50}"/>')
        for f in D["forecasts"]:
            if f["segment"] == seg and f["easing_year"] is not None and f["type"] != "model":
                xx = px(f["easing_year"])
                if f["type"] == "company guidance":
                    s.append(f'<rect class="drcom" x="{xx - 4.5:.1f}" y="{y + 45.5}" width="9" height="9"><title>{escape(f["who"])}: {escape(f["claim"])}</title></rect>')
                else:
                    s.append(f'<circle class="dran" cx="{xx:.1f}" cy="{y + 19}" r="4.5"><title>{escape(f["who"])}: {escape(f["claim"])}</title></circle>')
        if inferred:
            s.append(f'<text class="lab" x="{px(2028.9):.1f}" y="{y + 24}">no forecast of its own: DDR5 range shown</text>')
    s.append("</svg>")
    return "".join(s)


def table(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def usd(x):
    return f"${x:,.0f}" if x >= 100 else f"${x:.2f}"


def dram_html():
    D = J(JD)
    V, S, P, DF = D["verdict"], D["spread"], D["prices"], D["die_cost"]
    H = DF["held_by_year"]
    dd, hb = S["DDR5 and commodity DRAM"], S["HBM"]
    nmax = max(h["node_max"] for h in H.values())
    mmin = min(h["memory_distance_min"] for h in H.values())
    mmax = max(h["memory_distance_max"] for h in H.values())
    lp = P["lpddr5x"]["2026"]["values"]
    lp27 = P["lpddr5x"]["2027"]["values"]
    refl = refs.cite(["tf_hwb", "winlatest", "biggo_ms"])
    fig = (f'<figure class="fig" id="dram-fig"><figcaption><b>Shortage and first relief, by segment and year (analyst forecasts and the makers\' statements)</b></figcaption>'
           f'{wrap(timeline_svg(D), "Shortage and first relief by segment and year")}'
           '<p class="legend"><span><span class="sw drs"></span> shortage, to the median analyst first relief</span><span><span class="sw drp"></span> spread of analysts\' first relief</span>'
           '<span><span class="sw drc"></span> a maker says supply stays tight or committed to the year (square; line = their range)</span></p>'
           f'<p class="src">{tag("R4")} {JT} Analyst forecasts (circles) and company guidance (squares) read from the primary documents where public and otherwise from the press and trackers named in the table, 6 Dec 2026; the lab measured nothing here. '
           f'Source: {blob(JD)}.</p></figure>')
    fc_rows = []
    for f in D["forecasts"]:
        fc_rows.append([escape(SEG[f["segment"]]), escape(f["who"]), escape(f["type"]), c(escape(f["date"])), escape(f["claim"]) if not any(ch.isdigit() for ch in f["claim"]) else c(escape(f["claim"])), f["source"],
                        CHECK[f["verification"]["status"]]])
    t1 = table(["Segment", "Who", "Type", "Date", "Statement", "Source", "Check"], fc_rows, "Forecasts and statements by segment")
    pr_rows = []
    names = {"hbm3e": "HBM (3E class)", "lpddr5x": "LPDDR5X", "ddr5": "DDR5"}
    for m in ("hbm3e", "lpddr5x", "ddr5"):
        for y in D["meta"]["years"]:
            e = P[m][str(y)]
            v = e["values"]
            pr_rows.append([names[m], c(str(y)), c(usd(v[0])), c(usd(v[1])), c(usd(v[2])), escape(", ".join(e["status"]))])
    t2 = table(["Memory", "Year", "Low $/GB", "Middle $/GB", "High $/GB", "Status (low, middle, high)"], pr_rows, "Memory prices per GB by year")
    rp_rows = [[escape(r["line"]), escape(r["product"]), c(escape(r["start"])), c(escape(r["milestone"])), r["source"]] for r in D["ramps"]]
    t3 = table(["Line", "Product", "Start", "Milestone", "Source"], rp_rows, "Announced capacity ramps")
    src_rows = [[s["id"], f'<a href="{escape(s["url"])}">{escape(s["name"])}</a>', escape(s["date"] if not any(ch.isdigit() for ch in s["date"]) else ""),
                 escape(READ[s["read"]] if not s["id"].startswith("P") else "primary document read")] for s in D["sources"]]
    src_rows = [[r[0], r[1], c(escape(s["date"])), r[3]] for r, s in zip(src_rows, D["sources"])]
    t4 = table(["Id", "Source", "Date", "Read"], src_rows, "Sources read")
    ws = D["wafer_share"]
    pc = D["primary_check"]["counts"]
    text = (f'<p>Analysts put the first fall in DDR5 contract prices between {c(ql(dd["analyst_first_relief_min"]))} and {c(ql(dd["analyst_first_relief_max"]))}, median {c(ql(dd["analyst_first_relief_median"]))}, '
            f'while Samsung and Micron say supply stays tight through 2028 and SK hynix says beyond 2030 {refl}. HBM supply for 2027 is almost all contracted: Micron says agreements cover the vast majority of it, SK hynix says long-term agreements cover more than half of its 2027 and 2028 capacity, and Samsung is reported to say it is sold out. The one like-for-like HBM price fall forecast is dated 2028. '
            f'No source gives LPDDR5X an end date of its own. TrendForce\'s own releases, and the makers\' own documents, confirm {c(str(pc["forecast_rows"]["primary"]))} of {c(str(sum(pc["forecast_rows"].values())))} rows; Goldman Sachs, UBS, IDC and Counterpoint\'s talk have no public primary document and stay secondary.</p>'
            f'<p>For a first chip shipping around 2027 the memory price is the larger change. LPDDR5X is about {c(usd(lp[1]))} a GB in late 2026 ({c(usd(lp[0]))} to {c(usd(lp[2]))}), and its 2027 middle case is {c(usd(lp27[1]))}. '
            f'In the die-cost model the node moves cost per task by at most {c(f"{nmax:.2f}x")} in every year; the memory choice moves it {c(f"{mmin:.1f}x")} to {c(f"{mmax:.0f}x")} across the price range, so RQ-21 still holds. '
            f'HBM taking {c(f"{ws[3]["share"] * 100:.0f}%")} of DRAM wafers in 2027 may prolong the commodity shortage.</p>')
    drawers = (f'<details class="drawer" id="dram-forecasts"><summary>Every forecast and statement, by segment, with its date and source</summary>{t1}'
               f'<p class="src">Analyst forecasts and company guidance are the sources\' own and are not measurements; where trackers disagree the table shows each. Easing years and spreads: {blob(MD)}.</p></details>'
               f'<details class="drawer" id="dram-prices"><summary>Memory price per GB by year, low, middle and high, each marked cited, derived or assumed</summary>{t2}'
               f'<p class="src">Bases differ (module contract, die spot, factory-gate, resale); {blob(MD)} gives each basis and the quarterly paths. The 2027 and 2028 corners are ranges for a small buyer, not forecasts of one price.</p></details>'
               f'<details class="drawer" id="dram-ramps"><summary>Announced capacity ramps and the share of wafers taken by HBM</summary>{t3}'
               f'<p class="src">Wafer starts are not stated by the source for most lines. HBM wafer share: {c(f"{ws[0]["share"] * 100:.0f}%")} at the end of 2026 to {c(f"{ws[1]["share"] * 100:.0f}%")} at the end of 2027 (TrendForce), and about three times the wafer area per bit of conventional DRAM.</p></details>'
               f'<details class="drawer" id="dram-sources"><summary>The sources read, and how each was read</summary>{t4}'
               '<p class="src">Ids starting P are primary documents (a tracker\'s release, a maker\'s release, call remarks or slides, a filing); S are press, trackers and aggregators. Pages marked "search summary only" were seen as a search result summary and not opened; their figures are marked in the tables.</p></details>'
               + refs.panel_drawer("dram", "What published work says about the DRAM outlook", lead="market", note=refs.market_note()))
    return (f'<section id="dram-outlook" data-name="DRAM supply outlook"><div class="wrap"><h2>Analysts expect the first DRAM price falls between 2027 Q3 and 2028 Q3, and HBM for 2027 is almost all contracted</h2>'
            f'<p class="lead qline"><b>Question.</b> When do sourced forecasts say the DRAM shortage ends, by segment, and what does it change for a first chip shipping around 2027?</p>'
            f'{text}{fig}{drawers}</div></section>')
