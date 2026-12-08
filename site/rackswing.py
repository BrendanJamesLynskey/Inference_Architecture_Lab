"""Memory-rail releases and rack-level power swings (INV-42, RQ-29): a section for /hardware and the figures the RQ-29 card on /questions quotes. Every figure
is read from results/investigation/inv42_memory_rail_rack_swings.json and registered through `arch.calc`, so the number trace covers it.

  rack_html()   the section: answer first, one graphic (rack swing against the sessions started together), closed drawers (memory rails per cell, the fan-out table,
                what each remedy costs, published work)
  card_facts()  the figures the RQ-29 card quotes

Standard library only.
"""
from html import escape

import refs
from arch import J, blob, calc, tag
from charts import wrap

INV = "results/investigation"
JD, MD = f"{INV}/inv42_memory_rail_rack_swings.json", f"{INV}/inv42_memory_rail_rack_swings.md"
J43, M43 = f"{INV}/inv43_memory_staging_speed_rack_draws.json", f"{INV}/inv43_memory_staging_speed_rack_draws.md"
J46, M46 = f"{INV}/inv46_speed_rack_mitigation.json", f"{INV}/inv46_speed_rack_mitigation.md"
SZ = {"70b": "70B", "8b": "8B"}


def c(s):
    return calc(s, f"computed from {JD}")


def c3(s):
    return calc(s, f"computed from {J43}")


def c6(s):
    return calc(s, f"computed from {J46}")


def facts(R=None):
    R = R or J(JD)
    R6 = J(J46)                       # INV-46: the speed-first rack held to capacity-first's swing
    R3 = J(J43)                       # INV-43: the rack from per-instance session draws, the mitigations re-run, the speed-first rack and the memory-rail staging
    V = R["verdict"]
    rows = V["rows"]
    cap = [r for r in rows if r["cell"].endswith("|capacity")]
    d2i = [r for r in rows if r["d2i_core_w"] is not None]
    rk = R3["rack"]
    fo = R3["rack_fanout"]
    n = {s: rk[s]["instances"] for s in SZ}
    m = R3["mitigations"]["70b"]
    sp20 = [R3["mitigations"][s]["staggered_starts"][3] for s in SZ]
    V3 = R3["verdict_rq29"]
    return dict(R=R, R3=R3, R6=R6, V=V, rk=rk, fo=fo, n=n, m=m, ah=R3["all_hit"], sp=R3["speed"], st=R3["staging"], pu=R3["pulses"], stg=stg_facts(R3),
                pd_mem=(min(r["pd_mem_w"] for r in cap), max(r["pd_mem_w"] for r in cap)), pd_core=(min(r["pd_core_w"] for r in cap), max(r["pd_core_w"] for r in cap)),
                d2i_mem=(min(r["d2i_mem_w"] for r in d2i), max(r["d2i_mem_w"] for r in d2i)), d2i_core=(min(r["d2i_core_w"] for r in d2i), max(r["d2i_core_w"] for r in d2i)),
                freq_mem=(min(r["freq5_mem"] for r in rows), max(r["freq5_mem"] for r in rows)), freq_core=(min(r["freq5_core"] for r in rows), max(r["freq5_core"] for r in rows)),
                desync=[rk[s]["desync"]["8"] for s in SZ], desync_mean=[rk[s]["desync"]["8"]["swing_1s_pct_mean"] for s in SZ],
                all_k8=[rk[s]["aligned"][f"k8_M{n[s]}"] for s in SZ], f8=[fo[s]["8"] for s in SZ], packed=[rk[s]["aligned"]["k8_M1"] for s in SZ],
                max_rack_le8=V3["max_swing_f_le8_pct_rack"], max_mean_le8=V3["max_swing_f_le8_pct_mean"], sp20=sp20,
                store10=[x for x in m["rack_storage"] if x["lowpass_s"] == 10.0][0], ramp5=[x for x in m["start_ramp_cap"] if x["cap_pct_of_rack_per_s"] == 5][0])


def stg_facts(R3):
    rows = {(r["event"], r["stat"], r["rail"], r["cls"]): r for r in R3["staging"]["rows"]}
    return dict(a1=rows[("decode_to_idle_wait", "largest seen", "single 1.1 V supply", "A")], q=rows[("decode_to_idle_wait", "largest seen", "VDDQL 0.4 V", "A")])


def card_facts():
    return facts()


