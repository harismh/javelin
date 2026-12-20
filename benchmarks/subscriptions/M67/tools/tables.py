#!/usr/bin/env python3
"""Markdown tables for matched M67 writer and delivery measurements."""
import argparse
import json
from pathlib import Path
import statistics as st
import math


def load(directory): return json.loads((directory/'summary.json').read_text())['runs']
def fmt(ns): return f'{ns/1e6:.3f}'
def mib(value): return f'{value/2**20:.2f}'
def p99(values): return sorted(values)[math.ceil(.99*len(values))-1]
def events(group,stage): return [p for r in group for p in r[stage]]
def startup(r): return sum(x['bind-ns']+x['setup-ns']+x['first-ns']+x['listen-ns'] for x in r['startup'])
def service(r): return sum(s['service-ns'] for s in r['steps'])


def groups(runs):
    for n,r in sorted({(x['posts'],x['readers']) for x in runs}):
        subset=[x for x in runs if (x['posts'],x['readers'])==(n,r)]
        for engine,mode in (('m66','writer'),('m67','writer'),('m66','manual'),('m67','manual'),('m67','push')):
            selected=[x for x in subset if x['engine']==engine and x['mode']==mode]
            if selected: yield n,r,engine,mode,selected


def aligned(directory):
    runs=load(directory)
    print('\n| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,r,e,m,g in groups(runs):
        writes=[w['write-ns'] for w in events(g,'writes')]
        steps=[s for s in events(g,'steps') if s['callbacks']]
        answers=[s['last-answer-ns'] for s in steps];wait=[max(0,s['last-answer-ns']-s['write-ns']) for s in steps]
        lat=lambda values: f'{fmt(st.median(values))} / {fmt(p99(values))}' if values else '—'
        print('|',n,'|',r,'|',e.upper(),m,'|',len(g),'|',len(writes),'|',sum(s['callbacks'] for s in steps),'|',fmt(st.median(service(x) for x in g)),'|',fmt(st.median(startup(x) for x in g)),'|',lat(writes),'|',lat(answers),'|',lat(wait),'|')
    print('\n| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |')
    print('| --- | --- | --- | --- | ---: | ---: | ---: |')
    for n,r,e,m,g in groups(runs):
        for phase in sorted({s['phase'] for s in events(g,'steps')}):
            steps=[s for s in events(g,'steps') if s['phase']==phase];answers=[s['last-answer-ns'] for s in steps if s['callbacks']]
            print('|',n,'|',r,'|',e.upper(),m,'|',phase,'|',fmt(st.median(s['write-ns'] for s in steps)),'|',fmt(st.median(s['service-ns'] for s in steps)),'|',fmt(st.median(answers)) if answers else '—','|')
    print('\n| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |')
    print('| --- | --- | --- | --- | --- |')
    for n,r,e,m,g in groups(runs):
        ordered=sorted(g,key=lambda x:x['round'])
        print('|',n,'|',r,'|',e.upper(),m,'|',', '.join(fmt(service(x)) for x in ordered),'|',', '.join(fmt(startup(x)) for x in ordered),'|')
    if runs[0]['workload']=='filter':
        print('\n| Reader | Phase | Delivered count / steps | M67 push delivery median (ms) |')
        print('| --- | --- | ---: | ---: |')
        selected=[r for r in runs if r['mode']=='push']
        for rid in range(4):
            for phase in ('value','dense','grant-change','row-transfer','restore-scope','barrier'):
                ps=[p for p in events(selected,'polls') if p['reader']==rid and p['phase']==phase]
                count=sum(s['phase']==phase for s in events(selected,'steps'))
                print('|',rid,'|',phase,'|',f'{len(ps)}/{count}','|',fmt(st.median(p['from-write-start-ns'] for p in ps)) if ps else '—','|')


def burst(directory):
    runs=load(directory)
    print('\n| Engine / mode | Round | Write median / p99 (ms) | Write total (ms) | Burst window (ms) | First write to last answer (ms) | Release to last answer (ms) | Last write to last answer (ms) | Callback counts by reader | Counts while reader 0 paused |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |')
    for _,_,e,m,g in groups(runs):
        for r in sorted(g,key=lambda x:x['round']):
            b=r['burst'][0];ws=[w['write-ns'] for w in r['writes']]
            values=[fmt(b[f]) for f in ('write-total-ns','burst-window-ns','first-write-to-last-ns','release-to-last-ns','last-write-to-last-ns')]
            print('|',e.upper(),m,'|',r['round']+1,'|',f'{fmt(st.median(ws))} / {fmt(p99(ws))}','|',' | '.join(values),'|',', '.join(str(x['callbacks']) for x in r['burst_readers']),'|',', '.join(str(x) for x in b['before-release']),'|')


def memory(directory):
    runs=load(directory)
    print('\n| Posts | Readers | Engine / mode | Peak physical (MiB) | Loaded heap | Active heap | Final heap | Closed heap | Released heap | Released Δ | Startup (ms) | Close (ms) | Native threads loaded/active/closed/released |')
    print('| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |')
    for n,r,e,m,g in groups(runs):
        for x in g:
            pts={p['phase']:p for p in x['memory']};peak=max(x['sampled']['peak_physical_footprint_bytes'],max(p['physical-bytes'] for p in x['memory']))
            heaps=[mib(pts[phase]['heap-in-use']) if phase in pts else '—' for phase in ('loaded-gc','active-gc','final-gc','closed-gc','released-gc')]
            delta=mib(pts['released-gc']['heap-in-use']-pts['loaded-gc']['heap-in-use'])
            threads=' / '.join(str(p['count']) for p in x['threads']) if x['threads'] else '—'
            print('|',n,'|',r,'|',e.upper(),m,'|',mib(peak),'|',' | '.join(heaps),'|',delta,'|',fmt(startup(x)),'|',fmt(x['close']['close-ns']),'|',threads,'|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);a=p.parse_args()
    for name,render in [('aligned',aligned),('writer-sensitivity',aligned),('filter',aligned),('burst',burst),('memory',memory),('idle',memory),('first-cut-aligned',aligned)]:
        directory=a.scratch/name
        if (directory/'summary.json').exists():
            print('\n###',name);render(directory)


if __name__=='__main__': main()
