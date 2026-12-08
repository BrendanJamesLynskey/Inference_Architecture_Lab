"""The /hardware-or-software page: what a first agentic-inference chip should harden in silicon and what must stay programmable (RQ-18).

Every lab figure on the page is checked at build time against the result file it quotes: `need()` fails the build if a quoted phrase is not in
its file, so a figure cannot drift from its source. Placements and the ranking are judgement, tagged so. The four dated model releases come from
docs/model_change_sources.md (abstract pages read directly). Standard library only."""
from html import escape

from arch import blob, tag
from editorial import findings, tg
from firstchip import table
from mdlite import read

INV = "results/investigation"
F25 = f"{INV}/inv25_reference_bottlenecks.md"
F55 = f"{INV}/inv55_attention_types.md"
F52 = f"{INV}/inv52_sram_fp8.md"
F04 = f"{INV}/inv04_gpu_energy_l4.md"
F16 = f"{INV}/inv16_model_churn.md"
F12 = f"{INV}/inv12_who_schedules.md"
F22 = f"{INV}/inv22c_lookup_real_text.md"
DOC = "docs/investigation.md"
SRCM = "docs/model_change_sources.md"
FEAT = "results/agent_features_2026-12-02.md"

# phrase -> file: each must occur in its file, or the build fails
NEEDS = {
    F25: ["bandwidth-bound first in 9 of 12 cells", "at most 19% of a PCIe Gen5 x16 link", "5 of 16 cells", "at most 2.2% of device time", "a median 114 s between a person's turns",
          "3% to 48% of a capacity-loaded task"],
    F55: ["0.37x to 0.71x of grouped-query", "moves the first limit from memory to compute", "decode arithmetic 4.25x", "Capacity-first stays the cheapest design, or level"],
    F52: ["1.45x in 70B coding at 2% tool share", "three seeds, 1.38x to 1.52x", "462 tokens a second against 124", "3.7 times faster", "11.3x and 8.07x", "2.76x and 2.68x"],
    F04: ["Between 45% and 73% of the energy of a task was idle power"],
    F16: ["unresolved", "256 routed experts", "0.190x"],
    F12: ["An on-chip decision of 200 cycles adds under 0.005%"],
    F22: ["the mean acceptance length on drafting steps is 2.79"],
    DOC: ["about 1% to 4% at most", "5% to 12% on the SRAM ASIC", "GEMM datapaths, norms and activations, KV movement, prefix hashing, token masking and power gating are safe to harden"],
    FEAT: ["| LUT | 28,539 (45.0%) | 29,352 (46.3%) | +813 |"],
}


def need():
    for path, phrases in NEEDS.items():
        text = " ".join(read(path).split())
        for p in phrases:
            assert " ".join(p.split()) in text, f"hwsw.py: {p!r} is not in {path}; the page text needs rewording"
    assert round(813 / 28539 * 100, 1) == 2.8


COLS = [
    ("Harden in silicon", "c1", [("KV copy and park/resume engine", "R4"), ("Low-precision multiply array", "R4"), ("Power states that hold weights and KV", "R1"),
                                 ("Paged KV addressing", "judg"), ("Vocabulary mask", "R4")]),
    ("Keep programmable on the core", "c2", [("Attention variant", "R4"), ("Expert routing and placement", "judg"), ("KV format and layout", "judg"),
                                              ("Number formats (a parameter of the array)", "judg"), ("Norms, activations, positions", "judg")]),
    ("Leave to host software", "c3", [("Keep, park or drop policy", "R4"), ("Scheduling and batch formation", "R4"), ("Prefix index and hashing", "judg"),
                                      ("Speculation scheme", "R4"), ("Grammar automata", "judg")]),
]


def figure_map():
    """Hero: where each part of the inference path goes, each with the evidence its placement leans on. Drawn as HTML so it stacks on a phone."""
    body = ""
    for title, cls, items in COLS:
        lis = "".join(f'<li><span>{escape(n)}</span>{tg(r)}</li>' for n, r in items)
        body += f'<div class="pcol {cls}"><p class="ph">{escape(title)}</p><ul>{lis}</ul></div>'
    return ('<figure class="fig place3 hwmap"><figcaption><b>Parts that move bytes, hold state or multiply stay stable; parts that define the model change every few months</b></figcaption>'
            f'<div class="pcols">{body}</div>'
            '<p class="src">Each tag shows what the part\'s value rests on: a simulation (R4), a measurement on a real GPU (R1) or judgement. '
            'Where a part sits is a judgement from the simulations and from how fast it changed since 2024. No hardened block was measured.</p></figure>')


