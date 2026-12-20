#!/usr/bin/env python3
"""Paired M66 service, reader fan-out, permission scopes and memory checks."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
M65 = ROOT/'benchmarks/subscriptions/M65/evidence'
COMMIT = '22e46083e3e63ace5327f2aa460fe88925efb611'
spec = importlib.util.spec_from_file_location('m65', ROOT/'benchmarks/subscriptions/M65/tools/score.py')
m65 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m65)
m64, m63, m62, m53 = m65.m64, m65.m63, m65.m62, m65.m53
ARMS = ('m65','m66')
FANOUT = [(1024,1,3,'aligned'), (1024,4,3,'aligned'), (1024,8,3,'aligned'),
          (1024,4,3,'stagger'), (8192,1,1,'aligned'), (8192,4,1,'aligned'), (8192,4,1,'stagger')]
FILTER = [(1024,4,3,'aligned')]


def check_baseline(primary, helper, rebuilt_source=None):
    archived = json.loads((M65/'build.json').read_text())
    for binary, field in ((primary,'primary-sha256'), (helper,'helper-sha256')):
        if binary is None:
            continue
        if m53.sha(binary) != archived['m65-build'][field]:
            assert rebuilt_source is not None, f'M65 {field} differs from archive'
            m64.verify_source(rebuilt_source, M65/'source-m65.sha256')
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib') == archived['dlmdb-sha256']
    assert subprocess.check_output(['jank','print-binary-version'], text=True).strip() == archived['jank']


def validate(rows, workload, size, readers, cycles, schedule, mode, protocol):
    done, = m53.stage(rows, 'done')
    assert (done['workload'],done['posts'],done['readers'],done['cycles'],done['schedule'],done['mode'],done['protocol']) == (workload,size,readers,cycles,schedule,mode,protocol)
    startup, writes, polls, steps, history, memory = [m53.stage(rows,stage) for stage in ('startup','write','poll','step','history','memory')]
    assert [s['reader'] for s in startup] == list(range(readers))
    assert [s['step'] for s in steps] == list(range(cycles*5))
    before = done['initial-revision']
    positions = [s['revision'] for s in startup]
    assert positions == [0 if workload=='filter' else before]*readers
    assert all(s['source']==before and s['allocated-bytes']>=0 for s in startup)
    phases = ('value','dense','grant-change','row-transfer','restore-scope') if workload=='filter' else ('category','dense','idle','category','gap-33')
    for step in steps:
        i = step['step']; phase = phases[i%5]
        ws = [w for w in writes if w['step']==i]
        ps = [p for p in polls if p['step']==i]
        ids = [r for r in range(readers) if not (schedule=='stagger' and phase=='category' and r%2)]
        assert step['phase']==phase and step['from']==before and step['commits']==len(ws)
        assert [p['reader'] for p in ps]==ids and len(ps)==step['polls']
        for ordinal,w in enumerate(ws):
            assert w['ordinal']==ordinal and w['from']==before and w['write-ns']>=0
            before=w['to']
        assert step['to']==before
        assert sum(w['write-ns'] for w in ws)==step['write-ns']
        assert sum(p['poll-ns']+p['report-ns'] for p in ps)==step['read-ns']
        assert step['service-ns']==step['write-ns']+step['read-ns']
        seen=set()
        for p in ps:
            rid=p['reader']; assert p['phase']==phase and p['source']==before and p['from']==positions[rid]
            assert p['allocated-bytes']>=0 and p['rows']>=0
            if workload=='filter':
                assert p['to']==p['from']+int(p['changed?']) and p['added-count']==p['removed-count']==0
                scope=2 if rid==3 or rid==2 and phase in ('grant-change','row-transfer') else 1
                assert p['scope']==scope
                if phase in ('grant-change','restore-scope'):
                    assert p['changed?']==(rid==2), p
            else:
                assert p['to']==before and (not p['changed?'] or p['added-count']+p['removed-count']>0)
                if phase=='gap-33': assert p['to']-p['from']>=33
            if p['shared-result?']: assert p['scope'] in seen
            seen.add(p['scope']);positions[rid]=p['to']
            if mode=='sub': assert p['report-ns']==0 and p['mode']
    assert before==done['final-revision']
    assert positions==([before]*readers if workload=='fanout' else positions)
    assert m53.stage(rows,'close')==[dict(stage='close',readers=readers)]
    assert history[-1]['phase']=='closed' and not history[-1]['exact?'] and history[-1]['bytes']==0
    if protocol=='memory':
        assert memory[-1]['phase']=='released-gc'
        assert [x['allocated-total'] for x in memory]==sorted(x['allocated-total'] for x in memory)
    else: assert not memory
    return dict(done=done,startup=startup,writes=writes,polls=polls,steps=steps,history=history,memory=memory)


def measure_fanout(binary, output, engine, workload, case, mode, protocol, round_):
    size, readers, cycles, schedule = case
    label=f'{engine}-{workload}-{size}-{readers}-{schedule}-{mode}-{protocol}-{round_}'
    prefix=output/label
    cmd=[binary.resolve(),workload,size,readers,cycles,schedule,mode,protocol]
    if protocol=='memory':
        m63.sampler.run(prefix,cmd); sampled=m63.sampler.validate_memory(prefix)
        rows=m53.rows(prefix.with_suffix('.ednl'))
    else:
        sampled=None;rows=m53.run_native(prefix,cmd,timeout=180)
    result=validate(rows,workload,size,readers,cycles,schedule,mode,protocol)
    if engine=='m66':
        for stage in ('startup','polls'):
            seen={}
            for p in result[stage]:
                key=(p.get('step'),p['scope'])
                if p['shared?']:
                    assert key in seen and p['reason']=='shared' and p['mode']=='shared' and p['revisited']==0,p
                if p['shared-delta?']:
                    assert workload=='fanout' and stage=='polls' and p['shared?'] and p['from']==seen[key]['from'],p
                if workload=='fanout':
                    expected_hit=key in seen and (stage=='startup' or p['from']!=p['to'])
                    assert bool(p['shared?'])==expected_hit,p
                    if expected_hit: assert p['shared-result?'],p
                seen.setdefault(key,p)
        if workload=='fanout' and readers>1:
            assert any(p['shared-delta?'] for p in result['polls']), 'Expected at least one matched shared transition'
        if workload=='filter':
            assert result['startup'][1]['shared?'] and result['startup'][2]['shared?']
            assert not result['startup'][0]['shared?'] and not result['startup'][3]['shared?']
    result.update(engine=engine, workload=workload, posts=size, readers=readers, cycles=cycles,
                  schedule=schedule, mode=mode, protocol=protocol, round=round_, sampled=sampled)
    print(label, 'verified', len(result['writes']), 'writes', len(result['polls']), 'polls', flush=True)
    return result


def check_fanout_matched(runs):
    seen={}
    for r in runs:
        key=tuple(r[k] for k in ('workload','posts','readers','cycles','schedule'))
        observable=([tuple(w[k] for k in ('step','ordinal','facts','net-facts','edits','from','to')) for w in r['writes']],
                    [tuple(p[k] for k in ('step','reader','scope','from','to','source','changed?','rows','added-count','removed-count')) for p in r['polls']])
        assert seen.setdefault(key,observable)==observable,key


def validate_primary(rows, mode, kind, cycles, protocol, engine):
    # The original validator checks legacy route diagnostics. A cache hit in
    # M66 records actual zero work and :shared. Only validate the equivalent
    # first reader's route after checking that exact new diagnostic; preserve
    # the real rows and every original timing/receipt/endpoint check.
    if engine=='m65':
        return m63.validate(rows,mode,kind,cycles,protocol)
    leaders={}
    copied=[]
    for row in rows:
        if row.get('stage') in ('startup','poll'):
            key=(row['stage'],row.get('step'),row['kind'])
            if row['reason']=='shared':
                assert kind=='mixed' and row['reader']==3 and row['kind']=='union',row
                assert row['mode']=='shared' and row['revisited']==0,row
                leader=leaders[key]
                assert leader['reader']==0 and leader['reason']!='shared'
                if row['stage']=='poll':
                    assert all(row[k]==leader[k] for k in ('from','to','phase','changed?','added-count','removed-count'))
                copied.append(dict(row,mode=leader['mode'],reason=leader['reason'],revisited=leader['revisited']))
                continue
            leaders.setdefault(key,row)
        copied.append(row)
    result=m63.validate(copied,mode,kind,cycles,protocol)
    result['startup']=m53.stage(rows,'startup');result['polls']=m53.stage(rows,'poll')
    return result


def measure_primary(args, case, engine, protocol, round_):
    storage,n,kind,cycles=case
    label=f'{engine}-{storage}-{n}-{kind}-sub-{protocol}-{round_}'
    prefix=args.output/label;start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='store-',dir=args.output) as directory:
        cmd=[args.binaries[engine].resolve(),'sub',kind,n,cycles,protocol,directory if storage=='disk' else 'memory']
        if protocol=='memory':
            m63.sampler.run(prefix,cmd);sampled=m63.sampler.validate_memory(prefix)
            rows=m53.rows(prefix.with_suffix('.ednl'))
        else:
            sampled=None;rows=m53.run_native(prefix,cmd,timeout=180)
    result=validate_primary(rows,'sub',kind,cycles,protocol,engine)
    result.update(storage=storage,posts=n,kind=kind,mode='sub',protocol=protocol,round=round_,sampled=sampled,
                  engine=engine,sharing=[],**{'wall-seconds':time.monotonic()-start})
    print(label,'verified',len(result['writes']),'writes',len(result['polls']),'polls',flush=True)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path)
    p.add_argument('candidate',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--suite',choices=('primary','memory','lifecycle','disk','fanout','filter','fanout-memory'),default='primary')
    p.add_argument('--rounds',type=int,default=3)
    p.add_argument('--large-rounds',type=int)
    p.add_argument('--sizes',type=int,nargs='+',choices=(1024,8192),default=(1024,8192))
    p.add_argument('--readers',type=int,nargs='+',choices=(1,4,8),default=(1,4,8))
    p.add_argument('--schedules',nargs='+',choices=('aligned','stagger'),default=('aligned','stagger'))
    p.add_argument('--kinds',nargs='+',choices=('mixed','pull'),default=('pull','mixed'))
    p.add_argument('--baseline-primary',type=Path)
    p.add_argument('--baseline-helper',type=Path)
    p.add_argument('--rebuilt-baseline-source',type=Path)
    a=p.parse_args();assert a.rounds>0 and (a.large_rounds is None or 1<=a.large_rounds<=a.rounds)
    a.output.mkdir(parents=True,exist_ok=True)
    runs=[];new_suite=a.suite in ('fanout','filter','fanout-memory')
    if new_suite:
        assert a.baseline_primary,'Provide the archived M65 primary binary to verify identity'
        check_baseline(a.baseline_primary,None,a.rebuilt_baseline_source)
        workload='filter' if a.suite=='filter' else 'fanout'
        cases=[c for c in (FILTER if workload=='filter' else FANOUT)
               if c[0] in a.sizes and c[1] in a.readers and c[3] in a.schedules]
        protocol='memory' if a.suite=='fanout-memory' else 'timing'
        binaries={'m65':a.baseline,'m66':a.candidate}
        if workload=='filter': binaries['m66-direct']=a.candidate
        for round_ in range(a.rounds):
            for case in cases if round_%2==0 else reversed(cases):
                if case[0]==8192 and a.large_rounds is not None and round_>=a.large_rounds: continue
                for engine in m62.rotate(tuple(binaries),round_+cases.index(case)):
                    mode='direct' if workload=='filter' and engine!='m66' else 'sub'
                    runs.append(measure_fanout(binaries[engine],a.output,engine,workload,case,mode,protocol,round_))
            (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
        check_fanout_matched(runs)
    else:
        check_baseline(a.baseline,a.baseline_helper,a.rebuilt_baseline_source)
        a.binaries={'m65':a.baseline,'m66':a.candidate};binaries=a.binaries
        if a.suite=='lifecycle':
            assert a.baseline_helper; binaries={'m65':a.baseline_helper,'m66':a.candidate}
            cases=[(n,k) for n in a.sizes for k in a.kinds]
            for round_ in range(a.rounds):
                for n,k in cases if round_%2==0 else reversed(cases):
                    if n==8192 and a.large_rounds is not None and round_>=a.large_rounds: continue
                    for engine in m62.rotate(ARMS,round_+cases.index((n,k))):
                        runs.append(m64.lifecycle_run(binaries[engine],a.output,engine,n,k,6,round_))
                (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
            m64.check_lifecycle_matched(runs);medians=m64.lifecycle_summary(runs)
        else:
            cases=[c for c in m64.cases_for('timing' if a.suite=='primary' else a.suite) if c[1] in a.sizes and c[2] in a.kinds]
            protocol='memory' if a.suite=='memory' else 'timing'
            for round_ in range(a.rounds):
                for case in cases if round_%2==0 else reversed(cases):
                    if case[1]==8192 and a.large_rounds is not None and round_>=a.large_rounds: continue
                    for engine in m62.rotate(ARMS,round_+cases.index(case)):
                        runs.append(measure_primary(a,case,engine,protocol,round_))
                (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
            m63.check_matched(runs);medians=m63.summary(runs)
            if protocol=='memory':
                (a.output/'footprint.json').write_text(json.dumps(m64.memory_metrics(runs),indent=2)+'\n')
        (a.output/'medians.json').write_text(json.dumps(medians,indent=2)+'\n')
    assert runs
    result=dict(suite=a.suite,baseline_commit=COMMIT,binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs)
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__': main()
