"""The /levers index (INV-31): the fourteen levers in one place. Reads the question-and-findings spec that editorial.frame() records for
each lever page (so every statement and number is the lever page's own), groups the levers by where they act (the model call, the tool
wait, the whole system), draws one graphic (evidence rung and verdict of each lever) and one card per lever. Standard library only."""
import html
import re

import editorial
import flow
import screen

# lever -> (short name, where it acts). The two design-study pages have no entry in docs/levers.yaml.
EXTRA = {"tool-calls": "Tool or model", "memory-hierarchy": "Memory hierarchy"}
SHORT = {"park-resume": "Park and resume", "disaggregation": "Prefill and decode split", "weights-placement": "Weights on or off chip", "concurrency": "Several sessions per engine",
         "precision": "Weight and activation precision"}
WHERE = [("The model call", "Prefill and decode: what the engine computes.", [s for s in flow.ACTS[0][2]]),
         ("The tool wait", "The model is idle while a tool runs.", [s for s in flow.ACTS[1][2]]),
         ("The whole system", "Studies that span the call and the wait.", ["tool-calls", "memory-hierarchy"])]
VERDICTS = [("robust", "Pays and holds", "Holds in every cell and when each input moves, in simulation."),
            ("not robust", "Does not hold in every cell", "The gain changes sign or size when an input moves."),
            ("open", "In progress", "Not in the simulation study yet.")]


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def name_of(slug, doc):
    if slug in EXTRA:
        return EXTRA[slug]
    if slug in SHORT:
        return SHORT[slug]
    n = {lv["slug"]: lv["name"] for lv in doc["levers"]}[slug]
    return re.sub(r" \(.*$", "", n)


def rows_of(sp):
    return {label: txt for txt, label, _ in sp["finds"]}


def assess(slug, sp):
    """(verdict, sim, gpu, engine, key number, what the key number is) of one lever from its own page's findings."""
    if slug in editorial.LEVER_H2:
        v = "not robust"   # both design-study pages say so in their own headlines (arch.py asserts it)
        k = sp["finds"][0]
        return v, True, "none", False, k[1], k[0]
    m = screen.META.get(slug, {})
    rob = m.get("robust")
    v = "open" if rob is None else ("robust" if rob else "not robust")
    key, what = (m["sim_cost"], "cost per finished task, in simulation") if v != "open" else ("", "")
    gpu = m.get("gpu", "none")
    eng = bool(m.get("eng"))
    return v, v != "open", gpu, eng, key, what


def figure(items):
    """items: [(slug, name, verdict, sim, gpu, eng)] in group order. One row a lever, three evidence columns."""
    colx = {"sim": 232, "gpu": 292, "eng": 352}
    W, rowh, hh = 400, 22, 26
    y = 56
    out = [f'<text x="{colx["sim"]}" y="14" class="st lh" text-anchor="middle">Simulation</text><text x="{colx["sim"]}" y="27" class="st lh" text-anchor="middle">R4</text>',
           f'<text x="{colx["gpu"]}" y="14" class="st lh" text-anchor="middle">GPU run</text><text x="{colx["gpu"]}" y="27" class="st lh" text-anchor="middle">R1</text>',
           f'<text x="{colx["eng"]}" y="14" class="st lh" text-anchor="middle">Test engine</text><text x="{colx["eng"]}" y="27" class="st lh" text-anchor="middle">R2, R3</text>']
    label = []
    for vk, vt, _ in VERDICTS:
        grp = [i for i in items if i[2] == vk]
        out.append(f'<rect x="0" y="{y - 14}" width="{W}" height="20" class="vband v-{vk.replace(" ", "")}"/><text x="6" y="{y}" class="st vh">{html.escape(vt)}: {len(grp)} of {len(items)} levers</text>')
        y += 8
        for slug, name, _, sim, gpu, eng in grp:
            y += rowh - 2
            out.append(f'<text x="6" y="{y}" class="st">{html.escape(name)}</text>')
            out.append(f'<circle cx="{colx["sim"]}" cy="{y - 4}" r="6" class="{"dot-on" if sim else "dot-off"}"/>')
            gcls = {"agrees": "dot-on", "differs": "dot-bad", "partial": "dot-half", "none": "dot-off"}[gpu]
            out.append(f'<circle cx="{colx["gpu"]}" cy="{y - 4}" r="6" class="{gcls}"/>')
            out.append(f'<circle cx="{colx["eng"]}" cy="{y - 4}" r="6" class="{"dot-on" if eng else "dot-off"}"/>')
            label.append(f"{name}: {vt.lower()}; simulation {'yes' if sim else 'no'}; GPU {gpu if gpu != 'none' else 'not measured'}; test engine {'yes' if eng else 'no'}")
        y += 22
    H = y - 14
    aria = "The fourteen levers by verdict and by the evidence each has: " + "; ".join(label)
    svg = f'<svg class="spark lvgraph" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(aria)}" preserveAspectRatio="xMinYMin meet">{"".join(out)}</svg>'
    leg = ('<p class="src">Filled dot: the lever has evidence at that rung. Green on the GPU column: the GPU moved in the direction the simulation predicted; red: it moved the other way; '
           'lightly filled: measured, with no direction to compare; hollow: none. The large figure on a card is the simulated change in hardware cost per finished task, against the same system without the lever.</p>')
    return f'<figure class="fig"><figcaption><b>The fourteen levers: whether the simulated gain holds, and how far each has been checked on a real GPU and on the test engine</b></figcaption>{svg}{leg}</figure>'


