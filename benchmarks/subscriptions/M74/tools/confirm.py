#!/usr/bin/env python3
"""One separately reported reversed filtered nested pair."""
import argparse,json
from pathlib import Path
import score


def main():
    p=argparse.ArgumentParser()
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    binaries={'m72':a.baseline,'m74':a.candidate};runs=[]
    for e in ('m74','m72'):
        runs.append(score.m72.measure(binaries[e],a.output,e,'filtered',10000,1,1,'manual','timing',2))
    score.m72.check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite='nested-confirmation',
        binaries={k:score.common.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')

if __name__=='__main__':main()
