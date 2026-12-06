#!/usr/bin/env python3
"""INV-33 (RQ-27): when does the DRAM shortage end, by segment, and what does it change for a first chip shipping around 2027.

The sources, dated forecasts and price anchors below were read from the web on 6 Dec 2026 and are typed in as data (a web read is not
repeatable by a script); everything derived from them is computed here: the forecast spread per segment, the quarterly price paths, the
memory price table per year (low, middle, high, each marked cited, derived or assumed), the memory term of the die-cost model
(`model/die_cost.py`, INV-29) repriced for 2026 to 2028, and the RQ-21 comparison (node against memory choice) for a 2027 build. Writes
`inv33_dram_supply_outlook.json` (the data) and `.md` (rendered from the JSON only), and `inv33_timeline.svg` (standalone drawing).

    python3 scripts/inv33_dram_supply_outlook.py

Rung R4 inputs and judgement: the forecasts are analysts' and companies' statements, not measurements; the price paths are the lab's
derivation from them. Ratios across cells are geometric means with the minimum to maximum range.
"""
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "model"))
sys.path.insert(0, HERE)
import die_cost as dc  # noqa: E402
import inv29_die_cost as g29  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
OUT_JSON = os.path.join(RES, "inv33_dram_supply_outlook.json")
OUT_MD = os.path.join(RES, "inv33_dram_supply_outlook.md")
OUT_SVG = os.path.join(RES, "inv33_timeline.svg")
READ_DATE = "2026-12-06"

# ----------------------------------------------------------------------------------------------------------------------------------
# Sources. `read`: "page" = the page was fetched and read; "summary" = only a search-result summary of the page was seen.
# ----------------------------------------------------------------------------------------------------------------------------------
SOURCES = [
    {"id": "S1", "name": "Hardware Busters, reporting TrendForce's note of 27 Nov 2026", "kind": "press on tracker", "date": "2026-11-28", "read": "page",
     "url": "https://hwbusters.com/news/trendforce-sees-dram-contract-prices-peaking-in-2027-and-falling-from-early-2028-or-sooner-if-servers-stall/"},
    {"id": "S2", "name": "Windows Latest, 30 Nov 2026 (GF Securities, TrendForce, Micron, SK hynix, Acer statements)", "kind": "press", "date": "2026-11-30", "read": "page",
     "url": "https://www.windowslatest.com/2026/11/30/ram-prices-could-be-cut-in-half-in-2028-and-even-hit-pre-ai-pricing-analysts-say-but-micron-and-sk-hynix-warn-the-shortage-isnt-ending/"},
    {"id": "S3", "name": "BuySellRam, 'When will the memory shortage end? 20 forecasts compared'", "kind": "press (compilation)", "date": "2026", "read": "page",
     "url": "https://www.buysellram.com/blog/when-will-the-memory-shortage-end/"},
    {"id": "S4", "name": "VLSI Korea Market Bulletin, 'Memory contract prices for 1Q27' (base case, pre-registered 18 Nov 2026)", "kind": "analyst note", "date": "2026-11-29", "read": "page",
     "url": "https://www.vlsi.kr/en/memory-price-ledger-1q27-mb-en/"},
    {"id": "S5", "name": "TrendForce news, 29 Sep 2026 (Samsung on HBM share of DRAM wafers; TrendForce HBM price outlook)", "kind": "tracker", "date": "2026-09-29", "read": "page",
     "url": "https://www.trendforce.com/news/2026/09/29/news-samsung-sees-hbm-taking-nearly-30-of-industry-dram-capacity-in-2027-up-from-20-currently/"},
    {"id": "S6", "name": "Japan Semiconductor Signals, 'The memory fab roadmap'", "kind": "newsletter", "date": "2026-10-18", "read": "page",
     "url": "https://japansemiconductorsignals.substack.com/p/the-memory-fab-roadmap-when-will"},
    {"id": "S7", "name": "BigGo Finance, 3 Dec 2026 (Micron at the UBS conference 1 Dec; Goldman Sachs 23 Nov; IDC 2 Dec)", "kind": "press", "date": "2026-12-03", "read": "page",
     "url": "https://finance.biggo.com/news/224ec4b4-62ac-433f-b842-6e6e1405e787"},
    {"id": "S8", "name": "memoryindex.io DRAM price page (DRAMeXchange / TrendForce spot board, read 6 Dec 2026)", "kind": "price aggregator", "date": "2026-12-06", "read": "page",
     "url": "https://memoryindex.io/dram-prices"},
    {"id": "S9", "name": "MemoryMarket (China Flash Market), '26Q4 DDR5 RDIMM contract prices rise 10%-15%'", "kind": "price tracker", "date": "2026-11-11", "read": "page",
     "url": "https://www.memorymarket.com/a/14985"},
    {"id": "S10", "name": "Silicon Analysts, HBM pricing dataset (page updated Nov 2026)", "kind": "analyst data", "date": "2026-11", "read": "page",
     "url": "https://siliconanalysts.com/data/hbm-pricing"},
    {"id": "S11", "name": "VLSI Korea Daily Silicon, 1 Nov 2026 (SK hynix 28 Oct and Samsung 29 Oct statements)", "kind": "press", "date": "2026-11-01", "read": "page",
     "url": "https://www.vlsi.kr/en/daily-silicon-2026-11-01-en/"},
    {"id": "S12", "name": "BigGo Finance, 22 Oct 2026 (Counterpoint Research at iForum 2026)", "kind": "press", "date": "2026-10-22", "read": "page",
     "url": "https://finance.biggo.com/news/c3a3fef8-8dfc-4a8b-9acf-c3ae851ea8c8"},
    {"id": "S13", "name": "Search summaries (no page read): Goldman Sachs HBM like-for-like price fall, I/O Fund HBM model, UBS Q2 2028 balance, Micron HBM sold through 2027, SemiAnalysis LPDDR5X and SOCAMM prices, TrendForce LPDDR5X Q2 2026 12 GB price, CFM/DRAMeXchange 16 GB DDR5 UDIMM contract average",
     "kind": "search result summaries", "date": "2026-12-06", "read": "summary",
     "url": "https://io-fund.com/ai-stocks/micron-stock-2028-memory-outlook"},
    {"id": "S14", "name": "Search summary (no page read): SemiAnalysis LPDDR5X and SOCAMM contract-price estimates (via eDaily, 5 Jun 2026)", "kind": "search result summary", "date": "2026-06-05", "read": "summary",
     "url": "https://en.edaily.co.kr/news/eda202606055349/"},
    {"id": "S15", "name": "Search summary (no page read): Startup Fortune and Micron FY2026 annual report on long-term supply agreements and sold-out HBM", "kind": "search result summary", "date": "2026-12-06", "read": "summary",
     "url": "https://www.sec.gov/Archives/edgar/data/0000723125/000072312526000037/a202610karscopy.pdf"},
]

