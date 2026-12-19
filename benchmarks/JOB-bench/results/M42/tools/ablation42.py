#!/usr/bin/env python3
"""Four exploratory same-file wide-range diagnostic modes."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M40/tools"))
from query42 import expected_answer,record,verify
from sample import run,validate_memory

SHAPE="wide-prefix-join"


def check(prefix,n,mode):
    lines=prefix.with_suffix(".ednl").read_text().splitlines()
    assert len(lines)==3 and f':query "{SHAPE}"' in lines[0] and ':method :packed-reference-join' in lines[0]
    assert f":result {expected_answer(n,SHAPE)}" in lines[0]
    assert f':variant "{mode}"' in lines[1] and ':stage :ablation' in lines[1]
    assert ':mode "ablation42"' in lines[2] and ':stage :done' in lines[2]
    block=int(re.search(r":block-rows (\d+)",lines[0])[1])
    assert block==1048576 if mode=="small-hints" else block>1048576
    hints=re.search(r":hints (\d+)",lines[1])
    hint_bytes=re.search(r":hint-bytes (\d+)",lines[1])
    if mode=="wide-no-hints":
        assert hints is None and hint_bytes is None
    else:
        assert hints and hint_bytes and int(hints[1])>0
    return block,int(hints[1]) if hints else 0,int(hint_bytes[1]) if hint_bytes else 0


def summarize(directory,quiet=False):
    rows=[]
    for p in sorted(directory.glob("*.run.json")):
        meta=json.loads(p.read_text())
        prefix=p.with_name(p.name.removesuffix(".run.json"))
        if meta["mode"]=="query":
            lines=verify(prefix,meta)
            block=int(re.search(r":block-rows (\d+)",lines[0])[1])
            hints=hint_bytes=0
        else:
            block,hints,hint_bytes=check(prefix,meta["owners"],meta["variant"])
            lines=prefix.with_suffix(".ednl").read_text().splitlines()
        mem=validate_memory(prefix)
        rows.append({"variant":meta.get("variant","m41-ordinary"),
                     "seconds":int(re.search(r":elapsed-ns (\d+)",lines[0])[1])/1e9,
                     "block_rows":block,"hints":hints,"hint_bytes":hint_bytes,
                     "last_disk_read_bytes":mem["last_sample_disk_read_bytes"],
                     "peak_physical_footprint_bytes":mem["peak_physical_footprint_bytes"]})
    assert len(rows)==4
    if not quiet: print(json.dumps(rows,indent=2))
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    for opt in ("m41","m42","database","input"):
        parser.add_argument("--"+opt,type=Path)
    parser.add_argument("--n",type=int,default=152000000)
    parser.add_argument("--summarize",action="store_true")
    args=parser.parse_args()
    if args.summarize: summarize(args.output)
    else:
        args.output.mkdir(parents=True)
        record(args.output,args.m41,args.database,args.input,args.n,SHAPE,"m41","query","m41-ordinary")
        for mode in ("ordinary","small-hints","wide-no-hints"):
            prefix=args.output/("m42-"+mode)
            print(prefix.name,flush=True)
            run(prefix,[args.m42/"ablation42",mode,args.database,args.n,expected_answer(args.n,SHAPE)])
            check(prefix,args.n,mode)
            prefix.with_suffix(".run.json").write_text(json.dumps(
                {"mode":"ablation","variant":mode,"owners":args.n,"shape":SHAPE},indent=2)+"\n")
        summarize(args.output)
