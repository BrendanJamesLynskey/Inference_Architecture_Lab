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
SZ = {"70b": "70B", "8b": "8B"}


def c(s):
    return calc(s, f"computed from {JD}")


def facts(R=None):
    R = R or J(JD)
    V = R["verdict"]
    rows = V["rows"]
    cap = [r for r in rows if r["cell"].endswith("|capacity")]
    d2i = [r for r in rows if r["d2i_core_w"] is not None]
    rk = R["rack"]
    fo = R["rack_fanout"]
    n = {s: rk[s]["instances"] for s in SZ}
    m = R["mitigations"]["70b"]
    sp20 = [R["mitigations"][s]["staggered_starts"][3] for s in SZ]
    return dict(R=R, V=V, rk=rk, fo=fo, n=n, m=m,
                pd_mem=(min(r["pd_mem_w"] for r in cap), max(r["pd_mem_w"] for r in cap)), pd_core=(min(r["pd_core_w"] for r in cap), max(r["pd_core_w"] for r in cap)),
                d2i_mem=(min(r["d2i_mem_w"] for r in d2i), max(r["d2i_mem_w"] for r in d2i)), d2i_core=(min(r["d2i_core_w"] for r in d2i), max(r["d2i_core_w"] for r in d2i)),
                freq_mem=(min(r["freq5_mem"] for r in rows), max(r["freq5_mem"] for r in rows)), freq_core=(min(r["freq5_core"] for r in rows), max(r["freq5_core"] for r in rows)),
                desync=[rk[s]["desync"]["8"] for s in SZ], desync_mean=[rk[s]["desync"]["8"]["swing_1s_pct_mean"] for s in SZ],
                all_k8=[rk[s]["aligned"][f"k8_M{n[s]}"] for s in SZ], f8=[fo[s]["8"] for s in SZ], packed=[rk[s]["aligned"]["k8_M1"] for s in SZ],
                max_rack_le8=V["max_swing_f_le8_pct_rack"], max_mean_le8=V["max_swing_f_le8_pct_mean"], sp20=sp20,
                store10=[x for x in m["rack_storage"] if x["lowpass_s"] == 10.0][0], ramp5=[x for x in m["start_ramp_cap"] if x["cap_pct_of_rack_per_s"] == 5][0])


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
        s_.append(f'<rect class="bar {cls}" x="{L}" y="{yy + 3}" width="{max(2.0, X(v) - L):.1f}" height="15" rx="2"><title>{escape(c(f"{lab}: {v:.1f}% of 44.4 kW"))}</title></rect>')
        s_.append(f'<text x="{X(v) + 6:.1f}" y="{yy + 14}" class="val">{c(f"{v:.1f}%")}</text>')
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
    text = (f'<p><b>Memory supplies.</b> The pattern is the reverse of the core rail\'s. At the end of prefill the memory rail steps {rng(F["pd_mem"])} W against {rng(F["pd_core"])} W on the core rail; '
            f'when a tool wait empties the chip it steps {rng(F["d2i_mem"])} W against {rng(F["d2i_core"])} W on the core rail, because decode is what loads the memory and a wait takes it away. '
            f'Memory steps are not more frequent: {rng(F["freq_mem"], 2)} a second per chip against {rng(F["freq_core"], 2)} on the core rail.</p>'
            f'<p><b>The rack.</b> Sessions that start at their own times damp one another: a 71-chip rack swings {c(f"{d0["swing_1s_pct_rack"]:.1f}%")} to {c(f"{d1["swing_1s_pct_rack"]:.1f}%")} of its 44.4 kW in any second. '
            f'Every instance starting prefill together swings it {c(f"{a0["swing_1s_pct_rack"]:.1f}%")} (70B, {c(str(F["n"]["70b"]))} instances) to {c(f"{a1["swing_1s_pct_rack"]:.1f}%")} (8B, {c(str(F["n"]["8b"]))} instances). '
            f'Eight sub-agents on eight instances swing the 70B rack {c(f"{f70["swing_pct_rack"]:.1f}%")} of 44.4 kW, which is {c(f"{f70["swing_pct_mean"]:.0f}%")} of the {c(f"{F["R"]["rack"]["70b"]["aligned"]["k1_M8"]["mean_kw"]:.0f}")} kW the loaded rack draws; '
            f'the same eight on one instance swing it {c(f"{F["packed"][0]["swing_1s_pct_mean"]:.0f}%")} of its power. Whether that meets the 30% line depends on the denominator: it does not on the provisioned power, and it does on the power the rack is carrying at 70B.</p>'
            f'<p><b>What it costs to remove.</b> Spreading the starts over {c(f"{F["sp20"][0]["spread_s"]:.0f}")} s leaves {c(f"{F["sp20"][0]["swing_1s_pct_rack"]:.1f}%")} of 44.4 kW and adds a mean {c(f"{F["sp20"][0]["added_first_token_s_mean"]:.0f}")} s to the first token; '
            f'capping the rack\'s rise at {c(str(F["ramp5"]["cap_pct_of_rack_per_s"]))}% a second turns the start into a {c(f"{F["ramp5"]["ramp_s"]:.1f}")} s ramp and adds {c(f"{F["ramp5"]["added_first_token_s_mean"]:.1f}")} s on average; '
            f'a rack store that holds the draw to a 10 s low-pass needs {c(f"{F["store10"]["storage_j_per_chip"]:,.0f}")} J a chip, {c(f"{F["store10"]["vs_gb300_65j"]:.0f}")} times the 65 J a GPU of one vendor\'s training rack.</p>')
    fig = (f'<figure class="fig" id="rack-fig"><figcaption><b>Largest swing of rack power in one second, as a share of the rack\'s 44.4 kW</b></figcaption>'
           f'{wrap(figure_svg(F), "Rack swing by how many sessions start together, scrolls sideways on a narrow screen")}'
           '<p class="legend xleg"><span><span class="sw rs1"></span> sessions at their own times</span><span><span class="sw rs2"></span> sessions started together on separate instances</span>'
           '<span><span class="sw rs3"></span> every instance of the rack at once</span></p>'
           f'<p class="src">{tag("R4")} sums of simulated instance traces (sub-agent sessions, capacity-first chip, 71 chips a rack); first estimate, nothing measured on a rack. Source: {blob(MD)}.</p></figure>')
    # drawers
    rows = []
    for r in R["verdict"]["rows"]:
        rows.append([escape(r["cell"].replace("|", ", ")), c(f"{r['pd_core_w']:.0f}"), c(f"{r['pd_mem_w']:.0f}"), "n/a" if r["d2i_core_w"] is None else c(f"{r['d2i_core_w']:.0f}"),
                     "n/a" if r["d2i_mem_w"] is None else c(f"{r['d2i_mem_w']:.0f}")])
    t1 = table(["Cell", "End of prefill, core rail (W)", "End of prefill, memory rail (W)", "Tool-wait release, core rail (W)", "Tool-wait release, memory rail (W)"], rows, "Rail steps per cell")
    rows = []
    for s in SZ:
        for k, v in F["fo"][s].items():
            rows.append([f"{SZ[s]}, {k} sessions", escape(v["worst_placement"]), c(f"{v['swing_pct_mean']:.0f}%"), c(f"{v['swing_pct_rack']:.1f}%")])
    t2 = table(["Case", "Worst placement (k per instance, M instances)", "Swing, % of the power the rack carries", "Swing, % of 44.4 kW"], rows, "Rack swing by sessions started together")
    drawers = (f'<details class="drawer" id="rack-mem"><summary>The memory rails in each cell</summary>{t1}'
               f'<p class="src">Median steps in watts so the two rails compare; the memory rail is taken at 1.1 V with standing power of a quarter of its full-bandwidth power (assumed). {blob(MD)}.</p></details>'
               f'<details class="drawer" id="rack-fan"><summary>Rack swing for each number of sessions started together</summary>{t2}'
               f'<p class="src">The registered limit was 30% at a fan-out of 8 or less; the largest swing at 8 or fewer is {c(f"{F["max_mean_le8"]:.0f}%")} of the power the rack carries and {c(f"{F["max_rack_le8"]:.1f}%")} of 44.4 kW. '
               f'The rack is built from ten simulated session draws shared over its instances, so instances that share a draw stay in step: later-than-the-start figures are upper bounds. {blob(MD)}.</p></details>'
               + refs.panel_drawer("rq29", "What published work says about swings of data-centre power"))
    return (f'<section id="rack-swings" data-name="memory rails and rack power swings"><div class="wrap"><h2>A rack of agent sessions swings gently until something starts them all together</h2>'
            f'<p class="lead">{lead}</p>{text}{fig}{drawers}</div></section>')
