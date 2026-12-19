#!/usr/bin/env python3
"""Matched predecessor, one-worker and parallel query observations."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "M43/tools"))
from adaptive43 import STANDARD, HELD_OUT, held_out
from query42 import expected_answer
from oracle import edn
from sample import run, validate_memory

EXTRA = ("source-fused-min-pruned", "source-fused-min-split")


def supplemental_form(shape, n):
    if shape in EXTRA:
        attr="rank" if shape=="source-fused-min-pruned" else "value"
        form=f"[:find (min ?v) :where [?e :source/{attr} ?v] [?e :source/p0 ?p] [(>= ?p 128)] [(<= ?p 900)]]\n"
        assert n>128
        answer=[[128]] if shape=="source-fused-min-pruned" else held_out("source-fused-min",n)[1]
        return form,answer
    return held_out(shape, n)


def run_one(args, shape, arm, trial, form_file, answer):
    label, build, budget = arm
    prefix = args.output/f"{shape}-{label}-{trial}"
    print(prefix.name,flush=True)
    run(prefix,[Path(build)/"parallel45",args.mode,args.database,shape,args.n,form_file,edn(answer),budget])
    lines = prefix.with_suffix(".ednl").read_text().splitlines()
    assert f':shape "{shape}"' in lines[0] and ':revision 15' in lines[0]
    assert re.search(r":result " + re.escape(edn(answer)) + r"(?=[, }])",lines[0]),lines[0]
    assert ":stage :done" in lines[-1] and (len(lines)==3 if args.mode=="trace" else len(lines)==2)
    memory=validate_memory(prefix)
    wall,cpu=(int(re.search(rf":{key} (\d+)",lines[0])[1])/1e9 for key in ("elapsed-ns","cpu-ns"))
    assert wall > 0 and cpu > 0
    row={"shape":shape,"arm":label,"requested_workers":budget,"mode":args.mode,"trial":trial,"answer":answer,
         "wall_seconds":wall,"cpu_seconds":cpu,"cpu_to_wall":cpu/wall,
         "disk_read_bytes":memory["last_sample_disk_read_bytes"],
         "peak_physical_footprint_bytes":memory["peak_physical_footprint_bytes"],
         "peak_resident_bytes":memory["peak_resident_bytes"],"samples":memory["samples"],
         "plan_and_result":lines[0]}
    if args.mode=="trace":
        row["execution_trace"]=lines[1]
        # The measured route can decline the parallel scanner; when it is
        # selected, independently enforce the requested worker ceiling.
        observed={}
        for key in ("parallel-workers","parallel-tasks","parallel-reserved","filter-none","minimum-output-bound"):
            matches=re.findall(rf":{key} (\d+)",lines[1])
            if matches:
                observed[key]=max(map(int,matches))
        if "parallel-workers" in observed:
            budget_number=8 if budget=="default" else int(budget)
            assert 1<=observed["parallel-workers"]<=budget_number
            assert observed["parallel-reserved"]<=budget_number-1
        row["observed_parallel"]=observed
    prefix.with_suffix(".run.json").write_text(json.dumps(row,indent=2)+"\n")
    print(lines[0],flush=True)
    return row


def summarize(output):
    rows=[json.loads(path.read_text()) for path in sorted(output.glob("*.run.json"))]
    groups=defaultdict(list)
    for row in rows:
        groups[(row["shape"],row["arm"],row["mode"])].append(row)
    summary=[]
    for (shape,arm,mode),result in sorted(groups.items()):
        score=[r for r in result if not r["trial"].startswith("prime")] or result
        summary.append({"shape":shape,"arm":arm,"mode":mode,"median_wall_seconds":median(r["wall_seconds"] for r in score),
                        "median_cpu_seconds":median(r["cpu_seconds"] for r in score),"observations":result})
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--n",type=int,default=152000000)
    parser.add_argument("--arm",nargs=3,action="append",required=True,metavar=("LABEL","BUILD","WORKERS"))
    parser.add_argument("--shapes",nargs="+",required=True,choices=STANDARD+HELD_OUT+EXTRA)
    parser.add_argument("--rounds",type=int,default=1)
    parser.add_argument("--prime",action="store_true")
    parser.add_argument("--mode",choices=("plain","trace"),default="plain")
    parser.add_argument("--label",default="score")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    for shape in args.shapes:
        if shape in STANDARD:
            form_file,answer="-",expected_answer(args.n,shape)
        else:
            form,answer=supplemental_form(shape,args.n)
            form_file=args.output/f"{shape}.edn"
            form_file.write_text(form)
        if args.prime:
            for arm in args.arm:
                run_one(args,shape,arm,"prime",form_file,answer)
        for trial in range(args.rounds):
            for arm in (args.arm if trial%2==0 else reversed(args.arm)):
                run_one(args,shape,arm,f"{args.label}-{trial}",form_file,answer)
        summarize(args.output)
