"""Hero figures for the pages whose first screen had no graphic (brief APPEAL-FIX-2, 8 Dec 2026).

Every figure states its conclusion in its title, says in one line what the bars are, prints each value once, and draws a zero or 1.0 line where one
applies. Labels sit above their bars and the drawing is 360 units wide, so on a phone the text stays about 11 px and nothing scrolls sideways.
Every number is read from a result file (or computed from one and registered with arch.calc, so the build's number trace covers it) and each figure
asserts the claim its title makes. Standard library only."""
import re
from html import escape

import arch
from arch import J, calc
from mdlite import read

JUDG = '<span class="mtag rn">judgement</span>'
DER = '<span class="mtag rn">derived</span>'
W = 360


def _tag(rung):
    return {"R1": '<span class="mtag r1">R1 GPU measured</span>'}.get(rung) or arch.tag(rung)


# ---- one drawing helper --------------------------------------------------------------------------------------------------------------------------------
def hchart(groups, vmin, vmax, label, ref=None, ref_label="", ticks=None, right=70, bh=16):
    """Horizontal bars with the label above each bar. groups: [(label, [bar])], bar = dict(v, shown, cls, under=None, lo=None, hi=None, name="").
    `under` draws a lighter bar behind (a peak behind a limit); lo and hi draw a whisker (the lowest and highest case)."""
    x0, x1 = 2, W - right
    X = lambda v: x0 + (x1 - x0) * (v - vmin) / (vmax - vmin)      # noqa: E731
    top = 22 if ref is not None else 6
    y = top
    out = []
    for gl, bars in groups:
        if gl:
            out.append(f'<text x="2" y="{y + 12}" class="rl">{escape(gl)}</text>')
            y += 17
        for b in bars:
            zero = X(max(vmin, 0))
            if b.get("under") is not None:
                u = X(b["under"])
                out.append(f'<rect x="{min(zero, u):.1f}" y="{y}" width="{max(2, abs(u - zero)):.1f}" height="{bh}" rx="2" class="bar {b["cls"]} lt"/>')
            v = X(b["v"])
            out.append(f'<rect x="{min(zero, v):.1f}" y="{y}" width="{max(2, abs(v - zero)):.1f}" height="{bh}" rx="2" class="bar {b["cls"]}"/>')
            if b.get("lo") is not None:
                ym = y + bh / 2
                out.append(f'<line x1="{X(b["lo"]):.1f}" x2="{X(b["hi"]):.1f}" y1="{ym}" y2="{ym}" class="whisk"/>'
                           f'<line x1="{X(b["lo"]):.1f}" x2="{X(b["lo"]):.1f}" y1="{ym - 4}" y2="{ym + 4}" class="whisk"/><line x1="{X(b["hi"]):.1f}" x2="{X(b["hi"]):.1f}" y1="{ym - 4}" y2="{ym + 4}" class="whisk"/>')
            if b.get("lo") is not None:         # a whisker runs to the right: the value goes in the right-hand column
                out.append(f'<text x="{W - 2}" y="{y + bh - 3}" text-anchor="end" class="val">{escape(b["shown"])}</text>')
            else:                               # otherwise the value sits just after the end of its bar
                end = max(X(b["v"]), X(b["under"]) if b.get("under") is not None else 0, zero)
                out.append(f'<text x="{end + 6:.1f}" y="{y + bh - 3}" class="val">{escape(b["shown"])}</text>')
            if b.get("name"):
                out.append(f'<text x="{x0 + 4}" y="{y + bh - 4}" class="inb">{escape(b["name"])}</text>')
            y += bh + 4
        y += 10
    bottom = y - 4
    head = []
    if ticks:
        for tv, tt in ticks:
            head.append(f'<line x1="{X(tv):.1f}" x2="{X(tv):.1f}" y1="{top - 2}" y2="{bottom}" class="grid"/><text x="{X(tv):.1f}" y="{bottom + 15}" text-anchor="middle" class="tk">{escape(tt)}</text>')
        bottom += 20
    if ref is not None:
        rx = X(ref)
        anchor = "start" if rx < 100 else ("end" if rx > W - 100 else "middle")
        head.append(f'<line x1="{rx:.1f}" x2="{rx:.1f}" y1="14" y2="{y - 6}" class="tgt"/><text x="{rx:.1f}" y="10" text-anchor="{anchor}" class="rf">{escape(ref_label)}</text>')
    return f'<svg class="chart h2" viewBox="0 0 {W} {bottom + 2:.0f}" role="img" aria-label="{escape(label)}">' + "".join(head) + "".join(out) + "</svg>"


