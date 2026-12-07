"""The /before-tape-out page: what to fix in silicon, what to leave programmable, how each fixed block is verified, and what to settle
before tape-out. General engineering practice for a new inference chip. Lab figures are read from lab documents; the dated model changes
come from docs/model_change_sources.md (abstract pages read directly); the rest is judgement, labelled so. Standard library only."""
from html import escape

from arch import blob, tag
from charts import wrap

SRCM = "docs/model_change_sources.md"
DEF = "docs/defect_log.md"
PPA = "results/engine_ppa_2026-12-02.md"
BLOCKS = [
    ("KV copy and park/resume engine", "Large, layer-ordered, descriptor-driven copies between memory tiers while compute continues.", "Bytes still move between tiers whatever the model; only the descriptors change. Serial copies are what stall tasks, and a copy engine removes them.", "A fixed KV layout breaks on the next KV format: carry layout, stride and layer order in descriptors, not in wires."),
    ("Low-precision multiply-accumulate array", "INT8 and FP8 native, accumulators wide enough, number formats kept as parameters.", "On every path, and multiply-accumulate is mathematics. The set of formats changes; the array does not.", "A format outside the array's set forces a respin or a slow fallback; a narrow accumulator fails silently on long contexts."),
    ("Power-state controller", "Hold weights and parked KV, fast staged wake and release.", "Independent of the model; idle power is a large share of a task's energy on a measured GPU.", "State-retention bugs; savings smaller than hoped at high load."),
    ("Paged KV address generation", "Block-table walk and multi-token reads over non-contiguous KV.", "Every keep, park or share policy needs non-contiguous KV.", "Block size or index scheme changes: keep sizes in registers."),
    ("Vocabulary mask in the sampling path", "A vocabulary-wide bit mask applied before sampling, so masked rows of the output head can be skipped.", "A mask over the logits stays valid whatever the model.", "Small: 1% to 4% of energy per task at system level, resting on an assumed parse-failure rate. Last on the list."),
]
CHURN = [
    ("Multiply-accumulate array and accumulators", "Low", "Low", "Mathematics; only width and sign handling vary."),
    ("Number formats", "High", "High", "The array survives; the set of formats does not."),
    ("Norms and activations", "Medium", "Medium", "Variants differ by constants and a mean subtraction; a parameterised unit absorbs them."),
    ("Attention variant", "Very high", "High", "Several forms in three years, with no sign of settling."),
    ("Expert routing and placement", "High", "High", "Expert counts and shared experts changed; placement is also a systems problem."),
    ("KV format and layout", "High", "Medium to high", "Size keeps falling and layout keeps changing."),
    ("KV movement", "Low", "Low", "Bytes still move between tiers; only descriptors vary."),
    ("Prefix hashing and index", "Low", "Low to medium", "Content-hashed blocks are standard; hardening gains almost nothing, because the lookup is not the bottleneck."),
    ("Speculation scheme", "High", "High", "A new scheme has appeared about every year."),
    ("Scheduling and keep, park or drop policy", "Very high", "Very high", "Several systems have succeeded one another within about a year."),
    ("Power states", "Low", "Low", "Hold-and-resume is independent of the model."),
]
VERIFY = [
    ("KV copy and park/resume", "A parked session continues bit-exactly against an uninterrupted run; ordering and atomicity under concurrent compute; a proof that no read precedes its write and no address leaves its region; random descriptor shapes, including layouts not yet seen."),
    ("Multiply-accumulate array", "A bit-exact reference model for every format; saturation and range cases chosen by analysis; a long-context accumulation test; an accuracy gate against the floating-point model on held-out data."),
    ("Power-state controller", "Weights and KV intact across every state transition; a bound on wake latency; switching-activity power on the routed design; a check that gating does not shift timing."),
    ("Paged address generation", "Formal bounds on every address; random block tables; equivalence with a software reference on non-contiguous layouts."),
    ("Vocabulary mask", "Random masks, empty and allow-all masks, seed and reset mixes, equality with the reference model."),
]
CHECK = [
    ("Power", "Sustained, excursion and absolute current stated; layered throttling; staged wake and release set by the power manager.", "/power"),
    ("Thermal", "A floor-plan thermal model early; sensors across the hot blocks; a throttle policy designed in; heat-sink class chosen before the package is frozen. The lab's heat flux at the board limit is 94 to 98 W/cm2 for the LPDDR-class designs against 50 to 90 for shipped accelerators.", "/questions"),
    ("Memory interface", "Proven PHY (the circuit that talks to the DRAM) with its reference layout; package and board sign-off before tape-out; a test board for the channel; a budget of board layers (16 to 23 layers outside a card).", "/questions"),
    ("Package and supply", "Package option and supplier locked early; a fallback if a memory or interposer slot is uncertain.", "/hardware"),
    ("Bring-up", "Board, firmware and debug access ready before silicon; on-chip monitors; a test plan with expected values from the reference model.", ""),
    ("Prototype", "The datapath, runtime and power-state firmware on an FPGA or in emulation, so the real workload runs before silicon.", ""),
    ("Verification and validation", "Specification first; a reference model; constrained-random benches and coverage; formal proofs on control and protocol blocks; checks validated against agent workloads, not chat.", "/instrument"),
    ("Respin insurance", "Spare cells and metal-only fixes; block sizes, formats and thresholds in registers; policies in firmware.", ""),
]


