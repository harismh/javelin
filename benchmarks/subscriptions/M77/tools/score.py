#!/usr/bin/env python3
import argparse
import importlib.util
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
spec=importlib.util.spec_from_file_location('m73_score',ROOT/'benchmarks/subscriptions/M73/tools/score.py')
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)


def measure(binary,out,engine,shape,n,steps,round_):
    prefix=out/f'{engine}-{shape}-{n}-{round_}'
    common.m53.run_native(prefix,[binary.resolve(),shape,n,steps],timeout=300)
    rows=common.m67.read_rows(prefix.with_suffix('.ednl'));stage=lambda k:common.m53.stage(rows,k)
    done,=stage('done');noise,=stage('noise');writes=stage('write');barriers=stage('barrier');history,=stage('history')
    assert (done['shape'],done['readers'],done['steps'])==(shape,n,steps)
    phases=['noise']*steps+['visible']+(['policy'] if shape=='filtered' else [])
    assert [w['phase'] for w in writes]==phases
    assert len(barriers)==len(phases)-steps
    revision=done['initial-revision']
    for i,w in enumerate(writes):
        assert w['step']==i and w['from']==revision and w['to']==revision+1 and w['facts']==2
        revision+=1
    assert revision==done['final-revision']
    assert noise['readers']==n and noise['writes']==steps and 0<=noise['advanced-readers']<=n and noise['revision']==done['initial-revision']+steps
    for b in barriers:
        assert b['callbacks']==n and 0<b['first-ns']<=b['last-ns']
    assert history['bytes']==0
    print(prefix.name,'verified',len(writes),'writes,',sum(b['callbacks'] for b in barriers),'exact callbacks, advanced readers',noise['advanced-readers'],flush=True)
    return dict(engine=engine,shape=shape,readers=n,steps=steps,round=round_,done=done,noise=noise,writes=writes,barriers=barriers,history=history)


def main():
    p=argparse.ArgumentParser()
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--rounds',type=int,default=2);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    binaries={'m76':a.baseline,'m77':a.candidate};runs=[];cases=(('plain',32),('plain',128),('filtered',32))
    for r in range(a.rounds):
        for shape,n in cases if r%2==0 else reversed(cases):
            for e in common.m67.m62.rotate(tuple(binaries),r+cases.index((shape,n))):
                runs.append(measure(binaries[e],a.output,e,shape,n,40,r))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    (a.output/'summary.json').write_text(json.dumps(dict(suite='wakeup',binaries={k:common.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')
if __name__=='__main__':main()