# ----------------------------------------------------------------------------------------------------------------------------------
# Forecasts and statements. `t` is the decimal year at which the segment's relief is stated (None where the statement gives no date).
# `what`: "price" = first fall in contract prices; "balance" = supply meets demand; "tight" = year until which the maker says supply stays tight;
# "allocation" = year until which supply is sold out. `type`: analyst forecast, company guidance, or model.
# ----------------------------------------------------------------------------------------------------------------------------------
F = [
    # commodity DRAM (DDR5, server and PC) - contract-price and balance forecasts
    ("DDR5 and commodity DRAM", "TrendForce, bear case (note of 27 Nov 2026)", "analyst forecast", "2026-11-27", "price", 2027.75, "Contract prices reverse and begin declining in 4Q27 if server orders are cut faster.", "S1"),
    ("DDR5 and commodity DRAM", "TrendForce, base case (note of 27 Nov 2026)", "analyst forecast", "2026-11-27", "price", 2028.0, "Increases narrow through 2027, level off in 2H27, decline across all product categories from 1Q28.", "S1"),
    ("DDR5 and commodity DRAM", "Gartner (Mar 2026)", "analyst forecast", "2026-03", "price", 2027.5, "Memory prices stabilise by 1Q27, small decline in 2H27.", "S3"),
    ("DDR5 and commodity DRAM", "Citi (Jul 2026)", "analyst forecast", "2026-07", "price", 2027.5, "DRAM and NAND prices peak in 2Q27, then edge down.", "S3"),
    ("DDR5 and commodity DRAM", "Counterpoint Research, K. Kang at iForum (22 Oct 2026)", "analyst forecast", "2026-10-22", "price", 2028.0, "DRAM and NAND prices could fall 20-30% 'once 2028 arrives'; new SK hynix and Micron supply from 2027, Samsung and CXMT in 2028.", "S12"),
    ("DDR5 and commodity DRAM", "Goldman Sachs (23 Nov 2026)", "analyst forecast", "2026-11-23", "balance", 2028.0, "Supply growth exceeds demand in 2028; conventional DRAM prices could fall about 20%.", "S7"),
    ("DDR5 and commodity DRAM", "UBS (reported in search summaries)", "analyst forecast", "2026", "balance", 2028.25, "Supply and demand do not balance until Q2 2028.", "S13"),
    ("DDR5 and commodity DRAM", "AMD executive on DDR5 (Jun 2026)", "company statement", "2026-06", "balance", 2028.5, "DDR5 back to normal in 'about another two years'.", "S3"),
    ("DDR5 and commodity DRAM", "IDC (2 Dec 2026)", "analyst forecast", "2026-12-02", "balance", 2028.5, "Shortage unlikely to ease before 2H28 at the earliest.", "S7"),
    ("DDR5 and commodity DRAM", "GF Securities, J. Pu (week before 30 Nov 2026)", "analyst forecast", "2026-11-27", "price", 2028.0, "Conventional DRAM $16/GB in 2027; $8/GB in 2028 base case (-50%), $12 better-demand, $4 bear (-75%).", "S2"),
    ("DDR5 and commodity DRAM", "Nvidia CFO (Aug 2026)", "company guidance", "2026-08", "tight", 2028.0, "Supply bottleneck lasts at least through fiscal 2028 (ends Jan 2028).", "S3"),
    ("DDR5 and commodity DRAM", "Samsung (Jul 2026)", "company guidance", "2026-07", "tight", 2029.0, "Worse in 2027 than 2026 and lasting through 2028.", "S3"),
    ("DDR5 and commodity DRAM", "Micron CEO (30 Sep 2026 call; 1 Dec 2026 UBS conference)", "company guidance", "2026-12-01", "tight", 2029.0, "demand exceeds supply in both 2027 and 2028; more than 75% of 2027 output committed; no date for balance.", "S2"),
    ("DDR5 and commodity DRAM", "SK hynix CEO (Jul 2026, via Reuters)", "company guidance", "2026-07", "tight", 2031.0, "2027 the worst year; demand outstrips its capacity beyond 2030.", "S2"),
    # LPDDR5X: no segment forecast of easing was found; the base-case near-term step is the only dated figure
    ("LPDDR5X", "VLSI Korea, base case (29 Nov 2026)", "analyst forecast", "2026-11-29", "near-term price", None, "LPDDR5X contract prices +12% to +17% in 1Q27, the largest rise of the segments modelled; mobile DRAM 2027 bit demand +6% to +11% against supply +4% to +9%.", "S4"),
    ("LPDDR5X", "No LPDDR5X-specific end date found", "none", "2026-12-06", "none", None, "The searches found no LPDDR5X-specific forecast of when the shortage ends; LPDDR5X draws on the same wafers as DDR5, so the commodity forecasts are the nearest evidence (inferred, not sourced).", "S13"),
    # HBM
    ("HBM", "Samsung (29 Oct 2026)", "company guidance", "2026-10-29", "allocation", 2028.0, "2027 HBM supply sold out, price talks concluded; tight supply through 2028.", "S11"),
    ("HBM", "SK hynix (28 Oct 2026)", "company guidance", "2026-10-28", "allocation", 2030.0, "DRAM and HBM output effectively sold out through 2029 (more than half of 2027-2028 capacity under signed long-term agreements with 14 customers).", "S11"),
    ("HBM", "Micron (30 Sep 2026 call)", "company guidance", "2026-09-30", "allocation", 2028.0, "More than 75% of 2027 output committed; HBM3E and HBM4 reported sold through 2027 (search summary).", "S2"),
    ("HBM", "TrendForce (29 Sep 2026)", "analyst forecast", "2026-09-29", "price", None, "Blended HBM average selling price +121% in 2027 (more HBM4 in the mix); AI demand keeps HBM and conventional DRAM competing for wafers. No fall forecast.", "S5"),
    ("HBM", "Counterpoint Research (22 Oct 2026)", "analyst forecast", "2026-10-22", "price", None, "HBM blended ASP +121% in 2027; no HBM decline forecast.", "S12"),
    ("HBM", "Goldman Sachs (reported in search summaries)", "analyst forecast", "2026-11", "price", 2028.0, "Like-for-like HBM prices could fall more than 20% in 2028; the blended decline is about 6% once HBM4E and HBM5 enter the mix.", "S13"),
    ("HBM", "I/O Fund model (search summary)", "model", "2026", "price", 2027.0, "Assumes HBM price per bit -40% in 2027, -38% in 2028, -27% in 2029 (a model, not a market forecast).", "S13"),
]
SEGMENTS = ["DDR5 and commodity DRAM", "LPDDR5X", "HBM"]

