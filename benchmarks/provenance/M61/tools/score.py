#!/usr/bin/env python3
"""Matched phase diagnostics and M60/M61 timing controls."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("m60", ROOT / "benchmarks/provenance/M60/tools/score.py")
m60 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m60)
m53, m54 = m60.m53, m60.m54
spec = importlib.util.spec_from_file_location("sampler", ROOT / "benchmarks/JOB-bench/results/M40/tools/sample.py")
sampler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sampler)
sampler.INTERVAL = .02
ANCHORS = (("m59", "baseline"), ("m60", "default"), ("m60", "indexed"))
CANDIDATES = (("m60", "default"), ("m60", "indexed"), ("m61", "default"), ("m61", "indexed"))
PROTOCOLS = (("matched-gc", "early"), ("natural", "early"), ("natural", "late"))
TIMING_CASES = [
    ("upstream", n, "tracked", rep) for n in (1024, 4096) for rep in ("dag", "packed")
] + [("wide", 1024, "tracked", rep) for rep in ("dag", "packed")] + [
    ("dense", 1024, "tracked", "dag"), ("gap", 1024, "tracked", "dag"),
    ("upstream", 1024, "none", "dag"),
    ("roundtrip", 1024, "tracked", "dag"), ("same-revision", 1024, "tracked", "dag"),
    ("proof", 1024, "tracked", "dag"), ("support", 1024, "tracked", "dag"),
    ("membership", 1024, "tracked", "dag"), ("ties", 1024, "tracked", "dag"),
]


def rotate(values, shift):
    i = shift % len(values)
    return values[i:] + values[:i]


def validate_phases(rows, config, arm, protocol, oracle):
    expected, timings, diagnostics, done = m60.validate(rows, arm, config)
    assert done["protocol"] == protocol and done["oracle"] == oracle
    phases = m53.stage(rows, "phase")
    labels = [r["phase"] for r in phases]
    assert len(labels) == len(set(labels))
    required = {"before-fixture", "after-model", "after-load", "after-edits", "pre-work", "after-plan",
                "after-old-build", "after-setup", "after-comparison", "after-validation",
                "retained-plateau", "after-release", "after-release-gc"}
    required.add("after-target-build" if arm == "retained" else "after-refresh")
    if config == "indexed":
        required.add("after-reader-build")
    if oracle == "late":
        required.add("after-oracle")
        assert labels.index("after-comparison") < labels.index("after-oracle") < labels.index("after-validation")
    if protocol == "matched-gc":
        required.update(("pre-work-gc", "after-setup-gc", "after-validation-gc"))
    assert set(labels) == required, labels
    assert labels.index("after-comparison") < labels.index("after-validation") < labels.index("after-release")
    for k in ("clock-ns", "allocated-total", "gc-cycles"):
        values = [r[k] for r in phases]
        assert values == sorted(values), k
    assert all(r["physical-bytes"] > 0 and r["heap-in-use"] == r["heap-size"] - r["heap-free"] for r in phases)
    return expected, timings[0], diagnostics[0], done, phases


def measured_run(a, config, case, arm, protocol, oracle, round_):
    version, profile = config
    scenario, n, history, rep = case
    label = f"{version}-{profile}-{scenario}-{n}-{rep}-{history}-{arm}-{protocol}-{oracle}-{round_}"
    prefix = a.output / label
    args = [a.binaries[version], scenario, n, history, round_, rep, arm, profile, protocol, oracle, version]
    sampler.run(prefix, args)
    sampled = sampler.validate_memory(prefix)
    rows = m53.rows(prefix.with_suffix(".ednl"))
    expected, timing, diagnostic, done, phases = validate_phases(rows, profile, arm, protocol, oracle)
    assert done["engine"] == version
    print(label, "pre-work/comparison/plateau MiB", *[
        round(next(p["physical-bytes"] for p in phases if p["phase"] == name)/2**20, 2)
        for name in ("pre-work", "after-comparison", "retained-plateau")], flush=True)
    return {"version": version, "config": profile, "scenario": scenario, "size": n,
            "history": history, "representation": rep, "arm": arm, "protocol": protocol,
            "oracle": oracle, "round": round_, "expected": expected, "timing": timing,
            "diagnostic": diagnostic, "done": done, "phases": phases, "sampled": sampled}


def phase_suite(a):
    packed = ("upstream", 4096, "tracked", "packed")
    cases = [(packed, ANCHORS, protocol, oracle, arm)
             for protocol, oracle in PROTOCOLS for arm in ("advance", "retained")]
    if a.suite == "final":
        all_configs = ANCHORS + (("m61", "default"), ("m61", "indexed"))
        cases = [(packed, all_configs, protocol, oracle, arm)
                 for protocol, oracle in (("matched-gc", "early"), ("natural", "late"))
                 for arm in ("advance", "retained")]
        cases += [(("upstream", n, "tracked", rep), CANDIDATES, "natural", "late", arm)
                  for n, rep, arms in ((4096, "dag", ("advance", "retained")), (1024, "packed", ("advance",)))
                  for arm in arms]
    runs = []
    for round_ in range(a.rounds):
        for case, configs, protocol, oracle, arm in cases if round_ % 2 == 0 else list(reversed(cases)):
            shift = round_ + cases.index((case, configs, protocol, oracle, arm))
            for config in rotate(configs, shift):
                runs.append(measured_run(a, config, case, arm, protocol, oracle, round_))
        (a.output / f"round-{round_}.json").write_text(json.dumps(runs, indent=2) + "\n")
    return runs


def timing_suite(a):
    runs = []
    for round_ in range(a.rounds):
        for case in TIMING_CASES if round_ % 2 == 0 else list(reversed(TIMING_CASES)):
            scenario, n, history, rep = case
            shift = round_ + TIMING_CASES.index(case)
            configs = CANDIDATES
            if case == ("upstream", 4096, "tracked", "packed"):
                configs = (("m59", "baseline"),) + configs
            for version, profile in rotate(configs, shift):
                label = f"{version}-{profile}-{scenario}-{n}-{rep}-{history}-{round_}"
                args = [a.binaries[version], scenario, n, history, round_, rep, "timing", profile, "timing", "early", version]
                rows, timeout = m54.run(a.output, label, args, 120)
                assert not timeout
                expected, timing, diagnostics, done = m60.validate(rows, "timing", profile)
                assert done["engine"] == version and not m53.stage(rows, "phase")
                runs.append({"version": version, "config": profile, "scenario": scenario, "size": n,
                             "history": history, "representation": rep, "round": round_,
                             "expected": expected, "samples": timing, "diagnostics": diagnostics, "done": done})
                print(label, "verified", flush=True)
    return runs


def summarize_phases(runs):
    out = []
    keys = ("version", "config", "scenario", "size", "history", "representation", "arm", "protocol", "oracle")
    fields = ("physical-bytes", "resident-bytes", "heap-in-use", "heap-size", "heap-free",
              "heap-unmapped", "allocated-total", "gc-cycles")
    for case in sorted({tuple(o[k] for k in keys) for o in runs}):
        selected = [o for o in runs if tuple(o[k] for k in keys) == case]
        row = dict(zip(keys, case))
        row["phases"] = {}
        for phase in selected[0]["phases"]:
            name = phase["phase"]
            observations = [next(p for p in x["phases"] if p["phase"] == name) for x in selected]
            row["phases"][name] = {key: {"median": statistics.median(p[key] for p in observations),
                                          "range": [min(p[key] for p in observations), max(p[key] for p in observations)]}
                                    for key in fields}
        # Direct allocation volume and collection counts across phases, not
        # differences between independently aggregated absolute statistics.
        for name, start, end in (("compare", "after-refresh" if case[6] == "advance" else
                                  ("after-setup-gc" if case[7] == "matched-gc" else "after-setup"),
                                  "after-comparison"), ("validation", "after-comparison", "after-validation")):
            a = []
            for x in selected:
                p = {row["phase"]: row for row in x["phases"]}
                a.append({key: p[end][key] - p[start][key] for key in ("allocated-total", "gc-cycles", "physical-bytes", "heap-size")})
            row[name] = {key: statistics.median(x[key] for x in a) for key in a[0]}
        row["sampled-peak-median"] = statistics.median(o["sampled"]["peak_physical_footprint_bytes"] for o in selected)
        row["timings-ms"] = {key: statistics.median(o["timing"][key] for o in selected)/1e6
                             for key in m60.CLOCKS if key in selected[0]["timing"]}
        out.append(row)
    return out


def summarize_timings(runs):
    out = []
    keys = ("version", "config", "scenario", "size", "history", "representation")
    for case in sorted({tuple(o[k] for k in keys) for o in runs}):
        selected = [o for o in runs if tuple(o[k] for k in keys) == case]
        row = dict(zip(keys, case))
        row["arms"] = {}
        for arm in m60.ARMS:
            samples = [x for o in selected for x in o["samples"] if x["arm"] == arm]
            diagnostics = [x for o in selected for x in o["diagnostics"] if x["arm"] == arm]
            row["arms"][arm] = {"medians-ms": {key: statistics.median(x[key] for x in samples)/1e6
                                              for key in m60.CLOCKS if key in samples[0]},
                                "comparison-range-ms": [min(x["comparison-ns"] for x in samples)/1e6,
                                                        max(x["comparison-ns"] for x in samples)/1e6],
                                "diagnostics": diagnostics}
        out.append(row)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=("diagnostic", "final", "timing"))
    p.add_argument("m59", type=Path)
    p.add_argument("m60", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--m61", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    a.binaries = {k: getattr(a, k).resolve() for k in ("m59", "m60", "m61") if getattr(a, k)}
    runs = timing_suite(a) if a.suite == "timing" else phase_suite(a)
    result = {"suite": a.suite, "binaries": {k: m53.sha(v) for k, v in a.binaries.items()},
              "rounds": a.rounds, "runs": runs}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    summary = summarize_timings(runs) if a.suite == "timing" else summarize_phases(runs)
    (a.output / "medians.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
