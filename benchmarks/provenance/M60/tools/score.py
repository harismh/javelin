#!/usr/bin/env python3
"""Matched process triplets on M59, M60 default, and M60 opt-in indexed reader."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("m59", ROOT / "benchmarks/provenance/M59/tools/score.py")
m59 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m59)
m53, m54 = m59.m53, m59.m54
ARMS = m59.ARMS
CONFIGS = ("baseline", "default", "indexed")
SETUP_CLOCKS = ("compile-ns", "old-prepare-ns", "new-prepare-ns", "reader-prepare-ns")
CLOCKS = (*SETUP_CLOCKS, "advance-ns", "explain-ns", "comparison-ns", "total-ns")
CASES = [(shape, 1024, "tracked", "dag") for shape in m59.SCENARIOS] + [
    ("upstream", 1024, "none", "dag"),
    ("upstream", 1024, "tracked", "packed"),
    ("wide", 1024, "tracked", "packed"),
    ("upstream", 4096, "tracked", "dag"),
    ("upstream", 4096, "tracked", "packed"),
]


def validate(rows, mode, config):
    expected, samples, diagnostics, done = (m53.stage(rows, stage) for stage in ("expected", "sample", "diagnostic", "done"))
    assert len(expected) == len(done) == 1
    expected, done = expected[0], done[0]
    arms = ARMS if mode == "timing" else (mode,)
    assert len(samples) == len(diagnostics) == len(arms) and {r["arm"] for r in samples} == set(arms)
    assert done["config"] == config
    for sample, diagnostic in zip(samples, diagnostics):
        arm = sample["arm"]
        assert diagnostic["arm"] == arm and diagnostic["config"] == config
        uses_reader = config == "indexed" and arm in ("advance", "retained")
        assert diagnostic["reader?"] == diagnostic["next-reader?"] == uses_reader
        assert ("reader-prepare-ns" in sample) == uses_reader
        assert sample["comparison-ns"] == sample["explain-ns"] + sample.get("advance-ns", 0)
        assert sample["total-ns"] == sum(sample.get(k, 0) for k in CLOCKS[:-2])
        if arm == "answer-only":
            continue
        assert all(sample[k] == expected[k] for k in m59.STATS)
        assert sample["work-fact-probes"] == expected["contributors-entered"] + expected["contributors-left"]
        assert sample["work-basis-compares"] >= expected["root-basis-changes"]
        if arm in ("retained", "advance"):
            assert sample["work-shared-roots"] == sample["shared-roots"]
        if uses_reader:
            assert diagnostic["counter-source"] == "instrumented", diagnostic
        else:
            assert diagnostic["counter-source"] == "full-source"
        if expected["representation"] == "dag" or arm == "fresh":
            assert diagnostic["decoded-roots"] == 0
        if uses_reader:
            route = "indexed" if arm == "advance" and sample["target-mode"] == "incremental" else "full"
            assert diagnostic["route"] == route, (expected, sample, diagnostic)
    return expected, samples, diagnostics, done


def summarize(runs):
    output = []
    for scenario, size, history, rep in sorted({(o["scenario"], o["size"], o["history"], o["representation"])
                                               for o in runs}):
        selected = [o for o in runs if (o["scenario"], o["size"], o["history"], o["representation"])
                    == (scenario, size, history, rep)]
        assert all(x["expected"] == selected[0]["expected"] for x in selected)
        summary = {"scenario": scenario, "size": size, "history": history, "representation": rep,
                   "expected": selected[0]["expected"], "configs": {}}
        for config in CONFIGS:
            observations = [o for o in selected if o["config"] == config]
            arms = {}
            for arm in ARMS:
                samples = [r for x in observations for r in x["samples"] if r["arm"] == arm]
                work = [r for x in observations for r in x["diagnostics"] if r["arm"] == arm]
                arms[arm] = {
                    "medians-ms": {k: statistics.median(r[k] for r in samples) / 1e6
                                   for k in CLOCKS if k in samples[0]},
                    "comparison-range-ms": [min(r["comparison-ns"] for r in samples) / 1e6,
                                            max(r["comparison-ns"] for r in samples) / 1e6],
                    "diagnostics": work,
                    "target": [{k: r[k] for k in (*m59.WORK, "target-mode", "target-reason", "target-revisited", "shared-roots")
                                if k in r} for r in samples]}
            summary["configs"][config] = arms
        output.append(summary)
        print(scenario, size, history, rep,
              {config: s["advance"]["medians-ms"]["comparison-ns"] for config, s in summary["configs"].items()}, flush=True)
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m59", type=Path)
    p.add_argument("m60", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=4)
    a = p.parse_args()
    binaries = {"baseline": a.m59.resolve(), "default": a.m60.resolve(), "indexed": a.m60.resolve()}
    a.output.mkdir(parents=True, exist_ok=True)
    runs = []
    for round_ in range(a.rounds):
        for case in CASES if round_ % 2 == 0 else reversed(CASES):
            scenario, size, history, rep = case
            shift = (round_ + CASES.index(case)) % len(CONFIGS)
            configs = CONFIGS[shift:] + CONFIGS[:shift]
            for config in configs:
                label = f"{scenario}-{size}-{history}-{rep}-{config}-{round_}"
                rows, timeout = m54.run(a.output, label,
                                       [binaries[config], scenario, size, history, round_, rep, "timing", config], 120)
                assert not timeout
                expected, samples, diagnostics, done = validate(rows, "timing", config)
                runs.append({"scenario": scenario, "size": size, "history": history, "representation": rep,
                             "round": round_, "config": config, "expected": expected, "samples": samples,
                             "diagnostics": diagnostics, "done": done})
                print(label, "verified", flush=True)
    result = {"binaries": {"m59": m53.sha(a.m59), "m60": m53.sha(a.m60)}, "rounds": a.rounds, "runs": runs}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (a.output / "medians.json").write_text(json.dumps(summarize(runs), indent=2) + "\n")


if __name__ == "__main__":
    main()