# Capacity ramps (S6 unless stated; wafer starts are not stated by the source for most lines)
RAMPS = [
    ("SK hynix M15X, Cheongju", "DRAM and HBM", "2026", "DRAM production targeted 2026; HBM mass production H1 2026", "S6"),
    ("SK hynix Yongin Y1", "DRAM", "Feb 2027", "first cleanroom opening", "S6"),
    ("Micron Idaho Fab 1", "DRAM", "mid-2027", "initial wafer output", "S6"),
    ("Micron Tongluo, Taiwan", "DRAM", "mid-2027", "meaningful shipments", "S6"),
    ("Micron Singapore HBM packaging", "HBM", "H1 2027", "meaningful capacity contribution", "S6"),
    ("Samsung Pyeongtaek P5", "DRAM and HBM", "2028", "full-scale operations targeted", "S6"),
    ("Micron Idaho Fab 2", "DRAM", "late 2028", "initial wafer output", "S6"),
    ("CXMT Shanghai", "DRAM", "2027 (uncertain)", "production could begin", "S6"),
    ("SK hynix Yongin Y2", "DRAM", "Jun 2029", "first cleanroom opening", "S6"),
    ("Samsung Pyeongtaek P6", "DRAM", "about 2029", "operation", "S6"),
    ("SK hynix Indiana", "HBM", "H2 2029", "HBM mass production", "S6"),
]
WAFER_SHARE = [("HBM share of DRAM wafer input, three largest makers, end of 2026", 0.22, "TrendForce, S2"),
               ("HBM share of DRAM wafer input, end of 2027 (TrendForce)", 0.30, "TrendForce, S2"),
               ("HBM share of industry DRAM wafer capacity, now (Samsung EVP, 29 Sep 2026)", 0.20, "S5"),
               ("HBM share of industry DRAM wafer capacity, 2027 (Samsung EVP, 29 Sep 2026)", 0.30, "S5"),
               ("HBM share of DRAM wafers, 2027 (KB Securities, 30 Nov 2026, search summary)", 0.32, "S13")]
TRADE_RATIO = ("HBM uses about three times the wafer area per bit of conventional DRAM (industry estimate quoted in S5)", 3.0, "S5")

# ----------------------------------------------------------------------------------------------------------------------------------
# Price anchors, USD per GB, late 2026
# ----------------------------------------------------------------------------------------------------------------------------------
ANCHORS = {
    "ddr5_pc_contract": (241.667 / 16, "16 GB DDR5 UDIMM average contract $241.667 (DRAMeXchange via a search summary, Nov 2026)", "S13"),
    "ddr5_rdimm_contract": (1800.0 / 64, "DDR5 RDIMM 64 GB, CFM November 2026 quote $1,800 (module price, includes buffer and PCB)", "S9"),
    "ddr5_spot_die": (61.41 / 2, "DDR5 16 Gb die spot $61.41 on 2 Nov 2026 (DRAMeXchange / TrendForce board), 2 GB per die", "S8"),
    "lpddr5x_contract_q2_26": (145.9 / 12, "LPDDR5X 12 GB contract $145.9 in Q2 2026, +89% on the quarter (TrendForce data via a secondary aggregator, search summary)", "S13"),
    "lpddr5x_socamm_exit_26": (13.0, "SemiAnalysis estimate: SOCAMM (LPDDR5X-based) contract above $13/GB at the end of 2026; $8/GB in Q1 2026 (search summary)", "S14"),
    "hbm3e_factory_gate": (300 / 36, "HBM3E 36 GB 12-high stack about $300, factory-gate component price (Silicon Analysts, page updated Nov 2026)", "S10"),
    "hbm3e_contract_blended": (12.20, "HBM3E blended 2026 contract estimate $11.10 to $13.90 per GB, middle $12.20 (Silicon Analysts estimate, Jul 2026)", "S10"),
    "hbm3e_resale": (2100 / 36, "HBM3E 36 GB stack at $2,100 on the resale market (Seoul Economic Daily, as used in INV-27)", "S10"),
    "hbm4_contract_2027": (1300 / 36, "HBM4 36 GB 12-high contract expected about $1,300 in 2027, from about $600 in 2026 (Seoul Economic Daily, 1 Oct 2026, via Silicon Analysts)", "S10"),
}
A = {k: v[0] for k, v in ANCHORS.items()}

# Quarterly price paths for 2027, QoQ changes (low, middle, high); each entry says where it comes from
PATHS = {
    "ddr5": {"low": ([0.03, 0.0, 0.0, -0.08], "TrendForce Q1 2027 +3% (low end of +3% to +8%, S13); bear case: prices begin falling in 4Q27 (S1), -8% assumed"),
             "mid": ([0.06, 0.03, 0.0, 0.0], "GF Securities: QoQ +6%, +3%, 0%, 0% for 2027 (S2); gives the $16/GB average it states"),
             "high": ([0.08, 0.15, 0.08, 0.08], "TrendForce Q1 +8% (top of +3% to +8%); then the top of VLSI Korea's +5% to +15% for 1H and +8% for 2H (S4)")},
    "lpddr5x": {"low": ([0.12, 0.0, 0.0, -0.08], "VLSI Korea 1Q27 LPDDR5X +12% (S4); flat to 3Q; bear-case fall -8% in 4Q27 assumed (S1)"),
                "mid": ([0.145, 0.03, 0.0, 0.0], "VLSI Korea 1Q27 LPDDR5X +12% to +17%, middle +14.5% (S4); then GF Securities' +3%, 0%, 0% (S2)"),
                "high": ([0.17, 0.15, 0.08, 0.08], "VLSI Korea 1Q27 +17% (S4), then the top of its 1H and 2H ASP path (S4)")},
}
# 2028 annual average against the 2027 annual average: low = GF Securities base case (-50%), middle = halfway to flat (-25%, GF better-demand case),
# high = flat (company guidance that 2028 stays as tight as 2027). GF's bear case (-75%) is kept as a tail, outside the range.
Y28 = {"low": (0.50, "GF Securities base case, -50% (S2)"), "mid": (0.75, "GF Securities better-demand case, -25% (S2); also halfway between the analyst base case and flat"),
       "high": (1.00, "flat on 2027: Micron, Samsung and SK hynix guide that 2028 stays tight (S2, S3)")}
TAIL_28 = (0.25, "GF Securities bear case, -75% ('pre-AI pricing', S2): a tail outside the range")


def path_avg(base, qoq):
    lv, out = base, []
    for q in qoq:
        lv *= 1 + q
        out.append(lv)
    return sum(out) / 4.0, out[-1]


