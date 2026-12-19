#!/usr/bin/env python3
"""Plain public query clocks and isolated I/O diagnostics for M42."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "M41/tools"))
from oracle import answers, edn, fanout
from scale import verify as verify_m41
from sample import run, validate_memory

N = 152000000


def expected_answer(n,shape):
    if shape == "wide-prefix-join":
        limit=n//8
        complete=limit//4*4
        excluded={(-17*i)%1024 for i in range(32)}
        allowed={i for i in range(1024) if i not in excluded and fanout(i) not in excluded}
        return (complete//1024*len(allowed)+sum(i<complete%1024 for i in allowed)
                +sum(fanout(i)<limit and i%1024 in allowed for i in range(complete,min(n,complete+4))))
    return answers(n)[shape]


def verify(prefix, meta):
    n, shape, mode = meta["owners"], meta["shape"], meta["mode"]
    expected = edn(expected_answer(n,shape))
    lines = prefix.with_suffix(".ednl").read_text().splitlines()
    assert lines and all(not x.startswith("#error") for x in lines)
    assert re.search(r":result " + re.escape(expected) + r"(?=[, }])", lines[0]), lines[0]
    assert f':query "{shape}"' in lines[0]
    if mode == "readahead":
        assert len(lines) == 3
        assert ':stage :flags' in lines[1] and ':requested-nordahead? true' in lines[1]
        raw={name:int(value) for name,value in re.findall(r":(requested|passed|native) (\d+)",lines[1])}
        assert raw["native"]==raw["passed"]
        assert raw["requested"] ^ raw["passed"] == (0 if meta["revision"]=="nordahead" else 8388608)
        assert f":effective-nordahead? {str(meta['revision']=='nordahead').lower()}" in lines[1]
        assert f':mode "{meta["revision"]}"' in lines[2]
        assert ":stage :done" in lines[2] and f":owners {n}" in lines[2]
        assert ":method :windowed-weighted-tree" in lines[0]
    elif mode=="access-trace":
        assert len(lines)==4 and ":stage :pruning" in lines[1] and ":stage :scan-access" in lines[2]
        assert ':mode "access-trace42"' in lines[3] and ":stage :done" in lines[3]
        if "-count" in shape or shape in ("shuffle-broad-min","out-of-core-join","wide-prefix-join"):
            assert ":method :packed-reference-join" in lines[0] and ":operation :columns-join" in lines[0]
            fields={k:int(v) for k,v in re.findall(r":([\w-]+) (\d+)",lines[0])}
            assert fields["source-rows-visited"]+fields["source-rows-pruned"]==n
            assert fields["target-selected"]>0
    elif shape=="wide-prefix-join":
        assert ":method :packed-reference-join" in lines[0]
        assert ':mode "wide42"' in lines[-1] and ":stage :done" in lines[-1]
    else:
        # M41 and M42 both retain the existing compiled method contract;
        # the adaptive scan accesses may add detailed execution events.
        result_mode = "trace41" if mode == "trace" else "query"
        verify_m41(prefix,result_mode,n,shape,"m41")
    return lines


def record(output, build, database, input_dir, n, shape, revision, mode, name, store_revision=15):
    prefix = output/name
    print(name, flush=True)
    answer = expected_answer(n,shape)
    if mode == "readahead":
        command = [build/"readahead42",revision,database,n,shape,edn(answer)]
    elif mode == "trace":
        command = [build/"trace41",database,n,shape,edn(answer)]
    elif mode == "access-trace":
        command = [build/"access-trace42",database,n,shape,edn(answer)]
    elif shape=="wide-prefix-join":
        command = [build/"wide42",database,n,edn(answer)]
    else:
        command = [build/"scale41","query",database,input_dir,n,shape,edn(answer)]
    memory = run(prefix,command)
    meta = {"mode":mode,"revision":revision,"owners":n,"shape":shape,"expected":answer,
            "store_revision":11 if mode=="readahead" else store_revision}
    lines = verify(prefix,meta)
    prefix.with_suffix(".run.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(lines[0][:500],flush=True)
    print(f"{memory['last_sample_disk_read_bytes']} disk-read bytes and "
          f"{memory['peak_physical_footprint_bytes']/2**20:.1f} MiB physical footprint",flush=True)


def summarize(output, quiet=False):
    rows = defaultdict(list)
    for p in sorted(output.rglob("*.run.json")):
        meta = json.loads(p.read_text())
        prefix = p.with_name(p.name.removesuffix(".run.json"))
        lines = verify(prefix,meta)
        mem = validate_memory(prefix)
        t = int(re.search(r":elapsed-ns (\d+)",lines[0])[1])/1e9
        rows[(meta["mode"],meta["shape"],meta["revision"])].append({
            "label":str(prefix.relative_to(output)),"query_seconds":t,
            "peak_physical_footprint_bytes":mem["peak_physical_footprint_bytes"],
            "peak_resident_bytes":mem["peak_resident_bytes"],
            "last_sample_pageins":mem["last_sample_pageins"],
            "last_sample_disk_read_bytes":mem["last_sample_disk_read_bytes"],
            "sample_count":mem["samples"],
        })
    summary = [
        {"mode":kind,"shape":shape,"revision":rev,
         "median_seconds":median(row["query_seconds"] for row in items),"observations":items}
        for (kind,shape,rev),items in sorted(rows.items())
    ]
    if not quiet:
        print(json.dumps(summary,indent=2))
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("readahead","query","query-one","trace","access-trace","summarize"))
    parser.add_argument("output",type=Path)
    for name in ("m41","m42","database","input"):
        parser.add_argument("--"+name,type=Path)
    parser.add_argument("--n",type=int,default=N)
    parser.add_argument("--shapes",nargs="+")
    parser.add_argument("--revision",choices=("m41","m42"),default="m42")
    parser.add_argument("--rounds",type=int,choices=(1,2),default=1)
    parser.add_argument("--reverse",action="store_true")
    parser.add_argument("--pilot",action="store_true")
    parser.add_argument("--store-revision",type=int,default=15)
    args=parser.parse_args()
    if args.action=="summarize":
        summarize(args.output)
    else:
        args.output.mkdir(parents=True,exist_ok=True)
        for shape in args.shapes:
            if args.action == "readahead":
                order=(("default","nordahead"),("nordahead","default")) if args.reverse else (("nordahead","default"),("default","nordahead"))
                for i,revs in enumerate(order[:args.rounds]):
                    for rev in revs:
                        record(args.output,args.m41,args.database,args.input,args.n,shape,rev,"readahead",f"{shape}-{rev}-{i}")
            elif args.action=="query":
                order=(("m42","m41"),("m41","m42")) if args.reverse else (("m41","m42"),("m42","m41"))
                for i,revs in enumerate(order[:args.rounds]):
                    for rev in revs:
                        record(args.output,getattr(args,rev),args.database,args.input,args.n,shape,rev,"query",f"{shape}-{rev}-{i}",args.store_revision)
            else:
                mode = args.action if args.action in ("trace","access-trace") else "query"
                revision = "m42-pilot" if args.pilot else args.revision
                record(args.output,getattr(args,args.revision),args.database,args.input,args.n,shape,revision,mode,f"{shape}-{revision}-{args.action}",args.store_revision)
