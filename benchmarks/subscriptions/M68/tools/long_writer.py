#!/usr/bin/env python3
"""Long writer-only sensitivity on the exact historical M66/M67 executables."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
M67=ROOT/'benchmarks/subscriptions/M67/evidence'
spec=importlib.util.spec_from_file_location('m67',ROOT/'benchmarks/subscriptions/M67/tools/score.py')
m67=importlib.util.module_from_spec(spec);spec.loader.exec_module(m67)
m53=m67.m53


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('m66',type=Path);p.add_argument('m67',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--rounds',type=int,default=3);p.add_argument('--steps',type=int,default=100)
    p.add_argument('--m66-source',type=Path);p.add_argument('--m67-source',type=Path);a=p.parse_args()
    assert a.steps>=20 and a.steps%10==0 and a.rounds>=2
    prior=json.loads((M67/'build.json').read_text());binaries={'m66':a.m66,'m67':a.m67}
    for e,b in binaries.items():
        if m53.sha(b)!=prior[e+'-build']['binary_sha256']:
            source=getattr(a,e+'_source');assert source is not None,e
            m67.m64.verify_source(source,M67/f'source-{e}.sha256')
            print('Reconstructed',e,'binary: verified frozen source, different executable hash',flush=True)
    a.output.mkdir(parents=True,exist_ok=True);runs=[]
    for r in range(a.rounds):
        for e in m67.m62.rotate(tuple(binaries),r):
            runs.append(m67.measure(binaries[e],a.output,e,'writer','aligned',(8192,0,a.steps),'timing',r))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    m67.check_matched(runs)
    result=dict(suite='long-writer',binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs)
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