def price_table():
    """USD per GB by memory, year and corner, each with a status (cited, derived, assumed) and its basis."""
    T = {"hbm3e": {}, "lpddr5x": {}, "ddr5": {}}
    # DDR5: the base is the Q4 2026 level at each corner: PC contract (low), server RDIMM contract (middle), spot die (high)
    base = {"low": A["ddr5_pc_contract"], "mid": A["ddr5_rdimm_contract"], "high": A["ddr5_spot_die"]}
    T["ddr5"][2026] = {"values": [base[c] for c in ("low", "mid", "high")], "status": ["cited", "cited", "cited"],
                       "basis": ["PC DDR5 UDIMM contract (S13)", "server DDR5 RDIMM contract, CFM Nov 2026 (S9)", "DDR5 16 Gb die spot (S8)"]}
    avg27, exit27 = {}, {}
    for c in ("low", "mid", "high"):
        avg27[c], exit27[c] = path_avg(base[c], PATHS["ddr5"][c][0])
    T["ddr5"][2027] = {"values": [avg27[c] for c in ("low", "mid", "high")], "status": ["derived"] * 3,
                       "basis": [f"2026 level on the 2027 quarterly path: {PATHS['ddr5'][c][1]}" for c in ("low", "mid", "high")]}
    T["ddr5"][2028] = {"values": [avg27[c] * Y28[c][0] for c in ("low", "mid", "high")], "status": ["derived", "assumed", "assumed"],
                       "basis": [f"2027 average times {Y28[c][0]}: {Y28[c][1]}" for c in ("low", "mid", "high")]}
    # LPDDR5X
    lb = {"low": A["lpddr5x_contract_q2_26"], "mid": A["lpddr5x_socamm_exit_26"], "high": A["lpddr5x_contract_q2_26"] * 1.15 ** 2}
    T["lpddr5x"][2026] = {"values": [lb[c] for c in ("low", "mid", "high")], "status": ["cited", "cited", "assumed"],
                          "basis": ["12 GB LPDDR5X contract, Q2 2026 (S13); Q3 and Q4 rises not found", "SOCAMM (LPDDR5X) exit-2026 estimate (S14)",
                                    "Q2 2026 contract with two further quarters at +15%, the top of TrendForce's +10% to +15% for conventional DRAM in Q4 (S1, S9); assumed"]}
    a27, e27 = {}, {}
    for c in ("low", "mid", "high"):
        a27[c], e27[c] = path_avg(lb[c], PATHS["lpddr5x"][c][0])
    T["lpddr5x"][2027] = {"values": [a27[c] for c in ("low", "mid", "high")], "status": ["derived"] * 3,
                          "basis": [f"2026 level on the 2027 quarterly path: {PATHS['lpddr5x'][c][1]}" for c in ("low", "mid", "high")]}
    T["lpddr5x"][2028] = {"values": [a27[c] * Y28[c][0] for c in ("low", "mid", "high")], "status": ["derived", "assumed", "assumed"],
                          "basis": [f"2027 average times {Y28[c][0]}: {Y28[c][1]}; no LPDDR5X-specific forecast exists, DDR5's is applied" for c in ("low", "mid", "high")]}
    # HBM (3E class; HBM4 at its expected 2027 contract price is the high case)
    T["hbm3e"][2026] = {"values": [A["hbm3e_factory_gate"], A["hbm3e_contract_blended"], A["hbm3e_resale"]], "status": ["cited"] * 3,
                        "basis": ["factory-gate component price, 36 GB stack about $300 (S10)", "blended 2026 contract estimate (S10)", "resale price of a stack, $2,100 (S10)"]}
    T["hbm3e"][2027] = {"values": [A["hbm3e_factory_gate"], A["hbm3e_contract_blended"] * 1.2, A["hbm3e_resale"]], "status": ["assumed", "assumed", "assumed"],
                        "basis": ["factory-gate price unchanged: no sourced HBM price fall before 2028 (TrendForce and Counterpoint forecast a rise, S5, S12)",
                                  "2026 contract estimate +20%, the rise reported for HBM3E contract in 2026 (search summary) carried one year, assumed",
                                  "resale price persists while 2027 supply is sold out (S11); the HBM4 contract expectation, $1,300 a stack (S10), is lower"]}
    T["hbm3e"][2028] = {"values": [A["hbm3e_factory_gate"] * (1 - 0.38), A["hbm3e_contract_blended"] * 1.2 * 0.8, A["hbm4_contract_2027"]], "status": ["assumed", "derived", "assumed"],
                        "basis": ["factory-gate price less 38%, the I/O Fund model's 2028 price-per-bit fall (S13, a model)",
                                  "2027 middle less 20%, Goldman Sachs' like-for-like HBM fall of more than 20% in 2028 (S13)",
                                  "HBM4 contract-level price $1,300 a 36 GB stack (S10): the resale premium unwinds, HBM4 stays dear; assumed"]}
    return T


def mem_for_year(T, year):
    return {m: tuple(T[m][year]["values"]) for m in T}


# ----------------------------------------------------------------------------------------------------------------------------------
# Forecast spread by segment
# ----------------------------------------------------------------------------------------------------------------------------------
def spread():
    out = {}
    for seg in SEGMENTS:
        rows = [f for f in F if f[0] == seg and f[5] is not None]
        an = [f[5] for f in rows if f[2] in ("analyst forecast", "company statement") and f[4] in ("price", "balance")]
        co = [f[5] for f in rows if f[2] == "company guidance"]
        out[seg] = {"analyst_first_relief_min": min(an) if an else None, "analyst_first_relief_median": statistics.median(an) if an else None,
                    "analyst_first_relief_max": max(an) if an else None, "analyst_n": len(an),
                    "company_tight_until_min": min(co) if co else None, "company_tight_until_max": max(co) if co else None, "company_n": len(co)}
    return out


def qlabel(t):
    y = int(t)
    q = round((t - y) * 4) + 1
    return f"{y} Q{q}" if q <= 4 else f"{y + 1} Q1"


# ----------------------------------------------------------------------------------------------------------------------------------
# Die-cost feed: the memory term repriced for 2026 to 2028, and the RQ-21 comparison
# ----------------------------------------------------------------------------------------------------------------------------------
YEARS = [2026, 2027, 2028]
NODES = ["7", "5", "3"]


def price(design, size, node, mem, j, anchor_mem=None):
    """USD per device-hour: the chip priced with the year's memory table at memory corner j (other inputs at the middle), against the H100 anchor
    at its INV-29 price (anchor_mem None: the GPU's observed $3.00 an hour does not move) or priced with the same table (anchor_mem = mem)."""
    ch = g29.make(design, size, node)
    cc = dc.chip_cost(ch, dc.MID, j=j, mem=mem)
    if not cc["feasible"]:
        return None
    an = dc.chip_cost(dc.h100_reference(), dc.MID, j=j if anchor_mem else dc.MID, mem=anchor_mem)["total"]
    return 3.0 * cc["total"] / an


def cost_task(cell, design, size, node, mem, j, anchor_mem=None):
    p = price(design, size, node, mem, j, anchor_mem)
    if p is None:
        return None
    e = dc.NODES[node].energy_vs_7nm[dc.MID]
    return gm([s["capital"] * p / g29.SIM_PRICE[design] + s["energy"] * e for s in cell["seeds"]])


def gm(xs):
    return g29.gmean(xs)


