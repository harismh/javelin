#!/usr/bin/env python3
"""Matched read-only STATS-CEB control using the existing exact count oracle."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M43/tools"))
from regression43 import stats_clocks
from sample import run, validate_memory


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--arm",nargs=2,action="append",required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    metadata=json.loads((args.database/"metadata.json").read_text())
    expected={q["id"]:q["expected_count"] for q in metadata["queries"]}
    assert list(expected)==list(range(1,147))
    observations={label:[] for label,_ in args.arm}
    schedule=[(arm,"prime") for arm in args.arm]+[(arm,f"score-{i}") for i in range(2)
                                                for arm in (args.arm if i==0 else reversed(args.arm))]
    for (label,build),pass_name in schedule:
        prefix=args.output/f"{label}-{pass_name}"
        run(prefix,[Path(build)/"stats-bench",args.database,"1"])
        clocks=stats_clocks(prefix.with_suffix(".ednl"),expected)
        memory=validate_memory(prefix)
        row={"pass":pass_name,"seconds":sum(clocks.values())/1e9,"answers_verified":len(clocks),
             "disk_read_bytes":memory["last_sample_disk_read_bytes"],"per_query_ns":clocks}
        observations[label].append(row)
        print(label,pass_name,row["seconds"],flush=True)
    (args.output/"summary.json").write_text(json.dumps({"observations":observations,
        "median_seconds":{label:median(r["seconds"] for r in rows if r["pass"]!="prime")
                          for label,rows in observations.items()}},indent=2)+"\n")
