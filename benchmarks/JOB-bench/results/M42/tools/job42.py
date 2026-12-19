#!/usr/bin/env python3
"""M42 fixed-layout paired regression of the unchanged 113 JOB queries."""
import argparse
import json
from statistics import median
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "jank"))
sys.path.insert(0, str(HERE.parents[1] / "M40" / "tools"))
import benchmark as job
from matched import inputs, read_pass
from sample import run


def summarize(directory):
    meta = json.loads((directory/"metadata.json").read_text())
    forms, answers, order, expected = inputs()
    assert meta["forms_sha256"] == sha256(forms).hexdigest()
    assert meta["reference_sha256"] == sha256(answers).hexdigest()
    assert meta["archive_before"] == meta["archive_after"] == job.SNAPSHOT
    assert meta["store_before"] == meta["store_after"]
    assert meta["order"] == ["m41-prime", "m42-prime", "m41-0", "m42-0", "m42-1", "m41-1"]
    results = {}
    for rev in ("m41", "m42"):
        read_pass(directory, f"{rev}-prime", order, expected)
        calls = [read_pass(directory, f"{rev}-{i}", order, expected) for i in range(2)]
        totals = [sum(t.values())/1000 for t, _ in calls]
        results[rev] = {"seconds": totals, "median_seconds": median(totals),
                        "sum_per_query_median_seconds": sum(median(t[q] for t,_ in calls) for q in order)/1000,
                        "per_query_median_ms": {q:median(t[q] for t,_ in calls) for q in order},
                        "physical_footprint_bytes": [m["peak_physical_footprint_bytes"] for _,m in calls]}
    results["answers_verified"] = len(meta["order"])*113
    return results


def collect(args):
    args.output.mkdir(parents=True)
    args.scratch.mkdir(parents=True)
    forms, answers, order, expected = inputs()
    q, a = args.scratch/"queries.edn", args.scratch/"answers.ednl"
    q.write_bytes(forms)
    a.write_bytes(answers)
    before = job.digest(args.archive/"data.mdb")
    assert before == job.SNAPSHOT
    store_before = job.digest(args.store/"data.mdb")
    metadata = {"archive_before": before, "store_before": store_before, "order": [],
                "forms_sha256":job.digest(q), "reference_sha256":job.digest(a)}
    for name in ["m41-prime","m42-prime","m41-0","m42-0","m42-1","m41-1"]:
        rev = name.split("-")[0]
        print(name, flush=True)
        run(args.output/name, [getattr(args, rev), args.store, q, a])
        timings, _ = read_pass(args.output, name, order, expected)
        metadata["order"].append(name)
        print(f"113 checked answers, {sum(timings.values())/1000:.6f}s", flush=True)
    metadata["archive_after"] = job.digest(args.archive/"data.mdb")
    metadata["store_after"] = job.digest(args.store/"data.mdb")
    (args.output/"metadata.json").write_text(json.dumps(metadata,indent=2)+"\n")
    result = summarize(args.output)
    (args.output/"summary.json").write_text(json.dumps(result,indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    for opt in ("archive","store","m41","m42","scratch"):
        parser.add_argument("--"+opt,type=Path)
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    if args.verify:
        assert summarize(args.output) == json.loads((args.output/"summary.json").read_text())
    else:
        collect(args)
