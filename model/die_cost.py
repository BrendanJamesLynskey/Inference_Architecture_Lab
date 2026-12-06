"""Die cost, yield and chip cost (INV-29, RQ-21), following Hennessy and Patterson, Computer Architecture: A Quantitative
Approach, 6th ed., section 1.6 (cost of integrated circuits).

    dies per wafer = pi (d/2)^2 / A  -  pi d / sqrt(2 A)                      (H&P 1.6)
    die yield      = wafer yield / (1 + D0 A)^N                               (H&P 1.6, "Bose-Einstein")
                   = a negative binomial with clustering parameter N
    cost per good die = wafer cost / (dies per wafer x die yield)

Every input is a range (low, middle, high) with a source status: "public" (a figure from a public source, named in
`SOURCES`) or "assumed" (no source; the range says how far it is trusted). Nothing here is a quote of a price list.
`chip_cost()` adds test, memory, package and board; `price_per_hour()` converts a chip cost to a price per device-hour
by anchoring on one reference chip (the H100 at the lab's $3.00 an hour), so the model fixes the price of a design
relative to another, not the absolute level. Standard library only.
"""
import math
from dataclasses import dataclass, field

WAFER_MM = 300.0
RETICLE_MM2 = 858.0        # largest single exposure (26 mm x 33 mm), public lithography figure

SOURCES = {
    "H&P": "Hennessy and Patterson, Computer Architecture: A Quantitative Approach, 6th ed., section 1.6 (dies per wafer, die yield)",
    "CSET": "CSET (Georgetown), 'AI Chips: What They Are and Why They Matter' (2020): modelled TSMC 300 mm wafer price, 7 nm $9,346 and 5 nm $16,988 (model estimates, not price lists)",
    "ATECH": "AnandTech, 'Better Yield on 5nm than 7nm: TSMC Update on Defect Rates for N5' (25 Aug 2020): N5 at 0.10 to 0.11 defects per cm2, expected below 0.10",
    "TRENDFORCE": "TrendForce (28 Apr 2026): CoWoS wafer average selling price near $10,000 (as used in INV-27)",
    "HBMP": "HBM3E $300 to $400 per 36 GB module long-term, about $2,100 spot (INV-27, source S14)",
}


def dies_per_wafer(area_mm2, wafer_mm=WAFER_MM):
    """H&P 1.6: wafer area over die area, less the dies lost along the circumference. Returns a float (H&P rounds)."""
    a = area_mm2
    return math.pi * (wafer_mm / 2) ** 2 / a - math.pi * wafer_mm / math.sqrt(2 * a)


def die_yield(area_mm2, d0_per_cm2, n, wafer_yield=1.0):
    """H&P 1.6 die yield: wafer yield / (1 + D0 A)^N with A in cm2 (the book's form; N is its process-complexity factor,
    7.5 to 9.5 at 28 nm and 10 to 14 at 16 nm in 2017)."""
    return wafer_yield / (1.0 + d0_per_cm2 * area_mm2 / 100.0) ** n


def die_yield_nb(area_mm2, d0_per_cm2, alpha, wafer_yield=1.0):
    """The standard negative binomial yield, wafer yield x (1 + D0 A / alpha)^-alpha; it tends to the Poisson model
    exp(-D0 A) as alpha grows. alpha near 3 is the usual clustered-defect value for large dies. The chip cost uses this form."""
    return wafer_yield * (1.0 + d0_per_cm2 * area_mm2 / 100.0 / alpha) ** (-alpha)


def murphy_yield(area_mm2, d0_per_cm2):
    """Murphy's model, ((1 - exp(-D0 A)) / (D0 A))^2, an alternative that needs no clustering parameter."""
    x = d0_per_cm2 * area_mm2 / 100.0
    return 1.0 if x == 0 else ((1.0 - math.exp(-x)) / x) ** 2


def good_dies(area_mm2, d0, n, wafer_yield=1.0, form="hp"):
    y = die_yield(area_mm2, d0, n, wafer_yield) if form == "hp" else die_yield_nb(area_mm2, d0, n, wafer_yield)
    return dies_per_wafer(area_mm2) * y


def cost_per_good_die(wafer_cost, area_mm2, d0, n, wafer_yield=1.0, form="nb"):
    g = good_dies(area_mm2, d0, n, wafer_yield, form)
    return math.inf if g <= 0 else wafer_cost / g


# ---------------------------------------------------------------------------------------------------- inputs (ranges)
LO, MID, HI = 0, 1, 2


@dataclass(frozen=True)
class Node:
    name: str
    wafer_usd: tuple          # (low, middle, high)
    wafer_status: str         # "public" or "assumed"
    wafer_source: str
    d0: tuple                 # defects per cm2
    d0_source: str
    area_vs_7nm: tuple        # die area of the same logic, relative to 7 nm (a smaller die: low)
    energy_vs_7nm: tuple      # dynamic energy per operation, relative to 7 nm
    area_source: str = "assumed"


