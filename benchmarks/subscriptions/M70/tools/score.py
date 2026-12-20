#!/usr/bin/env python3
"""Paired live-policy scalar pull clocks, private versions and identity reuse."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
M69=ROOT/'benchmarks/subscriptions/M69/evidence'
spec=importlib.util.spec_from_file_location('m67_score',ROOT/'benchmarks/subscriptions/M67/tools/score.py')
m67=importlib.util.module_from_spec(spec);spec.loader.exec_module(m67)
m53=m67.m53
CASES={'timing':[(100,1,3),(1000,1,3),(10000,1,2)],'push':[(1000,1,2)],'memory':[(1000,0,8),(10000,0,8)]}
PHASES=('visible-leaf','hidden-leaf','transfer-away','transfer-back','move-away','move-back','revoke','restore','dense')


def validate(rows,n,warmup,cycles,mode,protocol):
    done,=m53.stage(rows,'done');steps=cycles if protocol=='memory' else 9*(warmup+cycles)
    assert (done['posts'],done['warmup'],done['cycles'],done['mode'],done['protocol'],done['steps'])==(n,warmup,cycles,mode,protocol,steps)
    startup,=m53.stage(rows,'startup');assert startup['children']==n and startup['setup-ns']>0 and startup['setup-bytes']>0
    writes,polls,history,memory,retained=[m53.stage(rows,k) for k in ('write','poll','history','memory','retained')]
    assert len(writes)==len(polls)==steps
    before=done['initial-revision'];version=0
    for i,(w,p) in enumerate(zip(writes,polls)):
        phase='retain-leaf' if protocol=='memory' else PHASES[i%9];changed=phase!='hidden-leaf'
        assert w['step']==p['step']==i and w['phase']==p['phase']==phase
        assert w['from']==p['source-from']==before and w['to']==p['source-to']==before+1
        assert p['from']==version and p['to']==version+int(changed) and p['changed?']==changed
        assert p['scored?']==(protocol=='memory' or i>=warmup*9)
        assert p['children']==(0 if phase=='revoke' else n-int(phase in ('move-away','transfer-away')))
        assert 0<=p['shared-children']<=p['equal-children']<=p['children']
        assert 0<=p['shared-details']<=p['equal-details']<=p['children']
        if not changed:assert p['same-result?'] and p['equal-children']==p['shared-children']==n
        if phase in ('visible-leaf','retain-leaf','move-away','move-back','transfer-away','transfer-back'):assert p['equal-children']==n-1,p
        assert p['mode'] and p['write-ns']==w['write-ns'] and p['interaction-bytes']>0
        if mode=='manual':assert p['refresh-ns']>0 and p['refresh-bytes']>0 and p['delivery-ns']==0 and p['service-ns']==p['refresh-ns']+p['write-ns']
        else:
            assert p['refresh-ns']==p['refresh-bytes']==0 and p['service-ns']==max(p['delivery-ns'],p['write-ns'])
            assert (p['delivery-ns']>0)==changed
        if mode=='manual' or changed:assert p['fresh-ns']>0 and p['fresh-bytes']>0
        else:assert p['fresh-ns']==p['fresh-bytes']==0
        before=w['to'];version=p['to']
    assert before==done['final-revision']
    assert history[-1]['phase']=='closed' and history[-1]['bytes']==0 and not history[-1]['exact?']
    if protocol=='memory':
        assert retained==[dict(stage='retained',answers=cycles)]
        points={p['phase'] for p in memory};assert {'loaded-gc','active-gc','retained-gc','active-only-gc','closed-gc','released-gc'}<=points
        assert [p['allocated-total'] for p in memory]==sorted(p['allocated-total'] for p in memory)
    else:assert not memory and not retained
    return dict(done=done,startup=startup,writes=writes,polls=polls,history=history,memory=memory,retained=retained)


def measure(binary,output,engine,n,warmup,cycles,mode,protocol,round_):
    prefix=output/f'{engine}-{n}-{mode}-{protocol}-{round_}'
    cmd=[binary.resolve(),mode,n,warmup,cycles,protocol]
    if protocol=='memory':m67.m62.sampler.run(prefix,cmd);sampled=m67.m62.sampler.validate_memory(prefix)
    else:sampled=None;m53.run_native(prefix,cmd,timeout=300)
    r=validate(m67.read_rows(prefix.with_suffix('.ednl')),n,warmup,cycles,mode,protocol)
    r.update(engine=engine,posts=n,warmup=warmup,cycles=cycles,mode=mode,protocol=protocol,round=round_,sampled=sampled)
    print(prefix.name,'verified',len(r['writes']),'writes',sum(p['changed?'] for p in r['polls']),'visible reports',flush=True)
    return r


def check_matched(runs):
    seen={}
    for r in runs:
        key=(r['posts'],r['warmup'],r['cycles'],r['mode'],r['protocol'])
        token=([tuple(w[k] for k in ('step','phase','from','to','facts','net-facts','edits')) for w in r['writes']],
               [tuple(p[k] for k in ('step','phase','from','to','source-from','source-to','changed?','children','equal-children','equal-details','scored?')) for p in r['polls']])
        assert seen.setdefault(key,token)==token,key


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--baseline-source',required=True,type=Path);p.add_argument('--suite',choices=tuple(CASES),default='timing');p.add_argument('--rounds',type=int,default=3);p.add_argument('--sizes',type=int,nargs='+',default=(100,1000,10000));p.add_argument('--large-rounds',type=int)
    a=p.parse_args();assert a.rounds>0 and (a.large_rounds is None or 1<=a.large_rounds<=a.rounds)
    m67.m64.verify_source(a.baseline_source,M69/'source-m69.sha256')
    binaries={'m69':a.baseline,'m70':a.candidate};a.output.mkdir(parents=True,exist_ok=True);runs=[]
    cases=[c for c in CASES[a.suite] if c[0] in a.sizes];mode='push' if a.suite=='push' else 'manual';protocol='memory' if a.suite=='memory' else 'timing'
    for round_ in range(a.rounds):
        for n,warmup,cycles in cases if round_%2==0 else reversed(cases):
            if n==10000 and a.large_rounds is not None and round_>=a.large_rounds:continue
            for engine in m67.m62.rotate(tuple(binaries),round_+cases.index((n,warmup,cycles))):
                runs.append(measure(binaries[engine],a.output,engine,n,warmup,cycles,mode,protocol,round_))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    assert runs;check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite=a.suite,binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


if __name__=='__main__':main()
