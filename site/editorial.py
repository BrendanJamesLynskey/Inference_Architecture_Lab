"""Editorial frame for the findings pages (site-14). Every page it frames opens with the question it answers and a short
answer in plain words, then one graphic, then a few key findings (each a short statement with its key number and evidence
tag); everything else on the page sits in one closed drawer, "The detail". Each page ends with a "Next question" link, so
the site reads in order. Findings state current results only: no account of how the study got there.

The text here is written, not generated; every number in it must occur in a results file or a document the build reads
(the build fails on any that does not). Standard library only."""
import html
import re

import flow

TAGS = {"R1": ("r1", "R1 GPU measured"), "R2": ("r2", "R2 RTL simulation"), "R3": ("r3", "R3 engine model"), "R4": ("r4", "R4 system sim"), "trace": ("rn", "trace statistics"),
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
    "precision": "What does storing numbers in 8-bit integers (INT8) save compared with the 16-bit fixed-point format (Q8.8) the test engine uses?",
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
    "levers/memory-hierarchy.html": ("/levers/speed-vs-capacity", "Capacity-first (HBM) or many chips (SRAM): which costs less hardware per task?"),
    "levers/speed-vs-capacity.html": ("/hardware", "Where does the hardware design decide the answer?"),
    "hardware.html": ("/proposals", "What would a system built from these findings look like?"),
    "proposals.html": ("/approaches", "How do the classes of design bet in the field compare?"),
    "approaches.html": ("/techniques", "How is each answer obtained, and what can it not show?"),
    "techniques.html": ("/method", "How is each figure read, and what are its limits?"),
    "many-chips.html": ("/approaches", "How do the classes of design bet in the field compare?"),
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
        a="Prefix reuse (also called prefix caching: reusing the processed beginning of a prompt) cuts the energy of an agent task by 55%, typical over twelve simulated combinations of model, chip and workload. "
          "Only two of the twelve levers help in every simulated case: prefix reuse and park and resume. Tool waits are as long as the model's time or longer.",
        finds=[("Prefix reuse cuts energy per task by 55%: typical over twelve simulated combinations, and 25% to 75% in each.", "55% less energy per task", ("R4",)),
               ("Unattended coding agents wait for tools 7.1 times as long as the model computes (1.1 times in interactive coding), so idle power matters more than speed.", "7.1 times as long", ("trace",)),
               ("Of twelve levers tested one at a time, only two help in every simulated case, even when the uncertain inputs move.", "2 of 12 levers", ("R4",))],
        detail="The detail: the workload, the twelve levers, stacks and sensitivity"),
    "gpu-check.html": dict(
        q="Do real GPU runs match what the simulation predicted?",
        a="On the first GPU run (a 1B model on one L4), 7 of 9 measured changes moved energy per task in the direction the simulation predicted. "
          "The two that did not were n-gram speculation (guessing tokens by copying earlier text), which saved energy where a rise was predicted.",
        finds=[("In 7 of 9 lever comparisons the GPU moved the same way as the simulation. Prefix reuse: 18.5% and 26.9% less energy predicted, 15.0% and 35.8% measured, at 2 and 8 sessions.", "7 of 9 comparisons", ("R1", "R4")),
               ("N-gram speculation was predicted to cost 6.6% and 10.1% more energy but saved 33.1% and 25.1%: the prediction assumed a draft network, but the software copies repeated text.", "2 went the other way", ("R1", "R4")),
               ("Structured output made answers about half as long (49.5% to 55.1% fewer tokens), so it is not a fair energy comparison.", "about half the output", ("R1",)),
               ("On a DGX Spark the prediction held for memory capacity in all 16 test settings, per-user speed in 8.", "16 of 16 settings", ("R1",))],
        detail="The detail: every row, predicted against measured", graphic="gpu"),
    "levers/speed-vs-capacity.html": dict(
        q="Should a chip be built for speed per user or for capacity per chip, and where does the answer change?",
        a="Many chips (SRAM) answer a user faster, but capacity-first (HBM) mostly has the lower hardware cost per task. At 0.4 microseconds per hop, speed-first (weights in on-chip SRAM) costs 0.72 times capacity-first (much HBM) for the coding agent (70B, 16-bit weights), 1.45 times at 8-bit, and 10.3 times for reasoning. "
          "At 5 microseconds capacity-first costs less in all 36 simulated workloads (31 of 36 at HBM spot price). Speed-first finishes tasks sooner everywhere.",
        finds=[("At 0.4 microseconds a link step and 8-bit weights, speed-first costs 1.45 times the hardware cost per task of capacity-first for the coding agent, 70B model (0.72 times at 16-bit).", "1.45 times the cost", ("R4",)),
               ("Tasks finish 3% to 39% sooner on the speed-first chip at light load; the gap narrows as tool waits take over.", "3% to 39% sooner", ("R4",)),
               ("Speed-first has the lower total cost, counting a waiting person's time, only if that time is worth more than this; an unattended agent has no such time.", "$57 to $147 an hour", ("R4",)),
               ("For coding agents, a stage-by-stage simulation puts speed-first at 2.1 to 6.5 times the capacity-first hardware cost per task.", "2.1x to 6.5x the cost", ("R4",)),
               ("With the small model (8B) the speed-first chip has the lower hardware cost in none of 9 cases (one run each).", "0 of 9 cases", ("R4",))],
        detail="The detail: the map, the coding corner, latency, value of time, limits and assumptions"),
    "hardware.html": dict(
        q="Where does the hardware design decide the answer, and what can a small test engine measure?",
        a="On an eight-GPU server, memory bandwidth limits token generation first. A chip without HBM never had a lower hardware cost per task than the best GPU. A small FPGA test decoder measures only what one hardware feature costs in cycles and power.",
        finds=[("Memory bandwidth (HBM) is the first limit on a standard eight-GPU server in 9 of 12 cases; the second depends on context length.", "9 of 12 cases", ("R4",)),
               ("Chips without HBM cost 4.6 to 12.3 times the best GPU per finished task at 8B, at 2026 and 2027 prices; none had a lower hardware cost.", "4.6x to 12.3x the cost", ("R4",)),
               ("On a DGX Spark the prediction held for memory capacity in all 16 test settings, per-user speed in 8.", "16 of 16 settings", ("R1",)),
               ("When a chip finishes reading a prompt, its supply current drops by 148 to 153 A at once, the biggest step the workload makes.", "148 to 153 A drop", ("R4", "judg")),
               ("If every instance in a 71-chip rack starts at once, rack power jumps by 23.8% to 25.8% in a second, once, at the start (2.8% to 5.1% after two minutes); at staggered times, 2.2%.", "23.8% to 25.8% a second", ("R4", "judg")),
               ("A 70B model must be split across chips on fast links: every generated token needs 160 all-reduces (chips sharing partial sums), each within 19 microseconds.", "19 microseconds each", ("judg",)),
               ("A mask allowing only 5 of 512 tokens saves 27% of the cycles per generated token on the test engine (circuit simulation).", "27% fewer cycles", ("R2",))],
        detail="The detail: the three candidates, bottlenecks, what to build for, memory without HBM, the DGX Spark run, the end of prefill as a load release, rack power swings and chip-to-chip links"),
    "proposals.html": dict(
        q="What would a system built from these findings look like, and what is each design for?",
        a="The optimal choice depends on the goal: lowest hardware cost per task (capacity-first, HBM), fastest answer per user (many chips, SRAM), lowest energy per task, "
          "a mix of people and agents, or no HBM; each of the five proposals below is a candidate design, not a result.",
        finds=[("Best for the fastest answer per user: many chips (SRAM) joined by fast links serve one user 3.7 times faster than capacity-first (HBM) with 8-bit weights, at 1.45x to 1.82x its hardware cost per task for the coding agent (70B model) at 0.4 microseconds per ring step; with 16-bit weights they cost 0.67x for the coding agent (1.8 high: 0.80x, inside the noise band); reasoning work and small models cost more.", "3.7x faster", ("R4", "judg")),
               ("Best for the lowest hardware cost per task, reasoning work and not depending on fast chip-to-chip links: with 8-bit weights at 0.4 microseconds per ring step, a capacity-first (HBM) server has the lowest hardware cost per task in all 5 workloads simulated; with 16-bit weights many chips (SRAM) cost 0.72x for the coding agent and 10.3x in reasoning.", "5 of 5 workloads", ("R4",)),
               ("Best for people and agents on one service: a speed-first pool has about 30% lower hardware cost (0.7x the cost) on short interactive turns of a 70B model; the two-pool fleet is not yet simulated.", "30% cheaper", ("R4", "judg")),
               ("Best for building without HBM: a small-model appliance on LPDDR costs 4.6x to 12.3x what the best GPU does per task at 8B, so it is only for buyers without HBM.", "No HBM", ("R4", "judg")),
               ("Best for energy per task: in a prefix-reuse cluster, prefix caching cut a measured GPU task's energy by 15% to 36%.", "15% to 36%", ("R1", "R4"))],
        detail="The detail: terms, the five proposals with their evidence, and the comparison", graphic=None),
    "approaches.html": dict(
        q="How do the classes of design bet in the field compare on this lab's results?",
        a="On the lab's main test (a 70B model, a measured coding-agent trace, light load) a capacity-first (HBM) chip costs $0.073 per finished task and takes 292 s; a speed-first chip (many chips, weights in on-chip SRAM) costs $0.110 and takes 177 s (two seeds). "
          "Six classes of design bet, not companies, are placed on the lab's results; where the lab has no model of a class, the page says so.",
        finds=[("Of six classes of design, the lab can place three on a cost-and-speed map, has part of a model for two and none for one.", "3 of 6 classes", ("R4",)),
               ("Waiting for tools is 66% to 89% of an 8B task on an assumed coding agent and 15% to 25% of a 70B task on real agent sessions, so faster model work shortens only the rest.", "66% to 89% waiting", ("R4",))],
        detail="The detail: the map, the six classes, questions to put to a vendor and method"),
}

