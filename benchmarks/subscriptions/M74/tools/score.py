#!/usr/bin/env python3
"""Incoming-reference and nested projection matched studies."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
spec=importlib.util.spec_from_file_location('m73_score',ROOT/'benchmarks/subscriptions/M73/tools/score.py')
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
m72=common.m72
PHASES=('duplicate-move','singleton-away','singleton-back','retract-order','restore-order','retract-root','restore-root','dense')


def nested_matrix(binaries,output,rounds):
    output.mkdir(parents=True,exist_ok=True);runs=[]
    cases=('plain','filtered')
    for round_ in range(rounds):
        for shape in cases if round_%2==0 else reversed(cases):
            for engine in common.m67.m62.rotate(tuple(binaries),round_+cases.index(shape)):
                runs.append(m72.measure(binaries[engine],output,engine,shape,10000,1,1,'manual','timing',round_))
            (output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    m72.check_matched(runs)
    (output/'summary.json').write_text(json.dumps(dict(suite='nested',binaries={k:common.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--suite',choices=('join','nested'),default='join');p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--kind',choices=('join','authorized-join'));a=p.parse_args()
    binaries={'m72' if a.suite=='nested' else 'm73':a.baseline,'m74':a.candidate}
    if a.suite=='nested':nested_matrix(binaries,a.output,a.rounds);return
    kind=a.kind or 'join';cases=[(kind,n,1,1,'manual','timing') for n in (1000,8192)]
    common.run_matrix(binaries,a.output,kind,cases,a.rounds,PHASES,kind=='authorized-join')


if __name__=='__main__':main()
