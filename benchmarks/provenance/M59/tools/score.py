#!/usr/bin/env python3
"""Matched endpoint explanations, retained comparisons and answer controls."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("m58", ROOT / "benchmarks/provenance/M58/tools/score.py")
m58 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m58)
m53, m54 = m58.m53, m58.m54
ARMS = ("fresh", "retained", "advance", "answer-only")
SCENARIOS = ("upstream", "dense", "swap", "membership", "support", "proof", "ties",
             "last-winner", "wide", "roundtrip", "same-revision", "gap")
STATS = ("root-changes", "root-basis-changes", "basis-changes", "group-changes",
         "row-adds", "row-removes", "fact-adds", "fact-retracts", "contributors-entered",
         "contributors-left", "result-changed?")
CLOCKS = ("compile-ns", "old-prepare-ns", "new-prepare-ns", "advance-ns", "explain-ns",
          "comparison-ns", "total-ns")
WORK = ("work-roots", "work-shared-roots", "work-basis-compares", "work-fact-probes")


def validate(rows, mode):
    expected, samples, done = (m53.stage(rows, stage) for stage in ("expected", "sample", "done"))
    assert len(expected) == len(done) == 1
    expected, done = expected[0], done[0]
    arms = ARMS if mode == "timing" else (mode,)
    assert len(samples) == len(arms) and {r["arm"] for r in samples} == set(arms)
    for row in samples:
        assert row["comparison-ns"] == row["explain-ns"] + row.get("advance-ns", 0)
        assert row["total-ns"] == sum(row.get(k, 0) for k in CLOCKS[:5])
        if row["arm"] == "answer-only":
            continue
        assert all(row[k] == expected[k] for k in STATS)
        assert all(k in row for k in WORK)
        assert row["work-fact-probes"] == row["contributors-entered"] + row["contributors-left"]
        assert row["work-basis-compares"] >= row["root-basis-changes"]
        if row["arm"] in ("retained", "advance"):
            assert row["work-shared-roots"] == row["shared-roots"]
        else:
            assert row["work-shared-roots"] == 0
    return expected, samples, done


def summarize(runs):
    output = []
    for scenario, size, history, rep in sorted({(o["scenario"], o["size"], o["history"], o["representation"])
                                               for o in runs}):
        selected = [o for o in runs if (o["scenario"], o["size"], o["history"], o["representation"])
                    == (scenario, size, history, rep)]
        assert all(x["expected"] == selected[0]["expected"] for x in selected)
        summary = {"scenario": scenario, "size": size, "history": history, "representation": rep,
                   "expected": selected[0]["expected"], "arms": {}}
        for arm in ARMS:
            samples = [r for x in selected for r in x["samples"] if r["arm"] == arm]
            summary["arms"][arm] = {
                "medians-ms": {k: statistics.median(r[k] for r in samples) / 1e6
                               for k in CLOCKS if k in samples[0]},
                "comparison-range-ms": [min(r["comparison-ns"] for r in samples)/1e6,
                                        max(r["comparison-ns"] for r in samples)/1e6],
                "work": [{k: r[k] for k in (*WORK, "target-mode", "target-reason", "target-revisited", "shared-roots")
                          if k in r} for r in samples]}
        output.append(summary)
        print(scenario, size, history, rep, {a: s["medians-ms"]["comparison-ns"]
                                             for a, s in summary["arms"].items()}, flush=True)
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=4)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    cases = [(shape, n, "none", "dag") for n in (128, 1024) for shape in SCENARIOS]
    cases += [(shape, 1024, "tracked", "dag") for shape in SCENARIOS]
    cases += [("gap", 128, "tracked", "dag"),
              ("upstream", 1024, "tracked", "packed"), ("wide", 1024, "tracked", "packed")]
    runs = []
    for round_ in range(a.rounds):
        for scenario, size, history, rep in cases if round_ % 2 == 0 else reversed(cases):
            label = f"{scenario}-{size}-{history}-{rep}-{round_}"
            rows, timeout = m54.run(a.output, label,
                                   [a.binary.resolve(), scenario, size, history, round_, rep, "timing"], 90)
            assert not timeout
            expected, samples, done = validate(rows, "timing")
            runs.append({"scenario": scenario, "size": size, "history": history, "representation": rep,
                         "round": round_, "expected": expected, "samples": samples, "done": done})
            print(label, "verified", flush=True)
    result = {"binary-sha256": m53.sha(a.binary), "rounds": a.rounds, "runs": runs}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (a.output / "medians.json").write_text(json.dumps(summarize(runs), indent=2) + "\n")


if __name__ == "__main__":
    main()
