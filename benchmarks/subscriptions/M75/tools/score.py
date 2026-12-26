#!/usr/bin/env python3
import argparse
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
spec=importlib.util.spec_from_file_location('m73_score',ROOT/'benchmarks/subscriptions/M73/tools/score.py')
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
PHASES=('new-min','duplicate-value','group-move','retract','restore','dense')

def main():
    p=argparse.ArgumentParser()
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--kind',choices=('grouped','grouped-min','distinct','sum'),required=True);p.add_argument('--rounds',type=int,default=2)
    a=p.parse_args();cases=[(a.kind,n,1,1,'manual','timing') for n in (1024,8192)]
    common.run_matrix({'m74':a.baseline,'m75':a.candidate},a.output,a.kind,cases,a.rounds,PHASES,a.kind in ('grouped','grouped-min'))

if __name__=='__main__':main()
