#!/usr/bin/env python3
"""Render fresh timing, scope and memory observations for the M68 study."""
import argparse
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
from long_writer import ROOT

spec=importlib.util.spec_from_file_location('old_tables',ROOT/'benchmarks/subscriptions/M67/tools/tables.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)


def groups(runs):
    for n,r in sorted({(x['posts'],x['readers']) for x in runs}):
        subset=[x for x in runs if (x['posts'],x['readers'])==(n,r)]
        for engine,mode in (('m67','writer'),('m68','writer'),('m67','manual'),('m67','push'),('m68','manual'),('m68','push')):
            selected=[x for x in subset if x['engine']==engine and x['mode']==mode]
            if selected:yield n,r,engine,mode,selected
old.groups=groups


def aligned(directory):
    out=io.StringIO()
    with redirect_stdout(out):old.aligned(directory)
    print(out.getvalue().split('\n| Reader | Phase |')[0],end='')


def scope(directory):
    runs=json.loads((directory/'summary.json').read_text())['runs']
    print('\n| Engine/mode | Resolve | Policy refresh | Selected | Selected advance | Scope/rev groups | Actual view identities | Duplicate groups | Shared deliveries | Max observed flights |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for r in runs:
        s=r['summary'];c=s['counts']
        print('|',r['engine'].upper(),r['mode'],'|',c['resolve-scope'],'|',c['policy-refresh'],'|',c['selected'],'|',c['selected-advance'],'|',s['scope_revision_groups'],'|',s['view_identities'],'|',s['duplicate_groups'],'|',f"{s['shared_deliveries']}/{s['deliveries']}",'|',s['max_observed_flights'],'|')
    print('\n| Phase | M67/M68 push policy refresh count | Selected count | Selected advance count | Scope/rev groups | Actual distinct identities |')
    print('| --- | ---: | ---: | ---: | ---: | ---: |')
    pushed=[r['summary']['phase_counts'] for r in runs if r['mode']=='push']
    for a,b in zip(*pushed):
        assert a['phase']==b['phase']
        values=[f"{a['counts'].get(k,0)} / {b['counts'].get(k,0)}" for k in ('policy-refresh','selected','selected-advance')]+[f"{a[k]} / {b[k]}" for k in ('groups','identities')]
        print('|',a['phase'],'|',' | '.join(values),'|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);a=p.parse_args()
    for name,render in [('filter',aligned),('scope-diagnostic',scope),('writer',aligned),('unfiltered',aligned),('burst',old.burst),('filter-memory',old.memory),('idle',old.memory)]:
        directory=a.scratch/name
        if (directory/'summary.json').exists():print('\n###',name);render(directory)


if __name__=='__main__':main()
