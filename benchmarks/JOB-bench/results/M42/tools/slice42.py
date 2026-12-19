#!/usr/bin/env python3
"""One separate M42 source-side 4M-window scan diagnostic."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M40/tools"))
from query42 import expected_answer
from sample import run,validate_memory


def summary(directory,quiet=False):
    prefix=directory/"source-4m"
    n=json.loads(prefix.with_suffix(".run.json").read_text())["owners"]
    lines=prefix.with_suffix(".ednl").read_text().splitlines()
    assert len(lines)==3 and f":result {expected_answer(n,'payload-source-broad')}" in lines[0]
    assert ":method :windowed-weighted-tree" in lines[0] and ":stage :slice-diagnostic" in lines[1]
    assert ':mode "slice42"' in lines[2] and f":owners {n}" in lines[2]
    counters={k:int(v) for k,v in re.findall(r":([\w-]+) (\d+)",lines[1])}
    assert counters["domain-rows"]==n and counters["max-window-rows"]<=4194304
    assert counters["windows"]>0 and counters["hints"]>0 and counters["hint-bytes"]>0
    mem=validate_memory(prefix)
    result={"seconds":int(re.search(r":elapsed-ns (\d+)",lines[0])[1])/1e9,
            **counters,"last_disk_read_bytes":mem["last_sample_disk_read_bytes"],
            "peak_physical_footprint_bytes":mem["peak_physical_footprint_bytes"]}
    if not quiet:print(json.dumps(result,indent=2))
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--build",type=Path)
    parser.add_argument("--database",type=Path)
    parser.add_argument("--n",type=int,default=152000000)
    parser.add_argument("--summarize",action="store_true")
    args=parser.parse_args()
    if args.summarize:summary(args.output)
    else:
        args.output.mkdir(parents=True)
        prefix=args.output/"source-4m"
        run(prefix,[args.build/"slice42",args.database,args.n,expected_answer(args.n,"payload-source-broad")])
        prefix.with_suffix(".run.json").write_text(json.dumps({"owners":args.n},indent=2)+"\n")
        summary(args.output)
