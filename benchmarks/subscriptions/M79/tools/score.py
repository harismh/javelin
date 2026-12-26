#!/usr/bin/env python3
import argparse
import importlib.util
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
spec=importlib.util.spec_from_file_location('m73_score',ROOT/'benchmarks/subscriptions/M73/tools/score.py')
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)


def measure(binary,out,engine,shape,n,readers,steps,protocol,round_):
    prefix=out/f'{engine}-{shape}-{readers}-{round_}'
    cmd=[binary.resolve(),shape,n,readers,steps,protocol]
    if protocol=='memory':
        common.m67.m62.sampler.run(prefix,cmd);sampled=common.m67.m62.sampler.validate_memory(prefix)
    else:sampled=None;common.m53.run_native(prefix,cmd,timeout=300)
    rows=common.m67.read_rows(prefix.with_suffix('.ednl'));stage=lambda k:common.m53.stage(rows,k)
    done,=stage('done');startup,=stage('startup');writes=stage('write');history=stage('history');refresh=stage('refresh');cache=stage('cache');memory=stage('memory')
    assert (done['shape'],done['posts'],done['readers'],done['steps'],done['protocol'])==(shape,n,readers,steps,protocol)
    assert len(writes)==steps and len(history)==steps+1 and len(refresh)==readers
    rev=done['initial-revision']
    for i,w in enumerate(writes):
        assert w['step']==i and w['from']==rev and w['to']==rev+1 and w['facts']==2*min(n,512)
        rev+=1
    assert rev==done['final-revision'] and history[-1]['bytes']==0
    for i,r in enumerate(refresh):assert r['reader']==i and r['from']==done['initial-revision'] and r['to']==rev
    assert [c['phase'] for c in cache]==['active','final','closed'] and cache[-1]['entries']==cache[-1]['readers']==cache[-1]['policy-entries']==cache[-1]['policy-handles']==0
    if engine=='m79':
        assert all(h['bytes']==0 for h in history)
        assert all((c['logical-weight'] or 0)<=1048576 and (c['policy-weight'] or 0)<=1048576 for c in cache)
        assert history[-1]['summary-readers']==0
        if readers==0:
            assert all(h['summary-readers']==0 and h['ids']==0 and not h['covered?'] for h in history[:-1])
        else:
            assert history[0]['summary-readers']>0
    print(prefix.name,'verified',len(writes),'writes',len(refresh),'lagged reports, max history',max(h['bytes'] for h in history),'cache entries',cache[0]['entries'],flush=True)
    return dict(engine=engine,shape=shape,posts=n,readers=readers,steps=steps,protocol=protocol,round=round_,done=done,startup=startup,writes=writes,history=history,refresh=refresh,cache=cache,memory=memory,sampled=sampled)


def main():
    p=argparse.ArgumentParser()
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--rounds',type=int,default=2);p.add_argument('--memory',action='store_true');a=p.parse_args()
    binaries={'m78':a.baseline,'m79':a.candidate};cases=(('plain',32),('filtered',32)) if a.memory else (('plain',0),('plain',1),('plain',32))
    a.output.mkdir(parents=True,exist_ok=True);runs=[]
    for r in range(a.rounds):
        for shape,n in cases if r%2==0 else reversed(cases):
            for e in common.m67.m62.rotate(tuple(binaries),r+cases.index((shape,n))):
                runs.append(measure(binaries[e],a.output,e,shape,8192,n,16,'memory' if a.memory else 'timing',r))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    (a.output/'summary.json').write_text(json.dumps(dict(suite='memory' if a.memory else 'resources',binaries={k:common.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')
if __name__=='__main__':main()