SPEC["links.html"] = dict(
    q="Are high-speed links between chips required, and what must the link carry?",
    a="Yes: a 70-billion-parameter model does not fit on one chip, so chips must be joined by fast links with low delay. Passing a conversation's saved memory (its KV cache) between chips that read prompts and chips that generate needs only an ordinary PCIe or 400-gigabit link. "
      "This is arithmetic on the lab's inputs, not a simulation; plan the chip's link lanes before tape-out.",
    finds=[("Every generated token makes the chips exchange data 160 times at 70B (an all-reduce: each chip adds up partial results and shares the total), each within about 19 microseconds.", "19 microseconds each", ("judg",)),
           ("Reading in a long prompt across four-stack-HBM chips needs 19 to 37 GB/s of link per chip if the exchange overlaps the computing, and 186 to 372 GB/s if not.", "19 to 37 GB/s per chip", ("judg",)),
           ("The design that keeps all weights in on-chip memory depends most on its links: they, not the memory, set its token rate.", "most link-dependent design", ("judg",)),
           ("Handing a 65,000-token conversation from reading chips to generating chips needs about 1 GB/s if sent during reading, or 53 GB/s if sent afterwards within a tenth of the 2 s first-token target.", "1 or 53 GB/s", ("judg",))],
    detail="The detail: the verdict per design, the arithmetic, the KV hand-off, link classes and what the lab does not vary")

