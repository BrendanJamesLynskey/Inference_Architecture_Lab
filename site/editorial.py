"""Editorial frame for the findings pages (site-14). Every page it frames opens with the question it answers and a short
answer in plain words, then one graphic, then a few key findings (each a short statement with its key number and evidence
tag); everything else on the page sits in one closed drawer, "The detail". Each page ends with a "Next question" link, so
the site reads in order. Findings state current results only: no account of how the study got there.

The text here is written, not generated; every number in it must occur in a results file or a document the build reads
(the build fails on any that does not). Standard library only."""
import html
import re

import flow

TAGS = {"R1": ("r1", "R1 GPU measured"), "R2": ("r2", "R2 RTL simulation"), "R4": ("r4", "R4 system sim"), "trace": ("rn", "trace statistics"),
        "judg": ("rn", "judgement")}


def tg(*keys):
    return " ".join(f'<span class="mtag {TAGS[k][0]}">{TAGS[k][1]}</span>' for k in keys)


# Reading order of the findings pages: each ends with the next question.
NEXT = {
    "questions.html": ("/what-pays", "Which improvement pays most, and does the gain hold when the inputs move?"),
    "what-pays.html": ("/gpu-check", "Do real GPU runs match the predictions?"),
    "gpu-check.html": ("/levers/speed-vs-capacity", "Speed-first or capacity-first: which is cheaper?"),
    "levers/speed-vs-capacity.html": ("/hardware", "Where does the hardware design decide the answer?"),
    "hardware.html": ("/proposals", "What would a system built from these findings look like?"),
    "proposals.html": ("/approaches", "How do the classes of design bet in the field compare?"),
    "approaches.html": ("/techniques", "How is each answer obtained, and what can it not show?"),
    "techniques.html": ("/method", "How is each figure read, and what are its limits?"),
    "method.html": ("/pitfalls", "Which numbers mislead when a chip is judged for agent work?"),
}

# question, answer, findings (statement, key number, tags), the title of the closing drawer
SPEC = {
    "what-pays.html": dict(
        q="Which improvements pay for agent workloads, and which gains hold when the inputs move?",
        a="Prefix caching is the one improvement that is large and holds in every simulated cell, and a GPU run agrees with its sign. "
          "Two of the twelve single levers hold their sign in every cell and under every moved input. Tool waits outlast the model, "
          "so most of a task's time is spent outside the chip.",
        finds=[("Prefix caching alone cuts energy per task by 55%, geometric mean of twelve cells.", "55%", ("R4",)),
               ("Tool waits are 7.1 times the model's time in unattended coding and 1.1 times in interactive coding.", "7.1 times", ("R1",)),
               ("Two of the twelve single levers hold their sign in every cell and under every moved input.", "2 of 12", ("R4",))],
        detail="The detail: the workload, the twelve levers, stacks and sensitivity", graphic=None),
    "gpu-check.html": dict(
        q="Do real GPU runs match what the simulation predicted?",
        a="On the first GPU run, a 1B model on one L4, the sign of the change in energy per task agreed with the prediction in 7 of 9 comparable rows. "
          "The two that differed are the n-gram speculation rows: the run measured a saving and the prediction was a rise.",
        finds=[("Prefix caching, predicted against measured: -18.5% and -26.9% predicted, -15.0% and -35.8% measured at 2 and 8 sessions.", "7 of 9", ("R1", "R4")),
               ("N-gram speculation differed in sign: measured -33.1% and -25.1%, predicted +6.6% and +10.1%.", "2 rows", ("R1", "R4")),
               ("Structured output changes the task, not only its speed: output tokens fell by 49.5% to 55.1%, so its energy rows are not compared.", "not compared", ("R1",)),
               ("On a rented DGX Spark the committed prediction held for memory capacity in 16 of 16 cells and for per-user speed in 8 of 16.", "16 of 16", ("R1",))],
        detail="The detail: every row, predicted against measured", graphic="gpu"),
    "levers/speed-vs-capacity.html": dict(
        q="Should a chip be built for speed per user or for capacity per chip, and where does the answer change?",
        a="Capacity-first is cheaper per successful task in all 36 cells of the 70B map, by 1.3x to 47x, while speed-first finishes tasks sooner everywhere. "
          "The exception is a short interactive turn of a large model, where a person waits for the first token and speed-first costs 0.8x, assuming 10 s for a first call.",
        finds=[("Capacity-first is cheaper in 36 of 36 map cells, and no seed of any cell favours speed-first.", "36 of 36", ("R4",)),
               ("Speed-first finishes a task sooner everywhere, by 3% to 39%, and the lead shrinks as tool time takes over.", "3% to 39%", ("R4",)),
               ("Speed-first has the lower total cost only for someone waiting at a developer's wage, and not for an unattended agent.", "$57 to $147 an hour", ("R4",)),
               ("The coding corner is not near parity: the per-stage model puts the speed-first design at 2.1x to 6.5x the cost.", "2.1x to 6.5x", ("R4",)),
               ("The 8B model gives the same answer: speed-first is cheaper in 0 of 9 cells.", "0 of 9", ("R4",))],
        detail="The detail: the map, the coding corner, latency, value of time, limits and assumptions"),
    "hardware.html": dict(
        q="Where does the hardware design decide the answer, and what can a small test engine measure?",
        a="On a commodity GPU server, decode waits on HBM bandwidth first and KV capacity is close behind. Without HBM no design beat the best GPU on cost. "
          "The test engine is far too small to show a system gain; it measures what one mechanism costs in cycles and power.",
        finds=[("HBM bandwidth is the first limit in 9 of 12 cells, with KV capacity close behind.", "9 of 12", ("R4",)),
               ("Without HBM, no capacity-first design beat the best GPU: the best costs 1.5x to 2.3x as much per successful task at 8B.", "1.5x to 2.3x", ("R4",)),
               ("On a rented DGX Spark the committed prediction held for memory capacity in 16 of 16 cells.", "16 of 16", ("R1",)),
               ("A mask of 5 allowed tokens makes a generated token 27% cheaper on the test engine, bit-exact in RTL simulation.", "27%", ("R2",))],
        detail="The detail: the three candidates, bottlenecks, what to build for, memory without HBM and the DGX Spark run"),
    "proposals.html": dict(
        q="What would a system built from these findings look like, and what is each design for?",
        a="Four proposals, each naming what it optimises and the evidence under it: a capacity-first agent server, a split fleet, a small-model appliance on LPDDR "
          "and a prefix-reuse cluster. They are candidate designs, not results.",
        finds=[("A capacity-first agent server: cheaper per successful task in 36 of 36 cells of the 70B map.", "36 of 36", ("R4",)),
               ("A split fleet: speed-first costs 0.8x on short interactive 70B turns; the two-pool fleet is not yet simulated.", "0.8x", ("R4", "judg")),
               ("A small-model appliance on LPDDR: 1.5x to 2.3x the cost of the best GPU at 8B, so a niche for buyers without HBM.", "1.5x to 2.3x", ("R4", "judg")),
               ("A prefix-reuse cluster: prefix caching cut a measured GPU task's energy by 15% to 36%.", "15% to 36%", ("R1", "R4"))],
        detail="The detail: terms, the four proposals with their evidence, and the comparison", graphic=None),
    "approaches.html": dict(
        q="How do the classes of design bet in the field compare on this lab's results?",
        a="Six classes of design bet are placed on the lab's simulated results: classes, not companies. HBM capacity-first is the reference at $0.073 a task and 292 s; "
          "the hybrid with SRAM weights costs $0.110 and finishes in 177 s. Where the lab has no model of a class, the page says so.",
        finds=[("Three classes have a model in the lab, two have part of one, and one has none.", "3 of 6", ("R4",)),
               ("Waiting is 66% to 89% of the 8B task and 15% to 25% of the 70B measured-trace task, so faster model work shortens only the rest.", "66% to 89%", ("R4",))],
        detail="The detail: the map, the six classes, questions to put to a vendor and method"),
}