def die_feed(T):
    cells = g29.cells()
    c8 = {(c["workload"], c["design"]): c for c in cells if c["model"] == "8B"}
    c70 = [c for c in cells if c["model"] == "70B"]
    rows, mem_terms = [], []
    for y in YEARS:
        mem = mem_for_year(T, y)
        for j, nm in ((0, "low"), (1, "middle"), (2, "high")):
            for design, gb, m in (("hbm-4", 96.0, "hbm3e"), ("lp8", 256.0, "lpddr5x")):
                mem_terms.append({"year": y, "corner": nm, "design": design, "memory": m, "gb": gb, "usd_per_gb": mem[m][j], "memory_usd": mem[m][j] * gb})
    mt = {(r["year"], r["corner"], r["design"]): r for r in mem_terms}
    out = {"memory_terms": mem_terms, "years": {}}
    for y in YEARS:
        mem = mem_for_year(T, y)
        yr = {}
        for anchor_name, am in (("anchor_fixed", None), ("anchor_repriced", mem)):
            # memory choice: the no-HBM chip over the four-stack chip, 8B, 7 nm 350 mm2, both memories at each memory corner and crossed
            mc = {}
            for jh in (0, 1, 2):
                for jl in (0, 1, 2):
                    rs = []
                    for w in ("interactive", "public"):
                        h = c8[(w, "hbm-4")]
                        l = c8[(w, "lp8")]
                        mix = {"hbm3e": (mem["hbm3e"][jh],) * 3, "lpddr5x": (mem["lpddr5x"][jl],) * 3, "ddr5": mem["ddr5"]}
                        rs.append(cost_task(l, "lp8", 350.0, "7", mix, 1, anchor_mem=(mix if am else None)) / cost_task(h, "hbm-4", 350.0, "7", mix, 1, anchor_mem=(mix if am else None)))
                    mc[f"hbm_{('low', 'middle', 'high')[jh]}_lpddr_{('low', 'middle', 'high')[jl]}"] = gm(rs)
            # node effect: four-stack chip, 70B and 8B cells, 7, 5, 3 nm, at both die sizes, memory at the middle
            node = []
            for c in c70 + [c8[(w, "hbm-4")] for w in ("interactive", "public")]:
                for size in g29.SIZES:
                    v = [cost_task(c, "hbm-4", size, n, mem, 1, anchor_mem=(mem if am else None)) for n in NODES]
                    node.append(max(v) / min(v))
            # node effect with the memory corner at its low and high, and cost per task of the four-stack chip
            node_c = []
            for jj in (0, 2):
                for c in c70 + [c8[(w, "hbm-4")] for w in ("interactive", "public")]:
                    for size in g29.SIZES:
                        v = [cost_task(c, "hbm-4", size, n, mem, jj, anchor_mem=(mem if am else None)) for n in NODES]
                        node_c.append(max(v) / min(v))
            hb = {nm: gm([cost_task(c, "hbm-4", 350.0, "7", mem, j, anchor_mem=(mem if am else None)) for c in [c8[(w, "hbm-4")] for w in ("interactive", "public")]]) for j, nm in ((0, "low"), (1, "middle"), (2, "high"))}
            yr[anchor_name] = {"memory_choice_ratio": mc, "memory_choice_distance_min": min(max(v, 1 / v) for v in mc.values()), "memory_choice_distance_max": max(max(v, 1 / v) for v in mc.values()),
                               "node_effect": {"gmean": gm(node), "min": min(node), "max": max(node), "n": len(node)},
                               "node_effect_memory_corners": {"max": max(node_c), "n": len(node_c)},
                               "cost_per_task_hbm4_8b": hb,
                               "memory_choice_same_corner": {k: mc[k] for k in ("hbm_low_lpddr_low", "hbm_middle_lpddr_middle", "hbm_high_lpddr_high")}}
        yr["chip_usd"] = {d: {nm: dc.chip_cost(g29.make(d, 350.0, "7"), dc.MID, j=j, mem=mem)["total"] for j, nm in ((0, "low"), (1, "middle"), (2, "high"))} for d in ("hbm-4", "lp8")}
        yr["memory_share_of_chip_middle"] = {d: mt[(y, "middle", d)]["memory_usd"] / yr["chip_usd"][d]["middle"] for d in ("hbm-4", "lp8")}
        out["years"][str(y)] = yr
    # the old assumption against the sourced ranges
    out["inv29_assumed_lpddr5x_ddr5_usd_per_gb"] = list(dc.MEM_USD_PER_GB["lpddr5x"][0])
    out["inv29_hbm3e_usd_per_gb"] = list(dc.MEM_USD_PER_GB["hbm3e"][0])
    # does 'memory choice moves cost per task more than the node' hold in each year, for the same-corner and the crossed cases
    held = {}
    for y in YEARS:
        r = out["years"][str(y)]["anchor_fixed"]
        held[str(y)] = {"node_max": r["node_effect"]["max"], "memory_distance_min": r["memory_choice_distance_min"], "memory_distance_max": r["memory_choice_distance_max"],
                        "holds_all_crossed": r["memory_choice_distance_min"] > r["node_effect"]["max"],
                        "holds_same_corner": all(max(v, 1 / v) > r["node_effect"]["max"] for v in r["memory_choice_same_corner"].values())}
    out["held_by_year"] = held
    return out


# ----------------------------------------------------------------------------------------------------------------------------------
# Verdict on RQ-27
# ----------------------------------------------------------------------------------------------------------------------------------
def verdict(S):
    d, h = S["DDR5 and commodity DRAM"], S["HBM"]
    hbm_first = [f for f in F if f[0] == "HBM" and f[5] is not None and f[4] == "price" and f[5] < d["analyst_first_relief_min"]]
    hbm_price_first_sourced = any(f[2] == "analyst forecast" and f[5] is not None and f[5] < d["analyst_first_relief_median"] for f in F if f[0] == "HBM" and f[4] == "price")
    before_2028 = any(f[5] is not None and f[5] < 2028.0 and f[2] == "analyst forecast" and f[0] == "DDR5 and commodity DRAM" for f in F)
    return {"held_in_part": True, "result": "held in part",
            "hbm_easing_first_by_a_sourced_forecast": False,
            "analyst_easing_before_2028_exists": before_2028,
            "analyst_first_relief_commodity": [d["analyst_first_relief_min"], d["analyst_first_relief_median"], d["analyst_first_relief_max"]],
            "company_tight_until_commodity": [d["company_tight_until_min"], d["company_tight_until_max"]],
            "hbm_allocation_sold_out_until": [h["company_tight_until_min"], h["company_tight_until_max"]],
            "commodity_before_hbm_sourced": False,
            "note": "No source puts HBM easing before commodity DRAM; but no source orders the two segments either: the only like-for-like HBM price fall (Goldman Sachs) is dated 2028, the same year as the commodity forecasts, and HBM allocation is sold out for 2027 by all three makers."}