NODES = {
    "12": Node("12 nm class", (3300, 3984, 4800), "public", "CSET (modelled price $3,984 for 16/12 nm), range assumed", (0.03, 0.05, 0.09),
               "assumed; H&P gives 0.016 to 0.047 per cm2 for 16 nm in 2017", (2.2, 2.5, 2.9), (1.3, 1.6, 2.0), "assumed: a 12 nm die of the same logic is about 2.5x the 7 nm area"),
    "7": Node("7 nm class", (8000, 9346, 11000), "public", "CSET (modelled price $9,346), range assumed", (0.05, 0.08, 0.12),
              "assumed range around the mature-node figures in ATECH", (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)),
    "5": Node("5 nm class", (15000, 16988, 20000), "public", "CSET (modelled price $16,988), range assumed", (0.06, 0.10, 0.15),
              "ATECH: 0.10 to 0.11 in 2020, falling", (0.62, 0.70, 0.78), (0.75, 0.85, 0.95), "INV-08's 5 nm logic area 0.7x, range assumed"),
    "3": Node("3 nm class", (18000, 22000, 28000), "assumed", "reported prices near $20,000 for leading-edge wafers, not re-read in this run; range assumed",
              (0.06, 0.10, 0.18), "assumed (no source read)", (0.48, 0.58, 0.68), (0.60, 0.72, 0.85), "assumed, from published density claims of about 1.3x to 1.6x per step, derated"),
}

CLUSTER_N = (2.0, 3.0, 5.0)        # negative-binomial clustering parameter alpha, assumed (a smaller alpha means more clustering and a higher yield)
WAFER_YIELD = (0.95, 0.98, 1.0)    # assumed
TEST_FRACTION = (0.03, 0.06, 0.10)  # wafer sort and final test, share of the good-die cost, assumed

# memory, USD per GB
MEM_USD_PER_GB = {
    "hbm3e": ((8.3, 11.1, 58.0), "public", "HBMP: $300 to $400 per 36 GB module (long-term) to $2,100 spot; the middle is the long-term high end"),
    "lpddr5x": ((3.0, 5.0, 10.0), "assumed", "no source read; a range for a small buyer"),
    "ddr5": ((3.0, 5.0, 10.0), "assumed", "no source read; a range for a small buyer"),
}
PACKAGE_USD = {      # package assembly, interposer where used, and assembly yield loss
    "cowos": ((150.0, 200.0, 600.0), "public", "TRENDFORCE and INV-27: about $200 an interposer package at $10,000 a wafer, range assumed"),
    "organic": ((40.0, 80.0, 160.0), "assumed", "organic substrate package, no source read"),
}
BOARD_USD = ((250.0, 400.0, 900.0), "assumed", "board, power delivery and connectors per chip, no source read")
PHY_MM2 = {"hbm3e_stack": 13.0, "lpddr5x_x16": 1.4, "ddr5_ch": 5.0}   # the lab's explorer catalogue, as in INV-26 (7 nm area)


def pick(t, i):
    return t[i]


@dataclass
class Chip:
    """A chip design: its logic die (area at 7 nm), memory and package."""
    name: str
    logic_mm2_7nm: float
    memory: str                 # "hbm3e", "lpddr5x", "ddr5"
    memory_gb: float
    package: str                # "cowos" or "organic"
    extra_phy_mm2_7nm: float = 0.0   # DRAM PHY area beyond the logic allowance
    node: str = "7"


def die_area_mm2(chip, node, i=MID):
    return (chip.logic_mm2_7nm + chip.extra_phy_mm2_7nm) * NODES[node].area_vs_7nm[i]


def chip_cost(chip, i=MID, node=None, j=None, mem=None):
    """Manufacturing cost of one chip, USD. `i` picks low (0), middle (1) or high (2) for every input (a corner of the
    ranges); `j` (optional) picks a different corner for the memory and board terms only. `mem` (optional) replaces the memory price
    table, as {"hbm3e": (low, middle, high), ...} in USD per GB, for a build year (INV-33)."""
    node = node or chip.node
    nd = NODES[node]
    j = i if j is None else j
    a = die_area_mm2(chip, node, i)
    if a > RETICLE_MM2:
        return {"feasible": False, "area_mm2": a, "total": math.inf}
    wafer = nd.wafer_usd[i]
    d0 = nd.d0[i]
    n = CLUSTER_N[i]                # alpha of 5 gives the lowest yield, so index 2 is the high-cost corner
    wy = WAFER_YIELD[2 - i]
    die = cost_per_good_die(wafer, a, d0, n, wy)
    test = die * TEST_FRACTION[i]
    mem = (mem[chip.memory][j] if mem else MEM_USD_PER_GB[chip.memory][0][j]) * chip.memory_gb
    pkg = PACKAGE_USD[chip.package][0][j]
    board = BOARD_USD[0][j]
    return {"feasible": True, "area_mm2": a, "dies_per_wafer": dies_per_wafer(a), "die_yield": die_yield_nb(a, d0, n, wy), "die": die,
            "test": test, "memory": mem, "package": pkg, "board": board, "total": die + test + mem + pkg + board}


def h100_reference():
    """The anchor: an 814 mm2 die on a 5 nm-class process, five HBM3 stacks (80 GB), CoWoS, 4N priced as 5 nm."""
    return Chip("H100 anchor", 814.0 / NODES["5"].area_vs_7nm[MID], "hbm3e", 80.0, "cowos", 0.0, "5")   # 814 mm2 at 5 nm


def price_per_hour(chip, usd_per_hour_anchor=3.00, i=MID, node=None):   # call with i= as a keyword
    """Price of a device-hour relative to the H100 anchor: anchor x chip cost / H100 cost, both at the same corner."""
    c = chip_cost(chip, i, node)["total"]
    return usd_per_hour_anchor * c / chip_cost(h100_reference(), i)["total"]
