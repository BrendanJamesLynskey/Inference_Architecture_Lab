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


# Reading order of the findings pages: each ends with the next question. questions > what pays > GPU check > architect decisions >
# the levers one by one > speed or capacity > hardware > proposals > approaches > techniques > method > pitfalls.
LEVER_ORDER = ["prefix-reuse", "park-resume", "token-mask", "prefill-mode", "precision", "kv-precision", "concurrency", "speculative",
               "idle-power", "parallelism", "weights-placement", "disaggregation", "tool-calls", "memory-hierarchy"]
LEVER_Q = {
    "prefix-reuse": "Does restoring a saved prefix instead of recomputing it pay for agent workloads?",
    "park-resume": "What should happen to a session's KV cache while its tool runs: keep it, swap it or recompute it?",
    "token-mask": "Does skipping the tokens a grammar forbids make tool-call decoding cheaper?",
    "prefill-mode": "Does leaving out the LM head for prompt tokens save work?",
    "precision": "What do INT8 weights and activations save compared with Q8.8?",
    "kv-precision": "Does a lower-precision KV cache pay when sessions keep it across tool waits?",
    "concurrency": "Can one engine serve other sessions while one waits for a tool?",
    "speculative": "Does speculative decoding pay for agent workloads?",
    "idle-power": "What does an idle engine cost, and can gating it save energy?",
    "parallelism": "Would more multiply-accumulate lanes speed up the test engine and save energy?",
    "weights-placement": "Should the weights live on chip or off chip?",
    "disaggregation": "Does separating prefill from decode, or chunking prefill, pay?",
    "tool-calls": "Is the tool or the model the slow part of an agent task?",
    "memory-hierarchy": "Where should the weights and the KV cache live, and how firm is the HBM chip's cost lead?",
}
LEVERS_INDEX = [None]   # the spec of the /levers page, set by build.py once the lever pages are framed
LEVER_SPECS = {}      # slug -> the question, answer and findings frame() gave each lever page; read by levers_index.py
NEXT = {
    "questions.html": ("/what-pays", "Which improvement pays most, and does the gain hold when the inputs move?"),
    "what-pays.html": ("/gpu-check", "Do real GPU runs match the predictions?"),
    "gpu-check.html": ("/architect", "Which design decisions does the evidence settle, and which rest on an assumption?"),
    "architect.html": ("/levers", "Which levers act on the model call or the tool wait, and which pay?"),
    "levers.html": ("/levers/prefix-reuse", LEVER_Q["prefix-reuse"]),
    "levers/memory-hierarchy.html": ("/levers/speed-vs-capacity", "Speed-first or capacity-first: which is cheaper?"),
    "levers/speed-vs-capacity.html": ("/hardware", "Where does the hardware design decide the answer?"),
    "hardware.html": ("/proposals", "What would a system built from these findings look like?"),
    "proposals.html": ("/approaches", "How do the classes of design bet in the field compare?"),
    "approaches.html": ("/techniques", "How is each answer obtained, and what can it not show?"),
    "techniques.html": ("/method", "How is each figure read, and what are its limits?"),
    "links.html": ("/power", "How is a supply sized for loads that jump, and what stops a step it cannot take?"),
    "power.html": ("/before-tape-out", "Which parts of a chip should be fixed in silicon, and what should be settled before tape-out?"),
    "before-tape-out.html": ("/proposals", "What would a system built from these findings look like?"),
    "method.html": ("/pitfalls", "Which numbers mislead when a chip is judged for agent work?"),
}
for _i, _s in enumerate(LEVER_ORDER[:-1]):
    NEXT[f"levers/{_s}.html"] = (f"/levers/{LEVER_ORDER[_i + 1]}", LEVER_Q[LEVER_ORDER[_i + 1]])