RELEASES = [
    ("January 2024", "https://arxiv.org/abs/2401.04088", "Mixtral of Experts", "8 experts in each layer, two selected for each token.", "A dense-only feed-forward path; routing and weight residency."),
    ("May 2024", "https://arxiv.org/abs/2405.04434", "DeepSeek-V2", "Latent attention that cuts the KV cache by 93.3% against the authors' 67B model.", "The attention path, the KV format and KV sizing."),
    ("December 2024", "https://arxiv.org/abs/2412.19437", "DeepSeek-V3", "671B parameters, 37B used for each token, latent attention and an expert design.", "The router, the expert count and the attention form."),
    ("March 2025", "https://arxiv.org/abs/2503.19786", "Gemma 3", "More local than global attention layers with a short local span, to cut KV-cache memory.", "A uniform attention span and the KV per layer."),
]


def releases_list():
    lis = "".join(f'<li><b>{d}.</b> <a href="{u}">{escape(n)}</a>: {escape(w)} Breaks: {escape(b)}</li>' for d, u, n, w, b in RELEASES)
    return f'<ul>{lis}</ul><p class="src">Abstract pages read directly; dates, titles and quotes are in {blob(SRCM)}.</p>'


HARDEN = [
    ("KV copy and park/resume engine", "Bytes still move between memory tiers whatever the model; only the descriptors change.",
     "The host link was at most 19% busy, yet serial swaps stalled a task by more than 5% in 5 of 16 cases. The fault is serial copying, which an overlapped copy removes.",
     "A fixed KV layout breaks on the next format. Carry layout, stride and layer order in descriptors, not in wires."),
    ("Low-precision multiply array", "Multiply-accumulate is mathematics, and every path uses it.",
     "Decode waits for memory bandwidth first in 9 of 12 cases, but with a smaller KV cache compute is first, so array throughput still matters.",
     "A number format outside the array's set forces a respin or a slow fallback; accumulators that are too narrow can fail silently on long contexts."),
    ("Power states that hold weights and parked KV", "Hold and resume do not depend on the model.",
     "Idle power was 45% to 73% of a task's energy on a measured GPU. In the simulation, gating through tool waits saved about 1% of energy per task on GPU systems and 5% to 12% on the SRAM design.",
     "The saving depends on the hardware design and on utilisation; retention bugs."),
    ("Paged KV addressing", "Every policy that keeps, parks or shares a session needs non-contiguous KV.",
     "Not measured by the lab: judgement.", "The block size or index scheme changes. Keep sizes in registers."),
    ("Vocabulary mask in the sampling path", "A mask over the output scores stays valid whatever the model.",
     "1% to 4% of energy per task at most, resting on an assumed parse-failure rate. In the test engine the mask and prompt mode added 813 LUTs to 28,539 (2.8%) and still met 50 MHz.",
     "Small gain; grammar engines change, but they sit on the host."),
]
KEEP = [
    ("Attention variant", "At least five forms in three years (see the releases below). Bytes and arithmetic move in opposite directions: latent attention cuts the KV cache to 0.281x of grouped-query and raises decode attention arithmetic 4.25x.",
     "Hardwiring one makes the chip a one-model part."),
    ("Expert routing and placement", "Expert counts went from 8 to 256 routed. No simulation here completed a model of that shape.", "Top-k or load balancing changes; placement is also a systems problem."),
    ("KV format and layout", "KV per token across released shapes runs from 1.0x down to 0.19x of dense attention, and the layouts differ.", "Layout keeps changing; size keeps falling."),
    ("Number formats", "16-bit, 8-bit and 4-bit floating-point formats and block-scaled forms are all in use, and the set keeps changing.", "The array survives; the set of formats does not."),
    ("Norms, activations and positional encoding", "Variants differ by constants or a small table; positions moved from learned to rotary to decoupled forms.",
     "Cheap on a vector unit, awkward to hardwire."),
    ("Speculation scheme", "Prompt lookup gets 2.79 guessed tokens right per attempt on real agent text; each new scheme replaced the last within about a year.", "Low, if left to software."),
]
AMEND = [
    "The multiply array is stable, but number formats are not, so the formats stay parameters.",
    "The KV copy engine is safe only if it does not assume a KV layout.",
    "Prefix hashing is stable but gains almost nothing in hardware, because the lookup is not the slow part.",
    "Token masking is stable but small, so it ranks fifth, not first.",
    "Norms and activations are stable, but a vector unit with a few fixed micro-operations does as well as a hardwired block.",
]


