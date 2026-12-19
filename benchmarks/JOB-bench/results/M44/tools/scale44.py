#!/usr/bin/env python3
"""Pair ordinary public queries over raw and compressed copies of one input."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M43/tools"))
from adaptive43 import STANDARD,HELD_OUT,run_one,summarize


def fingerprint(database,previous_sha=None):
    path=database/"data.mdb"
    st=path.stat()
    sha=previous_sha
    if sha is None:
        with path.open("rb") as stream:
            sha=hashlib.file_digest(stream,"sha256").hexdigest()
    return {"bytes":st.st_size,"allocated_bytes":st.st_blocks*512,"sha256":sha}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--n",type=int,default=152000000)
    parser.add_argument("--arm",nargs=3,action="append",required=True,metavar=("ENGINE","BUILD","DATABASE"))
    parser.add_argument("--shapes",nargs="+",choices=STANDARD+HELD_OUT,required=True)
    parser.add_argument("--rounds",type=int,default=1)
    parser.add_argument("--prime",action="store_true")
    parser.add_argument("--label",default="score")
    parser.add_argument("--reverse",action="store_true")
    parser.add_argument("--known-sha",nargs=2,action="append",default=[],metavar=("ENGINE","VERIFIED_SHA256"),
                        help="Use a previously verified read-only store fingerprint; always rehash after scoring")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    args.builds={engine:Path(build) for engine,build,_ in args.arm}
    databases={engine:Path(database) for engine,_,database in args.arm}
    arms=list(databases)
    known=dict(args.known_sha)
    assert known.keys()<=databases.keys() and all(len(value)==64 for value in known.values())
    storage={engine:fingerprint(database,known.get(engine)) for engine,database in databases.items()}
    (args.output/"storage.json").write_text(json.dumps(storage,indent=2)+"\n")
    args.mode="plain"
    for i,shape in enumerate(args.shapes):
        initial=arms[::-1] if (i%2==1)!=args.reverse else arms
        if args.prime:
            for engine in initial:
                args.database=databases[engine]
                run_one(args,shape,engine,f"{shape}-{engine}-prime-0")
        for trial in range(args.rounds):
            for engine in (initial if trial%2==0 else initial[::-1]):
                args.database=databases[engine]
                run_one(args,shape,engine,f"{shape}-{engine}-{args.label}-{trial}")
        summarize(args.output)
    after={engine:fingerprint(database) for engine,database in databases.items()}
    assert after==storage
    (args.output/"storage.json").write_text(json.dumps({"before":storage,"after":after,
        "before_sha_from_prior_immutable_verification":sorted(known)},indent=2)+"\n")
