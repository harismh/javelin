#!/usr/bin/env python3
"""Score M56 native JOB and continuity against pinned independent answers."""
import argparse
from collections import Counter, defaultdict
import gzip
import importlib.util
import json
from pathlib import Path
import statistics
import time

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("m55", ROOT / "benchmarks/provenance/M55/tools/score.py")
m55 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m55)
m54, m53 = m55.m54, m55.m53
ARMS = ("ordinary", "prepared", "answer")


def run(a, label, command, timeout=240):
    start = time.perf_counter_ns()
    rows, timed_out = m54.run(a.output, label, command, timeout)
    assert not timed_out, label
    return rows, time.perf_counter_ns() - start


def score(a):
    suites = {"stats": (a.stats, a.stats / "queries.edn", 146),
              "m24": (a.m24, ROOT / "benchmarks/relations/composition-workload.edn", 3),
              "m27": (a.m27, ROOT / "benchmarks/relations/distinct-aggregation-workload.edn", 4)}
    fixture = ROOT / "test/reference/job/expected.edn"
    job_base = [a.job_binary, "inventory", a.job_view, a.job_inputs, fixture, "[]", 0, 0]
    records, _ = run(a, "job-inventory", job_base)
    data = {stage: m53.stage(records, stage) for stage in ("coverage", "first", "warm", "setup", "verified")}
    data.update({"native-decline": [], "process-wall": [], "control": []})
    assert len(data["coverage"]) == 113
    accepted = {"job": [r["id"] for r in data["coverage"] if r["accepted?"]]}
    print("JOB accepted", len(accepted["job"]), "/113 physical plans",
          sum(r["physical?"] for r in data["coverage"]), flush=True)
    frozen = json.load(gzip.open(ROOT / "benchmarks/provenance/M55/evidence/corpus.json.gz", "rt"))
    expected = {(x["suite"], x["id"]) for x in frozen["coverage"] if x["version"] == "m55" and x["accepted?"]}
    for suite, (directory, workload, count) in suites.items():
        records, _ = run(a, f"{suite}-inventory",
                         [a.continuity_binary, "inventory", suite, directory, workload, "[]", 0, 0, 0])
        rows = m53.stage(records, "coverage")
        assert len(rows) == count
        data["coverage"].extend(rows)
        accepted[suite] = [r["id"] for r in rows if r["accepted?"]]
        print(suite, len(accepted[suite]), "/", count, flush=True)
    assert {(s, id_) for s in suites for id_ in accepted[s]} == expected
    assert len(data["coverage"]) == 266

    for round_ in range(a.rounds):
        command = [a.job_binary, "score", a.job_view, a.job_inputs, fixture, m55.id_vector(accepted["job"]),
                   a.repeats, round_]
        records, wall = run(a, f"job-{round_}", command, a.job_timeout)
        verified = m53.stage(records, "verified")
        assert len(verified) == len(accepted["job"])
        native_ids = {x["id"] for x in verified if x["native?"]}
        for x in verified:
            assert x["checks"] == (3 if x["native?"] else 2) * (a.repeats + 1)
        first, warm = m53.stage(records, "first"), m53.stage(records, "warm")
        assert len(first) == len(accepted["job"]) * 3
        assert len(warm) == (2 * len(accepted["job"]) + len(native_ids)) * a.repeats
        assert all(r["lowering"] == "semijoin-minima" and r["logical-unrealized?"]
                   for r in first if r["arm"] == "answer" and r["verified?"])
        assert all(r["lowering"] == "semijoin-minima" for r in warm if r["arm"] == "answer")
        for stage in ("first", "warm", "verified", "native-decline"):
            data[stage].extend({**r, "round": round_} for r in m53.stage(records, stage))
        data["process-wall"].append({"suite": "job", "round": round_, "elapsed-ns": wall})
        print("JOB", round_, len(native_ids), "verified native", flush=True)
    if len(accepted["job"]) != 113:
        rows, _ = run(a, "job-ordinary-control",
                      [a.job_binary, "control", a.job_view, a.job_inputs, fixture, "[]", 0, 0])
        data["control"] = m53.stage(rows, "control")
        assert len(data["control"]) == 113

    for round_ in range(a.rounds):
        for suite in suites if round_ % 2 == 0 else reversed(suites):
            directory, workload, _ = suites[suite]
            ids = accepted[suite]
            rows, wall = run(a, f"{suite}-{round_}", [a.continuity_binary, "score", suite, directory, workload,
                             m55.id_vector(ids), a.repeats, 1, round_])
            route = {"stats": "weighted-tree", "m24": "fused-projection", "m27": "fused-batch"}[suite]
            first = m53.stage(rows, "first")
            warm = m53.stage(rows, "warm")
            assert len(first) == 3 * len(ids) and len(warm) == 3 * len(ids) * a.repeats
            assert all(x["lowering"] == route and x["logical-realized?"] is False
                       for x in first if x["arm"] == "answer")
            assert all(x["lowering"] == route for x in warm if x["arm"] == "answer")
            verified = m53.stage(rows, "verified")
            assert len(verified) == len(ids) and all(x["checks"] == 3 * (a.repeats + 1) for x in verified)
            for stage in ("first", "warm", "setup", "verified"):
                data[stage].extend({**x, "round": round_} for x in m53.stage(rows, stage))
            data["process-wall"].append({"suite": suite, "round": round_, "elapsed-ns": wall})
            print(suite, round_, "verified", len(ids), route, flush=True)
    data.update({"rounds": a.rounds, "repeats": a.repeats,
                 "job-binary-sha256": m53.sha(a.job_binary),
                 "continuity-binary-sha256": m53.sha(a.continuity_binary)})
    (a.output / "summary.json").write_text(json.dumps(data, indent=2) + "\n")
    return data


