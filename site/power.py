"""The /power page: how a chip's power supply is sized for agent loads and what stops a step the supply cannot take.

Every figure is read from results/investigation/power_delivery.json (written by scripts/power_delivery.py from INV-27b and INV-32). The
layers, hazards and practice are judgement, labelled so; the one external paper quoted was read directly and its quotes are in
power_delivery.md. Standard library only."""
from html import escape

from arch import J, blob, calc, tag
from charts import hbar, wrap

PD = "results/investigation/power_delivery.json"
PDM = "results/investigation/power_delivery.md"
HAZARDS = [
    ("Load release overshoot", "An assumed 12 V regulator rises far faster than it falls, so shedding load makes the rail overshoot; the symptom is upset after a batch ends.", "Step-response simulation; a scoped release at bring-up.", "Staged release; a faster regulator class."),
    ("Over-current trip in mid-workload", "The peak exceeds the regulator or supply limit for longer than its filter; a node powers down under certain batches only.", "Power-virus vectors and corner batches against the trip thresholds.", "Enforce the excursion on the die below the trip; specify trip, filter and throttle thresholds together."),
    ("Resonance in the delivery network", "Periodic load lands on an anti-resonance or a cavity mode; a droop appears for one model, batch size or sequence length only.", "Impedance simulation from die to regulator; a sweep of kernel period at bring-up.", "Damping; staggering kernels and tiles; hardware slew limiting."),
    ("Rail noise on interfaces", "Core steps and regulator ripple reach memory and link PHYs, reference clocks and the telemetry converters.", "Joint power and signal simulation; eye scans while core load is stepped.", "Separate and filter PHY and analogue rails; ground-referenced signals; regulate PLL supplies on die."),
    ("Inrush and sequencing", "Large bulk capacitance and rails that start out of order give a supply that does not start, or latch-up.", "Inrush simulation; sequencing tests across temperature and line.", "Soft start; ordered enables; current-limited start."),
    ("Thermal runaway and hot spots", "Leakage rises with temperature and the array is a concentrated source; throttling starts below the predicted average power.", "A floor-plan thermal model; hot-spot sensors.", "Sensor density; a throttle policy designed in; a hard thermal trip."),
    ("Current-sense accuracy", "Sense-resistor or inductor-resistance tolerance and drift make the cap act at the wrong level.", "Calibrate across load and temperature against a bench measurement.", "Per-board trim; redundant sensing."),
    ("Supply hold-up and brown-out", "Input droop under a large step; resets when many nodes step together.", "A load-step test at the system supply.", "Hold-up capacitance; input-current slew control."),
    ("Rack and facility swings", "Many nodes stepping together swing the rack's draw.", "Rack telemetry and spectral monitoring.", "Staggered starts; firmware smoothing; stored energy."),
    ("Electromigration and ageing", "High current density in the grid and bumps shows as a failure rate that rises with age.", "Current-density checks across corners, counting the time-limited peak separately.", "Margin and a stated limit on excursion duty."),
    ("Clock and PLL disturbance", "Droop moves the clock; adaptive clocking depends on the PLL staying clean.", "Tone sweeps of supply noise on each PLL.", "On-die regulation of PLL supplies."),
    ("Firmware or telemetry failure", "A stuck sensor or a wedged power controller gives a needless throttle or a missed trip.", "Plausibility checks, a heartbeat and fault injection.", "A hardware-only backstop (the on-die layer and the regulator trip) and a defined safe state."),
]


def figure_gap(D):
    rows = [(d["name"].split(" (")[0], d["peak_over_avg"], f"{d['peak_over_avg']}x average", "c1") for d in D["designs"]]
    ch = hbar(rows, 8, "x", "Short-term peak core current as a multiple of the average, five design points", target=1.0, target_label="average = 1x", width=560)
    return ('<figure class="fig"><figcaption><b>The peak a supply is asked to allow is up to seven times the average</b></figcaption>' + ch +
            f'<p class="src">{tag("R4")} <span class="mtag rn">judgement</span> Assumed core rail at 0.75 V; the limit current is {min(d["limit_over_avg"] for d in D["designs"])}x to {max(d["limit_over_avg"] for d in D["designs"])}x the average and the assumed peak is a further 30% above the limit. Source: {blob(PDM)}, from INV-27b.</p></figure>')