def figure_placement():
    cols = [("Fix in silicon", ["KV copy and park/resume", "Paged KV addresses", "Low-precision MAC array", "Power states", "Vocabulary mask"], "bar c1"),
            ("Programmable core", ["Attention variant", "Expert routing", "Norms, activations", "Positional encoding", "KV layout"], "bar c2"),
            ("Software", ["Keep, park, drop policy", "Prefix index, routing", "Session scheduling", "Speculation drafts", "Grammar automata"], "bar c3")]
    W, cw, top = 600, 188, 8
    s = [f'<svg class="chart" viewBox="0 0 {W} 200" role="img" aria-label="Three columns: what to fix in silicon, what to keep on a programmable core, what to leave to software">']
    for i, (t, items, cls) in enumerate(cols):
        x = 8 + i * (cw + 8)
        s.append(f'<text x="{x + cw / 2}" y="{top + 14}" text-anchor="middle" class="lab"><tspan font-weight="bold">{escape(t)}</tspan></text>')
        for j, it in enumerate(items):
            y = top + 24 + j * 32
            s.append(f'<rect x="{x}" y="{y}" width="{cw}" height="26" rx="3" class="{cls}"/><text x="{x + 8}" y="{y + 17}" class="lab">{escape(it)}</text>')
    s.append("</svg>")
    return ('<figure class="fig"><figcaption><b>Fix data movement, memory structure, low-precision arithmetic and power states; keep what defines the model programmable</b></figcaption>'
            + wrap("".join(s), "What to fix in silicon, keep programmable or leave to software")
            + '<p class="src"><span class="mtag rn">judgement</span> The split follows how fast each part has changed since 2024 (the table of changes below) and what the lab\'s results say each part is worth. Not a measurement.</p></figure>')


def figure_timeline():
    ev = [("Jan 2024", "8 experts, 2 used a token", 0), ("May 2024", "KV cache cut by 93.3%", 1), ("Dec 2024", "latent attention with a larger expert pool", 2), ("Mar 2025", "more local attention layers, a shorter local span", 3)]
    s = ['<svg class="chart" viewBox="0 0 600 150" role="img" aria-label="Four model releases between January 2024 and March 2025 that changed attention, expert count or KV size">',
         '<line x1="30" x2="570" y1="60" y2="60" class="tgt"/>']
    for lab, txt, i in ev:
        x = 60 + i * 160
        s.append(f'<circle cx="{x}" cy="60" r="6" class="bar c1"/><text x="{x}" y="40" text-anchor="middle" class="lab">{lab}</text>')
        words = txt.split()
        half = len(words) // 2 + 1
        s.append(f'<text x="{x}" y="86" text-anchor="middle" class="lab">{escape(" ".join(words[:half]))}</text><text x="{x}" y="104" text-anchor="middle" class="lab">{escape(" ".join(words[half:]))}</text>')
    s.append("</svg>")
    return ('<figure class="fig"><figcaption><b>Four model releases in about fifteen months changed what attention and the KV cache look like</b></figcaption>'
            + wrap("".join(s), "Dated model releases") + f'<p class="src">Abstract pages read directly, with dates, titles and quotes in {blob(SRCM)}.</p></figure>')


