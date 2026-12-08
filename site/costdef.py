"""What "cost per successful task" counts, and how much of it is electricity (brief PROP-FLOW, added 8 Dec).

Cost per successful task in the simulator is priced device-hours (the hardware, by the simulator's stated price rule) plus electricity
(energy x PUE x price per kWh, `Disaggregated_Inference_Sim/examples/memory_hierarchy.py`: PUE 1.3, $0.08 per kWh), over the tasks that meet their latency
targets. This module reads the electricity share from the results files (INV-48, INV-51, INV-52), asserts what the page's sentences say, and supplies:

  facts()          the shares and the 70B-coding energy figures, every number registered as computed
  definition()     the one-time sentence that build.py inserts under the hero of every page that uses a cost word
  glossary_tail()  the sentence added to the glossary entry "Cost per successful task"
  needs_definition(page_html) whether a built page's text uses cheap / dearer / cost per task / costs Nx
"""
import re

from arch import J, calc

INV = "results/investigation"
F48, F51, F52 = f"{INV}/inv48_hybrid_sram_kv.json", f"{INV}/inv51_raw.json", f"{INV}/inv52_sram_fp8.json"
PUE, USD_KWH = 1.3, 0.08
K = PUE * USD_KWH / 3600           # dollars per kJ
_F = []


def facts():
    if _F:
        return _F[0]
    sh = []
    d52 = J(F52)["cells"]
    for cell, v in d52.items():
        for des, e in v["mid"].items():
            for r in e["seeds"].values():
                if r.get("energy_kj") and r.get("usd_2026_middle"):
                    sh.append(r["energy_kj"] * K / r["usd_2026_middle"])
    n52 = len(sh)
    for c in J(F48)["cells"]:
        for des, L in c["load"].items():
            g = c["at"]["2026|middle"].get(des)
            if g and L.get("energy_kj_per_task") and g.get("gmean"):
                sh.append(L["energy_kj_per_task"] * K / g["gmean"])
    for x in J(F51)["rows"]:                                   # at the simulator's price rule: usd_energy over usd_per_task
        if x.get("usd_per_task") and x.get("usd_energy") is not None:
            sh.append(x["usd_energy"] / x["usd_per_task"])
    lo, hi = min(sh), max(sh)
    assert 0.001 < lo and hi < 0.05, "INV-48, 51, 52: electricity is no longer a few percent of cost per task; the wording ('hardware dominates') needs a rethink"
    cell = d52["70B shape t=0, 2% tool share"]["mid"]
    mean = lambda d, k: sum(r[k] for r in cell[d]["seeds"].values()) / len(cell[d]["seeds"])      # noqa: E731
    c52 = {d: (mean(d, "energy_kj"), mean(d, "energy_kj") * K / mean(d, "usd_2026_middle")) for d in ("cap-fp8", "spd-fp8", "hyb-fp8")}
    s_lo, s_hi = min(v[1] for v in c52.values()), max(v[1] for v in c52.values())
    assert 0.008 < s_lo and s_hi < 0.02, "INV-52: electricity's share in the 70B coding cell moved; the wording needs a rethink"
    why = f"electricity share of cost per task, computed from {F48}, {F51}, {F52}"
    p = lambda v: calc(f"{v * 100:.1f}%", why)     # noqa: E731
    k = lambda v: calc(f"{v:.1f}", why)             # noqa: E731
    out = dict(lo=p(lo), hi=p(hi), s_lo=p(s_lo), s_hi=p(s_hi), cap_kj=k(c52["cap-fp8"][0]), spd_kj=k(c52["spd-fp8"][0]), hyb_kj=k(c52["hyb-fp8"][0]),
               hyb_x=calc(f"{c52['hyb-fp8'][0] / c52['cap-fp8'][0]:.1f}x", why), raw=dict(lo=lo, hi=hi, s_lo=s_lo, s_hi=s_hi, n52=n52, c52=c52))
    assert c52["hyb-fp8"][0] > 1.5 * c52["cap-fp8"][0] and abs(c52["spd-fp8"][0] / c52["cap-fp8"][0] - 1) < 0.1, "INV-52: the energy per task of the three designs moved; the energy sentence needs rewording"
    _F.append(out)
    return out


def glossary_tail():
    f = facts()
    return (f"Electricity is about {f['lo']} to {f['hi']} of it across the runs that report both (INV-48, INV-51, INV-52), so a gap in cost per task between designs is mostly a gap in hardware; "
            "energy per task is reported separately and can differ where cost does not.")


def definition():
    f = facts()
    return ('<p class="src costdef" id="cost-defined"><b>Cost here</b> means hardware and electricity per successful task, almost all of it hardware (electricity is '
            f'{f["lo"]} to {f["hi"]}). Success means 90% of model calls inside the latency targets (first token 2 s, 30 ms a token). <a href="/glossary#g-cost-per-task">Definition</a>.</p>')


def words():
    """Words the one-time definition adds to a page's visible text (flow.py adds them to that page's budgets)."""
    return len(re.sub(r"<[^>]+>", " ", definition()).split())


WORDS = re.compile(r"cheap|dearer|cost per (?:successful )?task|costs? [0-9]", re.I)


def needs_definition(text):
    return bool(WORDS.search(text))
