#!/usr/bin/env python3
"""Summarize intrusive phase traces separately from ordinary query timings."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
import re
from statistics import median

QUERIES = ("25a","31c","10a","10c","12a","16a")
ARMS = ("legacy","segmented")
PHASES = ("presence","numeric","text","gather","scatter","string-min")


def summarize(raw, output):
    data = defaultdict(list)
    plans = set()
    lines = raw.read_text().splitlines()
    assert lines[-1] == "{:kind :done, :queries 6, :rounds 3}"
    for line in lines[:-1]:
        if line.startswith("{:kind :plan, "):
            arm, query = re.search(r':arm :([a-z]+), :query "([^"]+)"',line).groups()
            assert (arm,query) not in plans
            plans.add((arm,query))
        elif line.startswith("{:kind :phases, "):
            arm, query, ns = re.search(r':arm :([a-z]+), :query "([^"]+)", :elapsed-ns (\d+)',line).groups()
            phases = {k:(int(n),int(t)/1e6) for k,n,t in re.findall(r':([a-z-]+) \[(\d+) (\d+)\]',line)}
            assert phases and int(ns)>0
            data[arm,query].append((int(ns)/1e6,phases))
        else:
            raise ValueError(f"Unexpected trace {line[:100]}")
    assert set(data)==plans=={(arm,q) for arm in ARMS for q in QUERIES}
    assert all(len(v)==3 for v in data.values())
    with output.open("w",newline="") as stream:
        writer=csv.writer(stream,lineterminator="\n")
        writer.writerow(("query","arm","median_total_ms",*(f"{p}_{field}" for p in PHASES for field in ("calls","ms"))))
        for q in QUERIES:
            for arm in ARMS:
                traces=data[arm,q]
                writer.writerow((q,arm,f"{median(x[0] for x in traces):.6f}",
                    *(f"{median(x[1].get(p,(0,0))[i] for x in traces):.6f}" for p in PHASES for i in (0,1))))
    print("Verified 36 phase traces and 12 plans.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    summarize(args.raw,args.output)
