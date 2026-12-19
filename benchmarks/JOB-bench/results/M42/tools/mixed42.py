#!/usr/bin/env python3
"""Matched transactional write/overlap controls on isolated APFS clones."""
import argparse
import ctypes
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M41/tools"))
from scale import verify as verify_m41
from oracle import answers,payload_prefix_count
from sample import run,validate_memory


def clone(source,target):
    lib=ctypes.CDLL(None,use_errno=True)
    lib.clonefile.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint32]
    if lib.clonefile(str(source).encode(),str(target).encode(),0):
        code=ctypes.get_errno()
        raise OSError(code,"APFS clonefile failed, leaving primary fixture untouched")


def capture(out,revision,build,database,n,mode):
    value=(str(answers(n)["cluster-selective-count"]) if mode=="mixed" else
           str(answers(n)["cluster-broad-count"]-1) if mode=="concurrent" else str(payload_prefix_count(n//8)))
    prefix=out/f"{revision}-{mode}"
    command=[build/"concurrent41",database,n,value] if mode=="concurrent41" else [
        build/"scale41",mode,database,"_",n,value,"nil"]
    print(prefix.name,flush=True)
    memory=run(prefix,command)
    lines=verify_m41(prefix,mode,n,value,"m41")
    meta={"revision":revision,"mode":mode,"owners":n,"value":value}
    prefix.with_suffix(".run.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(lines[0],flush=True)
    return lines,memory


def summarize(directory,quiet=False):
    rows=[]
    for path in sorted(directory.glob("*.run.json")):
        meta=json.loads(path.read_text())
        prefix=path.with_name(path.name.removesuffix(".run.json"))
        lines=verify_m41(prefix,meta["mode"],meta["owners"],meta["value"],"m41")
        memory=validate_memory(prefix)
        rows.append({"meta":meta,"native":lines,"memory":memory})
    for rev in ("m41","m42"):
        assert any(row["meta"]["revision"]==rev and row["meta"]["mode"] in ("concurrent","concurrent41")
                   and ":commit-during-read? true" in row["native"][0] for row in rows), rev
    if not quiet: print(json.dumps(rows,indent=2))
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    for opt in ("m41","m42","database","scratch"):
        parser.add_argument("--"+opt,type=Path)
    parser.add_argument("--n",type=int,default=152000000)
    parser.add_argument("--summarize",action="store_true")
    args=parser.parse_args()
    if args.summarize:
        summarize(args.output)
    else:
        args.output.mkdir(parents=True)
        args.scratch.mkdir(parents=True)
        sizes={}
        for rev in ("m41","m42"):
            db=args.scratch/rev
            db.mkdir()
            clone(args.database/"data.mdb",db/"data.mdb")
            before=(db/"data.mdb").stat()
            capture(args.output,rev,getattr(args,rev),db,args.n,"mixed")
            result,_=capture(args.output,rev,getattr(args,rev),db,args.n,"concurrent")
            if ":commit-during-read? false" in result[0]:
                capture(args.output,rev,getattr(args,rev),db,args.n,"concurrent41")
            after=(db/"data.mdb").stat()
            sizes[rev]={"file_bytes_before":before.st_size,"file_bytes_after":after.st_size}
        (args.output/"storage.json").write_text(json.dumps(sizes,indent=2)+"\n")
        summarize(args.output)