def legend(items):
    return '<p class="legend">' + "".join(f'<span><span class="sw {c}"></span> {escape(t)}</span>' for c, t in items) + "</p>"


def fig(title, body, src, leg="", fid=""):
    ida = f' id="{fid}"' if fid else ""
    return f'<figure class="fig hero2"{ida}><figcaption><b>{escape(title)}</b></figcaption>{body}{leg}<p class="src">{src}</p></figure>'


# ---- /power ----------------------------------------------------------------------------------------------------------------------------------------------
def power():
    D = J("results/investigation/power_delivery.json")
    ds = D["designs"]
    nm = {"hbm-4": "HBM capacity-first", "lp4": "LPDDR5X, 4 channels", "lp8": "LPDDR5X, 8 channels", "speed": "Speed-first (SRAM + 1 HBM stack)", "b200": "B200 (reference GPU)"}
    assert {d["key"] for d in ds} == set(nm), "power_delivery.json: the design points changed"
    assert all(d["limit_over_avg"] < d["peak_over_avg"] for d in ds)
    groups = [(nm[d["key"]], [dict(v=d["limit_over_avg"], under=d["peak_over_avg"], shown=f'{d["peak_over_avg"]}x', cls="c2")]) for d in ds]
    lo, hi = min(d["peak_over_avg"] for d in ds), max(d["peak_over_avg"] for d in ds)
    chart = hchart(groups, 0, 8, "Peak and limit current as a multiple of the average, five design points", ref=1.0, ref_label="1x = the average current", ticks=[(2, "2x"), (4, "4x"), (6, "6x")])
    title = calc(f"A chip's supply must allow a short peak {lo}x to {hi}x its average current", "min and max of peak_over_avg in power_delivery.json")
    src = (f'{_tag("R4")} {JUDG} Bars: core-rail current divided by the average current. Dark: the limit the chip is held to ({min(d["limit_over_avg"] for d in ds)}x to {max(d["limit_over_avg"] for d in ds)}x). '
           f'Light: the short peak, a further 30% above the limit. First estimates for five design points, none measured on silicon.')
    return fig(title, chart, src, legend([("c2", "limit the chip is held to"), ("c2 lt", "short peak above the limit")]))


# ---- /links ----------------------------------------------------------------------------------------------------------------------------------------------
def links():
    D = J("results/investigation/links_arithmetic.json")
    nm = {"d2d": "In package, die to die", "preset": "Scale-up switch (900 GB/s a chip)", "serdes": "Board SerDes (8 lanes of 112G)", "eth800": "Ethernet, 800G port", "eth400": "Ethernet, 400G port"}
    cl = {c["id"]: c for c in D["tp"]["classes"]}
    assert set(cl) == set(nm), "links_arithmetic.json: the link classes changed"
    sh = lambda i, b: cl[i]["by_batch"][b]["share"] * 100      # noqa: E731
    over = sorted(i for i in nm if sh(i, "64") > 10)
    assert over == ["eth400", "eth800"], "links_arithmetic.json: the links over the 10% budget at batch 64 changed; the title needs rewording"
    groups = [(nm[i], [dict(v=sh(i, b), shown=f"{sh(i, b):.1f}%", cls=c) for b, c in (("1", "c1"), ("16", "c2"), ("64", "c3"))]) for i in nm]
    chart = hchart(groups, 0, 22, "Share of a 30 ms token spent in all-reduces, by link class and batch size", ref=10, ref_label="10% budget", ticks=[(0, "0%"), (5, "5%"), (15, "15%"), (20, "20%")], right=48)
    title = calc(f"At a batch of 64 only the two Ethernet ports spend more than the 10% budget of a token's time in all-reduces ({sh('eth800', '64'):.1f}% and {sh('eth400', '64'):.1f}%)",
                 "links_arithmetic.json tp.classes by_batch share")
    src = (f'{DER} Bars: share of a 30 ms token the chips spend on {D["tp"]["allreduces"]["70b"]} all-reduces (chips adding up partial results), 70B model on 4 chips; time = latency + bytes / bandwidth. '
           f'Batch: conversations served at once. Latency per ring step is {JUDG} except for the scale-up switch (measured). Arithmetic, not a simulation.')
    return fig(title, chart, src, legend([("c1", "batch of 1"), ("c2", "batch of 16"), ("c3", "batch of 64")]))


