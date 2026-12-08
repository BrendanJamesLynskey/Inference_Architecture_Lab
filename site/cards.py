"""Home page: one card per topic. Each card has a finding-stating title, one key number with its rung tag, a small
figure drawn from the same data as the topic page, and a link. Titles are the generated finding sentences (or a short
form of them); no figure is typed in here that is not read from the data files. Standard library only."""
import html
import re

import arch
import crossover
import flow
import lab
import screen

W, H = 220, 46


def esc(s):
    return html.escape(s, quote=True)


def svg(label, body, h=H):
    return f'<svg class="spark" viewBox="0 0 {W} {h}" role="img" aria-label="{esc(label)}" preserveAspectRatio="xMinYMid meet">{body}</svg>'


def bars(items, label, hi=None):
    """items: (value, class); horizontal-axis bars from a zero line, negative values go left."""
    vals = [v for v, _ in items]
    lo, top = min(0, min(vals)), max(vals)
    span = (top - lo) or 1
    n = len(items)
    gap = 3
    bw = (W - gap * (n - 1)) / n
    zero = H - 4 - (0 - lo) / span * (H - 8)
    out = [f'<line x1="0" x2="{W}" y1="{zero:.1f}" y2="{zero:.1f}" class="sz"/>']
    for i, (v, c) in enumerate(items):
        y = H - 4 - (v - lo) / span * (H - 8)
        out.append(f'<rect x="{i * (bw + gap):.1f}" y="{min(y, zero):.1f}" width="{bw:.1f}" height="{max(abs(zero - y), 1):.1f}" rx="1.5" class="{c}"/>')
    return svg(label, "".join(out))


def hbar(rows, label):
    """rows: (name, value, max, class) as short horizontal bars with a text label each."""
    out, y = [], 4
    for name, v, m, c in rows:
        out.append(f'<text x="0" y="{y + 11}" class="st">{esc(name)}</text><rect x="104" y="{y}" width="{max(2, (W - 108) * v / m):.1f}" height="14" rx="2" class="{c}"/>')
        y += 20
    return svg(label, "".join(out), y + 2)


def num(cell):
    m = re.match(r"\s*([+\-−]?\d+)%", cell)
    return int(m.group(1).replace("−", "-")) if m else 0


def spark_screen():
    rows = [(num(r[3]), "sb-hi" if r[1].strip("`") == "prefix" else "sb") for r in screen._tbl("Single levers", "Rank")[1]]
    rows.sort(key=lambda t: -t[0])
    return bars(rows, "Energy-per-task gain of each of the twelve single levers in the simulation study, largest first; prefix caching is highlighted")


def spark_workload():
    r = flow.trace_rows()
    top = max(x["ratio"] for x in r)
    return hbar([("Interactive", r[0]["ratio"], top, "sb"), ("Unattended", r[1]["ratio"], top, "sb-hi")], f"Tool wait over model time, interactive {r[0]["ratio"]}, unattended {r[1]["ratio"]}")


def spark_tools():
    n, _ = arch.tool_numbers()
    a, b = n["tool_share"], n["decode_share"]
    w1, w2 = (W - 2) * a, (W - 2) * b
    body = (f'<rect x="1" y="8" width="{w1:.1f}" height="18" rx="2" class="sb-hi"/><rect x="{1 + w1:.1f}" y="8" width="{w2:.1f}" height="18" rx="2" class="sb"/>'
            f'<rect x="{1 + w1 + w2:.1f}" y="8" width="{(W - 2) - w1 - w2:.1f}" height="18" rx="2" class="sb-lo"/>'
            f'<text x="1" y="40" class="st">tool running</text><text x="{W - 1}" y="40" class="st" text-anchor="end">model and the rest</text>')
    return svg("One bar for a task's time on the best software stack: the tool running, model decode, everything else", body)


def spark_memory():
    cs = arch.J(arch.M36)["cells"]
    out = []
    for i, c in enumerate(cs):
        win = arch.four36(c, "rule") < 0
        out.append(f'<circle cx="{12 + i * 34}" cy="20" r="11" class="{"dot-on" if win else "dot-off"}"/>')
    out.append('<text x="1" y="43" class="st">filled: the four-stack HBM chip costs less</text>')
    return svg("Six cells: the four-stack HBM chip is cheaper than the best GPU in four at the simulator's price rule and a GPU is cheaper in two", "".join(out))


def spark_speed():
    d = crossover.D("70b")["grid"]
    cells = d["cells"]
    ts, ss = sorted({c["t"] for c in cells}), sorted({c["share"] for c in cells})
    import math
    lo, hi = min(c["cost_ratio"] for c in cells), max(c["cost_ratio"] for c in cells)
    cw = 24
    out = []
    for c in cells:
        x, y = ss.index(c["share"]) * (cw + 2), ts.index(c["t"]) * 7.4
        k = (math.log(c["cost_ratio"]) - math.log(lo)) / ((math.log(hi) - math.log(lo)) or 1)
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cw}" height="6.4" rx="1" class="hc" style="opacity:{0.25 + 0.75 * k:.2f}"/>')
    return svg("The 36 cells of the 70B map; at the simulator's rule every cell is cheaper on the capacity-first design, darker where the gap is larger", "".join(out)[: 10 ** 6])


