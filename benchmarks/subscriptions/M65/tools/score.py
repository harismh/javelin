#!/usr/bin/env python3
"""Run M65 using the same M64 subscription trace and independent validation."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
M64 = ROOT/'benchmarks/subscriptions/M64/evidence'
BASELINE_COMMIT = '23af092753356e2ef6bde8bb5d50b1d4c8868f54'
spec = importlib.util.spec_from_file_location('m64', ROOT/'benchmarks/subscriptions/M64/tools/score.py')
m64 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m64)
m63, m62, m53 = m64.m63, m64.m62, m64.m53
ARMS = (('m64','sub'),('m65','sub'))


def check_baseline(binary, rebuilt_source=None, helper=False):
    archived=json.loads((M64/'build.json').read_text())
    expected=archived['m64-build']['helper-sha256' if helper else 'primary-sha256']
    identical=m53.sha(binary)==expected
    if not identical:
        assert rebuilt_source is not None, 'M64 baseline binary differs from the archived build'
        m64.verify_source(rebuilt_source,M64/'source-m64.sha256')
        print('Rebuilt M64 baseline: source verified, binary SHA differs from archived run',flush=True)
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==archived['dlmdb-sha256']
    assert subprocess.check_output(['jank','print-binary-version'],text=True).strip()==archived['jank']
    return identical


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('m64',type=Path)
    p.add_argument('m65',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--suite',choices=('pilot','timing','memory','disk','lifecycle'),default='timing')
    p.add_argument('--rounds',type=int,default=3)
    p.add_argument('--large-rounds',type=int)
    p.add_argument('--sizes',type=int,nargs='+',choices=m64.SIZES,default=m64.SIZES)
    p.add_argument('--kinds',nargs='+',choices=m64.KINDS,default=m64.KINDS)
    p.add_argument('--cycles',type=int)
    p.add_argument('--baseline-helper',type=Path)
    p.add_argument('--rebuilt-baseline-source',type=Path)
    a=p.parse_args()
    assert a.rounds>0 and (a.cycles is None or a.cycles>0)
    assert a.large_rounds is None or 1<=a.large_rounds<=a.rounds
    baseline_identical=check_baseline(a.m64,a.rebuilt_baseline_source)
    a.output.mkdir(parents=True,exist_ok=True)
    a.binaries={'m64':a.m64,'m65':a.m65}
    runs=[]
    if a.suite=='lifecycle':
        assert a.baseline_helper,'Lifecycle requires the same helper entrypoint built against M64'
        helper_identical=check_baseline(a.baseline_helper,a.rebuilt_baseline_source,helper=True)
        assert helper_identical or a.rebuilt_baseline_source
        assert a.cycles is None or a.cycles>=3
        binaries={'m64':a.baseline_helper,'m65':a.m65}
        cases=[(n,k) for n in a.sizes for k in a.kinds]
        for round_ in range(a.rounds):
            for n,k in cases if round_%2==0 else reversed(cases):
                if n==8192 and a.large_rounds is not None and round_>=a.large_rounds:
                    continue
                for engine in m62.rotate(tuple(binaries),round_+cases.index((n,k))):
                    runs.append(m64.lifecycle_run(binaries[engine],a.output,engine,n,k,a.cycles or 6,round_))
            (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
        m64.check_lifecycle_matched(runs)
        medians=m64.lifecycle_summary(runs)
    else:
        binaries=a.binaries
        cases=[(s,n,k,a.cycles or c) for s,n,k,c in m64.cases_for(a.suite) if n in a.sizes and k in a.kinds]
        protocol='memory' if a.suite=='memory' else 'timing'
        for round_ in range(a.rounds):
            for case in cases if round_%2==0 else reversed(cases):
                if case[1]==8192 and a.large_rounds is not None and round_>=a.large_rounds:
                    continue
                for arm in m62.rotate(ARMS,round_+cases.index(case)):
                    runs.append(m64.measure(a,case,arm,protocol,round_))
            (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
        m63.check_matched(runs)
        medians=m63.summary(runs)
        if protocol=='memory':
            (a.output/'footprint.json').write_text(json.dumps(m64.memory_metrics(runs),indent=2)+'\n')
    result={'suite':a.suite,'baseline-commit':BASELINE_COMMIT,'baseline_binary_identical':baseline_identical,
            'binaries':{k:m53.sha(v) for k,v in binaries.items()},'runs':runs}
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    (a.output/'medians.json').write_text(json.dumps(medians,indent=2)+'\n')


if __name__=='__main__': main()