def table(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    tr = "".join("<tr>" + f'<th scope="row">{escape(r[0])}</th>' + "".join(f"<td>{escape(x)}</td>" for x in r[1:]) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def body():
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/hardware">Hardware</a> · before tape-out</p>'
            '<h1>Before tape-out: what to fix in silicon and what to settle early</h1>'
            '<p class="lead">Which parts of an inference chip are stable enough to harden, and which questions are cheaper to settle before the masks are made.</p>'
            '<nav class="lnav" aria-label="Other pages"><a href="/power">Power delivery →</a><a href="/proposals">Proposals →</a></nav></div></section>')
    rows = []
    sec = (
        '<section id="split" data-name="the split"><div class="wrap"><h2>Fix what has stopped changing; keep the rest programmable</h2>'
        + figure_placement() +
        '<p>Four amendments came out of testing that split against the lab\'s results. Number formats must stay parameters of the array. A copy engine is safe only if it is layout-agnostic. Prefix hashing is stable but gains almost nothing in hardware. The token mask is stable but small.</p></div></section>'
        '<section id="blocks" data-name="the five blocks"><div class="wrap"><h2>The five blocks most worth fixing, in order</h2>'
        '<details class="drawer"><summary>Each block: what it is, why it is stable, what could go wrong</summary>'
        + table(["Block", "What it is", "Why it is stable", "Risk if wrong"], BLOCKS, "Five blocks") +
        '<p class="src"><span class="mtag rn">judgement</span> Ranked by value, stability and verification cost together. The lab measured no production-scale hardened block: its test engine is small, on an FPGA at 50 MHz, so scaling is untested.</p></details></div></section>'
        '<section id="churn" data-name="what changes"><div class="wrap"><h2>What has changed since 2024, and what is likely to</h2>'
        + figure_timeline() +
        '<details class="drawer"><summary>The four releases, with the abstract wording</summary>'
        '<ul><li><b>January 2024.</b> <a href="https://arxiv.org/abs/2401.04088">Mixtral of Experts</a>: 8 experts in each layer, two selected for each token.</li>'
        '<li><b>May 2024.</b> <a href="https://arxiv.org/abs/2405.04434">DeepSeek-V2</a>: a latent-attention model that reduces the KV cache by 93.3% against the authors\' 67B model.</li>'
        '<li><b>December 2024.</b> <a href="https://arxiv.org/abs/2412.19437">DeepSeek-V3</a>: 671B total parameters with 37B activated for each token, with latent attention and an expert design.</li>'
        '<li><b>March 2025.</b> <a href="https://arxiv.org/abs/2503.19786">Gemma 3</a>: a higher ratio of local to global attention layers with a short local span, to reduce KV-cache memory.</li></ul>'
        '<p>A design that fixed any one of these in silicon would have had to change with the next.</p></details>'
        '<details class="drawer"><summary>The churn map by component</summary>'
        + table(["Component", "Changed 2023 to 2026", "Likely to change over a chip\'s life", "Why"], CHURN, "Churn map") +
        '<p class="src"><span class="mtag rn">judgement</span> The middle column is observed in the sources named above and in the lab\'s model-shape test (INV-16); the third column is judgement. Components that touch arithmetic, bytes in motion or power barely move; components that define what the model computes move every few months.</p></details>'
        '<p>One check on the memory argument: INV-16 swapped the KV shape under the capacity-first chip (dense, sliding hybrid, latent attention, mixture of experts with grouped-query attention) and found capacity-first cheapest in every one of the 9 cells of each shape. A capacity-first memory system with a layout-agnostic mover is therefore robust to the attention changes in the table. '
        'The 256-expert latent-attention shape did not finish in the lab\'s runs, which is a limit of the study. ' + tag("R4") + '</p></div></section>'
        '<section id="hardwired" data-name="a model in silicon"><div class="wrap"><h2>Why not a model in silicon</h2>'
        '<p>Removing instruction fetch, scheduling and memory round trips for a single model gives the largest per-token gain of any option. It loses one model per mask set, and a fixed model still needs KV capacity, which the lab finds dominates the cost of agent work. '
        'It suits a buyer who runs one model at very large volume for years. Agent buyers switch models, and the model list changed in every year since 2023. The lesson that holds is that the closer a block is to arithmetic and data movement, the more hardening pays. <span class="mtag rn">judgement</span></p></div></section>'
        '<section id="verify" data-name="verification"><div class="wrap"><h2>Each fixed block needs its own verification plan</h2>'
        '<details class="drawer"><summary>What each block needs, and what the lab\'s own test engine found</summary>'
        + table(["Block", "Verification it needs"], VERIFY, "Verification per block") +
        f'<p>The test engine\'s evidence is small but specific. A bit-exact reference model found 12 defects in inherited RTL; arithmetic range and truncation faults alone held agreement with the floating-point model at 59.9%, and fixing them gave 93.2% ({blob(DEF)}). '
        f'A LayerNorm block that was bit-exact on 10,000 vectors still missed 50 MHz once the clock buffer was modelled: worst negative slack of -0.125 ns with a clock skew of about 2 ns, and the repair was a change to the block\'s specification, so that it uses clock enables only ({blob(PPA)}). '
        'The mask and prefill mode were checked against the reference model with random tight masks, empty and allow-all masks mixed with resets. '
        'Every block also needs a written verification plan approved before the RTL, mutation testing, regressions in continuous integration and a golden-vector harness on a board. Validation, which is checking that the right thing was specified, is separate: it needs the buyer\'s workload, and the share of time spent in tool waits moves with the usage mix. <span class="mtag r2">R2 RTL simulation</span></p></details></div></section>'
        '<section id="checklist" data-name="the checklist"><div class="wrap"><h2>Questions that are cheaper to settle before tape-out</h2>'
        '<details class="drawer"><summary>A checklist for a new inference chip: power, thermal, memory, package, bring-up, prototype, verification, respin insurance</summary>'
        + table(["Area", "What to settle before tape-out", "More"], [(a, b, ("see " + c) if c else "") for a, b, c in CHECK], "Checklist") +
        '<p>One shared library of representative workloads (prefill bursts, decode lulls, tool-wait idle, and bounding power-virus cases) should drive the power, thermal, board and package requirements together, in one requirements document that architecture, silicon, power, thermal, board and software review together. '
        'The same workload set should drive the package choice: current and ball count, thermal path, and where memory sits.</p>'
        '<p>An FPGA prototype can rehearse the logic and firmware of five slices: the datapath, the runtime and firmware, scheduler policies, KV park and resume, and power-state sequencing, including stuck-sensor and late-alert cases. It cannot show silicon clock, area, power or electrical behaviour such as droop and regulator response, which need the board and the delivery-network model. '
        'Bring-up readiness means the board, firmware and debug access are done before silicon returns, with on-chip monitors and a test plan whose expected values come from the reference model.</p>'
        '<p class="src"><span class="mtag rn">judgement</span> General practice. The figures quoted are the lab\'s first estimates, not measurements.</p></details>'
        '<details class="drawer"><summary>What can delay a new inference chip</summary>'
        '<ul><li>Memory supply and price: HBM is largely contracted ahead and LPDDR5X has risen sharply (see <a href="/hardware">the DRAM outlook</a>).</li>'
        '<li>Access to a leading-edge process, and mask and shuttle cost that exceeds the budget.</li>'
        '<li>Advanced-packaging capacity.</li>'
        '<li>Model change: sparse attention, KV compression, expert counts.</li>'
        '<li>The software stack: serving-engine integration, kernels and quantisation formats, which is the harder half of the work.</li></ul>'
        '<p class="src"><span class="mtag rn">judgement</span> A list, not a ranking: no likelihoods are given.</p></details></div></section>'
    )
    return hero + sec


def entry():
    return ("Before tape-out: what to fix in silicon and what to settle early: Inference Architecture Lab",
            "Which parts of an inference chip are stable enough to harden, the model changes since 2024, how each fixed block is verified, and a checklist of questions to settle before tape-out.",
            body(), False)
