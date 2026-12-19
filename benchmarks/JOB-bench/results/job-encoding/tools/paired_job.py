#!/usr/bin/env python3
"""Interleave checked JOB suite observations across immutable physical stores."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"M40/tools"))
sys.path.insert(0, str(HERE.parents[2]/"jank"))
import benchmark as job
from sample import run, validate_memory


def fingerprint(store):
    file = store/"data.mdb"
    stat = file.stat()
    with file.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"sha256":digest,"bytes":stat.st_size,"allocated_bytes":stat.st_blocks*512}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--arm", nargs=3, action="append", required=True, metavar=("NAME","BUILD","STORE"))
    parser.add_argument("--rounds", type=int, default=6)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    arms = [(label, Path(build), Path(store)) for label, build, store in args.arm]
    assert len({label for label, _, _ in arms}) == len(arms)
    stores = {store: fingerprint(store) for store in {path for _, _, path in arms}}
    forms, answers = job.inputs()
    form_path = args.output/"queries.edn"
    answer_path = args.output/"answers.ednl"
    form_path.write_bytes(forms)
    answer_path.write_bytes(answers)
    order = re.findall(r"\[q-(\d+[a-z])\s+", forms.decode())
    expected = job.observations(answers.decode().splitlines())
    schedule = [(arm,"prime") for arm in arms]
    schedule += [(arm,f"score-{trial}") for trial in range(args.rounds)
                 for arm in (arms if trial % 2 == 0 else reversed(arms))]
    observations = {label:[] for label, _, _ in arms}
    for (label,build,store), trial in schedule:
        prefix = args.output/f"{label}-{trial}"
        run(prefix,[build/"job-bench",store,form_path,answer_path])
        values = job.observations(prefix.with_suffix(".ednl").read_text().splitlines())
        job.verify_rows(values,expected,order,prefix)
        memory = validate_memory(prefix)
        row = {"trial":trial,"answers_verified":len(values),"seconds":sum(v[0] for v in values.values())/1e9,
               "disk_read_bytes":memory["last_sample_disk_read_bytes"],
               "peak_footprint_bytes":memory["peak_physical_footprint_bytes"],
               "peak_resident_bytes":memory["peak_resident_bytes"],
               "per_query_ns":{q:v[0] for q,v in values.items()}}
        observations[label].append(row)
        print(label,trial,round(row["seconds"],6),row["disk_read_bytes"],"113 exact answers",flush=True)
    assert all(fingerprint(store)==proof for store,proof in stores.items())
    medians = {label:median(x["seconds"] for x in rows if x["trial"]!="prime") for label,rows in observations.items()}
    per_query = {label:{q:median(x["per_query_ns"][q] for x in rows if x["trial"]!="prime") for q in order}
                 for label,rows in observations.items()}
    summary = {"query_forms_sha256":hashlib.sha256(forms).hexdigest(), "answers_sha256":hashlib.sha256(answers).hexdigest(),
               "arms":{label:{"storage":stores[store],"binary_sha256":hashlib.sha256((build/"job-bench").read_bytes()).hexdigest()}
                       for label,build,store in arms}, "observations":observations,"median_seconds":medians,
               "per_query_median_ns":per_query}
    (args.output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