def figure_layers(D):
    """Five layers on a log time axis. Orders of magnitude, drawn to scale of the powers of ten; not measured."""
    import math
    left, width, bh, gap, top = 215, 560, 22, 10, 8
    lo, hi = -9, 0                                       # 1 ns to 1 s, log10 seconds
    x = lambda e: left + (width - left - 20) * (e - lo) / (hi - lo)
    spans = [("Firmware power cap", -3, 0, "bar c1"), ("Scheduler pre-emption", -3, 0, "bar c3"), ("Regulator alert", -6, -3, "bar c1"),
             ("On-die current estimate", -8, -6, "bar c1"), ("On-die droop detector", -9, -7, "bar c2")]
    h = top + len(spans) * (bh + gap) + 34
    s = [f'<svg class="chart" viewBox="0 0 {width} {h}" role="img" aria-label="Where each layer of protection acts, from nanoseconds to seconds">']
    for n, (lab, a, b, cls) in enumerate(spans):
        y = top + n * (bh + gap)
        s.append(f'<text x="{left - 8}" y="{y + bh / 2 + 5}" text-anchor="end" class="lab">{escape(lab)}</text>')
        s.append(f'<rect x="{x(a):.1f}" y="{y}" width="{x(b) - x(a):.1f}" height="{bh}" rx="3" class="{cls}"/>')
    ay = top + len(spans) * (bh + gap) + 2
    for e, t in ((-9, "1 ns"), (-6, "1 µs"), (-3, "1 ms"), (0, "1 s")):
        s.append(f'<line x1="{x(e):.1f}" x2="{x(e):.1f}" y1="{top}" y2="{ay}" class="tgt"/><text x="{x(e):.1f}" y="{ay + 16}" text-anchor="middle" class="lab">{t}</text>')
    s.append("</svg>")
    return ('<figure class="fig"><figcaption><b>Each layer acts in a different time window, so no one layer is enough</b></figcaption>' + wrap("".join(s), "Layers of protection on a log time axis") +
            '<p class="src"><span class="mtag rn">judgement</span> Schematic: the bars show the order of magnitude of each layer\'s reaction time on a log scale, not a measurement. The scheduler acts before the event, so its bar is the lead time it needs. Practice described in published regulator design guides for processors.</p></figure>')


