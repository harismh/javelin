#!/usr/bin/env python3
"""Bounded paired logical and retained controls on each frozen build."""
import argparse
import json
from pathlib import Path
import statistics
from score import m54, m53

ARMS = ("ordinary", "prepared", "answer", "support", "symbolic", "dag", "packed",
        "upgrade-support", "upgrade-symbolic")
SHAPES = ("union", "join", "count", "count-with", "factor", "shared")

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("m54", type=Path)
p.add_argument("m55", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--rounds", type=int, default=3)
p.add_argument("--repeats", type=int, default=3)
p.add_argument("--size", type=int, default=128)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
binaries = {"m54": a.m54.resolve(), "m55": a.m55.resolve()}
observations = []
for round_ in range(a.rounds):
    order = SHAPES if round_ % 2 == 0 else reversed(SHAPES)
    versions = ("m54", "m55") if round_ % 2 == 0 else ("m55", "m54")
    for shape in order:
        for version in versions:
            records, timed_out = m54.run(a.output, f"{version}-{shape}-{round_}",
                 [binaries[version], version, shape, a.size, a.repeats, round_], 120)
            assert not timed_out
            first = m53.stage(records, "first")
            warm = m53.stage(records, "warm")
            advance = m53.stage(records, "advance")
            assert len(first) == len(ARMS) and len(warm) == len(ARMS) * a.repeats and len(advance) == 2
            assert {x["arm"] for x in first} == set(ARMS)
            for arm in ARMS:
                rows = [x for x in warm if x["arm"] == arm]
                assert len(rows) == a.repeats
                if arm not in ("ordinary", "prepared"):
                    row = next(x for x in first if x["arm"] == arm)
                    assert row["logical-before?"] == (version == "m54"), row
                    assert row["logical-after?"] is True
            done = m53.stage(records, "done")[0]
            observations.append({"version": version, "shape": shape, "round": round_,
                                 "first": first, "warm": warm, "advance": advance, "done": done})
            print(version, shape, round_, "keys", done["keys"], "proofs", done["proofs"], flush=True)
result = {"binaries": {v: m53.sha(b) for v, b in binaries.items()}, "size": a.size,
          "rounds": a.rounds, "repeats": a.repeats, "observations": observations}
(a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
medians = []
for shape in SHAPES:
    for version in binaries:
        selected = [o for o in observations if o["shape"] == shape and o["version"] == version]
        for arm in ARMS:
            first = [r for o in selected for r in o["first"] if r["arm"] == arm]
            warm = [r for o in selected for r in o["warm"] if r["arm"] == arm]
            row = {"shape": shape, "version": version, "arm": arm}
            for field in ("compile-ns", "upgrade-ns", "execute-ns", "total-ns"):
                row[field.replace("-ns", "-ms")] = statistics.median(r[field] / 1e6 for r in first)
            row["warm-ms"] = statistics.median(r["elapsed-ns"] / 1e6 for r in warm)
            medians.append(row)
(a.output / "medians.json").write_text(json.dumps(medians, indent=2) + "\n")