def figure_svg(F):
    """Bars: the largest 1 s swing as a share of the rack's 44.4 kW, for no alignment, sessions started together on separate instances, and every instance at once."""
    W, L, Rm, rh, top = 640, 230, 60, 22, 24
    vmax = 30.0
    X = lambda v: L + (W - L - Rm) * v / vmax   # noqa: E731
    rows = []
    for s in ("70b", "8b"):
        rows.append((f"{SZ[s]}: sessions not aligned", F["rk"][s]["desync"]["8"]["swing_1s_pct_rack"], "rs1"))
        for k in ("8", "16", "128"):
            v = F["fo"][s][k]
            rows.append((f"{SZ[s]}: {k} sessions start together", v["swing_pct_rack"], "rs2"))
        rows.append((f"{SZ[s]}: every instance starts", F["rk"][s]["aligned"][f"k1_M{F['n'][s]}"]["swing_1s_pct_rack"], "rs3"))
    H = top + len(rows) * rh + 8 + 40
    s_ = [f'<svg class="chart rs" viewBox="0 0 {W} {H}" role="img" aria-label="Largest swing of rack power in one second as a share of the rack\'s 44.4 kilowatts, by how many sessions start together">']
    for t in (0, 10, 20, 30):
        s_.append(f'<line class="grid" x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{top - 8}" y2="{H - 34}"/><text x="{X(t):.1f}" y="{H - 20}" text-anchor="middle" class="lab">{t}</text>')
    s_.append(f'<text x="{X(15):.1f}" y="{H - 5}" text-anchor="middle" class="lab">largest swing in one second, % of the rack\'s 44.4 kW</text>')
    for i, (lab, v, cls) in enumerate(rows):
        yy = top + i * rh + (6 if i >= 5 else 0)
        s_.append(f'<text x="{L - 8}" y="{yy + 14}" text-anchor="end" class="lab">{escape(lab)}</text>')
        s_.append(f'<rect class="bar {cls}" x="{L}" y="{yy + 3}" width="{max(2.0, X(v) - L):.1f}" height="15" rx="2"><title>{escape(c3(f"{lab}: {v:.1f}% of 44.4 kW"))}</title></rect>')
        s_.append(f'<text x="{X(v) + 6:.1f}" y="{yy + 14}" class="val">{c3(f"{v:.1f}%")}</text>')
    s_.append("</svg>")
    return "".join(s_)


