#!/usr/bin/env python3
"""Paired Darwin physical footprints of one verified retained state."""
import argparse
import csv
import gzip
import importlib.util
import json
from pathlib import Path
import statistics
from score import ROOT, m53

spec = importlib.util.spec_from_file_location("sampler", ROOT / "benchmarks/JOB-bench/results/M40/tools/sample.py")
sampler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sampler)
sampler.INTERVAL = 0.02

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("m56", type=Path)
p.add_argument("m57", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--rounds", type=int, default=2)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
binaries = {"m56": a.m56.resolve(), "m57": a.m57.resolve()}
cases = [(shape, n, "dag") for n in (4096, 16384) for shape in ("minima", "density")]
cases += [("minima", 4096, "packed")]
runs = []
for round_ in range(a.rounds):
    versions = ("m56", "m57") if round_ % 2 == 0 else ("m57", "m56")
    for shape, size, rep in cases if round_ % 2 == 0 else reversed(cases):
        for version in versions:
            label = f"{version}-{shape}-{size}-{rep}-{round_}"
            prefix = a.output / label
            sampler.run(prefix, [binaries[version], version, "memory", shape, size, round_, rep])
            sampled = sampler.validate_memory(prefix)
            rows = m53.rows(prefix.with_suffix(".ednl"))
            memory, done = m53.stage(rows, "memory"), m53.stage(rows, "done")
            assert len(memory) == 2 and len(done) == 1
            assert done[0]["aggregate-index?"] == (version == "m57")
            with gzip.open(prefix.with_suffix(".memory.csv.gz"), "rt") as stream:
                physical = list(csv.DictReader(stream))
            plateau = statistics.median(int(r["physical_footprint_bytes"]) for r in physical[-5:])
            delta = memory[1]["heap-in-use"] - memory[0]["heap-in-use"]
            runs.append({"version": version, "shape": shape, "size": size, "representation": rep,
                         "round": round_, "sampled": sampled, "heap": memory, "done": done[0],
                         "retained-footprint-bytes": plateau, "heap-delta-bytes": delta})
            print(label, "peak MiB", round(sampled["peak_physical_footprint_bytes"] / 2**20, 3),
                  "retained MiB", round(plateau / 2**20, 3), flush=True)
result = {"binaries": {v: m53.sha(b) for v, b in binaries.items()}, "runs": runs}
(a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
