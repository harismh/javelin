#!/usr/bin/env python3
"""Separate borderline-case confirmation on the unchanged scored binary."""
import argparse
import json
from pathlib import Path
import statistics
from score import ROOT, m53, run

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("binary", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--m24", type=Path, default=ROOT / "target/jank/m24/sol/data-32768")
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
runs = []
for round_ in range(5):
    records, timed_out = run(a.output, f"m24-confirm-{round_}",
        [a.binary.resolve(), "m24", a.m24, ROOT / "benchmarks/relations/composition-workload.edn",
         "all", 21, round_], 90)
    assert not timed_out
    assert len(m53.stage(records, "verified")) == 1
    warm = m53.stage(records, "warm")
    assert len(warm) == 63
    assert {x["lowering"] for x in warm if x["arm"] == "answer"} == {"fused-projection"}
    medians = {arm: statistics.median(x["elapsed-ns"] / 1e6 for x in warm if x["arm"] == arm)
               for arm in ("ordinary", "prepared", "answer")}
    row = {"round": round_, "medians-ms": medians,
           "vs-ordinary": medians["answer"] / medians["ordinary"],
           "vs-prepared": medians["answer"] / medians["prepared"], "warm": warm}
    runs.append(row)
    print({k: v for k, v in row.items() if k != "warm"}, flush=True)
(a.output / "summary.json").write_text(json.dumps({"binary-sha256": m53.sha(a.binary),
    "runs": runs, "repeats": 21}, indent=2) + "\n")