SPEC["power.html"] = dict(
    q="How should a chip's power supply be sized for agent loads, and what stops a step the supply cannot take?",
    a="Design the supply for the steady current plus a short, bounded overshoot, not the highest possible spike. Hold the chip to that limit in three layers: software in milliseconds, the voltage regulator in microseconds and a sensor on the chip in nanoseconds. "
      "Ramp the chip up and down gently; the biggest jump is when a chip finishes reading a long prompt.",
    finds=[("A chip's current limit is 1.1 to 5.5 times its average draw, and its assumed short peak is a further 30% above that. Chips on slower LPDDR memory have the largest ratios.", "1.1x to 5.5x the average", ("R4", "judg")),
           ("When a chip finishes reading a prompt its current falls by about 150 A: 3.0 to 3.7 times the fall at a tool wait, and 1.17 to 1.21 times what an assumed 12 V regulator takes unaided, so the fall must be ramped.", "150 A fall", ("R4",)),
           ("Ramping the current costs 0.037% to 0.039% of the time to generate a 30 ms token.", "under 0.04% of a token", ("R4", "judg")),
           ("A 2026 study of a GPU saw voltage dips above 100 mV, 2.2 times the 45 mV margin assumed here; it is a different chip, so the risk must be checked on a real design.", "2.2 times the margin", ("judg",))],
    detail="The detail: provisioning, the layers, what is special about agent loads, twelve hazards, rail noise and DC drop")

SPEC["before-tape-out.html"] = dict(
    q="Which parts of an inference chip are stable enough to fix in silicon, and what should be settled before tape-out?",
    a="Fix what has stopped changing: data movement, memory structure, low-precision multiply-accumulate and power states. Keep attention, expert routing, KV layout, speculation and every policy programmable. "
      "Each fixed block needs its own verification plan.",
    finds=[("Five blocks are worth fixing, in order: the KV copy and park/resume engine, the low-precision multiply-accumulate array, the power-state controller, paged KV addressing and the vocabulary mask.", "5 blocks", ("judg",)),
           ("Four model releases in about fifteen months changed the attention form, the expert count or the KV size, so a block fixed to one attention design could be obsolete within a year.", "4 releases in 15 months", ("judg",)),
           ("With four different attention designs the capacity-first chip kept the lowest hardware cost per task in all 9 cases each, so a KV copy engine that ignores the KV layout should survive model changes.", "9 of 9 cases, 4 designs", ("R4",)),
           ("A bit-for-bit reference model found 12 bugs in the test engine's starting hardware code; fixing the arithmetic ones raised agreement with full-precision output from 59.9% to 93.2%.", "12 bugs found", ("R2",))],
    detail="The detail: the split, the five blocks, what has changed, verification and a checklist")

