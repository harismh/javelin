#!/usr/bin/env python3
"""Unscored large burst crossing the bounded history window."""
import argparse
import json
from pathlib import Path
import score


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--baseline-source',required=True,type=Path);a=p.parse_args()
    score.m67.m64.verify_source(a.baseline_source,score.M70/'source-m70.sha256')
    a.output.mkdir(parents=True,exist_ok=True)
    r=score.measure(a.candidate,a.output,'m71','blocked',2048,128,0)
    (a.output/'summary.json').write_text(json.dumps(dict(suite='long-burst',binaries={'m70':score.m53.sha(a.baseline),'m71':score.m53.sha(a.candidate)},runs=[r]),indent=2)+'\n')


if __name__=='__main__':main()
