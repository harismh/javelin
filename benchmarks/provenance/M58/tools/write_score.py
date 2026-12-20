#!/usr/bin/env python3
"""Isolated writes, exact tracking, and refresh after every publication."""
import argparse
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile
import time
from score import ROOT, m53, m54, VERSIONS

MODES = ("plain", "tracked", "reader")
PROFILES = ((1, 512), (32, 128))


def measure(a, engine, command, storage, mode, batch, samples, round_):
    label = f"{engine}-{storage}-{mode}-{batch}-{round_}"
    existing = a.output / f"{label}.ednl"
    if existing.exists():
        # Resume only fully recorded runs. All checks below still apply.
        rows = m53.rows(existing)
        wall = None
    else:
        with tempfile.TemporaryDirectory(prefix="private-db-", dir=a.output) as directory:
            start = time.perf_counter()
            rows, timeout = m54.run(a.output, label, command(directory), 180)
            wall = time.perf_counter() - start
        assert not timeout
    done, clocks = m53.stage(rows, "done"), m53.stage(rows, "sample")
    assert len(done) == 1 and done[0]["samples"] == samples
    assert len(clocks) == samples and done[0]["changed-facts"] == 2 * batch * samples
    assert all(r["batch"] == batch and r["facts"] == 2 * batch for r in clocks)
    assert [r["i"] for r in clocks] == list(range(64, 64 + samples))
    if engine in VERSIONS:
        assert [r["revision"] for r in clocks] == list(range(clocks[0]["revision"], clocks[0]["revision"] + samples))
        # The shared EDNL scalar parser flattens the nested history fields.
        assert done[0]["exact?"] == (mode != "plain")
    if mode == "reader":
        assert all(r["refresh-ns"] > 0 and r["mode"] == "incremental"
                   and r["aggregate-mode"] == "incremental"
                   and r["end-to-end-ns"] == r["write-ns"] + r["refresh-ns"] for r in clocks)
    else:
        assert all(r["refresh-ns"] is None and r["end-to-end-ns"] == r["write-ns"] for r in clocks)
    result = {"engine": engine, "storage": storage, "mode": mode, "batch": batch,
              "round": round_, "wall-s": wall, "done": done[0], "samples": clocks}
    print(label, "verified", len(clocks), "writes", flush=True)
    return result


def metrics(values, batch):
    ordered = sorted(values)
    return {"median-us": statistics.median(values) / 1e3,
            "p95-us": ordered[math.ceil(len(values) * .95) - 1] / 1e3,
            "p99-us": ordered[math.ceil(len(values) * .99) - 1] / 1e3,
            "transactions-per-timed-second": len(values) * 1e9 / sum(values),
            "cardinality-one-edits-per-timed-second": batch * len(values) * 1e9 / sum(values)}


def summarize(runs):
    results = []
    for engine, storage, mode, batch in sorted({(x["engine"], x["storage"], x["mode"], x["batch"])
                                               for x in runs}):
        selected = [x for x in runs if (x["engine"], x["storage"], x["mode"], x["batch"])
                    == (engine, storage, mode, batch)]
        clocks = ["write-ns", "end-to-end-ns"] + (["refresh-ns"] if mode == "reader" else [])
        fields = {}
        for clock in clocks:
            values = [r[clock] for o in selected for r in o["samples"]]
            per_run = [metrics([r[clock] for r in o["samples"]], batch) for o in selected]
            fields[clock] = {"pooled": metrics(values, batch), "per-process": per_run,
                             "median-process": {k: statistics.median(r[k] for r in per_run)
                                                for k in per_run[0]}, "samples": len(values),
                             "first-quarter-median-us": statistics.median(
                                 r[clock] for o in selected for r in o["samples"][:len(o["samples"]) // 4]) / 1e3,
                             "last-quarter-median-us": statistics.median(
                                 r[clock] for o in selected for r in o["samples"][-(len(o["samples"]) // 4):]) / 1e3}
        row = {"engine": engine, "storage": storage, "mode": mode, "batch": batch, "clocks": fields}
        results.append(row)
        print(engine, storage, mode, batch, fields["write-ns"]["pooled"],
              fields["end-to-end-ns"]["pooled"], flush=True)
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m57", type=Path)
    p.add_argument("m58", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--datalevin", type=Path)
    p.add_argument("--disk-only", action="store_true")
    a = p.parse_args()
    a.output = a.output.resolve()
    a.output.mkdir(parents=True, exist_ok=True)
    binaries = {v: getattr(a, v).resolve() for v in VERSIONS}
    cases = [(storage, mode, batch, n) for storage in (("disk",) if a.disk_only else ("memory", "disk"))
             for batch, n in PROFILES for mode in MODES]
    runs = []
    for round_ in range(a.rounds):
        for case in cases if round_ % 2 == 0 else reversed(cases):
            storage, mode, batch, n = case
            order = VERSIONS if (round_ + cases.index(case)) % 2 == 0 else VERSIONS[::-1]
            for engine in order:
                runs.append(measure(a, engine, lambda directory: [binaries[engine], storage, directory, mode, batch, n],
                                    storage, mode, batch, n, round_))
    dlv = None
    if a.datalevin:
        checkout = a.datalevin.resolve()
        driver = Path(__file__).with_name("write_datalevin.clj").resolve()
        dlv = {"commit": subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip(),
               "production-diff": subprocess.check_output(["git", "-C", checkout, "diff", "--stat", "--", "src"], text=True).strip(),
               "java": subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, text=True).strip(),
               "driver-sha256": m53.sha(driver)}
        assert not dlv["production-diff"]
        for round_ in range(a.rounds):
            for batch, n in PROFILES if round_ % 2 == 0 else reversed(PROFILES):
                runs.append(measure(a, "datalevin",
                    lambda directory: ["/bin/sh", "-c", 'cd "$1"; shift; exec "$@"', "m58-write", checkout,
                                       "clojure", "-J-Xmx5g", "-M:dev", driver, directory, batch, n],
                    "disk", "plain", batch, n, round_))
    result = {"binaries": {v: m53.sha(b) for v, b in binaries.items()},
              "datalevin": dlv, "runs": runs}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (a.output / "medians.json").write_text(json.dumps(summarize(runs), indent=2) + "\n")


if __name__ == "__main__":
    main()