def cost_parts(key):
    """The big figure of a card and the line under it: "50% cheaper" reads "50%" over "lower hardware cost per task"; "7% dearer" reads "7%" over "higher hardware cost per task".
    The note above the cards says what is counted and against what."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?%) (cheaper|dearer)", key)
    if m:
        return m.group(1), ("lower" if m.group(2) == "cheaper" else "higher") + " hardware cost per task"
    if key == "no change":
        return "no change", "in hardware cost per task"
    return key, ""


def card(slug, name, v, sp, key, what, sim, gpu, eng):
    r = rows_of(sp) if slug not in editorial.LEVER_H2 else {}
    simline = {"robust": "Pays; holds when inputs move.", "not robust": "The gain does not hold in every simulated case.", "open": "Not simulated alone."}[v]
    if slug in editorial.LEVER_H2:
        text, simline = sp["finds"][0][0], ""
    else:
        gline = {"none": "No GPU run.", "agrees": "GPU agrees.", "differs": "GPU moved the other way.", "partial": "GPU measured, no direction."}[gpu]
        if slug == "park-resume":
            import screen
            simline = f"Pays against no prefix cache; {screen.park_basis().split('; ')[1]}."
        text = f"{simline} {gline}"
    num, unit = cost_parts(key) if slug not in editorial.LEVER_H2 else (key, "")
    big = (f'<span class="kn" title="{html.escape(what)}">{html.escape(num)}</span>' + (f'<span class="ku">{html.escape(unit)}</span>' if unit else "")) if key else ""
    tags = [("r4", "R4 system sim")] if sim else []
    if gpu != "none":
        tags.append(("r1", "R1 GPU measured"))
    if eng:
        tags.append(("r2", "R2 RTL simulation") if slug in ("token-mask", "prefill-mode", "precision", "idle-power") else ("r3", "R3 engine model"))
    ct = "".join(f'<span class="mtag {c}">{t}</span>' for c, t in tags) or '<span class="mtag rn">no evidence yet</span>'
    cap = ""
    return (f'<li class="card"><span class="an">{html.escape(name)}</span>{big}{cap}<span class="at">{html.escape(text)}</span>'
            f'<span class="ctags">{ct}</span><span class="alinks"><a href="/levers/{slug}">Detail</a></span></li>')


def build(doc):
    sp_all = editorial.LEVER_SPECS
    items, cards_by, info = [], {}, {}
    for slug in editorial.LEVER_ORDER:
        sp = sp_all[slug]
        info[slug] = assess(slug, sp) + (sp,)
    for _, _, slugs in WHERE:
        for slug in slugs:
            v, sim, gpu, eng, key, what, sp = info[slug]
            items.append((slug, name_of(slug, doc), v, sim, gpu, eng))
    if len(items) != len(editorial.LEVER_ORDER) or {i[0] for i in items} != set(editorial.LEVER_ORDER):
        raise SystemExit("levers_index.py: the groups do not cover the fourteen levers once each")
    groups = ""
    for title, desc, slugs in WHERE:
        lis = "".join(card(s, name_of(s, doc), info[s][0], info[s][6], info[s][4], info[s][5], info[s][1], info[s][2], info[s][3]) for s in slugs)
        groups += f'<div class="agrp"><h3 class="agh">{html.escape(title)} <span>{html.escape(desc)}</span></h3><ol class="anslist cards">{lis}</ol></div>'
    cards_html = (f'<section class="answers lvcards" id="lever-cards"><div class="wrap"><h2 class="h-sm">One card for each lever</h2>'
                  '<p class="src cardnote">Large figure on a card: hardware cost per finished task in simulation, against the same system without that lever (typical of twelve simulated cases). '
                  f'Electricity is a small part of it.</p>{groups}</div></section>')
    n = {k: sum(1 for i in items if i[2] == k) for k, _, _ in VERDICTS}
    names = lambda k: [name_of(i[0], doc) for i in items if i[2] == k]   # noqa: E731
    cnt = len(items)
    # the detail drawer: one row per lever with the three rung statements, read from the page's own findings
    trs = []
    for slug in editorial.LEVER_ORDER:
        v, sim, gpu, eng, key, what, sp = info[slug]
        cells = rows_of(sp) if slug not in editorial.LEVER_H2 else {"Simulation": sp["finds"][0][0], "Real GPU": "Not measured on a GPU.", "Test engine": "Not applicable: a simulated design study."}
        trs.append(f'<tr><th scope="row"><a href="/levers/{slug}">{html.escape(name_of(slug, doc))}</a></th><td>{html.escape(dict(VERDICTS_LABEL)[v])}</td>'
                   f'<td>{html.escape(cells.get("Simulation", ""))}</td><td>{html.escape(cells.get("Real GPU", ""))}</td><td>{html.escape(cells.get("Test engine", ""))}</td></tr>')
    table = ('<div class="tw" tabindex="0" role="region" aria-label="Each lever: verdict and evidence, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Lever</th><th scope="col">Verdict</th>'
             '<th scope="col">Simulation (R4)</th><th scope="col">GPU run (R1)</th><th scope="col">Test engine (R2, R3)</th></tr></thead><tbody>' + "".join(trs) + '</tbody></table></div>')
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/questions">Questions</a> · levers</p>'
            '<h1>The levers: where each acts and whether it pays</h1>'
            '<p class="lead">Fourteen levers, each a design choice that changes what an agent task costs.</p>'
            '<nav class="lnav" aria-label="Other pages"><a href="/what-pays">What pays →</a><a href="/gpu-check">The GPU check →</a></nav></div></section>')
    detail = (f'<section id="all-levers" data-name="the levers in one table"><div class="wrap"><h2>All {cnt} levers, with the evidence for each</h2>{figure(items)}{table}'
              '<p class="src">Each row repeats the summary of the lever\'s own page. R4: system simulation; R1: a measured GPU; R2: RTL simulation of the test engine; R3: the engine model. '
              'A lever that is not robust can still pay in many cells: the page of each lever says where.</p></div></section>')
    acts = {t: len(sl) for t, _, sl in WHERE}
    differs = [name_of(i[0], doc).lower() for i in items if i[2] == "not robust" and i[4] == "differs"]
    if not differs:
        raise SystemExit("levers_index.py: no lever with a GPU sign that differs; reword the second finding")
    answer = (f"Of {cnt} levers, only {n['robust']} clearly pay in every simulated case: {' and '.join(n_.lower() for n_ in names('robust'))}. "
              f"{n['not robust']} help only in some cases or depend on an assumption, and {n['open']} could not be simulated one at a time.")
    finds = [(f"Only {n['robust']} of the {cnt} levers ({' and '.join(n_.lower() for n_ in names('robust'))}) clearly pay in every simulated case and under every moved input.", f"{n['robust']} of {cnt} levers", ("R4",)),
             (f"For {n['not robust']} levers the gain disappears or turns into a loss in some simulated cases; for {' and '.join(differs)} the real GPU run moved the other way from the simulation.", f"{n['not robust']} of {cnt} levers", ("R4", "R1")),
             (f"{n['open']} levers were not simulated one at a time (two are simulated on other pages); each has a GPU run or a test-engine result instead, or neither.", f"{n['open']} of {cnt} levers", ("judg",))]
    return hero + detail, dict(q=QUESTION, a=answer, finds=finds, cards=cards_html, detail="The detail: every lever with its evidence rung by rung")


QUESTION = "Which levers act on the model call or the tool wait, and which pay?"
VERDICTS_LABEL = [("robust", "Pays and holds"), ("not robust", "Does not hold in every cell"), ("open", "In progress")]
