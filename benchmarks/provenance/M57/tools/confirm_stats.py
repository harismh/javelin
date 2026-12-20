#!/usr/bin/env python3
"""Independent longer confirmation of STATS query 23."""
import argparse
import json
from pathlib import Path
import statistics
from score import ROOT, m54, m53

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("binary", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--stats", type=Path, default=ROOT / "target/jank/stats-ceb")
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
arms = ("ordinary", "prepared", "answer")
runs = []
for round_ in range(6):
    rows, timed_out = m54.run(a.output, f"stats23-{round_}",
        [a.binary.resolve(), "score", "stats", a.stats, a.stats / "queries.edn", "[23]", 9, 1, round_], 90)
    assert not timed_out
    first, warm = m53.stage(rows, "first"), m53.stage(rows, "warm")
    assert len(first) == 3 and len(warm) == 27
    verified = m53.stage(rows, "verified")
    assert len(verified) == 1 and verified[0]["checks"] == 30
    assert {r["lowering"] for r in warm if r["arm"] == "answer"} == {"weighted-tree"}
    assert next(r for r in first if r["arm"] == "answer")["logical-realized?"] is False
    medians = {arm: statistics.median(r["elapsed-ns"] / 1e6 for r in warm if r["arm"] == arm) for arm in arms}
    run = {"round": round_, "medians-ms": medians,
           "vs-ordinary": medians["answer"] / medians["ordinary"],
           "vs-prepared": medians["answer"] / medians["prepared"], "first": first, "warm": warm}
    runs.append(run)
    print({k: v for k, v in run.items() if k not in ("first", "warm")}, flush=True)
medians = {arm: statistics.median(x["elapsed-ns"] / 1e6 for r in runs for x in r["warm"] if x["arm"] == arm)
           for arm in arms}
pooled = {"medians-ms": medians, "vs-ordinary": medians["answer"] / medians["ordinary"],
          "vs-prepared": medians["answer"] / medians["prepared"],
          "within-gate-ordinary": sum(r["vs-ordinary"] <= 1.05 for r in runs),
          "within-gate-prepared": sum(r["vs-prepared"] <= 1.05 for r in runs)}
print("pooled", pooled, flush=True)
(a.output / "summary.json").write_text(json.dumps({"binary-sha256": m53.sha(a.binary),
    "rounds": 6, "repeats": 9, "runs": runs, "pooled": pooled}, indent=2) + "\n")
