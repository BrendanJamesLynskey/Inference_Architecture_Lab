"""INV-40: INV-20's speed-first against capacity-first map repriced with INV-33's memory prices. One place for the figures that the
speed-first or capacity-first page, the home card, /questions, /proposals, /architect and /approaches quote.

Reads results/investigation/inv40_inv20_repriced.json (written by scripts/inv40_inv20_repriced.py) and inv20_crossover_map.json
(the simulator's price rule). Every number is computed here and registered through `arch.calc`.

  facts()         the figures
  lead()          the one-sentence answer, for cards and callouts
  chip()          the key number of a card ("31 to 36 of 36")
  finding_html()  the finding block of the speed-first or capacity-first page and the home section
"""
from arch import J, blob, calc, tag
from mdlite import table_html

INV = "results/investigation"
M40 = f"{INV}/inv40_inv20_repriced.json"
MD40 = f"{INV}/inv40_inv20_repriced.md"
M20 = f"{INV}/inv20_crossover_map.json"
KEYS = [f"{y}|{c}" for y in (2026, 2027) for c in ("low", "middle", "high")]
HEAD = "2026|middle"
NOISE = 0.28


def xr(v):
    return f"{v:.2f}x" if v < 10 else f"{v:.1f}x" if v < 100 else f"{v:.0f}x"


def c(s, why=None):
    return calc(s, why or "from " + M40)


def facts():
    R = J(M40)
    s = R["sizes"]["70b"]["summary"]
    cells = R["sizes"]["70b"]["cells"]
    n = s["rule"]["cells"]
    held = {k: s[k]["capacity_cheaper_cells"] for k in KEYS}
    hi = [k for k in KEYS if k.endswith("high")][0]
    lo_ok = [k for k in KEYS if held[k] == n]
    flips = sorted([x for x in cells if not x["at"][hi]["capacity_cheaper"]], key=lambda x: (x["t"], x["share"]))
    assert all(x["t"] == 0.0 for x in flips), "INV-40: a cell outside the coding column changes winner; the text needs rewording"
    assert all(1 / (1 + NOISE) <= x["at"][hi]["ratio"] <= 1 for x in flips), "INV-40: a changed cell is outside the seed noise; the text needs rewording"
    assert held[HEAD] == n and all(held[k] >= n - len(flips) for k in KEYS), "INV-40: the headline price point no longer holds in every cell; the text needs rewording"
    r20 = J(M20)["sizes"]["70b"]["summary"]
    return {"R": R, "s": s, "n": n, "held": held, "hi": hi, "flips": flips, "n_hi": held[hi], "lo_ok": lo_ok, "cells": cells,
            "rule_lo": r20["cost_ratio_min"], "rule_hi": r20["cost_ratio_max"], "mid": s[HEAD], "mid27": s["2027|middle"], "high": s[hi], "rule": s["rule"],
            "p": R["usd_per_device_hour"], "mem": R["memory_tables"], "r8": R["sizes"]["8b"]["summary"], "pre": R["presets_70b"]["summary"]}


def hbm(f, k):
    y, cn = k.split("|")
    return f["mem"][y]["hbm3e"][("low", "middle", "high").index(cn)]


def lead(short=False):
    """The answer in one sentence."""
    f = facts()
    n = f["n"]
    s = (f'capacity-first is cheaper in {c(str(n))} of {c(str(n))} cells of the 70B map at the lab\'s 2026 middle memory prices ({c(xr(f["mid"]["ratio_min"]))} to {c(xr(f["mid"]["ratio_max"]))} dearer for speed-first) '
         f'and in {c(str(f["n_hi"]))} of {c(str(n))} if HBM costs the reported spot price of a stack, where {c(str(len(f["flips"])))} coding-shape cells tie')
    return s


def chip():
    f = facts()
    return f'{c(str(f["n_hi"]))} to {c(str(f["n"]))} of {c(str(f["n"]))}'