def summarize(data, output):
    results, totals = [], []
    for suite in ("job", "stats", "m24", "m27"):
        first = [r for r in data["first"] if r["suite"] == suite]
        warm = [r for r in data["warm"] if r["suite"] == suite]
        all_ids = {r["id"] for r in first}
        complete = {id_ for id_ in all_ids if sum(r["id"] == id_ and r["arm"] == "answer"
                    for r in warm) == data["rounds"] * data["repeats"]}
        cases = []
        for id_ in sorted(complete):
            row = {"suite": suite, "id": id_}
            for arm in ARMS:
                f = [r for r in first if r["id"] == id_ and r["arm"] == arm]
                w = [r for r in warm if r["id"] == id_ and r["arm"] == arm]
                assert len(f) == data["rounds"] and len(w) == data["rounds"] * data["repeats"]
                assert len(set(r["position"] for r in f)) == 3
                row[arm] = {field.replace("-ns", "-ms"): statistics.median(r[field] / 1e6 for r in f)
                            for field in ("setup-ns", "execute-ns", "total-ns")}
                row[arm]["warm-ms"] = statistics.median(r["elapsed-ns"] / 1e6 for r in w)
            cases.append(row)
        entry = {"suite": suite, "accepted": len(all_ids), "scored-native": len(complete)}
        for arm in ARMS:
            f = [r for r in first if r["id"] in complete and r["arm"] == arm]
            w = [r for r in warm if r["id"] in complete and r["arm"] == arm]
            entry[arm] = {field.replace("-ns", "-ms"): m55.totals(f, field, ("round",))
                          for field in ("setup-ns", "execute-ns", "total-ns")}
            entry[arm]["warm-ms"] = m55.totals(w, "elapsed-ns", ("round", "sample"))
            entry[arm]["first-position-ms"] = [
                sum(statistics.median(r["total-ns"] / 1e6 for r in f if r["id"] == id_ and r["position"] == pos)
                    for id_ in complete) for pos in range(3)]
        for arm in ("ordinary", "prepared"):
            entry[f"warm-within-5%-of-{arm}"] = sum(r["answer"]["warm-ms"] <= 1.05 * r[arm]["warm-ms"] for r in cases)
        entry["routes"] = dict(Counter(r["lowering"] for r in first if r["arm"] == "answer"))
        entry["process-wall-ms"] = [x["elapsed-ns"] / 1e6 for x in data["process-wall"] if x["suite"] == suite]
        results.extend(cases)
        totals.append(entry)
        print(json.dumps(entry), flush=True)
    (output / "medians.json").write_text(json.dumps(results, indent=2) + "\n")
    (output / "totals.json").write_text(json.dumps(totals, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job_binary", type=Path)
    p.add_argument("continuity_binary", type=Path)
    p.add_argument("job_view", type=Path)
    p.add_argument("job_inputs", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--job-timeout", type=int, default=300)
    p.add_argument("--stats", type=Path, default=ROOT / "target/jank/stats-ceb")
    p.add_argument("--m24", type=Path, default=ROOT / "target/jank/m24/sol/data-32768")
    p.add_argument("--m27", type=Path, default=ROOT / "target/jank/m27/sol/data-32768")
    p.add_argument("--summarize-only", action="store_true")
    a = p.parse_args()
    assert a.rounds == 3 and a.repeats > 0
    a.output.mkdir(parents=True, exist_ok=True)
    data = json.loads((a.output / "summary.json").read_text()) if a.summarize_only else score(a)
    summarize(data, a.output)
