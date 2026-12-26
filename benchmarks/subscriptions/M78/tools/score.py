#!/usr/bin/env python3
import argparse
import importlib.util
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
spec=importlib.util.spec_from_file_location('m73_score',ROOT/'benchmarks/subscriptions/M73/tools/score.py')
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)


def measure(binary,out,engine,kind,n,round_):
    prefix=out/f'{engine}-{kind}-{round_}';store=out/(prefix.name+'-store')
    cmd=[binary.resolve(),kind,'manual',n,1,1,'timing',store.resolve()]
    common.m53.run_native(prefix,cmd,timeout=300)
    r=common.validate(common.m67.read_rows(prefix.with_suffix('.ednl')),kind,n,1,1,'manual','timing',common.PHASES,kind.endswith('filtered'))
    r.update(engine=engine,kind=kind,posts=n,warmup=1,cycles=1,mode='manual',protocol='timing',round=round_,sampled=None,
             disk_bytes=sum(p.stat().st_size for p in store.rglob('*') if p.is_file()))
    print(prefix.name,'verified',len(r['writes']),'writes and old snapshot',flush=True)
    return r


def main():
    p=argparse.ArgumentParser()
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--rounds',type=int,default=2);p.add_argument('--size',type=int,default=1024);a=p.parse_args()
    binaries={'m77':a.baseline,'m78':a.candidate};cases=('memory-plain','disk-plain','memory-filtered','disk-filtered')
    a.output.mkdir(parents=True,exist_ok=True);runs=[]
    for r in range(a.rounds):
        for kind in cases if r%2==0 else reversed(cases):
            engines=('m78',) if kind.endswith('filtered') else common.m67.m62.rotate(tuple(binaries),r+cases.index(kind))
            for e in engines:runs.append(measure(binaries[e],a.output,e,kind,a.size,r))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    common.check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite='paged',binaries={k:common.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')
if __name__=='__main__':main()
