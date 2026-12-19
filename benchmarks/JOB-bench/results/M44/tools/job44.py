#!/usr/bin/env python3
"""Real JOB: identical repacked input, storage/admission costs and all query answers."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M40/tools"))
sys.path.insert(0,str(HERE.parents[2]/"jank"))
import benchmark as job
from sample import run


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def file_stats(path):
    stat=path.stat()
    return {"bytes":stat.st_size,"allocated_bytes":stat.st_blocks*512,"sha256":sha(path)}


def input_digest(directory):
    aggregate=hashlib.sha256()
    paths=sorted(path for path in directory.rglob("*") if path.is_file())
    for path in paths:
        aggregate.update(str(path.relative_to(directory)).encode()+b"\0"+bytes.fromhex(sha(path)))
    return {"files":len(paths),"sha256":aggregate.hexdigest()}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--archive",type=Path,required=True)
    parser.add_argument("--arm",nargs=3,action="append",required=True,metavar=("ENGINE","BUILD","STORE"))
    parser.add_argument("--read-only",action="store_true",help="Score existing stores without admitting another copy")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    archive_sha=sha(args.archive/"data.mdb")
    assert archive_sha==job.SNAPSHOT
    forms,answers=job.inputs()
    forms_path,answers_path=args.output/"queries.edn",args.output/"answers.ednl"
    forms_path.write_bytes(forms)
    answers_path.write_bytes(answers)
    order=re.findall(r"\[q-(\d+[a-z])\s+",forms.decode())
    expected=job.observations(answers.decode().splitlines())
    arms=[(engine,Path(build),Path(store)) for engine,build,store in args.arm]
    input_before=input_digest(args.input)
    summary={"archive_sha256":archive_sha,"segmented_input":input_before,"query_forms_sha256":hashlib.sha256(forms).hexdigest(),
             "query_answers_sha256":hashlib.sha256(answers).hexdigest(),"admission":{},"queries":{}}
    for engine,build,store in arms:
        if args.read_only:
            summary["admission"][engine]={"existing_store":True,"storage":file_stats(store/"data.mdb")}
            summary["queries"][engine]=[]
            continue
        assert not store.exists(),store
        # Prime and independently fingerprint the exact imported files before
        # each engine's admission clock to constrain input-cache differences.
        assert input_digest(args.input)==input_before
        prefix=args.output/f"{engine}-admission"
        memory=run(prefix,[build/"admit-job",args.input,store])
        lines=prefix.with_suffix(".ednl").read_text().splitlines()
        assert len(lines)==22 and ":facts 277878454" in lines[-1] and ":revision 21" in lines[-1],lines[-1]
        run(args.output/f"{engine}-encodings",[build/"compression44","encoding-summary",store,args.input,"1","-"])
        summary["admission"][engine]={"elapsed_seconds":memory["elapsed_seconds"],
                                      "disk_read_bytes":memory["last_sample_disk_read_bytes"],
                                      "peak_footprint_bytes":memory["peak_physical_footprint_bytes"],
                                      "peak_resident_bytes":memory["peak_resident_bytes"],
                                      "storage":file_stats(store/"data.mdb"),"layout":lines[-1]}
        summary["queries"][engine]=[]
        print(engine,summary["admission"][engine],flush=True)
    schedule=[(arm,"prime") for arm in arms]
    schedule.extend((arm,str(trial)) for trial in range(2) for arm in (arms if trial==0 else arms[::-1]))
    for (engine,build,store),trial in schedule:
        prefix=args.output/f"{engine}-{trial}"
        memory=run(prefix,[build/"job-bench",store,forms_path,answers_path])
        values=job.observations(prefix.with_suffix(".ednl").read_text().splitlines())
        job.verify_rows(values,expected,order,prefix)
        row={"trial":trial,"answers_verified":len(values),"seconds":sum(v[0] for v in values.values())/1e9,
             "disk_read_bytes":memory["last_sample_disk_read_bytes"],
             "peak_footprint_bytes":memory["peak_physical_footprint_bytes"],
             "peak_resident_bytes":memory["peak_resident_bytes"],
             "per_query_ns":{q:v[0] for q,v in values.items()}}
        summary["queries"][engine].append(row)
        print(engine,trial,row["seconds"],"113 exact answers",flush=True)
    for engine,_,store in arms:
        assert file_stats(store/"data.mdb")==summary["admission"][engine]["storage"]
    assert sha(args.archive/"data.mdb")==archive_sha
    assert input_digest(args.input)==input_before
    summary["median_seconds"]={engine:median(row["seconds"] for row in trials if row["trial"]!="prime")
                               for engine,trials in summary["queries"].items()}
    (args.output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
