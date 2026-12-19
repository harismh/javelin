#!/usr/bin/env python3
"""Verify a real concurrent publication on a private clone of encoded data."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M42/tools"))
from mixed42 import clone
from oracle import payload_prefix_count
from sample import run,validate_memory


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--clone",type=Path,required=True)
    parser.add_argument("--build",type=Path,required=True)
    parser.add_argument("--n",type=int,default=152000000)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    args.clone.mkdir(parents=True,exist_ok=False)
    source=args.database/"data.mdb"
    target=args.clone/"data.mdb"
    before=file_sha(source)
    clone(source,target)
    prefix=args.output/"overlap"
    answer=payload_prefix_count(args.n)
    run(prefix,[args.build/"parallel-overlap45",args.clone,args.n,answer])
    lines=prefix.with_suffix(".ednl").read_text().splitlines()
    assert len(lines)==3 and ":stage :overlap" in lines[0] and ":stage :new-view" in lines[1]
    fields={key:int(value) for key,value in re.findall(r":([\w-]+) (\d+)",lines[0])}
    assert fields["read-start"]<=fields["write-start"]<=fields["write-end"]<=fields["read-end"]
    assert fields["old-count"]==answer and fields["old-point"]==5
    assert fields["new-revision"]==fields["old-revision"]+1
    workers=max(map(int,re.findall(r":parallel-workers (\d+)",lines[0])))
    assert workers>1
    assert f":count {answer-1}" in lines[1] and ":point 0" in lines[1]
    assert file_sha(source)==before
    summary={"immutable_source_sha256":before,"clone_file_bytes":target.stat().st_size,
             "actual_workers":workers,"native":lines,"memory":validate_memory(prefix),
             "commit_during_read":True,"old_count":answer,"new_count":answer-1}
    (args.output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(lines[0],flush=True)
