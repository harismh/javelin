#!/usr/bin/env python3
"""Longer isolated confirmations of the five primary prepared-gate misses."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics
from score import ROOT, m53, m54

spec = importlib.util.spec_from_file_location("m56", ROOT / "benchmarks/provenance/M56/tools/score.py")
m56 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m56)
ARMS = ("ordinary", "prepared", "answer")
CASES = {"job": ["q-1c", "q-27b"], "stats": [24], "m27": ["owner-witnesses", "region-ranks"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job_binary", type=Path)
    p.add_argument("continuity_binary", type=Path)
    p.add_argument("job_view", type=Path)
    p.add_argument("job_inputs", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--stats", type=Path, default=ROOT / "target/jank/stats-ceb")
    p.add_argument("--m27", type=Path, default=ROOT / "target/jank/m27/sol/data-32768")
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    runs = []
    for round_ in range(6):
        for suite in list(CASES) if round_ % 2 == 0 else reversed(CASES):
            ids = CASES[suite]
            if suite == "job":
                command = [a.job_binary.resolve(), "score", a.job_view, a.job_inputs,
                           ROOT / "test/reference/job/expected.edn", m56.m55.id_vector(ids), 9, round_]
                lowering = "semijoin-minima"
            else:
                data, workload, lowering = ((a.stats, a.stats / "queries.edn", "weighted-tree") if suite == "stats"
                    else (a.m27, ROOT / "benchmarks/relations/distinct-aggregation-workload.edn", "fused-batch"))
                command = [a.continuity_binary.resolve(), "score", suite, data, workload,
                           m56.m55.id_vector(ids), 9, 1, round_]
            rows, timeout = m54.run(a.output, f"{suite}-{round_}", command, 180)
            assert not timeout
            first, warm, verified = (m53.stage(rows, stage) for stage in ("first", "warm", "verified"))
            assert len(first) == 3 * len(ids) and len(warm) == 27 * len(ids)
            assert {x["id"] for x in verified} == set(ids)
            assert all(x["checks"] == 30 for x in verified)
            assert all(x["lowering"] == lowering for x in warm if x["arm"] == "answer")
            if suite == "job":
                assert all(x["native?"] for x in verified)
                assert all(x["logical-unrealized?"] for x in first if x["arm"] == "answer")
            else:
                assert all(x["logical-realized?"] is False for x in first if x["arm"] == "answer")
            runs.append({"suite": suite, "round": round_, "first": first, "warm": warm, "verified": verified})
            print(suite, round_, "verified", ids, flush=True)
    report = []
    for suite, ids in CASES.items():
        for id_ in ids:
            selected = [x for x in runs if x["suite"] == suite]
            medians = {arm: statistics.median(r["elapsed-ns"] / 1e6 for x in selected for r in x["warm"]
                                              if r["id"] == id_ and r["arm"] == arm) for arm in ARMS}
            process = [{arm: statistics.median(r["elapsed-ns"] / 1e6 for r in x["warm"]
                                               if r["id"] == id_ and r["arm"] == arm) for arm in ARMS}
                       for x in selected]
            result = {"suite": suite, "id": id_, "pooled-ms": medians, "process-medians-ms": process,
                      "vs-ordinary": medians["answer"] / medians["ordinary"],
                      "vs-prepared": medians["answer"] / medians["prepared"],
                      "ordinary-gate-processes": sum(x["answer"] <= 1.05 * x["ordinary"] for x in process),
                      "prepared-gate-processes": sum(x["answer"] <= 1.05 * x["prepared"] for x in process)}
            report.append(result)
            print(result, flush=True)
    result = {"job-binary-sha256": m53.sha(a.job_binary), "continuity-binary-sha256": m53.sha(a.continuity_binary),
              "rounds": 6, "repeats": 9, "runs": runs, "medians": report}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (a.output / "medians.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