def build():
    T = price_table()
    S = spread()
    DF = die_feed(T)
    return {"schema": "inv33_dram_supply_outlook_v1",
            "meta": {"rung": "R4 inputs and judgement (web sources read on " + READ_DATE + "; nothing measured on hardware)", "read_date": READ_DATE, "years": YEARS},
            "sources": SOURCES,
            "forecasts": [{"segment": f[0], "who": f[1], "type": f[2], "date": f[3], "what": f[4], "easing_year": f[5], "claim": f[6], "source": f[7]} for f in F],
            "spread": S, "ramps": [{"line": r[0], "product": r[1], "start": r[2], "milestone": r[3], "source": r[4]} for r in RAMPS],
            "wafer_share": [{"what": w[0], "share": w[1], "source": w[2]} for w in WAFER_SHARE], "hbm_wafer_trade_ratio": {"what": TRADE_RATIO[0], "ratio": TRADE_RATIO[1], "source": TRADE_RATIO[2]},
            "anchors": {k: {"usd_per_gb": v[0], "what": v[1], "source": v[2]} for k, v in ANCHORS.items()},
            "paths_2027_qoq": {m: {c: {"qoq": PATHS[m][c][0], "basis": PATHS[m][c][1]} for c in PATHS[m]} for m in PATHS},
            "y28": {c: {"factor": Y28[c][0], "basis": Y28[c][1]} for c in Y28}, "tail_28": {"factor": TAIL_28[0], "basis": TAIL_28[1]},
            "prices": {m: {str(y): T[m][y] for y in YEARS} for m in T},
            "die_cost": DF, "verdict": verdict(S),
            "timeline": {"x0": 2026.0, "x1": 2031.0, "segments": SEGMENTS}}


# ----------------------------------------------------------------------------------------------------------------------------------
# Standalone timeline drawing
# ----------------------------------------------------------------------------------------------------------------------------------
def timeline_svg(D):
    W, H, L, R, T0, rowh = 760, 300, 180, 20, 34, 76
    x0, x1 = D["timeline"]["x0"], D["timeline"]["x1"]
    px = lambda t: L + (min(max(t, x0), x1) - x0) / (x1 - x0) * (W - L - R)    # noqa: E731
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="sans-serif" font-size="11" role="img" aria-label="Shortage and easing by segment and year, with the spread of sourced forecasts">',
         '<rect width="100%" height="100%" fill="#fff"/>']
    for yr in range(2026, 2031):
        x = px(yr)
        s.append(f'<line x1="{x:.1f}" y1="{T0}" x2="{x:.1f}" y2="{H - 30}" stroke="#ccc"/><text x="{x + 3:.1f}" y="{T0 - 8}" fill="#333">{yr}</text>')
    for i, seg in enumerate(D["timeline"]["segments"]):
        y = T0 + i * rowh
        s.append(f'<text x="8" y="{y + 28}" fill="#111" font-weight="bold">{seg}</text>')
        sp = D["spread"][seg]
        end = sp["analyst_first_relief_median"] if sp["analyst_first_relief_median"] else None
        s.append(f'<rect x="{px(2026):.1f}" y="{y + 8}" width="{px(end if end else 2028.0) - px(2026):.1f}" height="18" fill="#c0504d" opacity="0.55"/>')
        if sp["analyst_first_relief_min"]:
            s.append(f'<rect x="{px(sp["analyst_first_relief_min"]):.1f}" y="{y + 8}" width="{px(sp["analyst_first_relief_max"]) - px(sp["analyst_first_relief_min"]):.1f}" height="18" fill="#e8a838" opacity="0.8"/>')
        for f in D["forecasts"]:
            if f["segment"] == seg and f["easing_year"] is not None and f["type"] != "model":
                shape = "circle" if f["type"] != "company guidance" else "rect"
                xx = px(f["easing_year"])
                col = "#1f4e79" if f["type"] != "company guidance" else "#555"
                s.append(f'<circle cx="{xx:.1f}" cy="{y + 40}" r="4" fill="{col}"/>' if shape == "circle" else f'<rect x="{xx - 4:.1f}" y="{y + 36}" width="8" height="8" fill="{col}"/>')
        if seg == "LPDDR5X":
            s.append(f'<text x="{px(2027.0):.1f}" y="{y + 60}" fill="#555">no segment forecast found; the DDR5 range is the nearest evidence</text>')
    s.append(f'<text x="{L}" y="{H - 8}" fill="#333">Red: shortage (to the median analyst first relief); orange: spread of analyst first relief; circles: analyst forecasts; squares: company guidance (tight until).</text>')
    s.append("</svg>")
    return "\n".join(s) + "\n"


# ----------------------------------------------------------------------------------------------------------------------------------
# Markdown, rendered from the JSON only
# ----------------------------------------------------------------------------------------------------------------------------------
def usd(x):
    return f"${x:,.0f}" if x >= 100 else f"${x:.2f}"


def fx(x, d=2):
    return f"{x:.{d}f}x"


