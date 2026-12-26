#!/usr/bin/env python3
import argparse
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
spec=importlib.util.spec_from_file_location('m73_score',ROOT/'benchmarks/subscriptions/M73/tools/score.py')
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
PHASES=('add-arm','remove-arm','empty-arm','restore-arm')
ORDINARY=('new-min','duplicate-value','group-move','retract','restore','dense')
def main():
    p=argparse.ArgumentParser()
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--kind',choices=('star-count','star-projected','sum'),required=True);p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--memory',action='store_true');a=p.parse_args()
    sizes=(1024,8192) if a.kind=='sum' else (80,300)
    if a.memory:sizes=(sizes[-1],)
    cases=[(a.kind,n,0 if a.memory else 1,1,'manual','memory' if a.memory else 'timing') for n in sizes]
    common.run_matrix({'m75':a.baseline,'m76':a.candidate},a.output,a.kind,cases,a.rounds,ORDINARY if a.kind=='sum' else PHASES,False)
if __name__=='__main__':main()
