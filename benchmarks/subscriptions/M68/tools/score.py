#!/usr/bin/env python3
"""Fresh M67/M68 writer, policy, unfiltered and blocked-listener comparisons."""
import argparse
import json
from pathlib import Path
from long_writer import M67,m67,m53

CASES={'writer':[(8192,0,100)],'filter':[(1024,4,18)],'unfiltered':[(1024,4,40),(8192,4,20)],
       'burst':[(1024,4,128)],'filter-memory':[(1024,4,18)],'idle':[(128,32,0)]}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--suite',choices=tuple(CASES),required=True);p.add_argument('--rounds',type=int,default=2);p.add_argument('--large-rounds',type=int);p.add_argument('--rebuilt-baseline-source',type=Path)
    a=p.parse_args();assert a.rounds>0 and (a.large_rounds is None or 1<=a.large_rounds<=a.rounds)
    prior=json.loads((M67/'build.json').read_text())
    if m53.sha(a.baseline)!=prior['m67-build']['binary_sha256']:
        assert a.rebuilt_baseline_source,'Baseline binary differs from M67 historical study';m67.m64.verify_source(a.rebuilt_baseline_source,M67/'source-m67.sha256')
    assert m53.sha(m67.ROOT/'target/jank/libdlmdb.dylib')==prior['dlmdb-sha256']
    binaries={'m67':a.baseline,'m68':a.candidate};a.output.mkdir(parents=True,exist_ok=True);runs=[]
    cases=CASES[a.suite];protocol='memory' if a.suite in ('filter-memory','idle') else 'timing'
    workload='aligned' if a.suite in ('writer','unfiltered') else 'filter' if a.suite=='filter-memory' else a.suite
    modes=('writer',) if a.suite=='writer' else ('manual','push') if a.suite in ('filter','unfiltered') else ('push',)
    arms=tuple((e,m) for e in binaries for m in modes)
    for round_ in range(a.rounds):
        for case in cases if round_%2==0 else reversed(cases):
            if case[0]==8192 and a.large_rounds is not None and round_>=a.large_rounds:continue
            for engine,mode in m67.m62.rotate(arms,round_+cases.index(case)):
                runs.append(m67.measure(binaries[engine],a.output,engine,mode,workload,case,protocol,round_))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    assert runs;m67.check_matched(runs)
    (a.output/'summary.json').write_text(json.dumps(dict(suite=a.suite,binaries={k:m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')


if __name__=='__main__':main()
