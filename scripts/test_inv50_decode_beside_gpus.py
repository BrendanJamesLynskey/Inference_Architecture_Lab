"""INV-50: the paired-design result keeps its pinned facts: the rule-price recomputation reproduces the simulator's bracketed cost, tool results kept resident put far less KV on the
link than sending every step back through the prefill pool, and the public files name no company."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inv50_decode_beside_gpus as g  # noqa: E402

RES = os.path.join(HERE, "..", "results", "investigation")
R = json.load(open(os.path.join(RES, "inv50_decode_beside_gpus.json")))
RAW = json.load(open(os.path.join(RES, "inv50_raw.json")))


def test_rule_price_recomputation_reproduces_the_bracket():
    PR = g.Prices()
    n = 0
    for r in RAW["rows"]:
        if r.get("tasks_per_s") and r.get("usd_per_task"):
            c = g.paired_cost(r, PR, "rule", ceil=True)
            assert abs(c["usd"] - r["usd_per_task"]) / r["usd_per_task"] < 0.02, r["design"]
            n += 1
    assert n >= 10


def test_resident_puts_less_kv_on_the_link_than_stateless():
    s = R["cells"][g.CODING]["chips"]
    for chip in ("hyb", "lp16"):
        res = s[chip]["gpu-res"]["seeds"]["1"]["link_gb_per_task"]
        stl = s[chip]["gpu-stl"]["seeds"]["1"]["link_gb_per_task"]
        assert stl > 20 * res


def test_stateless_is_never_cheaper_than_resident():
    for cell in g.CELLS:
        for chip in g.CHIPS:
            e = R["cells"][cell]["chips"][chip]
            if "gpu-res" in e and "gpu-stl" in e and e["gpu-res"]["seeds"].get("1", {}).get("cost") and e["gpu-stl"]["seeds"].get("1", {}).get("cost"):
                assert e["gpu-stl"]["seeds"]["1"]["cost"]["usd"] > e["gpu-res"]["seeds"]["1"]["cost"]["usd"]


def test_no_company_named_in_the_public_files():
    for f in ("inv50_decode_beside_gpus.md", "inv50_decode_beside_gpus.json", "inv50_expectations.md"):
        t = open(os.path.join(RES, f), encoding="utf-8").read().lower()
        assert not any(w in t for w in ("tenstorrent", "blackhole", "wormhole", "nvidia", "rigpa", "groq", "cerebras", "etched"))
