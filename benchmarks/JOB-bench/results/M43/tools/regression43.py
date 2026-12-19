#!/usr/bin/env python3
"""Check all 113 JOB and all 146 STATS-CEB answers for two native builds."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "M40/tools"))
sys.path.insert(0, str(HERE.parents[2] / "jank"))
import benchmark as job
from sample import run, validate_memory


def file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stats_clocks(path, expected):
    lines = path.read_text().splitlines()
    assert lines[0] == "ready 4945922", lines[0]
    assert len(lines) == 1 + 2 * len(expected), (len(lines),len(expected))
    clocks = {}
    for start, observation in zip(lines[1::2], lines[2::2]):
        stage, qid, actual, elapsed = observation.split()
        assert stage == "count" and start == f"start {qid}", observation
        qid, actual, elapsed = map(int, (qid, actual, elapsed))
        assert qid not in clocks and actual == expected[qid] and elapsed > 0
        clocks[qid] = elapsed
    assert list(clocks) == list(expected)
    return clocks


def collect(args):
    args.output.mkdir(parents=True, exist_ok=False)
    forms, reference = job.inputs()
    query_path, answer_path = args.output / "queries.edn", args.output / "answers.ednl"
    query_path.write_bytes(forms)
    answer_path.write_bytes(reference)
    order = re.findall(r"\[q-(\d+[a-z])\s+", forms.decode())
    job_expected = job.observations(reference.decode().splitlines())
    metadata = json.loads((args.stats / "metadata.json").read_text())
    stats_expected = {q["id"]:q["expected_count"] for q in metadata["queries"]}
    assert list(stats_expected) == list(range(1, 147)) and len(order) == 113
    archive_before = file_digest(args.archive / "data.mdb")
    file_before = file_digest(args.job / "data.mdb")
    assert archive_before == job.SNAPSHOT
    builds = {revision: Path(path) for revision, path in args.build}
    arms = list(builds)
    schedule = [(revision, "prime") for revision in arms]
    schedule += [(revision, str(i)) for i in range(args.rounds)
                 for revision in (arms if i % 2 == 0 else arms[::-1])]
    observations = {"JOB": {rev: [] for rev in arms}, "STATS-CEB": {rev: [] for rev in arms}}
    with (args.output / "per-query.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("workload", "engine", "pass", "query", "elapsed_ns"))
        for workload in observations:
            for revision, trial in schedule:
                prefix = args.output / f"{workload}-{revision}-{trial}"
                print(prefix.name, flush=True)
                build = builds[revision]
                if workload == "JOB":
                    command = [build / "job-bench", args.job, query_path, answer_path]
                    run(prefix, command)
                    values = job.observations(prefix.with_suffix(".ednl").read_text().splitlines())
                    job.verify_rows(values, job_expected, order, prefix)
                    clocks = {q: elapsed for q, (elapsed, rows) in values.items()}
                else:
                    command = [build / "stats-bench", args.stats, "1"]
                    run(prefix, command)
                    clocks = stats_clocks(prefix.with_suffix(".ednl"), stats_expected)
                memory = validate_memory(prefix)
                writer.writerows((workload, revision, trial, q, ns) for q, ns in clocks.items())
                stream.flush()
                observations[workload][revision].append({
                    "pass":trial, "queries":len(clocks), "elapsed_seconds":sum(clocks.values())/1e9,
                    "footprint_bytes":memory["peak_physical_footprint_bytes"],
                    "resident_bytes":memory["peak_resident_bytes"],
                    "disk_read_bytes":memory["last_sample_disk_read_bytes"],
                })
                print(observations[workload][revision][-1], flush=True)
    assert file_digest(args.archive / "data.mdb") == archive_before
    assert file_digest(args.job / "data.mdb") == file_before
    summary = {workload: {revision: {"observations": rows,
                           "median_seconds":median(r["elapsed_seconds"] for r in rows if r["pass"] != "prime")}
                         for revision, rows in revision_rows.items()}
               for workload, revision_rows in observations.items()}
    summary["inputs"] = {"archive_sha256":archive_before, "private_job_sha256":file_before,
                         "job_queries_sha256":hashlib.sha256(forms).hexdigest(),
                         "job_answers_sha256":hashlib.sha256(reference).hexdigest(),
                         "stats_queries_sha256":file_digest(args.stats / "queries.edn")}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--stats", type=Path, required=True)
    parser.add_argument("--build", nargs=2, action="append", required=True)
    parser.add_argument("--rounds", type=int, default=2)
    collect(parser.parse_args())