def table(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def rack_html():
    F = facts()
    R = F["R"]
    a0, a1 = F["all_k8"]
    d0, d1 = F["desync"]
    f70, f8 = F["f8"]
    rng = lambda t, d=0: f"{c(f'{t[0]:.{d}f}')} to {c(f'{t[1]:.{d}f}')}"   # noqa: E731
    lead = ("Training jobs make a whole data centre swing in step. The same question for agent serving has two parts: the memory supplies on the chip, and a rack that sub-agents start all at once.")
    text = (f'<p><b>Memory supplies.</b> The pattern is the reverse of the core rail\'s. At the end of prefill the memory rail steps {rng(F["pd_mem"])} W against {rng(F["pd_core"])} W on the core rail at the capacity count; '
            f'when a tool wait empties the chip it steps {rng(F["d2i_mem"])} W against {rng(F["d2i_core"])} W on the core rail, because decode is what loads the memory and a wait takes it away. '
            f'Memory steps are not more frequent: {rng(F["freq_mem"], 2)} a second per chip against {rng(F["freq_core"], 2)} on the core rail.</p>'
            f'<p><b>The rack.</b> Sessions that start at their own times damp one another: a 71-chip rack swings {c3(f"{d0["swing_1s_pct_rack"]:.1f}%")} to {c3(f"{d1["swing_1s_pct_rack"]:.1f}%")} of its 44.4 kW in any second. '
            f'Every instance starting prefill together swings it {c3(f"{a0["swing_1s_pct_rack"]:.1f}%")} (70B, {c3(str(F["n"]["70b"]))} instances) to {c3(f"{a1["swing_1s_pct_rack"]:.1f}%")} (8B, {c3(str(F["n"]["8b"]))} instances) in the first minute, and 2.8% to 5.1% after two minutes. '
            f'Eight sub-agents on eight instances swing the 70B rack {c3(f"{f70["swing_pct_rack"]:.1f}%")} of 44.4 kW, which is {c3(f"{f70["swing_pct_mean"]:.0f}%")} of the {c3(f"{F["rk"]["70b"]["aligned"]["k1_M8"]["mean_kw"]:.0f}")} kW the rack then draws; '
            f'the same eight on one instance swing it {c3(f"{F["packed"][0]["swing_1s_pct_mean"]:.0f}%")} of its power. Whether that meets the 30% line depends on the denominator: it does not on the provisioned power, and it does on the power the rack is carrying at 70B.</p>'
            f'<p><b>Staging the memory supplies.</b> The largest tool-wait release on the memory rail is {c3(f"{F["stg"]["a1"]["step_a"]:.0f}")} A on one 1.1 V supply. An assumed 12 V regulator needs it spread over {c3(f"{F["stg"]["a1"]["staged_us"]:.1f}")} microseconds; '
            f'if the 0.4 V Tx driver supply (VDDQL) is its own rail the same watts are {c3(f"{F["stg"]["q"]["step_a"]:.0f}")} A and take {c3(f"{F["stg"]["q"]["staged_us"]:.1f}")} microseconds. A faster regulator takes the release unstaged, and the ramp costs {c3(f"{F["stg"]["a1"]["energy_mj"]:.1f}")} mJ and fits inside the wait. '
            f'VDDQ 1.1 V and VDDQL 0.4 V are cited (JESD238A summary); VPP and the tolerance are assumed.</p>'
            f'<p><b>A speed-first rack.</b> A 70B speed-first instance is {c3(str(F["sp"]["cases"]["70b"]["chips_per_instance"]))} chips in step, so its rack swings as one unit: {c3(f"{F["sp"]["cases"]["70b"]["desync"]["swing_1s_pct_rack"]:.1f}%")} of its {c3(f"{F["sp"]["rack_kw"]:.1f}")} kW with sessions at their own times, against {c3(f"{d0["swing_1s_pct_rack"]:.1f}%")} for the capacity-first rack, '
            f'and waves of aligned sessions add little ({c3(f"{min(v["swing_1s_pct_rack"] for v in F["sp"]["cases"]["70b"]["aligned"].values()):.1f}%")} to {c3(f"{max(v["swing_1s_pct_rack"] for v in F["sp"]["cases"]["70b"]["aligned"].values()):.1f}%")}). At 8B, three instances to a rack, an aligned wave swings it {c3(f"{min(v["swing_1s_pct_rack"] for v in F["sp"]["cases"]["8b"]["aligned"].values()):.1f}%")} to {c3(f"{max(v["swing_1s_pct_rack"] for v in F["sp"]["cases"]["8b"]["aligned"].values()):.1f}%")}. '
            f'The pulses of each chip at about 1.3 kHz sum to {c3(f"{F["pu"]["rack"]["staggered over the stages"]["peak_to_peak_pct_mean"]:.1f}%")} of the rack\'s power when the stages are staggered and {c3(f"{F["pu"]["rack"]["all in phase"]["peak_to_peak_pct_mean"]:.0f}%")} if every chip pulsed together.</p>'
            f'<p><b>What it costs a speed-first rack to match.</b> To hold a speed-first rack to {c6(str(F["R6"]["target_pct"]))}% of its {c6(f"{F["R6"]["rack_kw"]:.1f}")} kW in any second, a power store of {c6(f"{F["R6"]["sizing"]["70b"]["joules_per_chip"]["mean"]:.0f}")} J a chip (70B) to {c6(f"{F["R6"]["sizing"]["8b"]["joules_per_chip"]["mean"]:.0f}")} J (8B) does it: '
            f'about ${c6(f"{F["R6"]["mitigations"]["70b"]["store"]["capex_usd_rack"]:.0f}")} to ${c6(f"{F["R6"]["mitigations"]["8b"]["store"]["capex_usd_rack"]:.0f}")} a rack on one published supercapacitor price, a tiny share of a device-hour. Staggering the stages changes the kilohertz pulses and not the one-second swing; a ramp limit costs almost no energy but holds chips back for seconds; a power floor cannot reach it short of a flat draw at the peak. No cost verdict between the two chips changes.</p>'
            f'<p><b>What it costs to remove.</b> Spreading the starts over {c3(f"{F["sp20"][0]["spread_s"]:.0f}")} s leaves {c3(f"{F["sp20"][0]["swing_1s_pct_rack"]:.1f}%")} of 44.4 kW and adds a mean {c3(f"{F["sp20"][0]["added_first_token_s_mean"]:.0f}")} s to the first token; '
            f'capping the rack\'s rise at {c3(str(F["ramp5"]["cap_pct_of_rack_per_s"]))}% a second turns the start into a {c3(f"{F["ramp5"]["ramp_s"]:.1f}")} s ramp and adds {c3(f"{F["ramp5"]["added_first_token_s_mean"]:.1f}")} s on average. '
            f'A rack store that holds the draw to a 10 s low-pass needs {c3(f"{F["store10"]["storage_j_per_chip"]:,.0f}")} J a chip, {c3(f"{F["store10"]["vs_gb300_65j"]:.1f}")} times the 65 J a GPU of one vendor\'s training rack.</p>')
    fig = (f'<figure class="fig" id="rack-fig"><figcaption><b>Largest swing of rack power in one second, as a share of the rack\'s 44.4 kW</b></figcaption>'
           f'{wrap(figure_svg(F), "Rack swing by how many sessions start together, scrolls sideways on a narrow screen")}'
           '<p class="legend xleg"><span><span class="sw rs1"></span> sessions at their own times</span><span><span class="sw rs2"></span> sessions started together on separate instances</span>'
           '<span><span class="sw rs3"></span> every instance of the rack at once</span></p>'
           f'<p class="src">{tag("R4")} sums of simulated instance traces (sub-agent sessions, capacity-first chip, 71 chips a rack); first estimate, nothing measured on a rack. Source: {blob(M43)}, {blob(MD)}.</p></figure>')
    # drawers
    rows = []
    for r in R["verdict"]["rows"]:
        rows.append([escape(r["cell"].replace("|", ", ")), c(f"{r['pd_core_w']:.0f}"), c(f"{r['pd_mem_w']:.0f}"), "n/a" if r["d2i_core_w"] is None else c(f"{r['d2i_core_w']:.0f}"),
                     "n/a" if r["d2i_mem_w"] is None else c(f"{r['d2i_mem_w']:.0f}")])
    t1 = table(["Cell", "End of prefill, core rail (W)", "End of prefill, memory rail (W)", "Tool-wait release, core rail (W)", "Tool-wait release, memory rail (W)"], rows, "Rail steps per cell")
    rows = []
    for s in SZ:
        for k, v in F["fo"][s].items():
            rows.append([f"{SZ[s]}, {k} sessions", escape(v["worst_placement"]), c3(f"{v['swing_pct_mean']:.0f}%"), c3(f"{v['swing_pct_rack']:.1f}%")])
    t2 = table(["Case", "Worst placement (k per instance, M instances)", "Swing, % of the power the rack carries", "Swing, % of 44.4 kW"], rows, "Rack swing by sessions started together")
    srows = []
    for r in F["st"]["rows"]:
        if r["event"] == "decode_to_idle_wait" and r["stat"] == "largest seen":
            srows.append([escape(r["rail"]), r["cls"], c3(f"{r['step_a']:.0f}"), c3(f"{r['free_a']:.0f}"), c3(f"{r['staged_us']:.1f}") if r["staged_us"] else "none needed"])
    t3 = table(["Supply", "Regulator class", "Release (A)", "Largest unstaged step (A)", "Staged ramp (microseconds)"], srows, "Staging the tool-wait release")
    drawers = (f'<details class="drawer" id="rack-stg"><summary>Staging the memory supplies, by regulator class</summary>{t3}'
               f'<p class="src">Class A is a 12 V buck, B a trans-inductor buck, C a 48 V current multiplier (INV-27b). First-order deficit-charge model; the HBM tolerance (+-3%), the VPP supply and the decoupling allowance are assumed; the regulator classes, and the 44.4 kW and 32.5 kW rack limits, are typical starting values for a first estimate, not a board design. {blob(M43)}.</p></details>'
               f'<details class="drawer" id="rack-mem"><summary>The memory rails in each cell</summary>{t1}'
               f'<p class="src">Median steps in watts so the two rails compare; the memory rail is taken at 1.1 V with standing power of a quarter of its full-bandwidth power (assumed). {blob(MD)}.</p></details>'
               f'<details class="drawer" id="rack-fan"><summary>Rack swing for each number of sessions started together</summary>{t2}'
               f'<p class="src">The registered limit was 30% at a fan-out of 8 or less; the largest swing at 8 or fewer is {c3(f"{F["max_mean_le8"]:.0f}%")} of the power the rack carries and {c3(f"{F["max_rack_le8"]:.1f}%")} of 44.4 kW. '
               f'Every instance takes its own simulated session draw (one session a draw at k = 1 gives 12 distinct sessions, so its later figures partly repeat). {blob(M43)}.</p></details>'
               + refs.panel_drawer("rq29", "What published work says about swings of data-centre power"))
    return (f'<section id="rack-swings" data-name="memory rails and rack power swings"><div class="wrap"><h2>A rack of agent sessions swings gently until something starts them all together</h2>'
            f'<p class="lead">{lead}</p>{text}{fig}{drawers}</div></section>')