# question, answer, findings (statement, key number, tags), the title of the closing drawer
SPEC = {
    "what-pays.html": dict(
        q="Which improvements pay for agent workloads, and which gains hold when the inputs move?",
        a="Prefix caching is large and holds in every simulated cell, and a GPU run agrees with its sign. "
          "Two of the twelve single levers hold their sign in every cell and under every moved input: prefix caching and the adaptive KV policy. "
          "In the author's traces tool waits are as long as the model's time or longer.",
        finds=[("Prefix caching alone cuts energy per task by 55%, geometric mean of twelve cells.", "55%", ("R4",)),
               ("Tool waits are 7.1 times the model's time in unattended coding and 1.1 times in interactive coding in the author's traces.", "7.1 times", ("trace",)),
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
        a="At 0.4 microseconds a link step (INV-49), speed-first costs 0.72x capacity-first per successful task in the 70B coding corner and 10.3x in the reasoning corner; at the earlier 5 microseconds capacity-first was cheaper in all 36 map cells (31 of 36 at HBM spot price). "
          "Speed-first finishes tasks sooner everywhere.",
        finds=[("At 5 microseconds a link step capacity-first is cheaper in 36 of 36 map cells; at 0.4 speed-first is 0.72x in the coding corner.", "0.72x", ("R4",)),
               ("Speed-first finishes a task sooner everywhere, by 3% to 39%, and the lead shrinks as tool time takes over.", "3% to 39%", ("R4",)),
               ("Speed-first has the lower total cost only for someone waiting at a developer's wage, and not for an unattended agent.", "$57 to $147 an hour", ("R4",)),
               ("The coding corner is not near parity: the per-stage model puts the speed-first design at 2.1x to 6.5x the cost.", "2.1x to 6.5x", ("R4",)),
               ("The 8B model gives the same answer: speed-first is cheaper in 0 of 9 cells.", "0 of 9", ("R4",))],
        detail="The detail: the map, the coding corner, latency, value of time, limits and assumptions"),
    "hardware.html": dict(
        q="Where does the hardware design decide the answer, and what can a small test engine measure?",
        a="On a commodity GPU server, decode waits on HBM bandwidth first; the second limit depends on context length. Without HBM no design beat the best GPU on cost. "
          "The test engine is far too small to show a system gain; it measures what one mechanism costs in cycles and power.",
        finds=[("HBM bandwidth is the first limit in 9 of 12 cells; the second depends on context length.", "9 of 12", ("R4",)),
               ("Without HBM, no capacity-first design beat the best GPU: the best is 4.6x to 12.3x dearer per successful task at 8B (2026 and 2027 prices).", "4.6x to 12.3x", ("R4",)),
               ("On a rented DGX Spark the committed prediction held for memory capacity in 16 of 16 cells.", "16 of 16", ("R1",)),
               ("The end of prefill is the largest drop in core current the workload makes: 148 to 153 A a chip.", "148 to 153 A", ("R4", "judg")),
               ("Starting every instance together swings a 71-chip rack 23.8% to 25.8% in a second; sessions at their own times, 2.2%.", "23.8% to 25.8%", ("R4", "judg")),
               ("Chip-to-chip links are required for any 70B-class design: decode needs each of 160 all-reduces inside 19 microseconds, prefill needs bandwidth.", "160 all-reduces", ("judg",)),
               ("A mask of 5 allowed tokens makes a generated token 27% cheaper on the test engine, bit-exact in RTL simulation.", "27%", ("R2",))],
        detail="The detail: the three candidates, bottlenecks, what to build for, memory without HBM, the DGX Spark run, the end of prefill as a load release, rack power swings and chip-to-chip links"),
    "proposals.html": dict(
        q="What would a system built from these findings look like, and what is each design for?",
        a="Five proposals, each naming what it optimises and the evidence under it: a capacity-first agent server, a split fleet, a small-model appliance on LPDDR, "
          "a prefix-reuse cluster and speed-first chips resized to the model with a larger memory tier for waiting sessions. They are candidate designs, not results.",
        finds=[("A capacity-first agent server: cheaper in 36 of 36 map cells at 5 microseconds a link step; 0.72x for speed-first at 0.4.", "0.72x", ("R4",)),
               ("A split fleet: speed-first costs 0.7x on short interactive 70B turns; the two-pool fleet is not yet simulated.", "0.7x", ("R4", "judg")),
               ("A small-model appliance on LPDDR: 4.6x to 12.3x the cost of the best GPU at 8B, so only for buyers without HBM.", "4.6x to 12.3x", ("R4", "judg")),
               ("A prefix-reuse cluster: prefix caching cut a measured GPU task's energy by 15% to 36%.", "15% to 36%", ("R1", "R4")),
               ("SRAM-weights chips sized to the model: level with capacity-first at 2% tool share on 70B coding (0.93x), 0.73x with two HBM stacks at 90% tool share on two seeds, dearer on reasoning and 8B.", "0.73x", ("R4", "judg"))],
        detail="The detail: terms, the five proposals with their evidence, and the comparison", graphic=None),
    "approaches.html": dict(
        q="How do the classes of design bet in the field compare on this lab's results?",
        a="Six classes of design bet are placed on the lab's simulated results: classes, not companies. HBM capacity-first is the reference at $0.073 a task and 292 s; "
          "the hybrid with SRAM weights costs $0.110 and finishes in 177 s. Where the lab has no model of a class, the page says so.",
        finds=[("Three classes have a model in the lab, two have part of one, and one has none.", "3 of 6", ("R4",)),
               ("Waiting is 66% to 89% of the 8B task and 15% to 25% of the 70B measured-trace task, so faster model work shortens only the rest.", "66% to 89%", ("R4",))],
        detail="The detail: the map, the six classes, questions to put to a vendor and method"),
}

SPEC["links.html"] = dict(
    q="Are high-speed links between chips required, and what must the link carry?",
    a="Yes, for any design that holds a 70B-class model, and the reason is speed as much as capacity. Decode needs each of its 160 all-reduces a token to finish in about 19 microseconds; prefill needs bandwidth. "
      "Moving the KV between a prefill pool and a decode pool needs only a PCIe or 400G-class link. All of it is arithmetic on the lab's inputs, not a simulation.",
    finds=[("Decode runs 160 all-reduces a token at 70B, each within about 19 microseconds to keep the links to 10% of a token.", "160 all-reduces", ("judg",)),
           ("Prefill needs about 40 GB/s a chip if the all-reduce is hidden under compute and about 380 GB/s if not.", "40 or 380 GB/s", ("judg",)),
           ("The speed-first SRAM design depends on its link most: the link, not the SRAM, sets its token rate.", "most link-dependent", ("judg",)),
           ("A 65,000-token 70B session needs about 1 GB/s streamed during prefill and about 53 GB/s moved after it.", "1 to 53 GB/s", ("judg",))],
    detail="The detail: the verdict per design, the arithmetic, the KV hand-off, link classes and what the lab does not vary", graphic=None)

SPEC["power.html"] = dict(
    q="How should a chip's power supply be sized for agent loads, and what stops a step the supply cannot take?",
    a="Size the supply for the sustained current plus a defined, time-limited excursion rather than the absolute peak, and enforce that excursion on the die in layers: a firmware cap in milliseconds, a regulator alert in microseconds, a droop detector in nanoseconds. "
      "Prevent the worst steps by staging the wake and the release; the largest step the workload makes is the end of prefill.",
    finds=[("The limit current is 1.1x to 5.5x the average on the five design points, and the short-term peak is a further 30% above it.", "1.1x to 5.5x", ("R4", "judg")),
           ("The end of prefill is 147.7 to 152.7 A a chip, 3.0 to 3.7 times the release at a tool wait and 1.17 to 1.21 times what an unstaged 12 V regulator takes.", "1.17x to 1.21x", ("R4",)),
           ("Staging the wake and release costs 0.037% to 0.039% of a 30 ms token.", "0.039%", ("R4", "judg")),
           ("A 2026 GPU study measured droops above 100 mV near a network resonance, 2.2 times the 45 mV window used here; it is a GPU, so the figure does not transfer.", "2.2 times", ("judg",))],
    detail="The detail: provisioning, the layers, what is special about agent loads, twelve hazards, rail noise and DC drop", graphic=None)

SPEC["before-tape-out.html"] = dict(
    q="Which parts of an inference chip are stable enough to fix in silicon, and what should be settled before tape-out?",
    a="Fix what has stopped changing: data movement, memory structure, low-precision multiply-accumulate and power states. Keep attention, expert routing, KV layout, speculation and every policy programmable. "
      "Each fixed block needs its own verification plan, and several power, memory and bring-up questions are cheaper to settle before tape-out than after.",
    finds=[("Five blocks are worth fixing, in order: the KV copy and park/resume engine, the low-precision multiply-accumulate array, the power-state controller, paged KV addressing and the vocabulary mask.", "5 blocks", ("judg",)),
           ("Four model releases in about fifteen months changed the attention form, the expert count or the KV size.", "4 releases", ("judg",)),
           ("Capacity-first memory stayed cheapest in all 9 cells of each of four KV shapes, so a layout-agnostic mover is robust to the changes.", "9 of 9 cells", ("R4",)),
           ("A bit-exact reference model found 12 defects in inherited RTL; fixing the arithmetic faults moved agreement with the float model from 59.9% to 93.2%.", "12 defects", ("R2",))],
    detail="The detail: the split, the five blocks, what has changed, verification and a checklist", graphic=None)

SPEC["techniques.html"] = dict(
    q="How is each answer on this site obtained, and what can each technique not show?",
    a="Eleven techniques produce every answer, and a twelfth card says how published work was searched. Each card says what the technique is, what it can and cannot show, "
      "and where it is used; the tag on a card tells how far to trust it.",
    finds=[("Four rungs of evidence tag every figure, from a real GPU run to a system simulation.", "4 rungs", ("R1", "R2", "R4", "trace")),
           ("A system simulation compares designs and levers under stated assumptions; it cannot show what a real chip does.", "R4", ("R4",)),
           ("Counted traces show the shape of the workload; they cannot show what a chip would do with it.", "traces", ("trace",))],
    detail="The detail: one card for each technique, and how they fit together", graphic=None)
SPEC["method.html"] = dict(
    q="How is each figure obtained, how far can it be trusted, and what does each term mean?",
    a="Every figure carries the tag of its rung of evidence and a line for its method. The ladder runs from a real GPU, through RTL simulation and a calibrated engine model, "
      "to a system simulation driven by agent traces; the glossary defines every term.",
    finds=[("The calibrated engine model reproduces every RTL cycle formula: 0 cycles of error on 117 held-out tokens at the built size; other sizes are unvalidated.", "0 cycles", ("R2",)),
           ("Four rungs of evidence, each with a stated limit, tag every figure.", "4 rungs", ("R1", "R2", "R4", "trace")),
           ("An input without a source is marked assumed, and every ratio across cells is a geometric mean with its spread.", "assumed", ("judg",))],
    detail="The detail: metrics, workload, the ladder, calibration, limits, phases and the glossary", graphic=None)

# Levers whose page has no summary box: the answer and the findings are the page's own section headlines (indices into its h2 list).
LEVER_H2 = {"tool-calls": dict(a=[1, 3], f=[1, 2, 3], tags=("R4",)), "memory-hierarchy": dict(a=[0, 2], f=[2, 3, 4], tags=("R4", "judg"))}
SUMMARY = re.compile(r'<section class="lsum".*?</section>', re.S)
DD = re.compile(r"<dt>(.*?)</dt><dd>(.*?)</dd>", re.S)
KEYNUM = re.compile(r"\d[\d.,]*%?(?:\s+of\s+\d+)?")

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


def first_sentence(t):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()
    m = re.search(r"(?<=[.)\]%a-z0-9])\.(?=\s?[A-Z])", t)
    return (t[:m.start()] if m else t.rstrip(".")).strip() + "."


def verdict(dt, txt):
    """One plain sentence for the answer, read from the summary box's own wording (the figures stay in the findings)."""
    t = txt.lower()
    if dt.startswith("Does it pay"):
        if "not in the simulation study" in t:
            return "The simulation study (INV-06) did not simulate this lever as a lever of its own."
        if "not robust" in t:
            return "In simulation the effect is not robust: it does not hold in every cell and under every moved input."
        if t.rstrip(".").endswith("robust"):
            return "In simulation the effect holds across cells and moved inputs."
        return "In simulation: " + txt
    if "not measured on a gpu" in t:
        return "It has not been measured on a GPU yet."
    if t.startswith("chunked prefill only") and "sign agrees" in t:
        return "A GPU run of chunked prefill agrees with the predicted sign; separating prefill from decode was not run on a GPU."
    if "sign agrees" in t:
        return "A GPU run agrees with the predicted sign."
    if "sign differs" in t:
        return "A GPU run differs in sign from the prediction."
    if "sign not compared" in t:
        return "A GPU run measured it, but its sign was not compared with a prediction."
    if t.startswith("idle power measured"):
        return "A GPU run measured idle power, not the saving from gating it."
    return "On a GPU: " + txt


def lever_spec(path, rest):
    """Question, answer and findings of a lever page: from its summary box (What is it, simulation, GPU, engine) or, for the
    two design-study pages, from its own section headlines. Returns None for a page that is not a lever page."""
    slug = path[len("levers/"):-len(".html")]
    if slug not in LEVER_Q:
        return None
    h2 = [re.sub(r"^\d+\.\s*", "", html.unescape(re.sub(r"<[^>]+>", "", h))).strip() for h in re.findall(r"<h2[^>]*>(.*?)</h2>", rest, re.S)]
    if slug in LEVER_H2:
        c = LEVER_H2[slug]
        finds = []
        for i in c["f"]:
            m = KEYNUM.search(h2[i])
            finds.append((h2[i].rstrip(".") + ".", m.group(0).strip() if m else "Result", c["tags"]))
        return dict(q=LEVER_Q[slug], a=". ".join(h2[i].rstrip(".") for i in c["a"]) + ".", finds=finds, detail="The detail: the evidence, the cells, the assumptions and the decisions it feeds")
    m = SUMMARY.search(rest)
    if not m:
        raise SystemExit(f"editorial.py: no summary box on {path}")
    rows = [(dt, dd) for dt, dd in DD.findall(m.group(0))]
    label = {"What is it?": "What it is", "Does it pay in simulation?": "Simulation", "Does it hold on a real GPU?": "Real GPU", "What does it cost on the test engine?": "Test engine"}
    finds, ans = [], []
    for dt, dd in rows:
        tag = re.search(r'<span class="mtag[^>]*>.*?</span>', dd, re.S)
        txt = first_sentence(re.sub(r'<span class="mtag[^>]*>.*?</span>', "", dd, flags=re.S))
        if dt.startswith("Does it pay") or dt.startswith("Does it hold"):
            ans.append(verdict(dt, txt))
        finds.append((txt, label.get(dt, dt), tag.group(0) if tag else ""))
    return dict(q=LEVER_Q[slug], a=" ".join(ans[:2]), finds=finds, detail="The detail: the mechanism, the evidence rung by rung, the animation and the reading list")


def raw_findings(items):
    lis = "".join(f'<li><span class="kn">{html.escape(k)}</span><span class="kt">{html.escape(t)} {tg(*tag) if isinstance(tag, tuple) else tag}</span></li>' for t, k, tag in items)
    return f'<ul class="keyfinds">{lis}</ul>'


def architect_spec():
    return dict(q="Which decisions does the architect of a token-in, token-out inference system take before tape-out, and what does the evidence say about each?",
                a=f"Most decisions rest on a simulation or on an input nobody has measured, and each badge says which.",
                finds=[("Capacity-first is cheaper per successful task, except where a person waits for the first token of a large model, and in the coding corner at 0.4 microseconds a link step (0.72x).", "0.72x", ("R4",)),
                       ("Input dominates: 97% to 98.5% of the input of later steps is a cached prefix.", "97%", ("trace",)),
                       ("Total tool wait is 1.1 times the model's time in interactive use and 7.1 times in unattended use.", "7.1 times", ("trace",))],
                detail="The detail: each decision, its evidence, what is not done", graphic=None)


def pitfalls_spec():
    import hp
    return dict(q="Which numbers mislead when a chip, or a system, is judged for agent workloads?",
                a="Nine: peak tokens per second without a session count, per-user speed as the only metric, a faster model assumed to give a proportionally faster task, "
                  "capacity assumed to help, peak FLOP/s read as decode capability, arithmetic averages of ratios, an unchecked simulator, the node chosen before the memory, "
                  "and an instance's failure rate taken as a chip's. Each is set against the lab's evidence.",
                finds=hp.pitfalls_findings(), detail="The detail: the evidence for each item, with the literature", graphic=None)


def frame(body, path):
    m = HERO.search(body)
    if path == "pitfalls.html":
        sp = pitfalls_spec()
    elif path == "architect.html":
        sp = architect_spec()
    elif path.startswith("levers/") and path not in SPEC:
        sp = lever_spec(path, body[m.end():]) if m else None
        if sp:
            LEVER_SPECS[path[len("levers/"):-len(".html")]] = sp
    elif path == "levers.html":
        sp = LEVERS_INDEX[0]
    else:
        sp = SPEC.get(path)
    if not sp:
        return body + next_question(path)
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
    cards = sp.get("cards", "")
    detail = f'<details class="drawer detail" id="detail"><summary>{html.escape(sp["detail"])}</summary>{rest}</details>'
    return body[:m.start()] + hero + f'<section class="keyfind" id="key-findings"><div class="wrap">{fig}{raw_findings(sp["finds"]) if path.startswith("levers/") else findings(sp["finds"])}</div></section>' + cards + detail + next_question(path)
