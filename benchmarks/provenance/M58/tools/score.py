#!/usr/bin/env python3
"""Interleave M57 and M58 using the unchanged checked M57 trace."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("m57", ROOT / "benchmarks/provenance/M57/tools/score.py")
m57 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m57)
m53, m54 = m57.m53, m57.m54
VERSIONS = ("m57", "m58")


def capture(output, binary, version, mode, shape, size, round_, rep):
    # Both binaries implement the M57 diagnostics. Preserve all route and
    # equality assertions in that driver and label engine version externally.
    folder = output / version
    folder.mkdir(parents=True, exist_ok=True)
    row = m57.capture(folder, binary, "m57", mode, shape, size, round_, rep)
    row["version"] = version
    return row


def ms(values):
    return statistics.median(values) / 1e6


def summarize(observations):
    result = []
    for mode, shape, size, rep in sorted({(r["mode"], r["shape"], r["size"], r["representation"])
                                         for r in observations}):
        rows = [r for r in observations if (r["mode"], r["shape"], r["size"], r["representation"])
                == (mode, shape, size, rep)]
        arms = m57.PAIRED if mode == "paired" else m57.FORCED
        phases = [r["phase"] for r in rows[0]["expected"]]
        out = {"mode": mode, "shape": shape, "size": size, "representation": rep,
               "versions": {}, "steps": []}
        for version in VERSIONS:
            selected = [r for r in rows if r["version"] == version]
            out["versions"][version] = {
                "startup-ms": {arm: ms([r["elapsed-ns"] for o in selected for r in o["startup"]
                                       if r["arm"] == arm]) for arm in (["maintained"] if mode == "paired" else arms)},
                "trace-ms": {arm: ms([sum(r["elapsed-ns"] for r in o["sample"] if r["arm"] == arm)
                                     for o in selected]) for arm in arms}}
        for phase in phases:
            step = {"phase": phase}
            for version in VERSIONS:
                samples = [r for o in rows if o["version"] == version for r in o["sample"] if r["phase"] == phase]
                step[version] = {arm: ms([r["elapsed-ns"] for r in samples if r["arm"] == arm]) for arm in arms}
            out["steps"].append(step)
        result.append(out)
        print(mode, shape, size, rep, out["versions"], flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m57", type=Path)
    p.add_argument("m58", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    a = p.parse_args()
    binaries = {v: getattr(a, v).resolve() for v in VERSIONS}
    cases = [("paired", shape, n, "dag") for n in (128, 1024, 640)
             for shape in ("minima", "density", "wide")]
    cases += [("paired", shape, 1024, "dag") for shape in ("stable", "fanout")]
    cases += [("paired", "minima", 1024, "packed")]
    cases += [("forced", shape, 1024, "dag") for shape in ("density", "wide")]
    records = []
    for round_ in range(a.rounds):
        for case in cases if round_ % 2 == 0 else reversed(cases):
            mode, shape, size, rep = case
            order = VERSIONS if (round_ + cases.index(case)) % 2 == 0 else VERSIONS[::-1]
            expected = None
            for v in order:
                data = capture(a.output, binaries[v], v, mode, shape, size, round_, rep)
                assert expected is None or expected == data["expected"]
                expected = data["expected"]
                records.append(data)
    result = {"binaries": {v: m53.sha(b) for v, b in binaries.items()}, "observations": records}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (a.output / "medians.json").write_text(json.dumps(summarize(records), indent=2) + "\n")


if __name__ == "__main__":
    main()
