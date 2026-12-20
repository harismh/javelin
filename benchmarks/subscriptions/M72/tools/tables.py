#!/usr/bin/env python3
"""Render operation, full checked-workload and paired heap results."""
import argparse
import json
import math
import statistics as st
from pathlib import Path

ENGINES=('m71','m72')


def load(directory):return json.loads((directory/'summary.json').read_text())['runs']
def ms(x):return f'{x/1e6:.3f}'
def kib(x):return f'{x/1024:.2f}'
def mib(x):return f'{x/2**20:.2f}'
def p99(xs):return sorted(xs)[math.ceil(.99*len(xs))-1]
def scored(r):return [p for p in r['polls'] if p['scored?']]


def groups(runs):
    for key in sorted({(r['shape'],r['posts']) for r in runs}):
        yield key,[[r for r in runs if (r['shape'],r['posts'])==key and r['engine']==e] for e in ENGINES]


def both(batches,metric,formatter=ms):
    return ' / '.join(formatter(st.median(metric(r) for r in batch)) for batch in batches)


def timing(runs):
    mode=runs[0]['mode'];field='refresh-ns' if mode=='manual' else 'delivery-ns'
    print('| Shape | Children | Pairs | Scored steps/arm | Complete service (ms) | Fresh q total (ms) | Whole checked workload (ms) | Startup (ms) | Startup allocated (MiB) | Writer median/p99 (ms), M71 then M72 |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for (shape,n),g in groups(runs):
        polls=[[p for r in batch for p in scored(r)] for batch in g]
        write=[f"{ms(st.median(p['write-ns'] for p in ps))} / {ms(p99([p['write-ns'] for p in ps]))}" for ps in polls]
        print('|',shape,'|',n,'|',len(g[0]),'|',len(polls[0]),'|',
              both(g,lambda r:sum(p['service-ns'] for p in scored(r))),'|',
              both(g,lambda r:sum(p['fresh-ns'] for p in scored(r))),'|',
              both(g,lambda r:r['whole_ns']),'|',
              both(g,lambda r:r['startup']['setup-ns']+r['startup']['listen-ns']),'|',
              both(g,lambda r:r['startup']['setup-bytes'],mib),'|',', '.join(write),'|')
    print('\n| Shape | Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Refresh/interaction allocated median (KiB) | Fresh q median (ms) | Equal children | Shared children | Equal details | Shared details |')
    print('| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for (shape,n),g in groups(runs):
        phases=list(dict.fromkeys(p['phase'] for p in scored(g[0][0])))
        for phase in phases:
            if mode=='push' and phase=='hidden-leaf':continue
            ps=[[p for r in batch for p in scored(r) if p['phase']==phase] for batch in g]
            col=lambda k,formatter: ' / '.join(formatter(st.median(p[k] for p in xs)) for xs in ps)
            p99s=' / '.join(ms(p99([p[field] for p in xs])) for xs in ps)
            alloc='refresh-bytes' if mode=='manual' else 'interaction-bytes'
            print('|',shape,'|',n,'|',phase,'|',col(field,ms),'|',p99s,'|',col(alloc,kib),'|',col('fresh-ns',ms),'|',
                  int(st.median(p['equal-children'] for p in ps[0])),'|',col('shared-children',lambda x:f'{x:.0f}'),'|',
                  int(st.median(p['equal-details'] for p in ps[0])),'|',col('shared-details',lambda x:f'{x:.0f}'),'|')
    print('\n| Shape | Children | M71 service by process (ms) | M72 service by process (ms) |')
    print('| --- | ---: | --- | --- |')
    for (shape,n),g in groups(runs):
        print('|',shape,'|',n,'|',' | '.join(', '.join(ms(sum(p['service-ns'] for p in scored(r))) for r in sorted(batch,key=lambda r:r['round'])) for batch in g),'|')


def memory(runs):
    def pts(r):return {p['phase']:p for p in r['memory']}
    def heap(r,phase):return pts(r)[phase+'-gc']['heap-in-use']
    def peak(r):return max(r['sampled']['peak_physical_footprint_bytes'],max(p['physical-bytes'] for p in r['memory']))

    print('\nAll heap and physical values are MiB. Each line is a matched pair.')
    print('\n| Shape | Children | Pair | Peak physical | Loaded heap | Active heap | Active − loaded | Old answers retained heap | Retained − active | Active-only heap | Released heap | Released − loaded |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for (shape,n),g in groups(runs):
        for a,b in zip(*(sorted(batch,key=lambda r:r['round']) for batch in g)):
            assert a['round']==b['round']
            metrics=[peak,lambda r:heap(r,'loaded'),lambda r:heap(r,'active'),
                     lambda r:heap(r,'active')-heap(r,'loaded'),lambda r:heap(r,'retained'),
                     lambda r:heap(r,'retained')-heap(r,'active'),lambda r:heap(r,'active-only'),
                     lambda r:heap(r,'released'),lambda r:heap(r,'released')-heap(r,'loaded')]
            print('|',shape,'|',n,'|',a['round']+1,'|',' | '.join(' / '.join(mib(f(r)) for r in (a,b)) for f in metrics),'|')
    print('\n| Shape | Children | Median active − loaded | Median active heap | Median retained − active | Median released − loaded | Median sampled peak |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: |')
    for (shape,n),g in groups(runs):
        metrics=[lambda r:heap(r,'active')-heap(r,'loaded'),lambda r:heap(r,'active'),
                 lambda r:heap(r,'retained')-heap(r,'active'),lambda r:heap(r,'released')-heap(r,'loaded'),peak]
        print('|',shape,'|',n,'|',' | '.join(both(g,metric,mib) for metric in metrics),'|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);a=p.parse_args()
    for name in ('timing','push','memory','stress','startup'):
        directory=a.scratch/name
        if not (directory/'summary.json').exists():continue
        label={'timing':'Manual mixed trace','push':'Automatic delivery','memory':'Leaf retention','stress':'Repeated membership','startup':'Startup and close without edits'}[name]
        print(f'\n### {label}\n')
        runs=load(directory)
        if name=='startup':
            print('| Shape | Children | Pairs | Startup (ms) | Startup allocated (MiB) | Whole checked workload (ms) |')
            print('| --- | ---: | ---: | ---: | ---: | ---: |')
            for (shape,n),g in groups(runs):
                print('|',shape,'|',n,'|',len(g[0]),'|',both(g,lambda r:r['startup']['setup-ns']),'|',both(g,lambda r:r['startup']['setup-bytes'],mib),'|',both(g,lambda r:r['whole_ns']),'|')
        else:timing(runs)
        if name in ('memory','stress','startup'):memory(runs)


if __name__=='__main__':main()
