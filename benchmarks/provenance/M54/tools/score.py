#!/usr/bin/env python3
"""Matched timings for every original accepted corpus form."""
import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location(
    "m53", ROOT / "benchmarks/provenance/M53/tools/score.py")
m53 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m53)


def run(output, name, command, timeout):
    prefix = output / name
    timed_out = False
    try:
        with prefix.with_suffix(".ednl").open("x") as out, prefix.with_suffix(".stderr").open("x") as err:
            proc = subprocess.run([str(arg) for arg in command], stdout=out, stderr=err,
                                  timeout=timeout, check=False)
        assert proc.returncode == 0, (name, proc.returncode)
    except subprocess.TimeoutExpired:
        timed_out = True
    records = m53.rows(prefix.with_suffix(".ednl"))
    if not timed_out:
        assert len(m53.stage(records, "done")) == 1, name
    return records, timed_out


def score(a):
    suites = {
        "job": (a.stats, ROOT / "test/reference/job/expected.edn", 113),
        "stats": (a.stats, a.stats / "queries.edn", 146),
        "m24": (a.m24, ROOT / "benchmarks/relations/composition-workload.edn", 3),
        "m27": (a.m27, ROOT / "benchmarks/relations/distinct-aggregation-workload.edn", 4),
    }
    coverage, deferred, verified = {}, set(), set()
    samples, startup, timeouts = [], [], []

    def collect(records, round_):
        for row in m53.stage(records, "coverage"):
            key = (row["suite"], row["id"])
            assert coverage.setdefault(key, row) == row
        for row in m53.stage(records, "verified"):
            assert row["checks"] == 3 * (a.repeats + 1)
            verified.add((row["suite"], row["id"], round_))
        samples.extend({**r, "round": round_} for r in m53.stage(records, "warm"))
        startup.extend({**r, "round": round_} for r in m53.stage(records, "startup"))
        deferred.update((r["suite"], r["id"]) for r in m53.stage(records, "deferred"))

    for round_ in range(a.rounds):
        order = list(suites)
        for suite in order if round_ % 2 == 0 else reversed(order):
            directory, workload, size = suites[suite]
            name = f"{suite}-{round_}"
            records, timed_out = run(a.output, name,
                [a.binary, suite, directory, workload, "all", a.repeats, round_], a.suite_timeout)
            assert not timed_out, (name, "suite timeout")
            inventory = m53.stage(records, "coverage")
            assert len(inventory) == size, name
            collect(records, round_)
            print(name, "accepted", sum(x["accepted?"] for x in inventory),
                  "verified", len(m53.stage(records, "verified")),
                  "routes", dict(Counter(x["lowering"] for x in m53.stage(records, "startup"))),
                  "deferred", len(m53.stage(records, "deferred")), flush=True)
    for suite, id_ in sorted(deferred):
        directory, workload, _ = suites[suite]
        for round_ in range(a.rounds):
            records, timed_out = run(a.output, f"{suite}-{id_}-deferred-{round_}",
                [a.binary, suite, directory, workload, id_, a.repeats, round_], a.case_timeout)
            if timed_out:
                timeouts.append({"suite": suite, "id": id_, "round": round_})
                print(suite, id_, "factorized timeout", flush=True)
                break
            collect(records, round_)
    assert len(coverage) == 266
    for key, row in coverage.items():
        row["verified-rounds"] = sum((*key, r) in verified for r in range(a.rounds))
        if not row["accepted?"]:
            assert row["verified-rounds"] == 0, key
        elif row["verified-rounds"] != a.rounds:
            assert key in deferred or key[0] == "job", key
    for suite, id_, round_ in verified:
        rows = [r for r in samples if (r["suite"], r["id"], r["round"]) == (suite, id_, round_)]
        for arm in ("ordinary", "prepared", "answer"):
            assert len([r for r in rows if r["arm"] == arm]) == a.repeats, (suite, id_, arm)
        answer_routes = {r["lowering"] for r in rows if r["arm"] == "answer"}
        first = [r["lowering"] for r in startup
                 if (r["suite"], r["id"], r["round"]) == (suite, id_, round_)]
        assert len(first) == 1 and first[0] is not None
        assert answer_routes == {first[0]}, (suite, id_, answer_routes, first)
    result = {"binary-sha256": m53.sha(a.binary), "rounds": a.rounds, "repeats": a.repeats,
              "coverage": list(coverage.values()), "startup": startup, "warm": samples,
              "deferred": sorted(deferred), "timeouts": timeouts}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def summarize(result):
    samples = defaultdict(lambda: defaultdict(list))
    routes = defaultdict(set)
    for x in result["warm"]:
        key = (x["suite"], x["id"])
        samples[key][x["arm"]].append(x["elapsed-ns"] / 1e6)
        if x["arm"] == "answer":
            routes[key].add(x["lowering"])
    medians = []
    arms = ("ordinary", "prepared", "answer")
    required = result["rounds"] * result["repeats"]
    for key, times in samples.items():
        if any(len(times[arm]) != required for arm in arms):
            continue
        ordinary, prepared, answer = (statistics.median(times[arm]) for arm in arms)
        medians.append({"suite": key[0], "id": key[1], "ordinary-ms": ordinary,
                        "prepared-ms": prepared, "answer-ms": answer,
                        "vs-ordinary": answer / ordinary, "vs-prepared": answer / prepared,
                        "routes": sorted(routes[key])})
    for suite in ("job", "stats", "m24", "m27"):
        cases = [x for x in medians if x["suite"] == suite]
        coverage = [x for x in result["coverage"] if x["suite"] == suite]
        for case in cases:
            print(case)
        print(suite, "coverage", sum(x["accepted?"] for x in coverage), "/", len(coverage),
              "scored", len(cases), "routes", dict(Counter(r for x in cases for r in x["routes"])),
              "sum of medians", {arm: sum(x[arm + "-ms"] for x in cases) for arm in arms},
              "within 5% of ordinary/prepared", sum(x["vs-ordinary"] <= 1.05 for x in cases),
              sum(x["vs-prepared"] <= 1.05 for x in cases))
        complete = {x["id"] for x in cases}
        pass_times = defaultdict(float)
        for x in result["warm"]:
            if x["suite"] == suite and x["id"] in complete:
                pass_times[(x["round"], x["sample"], x["arm"])] += x["elapsed-ns"] / 1e6
        if pass_times:
            print("matched pass medians", {arm: statistics.median(v for k, v in pass_times.items() if k[2] == arm)
                                           for arm in arms})
    return medians


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--repeats", type=int, default=5)
    p.add_argument("--stats", type=Path, default=ROOT / "target/jank/stats-ceb")
    p.add_argument("--m24", type=Path, default=ROOT / "target/jank/m24/sol/data-32768")
    p.add_argument("--m27", type=Path, default=ROOT / "target/jank/m27/sol/data-32768")
    p.add_argument("--suite-timeout", type=int, default=240)
    p.add_argument("--case-timeout", type=int, default=30)
    p.add_argument("--summarize-only", action="store_true")
    a = p.parse_args()
    a.binary = a.binary.resolve()
    a.output.mkdir(parents=True, exist_ok=True)
    result = (json.loads((a.output / "summary.json").read_text())
              if a.summarize_only else score(a))
    (a.output / "medians.json").write_text(json.dumps(summarize(result), indent=2) + "\n")