def render(D):
    S = D["spread"]
    V = D["verdict"]
    P = D["prices"]
    DF = D["die_cost"]
    src = {s["id"]: s for s in D["sources"]}
    L = ["# INV-33: when will the DRAM shortage end? Supply outlook for RQ-27", "",
         f"Generated by `scripts/inv33_dram_supply_outlook.py` into `inv33_dram_supply_outlook.json`. The sources were read on {D['meta']['read_date']}; forecasts and company guidance are tagged as such and are not the lab's measurements. "
         f"Rung: {D['meta']['rung']}.", "",
         "## Question and answer", "",
         "**Question.** When do sourced forecasts say the DRAM shortage ends, by segment (DDR5, LPDDR5X, HBM), and what does it change for a first chip shipping around 2027?", "",
         f"**Answer.** No base-case forecast has contract prices falling before 2028, and none has the shortage over before 2028. For commodity DRAM (DDR5), analysts' first fall in contract prices runs from {qlabel(V['analyst_first_relief_commodity'][0])} (Gartner and Citi; TrendForce's bear case is 2027 Q4) "
         f"to {qlabel(V['analyst_first_relief_commodity'][2])} (IDC and AMD: 2H28 at the earliest), median {qlabel(V['analyst_first_relief_commodity'][1])} (TrendForce's base case is 2028 Q1); the makers guide that supply stays tight through 2028 (Samsung, Micron) and beyond 2030 (SK hynix). "
         f"For HBM the three makers say 2027 is sold out and SK hynix says its output is sold out through 2029; the only sourced like-for-like HBM price fall (Goldman Sachs) is dated 2028. "
         "No LPDDR5X-specific forecast of an end date was found. **RQ-27 held in part** (see the end of this note).", "",
         "## Forecasts by segment", "",
         "Easing year: the decimal year of the statement (2028.0 is 1 Jan 2028). `price`: first fall in contract prices; `balance`: supply meets demand; `tight`: year to which the maker says supply stays tight (given as the end of that year); `allocation`: sold out until.", "",
         "| Segment | Who | Type | Date | What | Easing year | Statement | Source |", "|---|---|---|---|---|---|---|---|"]
    for f in D["forecasts"]:
        ey = "n/a" if f["easing_year"] is None else f"{f['easing_year']:.2f}"
        L.append(f"| {f['segment']} | {f['who']} | {f['type']} | {f['date']} | {f['what']} | {ey} | {f['claim']} | {f['source']} |")
    L += ["", "### Spread by segment", "", "| Segment | Analyst first relief: earliest | median | latest | Analyst and statement count | Company tight until (end of year): earliest | latest |", "|---|---|---|---|---|---|---|"]
    for seg in D["timeline"]["segments"]:
        s = S[seg]
        f = lambda v: "n/a" if v is None else qlabel(v)    # noqa: E731
        L.append(f"| {seg} | {f(s['analyst_first_relief_min'])} | {f(s['analyst_first_relief_median'])} | {f(s['analyst_first_relief_max'])} | {s['analyst_n']} | {f(s['company_tight_until_min'])} | {f(s['company_tight_until_max'])} |")
    L += ["", "Disagreement: analysts put the first fall in contract prices between 4Q27 and 2H28; the makers' own statements run from 'tight through 2028' (Samsung, Nvidia's CFO to fiscal 2028) to 'beyond 2030' (SK hynix CEO) and a chairman of ADATA's 'another 10 years' (S3). "
          "Micron's CEO says industry bit supply growth is 'just over 20%' a year in 2027 and 2028 (S7) and that demand exceeds supply in both years.", "",
          "## Capacity ramps", "", "| Line | Product | Start | Milestone | Source |", "|---|---|---|---|---|"]
    for r in D["ramps"]:
        L.append(f"| {r['line']} | {r['product']} | {r['start']} | {r['milestone']} | {r['source']} |")
    L += ["", "Wafer starts per month are not stated by the source for most lines. Share of wafers taken by HBM:", ""]
    for w in D["wafer_share"]:
        L.append(f"- {w['what']}: {w['share'] * 100:.0f}% ({w['source']})")
    L += [f"- {D['hbm_wafer_trade_ratio']['what']} ({D['hbm_wafer_trade_ratio']['source']}): HBM taking a larger share removes commodity bits faster than the share suggests.", "",
          "Timeline of new supply: SK hynix M15X in 2026, Yongin Y1, Micron Idaho Fab 1 and Tongluo in 1H27 to mid-2027, Samsung P5 and Micron Idaho Fab 2 in 2028; Counterpoint expects new SK hynix and Micron supply from 2027 and Samsung and CXMT in 2028 (S12). "
          "Most new capacity therefore lands in 2027 to 2028, and the makers say it is already committed (Micron: more than 75% of 2027 output; SK hynix: more than half of 2027-2028 capacity under long-term agreements).", "",
          "## Prices per GB by year (USD)", "",
          "Low, middle and high are corners of a range for a small buyer, not a forecast of one price. Status: cited = read in a source; derived = computed from cited figures by the stated path; assumed = the lab's assumption. HBM is HBM3E-class; HBM4 at its expected contract price is the 2028 high case.", "",
          "| Memory | Year | Low | Middle | High | Status (low, middle, high) | Basis |", "|---|---|---|---|---|---|---|"]
    names = {"hbm3e": "HBM (3E class)", "lpddr5x": "LPDDR5X", "ddr5": "DDR5"}
    for m in ("hbm3e", "lpddr5x", "ddr5"):
        for y in D["meta"]["years"]:
            e = P[m][str(y)]
            v = e["values"]
            L.append(f"| {names[m]} | {y} | {usd(v[0])} | {usd(v[1])} | {usd(v[2])} | {', '.join(e['status'])} | low: {e['basis'][0]}; middle: {e['basis'][1]}; high: {e['basis'][2]} |")
    L += ["", f"Tail outside the 2028 range: GF Securities' bear case (-75%, 'pre-AI pricing') would put conventional DRAM at a quarter of 2027. INV-29 had assumed LPDDR5X and DDR5 at {DF['inv29_assumed_lpddr5x_ddr5_usd_per_gb'][0]:.0f}, {DF['inv29_assumed_lpddr5x_ddr5_usd_per_gb'][1]:.0f} and {DF['inv29_assumed_lpddr5x_ddr5_usd_per_gb'][2]:.0f} USD per GB (low, middle, high); "
          f"the sourced 2026 prices are {usd(P['lpddr5x']['2026']['values'][0])} to {usd(P['lpddr5x']['2026']['values'][2])} (LPDDR5X) and {usd(P['ddr5']['2026']['values'][0])} to {usd(P['ddr5']['2026']['values'][2])} (DDR5), so that assumption was low by a factor of about 3 to 6 and is replaced here.", "",
          "### Quarterly paths for 2027 (QoQ change)", "", "| Memory | Corner | Q1 | Q2 | Q3 | Q4 | Basis |", "|---|---|---|---|---|---|---|"]
    for m in ("ddr5", "lpddr5x"):
        for c in ("low", "mid", "high"):
            q = D["paths_2027_qoq"][m][c]
            L.append(f"| {names[m]} | {c} | " + " | ".join(f"{x * 100:+.1f}%" for x in q["qoq"]) + f" | {q['basis']} |")
    L += ["", "## Die-cost model fed with the ranges (INV-29 model, RQ-21 for a 2027 build)", "",
          "The memory term of `model/die_cost.py` is taken from the table above for each year; everything else is INV-29's. Chips: four HBM3E stacks (96 GB) on a 2.5D package, and eight LPDDR5X channels (256 GB) on an organic package, at 7 nm and 350 mm2 of logic. "
          "The price per device-hour is relative to the H100 anchor at $3.00 an hour: in the first case the GPU's price does not move with the memory price (it is a rental price already observed); in the second the anchor is priced with the same memory table.", "",
          "| Year | Memory term, four-stack chip (low, middle, high) | Memory term, LPDDR5X chip | Chip cost, four-stack | Chip cost, LPDDR5X | Memory share of chip, four-stack, LPDDR5X (middle) |", "|---|---|---|---|---|---|"]
    mt = {(r["year"], r["corner"], r["design"]): r for r in DF["memory_terms"]}
    for y in D["meta"]["years"]:
        r = DF["years"][str(y)]
        L.append(f"| {y} | {usd(mt[(y, 'low', 'hbm-4')]['memory_usd'])}, {usd(mt[(y, 'middle', 'hbm-4')]['memory_usd'])}, {usd(mt[(y, 'high', 'hbm-4')]['memory_usd'])} | "
                 f"{usd(mt[(y, 'low', 'lp8')]['memory_usd'])}, {usd(mt[(y, 'middle', 'lp8')]['memory_usd'])}, {usd(mt[(y, 'high', 'lp8')]['memory_usd'])} | "
                 f"{usd(r['chip_usd']['hbm-4']['low'])}, {usd(r['chip_usd']['hbm-4']['middle'])}, {usd(r['chip_usd']['hbm-4']['high'])} | "
                 f"{usd(r['chip_usd']['lp8']['low'])}, {usd(r['chip_usd']['lp8']['middle'])}, {usd(r['chip_usd']['lp8']['high'])} | {r['memory_share_of_chip_middle']['hbm-4'] * 100:.0f}%, {r['memory_share_of_chip_middle']['lp8'] * 100:.0f}% |")
    L += ["", "### Node against memory choice, by year (cost per successful task)", "",
          "Memory choice: the 8-channel LPDDR5X chip over the four-stack chip, Llama-3-8B, interactive and public workloads (geometric mean). Each memory is taken at its low, middle or high price independently (nine combinations); 'same corner' pairs equal corners. "
          "Distance = max(r, 1/r). Node effect: 7, 5 and 3 nm, four-stack chip, both die sizes, five cells; maximum ratio.", "",
          "| Year | Anchor | Node effect (geometric mean, max) | LPDDR5X over four-stack at same corners: low, middle, high | Distance over nine combinations: min, max | Memory choice larger than node in all nine? |", "|---|---|---|---|---|---|"]
    for y in D["meta"]["years"]:
        for an, nm in (("anchor_fixed", "GPU price fixed"), ("anchor_repriced", "anchor repriced")):
            r = DF["years"][str(y)][an]
            sc = r["memory_choice_same_corner"]
            L.append(f"| {y} | {nm} | {fx(r['node_effect']['gmean'])}, {fx(r['node_effect']['max'])} | {fx(sc['hbm_low_lpddr_low'])}, {fx(sc['hbm_middle_lpddr_middle'])}, {fx(sc['hbm_high_lpddr_high'])} | "
                     f"{fx(r['memory_choice_distance_min'])}, {fx(r['memory_choice_distance_max'])} | {'yes' if r['memory_choice_distance_min'] > r['node_effect']['max'] else 'no'} |")
    L += ["", "Four-stack chip, Llama-3-8B, cost per successful task (geometric mean of the two workloads, USD), memory at low, middle, high:", ""]
    for y in D["meta"]["years"]:
        h = DF["years"][str(y)]["anchor_fixed"]["cost_per_task_hbm4_8b"]
        L.append(f"- {y}: {h['low']:.4f}, {h['middle']:.4f}, {h['high']:.4f}")
    hb = DF["held_by_year"]
    L += ["", "## Expectation and result", "",
          "**Expectation (written before the research, `docs/investigation.md`):** Commodity DRAM (DDR5, LPDDR5X) loosens before HBM, as new capacity lands in 2027-2028, while HBM stays allocated to large buyers through 2027; so a first chip shipping around 2027 should plan on LPDDR availability and price ranges wider than today's. "
          "Contradicted if sourced forecasts put HBM easing first, or no easing before 2028.", "",
          f"**Result: held in part.** Not contradicted: no sourced forecast puts HBM easing first, and the TrendForce bear case (4Q27), Citi (peak 2Q27) and Gartner (small fall in 2H27) put some easing before 2028, although the base cases and the makers' guidance do not (first fall 1Q28 or later). "
          "Held: new capacity lands in 2027 to 2028 and is mostly committed; HBM 2027 is sold out at all three makers; ranges are wider than today's. "
          f"Not shown: that commodity DRAM loosens before HBM. No source orders the two; the one like-for-like HBM price fall (Goldman Sachs) is in 2028, the same year as the commodity forecasts, and HBM taking {D['wafer_share'][3]['share'] * 100:.0f}% to {D['wafer_share'][4]['share'] * 100:.0f}% of wafers in 2027 may prolong the commodity shortage. "
          f"For LPDDR5X the 'plan on availability' half rests on inference: no LPDDR5X-specific forecast exists, and VLSI Korea's base case has LPDDR5X rising 12% to 17% in 1Q27, the steepest of the segments it models.", "",
          "### What it changes for a first chip shipping around 2027 (judgement)", "",
          f"- **HBM access for a small buyer.** Sold out for 2027 at Samsung, SK hynix and (above 75% committed) Micron, with long-term agreements and, reportedly, prepayment favouring large buyers (S15, search summary: no source states the terms offered to small buyers). A first chip should assume no HBM allocation in 2027 and treat any quote at or near the resale price as the planning case (2027 HBM high {usd(P['hbm3e']['2027']['values'][2])} a GB).",
          f"- **LPDDR5X and DDR5 price.** About {usd(P['lpddr5x']['2026']['values'][1])} a GB (LPDDR5X) and {usd(P['ddr5']['2026']['values'][0])} to {usd(P['ddr5']['2026']['values'][2])} (DDR5) in late 2026, against INV-29's assumed {DF['inv29_assumed_lpddr5x_ddr5_usd_per_gb'][1]:.0f}. For 2027 the middle case is {usd(P['lpddr5x']['2027']['values'][1])} (LPDDR5X) and {usd(P['ddr5']['2027']['values'][1])} (DDR5); for 2028, {usd(P['lpddr5x']['2028']['values'][0])} to {usd(P['lpddr5x']['2028']['values'][2])} (LPDDR5X). "
          "The 256 GB LPDDR5X chip's memory alone costs more than the four-stack chip's HBM in the middle case, so the no-HBM route is no longer the cheap one.",
          "- **Lead times and allocation risk.** Not found as figures: no source in this search gives a lead time for LPDDR5X or DDR5 components for a small buyer. Allocation, not price, is the risk to plan for: makers sell out long-term, and Nvidia's SOCAMM reports show LPDDR5X supply tight too (S14, search summary).",
          "- **Planning range.** A chip priced in 2027 should carry memory at the 2027 high end; one priced for 2028 volume can assume a fall, but the makers' guidance (tight through 2028) is as sourced as the analysts' (fall from 1Q28).", "",
          "### Does 'memory choice moves cost per task more than the node' still hold?", ""]
    for y in D["meta"]["years"]:
        h = hb[str(y)]
        L.append(f"- {y}: node at most {fx(h['node_max'])}; memory choice {fx(h['memory_distance_min'])} to {fx(h['memory_distance_max'])} over nine price combinations; holds in all nine: {'yes' if h['holds_all_crossed'] else 'no'}; holds when both memories are at the same corner: {'yes' if h['holds_same_corner'] else 'no'}.")
    L += ["", "## Limits", "",
          "- The forecasts are analysts' and companies' statements as reported by the press and trackers named in each row; several pages are secondary reports of a tracker's note (S1, S2, S7, S12) and the search-summary rows (S13 to S15) were not read in full. TrendForce's own release, Goldman Sachs' and Counterpoint's reports were not read.",
          "- Price levels mix bases (module contract, die spot, factory-gate, resale); the table says which. HBM $/GB bases differ by a factor of 7 in 2026 (S10).",
          "- 2027 and 2028 prices are derived from the stated paths; the paths for the low and high corners combine the most favourable or least favourable cited quarterly changes and are a corner of a range, not a forecast. 2028 uses GF Securities' single published scenario set.",
          "- The die-cost model is INV-29's (wafer prices modelled, other inputs assumed); only the memory term changes. The 8-channel LPDDR5X chip is priced at 256 GB and the four-stack chip at 96 GB as in INV-29; the simulated throughput of both designs is unchanged.",
          "- No LPDDR5X-specific forecast, no lead-time figures and no small-buyer allocation terms were found."]
    return "\n".join(L) + "\n"


def main():
    D = build()
    with open(OUT_JSON, "w") as f:
        json.dump(D, f, indent=1, sort_keys=True)
        f.write("\n")
    D2 = json.load(open(OUT_JSON))
    with open(OUT_MD, "w") as f:
        f.write(render(D2))
    with open(OUT_SVG, "w") as f:
        f.write(timeline_svg(D2))
    print(f"wrote {os.path.basename(OUT_JSON)}, .md and timeline svg")


if __name__ == "__main__":
    main()
