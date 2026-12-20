#!/usr/bin/env python3
"""Report warmed nested-pull clocks, immutable reuse and retained memory."""
import argparse
import json
import math
import statistics as st
from pathlib import Path

ENGINES=('m69','m70')

def load(directory):return json.loads((directory/'summary.json').read_text())['runs']
def ms(x):return f'{x/1e6:.3f}'
def kib(x):return f'{x/1024:.2f}'
def mib(x):return f'{x/2**20:.2f}'
def p99(xs):return sorted(xs)[math.ceil(.99*len(xs))-1]
def scored(r):return [p for p in r['polls'] if p['scored?']]

def groups(runs):
    for n in sorted({r['posts'] for r in runs}):
        yield n,[[r for r in runs if r['posts']==n and r['engine']==e] for e in ENGINES]


def timing(directory):
    runs=load(directory);mode=runs[0]['mode'];field='refresh-ns' if mode=='manual' else 'delivery-ns'
    print('\n| Children | Processes/arm | Scored polls/arm | M69/M70 complete service (ms) | Startup (ms) | Startup allocated (MiB) | Write median/p99 (ms), M69 then M70 |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,g in groups(runs):
        polls=[[p for r in batch for p in scored(r)] for batch in g]
        svc=[st.median(sum(p['service-ns'] for p in scored(r)) for r in batch) for batch in g]
        startup=[st.median(r['startup']['setup-ns']+r['startup']['listen-ns'] for r in batch) for batch in g]
        alloc=[st.median(r['startup']['setup-bytes'] for r in batch) for batch in g]
        write=[f"{ms(st.median(p['write-ns'] for p in ps))} / {ms(p99([p['write-ns'] for p in ps]))}" for ps in polls]
        print('|',n,'|',len(g[0]),'|',len(polls[0]),'|',' / '.join(ms(x) for x in svc),'|',' / '.join(ms(x) for x in startup),'|',' / '.join(mib(x) for x in alloc),'|',', '.join(write),'|')
    print('\n| Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Fresh q median (ms) | Refresh/interaction allocated median (KiB) | Fresh q allocated (KiB) | Equal children | Shared children M69/M70 | Equal details | Shared details M69/M70 |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,g in groups(runs):
        for phase in ('visible-leaf','hidden-leaf','transfer-away','transfer-back','move-away','move-back','revoke','restore','dense'):
            ps=[[p for r in batch for p in scored(r) if p['phase']==phase] for batch in g]
            if not ps[0] or (mode=='push' and phase=='hidden-leaf'):continue
            alloc_field='refresh-bytes' if mode=='manual' else 'interaction-bytes'
            col=lambda k,formatter: ' / '.join(formatter(st.median(p[k] for p in xs)) for xs in ps)
            p99s=' / '.join(ms(p99([p[field] for p in xs])) for xs in ps)
            print('|',n,'|',phase,'|',col(field,ms),'|',p99s,'|',col('fresh-ns',ms),'|',col(alloc_field,kib),'|',col('fresh-bytes',kib),'|',int(st.median(p['equal-children'] for p in ps[0])),'|',col('shared-children',lambda x:f'{x:.0f}'),'|',int(st.median(p['equal-details'] for p in ps[0])),'|',col('shared-details',lambda x:f'{x:.0f}'),'|')
    print('\n| Children | M69 process service (ms) | M70 process service (ms) |')
    print('| --- | --- | --- |')
    for n,g in groups(runs):
        print('|',n,'|',' | '.join(', '.join(ms(sum(p['service-ns'] for p in scored(r))) for r in sorted(batch,key=lambda r:r['round'])) for batch in g),'|')


def memory(directory):
    runs=load(directory)
    print('\n| Children | Peak physical | Loaded heap | Active heap | Eight old answers retained | Active-only heap | Closed heap | Released heap | Released delta |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n,g in groups(runs):
        def pts(r):return {p['phase']:p for p in r['memory']}
        peak=lambda r:max(r['sampled']['peak_physical_footprint_bytes'],max(p['physical-bytes'] for p in r['memory']))
        phases=('loaded-gc','active-gc','retained-gc','active-only-gc','closed-gc','released-gc')
        metrics=[lambda r:peak(r)]+[(lambda r,p=p:pts(r)[p]['heap-in-use']) for p in phases]+[lambda r:pts(r)['released-gc']['heap-in-use']-pts(r)['loaded-gc']['heap-in-use']]
        print('|',n,'|',' | '.join(' / '.join(mib(st.median(f(r) for r in batch)) for batch in g) for f in metrics),'|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);a=p.parse_args()
    for name,render in [('timing',timing),('push',timing),('memory',memory)]:
        directory=a.scratch/name
        if (directory/'summary.json').exists():print('\n###',name);render(directory)


if __name__=='__main__':main()
