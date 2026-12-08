"""Questions for building a new agentic system (site-13c): the /questions page, the INV-24 exception to "capacity-first is
cheaper" (used wherever that claim is made), the INV-25 bottleneck section of /hardware and the INV-23 and INV-24 additions to
the workload section of /what-pays.

Every figure is read from the lab's result files by this module (and registered through `arch.calc`), or is text that must
occur word for word in the file it names (`quote()` and `must()` fail the build if it does not). The research questions and
their expectations as written are read from docs/investigation.md, never retyped.

  exception_html(), exception_short()   the INV-24 exception, as a finding and as one sentence
  questions_entry()                     the /questions page as build.py's `bodies` expects it
  bottlenecks_html()                    the three sections added to /hardware
  timed_trait(), timed_drawers()        the INV-23 and INV-24 additions to /what-pays
"""
import re
from html import escape

from arch import J, blob, calc, tag
from mdlite import read
import refs
import repriced

INV = "results/investigation"
J24 = f"{INV}/inv24_usage_mix.json"
MD24 = f"{INV}/inv24_usage_mix.md"
MD23 = f"{INV}/inv23_timed_public_traces.md"
MD22C = f"{INV}/inv22c_lookup_real_text.md"
J25 = f"{INV}/inv25_reference_bottlenecks.json"
MD25 = f"{INV}/inv25_reference_bottlenecks.md"
MD26 = f"{INV}/inv26_memory_without_hbm.md"
MD27 = f"{INV}/inv27_physical_feasibility.md"
MD27B = f"{INV}/inv27b_routing_and_power.md"
MDDRAM = f"{INV}/inv33_dram_supply_outlook.md"
MDHOST = f"{INV}/inv37_host_cpu.md"
MD32 = f"{INV}/inv32_load_release.md"
J32 = f"{INV}/inv32_load_release.json"
MDRS = f"{INV}/inv42_memory_rail_rack_swings.md"
JD29 = f"{INV}/inv29_die_cost.json"
MD29D = f"{INV}/inv29_die_cost.md"
J28 = f"{INV}/inv28_agentic_scenario.json"
MD28 = f"{INV}/inv28_agentic_scenario.md"
JT = '<span class="jt">judgement</span>'
J26 = f"{INV}/inv26_memory_without_hbm.json"
J35 = f"{INV}/inv35_nohbm_repriced.json"
MD35 = f"{INV}/inv35_nohbm_repriced.md"
PLAN26 = f"{INV}/inv26_gb10_run_plan.md"
PRED26 = f"{INV}/inv26_gb10_prediction_2026-12-05.json"
DOC = "docs/investigation.md"
EXPLORER = "https://hw-system-design-explorer.vercel.app"


def quote(path, text):
    """A sentence printed word for word: the build fails if it is not in the file it names; its numbers are registered."""
    if text not in read(path):
        raise SystemExit(f"entrant.py: {text!r} is not in {path}")
    return calc(text, path) if re.search(r"\d", text) else text


def must(blob_text, *needles):
    for n_ in needles:
        if n_ not in blob_text:
            raise SystemExit(f"entrant.py: {n_!r} is not in the results text it is drawn from")


def fx(v, nd=1, path=J24):
    return calc(f"{v:.{nd}f}x", "ratio of two costs, " + path)


def exc_mid():
    """INV-40: speed-first over capacity-first on short interactive 70B turns (10 s first call) at INV-33's 2026 middle memory prices."""
    R = J(f"{INV}/inv40_inv20_repriced.json")["inv24"]
    row = [x for x in R if x["size"] == "70b" and x["preset"] == "agent-timed-public-interactive-first10"]
    assert len(row) == 1 and row[0]["at"]["2026|middle"]["ratio"] < 1, "INV-40: the interactive exception no longer holds at 2026 middle prices; the text needs rewording"
    return fx(row[0]["at"]["2026|middle"]["ratio"], 1, f"{INV}/inv40_inv20_repriced.json")


def pc(v, nd=0, path=J24):
    return calc(f"{v * 100:.{nd}f}%", "from " + path)


def nm(v, nd=0, path=J24):
    return calc(f"{v:,.{nd}f}", "from " + path)


def usd(v, nd=4, path=J24):
    return calc(f"${v:.{nd}f}", "cost per successful task, " + path)


def dol(v, path=J24):
    return calc(f"${v:,.2f}", "break-even value of time in dollars an hour, " + path)


# ======================================================================================================================
# INV-24: the exception to "capacity-first is cheaper"
# ======================================================================================================================
def d24():
    return J(J24)


def facts24():
    d = d24()
    cvs = d["capacity_vs_speed"]["70b"]
    f10 = cvs["agent-timed-public-interactive-first10"]
    two = cvs["agent-timed-public-interactive"]
    assert two["no_pair"] and f10["cost_ratio"] < 1, "INV-24: the interactive exception no longer holds; the text needs rewording"
    st = [s for s in d["steady_checks"] if s["preset"] == "agent-timed-public-interactive-first10"]
    steady = sorted(s["ratio_steady"] for s in st)
    mx = d["mixes"]
    ratios = {k: mx[k]["pair"]["ratio"] for k in ("mix-int80", "mix-today", "mix-unatt80")}
    assert ratios["mix-int80"] > ratios["mix-unatt80"], "INV-24: the lead no longer narrows with unattended share"
    return dict(f10=f10, two=two, steady=steady, mx=mx, ratios=ratios, eight=d["capacity_vs_speed"]["8b"]["agent-timed-public-interactive-first10"])


def exception_html():
    """The finding added beside INV-20's cost headline: where a person waits for a large model, speed-first is cheaper."""
    f = facts24()
    f10, two, mx = f["f10"], f["two"], f["mx"]
    kv = [mx[k]["capacity"]["kv_waiting_gb_per_100_sessions"] for k in ("mix-int80", "mix-today", "mix-unatt80")]
    return (f'<div class="finding"><h3>Capacity wins on cost, except where a person waits for a large model.</h3>'
            f'<p>On short interactive turns of a 70B model the capacity-first design cannot meet a 2 s first token at any load tried. With 10 s allowed for a session\'s first call (an assumption), '
            f'it holds about {nm(f10["in_flight_capacity"])} sessions and the speed-first design is cheaper: {fx(f10["cost_ratio"])} the cost per successful task ({usd(f10["usd_speed"])} against {usd(f10["usd_capacity"])}). '
            f'At steady arrivals the ratio is {fx(f["steady"][0])} to {fx(f["steady"][1])}. At 8B capacity-first still wins, by {fx(f["eight"]["cost_ratio"])}.</p>'
            f'<p>The cause is first-call prefill and the first-token target, not tool share. The capacity-first lead also narrows as work moves to unattended use: '
            f'{fx(f["ratios"]["mix-int80"])} at 80% interactive sessions, {fx(f["ratios"]["mix-today"])} at today\'s session ratio and {fx(f["ratios"]["mix-unatt80"])} at 80% unattended, '
            f'while the KV held by waiting sessions rises from {nm(kv[0])} to {nm(kv[2])} GB per 100 sessions in flight.</p>'
            f'<p class="src"><b>Method.</b> {tag("R4")} INV-24, {blob(J24)}: INV-20\'s two designs and INV-19\'s bracketing probe on a timed interactive preset (TraceLab, INV-23), 70B two seeds, 8B one seed; '
            f'the usage mixes are one seed each. The 10 s first-call target is an assumption; the steady-arrival check repeats the five short bursts at a constant arrival rate.</p>'
            f'<p class="caveat"><b>Caveat.</b> One corpus of 52 users; the first-token target, the 90% per-call test and the {calc("131,072", J24)}-token cap are assumptions or protocol choices; nothing is measured on a chip.</p></div>')


def exception_short():
    """One sentence for a card or a callout: the map result with its exception."""
    f = facts24()
    w = "cells of the 70B map, " + INV + "/inv20_crossover_map.json"
    r = repriced.facts()
    return (f'simulated 70B workloads where capacity-first (HBM) has the lower hardware cost per task at 2026 middle memory prices and 5 microseconds a link step ({repriced.c(str(r["n_hi"]))} at HBM spot price); at 0.4 microseconds '
            f'many chips (SRAM) cost 0.72 times as much for the coding agent at 16-bit weights (1.45 at 8-bit) and {exc_mid().replace("x", " times")} as much on short interactive turns.')


def exception_lead():
    """The visible answer at the head of the crossover-map section of /levers/speed-vs-capacity."""
    f = facts24()
    w = "cells of the 70B map, " + INV + "/inv20_crossover_map.json"
    r = repriced.facts()
    return (f'Capacity-first is cheaper in {calc("36", w)} of {calc("36", w)} map cells at 2026 middle memory prices ({repriced.c(str(r["n_hi"]))} at HBM spot price), except short interactive turns of a large model, where a person waits for the first token and speed-first costs '
            f'{exc_mid()} ({fx(f["f10"]["cost_ratio"])} at the simulator\'s price rule, {fx(f["steady"][0])} to {fx(f["steady"][1])} at steady arrivals at that rule, assuming {calc("10", J24)} s for a session\'s first call).')


def exception_note():
    """A short visible note for pages that quote the map result (architect, memory hierarchy, approaches)."""
    return (f'<p class="callout" id="speed-exception"><b>One exception.</b> The map result (capacity-first is cheaper) has one exception: short interactive turns of a large model, where a person waits for the first token. '
            f'{exception_link()}</p>')


def exception_link():
    return 'Details: <a href="/levers/speed-vs-capacity#exception">capacity wins on cost, except where a person waits</a>.'


# ======================================================================================================================
# The research questions: read from docs/investigation.md
# ======================================================================================================================
def rq_row(n):
    for line in read(DOC).splitlines():
        if line.startswith(f"| RQ-{n} |"):
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            return cells
    raise SystemExit(f"entrant.py: RQ-{n} is not in {DOC}")


