#!/usr/bin/env python3
"""Markdown tables for verified M65 paired measurements."""
import argparse
import json
from pathlib import Path
import statistics as st
from score import m64, m62

ENGINES=('m64','m65')


def load(directory): return json.loads((directory/'summary.json').read_text())['runs']
def fmt(values): return ' / '.join(f'{v:.3f}' for v in values)
def mib(values): return ' / '.join(f'{v/2**20:.2f}' for v in values)
def sum_ms(values): return sum(values)/1e6
def median_ms(values): return st.median(values)/1e6

def metric(values, name='median_us'):
    return m62.metrics(values)[name]/1e3


def pairs(runs):
    for n,k in sorted({(r['posts'],r['kind']) for r in runs}):
        yield n,k,[[r for r in runs if (r['posts'],r['kind'],r['engine'])==(n,k,e)] for e in ENGINES]


def events(group, stage): return [x for r in group for x in r[stage]]


def service(r): return sum_ms(s['service-ns'] for s in r['steps'])
def setup(r): return sum_ms(s['setup-ns']+s['first-ns'] for s in r['startup'])


def timing(directory):
    runs=load(directory)
    print('\n| Posts | Workload | Polls/arm | Service M64 / M65 (ms) | Change | Setup + service | Poll median | Poll p99 | Write median | Write p99 | Effective sparse write p99 |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,k,g in pairs(runs):
        svc=[st.median(service(r) for r in batch) for batch in g]
        total=[st.median(service(r)+setup(r) for r in batch) for batch in g]
        polls=[[p['poll-ns'] for p in events(batch,'polls')] for batch in g]
        writes=[[w['write-ns'] for w in events(batch,'writes')] for batch in g]
        sparse=[[w['write-ns'] for r in batch for w in r['writes'] if w['net-facts'] and r['steps'][w['step']]['phase'] in m62.SPARSE] for batch in g]
        print('|',n,'|',k,'|',len(polls[0]),'|',fmt(svc),'|',f'{(svc[1]/svc[0]-1)*100:+.1f}%','|',fmt(total),'|',fmt(metric(x) for x in polls),'|',fmt(metric(x,'p99_us') for x in polls),'|',fmt(metric(x) for x in writes),'|',fmt(metric(x,'p99_us') for x in writes),'|',fmt(metric(x,'p99_us') for x in sparse),'|')
    print('\n| Posts | Workload | Reader | Changed sparse n | Changed sparse median | Changed sparse p99 | Dense median | Expired median |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |')
    for n,k,g in pairs(runs):
        for kind in sorted({p['kind'] for p in events(g[0],'polls')}):
            ps=[[p for p in events(batch,'polls') if p['kind']==kind] for batch in g]
            sparse=[[p['poll-ns'] for p in subset if p['phase'] in m62.SPARSE and p['changed?']] for subset in ps]
            dense=[[p['poll-ns'] for p in subset if p['phase']=='dense'] for subset in ps]
            expired=[[p['poll-ns'] for p in subset if p['phase']=='gap-33'] for subset in ps]
            print('|',n,'|',k,'|',kind,'|',len(sparse[0]),'|',fmt(median_ms(x) for x in sparse),'|',fmt(metric(x,'p99_us') for x in sparse),'|',fmt(median_ms(x) for x in dense),'|',fmt(median_ms(x) for x in expired),'|')
    print('\n| Posts | Workload | Dense complete step median | Expired complete step median | Complete step p99 | Setup + first answer |')
    print('| --- | --- | ---: | ---: | ---: | ---: |')
    for n,k,g in pairs(runs):
        ss=[events(batch,'steps') for batch in g]
        dense=[[x['service-ns'] for x in subset if x['phase']=='dense'] for subset in ss]
        expired=[[x['service-ns'] for x in subset if x['phase']=='gap-33'] for subset in ss]
        print('|',n,'|',k,'|',fmt(median_ms(x) for x in dense),'|',fmt(median_ms(x) for x in expired),'|',fmt(metric([x['service-ns'] for x in subset],'p99_us') for subset in ss),'|',fmt(st.median(setup(r) for r in batch) for batch in g),'|')
    print('\n| Posts | Workload | M64 process service (ms) | M65 process service (ms) | M64 startup (ms) | M65 startup (ms) |')
    print('| --- | --- | --- | --- | --- | --- |')
    for n,k,g in pairs(runs):
        values=[', '.join(f'{clock(r):.3f}' for r in sorted(batch,key=lambda r:r['round'])) for clock in (service,setup) for batch in g]
        print('|',n,'|',k,'|',' | '.join(values),'|')


def memory(directory):
    runs=load(directory)
    sensitivity=directory.parent/'memory-sensitivity/summary.json'
    if sensitivity.exists(): runs+=json.loads(sensitivity.read_text())['runs']
    rows=m64.memory_metrics(runs)
    print('\n| Posts | Workload | Processes/arm | Peak physical | Loaded heap | Active heap | Final heap | After close | Released heap | Released Δ | Trace allocation |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        group=[next(r for r in rows if (r['posts'],r['kind'],r['engine'])==(n,k,e)) for e in ENGINES]
        fields=('peak_bytes','loaded_heap','active_heap','final_heap','closed_heap','released_heap','retained_delta','allocated_bytes')
        print('|',n,'|',k,'|',len(group[0]['runs']),'|',' | '.join(mib(r['medians'][f] for r in group) for f in fields),'|')
    print('\n| Posts | Workload | M64 peak samples (MiB) | M65 peak samples (MiB) |')
    print('| --- | --- | --- | --- |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        group=[next(r for r in rows if (r['posts'],r['kind'],r['engine'])==(n,k,e)) for e in ENGINES]
        print('|',n,'|',k,'|',' | '.join(', '.join(f"{x['peak_bytes']/2**20:.2f}" for x in r['runs']) for r in group),'|')


def lifecycle(directory):
    rows=json.loads((directory/'medians.json').read_text())
    print('\n| Posts | Workload | Reader | Setup allocated | Category allocated | Dense allocated | Expired allocated |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        group=[next(r for r in rows if (r['posts'],r['kind'],r['engine'])==(n,k,e)) for e in ENGINES]
        for kind in sorted(group[0]['startup_allocated_bytes']):
            print('|',n,'|',k,'|',kind,'|',mib(r['startup_allocated_bytes'][kind] for r in group),'|',' | '.join(mib(r['phase_reader_allocated_bytes'][f'{phase}/{kind}'] for r in group) for phase in ('category','dense','gap-33')),'|')
    print('\n| Posts | Workload | Peak physical | M64 released heap Δ per cycle | M65 released heap Δ per cycle |')
    print('| --- | --- | ---: | --- | --- |')
    for n,k in sorted({(r['posts'],r['kind']) for r in rows}):
        group=[next(r for r in rows if (r['posts'],r['kind'],r['engine'])==(n,k,e)) for e in ENGINES]
        print('|',n,'|',k,'|',mib(r['peak_bytes'] for r in group),'|',' | '.join(', '.join(f'{x/2**20:+.2f}' for x in r['released_delta']) for r in group),'|')


def disk(directory, datalevin):
    runs=load(directory)
    recording=json.loads((datalevin/'summary.json').read_text())['recording']['runs']
    print('\n| Posts | Workload | Polls/arm | M64 / M65 service | Archived Datalevin ordinary service | Datalevin + endpoint report | Setup + service M64 / M65 / Datalevin |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: |')
    for n,k,g in pairs(runs):
        jvm=next(r for r in recording if (r['posts'],r['kind'])==(n,k))
        ns=[st.median(service(r) for r in batch) for batch in g]
        cs=[st.median(service(r)+setup(r) for r in batch) for batch in g]
        jsetup=sum_ms(x['first-ns'] for x in jvm['startup']);jservice=service(jvm)
        print('|',n,'|',k,'|',len(jvm['polls']),'|',fmt(ns),'|',f'{jservice:.3f}','|',f"{sum_ms(x['report-service-ns'] for x in jvm['steps']):.3f}",'|',fmt([*cs,jsetup+jservice]),'|')
    print('\n| Posts | Workload | Poll median M64 / M65 / Datalevin | Poll p99 | Write median | Write p99 | Setup + first M64 / M65 / Datalevin |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: |')
    for n,k,g in pairs(runs):
        jvm=next(r for r in recording if (r['posts'],r['kind'])==(n,k));all_groups=[*g,[jvm]]
        columns=[fmt(metric([x[field] for x in events(batch,stage)],name) for batch in all_groups) for stage,field,name in [('polls','poll-ns','median_us'),('polls','poll-ns','p99_us'),('writes','write-ns','median_us'),('writes','write-ns','p99_us')]]
        setup_values=[st.median(setup(r) for r in batch) for batch in g]+[sum_ms(x['first-ns'] for x in jvm['startup'])]
        print('|',n,'|',k,'|',' | '.join(columns),'|',fmt(setup_values),'|')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scratch',type=Path);a=p.parse_args()
    for name,render in [('timing',timing),('memory',memory),('lifecycle',lifecycle)]:
        directory=a.scratch/name
        if (directory/'summary.json').exists():
            print('\n###',name);render(directory)
    if (a.scratch/'disk/summary.json').exists() and (a.scratch/'datalevin-reuse/summary.json').exists():
        print('\n### disk');disk(a.scratch/'disk',a.scratch/'datalevin-reuse')


if __name__=='__main__': main()