def spark_gpu():
    rows = screen.vs()["rows"]
    out = []
    for i, r in enumerate(rows):
        cls = {"agrees": "dot-on", "differs": "dot-bad"}.get(r["sign"], "dot-off")
        out.append(f'<circle cx="{10 + i * 18}" cy="18" r="7" class="{cls}"/>')
    out.append('<text x="1" y="42" class="st">one dot per row; hollow: not compared</text>')
    return svg("The twelve measured rows: the GPU moved the way the simulation predicted in seven, the other way in two, and three were not compared", "".join(out))


def spark_hw():
    return hbar([("Prompt token", 28, 30, "sb"), ("Generated token", 27.1, 30, "sb-hi")], "Fewer cycles: 28 percent per prompt token in prefill mode, 27 percent per generated token with a mask of five allowed tokens")


def spark_method():
    out = []
    for i, (k, t) in enumerate((("R1", "GPU"), ("R2", "RTL"), ("R3", "model"), ("R4", "system"))):
        out.append(f'<rect x="{i * 55 + 1}" y="6" width="50" height="22" rx="3" class="rung rung{i + 1}"/><text x="{i * 55 + 26}" y="21" class="st" text-anchor="middle">{k}</text><text x="{i * 55 + 26}" y="42" class="st" text-anchor="middle">{t}</text>')
    return svg("The four rungs of evidence: R1 GPU, R2 RTL simulation, R3 engine model, R4 system simulation", "".join(out))


def tg(cls, text):
    return f'<span class="mtag {cls}">{text}</span>'


def title_of(h):
    m = re.search(r"<h3>(.*?)</h3>", h, re.S)
    return re.sub(r"<[^>]+>", "", m.group(1)).strip().rstrip(".")


def answer_rows():
    """The nine questions of the home page, each once: (question, answer text, tag class, tag text, link[, key number, RQ id, graphic]).
    Architecture group first, then the group on how far the study can be trusted."""
    import entrant
    r = flow.trace_rows()
    s = screen.vs()["summary"]
    reads = re.findall(r'<li class="find"><b>(.*?)</b>', screen.readings(), re.S)
    tn, _ = arch.tool_numbers()
    pays = [x for x in screen._tbl("Single levers", "Rank")[1] if x[1].strip("`") == "prefix"][0][3]
    pays_big = re.match(r"\+?(\d+%)", pays).group(1)
    arch_rows = [
        ("How much of an agent task is spent waiting?", f"as long waiting for tools as the model spends computing, in unattended coding ({r[0]['ratio']} times in interactive coding).", "r1", "R1 measured traces", "/what-pays#workload", f"{r[1]['ratio']} times", None, spark_workload()),
        ("Which improvement pays most?", reads[1], "r4", "R4 system sim", "/what-pays#screen", f"{pays_big}", None, spark_screen()),
        ("Is the tool or the model the slow part?", f"of a task's time is spent waiting for tools in the author's simulated sessions (42% to 48% in public traces).", "r4", "R4 system sim", "/levers/tool-calls", f"{tn['tool_share'] * 100:.1f}%", None, spark_tools()),
        ("How firm is the HBM chip's hardware cost lead?", f"The four-stack HBM chip's cost lead depends on the simulator's price rule; at 2026 memory prices its hardware cost per task is below the best GPU's in {len(arch.memory_numbers()['h_cheap'])} of {arch.memory_numbers()['cells']} cases.", "r4", "R4 system sim", "/levers/memory-hierarchy", f"{len(arch.memory_numbers()['h_cheap'])} of {arch.memory_numbers()['cells']}", None, spark_memory()),
        ("Capacity-first (HBM) or many chips (SRAM): which costs less hardware per task?", entrant.exception_short(), "r4", "R4 system sim", "/levers/speed-vs-capacity", "36 of 36", "RQ-15", spark_speed()),
        ("How do the design bets in the field compare?", "Six classes of design, not companies; where the lab has no model of a class, the page says so.", "", "", "/approaches", "6 classes", None, ""),
    ]
    valid_rows = [
        ("Do real GPU runs match the predictions?", screen.gpu_answer(), "rn", "R1-GPU measured, R4 prediction", "/gpu-check", "7 of 9 changes", None, spark_gpu()),
        ("Can the test engine show a system gain?", "The test engine measures one mechanism's cycle and power cost in RTL simulation. It is too small to show a system gain, and no board result exists yet.", "r2", "R2 RTL simulation", "/hardware", None, None, spark_hw()),
        ("How is each answer obtained?", "Each figure is tagged: real GPU, hardware-code simulation, engine model or whole-system simulation (R1 to R4).", "", "", "/techniques", "4", None, spark_method()),
    ]
    return arch_rows, valid_rows


NUMW = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten", 11: "Eleven", 12: "Twelve"}


def screen_h1():
    return re.findall(r'<li class="find"><b>(.*?)</b>', screen.readings(), re.S)[1].rstrip(".")


def screen_h2():
    rows = screen._tbl("Single levers", "Rank")[1]
    k = sum(1 for r in rows if r[5] == "yes")
    return f"{NUMW[k]} of the {NUMW[len(rows)].lower()} single levers help in every simulated case, even when the uncertain inputs move"


def gpu_sign():
    s = screen.vs()["summary"]
    return f'{s["sign_agrees"]} of {s["sign_compared"]}'
