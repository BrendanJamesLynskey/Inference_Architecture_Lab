"""The design selector on /proposals (site/propsel.py): every value it shows equals the result-file cell it claims, the options are the
combinations that were run and no others, and the embedded blob carries the same values as the server-rendered default panel.
The reader below is written again here, not imported from propsel, so a slip in propsel.resolve() cannot hide itself."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "site"))
import propsel  # noqa: E402

D = propsel.data()


def load(fid):
    return json.load(open(os.path.join(ROOT, propsel.F[fid])))


FILES = {k: load(k) for k in propsel.F}


def at(node, path):
    out = [node]
    for p in path:
        nxt = []
        for x in out:
            if isinstance(x, dict):
                nxt += list(x.values()) if p == "*" else ([x[p]] if p in x else [])
            elif isinstance(x, list) and isinstance(p, int) and p < len(x):
                nxt.append(x[p])
        out = nxt
    return out


def value(p):
    if p["a"] == "one":
        return 1.0
    v = at(FILES[p["f"]], p["p"])
    if p["a"] == "len":
        return len(v[0])
    if p["a"] == "val":
        return v[0] if v and isinstance(v[0], (int, float)) else None
    xs = [x for x in v if x and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def test_every_value_equals_its_result_file_cell():
    n = 0
    for k, r in D["recs"].items():
        for who in ("me", "ref"):
            for f, p in r["prov"][who].items():
                got = value(p)
                if got is None:
                    assert r[who][f] is None, (k, who, f)
                    continue
                assert math.isclose(got, r[who][f], rel_tol=1e-12), (k, who, f, got, r[who][f])
                n += 1
    assert n > 1500


def test_shown_strings_carry_the_resolved_values():
    for k, r in D["recs"].items():
        if r.get("fail") is not None:
            continue
        me, rf, s = r["me"], r["ref"], r["s"]
        assert s["cost"].startswith(f"{propsel.usd(me['cost'])} a task") and propsel.usd(rf["cost"]) in s["cost"], k
        assert s["tok"].startswith(f"{me['tok']:.0f} tokens") and f"{rf['tok']:.0f}" in s["tok"], k
        assert s["sess"].startswith(propsel.num(me["sess"])), k
        assert s["chips"].startswith(f"{me['chips']:.0f} chips"), k
        assert propsel.xr(me["ratio"]) in s["verdict"] or r["d"] == "capacity", k


def test_options_are_exactly_the_runs():
    ids_d = {x["id"] for x in D["designs"]}
    for d in ids_d:
        assert any(k.startswith(d + "|") for k in D["recs"]), d
    for d in ids_d:
        for w, _, cell in propsel.WORKLOADS:
            for lid, l51, l49 in propsel.LINKS:
                has = f"{d}|{w}|{lid}" in D["recs"]
                if d in propsel.LOWBIT:       # INV-52 and INV-54: the design and its own same-precision capacity-first reference in the same file, cell and link
                    fid, refd = propsel.LOWBIT[d][0], propsel.LOWBIT[d][1]
                    cf = FILES[fid]["cells"].get(cell, {}).get(l51, {})
                    assert has == bool(cf.get(d, {}).get("seeds") and cf.get(refd, {}).get("seeds")), (d, w, lid)
                    continue
                c51 = FILES["51"]["cells"].get(cell, {}).get(l51, {}).get(d)
                i48 = [i for i, c in enumerate(FILES["48"]["cells"]) if c["cell"] == cell][0]
                c48 = FILES["48"]["cells"][i48]["at"]["2026|middle"].get(d)
                ran48 = lid == "5us" and bool(c48 and c48.get("seeds")) and bool(FILES["48"]["cells"][i48]["load"].get(d, {}).get("sessions_in_progress"))
                ran51 = bool(c51 and c51.get("seeds"))
                assert has == (ran48 or ran51), (d, w, lid)


def test_cost_sources_agree_where_two_exist():
    # the reference's cost is the same in INV-49 and INV-51 at the evidenced range, so a panel never mixes two references
    for cell in FILES["49"]["cost"]:
        for l51, l49 in (("lo", "low"), ("mid", "middle"), ("hi", "high")):
            a = FILES["49"]["cost"][cell]["2026|middle"].get(l49, {}).get("capacity")
            b = FILES["51"]["cells"].get(cell, {}).get(l51, {}).get("capacity")
            if a and b and b.get("gmean_usd_2026_middle"):
                assert math.isclose(a["gmean"], b["gmean_usd_2026_middle"], rel_tol=1e-9), (cell, l51)


def test_blob_matches_the_rendered_default_panel():
    import re
    html = propsel.block(None)
    blob = json.loads(re.search(r'<script type="application/json" id="ps-data">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    dk, wk, lk = blob["default"]
    r = blob["recs"][f"{dk}|{wk}|{lk}"]
    for f in ("chips", "cost", "tok", "ttft", "sess", "energy", "binding", "why", "knee", "verdict", "badge", "prec"):
        assert r["s"][f].replace("&", "&amp;")[:30] in html, f
    # the default is an 8-bit design (PROP-52), so its panel carries the 16-bit reference row; a 16-bit default would have none
    assert ("ref16" in r["s"]) == (dk in propsel.SRAM8) and (('data-row="ref16" hidden' in html) == ("ref16" not in r["s"]))
    assert len(blob["recs"]) == len(D["recs"])


def test_unrun_designs_are_not_offered_and_wording_is_plain():
    for x in D["designs"]:
        assert "B200" not in x["label"] and "H100" not in x["label"]
    for r in D["recs"].values():
        for t in r["s"].values():
            assert " we " not in f" {t} " and " our " not in f" {t} "


def test_one_session_alone_only_where_inv49_ran_it_and_ref16_only_across_precisions():
    for k, r in D["recs"].items():
        if r.get("fail") is not None:
            continue
        assert ("alone" in r["s"]) == (r["d"] in ("capacity", "speed") and "alone" in r["prov"]["me"]), k
        has16 = "ratio16" in r["prov"]["me"]
        assert ("ref16" in r["s"]) == (r["bits"] == "8-bit" and (r["d"] not in propsel.LOWBIT or has16)), k
        if "alone" in r["s"]:
            lv = {"lo": "low", "mid": "middle", "hi": "high", "5us": "5us"}[r["l"]]
            assert r["me"]["alone"] == FILES["49"]["knees"][lv][r["d"]]["alone_tok_s"], k
