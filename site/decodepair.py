"""A decode pool beside a prefill pool, and a configurable many-chip system (INV-50): a section for /levers/speed-vs-capacity and the numbers behind it. Every figure is
read from results/investigation/inv50_decode_beside_gpus.json and registered through `arch.calc`, so the number trace covers it.

  section(n)   the section, numbered n: the answer, a closed drawer with the cost table, one with the hand-off and its links, and the next question

Standard library only.
"""
from html import escape

import refs  # noqa: F401  (kept so the module loads the same way as its neighbours)
from arch import J, blob, calc, tag

INV = "results/investigation"
JG, MG = f"{INV}/inv50_decode_beside_gpus.json", f"{INV}/inv50_decode_beside_gpus.md"
CELLS = [("70B shape t=0, 2% tool share", "70B coding, 2% tool share"), ("70B `agent-measured` preset", "70B measured agent preset"), ("70B shape t=0, 90% tool share", "70B coding, 90% tool share"),
         ("70B shape t=1, 2% tool share", "70B reasoning"), ("8B shape t=0, 2% tool share", "8B coding, 2% tool share")]
CHIPS = [("hyb", "hybrid (SRAM weights, one HBM stack)"), ("lp16", "16 LPDDR5X chips"), ("cap", "capacity-first chip")]
SHORT = {"hyb": "hybrid", "lp16": "LPDDR5X x16", "cap": "capacity-first"}


def c(s):
    return calc(s, f"computed from {JG}")


def usd(x):
    return f"${x:.4f}" if x < 0.1 else f"${x:.3f}" if x < 1 else f"${x:.2f}"


def xr(v):
    return f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def gm(xs):
    import math
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def cost(ent, s="1"):
    v = ent["seeds"].get(s) if ent else None
    return v["cost"]["usd"] if v and v.get("cost") else None


def refcost(ce, k, s="1"):
    v = ce["refs"].get(k, {}).get("seeds", {}).get(s)
    return v["usd"] if v else None


def ratios(D, key_a, key_b):
    """Per chip: the range over the cells run of (a / b), seed 1, a and b being 'gpu-res', 'gpu-stl', 'self-res' or 'alone'."""
    out = {}
    for chip, _ in CHIPS:
        xs = []
        for cell, _n in CELLS:
            ce = D["cells"][cell]
            e = ce["chips"][chip]
            g = lambda k: refcost(ce, chip) if k == "alone" else cost(e.get(k))   # noqa: E731
            a, b = g(key_a), g(key_b)
            if a and b:
                xs.append(a / b)
        out[chip] = (min(xs), max(xs)) if xs else None
    return out