HERO = re.compile(r'<section class="hero[^"]*"[^>]*>.*?</section>', re.S)
LEAD = re.compile(r'<p class="lead">.*?</p>', re.S)


def first_visible_figure(rest):
    """(figure html, rest without it): the first <figure> that is not inside a drawer."""
    depth = 0
    for m in re.finditer(r"<details\b|</details>|<figure\b", rest):
        t = m.group(0)
        if t == "<details":
            depth += 1
        elif t == "</details>":
            depth = max(0, depth - 1)
        elif depth == 0:
            end = rest.index("</figure>", m.end()) + len("</figure>")
            return rest[m.start():end], rest[:m.start()] + rest[end:]
    return "", rest


def gpu_graphic():
    import cards
    return ('<figure class="fig"><figcaption><b>The twelve measured rows, one dot each</b></figcaption>' + cards.spark_gpu()
            + '<p class="src">Filled: the sign agreed. Red: it differed. Hollow: not compared. First GPU run, a 1B model on one L4, against predictions committed before it.</p></figure>')


def findings(items):
    lis = "".join(f'<li><span class="kn">{html.escape(k)}</span><span class="kt">{html.escape(t)} {tg(*tags)}</span></li>' for t, k, tags in items)
    return f'<ul class="keyfinds">{lis}</ul>'


def next_question(path):
    nxt = NEXT.get(path)
    if not nxt:
        return ""
    return f'<nav class="nextq" aria-label="Next question"><span>Next question</span><a href="{nxt[0]}">{html.escape(nxt[1])} →</a></nav>'


def pitfalls_spec():
    import hp
    return dict(q="Which numbers mislead when a chip, or a system, is judged for agent workloads?",
                a="Nine: peak tokens per second without a session count, per-user speed as the only metric, a faster model assumed to give a proportionally faster task, "
                  "capacity assumed to help, peak FLOP/s read as decode capability, arithmetic averages of ratios, an unchecked simulator, the node chosen before the memory, "
                  "and an instance's failure rate taken as a chip's. Each is set against the lab's evidence.",
                finds=hp.pitfalls_findings(), detail="The detail: the evidence for each item, with the literature", graphic=None)


def frame(body, path):
    sp = pitfalls_spec() if path == "pitfalls.html" else SPEC.get(path)
    if not sp:
        return body + next_question(path)
    m = HERO.search(body)
    if not m:
        raise SystemExit(f"editorial.py: no hero section on {path}")
    hero, rest = m.group(0), body[m.end():]
    qa = f'<p class="lead qline"><b>Question.</b> {html.escape(sp["q"])}</p><p class="answer"><b>Answer.</b> {html.escape(sp["a"])}</p>'
    if not LEAD.search(hero):
        raise SystemExit(f"editorial.py: no lead paragraph in the hero of {path}")
    hero = LEAD.sub(lambda _: qa, hero, count=1)
    if sp.get("graphic") == "gpu":
        fig = gpu_graphic()
    elif "graphic" in sp and sp["graphic"] is None:
        fig = ""
    else:
        fig, rest = first_visible_figure(rest)
    detail = f'<details class="drawer detail" id="detail"><summary>{html.escape(sp["detail"])}</summary>{rest}</details>'
    return body[:m.start()] + hero + f'<section class="keyfind" id="key-findings"><div class="wrap">{fig}{findings(sp["finds"])}</div></section>' + detail + next_question(path)
