#!/usr/bin/env python3
"""Matched native benchmark runner shared by the subscription maintenance studies."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
SPEC=importlib.util.spec_from_file_location('m72_score',ROOT/'benchmarks/subscriptions/M72/tools/score.py')
m72=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(m72)
m67=m72.m67
m53=m67.m53
PHASES=('visible','hidden','retract','restore-row','transfer-away','transfer-back','dense','revoke','restore-scope')


def validate(rows,kind,n,warmup,cycles,mode,protocol,phases,filtered):
    stage=lambda k:m53.stage(rows,k)
    done,=stage('done');startup,=stage('startup');bind,=stage('bind')
    steps=len(phases)*(warmup+cycles)
    assert (done['kind'],done['posts'],done['mode'],done['protocol'],done['warmup'],done['cycles'],done['steps'],done['filtered?'])==(kind,n,mode,protocol,warmup,cycles,steps,filtered)
    assert done['elapsed-ns']>0 and startup['startup-ns']>0 and startup['allocated-bytes']>0 and startup['fresh-ns']>0
    writes,polls,history,memory=[stage(k) for k in ('write','poll','history','memory')]
    assert len(writes)==len(polls)==steps
    source=done['initial-revision'];version=0 if filtered else source
    for i,(w,p) in enumerate(zip(writes,polls)):
        phase=phases[i%len(phases)]
        assert w['step']==p['step']==i and w['phase']==p['phase']==phase
        assert w['from']==p['source-from']==source and w['to']==p['source-to']==source+1
        assert p['from']==version and p['to']==(version+int(p['changed?']) if filtered else source+1)
        assert p['scored?']==(i>=warmup*len(phases))
        if filtered and not p['changed?']:assert p['same-result?']
        assert p['mode'] and p['write-ns']==w['write-ns'] and p['interaction-bytes']>0
        if mode=='manual':
            assert p['refresh-ns']>0 and p['refresh-bytes']>0 and p['service-ns']==p['refresh-ns']+p['write-ns']
        else:
            assert (p['delivery-ns']>0)==p['changed?']
            assert p['refresh-ns']==p['refresh-bytes']==0 and p['service-ns']==max(p['delivery-ns'],p['write-ns'])
        assert (p['fresh-ns']>0)==(mode=='manual' or p['changed?'])
        source=w['to'];version=p['to']
    assert source==done['final-revision']
    assert history[-1]['phase']=='closed' and history[-1]['bytes']==0 and not history[-1]['exact?']
    if protocol=='memory':assert {'loaded-gc','active-gc','final-gc','closed-gc','released-gc'}<={p['phase'] for p in memory}
    else:assert not memory
    return dict(done=done,startup=startup,bind=bind,writes=writes,polls=polls,history=history,memory=memory)


def measure(binary,output,engine,kind,n,warmup,cycles,mode,protocol,round_,phases=PHASES,filtered=True):
    prefix=output/f'{engine}-{kind}-{n}-{mode}-{protocol}-{round_}'
    cmd=[binary.resolve(),kind,mode,n,warmup,cycles,protocol]
    if protocol=='memory':
        m67.m62.sampler.run(prefix,cmd);sampled=m67.m62.sampler.validate_memory(prefix)
    else:sampled=None;m53.run_native(prefix,cmd,timeout=300)
    r=validate(m67.read_rows(prefix.with_suffix('.ednl')),kind,n,warmup,cycles,mode,protocol,phases,filtered)
    r.update(engine=engine,kind=kind,posts=n,warmup=warmup,cycles=cycles,mode=mode,protocol=protocol,round=round_,sampled=sampled)
    if kind in ('relation','count'):
        for p in r['polls']:
            assert p['changed?']==(p['phase']!='hidden' and (kind!='count' or p['phase'] not in ('visible','dense'))),p
    print(prefix.name,'verified',len(r['writes']),'writes',sum(p['changed?'] for p in r['polls']),'visible changes',flush=True)
    return r


def check_matched(runs):
    seen={}
    for r in runs:
        key=tuple(r[k] for k in ('kind','posts','warmup','cycles','mode','protocol'))
        token=([tuple(w[k] for k in ('step','phase','from','to','facts','net-facts','edits')) for w in r['writes']],
               [tuple(p[k] for k in ('step','phase','from','to','source-from','source-to','changed?','rows','scalar','scored?')) for p in r['polls']])
        assert seen.setdefault(key,token)==token,key


def run_matrix(binaries,output,suite,cases,rounds,phases=PHASES,filtered=True):
    output.mkdir(parents=True,exist_ok=True);runs=[]
    for round_ in range(rounds):
        for case in cases if round_%2==0 else reversed(cases):
            kind,n,warmup,cycles,mode,protocol=case
            for engine in m67.m62.rotate(tuple(binaries),round_+cases.index(case)):
                runs.append(measure(binaries[engine],output,engine,kind,n,warmup,cycles,mode,protocol,round_,phases,filtered))
            (output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    check_matched(runs)
    (output/'summary.json').write_text(json.dumps(dict(suite=suite,binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--baseline-source',required=True,type=Path)
    p.add_argument('--suite',choices=('timing','push','memory'),default='timing');p.add_argument('--rounds',type=int,default=2)
    a=p.parse_args();m67.m64.verify_source(a.baseline_source,ROOT/'benchmarks/subscriptions/M72/evidence/source-m72.sha256')
    cases={
        'timing':[(k,n,1,2,'manual','timing') for k in ('relation','count') for n in (1000,10000)],
        'push':[(k,1000,1,1,'push','timing') for k in ('relation','count')],
        'memory':[(k,10000,0,1,'manual','memory') for k in ('relation','count')],
    }[a.suite]
    run_matrix({'m72':a.baseline,'m73':a.candidate},a.output,a.suite,cases,a.rounds)


if __name__=='__main__':main()
