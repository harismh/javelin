#!/usr/bin/env python3
"""Aggregate checked, separately instrumented JOB operator clocks."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import median


def token(line, name):
    match = re.search(rf":{re.escape(name)} (\"[^\"]+\"|[^, }}]+)",line)
    assert match,(name,line)
    return match[1].strip('"').removeprefix(":")


def profile(path):
    totals = defaultdict(dict)
    operators = defaultdict(dict)
    done = False
    for line in path.read_text().splitlines():
        if not line.startswith("{:"):
            continue
        stage = token(line,"stage")
        if stage == "done":
            assert token(line,"queries")=="113" and token(line,"repeats")=="3"
            done = True
            continue
        query = token(line,"query")
        trial = int(token(line,"trial"))
        elapsed = int(token(line,"elapsed-ns"))
        if stage == "profile":
            assert trial not in totals[query]
            totals[query][trial] = elapsed
        elif stage == "operator":
            op, attr, encoded = (token(line,k) for k in ("operation","attribute","encoded?"))
            key = (query,op,attr,encoded)
            assert trial not in operators[key]
            operators[key][trial] = {"ns":elapsed,"calls":int(token(line,"calls")),"mask_rows":int(token(line,"mask-rows"))}
        else:
            raise AssertionError(line)
    assert done and len(totals)==113 and all(set(x)=={0,1,2} for x in totals.values())
    assert all(set(v)=={0,1,2} for v in operators.values())
    return {"per_query_median_ns":{q:median(x.values()) for q,x in totals.items()},
            "operators":[{"query":q,"operation":op,"attribute":attr,"encoded":enc=="true",
                          **{k:median(row[k] for row in data.values()) for k in ("ns","calls","mask_rows")}}
                         for (q,op,attr,enc),data in sorted(operators.items())]}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    arms={a:profile(args.profiles/f"{a}-profile.ednl") for a in ("raw","encoded")}
    totals=defaultdict(lambda:{"raw":0,"encoded":0})
    per_query=defaultdict(lambda:{"raw":0,"encoded":0})
    for arm,data in arms.items():
        for row in data["operators"]:
            totals[(row["operation"],row["attribute"])][arm]+=row["ns"]
            if row["operation"] in ("numeric","minimum-number"):
                per_query[row["query"]][arm]+=row["ns"]
    differences=[{"operation":op,"attribute":attr,"raw_ns":v["raw"],"encoded_ns":v["encoded"],
                  "delta_ns":v["encoded"]-v["raw"]} for (op,attr),v in totals.items()]
    differences.sort(key=lambda d:d["delta_ns"],reverse=True)
    result={"arms":arms,"operator_deltas":differences,"numeric_cost_by_query":dict(per_query)}
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    for row in differences[:15]:print(row)