def price_table():
    f = facts()
    R = f["R"]
    rows = [["simulator's rule", "n/a", c(f'${R["rule_usd_per_device_hour"]["speed"]:.2f}'), c(f'${R["rule_usd_per_device_hour"]["capacity"]:.2f}'),
             f'{c(str(f["rule"]["capacity_cheaper_cells"]))} of {c(str(f["n"]))}', f'{c(xr(f["rule"]["ratio_min"]))} to {c(xr(f["rule"]["ratio_max"]))}']]
    for k in KEYS:
        p = R["usd_per_device_hour"][k]
        sk = f["s"][k]
        rows.append([k.replace("|", " "), c(f'${hbm(f, k):.2f}'), c(f'${p["speed"]:.2f}'), c(f'${p["capacity"]:.2f}'), f'{c(str(sk["capacity_cheaper_cells"]))} of {c(str(f["n"]))}',
                     f'{c(xr(sk["ratio_min"]))} to {c(xr(sk["ratio_max"]))}'])
    return table_html(["Memory price point", "HBM3e, USD per GB", "Speed-first, USD per hour", "Capacity-first, USD per hour", "Cells where capacity-first is cheaper", "Speed-first cost over capacity-first, range over cells"],
                      rows, "The 70B map at each memory price point")


def finding_html():
    """The finding block: the repriced answer, the price table, method and caveat (drawerised by the build)."""
    f = facts()
    n = f["n"]
    fl = f["flips"]
    mid, hi = f["mid"], f["high"]
    hr = f["p"][f["hi"]]["capacity"] / f["p"][f["hi"]]["speed"]
    shares = ", ".join(c(f'{int(round(x["share"] * 100))}%') for x in fl)
    h3 = (f'At INV-33\'s memory prices capacity-first is cheaper in {c(str(n))} of {c(str(n))} cells at 2026 middle, {c(str(f["n_hi"]))} at HBM spot price.')
    body = (f'<p class="more">Capacity does not depend on what memory costs, so the map is priced again with INV-33\'s HBM3e table (2026 and 2027, low, middle and high), the four-stack chip against the one-stack SRAM chip. '
            f'At 2026 middle prices speed-first costs {c(xr(mid["ratio_min"]))} to {c(xr(mid["ratio_max"]))} as much per successful task as capacity-first, against {c(xr(f["rule"]["ratio_min"]))} to {c(xr(f["rule"]["ratio_max"]))} at the simulator\'s rule; '
            f'at 2027 middle prices {c(xr(f["mid27"]["ratio_min"]))} to {c(xr(f["mid27"]["ratio_max"]))} in {c(str(f["mid27"]["capacity_cheaper_cells"]))} of {c(str(n))} cells. '
            f'At the high corner (HBM3e {c(f"${hbm(f, f['hi']):.2f}")} a GB) the four-stack chip\'s hour costs {c(f"{hr:.2f}x")} the one-stack chip\'s, and the {c(str(len(fl)))} coding-shape cells at tool shares {shares} '
            f'fall to {c(xr(min(x["at"][f["hi"]]["ratio"] for x in fl)))} to {c(xr(max(x["at"][f["hi"]]["ratio"] for x in fl)))} (speed-first cheaper there, by up to {c(str(round((1 - min(x['at'][f['hi']]['ratio'] for x in fl)) * 100)) + '%')}); the other {c(str(f["n_hi"]))} cells keep a lead of {c(xr(min(x["at"][f["hi"]]["ratio"] for x in f["cells"] if x["at"][f["hi"]]["capacity_cheaper"])))} or more.</p>')
    method = (f'<p class="src"><b>Method.</b> {tag("R4")} INV-20\'s and INV-24\'s bracketed capacities stand (0 new runs); cost = capital x (new device-hour price over the simulator\'s) + electricity as simulated; '
              f'device-hour price from the die-cost model with INV-33\'s memory table at the same corner for both designs, an H100 anchored at $3.00 an hour. {blob(MD40)}.</p>')
    cav = ('<p class="caveat"><b>Caveat.</b> The memory prices are INV-33\'s ranges (cited, derived or assumed per entry). The GPU rental price does not move with them, and this map has no GPU rows: the four-stack chip against the best GPU is on the memory hierarchy page. '
           'The speed-first cost holds only while its cluster is kept full.</p>')
    return f'<div class="finding"><h3>{h3}</h3>{body}{method}{cav}</div><div class="tw" tabindex="0" role="region" aria-label="The map at each memory price point, scrolls sideways">{price_table()}</div>'