def body():
    D = J(PD)
    hero = ('<section class="hero lhero" id="top"><div class="wrap"><p class="kicker"><a href="/hardware">Hardware</a> · power delivery</p>'
            '<h1>Power delivery for agent loads</h1>'
            '<p class="lead">How a supply is sized for a chip whose load jumps, and what stops a step it cannot take.</p>'
            '<nav class="lnav" aria-label="Other pages"><a href="/hardware">The hardware page →</a><a href="/before-tape-out">Before tape-out →</a></nav></div></section>')
    p = D["prefill"]
    rows = "".join(f"<tr><th scope=\"row\">{escape(d['name'])}</th><td>{d['avg_a']}</td><td>{d['limit_a']}</td><td>{d['peak_a']}</td><td>{d['excursion_a']}</td><td>{d['staged_wake_us']}</td><td>{d['staged_release_us']}</td><td>{d['staging_cost_pct_of_token']}%</td></tr>" for d in D["designs"])
    table = ('<div class="tw" tabindex="0" role="region" aria-label="Provisioning table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Design point</th><th scope="col">Average A</th><th scope="col">Limit A</th><th scope="col">Peak A</th>'
             '<th scope="col">Excursion A (how far the peak goes above the limit)</th><th scope="col">Staged wake µs</th><th scope="col">Staged release µs</th><th scope="col">Staging cost, share of a token</th></tr></thead><tbody>' + rows + '</tbody></table></div>')
    lrows = "".join(f"<tr><th scope=\"row\">{escape(l['layer'])}</th><td>{escape(l['acts_in'])}</td><td>{escape(l['catches'])}</td><td>{escape(l['limit'])}</td></tr>" for l in D["layers"])
    ltable = ('<div class="tw" tabindex="0" role="region" aria-label="Layers table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Layer</th><th scope="col">Acts in</th><th scope="col">Catches</th><th scope="col">Limit</th></tr></thead><tbody>' + lrows + '</tbody></table></div>')
    hrows = "".join(f"<tr><th scope=\"row\">{escape(a)}</th><td>{escape(b)}</td><td>{escape(c)}</td><td>{escape(d)}</td></tr>" for a, b, c, d in HAZARDS)
    htable = ('<div class="tw" tabindex="0" role="region" aria-label="Hazards table, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Hazard</th><th scope="col">What happens</th><th scope="col">Find it early by</th><th scope="col">Design it out by</th></tr></thead><tbody>' + hrows + '</tbody></table></div>')
    pp = D["paper"]
    sec = (
        '<section id="provision" data-name="provisioning"><div class="wrap"><h2>Provisioning: sustained current plus a defined excursion</h2>'
        + figure_gap(D) + table +
        f'<p class="src">{tag("R4")} Core-rail currents from INV-27b ({blob(PDM)}). The excursion is the peak minus the limit current; staging costs are the share of a 30 ms token the staged ramps add.</p>'
        '<p>Three choices exist. Provision the regulator and board for the absolute peak: nothing trips, but phases, copper and capacitance are paid for a current only a test pattern draws. '
        'Provision for the typical load and trip: the supply is cheap and the first unusual batch takes a node down mid-job. Or provision for the sustained current plus an excursion with a stated size and duration, and make the chip keep inside it. '
        'Processors settled on the third choice years ago, with a sustained, a time-limited and an absolute figure, enforced on the die.</p></div></section>'
        '<section id="layers" data-name="the layers"><div class="wrap"><h2>Throttle in layers, with each threshold below the one after it</h2>'
        + figure_layers(D) + ltable +
        '<p>The thresholds sit in order: the firmware cap below the regulator alert, the alert below the regulator trip, so the chip acts first. Prevention comes before detection: a staged wake and release by the power manager, a scheduler that announces a large prefill before it starts, and kernel staggering so that periodic load does not sit on a resonance.</p></div></section>'
        '<section id="workload" data-name="what the workload does"><div class="wrap"><h2>What is special about agent loads</h2>'
        '<ul><li><b>Lock-step width.</b> An array of multiply-accumulate units switches as one, so every tile starting on the same edge is the worst case for the rate of change of current.</li>'
        '<li><b>Data-dependent power.</b> Zeros, sparsity and number format change toggling, so a deliberate power virus can sit well above any real workload; the safety limit has to respect it unless the throttle makes it unreachable.</li>'
        f'<li><b>Phase changes.</b> The end of prefill is the largest and most frequent release the workload makes: {p["end_of_prefill_a"][0]} to {p["end_of_prefill_a"][1]} A a chip, {p["end_of_prefill_over_tool_wait"][0]} to {p["end_of_prefill_over_tool_wait"][1]} times the release at a tool wait, and {p["end_of_prefill_over_unstaged"][0]} to {p["end_of_prefill_over_unstaged"][1]} times what an unstaged, assumed 12 V regulator takes ({p["unstaged_release_a"]} A). The largest single step is the wake into prefill after a wait, {p["wake_into_prefill_a"][0]} to {p["wake_into_prefill_a"][1]} A. '
        f'The {p["envelope_a"]} A envelope that sizes the staging is a bound, not a step the workload makes. {tag("R4")}</li>'
        f'<li><b>Resonance.</b> The 20 to 100 Hz token rate does not excite a delivery-network resonance on its own, because each step response decays in microseconds. The case that could is fine-grained alternation of tiles at 100 kHz to 1 MHz. A 2026 GPU study measured oscillations in the MHz range near the resonance of a GPU\'s network and droops above 100 mV, {D["paper_droop_over_window"]} times the {D["window_mv"]:.0f} mV window used here, and proposed staggering kernels to move them off resonance ({escape(pp["title"])}, read directly; quotes in {blob(PDM)}). It is a GPU, so its figures do not transfer; it moves the case from a possibility to an item to verify.</li></ul></div></section>'
        '<section id="hazards" data-name="the hazards"><div class="wrap"><h2>Twelve hazards, in the order they tend to be found late</h2>'
        '<details class="drawer"><summary>The twelve hazards: what happens, how to find each early, how to design it out</summary>' + htable +
        '<p class="src"><span class="mtag rn">judgement</span> The order is judgement on likelihood and the cost of finding the problem late. Only the first has a lab result behind it (INV-27b and INV-32).</p></details>'
        '<details class="drawer"><summary>Rail noise reaching memory and link interfaces, and the sensors that drive the throttle</summary>'
        '<p>Four routes carry noise to an interface: a shared return path, a change of reference plane that puts the delivery network in series with the signal, a cavity resonance coupled through vias, and supply noise on the interface\'s own rail. '
        'The victims are the memory eye (supply-induced jitter on data and strobe), link clock recovery (a phase-locked loop rejects supply noise only above its loop bandwidth, so a tone near the bandwidth passes), reference clocks, and the converters that read current and temperature for the throttle: a noisy supply there gives a false trip or a missed one.</p>'
        '<p>Find it early with a joint power and signal simulation, a noise budget for each interface taken from the PHY supplier\'s integration guide, and eye scans at bring-up while core load is stepped and a tone is swept. Reduce it by separating and filtering PHY and analogue rails, referencing fast signals to ground rather than to a noisy supply, regulating PLL supplies on the die, planning regulator frequency away from sensitive bands, and avoiding large load steps during link training. <span class="mtag rn">judgement</span></p></details>'
        '<details class="drawer"><summary>DC drop that grows with current: sensing the voltage at the die</summary>'
        '<p>Resistive drop through board planes, connector, package and bumps grows with load current, so a regulator that regulates at its own output leaves the die at its lowest voltage exactly at peak load. '
        'The fix is a differential sense pair taken from the die\'s own supply and ground at the point of interest and routed to the regulator\'s remote-sense inputs, with the taps before any package filtering. '
        'Settle the sense point (the hottest region, or the worst drop from a grid simulation), the loop stability with package and board impedance inside the feedback loop, the load line against flat regulation (a load line cuts overshoot on release, flat regulation gives DC accuracy), fail-safe resistors so an open sense line cannot drive the output to its maximum, and the sense pair\'s own exposure to noise. <span class="mtag rn">judgement</span></p></details>'
        '<details class="drawer"><summary>What is not tested</summary><p>Nothing here is measured on silicon. The currents are first estimates on assumptions B1 to B22 of INV-27b; the layers and hazards are practice, not lab results; the one external paper concerns a GPU. A measured step response of a real board and a scoped release at bring-up would test the first-order models.</p></details>'
        '</div></section>'
    )
    return hero + sec


def entry():
    return ("Power delivery for agent loads: Inference Architecture Lab",
            "How a supply is sized for a chip whose load jumps: sustained current plus an excursion, enforced on the die in layers, staged wake and release, and twelve hazards.",
            body(), False)