SPEC["techniques.html"] = dict(
    q="How is each answer on this site obtained, and what can each technique not show?",
    a="Twelve techniques produce every answer (eleven for results, a twelfth for how published work was searched), and each can show one thing and not another. Each card says what the technique is, what it can and cannot show, "
      "and where it is used; the tag on a card tells how far to trust it.",
    finds=[("Each figure is tagged with where it came from: a real GPU or board (R1), a circuit simulation (R2), a fitted model of the small engine (R3) or a simulation of whole systems (R4); counted traces of real agent sessions feed the workload.", "four tags, R1 to R4", ("R1", "R2", "R3", "R4", "trace")),
           ("A system simulation compares designs and levers under stated assumptions; it cannot show what a real chip does.", "R4 simulation", ("R4",)),
           ("Counted traces show the shape of the workload; they cannot show what a chip would do with it.", "traces: workload only", ("trace",))],
    detail="The detail: one card for each technique, and how they fit together", graphic=None)
SPEC["method.html"] = dict(
    q="How is each figure obtained, how far can it be trusted, and what does each term mean?",
    a="Every figure on this site comes from one of four kinds of evidence, and each says how far it can be trusted: a real GPU or board (R1), a circuit simulation (R2), a calibrated model of the small engine (R3) or a system simulation driven by agent traces (R4). The glossary defines every term.",
    finds=[("The lab's cost model for the small test decoder matches the circuit simulation exactly, to the cycle, on all 117 tokens it was not fitted to. It has only been checked at the size that was built, so results at other sizes are estimates.", "exact to the cycle", ("R2",)),
           ("Each figure is tagged with where it came from: a real GPU or board (R1), a circuit simulation (R2), a fitted model of the small engine (R3) or a simulation of whole systems (R4); counted traces of real agent sessions feed the workload.", "four tags, R1 to R4", ("R1", "R2", "R3", "R4", "trace")),
           ("Where the lab has no source for an input, it says \"assumed\". Averages across cases are geometric means (the right average for ratios), shown with the lowest and highest case.", "unsourced inputs: assumed", ("judg",))],
    detail="The detail: metrics, workload, the ladder, calibration, limits, phases and the glossary", graphic=None, flat=True)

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
            + '<p class="src">Filled: the GPU moved as predicted. Red: the other way. Hollow: not compared. First GPU run, a 1B model on one L4.</p></figure>')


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


def _sim(code, kind, rng=False):
    import screen
    r = screen._single(code)
    return screen.gs(r[{"en": 3, "lat": 2, "cost": 4}[kind]], kind, rng)


def _vsr(cfg, i):
    import screen
    return screen._vs_rows([cfg])[i]


def _gp(v):
    import lab
    import screen
    return lab.fnum(abs(v), 1, screen.VS_WHY)


