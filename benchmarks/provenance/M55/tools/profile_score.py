#!/usr/bin/env python3
"""Collect separate M54 diagnostic phase clocks, never used as score timings."""
import argparse
import json
from pathlib import Path
import statistics
from score import ROOT, m54, m53

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("binary", type=Path)
p.add_argument("output", type=Path)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
suites = {
    "stats": (ROOT / "target/jank/stats-ceb", ROOT / "target/jank/stats-ceb/queries.edn", 146),
    "m24": (ROOT / "target/jank/m24/sol/data-32768", ROOT / "benchmarks/relations/composition-workload.edn", 1),
    "m27": (ROOT / "target/jank/m27/sol/data-32768", ROOT / "benchmarks/relations/distinct-aggregation-workload.edn", 3),
}
rows = []
for round_ in range(2):
    for suite in suites if round_ == 0 else reversed(suites):
        directory, workload, accepted = suites[suite]
        records, timed_out = m54.run(a.output, f"profile-{suite}-{round_}",
            [a.binary.resolve(), suite, directory, workload, 5, round_], 120)
        assert not timed_out
        measured = m53.stage(records, "profile")
        assert len(measured) == accepted * 5
        rows.extend({**r, "round": round_} for r in measured)
totals = {}
for suite in suites:
    selected = [r for r in rows if r["suite"] == suite]
    fields = set(selected[0]) - {"stage", "suite", "id", "sample", "round"}
    totals[suite] = {
        field: statistics.median(sum(r.get(field, 0) for r in selected
                                      if r["round"] == round_ and r["sample"] == sample) / 1e6
                                 for round_ in range(2) for sample in range(5))
        for field in sorted(fields)
    }
    print(suite, totals[suite], flush=True)
(a.output / "summary.json").write_text(json.dumps({"binary-sha256": m53.sha(a.binary),
    "rounds": 2, "repeats": 5, "samples": rows, "median-suite-phase-ms": totals}, indent=2) + "\n")