# ---- /pitfalls -------------------------------------------------------------------------------------------------------------------------------------------
def pitfalls():
    import hp
    cur, pu = hp._gb10_curve()
    tot, per = cur[-1]["measured_vs_c1"], pu[16] / pu[1]
    assert cur[-1]["concurrency"] == 16 and tot > 2 and per < 0.25, "inv26b_gb10_score.json: the 16-session result changed; the title needs rewording"
    chart = hchart([("Total tokens per second, all users", [dict(v=tot, shown=f"{tot:.1f}x", cls="c2")]), ("Tokens per second each user gets", [dict(v=per, shown=f"{per:.2f}x", cls="c1")])],
                   0, 3, "Measured on a DGX Spark: total throughput and each user's speed with 16 sessions, against one session", ref=1.0, ref_label="1.0 = one session alone", ticks=[(0, "0"), (2, "2x"), (3, "3x")])
    title = calc(f"With 16 sessions on one GPU, total throughput rises {tot:.1f}x but each user gets {per:.2f}x the speed", "inv26b_gb10_score.json, 16 sessions over 1")
    src = f'{_tag("R1")} Bars: tokens per second with 16 sessions divided by the same measure with one session. Llama-3-8B, BF16, no prefix cache, on a rented DGX Spark. Quoting the first number alone hides the second.'
    return fig(title, chart, src)


# ---- /what-pays ------------------------------------------------------------------------------------------------------------------------------------------
def what_pays():
    import screen
    hdr, rows = screen._tbl("Single levers", "Rank")
    ix = {h: i for i, h in enumerate(hdr)}
    items = []
    for r in rows:
        code = r[ix["Lever"]].strip("`")
        vals = screen._parse_gain(r[ix["Energy per task"]])
        v, lo, hi = (s * float(t) for s, t in vals[:3])
        items.append((v, code, lo, hi, r[ix["Robust"]] == "yes", screen.gain(r[ix["Energy per task"]], "en", rng=False)))
    assert sorted(c for _, c, _, _, ok, _ in items if ok) == ["adaptive", "prefix"], "inv06_screening.md: the levers that help in every case changed; the title needs rewording"
    by = {c: v for v, c, *_ in items}
    assert 50 <= by["prefix"] <= 60 and 50 <= by["adaptive"] <= 60
    items.sort(key=lambda t: -t[0])
    groups = [(screen.stack_name(c), [dict(v=v, shown=shown, cls="c3" if ok else "c5", lo=lo, hi=hi)]) for v, c, lo, hi, ok, shown in items]
    chart = hchart(groups, -25, 80, "Energy per task against the bare baseline, by lever", ref=0, ref_label="0 = no change", ticks=[(-20, "−20%"), (20, "20%"), (40, "40%"), (60, "60%"), (80, "80%")], right=84)
    title = "Prefix reuse and park and resume save about half the energy per task, and only they help in every simulated case"
    src = (f'{_tag("R4")} Bars: the cut in energy per task against the same system with no lever, typical (geometric mean) over twelve simulated cases; the line runs from the lowest to the highest case. '
           'Levers are run one at a time.')
    return fig(title, chart, src, legend([("c3", "helps in every simulated case"), ("c5", "does not"), ("whk", "lowest to highest case")]))


