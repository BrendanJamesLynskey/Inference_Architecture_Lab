"""Other attention types and the memory limit (INV-55): a section on /levers/kv-precision, the lever page about KV size.

Every figure is read from results/investigation/inv55_attention_types.json and registered through `arch.calc`, so the build's number trace covers it; the title and the
answer assert the claims they make, so a changed result fails the build instead of leaving a stale sentence.

  section()   the section: a conclusion title, the answer, one chart (cost per task against grouped-query attention, 1.0 line), then closed drawers
  inject()    put the section after the lever page's "Other levers" navigation (build.py calls it for levers/kv-precision.html only)

Standard library only."""
import re
from html import escape

import heroes
import refs
from arch import J, blob, calc, tag
from charts import wrap  # noqa: F401  (kept for the drawers' tables)

INV = "results/investigation"
JD, MD = f"{INV}/inv55_attention_types.json", f"{INV}/inv55_attention_types.md"
JUDG = '<span class="mtag rn">judgement</span>'
NAME = {"mla": "Latent attention (MLA)", "sw8k": "8K sliding window", "sw32k": "32K sliding window", "h4": "Hybrid, 1 layer in 4 attends", "h8": "Hybrid, 1 layer in 8 attends",
        "gqa": "Grouped-query (the reference)"}
SHORT = {"mla": "latent attention", "sw8k": "an 8K window", "sw32k": "a 32K window", "h4": "a 1-in-4 hybrid", "h8": "a 1-in-8 hybrid"}
CASE = {"coding": "70B coding, 2% tool share", "tool90": "70B coding, 90% tool share", "reasoning": "70B reasoning", "measured": "70B measured agent trace", "public": "70B public agent trajectories"}
ORDER = ["mla", "sw8k", "sw32k", "h4", "h8"]


def c(s):
    return calc(s, f"computed from {JD}")


def xr(x):
    return f"{x:.2f}x" if x < 10 else f"{x:.1f}x"


def table(head, rows, label):
    th = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" if j else f'<th scope="row">{x}</th>' for j, x in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" tabindex="0" role="region" aria-label="{escape(label)}, scrolls sideways"><table class="screen"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def comp(D, case, base, v):
    return D["simulation"]["comparisons"].get(f"{case}|{base}|{v}")


def section():
    D = J(JD)
    cap = {v: comp(D, "coding", "cap", v) for v in ORDER}
    spd = {v: comp(D, "coding", "spd", v) for v in ORDER}
    assert all(cap.values()), "inv55_attention_types.json: a capacity-first run is missing"
    lo = min(x["cost_ratio"] for x in cap.values() if x["kv_scale"] < 0.6)
    hi = max(x["cost_ratio"] for x in cap.values() if x["kv_scale"] < 0.6)
    best = min(cap, key=lambda v: cap[v]["cost_ratio"])
    kvs = sorted(x["kv_scale"] for x in cap.values())
    return D, cap, spd, lo, hi, best, kvs
