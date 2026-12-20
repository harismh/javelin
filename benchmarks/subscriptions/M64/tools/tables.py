#!/usr/bin/env python3
"""Render M64 report tables from verified scorer summaries (milliseconds and MiB)."""
import argparse
import json
from pathlib import Path
import statistics as st
from score import m62, memory_metrics


def median(values): return st.median(values)
def ms(values): return median(values) / 1e6
def fmt(*values): return ' / '.join(f'{v:.3f}' for v in values)
def mib(*values): return ' / '.join(f'{v/2**20:.2f}' for v in values)
def metric(row, name, key='median_us'): return row[name][key]/1000


def timing(directory):
    runs=json.loads((directory/'summary.json').read_text())['runs']
    rows=json.loads((directory/'medians.json').read_text())
    print(f'\n### {directory.name}\n')
    print('| Posts | Readers | Polls/arm | Whole service M63 / M64 (ms) | M64 Δ | Setup+service | Sparse changed pull | All poll median | Poll p99 | Write median | Write p99 | Sparse effective write p99 |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in runs}):
        group=[next(r for r in rows if r['posts']==n and r['kind']==k and r['engine']==e) for e in ('m63','m64')]
        rr=[[r for r in runs if r['posts']==n and r['kind']==k and r['engine']==e] for e in ('m63','m64')]
        service=[ms([sum(x['service-ns'] for x in r['steps']) for r in batch]) for batch in rr]
        setup=[ms([sum(x['setup-ns']+x['first-ns'] for x in r['startup'])+sum(x['service-ns'] for x in r['steps']) for r in batch]) for batch in rr]
        print('|',n,'|',k,'|',group[0]['poll']['samples'],'|',fmt(*service),'|',f'{(service[1]/service[0]-1)*100:+.1f}%','|',fmt(*setup),'|',fmt(*(metric(g,'pull_changed_sparse') for g in group)),'|',fmt(*(metric(g,'poll') for g in group)),'|',fmt(*(metric(g,'poll','p99_us') for g in group)),'|',fmt(*(metric(g,'write') for g in group)),'|',fmt(*(metric(g,'write','p99_us') for g in group)),'|',fmt(*(metric(g,'write_sparse_effective','p99_us') for g in group)),'|')
    print('\n| Posts | Workload | Reader kind | Changed sparse n | Changed sparse median | Dense median | Expired median | Dense+expired total |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in runs}):
        for reader in sorted({p['kind'] for r in runs if r['posts']==n and r['kind']==k for p in r['polls']}):
            groups=[[p for r in runs if r['posts']==n and r['kind']==k and r['engine']==e for p in r['polls'] if p['kind']==reader] for e in ('m63','m64')]
            sparse=[[p['poll-ns'] for p in g if p['phase'] in m62.SPARSE and p['changed?']] for g in groups]
            phase=lambda g,p:[x['poll-ns'] for x in g if x['phase']==p]
            print('|',n,'|',k,'|',reader,'|',len(sparse[0]),'|',fmt(*(ms(x) for x in sparse)),'|',fmt(*(ms(phase(g,'dense')) for g in groups)),'|',fmt(*(ms(phase(g,'gap-33')) for g in groups)),'|',fmt(*(sum(phase(g,'dense')+phase(g,'gap-33'))/1e6 for g in groups)),'|')
    print('\n| Posts | Workload | Dense complete step median (ms) | Expired complete step median | p99 complete step |')
    print('| --- | --- | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        group=[next(r for r in rows if r['posts']==n and r['kind']==k and r['engine']==e) for e in ('m63','m64')]
        print('|',n,'|',k,'|',fmt(*(r['phases']['dense']['service']['median_us']/1e3 for r in group)),'|',fmt(*(r['phases']['gap-33']['service']['median_us']/1e3 for r in group)),'|',fmt(*(r['step_service']['p99_us']/1e3 for r in group)),'|')


def memory(directory):
    runs=json.loads((directory/'summary.json').read_text())['runs']
    sensitivity=directory.parent/'memory-small-sensitivity/summary.json'
    if sensitivity.exists():
        runs+=json.loads(sensitivity.read_text())['runs']
    rows=memory_metrics(runs)
    print('\n| Posts | Workload | Processes/arm | Peak physical | Loaded heap | Active heap | Final heap | After close | After scope release | Released vs loaded | Trace allocated |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        selected=[next(r for r in rows if r['posts']==n and r['kind']==k and r['engine']==e) for e in ('m63','m64')]
        group=[r['medians'] for r in selected]
        fields=('peak_bytes','loaded_heap','active_heap','final_heap','closed_heap','released_heap','retained_delta','allocated_bytes')
        print('|',n,'|',k,'|',len(selected[0]['runs']),'|',' | '.join(mib(*(g[field] for g in group)) for field in fields),'|')


def lifecycle(directory):
    rows=json.loads((directory/'medians.json').read_text())
    print('\n| Posts | Workload | Reader | Setup allocated | Category allocated | Dense allocated | Expired allocated |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        group=[next(r for r in rows if r['posts']==n and r['kind']==k and r['engine']==e) for e in ('m63','m64')]
        for reader in sorted(group[0]['startup_allocated_bytes']):
            print('|',n,'|',k,'|',reader,'|',mib(*(g['startup_allocated_bytes'][reader] for g in group)),'|',' | '.join(mib(*(g['phase_reader_allocated_bytes'][f'{phase}/{reader}'] for g in group)) for phase in ('category','dense','gap-33')),'|')
    print('\n| Posts | Workload | Peak physical | M63 released heap Δ per cycle | M64 released heap Δ per cycle |')
    print('| --- | --- | ---: | --- | --- |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        group=[next(r for r in rows if r['posts']==n and r['kind']==k and r['engine']==e) for e in ('m63','m64')]
        print('|',n,'|',k,'|',mib(*(g['peak_bytes'] for g in group)),'|',' | '.join(', '.join(f'{x/2**20:+.2f}' for x in g['released_delta']) for g in group),'|')


def datalevin(directory):
    rows=json.loads((directory/'summary.json').read_text())['runs']
    print('\n| Posts | Reader | Polls | Poll median | Poll p99 | Write median | Write p99 | Whole service | Report-service if timed |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        g=[r for r in rows if r['posts']==n and r['kind']==k]
        polls=[p['poll-ns'] for r in g for p in r['polls']]; writes=[w['write-ns'] for r in g for w in r['writes']]
        service=ms([sum(s['service-ns'] for s in r['steps']) for r in g]);report=ms([sum(s['report-service-ns'] for s in r['steps']) for r in g]) if 'report-service-ns' in g[0]['steps'][0] else None
        p=m62.metrics(polls);w=m62.metrics(writes)
        print('|',n,'|',k,'|',len(polls),'|',fmt(p['median_us']/1e3),'|',fmt(p['p99_us']/1e3),'|',fmt(w['median_us']/1e3),'|',fmt(w['p99_us']/1e3),'|',fmt(service),'|',fmt(report) if report is not None else 'answer-only','|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);a=p.parse_args()
    for name, render in [('timing-final' if (a.scratch/'timing-final/summary.json').exists() else 'timing',timing),('disk',timing),('memory',memory),('lifecycle',lifecycle),('datalevin',datalevin)]:
        d=a.scratch/name
        if (d/'summary.json').exists(): render(d)


if __name__=='__main__': main()
