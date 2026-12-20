#!/usr/bin/env python3
"""Matched writer/manual/push subscription experiments with output validation."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import re

ROOT=Path(__file__).resolve().parents[4]
M66=ROOT/'benchmarks/subscriptions/M66/evidence'
COMMIT='971d67ed254e877233274c65c9e0c50fcedb8759'
spec=importlib.util.spec_from_file_location('previous',ROOT/'benchmarks/subscriptions/M66/tools/score.py')
previous=importlib.util.module_from_spec(spec);spec.loader.exec_module(previous)
m64,m62,m53=previous.m64,previous.m62,previous.m53
ALIGNED=[(1024,r,40) for r in (0,1,4)]+[(8192,r,20) for r in (0,1,4)]
CASES={'aligned':ALIGNED,'filter':[(1024,4,18)],'burst':[(1024,4,128)],'idle':[(128,32,0)],'memory':[(1024,4,20)]}


def read_rows(path):
    m53.rows(path)
    lines=[line for line in path.read_text().splitlines() if ':stage' in line]
    rows=[]
    for line in lines:
        pattern=r':([\w?-]+) \[([^\]]*)\]'
        row=m53.parse(re.sub(pattern,'',line))
        for name,values in re.findall(pattern,line):
            row[name]=[None if v=='nil' else v[1:] if v.startswith(':') else int(v) for v in values.split()]
        rows.append(row)
    return rows


def validate_aligned(done,writes,polls,steps_rows):
    workload=done['workload'];mode=done['mode'];readers=done['readers']
    assert len(steps_rows)==done['steps']
    positions=[0 if workload=='filter' else done['initial-revision']]*readers
    for i,(step,w) in enumerate(zip(steps_rows,writes)):
        ps=[p for p in polls if p['step']==i]
        assert step['step']==i and step['phase']==w['phase'] and step['from']==w['from'] and step['to']==w['to']
        assert step['write-ns']==w['write-ns'] and step['callbacks']==len(ps)
        if workload=='aligned':
            expected=list(range(readers))
            assert step['phase']==('dense' if i%10==9 else 'category')
        else:
            phase=('value','dense','grant-change','row-transfer','restore-scope','barrier')[i%6]
            assert step['phase']==phase
            expected=([0,1,2] if i//6%2==0 else [3]) if phase=='value' else ([2] if phase in ('grant-change','restore-scope') else list(range(readers)))
        assert [p['reader'] for p in ps]==expected, (step,ps,expected)
        for p in ps:
            rid=p['reader'];assert p['from']==positions[rid] and p['phase']==step['phase']
            assert p['from-write-start-ns']>=0 and p['from-write-end-ns']==p['from-write-start-ns']-w['write-ns']
            if workload=='filter': assert p['to']==p['from']+1 and p['added-count']==0 and p['removed-count']==0
            else: assert p['to']==w['to'] and p['added-count']+p['removed-count']>0
            positions[rid]=p['to']
        assert step['last-answer-ns']==max([p['from-write-start-ns'] for p in ps],default=0)
        assert step['service-ns']>=max(step['last-answer-ns'],step['write-ns'])
        if mode!='manual': assert step['service-ns']==max(step['last-answer-ns'],step['write-ns'])


def validate_burst(done,writes,polls,burst,burst_readers):
    readers=done['readers'];steps=done['steps'];n=done['posts'];before=done['final-revision']
    assert len(burst)==1 and len(burst_readers)==readers
    b=burst[0];assert b['from']==done['initial-revision'] and b['to']==before and b['writes']==steps
    assert b['write-total-ns']==sum(w['write-ns'] for w in writes) and b['before-release'][0]==1
    if done['mode']=='push': assert b['listener-phases'][0]=='delivering'
    for r in burst_readers:
        ps=[p for p in polls if p['reader']==r['reader']];prior=b['from']
        assert r['callbacks']==len(ps) and r['skipped']==steps-len(ps)
        for p in ps:
            assert p['from']==prior and prior<p['to']<=before;prior=p['to']
            assert p['added-count']==1 and p['removed-count']==1 and p['rows']==n
        assert prior==before
    assert burst_readers[0]['callbacks']==2 and burst_readers[0]['skipped']==steps-2


def validate(rows,workload,mode,n,readers,steps,protocol):
    done,=m53.stage(rows,'done')
    assert (done['workload'],done['mode'],done['posts'],done['readers'],done['steps'],done['protocol'])==(workload,mode,n,readers,steps,protocol)
    startup,writes,polls,steps_rows,history,memory,threads,burst,burst_readers,closed=[m53.stage(rows,stage) for stage in ('startup','write','delivery','step','history','memory','threads','burst','burst-reader','close')]
    assert [s['reader'] for s in startup]==list(range(readers))
    assert len(writes)==steps and len(closed)==1 and closed[0]['readers']==readers
    assert all(s['listen-ns']>=0 and (mode=='push' or s['listen-ns']==0) for s in startup)
    assert history[-1]['phase']=='closed' and history[-1]['bytes']==0 and not history[-1]['exact?']
    before=done['initial-revision']
    for i,w in enumerate(writes):
        assert w['step']==i and w['from']==before and w['to']==before+1 and w['write-ns']>0,w
        before=w['to']
    assert before==done['final-revision']
    if workload in ('aligned','filter'):
        assert not burst and not burst_readers
        validate_aligned(done,writes,polls,steps_rows)
    elif workload=='burst':
        assert not steps_rows
        validate_burst(done,writes,polls,burst,burst_readers)
    else:
        assert workload=='idle' and not writes and not polls and not burst and not steps_rows
        assert [x['phase'] for x in threads]==['loaded','active','closed','released'] and all(x['count']>0 for x in threads)
    if protocol=='memory':
        assert memory[0]['phase']=='loaded' and memory[-1]['phase']=='released-gc'
        assert [x['allocated-total'] for x in memory]==sorted(x['allocated-total'] for x in memory)
    else: assert not memory
    return dict(done=done,startup=startup,writes=writes,polls=polls,steps=steps_rows,history=history,memory=memory,threads=threads,
                burst=burst,burst_readers=burst_readers,close=closed[0])


def measure(binary,output,engine,mode,workload,case,protocol,round_):
    n,readers,steps=case
    label=f'{engine}-{workload}-{n}-{readers}-{mode}-{protocol}-{round_}';prefix=output/label
    cmd=[binary.resolve(),workload,mode,n,readers,steps,protocol]
    if protocol=='memory':
        m62.sampler.run(prefix,cmd);sampled=m62.sampler.validate_memory(prefix)
    else:
        sampled=None;m53.run_native(prefix,cmd,timeout=180)
    rows=read_rows(prefix.with_suffix('.ednl'))
    result=validate(rows,workload,mode,n,readers,steps,protocol)
    result.update(engine=engine,mode=mode,workload=workload,posts=n,readers=readers,length=steps,protocol=protocol,round=round_,sampled=sampled)
    print(label,'verified',len(result['writes']),'writes',len(result['polls']),'deliveries',flush=True)
    return result


def check_matched(runs):
    writes={};polls={}
    for r in runs:
        key=(r['workload'],r['posts'],r['length'])
        token=[tuple(w[k] for k in ('step','phase','from','to','facts','net-facts','edits')) for w in r['writes']]
        assert writes.setdefault(key,token)==token,key
        if r['workload'] in ('aligned','filter'):
            key=key+(r['readers'],)
            token=[tuple(p[k] for k in ('step','reader','phase','from','to','rows','added-count','removed-count')) for p in r['polls']]
            assert polls.setdefault(key,token)==token,key


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--baseline-source',required=True,type=Path)
    p.add_argument('--suite',choices=tuple(CASES),default='aligned');p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--sizes',type=int,nargs='+',default=(128,1024,8192));p.add_argument('--readers',type=int,nargs='+',default=(0,1,4,32))
    a=p.parse_args();assert a.rounds>0
    archived=json.loads((M66/'build.json').read_text());m64.verify_source(a.baseline_source,M66/'source-m66.sha256')
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==archived['dlmdb-sha256']
    assert subprocess.check_output(['jank','print-binary-version'],text=True).strip()==archived['jank']
    a.output.mkdir(parents=True,exist_ok=True);binaries={'m66':a.baseline,'m67':a.candidate};runs=[]
    cases=[c for c in CASES[a.suite] if c[0] in a.sizes and c[1] in a.readers]
    protocol='memory' if a.suite in ('memory','idle') else 'timing';workload='aligned' if a.suite=='memory' else a.suite
    for round_ in range(a.rounds):
        for case in cases if round_%2==0 else reversed(cases):
            arms=(('m66','writer'),('m67','writer')) if case[1]==0 else (('m66','manual'),('m67','manual'),('m67','push'))
            for engine,mode in m62.rotate(arms,round_+cases.index(case)):
                runs.append(measure(binaries[engine],a.output,engine,mode,workload,case,protocol,round_))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    assert runs;check_matched(runs)
    result=dict(suite=a.suite,baseline_commit=COMMIT,binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs)
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__': main()