def lever_answer(slug):
    """The answer of a lever page, written answer first and then how sure it is (readability brief, decision 4). Every figure is read
    from the same tables as the page's own summary box."""
    import arch
    import lab
    import screen
    meta = screen.META.get(slug, {})
    if slug == "prefix-reuse":
        a2, a8 = _vsr("prefix_cache", 0), _vsr("prefix_cache", 1)
        return (f"Yes. In simulation, reusing a stored prefix {_sim('prefix', 'en')} and {_sim('prefix', 'lat')}, in every simulated case and under every moved input, and a real GPU agrees: "
                f"energy per task fell by {_gp(a2['j_per_task_measured_pct'])}% at 2 sessions and {_gp(a8['j_per_task_measured_pct'])}% at 8. "
                "On the test engine the saving depends on the link: over the board's slow serial link restoring a prefix never pays in time.")
    if slug == "park-resume":
        return (f"Choose per session: keep, swap or recompute its KV cache over a tool wait. In simulation that choice {_sim('adaptive', 'en')} and {_sim('adaptive', 'lat')}, in every simulated case. "
                "Which option is best depends on context length, link speed and idle power. It has not been measured on a GPU.")
    if slug == "token-mask":
        return (f"Probably not worth much for energy: in simulation it {_sim('structured', 'en')} (a few per cent at most, not robust), and on the test engine a mask of 5 allowed tokens saves 27% of a generated token's cycles. "
                "The one GPU run is not a fair test.")
    if slug == "prefill-mode":
        return ("Small. On the test engine it saves 28% of the cycles per prompt token, but at real scale the saving is a few per cent and can go either way: serving software already does it, and prefill is a minority of a task's time once the KV cache is reused. "
                "It has not been measured on a GPU.")
    if slug == "precision":
        return ("Not measured for energy yet. On accuracy, INT8 weights and activations pick the same next token as the full-precision model 97.0% of the time after fine-tuning, and halve the weight memory of Q8.8. "
                "The INT8 arithmetic units are built and exact on the test engine. The simulation study did not simulate precision as a switch.")
    if slug == "kv-precision":
        a2, a8 = _vsr("kv_fp8", 0), _vsr("kv_fp8", 1)
        return (f"Sometimes. In simulation an FP8 KV cache {_sim('kv-fp8', 'en')} and {_sim('kv-fp8', 'cost')}, but not in every case (not robust). "
                f"On one L4 an 8-bit KV cache left energy per task about unchanged at 2 sessions ({screen._p(a2['j_per_task_measured_pct'])}) and cut it by {_gp(a8['j_per_task_measured_pct'])}% at 8.")
    if slug == "concurrency":
        return ("Not answered by simulation: serving more sessions per engine was not a switch in the simulations. On the test engine's model, one engine gains no total throughput once its multiply-accumulate unit is busy; extra sessions only fill tool waits, "
                "and swapping KV over the board's slow serial link makes throughput collapse at two sessions. The only GPU runs were at 2 and 8 sessions on one L4.")
    if slug == "speculative":
        s2, s8 = _vsr("spec_ngram", 0), _vsr("spec_ngram", 1)
        import screen as sc
        l4 = sc.ng()["l4_check"]
        return (f"On a real GPU, yes: n-gram speculation (guessing the next tokens by copying earlier text) cut energy per task by {_gp(s2['j_per_task_measured_pct'])}% at 2 sessions and {_gp(s8['j_per_task_measured_pct'])}% at 8, "
                f"where the simulation had predicted a rise of {_gp(s2['j_per_task_predicted_pct'])}% and {_gp(s8['j_per_task_predicted_pct'])}%. "
                f"The simulation study's own figures vary too much between chips and workloads to call a winner (not robust); a simulator fitted to the GPU run closes the energy gap to {_gp(l4[0]['error_pp']['j_per_task'])} and {_gp(l4[1]['error_pp']['j_per_task'])} percentage points.")
    if slug == "idle-power":
        sm = screen.vs()["summary"]
        f = lambda v, nd=1: lab.fnum(v, nd, screen.VS_WHY)
        return (f"Probably worth doing, but unproven: if gating saves half of the static power, simulation shows it {_sim('idle-gate', 'en')} (an assumption with no source). "
                f"A real GPU already idles at {f(sm['idle_power_w_min'])} to {f(sm['idle_power_w_max'])} W of a {f(sm['power_limit_w'], 0)} W limit, and the saving from gating was not measured.")
    if slug == "parallelism":
        r3 = meta.get("r3") or []
        e = lab.lower_higher(r3[0][1]) if r3 else ""
        return (f"Only in a model of the test engine, not in simulation or on real hardware: with 4 multiply-accumulate lanes the model gives energy per task {e} than the engine as built, "
                "because the arithmetic loops shrink while the serial steps (LayerNorm, softmax, sampler) take over.")
    if slug == "weights-placement":
        n = arch.memory_numbers()
        return (f"Not as a lever of its own; the memory hierarchy page covers it. There the simulated four-stack HBM chip has a lower hardware cost per task than the best GPU in {len(n['s_cheap'])} of {n['cells']} model-and-workload cases at the simulator's price rule "
                f"but in only {len(n['h_cheap'])} of {n['cells']} at 2026 memory prices, and no placement with on-chip SRAM beats the best GPU.")
    if slug == "disaggregation":
        return (f"Not on the same devices: in simulation, splitting prefill and decode onto separate devices {_sim('disagg', 'lat')} and {_sim('disagg', 'cost')}, and the result swings between chips (not robust). "
                "Chunking prefill into slices helps by a few per cent, and a real GPU run of chunking agrees with the simulation's direction.")
    return None


