#!/usr/bin/env python3
"""Validate and summarize actual policy/projection work and immutable view identities."""
import argparse
from collections import defaultdict,Counter
import json
from pathlib import Path
from long_writer import m67,m53


def inspect(binary,output,engine,mode):
    prefix=output/f'{engine}-{mode}';path=prefix.with_suffix('.ednl')
    if not path.exists():m53.run_native(prefix,[binary.resolve(),mode,1024])
    rows=m67.read_rows(path);run=m67.validate(rows,'filter',mode,1024,4,18,'timing')
    components,views,routes=[m53.stage(rows,k) for k in ('policy-component','policy-view','delivery-route')]
    assert components and views and len(routes)==49
    assert [(x['reader'],x['step'],x['phase']) for x in routes]==[(x['reader'],x['step'],x['phase']) for x in run['polls']]
    phase_by_revision={s['to']:s['phase'] for s in run['steps']};phase_by_revision[run['done']['initial-revision']]='startup'
    assert all(x['source-revision'] in phase_by_revision for x in components+views)
    by_revision=defaultdict(set)
    for v in views:
        assert v['scope'] in (1,2) and v['principal'] in (1,2,3)
        by_revision[(v['source-revision'],v['scope'])].add(v['view-id'])
    for revision in phase_by_revision:
        assert not (by_revision.get((revision,1),set()) & by_revision.get((revision,2),set())),revision
    counts=[]
    for phase in ('startup','value','dense','grant-change','row-transfer','restore-scope','barrier'):
        cs=[p for p in components if phase_by_revision[p['source-revision']]==phase]
        groups=[v for (rev,_),v in by_revision.items() if phase_by_revision[rev]==phase]
        counts.append(dict(phase=phase,counts=dict(Counter(x['component'] for x in cs)),groups=len(groups),identities=sum(map(len,groups)),duplicate_groups=sum(len(v)>1 for v in groups)))
    summary=dict(counts=dict(Counter(p['component'] for p in components)),scope_revision_groups=len(by_revision),
                 view_identities=sum(map(len,by_revision.values())),duplicate_groups=sum(len(v)>1 for v in by_revision.values()),
                 max_identities=max(map(len,by_revision.values())),shared_deliveries=sum(bool(x['shared?']) for x in routes),
                 deliveries=len(routes),max_observed_flights=max((max(p.get('flights-before',0),p.get('flights-after',0)) for p in components)),
                 phase_counts=counts)
    print(engine,mode,json.dumps(summary),flush=True)
    return dict(engine=engine,mode=mode,raw_sha256=m53.sha(path),summary=summary,components=components,views=views,routes=routes,
                writes=run['writes'],polls=run['polls'],done=run['done'])


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('m67',type=Path);p.add_argument('m68',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);binaries={'m67':a.m67,'m68':a.m68}
    runs=[inspect(binary,a.output,e,mode) for e,binary in binaries.items() for mode in ('manual','push')]
    token=lambda r: ([tuple(w[k] for k in ('step','phase','from','to','facts','net-facts','edits')) for w in r['writes']],
                     [tuple(p[k] for k in ('step','reader','phase','from','to','rows','added-count','removed-count')) for p in r['polls']])
    assert all(token(r)==token(runs[0]) for r in runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite='scope-diagnostic',binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


if __name__=='__main__':main()
