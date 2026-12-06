#!/usr/bin/env python3
"""Test for scripts/inv13_three_workloads.py (INV-31): the survival table reads the geometric mean of the per-cell ratios, keeps the medians in the
JSON, and applies the stated "under 10%" threshold to the geometric mean.

    python3 scripts/test_inv13_three_workloads.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results", "investigation")


def main():
    out = json.load(open(os.path.join(RES, "inv13_three_workloads.json")))
    raw = json.load(open(os.path.join(RES, "inv13_raw_tables.json")))["inv06"]
    rows = {r["finding"]: r for r in out["findings"]}
    r = rows["Prefix caching alone cuts task latency, energy and cost"]
    for w in ("agent", "agent-measured", "agent-public"):
        g = raw[w]["levers"]["prefix"]["cost_per_success"]
        assert r["values"][w]["cost_per_success"] == f"{g['geomean'] * 100:+.0f}%"
        assert r["median_values"][w]["cost_per_success"] == f"{g['median'] * 100:+.0f}%"
    for key in ("Adaptive", "Keep", "Swap"):
        row = next(v for k, v in rows.items() if k.startswith(key + " adds under 10%"))
        vals = {w: float(row["values"][w]["energy_per_task"].rstrip("%")) for w in row["values"]}
        assert row["survives"] == all(abs(v) < 10 for v in vals.values()), key
    assert out["survive"] == sum(r["survives"] for r in out["findings"])
    print("test_inv13_three_workloads: ok")


if __name__ == "__main__":
    main()
