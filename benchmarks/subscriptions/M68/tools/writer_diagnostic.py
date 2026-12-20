#!/usr/bin/env python3
"""Run and validate allocation/GC, nested transaction and notification controls."""
import argparse
import json
from pathlib import Path
from long_writer import m67,m53


def run(binary,output,engine,mode,n,steps,round_):
    prefix=output/f'{engine}-{mode}-{round_}'
    m53.run_native(prefix,[binary.resolve(),mode,n,steps]);rows=m67.read_rows(prefix.with_suffix('.ednl'))
    done,=m53.stage(rows,'done');assert (done['mode'],done['posts'],done['steps'])==(mode,n,steps)
    writes,gc,components,micro=[m53.stage(rows,k) for k in ('write','write-gc','component','micro')]
    if mode=='micro':
        assert not writes and not gc and not components and done['initial-revision']==done['final-revision']
        assert len(micro)==10
        for i in range(5):
            pair=[x for x in micro if x['round']==i]
            assert {x['arm'] for x in pair}=={'normal','noop'} and all(x['calls']==steps and x['elapsed-ns']>0 for x in pair)
    else:
        assert not micro and len(writes)==len(gc)==steps
        before=done['initial-revision']
        expected={'changes','persist','write-current','receipt','publish'}|({'notify'} if engine=='m67' else set())
        for i,(w,g) in enumerate(zip(writes,gc)):
            assert w['step']==g['step']==i and w['phase']==g['phase']==('dense' if i%10==9 else 'category')
            assert w['from']==before and w['to']==before+1 and w['write-ns']>0
            assert g['allocated-bytes']>=0 and g['gc-cycles']>=0;before=w['to']
            if mode=='profile':
                cp=[x for x in components if x['step']==i]
                assert len(cp)==len(expected) and {x['component'] for x in cp}==expected
                assert all(x['phase']==w['phase'] and min(x['elapsed-ns'],x['allocated-bytes'],x['gc-cycles'])>=0 for x in cp)
        assert before==done['final-revision']
        if mode!='profile':assert not components
    print(engine,mode,round_,len(writes),'verified writes',len(components),'components',len(micro),'micro loops',flush=True)
    return dict(engine=engine,mode=mode,round=round_,posts=n,length=steps,done=done,writes=writes,gc=gc,components=components,micro=micro)


def check_matched(runs):
    seen={}
    for r in runs:
        if r['mode']=='micro':continue
        key=(r['posts'],r['length'])
        token=[tuple(w[k] for k in ('step','phase','from','to','facts','net-facts','edits')) for w in r['writes']]
        assert seen.setdefault(key,token)==token,key


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('m66',type=Path);p.add_argument('m67',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);binaries={'m66':a.m66,'m67':a.m67};runs=[]
    arms=(('m66','plain'),('m67','plain'),('m67','disabled'))
    for round_ in range(2):
        for e,mode in m67.m62.rotate(arms,round_):runs.append(run(binaries[e],a.output,e,mode,8192,100,round_))
    for e in binaries:runs.append(run(binaries[e],a.output,e,'profile',8192,50,0))
    runs.append(run(binaries['m67'],a.output,'m67','micro',128,500000,0))
    check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite='writer-diagnostic',binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


if __name__=='__main__':main()
