#!/usr/bin/env python3
"""Matched setup, first-answer and repeated warm clocks on M54 and M55."""
import argparse
from collections import Counter, defaultdict
import gzip
import importlib.util
import json
from pathlib import Path
import statistics
import time

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location(
    "m54", ROOT / "benchmarks/provenance/M54/tools/score.py")
m54 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m54)
m53 = m54.m53
ARMS = ("ordinary", "prepared", "answer")
VERSIONS = ("m54", "m55")


def id_vector(ids):
    return "[" + " ".join(str(i) if isinstance(i, int) else ":" + i for i in ids) + "]"


def score(a):
    binaries = {version: getattr(a, version).resolve() for version in VERSIONS}
    suites = {
        "job": (a.stats, ROOT / "test/reference/job/expected.edn", 113),
        "stats": (a.stats, a.stats / "queries.edn", 146),
        "m24": (a.m24, ROOT / "benchmarks/relations/composition-workload.edn", 3),
        "m27": (a.m27, ROOT / "benchmarks/relations/distinct-aggregation-workload.edn", 4),
    }
    data = {"coverage": [], "first": [], "warm": [], "setup": [], "verified": [], "process-wall": []}
    accepted = {}
    archived = json.load(gzip.open(ROOT / "benchmarks/provenance/M54/evidence/corpus-score.json.gz", "rt"))
    expected = {(r["suite"], r["id"]) for r in archived["coverage"] if r["accepted?"]}
    for version in VERSIONS:
        new = set()
        for suite, (directory, workload, count) in suites.items():
            records, timed_out = m54.run(a.output, f"{version}-{suite}-inventory",
                [binaries[version], "inventory", suite, directory, workload, "[]", 0, 0, 0], 120)
            assert not timed_out
            inventory = m53.stage(records, "coverage")
            assert len(inventory) == count
            accepted[(version, suite)] = [r["id"] for r in inventory if r["accepted?"]]
            new.update((suite, id_) for id_ in accepted[(version, suite)])
            data["coverage"].extend({**r, "version": version} for r in inventory)
            print(version, suite, "accepted", len(accepted[(version, suite)]), "/", count, flush=True)
        assert new == expected, (version, "coverage changed", new - expected, expected - new)

    for round_ in range(a.rounds):
        order = ["stats", "m24", "m27"]
        versions = VERSIONS if round_ % 2 == 0 else reversed(VERSIONS)
        versions = list(versions)
        for suite in order if round_ % 2 == 0 else reversed(order):
            directory, workload, _ = suites[suite]
            for version in versions:
                ids = accepted[(version, suite)]
                start = time.perf_counter_ns()
                records, timed_out = m54.run(a.output, f"{version}-{suite}-{round_}",
                    [binaries[version], "score", suite, directory, workload, id_vector(ids),
                     a.repeats, a.setups, round_], a.suite_timeout)
                wall_ns = time.perf_counter_ns() - start
                assert not timed_out, (version, suite, round_)
                data["process-wall"].append({"version": version, "suite": suite, "round": round_,
                                             "elapsed-ns": wall_ns})
                for stage, count in (("first", len(ids) * 3), ("warm", len(ids) * 3 * a.repeats),
                                     ("setup", len(ids) * 2 * a.setups), ("verified", len(ids))):
                    rows = m53.stage(records, stage)
                    assert len(rows) == count, (version, suite, stage, len(rows), count)
                    data[stage].extend({**r, "version": version, "round": round_} for r in rows)
                first = m53.stage(records, "first")
                answer = [x for x in first if x["arm"] == "answer"]
                route = {"stats": "weighted-tree", "m24": "fused-projection", "m27": "fused-batch"}[suite]
                assert all(x["lowering"] == route for x in answer)
                assert all(x["logical-realized?"] == (version == "m54") for x in answer)
                if version == "m55":
                    assert all(x["native-realized?"] == (suite != "stats") for x in answer)
                    assert all(x["group-realized?"] == (suite == "m27") for x in answer)
                assert all(x["lowering"] == route for x in m53.stage(records, "warm") if x["arm"] == "answer")
                print(version, suite, round_, "verified", len(ids), "route", route, flush=True)
    for row in data["verified"]:
        assert row["checks"] == 3 * (a.repeats + 1)
    for version in VERSIONS:
        for suite, id_ in expected:
            for arm in ARMS:
                rows = [r for r in data["first"] if (r["version"], r["suite"], r["id"], r["arm"]) ==
                        (version, suite, id_, arm)]
                assert len(rows) == a.rounds
                assert Counter(r["position"] for r in rows) == {i: a.rounds // 3 for i in range(3)}
    result = {**data, "rounds": a.rounds, "repeats": a.repeats, "setups": a.setups,
              "binaries": {v: m53.sha(b) for v, b in binaries.items()}}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def totals(rows, field, keys):
    groups = defaultdict(float)
    for r in rows:
        groups[tuple(r[k] for k in keys)] += r[field] / 1e6
    return statistics.median(groups.values())


def summarize(result, output):
    report, medians = [], []
    for version in VERSIONS:
        for suite in ("stats", "m24", "m27"):
            rows = {stage: [r for r in result[stage] if r["version"] == version and r["suite"] == suite]
                    for stage in ("first", "warm", "setup")}
            entry = {"version": version, "suite": suite}
            for arm in ARMS:
                first = [r for r in rows["first"] if r["arm"] == arm]
                warm = [r for r in rows["warm"] if r["arm"] == arm]
                setup = [r for r in rows["setup"] if r["arm"] == arm]
                entry[arm] = {
                    "first-setup-ms": totals(first, "setup-ns", ("round",)),
                    "first-execute-ms": totals(first, "execute-ns", ("round",)),
                    "first-total-ms": totals(first, "total-ns", ("round",)),
                    "warm-ms": totals(warm, "elapsed-ns", ("round", "sample")),
                    "repeated-setup-ms": totals(setup, "elapsed-ns", ("round", "sample")) if setup else 0,
                    "first-pass-ms": [sum(r["total-ns"] for r in first if r["round"] == i) / 1e6
                                      for i in range(result["rounds"])],
                    "first-setup-pass-ms": [sum(r["setup-ns"] for r in first if r["round"] == i) / 1e6
                                            for i in range(result["rounds"])],
                }
            cases = set(r["id"] for r in rows["first"])
            per_case = []
            for id_ in sorted(cases):
                case = {"version": version, "suite": suite, "id": id_}
                for arm in ARMS:
                    first = [r for r in rows["first"] if r["id"] == id_ and r["arm"] == arm]
                    warm = [r for r in rows["warm"] if r["id"] == id_ and r["arm"] == arm]
                    setup = [r for r in rows["setup"] if r["id"] == id_ and r["arm"] == arm]
                    case[arm] = {
                        "first-setup-ms": statistics.median(r["setup-ns"] / 1e6 for r in first),
                        "first-total-ms": statistics.median(r["total-ns"] / 1e6 for r in first),
                        "warm-ms": statistics.median(r["elapsed-ns"] / 1e6 for r in warm),
                        "repeated-setup-ms": statistics.median(r["elapsed-ns"] / 1e6 for r in setup) if setup else 0,
                    }
                per_case.append(case)
            for comparator in ("ordinary", "prepared"):
                entry[f"warm-within-5%-of-{comparator}"] = sum(
                    r["answer"]["warm-ms"] <= 1.05 * r[comparator]["warm-ms"] for r in per_case)
            entry["cases"] = len(cases)
            entry["process-wall-ms"] = [r["elapsed-ns"] / 1e6 for r in result["process-wall"]
                                        if r["version"] == version and r["suite"] == suite]
            entry["first-position-ms"] = {
                arm: [sum(statistics.median(r["total-ns"] / 1e6 for r in rows["first"]
                                            if r["id"] == id_ and r["arm"] == arm and r["position"] == pos)
                          for id_ in cases) for pos in range(3)]
                for arm in ARMS
            }
            answer_first = [r for r in rows["first"] if r["arm"] == "answer"]
            entry["first-lowering"] = dict(Counter(r["lowering"] for r in answer_first))
            for field in ("logical", "native", "group"):
                entry[field + "-realizations"] = sum(r[field + "-realized?"] for r in answer_first)
            report.append(entry)
            medians.extend(per_case)
            print(json.dumps(entry), flush=True)
    (output / "totals.json").write_text(json.dumps(report, indent=2) + "\n")
    (output / "medians.json").write_text(json.dumps(medians, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m54", type=Path)
    p.add_argument("m55", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=6)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--setups", type=int, default=3)
    p.add_argument("--stats", type=Path, default=ROOT / "target/jank/stats-ceb")
    p.add_argument("--m24", type=Path, default=ROOT / "target/jank/m24/sol/data-32768")
    p.add_argument("--m27", type=Path, default=ROOT / "target/jank/m27/sol/data-32768")
    p.add_argument("--suite-timeout", type=int, default=240)
    p.add_argument("--summarize-only", action="store_true")
    a = p.parse_args()
    assert a.rounds >= 3 and a.rounds % 3 == 0 and a.repeats > 0 and a.setups > 0
    a.output.mkdir(parents=True, exist_ok=True)
    result = json.loads((a.output / "summary.json").read_text()) if a.summarize_only else score(a)
    summarize(result, a.output)
