#!/usr/bin/env python3
"""Validate an unscored route probe across the two M67 implementation cuts."""
import argparse
import json
from pathlib import Path
from score import m53, read_rows, validate


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('first_cut',type=Path);p.add_argument('final',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);runs=[];binaries={'first-cut':a.first_cut,'final':a.final}
    for variant,binary in binaries.items():
        for mode in ('manual','push'):
            prefix=a.output/f'{variant}-{mode}';path=prefix.with_suffix('.ednl')
            if not path.exists():m53.run_native(prefix,[binary.resolve(),mode,1024,4,20])
            rows=read_rows(path);result=validate(rows,'aligned',mode,1024,4,20,'timing')
            route=m53.stage(rows,'route')
            assert len(route)==80 and [(x['reader'],x['step'],x['phase']) for x in route]==[(x['reader'],x['step'],x['phase']) for x in result['polls']]
            summary=[]
            for phase in ('category','dense'):
                ps=[x for x in route if x['phase']==phase]
                summary.append(dict(phase=phase,polls=len(ps),shared=sum(bool(x['shared?']) for x in ps),
                                    shared_delta=sum(bool(x['shared-delta?']) for x in ps),revisited=sum(x['revisited'] for x in ps)))
            runs.append(dict(variant=variant,mode=mode,raw_sha256=m53.sha(path),summary=summary,route=route))
            print(variant,mode,summary,flush=True)
    result=dict(suite='route-diagnostic',binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs)
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__': main()
