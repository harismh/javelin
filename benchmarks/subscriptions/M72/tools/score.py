#!/usr/bin/env python3
"""Matched M71/M72 nested-pull timing, memory and repeated-membership checks."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
COMMIT='0d13c69a9d10c1989fe9601d0f5d2152f4fb3821'
M71=ROOT/'benchmarks/subscriptions/M71/evidence'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


plain=load('m69_score','benchmarks/subscriptions/M69/tools/score.py')
filtered=load('m70_score','benchmarks/subscriptions/M70/tools/score.py')
m67=plain.m67
m53=m67.m53
CASES={
    'timing':[(1000,1,3),(10000,1,2)],
    'push':[(1000,1,2)],
    'memory':[(1000,0,8),(10000,0,8)],
    'stress':[(10000,1,2)],
}


def stress_phases(shape):
    return tuple(f"{'transfer' if shape=='filtered' and pos!='middle' else 'move'}-{pos}-{direction}"
                 for pos in ('front','middle','tail') for direction in ('away','back'))


def validate_stress(rows,shape,n,warmup,cycles):
    stage=lambda k:m53.stage(rows,k)
    done,=stage('done');startup,=stage('startup')
    writes,polls,history,memory,retained=[stage(k) for k in ('write','poll','history','memory','retained')]
    steps=6*(warmup+cycles);phases=stress_phases(shape)
    assert (done['posts'],done['warmup'],done['cycles'],done['mode'],done['protocol'],done['steps'])==(n,warmup,cycles,'manual','stress',steps)
    assert startup['children']==n and startup['setup-ns']>0 and startup['setup-bytes']>0
    assert len(writes)==len(polls)==steps
    before=done['initial-revision']
    for i,(w,p) in enumerate(zip(writes,polls)):
        phase=phases[i%6]
        assert w['step']==p['step']==i and w['phase']==p['phase']==phase
        assert w['from']==before and w['to']==before+1
        if shape=='plain':
            assert p['from']==before and p['to']==before+1
        else:
            assert p['source-from']==before and p['source-to']==before+1
            assert p['from']==i and p['to']==i+1 and p['changed?']
        assert p['scored?']==(i>=warmup*6)
        assert p['children']==n-int(phase.endswith('away')) and p['equal-children']==n-1
        assert 0<=p['shared-children']<=p['equal-children']<=p['children']
        assert 0<=p['shared-details']<=p['equal-details']<=p['children']
        assert p['refresh-ns']>0 and p['refresh-bytes']>0 and p['delivery-ns']==0
        assert p['fresh-ns']>0 and p['fresh-bytes']>0 and p['write-ns']==w['write-ns']
        assert p['service-ns']==p['refresh-ns']+p['write-ns']
        before=w['to']
    assert before==done['final-revision']
    assert history[-1]['phase']=='closed' and history[-1]['bytes']==0 and not history[-1]['exact?']
    assert retained==[dict(stage='retained',answers=cycles*6)]
    points={p['phase'] for p in memory}
    assert {'loaded-gc','active-gc','retained-gc','active-only-gc','closed-gc','released-gc'}<=points
    assert [p['allocated-total'] for p in memory]==sorted(p['allocated-total'] for p in memory)
    return dict(done=done,startup=startup,writes=writes,polls=polls,history=history,memory=memory,retained=retained)


def measure(binary,output,engine,shape,n,warmup,cycles,mode,protocol,round_):
    prefix=output/f'{engine}-{shape}-{n}-{mode}-{protocol}-{round_}'
    cmd=[binary.resolve(),shape,mode,n,warmup,cycles,protocol]
    if protocol in ('memory','stress'):
        m67.m62.sampler.run(prefix,cmd);sampled=m67.m62.sampler.validate_memory(prefix)
    else:
        sampled=None;m53.run_native(prefix,cmd,timeout=300)
    rows=m67.read_rows(prefix.with_suffix('.ednl'))
    if protocol=='stress':
        r=validate_stress(rows,shape,n,warmup,cycles)
    else:
        validate=(plain if shape=='plain' else filtered).validate
        r=validate(rows,n,warmup,cycles,mode,protocol)
    whole,=m53.stage(rows,'whole');assert whole['shape']==shape and whole['elapsed-ns']>0
    r.update(engine=engine,shape=shape,posts=n,warmup=warmup,cycles=cycles,mode=mode,
             protocol=protocol,round=round_,sampled=sampled,whole_ns=whole['elapsed-ns'])
    print(prefix.name,'verified',len(r['writes']),'writes and answer transitions',
          f"whole={r['whole_ns']/1e9:.2f}s",flush=True)
    return r


def check_matched(runs):
    for shape,checker in [('plain',plain.check_matched),('filtered',filtered.check_matched)]:
        checker([r for r in runs if r['shape']==shape])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','candidate','output'):p.add_argument(name,type=Path)
    p.add_argument('--baseline-source',required=True,type=Path)
    p.add_argument('--suite',choices=tuple(CASES),default='timing')
    p.add_argument('--rounds',type=int,default=3);p.add_argument('--small-rounds',type=int)
    p.add_argument('--sizes',type=int,nargs='+',default=(1000,10000))
    p.add_argument('--shapes',nargs='+',choices=('plain','filtered'),default=('plain','filtered'))
    a=p.parse_args();assert a.rounds>0 and (a.small_rounds is None or 1<=a.small_rounds<=a.rounds)
    m67.m64.verify_source(a.baseline_source,M71/'source-m71.sha256')
    binaries={'m71':a.baseline,'m72':a.candidate};a.output.mkdir(parents=True,exist_ok=True);runs=[]
    cases=[(shape,*c) for shape in a.shapes for c in CASES[a.suite] if c[0] in a.sizes]
    mode='push' if a.suite=='push' else 'manual';protocol='timing' if a.suite=='push' else a.suite
    for round_ in range(a.rounds):
        for shape,n,warmup,cycles in cases if round_%2==0 else reversed(cases):
            if n==1000 and a.small_rounds is not None and round_>=a.small_rounds:continue
            for engine in m67.m62.rotate(tuple(binaries),round_+cases.index((shape,n,warmup,cycles))):
                runs.append(measure(binaries[engine],a.output,engine,shape,n,warmup,cycles,mode,protocol,round_))
            (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    assert runs;check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite=a.suite,baseline_commit=COMMIT,
            binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


if __name__=='__main__':main()
