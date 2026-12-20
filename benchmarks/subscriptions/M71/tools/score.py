#!/usr/bin/env python3
"""Verify and measure bounded listener delivery and retirement."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
M70=ROOT/'benchmarks/subscriptions/M70/evidence'
spec=importlib.util.spec_from_file_location('m67_score',ROOT/'benchmarks/subscriptions/M67/tools/score.py')
m67=importlib.util.module_from_spec(spec);spec.loader.exec_module(m67)
m53=m67.m53
CASES={'aligned':[(0,24),(1,24),(4,24),(32,24),(64,24)],'blocked':[(32,64)],
       'idle':[(64,0)],'scale':[(512,8),(2048,8)],'scale-blocked':[(2048,16)],'scale-idle':[(2048,0)]}


def validate(rows,workload,n,steps,protocol):
    stage=lambda k:m53.stage(rows,k)
    done,=stage('done');startup,=stage('startup');close,=stage('close')
    cancel,=stage('cancel-check');history,=stage('history')
    assert (done['workload'],done['readers'],done['steps'],done['protocol'])==(workload,n,steps,protocol)
    assert startup['readers']==close['readers']==n and cancel['callbacks-before']==cancel['callbacks-after']
    assert history['phase']=='closed' and not history['exact?'] and history['bytes']==0
    writes=stage('write')
    expected=([(i,workload if workload=='aligned' else 'burst') for i in range(steps)]+
              [(-1,'after-close')]+([(-2,'restart')] if workload=='idle' else []))
    assert [(w['step'],w['phase']) for w in writes]==expected
    revision=done['initial-revision']
    for w in writes:
        assert (w['from'],w['to'],w['facts'],w['net-facts'],w['edits'])==(revision,revision+1,2,2,1),w
        assert w['write-ns']>0
        revision+=1
    assert revision==done['final-revision']
    threads={p['phase']:p['count'] for p in stage('threads')}
    assert threads['loaded']>0 and threads['active']>=threads['loaded']
    assert {'loaded','active','closed','released'}<=threads.keys()
    polls=stage('step');burst=stage('burst');restart=stage('restart');memory=stage('memory')
    if workload=='aligned':
        assert len(polls)==steps and not burst and not restart
        for i,p in enumerate(polls):
            assert p['step']==i and p['scored?']==(i>0) and p['callbacks']==n
            assert p['write-ns']==writes[i]['write-ns'] and p['service-ns']==max(p['write-ns'],p['last-answer-ns'])
            assert 0<=p['first-answer-ns']<=p['median-answer-ns']<=p['p99-answer-ns']<=p['last-answer-ns']
        assert cancel['callbacks-before']==n*steps
    elif workload=='blocked':
        b,=burst
        assert not polls and not restart
        assert b['blocked-before']==1 and b['blocked-callbacks']==2 and b['peer-final-before']==n-1
        assert b['from']==done['initial-revision'] and b['to']==revision-1 and b['writes']==steps
        assert b['write-total-ns']==sum(w['write-ns'] for w in writes[:steps])
        readers=stage('burst-reader');delivery=stage('delivery')
        assert len(readers)==n and [r['reader'] for r in readers]==list(range(n))
        assert readers[0]['callbacks']==2 and len(delivery)==b['callback-total']==cancel['callbacks-before']==sum(r['callbacks'] for r in readers)
        for r in readers:assert 1<=r['callbacks']<=steps and r['skipped']==steps-r['callbacks']
        cursor=[b['from']]*n
        for event in delivery:
            r=event['reader'];assert event['from']==cursor[r] and cursor[r]<event['to']<=b['to']
            assert event['rows']==8 and event['added-count']==event['removed-count']==1
            cursor[r]=event['to']
        assert cursor==[b['to']]*n
    else:
        r,=restart
        assert not polls and not burst and cancel['callbacks-before']==0 and r['callbacks']==1
        assert {'restart-active','restart-closed'}<=threads.keys()
    if protocol=='memory':
        assert {p['phase'] for p in memory}=={'loaded','loaded-gc','active','active-gc','closed','closed-gc','released','released-gc'}
    else:assert not memory
    return dict(done=done,startup=startup,close=close,cancel=cancel,history=history,writes=writes,steps=polls,burst=burst,restart=restart,threads=threads,memory=memory)


def measure(binary,output,engine,workload,n,steps,round_):
    protocol='memory' if workload=='idle' else 'timing';prefix=output/f'{engine}-{workload}-{n}-{round_}'
    cmd=[binary.resolve(),workload,n,steps,protocol]
    if protocol=='memory':
        m67.m62.sampler.run(prefix,cmd);sampled=m67.m62.sampler.validate_memory(prefix)
    else:sampled=None;m53.run_native(prefix,cmd,timeout=300)
    r=validate(m67.read_rows(prefix.with_suffix('.ednl')),workload,n,steps,protocol)
    r.update(engine=engine,workload=workload,readers=n,round=round_,sampled=sampled)
    print(prefix.name,'verified',r['cancel']['callbacks-before'],'callbacks, threads',r['threads'],flush=True)
    return r


def check_matched(runs):
    seen={}
    for r in runs:
        key=(r['workload'],r['readers'],r['done']['steps'])
        token=[tuple(w[k] for k in ('step','phase','from','to','facts','net-facts','edits')) for w in r['writes']]
        assert seen.setdefault(key,token)==token,key


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--baseline-source',required=True,type=Path)
    p.add_argument('--suite',choices=tuple(CASES),default='aligned');p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--readers',nargs='+',type=int);a=p.parse_args();assert a.rounds>0
    m67.m64.verify_source(a.baseline_source,M70/'source-m70.sha256')
    binaries={'m70':a.baseline,'m71':a.candidate};a.output.mkdir(parents=True,exist_ok=True);runs=[]
    cases=[c for c in CASES[a.suite] if a.readers is None or c[0] in a.readers]
    workload={'scale':'aligned','scale-blocked':'blocked','scale-idle':'idle'}.get(a.suite,a.suite)
    for round_ in range(a.rounds):
        for n,steps in cases if round_%2==0 else reversed(cases):
            engines=('m71',) if a.suite.startswith('scale') else m67.m62.rotate(tuple(binaries),round_+cases.index((n,steps)))
            for engine in engines:
                assert engine=='m71' or n<=64
                runs.append(measure(binaries[engine],a.output,engine,workload,n,steps,round_))
            (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    assert runs;check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite=a.suite,binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


if __name__=='__main__':main()
