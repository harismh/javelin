#!/usr/bin/env python3
"""Score bounded distributed minima, exact ties and retained transitions."""
import argparse
import json
from pathlib import Path
import statistics
from score import m54, m53

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("binary", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--sizes", nargs="+", type=int, default=[128, 1024])
p.add_argument("--rounds", type=int, default=3)
p.add_argument("--repeats", type=int, default=3)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
observations = []
for round_ in range(a.rounds):
    for size in a.sizes if round_ % 2 == 0 else reversed(a.sizes):
        rows, timed_out = m54.run(a.output, f"minima-{size}-{round_}",
                                 [a.binary.resolve(), size, a.repeats, round_], 120)
        assert not timed_out
        data = {stage: m53.stage(rows, stage) for stage in ("startup", "expected", "winner", "warm", "sample", "sharing", "done")}
        assert len(data["expected"]) == 11 and len(data["winner"]) == 33
        assert len(data["warm"]) == 6 * a.repeats and len(data["sample"]) == 80 and len(data["sharing"]) == 20
        assert data["done"][0]["checks"] == "passed"
        winners = {(r["phase"], r["slot"]): r for r in data["winner"]}
        for phase, bases, proofs in (("initial", 2, 4), ("remove-one-score", 2, 3), ("remove-owner-score", 1, 2)):
            r = winners[(phase, 0)]
            assert (r["basis"], r["proofs"]) == (bases, proofs), r
        assert winners[("remove-last-score", 0)]["value"] == 2
        missing = winners[("all-null", 2)]
        assert missing["value"] is None
        expected = next(r for r in data["expected"] if r["phase"] == "all-null")
        assert missing["basis"] == expected["keys"] and missing["proofs"] == expected["proofs"]
        assert all(r["mode"] == ("build" if r["phase"] == "gap-33" else "incremental") for r in data["sharing"])
        assert all(r["revisited"] == 0 for r in data["sharing"] if r["phase"] == "unrelated")
        observations.append({"size": size, "round": round_, **data})
        print(size, round_, "passed trace and exact winner checks", flush=True)
result = {"binary-sha256": m53.sha(a.binary), "rounds": a.rounds, "repeats": a.repeats, "observations": observations}
(a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
medians = []
for size in a.sizes:
    selected = [r for r in observations if r["size"] == size]
    warm = [r for o in selected for r in o["warm"]]
    samples = [r for o in selected for r in o["sample"]]
    record = {"size": size, "warm-ms": {arm: statistics.median(r["elapsed-ns"] / 1e6 for r in warm if r["arm"] == arm)
                                      for arm in sorted({r["arm"] for r in warm})},
              "steps-ms": {phase: {arm: statistics.median(r["elapsed-ns"] / 1e6 for r in samples
                                                         if r["phase"] == phase and r["arm"] == arm)
                                   for arm in sorted({r["arm"] for r in samples})}
                           for phase in sorted({r["phase"] for r in samples})}}
    medians.append(record)
(a.output / "medians.json").write_text(json.dumps(medians, indent=2) + "\n")