# ---- /architect ------------------------------------------------------------------------------------------------------------------------------------------
SHORT = {"1": "What the workload looks like", "2": "The cost and energy metric", "3": "Where the weights live", "4": "Where the KV cache lives", "5": "Silicon or software levers",
         "6": "Power through tool waits", "7": "Number formats", "8": "Prefill, decode, speculation", "9": "Chips, links, host link", "10": "Dense or mixture-of-experts",
         "11": "Who schedules", "12": "Worth building at all", "13": "Verification and bring-up", "14": "How tool calls flow"}
STATE = {"answered": ("Answered", "met"), "partial": ("Partial answer", "part"), "assumed": ("Assumption", "not"), "not started": ("Not started", "pend")}


def architect():
    rows = [dict(r, id=str(r["id"])) for r in J(arch.DD)["rows"]]
    assert {r["id"] for r in rows} == set(SHORT), "design_decisions.json: the decisions changed; update SHORT in heroes.py"
    n = {k: sum(1 for r in rows if r["confidence"] == k) for k in STATE}
    assert n["partial"] == 10 and n["assumed"] == 4 and sum(n.values()) == 14, "design_decisions.json: the counts in the figure title changed"
    tiles = "".join(f'<li><a class="dt {STATE[r["confidence"]][1]}" href="#d{r["id"]}" title="{escape(r["decision"])}"><span class="dn">{r["id"]}</span><span class="dl">{escape(SHORT[r["id"]])}</span>'
                    f'<span class="ds">{STATE[r["confidence"]][0]}</span></a></li>' for r in rows)
    leg = legend([("c3", "partial answer: a result on assumed inputs or part of the question"), ("c5", "assumption: nothing measured or simulated yet")])
    src = f'{JUDG} Status as recorded in the decision list. Select a tile to open that decision and its evidence.'
    return fig(calc("Ten of the 14 decisions have a partial answer; four rest on an assumption", "design_decisions.json: confidence counts"), f'<ol class="dtiles">{tiles}</ol>', src, leg, fid="decision-tiles")


# ---- /decisions ------------------------------------------------------------------------------------------------------------------------------------------
def decisions():
    import sections
    es = sections.load_decisions()
    dates = sorted({e["date"] for e in es})
    own = lambda e: e["kind"] == "decision" and str(e.get("decided_by", "")).startswith("owner")        # noqa: E731
    eng = lambda e: e["kind"] == "decision" and str(e.get("decided_by", "")).startswith("engineer")      # noqa: E731
    inv = lambda e: e["kind"] == "investigation"                                                         # noqa: E731
    assert all(own(e) or eng(e) or inv(e) for e in es), "decisions.yaml: an entry has an unknown kind or decider"
    nd, no, ne, ni = sum(1 for e in es if e["kind"] == "decision"), sum(1 for e in es if own(e)), sum(1 for e in es if eng(e)), sum(1 for e in es if inv(e))
    assert ne == 1, "decisions.yaml: the engineer now decides more than one entry; the title needs rewording"
    groups = []
    for d in dates:
        bars = []
        for f, cls in ((own, "c2"), (eng, "c4"), (inv, "c1")):
            c = sum(1 for e in es if e["date"] == d and f(e))
            bars.append(dict(v=c, shown=str(c), cls=cls))
        groups.append((sections.date_fmt(d), bars))
    chart = hchart(groups, 0, 8, "Decisions and investigations on each day", ticks=[(0, "0"), (2, "2"), (4, "4"), (6, "6")], right=30)
    for k, why in ((nd, "decision entries"), (no, "decisions taken by the owner"), (ni, "investigation entries")):
        sections.derived(k, f"count of {why} in docs/decisions.yaml")
    title = f"Log entries each day: the owner took {no} of the {nd} decisions, and the log also holds {ni} investigations"
    src = (f'Bars: entries in the log on each day, {sections.date_fmt(dates[0])} to {sections.date_fmt(dates[-1])}. The engineer took the one other decision, under acceptance rules the owner had set. '
           'The log itself is below, in date order.')
    return fig(title, chart, src, legend([("c2", "decisions taken by the owner"), ("c4", "decision taken by the engineer"), ("c1", "investigations")]), fid="decision-days")