def verdict(dt, txt):
    """A plain sentence for the answer, read from the summary box's own wording (the figures stay in the findings); a fallback for a lever
    that has no handwritten answer in lever_answer()."""
    t = txt.lower()
    if dt.startswith("Does it pay"):
        if "not in the simulation study" in t:
            return "The simulation study did not simulate this lever as a lever of its own."
        if "(not robust)" in t:
            return "In simulation it helps in some cases and hurts in others, or depends on an input."
        if "(robust)" in t:
            return "In simulation it helps in every case and under every moved input."
        return "In simulation: " + txt
    if "rented dgx spark" in t:
        return "A rented DGX Spark ran it at two weight precisions; the prediction held for speed in half the cells."
    if "not measured on a gpu" in t:
        return "It has not been measured on a GPU yet."
    if "disagrees with the simulation" in t:
        return "A GPU run moved the other way from the prediction."
    if "agrees with the simulation" in t:
        return "A GPU run agrees with the predicted direction."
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
        if slug == "tool-calls":
            import arch
            n, _ = arch.tool_numbers()
            tool_s, total_s, share = f"{n['tool_s']:.0f}", f"{n['total_s']:.0f}", f"{n['tool_share'] * 100:.1f}"
            return dict(q=LEVER_Q[slug], a=f"The tool, not the model, is the slow part: with all of the lab's modelled software levers on, the tool's own running time is {arch.calc(share + '%', arch.T9)} of a task's time ({arch.calc(tool_s, arch.T9)} s of {arch.calc(total_s, arch.T9)} s). "
                                              "All the system-side tool changes together shorten the median task by about 4%, and no single one reliably helps.",
                        finds=[(f"With all of the lab's modelled software levers on, the tool's own running time is {share}% of a task's time ({tool_s} s of {total_s} s), simulated on the author's traces.", f"{share}% waiting for tools", ("R4",)),
                               (f"The tool's own time barely changes; the levers shorten everything around it (the model reading and writing, queueing and the host round trip).", f"{tool_s} s of {total_s} s", ("R4",)),
                               ("All the system-side tool changes together shorten the median task by about 4%, and no single one reliably helps at the measured share of schema tokens.", "about 4% shorter tasks", ("R4",))],
                        detail="The detail: the evidence, the cells, the assumptions and the decisions it feeds")
        if slug == "memory-hierarchy":
            import arch
            n = arch.memory_numbers()
            a, b, k = len(n["s_cheap"]), len(n["h_cheap"]), n["cells"]
            return dict(q=LEVER_Q[slug], a=f"A chip with four stacks of high-bandwidth memory (HBM) has a lower hardware cost per task than the best GPU in {a} of {k} model-and-workload combinations when chip prices follow the simulator's assumed pricing, but in only {b} of {k} when memory is priced at 2026 market rates. The lead depends on that assumed pricing; nothing was measured on a chip.",
                        finds=[(f"A four-stack HBM chip has a lower hardware cost per task than the best GPU in {a} of {k} model-and-workload combinations at the simulator's price rule.", f"{a} of {k} combinations", ("R4",)),
                               (f"At 2026 memory prices the HBM chip's lead survives in only {b} of {k} combinations, and it reverses when DRAM cost doubles.", f"{b} of {k} combinations", ("R4", "judg")),
                               ("Every input is an assumption, a preset or a published figure, and the price rule (an assumed formula for what a chip costs per hour) is the weakest: it has no source.", "price rule: no source", ("R4", "judg"))],
                        detail="The detail: the evidence, the cells, the assumptions and the decisions it feeds")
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
    return dict(q=LEVER_Q[slug], a=lever_answer(slug) or " ".join(ans[:2]), finds=finds, detail="The detail: the mechanism, the evidence rung by rung, the animation and the reading list")


def raw_findings(items):
    lis = "".join(f'<li><span class="kn">{html.escape(k)}</span><span class="kt">{html.escape(t)} {tg(*tag) if isinstance(tag, tuple) else tag}</span></li>' for t, k, tag in items)
    return f'<ul class="keyfinds">{lis}</ul>'


def architect_spec():
    return dict(q="Which decisions does the architect of a token-in, token-out inference system take before tape-out, and what does the evidence say about each?",
                a="Most decisions rest on a simulation or on an input nobody has measured. Partial: a result on assumed inputs or part of the question. Assumed: only an assumption.",
                finds=[("At 0.4 microseconds a link step and 8-bit weights, speed-first costs 1.45 times the hardware cost per task of capacity-first for the coding agent, 70B model (0.72 times at 16-bit).", "1.45 times the cost", ("R4",)),
                       ("97% to 98.5% of each later step's input was already sent earlier, so a chip that reuses earlier work avoids almost all of it.", "97% to 98.5% reused", ("trace",)),
                       ("An agent waits for tools 1.1 times as long as the model computes in interactive use, 7.1 times in unattended use.", "7.1 times as long", ("trace",))],
                detail="The detail: each decision, its evidence, what is not done", graphic=None)


