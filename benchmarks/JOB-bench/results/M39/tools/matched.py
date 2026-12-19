#!/usr/bin/env python3
"""Matched M38/M39 JOB runs on one prepared snapshot, with offline verification."""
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

ENGINES = ("m38", "m39", "m39-segmented")
ROUNDS = 4


def inputs():
    forms, expected = job.inputs()
    order = re.findall(r"\[q-(\d+[a-z])\s+", forms.decode())
    return forms, expected, order, job.observations(expected.decode().splitlines())


def read_pass(directory, prefix, order, expected):
    values = job.observations((directory / (prefix + ".ednl")).read_text().splitlines())
    job.verify_rows(values, expected, order, prefix)
    sample = validate_memory(directory / prefix)
    assert sample["exit_code"] == 0 and sample["samples"] >= 5
    return {q: ns / 1e6 for q, (ns, _) in values.items()}, sample


def summarize(directory):
    forms, answers, order, expected = inputs()
    metadata = json.loads((directory / "metadata.json").read_text())
    assert metadata["forms_sha256"] == sha256(forms).hexdigest()
    assert metadata["reference_sha256"] == sha256(answers).hexdigest()
    assert metadata["archive_sha256"] == metadata["archive_sha256_after"] == job.SNAPSHOT
    assert metadata["prepared_sha256_before"] == metadata["prepared_sha256_after"]
    assert metadata["segmented_sha256_before"] == metadata["segmented_sha256_after"]
    assert metadata["binary_sha256"]["m39"] == metadata["binary_sha256"]["m39-segmented"]
    rounds = metadata["rounds"]
    assert rounds in (2, ROUNDS) and len(metadata["order"]) == len(ENGINES) * (rounds + 1)
    results = {}
    for engine in ENGINES:
        read_pass(directory, f"{engine}-prime", order, expected)
        results[engine] = [
            read_pass(directory, f"{engine}-{i}", order, expected) for i in range(rounds)
        ]
    with (directory / "per-query.csv").open("w", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("query", "m38_ms", "m39_ms", "m39_segmented_ms", "m39_over_m38", "segmented_over_m39"))
        for q in order:
            a, b, c = (median(x[0][q] for x in results[engine]) for engine in ENGINES)
            writer.writerow((q, f"{a:.6f}", f"{b:.6f}", f"{c:.6f}", f"{b/a:.6f}", f"{c/b:.6f}"))
    report = {
        engine: {
            "suite_seconds": [sum(times.values()) / 1000 for times, _ in results[engine]],
            "median_suite_seconds": median(sum(times.values()) / 1000 for times, _ in results[engine]),
            "peak_physical_footprint_bytes": [data["peak_physical_footprint_bytes"] for _, data in results[engine]],
            "peak_resident_bytes": [data["peak_resident_bytes"] for _, data in results[engine]],
        } for engine in ENGINES
    }
    report["answers_verified_including_prime"] = len(ENGINES) * (rounds + 1) * len(order)
    (directory / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


def collect(args):
    forms, answers, order, expected = inputs()
    original = args.archive / "data.mdb"
    prepared = args.prepared / "data.mdb"
    if job.digest(original) != job.SNAPSHOT:
        raise ValueError("Original archive hash differs")
    before = job.digest(prepared)
    segmented = args.segmented / "data.mdb"
    segmented_before = job.digest(segmented)
    args.output.mkdir(parents=True, exist_ok=False)
    args.scratch.mkdir(parents=True, exist_ok=True)
    queries, oracle = args.scratch / "queries.edn", args.scratch / "answers.ednl"
    queries.write_bytes(forms)
    oracle.write_bytes(answers)
    binaries = {"m38": args.m38, "m39": args.m39, "m39-segmented": args.m39}
    stores = {"m38": args.prepared, "m39": args.prepared, "m39-segmented": args.segmented}
    rounds = 2 if args.confirmation else ROUNDS
    metadata = {
        "source_m38": "96d7cc57",
        "host_cpu": subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
        "host_ram_bytes": int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True)),
        "macos": platform.mac_ver()[0],
        "jank_binary_version": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
        "archive_sha256": job.SNAPSHOT,
        "prepared_sha256_before": before,
        "segmented_sha256_before": segmented_before,
        "driver_sha256": job.digest(job.HERE / "job_bench.jank"),
        "forms_sha256": sha256(forms).hexdigest(),
        "reference_sha256": sha256(answers).hexdigest(),
        "binary_sha256": {engine: job.digest(binary) for engine, binary in binaries.items()},
        "sample_interval_seconds": 0.1,
        "rounds": rounds,
        "order": [],
    }
    # Confirmation fills the two missing middle slots for the segmented arm.
    # Across both studies each arm then occupies each scored position twice.
    schedule = (
        ENGINES,
        ("m38", "m39-segmented", "m39"),
        ("m39", "m39-segmented", "m38"),
    ) if args.confirmation else (
        ENGINES,
        ("m39", "m38", "m39-segmented"),
        ("m39-segmented", "m38", "m39"),
        ("m38", "m39", "m39-segmented"),
        ("m39-segmented", "m39", "m38"),
    )
    for n, order_engines in enumerate(schedule, start=-1):
        for engine in order_engines:
            prefix = f"{engine}-prime" if n == -1 else f"{engine}-{n}"
            print(prefix, flush=True)
            run(args.output / prefix, [binaries[engine], stores[engine], queries, oracle])
            timings, _ = read_pass(args.output, prefix, order, expected)
            print(f"Verified 113 answers, {sum(timings.values()) / 1000:.6f} s", flush=True)
            metadata["order"].append(prefix)
    metadata["archive_sha256_after"] = job.digest(original)
    metadata["prepared_sha256_after"] = job.digest(prepared)
    metadata["segmented_sha256_after"] = job.digest(segmented)
    assert metadata["archive_sha256_after"] == job.SNAPSHOT
    assert metadata["prepared_sha256_after"] == before
    assert metadata["segmented_sha256_after"] == segmented_before
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    summarize(args.output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--segmented", type=Path)
    parser.add_argument("--m38", type=Path)
    parser.add_argument("--m39", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--summarize", action="store_true")
    parser.add_argument("--confirmation", action="store_true", help="Separate two-round balanced confirmation")
    args = parser.parse_args()
    if args.summarize:
        summarize(args.output)
    else:
        collect(args)