def body():
    need()
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/questions">Questions</a> · hardware or software</p>'
            '<h1>Harden data movement, memory and arithmetic; keep what defines the model programmable</h1>'
            '<p class="lead">What should a first agentic-inference chip harden in silicon, and what must stay programmable?</p>'
            '<nav class="lnav" aria-label="Other pages"><a href="/before-tape-out">Before tape-out →</a><a href="/questions#q-rq18">The question on the questions page →</a></nav></div></section>')
    rows = findings([
        ("In 9 of 12 simulated cases decode waits for memory bandwidth first, so fixed blocks belong at the memory system.", "9 of 12 cases", ("R4",)),
        ("Serial KV swaps stalled a task by over 5% in 5 of 16 cases while the host link was at most 19% busy. An overlapped copy engine removes the stall.", "5 of 16 cases", ("R4", "judg")),
        ("Idle power was 45% to 73% of a task's energy on a measured GPU: power states that hold weights and KV address it.", "45% to 73%", ("R1",)),
        ("With latent, windowed or hybrid attention, a 70B coding agent with short tool waits costs 0.37x to 0.71x of the hardware cost per task with grouped-query attention, on the same chips, and compute becomes the first limit.", "0.37x to 0.71x", ("R4",)),
        ("The vocabulary mask is stable but small: 1% to 4% of energy per task at most, on an assumed parse-failure rate.", "1% to 4%", ("R4",)),
        ("Keeping weights in on-chip SRAM across many chips costs 1.45x the hardware cost per task of capacity-first (HBM) for a 70B coding agent with short tool waits, but serves one user alone 3.7x faster.", "1.45x cost, 3.7x speed", ("R4",)),
    ])
    answer = ('<p class="answer"><b>Answer.</b> Harden five blocks that move bytes, hold state or multiply: a KV copy engine, a low-precision multiply array with number formats kept as parameters, '
              'power states, paged KV addressing and a vocabulary mask. Keep attention, expert routing, KV layout, speculation and every policy programmable. '
              'The lab\'s written expectation held, with five amendments. This is a judgement from simulation, not a measurement of any hardened block.</p>')
    first = ('<section class="keyfind" id="key-findings"><div class="wrap">' + figure_map() + rows +
             '<p class="src">A case is one model on one chip or GPU system with one workload.</p></div></section>')
    d_risk = ('<details class="drawer" id="risks"><summary>The risks of a fully hardware datapath</summary>'
              '<p><b>What it gains.</b> Taking out instruction fetch, scheduling and memory round trips for one model gives the largest per-token gain of any option. <span class="mtag rn">judgement</span></p>'
              '<p><b>What it loses.</b></p><ul>'
              '<li><b>One model for each mask set.</b> Four model families in about fifteen months changed the attention form, the expert count or the KV size (the list under "What to keep programmable"). A design fixed to any one would have had to change with the next. <span class="mtag rn">judgement</span></li>'
              f'<li><b>The memory bill stays.</b> A fixed model still needs memory for its weights and KV cache. At 8-bit weights, weights in on-chip SRAM across many chips cost 1.45x capacity-first (HBM) per task for a 70B coding agent with short tool waits (1.38x to 1.52x over three seeds), 11.3x in reasoning with long answers, and 2.76x for an 8B model, '
              f'and serve one user alone 3.7x faster (462 against 124 tokens a second). {tag("R4")} ({blob(F52)})</li>'
              f'<li><b>Attention changes do not rescue it.</b> With latent, windowed and hybrid attention, capacity-first stays the cheapest design or level with the many-chip design in every case run. {tag("R4")} ({blob(F55)})</li>'
              '<li><b>A narrow buyer.</b> A model in silicon suits a buyer who runs one model at very large volume for years; agent buyers change models. <span class="mtag rn">judgement</span></li></ul>'
              '<p>The lesson that holds: the closer a block is to arithmetic and data movement, the more hardening pays. Every hardened block also needs its own verification plan; <a href="/before-tape-out">Before tape-out</a> lists what each needs.</p></details>')
    d_harden = ('<details class="drawer" id="harden"><summary>What to harden, and why</summary>'
                + table(["Block", "Why it is stable", "What the lab found", "Risk if wrong"], HARDEN, "Five blocks to harden") +
                '<p class="src"><span class="mtag rn">judgement</span> Ranked by value, stability and the cost of verification together. Prefix hashing, norms and activations are stable but not on the list: '
                'hashing gains almost nothing in hardware because the lookup is not the slow part, and a vector unit does the others as well.</p></details>')
    d_keep = ('<details class="drawer" id="keep"><summary>What to keep programmable, and why</summary>'
              + table(["Part", "What changed since 2023", "Risk of hardwiring it"], KEEP, "Parts to keep programmable") +
              '<p class="src">The counts of forms and formats are judgement from the releases below; the KV and arithmetic figures are simulated or computed in the attention-type study.</p>'
              '<p><b>Four releases in about fifteen months.</b></p>' + releases_list() +
              '<p><b>Policies belong to software.</b> Keep, park or drop rules, prefix routing and scheduling were each replaced within about a year in the published work the lab read. '
              'A host scheduler that works one step ahead exposes at most 2.2% of device time, and an on-chip decision of 200 cycles adds under 0.005% of busy time; neither needs a fixed block. '
              f'{tag("R4")}</p></details>')
    d_exp = ('<details class="drawer" id="expectation"><summary>Whether the written expectation held</summary>'
             '<p><b>Held, with five amendments.</b> The expectation, written before the analysis, was that GEMM datapaths, norms and activations, KV movement, prefix hashing, token masking and power gating are safe to harden, '
             'and that attention variants, routing, KV formats, positional encodings and speculative schemes must stay programmable. '
             'It would be contradicted if a model shape from the last year broke a hardened block. The attention types the lab tested (latent attention, sliding windows and hybrids with constant-state layers, from released configurations) would break only a block that was never on the list, a hardwired attention datapath. That is a judgement, so the expectation was not contradicted.</p>'
             '<ol>' + "".join(f"<li>{escape(a)}</li>" for a in AMEND) + '</ol>'
             '<p>One caution from the attention-type runs: a smaller KV cache moves the first limit from memory to compute, so the array should not be sized for bandwidth-bound decode alone. '
             '<span class="mtag r4">R4 system sim</span></p></details>')
    d_ev = ('<details class="drawer" id="evidence"><summary>Evidence and sources</summary><ul>'
            f'<li>First limits, host link and scheduling: {blob(F25)} (decode bandwidth-bound first in 9 of 12 cases; host link at most 19% busy; swaps over 5% of task time in 5 of 16 cases; scheduling at most 2.2% of device time).</li>'
            f'<li>Other attention types: {blob(F55)} (cost per task 0.37x to 0.71x of grouped-query in 70B coding; first limit moves to compute).</li>'
            f'<li>Many chips against capacity-first at 8-bit weights: {blob(F52)}.</li>'
            f'<li>Idle power on a measured GPU: {blob(F04)}.</li>'
            f'<li>On-chip against host scheduling: {blob(F12)}.</li>'
            f'<li>Speculation on real agent text: {blob(F22)}.</li>'
            f'<li>Mask, power gating and the screening reading: {blob(DOC)}; mask area: {blob(FEAT)}.</li>'
            f'<li>Model releases: {blob(SRCM)}.</li></ul>'
            '<p class="src">Success in every simulated figure means 90% of model calls inside the latency targets (first token 2 s, 30 ms a token).</p></details>')
    d_lim = ('<details class="drawer" id="limits"><summary>Limits</summary><ul>'
             '<li>No hardened block was measured at product scale. The lab\'s test engine has two layers, runs on an FPGA at 50 MHz, and is far smaller than a product.</li>'
             '<li>The simulated figures come from a system simulator, not a chip. The first-limit counts are one seed; the attention-type runs use three seeds for the 70B coding case and one for the others.</li>'
             '<li>The attention-type runs price KV size and attention arithmetic only; such models need training to keep their quality. No simulation here completed a mixture-of-experts model with 256 routed experts.</li>'
             '<li>The idle-power share was measured on one small GPU in one repeat, with no request in flight and tool waits capped at 5 s.</li>'
             '<li>The placements, the ranking and the change map are judgement. Tool waits (3% to 48% of a capacity-loaded task) and a median 114 s between a person\'s turns set a ceiling that no chip removes.</li></ul></details>')
    nextq = ('<nav class="nextq" aria-label="Next question"><span>Next question</span>'
             '<a href="/before-tape-out">What should be verified and settled before tape-out? →</a></nav>')
    return hero.replace('<p class="lead">', '<p class="lead qline"><b>Question.</b> ', 1).replace("programmable?</p>", "programmable?</p>" + answer, 1) + first + d_risk + d_harden + d_keep + d_exp + d_ev + d_lim + nextq


def entry():
    return ("Hardware or software: what a first agentic-inference chip should harden: Inference Architecture Lab",
            "Which parts of the inference path to fix in silicon and which to keep programmable, with the lab's simulated evidence, the model changes since 2024 and whether the written expectation held.",
            body(), False)