def pitfalls_spec():
    import hp
    return dict(q="Which numbers mislead when a chip, or a system, is judged for agent workloads?",
                a="Nine traps, from quoting throughput without a user count to ignoring that a 280-chip model instance fails 93 times as often as a 3-chip one.",
                finds=hp.pitfalls_findings(), detail="The detail: the evidence for each item, with the literature")


LEVER_KEY = ('<p class="inshort"><b>In short.</b> A cell is one combination of model, chip and workload.</p>'
             '<p>Robust: helps in every cell and under every moved input. <a href="/glossary">Glossary</a>.</p>')

# The lever pages (brief APPEAL-FIX-1): the single "detail" drawer is split into one closed drawer per section, each with a plain name
# and an "In short" line. A section keeps its id, heading and content; nothing is deleted.
LEVER_DRAWER = {"summary": "The four answers in full", "what": "How it works", "why": "Why agents care", "screen": "Evidence from simulation and real GPUs",
                "how": "How it works on the test engine", "trend": "What the test engine shows", "try": "Try it yourself",
                "evidence": "How well the evidence is checked", "reading": "Papers and background",
                "findings": "The result", "cells": "The cells", "robust": "How robust it is", "assume": "Assumptions", "decision": "Decisions it feeds",
                "where": "Where the time goes", "levers": "The levers together", "routing": "How each lever is checked",
                "corner": "The coding corner", "latency": "Task latency", "value": "The value of waiting time", "measure": "What decides the choice", "time": "Where a task's time goes",
                "limits": "What limits the speed-first design", "sens": "Sensitivity to the price rule", "check": "The 8B model check", "die-cost": "Die cost",
                "agentic-scenario": "Scored the way agents are used", "latency-concurrency": "Latency as sessions rise", "decode-beside-gpus": "A decode pool beside GPUs"}
SUMMARY_SHORT = "What it is, whether it pays in simulation, whether a real GPU agrees, and what it costs on the test engine."


def split_sections(rest):
    """[(section id, section html)] for the top-level <section> elements of rest, plus any other text kept in order (id None)."""
    out, pos, depth, start = [], 0, 0, 0
    for m in re.finditer(r"<section\b[^>]*>|</section>", rest):
        if m.group(0) != "</section>":
            if depth == 0:
                if rest[pos:m.start()].strip():
                    out.append((None, rest[pos:m.start()]))
                start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                sec = rest[start:m.end()]
                sid = re.search(r'\bid="([^"]+)"', re.match(r"<section\b[^>]*>", sec).group(0))
                out.append((sid.group(1) if sid else None, sec))
                pos = m.end()
    if rest[pos:].strip():
        out.append((None, rest[pos:]))
    return out


def _top_level(sec, pat):
    """The first match of pat (a regex) in sec that is not inside a <details>."""
    depth = 0
    for m in re.finditer(r"<details\b|</details>|" + pat, sec, re.S):
        t = m.group(0)
        if t.startswith("<details"):
            depth += 1
        elif t == "</details>":
            depth -= 1
        elif depth == 0:
            return m
    return None


def _unwrap_more(sec):
    """A section's own "More:" drawer is opened out into the section: the section is already inside a drawer, so one click opens it."""
    import flow
    while True:
        m = _top_level(sec, r'<details class="drawer more"[^>]*><summary>.*?</summary>')
        if not m:
            return sec
        end = flow.find_close(sec, m.start())
        sec = sec[:m.start()] + sec[m.end():end - len("</details>")] + sec[end:]


