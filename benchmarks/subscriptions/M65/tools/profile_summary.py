#!/usr/bin/env python3
"""Validate and summarize the frozen M64 nested component probes."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import statistics as st
from score import m53


def check_profile(path):
    rows=m53.rows(path)
    profiles=m53.stage(rows,'profile');components=m53.stage(rows,'component')
    endpoints=m53.stage(rows,'endpoint');traversal=m53.stage(rows,'traversal')
    duplicates=m53.stage(rows,'duplicates');polls=m53.stage(rows,'poll');writes=m53.stage(rows,'write')
    done=m53.stage(rows,'done')
    assert done==[dict(stage='done',posts=8192,steps=15,readers=4)]
    assert len(profiles)==8 and len(polls)==52 and len(writes)==80
    assert len(endpoints)==4 and len(traversal)==4 and len(duplicates)==2
    for phase in ('dense','gap-33'):
        group=[x for x in profiles if x['phase']==phase]
        assert [x['kind'] for x in group]==['union','count','pull','union']
        assert all(x['mode']=='build' and x['reason']==('dense' if phase=='dense' else 'coverage') for x in group)
        for x in group:
            cs=[c for c in components if c['phase']==phase and c['reader']==x['reader']]
            assert sum(c['component']=='next-state' for c in cs)==1
            assert sum(c['component']=='response' for c in cs)==1
    assert all(not (r['shared-support?'] or r['shared-roots?'] or r['shared-result?']) for r in duplicates)
    history=m53.stage(rows,'history');closed=next(x for x in history if x['phase']=='closed')
    assert closed['bytes']==0 and not closed['exact?']
    return dict(done=done[0],profiles=profiles,components=components,endpoints=endpoints,
                traversal=traversal,duplicates=duplicates,polls=polls,writes=writes,history=history)


def summary(run):
    out=[]
    for phase in ('dense','gap-33'):
        for kind in ('union','count','pull'):
            profiles=[x for x in run['profiles'] if x['phase']==phase and x['kind']==kind]
            per_reader=[]
            for p in profiles:
                components=defaultdict(lambda:dict(ns=0,bytes=0))
                for c in run['components']:
                    if c['phase']==phase and c['reader']==p['reader']:
                        components[c['component']]['ns']+=c['elapsed-ns']
                        components[c['component']]['bytes']+=c['allocated-bytes']
                per_reader.append(dict(reader=p['reader'],ns=p['elapsed-ns'],bytes=p['allocated-bytes'],components=dict(components)))
            out.append(dict(phase=phase,kind=kind,readers=per_reader,
                            median_ns=st.median(r['ns'] for r in per_reader),
                            median_bytes=st.median(r['bytes'] for r in per_reader)))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('overlapped',type=Path);p.add_argument('quiet',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();out=[]
    for name,path in [('overlapped',a.overlapped),('quiet',a.quiet)]:
        run=check_profile(path);out.append({'condition':name,'sha256':m53.sha(path),'observations':run,'summary':summary(run)})
    a.output.write_text(json.dumps(out,indent=2)+'\n')
    print('Verified both M64 diagnostic runs',flush=True)


if __name__=='__main__': main()
