#!/usr/bin/env python3
"""Supplemental ordinary row-store read/write subset, without retained views or compaction."""
import argparse
from bisect import bisect_right
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sys.path.insert(0,str(ROOT/"benchmarks/JOB-bench/results/M40/tools"))
from sample import run,validate_memory
from sustained46 import quantiles,interval_overlap


def possible_value(name,rows,every,count):
    if name=="point":
        return 0 if not count else 1+rows*((count-1)//rows)
    if name=="sum":
        span=min(rows,count)
        return span*(2*count-span+1)//2
    assert name in ("amber","violet")
    return int(name==("amber" if (count//every)%2==0 else "violet"))


def verify(prefix):
    events=defaultdict(list)
    for line in prefix.with_suffix(".ednl").read_text().splitlines():
        stage,*fields=line.split(",")
        assert stage in ("initial","schedule","write","read","verified"),line
        events[stage].append(fields)
    rows,n,rate,every=map(int,events["initial"][0])
    origin,reported_rate=map(int,events["schedule"][0])
    assert rate==reported_rate and events["verified"]==[[str(n)]]
    writes=[tuple(map(int,row)) for row in events["write"]]
    assert len(writes)==n
    starts,ends=map(list,zip(*writes))
    deadlines=[origin+i*10**9//rate for i in range(n)]
    assert all(deadline<=start<=end for deadline,start,end in zip(deadlines,starts,ends))
    assert all(end<=next_start for end,next_start in zip(ends,starts[1:]))
    ack_index=max(range(n),key=lambda i:ends[i]-starts[i])
    response_index=max(range(n),key=lambda i:ends[i]-deadlines[i])
    ack_start,ack_end=writes[ack_index]
    outlier_reads=[]
    clocks=defaultdict(list)
    overlaps=0
    last_end=0
    for name,*raw in events["read"]:
        start,end,lower,upper,actual=map(int,raw)
        assert last_end<=start<=end and 0<=lower<=upper<=n
        independently_lower=bisect_right(ends,start)
        independently_upper=bisect_right(starts,end)
        assert lower<=independently_lower
        # Intersect driver bounds with actual transaction intervals.
        assert any(actual==possible_value(name,rows,every,count)
                   for count in range(max(lower,independently_lower),min(upper,independently_upper)+1))
        if start<ack_end and end>ack_start:
            outlier_reads.append({"query":name,"start_seconds":(start-origin)/1e9,"end_seconds":(end-origin)/1e9,
                                  "latency_ms":(end-start)/1e6,"lower":lower,"upper":upper,"answer":actual})
        overlaps+=interval_overlap(starts,ends,start,end)
        clocks[name].append(end-start)
        last_end=end
    assert set(clocks)=={"point","sum","amber","violet"}
    memory=validate_memory(prefix)

    def write_detail(i):
        return {"ordinal":i+1,"deadline_seconds":(deadlines[i]-origin)/1e9,
                "start_seconds":(starts[i]-origin)/1e9,"end_seconds":(ends[i]-origin)/1e9,
                "transaction_ms":(ends[i]-starts[i])/1e6,"offered_response_ms":(ends[i]-deadlines[i])/1e6,
                "pending_at_start":bisect_right(deadlines,starts[i])-i,
                "pending_after_ack":bisect_right(deadlines,ends[i])-(i+1)}

    return {"rows":rows,"offered_writes":n,"offered_rate":rate,"query_answers_verified":sum(map(len,clocks.values())),
            "queries_overlapping_write":overlaps,"ack_latency":quantiles([end-start for start,end in writes]),
            "offered_response":quantiles([end-deadline for end,deadline in zip(ends,deadlines)]),
            "query_latencies":{name:quantiles(values) for name,values in clocks.items()},
            "peak_pending":max(i+1-bisect_right(ends,deadline) for i,deadline in enumerate(deadlines)),
            "pending_at_offer_end":n-bisect_right(ends,origin+n*10**9//rate),
            "drain_seconds":max(0,ends[-1]-(origin+n*10**9//rate))/1e9,
            "peak_footprint_bytes":memory["peak_physical_footprint_bytes"],
            "peak_resident_bytes":memory["peak_resident_bytes"],
            "max_ack_detail":write_detail(ack_index),"max_response_detail":write_detail(response_index),
            "reads_overlapping_max_ack":outlier_reads}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--javelin",type=Path,required=True)
    parser.add_argument("--datalevin",type=Path,required=True)
    parser.add_argument("--rows",type=int,default=16384)
    parser.add_argument("--seconds",type=int,default=30)
    parser.add_argument("--rate",type=int,default=512)
    parser.add_argument("--every",type=int,default=1024)
    parser.add_argument("--reverse",action="store_true")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    args.scratch.mkdir(parents=True,exist_ok=True)
    n=args.rate*args.seconds
    summary={"datalevin_commit":subprocess.check_output(["git","-C",str(args.datalevin),"rev-parse","HEAD"],text=True).strip(),
             "datalevin_production_diff":subprocess.check_output(["git","-C",str(args.datalevin),"diff","--stat","--","src"],text=True).strip(),
             "trials":{}}
    for engine in (["datalevin","javelin"] if args.reverse else ["javelin","datalevin"]):
        path=args.scratch.resolve()/engine
        assert not path.exists(),path
        arguments=[str(path),str(args.rows),str(n),str(args.rate),str(args.every)]
        if engine=="javelin":
            command=[args.javelin.resolve(),*arguments]
        else:
            command=["/bin/sh","-c",'cd "$1"; shift; exec "$@"',"common46",args.datalevin.resolve(),
                     "clojure","-J-Xmx5g","-M:dev",HERE/"common_datalevin46.clj",
                     ROOT/"benchmarks/replication/writes.cljc",HERE/"common46.cljc",*arguments]
        prefix=args.output/engine
        print(engine,flush=True)
        run(prefix,command)
        result=verify(prefix)
        summary["trials"][engine]=result
        (args.output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(result,flush=True)