def _inshort(sid, sec):
    """(In-short paragraph, section with that sentence moved out): the section's own "In short" line if it has one, else the first
    sentence of its first paragraph, else the heading's claim."""
    import flow
    if sid == "summary":
        return f'<p class="inshort"><b>In short.</b> {SUMMARY_SHORT}</p>', sec
    m = _top_level(sec, r'<p class="inshort">.*?</p>')
    if m:
        return m.group(0), sec[:m.start()] + sec[m.end():]
    m = _top_level(sec, r"<p>((?:(?!</p>).)*)</p>")
    if m:
        sents = flow.split_sentences(m.group(1))
        first = sents[0].strip() if sents else ""
        if first and len(re.findall(r"<(?!/)[a-z]", first)) == len(re.findall(r"</", first)) and re.search(r"[a-z]{3}", re.sub(r"<[^>]+>", "", first)) \
                and not re.match(r"(?i)\s*<b>", first) and len(first.split()) > 4:
            rest_p = " ".join(x.strip() for x in sents[1:])
            return f'<p class="inshort"><b>In short.</b> {first}</p>', sec[:m.start()] + (f"<p>{rest_p}</p>" if rest_p else "") + sec[m.end():]
    h = re.search(r"<h2[^>]*>(.*?)</h2>", sec, re.S)
    claim = re.sub(r"^\d+\.\s*", "", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h.group(1)))).strip()) if h else ""
    return (f'<p class="inshort"><b>In short.</b> {html.escape(claim)}</p>' if claim else ""), sec


def lever_drawers(rest, fig_sections=True):
    """One closed drawer per section of a lever page."""
    out = []
    for sid, sec in split_sections(rest):
        if sid is None:
            out.append(sec)
            continue
        h = re.search(r"<h2[^>]*>(.*?)</h2>", sec, re.S)
        claim = re.sub(r"^\d+\.\s*", "", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h.group(1)))).strip()) if h else sid
        title = LEVER_DRAWER.get(sid) or claim[:110]
        sec = _unwrap_more(sec)
        short, sec = _inshort(sid, sec)
        out.append(f'<details class="drawer detail lvd" id="lv-{sid}"><summary>{html.escape(title)}</summary>{short}{sec}</details>')
    return "".join(out)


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
    if path == "proposals.html":      # no outer drawer: the answer, the choose box, the five cards, then the comparison and the terms in their own drawers
        return body[:m.start()] + hero + rest + next_question(path)
    slug = path[len("levers/"):-len(".html")] if path.startswith("levers/") else ""
    import heroes
    if sp.get("graphic") == "gpu":
        fig = gpu_graphic()
    elif path in heroes.HERO:               # a hero figure drawn from the result files (brief APPEAL-FIX-2)
        fig = heroes.HERO[path]()
    elif "graphic" in sp and sp["graphic"] is None:
        fig = ""
    else:
        fig, rest = first_visible_figure(rest)
        if not fig and slug in heroes.LEVER:
            fig = heroes.LEVER[slug]()
        import anim
        fig, rest = anim.surface(slug, fig, rest)      # brief ANIM-C: the lever's mechanism animation, first frame outside the drawers
    cards = sp.get("cards", "")
    if slug in LEVER_Q or slug == "speed-vs-capacity":
        # lever pages: the framing line, the figure key and the evidence legend go in a closed drawer; the other-levers links sit under the findings;
        # the detail is one closed drawer per section instead of one long one
        vp = re.search(r'<p class="viewpoint">.*?</p>', hero, re.S)
        ln = re.search(r'<nav class="lnav".*?</nav>', hero, re.S)
        hero = hero.replace(vp.group(0), "", 1) if vp else hero
        hero = hero.replace(ln.group(0), "", 1) if ln else hero
        guide = (LEVER_KEY if slug in LEVER_Q else "") + (vp.group(0) if vp else "")
        cards = (ln.group(0) if ln else "")
        if guide:
            cards += f'<details class="drawer detail lvd" id="lv-read"><summary>{"How to read these figures" if slug in LEVER_Q else "Where this fits"}</summary>{guide}</details>'
        cards += lever_drawers(rest)
        return (body[:m.start()] + hero + f'<section class="keyfind" id="key-findings"><div class="wrap">{fig}{raw_findings(sp["finds"])}</div></section>'
                + cards + next_question(path))
    if path == "proposals.html":      # the "Choose by what matters most" box stays visible, above the closed drawer that holds the cards
        mc = re.search(r'<section id="choose".*?</section>', rest, re.S)
        if mc:
            cards += mc.group(0)
            rest = rest[:mc.start()] + rest[mc.end():]
    detail = f'<details class="drawer detail" id="detail"><summary>{html.escape(sp["detail"])}</summary>{rest}</details>'
    if sp.get("flat"):      # /method: eight topic drawers, each with its own "In short" line, in place of one outer drawer (brief REF-PAGES, 8 Dec)
        detail = rest
    return body[:m.start()] + hero + f'<section class="keyfind" id="key-findings"><div class="wrap">{fig}{raw_findings(sp["finds"]) if path.startswith("levers/") else findings(sp["finds"])}</div></section>' + cards + detail + next_question(path)
