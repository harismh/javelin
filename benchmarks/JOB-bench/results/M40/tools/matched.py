#!/usr/bin/env python3
"""Matched native JOB traversal comparison over the same two physical layouts."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "jank"))
import benchmark as job
from sample import run, validate_memory

ARMS = ("m39-legacy", "m40-legacy", "m39-segmented", "m40-segmented")
# Williams square: each arm occurs once in every position and precedes every
# other arm once across the four scored rounds.
SCHEDULE = ((0,1,3,2), (1,2,0,3), (2,3,1,0), (3,0,2,1))


def run_order(rounds, fixed=False):
    if fixed:
        assert rounds == 4
        for pair in ((0,1),(2,3)):
            for i in pair:
                yield -1,i
            for n,order in enumerate((pair,pair[::-1],pair[::-1],pair)):
                for i in order:
                    yield n,i
    else:
        for n,indices in enumerate((tuple(range(len(ARMS))), *SCHEDULE[:rounds]),start=-1):
            for i in indices:
                yield n,i


def inputs():
    forms, answers = job.inputs()
    order = re.findall(r"\[q-(\d+[a-z])\s+", forms.decode())
    return forms, answers, order, job.observations(answers.decode().splitlines())


def read_pass(directory, prefix, order, expected):
    values = job.observations((directory / (prefix + ".ednl")).read_text().splitlines())
    job.verify_rows(values, expected, order, prefix)
    memory = validate_memory(directory / prefix)
    assert memory["samples"] >= 5
    return {q: ns / 1e6 for q, (ns, _) in values.items()}, memory


def summarize(directory):
    forms, answers, order, expected = inputs()
    metadata = json.loads((directory / "metadata.json").read_text())
    rounds = metadata["rounds"]
    assert rounds in (2, 4)
    assert metadata["forms_sha256"] == sha256(forms).hexdigest()
    assert metadata["reference_sha256"] == sha256(answers).hexdigest()
    assert metadata["archive_sha256_before"] == metadata["archive_sha256_after"] == job.SNAPSHOT
    assert metadata["store_sha256_before"] == metadata["store_sha256_after"]
    expected_order = [f"{ARMS[i]}-prime" if n == -1 else f"{ARMS[i]}-{n}"
                      for n,i in run_order(rounds,metadata.get("schedule")=="fixed-layout")]
    assert metadata["order"] == expected_order
    measured = {}
    for arm in ARMS:
        read_pass(directory, f"{arm}-prime", order, expected)
        measured[arm] = [read_pass(directory, f"{arm}-{i}", order, expected) for i in range(rounds)]
    per_query = {arm: {q: median(t[q] for t, _ in measured[arm]) for q in order} for arm in ARMS}
    with (directory / "per-query.csv").open("w", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("query", *(arm.replace("-", "_")+"_ms" for arm in ARMS),
                         "m40_over_m39_legacy", "m40_over_m39_segmented", "m39_segmented_over_legacy",
                         "m40_segmented_over_legacy"))
        for q in order:
            a,b,c,d = (per_query[arm][q] for arm in ARMS)
            writer.writerow((q, *(f"{v:.6f}" for v in (a,b,c,d,b/a,d/c,c/a,d/b))))
    summary = {}
    for arm in ARMS:
        calls = measured[arm]
        times = [sum(t.values())/1000 for t, _ in calls]
        charge = [m["peak_physical_footprint_bytes"] for _, m in calls]
        resident = [m["peak_resident_bytes"] for _, m in calls]
        summary[arm] = {
            "suite_seconds": times,
            "median_suite_seconds": median(times),
            "sum_per_query_median_seconds": sum(per_query[arm].values())/1000,
            "peak_physical_footprint_bytes": charge,
            "peak_resident_bytes": resident,
            "median_peak_physical_footprint_bytes": median(charge),
            "median_peak_resident_bytes": median(resident),
        }
    summary["answers_verified_including_prime"] = len(ARMS)*(rounds+1)*len(order)
    (directory/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))


def collect(args):
    forms, answers, order, expected = inputs()
    source = args.archive / "data.mdb"
    stores = {"legacy": args.legacy, "segmented": args.segmented}
    old_hash = job.digest(source)
    assert old_hash == job.SNAPSHOT
    hashes = {name: job.digest(store / "data.mdb") for name,store in stores.items()}
    args.output.mkdir(parents=True,exist_ok=False)
    args.scratch.mkdir(parents=True,exist_ok=True)
    query_file, answer_file = args.scratch/"queries.edn", args.scratch/"answers.ednl"
    query_file.write_bytes(forms)
    answer_file.write_bytes(answers)
    binaries = {"m39":args.m39, "m40":args.m40}
    rounds = 2 if args.pilot else 4
    metadata = {
        "m39_source_commit":"d421de3ce95b95a260a71ce6bb218c8d384f26a9",
        "host_cpu":subprocess.check_output(["sysctl","-n","machdep.cpu.brand_string"],text=True).strip(),
        "host_ram_bytes":int(subprocess.check_output(["sysctl","-n","hw.memsize"],text=True)),
        "macos":platform.mac_ver()[0],
        "jank_binary_version":subprocess.check_output(["jank","print-binary-version"],text=True).strip(),
        "archive_sha256_before":old_hash,
        "store_sha256_before":hashes,
        "binary_sha256":{name:job.digest(binary) for name,binary in binaries.items()},
        "driver_sha256":job.digest(job.HERE/"job_bench.jank"),
        "forms_sha256":sha256(forms).hexdigest(),
        "reference_sha256":sha256(answers).hexdigest(),
        "sample_interval_seconds":0.1,
        "rounds":rounds,
        "schedule":"fixed-layout" if args.fixed_layout else "balanced",
        "order":[],
    }
    for n,i in run_order(rounds,args.fixed_layout):
        arm=ARMS[i]
        revision, layout = arm.split("-")
        prefix=f"{arm}-prime" if n==-1 else f"{arm}-{n}"
        print(prefix,flush=True)
        run(args.output/prefix,[binaries[revision],stores[layout],query_file,answer_file])
        elapsed,_=read_pass(args.output,prefix,order,expected)
        print(f"Verified 113 answers, {sum(elapsed.values())/1000:.6f} s",flush=True)
        metadata["order"].append(prefix)
    metadata["archive_sha256_after"]=job.digest(source)
    metadata["store_sha256_after"]={name:job.digest(store/"data.mdb") for name,store in stores.items()}
    assert metadata["archive_sha256_after"]==old_hash and metadata["store_sha256_after"]==hashes
    (args.output/"metadata.json").write_text(json.dumps(metadata,indent=2)+"\n")
    summarize(args.output)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    for name in ("archive","legacy","segmented","m39","m40","scratch"):
        parser.add_argument("--"+name,type=Path)
    parser.add_argument("--pilot",action="store_true")
    parser.add_argument("--fixed-layout",action="store_true")
    parser.add_argument("--summarize",action="store_true")
    args=parser.parse_args()
    summarize(args.output) if args.summarize else collect(args)
