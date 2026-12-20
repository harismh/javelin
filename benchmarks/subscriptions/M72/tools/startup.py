#!/usr/bin/env python3
"""Zero-edit repeated startup/close control using the same scored native companion."""
import argparse
import json
from pathlib import Path
import score


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','candidate','output'):p.add_argument(name,type=Path)
    p.add_argument('--baseline-source',required=True,type=Path);p.add_argument('--rounds',type=int,default=2)
    a=p.parse_args();assert a.rounds>0
    score.m67.m64.verify_source(a.baseline_source,score.M71/'source-m71.sha256')
    binaries={'m71':a.baseline,'m72':a.candidate};a.output.mkdir(parents=True,exist_ok=True);runs=[]
    for round_ in range(a.rounds):
        for shape in ('plain','filtered') if round_%2==0 else ('filtered','plain'):
            engines=score.m67.m62.rotate(tuple(binaries),round_+int(shape=='filtered'))
            for engine in engines:
                runs.append(score.measure(binaries[engine],a.output,engine,shape,10000,0,0,'manual','memory',round_))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    score.check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite='startup',baseline_commit=score.COMMIT,
            binaries={k:score.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


if __name__=='__main__':main()
