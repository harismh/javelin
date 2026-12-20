#!/usr/bin/env python3
"""Separate longer confirmation of M24 on the unchanged matched binaries."""
import argparse
import json
from pathlib import Path
import statistics
from score import ROOT, m54, m53, ARMS

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("m54", type=Path)
p.add_argument("m55", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--m24", type=Path, default=ROOT / "target/jank/m24/sol/data-32768")
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
binaries = {"m54": a.m54.resolve(), "m55": a.m55.resolve()}
runs = []
for round_ in range(6):
    versions = ("m54", "m55") if round_ % 2 == 0 else ("m55", "m54")
    for version in versions:
        records, timed_out = m54.run(a.output, f"{version}-m24-{round_}",
            [binaries[version], "score", "m24", a.m24,
             ROOT / "benchmarks/relations/composition-workload.edn", "[:reading-values]", 21, 1, round_], 90)
        assert not timed_out
        first, warm = m53.stage(records, "first"), m53.stage(records, "warm")
        assert len(first) == 3 and len(warm) == 63
        assert len(m53.stage(records, "verified")) == 1
        assert m53.stage(records, "verified")[0]["checks"] == 66
        assert {r["lowering"] for r in warm if r["arm"] == "answer"} == {"fused-projection"}
        native = next(r for r in first if r["arm"] == "answer")
        assert native["logical-realized?"] == (version == "m54")
        medians = {arm: statistics.median(r["elapsed-ns"] / 1e6 for r in warm if r["arm"] == arm) for arm in ARMS}
        run = {"version": version, "round": round_, "median-ms": medians,
               "vs-ordinary": medians["answer"] / medians["ordinary"],
               "vs-prepared": medians["answer"] / medians["prepared"], "first": first, "warm": warm,
               "setup": m53.stage(records, "setup")}
        print({k: v for k, v in run.items() if k not in ("first", "warm", "setup")}, flush=True)
        runs.append(run)
pooled = {}
for version in binaries:
    selected = [r for r in runs if r["version"] == version]
    medians = {arm: statistics.median(x["elapsed-ns"] / 1e6 for r in selected for x in r["warm"] if x["arm"] == arm)
               for arm in ARMS}
    pooled[version] = {"median-ms": medians,
                       "vs-ordinary": medians["answer"] / medians["ordinary"],
                       "vs-prepared": medians["answer"] / medians["prepared"],
                       "within-gate-ordinary": sum(r["vs-ordinary"] <= 1.05 for r in selected),
                       "within-gate-prepared": sum(r["vs-prepared"] <= 1.05 for r in selected)}
print("pooled", pooled, flush=True)
(a.output / "summary.json").write_text(json.dumps({"binaries": {v: m53.sha(b) for v, b in binaries.items()},
    "rounds": 6, "repeats": 21, "setups": 1, "runs": runs, "pooled": pooled}, indent=2) + "\n")
