#!/usr/bin/env python3
"""Render verified paired M66 table data; clocks in ms, memory in MiB."""
import argparse
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import statistics as st
from score import ROOT,m62

spec=importlib.util.spec_from_file_location('previous_tables', ROOT/'benchmarks/subscriptions/M65/tools/tables.py')
previous=importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
previous.ENGINES=('m65','m66')


def old_tables(name, directory):
    out=io.StringIO()
    with redirect_stdout(out):
        getattr(previous,name)(directory)
    print(out.getvalue().replace('M65','{new}').replace('M64','M65').replace('{new}','M66'),end='')


def load(directory): return json.loads((directory/'summary.json').read_text())['runs']
def fmt(values): return ' / '.join(f'{v:.3f}' for v in values)
def mib(values): return ' / '.join(f'{v/2**20:.2f}' for v in values)
def ms(ns): return ns/1e6
def service(r): return sum(s['service-ns'] for s in r['steps'])
def startup(r): return sum(s['bind-ns']+s['setup-ns']+s['first-ns'] for s in r['startup'])


def fanout_groups(runs):
    for n,readers,schedule in sorted({(r['posts'],r['readers'],r['schedule']) for r in runs}):
        engines=('m65','m66','m66-direct') if runs[0]['workload']=='filter' else ('m65','m66')
        groups=[[r for r in runs if (r['posts'],r['readers'],r['schedule'],r['engine'])==(n,readers,schedule,e)] for e in engines]
        assert all(groups)
        yield n,readers,schedule,groups


def events(group,stage): return [p for r in group for p in r[stage]]