def section(n):
    D = J(JG)
    res_alone = ratios(D, "gpu-res", "alone")
    stl_res = ratios(D, "gpu-stl", "gpu-res")
    self_alone = ratios(D, "self-res", "alone")
    gains = [x for cell, _n in CELLS for ch in ("hyb", "lp16") for x in [D["verdicts"][cell][ch]["configurable_gain_vs_colocated"]] if x]
    lo_a = min(v[0] for v in res_alone.values() if v)
    hi_a = max(v[1] for v in res_alone.values() if v)
    lead = (f'<p class="lead">Putting a decode pool of many-chip accelerators beside a customer\'s GPUs does not make a many-chip design cheaper, and it beats no single design in any agent cell run. '
            f'Prefilling on GPUs and decoding on the chips costs {c(xr(lo_a))} to {c(xr(hi_a))} of the same chips doing their own prefill, which is inside the noise of the measurement; sending every tool result back through the GPU pool costs '
            f'{c(xr(min(v[0] for v in stl_res.values() if v)))} to {c(xr(max(v[1] for v in stl_res.values() if v)))} as much. A system that could run either way, colocated or disaggregated, gains {c(xr(min(gains)))} to {c(xr(max(gains)))}: not worth its ports.</p>')
    ce = D["cells"]["70B shape t=0, 2% tool share"]
    h = ce["chips"]["hyb"]
    s1 = h["gpu-res"]["seeds"]["1"]
    s2 = h["gpu-stl"]["seeds"]["1"]
    text = (f'<p>Three decode chips are tried beside a pool of B200 GPUs that prefill the first call of each session and hand the KV over Ethernet at 400 Gb/s a GPU ({tag("R4")}, INV-50, link latency {c("0.8")} microseconds a hop, chip to chip {c("0.4")} microseconds a step). '
            f'After the first prompt each tool result is a small prefill appended to KV that already lives on the decode chips. Two ways to treat it: prefill it where the KV is (only the first call crosses the link, {c(f"{s1["link_gb_per_task"]:.1f}")} GB a task for the hybrid in the coding cell), '
            f'or send every step back through the GPU pool ({c(f"{s2["link_gb_per_task"]:.0f}")} GB a task, the whole context each time, and a GPU pool of {c(f"{s2["n_prefill_needed"]}")} instances or more). The first is level with the chips alone; the second is '
            f'{c(xr(stl_res["hyb"][0]))} to {c(xr(stl_res["hyb"][1]))} dearer for the hybrid. A prefill group of the same chip (the configurable system) costs {c(xr(self_alone["hyb"][0]))} to {c(xr(self_alone["lp16"][1]))} of the chips alone.</p>')
    rows = []
    for cell, nm in CELLS:
        ce = D["cells"][cell]
        for chip, cn in CHIPS:
            e = ce["chips"][chip]
            a, r, st, sf = refcost(ce, chip), cost(e.get("gpu-res")), cost(e.get("gpu-stl")), cost(e.get("self-res"))
            if not a and not r:
                continue
            f = lambda v: c(usd(v)) if v else "not run"   # noqa: E731
            rows.append(f'<tr><th scope="row">{nm}: {cn}</th><td>{f(a)}</td><td>{f(r)}</td><td>{f(st)}</td><td>{f(sf)}</td></tr>')
    drawer1 = ('<details class="drawer" id="dp-table"><summary>The table: cost per successful task, the chips alone and beside a GPU pool</summary><div class="tw" tabindex="0" role="region" aria-label="Cost per task, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Cell and decode chip</th>'
               '<th scope="col">Chips alone (own prefill)</th><th scope="col">Beside GPUs, tool results kept on the decode pool</th><th scope="col">Beside GPUs, every step through the GPU pool</th><th scope="col">With a prefill group of the same chip</th></tr></thead><tbody>'
               + "".join(rows) + f'</tbody></table></div><p class="src">{tag("R4")} Seed 1, 2026 middle memory prices, a B200 at $5.00 an hour; the GPU pool is priced as a share of a larger deployment at 70% load. A ratio inside 0.78x to 1.28x is inside the noise of a bracketed cost. Source: {blob(MG)}.</p></details>')
    L = D["links"]
    lk = []
    for chip in ("hyb", "lp16"):
        for r in L.get(chip, [])[:3]:
            lk.append(f'<tr><th scope="row">{SHORT[chip]}, {escape(r["cell"])}, {r["mode"]}</th><td>{c(f"{r["gb_s_cluster"]:.2f}")}</td><td>{c(f"{r["gb_s_per_decode_chip"]:.3f}")}</td><td>{c(f"{r["ports_400g_needed"]}")}</td></tr>')
    drawer2 = ('<details class="drawer" id="dp-links"><summary>The hand-off links: rate needed, ports, and whether the chip-to-chip links can carry it</summary><div class="tw" tabindex="0" role="region" aria-label="Hand-off rate, scrolls sideways"><table class="screen"><thead><tr><th scope="col">Design, cell and policy</th>'
               '<th scope="col">Hand-off rate at capacity, whole cluster (GB/s)</th><th scope="col">Per decode chip (GB/s)</th><th scope="col">400G ports it needs on average</th></tr></thead><tbody>' + "".join(lk) + f'</tbody></table></div>'
               f'<p class="src">{tag("R4")} A first call is a burst of one to a few gigabytes, so the ports are sized for the burst, not the average. The chip-to-chip links already needed for the split carry far more (hundreds of GB/s a chip) than the hand-off needs, so it can share them if prioritised; the simulator does not model the contention. '
               f'Power of the ports and what a low-power state would save are assumptions, in {blob(MG)}.</p></details>')
    nextq = ('<p class="nextinline"><b>Next question.</b> Which workloads are dominated by long fresh prompts, where a prefill pool of GPUs could matter, and what do the lab\'s agent presets leave out?</p>')
    return (f'<section id="decode-beside-gpus" data-name="a decode pool beside GPUs"><div class="wrap"><h2>{n}. A decode pool beside a customer\'s GPUs, and a system that can run either way</h2>{lead}{text}{drawer1}{drawer2}{nextq}</div></section>')