# ---- levers with no figure of their own ------------------------------------------------------------------------------------------------------------------
def precision():
    md = read("results/precision_sweep_3000/summary.md")
    cfg = {"q88_hw": "Q8.8, 16-bit (as built)", "w8a8": "INT8 weights and activations", "w8a8_kv4": "INT8, with a 4-bit KV cache", "w4g32a8": "4-bit weights"}
    rows = {}
    for line in md.splitlines():
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if cells and cells[0] in cfg and len(cells) >= 6:
            m = re.match(r"(\d+\.\d)%", cells[3])
            rows[cells[0]] = (float(m.group(1)), cells[5])
    assert set(rows) == set(cfg), "precision_sweep_3000/summary.md: the configurations changed"
    assert rows["w8a8"][0] > rows["q88_hw"][0] > 95 and rows["w4g32a8"][0] < 85 and float(rows["w8a8"][1]) / float(rows["q88_hw"][1]) < 0.55, "precision_sweep_3000: the title needs rewording"
    groups = [(f"{cfg[k]}: {rows[k][1]} KB of weights", [dict(v=rows[k][0], shown=f"{rows[k][0]:.1f}%", cls="c3" if k == "w8a8" else "c1")]) for k in cfg]
    chart = hchart(groups, 70, 100, "Same next token as the full-precision model, four number formats", ref=95, ref_label="95% target", ticks=[(70, "70%"), (80, "80%"), (90, "90%"), (100, "100%")])
    title = f"INT8 keeps {rows['w8a8'][0]:.1f}% of next tokens and about halves the weight memory; 4-bit weights fall to {rows['w4g32a8'][0]:.1f}%"
    src = (f'{DER} Bars: share of positions where the quantised model picks the same next token as the full-precision one, after a 3,000-step fine-tune, mean of 3 seeds (a numerics simulation). '
           'The axis starts at 70%. Accuracy only: energy per task has not been measured.')
    return fig(title, chart, src)


def idle_power():
    import screen
    sm = screen.vs()["summary"]
    lo, hi, lim = sm["idle_power_w_min"], sm["idle_power_w_max"], sm["power_limit_w"]
    rd = read("results/ln_power/README.md")
    m_act = re.search(r"\| Active: [^|]*\| ([\d.]+) mW \| ([\d.]+) mW \|", rd)
    m_idle = re.search(r"\| Idle: [^|]*\| ([\d.]+) mW \|", rd)
    act, clk, idle = float(m_act.group(1)), float(m_act.group(2)), float(m_idle.group(1))
    assert (act, clk, idle) == (3.02, 2.88, 2.87) and lo < hi < lim, "ln_power/README.md or the GPU idle power changed; the title needs rewording"
    p_lo, p_hi, p_e = round(lo / lim * 100), round(hi / lim * 100), round(idle / act * 100)
    g1 = hchart([("GPU (one L4) while idle", [dict(v=lo, under=hi, shown=f"{lo:.1f} to {hi:.1f} W", cls="c1")])], 0, lim, "A GPU's idle power against its power limit", ref=lim, ref_label=f"{lim:g} W power limit", right=100)
    g2 = hchart([("Test-engine LayerNorm block, active", [dict(v=act, shown=f"{act:.2f} mW", cls="c2")]), ("Test-engine LayerNorm block, idle", [dict(v=idle, shown=f"{idle:.2f} mW", cls="c1")])],
                0, act, "A test-engine block's idle power against its active power", ref=act, ref_label="active power", right=84)
    title = calc(f"Idle is not free: a GPU idles at {p_lo}% to {p_hi}% of its power limit, and an idle test-engine block draws {p_e}% of its active power", "idle watts over the power limit; idle over active mW (results/ln_power/README.md)")
    src = (f'{_tag("R1")} {arch.tag("R2")} Bars: power while waiting. The block\'s clock alone is {clk:.2f} of its {act:.2f} mW active power, so stopping the clock is the saving to test. '
           'What gating the clock and RAM enables would save has not been measured.')
    return fig(title, g1 + g2, src)