def plain_md(s):
    s = re.sub(r"\[`([^`]*)`\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = s.replace("**", "").replace("`", "")
    return re.sub(r"\s+", " ", s).strip()


def rq_parts(n):
    """(expectation as written, result text or '') of one research question."""
    cells = rq_row(n)
    text = cells[4]
    i = text.find("**Result")
    exp = plain_md(text[:i] if i >= 0 else text)
    res = plain_md(text[i:]) if i >= 0 else ""
    res = re.sub(r"^Result \([^)]*\):\s*", "", res)
    return exp, res, cells


def rq_expectation(n):
    return escape(rq_parts(n)[0])


def rq_result(n):
    exp, res, _ = rq_parts(n)
    return escape(res)


def dec_links(ids):
    return ", ".join(f'<a href="/architect#d{i}">decision {i}</a>' for i in ids)


def cards():
    d29 = J(JD29)["verdict"]
    import dram
    DR = dram.card_facts()
    import hostcpu
    HC = hostcpu.card_facts()
    g28 = J(J28)["finding"]
    d25 = J(J25)
    f = facts24()
    mx = f["mx"]
    cvs = d25["cells"]
    tested = [c for c in cvs if c["binding_measured"] != "n/a"]
    first_bw = sum(1 for c in tested if c["binding_measured"] == "HBM bandwidth")
    kv_also = sum(1 for c in tested if c["cf_verdict"]["recovers"]["kvcap"])
    assert (len(tested), first_bw, kv_also) == (12, 9, 6), "INV-25: the binding counts changed; the text needs rewording"
    r_gpu8 = [c["no_hbm_over_gpu"] for c in J(J26)["verdict"]["cells"] if c["size"] == "8b" and c["no_hbm_over_gpu"] is not None]
    assert len(r_gpu8) == 2 and min(r_gpu8) > 1, "INV-26: a no-HBM design beats the best GPU at 8B; the card text needs rewording"
    swaps = sum(1 for c in cvs if c["task_budget_share"]["host"] > 0.05)
    assert swaps == 5, "INV-25: the number of cells where swaps stall over 5% changed"
    r32 = {"C": J(J32)["headline"]["by_design"]["capacity"]}
    import rackswing
    RS = rackswing.card_facts()
    # INV-22c
    return [
        dict(rq=8, q="Does prompt-lookup speculation pay on real agent text?", status="part", status_t="Partly answered",
             exp="part", exp_t="Partly: break-even not tested",
             big=calc("2.79", MD22C), big_l="guessed tokens right per attempt on recorded agent turns, against 3.80 on a test where the 1B model repeated itself: the GPU result overstates the benefit",
             rung=tag("GPU") + " " + tag("trace"),
             ans="Lookup is a cheap block, not a reason to choose a chip: on real agent text the acceptance is lower than the L4 run suggested.",
             short="A drafter that only matches earlier text gains less on real agent turns than on a small model that repeats itself, and the break-even acceptance has not been tested.",
             ran=[f'INV-22b and INV-22c: a Colab L4 run of an n-gram drafter, then the same drafter replayed on {calc("71,786", MD22C)} recorded public assistant turns (INV-11).',
                  quote(MD22C, "The 1B model's own output is what repeats.") + " " + quote(MD22C, "the mean acceptance length on drafting steps is 2.79") + ", " + quote(MD22C, "against the L4's 3.80 per verify step on synthetic text") + "."],
             limits=["The break-even acceptance rate is not tested.", "Replay counts accepted tokens on recorded text; it measures no energy and no time."],
             dec=(8,), mdfile=MD22C, inv="INV-22c"),
        dict(rq=13, q="Does the workload shape hold for other models, agents and users?", status="met", status_t="Answered",
             exp="part", exp_t="Partly: shape held, tool share did not",
             big=calc("95.2%", MD23), big_l="of input is a reused prefix in TraceLab's Claude interactive sessions (author: 98.5%)",
             rung=tag("trace"),
             ans="The shape holds: most input is a reused prefix and new input is several times the output. Scale does not: first calls and model time differ.",
             short="An independent corpus of timed sessions reproduces the shape the author's traces showed, and differs in size and in tool share.",
             ran=["INV-23: the author's sessions and TraceLab (arXiv 2606.30560, 52 users) counted through the same code. Aggregates only; no text is read.",
                  quote(MD23, "The token-weighted cached share of input is 95.2% (Claude interactive), 96.3% (Claude unattended) and 96.5% (Codex interactive), against 98.5% for the author.")],
             limits=["One corpus of 52 users, on earlier models than the author's.", "The corpus has no interactive label: the lab applies a rule (3 or more user messages)."],
             dec=(1,), mdfile=MD23, inv="INV-23"),
        dict(rq=14, q="Do independent timings confirm how much of a task is tool time?", status="met", status_t="Answered",
             exp="part", exp_t="Partly: tail held, share contradicted",
             big=calc("46%", MD23), big_l="of task time is tool time in interactive Claude Code sessions (author: 53%)",
             rung=tag("trace"),
             ans="The long tool tail holds; the high tool share does not: 20% to 48% in the timed corpus, against 53% to 88% for the author.",
             short="Per-task results that assumed a tool share of 55% to 88% sit above anything the independent timings show.",
             ran=["INV-23: tool wait and model time per call, from timestamps, for TraceLab's Claude Code and Codex sessions and for the author's classes, with the same code.",
                  quote(MD23, "An independent timed source reproduces the long tool tail, not the high tool share.")],
             limits=["Tool time includes permission prompts and polling; Codex tool time is the sum of polls.", "One corpus; its unattended class cannot separate sub-agents from headless runs."],
             dec=(1, 12), mdfile=MD23, inv="INV-23"),
        dict(rq=15, q="If use moves from interactive to unattended agents, what changes for the chip?", status="met", status_t="Answered",
             exp="not", exp_t="Contradicted as stated",
             big=fx(f["ratios"]["mix-today"]), big_l=f'capacity-first cost lead over speed-first at today\'s session mix, down from {fx(f["ratios"]["mix-int80"])} when 80% of sessions are interactive (simulator\'s price rule)',
             rung=tag("R4"),
             ans="The capacity-first lead narrows, not widens, as use moves to unattended work; and for short interactive turns of a large model, speed-first is cheaper at an assumed 10 s first-call target.",
             short=f'Expected: the lead widens. Measured: it narrows from {fx(f["ratios"]["mix-int80"])} to {fx(f["ratios"]["mix-unatt80"])}. The KV held by waiting sessions does rise, as expected.',
             ran=["INV-24: INV-20's two designs and the bracketing probe on timed presets, in usage mixes from 80% interactive to 80% unattended sessions (one seed each, 70B).",
                  f'Break-even value of time falls from {dol(mx["mix-int80"]["pair"]["v_star"])} to {dol(mx["mix-unatt80"]["pair"]["v_star"])} an hour.'],
             limits=["One seed per mix; the 10 s first-call target is an assumption.", "Simulated tool shares sit 8 to 9 points above the measured ones for TraceLab."],
             dec=(1, 3, 4, 6, 12), mdfile=MD24, inv="INV-24"),
        dict(rq=16, q="Are unattended calls simpler than interactive ones, or is the difference the model?", status="met", status_t="Answered",
             exp="part", exp_t="Partly: held in the author's, not in TraceLab",
             big=calc("+4%", MD23), big_l="model time of the author's Opus calls, sub-agent against interactive",
             rung=tag("trace"),
             ans="In the author's traces the shorter calls are the model, not the task. In TraceLab, unattended Opus calls are simpler: output -40%, model time -26%.",
             short="The 3.2 s against 4.8 s call-length gap was a smaller model. An independent source shows a real mode effect for one model family, so the answer is not the same for every model.",
             ran=["INV-23: calls of one model compared across modes, with the same code, for the author's classes and for TraceLab.",
                  quote(MD23, "The 3.2 s against 4.8 s call-time gap in the author's traces is the model, not the task.")],
             limits=["The author's unattended class is sub-agents on long tasks.", "TraceLab's unattended class is every session with fewer than 3 typed messages."],
             dec=(1,), mdfile=MD23, inv="INV-23"),
        dict(rq=17, q="Which limit binds first on a commodity GPU system?", status="met", status_t="Answered",
             exp="part", exp_t="Partly: host-link swaps exceed 5%",
             big=f"{first_bw} of {len(tested)} cases", big_l=f"model, GPU and workload cases where HBM bandwidth is the first limit hit in decode; KV capacity also regains the target in {kv_also}",
             rung=tag("R4"),
             ans="HBM bandwidth first; on these 12 cells KV capacity is a close second, but on the timed public and sub-agent presets (INV-30) it is not: bandwidth is first in 7 of 10 and compute is the closer second. Scheduling, NVLink, board power and the host link bandwidth do not bind; serial KV swaps cost over 5% of task time in 5 of 16 cells, which an overlapped copy in software removes.",
             short="For eight H100 or B200 with vLLM, the gap a new chip can sell into is decode bandwidth and KV capacity per session.",
             ran=["INV-25: 16 cells (Llama-3-70B, Llama-3-8B, Mixtral-8x7B on 8 x H100 and 8 x B200, three workloads), one seed. Capacity is INV-19's bracketing probe.",
                  "The binding limit is found by doubling one resource at the first missing burst and seeing which doubling regains the 90% target."],
             limits=["Doubling tests ran in 12 of 16 cells (Mixtral was not tested); one seed.", "The host-link stall is the simulator serialising a swap with compute, which is pessimistic."],
             dec=(3, 4, 8, 9, 11), mdfile=MD25, inv="INV-25"),
        dict(rq=18, q="Which parts of the inference path are stable enough to harden in silicon?", status="met", status_t="Answered in part: a judgement, no hardened block measured",
             exp="met", exp_t="Held, with five amendments",
             big="5 blocks", big_l="to harden: a KV copy engine, a low-precision multiply array, power states, paged KV addressing and a vocabulary mask; attention, routing, KV layout and policies stay programmable", rung=tag("R4") + " " + tag("judgement"),
             ans="Harden what moves bytes, holds state or multiplies; keep what defines the model programmable. The written expectation held, with five amendments.",
             short="A written analysis of each datapath block against the attention types the lab simulated and the model releases since 2024. It is a judgement on simulated evidence, not a measurement of a hardened block. Read it on the <a href=\"/hardware-or-software\">hardware or software page</a>.",
             ran=["The /hardware-or-software page: each block placed against INV-25 (first limits, host link), INV-52 (many chips at 8-bit weights), INV-55 (other attention types) and the idle-power measurement, with the four dated model releases of 2024 to 2025."], limits=["A judgement at best: no chip exists to measure a hardened block against a new model shape.", "The attention-type runs price KV size and attention arithmetic only; no 256-expert model completed in a simulation."],
             dec=(5, 8), mdfile=None, inv=None),
        dict(rq=19, q="Does capacity-first memory without HBM still beat a GPU?", status="met", status_t="Answered",
             exp="part", exp_t="Partly: no GPU win held, speed-first lead lost",
             big=f"{fx(repriced8()['g8'][0], 1, J35)} to {fx(repriced8()['g8'][1], 1, J35)}", big_l="dearer per task at 2026 and 2027 memory prices: best no-HBM design against best GPU at 8B; 70B misses the latency target in BF16",
             rung=tag("R4"),
             ans="No memory-without-HBM design beat the best GPU, and bandwidth bound every bracketed cell. A design without HBM should be an 8B-class chip or secure HBM first.",
             short=f"The expectation held against the GPU and failed against the speed-first design: the no-HBM chip loses to it on the interactive workload at both sizes. Capacity was never the limit; memory bandwidth per chip was.",
             ran=[f'INV-26: the capacity-first chip with its HBM replaced by LPDDR5X (2, 4 and 8 channels), DDR5 or a 1 GiB SRAM cache, on Llama-3-70B and 8B, the author\'s interactive and the public workloads, one seed, against the HBM chip, the speed-first design and the best GPU; {calc("848", J26)} simulator runs.',
                  quote(MD26, "At 70B no BF16 variant meets the latency target (0 of 20 cells)") + ". " + quote(MD26, "In the 30 bracketed no-HBM cells (BF16 and FP8) the doubling test names memory bandwidth in 30.")],
             limits=["HBM access at small volume is a judgement, not a measurement; memory prices are INV-33's tables (cited, derived or assumed per entry).",
                     quote(MD26, "The eight-channel LPDDR5X chip is 64 x16 units (about 64 mm of die edge and 2,300 signal pins on the catalogue's figures): feasibility is not assessed.")],
             dec=(3, 4, 12), mdfile=MD26, inv="INV-26"),
        dict(rq=20, q="How much of the edge do GPUs and software close by 2028?", status="pend", status_t="Open: planned",
             exp=None, exp_t="Not yet tested",
             big="open", big_l="no result yet", rung=tag("R4") + " " + tag("judgement"),
             ans="Open: planned. A later investigation will run a projected 2028 GPU and serving stack (KV tiering, disaggregation, lookup speculation, newer GPUs) against the capacity-first chip on the measured workloads.",
             short="Idle power through tool waits and sessions held per watt are expected to remain the durable edge; the run tests that.",
             ran=["Nothing yet."], limits=["A projection of products that do not exist yet: part simulation, part judgement."],
             dec=(12, 5), mdfile=None, inv=None),
        dict(rq=21, q="What does a first chip on an older process node deliver, at a real price?", status="met", status_t="Answered",
             exp="met", exp_t="Held",
             big=f"{fx(d29['node_effect_ratio']['gmean'], 2, JD29)} against {fx(d29['memory_choice_simulated']['gmean'], 1, JD29)}", big_l="cost per finished task changes by the first from the process node (7 nm to 3 nm) and by the second from the memory (HBM or LPDDR5X): choose memory first",
             rung=tag("R4"),
             ans="The node barely moves the cost per task. Across 7, 5 and 3 nm it changes by 1%; the choice between HBM and LPDDR5X changes it 2.2 times.",
             short=f"A die-cost and yield model replaced the price rule. HBM, package and board are most of a chip's cost, and HBM at its spot price lifts the chip by {fx(d29['hbm_spot_over_long_term'], 1, JD29)}, more than any node. A 12 nm die of the 350 mm2 design is over the reticle limit.",
             ran=["INV-29: a die-cost and yield model after Hennessy and Patterson 1.6 (dies per wafer, negative-binomial yield, wafer cost, test, memory, package, board), every input a range with a source or marked assumed, priced on the cells of INV-20 and INV-26 at four nodes and two die sizes.",
                  quote(MD29D, "Across the 7, 5 and 3 nm nodes the cost per task of the four-stack chip differs by 1.01x")],
             limits=["The model prices a chip; the simulation was not repeated at a node, so the energy factor per node is an assumption.", "The absolute price rests on the H100 anchor of $3.00 an hour (assumed); wafer prices are modelled estimates, not quotes."],
             dec=(12,), mdfile=MD29D, inv="INV-29"),
        dict(rq=22, q="What is the minimum proof a buyer needs from a first board?", status="met", status_t="Answered in part: the simulated part",
             exp="part", exp_t="Held in part",
             big=f"{g28['cells'] - g28['cells_top_by_tokens_differs_from_top_by_cost']} of {g28['cells']}", big_l="cases in which the design with the most tokens per second per chip is also the cheapest per finished task",
             rung=tag("R4") + " " + tag("R1") + " " + tag("R2") + " " + tag("judgement"),
             ans="Tokens per second alone picks the wrong chip. On the agentic scenario the design with the most tokens per second per accelerator is the cheapest per successful task in one cell of four.",
             short="The figures a buyer needs are cost per successful task at a stated session count, with the tool waits counted, and the energy per task. Power during a tool wait and the resume cost of a parked session still need hardware.",
             ran=["INV-28: the agentic scenario AGS-1, an MLPerf-style fixed workload, fixed rules and one metric, scored on the lab's design points at 8B and 70B on two timed workloads (simulation).",
                  quote(MD28, "- In AGS-1U the task deadline, not the per-call latency rule, sets the session count of 7 of 11 passing designs.")],
             limits=["Simulation only: a board's measured figures are not in this result.", "What a buyer accepts is a judgement."],
             dec=(13, 12), mdfile=MD28, inv="INV-28"),
        dict(rq=23, q="How many memory packages fit round a large SoC?", status="met", status_t="Answered: first estimate, pending board review",
             exp="part", exp_t="Held in part",
             big="5 to 16", big_l="practical LPDDR5X x64 packages in one ring, at a 45 mm to 70 mm SoC package; the 4-channel chip (8 packages, 0.61 TB/s) builds on one die, the 8-channel chip does not",
             rung=tag("R4") + " " + JT,
             ans="The expectation of about 8 packages holds at a 55 mm package. Five fit at 45 mm and 16 at 70 mm with vertical power; a second ring misses a 25 mm route budget.",
             short="The count is set by the SoC package's balls at 45 mm and 55 mm and by its edge at 70 mm. The 8-channel chip of INV-26 needs two dies, a pad-limited die of about 610 mm2, or a 70 mm board package at a lower rate.",
             ran=[quote(MD27, "A reasoned first estimate for the owner's board review, not a measurement and not a simulation") + ": datasheet values and numbered assumptions, with INV-26's chips as the designs.",
                  f'INV-27b ({blob(MD27B)}): {quote(MD27B, "The memory-ring signals need 5 stripline layers for 16 LPDDR5X packages at 70 mm")}.'],
             limits=[quote(MD27, "No published board with more than 16 LPDDR5X packages round one SoC was found, so the contradiction condition is not shown (absence of a find, not a proof)."), "Judgement on R4 inputs, to be checked at the owner's board review."],
             dec=(3, 9, 12), mdfile=MD27, inv="INV-27"),
        dict(rq=24, q="What cooling does each design need?", status="met", status_t="Answered: first estimate, pending board review",
             exp="part", exp_t="Held in part",
             big="94 and 98", big_l="W/cm2 at the board limit of the two LPDDR5X chips, against 50 to 90 for shipped accelerators; both are below 400 W",
             rung=tag("R4") + " " + JT,
             ans="Both LPDDR5X chips are below 400 W, but on a first estimate their heat flux needs a cold plate, or a vapour chamber if the limit is not held. The HBM-needs-liquid half was contradicted: the simulated HBM chip's limit is under the chassis airflow limit.",
             short="The die area allowed for the compute, more than the memory type, sets the cooling class. On a first estimate a 45 kW air rack holds 71 four-stack or 95 8-channel LPDDR5X chips at 1.3 times the board limit.",
             ran=[quote(MD27, "A reasoned first estimate for the owner's board review, not a measurement and not a simulation") + ": heat flux from each chip's limit and die area against published thresholds."],
             limits=["The thresholds are published values for shipped accelerators; no thermal simulation was run.", "Facility cost of $10,700 to $20,000 per kW changes the cost ratios by under 5%."],
             dec=(3, 9, 12), mdfile=MD27, inv="INV-27"),
        dict(rq=25, q="What packaging does each design need, and can a small-volume design get it?", status="met", status_t="Answered: first estimate, pending board review",
             exp="part", exp_t="Held in part",
             big="no interposer", big_l="needed for an organic-substrate chip with LPDDR5X; interposer capacity and HBM supply are the gating items for an HBM design",
             rung=tag("R4") + " " + JT,
             ans="An LPDDR5X chip on an organic package needs no interposer or HBM allocation. Public statements say interposer and HBM supply are committed to a few large buyers; none says a small buyer is refused or served.",
             short="The speed-first chip adds a risk of its own: its 814 mm2 die is close to the reticle limit used by the explorer.",
             ran=[quote(MD27, "A reasoned first estimate for the owner's board review, not a measurement and not a simulation") + ": public statements and prices, one packaging route per design."],
             limits=["No public per-unit substrate price was found for the LPDDR5X routes.", "Access for a small buyer rests on public statements only; the contradiction condition is not shown."],
             dec=(3, 9, 12), mdfile=MD27, inv="INV-27"),
        dict(rq=26, q="Is the end of prefill the worst load release?", status="met", status_t="Answered in part: first estimate, pending board review",
             exp="part", exp_t="Held in part",
             big=f"{r32['C']['pd_capacity_p50'][0]:,.0f} to {r32['C']['pd_capacity_p50'][1]:,.0f} A", big_l=f"fall in a chip's current when a prompt finishes processing, {r32['C']['pd_over_di'][0]:.1f} to {r32['C']['pd_over_di'][1]:.1f} times the fall when a tool wait begins",
             rung=tag("R4") + " " + JT,
             ans="Among the steps the workload makes, yes: the end of prefill is the largest drop and the most frequent. Against INV-27b's envelope, no: the simulated step is under a third of it on the capacity-first chip.",
             short=f"An assumed 12 V regulator takes {r32['C']['free_release_class_a']:,.0f} A of release unstaged, so the end of prefill needs a staged ramp (1.4 to 1.7 microseconds) and a tool wait does not. The largest single step is the wake into prefill after a wait. Chunked prefill puts nothing near the megahertz anti-resonance.",
             ran=["INV-32: the simulator's step log (capacity-first and speed-first chips, Llama-3-70B and 8B, measured interactive and TraceLab workloads, at the capacity count and at light load) turned into core-rail current by INV-27b's first-order model; release and wake events, rates, chunk rate against the anti-resonance, and three mitigations costed.",
                  quote(MD32, "Held in part.")],
             limits=["First estimate: no circuit simulation and nothing measured on a board; the simulator's compute runs at 55% of peak, and the share of memory energy on the core rail (0.3, assumed) moves the decode-to-idle step most.", "The pipelined speed-first instance is modelled as one step-averaged block."],
             dec=(6, 9), mdfile=MD32, inv="INV-32"),
        dict(rq=27, q="When does the DRAM shortage end?", status="met", status_t="Answered: forecasts, not measured",
             exp="part", exp_t="Held in part",
             big=calc(f"{DR['first']} to {DR['last']}", MDDRAM), big_l="analysts' first fall in DDR5 contract prices; HBM for 2027 mostly contracted",
             rung=tag("R4") + " " + JT,
             ans="No sourced forecast puts HBM easing first and none has contract prices falling before 2028 in its base case; the order of the two segments is not shown, and LPDDR5X has no forecast of its own.",
             short=(f'A first chip should plan on LPDDR5X at about {calc(f"${DR["lp26"]:.0f}", MDDRAM)} a GB. Across 2026 to 2028 the node moves cost per task by at most '
                    f'{calc(f"{DR["node_max"]:.2f}x", MDDRAM)} and the memory choice by {calc(f"{DR["mem_min"]:.1f}x", MDDRAM)} to {calc(f"{DR["mem_max"]:.0f}x", MDDRAM)}.'),
             ran=["INV-33: dated analyst forecasts and company guidance by segment, capacity ramps and price anchors, read from the web on 6 Dec 2026; the memory term of the INV-29 die-cost model repriced for 2026 to 2028."],
             limits=["Forecasts are analysts' and companies' claims; the primary document was read where public, and Goldman Sachs, UBS, IDC and Counterpoint's talk stay secondary.", "No LPDDR5X end date, no lead-time figure and no small-buyer allocation terms were found."],
             dec=(3, 4, 12), mdfile=MDDRAM, inv="INV-33"),
        dict(rq=28, q="When does the host CPU limit agent serving?", status="met", status_t="Answered",
             exp="part", exp_t="Held in part",
             big=calc(f"{HC['need8']} cores", MDHOST), big_l="host cores per 8 accelerators keep up with scheduling in every simulated case; running the tools on the host needs more",
             rung=tag("R4"),
             ans="Serving work is light and never reaches 10% of task time; the host binds when its work is not overlapped with the device step, and when tools run on the same host.",
             short=(f'Host work is at most {calc(f"{HC["cp_max"] * 100:.2f}%", MDHOST)} of task time on a normal node. Grammar masks are {calc(f"{HC["mask_share"] * 100:.0f}%", MDHOST)} of it and tokenising and hashing long prompts {calc(f"{HC["call_share"] * 100:.0f}%", MDHOST)}, '
                    'so structured output is not the cause; the small model needs more cores because its steps are short.'),
             ran=["INV-37: INV-25's 26 capacity runs repeated with a shared pool of host cores (4 to 64 per 8 accelerators; tokenise, prefix hash, scheduler, detokenise, grammar masks), and in five stressed variants: every token masked, costs four times larger, no overlap, all three, and tools on the host."],
             limits=["Every unit cost is an input, several assumed (detokenise-and-stream, scheduler step, the share of a tool wait that uses a core); the x4 cases show the spread.", "One run per cell, core count and variant at INV-25's capacity count: a run that misses says capacity is lower, not by how much. Kernel-launch and tensor-parallel broadcast costs are not modelled."],
             dec=(9, 11), mdfile=MDHOST, inv="INV-37"),
        dict(rq=29, q="Do memory supplies and whole racks swing like core power?", status="met", status_t="Answered in part: simulated, nothing measured on a rack",
             exp="part", exp_t="Held in part",
             big=f"{RS['all_k8'][0]['swing_1s_pct_rack']:.1f}% to {RS['all_k8'][1]['swing_1s_pct_rack']:.1f}%", big_l=f"of a 44.4 kW rack's power can change within a second if every instance starts together, against {RS['desync'][0]['swing_1s_pct_rack']:.1f}% when they start at their own times",
             rung=tag("R4"),
             ans="Sessions at their own times damp the rack's swing; starting them together is what makes it. On the memory supplies the pattern reverses: the tool-wait release is larger than the end of prefill, and steps are not more frequent.",
             short=(f"Eight sub-agents on eight instances swing the 70B rack {RS['f8'][0]['swing_pct_rack']:.1f}% of its 44.4 kW, which is {RS['f8'][0]['swing_pct_mean']:.0f}% of the power the loaded rack carries: the 30% line is met on the second reading and not on the first. "
                    f"Spreading starts over 20 seconds leaves {RS['sp20'][0]['swing_1s_pct_rack']:.1f}% and adds a mean {RS['sp20'][0]['added_first_token_s_mean']:.0f} seconds to the first token."),
             ran=["INV-42: INV-32's step log and new simulator runs of the sub-agent preset on the capacity-first chip (70B and 8B), summed into a 71-chip rack with sessions at their own times and with sub-agent fan-out started together; memory-rail current from the cost model; ramp limits, start caps, staggered starts and rack storage costed.",
                  f"INV-43: 148 more runs with a session draw for every instance of the rack, the speed-first chip added to the rack model, and the memory-rail release staged against three regulator classes (a tool-wait release of {RS['stg']['a1']['step_a']:.0f} A needs {RS['stg']['a1']['staged_us']:.1f} microseconds at an assumed 12 V regulator and none at a faster one).",
                  quote(MDRS, "held in part")],
             limits=["Simulated and first-order: the rack is a sum of copies of simulated instance traces and nothing was measured on a rack; the standing memory power, the IO-rail share, the VPP supply voltage, the HBM tolerance and the decoupling allowance are assumptions.", "Tile parking at rack level is not in the rack model; the speed-first chip is step-averaged, with its per-chip pulses added by arithmetic."],
             dec=(6, 9), mdfile=MDRS, inv="INV-42 and INV-43"),
    ]


def card_html(c):
    exp_t = c["exp_t"]
    expc = f'<span class="st {c["exp"]}" title="How the lab\'s expectation, written before the test, fared">{escape(exp_t.split(":")[0])}</span>' if c["exp"] else f'<span class="st pend" title="How the lab\'s expectation, written before the test, fared">{escape(exp_t)}</span>'
    ev = (blob(c["mdfile"], f'<code>{escape(c["mdfile"].split("/")[-1])}</code>') + f" ({c['inv']})") if c["mdfile"] else "none yet"
    exp, res, cells = rq_parts(c["rq"])
    res_row = f'<dt>The result</dt><dd><p>{escape(res)}</p></dd>' if res else '<dt>The result</dt><dd><p>None yet.</p></dd>'
    pw_rows = refs.panel_rows("rq" + str(c["rq"]))
    pw_row = f'<dt>Published work</dt><dd>{pw_rows}<p class="src">A literature search of 5 Dec 2026; <a href="/references">references</a>.</p></dd>' if pw_rows else ""
    ran = "".join(f"<li>{x}</li>" for x in c["ran"])
    lim = "".join(f"<li>{x}</li>" for x in c["limits"])
    drawer = (f'<details class="drawer" id="rq{c["rq"]}"><summary>In short, what was run, the result and its limits</summary>'
              f'<p class="inshort"><b>In short.</b> {escape(c["ans"])} {c["short"]}</p>'
              f'<dl class="rec"><dt>Question number</dt><dd>RQ-{c["rq"]}</dd><dt>Status</dt><dd>{escape(c["status_t"])}; expectation: {escape(c["exp_t"])}</dd><dt>The question as written</dt><dd>{escape(cells[2])}</dd>'
              f'<dt>What was run</dt><dd><ul>{ran}</ul></dd>'
              f'<dt>The expectation as written</dt><dd><p>{escape(exp)}</p></dd>'
              f'{res_row}'
              f'<dt>Limits</dt><dd><ul>{lim}</ul></dd>'
              f'{pw_row}'
              f'<dt>Decisions it changed</dt><dd>{dec_links(c["dec"])} of <a href="/architect">the 14</a>; the log is <a href="/decisions">Decisions</a>.</dd>'
              f'<dt>Evidence</dt><dd>{ev}; <a href="{blob_link(DOC)}"><code>docs/investigation.md</code></a>, RQ-{c["rq"]}.</dd></dl></details>')
    return (f'<li class="lcard tqcard qcard" id="q-rq{c["rq"]}"><h3>{escape(c["q"])}</h3>'
            f'<p class="qkey"><span class="kn">{c["big"]}</span><span class="kl">{escape(c["big_l"])}</span></p>'
            f'<p class="qstat"><span class="st {c["status"]}" title="Status of the question">{escape(c["status_t"].split(":")[0])}</span>{expc}{c["rung"]}</p>'
            f'{drawer}</li>')


def blob_link(path):
    from mdlite import blob_url
    return blob_url(path)


QSHORT = {8: "Prompt-lookup speculation", 13: "Workload shape", 14: "Share of time in tools", 15: "Interactive to unattended use", 16: "Unattended against interactive calls",
          17: "First limit on a GPU system", 18: "What to harden in silicon", 19: "Capacity-first without HBM", 20: "GPUs and software by 2028", 21: "An older process node",
          22: "Proof from a first board", 23: "Memory packages round a chip", 24: "Cooling", 25: "Packaging", 26: "The worst load release", 27: "The DRAM shortage",
          28: "The host CPU limit", 29: "Memory and rack power swings"}
QSTATUS = {"met": ("Answered", "met"), "part": ("Partly answered", "part"), "pend": ("Open", "pend")}
EV_LEGEND = ("Evidence: Simulated is the system simulation; Counted from recorded traces is statistics of real agent sessions; Measured is a real GPU or board; Judgement is a written assessment.")


def q_status(c):
    in_part = c["status"] == "part" or (c["status"] == "met" and c["status_t"].startswith("Answered in part"))
    return QSTATUS["part" if in_part else c["status"]]


def evidence_chips(rung_html):
    out = []
    for cls, old, new in (("r4", "R4 system sim", "Simulated"), ("rn", "trace statistics", "Counted from recorded traces"), ("rn", "GPU", "Measured on a GPU"),
                          ("r1", "R1 board", "Measured on a board"), ("rn", "judgement", "Judgement, not measured")):
        if f">{old}</span>" in rung_html:
            out.append(f'<span class="mtag {cls}">{new}</span>')
    assert out, f"no evidence tag recognised in {rung_html!r}"
    return "".join(out)


def question_row(c):
    st_t, st_c = q_status(c)
    exp_t = c["exp_t"].split(":")[0]
    exp = f'Expectation: {escape(exp_t[0].lower() + exp_t[1:])}' if c["exp"] else "Expectation: not yet tested"
    full = card_html(c)
    drawer = re.search(r'<details class="drawer" id="rq\d+"><summary>.*?</summary>', full)
    assert drawer, c["rq"]
    body = full[drawer.end():full.rindex("</details>")]
    d = f'<details class="drawer" id="rq{c["rq"]}"><summary>Result, method and limits: {escape(QSHORT[c["rq"]])}</summary>{body}</details>'
    return (f'<li class="qrow" id="q-rq{c["rq"]}"><div class="qmain"><span class="st {st_c}" title="Status of the question">{st_t}</span>'
            f'<h3>{escape(c["q"])}</h3></div>'
            f'<p class="qans"><b class="kn">{c["big"]}</b> {escape(c["big_l"])}</p>'
            f'<p class="qmeta">{evidence_chips(c["rung"])}<span class="qexp">{exp}</span></p>{d}</li>')


def status_strip(cs, n_ans, n_part, n_open, held, partly, contr):
    cells = "".join(f'<a class="qdot {q_status(c)[1]}" href="#q-rq{c["rq"]}" title="{escape(QSHORT[c["rq"]])}"><span class="vh">{escape(QSHORT[c["rq"]])}</span></a>' for c in cs)
    return ('<div class="qstrip" role="group" aria-label="Status of the questions">'
            f'<p class="qcount"><span class="st met">Answered</span> <b>{n_ans}</b> <span class="st part">Partly answered</span> <b>{n_part}</b> <span class="st pend">Open</span> <b>{n_open}</b></p>'
            f'<p class="qdots">{cells}</p>'
            f'<p class="src">Each box is one question. The lab\'s expectation, written before each test, held for {held}, held in part for {partly} and was contradicted for {contr}.</p></div>')


def questions_body():
    cs = cards()
    in_part = lambda c: c["status"] == "part" or (c["status"] == "met" and c["status_t"].startswith("Answered in part"))  # noqa: E731
    n_ans = sum(1 for c in cs if c["status"] == "met" and not in_part(c))
    n_part = sum(1 for c in cs if in_part(c))
    n_open = sum(1 for c in cs if c["status"] == "pend")
    held = sum(1 for c in cs if c["exp"] == "met")
    contr = sum(1 for c in cs if c["exp"] == "not")
    partly = sum(1 for c in cs if c["exp"] == "part")
    import editorial
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/">Home</a> · questions</p>'
            '<h1>Questions for building a new agentic system</h1>'
            '<p class="lead qline"><b>Question.</b> What must be known before building a chip, and a system, for agent workloads, and how much of it is answered?</p>'
            f'<p class="answer"><b>Answer.</b> Capacity-first (HBM) has the lower hardware cost per task in nearly every case, and nothing without HBM beats the best GPU. {n_ans} of {len(cs)} questions are answered, {n_part} partly, {n_open} open. '
            f'The lab\'s written expectation held for {held}, held in part for {partly} and was contradicted for {contr}.</p>'
            '<nav class="lnav" aria-label="On this page"><a href="#questions">The questions</a><a href="/architect">The 14 decisions →</a><a href="/proposals">Systems to build →</a></nav></div></section>')
    finds = editorial.findings([
        ("Capacity-first stays cheaper as use shifts to unattended work, but its cost lead narrows from 3.0 times to 2.2 times (simulator's price rule).", "2.2x lead", ("R4",)),
        ("Memory bandwidth (HBM) is the first limit in 9 of 12 simulated model, GPU and workload cases; KV capacity is a close second, but not with timed tool waits.", "9 of 12 cases", ("R4",)),
        ("No design without HBM beat the best GPU: 4.6 to 12.3 times dearer per finished task at 8B at 2026 and 2027 memory prices.", "4.6x to 12.3x", ("R4",)),
        ("On real agent text, prompt-lookup speculation gets 2.79 guessed tokens right per attempt, against 3.80 where a 1B model repeated itself.", "2.79 tokens", ("trace",)),
        ("The long tool tail holds in public Claude Code sessions, but the tool share does not: 46% of task time there against 53% for the author.", "46% of task time", ("trace",))])
    hero += f'<section class="keyfind" id="key-findings"><div class="wrap">{finds}</div></section>'
    arch = [c for c in cs if c["rq"] not in (13, 14, 16)]
    val = [c for c in cs if c["rq"] in (13, 14, 16)]
    icon = ('<svg class="gico" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8" fill="none" stroke="currentColor" stroke-width="2"/></svg>')

    def grp(cls, title, desc, items, ico=""):
        got = sum(1 for c in items if c["status"] in ("met", "part"))
        return (f'<div class="qgrp {cls}"><h3 class="qgh">{ico}{title} <span>· {desc}: {len(items)} questions, {got} with a result</span></h3>'
                f'<ul class="qrows">{"".join(question_row(c) for c in items)}</ul></div>')
    sec = ('<section id="questions" class="qsec"><div class="wrap"><h2>The questions</h2>'
           f'{status_strip(cs, n_ans, n_part, n_open, held, partly, contr)}'
           f'<p class="src qleg">{EV_LEGEND}</p>'
           f'{grp("arch", "Architecture", "What to build, and why", arch)}{grp("valid", "Is this study valid?", "How far the answers can be trusted", val, icon)}'
           '<p class="src">Every result is simulated or counted from recorded traces unless its tag says otherwise. The expectation and the result of each question are copied from '
           f'<a href="{blob_link(DOC)}"><code>docs/investigation.md</code></a>; open a row to read them in full, with the published work set beside each result.</p></div></section>')
    gaps = ('<section id="gaps" data-name="where published work disagrees"><div class="wrap"><h2>Where published work disagrees with the lab</h2>'
            '<details class="drawer" id="gap-list"><summary>Where published work disagrees with the lab, or shows a gap in it</summary>'
            '<p>The literature mostly agrees with the lab. These points do not, or show something the lab\'s results lack.</p>'
            f'{refs.gap_list()}'
            '<p class="src">Numbers are the sources\' own, with the method each states; <a href="/references">the references</a> hold every source, and <a href="/techniques#t-literature">the technique card</a> says how the search was run and what it cannot show.</p></details></div></section>')
    return hero + sec + gaps


def questions_entry():
    return ("Questions for building a new agentic system: Inference Architecture Lab",
            "Research questions raised while steering the investigation: the answer to each, whether the expectation written beforehand held, and what is still open.",
            questions_body(), False)


# ======================================================================================================================
# INV-25: bottlenecks of a commodity GPU server, for /hardware
# ======================================================================================================================
SEGS = [("prefill", "prefill", "pf"), ("decode", "decode", "dec"), ("host", "host-link stall", "hrt"), ("queue", "queueing", "que"), ("tool", "tool wait", "tool")]
WORKLOADS = [("interactive", "Real agent sessions: author's interactive coding (measured trace)"), ("public", "Public agent sessions (tool waits borrowed)"), ("reasoning", "Reasoning: long answers (assumed)")]
SHORT_TITLE = {"interactive": "Real agent sessions (measured trace)", "public": "Public agent sessions (tool waits borrowed)", "reasoning": "Reasoning: long answers (assumed)"}   # chart row titles, short enough for a 375 px screen
MODELS = {"70b": "70B", "8b": "8B", "mixtral": "Mixtral"}
SYSTEMS = {"h100": "H100", "b200": "B200"}


def repriced8():
    """INV-35: the cheapest no-HBM design over the best GPU at 8B, over INV-33's 2026 and 2027 memory prices at the low, middle and high corner."""
    S = J(J35)["summary"]
    assert not S["no_hbm_beats_best_gpu"], "INV-35: a no-HBM design beats the best GPU at a sourced memory price; the text needs rewording"
    g = [S["2026_8b_over_gpu"], S["2027_8b_over_gpu"]]
    f = [S["2026_70b_fp8_over_gpu"], S["2027_70b_fp8_over_gpu"]]
    return dict(g8=(min(a[0] for a in g), max(a[1] for a in g)), f70=(min(a[0] for a in f), max(a[1] for a in f)), cells=S["cells_with_both"], low=S["min_no_hbm_over_gpu"])


def cell_order(c):
    return (["70b", "8b", "mixtral"].index(c["model"]), ["h100", "b200"].index(c["system"]))


def budget_svg():
    cells = J(J25)["cells"]
    Wd, Ld, Rd, bh, gap, Hd = 600, 104, 56, 16, 4, 22
    iw = Wd - Ld - Rd
    rows = []
    for wk, title in WORKLOADS:
        rows.append(("h", SHORT_TITLE[wk]))
        for c in sorted((c for c in cells if c["workload"] == wk), key=cell_order):
            rows.append(("r", c))
    Hh = sum(Hd if k == "h" else bh + gap for k, _ in rows) + 8
    s = [f'<svg class="chart sbar bnsvg" viewBox="0 0 {Wd} {Hh}" role="img" aria-label="Share of one task\'s time at capacity, per workload, model and GPU: prefill, decode, host-link stall, queueing and tool wait">']
    y = 4
    for kind, v in rows:
        if kind == "h":
            s.append(f'<text class="ptitle" x="4" y="{y + 14}">{escape(v)}</text>')
            y += Hd
            continue
        c = v
        s.append(f'<text class="lab" x="{Ld - 6}" y="{y + bh - 4}" text-anchor="end">{MODELS[c["model"]]} on {SYSTEMS[c["system"]]}</text>')
        x = Ld
        shares = c["task_budget_share"]
        tot = sum(shares.values())
        assert abs(tot - 1) < 0.02, f"INV-25: task budget shares of {c['key']} sum to {tot}"
        for key, name, cls in SEGS:
            sh = shares[key]
            w = iw * sh / tot
            s.append(f'<rect class="seg {cls}" x="{x:.1f}" y="{y}" width="{w:.2f}" height="{bh}" data-share="{sh:.4f}"><title>{name}: {sh * 100:.0f}%</title></rect>')
            if w >= 30:
                s.append(f'<text class="segv {cls}" x="{x + w / 2:.1f}" y="{y + bh - 4}" text-anchor="middle">{calc(f"{sh * 100:.0f}", "share of task time, " + J25)}</text>')
            x += w
        s.append(f'<text class="val" x="{x + 6:.1f}" y="{y + bh - 4}">{calc(f"{c['task_budget_s']['latency']:.0f}", "task latency in seconds, " + J25)} s</text>')
        y += bh + gap
    s.append("</svg>")
    return "".join(s)


def budget_figure():
    legend = "".join(f'<span><span class="sw seg {c}"></span> {n_}</span>' for _, n_, c in SEGS)
    return ('<figure class="fig"><figcaption><b>Where one task\'s time goes on eight GPUs at capacity (percent of task time, then seconds per task)</b></figcaption>'
            f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="Task time budget per workload, model and GPU, scrolls sideways on a narrow screen">{budget_svg()}</div>'
            f'<p class="legend sblegend">{legend}</p>'
            f'<p class="src"><b>Method.</b> {tag("R4")} INV-25, {blob(J25)}: the critical path of finished tasks at the largest burst of sessions that meets a 2 s first token and 30 ms a token for 90% of calls (INV-19\'s bracketing probe), best software stack, one seed. '
            'Prefill and decode shares of mixed steps are an attribution by the time each part would take alone.</p></figure>')


LIM = {"HBM bandwidth": ("bw", "HBM bandwidth"), "KV capacity": ("kv", "KV capacity"), "compute": ("fl", "compute")}
REC = {"kvcap": "KV capacity", "bw": "HBM bandwidth", "flops": "compute"}


def limits_svg():
    cells = [c for c in J(J25)["cells"] if c["binding_measured"] != "n/a"]
    by = {(c["model"], c["system"], c["workload"]): c for c in cells}
    rows = [("70b", "h100"), ("70b", "b200"), ("8b", "h100"), ("8b", "b200")]
    cols = [w for w, _ in WORKLOADS]
    colname = {"interactive": "Interactive", "public": "Public trajectories", "reasoning": "Reasoning-heavy"}
    Wd, Ld, cw, ch, T = 600, 84, 172, 66, 30
    Hh = T + len(rows) * (ch + 6) + 4
    s = [f'<svg class="chart lmsvg" viewBox="0 0 {Wd} {Hh}" role="img" aria-label="The limit that binds first and the other limits whose doubling also regains the target, per model, GPU and workload">']
    for j, w in enumerate(cols):
        s.append(f'<text class="ptitle" x="{Ld + j * (cw + 4) + cw / 2:.0f}" y="18" text-anchor="middle">{colname[w]}</text>')
    for i, (m, sy) in enumerate(rows):
        y = T + i * (ch + 6)
        s.append(f'<text class="lab" x="{Ld - 6}" y="{y + ch / 2 + 4:.0f}" text-anchor="end">{MODELS[m]} on {SYSTEMS[sy]}</text>')
        for j, w in enumerate(cols):
            c = by[(m, sy, w)]
            first = c["binding_measured"]
            also = [REC[k] for k, v in c["cf_verdict"]["recovers"].items() if v and REC[k] != first]
            x = Ld + j * (cw + 4)
            w_ = " onbw" if first == "HBM bandwidth" else ""
            s.append(f'<rect class="lm {LIM[first][0]}" x="{x}" y="{y}" width="{cw}" height="{ch}" rx="6"/>')
            s.append(f'<text class="lmt{w_}" x="{x + 8}" y="{y + 20}">First: {first}</text>')
            s.append(f'<text class="lms{w_}" x="{x + 8}" y="{y + 38}">Also regains:</text><text class="lms{w_}" x="{x + 8}" y="{y + 54}">{", ".join(also) if also else "none"}</text>')
    s.append("</svg>")
    return "".join(s)


def limits_figure():
    return ('<figure class="fig"><figcaption><b>The limit that binds first, and the others whose doubling also regains the target</b></figcaption>'
            f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="First limit and other limits per cell, scrolls sideways on a narrow screen">{limits_svg()}</div>'
            f'<p class="src"><b>Method.</b> {tag("R4")} INV-25: at the first burst that misses the target, one resource is doubled (HBM capacity, HBM bandwidth, compute) in a repeat of the run; the doubling that gives the largest gain names the first limit, and any other doubling that also regains 90% is listed. '
            'Twelve cases (a model, a GPU and a workload each); Mixtral-8x7B was not tested.</p></figure>')


def lists_html():
    t = J(J25)["text"]
    win, soft, noc = "\n".join(t["win"]), "\n".join(t["software"]), "\n".join(t["nochip"])
    must(win, "9 of 12 cells", "52% to 98%", "14.1 to 14.8 GB", "16% to 48%")
    must(soft, "2.2%", "25% of device time", "81% of the board limit", "5 of 16 cells")
    must(noc, "3% to 48%", "53% to 88%", "20% to 48%", "114 s", "249 to 392 s")
    c = calc
    w = INV + "/inv25_reference_bottlenecks.json"
    a = [f'<b>HBM bandwidth in decode.</b> Doubling it gives the largest gain at the first missing burst in {c("9", w)} of {c("12", w)} cases; decode is {c("52%", w)} to {c("98%", w)} of device time at capacity.',
         f'<b>KV capacity per session.</b> First in {c("2", w)} cases and a close second in {c("6", w)} (with timed tool waits compute, not KV capacity, is the closer second); one 70B interactive session holds {c("14.1", w)} to {c("14.8", w)} GB of FP8 KV at its median longest context.',
         f'<b>Prefill compute on long interactive contexts.</b> First in {c("1", w)} of {c("4", w)} interactive cases; prefill is {c("16%", w)} to {c("48%", w)} of their device time.']
    b = [f'<b>Scheduling.</b> A host scheduler at a {c("200", w)} µs base exposes at most {c("2.2%", w)} of device time.',
         f'<b>Scale-up link and board power.</b> At most {c("25%", w)} of device time on NVLink and {c("81%", w)} of the board limit.',
         f'<b>Host link.</b> At most {c("19%", w)} of a PCIe Gen5 link. KV swaps stalled over {c("5%", w)} of task time in {c("5", w)} of {c("16", w)} cases because the simulator serialises a swap with compute; an overlapped copy, which software provides, removes it.']
    n_ = [f'<b>Tool wait.</b> {c("3%", w)} to {c("48%", w)} of a capacity-loaded task here; {c("53%", w)} to {c("88%", w)} of task time in the author\'s traces and {c("20%", w)} to {c("48%", w)} in TraceLab. No inference chip changes it.',
          f'<b>The person.</b> A median {c("114", w)} s between turns against a simulated interactive task of {c("249", w)} to {c("392", w)} s: an interactive task is paced by the person.']
    ul = lambda xs: "<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"      # noqa: E731
    return ('<div class="bnlists">'
            f'<div class="bnl win"><h3>Worth building silicon for</h3>{ul(a)}</div>'
            f'<div class="bnl soft"><h3>Already handled by software</h3>{ul(b)}</div>'
            f'<div class="bnl nochip"><h3>No chip fixes it</h3>{ul(n_)}</div></div>')


def explorer_drawer():
    d = J(J25)
    rows = "".join(f'<tr><th scope="row">{escape(r["quantity"])}</th><td>{escape(r["explorer"])}</td><td>{escape(r["simulator"])}</td><td>{escape(r["difference"])}</td><td>{escape(r["reason"])}</td></tr>' for r in d["explorer_check"])
    note = d["text"]["explorer_note"][0]
    must(note, "HBM bandwidth within 2.4%", "PCIe within 1.5%")
    diff = re.split(r"(?<=\.)\s+", note)[1]
    tab = ('<div class="tw" tabindex="0" role="region" aria-label="Explorer against simulator, scrolls sideways"><table><thead><tr><th scope="col">Quantity</th><th scope="col">Explorer</th><th scope="col">Simulator</th><th scope="col">Difference</th><th scope="col">Reason</th></tr></thead><tbody>'
           + rows + "</tbody></table></div>")
    return (f'<details class="drawer" id="explorer-check"><summary>Cross-check against the Hardware System Design Explorer</summary>'
            f'<p class="inshort"><b>In short.</b> The simulator\'s device parameters agree with the explorer\'s catalogue within a few percent, and both name device memory bandwidth as the first limit of 70B decode.</p>'
            f'<dl class="rec"><dt>What was compared</dt><dd>The author\'s <a href="{EXPLORER}">Hardware System Design Explorer</a> (a sizing and PPA tool) against INV-25\'s simulator parameters and results. No figure was fitted to the other.</dd>'
            f'<dt>Where they differ</dt><dd>{escape(diff)}</dd></dl>{tab}'
            f'<p class="src"><b>Method.</b> {tag("R4")} {blob(J25)}, section "Cross-check against the author\'s Hardware System Design Explorer" of {blob(MD25)}.</p></details>')


def bottlenecks_html():
    sec1 = ('<section id="bottlenecks" data-name="bottlenecks of a commodity GPU server"><div class="wrap">'
            '<h2>On a commodity GPU server, decode bandwidth and KV capacity run out first</h2>'
            '<p class="lead">Decode waits on memory bandwidth (HBM) first on an eight-GPU server (H100 or B200 with vLLM); scheduling, links and power do not bind. Success means 90% of model calls inside the latency targets (first token 2 s, 30 ms a token). The doubling test: add agent sessions until the server first fails, then double one resource; the resource whose doubling restores success is the limit.</p>'
            f'{budget_figure()}</div></section>')
    sec2 = ('<section id="limits-first" data-name="first and second limit"><div class="wrap">'
            '<h2>Memory bandwidth (HBM) is the first limit in 9 of 12 cases; what comes second depends on the context length</h2>'
            f'{limits_figure()}</div></section>')
    sec3 = ('<section id="build-list" data-name="what to build for"><div class="wrap">'
            '<h2>Three lists: worth silicon, handled by software, no chip fixes it</h2>'
            f'{lists_html()}{explorer_drawer()}{refs.panel_drawer("hardware")}</div></section>')
    return sec1 + sec2 + sec3


# ======================================================================================================================
# INV-26: memory without HBM, and the GB10 measurement plan, for /hardware
# ======================================================================================================================
NH_SERIES = [("gpu", "best GPU", "ng"), ("hbm", "HBM capacity-first chip", "nh"), ("spd", "speed-first chip", "ns"), ("no", "best design without HBM", "nn")]


def nh_groups():
    """[(title, [(series key, usd, note)])] for the four panels, read from the INV-26 verdict."""
    d = J(J26)["verdict"]
    cells = {(c["size"], c["workload"]): c for c in d["cells"]}
    fp8 = {c["workload"]: c for c in d["fp8_70b"]}
    wl = {"interactive": "author's interactive workload", "public": "public trajectories"}
    out = []
    for size, name in (("8b", "Llama-3-8B"), ("70b", "Llama-3-70B")):
        for w in ("interactive", "public"):
            c = cells[(size, w)]
            if size == "8b":
                rows = [("gpu", c["usd_best_gpu"], "B200"), ("hbm", c["usd_hbm_capacity_first"], ""), ("spd", c["usd_speed_first"], ""),
                        ("no", c["usd_best_no_hbm"], "LPDDR5X, 8 channels, 4 chips per instance")]
                title = f"{name}, {wl[w]} (BF16)"
            else:
                f = fp8[w]
                assert c["usd_best_no_hbm"] is None, "INV-26: a BF16 no-HBM variant now meets the 70B target; the figure and text need redrawing"
                rows = [("gpu", f["usd_best_gpu_fp8"], "B200, FP8"), ("hbm", f["usd_hbm_fp8"], "FP8"), ("spd", f["usd_speed_first_bf16"], "BF16: not like for like"),
                        ("no", f["usd_best_no_hbm_fp8"], "LPDDR5X, 8 channels, 8 chips per instance, FP8")]
                title = f"{name}, {wl[w]} (FP8; no BF16 variant meets the target)"
            out.append((title, rows))
    return out


def nohbm_svg():
    Wd, Ld, Rd, bh, gap, Hd = 600, 168, 70, 16, 4, 24
    iw = Wd - Ld - Rd
    groups = nh_groups()
    Hh = sum(Hd + len(r) * (bh + gap) + 8 for _, r in groups) + 4
    labels = {k: n_ for k, n_, _ in NH_SERIES}
    cls = {k: c for k, _, c in NH_SERIES}
    s = [f'<svg class="chart sbar nhsvg" viewBox="0 0 {Wd} {Hh}" role="img" aria-label="Cost per successful task for the best GPU, the HBM capacity-first chip, the speed-first chip and the best capacity-first design without HBM, for Llama-3-8B and Llama-3-70B on two workloads">']
    y = 4
    for title, rows in groups:
        s.append(f'<text class="ptitle" x="4" y="{y + 14}">{escape(title)}</text>')
        y += Hd
        mx = max(v for _, v, _ in rows)
        for k, v, note in rows:
            s.append(f'<text class="lab" x="{Ld - 6}" y="{y + bh - 4}" text-anchor="end">{escape(labels[k])}</text>')
            w = max(iw * v / mx, 1.5)
            tip = f"{labels[k]}: {usd(v, 4, J26)} per successful task" + (f" ({note})" if note else "")
            hatch = " hatch" if note.startswith("BF16: not") else ""
            s.append(f'<rect class="seg {cls[k]}{hatch}" x="{Ld}" y="{y}" width="{w:.1f}" height="{bh}" data-usd="{v:.5f}"><title>{escape(tip)}</title></rect>')
            s.append(f'<text class="val" x="{Ld + w + 6:.1f}" y="{y + bh - 4}">{usd(v, 4, J26)}</text>')
            y += bh + gap
        y += 8
    s.append("</svg>")
    return "".join(s)


def nohbm_figure():
    legend = "".join(f'<span><span class="sw seg {c}"></span> {n_}</span>' for _, n_, c in NH_SERIES)
    return ('<figure class="fig"><figcaption><b>Cost per successful task: the best design without HBM against the HBM chip, the speed-first chip and the best GPU (dollars; each panel has its own scale)</b></figcaption>'
            f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="Cost per successful task without HBM, scrolls sideways on a narrow screen">{nohbm_svg()}</div>'
            f'<p class="legend sblegend">{legend}</p>'
            f'<p class="src"><b>Method.</b> {tag("R4")} INV-26, {blob(J26)}: the capacity-first chip with its HBM replaced by LPDDR5X, DDR5 or an SRAM cache, at the largest burst of sessions that meets a 2 s first token and 30 ms a token for 90% of calls (INV-19\'s bracketing probe), one seed. '
            'At 70B the comparison is run with FP8 weights, because no BF16 variant meets the target; the speed-first cost is its BF16 cost (hatched: not like for like).</p></figure>')


def nohbm_limits_drawer():
    price = quote(MD26, "INV-08's price rule: a device-hour costs a constant times its relative cost, with an H100 at $3.00; electricity $0.08 per kWh, PUE 1.3")
    dram = quote(MD26, "Cost per GB is an assumption in relative units: HBM3e 0.125 per GB (3.0 per 24 GB stack, INV-08), LPDDR5X 0.031 (2.0 per 64 GB, INV-08's pool), DDR5 0.025; a range of 0.5x to 2x is plausible and the HBM-to-LPDDR ratio (4x) is the figure that matters.")
    die = quote(MD26, "The variants change only the memory of the capacity-first chip (same 1,000 TFLOP/s logic die, same scale-up link, same price rule and capacity rule).")
    feas = quote(MD26, "The eight-channel LPDDR5X chip is 64 x16 units (about 64 mm of die edge and 2,300 signal pins on the catalogue's figures): feasibility is not assessed.")
    seed = quote(MD26, "One seed; the capacity is a bracket of the noise (INV-19); the target-meeting test is non-monotone near the threshold.")
    fp8 = quote(MD26, "FP8 is run for 70B only (HBM chip and GPUs at the chips of their BF16 rule); the speed-first FP8 cost was not run, so the 70B FP8 comparison with speed-first is against its BF16 cost.")
    hbm = quote(MD26, "HBM access and price at small volume are a judgement, not a measurement.")
    return ('<details class="drawer" id="nohbm-limits"><summary>Limits and assumptions of the memory-without-HBM result</summary>'
            '<p class="inshort"><b>In short.</b> The result rests on a price rule, an assumed cost per gigabyte of memory and a fixed logic die; none of them changes the finding that bandwidth per chip binds.</p>'
            f'<dl class="rec"><dt>Price rule</dt><dd>{escape(price)}.</dd><dt>DRAM cost per GB</dt><dd>{escape(dram)}</dd><dt>Logic die</dt><dd>{escape(die)}</dd>'
            f'<dt>Feasibility</dt><dd>{escape(feas)}</dd><dt>HBM access</dt><dd>{escape(hbm)}</dd><dt>Seed and noise</dt><dd>{escape(seed)}</dd><dt>FP8</dt><dd>{escape(fp8)}</dd></dl>'
            f'<p class="src"><b>Method.</b> {tag("R4")} {blob(MD26)}, sections "Method" and "Limits". Nothing here was measured on hardware.</p></details>')


def nohbm_html():
    d = J(J26)
    v = d["verdict"]
    c8 = [c for c in v["cells"] if c["size"] == "8b"]
    gpu8 = [c["no_hbm_over_gpu"] for c in c8]
    hbm8 = [c["no_hbm_over_hbm"] for c in c8]
    fp = [f["no_hbm_over_gpu"] for f in v["fp8_70b"]]
    assert v["beats_best_gpu_any"] == 0 and min(gpu8) > 1 and min(fp) > 1, "INV-26: a no-HBM design beats the best GPU; the section text needs rewording"
    assert v["variant_cells_meeting_target_at_default_chips"]["70b"] == 0
    must(d["lines"]["headline"], "(0 of 20 cells)", "3.2x to 7.2x")
    must(d["lines"]["limit"], "names memory bandwidth in 30", "64 to 512 GB per chip")
    f = lambda x: fx(x, 1, J26)   # noqa: E731
    r35 = repriced8()
    f35 = lambda x: fx(x, 1, J35)   # noqa: E731
    sec = ('<section id="no-hbm" data-name="memory without HBM"><div class="wrap">'
           '<h2>Without HBM, no capacity-first design beat the best GPU on cost per successful task</h2>'
           f'<p class="lead">INV-26 took the HBM out of the capacity-first chip and tried LPDDR5X, DDR5 and an SRAM cache instead. No design beat the best GPU: at 8B the best costs {f35(r35["g8"][0])} to {f35(r35["g8"][1])} as much per successful task at 2026 and 2027 memory prices, and at 70B none meets the latency target in BF16. Bandwidth per chip binds. A design without HBM should be an 8B-class chip, or secure HBM first.</p>'
           f'{nohbm_figure()}'
           f'<p>At 8B the best design without HBM costs {f35(r35["g8"][0])} to {f35(r35["g8"][1])} the best GPU with INV-33\'s memory prices for 2026 and 2027 at the low, middle and high corner ({calc(str(r35["cells"]), J35)} cells, none below {f35(r35["low"])}); at INV-08\'s price rule it costs {f(min(gpu8))} to {f(max(gpu8))} the best GPU and {f(min(hbm8))} to {f(max(hbm8))} the HBM chip. '
           f'At 70B no BF16 variant meets the 30 ms per-token target ({calc("0", J26)} of {calc("20", J26)} cells); in FP8 the one that does costs {f35(r35["f70"][0])} to {f35(r35["f70"][1])} the best GPU at those prices ({f(min(fp))} to {f(max(fp))} at the rule). '
           f'The doubling test names memory bandwidth in {calc("30", J26)} of {calc("30", J26)} bracketed cells; KV capacity does not limit a chip without HBM, which holds {calc("64", J26)} to {calc("512", J26)} GB.</p>'
           f'{nohbm_limits_drawer()}</div></section>')
    return sec + gb10_html()


def pred_row(cell, conc=1):
    for r in J(PRED26)["rows"]:
        if r["cell"] == cell and r["concurrency"] == conc and r["config"] in ("baseline", "kv_fp8"):
            return r
    raise SystemExit(f"entrant.py: no prediction row {cell} at concurrency {conc} in {PRED26}")


R1HW = '<span class="mtag r1">R1 GPU measured</span>'
J26B = f"{INV}/inv26b_gb10_score.json"
MD26B = f"{INV}/inv26b_gb10_score.md"
GB_PANELS = [("8b-bf16", "baseline", "Llama-3-8B, BF16, no prefix cache"), ("8b-bf16", "prefix_cache", "Llama-3-8B, BF16, prefix cache"),
             ("8b-fp8", "baseline", "Llama-3-8B, FP8, no prefix cache"), ("8b-fp8", "prefix_cache", "Llama-3-8B, FP8, prefix cache")]
GB_WHY = "GB10 run scored against the prediction committed before it, " + J26B


def gb_cells():
    d = J(J26B)
    return d, {(c["stage"], c["config"], c["concurrency"]): c for c in d["cells"] if c["state"] == "scored"}


def gb10_svg():
    """Predicted against measured tokens/s per user by concurrency, one panel per stage and configuration, one shared scale."""
    d, cells = gb_cells()
    PW, PH, L, T, B, GX, GY = 290, 150, 38, 26, 26, 24, 14
    ymax = 25.0
    xs = {1: 0, 4: 1, 8: 2, 16: 3}
    iw, ih = PW - L - 10, PH - T - B
    X = lambda c: L + 12 + (iw - 24) * xs[c] / 3           # noqa: E731
    Y = lambda v: T + ih - ih * v / ymax                   # noqa: E731
    Wd, Hd = 2 * PW + GX, 2 * PH + GY
    s = [f'<svg class="chart gbsvg" viewBox="0 0 {Wd} {Hd}" role="img" aria-label="Predicted and measured tokens per second per user on a DGX Spark by number of concurrent sessions, for Llama-3-8B in BF16 and FP8, with and without a prefix cache">']
    for i, (st, cf, title) in enumerate(GB_PANELS):
        ox, oy = (i % 2) * (PW + GX), (i // 2) * (PH + GY)
        s.append(f'<g transform="translate({ox},{oy})"><text class="ptitle" x="0" y="14">{escape(title)}</text>')
        for v in (0, 10, 20):
            s.append(f'<line class="gbgrid" x1="{L}" x2="{PW - 10}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/><text class="ax" x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{v}</text>')
        for c in xs:
            s.append(f'<text class="ax" x="{X(c):.1f}" y="{PH - 8}" text-anchor="middle">{c}</text>')
        pts_p, pts_m, marks = [], [], []
        for c in xs:
            m = cells[(st, cf, c)]["metrics"]["tokens_per_s_per_user"]
            pr, me, lo, hi = m["predicted"], m["measured"], min(m["per_repeat"]), max(m["per_repeat"])
            pts_p.append(f"{X(c):.1f},{Y(pr):.1f}")
            pts_m.append(f"{X(c):.1f},{Y(me):.1f}")
            tip = f"{c} sessions: predicted {pr:.1f}, measured {me:.1f} ({m['error_pct']:+.1f}%, {m['position']}) tokens/s per user; repeats {lo:.1f} and {hi:.1f}"
            calc(f"{pr:.1f} {me:.1f} {lo:.1f} {hi:.1f} {abs(m['error_pct']):.1f}", GB_WHY)
            marks.append(f'<line class="gbrng" x1="{X(c):.1f}" x2="{X(c):.1f}" y1="{Y(lo):.1f}" y2="{Y(hi):.1f}"/>'
                         f'<circle class="gbp" cx="{X(c):.1f}" cy="{Y(pr):.1f}" r="4.5"><title>{escape(tip)}</title></circle>'
                         f'<circle class="gbm {m["position"]}" cx="{X(c):.1f}" cy="{Y(me):.1f}" r="3.5"><title>{escape(tip)}</title></circle>')
            if c in (4, 16):
                above = Y(max(pr, me)) - 8
                s_err = f"{m['error_pct']:+.0f}%".replace("-", "\u2212")
                calc(f"{abs(m['error_pct']):.0f}%", GB_WHY)
                marks.append(f'<text class="gberr {m["position"]}" x="{X(c):.1f}" y="{max(above, T - 2):.1f}" text-anchor="middle">{s_err}</text>')
        s.append(f'<polyline class="gbline p" points="{" ".join(pts_p)}"/><polyline class="gbline m" points="{" ".join(pts_m)}"/>' + "".join(marks))
        s.append("</g>")
    s.append("</svg>")
    return "".join(s)


def gb10_figure():
    legend = ('<span><span class="sw gbswp"></span> Predicted (committed before the run)</span><span><span class="sw gbswm"></span> Measured, mean of 2 repeats; the bar spans the repeats</span>'
              '<span><span class="sw gbswo"></span> Outside 10% of the prediction</span>')
    return ('<figure class="fig"><figcaption><b>Tokens per second per user on a DGX Spark, predicted against measured, by number of concurrent sessions (1, 4, 8 and 16)</b></figcaption>'
            f'<div class="tw chartwrap" tabindex="0" role="region" aria-label="Predicted and measured tokens per second per user, scrolls sideways on a narrow screen">{gb10_svg()}</div>'
            f'<p class="legend sblegend">{legend}</p>'
            f'<p class="src"><b>Method.</b> {R1HW} rung R1-hardware: a rented NVIDIA DGX Spark (GB10, 128 GB of LPDDR5x at 273 GB/s), {blob(J26B, "scored")} against the prediction committed before the run ({blob(PRED26, "7697dba")}). '
            'The percentage is the error at 4 and 16 sessions; a point is outside when it is more than 10% from the prediction.</p></figure>')


def gb10_html():
    must(read(PLAN26), "commit 7697dba", "no energy counter", "a lower bound", "GPU-domain idle (about 4 W)", "yes, by reading")
    must(read(PLAN26), "mean of 1/TPOT over steps in the measured window", "session latency p50", "vLLM's logged KV cache size in tokens (server log) over the harness's mean session context")
    d, cells = gb_cells()
    pcs = d["position_counts"]
    n = len(cells)
    kv, sp, en = pcs["kv_capacity_sessions"], pcs["tokens_per_s_per_user"], pcs["j_per_task_gpu_dynamic"]
    assert n == 16 and kv["inside"] == 16 and sp["inside"] == 8 and sp["above"] == 3 and sp["below"] == 5, "INV-26b: the score changed; the section text needs redrawing"
    e = lambda st, cf, cs: [cells[(st, cf, c)]["metrics"]["tokens_per_s_per_user"]["error_pct"] for c in cs]   # noqa: E731
    fpc, fb = [abs(v) for v in e("8b-fp8", "prefix_cache", (4, 8, 16))], [abs(v) for v in e("8b-fp8", "baseline", (4, 8, 16))]
    bfc = e("8b-bf16", "prefix_cache", (4, 8, 16))
    assert max(fpc) < 3 and min(fb) > 36 and min(bfc) > 11, "INV-26b: the score changed; the section text needs redrawing"
    kvmax = max(abs(c["metrics"]["kv_capacity_sessions"]["error_pct"]) for c in cells.values())
    dis = d["repeats_disagree"]
    dis_sp = [x for x in dis if x["metric"] == "tokens_per_s_per_user"]
    nvals = n * 5
    f1 = lambda v: calc(f"{v:.1f}%", GB_WHY)       # noqa: E731
    f0 = lambda v: calc(f"{v:.0f}%", GB_WHY)       # noqa: E731
    k = lambda v: calc(f"{v}", GB_WHY)             # noqa: E731
    env = d["stages"][0]["env"]
    run = d["inputs"]["run_manifest"]
    rows = [("Tokens per second per user", "Mean of 1 over the time per output token, over the measured window", "Yes"),
            ("Tokens per second, total", "Output tokens over the window", "Yes"),
            ("Task latency, median", "Session latency, median", "Yes"),
            ("KV capacity, in sessions", "vLLM's logged KV cache size in tokens, over the harness's mean session context", "Yes"),
            ("Expected binding limit", "Throughput against concurrency, and the decode step time against the 273 GB/s roofline", "Yes, by reading"),
            ("Joules per task", "GPU-domain joules per task, from 1 Hz power", "No: the prediction is the whole chip's energy and the reading is the GPU domain only, a lower bound"),
            ("Idle power share", "Nothing: the box's idle share cannot be measured", "No: the GPU-domain idle (about 4 W) is reported as such")]
    body = "".join(f'<tr><th scope="row">{escape(a)}</th><td>{escape(b)}</td><td>{escape(c)}</td></tr>' for a, b, c in rows)
    tab = ('<div class="tw" tabindex="0" role="region" aria-label="What the GB10 run could and could not score, scrolls sideways"><table><thead><tr><th scope="col">Predicted quantity</th><th scope="col">Scored against</th><th scope="col">Scorable on this machine</th></tr></thead>'
           f'<tbody>{body}</tbody></table></div>')
    method = ('<details class="drawer" id="gb10-method"><summary>How the GB10 check was run and what it cannot say</summary>'
              '<p class="inshort"><b>In short.</b> Two repeats of each cell on a rented machine; speed, latency and KV capacity are scored against the committed prediction, and energy is a GPU-domain lower bound.</p>'
              f'<dl class="rec"><dt>Rung</dt><dd>{R1HW} R1-hardware: a measurement on a rented NVIDIA DGX Spark (GB10), set against a prediction committed first. It is not the R1 board result on the lab\'s own FPGA board, which is still unrun.</dd>'
              f'<dt>Run</dt><dd>vLLM {escape(env["vllm"].split("+")[0])} in the NVIDIA container {escape(run["image"].split("/")[-1])}, Llama-3-8B in BF16 and FP8, {k(run["repeats"])} repeats of each cell, {k(n)} of {k(n + 3)} predicted cells; Llama-3-70B in FP8 was not run.</dd>'
              f'<dt>Energy</dt><dd>GPU domain only (nvidia-smi power, once a second): a lower bound on the box. It is above the prediction in {k(en["above"])} of {k(n)} cells. Box-level energy per task and the idle share are not scored.</dd>'
              f'<dt>Where repeats disagree</dt><dd>The two repeats differ by more than 10% (coefficient of variation) or fall on different sides of the 10% band in {k(len(dis))} of {k(nvals)} cell values, {k(len(dis_sp))} of them for tokens per second per user. Those cells are read as a range, not a point.</dd>'
              f'<dt>Prediction</dt><dd>Datasheet preset, uncalibrated, no measured Spark data used, committed before the run and not edited after it ({blob(PLAN26, "scoring note")}).</dd></dl>'
              f'<p class="src"><b>Method.</b> {R1HW} {blob(MD26B)}.</p></details>')
    scorable = ('<details class="drawer" id="gb10-plan-detail"><summary>What could be scored on this machine</summary>'
                '<p class="inshort"><b>In short.</b> Speed, latency, KV capacity and the binding limit were scored against the committed prediction; energy and the idle share could not be, because the machine reports GPU-domain power only, about once a second.</p>'
                f'{tab}<p class="src"><b>Method.</b> {tag("R4")} prediction {blob(PRED26)} (datasheet preset), scoring note {blob(PLAN26)}.</p></details>')
    return ('<section id="gb10-plan" data-name="the GB10 measurement"><div class="wrap">'
            f'<h2>On a rented DGX Spark, the committed prediction held for memory capacity in {k(kv["inside"])} of {k(n)} cells</h2>'
            f'<p class="lead">On a rented DGX Spark the committed prediction held for memory capacity in {k(kv["inside"])} of {k(n)} cells (largest error {f1(kvmax)}) and for per-user speed in {k(sp["inside"])} of {k(n)}. '
            f'With FP8 and a prefix cache it held within {f1(min(fpc))} to {f1(max(fpc))} at 4 to 16 sessions; without a prefix cache, FP8 was {f0(min(fb))} to {f0(max(fb))} slower than predicted, which points to prefill, not decode bandwidth.</p>'
            f'{gb10_figure()}'
            f'<p>BF16 with a prefix cache ran {f0(min(bfc))} to {f0(max(bfc))} faster than predicted at 4 to 16 sessions. Energy is the GPU domain only, a lower bound, and above the prediction in {k(en["above"])} of {k(n)} cells. '
            f'Llama-3-70B was not run. The check supports the bandwidth-bound reading of decode on a 273 GB/s machine; the costs without HBM stay a simulation result ({tag("R4")}).</p>'
            f'{method}{scorable}</div></section>')


# ======================================================================================================================
# INV-23 and INV-24 on the workload section of /what-pays
# ======================================================================================================================
def md_rows(path, heading, first_col_labels):
    """{label: [cells]} of a markdown table under `heading`, plus its header cells."""
    txt = read(path).split(heading, 1)[1].split("\n## ", 1)[0]
    lines = [ln for ln in txt.splitlines() if ln.startswith("|")]
    head = [c.strip() for c in lines[0].strip("|").split("|")]
    out = {}
    for ln in lines[2:]:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if cells[0] in first_col_labels:
            out[cells[0]] = cells
    missing = set(first_col_labels) - set(out)
    if missing:
        raise SystemExit(f"entrant.py: rows {missing} are not in the table under {heading!r} of {path}")
    return head, out


T23_ROWS = ["models", "sessions", "tool share of task time (tool / (tool + model))", "tool wait p50 / p90 / p99 (s)", "cached share of input, token-weighted",
            "model time per call, median / p90 (s)", "first-call whole input, median"]
T23_COLS = ["author interactive", "author sub-agent", "TraceLab Claude interactive", "TraceLab Claude unattended, 50+ steps"]


def timed_table():
    head, rows = md_rows(MD23, "## Side-by-side", T23_ROWS)
    idx = [head.index(c) for c in T23_COLS]
    names = ["Measure", "Author, interactive", "Author, sub-agent", "TraceLab, interactive", "TraceLab, unattended (50+ steps)"]
    body = ""
    label = {"tool share of task time (tool / (tool + model))": "Tool share of task time", "tool wait p50 / p90 / p99 (s)": "Tool wait p50 / p90 / p99 (s)",
             "cached share of input, token-weighted": "Cached share of input", "model time per call, median / p90 (s)": "Model time per call, median / p90 (s)",
             "first-call whole input, median": "First call, input tokens", "models": "Model", "sessions": "Sessions"}
    for r in T23_ROWS:
        cells = rows[r]
        body += f'<tr><th scope="row">{label[r]}</th>' + "".join(f"<td>{escape(cells[i])}</td>" for i in idx) + "</tr>"
    return ('<div class="tw" tabindex="0" role="region" aria-label="Author\'s traces beside TraceLab, scrolls sideways"><table><thead><tr>'
            + "".join(f'<th scope="col">{n_}</th>' for n_ in names) + f"</tr></thead><tbody>{body}</tbody></table></div>")


def mix_table():
    mx = d24()["mixes"]
    rows = [("mix-int80", "80% interactive"), ("mix-today", "today's TraceLab ratio"), ("mix-unatt80", "80% unattended")]
    body = ""
    for k, name in rows:
        p, cap = mx[k]["pair"], mx[k]["capacity"]
        body += (f'<tr><th scope="row">{name}</th><td>{pc(mx[k]["interactive_session_share"])} / {pc(mx[k]["interactive_call_share"])}</td><td>{fx(p["ratio"])}</td><td>{dol(p["v_star"])}</td>'
                 f'<td>{nm(cap["kv_waiting_gb_per_100_sessions"])}</td></tr>')
    return ('<div class="tw" tabindex="0" role="region" aria-label="Usage mixes, scrolls sideways"><table><thead><tr><th scope="col">Mix (70B)</th><th scope="col">Interactive share, sessions / calls</th>'
            '<th scope="col">Cost, speed-first over capacity-first</th><th scope="col">Break-even value of time (v*, $ an hour)</th><th scope="col">KV of waiting sessions, GB per 100 in flight</th></tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def timed_trait():
    return ('<div class="trait"><b>An independent timed corpus agrees on the shape, not the tool share</b><span>TraceLab (INV-23) shows the same cached prefix and the same long tool tail; '
            f'tool time is {calc("46%", MD23)} of task time interactive and {calc("48%", MD23)} in long unattended sessions, against {calc("53%", MD23)} to {calc("88%", MD23)} for the author.</span></div>')


def timed_drawers():
    return (f'<details class="drawer" id="inv23-table"><summary>Independently timed traces (INV-23, TraceLab) beside the author\'s</summary>'
            f'<p class="inshort"><b>In short.</b> The shape of the workload is the same in both sources: a reused prefix and a heavy tool tail. The tool share, the first call and the model differ, and the model explains the call-length gap.</p>'
            f'{timed_table()}'
            f'<p class="src"><b>Method.</b> {tag("trace")} INV-23, {blob(MD23)}: TraceLab public coding-agent trace (arXiv 2606.30560, 52 users, CC BY 4.0) and the author\'s sessions, both counted by the same code from token counts and timestamps; aggregates only. '
            'TraceLab\'s interactive and unattended classes come from a rule the lab applies (3 or more user messages); the unattended class cannot separate sub-agents from headless runs.</p></details>'
            f'<details class="drawer" id="inv24-mix"><summary>Usage mix: what changes as work moves from interactive to unattended (INV-24)</summary>'
            f'<p class="inshort"><b>In short.</b> The capacity-first cost lead narrows as unattended work grows, the KV held by waiting sessions rises, and the break-even value of time falls.</p>'
            f'{mix_table()}'
            f'<p class="src"><b>Method.</b> {tag("R4")} INV-24, {blob(J24)}: INV-20\'s two designs and the bracketing probe on timed presets, interleaved in the stated ratio of simulated sessions, 70B, one seed per mix. '
            '"Waiting" KV is the KV of sessions that are waiting for a tool at the capacity point.</p></details>')