def sharing(directory):
    runs=load(directory);is_filter=runs[0]['workload']=='filter'
    print('\n| Posts | Readers | Schedule | Processes/arm | Service | Startup | Startup + service | Setup allocated (MiB) | Poll allocated (MiB) |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,readers,schedule,g in fanout_groups(runs):
        values=[fmt(ms(st.median([fn(r) for r in group])) for group in g) for fn in (service,startup,lambda r:service(r)+startup(r))]
        allocations=[mib(st.median(sum(p['allocated-bytes'] for p in r[stage]) for r in group) for group in g) for stage in ('startup','polls')]
        print('|',n,'|',readers,'|',schedule,'|',len(g[0]),'|',' | '.join(values+allocations),'|')
    print('\n| Posts | Readers | Schedule | Phase | Complete step | Reader refresh incl. report | Call allocation (MiB) | Candidate cache hits / polls | Candidate delta hits / polls | Candidate identical endpoint objects / polls |')
    print('| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,readers,schedule,g in fanout_groups(runs):
        phases=('value','dense','grant-change','row-transfer','restore-scope') if is_filter else ('category','dense','idle','gap-33')
        for phase in phases:
            steps=[[s for s in events(group,'steps') if s['phase']==phase] for group in g]
            ps=[[p for p in events(group,'polls') if p['phase']==phase] for group in g]
            print('|',n,'|',readers,'|',schedule,'|',phase,'|',fmt(ms(st.median(s['service-ns'] for s in sset)) for sset in steps),'|',fmt(ms(st.median(p['poll-ns']+p['report-ns'] for p in pset)) for pset in ps),'|',mib(st.median(p['allocated-bytes'] for p in pset) for pset in ps),'|',f"{sum(bool(p['shared?']) for p in ps[1])}/{len(ps[1])}",'|',f"{sum(bool(p['shared-delta?']) for p in ps[1])}/{len(ps[1])}",'|',f"{sum(bool(p['shared-result?']) for p in ps[1])}/{len(ps[1])}",'|')
    print('\n| Posts | Readers | Schedule | Shared startup hits / starts | Candidate actual shared polls / all polls |')
    print('| --- | --- | --- | ---: | ---: |')
    for n,readers,schedule,g in fanout_groups(runs):
        start=events(g[1],'startup');ps=events(g[1],'polls')
        print('|',n,'|',readers,'|',schedule,'|',f"{sum(bool(p['shared?']) for p in start)}/{len(start)}",'|',f"{sum(bool(p['shared?']) for p in ps)}/{len(ps)}",'|')
    print('\n| Posts | Readers | Schedule | Per-process service in round order (ms) |')
    print('| --- | --- | --- | --- |')
    for n,readers,schedule,g in fanout_groups(runs):
        clocks=[', '.join(f'{ms(service(r)):.3f}' for r in sorted(group,key=lambda r:r['round'])) for group in g]
        print('|',n,'|',readers,'|',schedule,'|',' / '.join(clocks),'|')
    if is_filter:
        print('\n| Reader | Phase | Scope | Changed polls | Candidate hits / polls | Candidate median call (ms) |')
        print('| --- | --- | --- | ---: | ---: | ---: |')
        for reader in range(4):
            for phase in ('value','dense','grant-change','row-transfer','restore-scope'):
                ps=[p for r in runs if r['engine']=='m66' for p in r['polls'] if p['reader']==reader and p['phase']==phase]
                print('|',reader,'|',phase,'|',ps[0]['scope'],'|',sum(p['changed?'] for p in ps),'|',f"{sum(bool(p['shared?']) for p in ps)}/{len(ps)}",'|',f"{ms(st.median(p['poll-ns'] for p in ps)):.3f}",'|')


def sharing_memory(directory):
    runs=load(directory)
    print('\n| Posts | Readers | Schedule | Peak physical | Loaded heap | Active heap | Final heap | Closed heap | Released heap | Released Δ |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,readers,schedule,g in fanout_groups(runs):
        def points(r): return {x['phase']:x for x in r['memory']}
        def peak(r): return max(r['sampled']['peak_physical_footprint_bytes'],max(x['physical-bytes'] for x in r['memory']))
        phases=('loaded-gc','active-gc','final-gc','closed-gc','released-gc')
        fields=[mib(st.median(peak(r) for r in group) for group in g)]
        fields += [mib(st.median(points(r)[phase]['heap-in-use'] for r in group) for group in g) for phase in phases]
        fields += [mib(st.median(points(r)['released-gc']['heap-in-use']-points(r)['loaded-gc']['heap-in-use'] for r in group) for group in g)]
        print('|',n,'|',readers,'|',schedule,'|',' | '.join(fields),'|')


def mixed_readers(directory):
    runs=load(directory)
    print('\n| Posts | Union reader | Sparse changed median | Sparse changed p99 | Dense median | Expired median | Candidate shared hits / polls |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: |')
    for n in sorted({r['posts'] for r in runs}):
        for rid in (0,3):
            groups=[[p for r in runs if r['posts']==n and r['kind']=='mixed' and r['engine']==engine
                     for p in r['polls'] if p['reader']==rid] for engine in ('m65','m66')]
            sparse=[[p['poll-ns'] for p in ps if p['changed?'] and p['phase'] in m62.SPARSE] for ps in groups]
            dense=[[p['poll-ns'] for p in ps if p['phase']=='dense'] for ps in groups]
            expired=[[p['poll-ns'] for p in ps if p['phase']=='gap-33'] for ps in groups]
            metrics=[fmt(ms(st.median(x)) for x in sparse),fmt(m62.metrics(x)['p99_us']/1e3 for x in sparse),
                     fmt(ms(st.median(x)) for x in dense),fmt(ms(st.median(x)) for x in expired)]
            print('|',n,'|',rid,'|',' | '.join(metrics),'|',f"{sum(p['reason']=='shared' for p in groups[1])}/{len(groups[1])}",'|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);a=p.parse_args()
    for name in ('primary','memory','lifecycle','fanout','filter','fanout-memory'):
        path=a.scratch/name
        if not (path/'summary.json').exists(): continue
        print('\n###',name)
        if name in ('primary','memory','lifecycle'):
            old_tables('timing' if name=='primary' else name,path)
            if name=='primary': mixed_readers(path)
        elif name=='fanout-memory': sharing_memory(path)
        else: sharing(path)


if __name__=='__main__': main()