def parallelism():
    import lab
    tc, rows = lab.inv01_rows()
    name, r = rows[7]
    assert name == "4 MAC lanes (what-if)", "docs/levers.yaml: the parallelism row moved"
    e, en, wl = -r["d_engine_pct"], -r["d_energy_pct"], -r["d_wall_pct"]
    assert e > en > wl > 0
    chart = hchart([("Engine time per task", [dict(v=e, shown=f"{e:.1f}% less", cls="c2")]), ("Energy per task", [dict(v=en, shown=f"{en:.1f}% less", cls="c2")]),
                    ("Whole task time, tool waits included", [dict(v=wl, shown=f"{wl:.1f}% less", cls="c1")])], 0, 100, "Four multiply-accumulate lanes against the engine as built, three measures",
                   ref=0, ref_label="0 = the engine as built", ticks=[(25, "25%"), (50, "50%"), (75, "75%"), (100, "100%")], right=84)
    title = calc(f"Four lanes would cut the engine's time per task by {e:.1f}% and its energy by {en:.1f}%, but the whole task by only {wl:.1f}%", "docs/levers.yaml inv01 row 8: d_engine_pct, d_energy_pct, d_wall_pct")
    src = (f'{arch.tag("R3")} Bars: how much lower each measure is with four lanes than with the one lane built, in the engine model on the lab\'s small test tasks. The tool wait does not shrink. '
           'A what-if in a model; the size is unvalidated and nothing was run on hardware.')
    return fig(title, chart, src)


def weights_placement():
    sr = arch.seeds36("rule")
    names = {"llama3-8b": "Llama-3-8B", "mixtral-8x7b": "Mixtral-8x7B", "llama3-70b": "Llama-3-70B"}
    wl = {"agent": "assumed coding agent", "agent-measured": "real agent sessions"}
    keys = sorted(sr, key=lambda k: (list(names).index(k[0]), k[1]))
    assert len(keys) == 6 and all(sr[k]["sram"]["mean"] > 1 for k in keys) and sum(1 for k in keys if sr[k]["verdict"] == "cheaper") == 4, "inv36 seeds: the placement result changed; the title needs rewording"
    groups = []
    for k in keys:
        h, s = sr[k]["mean"] + 1, sr[k]["sram"]["mean"]
        groups.append((f"{names[k[0]]}, {wl[k[1]]}", [dict(v=h, shown=f"{h:.2f}x", cls="c1"), dict(v=s, shown=f"{s:.2f}x", cls="c4")]))
    smin, smax = min(sr[k]["sram"]["mean"] for k in keys), max(sr[k]["sram"]["mean"] for k in keys)
    chart = hchart(groups, 0, 6, "Cost per task of a chip with weights in HBM and of a chip with weights in on-chip SRAM, as a multiple of the best GPU's", ref=1.0, ref_label="1.0 = same cost as the best GPU",
                   ticks=[(2, "2x"), (4, "4x"), (6, "6x")])
    title = calc(f"No design with the weights in on-chip SRAM costs less per task than the best GPU ({smin:.1f}x to {smax:.1f}x); one with weights in HBM does in 4 of 6 cases", "inv38 seeds, rule basis: sram_to_best_gpu mean, four_stack_vs_best_gpu mean")
    src = (f'{_tag("R4")} Bars: hardware cost per task divided by the best GPU\'s (below 1.0 is cheaper), mean of three seeds, at the simulator\'s price rule; at 2026 memory prices the HBM chip is cheaper in only 1 of 6. '
           'Weight placement is simulated on the memory hierarchy page, not as a switch of its own.')
    return fig(title, chart, src, legend([("c1", "weights in HBM (four-stack chip)"), ("c4", "weights in on-chip SRAM (best placement)")]))


HERO = {"power.html": power, "links.html": links, "pitfalls.html": pitfalls, "what-pays.html": what_pays, "architect.html": architect}
LEVER = {"precision": precision, "idle-power": idle_power, "parallelism": parallelism, "weights-placement": weights_placement}
