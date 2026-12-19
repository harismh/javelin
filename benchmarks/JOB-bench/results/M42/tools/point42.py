#!/usr/bin/env python3
"""Fresh-process public point-query and entire-entity controls."""
import argparse
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M40/tools"))
from sample import run,validate_memory


def expected_ids(n,points):
    return [1+(1234567+i*104729*7919)%n for i in range(points)]


def read(prefix,n,points):
    lines=prefix.with_suffix(".ednl").read_text().splitlines()
    assert len(lines)==3 and ":stage :done" in lines[2] and ":mode \"point42\"" in lines[2]
    assert f":owners {n}" in lines[2] and f":points {points}" in lines[2]
    expected=expected_ids(n,points)
    shapes={}
    scalar=re.findall(r"\[(\d+) (\d+) (\d+)\]",lines[0])
    assert ":shape :scalar" in lines[0] and len(scalar)==points
    values=[]
    for ((eid,ns,value),key) in zip(scalar,expected):
        assert int(eid)==key and int(value)==(key-1)%1024 and int(ns)>0
        values.append(int(ns))
    shapes["scalar"]=values
    rows=re.findall(r'\[(\d+) (\d+) (\d+) (\d+) (\d+) "([^"]+)" (nil|-?\d+) (\d+) (\d+)\]',lines[1])
    assert ":shape :entity" in lines[1] and len(rows)==points
    values=[]
    for ((eid,ns,p0,p31,rank,label,val,cluster,shuffle),key) in zip(rows,expected):
        i=key-1
        def fanout(x): return x//4*4+x%2
        assert int(eid)==key and int(ns)>0 and int(rank)==i
        assert int(p0)==i%1024 and int(p31)==(i+31*17)%1024
        assert label==f"s{i:015d}" and val==("nil" if key%17==0 else str(-key))
        assert int(cluster)==n+1+fanout(i)
        assert int(shuffle)==n+1+fanout(i*104729%n)
        values.append(int(ns))
    shapes["entity"]=values
    memory=validate_memory(prefix)
    return {shape:{"median_ns":median(values),"p95_ns":sorted(values)[(95*len(values)+99)//100-1],
                   "sum_ns":sum(values),"points":len(values)} for shape,values in shapes.items()},memory


def summarize(directory,quiet=False):
    observed={}
    for meta in sorted(directory.glob("*.run.json")):
        row=json.loads(meta.read_text())
        prefix=meta.with_name(meta.name.removesuffix(".run.json"))
        values,memory=read(prefix,row["n"],row["points"])
        observed[prefix.name]={"queries":values,"memory":memory}
    if not quiet: print(json.dumps(observed,indent=2))
    return observed


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--m41",type=Path)
    parser.add_argument("--m42",type=Path)
    parser.add_argument("--database",type=Path)
    parser.add_argument("--n",type=int,default=152000000)
    parser.add_argument("--points",type=int,default=256)
    parser.add_argument("--summarize",action="store_true")
    args=parser.parse_args()
    if args.summarize:
        summarize(args.output)
    else:
        args.output.mkdir(parents=True)
        for i,revs in enumerate((("m41","m42"),("m42","m41"))):
            for rev in revs:
                prefix=args.output/f"{rev}-{i}"
                print(prefix.name,flush=True)
                run(prefix,[getattr(args,rev)/"point42",args.database,args.n,args.points])
                values,_=read(prefix,args.n,args.points)
                prefix.with_suffix(".run.json").write_text(json.dumps({"n":args.n,"points":args.points,"revision":rev},indent=2)+"\n")
                print(json.dumps(values),flush=True)
